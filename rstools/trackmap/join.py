"""Two pages of the track maps joined into one view, where together they show a place no one page shows whole (a
station drawn over two pages, or by two books each detailing their own side): the second page is lined up on the
first by what both write in the same place (TIPLOC codes and names written once on each page), checked against the
track itself (where the pages overlap their drawn tracks must lie on each other), and its tracks, labels and codes
not already on the first page are added. Pages that cannot be lined up that way are never joined."""
from __future__ import annotations

import json
import math
import re
from typing import Dict, List, Optional, Sequence, Tuple

from .pdfmap import Label, MapPage, Track, map_text, useful_label

Point = Tuple[float, float]
AGREE = 3                           # lined-up anchors needed (codes and names written once on each page)
TOL = 2.5                           # page points: anchors this close after the shift agree
ON_TRACK = 0.6                      # of the second page's track near the first page's, the share lying right on it
NEAR = 6.0
SAME = 2.0                          # a track or label within this of the first page's own is the same one
JOINED = "joined:"                  # the map name of a joined view: JOINED + JSON [[map name, page index], ...]


_PLATFORM = re.compile(r"^(?:P|PLAT|PLATFORM)\.?\s*\w{1,3}$")


def _anchors(p: MapPage) -> Dict[str, Point]:
    """Where the page writes each code, and each useful name it writes only once ('BRIGHTON'). Platform labels are
    not used: two stations' 'PLATFORM 1' to '4' can stand just as far apart."""
    seen: Dict[str, List[Label]] = {}
    for lb in p.labels:
        t = map_text(lb.text).upper()
        if (len(t) >= 4 and re.search(r"[A-Z]{3}", t) and useful_label(lb.text, p.title)
                and not _PLATFORM.match(t)):
            seen.setdefault(t, []).append(lb)
    out = {f"name:{t}": (lbs[0].x, lbs[0].y) for t, lbs in seen.items() if len(lbs) == 1}
    out.update({f"code:{c}": xy for c, xy in p.codes.items()})
    return out


def _cells(pts: Sequence[Point], cell: float = 10.0) -> Dict[Tuple[int, int], List[Tuple[Point, Point]]]:
    grid: Dict[Tuple[int, int], List[Tuple[Point, Point]]] = {}
    for a, b in zip(pts, pts[1:]):
        for x in range(int(min(a[0], b[0]) // cell) - 1, int(max(a[0], b[0]) // cell) + 2):
            for y in range(int(min(a[1], b[1]) // cell) - 1, int(max(a[1], b[1]) // cell) + 2):
                grid.setdefault((x, y), []).append((a, b))
    return grid


def _gap(p: Point, a: Point, b: Point) -> float:
    dx, dy = b[0] - a[0], b[1] - a[1]
    L = dx * dx + dy * dy
    u = 0.0 if L == 0 else max(0.0, min(1.0, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / L))
    return math.dist(p, (a[0] + u * dx, a[1] + u * dy))


class _Lines:
    """A page's drawn tracks, to ask how far a point is from the nearest."""

    def __init__(self, tracks: Sequence[Track], cell: float = 10.0):
        self.cell = cell
        self.grid: Dict[Tuple[int, int], List[Tuple[Point, Point]]] = {}
        for t in tracks:
            for k, segs in _cells(t.pts, cell).items():
                self.grid.setdefault(k, []).extend(segs)

    def near(self, p: Point, reach: float) -> bool:
        key = (int(p[0] // self.cell), int(p[1] // self.cell))
        return any(_gap(p, a, b) <= reach for a, b in self.grid.get(key, ()))


def _samples(pts: Sequence[Point], step: float = 4.0) -> List[Point]:
    out: List[Point] = []
    for a, b in zip(pts, pts[1:]):
        n = max(1, int(math.dist(a, b) // step))
        out += [(a[0] + (b[0] - a[0]) * i / n, a[1] + (b[1] - a[1]) * i / n) for i in range(n)]
    return out + list(pts[-1:])


ENDS_REACH = 8.0                    # page points: a track end of b this near one of a's (after the shift) is the same
ENDS_NEEDED = 6


def _end_gaps(a: MapPage, b: MapPage, shift: Point, reach: float) -> List[Point]:
    """For each of b's track ends (moved by `shift`) within `reach` of one of a's: the gap to the nearest."""
    cell = max(reach, 1.0)
    grid: Dict[Tuple[int, int], List[Point]] = {}
    for t in a.tracks:
        for p in (t.pts[0], t.pts[-1]):
            grid.setdefault((int(p[0] // cell), int(p[1] // cell)), []).append(p)
    out: List[Point] = []
    for t in b.tracks:
        for x, y in (t.pts[0], t.pts[-1]):
            p = (x + shift[0], y + shift[1])
            cx, cy = int(p[0] // cell), int(p[1] // cell)
            near = [q for i in (cx - 1, cx, cx + 1) for j in (cy - 1, cy, cy + 1) for q in grid.get((i, j), ())]
            q = min(near, key=lambda q: math.dist(p, q), default=None)
            if q is not None and math.dist(p, q) <= reach:
                out.append((q[0] - p[0], q[1] - p[1]))
    return out


def _by_track_ends(a: MapPage, b: MapPage, shift: Point) -> Point:
    """The shift made exact by the tracks' own ends (buffer stops, points), which pin it along the line where the
    anchors (text, centred however the font sets it) leave it a few points out: the median of the gaps from b's
    track ends to the nearest of a's, when enough of them are near one."""
    gaps = _end_gaps(a, b, shift, ENDS_REACH)
    if len(gaps) < ENDS_NEEDED:
        return shift
    gx, gy = sorted(g[0] for g in gaps), sorted(g[1] for g in gaps)
    return shift[0] + gx[len(gx) // 2], shift[1] + gy[len(gy) // 2]


def offset(a: MapPage, b: MapPage) -> Optional[Point]:
    """The shift that lines page b up on page a, or None when they cannot be lined up: at least AGREE anchors (codes
    and names written once on each page) must agree on it, spread over more than one spot; then at least
    ENDS_NEEDED of b's track ends must meet one of a's exactly (the same buffer stops and points), and of b's
    track near a's tracks (within NEAR), ON_TRACK must lie right on them (a wrong shift crosses them)."""
    aa, ab = _anchors(a), _anchors(b)
    pairs = [(aa[k], ab[k]) for k in aa.keys() & ab.keys()]
    if len(pairs) < AGREE:
        return None
    best: List[Tuple[Point, Point]] = []
    for pa, pb in pairs:
        d = (pa[0] - pb[0], pa[1] - pb[1])
        agree = [(qa, qb) for qa, qb in pairs if math.dist((qa[0] - qb[0], qa[1] - qb[1]), d) <= TOL]
        if len(agree) > len(best):
            best = agree
    if len(best) < AGREE:
        return None
    xs, ys = [q[0] for q, _ in best], [q[1] for q, _ in best]
    if max(xs) - min(xs) < 30 and max(ys) - min(ys) < 30:
        return None                                 # all in one spot (a note or key written the same way)
    dx = sum(qa[0] - qb[0] for qa, qb in best) / len(best)
    dy = sum(qa[1] - qb[1] for qa, qb in best) / len(best)
    dx, dy = _by_track_ends(a, b, (dx, dy))
    lines = _Lines(a.tracks)
    close = on = 0
    for t in b.tracks:
        for x, y in _samples(t.pts, 6.0):
            p = (x + dx, y + dy)
            if lines.near(p, NEAR):
                close += 1
                on += lines.near(p, SAME)
    if close < 20 or on < ON_TRACK * close or len(_end_gaps(a, b, (dx, dy), 1.0)) < ENDS_NEEDED:
        return None                                 # the tracks do not lie on each other: not the same railway
    return dx, dy


def join(a: MapPage, b: MapPage, shift: Point) -> MapPage:
    """Page a with what page b adds (moved by `shift`): b's tracks not already drawn on a, its labels not already
    written there, and its codes a does not give. The joined page is moved so nothing is above or left of it."""
    dx, dy = shift
    lines = _Lines(a.tracks)
    tracks = list(a.tracks)
    for t in b.tracks:
        pts = [(x + dx, y + dy) for x, y in t.pts]
        if not all(lines.near(p, SAME) for p in _samples(pts)):
            tracks.append(Track(t.kind, pts))
    labels = list(a.labels)
    have: Dict[str, List[Label]] = {}
    for lb in a.labels:
        have.setdefault(lb.text, []).append(lb)
    for lb in b.labels:
        x, y = lb.x + dx, lb.y + dy
        if not any(math.dist((x, y), (o.x, o.y)) <= SAME for o in have.get(lb.text, ())):
            labels.append(Label(lb.text, x, y, lb.size))
    codes = dict(a.codes)
    for c, (x, y) in b.codes.items():
        codes.setdefault(c, (x + dx, y + dy))
    x0 = min([0.0, dx] + [p[0] for t in tracks for p in t.pts])
    y0 = min([0.0, dy] + [p[1] for t in tracks for p in t.pts])
    x1 = max([a.width, b.width + dx] + [p[0] for t in tracks for p in t.pts])
    y1 = max([a.height, b.height + dy] + [p[1] for t in tracks for p in t.pts])
    if x0 or y0:
        tracks = [Track(t.kind, [(x - x0, y - y0) for x, y in t.pts]) for t in tracks]
        labels = [Label(lb.text, lb.x - x0, lb.y - y0, lb.size) for lb in labels]
        codes = {c: (x - x0, y - y0) for c, (x, y) in codes.items()}
    title = " + ".join(t for t in (a.title, b.title) if t) or a.title
    return MapPage(a.index, x1 - x0, y1 - y0, title, tracks, labels, codes)


def joined_name(parts: Sequence[Tuple[str, int]]) -> str:
    """The map name of a view joining these pages ([(map name, page index)], the first the one lined up on)."""
    return JOINED + json.dumps([[n, i] for n, i in parts])


def parts_of(name: str) -> List[Tuple[str, int]]:
    """The pages a joined view's map name joins ([] for an ordinary map name)."""
    if not name.startswith(JOINED):
        return []
    try:
        got = json.loads(name[len(JOINED):])
        return [(str(n), int(i)) for n, i in got]
    except (ValueError, TypeError):
        return []


def is_joined(name: str) -> bool:
    return bool(parts_of(name))


def books_of(name: str) -> str:
    """How a map name is shown: a joined view's books once each ('Sussex + Kent'), else the name itself."""
    parts = parts_of(name)
    return " + ".join(dict.fromkeys(n for n, _i in parts)) if parts else name
