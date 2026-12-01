"""Where a unit stands at a station the XML gives no platform for: on the platform of the line its train runs in on
(its direction of travel), as the drawn track joins the station to the train's timing points either side.

West Worthing, Polegate and Newhaven Harbour have two platforms each and the XML names neither: a train from
Brighton stands on the line it came in on. Moving trains already pick such a platform the same way
(running.Places.route_points); this does it for the units standing there."""
from __future__ import annotations

from typing import Dict, List, Optional, Sequence, Tuple

from .occupancy import END, Stand
from .pdfmap import Label, MapPage, Point, norm_place, place_variants
from .scene import anchor_of, own_platforms

_GRAPHS: Dict[int, tuple] = {}


def _platforms(page: MapPage, place: str, loc: str, name: str) -> Dict[Tuple[str, str], Label]:
    """The station's own platform labels on the page ({} for a junction, or with no anchor)."""
    from .route import is_junction
    if is_junction(name) or norm_place(name) not in place_variants(place):
        return {}                                   # (a junction, or a siding of the place: not its platforms)
    anchor = anchor_of(page, place, [loc]) or anchor_of(page, name, [loc])
    return dict(own_platforms(page.labels, anchor)) if anchor is not None else {}


def chosen_by_direction(page: MapPage, place: str, loc: str, name: str) -> bool:
    """A stand with no platform at this location is put on a platform by its train's direction on this page: the
    page draws two or more of the station's own platforms."""
    return len(_platforms(page, place, loc, name)) >= 2


def _point_of(route, loc: str, t: int, arriving: bool) -> Optional[int]:
    """The index of the route's timing point at `loc` nearest time t (its arrival, or its departure)."""
    best: Optional[Tuple[int, int]] = None
    for i, p in enumerate(route.points):
        if p.loc != loc:
            continue
        when = p.first if arriving else p.time
        gap = min(abs(when - t), abs(when - t - 86400), abs(when - t + 86400))
        if best is None or gap < best[0]:
            best = (gap, i)
    return best[1] if best is not None else None


def by_direction(page: MapPage, map_name: str, xml_path: str, day: int, found: Sequence[Stand], place: str,
                 names: Dict[str, str]) -> int:
    """Give each stand with no platform at a station whose platforms the page draws (chosen_by_direction) the
    platform its train runs in on - or out from, for a unit there from the start of the day - by the drawn track
    from the train's timing points either side. A stand whose train cannot be followed there keeps no platform.
    How many were given one."""
    from .route import routes_for
    from .running import Places, TrackGraph, book_of, places_of
    todo = [s for s in found if not s.plat and not s.passing and (s.arrived_as or s.leaves_as)]
    if not todo or not xml_path:
        return 0
    plats: Dict[str, Dict[Tuple[str, str], Label]] = {}
    for s in todo:
        if s.loc not in plats:
            plats[s.loc] = _platforms(page, place, s.loc, names.get(s.loc, s.loc))
    todo = [s for s in todo if len(plats[s.loc]) >= 2]
    if not todo:
        return 0
    kept = _GRAPHS.get(id(page))
    if kept is None or kept[0] is not page:
        if len(_GRAPHS) > 8:
            _GRAPHS.clear()
        kept = (page, TrackGraph(page))
        _GRAPHS[id(page)] = kept
    graph = kept[1]
    stations: Dict[str, str] = {}                   # TIPLOC -> its station, by the trains' own names
    places = Places(page, graph, {}, stations, book_of(map_name))
    spots_of: Dict[str, List[Tuple[Point, str]]] = {}
    for loc, labels in plats.items():                # each platform where the track network has it
        got: List[Tuple[Point, str]] = []
        for (num, part), lb in labels.items():
            hit = graph.snap((lb.x, lb.y))
            if hit is not None:
                got.append((hit[2], num + part))
        spots_of[loc] = got
    done = 0
    for s in todo:
        tries = [(s.arrived_as, s.start, True)] if s.arrived_as else []
        if s.leaves_as and s.end < END:             # its train in, else its train out (empty stock in from a
            tries.append((s.leaves_as, s.end, False))   # siding: the way it leaves)
        for headcode, t, arriving in tries:
            choice = ""
            for route in routes_for(xml_path, headcode, day, near=t):
                i = _point_of(route, s.loc, t, arriving)
                if i is None:
                    continue
                for loc, station in places_of(route.points).items():
                    stations.setdefault(loc, station)
                choice = _best_platform(places, route, i, spots_of[s.loc])
                break
            if choice:
                s.plat = choice
                done += 1
                break
    return done


def _ends_toward(places, pts, order, spots=None) -> Tuple[List[Point], Optional[int]]:
    """The first of the points `order` (indexes) drawn on the page - where the route has it (`spots`), else all its
    places (options) - or, when none is, the ends of the page's exits toward the first one that has any: (the
    points, that point's index)."""
    for j in order:
        if spots is not None:
            here = [spots[j]] if spots[j] is not None else []
        else:
            here = places.options(pts[j].loc, pts[j].name, pts[j].plat)
        if here:
            return list(here), j
    for j in order:
        ends = [e for x in places._hit(pts[j].loc, pts[j].name) for e in x.ends]
        if ends:
            return ends, j
    return [], None


def _best_platform(places, route, i: int, platforms: Sequence[Tuple[Point, str]]) -> str:
    """Of the station's platforms (where the network has each), the one the route's train runs to from its timing
    point before and on to its point after along the drawn tracks - or from and to the page's edge towards them
    (running.Places, as a moving train's platform is chosen); '' when none does better than the others."""
    from .running import _booked
    pts = route.points
    back, jb = _ends_toward(places, pts, range(i - 1, max(-1, i - 13), -1), places.route_points(route))
    ahead, ja = _ends_toward(places, pts, range(i + 1, min(len(pts), i + 13)))
    if not back and not ahead:
        return ""
    scored = []
    for c, plat in platforms:                       # (joined from the point before, on to the point after; of
        score, way = 0, 0.0                         # equals the one reached the shortest way: staying on the
        if back and jb is not None:                 # train's own line, not over a crossover to the other)
            got = _shortest(places, back, [c], _booked(pts, jb, i))
            if got is not None:
                score, way = score + 2, way + got
        if ahead and ja is not None:
            got = _shortest(places, [c], ahead, _booked(pts, i, ja))
            if got is not None:
                score, way = score + 2, way + got
        scored.append((-score, way, plat))
    scored.sort()
    if not scored or scored[0][0] >= 0 or (len(scored) > 1 and scored[1][:2] == scored[0][:2]):
        return ""                                   # (not joined, or joined alike: not guessed)
    return scored[0][2]


def _shortest(places, starts: Sequence[Point], ends: Sequence[Point], line) -> Optional[float]:
    """The length of the shortest train way from one of `starts` to one of `ends` (None: none)."""
    import math
    best: Optional[float] = None
    for a in starts:
        for b in ends:
            far = max(4 * math.dist(a, b) + 150, 2 * ((places.page.width or 0.0) + (places.page.height or 0.0)))
            way = places.graph._run(a, b, far, line)
            if way:
                size = sum(math.dist(p, q) for p, q in zip(way, way[1:]))
                best = size if best is None else min(best, size)
    return best
