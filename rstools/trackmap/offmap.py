"""Places no track map draws, shown on a page that draws a place next to them: a marker on the track the trains
take there - between the two neighbours its trains run between, where the page draws both (Stewarts Lane Jn,
between Battersea Pier Jn and Stewarts Lane depot), else at the end of the line leaving the page towards it.

A unit standing there (a train reversing at a junction or a depot's entry off the maps) is then counted at that
marker, as a depot's units are, rather than left out."""
from __future__ import annotations

import math
from typing import Dict, List, Mapping, Optional, Sequence, Tuple

from .pdfmap import MapPage, Point
from .scene import GENERIC, Road, _along, _length, _words

_GRAPHS: Dict[int, tuple] = {}
POINTER_REACH = 60.0                    # a pointer to a place off the map is marked on a track this near it
Neighbours = Mapping[str, Sequence[Tuple[str, str]]]     # TIPLOC -> the (TIPLOC, name) its trains call at either side


_KIND = {"jn", "junction", "depot", "tmd", "t&rsmd", "rsmd", "t", "sidings", "siding", "sdgs", "sid", "cs", "chs",
         "csd", "loop", "nx", "the", "of"}        # words saying what a place is, not which


def _own_words(name: str) -> set:
    """A place's name's own words ('Stewarts Lane Jn': stewarts, lane), at least two, else empty."""
    words = {w for w in _words(name) if w not in _KIND and w not in GENERIC and not w.isdecimal()}
    return words if len(words) >= 2 else set()


def neighbours(xml, locs: Sequence[str]) -> Dict[str, List[Tuple[str, str]]]:
    """For each location, the other locations the XML's trains call at just before or after it, commonest first."""
    want = set(locs)
    count: Dict[str, Dict[str, int]] = {loc: {} for loc in locs}
    for tr in xml.trains.values():
        calls = [c.loc for c in tr.calls]
        for i, loc in enumerate(calls):
            if loc not in want:
                continue
            for j in (i - 1, i + 1):
                if 0 <= j < len(calls) and calls[j] != loc:
                    count[loc][calls[j]] = count[loc].get(calls[j], 0) + 1
    return {loc: [(n, xml.locations.get(n, n)) for n, _k in sorted(c.items(), key=lambda x: (-x[1], x[0]))]
            for loc, c in count.items()}


def _graph(page: MapPage):
    from .running import TrackGraph
    kept = _GRAPHS.get(id(page))
    if kept is None or kept[0] is not page:
        if len(_GRAPHS) > 8:
            _GRAPHS.clear()
        kept = (page, TrackGraph(page))
        _GRAPHS[id(page)] = kept
    return kept[1]


def marker(page: MapPage, map_name: str, loc: str, name: str, near: Sequence[Tuple[str, str]]) -> Optional[Point]:
    """Where to mark a location the page does not draw (mark)."""
    got = mark(page, map_name, loc, name, near)
    return got[1] if got is not None else None


def mark(page: MapPage, map_name: str, loc: str, name: str,
         near: Sequence[Tuple[str, str]]) -> Optional[Tuple[int, Point]]:
    """Where to mark a location the page does not draw, and how surely: (2, halfway along the drawn way between two
    of its neighbours the page draws); else, with one drawn, (1, the end of the line leaving the page towards the
    location - or towards its other neighbour - nearest that neighbour); None when the page draws none of them."""
    from .occupancy import parent_of
    from .running import Places, book_of
    graph = _graph(page)
    stations = {n: parent_of({n: nm}, nm) for n, nm in near}
    places = Places(page, graph, {}, stations, book_of(map_name))
    drawn = [(n, nm, p) for n, nm in near for p in [places.where(n, nm)] if p is not None]
    seen: List[Point] = []
    for _n, _nm, p in drawn:
        if all(math.dist(p, q) > 5.0 for q in seen):
            seen.append(p)
    if len(seen) >= 2:                              # between two neighbours the page draws
        way = graph._run(seen[0], seen[1], 4 * math.dist(seen[0], seen[1]) + 150) or \
            graph._search(seen[0], seen[1], 4 * math.dist(seen[0], seen[1]) + 150)
        if way:
            return 2, _along(way, _length(way) / 2)
    if not seen:
        return None
    here = seen[0]
    own = _own_words(name)
    if own:                                         # a pointer writing its own words ('To Stewarts Lane Depot' for
        ends = [e for x in places.exits() if any(own <= set(_words(v)) for v in x.names) for e in x.ends]
        if ends:                                    # Stewarts Lane Jn)
            return 1, min(ends, key=lambda e: math.dist(e, here))
        from .scene import _pointer
        for lb in page.labels:                      # (its lines drawn in a colour that is not a running line's:
            if own <= set(_words(lb.text)) and _pointer(page, lb):     # by the pointer itself, on the track
                hit = graph.snap((lb.x, lb.y), POINTER_REACH)          # nearest it)
                return 1, hit[2] if hit is not None else (lb.x, lb.y)
    for n, nm in [(loc, name)] + [(n, nm) for n, nm in near if all(d[0] != n for d in drawn)]:
        ends = [e for x in places._hit(n, nm) for e in x.ends]
        if ends:                                    # the line leaving the page towards it
            return 1, min(ends, key=lambda e: math.dist(e, here))
    return None


def markers(page: MapPage, map_name: str, keys: Sequence[Tuple[str, str]], names: Mapping[str, str],
            near: Neighbours) -> Dict[Tuple[str, str], Road]:
    """A marker road (counted as a depot's units are) for each key whose location the page does not draw but marks
    by its neighbours (marker); {} for keys with none."""
    out: Dict[Tuple[str, str], Road] = {}
    spots: Dict[str, Optional[Point]] = {}
    for key in keys:
        loc = key[0]
        if loc not in spots:
            spots[loc] = marker(page, map_name, loc, names.get(loc, loc), near.get(loc, ()))
        spot = spots[loc]
        if spot is not None:
            out[key] = Road(key, f"{names.get(loc, loc)} (off the map)", [spot], depot=True)
    return out
