"""Pages drawn twice: the same drawing in two books (Kent 56-77 are Sussex 96-106; Sussex 100 is Wessex 9), twice in
one book (Kent 4), or as a track-circuit copy (the East Midlands and LNE books' 'Back' pages repeat their pages with
each track circuit coloured). Only one copy of each is offered for a place: the one finding most of its platforms and
roads, else the better joined (fewer separate pieces of track), else the plainer (fewer names: not the track
circuits' numbers, which the window would write over the map), else the newer book's (engine.choose_pages, trim).

Two pages are copies when most of the names written once on the smaller are written at the same place on the other
(COPY_SHARE of them, at least COPY_NAMES): the drawings of two books differ in their tracks' colours and joins, not
in where their names are."""
from __future__ import annotations

import collections
import os
import threading
from typing import Dict, List, Mapping, Sequence, Tuple

from .pdfmap import MapPage, TrackMapError

COPY_SHARE = 0.6                    # of the smaller page's names written once, this share at the same place ...
COPY_NAMES = 8                      # ... and at least this many: the same drawing
SAME_PLACE = 3.0                    # a name this near the same place on both pages (points)
RARE = 8                            # pages are compared when they share one of each one's rarest names

Key = Tuple[str, int]               # (kept map's name, page index)
_CACHE: Dict[tuple, Dict[Key, int]] = {}
_QUALITY: Dict[Tuple[str, int, int], Tuple[float, ...]] = {}
_LOCK = threading.Lock()


def _names(p: MapPage) -> Dict[str, Tuple[float, float]]:
    """The page's names written once (two letters or more), and where."""
    count = collections.Counter(lb.text.strip() for lb in p.labels)
    return {lb.text.strip(): (lb.x, lb.y) for lb in p.labels
            if count[lb.text.strip()] == 1 and len(lb.text.strip()) >= 2}


def _same_drawing(a: Mapping[str, Tuple[float, float]], b: Mapping[str, Tuple[float, float]]) -> bool:
    shared = [t for t in a if t in b]
    if len(shared) < COPY_NAMES:
        return False
    at = sum(1 for t in shared if abs(a[t][0] - b[t][0]) <= SAME_PLACE and abs(a[t][1] - b[t][1]) <= SAME_PLACE)
    return at >= COPY_NAMES and at >= COPY_SHARE * min(len(a), len(b))


def groups(maps: Mapping[str, Sequence[MapPage]]) -> Dict[Key, int]:
    """Each page that has a copy among the kept maps' pages -> its group of copies (a number); pages with none are
    left out. Worked out once for the same pages."""
    stamp = tuple((n, id(pages), len(pages)) for n, pages in sorted(maps.items()))
    with _LOCK:
        got = _CACHE.get(stamp)
    if got is not None:
        return got
    pages: List[Tuple[Key, MapPage, Dict[str, Tuple[float, float]]]] = []
    for n, ps in maps.items():
        for p in ps:
            named = _names(p)
            if len(named) >= COPY_NAMES and len(p.tracks) >= 4:
                pages.append(((n, p.index), p, named))
    freq = collections.Counter(t for _k, _p, named in pages for t in named)
    index: Dict[str, List[int]] = collections.defaultdict(list)
    for i, (_k, _p, named) in enumerate(pages):
        for t in sorted((t for t in named if freq[t] >= 2), key=lambda t: freq[t])[:RARE]:
            index[t].append(i)
    parent = list(range(len(pages)))

    def root(i: int) -> int:
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i
    tried = set()
    for ids in index.values():
        for x in ids:
            for y in ids:
                if x < y and (x, y) not in tried:
                    tried.add((x, y))
                    (_kx, px, nx), (_ky, py, ny) = pages[x], pages[y]
                    if abs(px.width - py.width) <= 2 and abs(px.height - py.height) <= 2 and _same_drawing(nx, ny):
                        parent[root(x)] = root(y)
    sizes = collections.Counter(root(i) for i in range(len(pages)))
    got = {pages[i][0]: root(i) for i in range(len(pages)) if sizes[root(i)] > 1}
    with _LOCK:
        _CACHE.clear()                  # (only the latest set of pages is kept)
        _CACHE[stamp] = got
    return got


def quality(map_name: str, p: MapPage) -> Tuple[float, ...]:
    """How well a page reads and looks, larger better: fewer separate pieces of track (a track-circuit copy's lines
    are read broken: EM 114 in 12 pieces, its page 23 in 5), then fewer names written over it, then the newer
    book."""
    from .pdfmap import map_source
    from .running import TrackGraph
    key = (map_name, p.index, id(p))
    with _LOCK:
        got = _QUALITY.get(key)
    if got is not None:
        return got
    g = TrackGraph(p)
    parent = list(range(len(g.nodes)))

    def root(i: int) -> int:
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i
    for a, b in g.edges:
        parent[root(a)] = root(b)
    pieces = len({root(a) for a, _b in g.edges})
    try:
        newer = os.path.getmtime(map_source(map_name)[1])
    except (OSError, TrackMapError):
        newer = 0.0
    got = (-float(pieces), -float(len(p.labels)), newer)
    with _LOCK:
        if len(_QUALITY) > 4000:
            _QUALITY.clear()
        _QUALITY[key] = got
    return got
