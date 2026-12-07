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
from collections import Counter
from dataclasses import dataclass, field
from typing import Callable, Dict, List, Optional, Sequence, Tuple

from . import stations as station_list

Point = Tuple[float, float]
UNIT = 100.0                        # metres in a network unit
LONG_GAP = 600.0                    # a line between two points further apart than this (60 km) is not drawn
END_STEP = 8.0                      # a depot or sidings past the end of the line: this far (800 m) beyond it
NEAR_STATION = 25.0                 # a point named after a station is put no further than this (2.5 km) from it
DAY = 86400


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
_GENERIC = {"north", "south", "east", "west", "upper", "lower", "new", "old", "great", "little", "st", "saint",
            "london", "kings", "port", "high", "low", "the"}


class _Names:
    """Stations' names ((name, TIPLOC)) made ready once for finding the one a timing point is named after. With
    `unique`, a name two stations share far apart ('London Road' at Brighton and at Guildford) finds neither."""

    def __init__(self, candidates: Sequence[Tuple[str, str]], places: Optional[Dict[str, Point]] = None,
                 unique: bool = False):
        self.full: Dict[str, Optional[str]] = {}
        firsts: Dict[str, List[str]] = {}
        for cname, tip in candidates:
            for v in _variants(cname):
                had = self.full.setdefault(v, tip)
                if unique and had is not None and had != tip and places is not None \
                        and math.dist(places[had], places[tip]) > NEAR_STATION:
                    self.full[v] = None
            firsts.setdefault(_norm(cname).split(" ", 1)[0], []).append(tip)
        self.firsts = firsts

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


def _named_after(name: str, candidates: Sequence[Tuple[str, str]], loose: bool = True) -> Optional[str]:
    """The station (TIPLOC) of `candidates` a timing point's name starts with (see _Names.match)."""
    return _Names(candidates).match(name, loose)[0]


@dataclass
class Network:
    places: Dict[str, Point] = field(default_factory=dict)        # TIPLOC -> (x, y) in network units
    names: Dict[str, str] = field(default_factory=dict)           # TIPLOC -> its name
    stops: Counter = field(default_factory=Counter)               # TIPLOC -> calls made there (for names' size)
    stations: Dict[str, bool] = field(default_factory=dict)       # TIPLOC -> a station (else a junction or siding)
    lines: List[Tuple[str, str]] = field(default_factory=list)    # the pairs of points trains run between
    routes: List = field(default_factory=list)                    # the trains (route.Route)
    unplaced: List[str] = field(default_factory=list)             # points left out (trains run past them)
    timelines: List[Tuple[List[float], List[Point]]] = field(default_factory=list)   # per route: times, places

    @property
    def box(self) -> Tuple[float, float, float, float]:
        """(x0, y0, x1, y1) round every place."""
        if not self.places:
            return 0.0, 0.0, 1.0, 1.0
        xs = [p[0] for p in self.places.values()]
        ys = [p[1] for p in self.places.values()]
        return min(xs), min(ys), max(xs), max(ys)


@dataclass
class Spot:
    """A train at a moment: which route, where, which way it is heading (radians), and if it stands at a point."""
    index: int
    x: float
    y: float
    heading: float
    standing: bool


def build(routes: Sequence, stations: Optional[Dict[str, station_list.Station]] = None) -> Network:
    """The network of these trains (see the module's note)."""
    stations = station_list.load() if stations is None else stations
    net = Network(routes=list(routes))
    if not routes:
        return net
    north = max((n for _name, _e, n in stations.values()), default=0.0)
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
    # else between its placed neighbours on the routes, by time (the median of every route through it: one odd
    # timing does not move it)
    sums: Dict[str, List[Point]] = {}
    for r in routes:
        pts = r.points
        known = [i for i, p in enumerate(pts) if p.loc in net.places]
        for a, b in zip(known, known[1:]):
            if b - a < 2:
                continue
            (ax, ay), (bx, by) = net.places[pts[a].loc], net.places[pts[b].loc]
            ta, tb = pts[a].time, pts[b].first
            for k in range(a + 1, b):
                frac = (pts[k].first - ta) / (tb - ta) if tb > ta else (k - a) / (b - a)
                frac = min(max(frac, 0.0), 1.0)
                sums.setdefault(pts[k].loc, []).append((ax + (bx - ax) * frac, ay + (by - ay) * frac))
    for tip, found in sums.items():
        if tip not in net.places and found:
            net.places[tip] = (statistics.median(x for x, _y in found), statistics.median(y for _x, y in found))
            # a signal or junction named after a station (not after a line) is near it, whatever the timings say
            named = None if _LINE.search(net.names[tip]) else ours.match(net.names[tip], loose=False)[0]
            if named is not None:
                net.places[tip] = _within(net.places[named], net.places[tip], NEAR_STATION)
    # a route's first or last points beyond its placed ones (a depot or sidings): just past the end of the line
    beyond: Dict[str, List[float]] = {}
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
                s = beyond.setdefault(tip, [0.0, 0.0, 0.0])
                s[0] += ix + (ix - ox) / length * END_STEP * step
                s[1] += iy + (iy - oy) / length * END_STEP * step
                s[2] += 1
    for tip, (sx, sy, n) in beyond.items():
        if tip not in net.places and n:
            net.places[tip] = (sx / n, sy / n)
    # last, a point on a short move with one placed point (empty stock to its sidings: 'Peterboro Nene C.H.S'):
    # at the nearest placed point along its route
    for r in routes:
        pts = r.points
        for k, p in enumerate(pts):
            if p.loc in net.places:
                continue
            near = sorted((abs(i - k), i) for i, q in enumerate(pts) if q.loc in net.places)
            if near:
                net.places[p.loc] = net.places[pts[near[0][1]].loc]
    net.unplaced = sorted(t for t in net.names if t not in net.places)
    seen = set()
    for r in routes:
        placed = [p.loc for p in r.points if p.loc in net.places]
        for a, b in zip(placed, placed[1:]):
            if a == b:
                continue
            key = (a, b) if a < b else (b, a)
            if key in seen:
                continue
            (ax, ay), (bx, by) = net.places[a], net.places[b]
            if math.hypot(bx - ax, by - ay) <= LONG_GAP:
                seen.add(key)
                net.lines.append(key)
    net.timelines = [_timeline(r, net.places) for r in routes]
    return net


def _timeline(route, places: Dict[str, Point]) -> Tuple[List[float], List[Point]]:
    """A route's placed points as times and places: arriving and leaving (standing between), in time order."""
    times: List[float] = []
    where: List[Point] = []
    for p in route.points:
        pos = places.get(p.loc)
        if pos is None:
            continue
        for t in ((p.first, p.time) if p.time != p.first else (p.time,)):
            if times and t < times[-1]:
                t = times[-1]
            times.append(float(t))
            where.append(pos)
    return times, where


def trains_at(net: Network, t: float, day: Optional[int] = None) -> List[Spot]:
    """Every train running at t (seconds from the day's midnight) on `day` (0 = Monday; None: every train), where
    it is by the plan: between two placed points in proportion to the time, or standing at one."""
    out: List[Spot] = []
    for i, (r, (times, where)) in enumerate(zip(net.routes, net.timelines)):
        if len(times) < 1 or t < times[0] or t > times[-1] or (day is not None and not r.runs(day)):
            continue
        k = bisect.bisect_right(times, t)
        if k >= len(times):
            x, y = where[-1]
            prev = where[-2] if len(where) > 1 else where[-1]
            out.append(Spot(i, x, y, math.atan2(y - prev[1], x - prev[0]), True))
            continue
        (ax, ay), (bx, by) = where[k - 1], where[k]
        ta, tb = times[k - 1], times[k]
        frac = (t - ta) / (tb - ta) if tb > ta else 0.0
        standing = (ax, ay) == (bx, by)
        heading = math.atan2(by - ay, bx - ax) if not standing else _heading_from(where, k)
        out.append(Spot(i, ax + (bx - ax) * frac, ay + (by - ay) * frac, heading, standing))
    return out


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
    nxt = next((p for p in pts if p.stops and p.first > t), None)
    if nxt is not None:
        rows.append((f"Next stop {nxt.name} at {clock(nxt.first)}", ""))
    rows.append((f"{'Left' if t >= r.start else 'Leaves'} {first} at {clock(r.start)}", ""))
    rows.append((f"{'Arrived at' if t >= r.end else 'Arrives'} {last} at {clock(r.end)}", ""))
    if r.units:
        fleets = list(r.fleets) + [""] * len(r.units)
        rows.append((" + ".join(f"{f} {u}".strip() for f, u in zip(fleets, r.units)), ""))
    if getattr(r, "operator", ""):
        rows.append((f"Operator {r.operator}", ""))
    return rows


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
    from rstools.trackmap.operators import colour, route_operator
    op = getattr(route, "operator", "")
    if op:
        return (others or {}).get(op, "#8A8A8A")
    return colour(route_operator(route.fleets, route.units, route.headcode), default)
