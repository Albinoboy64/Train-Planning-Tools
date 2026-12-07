"""Live trains on the maps: where each is drawn on the network (at its place, from the shipped station list when the
plan does not use that place; trains at one place set round it so they do not pile up), which of the plan's trains it
is, its colour by lateness, the words of its hover card, and its signal on a track diagram page (berths are named
after their signals: berth 1069 is signal TVS1069)."""
from __future__ import annotations

import math
import time
from dataclasses import dataclass
from typing import Callable, Dict, List, Optional, Sequence, Tuple

from rstools.livefeed.model import LiveTrain, lateness_band

Point = Tuple[float, float]

LATE_COLOURS = ("#2E8B57", "#E0902F", "#C0392B", "#3F7CB8")    # on time (or not known), up to 5 late, more, early
SPREAD = 1.2                        # network units (120 m) between live trains set round one place
NEAR_PLAN = 15 * 60                 # seconds: the plan's train with this headcode, running within this of now


@dataclass
class LiveSpot:
    x: float
    y: float
    train: LiveTrain
    planned: Optional[int]          # the plan's route (net.routes index) with this headcode, running now


def colour(late: Optional[int]) -> str:
    return LATE_COLOURS[lateness_band(late)]


def late_text(late: Optional[int]) -> str:
    from rstools.naming import plural
    if late is None:
        return "Lateness not known yet"
    if late == 0:
        return "On time"
    return f"{plural(abs(late), 'minute')} {'late' if late > 0 else 'early'}"


def place_of(net, tip: str, stations: Optional[Dict[str, Tuple[str, float, float]]] = None) -> Optional[Point]:
    """A TIPLOC's place on the network: the plan's own, else the shipped station list's (None: not known)."""
    if not tip:
        return None
    if tip in net.places:
        return net.places[tip]
    if stations is None:
        from rstools.network import stations as station_list
        stations = station_list.load()
    got = stations.get(tip)
    if got is None or not net.north:
        return None
    from rstools.network.model import UNIT
    return got[1] / UNIT, (net.north - got[2]) / UNIT


def planned_index(net, headcode: str, t: float) -> Optional[int]:
    """The plan's train with this headcode running nearest the time t (seconds from midnight), if any."""
    best, best_gap = None, NEAR_PLAN + 1.0
    for i, r in enumerate(net.routes):
        if getattr(r, "headcode", "") != headcode:
            continue
        gap = 0.0 if r.start <= t <= r.end else min(abs(t - r.start), abs(t - r.end))
        if gap < best_gap:
            best, best_gap = i, gap
    return best


def spots(net, trains: Sequence[LiveTrain], t: float,
          stations: Optional[Dict[str, Tuple[str, float, float]]] = None) -> List[LiveSpot]:
    """Where each live train is drawn (a train whose place is not known is left out)."""
    at: Dict[str, List[LiveTrain]] = {}
    for tr in sorted(trains, key=lambda x: x.headcode):
        if tr.tiploc:
            at.setdefault(tr.tiploc, []).append(tr)
    out: List[LiveSpot] = []
    for tip, here in at.items():
        p = place_of(net, tip, stations)
        if p is None:
            continue
        for n, tr in enumerate(here):
            if n == 0:
                x, y = p
            else:                                         # (a ring round the place, then a wider one)
                ring, k = divmod(n - 1, 6)
                a = k * math.pi / 3 + ring * math.pi / 6
                x, y = p[0] + SPREAD * (ring + 1) * math.cos(a), p[1] + SPREAD * (ring + 1) * math.sin(a)
            out.append(LiveSpot(x, y, tr, planned_index(net, tr.headcode, t)))
    return out


def at_point(found: Sequence[LiveSpot], point: Point, reach: float) -> Optional[LiveSpot]:
    best, best_d = None, reach
    for s in found:
        d = math.hypot(s.x - point[0], s.y - point[1])
        if d <= best_d:
            best, best_d = s, d
    return best


def card(spot: LiveSpot, net, names: Callable[[str], str] = lambda s: s,
         clock: Callable[[int], str] = str) -> List[Tuple[str, str]]:
    """The hover card of a live train: (text, kind) rows, kind 'title' or ''."""
    tr = spot.train
    rows: List[Tuple[str, str]] = [(f"{tr.headcode} (live)", "title")]
    place = names(tr.tiploc) if tr.tiploc else ""
    verb = {"arrival": "Arrived at", "departure": "Left", "pass": "Passed"}.get(tr.event, "At")
    if place:
        rows.append((f"{verb} {place}" + (f", platform {tr.platform}" if tr.platform else ""), ""))
    if tr.berth:
        rows.append((f"Berth {tr.area} {tr.berth}", ""))
    rows.append((late_text(tr.late), ""))
    heard = time.localtime(tr.seen)
    rows.append((f"Last heard of at {heard.tm_hour:02d}:{heard.tm_min:02d}", ""))
    if spot.planned is not None:
        r = net.routes[spot.planned]
        pts = r.points
        if pts:
            rows.append((f"Planned: {pts[0].name} {clock(r.start)} to {pts[-1].name} {clock(r.end)}", ""))
    return rows


def berth_signal(index: Dict, area: str, berth: str):
    """The signal on a track diagram page a berth is named after (rstools.trackmap.signs.Sign), or None; `index` is
    the page's signs.signal_index."""
    berth = (berth or "").strip().upper()
    if not berth or berth[-1] not in "0123456789":
        return None
    short = berth.lstrip("0")
    for want in (berth, short, (area or "").upper() + short):
        if want and want in index:
            return index[want]
    return None


def now_on_the_day(at: Optional[float] = None) -> Tuple[int, int]:
    """(seconds since this PC's midnight, weekday with Monday 0): where the map's clock goes for Live."""
    lt = time.localtime(at if at is not None else time.time())
    return lt.tm_hour * 3600 + lt.tm_min * 60 + lt.tm_sec, lt.tm_wday
