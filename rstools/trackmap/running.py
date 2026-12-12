"""A train on its way between stations on a page of the track maps: where each of its timing points is on the page
(its platform's road, the TIPLOC code the page gives, else the place's name, put on the nearest drawn track), the way
along the drawn tracks from one point to the next, and so where the train is at any moment by the plan. The track map
view uses it to draw a followed or compared train moving along the line, not jumping from station to station."""
from __future__ import annotations

import heapq
import math
from collections import Counter, OrderedDict
import re
import threading
from dataclasses import dataclass
from typing import Collection, Dict, List, Mapping, Optional, Sequence, Set, Tuple

from rstools.network import motion
from .pdfmap import STABLING_TAIL, MapPage, mileage_axes, norm_place, place_variants
from .scene import (AREA, _PLAT, Line, Road, RouteLine, _along, _length, _pointer, anchor_of, label_line, named_at,
                    own_platforms, route_of)

Point = Tuple[float, float]
JOIN = 2.5                          # two drawn tracks this close at an end are joined (points, crossings)
POINTS_JOIN = 3.5                   # a crossover's end this close (532 into Southampton's Down Loop, 3.0 pt off
#                                     on Wessex 30)
RUNNING_FIRST = 3.0                 # a platform is put on a running line this little further than a siding
SNAP = 60.0                         # a timing point is put on a drawn track at most this far from where it is named
CELL = 30.0
BODY = 28.0                         # the length a moving train is drawn (page points)
_LINES = ("running", "siding", "points")


def _proj(a: Point, b: Point, p: Point) -> Tuple[float, float, Point]:
    """(distance, fraction along a-b, the nearest point) of p to the segment a-b."""
    dx, dy = b[0] - a[0], b[1] - a[1]
    L = dx * dx + dy * dy
    u = 0.0 if L == 0 else max(0.0, min(1.0, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / L))
    q = (a[0] + u * dx, a[1] + u * dy)
    return math.dist(p, q), u, q


def _off(pts: Sequence[Point], p: Point) -> float:
    """How far p is from the drawn line `pts` (a crossover's further end: one beside the same line both ends, a
    flat symbol drawn along it at Crystal Palace on Sussex 43, joins nothing at POINTS_JOIN)."""
    return min((_proj(a, b, p)[0] for a, b in zip(pts, pts[1:])), default=math.inf)


def _cells(a: Point, b: Point, pad: float):
    x0, x1 = sorted((a[0], b[0]))
    y0, y1 = sorted((a[1], b[1]))
    for i in range(int((x0 - pad) // CELL), int((x1 + pad) // CELL) + 1):
        for j in range(int((y0 - pad) // CELL), int((y1 + pad) // CELL) + 1):
            yield i, j


EDGE = 50.0                         # how far off the page a drawn track may run (anything further is cut back)
PATHS_KEPT = 5000                   # ways along the tracks remembered per page
MAX_TURN = 110.0                    # degrees: a train never turns more than this at a node (no reversing at points)
TURN_TOTAL = 150.0                  # ... nor more than this in all within TURN_REACH (two bends of a steep crossover)
TURN_REACH = 28.0                   # (page points)
TURN_MIDDLE = 6.0                   # ... the bends at least this far apart (a crossover's stroke, not a band's edge)
LINE_REACH = 12.0                   # a line's name ('UP FAST') is written at most this far from its track
OTHER_LINE = 4.0                    # the cost of running on a line named otherwise than the one the train is booked on
OTHER_GUESS = 1.5                   # ... or than the line BPLAN says it most likely runs on (right four times in five)
CONNECT_STEPS = (0.0, 5.5, 6.0, 6.5, 7.0)   # ... or, where that pairs more lines, these many times its height
CONNECT = 40.0                      # a strip's line ends this near a connector letter ('A') carry on at its pair
CROSS_GAP = 40.0                    # a line drawn broken where it crosses others: carried on at most this far
CROSS_STEP = 8.0                    # ... stopping at most this short of each line it crosses, and of the line it meets
CROSS_LINE = 60.0                   # ... a running line at least this long

def code_line(code: str) -> Line:
    """The line a VPT's line code names (rstools.timetable.s4lines.parse_code): ('Down', 'Fast') for 'DBF', with
    its route's letter ('B': the Brighton lines) where the code gives one - a direction, a route letter and Fast or
    Slow (RouteLine)."""
    from rstools.timetable.s4lines import parse_code
    got = parse_code(code)
    c = (code or "").strip().upper()
    route = c[1] if len(c) == 3 and c.isalpha() and c[0] in "DU" and c[2] in "FS" else ""
    return RouteLine(got[0], got[1], route)


def other_line(want: Line, have: Line) -> bool:
    """A track named `have` is not the line `want`: their directions, kinds or routes (RouteLine: the Brighton and
    Chatham lines at Victoria) differ where both say."""
    a, b = route_of(want), route_of(have)
    return bool((want[0] and have[0] and want[0] != have[0]) or (want[1] and have[1] and want[1] != have[1])
                or (a and b and a != b))


KINK = 2.0                          # a line's first or last stretch this short, turning sharply, is its drawn thickness


def _turns_round(way: Sequence[Point]) -> bool:
    """A way that turns more than TURN_TOTAL degrees in all within TURN_REACH, over bends at least TURN_MIDDLE
    apart (TrackGraph._run): a train going back the way it came."""
    cos_total = math.cos(math.radians(TURN_TOTAL))
    segs = [(b[0] - a[0], b[1] - a[1], math.dist(a, b)) for a, b in zip(way, way[1:]) if math.dist(a, b) >= 1.0]
    for i, (sx, sy, seg) in enumerate(segs):
        between = 0.0
        for j in range(i - 1, -1, -1):
            px, py, length = segs[j]
            if between >= TURN_REACH:
                break
            if between >= TURN_MIDDLE and (px * sx + py * sy) / (length * seg) < cos_total:
                return True
            between += length
    return False


def _unkinked(pts: List[Point]) -> List[Point]:
    """A line without a stub across its end: a band drawn filled has its thickness (1.3 pt) as the first stretch of
    its centre line (Streatham's Up Brighton Slow, Sussex 6), a kink no train could run through."""
    def sharp(a: Point, b: Point, c: Point) -> bool:
        u, v = (b[0] - a[0], b[1] - a[1]), (c[0] - b[0], c[1] - b[1])
        nu, nv = math.hypot(*u), math.hypot(*v)
        return nu > 0 and nv > 0 and (u[0] * v[0] + u[1] * v[1]) / (nu * nv) < 0.5     # turning over 60 degrees
    while len(pts) >= 3 and math.dist(pts[0], pts[1]) < KINK and sharp(pts[0], pts[1], pts[2]):
        pts = pts[1:]
    while len(pts) >= 3 and math.dist(pts[-1], pts[-2]) < KINK and sharp(pts[-3], pts[-2], pts[-1]):
        pts = pts[:-1]
    i = 1                                   # a short step back inside it (the Down Brighton Slow leaving Balham Jn,
    while i < len(pts) - 2:                 # Sussex 5: 1.2 pt back where two strokes meet): its middle
        a, b = pts[i], pts[i + 1]
        if math.dist(a, b) < KINK and sharp(pts[i - 1], a, b) and sharp(a, b, pts[i + 2]):
            pts = pts[:i] + [((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)] + pts[i + 2:]
        else:
            i += 1
    return pts


def _on_page(pts: Sequence[Point], page: MapPage) -> List[Point]:
    """A track's points without any that are not numbers (inf, nan in a damaged map), cut back to the page: a line
    running far off it would make the network take seconds to build."""
    w, h = (page.width or 0.0) + EDGE, (page.height or 0.0) + EDGE
    out: List[Point] = []
    for x, y in pts:
        if math.isfinite(x) and math.isfinite(y):
            out.append((max(-EDGE, min(w, x)), max(-EDGE, min(h, y))))
    return out


class TrackGraph:
    """The page's drawn tracks as a network: each track's line, joined where one track's end meets another track
    (a set of points or a junction), for the way along the tracks from one place to another."""

    def __init__(self, page: MapPage):
        kept = [(t.kind, pts) for t, pts in ((t, _unkinked(_on_page(t.pts, page))) for t in page.tracks
                                            if t.kind in _LINES) if len(pts) >= 2 and _length(pts) >= 3]
        lines = [pts for _k, pts in kept]
        self.kinds = [k for k, _p in kept]
        grid: Dict[Tuple[int, int], List[Tuple[int, int]]] = {}
        for li, pts in enumerate(lines):
            for si, (a, b) in enumerate(zip(pts, pts[1:])):
                for c in _cells(a, b, POINTS_JOIN):
                    grid.setdefault(c, []).append((li, si))
        inserts: Dict[Tuple[int, int], List[Tuple[float, Point]]] = {}
        joins: List[Tuple[Point, Point]] = []
        for li, pts in enumerate(lines):
            reach = POINTS_JOIN if self.kinds[li] == "points" else JOIN
            for end, other in ((pts[0], pts[-1]), (pts[-1], pts[0])):
                c = (int(end[0] // CELL), int(end[1] // CELL))
                close: Dict[int, List[Tuple[int, float, Point]]] = {}       # within JOIN: each stretch near
                wider: Dict[int, Tuple[float, int, float, Point]] = {}      # else a crossover's nearest stretch
                for lj, sj in sorted(set(grid.get(c, []))):                 # of a line its other end is not
                    if lj == li:                                             # beside
                        continue
                    a, b = lines[lj][sj], lines[lj][sj + 1]
                    d, u, q = _proj(a, b, end)
                    if d <= JOIN:
                        close.setdefault(lj, []).append((sj, u, q))
                    elif d <= reach and (lj not in wider or d < wider[lj][0]) and _off(lines[lj], other) > reach:
                        wider[lj] = (d, sj, u, q)
                for lj, (_d, sj, u, q) in wider.items():
                    if lj not in close:
                        close[lj] = [(sj, u, q)]
                for lj, stretches in close.items():
                    for sj, u, q in stretches:
                        inserts.setdefault((lj, sj), []).append((u, q))
                        joins.append((end, q))
        self.nodes: List[Point] = []
        self._ids: Dict[Tuple[int, int], int] = {}
        self.adj: List[List[Tuple[int, float]]] = []
        self.edges: List[Tuple[int, int]] = []
        self.edge_line: List[int] = []               # the drawn track each edge is part of (-1: a join)
        for li, pts in enumerate(lines):
            for si, (a, b) in enumerate(zip(pts, pts[1:])):
                run = [a] + [q for _u, q in sorted(inserts.get((li, si), []))] + [b]
                for p, q in zip(run, run[1:]):
                    self._edge(self._node(p), self._node(q), li)
        for p, q in joins:
            self._edge(self._node(p), self._node(q), -1)
        bent = {li for li, pts in enumerate(lines) if self.kinds[li] == "running" and len(pts) >= 3
                and _length(pts) >= CROSS_LINE}
        ends = {i for k, (i, j) in enumerate(self.edges) if self.edge_line[k] in bent for i in (i, j)}
        for tip, meet, k in _crossings(self.nodes, self.adj, self.edges, ends):
            self._edge(tip, self._split(k, meet), -1)   # a line broken where it crosses others, joined across them
        ways: Dict[int, Point] = {}
        line_ends = _line_ends(page, self, ways)
        for i, j in _facing(self.nodes, self.adj, self.edges, set(line_ends), page.labels):
            self._edge(i, j, -1)                     # ... or broken straight across them, or through a tunnel
        for p, q in _broken_mains(lines, self.kinds):
            na = self._ids.get((round(p[0] * 2), round(p[1] * 2)))
            nb = self._ids.get((round(q[0] * 2), round(q[1] * 2)))
            if na is not None and nb is not None and all(n != nb for n, _w in self.adj[na]):
                self._edge(na, nb, -1)               # ... or a main line broken where several others cross it
        for na, nb in _close_ends(self.nodes, self.adj):
            self._edge(na, nb, -1)                   # ... or any line broken for a few points (a symbol on it)
        for tip, meet, k in _offset_starts(self.nodes, self.adj, self.edges, self.edge_line, self.kinds):
            self._edge(tip, self._split(k, meet), -1)   # ... or carried on by a line starting just beside it
        self.names: Dict[int, Line] = _line_names(page, lines, self.kinds)
        self._pair: Dict[Tuple[int, int], int] = {}
        for k, (i, j) in enumerate(self.edges):     # a line drawn twice over (a band and the line on it): the
            for key in ((i, j), (j, i)):             # stretch is known by the copy the page names, if one is named
                got = self._pair.get(key)
                if got is None or (self.edge_line[got] not in self.names and self.edge_line[k] in self.names):
                    self._pair[key] = k
        self._grid: Dict[Tuple[int, int], List[int]] = {}
        for k, (i, j) in enumerate(self.edges):
            for c in _cells(self.nodes[i], self.nodes[j], 0.0):
                self._grid.setdefault(c, []).append(k)
        self._paths: Dict[Tuple[Point, Point, Line, str, bool], List[Point]] = {}
        self._straight: set = set()             # (ways path() could only draw straight: the tracks do not join)
        self._turned: set = set()               # (... and ways it found only by turning back)
        self.jumps: Dict[int, Tuple[int, Tuple[float, float]]] = {}   # node -> (its pair, the way in from there)
        heads = {li for li, pts in enumerate(lines) if self.kinds[li] == "points" and _arrowhead(pts)}
        arrows = {n for k, ij in enumerate(self.edges) if self.edge_line[k] in heads for n in ij}   # their nodes
        named: Dict[int, Line] = {}                 # each line end's line, as the page names it
        for tip, nbrs in enumerate(self.adj):
            if len(nbrs) == 1 or tip in line_ends:
                for nb, _w in nbrs:
                    edge = self._pair.get((tip, nb))
                    if edge is not None and self.edge_line[edge] in self.names:
                        named[tip] = self.names[self.edge_line[edge]]
                        break
        pairs = _connectors(page, self.nodes, self.adj, line_ends, arrows, ways)
        taken = {n for ab in pairs for n in ab}
        pairs += _mileage_strips(page, self.nodes, self.adj, [i for i in line_ends if i not in taken], ways, named)
        for end_a, end_b in pairs:
            for here, there in ((end_a, end_b), (end_b, end_a)):
                (px, py), (qx, qy) = self.nodes[there], _inward(self.nodes, self.adj, there, ways)
                size = math.hypot(qx - px, qy - py) or 1.0
                self.jumps[here] = (there, ((qx - px) / size, (qy - py) / size))
        self.far = 2 * ((page.width or 0.0) + (page.height or 0.0)) if self.jumps else 0.0

    def jump(self, a: Point, b: Point) -> bool:
        """a-b, two steps of a way along the tracks, is a jump from one strip of the page to the next."""
        n = self._ids.get((round(a[0] * 2), round(a[1] * 2)))
        got = self.jumps.get(n) if n is not None else None
        return got is not None and self.nodes[got[0]] == b

    def _split(self, k: int, at: Point) -> int:
        """The node at `at` on the line edge k is part of: the edge of that line through `at` (k, or a part of it
        an earlier split made) cut in two there."""
        line = self.edge_line[k]
        for e, (i, j) in enumerate(self.edges):
            if self.edge_line[e] != line or _proj(self.nodes[i], self.nodes[j], at)[0] > 0.5:
                continue
            mid = self._node(at)
            if mid in (i, j):
                return mid
            self.adj[i] = [(m, w) for m, w in self.adj[i] if m != j]
            self.adj[j] = [(m, w) for m, w in self.adj[j] if m != i]
            self.edges[e] = (i, mid)
            d = math.dist(self.nodes[i], at)
            self.adj[i].append((mid, d))
            self.adj[mid].append((i, d))
            self._edge(mid, j, line)
            return mid
        return self._node(at)

    def _node(self, p: Point) -> int:
        key = (round(p[0] * 2), round(p[1] * 2))
        i = self._ids.get(key)
        if i is None:
            i = self._ids[key] = len(self.nodes)
            self.nodes.append(p)
            self.adj.append([])
        return i

    def _edge(self, i: int, j: int, line: int = -1) -> None:
        if i == j:
            return
        d = math.dist(self.nodes[i], self.nodes[j])
        self.adj[i].append((j, d))
        self.adj[j].append((i, d))
        self.edges.append((i, j))
        self.edge_line.append(line)

    def line_between(self, a: Point, b: Point) -> Line:
        """The name of the line a stretch of a way runs on: from the edge between its two nodes where it is one
        (a way found along the tracks is made of them; looked up at once), else the line at its middle (line_at)."""
        na, nb = self._ids.get((round(a[0] * 2), round(a[1] * 2))), self._ids.get((round(b[0] * 2), round(b[1] * 2)))
        if na is not None and nb is not None:
            k = self._pair.get((na, nb))
            if k is not None:
                return self.names.get(self.edge_line[k], ("", ""))
        return self.line_at(((a[0] + b[0]) / 2, (a[1] + b[1]) / 2))

    def line_at(self, p: Point) -> Line:
        """The name of the line the point p lies on (('', '') where none is written, or p is on no track)."""
        hit = self.snap(p, 1.0)
        if hit is None:
            return "", ""
        i, j = self.edges[hit[1]]
        k = self._pair.get((i, j), hit[1])
        return self.names.get(self.edge_line[k], ("", ""))

    def on_each_line(self, p: Point, reach: float = SNAP) -> List[Point]:
        """The nearest point of each drawn line within `reach` of p, nearest first (a junction's name: the point
        of it on each of its lines)."""
        best: Dict[int, Tuple[float, Point]] = {}
        cx, cy = int(p[0] // CELL), int(p[1] // CELL)
        r = int(reach // CELL) + 1
        for i in range(cx - r, cx + r + 1):
            for j in range(cy - r, cy + r + 1):
                for k in self._grid.get((i, j), ()):
                    li = self.edge_line[k]
                    if li < 0 or self.kinds[li] != "running":
                        continue
                    a, b = self.nodes[self.edges[k][0]], self.nodes[self.edges[k][1]]
                    d, _u, q = _proj(a, b, p)
                    if d <= reach and (li not in best or d < best[li][0]):
                        best[li] = (d, q)
        return [q for _d, q in sorted(best.values())]

    def across(self, x: float, y0: float, y1: float) -> List[Point]:
        """Where each running line crosses the upright line at x between heights y0 and y1, top first (a strip
        book's junction, marked by its mileage above the strip: there on each of its lines)."""
        best: Dict[int, Point] = {}
        for j in range(int(y0 // CELL), int(y1 // CELL) + 1):
            for k in self._grid.get((int(x // CELL), j), ()):
                li = self.edge_line[k]
                if li < 0 or self.kinds[li] != "running" or li in best:
                    continue
                (ax, ay), (bx, by) = self.nodes[self.edges[k][0]], self.nodes[self.edges[k][1]]
                if ax != bx and min(ax, bx) <= x <= max(ax, bx):
                    y = ay + (by - ay) * (x - ax) / (bx - ax)
                    if y0 <= y <= y1:
                        best[li] = (x, y)
        return sorted(best.values(), key=lambda q: q[1])

    def snap(self, p: Point, reach: float = SNAP, lines: bool = False) -> Optional[Tuple[float, int, Point]]:
        """The nearest point of a drawn track to p within `reach`: (distance, edge, point). `lines`: of a running line
        or siding where one is that near (a platform: never on a crossover's stroke, nor the hatching drawn as one
        across Kensington Olympia's platforms on Sussex 84)."""
        if lines:
            got = self._snap(p, reach, True)
            if got is not None:
                return got
        return self._snap(p, reach, False)

    def _snap(self, p: Point, reach: float, lines: bool) -> Optional[Tuple[float, int, Point]]:
        best: Optional[Tuple[float, int, Point]] = None
        main: Optional[Tuple[float, int, Point]] = None    # (lines: the nearest running line's)
        cx, cy = int(p[0] // CELL), int(p[1] // CELL)
        r = int(reach // CELL) + 1
        seen = set()
        for i in range(cx - r, cx + r + 1):
            for j in range(cy - r, cy + r + 1):
                for k in self._grid.get((i, j), ()):
                    if k in seen:
                        continue
                    seen.add(k)
                    if lines and (self.edge_line[k] < 0 or self.kinds[self.edge_line[k]] == "points"):
                        continue
                    a, b = self.nodes[self.edges[k][0]], self.nodes[self.edges[k][1]]
                    d, _u, q = _proj(a, b, p)
                    if d <= reach and (best is None or d < best[0]):
                        best = (d, k, q)
                    if lines and d <= reach and self.kinds[self.edge_line[k]] == "running" and (
                            main is None or d < main[0]):
                        main = (d, k, q)
        if best is not None and main is not None and main[0] <= best[0] + RUNNING_FIRST:
            return main                             # (a platform is on the running line, not a siding crossing it)
        return best

    def path(self, p: Point, q: Point, line: Line = ("", "")) -> List[Point]:
        """The way along the drawn tracks from p to q (both on a track): the shortest a train can run - never
        turning back at a set of points or a junction - and, given the line it is booked on (`line`, from a VPT's
        line code), keeping to the tracks named that line where the page names them; straight from one to the
        other when the tracks do not join them (or the way round is far longer than the gap)."""
        key = (p, q, line, route_of(line), bool(getattr(line, "guess", False)))
        kept = self._paths.get(key)         # (one look: another thread using this page's network may clear it)
        if kept is not None:
            return kept
        far = 4 * math.dist(p, q) + 150
        got = (self._run(p, q, far, line) or (self._run(p, q, far) if line[0] or line[1] else []))
        if not got:                             # (the line's cost can make the only way too long: run it as any)
            got = self._search(p, q, far)
            if got:
                self._turned.add(key)
        if not got:
            got = [p, q]
            self._straight.add(key)
        if len(self._paths) >= PATHS_KEPT:
            self._paths.clear()
        self._paths[key] = got
        return got

    def joins(self, p: Point, q: Point, line: Line = ("", ""), forward: bool = False) -> bool:
        """path(p, q, line) follows the tracks (not drawn straight because they do not join p to q); `forward`:
        and as a train runs, never turning back."""
        self.path(p, q, line)
        key = (p, q, line, route_of(line), bool(getattr(line, "guess", False)))
        return key not in self._straight and not (forward and key in self._turned)

    def _search(self, p: Point, q: Point, longest: float = math.inf) -> List[Point]:
        """The shortest way from p to q along the tracks (A*: the straight distance left guides it), [] when there is
        none no longer than `longest`."""
        sp, sq = self.snap(p, 3.0), self.snap(q, 3.0)
        if sp is None or sq is None:
            return []
        if sp[1] == sq[1]:
            return [p, q]
        start, goal = -1, -2                         # p and q, joined to the ends of the tracks they are on
        extra: Dict[int, List[Tuple[int, float]]] = {start: [], goal: []}
        for node, (_d, k, at) in ((start, sp), (goal, sq)):
            for e in self.edges[k]:
                d = math.dist(at, self.nodes[e])
                extra[node].append((e, d))
                extra.setdefault(e, []).append((node, d))
        def left(n: int) -> float:
            return 0.0 if n == goal or self.jumps else math.dist(p if n == start else self.nodes[n], q)
        longest = max(longest, self.far)

        dist: Dict[int, float] = {start: 0.0}
        back: Dict[int, int] = {}
        heap = [(left(start), start)]
        while heap:
            f, n = heapq.heappop(heap)
            if f > longest:
                return []                            # the way round is far longer than the gap
            if n == goal:
                break
            d = dist[n]
            if f > d + left(n) + 1e-9:
                continue                             # (a shorter way here was found since)
            for m, w in self._steps(n, extra):
                nd = d + w
                if nd < dist.get(m, math.inf):
                    dist[m] = nd
                    back[m] = n
                    heapq.heappush(heap, (nd + left(m), m))
        if goal not in back:
            return []
        out: List[Point] = [q]
        n = back[goal]
        while n != start:
            out.append(self.nodes[n])
            n = back[n]
        out.append(p)
        out.reverse()
        return out


    def _steps(self, n: int, extra: Dict[int, List[Tuple[int, float]]]) -> List[Tuple[int, float]]:
        """The steps on from node n: along its tracks, to p or q (`extra`), and a jump to the next strip."""
        out = (self.adj[n] if n >= 0 else []) + extra.get(n, [])
        if n in self.jumps:
            out = out + [(self.jumps[n][0], 0.0)]
        return out

    def _ends(self, p: Point, q: Point):
        """p and q joined to the ends of the tracks they are on: (start, goal, the extra steps, the track each is
        on), or None when either is not on a track."""
        sp, sq = self.snap(p, 3.0), self.snap(q, 3.0)
        if sp is None or sq is None:
            return None
        extra: Dict[int, List[Tuple[int, float]]] = {-1: [], -2: []}
        for node, (_d, k, at) in ((-1, sp), (-2, sq)):
            for e in self.edges[k]:
                d = math.dist(at, self.nodes[e])
                extra[node].append((e, d))
                extra.setdefault(e, []).append((node, d))
        return sp, sq, extra

    def _run(self, p: Point, q: Point, longest: float = math.inf, line: Line = ("", "")) -> List[Point]:
        """The shortest way a train can run from p to q along the tracks: the search is over (node, the node it came
        from), and a step is allowed only when it turns at most MAX_TURN degrees from the last stretch at least a
        point long, so never back through a set of points or a junction, nor right round over two sharp bends
        (TURN_TOTAL within TURN_REACH: a crossover drawn steep or upright). Given `line`, tracks the page names as
        another line cost OTHER_LINE times their length. [] when there is no such way no longer than `longest`.
        (The search keeps one way into each node; where the way it kept there turned too much to go on, the way
        found without the second rule is taken if it never turns right round: Queens Road Peckham, Kent 57.)"""
        way = self._run_once(p, q, longest, line, True)
        if not way:
            way = self._run_once(p, q, longest, line, False)
            if way and _turns_round(way):
                return []
        return way

    def _run_once(self, p: Point, q: Point, longest: float, line: Line, whole: bool) -> List[Point]:
        got = self._ends(p, q)
        if got is None:
            return []
        sp, sq, extra = got
        if sp[1] == sq[1]:
            return [p, q]
        start, goal = -1, -2
        on = {start: self.edge_line[sp[1]], goal: self.edge_line[sq[1]]}
        wanted = bool(line[0] or line[1])

        def xy(n: int) -> Point:
            return p if n == start else q if n == goal else self.nodes[n]

        def cost(n: int, m: int, w: float) -> float:
            if not wanted:
                return w
            if n < 0 or m < 0:
                li = on[min(n, m)]
            else:
                k = self._pair.get((n, m))
                li = self.edge_line[k] if k is not None else -1
            return w * dearer if other_line(line, self.names.get(li, ("", ""))) else w
        dearer = OTHER_GUESS if getattr(line, "guess", False) else OTHER_LINE
        cos_max = math.cos(math.radians(MAX_TURN))
        cos_total = math.cos(math.radians(TURN_TOTAL))
        longest = max(longest, self.far)

        def left(b: Point) -> float:
            return 0.0 if self.jumps else math.dist(b, q)
        first = (start, start)
        dist: Dict[Tuple[int, int], float] = {first: 0.0}
        head: Dict[Tuple[int, int], Tuple[float, float]] = {first: (0.0, 0.0)}
        recent: Dict[Tuple[int, int], Tuple[Tuple[float, float, float], ...]] = {first: ()}   # (length, heading)
        back: Dict[Tuple[int, int], Tuple[int, int]] = {}                     # of the stretches TURN_REACH back
        heap = [(left(p), first)]
        end: Optional[Tuple[int, int]] = None
        while heap:
            f, st = heapq.heappop(heap)
            if f > longest:
                return []
            n = st[0]
            if n == goal:
                end = st
                break
            d = dist[st]
            if f > d + left(xy(n)) + 1e-9:
                continue                             # (a shorter way here was found since)
            hx, hy = head[st]
            for m, w in self._steps(n, extra):
                if m == st[1]:
                    continue                         # straight back the way it came
                a, b = xy(n), xy(m)
                sx, sy = b[0] - a[0], b[1] - a[1]
                seg = math.hypot(sx, sy)
                jumped = n >= 0 and self.jumps.get(n, (-9, (0.0, 0.0)))[0] == m
                if not jumped and seg >= 1.0 and (hx or hy) and (hx * sx + hy * sy) / seg < cos_max:
                    continue                         # back through a set of points: a train cannot
                was = recent[st]
                if jumped:
                    now: Tuple[Tuple[float, float, float], ...] = ()
                elif seg >= 1.0 and whole:
                    ux, uy = sx / seg, sy / seg
                    between, back_round = 0.0, False
                    for length, px, py in reversed(was):
                        if between >= TURN_MIDDLE and px * ux + py * uy < cos_total:
                            back_round = True
                            break
                        between += length
                    if back_round:
                        continue                     # turned right round in a few points: two sharp bends of a
                    now, run = ((seg, ux, uy),), 0.0     # crossover drawn steep or upright, taken back the way
                    for e in reversed(was):              # it came
                        if run >= TURN_REACH:
                            break
                        now = (e,) + now
                        run += e[0]
                else:
                    now = was
                ns = (m, n)
                nd = d + (0.0 if jumped else cost(n, m, w))
                if nd < dist.get(ns, math.inf):
                    dist[ns] = nd
                    head[ns] = self.jumps[n][1] if jumped else (sx / seg, sy / seg) if seg >= 1.0 else (hx, hy)
                    recent[ns] = now
                    back[ns] = st
                    heapq.heappush(heap, (nd + (0.0 if m == goal else left(b)), ns))
        if end is None:
            return []
        out: List[Point] = [q]
        st = back[end]
        while st[0] != start:
            out.append(self.nodes[st[0]])
            st = back[st]
        out.append(p)
        out.reverse()
        return out


def _heading_out(nodes: Sequence[Point], adj: Sequence[Sequence[Tuple[int, float]]], i: int) -> Tuple[float, float]:
    """The way a line runs out of its loose end i (a unit vector)."""
    (px, py), (qx, qy) = nodes[i], nodes[adj[i][0][0]]
    size = math.hypot(px - qx, py - qy) or 1.0
    return (px - qx) / size, (py - qy) / size


def _crossings(nodes: Sequence[Point], adj: Sequence[Sequence[Tuple[int, float]]],
               edges: Sequence[Tuple[int, int]], ends: Optional[set] = None) -> List[Tuple[int, Point, int]]:
    """A line drawn broken where it crosses others (Peckham Rye's South London lines over the Catford Loop, Kent 57):
    a loose end whose line, carried straight on, crosses one or more drawn lines - stopping at most CROSS_STEP short
    of the first - and then meets a line at most CROSS_STEP after the last it crosses, within CROSS_GAP in all.
    (loose end, the point it meets, the edge met) for each. `ends`: the nodes that may be such an end (the running
    lines drawn bent, at least CROSS_LINE long: never a signal's post, a bridge's side or a crossover's curve). Only
    lines broken together - two or more across the same line - are joined so (a lone end crossing a line is more
    often a symbol beside it).
    """
    loose = [i for i, a in enumerate(adj) if len(a) == 1 and (ends is None or i in ends)]
    grid: Dict[Tuple[int, int], List[int]] = {}
    for k, (i, j) in enumerate(edges):
        for c in _cells(nodes[i], nodes[j], 0.0):
            grid.setdefault(c, []).append(k)
    found: List[Tuple[int, Point, int, int]] = []
    for a in loose:
        hx, hy = _heading_out(nodes, adj, a)
        p = nodes[a]
        q = (p[0] + hx * CROSS_GAP, p[1] + hy * CROSS_GAP)
        hits: List[Tuple[float, int, Point]] = []
        for k in {k for c in _cells(p, q, 0.0) for k in grid.get(c, ())}:
            if a in edges[k]:
                continue
            got = _meet(p, q, nodes[edges[k][0]], nodes[edges[k][1]])
            if got is not None and got[0] * CROSS_GAP > 1.0:
                hits.append((got[0] * CROSS_GAP, k, got[1]))
        hits.sort()
        if len(hits) < 2 or hits[0][0] > CROSS_STEP:
            continue
        meet = next(((k1, p1) for (d0, _k0, _p0), (d1, k1, p1) in zip(hits, hits[1:]) if d1 - d0 <= CROSS_STEP),
                    None)
        if meet is not None:
            found.append((a, meet[1], meet[0], hits[0][1]))
    crossed = Counter(f[3] for f in found)
    return [(a, at, k) for a, at, k, first in found if crossed[first] >= 2]


FACE_GAP = 70.0                     # two running-line ends facing each other this far apart, with a line crossing
FACE_SIDE = 1.5                     # ... between them (or a tunnel named by them), and this far off one straight line
TUNNEL_NAMED = 80.0                 # ... a label naming a tunnel this near the gap


def _facing(nodes: Sequence[Point], adj: Sequence[Sequence[Tuple[int, float]]], edges: Sequence[Tuple[int, int]],
            running: set, labels: Sequence) -> List[Tuple[int, int]]:
    # `running`: the running lines' ends (_line_ends)
    """Two loose running-line ends facing each other on one straight line across a gap of at most FACE_GAP: a line
    drawn broken where another crosses it (Streatham's Up Brighton Slow across the Portsmouth lines, Sussex 6), when
    a drawn line passes between them, or through a tunnel the page names there (Limpsfield Tunnel, Sussex 56: its
    dashes drawn in a pale colour). Each end once, to the nearest."""
    loose = sorted(running)                         # (line ends, an arrowhead drawn on them aside)
    tunnels = [(lb.x, lb.y) for lb in labels if re.search(r"(?i)unnel", lb.text)]     # ('Limpsfield unnel T':
    #                                                                                   its letters read out of order)

    def heading(i: int) -> Tuple[float, float]:     # along its longest stretch (not an arrowhead's)
        m = max(adj[i], key=lambda mw: mw[1])[0]
        (px, py), (qx, qy) = nodes[i], nodes[m]
        size = math.hypot(px - qx, py - qy) or 1.0
        return (px - qx) / size, (py - qy) / size
    grid: Dict[Tuple[int, int], List[int]] = {}
    for k, (i, j) in enumerate(edges):
        for c in _cells(nodes[i], nodes[j], 0.0):
            grid.setdefault(c, []).append(k)
    found: List[Tuple[float, int, int]] = []
    for n, a in enumerate(loose):
        if not adj[a]:
            continue
        ha = heading(a)
        for b in loose[n + 1:]:
            p, q = nodes[a], nodes[b]
            gap = math.dist(p, q)
            if not 3.0 < gap <= FACE_GAP or not adj[b]:
                continue
            hb = heading(b)
            if ha[0] * hb[0] + ha[1] * hb[1] > -0.995:
                continue                             # not facing each other
            side = abs((q[0] - p[0]) * ha[1] - (q[1] - p[1]) * ha[0])
            if side > FACE_SIDE or (q[0] - p[0]) * ha[0] + (q[1] - p[1]) * ha[1] <= 0:
                continue                             # not on one straight line, ahead of it
            mid = ((p[0] + q[0]) / 2, (p[1] + q[1]) / 2)
            crossed = any(a not in edges[k] and b not in edges[k]
                          and _meet(p, q, nodes[edges[k][0]], nodes[edges[k][1]]) is not None
                          for k in {k for c in _cells(p, q, 0.0) for k in grid.get(c, ())})
            if crossed or any(math.dist(mid, t) <= TUNNEL_NAMED for t in tunnels):
                found.append((gap, a, b))
    out: List[Tuple[int, int]] = []
    used: set = set()
    for _gap, a, b in sorted(found):
        if a not in used and b not in used:
            used |= {a, b}
            out.append((a, b))
    return out


MAIN_LINE = 100.0                    # a straight running line this long, broken where lines cross it, carries on
MAIN_GAP = 130.0                     # ... across at most this gap
MAIN_SIDE = 1.5                      # ... to the next on one straight line (this far off it at most)
MAIN_CROSSED = 3                     # ... with this many drawn lines crossing the gap
SHORT_LINE = 40.0                    # two straight running lines this long facing across a short gap carry on
SHORT_GAP = 20.0                     # ... across at most this, with nothing crossing (a line drawn broken under a
SHORT_SIDE = 2.5                     # ... bridge, or by a signal or a label on it), this far off one line at most


def _broken_mains(lines: Sequence[Sequence[Point]], kinds: Sequence[str]) -> List[Tuple[Point, Point]]:
    """Two long straight running lines facing each other on one straight line across a gap of at most MAIN_GAP
    that three or more drawn lines cross: one main line drawn broken where others pass over it (Streatham's Up
    Brighton Slow under the spurs and the Portsmouth lines, Sussex 6; the Fratton lines, Wessex 51; lines drawn
    dashed through a tunnel, LNW). Joined whether or not something touches the ends (Sussex 6: the green symbols
    of a crossing drawn on them). Each end once, to the nearest."""
    mains = []
    for li, pts in enumerate(lines):
        if kinds[li] != "running" or len(pts) < 2:
            continue
        size = _length(pts)
        span = math.dist(pts[0], pts[-1])
        if size >= SHORT_LINE and size - span <= max(1.0, 0.005 * size):
            for e, other in ((pts[0], pts[-1]), (pts[-1], pts[0])):
                mains.append((e, ((e[0] - other[0]) / span, (e[1] - other[1]) / span), li, size))
    found: List[Tuple[float, Point, Point]] = []
    for n, (p, hp, la, sa) in enumerate(mains):
        for q, hq, lb, sb in mains[n + 1:]:
            gap = math.dist(p, q)
            if la == lb or not 3.0 < gap <= MAIN_GAP or hp[0] * hq[0] + hp[1] * hq[1] > -0.999:
                continue
            short = gap <= SHORT_GAP
            if not short and min(sa, sb) < MAIN_LINE:
                continue
            ahead = (q[0] - p[0]) * hp[0] + (q[1] - p[1]) * hp[1]
            side = abs((q[0] - p[0]) * hp[1] - (q[1] - p[1]) * hp[0])
            if side > (SHORT_SIDE if short else MAIN_SIDE) or ahead <= 0:
                continue                             # not ahead of it on one straight line
            if short:
                found.append((gap, p, q))
                continue
            crossed = sum(1 for li, pts in enumerate(lines) if li not in (la, lb)
                          and any(_meet(p, q, c, d) is not None for c, d in zip(pts, pts[1:])))
            if crossed >= MAIN_CROSSED:
                found.append((gap, p, q))
    out: List[Tuple[Point, Point]] = []
    used: set = set()
    for _gap, p, q in sorted(found):
        if p not in used and q not in used:
            used |= {p, q}
            out.append((p, q))
    return out


CLOSE_GAP = 12.0                     # two loose line ends facing each other this near (each by its last stretch)
CLOSE_SIDE = 2.5                     # ... and this far off one line at most are one line broken by a symbol
CLOSE_BENT = 8.0                     # ... or, this near, meeting at up to 45 degrees (a curve and a straight)


OFFSET_SIDE = (JOIN, 5.0)           # a loose end this far beside a running line, running the same way,
OFFSET_AHEAD = 20.0                 # ... where that line turns off (or stops) within this far on, carries it on
OFFSET_TURNED = 6.0                 # ... (as far off as this there),
OFFSET_BACK = 8.0                   # ... joined this far back along it (a shallow join no train turns back through)


def _offset_starts(nodes: Sequence[Point], adj: Sequence[Sequence[Tuple[int, float]]],
                   edges: Sequence[Tuple[int, int]], edge_line: Sequence[int],
                   kinds: Sequence[str]) -> List[Tuple[int, Point, int]]:
    """A line drawn starting a few points beside another where that one turns off or stops: the straight main line
    past Keymer Jn (Sussex 22) begins 4 pt below the line it carries on, which bends away to Lewes; LNW's lines begin
    3 pt off at each section break. (the end, where it joins the other line, that line's edge) for each."""
    grid: Dict[Tuple[int, int], List[int]] = {}
    for k, (i, j) in enumerate(edges):
        if edge_line[k] >= 0 and kinds[edge_line[k]] == "running":
            for c in _cells(nodes[i], nodes[j], OFFSET_SIDE[1]):
                grid.setdefault(c, []).append(k)
    out: List[Tuple[int, Point, int]] = []
    for e, a in enumerate(adj):
        if len(a) != 1:
            continue
        prev, cur, walked = e, a[0][0], math.dist(nodes[e], nodes[a[0][0]])
        while walked < OFFSET_BACK:                   # its way, from a little further in than a short first stroke
            on = [v for v, _w in adj[cur] if v != prev]
            if len(on) != 1:
                break
            walked += math.dist(nodes[cur], nodes[on[0]])
            prev, cur = cur, on[0]
        p, q = nodes[e], nodes[cur]
        size = math.dist(p, q)
        if size < 3.0:
            continue
        h = ((p[0] - q[0]) / size, (p[1] - q[1]) / size)          # outward, from its line into the gap
        best: Optional[Tuple[float, int]] = None
        for k in grid.get((int(p[0] // CELL), int(p[1] // CELL)), ()):
            i, j = edges[k]
            if e in (i, j):
                continue
            A, B = nodes[i], nodes[j]
            d, u, _m = _proj(A, B, p)
            L = math.dist(A, B) or 1.0
            along = abs((B[0] - A[0]) * h[0] + (B[1] - A[1]) * h[1]) >= 0.9 * L
            if not OFFSET_SIDE[0] < d <= OFFSET_SIDE[1] or not 0.0 < u < 1.0 or not along:
                continue
            ahead = (p[0] - OFFSET_AHEAD * h[0], p[1] - OFFSET_AHEAD * h[1])     # on, the way its line runs
            near = min((_proj(nodes[x], nodes[y], ahead)[0] for kk, (x, y) in enumerate(edges)
                        if edge_line[kk] == edge_line[k]), default=math.inf)
            if near >= OFFSET_TURNED and (best is None or d < best[0]):
                best = (d, k)
        if best is not None:
            i, j = edges[best[1]]
            _d, _u, meet = _proj(nodes[i], nodes[j], (p[0] + OFFSET_BACK * h[0], p[1] + OFFSET_BACK * h[1]))
            if math.dist(meet, p) > 1.0:
                out.append((e, meet, best[1]))
    return out


def _close_ends(nodes: Sequence[Point], adj: Sequence[Sequence[Tuple[int, float]]]) -> List[Tuple[int, int]]:
    """Two loose ends of the drawn tracks facing each other on one line across at most CLOSE_GAP: a line broken by
    an arrowhead, a signal, a boundary or the points drawn on it, curved or straight (the Down Epsom line on Wessex
    78). Each end once, to the nearest."""
    loose = [i for i, a in enumerate(adj) if len(a) == 1]
    heads: Dict[int, Tuple[float, float]] = {}
    for i in loose:
        (px, py), (qx, qy) = nodes[i], nodes[adj[i][0][0]]
        size = math.hypot(px - qx, py - qy) or 1.0
        heads[i] = ((px - qx) / size, (py - qy) / size)
    cells: Dict[Tuple[int, int], List[int]] = {}
    for i in loose:
        cells.setdefault((int(nodes[i][0] // CLOSE_GAP), int(nodes[i][1] // CLOSE_GAP)), []).append(i)
    found: List[Tuple[float, int, int]] = []
    for a in loose:
        cx, cy = int(nodes[a][0] // CLOSE_GAP), int(nodes[a][1] // CLOSE_GAP)
        for b in (b for dx in (-1, 0, 1) for dy in (-1, 0, 1) for b in cells.get((cx + dx, cy + dy), ())):
            if b <= a:
                continue
            pa, pb = nodes[a], nodes[b]
            gap = math.dist(pa, pb)
            ha, hb = heads[a], heads[b]
            if not 1.0 < gap <= CLOSE_GAP or (pb[0] - pa[0]) * ha[0] + (pb[1] - pa[1]) * ha[1] <= 0:
                continue
            facing = -(ha[0] * hb[0] + ha[1] * hb[1])
            side = abs((pb[0] - pa[0]) * ha[1] - (pb[1] - pa[1]) * ha[0])
            straight = facing >= 0.985 and side <= CLOSE_SIDE
            bent = gap <= CLOSE_BENT and facing >= 0.7 and side <= 0.6 * gap      # (a curve meeting a straight)
            if straight or bent:
                found.append((gap, a, b))
    out: List[Tuple[int, int]] = []
    used: set = set()
    for _gap, a, b in sorted(found):
        if a not in used and b not in used:
            used |= {a, b}
            out.append((a, b))
    return out


def _meet(p: Point, q: Point, c: Point, d: Point) -> Optional[Tuple[float, Point]]:
    """Where segment p-q crosses c-d: (the fraction along p-q, the point), None when they do not cross."""
    rx, ry, sx, sy = q[0] - p[0], q[1] - p[1], d[0] - c[0], d[1] - c[1]
    den = rx * sy - ry * sx
    if abs(den) < 1e-9:
        return None
    t = ((c[0] - p[0]) * sy - (c[1] - p[1]) * sx) / den
    u = ((c[0] - p[0]) * ry - (c[1] - p[1]) * rx) / den
    if 0.0 <= t <= 1.0 and 0.0 <= u <= 1.0:
        return t, (p[0] + t * rx, p[1] + t * ry)
    return None


ARROW_REACH = 30.0                  # an arrowhead drawn on a line end: its strokes reach this far along the tracks,
ARROW_SIZE = 30.0                   # ... drawn within this size, doubling over itself (this many times as long)
ARROW_DOUBLED = 1.5
SAME_END = 5.0                      # a loose end this near a line's end is that end (a stroke drawn on to its letter)


def _arrowhead(pts: Sequence[Point]) -> bool:
    """A stroke drawn as points that is an arrowhead (Kent 72: 23 pt across, 43 long, both heads of a double arrow
    in one stroke), not a crossover carried across a strip's edge (Anglia: a curve, or a short straight stroke)."""
    size = max(math.dist(a, b) for a in pts for b in pts)
    return size <= ARROW_SIZE and _length(pts) >= ARROW_DOUBLED * size


INWARD = 12.0                       # a line end's way in: from the first point of its line at least this far in


def _way_in(pts: Sequence[Point], end: Point) -> Point:
    """The point a line runs in to its end from: the first of its points at least INWARD from the end, so along the
    line and not along an arrowhead's strokes or a line crossing it near the end (Sussex 84's West London lines)."""
    seq = pts if pts[0] == end else list(reversed(pts))
    return next((q for q in seq[1:] if math.dist(q, end) >= INWARD), seq[-1])


def _inward(nodes: Sequence[Point], adj: Sequence[Sequence[Tuple[int, float]]], i: int,
            ways: Optional[Mapping[int, Point]] = None) -> Point:
    """The point a line end runs in from: along its line where the line is known (`ways`), else its longest
    stretch."""
    if ways and i in ways:
        return ways[i]
    return nodes[max(adj[i], key=lambda mw: mw[1])[0]]


STRIP_EDGE = 15.0                   # a strip's line ends this near its first or last tick's side carry on
STRIP_DEPTH = 250.0                 # a strip with no strip below it: its lines lie at most this far below its top


def _axes(page: MapPage) -> List[List[Tuple[float, float, str]]]:
    """The page's strips, top first, as the ticks of each strip's mileage axis (pdfmap.mileage_axes)."""
    return mileage_axes([(lb.text, lb.x, lb.y) for lb in page.labels])


def _mileage_strips(page: MapPage, nodes: Sequence[Point], adj: Sequence[Sequence[Tuple[int, float]]],
                    line_ends: Sequence[int], ways: Optional[Mapping[int, Point]] = None,
                    named: Optional[Mapping[int, Line]] = None) -> List[Tuple[int, int]]:
    """A strip book's page whose strips carry on with no connector letter (EM page 61: the top strip ends at 01m
    20ch, the next starts there): where one strip's last mileage tick is the next one's first, the line ends at the
    first's right side carry on, in order down the page, at the next's left side - when there are as many; else
    each named line on to the line named the same (EM page 13: the Fasts and Slows carry on, the Hendon lines
    start there)."""
    axes = _axes(page)
    loose = list(dict.fromkeys([i for i, a in enumerate(adj) if len(a) == 1] + [i for i in line_ends if adj[i]]))
    out: List[Tuple[int, int]] = []
    for k, (top, low) in enumerate(zip(axes, axes[1:])):
        if top[-1][2] != low[0][2]:
            continue
        below = axes[k + 2][0][1] if k + 2 < len(axes) else math.inf
        ends_a = sorted((nodes[i][1], i) for i in loose
                        if top[0][1] < nodes[i][1] < low[0][1] and abs(nodes[i][0] - top[-1][0]) <= STRIP_EDGE
                        and _inward(nodes, adj, i, ways)[0] < nodes[i][0])
        ends_b = sorted((nodes[i][1], i) for i in loose
                        if low[0][1] < nodes[i][1] < below and abs(nodes[i][0] - low[0][0]) <= STRIP_EDGE
                        and _inward(nodes, adj, i, ways)[0] > nodes[i][0])
        ends_a, ends_b = _one_each(ends_a, adj), _one_each(ends_b, adj)
        if ends_a and len(ends_a) == len(ends_b):
            out += [(a, b) for (_ya, a), (_yb, b) in zip(ends_a, ends_b)]
        elif named:
            by_a = Counter(named[i] for _y, i in ends_a if i in named)
            by_b = Counter(named[i] for _y, i in ends_b if i in named)
            pairs = [(next(i for _y, i in ends_a if named.get(i) == line),
                      next(i for _y, i in ends_b if named.get(i) == line))
                     for line in by_a if by_a[line] == 1 and by_b.get(line) == 1]
            out += pairs + _between(ends_a, ends_b, pairs)
    return out


def _one_each(ends: List[Tuple[float, int]], adj: Sequence[Sequence[Tuple[int, float]]]) -> List[Tuple[float, int]]:
    """A strip's line ends (height, node; top first) with two nodes at one line's end (LNE 23's Down Hertford: two
    lines meeting there, not joined) taken once: the one joined to more."""
    out: List[Tuple[float, int]] = []
    for y, i in ends:
        if out and y - out[-1][0] < SAME_END:
            if len(adj[i]) > len(adj[out[-1][1]]):
                out[-1] = (y, i)
            continue
        out.append((y, i))
    return out


def _between(ends_a: Sequence[Tuple[float, int]], ends_b: Sequence[Tuple[float, int]],
             pairs: Sequence[Tuple[int, int]]) -> List[Tuple[int, int]]:
    """Strip ends not paired by name, between the pairs that were (top to bottom on each side): where a band
    between two such pairs (or above or below them all) has as many ends on each side, those carry on in order
    (EM page 13: the Slows below the Fasts carry on to the two lines below the Fasts; the Hendon lines above them,
    two to the top strip's one curve, are left)."""
    if not pairs or any(a not in {i for _y, i in ends_a} or b not in {i for _y, i in ends_b} for a, b in pairs):
        return []
    at_a = {i: k for k, (_y, i) in enumerate(ends_a)}
    at_b = {i: k for k, (_y, i) in enumerate(ends_b)}
    cuts = sorted((at_a[a], at_b[b]) for a, b in pairs)
    if any(q[1] <= p[1] for p, q in zip(cuts, cuts[1:])):
        return []                                   # (named pairs crossing over: no order to go by)
    out: List[Tuple[int, int]] = []
    for (a0, b0), (a1, b1) in zip([(-1, -1)] + cuts, cuts + [(len(ends_a), len(ends_b))]):
        band_a, band_b = ends_a[a0 + 1:a1], ends_b[b0 + 1:b1]
        if band_a and len(band_a) == len(band_b):
            out += [(a, b) for (_ya, a), (_yb, b) in zip(band_a, band_b)]
    return out


CONNECT_FURTHER = 1.3               # ... the extra ends at one letter left out when this many times as far as the rest


def _as_many(nodes: Sequence[Point], got: List[List[int]], spots: Sequence[Point]) -> List[List[int]]:
    """The ends at the two letters (each nearest first) as many at both: when one has more, its nearest as many as
    the other has, if the rest are at least CONNECT_FURTHER times as far (Kent 3's A: the Down and Up Atlantic 23
    and 43 pt from it, the Chatham Reversible 60); [] when that is not clear, or either has none."""
    k = min(len(g) for g in got)
    if not k:
        return []
    out = []
    for g, spot in zip(got, spots):
        if len(g) > k and math.dist(nodes[g[k]], spot) < CONNECT_FURTHER * math.dist(nodes[g[k - 1]], spot):
            return []
        out.append(g[:k])
    return out


ONE_WAY = 0.985                     # cosine: tracks leaving a node within about 10 degrees of each other go one way


def _one_way(nodes: Sequence[Point], adj: Sequence[Sequence[Tuple[int, float]]], e: int) -> bool:
    """Every track from node e leaves it the same way: one line drawn twice from its end, or two strokes of a curve
    starting together (Willesden's B, Anglia 151), not a line joined by others there."""
    (px, py) = nodes[e]
    ways = [(nodes[v][0] - px, nodes[v][1] - py) for v, _w in adj[e]]
    ways = [(dx / L, dy / L) for dx, dy in ways for L in [math.hypot(dx, dy)] if L > 0]
    return bool(ways) and all(u[0] * v[0] + u[1] * v[1] >= ONE_WAY for u in ways for v in ways)


def _connectors(page: MapPage, nodes: Sequence[Point], adj: Sequence[Sequence[Tuple[int, float]]],
                line_ends: Sequence[int] = (), arrows: Collection[int] = (),
                ways: Optional[Mapping[int, Point]] = None) -> List[Tuple[int, int]]:
    """The line ends a page joins from one strip to the next by a connector letter written at both (a circled 'A'
    where the top strip leaves off, and again where the next one starts): the loose ends (and running lines' ends
    with an arrowhead drawn on them, Kent 72's B; `arrows`: the nodes of the strokes drawn as arrowheads) within
    CONNECT of each of the two, as many at both, paired in their order across the lines (counted the same way round
    for the way the lines run on; `ways`: where each running line's end runs in from, along that line)."""
    letters: Dict[str, List[Point]] = {}
    reach: Dict[Point, float] = {}
    for lb in page.labels:
        text = lb.text.strip()
        if len(text) == 1 and text.isalpha() and text.isupper() and lb.size >= 7:
            letters.setdefault(text, []).append((lb.x, lb.y))
            reach[(lb.x, lb.y)] = lb.size                                     # (a large circled letter: further)
    ends: List[int] = []                            # running lines' ends: loose, or with an arrowhead drawn on
    drawn_on: set = set()                           # the loose tips of an arrowhead drawn on one of those ends
    for e in line_ends:
        if not adj[e]:
            continue
        seen, todo = {e: 0.0}, [e]
        while todo:
            u = todo.pop()
            for v, _w in adj[u]:
                d = seen[u] + math.dist(nodes[u], nodes[v])
                if d <= ARROW_REACH and d < seen.get(v, math.inf):
                    seen[v] = d
                    todo.append(v)
        arrow = [v for v in seen if v != e and v in arrows]
        if len(adj[e]) > 1 and not arrow and not _one_way(nodes, adj, e):
            continue                                # (joined to other tracks there)
        ends.append(e)
        drawn_on.update(v for v in arrow if len(adj[v]) == 1)
        drawn_on.update(i for i, a in enumerate(adj) if len(a) == 1 and i != e
                        and math.dist(nodes[i], nodes[e]) <= SAME_END)
    loose = list(dict.fromkeys([i for i, a in enumerate(adj) if len(a) == 1 and i not in drawn_on] + ends))
    out: List[Tuple[int, int]] = []
    used: set = set()                               # (an end goes with one letter only)
    for spots in letters.values():
        if len(spots) != 2:
            continue
        sides: List[List[int]] = []
        for step in CONNECT_STEPS:                  # within CONNECT of each; for a larger letter, further when
            near: List[List[int]] = []              # that pairs more of the lines
            for spot in spots:
                within = [(math.dist(nodes[i], spot), i) for i in loose if i not in used]
                near.append([i for d, i in sorted(within) if d <= max(CONNECT, step * reach[spot])])
            got = _as_many(nodes, near, spots)
            if got and len(got[0]) > len(sides[0] if sides else []):
                sides = got
        if not sides:
            continue
        used.update(sides[0] + sides[1])

        def across(i: int, inward: bool) -> float:
            """Where end i is across the lines, measured to the left of the way a train runs on through it."""
            (px, py), (qx, qy) = nodes[i], _inward(nodes, adj, i, ways)
            dx, dy = (qx - px, qy - py) if inward else (px - qx, py - qy)
            L = math.hypot(dx, dy) or 1.0
            return (px * dy - py * dx) / L
        a = sorted(sides[0], key=lambda i: across(i, False))
        b = sorted(sides[1], key=lambda i: across(i, True))
        out += list(zip(a, b))
    return out


def _line_names(page: MapPage, lines: Sequence[Sequence[Point]], kinds: Sequence[str]) -> Dict[int, Line]:
    """Which drawn tracks (index in `lines`) the page names as a line, by the labels written beside them ('UP FAST',
    'DOWN BRIGHTON SLOW', 'DN MAIN'): the running line nearest each such label (within LINE_REACH), and the running
    lines carrying straight on from it at either end, up to a line named otherwise."""
    names: Dict[int, Line] = {}
    nearest: Dict[int, float] = {}
    for lb in page.labels:
        got = label_line(lb.text)
        if not (got[0] or got[1]):
            continue
        best: Optional[Tuple[float, int]] = None
        for li, pts in enumerate(lines):
            if kinds[li] != "running":
                continue
            for a, b in zip(pts, pts[1:]):
                d = _proj(a, b, (lb.x, lb.y))[0]
                if d <= LINE_REACH and (best is None or d < best[0]):
                    best = (d, li)
        if best is not None and best[0] < nearest.get(best[1], math.inf):
            names[best[1]] = got                    # (a line by the label nearest it: Kent 5's Down Chatham Slow,
            nearest[best[1]] = best[0]              # not a Down Loop's label further off)
    ends: Dict[Tuple[int, int], List[Tuple[int, int]]] = {}
    for li, pts in enumerate(lines):
        if kinds[li] == "running":
            for end in (0, -1):
                ends.setdefault((round(pts[end][0]), round(pts[end][1])), []).append((li, end))

    def heading(li: int, end: int) -> Tuple[float, float]:
        pts = lines[li]
        a, b = (pts[1], pts[0]) if end == 0 else (pts[-2], pts[-1])
        n = math.dist(a, b) or 1.0
        return (b[0] - a[0]) / n, (b[1] - a[1]) / n
    todo = list(names)
    while todo:
        li = todo.pop()
        for end in (0, -1):
            e = lines[li][end]
            hx, hy = heading(li, end)
            for dx in (-1, 0, 1):
                for dy in (-1, 0, 1):
                    for lj, ej in ends.get((round(e[0]) + dx, round(e[1]) + dy), ()):
                        if lj in names or math.dist(lines[lj][ej], e) > JOIN:
                            continue
                        jx, jy = heading(lj, ej)
                        if -(hx * jx + hy * jy) > 0.97:      # it carries straight on (leaving the other way)
                            names[lj] = names[li]
                            todo.append(lj)
    return names


EXIT_REACH = 120.0                  # a line's loose end this near a pointer ('To / Battersea Park / See 2') leads there
EDGE_SIDE = 60.0                    # a strip book's line ending this near the page's side runs on to the next page
SIDE_EXIT_REACH = 200.0             # a line running off the page's side goes with a pointer on that side this near
EDGE_TIME = 150                     # seconds: a train leaving the page is drawn on it at most this long (and arriving)
NAMED_REACH = 100.0                 # a timing point named by a label (a junction's) may be on any line this near it
JUNCTION_REACH = 150.0              # and a junction's on a named line this near that no nearer line is
EDGE_POINTS = 12                    # timing points looked along for where a train leaves (or came from)
_CODE = re.compile(r"^[A-Z]{2,5}\d{0,3}$")      # a line's code ('VTB1', 'BTH1'), a signal or box code
_SEE_PAGE = re.compile(r"(?i)^\s*see\s+(?:page\s+)?(\d+)")


ALIAS_REACH = 15.0                  # a fixes 'exit' row's point this near a pointer names that pointer


@dataclass
class Exit:
    """Where lines leave the page: the loose line ends by a pointer ('To / Battersea Park / See 2': the names it
    gives, the page it sends to), or by a side of a strip book's page ('L' / 'R')."""
    names: frozenset
    page_no: str
    side: str
    ends: List[Point]


DEPOT_ROAD_REACH = 12.0              # page points: a depot road's label is written this near its track
SIGNAL_NEAR = 250.0                  # page points: a signal's number alone names it this near its station's name
_SIGNAL_PLATE = re.compile(r"\b(?:sig|signal)\.?\s+([A-Z]{0,4}\s?\d{1,5}[A-Z]{0,2})\s*$", re.I)


def signal_plate(name: str) -> Optional[str]:
    """The signal a timing point is named after ('Tulse Hill Sig VC165' -> 'VC165'), or None."""
    m = _SIGNAL_PLATE.search(name or "")
    return re.sub(r"\s", "", m.group(1).upper()) if m else None


LOOP_NEAR = 400.0                    # page points: a station's loop is named this near the station's name
LOOP_REACH = 12.0                    # and its label written this near its track
_LOOP_NAME = re.compile(r"\b(up|down)\s+(?:goods\s+|passenger\s+)?(?:lp|loop)\b", re.I)
_LOOP_LABEL = re.compile(r"^\s*(up|down)\s+(?:goods\s+|passenger\s+)?loop\s*$", re.I)


def loop_way(name: str) -> Optional[str]:
    """The way of the loop a timing point is named after ('Southampton Down Goods Lp' -> 'down'), or None."""
    m = _LOOP_NAME.search(name or "")
    return m.group(1).lower() if m else None


class Places:
    """Where the timing points of trains are on one page: the platform's or road's drawn track when the view has
    it, else the TIPLOC code the page gives, else the place's own platform label or name; on the nearest track.
    `book`: every page of the page's book, so a train whose next (or last) timing point is on another page is drawn
    running off (or on from) the page's edge towards it."""

    def __init__(self, page: MapPage, graph: TrackGraph, roads: Optional[Mapping[Tuple[str, str], Road]] = None,
                 places: Optional[Mapping[str, str]] = None, book: Sequence[MapPage] = ()):
        self.page, self.graph, self.roads = page, graph, roads or {}
        self.places = places or {}                   # TIPLOC -> the station it is part of
        self.book = list(book)
        self._cache: Dict[Tuple[str, str, str], Optional[Point]] = {}
        self._options: Dict[Tuple[str, str, str], List[Point]] = {}
        self._parented: Dict[Tuple[str, str], bool] = {}
        self._loops: Set[str] = set()                    # the loops found by their own label (no other place for them)
        self._routes: Dict[int, Tuple[object, List[Optional[Point]]]] = {}
        self._joins: Dict[Tuple[Point, Point, Line], bool] = {}
        self._exits: Optional[List[Exit]] = None
        self._book_index: Optional[Dict[str, set]] = None
        self._toward: Dict[Tuple[str, str], List[int]] = {}
        self._ways: Dict[Tuple[int, int, int], Tuple[object, Optional[Tuple[List[Point], int, int]]]] = {}
        self._way_memo: Dict[tuple, Optional[List[Point]]] = {}     # (the ways to and from exits found: _way)
        self._hits: Dict[Tuple[str, str], List[Exit]] = {}
        self._titled: Optional[Dict[str, int]] = None

    # ----------------------------------------------------------------------- where lines leave the page
    def exits(self) -> List[Exit]:
        """The page's exits (worked out once): each loose running-line end goes with the pointer nearest it within
        EXIT_REACH; on a page with no pointers, the ends at its sides go with that side."""
        if self._exits is not None:
            return self._exits
        g = self.graph
        loose = [i for i in _line_ends(self.page, g) if i not in g.jumps]
        pointers = []
        for lb in self.page.labels:
            text = lb.text.strip()
            if len(text) < 3 or not re.search(r"[A-Za-z]{3}", text) or _CODE.match(text) or \
                    not _pointer(self.page, lb):
                continue                             # (not a line's code box beside a pointer: 'VTB1')
            see = next((m for o in self.page.labels if o is not lb and abs(o.x - lb.x) < 45
                        and abs(o.y - lb.y) < 4 * max(lb.size, 4.0) for m in [_SEE_PAGE.match(o.text)] if m), None)
            num = see.group(1) if see is not None else ""
            pointers.append((lb, frozenset(place_variants(text)), num))
        out: List[Exit] = []
        if pointers:
            groups: Dict[int, List[Point]] = {}
            w = self.page.width or 0.0
            for i in loose:
                p = g.nodes[i]
                d, k = min(((math.dist(p, (lb.x, lb.y)), k) for k, (lb, _n, _s) in enumerate(pointers)))
                if d > EXIT_REACH and w and (p[0] <= EDGE_SIDE or p[0] >= w - EDGE_SIDE):
                    side = [(math.dist(p, (lb.x, lb.y)), k) for k, (lb, _n, _s) in enumerate(pointers)
                            if abs(lb.x - p[0]) <= EDGE_SIDE]       # a line running off the page's side beyond
                    if side and min(side)[0] <= SIDE_EXIT_REACH:   # the reach goes with the pointer on that
                        d, k = min(side)[0], min(side)[1]          # side (Battersea Park, Sussex 2: the
                        d = min(d, EXIT_REACH)                     # Brighton Slows, 125 pt from 'To London
                if d <= EXIT_REACH:                                # Victoria')
                    groups.setdefault(k, []).append(p)
            for k, ends in groups.items():
                lb, names, num = pointers[k]
                also = [n for at, n in self.page.aliases if math.dist(at, (lb.x, lb.y)) <= ALIAS_REACH]
                for n in also:                       # (a place of the same name as another pointer's: fixes 'exit')
                    names = names | frozenset(place_variants(n))
                out.append(Exit(names, num, "", ends))
        else:
            w = self.page.width or 0.0
            left = [g.nodes[i] for i in loose if g.nodes[i][0] <= EDGE_SIDE]
            right = [g.nodes[i] for i in loose if w and g.nodes[i][0] >= w - EDGE_SIDE]
            out += [Exit(frozenset(), "", side, ends) for side, ends in (("L", left), ("R", right)) if ends]
        self._exits = out
        return out

    def _pages_naming(self, loc: str, name: str) -> List[int]:
        """The book's pages (indexes) naming a timing point (its name, its station's, or its TIPLOC code)."""
        key = (loc, name)
        if key in self._toward:
            return self._toward[key]
        if self._book_index is None:
            index: Dict[str, set] = {}
            for p in self.book:
                for text in p.texts:
                    index.setdefault(text, set()).add(p.index)
                for code in p.codes:
                    index.setdefault(code, set()).add(p.index)
            self._book_index = index
        found: set = set()
        for n in dict.fromkeys(x for x in (name, self.places.get(loc, "")) if x):
            for v in place_variants(n):
                found |= self._book_index.get(v, set())
        found |= self._book_index.get(loc, set())
        self._toward[key] = sorted(found - {self.page.index})
        return self._toward[key]

    def _exits_toward(self, pts: Sequence, order: Sequence[int]) -> Tuple[Optional[int], List[Exit]]:
        """The exits leading toward the first of the timing points `order` (indexes into pts, nearest first) the
        page has a way to: by a pointer naming it (or its station), a pointer to a page naming it, or the side of
        the page its page lies beyond. (that point's index, its exits)."""
        for j, hit in self._each_toward(pts, order):
            return j, hit
        return None, []

    def _each_toward(self, pts: Sequence, order: Sequence[int]):
        """(index, exits) for each of the timing points `order` that some exit leads toward, nearest first."""
        if not self.exits():
            return
        for j in order:
            hit = self._hit(pts[j].loc, pts[j].name)
            if hit:
                yield j, hit

    def _hit(self, loc: str, name: str) -> List[Exit]:
        """The exits leading toward a timing point (worked out once a point, whichever train)."""
        key = (loc, name)
        got = self._hits.get(key)
        if got is not None:
            return got
        exits = self.exits()
        if self._titled is None:
            self._titled = {}
            for p in self.book:
                m = re.search(r"(\d+)\s*$", p.title or "")
                if m:
                    self._titled.setdefault(m.group(1), p.index)
        names = set(place_variants(name)) | set(place_variants(self.places.get(loc, "") or name))
        hit = [e for e in exits if e.names & names]
        if not hit:
            pages = self._pages_naming(loc, name)
            hit = [e for e in exits if e.page_no and self._titled.get(e.page_no) in pages]
            if not hit and pages and any(e.side for e in exits):
                nearest = min(pages, key=lambda i: abs(i - self.page.index))
                side = "R" if nearest > self.page.index else "L"
                hit = [e for e in exits if e.side == side]
        self._hits[key] = hit
        return hit

    def _way(self, a: Optional[Point], b: Optional[Point], ends: List[Point], line: Line,
             outward: bool) -> Optional[List[Point]]:
        """The shortest train way from a to one of `ends` (outward) or from one of them to b (remembered: the trains
        leaving one platform by one exit share it)."""
        key = (a, b, tuple(ends), line, route_of(line), outward)
        if key in self._way_memo:
            return self._way_memo[key]
        if len(self._way_memo) >= ROUTES_KEPT:
            self._way_memo.clear()
        self._way_memo[key] = got = self._way_found(a, b, ends, line, outward)
        return got

    def _way_found(self, a: Optional[Point], b: Optional[Point], ends: List[Point], line: Line,
                   outward: bool) -> Optional[List[Point]]:
        best = None
        for e in ends:
            p, q = (a, e) if outward else (e, b)
            if p is None or q is None:
                continue
            far = max(4 * math.dist(p, q) + 150, 2 * ((self.page.width or 0.0) + (self.page.height or 0.0)))
            way = self.graph._run(p, q, far, line)
            if way and (best is None or self._rank(way, line) < self._rank(best, line)):
                best = way
        return best

    def _supported(self, a: Optional[Point], b: Optional[Point], exits: List[Exit], pts: Sequence,
                   order: Sequence[int], line: Line, outward: bool) -> Optional[List[Point]]:
        """The train way to (or from) the exits leading toward a timing point, those that more of its timing points
        on the way (`order`: their indexes, nearest first) also lead toward tried first: of Victoria's two exits
        both reaching a 'Battersea Pier Jn', the one toward its Battersea Park as well (the TIPLOCs en route)."""
        support: Dict[int, int] = {}
        for e in exits:
            support[id(e)] = sum(1 for k in order if any(x is e for x in self._hit(pts[k].loc, pts[k].name)))
        for level in sorted(set(support.values()), reverse=True):
            ends = [p for x in exits if support[id(x)] == level for p in x.ends]
            way = self._way(a, b, ends, line, outward)
            if way:
                return way
        return None

    def _rank(self, way: List[Point], line: Line) -> Tuple[float, float]:
        """(how far a way runs on lines the page names as other than the one booked, its length): the way to the
        edge on the train's own line first."""
        other = 0.0
        if line[0] or line[1] or route_of(line):
            for a, b in zip(way, way[1:]):
                have = self.graph.line_between(a, b)
                if have != ("", "") and other_line(line, have):
                    other += math.dist(a, b)
        return other, _length(way)

    def edge_run(self, route, i0: Optional[int], i1: Optional[int], w) -> Optional[Tuple[List[Point], int, int]]:
        """A train's way on the page while it is not between two of its timing points drawn here: leaving from i0
        towards the edge it goes off by, arriving at i1 from the edge it comes on by, or passing over the page
        between two exits. (the way, the time it starts along it, the time it ends) or None (cached per leg)."""
        key = (id(route), i0 if i0 is not None else -1, i1 if i1 is not None else -1 if i0 is not None else
               -2 - w.index)
        kept = self._ways.get(key)
        if kept is not None and kept[0] is route:
            return kept[1]
        pts = route.points
        spots = self.route_points(route)
        got: Optional[Tuple[List[Point], int, int]] = None
        if i0 is not None:                           # leaving the page: by the exit towards the first of its next
            ahead = range(i0 + 1, min(len(pts), i0 + 1 + EDGE_POINTS))                              # points
            for j, exits in self._each_toward(pts, ahead):
                way = self._supported(spots[i0], None, exits, pts, ahead, _booked(pts, i0, j), True)
                if way:                              # it can run to ('Battersea Pier Jn' is the Eastern side's
                    t0 = pts[i0].time                # exit at Victoria; the Central side's is Battersea Park)
                    got = (way, t0, min(pts[i0 + 1].first, t0 + EDGE_TIME))
                    break
        elif i1 is not None:                         # coming on to it
            behind = range(i1 - 1, max(-1, i1 - 1 - EDGE_POINTS), -1)
            for j, exits in self._each_toward(pts, behind):
                way = self._supported(None, spots[i1], exits, pts, behind, _booked(pts, j, i1), False)
                if way:
                    t1 = pts[i1].first
                    got = (way, max(pts[i1 - 1].time, t1 - EDGE_TIME), t1)
                    break
        else:                                        # over the page: in by one exit, out by another
            jb, before = self._exits_toward(pts, range(w.index, max(-1, w.index - EDGE_POINTS), -1))
            ja, after = self._exits_toward(pts, range(w.next, min(len(pts), w.next + EDGE_POINTS)))
            if jb is not None and ja is not None and not set(map(id, before)) & set(map(id, after)):
                line = _booked(pts, jb, ja)
                best = None
                for e in (e for x in before for e in x.ends):
                    way = self._way(e, None, [f for x in after for f in x.ends], line, True)
                    if way and (best is None or self._rank(way, line) < self._rank(best, line)):
                        best = way
                if best:
                    tb, ta = pts[jb].time, pts[ja].first
                    span = min(ta - tb, 2 * EDGE_TIME)
                    mid = (tb + ta) // 2
                    got = (best, mid - span // 2, mid + span // 2)
        if len(self._ways) >= ROUTES_KEPT:
            self._ways.clear()
        self._ways[key] = (route, got)
        return got

    def touches(self, route) -> bool:
        """The train may be drawn on this page: one of its timing points is drawn here, or two of them lie beyond
        two of its exits."""
        if any(self.where(p.loc, p.name, p.plat) is not None for p in route.points):
            return True                              # (where() alone: quick, and an option's point is its own)
        if not self.exits():
            return False
        seen: set = set()
        for p in route.points:
            seen |= {id(e) for e in self._hit(p.loc, p.name)}
            if len(seen) >= 2:
                return True
        return False

    def where(self, loc: str, name: str, plat: str = "") -> Optional[Point]:
        key = (loc, name, plat)
        if key not in self._cache:
            self._cache[key] = self._find(loc, name, plat)
        return self._cache[key]

    def _names_of(self, loc: str, name: str) -> List[str]:
        """The names a timing point is looked for by on the page: the longer beginnings of its own name that go on
        from its station's ('Selhurst Depot' of 'Selhurst Depot Tennison Ro', which the page labels apart from the
        station: Sussex 44), then its station's name, then its own."""
        parent = self.places.get(loc, "")
        words = name.split()
        longer = [" ".join(words[:k]) for k in range(len(words) - 1, 1, -1)]
        longer = [n for n in longer if parent and len(n) > len(parent) and n.lower().startswith(parent.lower() + " ")]
        return list(dict.fromkeys(x for x in (*longer, parent, name) if x))

    def _find(self, loc: str, name: str, plat: str) -> Optional[Point]:
        road = self.roads.get((loc, plat))
        if plat and (road is None or road.depot):
            own = self._depot_road(loc, name, plat, road.label if road is not None else "")
            if own is not None:                     # (a depot's units are counted at one spot, but a train runs
                return own                          # in on its own road where the page draws it: Selhurst's)
        if road is not None and road.pts:
            if road.depot or len(road.pts) < 2:
                spot = road.pts[0]
            else:
                lo, hi = road.extent
                spot = _along(road.pts, (lo + hi) / 2 if hi > lo else road.label_at)
            hit = self.graph.snap(spot, 8.0)
            return hit[2] if hit else spot
        plate = signal_plate(name)
        if plate is not None and loc not in self.page.codes:
            return self._signal(plate, name)
        way = loop_way(name) if loc not in self.page.codes else None
        if way is not None:
            got = self._loop(loc, name, way)
            if got is not None:                     # (else at its station, as before)
                return got
        here = self.page.codes.get(loc)
        if here is None:
            for n in self._names_of(loc, name):
                here = anchor_of(self.page, n, [loc])
                if here is not None:
                    break
        if here is not None:                         # (named by its code too: a strip book's platforms by it)
            m = re.match(r"^(\d+|[A-Z])([A-Z]?)$", (plat or "").upper())
            if m:
                anchors = [here]                     # the name its platforms are found by, then each other label
                if loc not in self.page.codes:       # naming it ('Plat 1' at Crystal Palace is nearer the
                    for n in self._names_of(loc, name):   # CRYSTAL PALACE
                        anchors += [a for a in named_at(self.page, n) if a not in anchors]     # by the line than
                for at in anchors:                   # the title the station is found by: Sussex 43)
                    lb = own_platforms(self.page.labels, at)
                    key = (m.group(1), m.group(2)) if (m.group(1), m.group(2)) in lb else (m.group(1), "")
                    got = _not_claimed(self.page.labels, at, lb.get(key), key)
                    if got is not None and not _elsewhere(self.page.labels, at, got):
                        hit = self.graph.snap((got.x, got.y), lines=True)
                        return hit[2] if hit else None
        if here is None:
            return None
        hit = self.graph.snap(here)
        return hit[2] if hit else None

    def _depot_road(self, loc: str, name: str, plat: str, depot: str) -> Optional[Point]:
        """Where a depot's road (`plat`, 'YD1' of 'Selhurst Depot Yard Roads') is on the page: on the track its
        label is written beside ('NO.1 YARD ROAD'), near where the page names the depot (`depot`, else its
        station). Only a road whose code names it (scene.DEPOT_ROAD_WORDS), or of a depot shown; else None."""
        from .scene import depot_road_names, label_for
        parent = depot or self.places.get(loc, "")
        if not parent:
            return None
        names = depot_road_names(name, parent, plat)
        if not depot:
            names = names[:-1]                      # (not a depot shown: only by its road's code)
        anchor = anchor_of(self.page, parent) if names else None
        if anchor is None:
            return None
        tracks = [t for t in self.page.tracks if t.kind in ("running", "siding")]
        for n in names:
            lb = label_for((loc, plat), n, parent, self.page.labels, anchor, tracks=tracks)
            if lb is not None and not _PLAT.match(lb.text.strip()):
                hit = self.graph.snap((lb.x, lb.y), DEPOT_ROAD_REACH, lines=True)
                if hit is not None:
                    return hit[2]
        return None

    def _loop(self, loc: str, name: str, way: str) -> Optional[Point]:
        """Where a station's loop named for its way ('Southampton Down Goods Lp') is: on the track beside the label
        the page names it by ('Down Loop'), the one nearest the station's name within LOOP_NEAR; None when there is
        none (Wessex 30 names Southampton's 'Down Loop' west of the platforms, where 5N26 runs round)."""
        station = re.split(r"\s+(?:up|down)\b", name, maxsplit=1, flags=re.I)[0].strip()
        home = anchor_of(self.page, self.places.get(loc, "") or station) if station else None
        if home is None:
            return None
        found: List[Tuple[float, Point]] = []
        for lb in self.page.labels:
            m = _LOOP_LABEL.match(lb.text)
            if m and m.group(1).lower() == way and math.dist((lb.x, lb.y), home) <= LOOP_NEAR:
                hit = self.graph.snap((lb.x, lb.y), LOOP_REACH, lines=True)
                if hit is not None:
                    found.append((math.dist((lb.x, lb.y), home), hit[2]))
        if not found:
            return None
        self._loops.add(loc)
        return min(found)[1]

    def _signal(self, plate: str, name: str) -> Optional[Point]:
        """Where a timing point named after a signal ('Tulse Hill Sig VC165', where trains turn back) is: at that
        signal on the page, its plate as written (VC165), or its number alone (165: some books leave the box's
        letters off) within SIGNAL_NEAR of its station. None when the page draws neither (its station is not the
        place: a train put there runs across the page to it, Eastbourne's EB501 on Sussex 70)."""
        from .signs import REACH as signs_reach, signs_of
        station = re.split(r"\s+(?:sig|signal)\b", name, maxsplit=1, flags=re.I)[0].strip()
        home = anchor_of(self.page, station) if station else None
        number = re.sub(r"\D", "", plate)
        found: List[Tuple[int, float, Point]] = []
        for s in signs_of(self.page, self.graph):
            if s.kind == "signal" and re.sub(r"\s", "", s.text.upper()) == plate:
                found.append((0, math.dist(s.on, home) if home is not None else 0.0, s.on))
        if not found and home is not None:          # (its number alone, written beside the line)
            for lb in self.page.labels:
                if lb.text.strip() == number and math.dist((lb.x, lb.y), home) <= SIGNAL_NEAR:
                    hit = self.graph.snap((lb.x, lb.y), signs_reach)
                    if hit is not None:
                        found.append((1, math.dist((lb.x, lb.y), home), hit[2]))
        if not found:
            return None
        at = min(found)[2]
        hit = self.graph.snap(at, 8.0)
        return hit[2] if hit else at

    def options(self, loc: str, name: str, plat: str = "") -> List[Point]:
        """Where a timing point may be on the page: where() first; for a station's point with no platform given
        (half the timing points of a VPT: Thornton Heath, booked only on the slow line), also each of the station's
        own platforms, any of which the train may run through."""
        key = (loc, name, plat)
        if key in self._options:
            return self._options[key]
        first = self.where(loc, name, plat)
        out = [first] if first is not None else []
        if first is not None and (not plat or self._by_parent(loc, name)) and (loc, plat) not in self.roads and (
                loc not in self.page.codes) and loc not in self._loops:
            for n in self._names_of(loc, name):
                here = anchor_of(self.page, n, [loc])
                if here is None:
                    continue
                from .route import is_junction
                platforms = own_platforms(self.page.labels, here)
                spots = [] if is_junction(name) else [(lb.x, lb.y) for lb in platforms.values()
                                                      if not _elsewhere(self.page.labels, here, lb)]
                for spot in spots:                               # its platforms (a junction has none)
                    hit = self.graph.snap(spot, lines=True)
                    if hit is not None and all(math.dist(hit[2], o) > 1.0 for o in out):
                        out.append(hit[2])
                strips = is_junction(name) and bool(_axes(self.page))
                for spot in named_at(self.page, n):              # each label naming it (a junction named for each
                    near = self.graph.on_each_line(spot, NAMED_REACH)      # pair of lines), on each line near it
                    if is_junction(name):                       # a named line a little further off that none of
                        have = {(*self.graph.line_at(q), route_of(self.graph.line_at(q))) for q in near}
                        for q in self.graph.on_each_line(spot, JUNCTION_REACH):     # those is (Pouparts Jn's
                            line = self.graph.line_at(q)        # label, 103 pt from the Down Brighton Slow it is
                            got = (*line, route_of(line))       # booked on, Sussex 3)
                            if any(line) and got not in have:
                                near.append(q)
                                have.add(got)
                        near += self.graph.on_each_line(spot, JUNCTION_REACH)   # then any other line that near,
                    #                                     tried last (Factory Jn's Atlantic lines, 106 pt below its
                    #                                     name on Kent 3, the only way on to Voltaire Road Jn)
                    for q in near + (self._strip_lines(spot) if strips else []):   # (a strip book's: each line of
                        if all(math.dist(q, o) > 1.0 for o in out):     # its strip at its mileage, LNE 75)
                            out.append(q)                               # passes it on the line it is booked on
                break
        elif first is not None and loc in self.page.codes and not plat:
            out += [q for q in self._strip_lines(self.page.codes[loc]) if all(math.dist(q, o) > 1.0 for o in out)]
        self._options[key] = out
        return out

    def _strip_lines(self, here: Point) -> List[Point]:
        """A strip book's place marked by its code in a box above a strip (West Hampstead South Junction, EM page
        13): its mileage on each running line of that strip (between the box and the next strip's axis), any of
        which a train booked through it without a platform may run on."""
        below = [r[0][1] for r in _axes(self.page) if r[0][1] > here[1] + STRIP_EDGE]
        return self.graph.across(here[0], here[1], min(below) if below else here[1] + STRIP_DEPTH)

    def _by_parent(self, loc: str, name: str) -> bool:
        """A timing point the page shows only by the station it is part of (Selhurst depot's exit, its roads 'ARR'
        and 'DEP', on Sussex 7 where the depot is not drawn): its road is not on the page, so any of the station's
        platforms may be where the train is. So too one whose own name finds only the station ('Selhurst T&R.S.M.D'
        read as 'Selhurst' where the depot's own label points off the page)."""
        key = (loc, name)
        if key not in self._parented:
            parent = self.places.get(loc, "")
            if not parent or parent == name:                       # (a depot is its own place: by its name alone)
                parent = STABLING_TAIL.sub("", norm_place(name)).strip(" -")
            own = anchor_of(self.page, name, [loc])
            self._parented[key] = bool(parent) and norm_place(parent) != norm_place(name) and (
                own is None or own == anchor_of(self.page, parent, []))
        return self._parented[key]

    def _joined(self, a: Point, b: Point, line: Line) -> bool:
        """A train can run from a to b along the drawn tracks (on its booked line where the page names it)."""
        key = (a, b, line)
        if key not in self._joins:
            far = 4 * math.dist(a, b) + 150
            self._joins[key] = bool(self.graph._run(a, b, far, line) or
                                    ((line[0] or line[1]) and self.graph._run(a, b, far)))   # (as path())
        return self._joins[key]

    def _line_score(self, c: Point, booked: Sequence[Line]) -> int:
        """2 when c is on a line the page names as the one the train is booked on, -2 as another, else 0; half that
        where the line is only BPLAN's likely one (so a way along the tracks, 4 a leg, always counts for more)."""
        have = self.graph.line_at(c)
        booked = [b for b in booked if b[0] or b[1]]
        if have == ("", "") or not booked:
            return 0
        weight = 1 if all(getattr(b, "guess", False) for b in booked) else 2
        return -weight if all(other_line(b, have) for b in booked) else weight

    def route_points(self, route) -> List[Optional[Point]]:
        """Where each of a route's timing points is on the page (None: not on it). A point with several options
        (a station's point with no platform given) is chosen with its neighbours as one chain: the choice that lets
        the train run along the drawn tracks from each point to the next the most times (2 for each such leg, then 1
        for a point on a line the page names as the one it is booked on, -1 as another), the first of equals (where())
        otherwise. So Leigh and Penshurst (no platforms) are put on the Up when Edenbridge's platform 1 is on the Up
        and no crossover between them leads there (Sussex 62)."""
        got = self._routes.get(id(route))
        if got is not None and got[0] is route:
            return got[1]
        with_lines(route)
        pts = route.points
        opts = [self.options(p.loc, p.name, p.plat) for p in pts]
        out: List[Optional[Point]] = [o[0] if o else None for o in opts]
        here = [i for i, o in enumerate(opts) if o]
        start = 0
        while start < len(here):                      # each run of points no more than 12 apart is one chain
            end = start + 1
            while end < len(here) and here[end] - here[end - 1] <= 12:
                end += 1
            chain = here[start:end]
            if any(len(opts[i]) > 1 for i in chain):
                for i, pick in zip(chain, self._chain(pts, opts, chain)):
                    out[i] = opts[i][pick]
            start = end
        inner = [o is not None and (p.loc, p.plat) not in self.roads and self._by_parent(p.loc, p.name)
                 for p, o in zip(pts, out)]
        was = list(out)                              # a depot this page does not draw is shown at its station (by
        for i, yes in enumerate(inner):              # parent): its points all on that one spot are left out but
            near = [j for j in (_drawn_next(was, i, -1), _drawn_next(was, i, 1)) if j is not None]   # those next
            spot = was[i]                                                                          # to the drawn
            if yes and spot is not None and near and all(inner[j] and math.dist(spot, was[j] or spot) < 1.0
                                                         for j in near):
                out[i] = None                        # railway, so moves inside it are not drawn on top of each
        #                                              other there, every shunt over every other (Selhurst depot on
        #                                              Sussex 44: 1,854 frames of overlapping trains, 157 now)
        if len(self._routes) >= ROUTES_KEPT:
            self._routes.clear()
        self._routes[id(route)] = (route, out)
        return out

    def _chain(self, pts, opts: List[List[Point]], chain: List[int]) -> List[int]:
        """The option chosen at each point of a chain (see route_points): the best total, the earliest options of
        equals."""
        def own(k: int, c: int) -> int:
            p = pts[chain[k]]
            if len(opts[chain[k]]) < 2 or self._by_parent(p.loc, p.name) or _stabling(p.name):
                return 0                            # (a depot's roads, 'AR', 'DR', 'DEE', are no line of the station's)
            legs = []                               # (the legs either side; at a chain's end, the leg off the page:
            i = chain[k]                            # Balcombe Tunnel Jn, the only point of 5B07 on Sussex 20)
            if k > 0:
                legs.append(_booked(pts, chain[k - 1], i))
            elif i > 0:
                legs.append(_booked(pts, i - 1, i))
            if k + 1 < len(chain):
                legs.append(_booked(pts, i, chain[k + 1]))
            elif i + 1 < len(pts):
                legs.append(_booked(pts, i, i + 1))
            return self._line_score(opts[chain[k]][c], legs)
        # best[c] = (score, -sum of option numbers so far, options so far)
        best: List[Tuple[int, int, List[int]]] = [(own(0, c), -c, [c]) for c in range(len(opts[chain[0]]))]
        for k in range(1, len(chain)):
            a, b = chain[k - 1], chain[k]
            fixed = len(opts[a]) == 1 and len(opts[b]) == 1          # no choice either side: no need to look
            fixed = fixed or (pts[a].loc == pts[b].loc and b - a > 1)  # off the page and back the same way: it may
            #                                     come back on another line (5J99 through West Norwood Jn, Sussex 86)
            line = _booked(pts, a, b)
            nxt: List[Tuple[int, int, List[int]]] = []
            for c, pc in enumerate(opts[b]):
                cand = max(((sc + (0 if fixed else 4 * self._joined(opts[a][p], pc, line)), tie, path)
                            for p, (sc, tie, path) in enumerate(best)), key=lambda t: (t[0], t[1]))
                nxt.append((cand[0] + own(k, c), cand[1] - c, cand[2] + [c]))
            best = nxt
        return max(best, key=lambda t: (t[0], t[1]))[2]



def _drawn_next(spots: Sequence[Optional[Point]], i: int, step: int) -> Optional[int]:
    """The nearest point drawn on the page before (step -1) or after (step 1) point i, within 12 points."""
    for j in range(i + step, i + step * 13, step):
        if not 0 <= j < len(spots):
            return None
        if spots[j] is not None:
            return j
    return None


def _big_names(labels: Sequence, named) -> List:
    """The station names written as large as `named` (uppercase, 5 letters or more, a word of 4, no digits: not the
    signals 'TVS1068 TVS1066' or the line codes 'HHH : FTL' beside Blackfriars' platforms on EM page 61), apart
    from it."""
    return [o for o in labels if o is not named and o.size >= 0.9 * named.size and o.text.isupper()
            and not any(c.isdecimal() for c in o.text) and any(len(w) >= 4 and w.isalpha() for w in o.text.split())
            and sum(c.isalpha() for c in o.text) >= 5]                 # (not a line's code: Luton's 'UDPL', EM 24)


def _not_claimed(labels: Sequence, here: Point, lb, key: Tuple[str, str]):
    """The station's platform label `lb` (numbered `key`), or, when it is another station's own (the nearest label
    so numbered to that station's name, within ELSEWHERE of it) and this station has another label so numbered
    within AREA that is no other station's, that one (Sussex 84: Imperial Wharf's 'Plat 2', 83 pt from KENSINGTON
    OLYMPIA and 86 from IMPERIAL WHARF, is Imperial Wharf's; Olympia's own 'Platform 2' is 113 pt from its name.
    Imperial Wharf keeps its 'Plat 2': Olympia's is not its own)."""
    named = next((o for o in labels if (o.x, o.y) == here), None)
    if lb is None or named is None:
        return lb
    same = []
    for o in labels:
        m = _PLAT.match(o.text.strip())
        if m and (m.group(1).upper(), m.group(2).upper()) == key:
            same.append(o)

    def claimed(p) -> bool:
        for o in _big_names(labels, named):
            d = math.dist((p.x, p.y), (o.x, o.y))
            if d <= ELSEWHERE and min(math.dist((q.x, q.y), (o.x, o.y)) for q in same) >= d:
                return True
        return False
    if not claimed(lb):
        return lb
    other = sorted((math.dist((o.x, o.y), here), id(o), o) for o in same
                   if o is not lb and not claimed(o) and not _elsewhere(labels, here, o))
    return other[0][2] if other and other[0][0] <= AREA else lb


def _elsewhere(labels: Sequence, here: Point, lb) -> bool:
    """A platform label far from where the page names a station, and much nearer another station's name written as
    large (Sutton's PLATFORM 1-4 for Banstead, 160 pt from BANSTEAD on Sussex 34): another station's platform, not a
    platform a train calling at this one may run through."""
    named = next((o for o in labels if (o.x, o.y) == here), None)
    d = math.dist((lb.x, lb.y), here)
    if named is None or d <= ELSEWHERE:
        return False
    return any(math.dist((lb.x, lb.y), (o.x, o.y)) < 0.7 * d for o in _big_names(labels, named))


ELSEWHERE = 100.0                   # a station's own platform label may be this far from its name, whatever is nearer
ROUTES_KEPT = 20000                 # trains' timing points placed, remembered per page


@dataclass
class Running:
    """Where a train is drawn on the page: its front, and its body back along the track from the front."""
    front: Point
    body: List[Point]
    moving: bool
    frm: str                            # the timing point it last left (or stands at)
    to: str                             # the next one it is heading for
    way: Optional[List[Point]] = None   # moving: the strip of its way it is on, and how far along it the front is
    upto: float = 0.0                   # (so rstools.trackmap.spacing can hold it back along it)

    def back(self, by: float, length: float = 0.0) -> Optional["Running"]:
        """The same train `by` points further back along its way (None when its way does not go back that far)."""
        if not self.way or len(self.way) < 2 or by > self.upto:
            return None
        upto = self.upto - by
        size = length or _length(self.body)
        return Running(_along(self.way, upto), _tail(self.way, upto, size), self.moving, self.frm, self.to,
                       self.way, upto)


def _tail(path: List[Point], upto: float, length: float) -> List[Point]:
    """The part of `path` from `upto - length` to `upto` (distances along it)."""
    lo = max(0.0, upto - length)
    out = [_along(path, lo)]
    done = 0.0
    for a, b in zip(path, path[1:]):
        seg = math.dist(a, b)
        if lo < done + seg < upto:
            out.append(b)
        done += seg
    out.append(_along(path, upto))
    return out


def locate(route, t: float, places: Places, length: float = BODY, linger: int = 0,
           ends: Optional[Mapping[Tuple[int, str], Point]] = None) -> Optional[Running]:
    """Where `route`'s train is on the page at t by the plan: standing at a timing point drawn there, or between two
    of them (timing points the page does not show are passed over, the train placed by the times either side);
    None when it is not on this page then (or not running). `linger`: seconds it is shown standing at its first
    point before it leaves and at its last after it arrives. `ends` (stand_ends): where its units stand at a stop,
    so it runs in to (and out from) just where they are drawn, not the platform's name."""
    ends = ends or {}
    w = route.where(t)
    pts = route.points
    if not pts:
        return None
    if w.state == "before" and linger and t >= route.start - linger:
        w = type(w)("at", 0, 0, 0.0)
    elif w.state == "after" and linger and t <= route.end + linger:
        w = type(w)("at", len(pts) - 1, len(pts) - 1, 1.0)
    if w.state in ("before", "after"):
        return None

    spots = places.route_points(route)

    def xy(i: int) -> Optional[Point]:
        return spots[i]
    def standing(index: int, here: Point) -> Running:
        prev = next((j for j in range(index - 1, max(-1, index - 6), -1)
                     if xy(j) is not None and xy(j) != here), None)
        if prev is not None:
            path = _pieces(places.graph.path(cast_point(xy(prev)), here, _booked(pts, prev, index)),
                           places.graph)[-1]               # (on its own strip of the page)
            return Running(here, _tail(path, _length(path), length), False, pts[index].name, pts[index].name)
        return Running(here, [here, here], False, pts[index].name, pts[index].name)
    if w.state == "at":
        here = ends.get((w.index, "arr")) or ends.get((w.index, "dep")) or xy(w.index)   # (where it ran in to:
        if here is None:                                                                  # no jump as it stops)
            return None
        return standing(w.index, here)
    i0 = next((j for j in range(w.index, -1, -1) if xy(j) is not None), None)
    i1 = next((j for j in range(w.next, len(pts)) if xy(j) is not None), None)
    near0 = i0 is not None and w.index - i0 <= EDGE_POINTS
    near1 = i1 is not None and i1 - w.next <= EDGE_POINTS
    between = i0 is not None and i1 is not None and i1 - i0 <= 12 and pts[i1].first - pts[i0].time <= 3 * 3600
    away = ""                                       # off the page in between: leaves by an exit and comes back
    if between and i0 is not None and i1 is not None:
        a = ends.get((i0, "dep")) or cast_point(xy(i0))
        b = ends.get((i1, "arr")) or cast_point(xy(i1))
        line = _booked(pts, i0, i1)
        shunt = pts[i0].name == pts[i1].name and places.graph.joins(a, b, line)   # (within one station: a
        #                                       shunt into its sidings and back turns back at the points, rightly)
        if i1 - i0 > 1 and a != b and not shunt and not places.graph.joins(a, b, line, forward=True):
            away = "turns" if places.graph.joins(a, b, line) else "apart"     # (out to Crystal Palace and
            #                                       back to Norwood Jn; to Eastbourne
            near1 = near1 and w.index - i0 > i1 - w.next    # and back to Hampden Park)
            near0 = near0 and not near1
        elif i1 - i0 == 1 and a != b and not places.graph.joins(a, b, line):
            return None                             # (next timing points the drawn tracks do not join: never drawn
            #                                         straight across the page)
    edge = None
    if away or not between:                         # leaving the page, coming on to it, or passing over it
        edge = places.edge_run(route, i0 if near0 else None, i1 if near1 and not near0 else None, w)
        if edge is None and not away:
            return None
    if edge is None and away == "apart":
        return None                                 # (no way along the tracks: never drawn straight across)
    if edge is None and i0 is not None and i1 is not None:
        t0, t1 = pts[i0].time, pts[i1].first        # between two of its timing points drawn here (or, where the
        way = places.graph.path(a, b, line)         # page shows no exit it leaves by, the way the tracks give)
        if a == b and not away:                     # both drawn at one spot (a depot's points by its station's
            return standing(i0, a)                  # name, Sussex 44): it waits there, a train long, not a dot
    else:
        assert edge is not None
        way, t0, t1 = edge
        if not t0 <= t <= t1:
            return None
        if near0 and i0 is not None and (i0, "dep") in ends:    # (from where its units stood)
            way = places.graph.path(ends[(i0, "dep")], way[0])[:-1] + way
        elif i1 is not None and near1 and not near0 and (i1, "arr") in ends:
            way = way[:-1] + places.graph.path(way[-1], ends[(i1, "arr")])
        a = way[0]
    frac = 0.0 if t1 <= t0 else max(0.0, min(1.0, (t - t0) / (t1 - t0)))
    if edge is None:                                # it picks up speed leaving a stop and slows into one
        from_stop = i0 is not None and getattr(pts[i0], "stops", False)
        to_stop = i1 is not None and getattr(pts[i1], "stops", False)
    else:                                           # (onto or off the page: only the end drawn here may be a stop)
        from_stop = bool(near0 and i0 is not None and getattr(pts[i0], "stops", False))
        to_stop = bool(near1 and not near0 and i1 is not None and getattr(pts[i1], "stops", False))
    frac = motion.gone(frac, t1 - t0, from_stop, to_stop)
    pieces = _pieces(way, places.graph)
    upto = frac * sum(_length(p) for p in pieces)
    path = pieces[-1]
    for path in pieces:                             # the strip of the page the train is on then
        if upto <= _length(path):
            break
        upto -= _length(path)
    upto = min(upto, _length(path))
    front = _along(path, upto) if len(path) > 1 else a
    return Running(front, _tail(path, upto, length) if len(path) > 1 else [a, a], True, pts[w.index].name,
                   pts[w.next].name, path if len(path) > 1 else None, upto)


STAND_MATCH = 120                   # seconds: a unit's stand this near a stop's time is the train's own there


def stand_ends(view, places: Places, route) -> Dict[Tuple[int, str], Point]:
    """Where a train's units stand at the place shown, at each of its stops there: {(timing point, 'arr'): where its
    front comes to rest, (timing point, 'dep'): where its front is as it leaves}. A train then runs in to and out
    from just where its units are drawn (Victoria: to the buffer stops, not the platform's name half way along),
    with no jump as it stops or starts. Only an end the tracks join to the timing point is used."""
    out: Dict[Tuple[int, str], Point] = {}
    if view is None or getattr(view, "night", False):
        return out
    came = [x for x in view.stands if x.arrived_as == route.train]
    went = [x for x in view.stands if x.leaves_as == route.train]
    if not came and not went:
        return out
    pts = route.points
    spots = places.route_points(route)
    drawn = [i for i, q in enumerate(spots) if q is not None]

    def train_end(stand, t: int, ref: Optional[Point], nearer: bool) -> Optional[Point]:
        for tr in view.at(t).trains:
            if any(x is stand or (x.unit, x.start) == (stand.unit, stand.start) for x in tr.stands):
                path = tr.path or [tr.a, tr.b]
                if ref is None:                 # (no point either side on the page: its stop end, where a train
                    return (float(tr.a[0]), float(tr.a[1]))     # draws up)
                e0, e1 = path[0], path[-1]
                pick = (e0 if math.dist(e0, ref) <= math.dist(e1, ref) else e1) if nearer else \
                    (e0 if math.dist(e0, ref) > math.dist(e1, ref) else e1)
                return (float(pick[0]), float(pick[1]))
        return None
    for k, i in enumerate(drawn):
        p = pts[i]
        if p.loc not in view.locations:
            continue
        here = cast_point(spots[i])
        prev = spots[drawn[k - 1]] if k > 0 else None
        nxt = spots[drawn[k + 1]] if k + 1 < len(drawn) else None
        got = [(abs(x.start - p.first), x) for x in came if x.loc == p.loc and abs(x.start - p.first) <= STAND_MATCH]
        if got:
            stand = min(got, key=lambda g: g[0])[1]     # its front: the end furthest from where it came from
            end = train_end(stand, stand.start, prev if prev is not None else nxt, prev is None)
            if end is not None and (end == here or places.graph._run(here, end, 4 * math.dist(here, end) + 150)):
                out[(i, "arr")] = end
        got = [(abs(x.end - p.time), x) for x in went if x.loc == p.loc and abs(x.end - p.time) <= STAND_MATCH]
        if got:
            stand = min(got, key=lambda g: g[0])[1]     # its front: the end nearest where it goes
            end = train_end(stand, max(stand.start, stand.end - 1), nxt if nxt is not None else prev,
                            nxt is not None)
            if end is not None and (end == here or places.graph._run(here, end, 4 * math.dist(here, end) + 150)):
                out[(i, "dep")] = end
    return out


def _pieces(path: List[Point], graph: TrackGraph) -> List[List[Point]]:
    """A way along the tracks cut where it jumps from one strip of the page to the next (no train is drawn across
    the page between them)."""
    out: List[List[Point]] = [path[:1]]
    for a, b in zip(path, path[1:]):
        if graph.jump(a, b):
            out.append([b])
        else:
            out[-1].append(b)
    return [p if len(p) > 1 else p * 2 for p in out]


def _stabling(name: str) -> bool:
    """A depot, sidings or yard's timing point ('Selhurst T&R.S.M.D', 'Eastbourne C.S.'): its line codes name its
    own roads, not a line the page names."""
    base = norm_place(name)
    return STABLING_TAIL.sub("", base).strip(" -") != base


def with_lines(route) -> None:
    """A GTR train read from an Attune XML given BPLAN's likely lines once (rstools.network.bplan.with_lines)."""
    from rstools.network.bplan import with_lines as given_lines
    given_lines(route)


def _booked(pts: Sequence, i0: int, i1: int) -> Line:
    """The line a train is booked on from timing point i0 to i1 (the VPT's line code of the legs between them, the
    first that names one), ('', '') when none is given (an Attune XML gives none). A code naming no direction ('SL',
    'FL') takes it from the nearest code either side that does (DIRECTION_NEAR points, not across a long stop where
    the train may turn back): 5B07 comes off the Up Main at Copyhold Jn on to the slow, the Up Slow (Sussex 20)."""
    for p in pts[i0:i1]:
        code = getattr(p, "line", "")
        if code:
            guess = bool(getattr(p, "line_guess", False))
            got = code_line(code)
            if got[1] and not got[0]:
                way = _direction_near(pts, i0, i1)
                if way:
                    return RouteLine(way, got[1], route_of(got), guess)
            if got[0] or got[1]:
                return RouteLine(got[0], got[1], route_of(got), guess) if guess else got
    return "", ""


DIRECTION_NEAR = 3                  # timing points either side a line code's direction is borrowed from
TURN_STOP = 240                     # seconds: a stop this long may be where the train turns back


_DEPOT_WORD = re.compile(r"(?i)(?<![a-z])(?:depot|sidings?|yard|tmd|t&rsmd|carriage)(?![a-z])")   # (a cut name)


def _way_of(p) -> str:
    """The direction a timing point's line code gives, where it names a running line too ('UML': 'Up'; not a depot's
    road: Selhurst depot's 'DR')."""
    code = getattr(p, "line", "") or ""
    name = getattr(p, "name", "") or ""
    if _stabling(name) or _DEPOT_WORD.search(name):
        return ""
    got = code_line(code) if code else ("", "")
    return got[0] if got[0] and got[1] else ""


def _direction_near(pts: Sequence, i0: int, i1: int) -> str:
    def stays(p) -> bool:
        return p.arr is not None and p.dep is not None and p.dep - p.arr >= TURN_STOP
    back, ahead = "", ""
    for k in range(i0 - 1, max(-1, i0 - 1 - DIRECTION_NEAR), -1):
        if stays(pts[k + 1]):
            break                           # (the train stood long at the point after: it may have turned there)
        way = _way_of(pts[k])
        if way:
            back = way
            break
    for k in range(i1, min(len(pts), i1 + DIRECTION_NEAR)):
        if stays(pts[k]):
            break
        way = _way_of(pts[k])
        if way:
            ahead = way
            break
    return back or ahead


def cast_point(p: Optional[Point]) -> Point:
    assert p is not None
    return p


GRAPHS_KEPT = 9                     # pages whose track network is kept (the last used: the page shown among them)


class _Made:
    """One page's track network, made once: a caller wanting it while it is being made waits on its own lock, and a
    caller wanting another page's is not held up meanwhile."""
    __slots__ = ("lock", "graph")

    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.graph: Optional[TrackGraph] = None


_GRAPHS: "OrderedDict[int, Tuple[MapPage, _Made]]" = OrderedDict()   # id(page) -> (the page, its network)
_GRAPH_LOCK = threading.Lock()      # (helper threads make networks while the window's thread reads them)


def graph_of(page: MapPage) -> TrackGraph:
    """The page's track network, made once per page and shared by all that need it (the window, the units'
    platforms by direction, the marks for places off the maps, the signs and the copies' quality; audit 4: each once
    made and kept its own). The last GRAPHS_KEPT pages' are kept, by id(page) with the page itself kept beside it
    and compared with `is`, so another page given the same id later is never drawn on this one's tracks. Safe from
    several threads at once: one makes a page's network while the others wanting it wait for it."""
    with _GRAPH_LOCK:
        got = _GRAPHS.get(id(page))
        if got is None or got[0] is not page:
            got = (page, _Made())
            _GRAPHS[id(page)] = got
        _GRAPHS.move_to_end(id(page))
        while len(_GRAPHS) > GRAPHS_KEPT:
            _GRAPHS.popitem(last=False)
        made = got[1]
    with made.lock:
        if made.graph is None:
            made.graph = TrackGraph(page)
        return made.graph


STUB = 20.0                         # a stroke this short at a line's end (an arrowhead) does not carry it on


def _line_ends(page: MapPage, g: TrackGraph, ways: Optional[Dict[int, Point]] = None) -> List[int]:
    """The nodes where a running line ends with no other running line or siding carrying on from it (an arrowhead
    or a short stub drawn there aside, or a line crossing it square - a tunnel's portal - does not): where lines
    leave the page, or stop."""
    lines = [(t.kind, pts) for t, pts in ((t, _unkinked(_on_page(t.pts, page))) for t in page.tracks
                                          if t.kind in ("running", "siding") and t.length >= STUB)
             if len(pts) >= 2]
    out: List[int] = []
    for kind, pts in lines:                         # (as the network has them: a band's stub across its end off)
        if kind != "running":
            continue
        for e, inner in ((pts[0], pts[1]), (pts[-1], pts[-2])):
            if any(o is not pts and _carries_on(e, inner, o) for _k, o in lines):
                continue
            n = g._ids.get((round(e[0] * 2), round(e[1] * 2)))
            if n is not None:
                out.append(n)
                if ways is not None:
                    ways.setdefault(n, _way_in(pts, e))     # (where it runs in from, along this line)
    return list(dict.fromkeys(out))


def _carries_on(e: Point, inner: Point, pts: Sequence[Point]) -> bool:
    """A line (pts) passes within JOIN of a line's end e (the line running in from `inner`), not square across it,
    and reaches on past it (a short piece drawn over the line's last stretch, EM page 157's track circuits, ends
    where it ends: it carries nothing on)."""
    hx, hy = e[0] - inner[0], e[1] - inner[1]
    h = math.hypot(hx, hy) or 1.0
    if max((q[0] - e[0]) * hx + (q[1] - e[1]) * hy for q in pts) <= JOIN * h:
        return False
    for a, b in zip(pts, pts[1:]):
        if _proj(a, b, e)[0] <= JOIN:
            sx, sy = b[0] - a[0], b[1] - a[1]
            s = math.hypot(sx, sy) or 1.0
            if abs(hx * sx + hy * sy) / (h * s) >= 0.5:       # within 60 degrees of it, either way
                return True
    return False


def book_of(map_name: str) -> List[MapPage]:
    """The pages of the kept map a view's page is from ([] for pages joined into one view, or a map not kept)."""
    from .pdfmap import load_map, stored_maps
    if not map_name or map_name not in stored_maps():
        return []
    try:
        return load_map(map_name)
    except (OSError, ValueError):
        return []


def places_of(points: Sequence) -> Dict[str, str]:
    """TIPLOC -> the station each of a route's timing points is part of (by the route's own names). A junction is
    its own ('Streatham North Jn' is not Streatham station)."""
    from .occupancy import parent_of
    from .route import is_junction
    names = {p.loc: p.name for p in points}
    return {loc: name if is_junction(name) else parent_of(names, name) for loc, name in names.items()}
