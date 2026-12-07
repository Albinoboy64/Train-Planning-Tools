"""Where each live train is now, between reports: along its timetabled way (rstools.livefeed.schedule) at the time
it would be there given how late it is, along the rails from timing point to timing point. A leg's way along the
rails is found once and shared by every train on it; until it is found (a few each time the map is drawn, so the
window never waits) the train goes straight between the two points."""
from __future__ import annotations

import bisect
import math
import time
from dataclasses import dataclass
from typing import Callable, Dict, List, Optional, Sequence, Tuple

from rstools.livefeed.schedule import Plan

Point = Tuple[float, float]
Spot = Tuple[str, str, str, str, str]           # (TIPLOC, platform, line, the timing point before, the one after)
TrackFinder = Callable[[str, str, str, str, str], Optional[Point]]
AFTER_END = 120                     # seconds a train is still shown at its destination after it is due there
BEFORE_START = 300                  # ... and at its origin before it is due to leave


@dataclass
class Fix:
    x: float
    y: float
    heading: float                  # radians, the way it is going (screen y down)
    standing: bool
    call: int                       # the plan's call it is at or last passed


class Positioner:
    """The day's trains' ways, in the network's units: `place(tiploc)` gives a timing point's place (None when it
    has none), `way(a, b)` the run along the rails between two places (None when there is none; `way(a, b, True)`
    keeps to the very tracks a and b are on), and `track(tiploc, platform, line, before, after)` the point on the
    train's booked platform or line there (None when it is not known: the timing point's place is used)."""

    def __init__(self, place: Callable[[str], Optional[Point]], way: Callable[..., Optional[List[Point]]],
                 track: Optional[TrackFinder] = None):
        self.place, self.way, self.track = place, way, track
        self.legs: Dict[Tuple[Point, Point, bool], Optional[List[Point]]] = {}
        self.wanted: List[Tuple[Point, Point, bool]] = []
        self.spots: Dict[Spot, Optional[Point]] = {}
        self.wanted_spots: List[Spot] = []
        self._asked: set = set()
        self._points: Dict[str, Optional[Point]] = {}

    def _at(self, tip: str) -> Optional[Point]:
        if tip not in self._points:
            self._points[tip] = self.place(tip)
        return self._points[tip]

    def warm(self, budget: float = 0.05) -> int:
        """Find the booked tracks and the ways of legs trains have needed, for at most `budget` seconds; how many
        were found."""
        end, n = time.monotonic() + budget, 0
        while self.wanted_spots and time.monotonic() < end:
            key = self.wanted_spots.pop()
            self._asked.discard(key)
            if key not in self.spots and self.track is not None:
                self.spots[key] = self.track(*key)
                n += 1
        while self.wanted and time.monotonic() < end:
            pa, pb, exact = self.wanted.pop()
            self._asked.discard((pa, pb, exact))
            if (pa, pb, exact) in self.legs:
                continue
            got = self.way(pa, pb, True) if exact else self.way(pa, pb)
            self.legs[(pa, pb, exact)] = got
            self.legs[(pb, pa, exact)] = got[::-1] if got else got
            n += 1
        return n

    def _ask(self, queue: list, key) -> None:
        if key not in self._asked:
            self._asked.add(key)
            queue.append(key)

    def _spot(self, calls, k: int) -> Tuple[Point, Optional[bool]]:
        """Where the train is at the k-th placed call: on its booked track (and True) when that is found, else at
        the timing point's place (and False; None while its track is still to be looked for)."""
        c = calls[k][1]
        here = self._at(c.tiploc)
        assert here is not None
        if self.track is None or not (c.platform or c.line):
            return here, False
        key = (c.tiploc, c.platform, c.line, calls[k - 1][1].tiploc if k > 0 else "",
               calls[k + 1][1].tiploc if k + 1 < len(calls) else "")
        if key in self.spots:
            got = self.spots[key]
            return (got, True) if got is not None else (here, False)
        self._ask(self.wanted_spots, key)
        return here, None

    def _leg(self, pa: Point, pb: Point, exact: Optional[bool]) -> List[Point]:
        """The way from pa to pb (straight until it is found; not looked for while an end's track is not known)."""
        if exact is None:
            return [pa, pb]
        if (pa, pb, exact) in self.legs:
            got = self.legs[(pa, pb, exact)]
            return got if got and len(got) > 1 else [pa, pb]
        if pa != pb:
            self._ask(self.wanted, (pa, pb, exact))
        return [pa, pb]

    def fix(self, plan: Plan, t: float) -> Optional[Fix]:
        """Where the train is at timetable time t (seconds from midnight), None before it starts or after it ends
        (by more than BEFORE_START / AFTER_END) or when none of its points has a place."""
        calls = [(i, c) for i, c in enumerate(plan.calls) if self._at(c.tiploc) is not None]
        if not calls or t < calls[0][1].at - BEFORE_START or t > calls[-1][1].at + AFTER_END:
            return None
        times = [c.arr if c.arr is not None else c.at for _i, c in calls]
        k = bisect.bisect_right(times, t) - 1
        if k < 0:
            p, _exact = self._spot(calls, 0)
            return Fix(p[0], p[1], self._heading(calls, 0), True, calls[0][0])
        i, c = calls[k]
        leave = c.dep if c.dep is not None else c.at
        here, on_track = self._spot(calls, k)
        if k == len(calls) - 1 or t <= leave:                   # standing at the point (or arrived at the end)
            return Fix(here[0], here[1], self._heading(calls, k), True, i)
        j, d = calls[k + 1]
        arrive = d.arr if d.arr is not None else d.at
        span = max(arrive - leave, 1)
        f = min(max((t - leave) / span, 0.0), 1.0)
        there, on_track_too = self._spot(calls, k + 1)
        both = None if on_track is None or on_track_too is None else on_track and on_track_too
        way = self._leg(here, there, both)
        x, y, h = _along(way, f)
        return Fix(x, y, h, False, i)

    def _heading(self, calls, k: int) -> float:
        a = self._at(calls[max(k - 1, 0)][1].tiploc) if k == len(calls) - 1 else self._at(calls[k][1].tiploc)
        b = self._at(calls[k][1].tiploc) if k == len(calls) - 1 else self._at(calls[k + 1][1].tiploc)
        if a is None or b is None or a == b:
            return 0.0
        return math.atan2(b[1] - a[1], b[0] - a[0])


def _along(way: Sequence[Point], f: float) -> Tuple[float, float, float]:
    """The point a fraction f of the way along a line, and the line's heading there."""
    if len(way) < 2:
        p = way[0] if way else (0.0, 0.0)
        return p[0], p[1], 0.0
    lengths = [math.dist(p, q) for p, q in zip(way, way[1:])]
    total = sum(lengths) or 1.0
    want, gone = f * total, 0.0
    for (p, q), d in zip(zip(way, way[1:]), lengths):
        if gone + d >= want or d == 0 and gone >= want:
            g = (want - gone) / d if d else 0.0
            return p[0] + (q[0] - p[0]) * g, p[1] + (q[1] - p[1]) * g, math.atan2(q[1] - p[1], q[0] - p[0])
        gone += d
    p, q = way[-2], way[-1]
    return q[0], q[1], math.atan2(q[1] - p[1], q[0] - p[0])


def place_finder(net, bad: Optional[set] = None) -> Callable[[str], Optional[Point]]:
    """A timing point's place in the network's units: the plan's own, else the station list's, else the shipped
    timing points' (BPLAN); none for one in `bad` (placed wrongly)."""
    from rstools.network import places as place_list
    from rstools.network import stations as station_list
    from rstools.network.model import UNIT
    gb = place_list.load()
    stations = station_list.load()

    def place(tip: str) -> Optional[Point]:
        if bad and tip in bad and tip not in net.places:
            return None
        if tip in net.places:
            return net.places[tip]
        if not net.north:
            return None
        s = stations.get(tip)                            # (the station list's places are the surer)
        if s is not None:
            return s[1] / UNIT, (net.north - s[2]) / UNIT
        p = gb.get(tip)
        return (p.east / UNIT, (net.north - p.north) / UNIT) if p is not None else None
    return place


def way_finder(net) -> Callable[..., Optional[List[Point]]]:
    """The run along the shipped tracks between two places in the network's units (None when there is none); with
    `exact`, from the very track the first is on to the very track the second is on."""
    from rstools.network import model, tracks

    graph = tracks.load()
    rail = model._railway(graph, net.north) if graph.get("edges") and net.north else None

    def way(a: Point, b: Point, exact: bool = False) -> Optional[List[Point]]:
        if rail is None or a == b:
            return None
        return rail.way(a, b, exact=exact)
    return way


ACROSS_EDGE = 0.1                   # network units (10 m) looked across past the outer tracks of a timing point ...
ACROSS_EACH = 0.08                  # ... and this much (8 m) for each track TPS has there
ACROSS_GAP = 0.2                    # tracks further apart than this (20 m) are not of the same railway


def track_finder(net) -> Optional[TrackFinder]:
    """The point on a train's booked platform or line at a timing point, in the network's units: how far across the
    railway that track is (rstools.network.tps, from Network Rail's TPS), taken that far across the shipped tracks
    at the timing point, looking the way the train runs (from the timing point before to the one after). None when
    TPS or the tracks are not shipped."""
    from rstools.network import model, tps, tracks

    data = tps.load()
    graph = tracks.load()
    if not data or not graph.get("edges") or not net.north:
        return None
    rail = model._railway(graph, net.north)
    place = place_finder(net)

    def track(tip: str, platform: str, line: str, before: str, after: str) -> Optional[Point]:
        got = tps.booked(tip, platform, line, before, after, data)
        p = place(tip)
        if got is None or p is None:
            return None
        frac, count = got
        a, b = (place(before) if before else None), (place(after) if after else None)
        near = rail.locate(p)
        if near is None:
            return None
        k, s, q, _d = near
        frm, to = a or q, b or q                        # which way it runs: from the point before to the one after
        go = (to[0] - frm[0], to[1] - frm[1])
        if go == (0.0, 0.0):
            return None
        hx, hy = rail.heading(k, s)
        if hx * go[0] + hy * go[1] < 0:
            hx, hy = -hx, -hy
        lines = rail.across(q, (hx, hy), ACROSS_EDGE + ACROSS_EACH * count)
        lines = _railway_at(lines, q)
        return lines[round(frac * (len(lines) - 1))] if lines else None
    return track


def _railway_at(lines: List[Point], q: Point) -> List[Point]:
    """The tracks across that are of the railway q is on: the run of them, each within ACROSS_GAP of the next,
    that holds the one nearest q."""
    if not lines:
        return []
    mine = min(range(len(lines)), key=lambda i: math.dist(lines[i], q))
    lo = hi = mine
    while lo > 0 and math.dist(lines[lo - 1], lines[lo]) <= ACROSS_GAP:
        lo -= 1
    while hi + 1 < len(lines) and math.dist(lines[hi], lines[hi + 1]) <= ACROSS_GAP:
        hi += 1
    return lines[lo:hi + 1]
