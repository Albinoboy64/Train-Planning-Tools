"""The network made from a timetable's trains (route.Route from the Attune XML, and other operators' files): each
timing point at its place, the lines between the points trains run between, and where every train of the day is
at a moment (no window code; the window draws it, tpt_qt/trackmap/network.py).

Places are in network units of 100 m, x east and y south (so the map reads as a map), from the stations' British
National Grid places (stations.py). A timing point that is not a station (a junction, a siding, a platform's own
code) is put at the station its name starts with ('Bognor Regis Middle Road' at Bognor Regis), else between the
placed points either side of it on the trains' routes, by time (the median of every route through it); a route's
first or last points past its placed ones (a depot) just beyond the end of the line; a point on a short move with
only one placed point (empty stock to its sidings) at that point; else it is left out and trains run past it."""
from __future__ import annotations

import bisect
import math
import re
import statistics
import threading
from collections import Counter
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional, Sequence, Set, Tuple

from . import motion
from . import paths as railway_paths
from . import places as place_list
from . import stations as station_list
from . import tracks as track_list
from rstools import progress
from rstools.clock import DAY_SECONDS as DAY

Point = Tuple[float, float]
UNIT = 100.0                        # metres in a network unit
LONG_GAP = 600.0                    # a line between two points further apart than this (60 km) is not drawn
END_STEP = 8.0                      # a depot or sidings past the end of the line: this far (800 m) beyond it
LISTED_NEAR = 3.0                   # a point put by the shipped list (to 100 m) is put on a track this near (300 m)
ON_RAILS = 0.5                      # a station this near (50 m) a shipped track is put on it
NEAR_STATION = 25.0                 # a point named after a station is put no further than this (2.5 km) from it
MAX_KMH = 161.0                     # no GTR train runs faster than 100 mph ...
MAX_KMH_SOUTH = 145.0               # ... or 90 mph south of the Thames
THAMES = 180000.0                   # the Thames through London, as a British National Grid northing (roughly)
ROUNDING = 30.0                     # seconds: timings are to the half-minute, so a leg may be this much longer


# a name saying trains stand there (sidings, a depot, a platform), or only pass (a junction, a signal, a box)
_STANDS = re.compile(r"\b(sidings?|sdgs?|depot|t&rsmd|tmd|t&rs|yard|carriage|chs|cs|plat|platform|p\d+|"
                     r"loop|bay|road|rd|\d+)\b", re.I)
_PASSED = re.compile(r"\b(jn|jcn|junction|signal|sig|s\.? ?b\.?|box|tlw\d*|crossover|xover)\b", re.I)


def _norm(name: str) -> str:
    """Lower case, letters, digits and single spaces; words run together are parted ('Three BridgesTilgate')."""
    name = re.sub(r"([a-z])([A-Z])", r"\1 \2", name)
    return " ".join(re.sub(r"[^a-z0-9 ]", " ", name.casefold()).split())


def _variants(name: str) -> List[str]:
    """A station's name as a timing point's name may start with it: as it is, without what is in brackets ('London
    Victoria (C)'), and without a leading 'London' ('Victoria')."""
    plain = _norm(re.sub(r"\(.*?\)", "", name))
    out = [_norm(name), plain]
    if plain.startswith("london "):
        out.append(plain[len("london "):])
    return [v for v in dict.fromkeys(out) if len(v) >= 3]


def _within(centre: Point, p: Point, reach: float) -> Point:
    """p, moved towards centre until it is no further than reach from it."""
    dx, dy = p[0] - centre[0], p[1] - centre[1]
    d = math.hypot(dx, dy)
    if d <= reach or d == 0:
        return p
    return centre[0] + dx / d * reach, centre[1] + dy / d * reach


_LINE = re.compile(r"\b(branch|line|lines)\b", re.I)     # named after a line, not a station (Shepreth Branch Jn)
_SIGNAL = re.compile(r"\b(signal|sig)\b", re.I)          # a station's own signal ('Three Bridges Signal T288')
_GENERIC = {"north", "south", "east", "west", "upper", "lower", "new", "old", "great", "little", "st", "saint",
            "london", "kings", "port", "high", "low", "the"}


class _Names:
    """Stations' names ((name, TIPLOC)) made ready once for finding the one a timing point is named after. With
    `unique`, a name two stations share far apart ('London Road' at Brighton and at Guildford) finds neither."""

    def __init__(self, candidates: Sequence[Tuple[str, str]], places: Optional[Dict[str, Point]] = None,
                 unique: bool = False):
        self.full: Dict[str, Optional[str]] = {}               # a name as a point's name may start with -> TIPLOC
        self.firsts: Dict[str, List[str]] = {}                 # a name's first word -> the stations it starts
        for cname, tip in candidates:
            for v in _variants(cname):
                had = self.full.setdefault(v, tip)
                if unique and had is not None and had != tip and places is not None \
                        and math.dist(places[had], places[tip]) > NEAR_STATION:
                    self.full[v] = None
            self.firsts.setdefault(_norm(cname).split(" ", 1)[0], []).append(tip)

    def match(self, name: str, loose: bool = True) -> Tuple[Optional[str], str]:
        """The station (TIPLOC) a timing point's name starts with, the longest name first, and the rest of the name
        after it; else (loose) the one whose first word it shares, when no other station starts with that word
        and the word is not a common one ('North', 'St')."""
        own = _norm(name)
        words = own.split(" ")
        for n in range(len(words), 0, -1):
            v = " ".join(words[:n])
            if v in self.full:
                tip = self.full[v]
                return tip, (" ".join(words[n:]) if tip is not None else own)
        first = words[0]
        if not loose or len(first) < 4 or first in _GENERIC:
            return None, own
        same = self.firsts.get(first, [])
        return (same[0], " ".join(words[1:])) if len(same) == 1 else (None, own)


@dataclass
class Network:
    places: Dict[str, Point] = field(default_factory=dict)        # TIPLOC -> (x, y) in network units
    names: Dict[str, str] = field(default_factory=dict)           # TIPLOC -> its name
    stops: Counter = field(default_factory=Counter)               # TIPLOC -> calls made there (for names' size)
    stations: Dict[str, bool] = field(default_factory=dict)       # TIPLOC -> a station (else a junction or siding)
    lines: List[Tuple[str, str]] = field(default_factory=list)    # the pairs of points trains run between
    routes: List = field(default_factory=list)                    # the trains (route.Route)
    unplaced: List[str] = field(default_factory=list)             # points left out (trains run past them)
    guessed: Dict[str, Tuple[str, bool]] = field(default_factory=dict)   # a place not on the map -> the place it
    #                                                    is drawn at instead, and whether just past it (guess_text)
    timelines: List[Tuple[List[float], List[Point]]] = field(default_factory=list)   # per route: times, places
    north: float = 0.0                                            # the grid northing the places' y counts down from
    traffic: Counter = field(default_factory=Counter)             # line -> trains of the day running along it
    extra: set = field(default_factory=set)                       # stations added that no train of the plan uses
    shapes: Dict[Tuple[str, str], List[Point]] = field(default_factory=dict)  # each line's way, from its first
    #                                                                           point to its second, along the rails
    shipped: bool = False                                         # made on the shipped railway (booked_timelines)
    booked: bool = False                                          # its trains on their booked tracks (booked_timelines)

    @property
    def box(self) -> Tuple[float, float, float, float]:
        """(x0, y0, x1, y1) round every place."""
        if not self.places:
            return 0.0, 0.0, 1.0, 1.0
        own = [p for t, p in self.places.items() if t not in self.extra] if self.routes else []
        pts = own or list(self.places.values())          # (the plan's own area; the rest only with no plan)
        xs = [p[0] for p in pts]
        ys = [p[1] for p in pts]
        return min(xs), min(ys), max(xs), max(ys)


@dataclass
class Spot:
    """A train at a moment: which route, where, which way it is heading (radians), and if it stands at a point."""
    index: int
    x: float
    y: float
    heading: float
    standing: bool


_RAILWAYS: Dict[Tuple[int, float], Tuple[dict, railway_paths.Railway]] = {}   # (graph's id, north) -> (it, lines)
RAILWAYS_KEPT = 4                   # graphs and grid origins whose lines are kept (the oldest let go first)
_RAILWAY_LOCK = threading.RLock()   # (made by warm() in a helper thread: the window waits for it, never makes two)


def _railway(graph: dict, north: float) -> railway_paths.Railway:
    """The railway's lines in network units (made once for each graph and grid origin)."""
    key = (id(graph), north)
    with _RAILWAY_LOCK:
        kept = _RAILWAYS.get(key)
        if kept is None or kept[0] is not graph:            # (an id is used again once its graph is freed)
            while len(_RAILWAYS) >= RAILWAYS_KEPT:
                del _RAILWAYS[next(iter(_RAILWAYS))]
            kept = _RAILWAYS[key] = (graph, railway_paths.Railway(graph, lambda e, n: (e / UNIT, (north - n) / UNIT)))
        return kept[1]


def warm() -> None:
    """The shipped stations and railway lines read and indexed now (about 0.8 s, in a helper thread), so the
    network view opens without waiting for them."""
    with _RAILWAY_LOCK:
        stations = station_list.load()
        tracks = track_list.load()
        if stations and tracks and tracks.get("edges"):
            _railway(tracks, max(n for _name, _e, n in stations.values()))


def build(routes: Sequence, stations: Optional[Dict[str, station_list.Station]] = None,
          tracks: Optional[dict] = None) -> Network:
    """The network of these trains (see the module's note). With the shipped stations (stations None) the shipped
    railway lines are used too (tracks.py), unless `tracks` gives others ({} for none)."""
    shipped = tracks is None and stations is None       # (the shipped railway: TPS's booked tracks fit it)
    with _RAILWAY_LOCK:               # (one copy of each, should warm() be reading them now)
        if tracks is None:
            tracks = track_list.load() if stations is None else {}
        stations = station_list.load() if stations is None else stations
    net = Network(routes=list(routes))
    if not routes:
        return railway_only(stations) if stations else net
    north = max((n for _name, _e, n in stations.values()), default=0.0)
    net.north = north
    rail = _railway(tracks, north) if tracks and tracks.get("edges") else None
    ways: Dict[Tuple[str, str], Optional[List[Point]]] = {}

    def way(a: str, b: str) -> Optional[List[Point]]:
        """The run along the rails from a's place to b's (None: not on the railway shipped, or no way between)."""
        if rail is None or a == b:
            return None
        if (a, b) not in ways:
            got = rail.way(net.places[a], net.places[b])
            ways[(a, b)], ways[(b, a)] = got, (got[::-1] if got else None)
        return ways[(a, b)]
    _place_stations(net, routes, stations, north, rail)
    ours = _place_named(net, routes, stations, north)
    # a junction where trains' ways part (or meet): two trains from the same place through it that go on to
    # different next points leave each other's way at the junction itself, which the rails show to the metre
    if rail is not None:
        limits = _reaches(routes, net, north)
        for tip, found in _splits(routes, net, way).items():
            found = _fitting(found, limits.get(tip, ()))         # (a parting no train's time allows is not it)
            if found:
                net.places[tip] = (statistics.median(x for x, _y in found), statistics.median(y for _x, y in found))
    _place_between(net, routes, north, rail, way, ours)
    if shipped:
        _place_listed(net, routes, north, rail)
    _place_beyond(net, routes)
    _place_short_moves(net, routes)
    net.unplaced = sorted(t for t in net.names if t not in net.places)
    _draw_lines(net, routes, way)
    legs: Dict[Tuple[str, str], Tuple[List[Point], List[float]]] = {}
    net.timelines = [_timeline(r, net.places, net.shapes, legs) for r in routes]
    net.shipped = shipped and rail is not None
    return net


def _place_stations(net: Network, routes: Sequence, stations: Dict[str, station_list.Station], north: float,
                    rail: Optional[railway_paths.Railway]) -> None:
    """Every timing point's name and calls, and each station at its place (on the track beside it, with rails)."""
    for r in routes:
        for p in r.points:
            net.names.setdefault(p.loc, p.name or p.loc)
            if p.stops:
                net.stops[p.loc] += 1
    for tip in net.names:
        if tip in stations:
            _n, east, nth = stations[tip]
            net.places[tip] = (east / UNIT, (north - nth) / UNIT)
            net.stations[tip] = True
    if rail is not None:              # each station on the track beside it (NaPTAN puts it in the station's middle, so
        for tip in list(net.places):  # every way through it stepped off the rails to it and back)
            got = rail.locate(net.places[tip], ON_RAILS)
            if got is not None:
                net.places[tip] = got[2]


def _place_named(net: Network, routes: Sequence, stations: Dict[str, station_list.Station], north: float) -> _Names:
    """Places trains stand at put at the station they are named after. Returns the network's own stations' names."""
    # a place trains stand at named after a station of this network (its sidings, a platform's own code): at that
    # station; never a junction or signal named after one (Littlehampton Jn is not at Littlehampton)
    ends = {p.loc for r in routes if r.points for p in (r.points[0], r.points[-1])}
    ours = _Names([(net.names[t], t) for t in net.places])
    grid = {t: (east / UNIT, (north - nth) / UNIT) for t, (_name, east, nth) in stations.items()}
    everyone: Optional[_Names] = None
    for tip, name in net.names.items():
        if tip in net.places or not (_STANDS.search(name) or tip in ends):
            continue
        hit, rest = ours.match(name)
        if hit is not None and not _PASSED.search(rest):     # 'Clapham Junction Yard' is at Clapham Junction
            net.places[tip] = net.places[hit]
            continue
        if hit is not None:
            continue
        if everyone is None:                             # a station no train of the plan calls at ('Ore Up Siding')
            everyone = _Names([(n, t) for t, (n, _e, _n) in stations.items() if t not in net.places], grid,
                              unique=True)
        hit, rest = everyone.match(name)
        if hit is not None and not _PASSED.search(rest):
            net.places[tip] = grid[hit]
    return ours


def _place_between(net: Network, routes: Sequence, north: float, rail: Optional[railway_paths.Railway],
                   way: Callable[[str, str], Optional[List[Point]]], ours: _Names) -> None:
    """Points not yet placed put between their placed neighbours on the routes, by time."""
    # else between its placed neighbours on the routes, by time, along the rails between them where they are known
    # (the median of every route through it: one odd timing does not move it). Trains passing both neighbours run
    # at an even speed, so only theirs are used where there are any: a train starting from a stop is still slow
    # when it passes the point, which would put the point too far along (Balcombe Tunnel Jn 5 km from Three
    # Bridges, not 3)
    sums: Dict[str, List[Point]] = {}
    steady: Dict[str, List[Point]] = {}
    reach = _reaches(routes, net, north)                  # how far from each neighbour a GTR train can be
    for r in routes:
        pts = r.points
        known = [i for i, p in enumerate(pts) if p.loc in net.places]
        for a, b in zip(known, known[1:]):
            if b - a < 2:
                continue
            (ax, ay), (bx, by) = net.places[pts[a].loc], net.places[pts[b].loc]
            run = way(pts[a].loc, pts[b].loc)
            ta, tb = pts[a].time, pts[b].first
            for k in range(a + 1, b):
                frac = (pts[k].first - ta) / (tb - ta) if tb > ta else (k - a) / (b - a)
                frac = min(max(frac, 0.0), 1.0)
                if run and not getattr(r, "operator", ""):
                    frac = _within_speed(frac, railway_paths.length(run), pts[k].first - ta, tb - pts[k].first,
                                         north - (ay + by) / 2 * UNIT)
                at = railway_paths.along(run, frac) if run else (ax + (bx - ax) * frac, ay + (by - ay) * frac)
                sums.setdefault(pts[k].loc, []).append(at)
                if not pts[a].stops and not pts[b].stops and tb > ta:
                    steady.setdefault(pts[k].loc, []).append(at)
    for tip, found in sums.items():
        found = steady.get(tip) or found
        found = _fitting(found, reach.get(tip, ())) or found
        if tip not in net.places and found:
            net.places[tip] = (statistics.median(x for x, _y in found), statistics.median(y for _x, y in found))
            # a signal or junction named after a station (not after a line) is near it, whatever the timings say;
            # along the rails only a signal is (a station's own signals are at it, but Arundel Jn is 4 km from
            # Arundel, and the timings along the rails find it)
            name = net.names[tip]
            named = None if _LINE.search(name) else ours.match(name, loose=False)[0]
            if named is not None and (rail is None or _SIGNAL.search(name)):
                net.places[tip] = _within(net.places[named], net.places[tip], NEAR_STATION)
            if rail is not None:                         # a median of several runs, or one pulled near its
                on = rail.locate(net.places[tip], NEAR_STATION)     # station: put back on the line it is by
                if on is not None:
                    net.places[tip] = on[2]


def _place_listed(net: Network, routes: Sequence, north: float, rail: Optional[railway_paths.Railway]) -> None:
    """A point still not placed put where Network Rail's list of timing points has it (places.py, to 100 m), on the
    line beside it; not when a train could not run there in its time from the placed point next to it (the list has
    some in the wrong place). Then the sidings that list leaves out, where the TPS model has their tracks (5.0.39)."""
    for listed in (_listed_places, _tps_places):
        if any(t not in net.places for t in net.names):          # (TPS is large: read only when a point needs it)
            _put_listed(net, routes, north, rail, listed())


def _listed_places() -> Dict[str, Point]:
    return {tip: (p.east, p.north) for tip, p in place_list.load().items()}


def _tps_places() -> Dict[str, Point]:
    from .tps import grid_places
    return grid_places()


def _put_listed(net: Network, routes: Sequence, north: float, rail: Optional[railway_paths.Railway],
                listed: Dict[str, Point]) -> None:
    for tip in [t for t in net.names if t not in net.places and t in listed]:
        at = (listed[tip][0] / UNIT, (north - listed[tip][1]) / UNIT)
        if not _reached(net, routes, tip, at, north):
            continue
        on = rail.locate(at, LISTED_NEAR) if rail is not None else None
        net.places[tip] = on[2] if on is not None else at


def _reached(net: Network, routes: Sequence, tip: str, at: Point, north: float) -> bool:
    """Whether every train through `tip` can be at `at` in its time from the nearest placed point on its way."""
    for r in routes:
        pts = r.points
        for k, p in enumerate(pts):
            if p.loc != tip:
                continue
            near = min((i for i, q in enumerate(pts) if q.loc in net.places), key=lambda i: abs(i - k), default=None)
            if near is None:
                continue
            here = net.places[pts[near].loc]
            secs = pts[k].first - pts[near].time if near < k else pts[near].first - p.time
            if math.dist(here, at) > (max(secs, 0) + ROUNDING) * _per_second(north - (here[1] + at[1]) / 2 * UNIT):
                return False
    return True


def _place_beyond(net: Network, routes: Sequence) -> None:
    """A route's first or last points beyond its placed ones put just past the end of the line."""
    # a route's first or last points beyond its placed ones (a depot or sidings): just past the end of the line
    beyond: Dict[str, List[float]] = {}
    after: Dict[str, str] = {}                      # each one -> the last placed point before it
    for r in routes:
        pts = r.points
        known = [i for i, p in enumerate(pts) if p.loc in net.places]
        if len(known) < 2:
            continue
        for edge, inner, inwards in ((range(known[0]), known[0], known[1:]),
                                     (range(known[-1] + 1, len(pts)), known[-1], known[-2::-1])):
            ix, iy = net.places[pts[inner].loc]
            # the line's direction from the nearest placed point at another place ('Alpha Platform 3' then Alpha)
            outer = next((net.places[pts[k].loc] for k in inwards if net.places[pts[k].loc] != (ix, iy)), None)
            if outer is None:
                continue
            ox, oy = outer
            length = math.hypot(ix - ox, iy - oy)
            for step, k in enumerate(reversed(edge) if inner == known[0] else edge, start=1):
                tip = pts[k].loc
                if tip in net.places:
                    continue
                after.setdefault(tip, pts[inner].loc)
                s = beyond.setdefault(tip, [0.0, 0.0, 0.0])
                s[0] += ix + (ix - ox) / length * END_STEP * step
                s[1] += iy + (iy - oy) / length * END_STEP * step
                s[2] += 1
    for tip, (sx, sy, n) in beyond.items():
        if tip not in net.places and n:
            net.places[tip] = (sx / n, sy / n)
            net.guessed[tip] = (after[tip], True)


def _place_short_moves(net: Network, routes: Sequence) -> None:
    """Points still not placed put at the nearest placed point along their route."""
    # last, a point on a short move with one placed point (empty stock to its sidings: 'Peterboro Nene C.H.S'):
    # at the nearest placed point along its route
    for r in routes:
        pts = r.points
        for k, p in enumerate(pts):
            if p.loc in net.places:
                continue
            near = sorted((abs(i - k), i) for i, q in enumerate(pts) if q.loc in net.places)
            if near:
                at = pts[near[0][1]].loc
                net.places[p.loc] = net.places[at]
                net.guessed[p.loc] = net.guessed.get(at, (at, False))


def guess_text(net: Network, tip: str) -> str:
    """What is said of a place the map does not know, drawn at (or just past) the nearest one on its trains' way;
    '' for a place that is where it is drawn."""
    if tip not in net.guessed:
        return ""
    at, past = net.guessed[tip]
    return (f"{net.names.get(tip, tip)} is not on the map: it is drawn {'just past' if past else 'at'} "
            f"{net.names.get(at, at)}.")


def guesses_of(net: Network, route) -> List[str]:
    """guess_text for each place of a train's journey that needs it, in order."""
    return [guess_text(net, tip) for tip in dict.fromkeys(p.loc for p in route.points) if tip in net.guessed]


def _draw_lines(net: Network, routes: Sequence, way: Callable[[str, str], Optional[List[Point]]]) -> None:
    """The lines trains run along between placed points: each one's traffic and its way along the rails."""
    seen = set()
    for r in routes:
        again = from_the_day_before(r)
        placed = [p.loc for p in r.points if p.loc in net.places]
        for a, b in zip(placed, placed[1:]):
            if a == b:
                continue
            key = (a, b) if a < b else (b, a)
            net.traffic[key] += not again               # (the day before's trains are counted on their own day)
            if key in seen:
                continue
            run = way(*key)
            (ax, ay), (bx, by) = net.places[a], net.places[b]
            if run is not None or math.hypot(bx - ax, by - ay) <= LONG_GAP:
                seen.add(key)
                net.lines.append(key)
                net.shapes[key] = run if run is not None else [net.places[key[0]], net.places[key[1]]]


def booked_timelines(net: Network, stop: Callable[[], bool] = lambda: False
                     ) -> Optional[List[Tuple[List[float], List[Point]]]]:
    """The network's trains on their own tracks (_booked_timelines): worked out after the network is made (several
    seconds for a day of GTR's, in a helper thread), its timelines then replaced. None when the network was not made
    on the shipped railway, has no trains, or TPS is not shipped, or when `stop()` says the view has gone (checked
    for each train). How far it is goes to rstools.progress."""
    if not net.shipped or not net.routes or not net.north:
        return None
    with _RAILWAY_LOCK:
        graph = track_list.load()
        if not graph or not graph.get("edges"):
            return None
        rail = _railway(graph, net.north)
    return _booked_timelines(net.routes, net, rail, stop)


KEEP_LEFT_REACH = 0.3               # tracks looked across for the one a train keeps to (30 m either side)


def _left_track(rail: railway_paths.Railway, p: Point, frm: Point, to: Point, stopping: bool) -> Optional[Point]:
    """Where a train is at p when its booked track is not known: on a track of its own side of the railway (trains in
    Britain keep to the left), the outermost when it stops (the slow line and its platforms), else the one nearest
    the middle of its side (the fast line). None when p is not by a track."""
    from rstools.livefeed.position import _railway_at
    near = rail.locate(p, ON_RAILS)
    if near is None:
        return None
    k, s_, q, _d = near
    go = (to[0] - frm[0], to[1] - frm[1])
    if go == (0.0, 0.0):
        return q
    hx, hy = rail.heading(k, s_)
    if hx * go[0] + hy * go[1] < 0:
        hx, hy = -hx, -hy
    lines = _railway_at(rail.across(q, (hx, hy), KEEP_LEFT_REACH), q)
    if len(lines) < 2:
        return q
    side = lines[:(len(lines) + 1) // 2]           # left to right, the way it runs: its own side first
    return side[0] if stopping else side[-1]


def _leg_marks(run: Sequence[Point], secs: float, from_stop: bool, to_stop: bool) -> List[Tuple[float, Point]]:
    """The points a train passes between a leg's ends, each with the share of the leg's time when it is there: the
    bends of the rails, and points where it picks up speed and slows down (rstools.network.motion)."""
    dists = [0.0]
    for q0, q1 in zip(run, run[1:]):
        dists.append(dists[-1] + math.dist(q0, q1))
    total = dists[-1]
    if total <= 0:
        return []
    metres = total * UNIT
    marks = [(motion.when(d / total, secs, from_stop, to_stop, metres), q) for d, q in zip(dists[1:-1], run[1:-1])]
    for f, share in motion.samples(secs, from_stop, to_stop, metres):
        want = share * total
        i = min(max(bisect.bisect_right(dists, want) - 1, 0), len(run) - 2)
        seg = dists[i + 1] - dists[i]
        t = (want - dists[i]) / seg if seg > 0 else 0.0
        (ax, ay), (bx, by) = run[i], run[i + 1]
        marks.append((f, (ax + (bx - ax) * t, ay + (by - ay) * t)))
    marks.sort(key=lambda m: m[0])
    return marks


def _booked_timelines(routes: Sequence, net: Network, rail: railway_paths.Railway,
                      stop: Callable[[], bool] = lambda: False) -> Optional[List[Tuple[List[float], List[Point]]]]:
    """Every route's timeline on its own tracks: at each placed point on its booked platform or line (TPS, through
    rstools.livefeed.position.Placer), else on the track of its own side of the railway (_left_track), and between
    them along TPS's route for its booked lines, else along the rails keeping to those tracks. Trains the opposite
    way, or on the fast and slow lines, so run on their own lines, never through each other. Each leg's time is
    shared out as a train runs it (rstools.network.motion: picking up speed from a stop, slowing into one). None
    when TPS is not shipped."""
    from rstools.livefeed.position import placer_for
    placer = placer_for(net)
    if placer is None or not placer._load():
        return None
    spots: Dict[tuple, Optional[Point]] = {}
    legs: Dict[tuple, Optional[List[Point]]] = {}
    sides: Dict[tuple, Optional[Point]] = {}
    timed: Dict[tuple, List[Tuple[float, Point]]] = {}      # a leg's points at their shares of its time

    def side(p: Point, frm: Point, to: Point, stopping: bool) -> Optional[Point]:
        key = (p, frm, to, stopping)
        if key not in sides:
            sides[key] = _left_track(rail, p, frm, to, stopping)
        return sides[key]

    def spot(key: tuple) -> Optional[Point]:
        if key not in spots:
            spots[key] = placer.track(*key)
        return spots[key]

    def leg(ka: tuple, kb: tuple, pa: Point, pb: Point) -> Optional[List[Point]]:
        key = (ka, kb, pa, pb)
        if key not in legs:
            got = placer.leg(ka, kb, pa, pb)
            if got is None:
                got = rail.way(pa, pb, exact=True)
            if got is not None and railway_paths.length(got) > math.dist(pa, pb) * railway_paths.DETOUR + 5.0:
                got = None                                   # (a long way round: not the train's)
            legs[key] = got
        return legs[key]

    out: List[Tuple[List[float], List[Point]]] = []
    for n, r in enumerate(routes):
        if stop():
            return None
        progress.tell(n / len(routes))
        placed = [p for p in r.points if p.loc in net.places]
        times: List[float] = []
        where: List[Point] = []
        cur: Optional[Point] = None
        cur_key: tuple = ()
        for k, p in enumerate(placed):
            pos = net.places[p.loc]
            before = placed[k - 1].loc if k else ""
            after = placed[k + 1].loc if k + 1 < len(placed) else ""
            frm = net.places[before] if before else pos
            to = net.places[after] if after else pos
            arr_key = (p.loc, p.plat, p.path or p.line, before, after)
            dep_key = (p.loc, p.plat, p.line, before, after)
            if cur is None:                                 # where it starts: its side, the way it leaves
                cur = spot(dep_key) or side(pos, pos, to, True) or pos
            elif p.loc != placed[k - 1].loc:
                there = spot(arr_key) or side(pos, frm, pos, p.stops) or pos
                t0, t1 = times[-1], max(float(p.first), times[-1])
                run = leg(cur_key, arr_key, cur, there) if cur != there else None
                if run is None and cur != there:
                    shape = shape_of(net.shapes, before, p.loc)
                    run = [cur] + shape[1:-1] + [there] if shape else [cur, there]
                if run is not None and len(run) > 1 and t1 > t0:
                    secs = t1 - t0
                    from_stop = bool(placed[k - 1].stops) or k - 1 == 0
                    to_stop = bool(p.stops)
                    mkey = (cur, there, len(run), secs, from_stop, to_stop)
                    marks = timed.get(mkey)
                    if marks is None:
                        marks = timed[mkey] = _leg_marks(run, secs, from_stop, to_stop)
                    for f, q in marks:
                        times.append(t0 + secs * f)
                        where.append(q)
                cur = there
            for t in ((p.first, p.time) if p.time != p.first else (p.time,)):
                if times and t < times[-1]:
                    t = times[-1]
                times.append(float(t))
                where.append(cur)
            cur_key = dep_key if spots.get(dep_key) is not None else arr_key
        out.append((times, where))
    return out


Reach = Tuple[Point, float, Point, float]     # a placed point before, how far from it, one after, how far from it


def _reaches(routes: Sequence, net: Network, north: float) -> Dict[str, List[Reach]]:
    """For each point not yet placed, how far each GTR train through it can be from its placed neighbours either
    side, in the time it takes (at its line speed, given half-minute timings)."""
    out: Dict[str, List[Reach]] = {}
    for r in routes:
        if getattr(r, "operator", ""):
            continue
        pts = r.points
        known = [i for i, p in enumerate(pts) if p.loc in net.places]
        for a, b in zip(known, known[1:]):
            (ax, ay), (bx, by) = net.places[pts[a].loc], net.places[pts[b].loc]
            per = _per_second(north - (ay + by) / 2 * UNIT)
            for k in range(a + 1, b):
                if pts[k].loc not in net.places:
                    out.setdefault(pts[k].loc, []).append(
                        ((ax, ay), (pts[k].first - pts[a].time + ROUNDING) * per,
                         (bx, by), (pts[b].first - pts[k].first + ROUNDING) * per))
    return out


def _fitting(found: Sequence[Point], reaches: Sequence[Reach]) -> List[Point]:
    """The places of `found` every GTR train through the point can be at in its time (the fastest trains pin it
    down best); a straight distance is never more than the way along the rails, so none is wrongly left out."""
    tightest: Dict[Point, float] = {}                      # each neighbour once, with the least reach from it
    for a, ra, b, rb in reaches:
        tightest[a] = min(ra, tightest.get(a, math.inf))
        tightest[b] = min(rb, tightest.get(b, math.inf))
    return [c for c in found if all(math.dist(c, p) <= r + 0.5 for p, r in tightest.items())]


def _per_second(northing: float) -> float:
    """The network units a GTR train can run in a second at that northing (MAX_KMH, or MAX_KMH_SOUTH south of the
    Thames)."""
    return (MAX_KMH_SOUTH if northing < THAMES else MAX_KMH) / 3.6 / UNIT


def _within_speed(frac: float, length: float, after: float, before: float, northing: float) -> float:
    """A share of the way along a run of `length` (network units) moved, where it must be, to where a GTR train
    can be: no further from the start than it can run in the seconds `after` it, nor from the end in the seconds
    `before` it (at most MAX_KMH, or MAX_KMH_SOUTH south of the Thames, each time given ROUNDING more)."""
    if length <= 0:
        return frac
    reach = _per_second(northing)
    most = min(1.0, (max(after, 0.0) + ROUNDING) * reach / length)
    least = max(0.0, 1.0 - (max(before, 0.0) + ROUNDING) * reach / length)
    if least > most:                                          # (the timings ask more than the trains can do)
        return frac
    return min(max(frac, least), most)


SPLIT = 0.3                         # two ways more than this apart (30 m) have parted (parallel tracks are ~5 m)
SPLITS_KEPT = 8                     # pairs of ways looked at for each point (the median of their parting places)
PARTED_FOR = 8.0                    # ... each way going on at least this far (800 m) beyond where they part


def _splits(routes: Sequence, net: Network, way: Callable[[str, str], Optional[List[Point]]]
            ) -> Dict[str, List[Point]]:
    """Where each point not yet placed is found from the trains' ways: for two trains coming through it from the same
    point before it (on the same timing point just before) that go on to different timing points just after it,
    the place where their ways along the rails part; the same for two that come from different points and go on
    together. A point no two trains part at (a signal, a junction on one way only) is not here."""
    leave: Dict[Tuple[str, str, str], Dict[str, str]] = {}    # (point, placed before, point before) -> next: after
    join: Dict[Tuple[str, str, str], Dict[str, str]] = {}     # (point, placed after, point after) -> before: placed
    for r in routes:
        pts = r.points
        known = [i for i, p in enumerate(pts) if p.loc in net.places]
        for a, b in zip(known, known[1:]):
            for k in range(a + 1, b):
                tip = pts[k].loc
                if tip in net.places:
                    continue
                leave.setdefault((tip, pts[a].loc, pts[k - 1].loc), {}).setdefault(pts[k + 1].loc, pts[b].loc)
                join.setdefault((tip, pts[b].loc, pts[k + 1].loc), {}).setdefault(pts[k - 1].loc, pts[a].loc)
    out: Dict[str, List[Point]] = {}
    for groups in (leave, join):
        for (tip, here, _near), onward in groups.items():
            ends = list(dict.fromkeys(onward.values()))
            if len(ends) < 2 or len(out.get(tip, ())) >= SPLITS_KEPT:
                continue
            for i in range(len(ends)):
                for j in range(i + 1, len(ends)):
                    w1, w2 = way(here, ends[i]), way(here, ends[j])
                    at = _parting(w1, w2) if w1 and w2 else None
                    if at is not None:
                        out.setdefault(tip, []).append(at)
    return out


def _parting(w1: Sequence[Point], w2: Sequence[Point]) -> Optional[Point]:
    """Where two ways from the same place part: the last point of w1 still on w2 before it leaves it, when both go
    on well beyond it (PARTED_FOR); None when one ends on or near the other's way (a way to a station can turn off
    onto a platform line just before it ends), or they never part."""
    j = 0
    last: Optional[Point] = None
    gone = 0.0
    total1 = railway_paths.length(w1)
    for i, v in enumerate(w1[1:], start=1):
        best, best_j = math.inf, j
        for jj in range(j, min(j + 12, len(w2) - 1)):
            d = _to_segment(v, w2[jj], w2[jj + 1])
            if d < best:
                best, best_j = d, jj
        if best > SPLIT:
            if last is None:
                return None
            left2 = railway_paths.length(w2[best_j:])
            return last if total1 - gone >= PARTED_FOR and left2 >= PARTED_FOR else None
        gone += math.dist(w1[i - 1], v)
        j, last = best_j, v
    return None


def _to_segment(p: Point, a: Point, b: Point) -> float:
    dx, dy = b[0] - a[0], b[1] - a[1]
    d2 = dx * dx + dy * dy
    t = 0.0 if d2 == 0 else max(0.0, min(1.0, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / d2))
    return math.hypot(p[0] - a[0] - dx * t, p[1] - a[1] - dy * t)


def shape_of(shapes: Dict[Tuple[str, str], List[Point]], a: str, b: str) -> Optional[List[Point]]:
    """The way along the rails from point a to point b (a line's shape, turned round when it runs b to a)."""
    if (a, b) in shapes:
        return shapes[(a, b)]
    back = shapes.get((b, a))
    return back[::-1] if back is not None else None


def _leg(shapes: Dict[Tuple[str, str], List[Point]], legs: Dict[Tuple[str, str], Tuple[List[Point], List[float]]],
         a: str, b: str) -> Optional[Tuple[List[Point], List[float]]]:
    """The bends of the rails from point a to point b and the share of the way gone at each (made once for all
    trains)."""
    if (a, b) not in legs:
        run = shape_of(shapes, a, b)
        if run is None or len(run) <= 2:
            return None
        total = railway_paths.length(run)
        gone, shares = 0.0, []
        for q0, q1 in zip(run[:-2], run[1:-1]):
            gone += math.dist(q0, q1)
            shares.append(gone / total if total else 0.0)
        legs[(a, b)] = (run[1:-1], shares)
    return legs.get((a, b))


def _timeline(route, places: Dict[str, Point], shapes: Optional[Dict[Tuple[str, str], List[Point]]] = None,
              legs: Optional[Dict[Tuple[str, str], Tuple[List[Point], List[float]]]] = None
              ) -> Tuple[List[float], List[Point]]:
    """A route's placed points as times and places: arriving and leaving (standing between), in time order; between
    two points, the bends of the rails between them, passed in proportion to the distance."""
    times: List[float] = []
    where: List[Point] = []
    last: Optional[str] = None
    legs = {} if legs is None else legs
    for p in route.points:
        pos = places.get(p.loc)
        if pos is None:
            continue
        leg = _leg(shapes, legs, last, p.loc) if shapes and last is not None and last != p.loc and times else None
        if leg is not None:
            t0, t1 = times[-1], max(float(p.first), times[-1])
            bends, shares = leg
            times.extend(t0 + (t1 - t0) * f for f in shares)
            where.extend(bends)
        for t in ((p.first, p.time) if p.time != p.first else (p.time,)):
            if times and t < times[-1]:
                t = times[-1]
            times.append(float(t))
            where.append(pos)
        last = p.loc
    return times, where


# how the network is drawn (tpt_qt/trackmap/network.py draws it)
TRAIL_SECS = 150.0                  # a train's tail: where it was this long before the time shown
PLACE_ZOOM = 22.0                   # pixels per 100 m: Zoom in here (a place's tracks and platforms can be told apart)
MOST_ZOOM = 400.0                   # ... and as far in as the network goes (4 pixels a metre: each track apart)
RETURN_BELOW = 0.55                 # a page opened from the network, zoomed out below this of its whole-page zoom:
#                                     back to the network


TPH_STEPS = (2, 4, 8)               # trains in the busiest hour: a line's colour changes past each (Show)


def busiest_hours(net: Network) -> Dict[Tuple[str, str], int]:
    """Each line's trains in its busiest hour of the day (both ways together), by when they leave its first end."""
    hours: Dict[Tuple[str, str], Counter] = {}
    for r in net.routes:
        if from_the_day_before(r):                       # (counted on its own day)
            continue
        placed = [p for p in r.points if p.loc in net.places]
        for p, q in zip(placed, placed[1:]):
            if p.loc == q.loc:
                continue
            key = (p.loc, q.loc) if p.loc < q.loc else (q.loc, p.loc)
            hours.setdefault(key, Counter())[int(p.time) // 3600 % 24] += 1
    return {k: max(c.values()) for k, c in hours.items()}


def tph_band(trains: int) -> int:
    """Which of the TPH_STEPS bands a busiest-hour count is in: 0 (up to 2 an hour) to 3 (more than 8)."""
    return sum(1 for s in TPH_STEPS if trains > s)


def line_width(trains: int, busiest: int) -> float:
    """A line's width in pixels by the trains of the day along it: 1.5 for a quiet line to 4.5 for the busiest."""
    if busiest <= 0:
        return 2.0
    return 1.5 + 3.0 * math.log1p(max(trains, 0)) / math.log1p(busiest)


def trail(net: Network, index: int, t: float, back: float) -> List[Point]:
    """Where a train has been from `back` seconds before t to t, along its way (empty when it was standing): the
    tail drawn behind it, so it shows which way it is going."""
    times, where = net.timelines[index]
    if not times or t <= times[0]:
        return []
    start = max(t - back, times[0])
    i, j = bisect.bisect_right(times, start), bisect.bisect_right(times, t)
    out = [_point_at(times, where, start)] + where[i:j] + [_point_at(times, where, min(t, times[-1]))]
    tidy: List[Point] = []
    for p in out:
        if not tidy or p != tidy[-1]:
            tidy.append(p)
    return tidy if len(tidy) > 1 else []


def _point_at(times: Sequence[float], where: Sequence[Point], t: float) -> Point:
    k = bisect.bisect_right(times, t)
    if k <= 0:
        return where[0]
    if k >= len(times):
        return where[-1]
    (ax, ay), (bx, by) = where[k - 1], where[k]
    ta, tb = times[k - 1], times[k]
    f = (t - ta) / (tb - ta) if tb > ta else 0.0
    return ax + (bx - ax) * f, ay + (by - ay) * f


def route_way(net: Network, index: int) -> List[Point]:
    """A train's whole way, as drawn when it is picked (its route on the map)."""
    _times, where = net.timelines[index]
    out: List[Point] = []
    for p in where:
        if not out or p != out[-1]:
            out.append(p)
    return out


def grid_of(net: Network, place: Point) -> Point:
    """A network place as a British National Grid easting and northing (metres)."""
    return place[0] * UNIT, net.north - place[1] * UNIT


TRACKS_FROM = 3.0                   # pixels per 100 m: every track of the railway drawn, faint, from this zoom ...
POINTS_FROM = 8.0                   # ... its points, crossings and buffer stops from this one ...
POSTS_FROM = 14.0                   # ... and its quarter-mile posts with their mileage from this one ...
EVERY_POST_FROM = 60.0              # ... each one's mileage written from this one, only whole miles' before (stage 7),
PLATFORM_NAMES_FROM = 25.0          # ... platform numbers from this one (just past Zoom in here) ...
SIGNAL_NAMES_FROM = 60.0            # ... and the signals' numbers (one dot a signal from POINTS_FROM)


def post_written(miles: float, scale: float) -> bool:
    """Whether a milepost's mileage is written at this zoom (pixels per 100 m): whole miles only until
    EVERY_POST_FROM, where a quarter mile is about 240 pixels."""
    return scale >= EVERY_POST_FROM or abs(miles - round(miles)) < 0.001
_DETAIL_CELL = 20.0                 # network units (2 km): the details are found by cells of this size
_DETAIL: Dict[int, tuple] = {}     # 0 -> ((graph, infra, osm, north) or ("shipped", north), cells): the last made


@dataclass
class Detail:
    """The railway's own details in view, in network units: from Network Rail (rstools.network.infra) points and
    crossings ((x, y), links), track ends (x, y) and mileposts ((x, y), ELR, miles); from OpenStreetMap
    (rstools.network.osm) signals ((x, y), number), level crossings ((x, y), name), and platforms, tunnels and
    bridges as lines ([(x, y), ...], name)."""
    points: List[Tuple[Point, int]] = field(default_factory=list)
    ends: List[Point] = field(default_factory=list)
    posts: List[Tuple[Point, str, float]] = field(default_factory=list)
    signals: List[Tuple[Point, str]] = field(default_factory=list)
    crossings: List[Tuple[Point, str]] = field(default_factory=list)
    platforms: List[Tuple[List[Point], str]] = field(default_factory=list)
    tunnels: List[Tuple[List[Point], str]] = field(default_factory=list)
    bridges: List[Tuple[List[Point], str]] = field(default_factory=list)


def add_stations(net: Network, stations: Optional[Dict[str, station_list.Station]] = None) -> Network:
    """Every station of Great Britain added to a plan's network (at its place, no train of the plan calling), so
    each route's stations can be found and looked at (net.extra lists them)."""
    if not net.north:
        return net
    stations = station_list.load() if stations is None else stations
    for tip, (name, east, nth) in stations.items():
        if tip not in net.places:
            net.places[tip] = (east / UNIT, (net.north - nth) / UNIT)
            net.names.setdefault(tip, name)
            net.stations[tip] = True
            net.extra.add(tip)
    return net


def railway_only(stations: Optional[Dict[str, station_list.Station]] = None) -> Network:
    """The railway with no plan: every station of the list at its place (no lines of trains), so the network (and
    Live) can be shown before an Attune XML is chosen."""
    stations = station_list.load() if stations is None else stations
    net = Network()
    net.north = max((n for _name, _e, n in stations.values()), default=0.0)
    for tip, (name, east, nth) in stations.items():
        net.places[tip] = (east / UNIT, (net.north - nth) / UNIT)
        net.names[tip] = name
        net.stations[tip] = True
    return net


# (graph, joins, cells, lines, faint) for each graph, joins and grid origin
_TRACK_INDEX: Dict[Tuple[int, int, float], Tuple[object, object, Dict[Tuple[int, int], List[int]],
                                                 List[List[Point]], Set[int]]] = {}
INDEX_CELL = 50.0                   # network units (5 km): every track is found by cells of this size


def _track_index(net: Network, graph, joins):
    """Every track drawn (the graph's, less those rstools.network.review hides, and the short gaps joined:
    rstools.network.overview) in the network's units, the cells each passes through, and which are drawn faint
    (review), made once for each graph and grid origin."""
    key = (id(graph), id(joins), net.north)
    kept = _TRACK_INDEX.get(key)
    if kept is not None and kept[0] is graph and kept[1] is joins:      # (ids are used again once freed)
        return kept[2], kept[3], kept[4]
    from . import review
    hidden, faint = review.marks(graph)
    lines: List[List[Point]] = list(_railway(graph, net.north).edges)   # (the railway's own lines, not a copy)
    for e1, n1, e2, n2 in joins or ():
        lines.append([(e1 / UNIT, (net.north - n1) / UNIT), (e2 / UNIT, (net.north - n2) / UNIT)])
    cells: Dict[Tuple[int, int], List[int]] = {}
    for k, line in enumerate(lines):
        if k in hidden:
            continue
        seen = set()
        for (x1, y1), (x2, y2) in zip(line, line[1:]):
            for i in range(int(min(x1, x2) // INDEX_CELL), int(max(x1, x2) // INDEX_CELL) + 1):
                for j in range(int(min(y1, y2) // INDEX_CELL), int(max(y1, y2) // INDEX_CELL) + 1):
                    if (i, j) not in seen:
                        seen.add((i, j))
                        cells.setdefault((i, j), []).append(k)
    _TRACK_INDEX.clear()
    _TRACK_INDEX[key] = (graph, joins, cells, lines, faint)
    return cells, lines, faint


def tracks_in(net: Network, box: Tuple[float, float, float, float], graph=None, joins=None) -> List[List[Point]]:
    """Every track passing through the box (network units), drawn when zoomed in, only round the view: the shipped
    graph's (the tracks the trains follow), less those rstools.network.review hides, with short gaps joined."""
    return [line for line, _faint in marked_tracks_in(net, box, graph, joins)]


def marked_tracks_in(net: Network, box: Tuple[float, float, float, float], graph=None,
                     joins=None) -> List[Tuple[List[Point], bool]]:
    """tracks_in's tracks, each with whether it is drawn faint (out of use, or a heritage line: review)."""
    if graph is None:
        from . import overview, tracks
        graph = tracks.load()
        if joins is None:
            joins = overview.load()["joins"]
    cells, lines, faint = _track_index(net, graph, joins)
    x0, y0, x1, y1 = box
    hit: set = set()
    for i in range(int(x0 // INDEX_CELL), int(x1 // INDEX_CELL) + 1):
        for j in range(int(y0 // INDEX_CELL), int(y1 // INDEX_CELL) + 1):
            hit.update(cells.get((i, j), ()))
    return [(lines[k], k in faint) for k in sorted(hit)]


_OVERVIEW: Dict[Tuple[int, float], Tuple[object, List[Tuple[List[Point], bool]]]] = {}  # -> (lines read, drawn)


def overview_lines(net: Network, data=None) -> List[Tuple[List[Point], bool]]:
    """The whole railway drawn zoomed out, where every track would be too many and too close to tell apart: the
    tracks the trains follow, those side by side as one line (rstools.network.overview), in the network's units,
    each with whether it is drawn faint (out of use, or a heritage line)."""
    from . import overview
    got = overview.load() if data is None else data
    key = (id(got), net.north)
    kept = _OVERVIEW.get(key)
    if kept is None or kept[0] is not got:                # (an id is used again once its lines are freed)
        out = [([(flat[i] / UNIT, (net.north - flat[i + 1]) / UNIT) for i in range(0, len(flat) - 1, 2)], faint)
               for flat, faint in got["lines"]]
        _OVERVIEW.clear()
        kept = _OVERVIEW[key] = (got, out)
    return kept[1]


NEAR_TRACK = 50.0                   # metres: a detail further than this from every track is not the railway's (a tram
#                                     or Underground stop, a closed line's milepost) and is left out
_TRACK_CELL = 25.0                  # metres: the tracks' places are kept by cells of this size (walked every 10 m)


def detail_made(net: Network) -> bool:
    """The shipped details are sorted for this network's railway already (detail_in then takes no time; the first
    time takes a second or two, so a window makes them in a helper thread first: make_detail)."""
    kept = _DETAIL.get(0)
    return kept is not None and kept[0][-1] == net.north


def make_detail(net: Network, apart: bool = False) -> None:
    """The shipped details sorted for this network's railway (what detail_in does the first time); apart: in a
    helper process (rstools.isolate), whose answer comes back packed (packed_detail), so building the cells here
    never holds Python for long (growing a set of a million track cells did, 50 to 100 ms at a time, in a window's
    helper thread). Here instead if no helper can be had."""
    if not net.places:
        return
    if apart:
        from rstools import isolate
        try:
            packed = isolate.run(packed_detail, net.north, name="the railway's details")
        except Exception:      # sorted here instead
            packed = None
        if packed is not None:
            from rstools import quietgc
            with quietgc.held():                         # (half a million objects, kept: out of the collector's
                cells = unpack_detail(packed)            # sight, so no later collection looks through them)
            _DETAIL.clear()
            _DETAIL[0] = (("shipped", net.north), cells)
            return
    from rstools import quietgc
    with quietgc.held():
        detail_in(net, (0.0, 0.0, 0.0, 0.0), POINTS_FROM)


_POINT_KINDS = ("point", "end", "post", "signal", "crossing")
_LINE_KINDS = ("platforms", "tunnels", "bridges")


def packed_detail(north) -> dict:
    """In a helper process: the shipped details sorted for a railway (as detail_in), packed in arrays by kind (a
    list of tuples would be unpacked in one long step)."""
    from array import array
    net = Network()
    net.north = north
    net.places = {"_": (0.0, 0.0)}
    detail_in(net, (0.0, 0.0, 0.0, 0.0), POINTS_FROM)
    out: dict = {k: {"xy": array("d"), "more": []} for k in _POINT_KINDS}
    out.update({k: {"flat": array("d"), "ends": array("q"), "names": []} for k in _LINE_KINDS})
    for items in _DETAIL[0][1].values():
        for item in items:
            kind = item[0]
            got = out[kind]
            if kind in _LINE_KINDS:
                for x, y in item[2]:
                    got["flat"].extend((x, y))
                got["ends"].append(len(got["flat"]))
                got["names"].append(item[3])
            else:
                got["xy"].extend(item[1])
                got["more"].append(item[2:])
    return out


def unpack_detail(packed: dict) -> Dict[Tuple[int, int], List[tuple]]:
    """The cells detail_in keeps, from packed_detail's answer (a loop, which lets the window in as it goes)."""
    cells: Dict[Tuple[int, int], List[tuple]] = {}
    for kind in _POINT_KINDS:
        got = packed.get(kind) or {"xy": (), "more": []}
        xy, more = got["xy"], got["more"]
        for n, rest in enumerate(more):
            x, y = xy[2 * n], xy[2 * n + 1]
            cells.setdefault((int(x // _DETAIL_CELL), int(y // _DETAIL_CELL)), []).append((kind, (x, y)) + tuple(rest))
    for kind in _LINE_KINDS:
        got = packed.get(kind) or {"flat": (), "ends": (), "names": []}
        flat, start = got["flat"], 0
        for end, name in zip(got["ends"], got["names"]):
            line = [(flat[i], flat[i + 1]) for i in range(start, end, 2)]
            start = end
            if line:
                x, y = line[0]
                cell = (int(x // _DETAIL_CELL), int(y // _DETAIL_CELL))
                cells.setdefault(cell, []).append((kind, (x, y), line, name))
    return cells


def detail_in(net: Network, box: Tuple[float, float, float, float], k: float, data=None, osm_data=None,
              graph=None) -> Detail:
    """The details to draw in the view `box` (network units) at zoom k (pixels per 100 m): none below POINTS_FROM,
    the mileposts and signals' numbers only from POSTS_FROM. Only those near a track of `graph` (the shipped tracks
    when the shipped details are used) are kept."""
    out = Detail()
    if k < POINTS_FROM or not net.places:
        return out
    shipped = graph is None and data is None and osm_data is None
    kept = _DETAIL.get(0)                               # (only these decide the cells: a new plan's network on the
    if shipped and kept is not None and kept[0] == ("shipped", net.north):    # same railway uses them again)
        return _in_box(kept[1], box, k, out)
    from . import infra, osm
    off = None
    if shipped:                                          # (the details off the tracks, listed when the data was
        from . import detailoff                          #  built: no check against every track, about a second)
        off = detailoff.off_rails()
    if graph is None and data is None and off is None:
        from . import tracks
        graph = tracks.load()
    d = infra.load() if data is None else data
    o = osm.load() if osm_data is None else osm_data
    made_of = ("shipped", net.north) if shipped else (graph, d, o, net.north)
    if kept is None or kept[0][-1] != net.north or (not shipped and any(
            a is not b for a, b in zip(kept[0][:3], made_of[:3]))) or (shipped and kept[0] != made_of):
        cells: Dict[Tuple[int, int], List[tuple]] = {}
        from . import review
        on_rails = (osm.near_tracks(review.shown(graph), NEAR_TRACK, cell=_TRACK_CELL, step=10.0)
                    if graph and off is None else None)
        left_out = {k: set(v) for k, v in (off or {}).items()}

        def put(kind: str, e: float, n: float, *rest) -> None:
            if on_rails is not None and not on_rails(e, n):
                return
            x, y = e / UNIT, (net.north - n) / UNIT
            cells.setdefault((int(x // _DETAIL_CELL), int(y // _DETAIL_CELL)), []).append((kind, (x, y)) + rest)

        def rows(source: dict, kind: str):
            gone = left_out.get(kind, ())
            return (row for k, row in enumerate(source.get(kind, [])) if k not in gone)
        for e, n, links in rows(d, "points"):
            put("point", e, n, links)
        for e, n in rows(d, "ends"):
            put("end", e, n)
        for e, n, elr, miles in rows(d, "posts"):
            put("post", e, n, elr, miles)
        for e, n, ref in rows(o, "signals"):
            put("signal", e, n, ref)
        for e, n, name in rows(o, "crossings"):
            put("crossing", e, n, name)
        for kind in ("platforms", "tunnels", "bridges"):
            for flat, name in rows(o, kind):
                if on_rails is not None and not any(on_rails(flat[i], flat[i + 1])
                                                    for i in range(0, len(flat) - 1, 2)):
                    continue
                line = [(flat[i] / UNIT, (net.north - flat[i + 1]) / UNIT) for i in range(0, len(flat) - 1, 2)]
                if line:
                    x, y = line[0]
                    cells.setdefault((int(x // _DETAIL_CELL), int(y // _DETAIL_CELL)), []).append(
                        (kind, (x, y), line, name))
        _DETAIL.clear()
        kept = _DETAIL[0] = (made_of, cells)
    return _in_box(kept[1], box, k, out)


def _in_box(cells: Dict[Tuple[int, int], List[tuple]], box: Tuple[float, float, float, float], k: float,
            out: Detail) -> Detail:
    x0, y0, x1, y1 = box
    for i in range(int(x0 // _DETAIL_CELL), int(x1 // _DETAIL_CELL) + 1):
        for j in range(int(y0 // _DETAIL_CELL), int(y1 // _DETAIL_CELL) + 1):
            for item in cells.get((i, j), ()):
                (x, y) = item[1]
                if not (x0 <= x <= x1 and y0 <= y <= y1):
                    continue
                kind = item[0]
                if kind == "point":
                    out.points.append((item[1], item[2]))
                elif kind == "end":
                    out.ends.append(item[1])
                elif kind == "signal":
                    out.signals.append((item[1], item[2] if k >= POSTS_FROM else ""))
                elif kind == "crossing":
                    out.crossings.append((item[1], item[2]))
                elif kind in ("platforms", "tunnels", "bridges"):
                    getattr(out, kind).append((item[2], item[3]))
                elif kind == "post" and k >= POSTS_FROM:
                    out.posts.append((item[1], item[2], item[3]))
    return out


SAME_SIGNAL = 0.3                    # network units (30 m): two signals this near are one (TPS, OpenStreetMap, Live)
SAME_NUMBER = 1.0                    # ... and a Live signal and a TPS signal of the same number this near (100 m)


def signal_number(name: str) -> str:
    """A signal's number for matching a Live signal with TPS's: the digits it ends with, and a letter after them,
    without leading noughts ('T273', 'TW0273' and berth '0273' are all '273'; 'A021' is '21'), or ''."""
    m = re.search(r"(\d+)([A-Z]?)$", name or "")
    return (m.group(1).lstrip("0") + m.group(2)) if m and m.group(1).strip("0") else ""


def signal_dots(numbered: Sequence[Tuple[Point, str]], mapped: Sequence[Tuple[Point, str]],
                learned: Sequence = (), plates: Sequence[str] = ()) -> Tuple[List[Tuple[Point, str, Any]], Set[int]]:
    """One dot for each signal (stage 7 of the plan to 5.0): TPS's numbered signals (`numbered`: place, plate),
    then OpenStreetMap's (`mapped`: place, ref) only where TPS has none within SAME_SIGNAL, each with the Live
    signal (`learned`, onmap.SignalMark with x and y) nearest it within SAME_SIGNAL to colour it, if any. ([(place,
    words, its Live signal or None)], the positions in `learned` taken.) A Live signal near no dot is left to be
    drawn on its own. With `plates` (each numbered signal's plate, as `numbered` may leave its words out), a Live
    signal first takes the nearest TPS signal of its own number within SAME_NUMBER (its plate's, else its berth's:
    a signal placed from its berth can be some way from where TPS has it), and only then the nearest within
    SAME_SIGNAL (20 Dec 2026: 483 of 1,466 Live signals drawn on their own were placed at their own signal)."""
    grid: Dict[Tuple[int, int], List[int]] = {}
    dots: List[Tuple[Point, str, Any]] = []

    def near(p: Point) -> List[int]:
        cx, cy = int(p[0] // SAME_SIGNAL), int(p[1] // SAME_SIGNAL)
        return [n for i in (-1, 0, 1) for j in (-1, 0, 1) for n in grid.get((cx + i, cy + j), ())
                if math.dist(dots[n][0], p) <= SAME_SIGNAL]

    def put(p: Point, words: str) -> None:
        grid.setdefault((int(p[0] // SAME_SIGNAL), int(p[1] // SAME_SIGNAL)), []).append(len(dots))
        dots.append((p, words, None))
    for p, plate in numbered:
        put(p, plate)
    numbered_count = len(dots)
    for p, ref in mapped:
        if not any(n < numbered_count for n in near(p)):
            put(p, ref)
    taken: Set[int] = set()
    if plates:
        by_number: Dict[Tuple[int, int, str], List[int]] = {}
        for n in range(min(numbered_count, len(plates))):
            key = signal_number(plates[n])
            if key:
                p = dots[n][0]
                by_number.setdefault((int(p[0] // SAME_NUMBER), int(p[1] // SAME_NUMBER), key), []).append(n)
        for i, mark in enumerate(learned):
            key = signal_number(getattr(mark, "plate", "") or getattr(mark, "berth", ""))
            if not key:
                continue
            p = (mark.x, mark.y)
            cx, cy = int(p[0] // SAME_NUMBER), int(p[1] // SAME_NUMBER)
            free = [n for a in (-1, 0, 1) for b in (-1, 0, 1) for n in by_number.get((cx + a, cy + b, key), ())
                    if dots[n][2] is None and math.dist(dots[n][0], p) <= SAME_NUMBER]
            if free:
                n = min(free, key=lambda n: math.dist(dots[n][0], p))
                dots[n] = (dots[n][0], dots[n][1], mark)
                taken.add(i)
    for i, mark in enumerate(learned):
        if i in taken:
            continue
        p = (mark.x, mark.y)
        free = [n for n in near(p) if dots[n][2] is None]
        if free:
            n = min(free, key=lambda n: math.dist(dots[n][0], p))
            dots[n] = (dots[n][0], dots[n][1], mark)
            taken.add(i)
    return dots, taken


LIE_REACH = 3.0                     # network units (300 m): a station's line is the nearest track this near it


def lines_lie(net: Network, graph=None) -> Dict[str, float]:
    """How level the railway runs at each station, for placing its name (5.0.77): {TIPLOC: 1.0 for a line running
    straight across the map, 0.0 for one running up it}, from the nearest shipped track's heading; a station with
    no track within LIE_REACH is left out."""
    if not net.north:
        return {}
    if graph is None:
        from . import tracks
        graph = tracks.load()
    if not graph.get("edges"):
        return {}
    rail = _railway(graph, net.north)
    out: Dict[str, float] = {}
    for tip, on in net.stations.items():
        at = rail.locate(net.places[tip], LIE_REACH) if on and tip in net.places else None
        if at is not None:
            out[tip] = abs(rail.heading(at[0], at[1])[0])
    return out


def labels_apart(labels: Sequence[Tuple[float, float, str, float]], taken: Optional[list] = None,
                 cell: float = 48.0) -> List[int]:
    """Which of the labels (x, y, text, px: the text's left and baseline in screen pixels) to write so that none
    overlaps another, in the order given (the first kept where two meet): signals' numbers and mileposts crowd at
    a junction. A label's width is estimated from its length (no font is measured: this runs for each frame).
    taken: boxes (x0, y0, x1, y1) already written, kept clear too."""
    grid: Dict[Tuple[int, int], List[Tuple[float, float, float, float]]] = {}

    def cells(b):
        return [(i, j) for i in range(int(b[0] // cell), int(b[2] // cell) + 1)
                for j in range(int(b[1] // cell), int(b[3] // cell) + 1)]
    for b in taken or ():
        for c in cells(b):
            grid.setdefault(c, []).append(b)
    kept = []
    for n, (x, y, text, px) in enumerate(labels):
        box = (x - 1.0, y - px, x + 0.56 * px * len(text) + 1.0, y + 0.3 * px)
        near = cells(box)
        if any(box[0] < b[2] and b[0] < box[2] and box[1] < b[3] and b[1] < box[3]
               for c in near for b in grid.get(c, ())):
            continue
        kept.append(n)
        for c in near:
            grid.setdefault(c, []).append(box)
    return kept


def appendix_entry(net: Network, tip: str, appendix, mileages=None):
    """The Sectional Appendix location (rstools.network.appendix.Appendix.find) for a network place, by its name
    and, failing that, its route mileage; None when nothing matches or nothing has been read."""
    place = net.places.get(tip)
    if not appendix or place is None:
        return None
    found = _mileages_at(net, place, mileages)
    return appendix.find([net.names.get(tip, tip)], [(elr, m) for elr, m, _d in found[:4]])


def _mileages_at(net: Network, place: Point, mileages=None) -> list:
    from . import mileage as mileage_list
    if mileages is None:
        lines = mileage_list.load()
        mileages = mileage_list.Mileages(lines) if lines else None
    return mileages.at(*grid_of(net, place)) if mileages is not None else []


def speed_cap(net: Network, place: Point) -> int:
    """The fastest a GTR train runs at a place, in mph: 100, or 90 south of the Thames."""
    kmh = MAX_KMH_SOUTH if grid_of(net, place)[1] < THAMES else MAX_KMH
    return int(round(kmh / 1.609344))


def from_the_day_before(route) -> bool:
    """A train of the day before still running after midnight, as the network holds it beside the day's own
    (rstools.trackmap.route.still_running): a copy on the day's clock, so it starts before 00:00. It is drawn on its
    way in the small hours; it is not one of the day's trains."""
    return bool(route.points) and route.start < 0


def place_details(net: Network, tip: str, mileages=None, clock: Callable[[int], str] = str,
                  appendix=None) -> List[Tuple[str, str]]:
    """What the network knows about a place, as (heading, text) rows for its Details window: its name and TIPLOC,
    the routes (ELRs) it is on and its mileage on each (rstools.network.mileage), the day's trains through it
    (calls and passes, first and last, the busiest hour), the platforms and service groups they use, the next
    places along the rails with the distance to each, and, from the Sectional Appendix PDFs read (`appendix`), its
    line speeds (with GTR's own limit where the line allows more), signalling, signal box and electrification."""
    from rstools.naming import plural
    from . import mileage as mileage_list
    name = net.names.get(tip, tip)
    rows: List[Tuple[str, str]] = [("Place", name), ("TIPLOC", tip),
                                   ("Kind", "Station" if net.stations.get(tip) else "Junction, siding or other "
                                                                                 "timing point")]
    if tip in net.guessed:
        rows.append(("On the map", guess_text(net, tip)))
    place = net.places.get(tip)
    if place is not None:
        found = _mileages_at(net, place, mileages)
        if found:
            rows.append(("Route and mileage", "; ".join(f"{elr} {mileage_list.miles_chains(m)}"
                                                        for elr, m, _d in found[:4])))
        if appendix:
            from . import appendix as table_a
            entry = appendix.find([name], [(elr, m) for elr, m, _d in found[:4]])
            if entry is not None:
                rows.extend(table_a.details(entry, appendix.file_of(entry), speed_cap(net, place),
                                            mileage_list.miles_chains))
    calls = passes = 0
    times: List[int] = []
    plats: Counter = Counter()
    groups: Counter = Counter()
    hours: Counter = Counter()
    for r in net.routes:
        if from_the_day_before(r):                       # (counted on its own day: here it would be counted twice,
            continue                                     # and its times before midnight are yesterday's)
        for p in r.points:
            if p.loc != tip:
                continue
            t = p.time if p.time is not None else p.first
            if p.stops:
                calls += 1
            else:
                passes += 1
            if t is not None:
                times.append(int(t))
                hours[int(t) // 3600 % 24] += 1
            if p.plat:
                plats[p.plat] += 1
            groups[r.headcode[:2]] += 1
    rows.append(("Trains on this day", f"{plural(calls + passes, 'train')}: {plural(calls, 'call')}, "
                                       f"{plural(passes, 'pass', 'passes')}"))
    if times:
        rows.append(("First and last", f"{clock(min(times))} and {clock(max(times))}"))
        hour, n = max(hours.items(), key=lambda kv: (kv[1], -kv[0]))
        rows.append(("Busiest hour", f"{hour:02d}:00 to {(hour + 1) % 24:02d}:00 ({plural(n, 'train')})"))
    if plats:
        rows.append(("Platforms", ", ".join(f"{k} ({n})" for k, n in sorted(plats.items(), key=_platform_order))))
    if groups:
        rows.append(("Service groups", ", ".join(f"{g} ({n})" for g, n in groups.most_common(10))))
    for a, b in net.lines:
        if tip not in (a, b):
            continue
        other = b if a == tip else a
        shape = net.shapes.get((a, b)) or [net.places[a], net.places[b]]
        km = railway_paths.length(shape) * UNIT / 1000
        rows.append(("Next place", f"{net.names.get(other, other)}: {km:.1f} km "
                                   f"({mileage_list.miles_chains(km / 1.609344)}) along the rails"))
    return rows


def _platform_order(kv: Tuple[str, int]) -> Tuple[int, str]:
    text = kv[0]
    digits = "".join(ch for ch in text if ch.isdecimal())
    return (int(digits) if digits else 999, text)


def trains_at(net: Network, t: float, day: Optional[int] = None) -> List[Spot]:
    """Every train running at t (seconds from the day's midnight) on `day` (0 = Monday; None: every train), where
    it is by the plan: between two placed points in proportion to the time, or standing at one."""
    out: List[Spot] = []
    for i, (r, (times, where)) in enumerate(zip(net.routes, net.timelines)):
        if len(times) < 1:
            continue
        # (one that started the day before and runs on past midnight is on its way too: its times run past 24:00)
        if day is not None and times[-1] > DAY and r.runs((day - 1) % 7) and times[0] <= t + DAY <= times[-1]:
            out.extend(_spot_at(i, times, where, t + DAY))
        elif times[0] <= t <= times[-1] and (day is None or r.runs(day)):
            out.extend(_spot_at(i, times, where, t))
    return out


def _spot_at(i: int, times: Sequence[float], where: Sequence[Point], t: float) -> List[Spot]:
    """The route's train at t on its timeline (trains_at's own rule), as a list of one."""
    k = bisect.bisect_right(times, t)
    if k >= len(times):
        x, y = where[-1]
        prev = where[-2] if len(where) > 1 else where[-1]
        return [Spot(i, x, y, math.atan2(y - prev[1], x - prev[0]), True)]
    (ax, ay), (bx, by) = where[k - 1], where[k]
    ta, tb = times[k - 1], times[k]
    frac = (t - ta) / (tb - ta) if tb > ta else 0.0
    standing = (ax, ay) == (bx, by)
    heading = math.atan2(by - ay, bx - ax) if not standing else _heading_from(where, k)
    return [Spot(i, ax + (bx - ax) * frac, ay + (by - ay) * frac, heading, standing)]


def _heading_from(where: Sequence[Point], k: int) -> float:
    """Which way a train standing at where[k] faces: towards the next different place, else from the last one."""
    here = where[k]
    nxt = next((p for p in where[k:] if p != here), None)
    if nxt is not None:
        return math.atan2(nxt[1] - here[1], nxt[0] - here[0])
    prev = next((p for p in reversed(where[:k]) if p != here), here)
    return math.atan2(here[1] - prev[1], here[0] - prev[0])


def train_at(spots: Sequence[Spot], point: Point, reach: float) -> Optional[Spot]:
    """The train nearest `point` within `reach` (network units), or None."""
    best, best_d = None, reach
    for s in spots:
        d = math.hypot(s.x - point[0], s.y - point[1])
        if d <= best_d:
            best, best_d = s, d
    return best


def place_at(net: Network, point: Point, reach: float) -> Optional[str]:
    """The place (TIPLOC) nearest `point` within `reach`, stations before other points; or None."""
    best, best_d = None, reach
    for tip, (x, y) in net.places.items():
        d = math.hypot(x - point[0], y - point[1]) * (1.0 if net.stations.get(tip) else 1.5)
        if d <= best_d:
            best, best_d = tip, d
    return best


def card(net: Network, spot: Spot, t: float, clock: Callable[[int], str] = str) -> List[Tuple[str, str]]:
    """What the card beside a train says: (text, kind) rows, kind 'title' or ''. Its headcode and where it runs
    from and to, where it is now, its next stop and when, and the units working it."""
    r = net.routes[spot.index]
    pts = r.points
    first, last = (pts[0].name, pts[-1].name) if pts else ("", "")
    rows: List[Tuple[str, str]] = [(f"{r.headcode} {first} to {last}", "title")]
    w = r.where(t)
    if w.state == "at" and pts:
        p = pts[w.index]
        rows.append((f"At {p.name}" + (f", platform {p.plat}" if p.plat else "") + f": leaves {clock(p.time)}", ""))
    elif w.state == "moving" and pts:
        rows.append((f"Between {pts[w.index].name} and {pts[w.next].name}", ""))
    if w.state == "moving" and pts:
        rows.append(speed_row(leg_speed(net, *_placed_around(net, pts, w.index, w.next)), spot.x, spot.y,
                               net.north))
    nxt = next((p for p in pts if p.stops and p.first > t), None)
    if nxt is not None:
        rows.append((f"Next stop {nxt.name} at {clock(nxt.first)}", ""))
    rows.append((f"{'Left' if t >= r.start else 'Leaves'} {first} at {clock(r.start)}", ""))
    rows.append((f"{'Arrived at' if t >= r.end else 'Arrives'} {last} at {clock(r.end)}", ""))
    if r.units:
        from rstools.trackmap.route import formation_text
        rows.append((formation_text(r), ""))
    if getattr(r, "operator", ""):
        rows.append((f"Operator {r.operator}", ""))
    rows += [(said, "") for said in guesses_of(net, r)]
    return rows


def _placed_around(net: Network, pts: Sequence, i: int, j: int) -> Tuple:
    """The nearest points of a route at or before i and at or after j that are placed on the network at different
    places (a timing point with no place, or a siding at its station's place, gives no speed of its own)."""
    a = next((pts[k] for k in range(i, -1, -1) if pts[k].loc in net.places), pts[i])
    here = net.places.get(a.loc)
    b = next((pts[k] for k in range(j, len(pts)) if pts[k].loc in net.places and net.places[pts[k].loc] != here),
             pts[j])
    return a, b


def leg_speed(net: Network, a, b) -> int:
    """A train's average speed (mph) between two points of its route, by the way along the rails drawn and the
    times planned (0 when not known)."""
    if a.loc not in net.places or b.loc not in net.places or a.time is None:
        return 0
    way = shape_of(net.shapes, a.loc, b.loc) or [net.places[a.loc], net.places[b.loc]]
    metres = sum(math.dist(p, q) for p, q in zip(way, way[1:])) * UNIT
    secs = (b.first if b.first is not None else b.time) - a.time
    return round(metres / secs * 3.6 / 1.609344) if secs and secs > 0 and metres > 0 else 0


def speed_row(mph: float, x: float, y: float, north: float, what: str = "Average speed on this stretch"
              ) -> Tuple[str, str]:
    """A card's row for a train's speed, with the line speed where it is (rstools.network.linespeed, once read)."""
    from rstools.network.linespeed import line_speed_at
    line = line_speed_at(x, y, north, build=False) if north else 0
    said = f"{what}: {round(mph)} mph" if mph > 0 else f"{what}: not known"
    return (said + (f" (line speed {line} mph)" if line else ""), "")


def journey_rows(net: Network, index: int, t: float, clock: Callable[[int], str] = str,
                 here: Optional[Point] = None
                 ) -> Tuple[str, List[str], List[Tuple[str, str, str, str, str]], Optional[int]]:
    """A train of the plan for the panel: its title, lines in words (its speed between two points when `here`, its
    place on the map, is given), each point's (place, platform, planned, '', '') and the row it is at or last
    passed at t."""
    r = net.routes[index]
    pts = r.points
    title = f"{r.headcode} {pts[0].name} to {pts[-1].name}" if pts else r.headcode
    lines = [f"Runs {clock(r.start)} to {clock(r.end)}"]
    w = r.where(t)
    if here is not None and w.state == "moving" and pts:
        lines.append(speed_row(leg_speed(net, *_placed_around(net, pts, w.index, w.next)), here[0], here[1],
                               net.north)[0])
    if r.units:
        from rstools.trackmap.route import formation_text
        lines.append(formation_text(r))
    if getattr(r, "operator", ""):
        lines.append(f"Operator {r.operator}")
    lines += guesses_of(net, r)
    rows = []
    for p in pts:
        if p.stops and p.first is not None and p.time is not None and p.first != p.time:
            planned = f"{clock(p.first)} – {clock(p.time)}"
        elif p.stops:
            planned = clock(p.time if p.time is not None else p.first)
        else:
            planned = f"pass {clock(p.time if p.time is not None else p.first)}"
        rows.append((p.name, p.plat or "", planned, "", ""))
    w = r.where(t)
    at = w.index if pts and w.state in ("at", "moving") else (len(pts) - 1 if pts and t >= r.end else None)
    return title, lines, rows, at


def find(net: Network, text: str, t: float, day: Optional[int]) -> Tuple[str, object]:
    """What the Find box's text is on the network: ('train', Spot) for a train running now, ('route', index) for
    one of the day not running at t, ('place', TIPLOC), or ('', message)."""
    q = text.strip()
    if not q:
        return "", ""
    m = re.match(r"^\s*(\d[A-Z]\d{2})(?![0-9])", q, re.I)       # '1A01' or a full train ID ('1A01XX')
    if m:
        code = m.group(1).upper()
        now = {s.index: s for s in trains_at(net, t, day)}
        mine = [i for i, r in enumerate(net.routes) if r.headcode.upper() == code and (day is None or r.runs(day))]
        hit = next((now[i] for i in mine if i in now), None)
        if hit is not None:
            return "train", hit
        if mine:
            return "route", mine[0]
        return "", f"No train {code} runs on this day."
    folded = _norm(q)
    if not folded:                                  # punctuation only: no place is called that
        return "", f"No train or place called {q} is on the network."
    order = sorted(net.places, key=lambda tip: (not net.stations.get(tip), -net.stops[tip]))
    for test in (lambda n: n == folded, lambda n: n.startswith(folded), lambda n: folded in n):
        hit_tip = next((tip for tip in order if test(_norm(net.names.get(tip, tip)))), None)
        if hit_tip is not None:
            return "place", hit_tip
    return "", f"No train or place called {q} is on the network."


def merged(*groups: Sequence) -> List:
    """The trains of several plans together (the GTR XML shown, more Attune XMLs of GTR, other operators' files),
    each train once: one in two files (the same ID, first place and start) is kept from the first."""
    seen = set()
    out = []
    for group in groups:
        for r in group:
            key = (r.train, r.points[0].loc if r.points else "", r.start, getattr(r, "operator", ""))
            if key in seen:
                continue
            seen.add(key)
            out.append(r)
    return out


def colour_of(route, default: str, others: Optional[Dict[str, str]] = None) -> str:
    """A train's colour: GTR's brands by unit (Southern, Gatwick Express, Thameslink, Great Northern), another
    operator's its own (as the track map's legend gives it), else grey."""
    from rstools.trackmap.operators import colour, route_key, route_operator
    op = getattr(route, "operator", "")
    if op:
        return (others or {}).get(route_key(route), "#8A8A8A")
    return colour(route_operator(route.fleets, route.units, route.headcode), default)


# ------------------------------------------------------------------------------------------- a track's name
def track_card(graph: dict, north: float, here: Point, reach: float) -> List[Tuple[str, str]]:
    """A hover card's rows (text, kind) for the track nearest a point of the map (network units), within reach:
    its name from Network Rail's track ID (*Up main*), its ELR and track ID, the mileage there and a third
    party's share. Empty when no track with a track model row is that near."""
    if not graph or not graph.get("edges") or not graph.get("info"):
        return []
    rail = _railway(graph, north)
    got = rail.locate(here, reach)
    if got is None or rail.info is None:
        return []
    k, along, _at, _d = got
    tag = rail.info[k]
    if not tag:
        return []
    elr, tid, third, m0, m1 = tag
    from .mileage import miles_chains
    words = track_list.track_words(tid)
    if words.startswith("Both ways "):
        words = words[len("Both ways "):] + ", both ways"
    rows = [((words[:1].upper() + words[1:]) if words else "Track", "title")]
    rows.append((f"{elr}, track {tid}" if tid and tid != "9999" else elr, ""))
    total = rail.runs[k][-1] or 1.0
    miles = m0 + (m1 - m0) * along / total
    if miles >= 0:
        rows.append((f"Mileage: {miles_chains(miles)}", ""))
    if third:
        rows.append((f"Owned by a third party ({third}%)" if third < 100 else "Owned by a third party", ""))
    rows.append(("From Network Rail's track model", ""))
    return rows


def platform_label(pts: Sequence[Point], ref: str) -> Optional[Tuple[Point, str]]:
    """Where a platform's number is written (the middle of its outline, by length) and the number as written:
    OpenStreetMap's ref, an island's two numbers joined with a slash (1;2 is 1/2). None without a number."""
    text = "/".join(p.strip() for p in (ref or "").replace(",", ";").split(";") if p.strip())
    if not text or not pts or len(text) > 8:
        return None
    run = [0.0]
    for p, q in zip(pts, pts[1:]):
        run.append(run[-1] + math.dist(p, q))
    half = run[-1] / 2
    for i in range(1, len(pts)):
        if run[i] >= half:
            step = run[i] - run[i - 1]
            t = (half - run[i - 1]) / step if step else 0.0
            return ((pts[i - 1][0] + (pts[i][0] - pts[i - 1][0]) * t, pts[i - 1][1] + (pts[i][1] - pts[i - 1][1]) * t),
                    text)
    return pts[0], text
