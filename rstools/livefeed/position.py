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
    has none), `way(a, b)` the run along the rails between two places (None when there is none)."""

    def __init__(self, place: Callable[[str], Optional[Point]], way: Callable[[Point, Point], Optional[List[Point]]]):
        self.place, self.way = place, way
        self.legs: Dict[Tuple[str, str], Optional[List[Point]]] = {}
        self.wanted: List[Tuple[str, str]] = []
        self._points: Dict[str, Optional[Point]] = {}

    def _at(self, tip: str) -> Optional[Point]:
        if tip not in self._points:
            self._points[tip] = self.place(tip)
        return self._points[tip]

    def warm(self, budget: float = 0.05) -> int:
        """Find the ways of legs trains have needed, for at most `budget` seconds; how many were found."""
        end, n = time.monotonic() + budget, 0
        while self.wanted and time.monotonic() < end:
            a, b = self.wanted.pop()
            if (a, b) in self.legs:
                continue
            pa, pb = self._at(a), self._at(b)
            got = self.way(pa, pb) if pa is not None and pb is not None else None
            self.legs[(a, b)] = got
            self.legs[(b, a)] = got[::-1] if got else got
            n += 1
        return n

    def _leg(self, a: str, b: str) -> List[Point]:
        pa, pb = self._at(a), self._at(b)
        if pa is None or pb is None:
            return [p for p in (pa, pb) if p is not None]
        if (a, b) in self.legs:
            got = self.legs[(a, b)]
            if got and len(got) > 1:
                return got
            return [pa, pb]
        if (a, b) not in self.wanted:
            self.wanted.append((a, b))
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
            i, c = calls[0]
            p = self._at(c.tiploc)
            assert p is not None
            return Fix(p[0], p[1], self._heading(calls, 0), True, i)
        i, c = calls[k]
        leave = c.dep if c.dep is not None else c.at
        here = self._at(c.tiploc)
        assert here is not None
        if k == len(calls) - 1 or t <= leave:                   # standing at the point (or arrived at the end)
            return Fix(here[0], here[1], self._heading(calls, k), True, i)
        j, d = calls[k + 1]
        arrive = d.arr if d.arr is not None else d.at
        span = max(arrive - leave, 1)
        f = min(max((t - leave) / span, 0.0), 1.0)
        way = self._leg(c.tiploc, d.tiploc)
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


def place_finder(net) -> Callable[[str], Optional[Point]]:
    """A timing point's place in the network's units: the plan's own, else the shipped timing points' (BPLAN), else
    the station list's."""
    from rstools.network import places as place_list
    from rstools.network import stations as station_list
    from rstools.network.model import UNIT
    gb = place_list.load()
    stations = station_list.load()

    def place(tip: str) -> Optional[Point]:
        if tip in net.places:
            return net.places[tip]
        if not net.north:
            return None
        p = gb.get(tip)
        if p is not None:
            return p.east / UNIT, (net.north - p.north) / UNIT
        s = stations.get(tip)
        return (s[1] / UNIT, (net.north - s[2]) / UNIT) if s is not None else None
    return place


def way_finder(net) -> Callable[[Point, Point], Optional[List[Point]]]:
    """The run along the shipped tracks between two places in the network's units (None when there is none)."""
    from rstools.network import model, tracks

    graph = tracks.load()
    rail = model._railway(graph, net.north) if graph.get("edges") and net.north else None

    def way(a: Point, b: Point) -> Optional[List[Point]]:
        if rail is None or a == b:
            return None
        return rail.way(a, b)
    return way
