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
from typing import Dict, Hashable, Iterable, List, Mapping, Sequence, Tuple

from .pdfmap import MapPage, TrackMapError

COPY_SHARE = 0.6                    # of the smaller page's names written once, this share at the same place ...
COPY_NAMES = 8                      # ... and at least this many: the same drawing
SAME_PLACE = 3.0                    # a name this near the same place on both pages (points)
RARE = 8                            # pages are compared when they share one of each one's rarest names

Key = Tuple[str, int]               # (kept map's name, page index)
# Both keep the very objects they were worked out for and compare them with `is`: an id() alone can come back for
# a new edition's pages once the old ones are freed.
_CACHE: Dict[tuple, Tuple[tuple, Dict[Key, int]]] = {}
_QUALITY: Dict[Tuple[str, int], Tuple[MapPage, Tuple[float, ...]]] = {}
_LOCK = threading.Lock()


def names_once(labels: Iterable[Tuple[str, float, float]]) -> Dict[str, Tuple[float, float]]:
    """A page's names written once (two letters or more), and where: from its labels' (text, x, y)."""
    labels = [(t.strip(), x, y) for t, x, y in labels]
    count = collections.Counter(t for t, _x, _y in labels)
    return {t: (x, y) for t, x, y in labels if count[t] == 1 and len(t) >= 2}


def _same_drawing(a: Mapping[str, Tuple[float, float]], b: Mapping[str, Tuple[float, float]]) -> bool:
    shared = [t for t in a if t in b]
    if len(shared) < COPY_NAMES:
        return False
    at = sum(1 for t in shared if abs(a[t][0] - b[t][0]) <= SAME_PLACE and abs(a[t][1] - b[t][1]) <= SAME_PLACE)
    return at >= COPY_NAMES and at >= COPY_SHARE * min(len(a), len(b))


def group_of(pages: Sequence[Tuple[Hashable, float, float, Mapping[str, Tuple[float, float]]]]) -> Dict[Hashable, int]:
    """Of pages (key, width, height, names_once), each that has a copy among them -> its group of copies (a
    number); pages with none are left out."""
    pages = [pg for pg in pages if len(pg[3]) >= COPY_NAMES]
    freq = collections.Counter(t for *_r, named in pages for t in named)
    index: Dict[str, List[int]] = collections.defaultdict(list)
    for i, (*_r, named) in enumerate(pages):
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
                    (_kx, wx, hx, nx), (_ky, wy, hy, ny) = pages[x], pages[y]
                    if abs(wx - wy) <= 2 and abs(hx - hy) <= 2 and _same_drawing(nx, ny):
                        parent[root(x)] = root(y)
    sizes = collections.Counter(root(i) for i in range(len(pages)))
    return {pages[i][0]: root(i) for i in range(len(pages)) if sizes[root(i)] > 1}


def in_book(pages: Sequence[Tuple[int, float, float, Sequence[Tuple[str, float, float]]]]) -> Dict[int, int]:
    """A book's pages drawn twice in it (the East Midlands and LNE books' track-circuit copies, from each page's
    index, width, height and labels' (text, x, y), before its tracks are read): page index -> the index of the copy
    read in its place, the plainer one (fewer names written over it: not the track circuits' numbers), else the
    first. Pages kept are left out."""
    count = {i: len(labels) for i, _w, _h, labels in pages}
    by: Dict[int, List[Tuple[int, int]]] = collections.defaultdict(list)
    for idx, g in group_of([(i, w, h, names_once(labels)) for i, w, h, labels in pages]).items():
        if isinstance(idx, int):
            by[g].append((count[idx], idx))
    out: Dict[int, int] = {}
    for copies in by.values():
        keep = min(copies)[1]
        out.update({i: keep for _n, i in copies if i != keep})
    return out


def groups(maps: Mapping[str, Sequence[MapPage]]) -> Dict[Key, int]:
    """Each page that has a copy among the kept maps' pages -> its group of copies (a number); pages with none are
    left out. Worked out once for the same pages."""
    named = sorted(maps.items())
    stamp = tuple((n, len(pages)) for n, pages in named)
    held = tuple(pages for _n, pages in named)
    with _LOCK:
        hit = _CACHE.get(stamp)
    if hit is not None and len(hit[0]) == len(held) and all(a is b for a, b in zip(hit[0], held)):
        return hit[1]
    found = group_of([((n, p.index), p.width, p.height, names_once((lb.text, lb.x, lb.y) for lb in p.labels))
                      for n, ps in maps.items() for p in ps if len(p.tracks) >= 4])
    got = {k: g for k, g in found.items() if isinstance(k, tuple)}
    with _LOCK:
        _CACHE.clear()                  # (only the latest set of pages is kept)
        _CACHE[stamp] = (held, got)
    return got


def quality(map_name: str, p: MapPage) -> Tuple[float, ...]:
    """How well a page reads and looks, larger better: fewer separate pieces of track (a track-circuit copy's lines
    are read broken: EM 114 in 12 pieces, its page 23 in 5), then fewer names written over it, then the newer
    book."""
    from .pdfmap import map_source
    from .running import graph_of
    key = (map_name, p.index)
    with _LOCK:
        hit = _QUALITY.get(key)
    if hit is not None and hit[0] is p:
        return hit[1]
    g = graph_of(p)                     # (the page's shared network: the view and its signs use it too)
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
        _QUALITY[key] = (p, got)
    return got
