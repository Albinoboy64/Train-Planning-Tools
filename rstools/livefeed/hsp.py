"""Historical Service Performance (HSP, Rail Data Marketplace P-6fc218d1, from Darwin): past passenger trains between
two stations, with their booked (public) and actual times at each call.

Two calls, each a POST of JSON with the planner's own Marketplace key in the x-apikey header (kept protected in
Settings > Accounts and keys, rstools.livefeed.account):
- serviceMetrics: every train calling at two stations (CRS codes) with a public departure between two times, on
  weekdays, Saturdays or Sundays between two dates; each with the RIDs of the days it ran.
- serviceDetails: one RID's calls: location (CRS), gbtt_ptd / gbtt_pta (booked), actual_td / actual_ta and
  late_canc_reason.
HSP's gateway gives up on a call after about 55 seconds (504, Gateway Timeout), and serviceMetrics takes longer the
more runs it matches: a week of a busy line's whole day is too much. So serviceMetrics is asked a piece at a time
(a few days and a few hours of departures), and a piece that still times out is split in two and asked again; the
smaller size is then kept for the rest of the query. Just after a call times out HSP answers 503 for a while (it is
still working on it), so a 503 is waited out.
The licence lets the data be shared, but not resold as it is."""
from __future__ import annotations

import datetime as _dt
import json
import re
import time
from dataclasses import dataclass, field
from typing import Any, Callable, List, Optional, Sequence, Tuple

from rstools import limits
from rstools.days import DAY_TYPE_WORDS, DAY_TYPES as DAY_WEEKDAYS

BASE = "https://api1.raildata.org.uk/1010-historical-service-performance-_hsp_1_1/"
DAY_TYPES = DAY_TYPE_WORDS
DAY_NAMES = {"WEEKDAY": "weekday", "SATURDAY": "Saturday", "SUNDAY": "Sunday"}            # one of them, in a sentence
WEEKDAYS = DAY_WEEKDAYS                                                                  # (Monday is 0)
SOURCE = "Historical Service Performance (HSP), Rail Data Marketplace, from Darwin"
CHUNK_DAYS = 7                      # dates in one serviceMetrics call, at first
CHUNK_MINUTES = 60                  # minutes of departures in one call, at first (a busy hour, a week: ~25 s)
LEAST_MINUTES = 15                  # a piece is not split below one day and this many minutes
TRIES = 5                           # the service answers 502 / 503 / 429 for a while when busy: tried again
WAIT = (5.0, 10.0, 20.0, 30.0)      # seconds before each try again
TIMEOUT = 75                        # (longer than the gateway's own 55 seconds, so its 504 is what ends a slow call)
CONNECT_TIMEOUT = 20                # seconds to connect (then TIMEOUT to answer): with no route out, Stop and giving up
CONNECT_TIMEOUTS = 2                # do not wait a whole TIMEOUT a try; this many connects timing out ends the query
WORKERS = 4                         # serviceDetails calls at once


class HspError(Exception):
    pass


class _TooSlow(HspError):
    """A call HSP's gateway gave up on (504) or that did not answer in time."""


class _GiveUp(HspError):
    """A failure that every other call would meet too (key refused, stopped, offline): the whole query ends."""


@dataclass
class Service:
    """A train as serviceMetrics gives it: its booked times at the two stations and the days it ran."""
    origin: str
    destination: str
    ptd: str                         # booked public departure at the first station ('0706')
    pta: str                         # booked public arrival at the second
    toc: str
    rids: List[str] = field(default_factory=list)


@dataclass
class Call:
    crs: str
    pta: str = ""
    ptd: str = ""
    ata: str = ""
    atd: str = ""
    reason: str = ""


@dataclass
class Run:
    rid: str
    date: Optional[_dt.date]
    toc: str
    calls: List[Call] = field(default_factory=list)


def _hhmm(text) -> str:
    t = str(text or "").strip()
    return t if re.fullmatch(r"\d{4}", t) and int(t[:2]) < 24 and int(t[2:]) < 60 else ""


def check_query(frm: str, to: str, t1: str, t2: str, d1: _dt.date, d2: _dt.date, days: str) -> str:
    """What is wrong with a query, in plain words ('' when it can be asked)."""
    for code, what in ((frm, "first"), (to, "second")):
        if not re.fullmatch(r"[A-Z]{3}", code or ""):
            return f"Type the {what} station as its three-letter code, e.g. BTN."
    if frm == to:
        return "Choose two different stations."
    if not (_hhmm(t1) and _hhmm(t2)):
        return "Type both times as HH:MM, e.g. 07:00 and 10:00."
    if t2 <= t1:
        return "The times are the wrong way round: put the earlier time first."
    if d2 < d1:
        from rstools.fsutil import DATES_WRONG_WAY
        return DATES_WRONG_WAY
    if d2 >= _dt.date.today():
        return "Choose dates before today: HSP holds trains that have run."
    if (d2 - d1).days + 1 > limits.get("HSP_MAX_DAYS"):
        return f"Choose at most {limits.get('HSP_MAX_DAYS'):,} days."
    if days not in DAY_TYPES:
        return "Choose weekdays, Saturdays or Sundays."
    if not any((d1 + _dt.timedelta(days=n)).weekday() in WEEKDAYS[days] for n in range(min(7, (d2 - d1).days + 1))):
        return f"There is no {DAY_NAMES[days]} between those dates."      # (HSP would be asked for nothing)
    return ""


def _post(key: str, call: str, body: dict, opener: Optional[Callable] = None,
          stop: Callable[[], bool] = lambda: False) -> dict:
    """The JSON answer to one call; HspError in plain words when it cannot be had."""
    import http.client
    import urllib.error
    import urllib.request              # (web code, loaded only when HSP is asked)
    if not key:
        raise _GiveUp("Add your Rail Data Marketplace key for HSP in Settings > Accounts and keys.")
    data = json.dumps(body).encode("utf-8")
    req = urllib.request.Request(BASE + call, data=data, method="POST",
                                 headers={"Content-Type": "application/json", "Accept": "application/json",
                                          "User-Agent": "TrainPlanningTools-hsp"})
    req.add_unredirected_header("x-apikey", key)        # (to HSP only: never carried on to where a redirect points)
    most = limits.get("HSP_MAX_BYTES")
    opener = opener or _quick_opener().open
    timeouts = 0
    for attempt in range(TRIES):
        if stop():
            raise _GiveUp("Stopped.")
        try:
            with opener(req, timeout=TIMEOUT) as resp:
                raw = resp.read(most + 1)
            break
        except urllib.error.HTTPError as exc:
            code = exc.code
            exc.close()
            if code in (401, 403):
                raise _GiveUp("The Rail Data Marketplace refused the key (error "
                               f"{code}). Check the HSP key in Settings > Accounts and keys, and that you are "
                               "subscribed to HSP.") from None
            if code == 400:
                raise _GiveUp("HSP refused the question (error 400). Try other times or dates.") from None
            if code == 504:
                raise _TooSlow("HSP took too long to answer (error 504). Ask for fewer days or a shorter time, "
                               "or try again later.") from None
            if code in (502, 503, 429) and attempt + 1 < TRIES:
                _pause(WAIT[min(attempt, len(WAIT) - 1)], stop)
                continue
            raise HspError(f"HSP did not answer (error {code}). It is sometimes busy: try again in a few minutes."
                           ) from None
        except TimeoutError:
            raise _TooSlow("HSP took too long to answer. Ask for fewer days or a shorter time, or try again "
                           "later.") from None
        except (urllib.error.URLError, OSError, http.client.HTTPException) as exc:
            # (HTTPException: an answer cut off part way, IncompleteRead, which is not an OSError)
            if isinstance(exc, urllib.error.URLError) and isinstance(exc.reason, TimeoutError):
                timeouts += 1                                 # (could not connect in time: no route out)
            if attempt + 1 < TRIES and timeouts < CONNECT_TIMEOUTS:
                _pause(WAIT[min(attempt, len(WAIT) - 1)], stop)
                continue
            raise _GiveUp("HSP could not be reached. Check this PC is online, then try again.") from exc
    if len(raw) > most:
        raise HspError(f"HSP's answer is {limits.over('HSP_MAX_BYTES')}. Ask for fewer days or a shorter time.")
    from rstools.fsutil import loads_json
    try:
        got = loads_json(raw.decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        raise HspError("HSP's answer could not be read. Try again in a few minutes.") from None
    if not isinstance(got, dict):
        raise HspError("HSP's answer could not be read. Try again in a few minutes.")
    return got


_OPENER: Any = None


def _quick_opener():
    """urllib's opener, but connecting within CONNECT_TIMEOUT (and then reading with the call's own timeout), so a
    network that drops everything is found out, and Stop noticed, in seconds rather than minutes."""
    global _OPENER
    if _OPENER is None:
        import http.client
        import urllib.request

        class QuickConnection(http.client.HTTPSConnection):
            def connect(self) -> None:
                final = self.timeout
                self.timeout = CONNECT_TIMEOUT if final is None else min(final, CONNECT_TIMEOUT)
                try:
                    super().connect()
                finally:
                    self.timeout = final
                self.sock.settimeout(final)

        class QuickHttps(urllib.request.HTTPSHandler):
            def https_open(self, req):
                return self.do_open(QuickConnection, req, context=getattr(self, "_context", None))
        _OPENER = urllib.request.build_opener(QuickHttps())
    return _OPENER


def _pause(seconds: float, stop: Callable[[], bool]) -> None:
    """Wait before trying again, a short step at a time so Stop (or the end of the query) is noticed."""
    end = time.monotonic() + seconds
    while not stop():
        left = end - time.monotonic()
        if left <= 0:
            return
        time.sleep(min(left, 0.25))


def _mins(hhmm: str) -> int:
    return int(hhmm[:2]) * 60 + int(hhmm[2:])


def _hm(mins: int) -> str:
    return f"{mins // 60:02d}{mins % 60:02d}"


Piece = Tuple[_dt.date, _dt.date, int, int]          # first and last date, first and last minute of departures


def _cut(piece: Piece, days: int, minutes: int) -> List[Piece]:
    """A piece cut into pieces of at most `days` days and `minutes` minutes, in order. HSP refuses a time range of
    one minute (its first time must be before its last), so a single minute left at the end goes with the piece
    before it (07:00 to 08:00 is asked as one piece, not 07:00-07:59 and 08:00-08:00)."""
    d1, d2, m1, m2 = piece
    out: List[Piece] = []
    a = d1
    while a <= d2:
        b = min(d2, a + _dt.timedelta(days=days - 1))
        t = m1
        while t <= m2:
            end = min(m2, t + minutes - 1)
            if end == m2 - 1:                         # (only m2 itself would be left)
                end = m2
            out.append((a, b, t, end))
            t = end + 1
        a = b + _dt.timedelta(days=1)
    return out


def services(key: str, frm: str, to: str, t1: str, t2: str, d1: _dt.date, d2: _dt.date, days: str,
             tocs: Sequence[str] = (), opener: Optional[Callable] = None,
             stop: Callable[[], bool] = lambda: False,
             progress: Callable[[int, int], None] = lambda n, of: None) -> List[Service]:
    """Every train between the two stations in the times and dates asked, the days it ran merged across calls.
    Asked a piece at a time (see the module's note); `progress(pieces done, pieces known)`."""
    found: dict = {}
    most_days, most_mins = CHUNK_DAYS, CHUNK_MINUTES
    todo = _cut((d1, d2, _mins(t1), _mins(t2)), most_days, most_mins)
    done = 0
    progress(done, len(todo))
    while todo:
        a, b, m1, m2 = piece = todo.pop(0)
        body: dict = {"from_loc": frm, "to_loc": to, "from_time": _hm(m1), "to_time": _hm(m2),
                      "from_date": a.isoformat(), "to_date": b.isoformat(), "days": days}
        if tocs:
            body["toc_filter"] = list(tocs)
        try:
            got = _post(key, "serviceMetrics", body, opener, stop)
        except _TooSlow:
            span_days, span_mins = (b - a).days + 1, m2 - m1 + 1
            again = [piece]
            if span_mins > LEAST_MINUTES:                 # fewer minutes first, then fewer days
                most_mins = min(most_mins, max(LEAST_MINUTES, (span_mins + 1) // 2))
                again = _cut(piece, most_days, most_mins)
            if again == [piece] and span_days > 1:        # (a lone last minute stays on: 16 minutes is not cut)
                most_days = min(most_days, (span_days + 1) // 2)
                again = _cut(piece, most_days, most_mins)
            if again == [piece]:                          # (one day and the fewest minutes: given up)
                raise
            todo = again + [p for q in todo for p in _cut(q, most_days, most_mins)]
            progress(done, done + len(todo))
            continue
        done += 1
        progress(done, done + len(todo))
        listed = got.get("Services")
        for s in listed if isinstance(listed, list) else []:
            attrs = s.get("serviceAttributesMetrics") if isinstance(s, dict) else None
            if not isinstance(attrs, dict):
                continue
            k = (str(attrs.get("origin_location", "")), str(attrs.get("destination_location", "")),
                 _hhmm(attrs.get("gbtt_ptd")), _hhmm(attrs.get("gbtt_pta")), str(attrs.get("toc_code", "")))
            svc = found.setdefault(k, Service(*k))
            rids = attrs.get("rids")
            svc.rids += [str(r) for r in (rids if isinstance(rids, list) else []) if re.fullmatch(r"\d{8,20}", str(r))]
    out = sorted(found.values(), key=lambda s: (s.ptd, s.pta, s.origin, s.destination, s.toc))
    for s in out:
        s.rids = sorted(dict.fromkeys(s.rids))
    return out


def details(key: str, rid: str, opener: Optional[Callable] = None, stop: Callable[[], bool] = lambda: False) -> Run:
    got = _post(key, "serviceDetails", {"rid": rid}, opener, stop)
    attrs = got.get("serviceAttributesDetails")
    if not isinstance(attrs, dict):
        raise HspError(f"HSP has no details of train {rid}.")
    try:
        date: Optional[_dt.date] = _dt.date.fromisoformat(str(attrs.get("date_of_service", ""))[:10])
    except ValueError:
        date = None
    locs = attrs.get("locations")
    calls = [Call(str(c.get("location", "")), _hhmm(c.get("gbtt_pta")), _hhmm(c.get("gbtt_ptd")),
                  _hhmm(c.get("actual_ta")), _hhmm(c.get("actual_td")), str(c.get("late_canc_reason") or "").strip())
             for c in (locs if isinstance(locs, list) else []) if isinstance(c, dict)]
    return Run(str(attrs.get("rid", rid)), date, str(attrs.get("toc_code", "")), calls)


@dataclass
class Details:
    """What all_details read: the runs, the RIDs HSP gave nothing for, and, when the query ended part way, the RIDs
    not read and why it ended (in words)."""
    runs: List[Run]
    missing: List[str]
    unread: List[str] = field(default_factory=list)
    ended: str = ""


def all_details(key: str, rids: Sequence[str], progress: Callable[[int, int], None] = lambda n, of: None,
                opener: Optional[Callable] = None, stop: Callable[[], bool] = lambda: False) -> Details:
    """Each RID's details, a few at a time. A failure every call would meet (_GiveUp) ends the rest at once, so going
    offline part way does not leave every RID still queued to wait out its own tries; the runs read by then are
    kept, and the rest are unread. Stop, or a failure before any run was read, raises instead."""
    import threading
    from concurrent.futures import ThreadPoolExecutor
    runs: List[Run] = []
    missing: List[str] = []
    if len(rids) > limits.get("HSP_MAX_TRAINS"):
        raise HspError(f"That is {len(rids):,} trains, more than the {limits.get('HSP_MAX_TRAINS'):,} the File limits "
                       f"allow ('{limits.label('HSP_MAX_TRAINS')}' in Settings > File limits). Ask for fewer days or a "
                       "shorter time.")
    halt = threading.Event()
    first: List[_GiveUp] = []                   # the failure that ended the rest (not the 'Stopped' it caused)

    def one(rid: str) -> Optional[Run]:
        try:
            return details(key, rid, opener, lambda: halt.is_set() or stop())
        except _GiveUp as exc:
            if not halt.is_set():
                first.append(exc)
                halt.set()
            raise
        except HspError:
            return None
    with ThreadPoolExecutor(max_workers=WORKERS) as pool:
        futures = [pool.submit(one, rid) for rid in rids]
        i = 0
        try:
            for i, fut in enumerate(futures):
                run = fut.result()
                if run is None:
                    missing.append(rids[i])
                else:
                    runs.append(run)
                progress(i + 1, len(rids))
        except BaseException as exc:
            halt.set()
            pool.shutdown(wait=True, cancel_futures=True)
            cause = first[0] if isinstance(exc, _GiveUp) and first else exc
            unread: List[str] = []
            if isinstance(cause, _GiveUp) and not stop():
                for rid, fut in zip(rids[i:], futures[i:]):           # (all done or cancelled now)
                    got = None if fut.cancelled() or fut.exception() is not None else fut.result()
                    if got is not None:
                        runs.append(got)                      # (read alongside, before the query ended)
                    elif fut.cancelled() or fut.exception() is not None:
                        unread.append(rid)
                    else:
                        missing.append(rid)
                if runs:
                    return Details(runs, missing, unread, str(cause))
            if cause is not exc:
                raise cause from None
            raise
    return Details(runs, missing)
