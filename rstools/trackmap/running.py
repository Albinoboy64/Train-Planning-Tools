"""A train on its way between stations on a page of the track maps: where each of its timing points is on the page
(its platform's road, the TIPLOC code the page gives, else the place's name, put on the nearest drawn track), the way
along the drawn tracks from one point to the next, and so where the train is at any moment by the plan. The track map
view uses it to draw a followed or compared train moving along the line, not jumping from station to station."""
from __future__ import annotations

import heapq
import math
from collections import Counter
import re
from dataclasses import dataclass
from typing import Dict, List, Mapping, Optional, Sequence, Tuple

from .pdfmap import MapPage
from .scene import Line, Road, _along, _length, anchor_of, label_line, named_at, own_platforms

Point = Tuple[float, float]
JOIN = 2.5                          # two drawn tracks this close at an end are joined (points, crossings)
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


def _cells(a: Point, b: Point, pad: float):
    x0, x1 = sorted((a[0], b[0]))
    y0, y1 = sorted((a[1], b[1]))
    for i in range(int((x0 - pad) // CELL), int((x1 + pad) // CELL) + 1):
        for j in range(int((y0 - pad) // CELL), int((y1 + pad) // CELL) + 1):
            yield i, j


EDGE = 50.0                         # how far off the page a drawn track may run (anything further is cut back)
PATHS_KEPT = 5000                   # ways along the tracks remembered per page
MAX_TURN = 110.0                    # degrees: a train never turns more than this at a node (no reversing at points)
LINE_REACH = 12.0                   # a line's name ('UP FAST') is written at most this far from its track
OTHER_LINE = 4.0                    # the cost of running on a line named otherwise than the one the train is booked on
CONNECT = 40.0                      # a strip's line ends this near a connector letter ('A') carry on at its pair
CROSS_GAP = 40.0                    # a line drawn broken where it crosses others: carried on at most this far
CROSS_STEP = 8.0                    # ... stopping at most this short of each line it crosses, and of the line it meets
CROSS_LINE = 60.0                   # ... a running line at least this long

def code_line(code: str) -> Line:
    """The line a VPT's line code names (rstools.timetable.s4lines.parse_code): ('Down', 'Fast') for 'DBF'."""
    from rstools.timetable.s4lines import parse_code
    return parse_code(code)


def other_line(want: Line, have: Line) -> bool:
    """A track named `have` is not the line `want`: their directions or kinds differ where both say."""
    return bool((want[0] and have[0] and want[0] != have[0]) or (want[1] and have[1] and want[1] != have[1]))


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
        kept = [(t.kind, pts) for t, pts in ((t, _on_page(t.pts, page)) for t in page.tracks if t.kind in _LINES)
                if len(pts) >= 2 and _length(pts) >= 3]
        lines = [pts for _k, pts in kept]
        self.kinds = [k for k, _p in kept]
        grid: Dict[Tuple[int, int], List[Tuple[int, int]]] = {}
        for li, pts in enumerate(lines):
            for si, (a, b) in enumerate(zip(pts, pts[1:])):
                for c in _cells(a, b, JOIN):
                    grid.setdefault(c, []).append((li, si))
        inserts: Dict[Tuple[int, int], List[Tuple[float, Point]]] = {}
        joins: List[Tuple[Point, Point]] = []
        for li, pts in enumerate(lines):
            for end in (pts[0], pts[-1]):
                c = (int(end[0] // CELL), int(end[1] // CELL))
                for lj, sj in set(grid.get(c, [])):
                    if lj == li:
                        continue
                    a, b = lines[lj][sj], lines[lj][sj + 1]
                    d, u, q = _proj(a, b, end)
                    if d <= JOIN:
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
        self._paths: Dict[Tuple[Point, Point, Line], List[Point]] = {}
        self.jumps: Dict[int, Tuple[int, Tuple[float, float]]] = {}   # node -> (its pair, the way in from there)
        for end_a, end_b in _connectors(page, self.nodes, self.adj):
            for here, there in ((end_a, end_b), (end_b, end_a)):
                (px, py), (qx, qy) = self.nodes[there], self.nodes[self.adj[there][0][0]]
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

    def line_of(self, i: int, j: int) -> Line:
        """The name of the line the edge i-j is part of (('', '') where none is written)."""
        k = self._pair.get((i, j))
        return self.names.get(self.edge_line[k], ("", "")) if k is not None else ("", "")

    def snap(self, p: Point, reach: float = SNAP) -> Optional[Tuple[float, int, Point]]:
        """The nearest point of a drawn track to p within `reach`: (distance, edge, point)."""
        best: Optional[Tuple[float, int, Point]] = None
        cx, cy = int(p[0] // CELL), int(p[1] // CELL)
        r = int(reach // CELL) + 1
        seen = set()
        for i in range(cx - r, cx + r + 1):
            for j in range(cy - r, cy + r + 1):
                for k in self._grid.get((i, j), ()):
                    if k in seen:
                        continue
                    seen.add(k)
                    a, b = self.nodes[self.edges[k][0]], self.nodes[self.edges[k][1]]
                    d, _u, q = _proj(a, b, p)
                    if d <= reach and (best is None or d < best[0]):
                        best = (d, k, q)
        return best

    def path(self, p: Point, q: Point, line: Line = ("", "")) -> List[Point]:
        """The way along the drawn tracks from p to q (both on a track): the shortest a train can run - never
        turning back at a set of points or a junction - and, given the line it is booked on (`line`, from a VPT's
        line code), keeping to the tracks named that line where the page names them; straight from one to the
        other when the tracks do not join them (or the way round is far longer than the gap)."""
        key = (p, q, line)
        if key in self._paths:
            return self._paths[key]
        far = 4 * math.dist(p, q) + 150
        got = self._run(p, q, far, line) or self._search(p, q, far)
        if not got:
            got = [p, q]
        if len(self._paths) >= PATHS_KEPT:
            self._paths.clear()
        self._paths[key] = got
        return got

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
        point long, so never back through a set of points or a junction. Given `line`, tracks the page names as
        another line cost OTHER_LINE times their length. [] when there is no such way no longer than `longest`."""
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
            return w * OTHER_LINE if other_line(line, self.names.get(li, ("", ""))) else w
        cos_max = math.cos(math.radians(MAX_TURN))
        longest = max(longest, self.far)

        def left(b: Point) -> float:
            return 0.0 if self.jumps else math.dist(b, q)
        first = (start, start)
        dist: Dict[Tuple[int, int], float] = {first: 0.0}
        head: Dict[Tuple[int, int], Tuple[float, float]] = {first: (0.0, 0.0)}
        back: Dict[Tuple[int, int], Tuple[int, int]] = {}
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
                ns = (m, n)
                nd = d + (0.0 if jumped else cost(n, m, w))
                if nd < dist.get(ns, math.inf):
                    dist[ns] = nd
                    head[ns] = self.jumps[n][1] if jumped else (sx / seg, sy / seg) if seg >= 1.0 else (hx, hy)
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


def _connectors(page: MapPage, nodes: Sequence[Point], adj: Sequence[Sequence[Tuple[int, float]]]
                ) -> List[Tuple[int, int]]:
    """The line ends a page joins from one strip to the next by a connector letter written at both (a circled 'A'
    where the top strip leaves off, and again where the next one starts): the loose ends within CONNECT of each of
    the two, as many at both, paired in their order across the lines (counted the same way round for the way the
    lines run on)."""
    letters: Dict[str, List[Point]] = {}
    for lb in page.labels:
        text = lb.text.strip()
        if len(text) == 1 and text.isalpha() and text.isupper() and lb.size >= 7:
            letters.setdefault(text, []).append((lb.x, lb.y))
    loose = [i for i, a in enumerate(adj) if len(a) == 1]
    out: List[Tuple[int, int]] = []
    for spots in letters.values():
        if len(spots) != 2:
            continue
        sides = []
        for spot in spots:
            ends = [i for i in loose if math.dist(nodes[i], spot) <= CONNECT]
            sides.append(ends)
        if not sides[0] or len(sides[0]) != len(sides[1]):
            continue

        def across(i: int, inward: bool) -> float:
            """Where end i is across the lines, measured to the left of the way a train runs on through it."""
            (px, py), (qx, qy) = nodes[i], nodes[adj[i][0][0]]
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
        if best is not None:
            names.setdefault(best[1], got)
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


class Places:
    """Where the timing points of trains are on one page: the platform's or road's drawn track when the view has
    it, else the TIPLOC code the page gives, else the place's own platform label or name; on the nearest track."""

    def __init__(self, page: MapPage, graph: TrackGraph, roads: Optional[Mapping[Tuple[str, str], Road]] = None,
                 places: Optional[Mapping[str, str]] = None):
        self.page, self.graph, self.roads = page, graph, roads or {}
        self.places = places or {}                   # TIPLOC -> the station it is part of
        self._cache: Dict[Tuple[str, str, str], Optional[Point]] = {}
        self._options: Dict[Tuple[str, str, str], List[Point]] = {}
        self._routes: Dict[int, Tuple[object, List[Optional[Point]]]] = {}
        self._joins: Dict[Tuple[Point, Point, Line], bool] = {}

    def where(self, loc: str, name: str, plat: str = "") -> Optional[Point]:
        key = (loc, name, plat)
        if key not in self._cache:
            self._cache[key] = self._find(loc, name, plat)
        return self._cache[key]

    def _find(self, loc: str, name: str, plat: str) -> Optional[Point]:
        road = self.roads.get((loc, plat))
        if road is not None and road.pts:
            if road.depot or len(road.pts) < 2:
                spot = road.pts[0]
            else:
                lo, hi = road.extent
                spot = _along(road.pts, (lo + hi) / 2 if hi > lo else road.label_at)
            hit = self.graph.snap(spot, 8.0)
            return hit[2] if hit else spot
        here = self.page.codes.get(loc)
        if here is None:
            for n in dict.fromkeys(x for x in (self.places.get(loc, ""), name) if x):
                here = anchor_of(self.page, n, [loc])
                if here is not None:
                    m = re.match(r"^(\d+|[A-Z])([A-Z]?)$", (plat or "").upper())
                    if m:
                        lb = own_platforms(self.page.labels, here)
                        got = lb.get((m.group(1), m.group(2))) or lb.get((m.group(1), ""))
                        if got is not None:
                            here = (got.x, got.y)
                    break
        if here is None:
            return None
        hit = self.graph.snap(here)
        return hit[2] if hit else None

    def options(self, loc: str, name: str, plat: str = "") -> List[Point]:
        """Where a timing point may be on the page: where() first; for a station's point with no platform given
        (half the timing points of a VPT: Thornton Heath, booked only on the slow line), also each of the station's
        own platforms, any of which the train may run through."""
        key = (loc, name, plat)
        if key in self._options:
            return self._options[key]
        first = self.where(loc, name, plat)
        out = [first] if first is not None else []
        if first is not None and not plat and (loc, plat) not in self.roads and loc not in self.page.codes:
            for n in dict.fromkeys(x for x in (self.places.get(loc, ""), name) if x):
                here = anchor_of(self.page, n, [loc])
                if here is None:
                    continue
                spots = [(lb.x, lb.y) for lb in own_platforms(self.page.labels, here).values()]
                for spot in spots + named_at(self.page, n):    # its platforms, and each label naming it (a
                    hit = self.graph.snap(spot)                  # junction named for each pair of lines)
                    if hit is not None and all(math.dist(hit[2], o) > 1.0 for o in out):
                        out.append(hit[2])
                break
        self._options[key] = out
        return out

    def _joined(self, a: Point, b: Point, line: Line) -> bool:
        """A train can run from a to b along the drawn tracks (on its booked line where the page names it)."""
        key = (a, b, line)
        if key not in self._joins:
            self._joins[key] = bool(self.graph._run(a, b, 4 * math.dist(a, b) + 150, line))
        return self._joins[key]

    def _score(self, c: Point, before: Optional[Tuple[Point, Line]],
               after: Optional[Tuple[List[Point], Line]]) -> int:
        """How many of its neighbours (the point before, any option of the point after) a train runs to from c."""
        s = 0
        if before is not None and self._joined(before[0], c, before[1]):
            s += 1
        if after is not None and any(self._joined(c, d, after[1]) for d in after[0]):
            s += 1
        return s

    def route_points(self, route) -> List[Optional[Point]]:
        """Where each of a route's timing points is on the page (None: not on it). A point with several options
        (a station's point with no platform given) is the one a train can run to from the point before and on to
        the point after along the drawn tracks, both if one does, else either; where() when none does."""
        got = self._routes.get(id(route))
        if got is not None and got[0] is route:
            return got[1]
        pts = route.points
        opts = [self.options(p.loc, p.name, p.plat) for p in pts]
        out: List[Optional[Point]] = [o[0] if o else None for o in opts]
        for i, o in enumerate(opts):
            if len(o) < 2:
                continue
            prev = next((j for j in range(i - 1, max(-1, i - 13), -1) if out[j] is not None), None)
            nxt = next((j for j in range(i + 1, min(len(pts), i + 13)) if opts[j]), None)
            before = (cast_point(out[prev]), _booked(pts, prev, i)) if prev is not None else None
            after = (opts[nxt], _booked(pts, i, nxt)) if nxt is not None else None
            out[i] = max(o, key=lambda c: self._score(c, before, after))   # (the first of equals: where())
        if len(self._routes) >= ROUTES_KEPT:
            self._routes.clear()
        self._routes[id(route)] = (route, out)
        return out


ROUTES_KEPT = 20000                 # trains' timing points placed, remembered per page


@dataclass
class Running:
    """Where a train is drawn on the page: its front, and its body back along the track from the front."""
    front: Point
    body: List[Point]
    moving: bool
    frm: str                            # the timing point it last left (or stands at)
    to: str                             # the next one it is heading for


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


def locate(route, t: int, places: Places, length: float = BODY, linger: int = 0) -> Optional[Running]:
    """Where `route`'s train is on the page at t by the plan: standing at a timing point drawn there, or between two
    of them (timing points the page does not show are passed over, the train placed by the times either side);
    None when it is not on this page then (or not running). `linger`: seconds it is shown standing at its first
    point before it leaves and at its last after it arrives."""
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
    if w.state == "at":
        here = xy(w.index)
        if here is None:
            return None
        prev = next((j for j in range(w.index - 1, max(-1, w.index - 6), -1) if xy(j) is not None), None)
        if prev is not None:
            path = _pieces(places.graph.path(cast_point(xy(prev)), here, _booked(pts, prev, w.index)),
                           places.graph)[-1]               # (on its own strip of the page)
            return Running(here, _tail(path, _length(path), length), False, pts[w.index].name, pts[w.index].name)
        return Running(here, [here, here], False, pts[w.index].name, pts[w.index].name)
    i0 = next((j for j in range(w.index, -1, -1) if xy(j) is not None), None)
    i1 = next((j for j in range(w.next, len(pts)) if xy(j) is not None), None)
    if i0 is None or i1 is None:
        return None
    t0, t1 = pts[i0].time, pts[i1].first
    if i1 - i0 > 12 or t1 - t0 > 3 * 3600:
        return None                                 # leaves the page and comes back far later: not between them
    frac = 0.0 if t1 <= t0 else max(0.0, min(1.0, (t - t0) / (t1 - t0)))
    a, b = cast_point(xy(i0)), cast_point(xy(i1))
    pieces = _pieces(places.graph.path(a, b, _booked(pts, i0, i1)), places.graph)
    upto = frac * sum(_length(p) for p in pieces)
    path = pieces[-1]
    for path in pieces:                             # the strip of the page the train is on then
        if upto <= _length(path):
            break
        upto -= _length(path)
    upto = min(upto, _length(path))
    front = _along(path, upto) if len(path) > 1 else a
    return Running(front, _tail(path, upto, length) if len(path) > 1 else [a, a], True, pts[w.index].name,
                   pts[w.next].name)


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


def _booked(pts: Sequence, i0: int, i1: int) -> Line:
    """The line a train is booked on from timing point i0 to i1 (the VPT's line code of the legs between them, the
    first that names one), ('', '') when none is given (an Attune XML gives none)."""
    for p in pts[i0:i1]:
        code = getattr(p, "line", "")
        if code:
            got = code_line(code)
            if got[0] or got[1]:
                return got
    return "", ""


def cast_point(p: Optional[Point]) -> Point:
    assert p is not None
    return p


def graph_of(page: MapPage, cache: Dict[int, Tuple[MapPage, TrackGraph]]) -> TrackGraph:
    """The page's track network, made once per page (`cache`: id(page) -> (the page, its graph); the page is kept
    with it, so another page given the same id later is never drawn on this one's tracks)."""
    got = cache.get(id(page))
    if got is not None and got[0] is page:
        return got[1]
    if len(cache) > 8:
        cache.clear()
    g = TrackGraph(page)
    cache[id(page)] = (page, g)
    return g


def places_of(points: Sequence) -> Dict[str, str]:
    """TIPLOC -> the station each of a route's timing points is part of (by the route's own names)."""
    from .occupancy import parent_of
    names = {p.loc: p.name for p in points}
    return {loc: parent_of(names, name) for loc, name in names.items()}
