"""Historical Service Performance (HSP, Rail Data Marketplace P-6fc218d1, from Darwin): past passenger trains between
two stations, with their booked (public) and actual times at each call.

Two calls, each a POST of JSON with the planner's own Marketplace key in the x-apikey header (kept protected in
Settings > Live data, rstools.livefeed.account):
- serviceMetrics: every train calling at two stations (CRS codes) with a public departure between two times, on
  weekdays, Saturdays or Sundays between two dates; each with the RIDs of the days it ran.
- serviceDetails: one RID's calls: location (CRS), gbtt_ptd / gbtt_pta (booked), actual_td / actual_ta and
  late_canc_reason.
The licence lets the data be shared, but not resold as it is."""
from __future__ import annotations

import datetime as _dt
import json
import re
import time
from dataclasses import dataclass, field
from typing import Callable, Iterable, List, Optional, Sequence, Tuple

from rstools import limits

BASE = "https://api1.raildata.org.uk/1010-historical-service-performance-_hsp_1_1/"
DAY_TYPES = {"WEEKDAY": "Weekdays", "SATURDAY": "Saturdays", "SUNDAY": "Sundays"}
SOURCE = "Historical Service Performance (HSP), Rail Data Marketplace, from Darwin"
CHUNK_DAYS = 28                     # dates asked for in one serviceMetrics call (HSP limits what one call returns)
TRIES = 3                           # the service sometimes answers 502 / 503 / 504 for a moment: tried again
WAIT = (2.0, 5.0)                   # seconds before each try again
TIMEOUT = 60
WORKERS = 4                         # serviceDetails calls at once


class HspError(Exception):
    pass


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
        return "Type the times as HHMM, e.g. 0700 to 1000."
    if t2 <= t1:
        return "The last time is before the first time."
    if d2 < d1:
        return "The last date is before the first date."
    if d2 >= _dt.date.today():
        return "Choose dates before today: HSP holds trains that have run."
    if (d2 - d1).days + 1 > limits.get("HSP_MAX_DAYS"):
        return f"Choose at most {limits.get('HSP_MAX_DAYS'):,} days."
    if days not in DAY_TYPES:
        return "Choose weekdays, Saturdays or Sundays."
    return ""


def _post(key: str, call: str, body: dict, opener: Optional[Callable] = None,
          stop: Callable[[], bool] = lambda: False) -> dict:
    """The JSON answer to one call; HspError in plain words when it cannot be had."""
    import urllib.error
    import urllib.request              # (web code, loaded only when HSP is asked)
    if not key:
        raise HspError("Add your Rail Data Marketplace key for HSP in Settings > Live data.")
    data = json.dumps(body).encode("utf-8")
    req = urllib.request.Request(BASE + call, data=data, method="POST",
                                 headers={"Content-Type": "application/json", "Accept": "application/json",
                                          "x-apikey": key, "User-Agent": "TrainPlanningTools-hsp"})
    most = limits.get("HSP_MAX_BYTES")
    opener = opener or urllib.request.urlopen
    for attempt in range(TRIES):
        if stop():
            raise HspError("Stopped.")
        try:
            with opener(req, timeout=TIMEOUT) as resp:
                raw = resp.read(most + 1)
            break
        except urllib.error.HTTPError as exc:
            code = exc.code
            exc.close()
            if code in (401, 403):
                raise HspError("The Rail Data Marketplace refused the key (error "
                               f"{code}). Check the HSP key in Settings > Live data, and that you are subscribed to "
                               "HSP.") from None
            if code in (502, 503, 504, 429) and attempt + 1 < TRIES:
                time.sleep(WAIT[min(attempt, len(WAIT) - 1)])
                continue
            raise HspError(f"HSP did not answer (error {code}). It is sometimes busy: try again in a few minutes."
                           ) from None
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            if attempt + 1 < TRIES:
                time.sleep(WAIT[min(attempt, len(WAIT) - 1)])
                continue
            raise HspError("HSP could not be reached. Check this PC is online, then try again.") from exc
    else:                                                     # (every try was used)
        raise HspError("HSP did not answer. Try again in a few minutes.")
    if len(raw) > most:
        raise HspError("HSP's answer is larger than the File limits allow. Ask for fewer days or a shorter time.")
    try:
        got = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        raise HspError("HSP's answer could not be read. Try again in a few minutes.") from None
    if not isinstance(got, dict):
        raise HspError("HSP's answer could not be read. Try again in a few minutes.")
    return got


def _chunks(d1: _dt.date, d2: _dt.date) -> Iterable[Tuple[_dt.date, _dt.date]]:
    a = d1
    while a <= d2:
        b = min(d2, a + _dt.timedelta(days=CHUNK_DAYS - 1))
        yield a, b
        a = b + _dt.timedelta(days=1)


def services(key: str, frm: str, to: str, t1: str, t2: str, d1: _dt.date, d2: _dt.date, days: str,
             tocs: Sequence[str] = (), opener: Optional[Callable] = None,
             stop: Callable[[], bool] = lambda: False) -> List[Service]:
    """Every train between the two stations in the times and dates asked, the days it ran merged across calls."""
    found: dict = {}
    for a, b in _chunks(d1, d2):
        body: dict = {"from_loc": frm, "to_loc": to, "from_time": t1, "to_time": t2, "from_date": a.isoformat(),
                "to_date": b.isoformat(), "days": days}
        if tocs:
            body["toc_filter"] = list(tocs)
        got = _post(key, "serviceMetrics", body, opener, stop)
        for s in got.get("Services") or []:
            attrs = s.get("serviceAttributesMetrics") if isinstance(s, dict) else None
            if not isinstance(attrs, dict):
                continue
            k = (str(attrs.get("origin_location", "")), str(attrs.get("destination_location", "")),
                 _hhmm(attrs.get("gbtt_ptd")), _hhmm(attrs.get("gbtt_pta")), str(attrs.get("toc_code", "")))
            svc = found.setdefault(k, Service(*k))
            svc.rids += [str(r) for r in attrs.get("rids") or [] if re.fullmatch(r"\d{8,20}", str(r))]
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
    calls = [Call(str(c.get("location", "")), _hhmm(c.get("gbtt_pta")), _hhmm(c.get("gbtt_ptd")),
                  _hhmm(c.get("actual_ta")), _hhmm(c.get("actual_td")), str(c.get("late_canc_reason") or "").strip())
             for c in attrs.get("locations") or [] if isinstance(c, dict)]
    return Run(str(attrs.get("rid", rid)), date, str(attrs.get("toc_code", "")), calls)


def all_details(key: str, rids: Sequence[str], progress: Callable[[int, int], None] = lambda n, of: None,
                opener: Optional[Callable] = None, stop: Callable[[], bool] = lambda: False
                ) -> Tuple[List[Run], List[str]]:
    """Each RID's details, a few at a time: (runs, RIDs HSP gave nothing for)."""
    from concurrent.futures import ThreadPoolExecutor
    runs: List[Run] = []
    missing: List[str] = []
    if len(rids) > limits.get("HSP_MAX_TRAINS"):
        raise HspError(f"That is {len(rids):,} trains, more than the File limits allow "
                       f"({limits.get('HSP_MAX_TRAINS'):,}). Ask for fewer days or a shorter time.")

    def one(rid: str) -> Optional[Run]:
        try:
            return details(key, rid, opener, stop)
        except HspError as exc:
            if str(exc).startswith(("The Rail Data Marketplace refused", "Stopped", "HSP could not be reached")):
                raise
            return None
    with ThreadPoolExecutor(max_workers=WORKERS) as pool:
        for i, (rid, run) in enumerate(zip(rids, pool.map(one, rids)), 1):
            if run is None:
                missing.append(rid)
            else:
                runs.append(run)
            progress(i, len(rids))
    return runs, missing
