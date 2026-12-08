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
    except (TypeError, ValueError):
        return None


def _when(v) -> Optional[float]:
    n = _num(v)
    return n / 1000 if n is not None and n > 10 ** 11 else (float(n) if n is not None else None)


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
    except ValueError:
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
    """The restrictions heard of, by route group (each new batch replaces its group's), safe to read from another
    thread."""

    def __init__(self) -> None:
        self.by_route: Dict[str, List[Restriction]] = {}
        self._lock = threading.Lock()

    def take(self, body: bytes) -> int:
        route, rows = parse(body)
        if not rows:
            return 0
        with self._lock:
            self.by_route[route or rows[0].route] = rows
        return len(rows)

    def now(self, at: Optional[float] = None) -> List[Restriction]:
        with self._lock:
            return [r for rows in self.by_route.values() for r in rows if r.in_force(at)]

    def save(self, path: str) -> None:
        """Kept on this PC (Network Rail publishes them weekly, so the last batches are shown at once next time)."""
        from rstools.fsutil import write_json
        with self._lock:
            data = {route: [vars(r) for r in rows] for route, rows in self.by_route.items()}
        write_json(path, data)

    def load(self, path: str) -> None:
        try:
            from rstools.fsutil import read_json
            data = read_json(path, "SETTINGS_MAX_BYTES", "speed restrictions file")
        except (OSError, ValueError):
            return
        got: Dict[str, List[Restriction]] = {}
        for route, rows in (data.items() if isinstance(data, dict) else ()):
            try:
                got[str(route)] = [Restriction(**r) for r in rows if isinstance(r, dict)]
            except TypeError:
                continue
        with self._lock:
            for route, rows in got.items():
                self.by_route.setdefault(route, rows)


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


def card(r: Restriction, at: Optional[float] = None) -> List[Tuple[str, str]]:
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
