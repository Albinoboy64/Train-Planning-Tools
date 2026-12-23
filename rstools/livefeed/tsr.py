"""Network Rail's temporary speed restrictions (the TSR feed, topic TSR_ALL_ROUTE): each restriction's place (from
one location to another), line, direction, speeds, dates and reason, as Network Rail publishes them by route group
each week (a new batch for a route group takes the place of the last one).

The JSON (as the Open Rail Data wiki shows it): {"TSRBatchMsgV1": {"TSRBatchMsg": {"routeGroup", "routeGroupCode",
"publishDate", "tsr": [{"TSRID", "RouteGroupName", "RouteCode", "TSRReference", "FromLocation", "ToLocation",
"LineName", "MileageFrom", "SubunitFrom", "MileageTo", "SubunitTo", "PassengerSpeed", "FreightSpeed",
"ValidFromDate", "ValidToDate", "Reason", "Requestor", "Comments", "Direction"}]}}}; dates in milliseconds since
1970. The reader looks for the list of restrictions wherever it is, and takes the fields it finds."""
from __future__ import annotations

import json
import threading
import time
from dataclasses import dataclass
from typing import Callable, Dict, Iterator, List, Optional, Sequence, Tuple
from rstools.plainerror import because

Point = Tuple[float, float]


@dataclass
class Restriction:
    tsr_id: str
    route: str                      # the route group ('Sussex')
    reference: str                  # Network Rail's reference ('SX/2026/123')
    start: str                      # FromLocation, as Network Rail names it
    end: str                        # ToLocation
    line: str
    direction: str
    passenger: Optional[int]        # mph
    freight: Optional[int]
    valid_from: Optional[float]     # seconds since 1970
    valid_to: Optional[float]
    reason: str = ""
    comments: str = ""

    def in_force(self, at: Optional[float] = None) -> bool:
        now = at if at is not None else time.time()
        return (self.valid_from is None or self.valid_from <= now) and (self.valid_to is None or now <= self.valid_to)

    @property
    def speed_text(self) -> str:
        a, b = self.passenger, self.freight
        if a is not None and b is not None and a != b:
            return f"{a} mph (freight {b} mph)"
        return f"{a if a is not None else b} mph" if (a is not None or b is not None) else "Speed not given"


def _num(v) -> Optional[int]:
    try:
        return int(float(str(v).strip()))
    except (TypeError, ValueError, OverflowError):
        return None


def _when(v) -> Optional[float]:
    """A time in the feed (milliseconds, or seconds) as seconds since 1970; None for one that is no date."""
    n = _num(v)
    if n is None or not 0 <= n < 10 ** 15:
        return None
    return n / 1000 if n > 10 ** 11 else float(n)


def _sound(r: "Restriction") -> bool:
    """Whether a restriction read back from a file has the values one is made with (audit 5: a date that was text
    stopped the whole layer from being drawn)."""
    texts = (r.tsr_id, r.route, r.reference, r.start, r.end, r.line, r.direction, r.reason, r.comments)
    return (all(isinstance(v, str) for v in texts)
            and all(v is None or type(v) is int for v in (r.passenger, r.freight))
            and all(v is None or type(v) in (int, float) and 0 <= v < 10 ** 12 for v in (r.valid_from, r.valid_to)))


OPEN_ENDED = 32503680000.0          # seconds (the year 3000): Network Rail writes an open-ended restriction's end as
#                                     the year 3999


def _until(v) -> Optional[float]:
    got = _when(v)
    return None if got is not None and got >= OPEN_ENDED else got


def _lists(obj) -> Iterator[list]:
    """Every list of objects with a TSRID, wherever it is in the message."""
    if isinstance(obj, list):
        if obj and all(isinstance(x, dict) for x in obj) and any("TSRID" in x for x in obj):
            yield obj
        else:
            for x in obj:
                yield from _lists(x)
    elif isinstance(obj, dict):
        for v in obj.values():
            yield from _lists(v)


def _route_of(obj) -> str:
    if isinstance(obj, dict):
        for k in ("routeGroup", "RouteGroupName", "routeGroupName"):
            if isinstance(obj.get(k), str):
                return obj[k]
        for v in obj.values():
            got = _route_of(v)
            if got:
                return got
    return ""


def parse(body: bytes) -> Tuple[str, List[Restriction]]:
    """(the batch's route group, its restrictions) from one message ('' and [] when it holds none)."""
    try:
        data = json.loads(body.decode("utf-8", "replace"))
    except (ValueError, RecursionError):
        return "", []
    route = _route_of(data)
    out: List[Restriction] = []
    for rows in _lists(data):
        for r in rows:
            out.append(Restriction(str(r.get("TSRID", "")), str(r.get("RouteGroupName") or route),
                                   str(r.get("TSRReference", "")), str(r.get("FromLocation", "")).strip(),
                                   str(r.get("ToLocation", "")).strip(), str(r.get("LineName", "")).strip(),
                                   str(r.get("Direction", "")).strip(), _num(r.get("PassengerSpeed")),
                                   _num(r.get("FreightSpeed")), _when(r.get("ValidFromDate")),
                                   _until(r.get("ValidToDate")), str(r.get("Reason", "")).strip(),
                                   str(r.get("Comments", "")).strip()))
    return route, out


class Restrictions:
    """The restrictions heard of, by route group (each new batch replaces its group's, with when it came), safe to
    read from another thread."""

    def __init__(self) -> None:
        self.by_route: Dict[str, List[Restriction]] = {}
        self.received: Dict[str, float] = {}             # when each route group's batch came (seconds since 1970)
        self._lock = threading.Lock()

    def take(self, body: bytes, at: Optional[float] = None) -> int:
        route, rows = parse(body)
        if not rows:
            return 0
        with self._lock:
            key = route or rows[0].route
            self.by_route[key] = rows
            self.received[key] = time.time() if at is None else at
        return len(rows)

    def now(self, at: Optional[float] = None) -> List[Restriction]:
        with self._lock:
            return [r for rows in self.by_route.values() for r in rows if r.in_force(at)]

    def as_data(self) -> dict:
        with self._lock:
            return {"routes": {route: [vars(r) for r in rows] for route, rows in self.by_route.items()},
                    "received": dict(self.received)}

    def save(self, path: str) -> None:
        """Kept on this PC (Network Rail publishes them weekly, so the last batches are shown at once next time)."""
        from rstools.fsutil import write_json
        write_json(path, self.as_data())

    def load(self, path: str) -> None:
        try:
            from rstools.fsutil import read_json
            data = read_json(path, "SETTINGS_MAX_BYTES", "speed restrictions file")
        except (OSError, ValueError):
            return
        self.merge(data, keep_own=True)

    def merge(self, data, keep_own: bool = False) -> List[str]:
        """Route groups from saved data (a file of this app's, or the weekly file: as_data's form, or the older
        {route: rows}): each taken where it is newer than the one held (`keep_own`: only where none is held).
        Returns the route groups taken."""
        if not isinstance(data, dict):
            return []
        got_routes, got_when = data.get("routes"), data.get("received")
        routes: dict = got_routes if isinstance(got_routes, dict) else data
        when: dict = got_when if isinstance(got_when, dict) else {}
        got: Dict[str, Tuple[List[Restriction], float]] = {}
        for route, rows in routes.items():
            if not isinstance(rows, list) or route in ("routes", "received"):
                continue
            try:
                kept = [x for x in (Restriction(**r) for r in rows if isinstance(r, dict)) if _sound(x)]
                at = float(when.get(route, 0.0) or 0.0)
            except (TypeError, ValueError):
                continue
            got[str(route)] = (kept, at)
        taken: List[str] = []
        with self._lock:
            for route, (rows, at) in got.items():
                held = route in self.by_route
                if (keep_own and held) or (held and at <= self.received.get(route, 0.0)):
                    continue
                self.by_route[route], self.received[route] = rows, at
                taken.append(route)
        return taken


STALE_AFTER = 7 * 86400            # seconds: a route group's batch older than a week is said to be old


def coverage_note(received: Dict[str, float], at: Optional[float] = None) -> str:
    """Live's note on the restrictions held (stage 12 of the plan to 5.0): which route groups they cover, as a
    planner cannot tell from the map that a route group is missing, and which batches are over a week old (or of
    a date not known, kept by an older version). '' with none held."""
    if not received:
        return ""
    from rstools.naming import plural
    now = time.time() if at is None else at
    names = sorted(received)
    said = (f"Note: speed restrictions are held for {names[0]} only" if len(names) == 1 else
            f"Note: speed restrictions are held for {plural(len(names), 'route group')} ({_listed(names)})")
    said += "; other route groups' are not shown."
    old = [n for n in names if received[n] and now - received[n] > STALE_AFTER]
    unknown = [n for n in names if not received[n]]
    if old:
        when = min(received[n] for n in old)
        said += (f" Those for {_listed(old)} are over a week old (received "
                 f"{time.strftime('%d %b', time.localtime(when)).lstrip('0')}).")
    if unknown:
        said += f" Those for {_listed(unknown)} have no date (kept by an older version)."
    return said


def _listed(names: Sequence[str]) -> str:
    """Names in words: 'A and B', 'A, B and C', or with semicolons where a name has 'and' in it."""
    names = list(names)
    if len(names) == 1:
        return names[0]
    if any(" and " in n for n in names):
        return "; ".join(names)
    return ", ".join(names[:-1]) + " and " + names[-1]


WEEKLY_URL = "https://github.com/Albinoboy64/Train-Planning-Tools/releases/download/tsr-weekly/tsr.json"
WEEKLY_EVERY = 6 * 3600             # seconds: the weekly file is looked for again after this


def fetch_weekly(into: Restrictions, url: str = WEEKLY_URL, limit: str = "SETTINGS_MAX_BYTES") -> List[str]:
    """The week's restrictions as the project's GitHub job heard them at 06:00 on Friday (the tsr-weekly release's
    file, made by packaging/tsr_weekly.py), merged into `into`: the route groups taken (newer than those held).
    None taken while there is no such file yet (the job has not run: error 404). Raises OSError when it cannot be
    fetched. Nothing of the planner's is sent: a plain request for a public file."""
    import http.client
    import urllib.error
    import urllib.request              # (web code, loaded only when Live looks for the weekly file)
    from rstools import limits
    most = limits.get(limit)
    req = urllib.request.Request(url, headers={"User-Agent": "TrainPlanningTools-live"})
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            body = resp.read(most + 1)
    except urllib.error.HTTPError as exc:
        code = exc.code
        exc.close()
        if code == 404:                    # (no weekly file yet: nothing wrong to note in the error log)
            return []
        raise OSError(f"the weekly speed restrictions could not be fetched (HTTP {code})") from None
    except (urllib.error.URLError, ValueError, http.client.HTTPException) as exc:
        # (HTTPException: an answer cut off part way, IncompleteRead, which is not an OSError)
        raise OSError(f"the weekly speed restrictions could not be fetched ({because(exc)})") from None
    if len(body) > most:
        raise OSError(f"the weekly speed restrictions file is {limits.over(limit)}")
    try:
        data = json.loads(body.decode("utf-8"))
    except (ValueError, RecursionError):
        raise OSError("the weekly speed restrictions file could not be read") from None
    return into.merge(data)


def collect(login: str, passcode: str, until: float, quiet: float = 900.0, host: str = "", port: int = 0,
            tls: bool = False, tick: float = 5.0, say: Callable[[str], None] = lambda s: None) -> Restrictions:
    """Listen to the TSR topic alone until `until` (seconds since 1970), or until `quiet` seconds have passed with
    no new batch once one has come; the batches heard. Used by the weekly GitHub job (packaging/tsr_weekly.py), so
    the app has them even when no PC was connected at 06:00 on Friday."""
    from rstools.livefeed import stomp
    got = Restrictions()
    last = [0.0]

    def heard(topic: str, body: bytes) -> None:
        if topic == "TSR_ALL_ROUTE" and got.take(body):
            last[0] = time.time()
            say(f"batch received: {', '.join(sorted(got.by_route))}")
    client = stomp.Client(login, passcode, ["TSR_ALL_ROUTE"], heard, say, host=host, port=port, tls=tls)
    client.start()
    try:
        while True:
            now = time.time()
            if now >= until or (last[0] and now - last[0] >= quiet):
                break
            time.sleep(min(tick, max(0.05, until - now)))
    finally:
        client.stop()
    return got


@dataclass
class Placed:
    restriction: Restriction
    way: List[Point]                # along the rails from its start to its end (network units)


def place_names(net) -> Callable[[str], Optional[str]]:
    """A location's name as the TSR feed writes it ('Three Bridges', 'Haywards Heath Stn') to a TIPLOC: the plan's
    names, the stations' and Network Rail's timing points' (BPLAN); None when none matches."""
    from rstools.network import places as place_list
    from rstools.network import stations as station_list
    from rstools.network.model import _norm
    index: Dict[str, str] = {}
    for tip, p in place_list.load().items():
        index.setdefault(_norm(p.name), tip)
    for tip, (name, _e, _n) in station_list.load().items():
        index[_norm(name)] = tip
    for tip, name in net.names.items():
        index[_norm(name)] = tip
    plain = {"stn": "", "station": "", "jn": "junction", "jcn": "junction"}

    def find(name: str) -> Optional[str]:
        want = _norm(name)
        if want in index:
            return index[want]
        words = [plain.get(w, w) for w in want.split()]
        again = " ".join(w for w in words if w)
        if again in index:
            return index[again]
        short = " ".join(w for w in want.split() if w not in plain)
        return index.get(short)
    return find


def placed(net, rows: Sequence[Restriction], place: Callable[[str], Optional[Point]],
           way: Callable[[Point, Point], Optional[List[Point]]],
           names: Optional[Callable[[str], Optional[str]]] = None) -> Tuple[List[Placed], int]:
    """(the restrictions whose two ends are places on the network, along the rails between them; how many could
    not be placed)."""
    names = names or place_names(net)
    out: List[Placed] = []
    lost = 0
    for r in rows:
        a, b = names(r.start), names(r.end) if r.end else None
        pa = place(a) if a else None
        pb = place(b) if b else pa
        if pa is None or pb is None:
            lost += 1
            continue
        got = way(pa, pb) if pa != pb else None
        out.append(Placed(r, got if got and len(got) > 1 else [pa, pb]))
    return out, lost


def card(r: Restriction) -> List[Tuple[str, str]]:
    """A restriction's hover card: (text, kind) rows."""
    rows: List[Tuple[str, str]] = [(f"Speed restriction {r.speed_text}", "title")]
    rows.append((f"{r.start} to {r.end}" if r.end and r.end != r.start else r.start, ""))
    if r.line or r.direction:
        rows.append(((f"{r.line} line" if r.line else "") + (f", {r.direction}" if r.direction else ""), ""))
    if r.valid_from or r.valid_to:
        f = time.strftime("%d %b %Y", time.localtime(r.valid_from)) if r.valid_from else "?"
        t = time.strftime("%d %b %Y", time.localtime(r.valid_to)) if r.valid_to else "further notice"
        rows.append((f"From {f} to {t}", ""))
    if r.reason:
        rows.append((f"Reason: {r.reason}", ""))
    if r.reference:
        rows.append((f"Network Rail reference {r.reference}", ""))
    return rows
