"""Where each live train is now, between reports: along its timetabled way (rstools.livefeed.schedule) at the time
it would be there given how late it is, along the rails from timing point to timing point. A leg's way along the
rails is found once and shared by every train on it; until it is found (a few each time the map is drawn, so the
window never waits) the train goes straight between the two points."""
from __future__ import annotations

import bisect
import os
import math
import time
from dataclasses import dataclass
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

from rstools.livefeed.schedule import Plan
from rstools.network import motion, paths, tps
from rstools.network.model import UNIT as _UNIT

Point = Tuple[float, float]
Spot = Tuple[str, str, str, str, str]           # (TIPLOC, platform, line, the timing point before, the one after)
TrackFinder = Callable[[str, str, str, str, str], Optional[Point]]
LegFinder = Callable[[Spot, Spot, Point, Point], Optional[List[Point]]]
AFTER_END = 120                     # seconds a train is still shown at its destination after it is due there
PLACED_KEPT = 30000                 # timetables' placed calls kept worked out (let go all at once past this)
BEFORE_START = 300                  # ... and at its origin before it is due to leave


@dataclass
class Fix:
    x: float
    y: float
    heading: float                  # radians, the way it is going (screen y down)
    standing: bool
    call: int                       # the plan's call it is at or last passed
    way_key: Optional[tuple] = None  # running: ('leg', from, to, call) ...
    way: Optional[List[Tuple[float, float]]] = None   # ... the way along the rails between the two ...
    gone: float = 0.0               # ... and how far along it (network units; for rstools.livefeed.motion)


class Positioner:
    """The day's trains' ways, in the network's units: `place(tiploc)` gives a timing point's place (None when it
    has none), `way(a, b)` the run along the rails between two places (None when there is none; `way(a, b, True)`
    keeps to the very tracks a and b are on), `track(tiploc, platform, line, before, after)` the point on the
    train's booked platform or line there (None when it is not known: the timing point's place is used), and
    `leg(spot_a, spot_b, a, b)` the run between two booked tracks along the line the train is booked on (None: the
    run from a to b keeping to their tracks is used), and `snap(point)` the nearest point on a track (None: none
    near). A train that would be drawn off the rails is put on the nearest track (on_rails): one on a leg whose way
    is still being looked for or was not found (drawn straight), at either end of a leg, or standing at a timing
    point whose place is not on a track."""

    def __init__(self, place: Callable[[str], Optional[Point]], way: Callable[..., Optional[List[Point]]],
                 track: Optional[TrackFinder] = None, leg: Optional[LegFinder] = None,
                 snap: Optional[Callable[[Point], Optional[Point]]] = None):
        self.place, self.way, self.track, self.leg, self.snap = place, way, track, leg, snap
        self._snapped: Dict[Point, Point] = {}          # (the places trains stand at, put on their tracks once)
        self.legs: Dict[Tuple[Point, Point, bool], Optional[List[Point]]] = {}
        self.wanted: List[Tuple[Point, Point, bool, Optional[Spot], Optional[Spot]]] = []
        self.spots: Dict[Spot, Optional[Point]] = {}
        self.wanted_spots: List[Spot] = []
        self._asked: set = set()
        self._points: Dict[str, Optional[Point]] = {}
        self._placed: Dict[int, Tuple[Plan, list, List[int]]] = {}  # id(plan) -> (plan, its placed calls, their times)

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
                time.sleep(0)                            # (the window's thread may run now: it waits for Python's
                #                                          lock while this helper thread works)
        while self.wanted and time.monotonic() < end:
            pa, pb, exact, ka, kb = self.wanted.pop()
            self._asked.discard((pa, pb, exact))
            if (pa, pb, exact) in self.legs:
                continue
            got = self.leg(ka, kb, pa, pb) if exact and self.leg is not None and ka and kb else None
            if got is None:
                got = self.way(pa, pb, True) if exact else self.way(pa, pb)
            if got is None and exact:                    # (not from its very tracks: from the lines by them)
                got = self.way(pa, pb)
            got = unspurred(got) if got else got
            self.legs[(pa, pb, exact)] = got
            self.legs[(pb, pa, exact)] = got[::-1] if got else got
            n += 1
            time.sleep(0)
        return n

    def _ask(self, queue: list, key, item=None) -> None:
        if key not in self._asked:
            self._asked.add(key)
            queue.append(key if item is None else item)

    def _spot(self, calls, k: int, arriving: bool = False) -> Tuple[Point, Optional[bool], Optional[Spot]]:
        """Where the train is at the k-th placed call: on its booked track (and True, and what it was looked for
        by) when that is found, else at the timing point's place (and False; None while its track is still to be
        looked for). Arriving, the line is the one it arrives by (the timetable's path) where that is given."""
        c = calls[k][1]
        here = self._at(c.tiploc)
        assert here is not None
        if self.track is None:
            return here, False, None
        line = (c.path or c.line) if arriving else c.line
        key = (c.tiploc, c.platform, line, calls[k - 1][1].tiploc if k > 0 else "",
               calls[k + 1][1].tiploc if k + 1 < len(calls) else "")
        if key in self.spots:
            got = self.spots[key]
            return (got, True, key) if got is not None else (here, False, None)
        self._ask(self.wanted_spots, key)
        return here, None, None

    def _leg(self, pa: Point, pb: Point, exact: Optional[bool], ka: Optional[Spot] = None,
             kb: Optional[Spot] = None) -> List[Point]:
        """The way from pa to pb (straight until it is found; not looked for while an end's track is not known)."""
        if exact is None:
            return [pa, pb]
        if (pa, pb, exact) in self.legs:
            got = self.legs[(pa, pb, exact)]
            return got if got and len(got) > 1 else [pa, pb]
        if pa != pb:
            self._ask(self.wanted, (pa, pb, exact), (pa, pb, exact, ka, kb))
        return [pa, pb]

    def fix(self, plan: Plan, t: float) -> Optional[Fix]:
        """Where the train is at timetable time t (seconds from midnight), None before it starts or after it ends
        (by more than BEFORE_START / AFTER_END) or when none of its points has a place."""
        got = self._placed.get(id(plan))
        if got is None or got[0] is not plan:           # (worked out once a timetable: every train, every frame)
            calls = [(i, c) for i, c in enumerate(plan.calls) if self._at(c.tiploc) is not None]
            times = [c.arr if c.arr is not None else c.at for _i, c in calls]
            if len(self._placed) >= PLACED_KEPT:
                self._placed.clear()
            got = self._placed[id(plan)] = (plan, calls, times)
        _plan, calls, times = got
        if not calls or t < calls[0][1].at - BEFORE_START or t > calls[-1][1].at + AFTER_END:
            return None
        k = bisect.bisect_right(times, t) - 1
        if k < 0:
            p, exact, _key = self._spot(calls, 0)
            p = p if exact else self._standing_on_rails(p)
            return Fix(p[0], p[1], self._heading(calls, 0), True, calls[0][0])
        i, c = calls[k]
        leave = c.dep if c.dep is not None else c.at
        here, on_track, ka = self._spot(calls, k)
        if k == len(calls) - 1 or t <= leave:                   # standing at the point (or arrived at the end)
            p = here if on_track else self._standing_on_rails(here)
            return Fix(p[0], p[1], self._heading(calls, k), True, i)
        j, d = calls[k + 1]
        arrive = d.arr if d.arr is not None else d.at
        span = max(arrive - leave, 1)
        f = min(max((t - leave) / span, 0.0), 1.0)
        there, on_track_too, kb = self._spot(calls, k + 1, arriving=True)
        both = None if on_track is None or on_track_too is None else on_track and on_track_too
        way = self._leg(here, there, both, ka, kb)
        metres = sum(math.dist(p, q) for p, q in zip(way, way[1:])) * _UNIT
        f = motion.gone(f, span, c.passes is None, d.passes is None, metres)    # (it picks up speed from a stop
        x, y, h = _along(way, f)                                                #  and slows into one)
        total = metres / _UNIT
        if self.snap is not None and len(way) > 1:
            straight = len(way) == 2 and way[0] == here and way[-1] == there     # (its way not known: drawn straight)
            ends = [math.dist(way[0], way[1]), math.dist(way[-2], way[-1])]      # (a leg's ends may be joined to
            ends = [e if e <= SNAP_REACH else 0.0 for e in ends]                 # the track by a short straight
            if straight or f * total <= ends[0] or f * total >= total - ends[1]:  # piece)
                on = self.snap((x, y))
                if on is not None and math.dist(on, (x, y)) > ON_RAILS:
                    return Fix(on[0], on[1], h, False, i)        # (not along the way: the Mover goes point to point)
                if on is None and straight and (both is None or (here, there, both) not in self.legs):
                    p = here if on_track else self._standing_on_rails(here)    # (far from the rails while its way
                    return Fix(p[0], p[1], h, False, i)                         # is looked for: where it set off)
        return Fix(x, y, h, False, i, ("leg", c.tiploc, d.tiploc, i), way, f * total)

    def near_route(self, plan: Plan, p: Point, reach: float) -> bool:
        """Whether p is within `reach` of the train's booked journey: of a straight line between two of its timing
        points one after the other (the railway keeps near those lines between points a few kilometres apart)."""
        pts = [q for c in plan.calls if (q := self._at(c.tiploc)) is not None]
        if len(pts) == 1:
            return math.dist(pts[0], p) <= reach
        for a, b in zip(pts, pts[1:]):
            dx, dy = b[0] - a[0], b[1] - a[1]
            n = dx * dx + dy * dy
            f = 0.0 if n <= 0 else min(max(((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / n, 0.0), 1.0)
            if math.dist(p, (a[0] + dx * f, a[1] + dy * f)) <= reach:
                return True
        return False

    def on_rails(self, p: Point) -> Point:
        """A place a train stands at, on the nearest track (worked out once for each place)."""
        return self._standing_on_rails(p)

    def _standing_on_rails(self, p: Point) -> Point:
        """A place a train stands at, on the nearest track (worked out once for each place)."""
        if self.snap is None:
            return p
        got = self._snapped.get(p)
        if got is None:
            near = self.snap(p)
            if len(self._snapped) > PLACED_KEPT:
                self._snapped.clear()
            got = self._snapped[p] = near if near is not None else p
        return got

    def _heading(self, calls, k: int) -> float:
        a = self._at(calls[max(k - 1, 0)][1].tiploc) if k == len(calls) - 1 else self._at(calls[k][1].tiploc)
        b = self._at(calls[k][1].tiploc) if k == len(calls) - 1 else self._at(calls[k + 1][1].tiploc)
        if a is None or b is None or a == b:
            return 0.0
        return math.atan2(b[1] - a[1], b[0] - a[0])


def along(way: Sequence[Point], f: float) -> Tuple[float, float, float]:
    """The point a fraction f of the way along a line, and the line's heading there (radians, y down)."""
    return _along(way, f)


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


def unspurred(way: List[Point]) -> List[Point]:
    """A way with every out-and-back taken out: where it doubles back on itself (a turn sharper than BACK_TURN, as
    where a booked track is joined to the railway past the point the train goes by), the part it retraces is cut, so
    a train placed along it never runs on and comes back. The ends are kept."""
    out: List[Point] = []
    for q in way:
        while len(out) >= 2:
            (ax, ay), (bx, by) = out[-2], out[-1]
            ux, uy, vx, vy = bx - ax, by - ay, q[0] - bx, q[1] - by
            if ux * vx + uy * vy < -BACK_TURN * math.hypot(ux, uy) * math.hypot(vx, vy):
                out.pop()
            else:
                break
        if out and math.dist(out[-1], q) <= SAME_POINT:
            continue
        out.append(q)
    if len(way) > 1 and out[-1] != way[-1]:
        if len(out) > 1 and math.dist(out[-1], way[-1]) <= SAME_POINT:
            out[-1] = way[-1]
        else:
            out.append(way[-1])
    return out


def snapper(net) -> Optional[Callable[[Point], Optional[Point]]]:
    """The nearest point on a shipped track to a point, within SNAP_REACH (None when there is none; the function
    itself None when the tracks are not shipped)."""
    from rstools.network import model, tracks

    graph = tracks.load()
    if not graph.get("edges") or not net.north:
        return None
    rail = model._railway(graph, net.north)

    def snap(p: Point) -> Optional[Point]:
        got = rail.locate(p, SNAP_REACH)
        return got[2] if got is not None else None
    return snap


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


def restriction_ways(net) -> Tuple[Callable[..., Optional[List[Point]]], Callable[..., Optional[List[Point]]]]:
    """For speed restrictions (rstools.livefeed.tsr.placed): `way(a, b, direction, line)`, the run along the shipped
    tracks between two places, from a track of the restriction's direction and line beside each where the track
    model has one (its track ID: Up, Down or both ways; main or slow), and `around(p, direction, line, each_way)`,
    that track either side of one place. Each None when there is none."""
    from rstools.network import model, tracks

    graph = tracks.load()
    rail = model._railway(graph, net.north) if graph.get("edges") and net.north else None

    def fit(k: int, direction: str, line: str) -> int:
        """How well edge k's track suits: 2 for the direction (1 for a track used both ways), 1 more for the line."""
        tag = rail.info[k] if rail is not None and rail.info is not None else None
        track = str(tag[1]) if tag else ""
        want = {"up": "1", "down": "2"}.get(direction.strip().casefold(), "")
        words = line.casefold().split()
        kind = "2" if any(w in ("slow", "relief") for w in words) else \
            "1" if any(w in ("fast", "main", "through") for w in words) else ""
        score = (2 if track[:1] == want else 1 if track[:1] == "3" else 0) if want else 0
        return score + (1 if kind and track[1:2] == kind else 0)

    def own(p: Point, direction: str, line: str) -> Optional[Tuple[int, float, Point, float]]:
        if rail is None:
            return None
        near = rail.nearby(p, SNAP_REACH, BESIDE, 12)
        return max(near, key=lambda b: (fit(b[0], direction, line), -b[3])) if near else None

    def way(a: Point, b: Point, direction: str = "", line: str = "") -> Optional[List[Point]]:
        if rail is None or a == b:
            return None
        pa, pb = own(a, direction, line), own(b, direction, line)
        got = rail.way(pa[2], pb[2], exact=True) if pa is not None and pb is not None and pa[2] != pb[2] else None
        plain = rail.way(a, b)
        if got and plain and paths.length(got) > paths.length(plain) * PIECE_ROOM + PIECE_SLACK:
            return plain                    # (that track's own way there is a long way round: not the restriction's)
        return got or plain

    def around(p: Point, direction: str = "", line: str = "", each_way: float = 1.0) -> Optional[List[Point]]:
        at = own(p, direction, line)
        got = rail.around(at[0], at[1], each_way) if rail is not None and at is not None else None
        return got if got and len(got) > 1 and got[0] != got[-1] else None
    return way, around


BESIDE = 0.5                        # tracks this much (50 m) further from a place than the nearest are beside it
BACK_TURN = 0.85                    # a way turning back by more than about 150 degrees at a point doubles back ...
SAME_POINT = 0.02                   # ... (points closer than this, 2 m, are one)
SNAP_REACH = 10.0                   # a train placed off the rails is put on the nearest track within this (1 km: as
#                                     far as a place is joined to the railway, paths.REACH) ...
ON_RAILS = 0.05                     # ... when it is more than this (5 m) from it
ON_PLACE = 10.0                     # a timing point this far (1 km) from every shipped track is not on the railway
ACROSS_EDGE = 0.1                   # network units (10 m) looked across past the outer tracks of a timing point ...
ACROSS_EACH = 0.08                  # ... and this much (8 m) for each track TPS has there
ACROSS_GAP = 0.2                    # tracks further apart than this (20 m) are not of the same railway
MID_REACH = 1.0                     # a route's point this far (100 m) from every shipped track is not placed
STEP_ROOM = 2.0                     # a run between two berths' signals this many times the straight distance, plus ...
STEP_SLACK = 2.0                    # ... this much (200 m), is a long way round: the train is not taken along it
LEG_ROOM = 3.0                      # a leg's route may be this many times the straight distance, plus ...
LEG_SLACK = 3000.0                  # ... this many metres
BACK_SLACK = 0.3                    # a route's point 30 m further from the leg's end than the last is behind it
PIECE_ROOM = 1.25                   # a run to a route's point this many times the straight distance, plus ...
PIECE_SLACK = 1.0                   # ... this much (100 m), is a long way round: that track is not the train's
TPS_ROOM = 1.5                      # a TPS route this many times the straight distance, plus ...
TPS_SLACK = 1000.0                  # ... this many metres, is not the train's
LEG_LONGER = 1.3                    # a run along the map this much longer than TPS's route (plus 300 m) is not used


class Placer:
    """Where trains go on the shipped tracks by Network Rail's TPS (rstools.network.tps): `track` gives the point on
    a train's booked platform or line at a timing point, `leg` its run from there to its booked track at the next,
    on the tracks TPS routes it along. Made for the network `net` (its grid origin and places); TPS is read when
    it is first needed (about a third of a second), not when the Placer is made."""

    def __init__(self, net, bad: Optional[set] = None):
        self.net, self.north = net, net.north
        self.place = place_finder(net, bad)
        self.rail: Optional[paths.Railway] = None
        self._router: Optional[tps.Router] = None
        self._loaded = False

    def _load(self) -> bool:
        from rstools.network import model, tracks
        if not self._loaded:
            self._loaded = True
            self.model = tps.load_model()
            graph = tracks.load()
            if self.model.tracks and graph.get("edges") and self.north:
                self.rail = model._railway(graph, self.north)
        return self.rail is not None

    def track(self, tip: str, platform: str, line: str, before: str, after: str) -> Optional[Point]:
        """The point on the booked platform or line at timing point `tip` (TPS's how far across, taken that far
        across the shipped tracks there, looking the way the train runs: from `before` to `after`), or None."""
        if not self._load():
            return None
        got = tps.pick(tip, platform, line, before, after, self.model.tracks)
        p = self.place(tip)
        if got is None or p is None:
            return None
        a, b = (self.place(before) if before else None), (self.place(after) if after else None)
        lines = self._across(p, a or p, b or p, got.frac, got.of, ON_PLACE)
        return lines[0] if lines else None

    def _across(self, p: Point, frm: Point, to: Point, frac: float, count: int, reach: float) -> List[Point]:
        """The shipped tracks by p (within reach) that are of one railway, looking from frm to to, the one `frac` of
        the way across them first, then the others from the nearest to it (the map may have more or fewer tracks
        there than TPS)."""
        assert self.rail is not None
        return across_tracks(self.rail, p, (to[0] - frm[0], to[1] - frm[1]), frac, count, reach)

    def leg(self, a: Spot, b: Spot, pa: Point, pb: Point) -> Optional[List[Point]]:
        """The run from pa (on the booked track a was found by) to pb (b's) along TPS's route between them: past
        each of its points placed on the map (tps.Mark, one every 250 m or so of every stretch it runs), each on its
        track there; None when TPS has no route or it cannot be followed on the map."""
        from rstools.network import model
        if not self._load():
            return None
        rail = self.rail
        assert rail is not None
        sa, sb = tps.pick(*a, data=self.model.tracks), tps.pick(*b, data=self.model.tracks)
        if sa is None or sb is None:
            return None
        if self._router is None:
            self._router = tps.Router(self.model)
        straight = math.dist(pa, pb) * model.UNIT
        steps = self._router.route(sa, sb, straight * LEG_ROOM + LEG_SLACK)
        if steps is None or tps.length(steps) > straight * TPS_ROOM + TPS_SLACK:
            return None                     # (none, or the long way round: the train's way there is not known)
        run = tps.length(steps) / model.UNIT
        out: List[Point] = [pa]
        for m in self._router.marks(steps):
            here = (m.east / model.UNIT, (self.north - m.north) / model.UNIT)
            if math.dist(pa, here) + math.dist(here, pb) > run * LEG_LONGER + 3.0:
                continue                                            # (not on the way: placed on the wrong line)
            lines = self._across(here, out[-1], pb, m.frac, m.of, MID_REACH)
            if self.model.up:                                   # (a track of the way it runs first: updown)
                from rstools.network import updown
                lines = updown.order(rail, self.model.up, lines, (pb[0] - out[-1][0], pb[1] - out[-1][1]))
            for got in lines:
                if math.dist(got, pb) > math.dist(out[-1], pb) + BACK_SLACK:
                    break                                           # (behind the last: its mileage is out)
                piece = self._piece(out[-1], got)
                if piece is not None:                               # (the first of the tracks there it can reach)
                    out += piece[1:]
                    break
        piece = rail.way(out[-1], pb, exact=True) if math.dist(out[-1], pb) > 0.01 else [pb, pb]
        if piece is None:
            return None
        out += piece[1:]
        total = sum(math.dist(p, q) for p, q in zip(out, out[1:]))
        if total > run * LEG_LONGER + 3.0:
            return None
        if total > math.dist(pa, pb) * PIECE_ROOM + PIECE_SLACK:      # never much longer than keeping to its tracks
            direct = rail.way(pa, pb, exact=True)
            shortest = sum(math.dist(p, q) for p, q in zip(direct, direct[1:])) if direct is not None else math.inf
            if total > shortest * PIECE_ROOM + 2.0:
                return None
        return out

    def _piece(self, a: Point, b: Point) -> Optional[List[Point]]:
        """The run from a to b keeping to their tracks, when it is not a long way round (a track reached only by
        going on to a crossover and back is not the train's)."""
        assert self.rail is not None
        if math.dist(a, b) <= 0.01:
            return None
        piece = self.rail.way(a, b, exact=True)
        if piece is None:
            return None
        far = sum(math.dist(p, q) for p, q in zip(piece, piece[1:]))
        return piece if far <= math.dist(a, b) * PIECE_ROOM + PIECE_SLACK else None


_PLATES: Dict[int, Tuple[Any, tps.BerthSignals]] = {}


def berth_signals(ref) -> Optional[tps.BerthSignals]:
    """Each train describer berth's signal (tps.BerthSignals: berth 0273 in area TB is T273), from TPS's signals
    and the places SMART (in `ref`, rstools.livefeed.model.Reference) gives the berths; None when TPS or SMART is not
    read. Made once for a Reference (about a second: read in a helper thread)."""
    berths = getattr(ref, "berths", None)
    if not berths:
        return None
    got = _PLATES.get(id(ref))
    if got is not None and got[0] is ref:
        return got[1]
    model = tps.load_model()
    if not model.signals:
        return None
    from rstools.network import places
    gb = places.load()
    known: Dict[Tuple[str, str], Tuple[float, float]] = {}
    for (area, berth), stanox in berths.items():
        p = gb.get(ref.tiploc(stanox))
        if p is not None:
            known[(area, berth)] = (p.east, p.north)
    made = tps.BerthSignals(model.signals, known, mapped_signals())
    _PLATES.clear()
    _PLATES[id(ref)] = (ref, made)
    return made


def mapped_signals() -> List[tps.Signal]:
    """OpenStreetMap's numbered signals (rstools.network.osm), for a signalling table's signal TPS does not have:
    no track or facing is known for them (`of` 0)."""
    from rstools.network import osm
    if not os.path.isfile(osm.OSM_FILE):
        return []
    out = []
    for row in osm.load().get("signals", ()):
        if len(row) == 3 and row[2]:
            out.append(tps.Signal(str(row[2]).replace(" ", "").upper(), float(row[0]), float(row[1]), 0.0, 0.5, 0))
    return out


def berth_signals_made(ref) -> Optional[tps.BerthSignals]:
    """berth_signals(ref) if already made (reads nothing), else None."""
    got = _PLATES.get(id(ref))
    return got[1] if got is not None and got[0] is ref else None


class BerthPlaces:
    """Where each train describer berth's signal is on the network (tps.BerthSignals, from the berths SMART lists in
    `ref`, rstools.livefeed.model.Reference): `at(area, berth)` gives (x, y, heading), the signal on its track in
    the network's units with the way trains pass it (radians, y down), or None. Read when first asked for."""

    def __init__(self, placer: Placer, ref):
        self.placer, self.ref = placer, ref
        self._signals: Optional[tps.BerthSignals] = None
        self._at: Dict[Tuple[str, str, bool], Optional[Tuple[float, float, float]]] = {}
        self._ways: Dict[Tuple[str, str, str], Optional[List[Point]]] = {}
        self._times: Dict[Tuple[str, str, str], Optional[Tuple[List[float], List[float]]]] = {}

    def _ready(self) -> Optional[tps.BerthSignals]:
        if self._signals is None:
            if not self.placer._load():
                return None
            self._signals = berth_signals(self.ref)
        return self._signals

    def ready(self) -> bool:
        """The berths are matched to their signals (so `at` reads nothing more)."""
        return self._signals is not None

    def at(self, area: str, berth: str, plated: bool = False) -> Optional[Tuple[float, float, float]]:
        """Berth `berth`'s signal, or with `plated` the signal a signalling table names (tps.BerthSignals.find)."""
        key = (area, berth, plated)
        if key not in self._at:
            self._at[key] = self._place(area, berth, plated)
        return self._at[key]

    def between(self, area: str, a: str, b: str) -> Optional[List[Point]]:
        """The run along the tracks from berth a's signal to berth b's (a train stepping from a to b runs it), or
        None when either is not placed or the run is a long way round (STEP_ROOM)."""
        key = (area, a, b)
        if key not in self._ways:
            self._ways[key] = self._between(area, a, b)
        return self._ways[key]

    def timing(self, area: str, a: str, b: str) -> Optional[Tuple[List[float], List[float]]]:
        """TPS's route from berth a's signal to berth b's at line speed (tps.Router.timing: metres along it and
        seconds to get there), or None when either signal or the route is not known. Its distance can differ from
        the run between the two on the map (`between`): each signal is placed by its own mileage, and where TPS's
        lengths and mileages disagree the two do not meet; so it gives the speeds along the way, and the map's run
        the distance."""
        key = (area, a, b)
        if key not in self._times:
            self._times[key] = self._timing(area, a, b)
        return self._times[key]

    def _timing(self, area: str, a: str, b: str) -> Optional[Tuple[List[float], List[float]]]:
        from rstools.network.model import UNIT
        signals = self._ready()
        pa, pb = self.at(area, a), self.at(area, b)
        if signals is None or pa is None or pb is None:
            return None
        sa, sb = signals.find(area, a), signals.find(area, b)
        if sa is None or sb is None:
            return None
        if self.placer._router is None:
            self.placer._router = tps.Router(self.placer.model)
        router = self.placer._router
        steps = router.between_signals(sa, sb, math.dist(pa[:2], pb[:2]) * UNIT * STEP_ROOM + STEP_SLACK * UNIT)
        if not steps or tps.length(steps) <= 0:
            return None
        return router.timing(steps)

    def _between(self, area: str, a: str, b: str) -> Optional[List[Point]]:
        pa, pb = self.at(area, a), self.at(area, b)
        rail = self.placer.rail
        if pa is None or pb is None or rail is None or pa[:2] == pb[:2]:
            return None
        way = rail.way(pa[:2], pb[:2], exact=True)
        if way is None:
            return None
        way = unspurred(way)
        far = sum(math.dist(p, q) for p, q in zip(way, way[1:]))
        return way if far <= math.dist(pa[:2], pb[:2]) * STEP_ROOM + STEP_SLACK else None

    def _place(self, area: str, berth: str, plated: bool = False) -> Optional[Tuple[float, float, float]]:
        from rstools.network.model import UNIT
        signals = self._ready()
        sg = signals.find(area, berth, plated) if signals is not None else None
        if sg is None:
            return None
        here = (sg.east / UNIT, (self.placer.north - sg.north) / UNIT)
        if not sg.of:                                               # (OpenStreetMap's: where it is, no more known)
            return here[0], here[1], 0.0
        a = math.radians(sg.heading)
        way = (math.cos(a), -math.sin(a))                           # (the grid's north is up; the network's y down)
        got = self.placer._across(here, (here[0] - way[0], here[1] - way[1]), here, sg.frac, sg.of, MID_REACH)
        p = got[0] if got else here
        return p[0], p[1], math.atan2(way[1], way[0])


def placer_for(net, bad: Optional[set] = None) -> Optional[Placer]:
    """A Placer for the network `net`, leaving out the timing points in `bad` (placed wrongly); None when TPS is not
    shipped or the network has no grid origin."""
    if not net.north or not os.path.isfile(tps.TPS_FILE):
        return None
    return Placer(net, bad)


def across_tracks(rail, p: Point, go: Point, frac: float, count: int, reach: float) -> List[Point]:
    """The tracks of `rail` (rstools.network.paths.Railway) by p (the nearest within reach) that are of one
    railway, looking the way `go`: the one `frac` of the way across them from the left first, then the others from
    the nearest to it (the map may have more or fewer tracks there than TPS's `count`). [] when no track is within
    reach. Used by Live and by TPS's builder to put a signal on its own track."""
    near = rail.locate(p, reach)
    if near is None or go == (0.0, 0.0):
        return []
    k, s, q, _d = near
    hx, hy = rail.heading(k, s)
    if hx * go[0] + hy * go[1] < 0:
        hx, hy = -hx, -hy
    lines = _railway_at(rail.across(q, (hx, hy), ACROSS_EDGE + ACROSS_EACH * count), q)
    want = frac * (len(lines) - 1)
    return sorted(lines, key=lambda pt: abs(lines.index(pt) - want) + lines.index(pt) * 1e-6)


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
