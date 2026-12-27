"""The way along the railway between two places of the network: the shortest run along Network Rail's lines
(tracks.py) from the line nearest one place to the line nearest the other, in network units. The network draws its
lines along these runs, puts the points it has no place for on them, and moves the trains along them, so a train
timed only at Dorking and Warnham runs by Holmwood and Ockley, not across the fields."""
from __future__ import annotations

import bisect
import heapq
import math
from typing import Callable, Dict, List, Optional, Sequence, Tuple

Point = Tuple[float, float]
CELL = 20.0                 # the grid the lines are filed in (2 km)
REACH = 10.0                # a place further than this (1 km) from every line is not on the railway shipped
DETOUR = 2.2                # a run longer than this times the straight distance (plus SLACK) is not taken ...
SLACK = 30.0                # ... (3 km): the places are then not on one line that joins them (a branch's reversal
#                             or a triangle is longer than it looks: Littlehampton to Angmering is 8 km for 4)
SAME_LINE = 0.015           # lines nearer than this (1.5 m) where they cross a square line are one (tracks are ~4 m)


class Railway:
    """The lines (graph edges, each a list of points) and the junctions between them (graph nodes)."""

    def __init__(self, graph: Dict[str, list], to_units: Callable[[float, float], Point]):
        self.nodes: List[Point] = [to_units(e, n) for e, n in graph.get("nodes", [])]
        self.edges: List[List[Point]] = []
        self.ends: List[Tuple[int, int]] = []
        self.runs: List[List[float]] = []                   # each edge's distance along it at each of its points
        info = graph.get("info")                            # each edge's track model row (tracks.Tag), if given
        self.info: Optional[list] = info if isinstance(info, list) and len(info) == len(graph.get("edges", [])) \
            else None
        self.adj: Dict[int, List[Tuple[int, int, float]]] = {}   # node -> (edge, other node, length)
        for a, b, mid in graph.get("edges", []):
            pts = [self.nodes[a]] + [to_units(mid[i], mid[i + 1]) for i in range(0, len(mid), 2)] + [self.nodes[b]]
            run = [0.0]
            for p, q in zip(pts, pts[1:]):
                run.append(run[-1] + math.dist(p, q))
            k = len(self.edges)
            self.edges.append(pts)
            self.ends.append((a, b))
            self.runs.append(run)
            self.adj.setdefault(a, []).append((k, b, run[-1]))
            self.adj.setdefault(b, []).append((k, a, run[-1]))
        self.grid: Dict[Tuple[int, int], List[Tuple[int, int]]] = {}
        self._near: Dict[tuple, List[Tuple[int, float, Point, float]]] = {}   # nearby(), remembered
        for k, pts in enumerate(self.edges):
            for s in range(len(pts) - 1):
                (ax, ay), (bx, by) = pts[s], pts[s + 1]
                for cx in range(int(min(ax, bx) // CELL), int(max(ax, bx) // CELL) + 1):
                    for cy in range(int(min(ay, by) // CELL), int(max(ay, by) // CELL) + 1):
                        self.grid.setdefault((cx, cy), []).append((k, s))

    def __bool__(self) -> bool:
        return bool(self.edges)

    # ------------------------------------------------------------------------------------------------ finding
    def locate(self, p: Point, reach: float = REACH) -> Optional[Tuple[int, float, Point, float]]:
        """The nearest point on a line to p, within reach: (edge, distance along it, the point, distance from p)."""
        best: Optional[Tuple[int, float, Point, float]] = None
        for gx in range(int((p[0] - reach) // CELL), int((p[0] + reach) // CELL) + 1):    # (only the cells
            for gy in range(int((p[1] - reach) // CELL), int((p[1] + reach) // CELL) + 1):  # within reach)
                for k, s in self.grid.get((gx, gy), ()):
                    (ax, ay), (bx, by) = self.edges[k][s], self.edges[k][s + 1]
                    dx, dy = bx - ax, by - ay
                    d2 = dx * dx + dy * dy
                    t = 0.0 if d2 == 0 else max(0.0, min(1.0, ((p[0] - ax) * dx + (p[1] - ay) * dy) / d2))
                    q = (ax + dx * t, ay + dy * t)
                    d = math.dist(p, q)
                    if d <= reach and (best is None or d < best[3]):
                        best = (k, self.runs[k][s] + math.sqrt(d2) * t, q, d)
        return best

    def nearby(self, p: Point, reach: float = REACH, spread: float = 3.0, most: int = 4
               ) -> List[Tuple[int, float, Point, float]]:
        """The nearest point on each line within reach of p that is no more than `spread` (300 m) further than the
        nearest of all, the nearest first: a station where several routes run side by side (Clapham Junction) is on
        each of them."""
        key = (p, reach, spread, most)
        kept = self._near.get(key)          # (asked once: another thread can clear them in between)
        if kept is not None:
            return kept
        if len(self._near) > 50000:
            self._near.clear()
        best: Dict[int, Tuple[int, float, Point, float]] = {}
        for gx in range(int((p[0] - reach) // CELL), int((p[0] + reach) // CELL) + 1):
            for gy in range(int((p[1] - reach) // CELL), int((p[1] + reach) // CELL) + 1):
                for k, s in self.grid.get((gx, gy), ()):
                    (ax, ay), (bx, by) = self.edges[k][s], self.edges[k][s + 1]
                    dx, dy = bx - ax, by - ay
                    d2 = dx * dx + dy * dy
                    t = 0.0 if d2 == 0 else max(0.0, min(1.0, ((p[0] - ax) * dx + (p[1] - ay) * dy) / d2))
                    q = (ax + dx * t, ay + dy * t)
                    d = math.dist(p, q)
                    if d <= reach and (k not in best or d < best[k][3]):
                        best[k] = (k, self.runs[k][s] + math.sqrt(d2) * t, q, d)
        found = sorted(best.values(), key=lambda b: b[3])
        near = [b for b in found if b[3] <= found[0][3] + spread][:most] if found else []
        self._near[key] = near
        return near

    def heading(self, k: int, s: float) -> Point:
        """Which way edge k runs at distance s along it (a unit vector)."""
        pts, run = self.edges[k], self.runs[k]
        i = min(max(bisect.bisect_right(run, s) - 1, 0), len(pts) - 2)
        (ax, ay), (bx, by) = pts[i], pts[i + 1]
        d = math.hypot(bx - ax, by - ay) or 1.0
        return (bx - ax) / d, (by - ay) / d

    def across(self, p: Point, way: Point, reach: float) -> List[Point]:
        """Where the lines cross the line through p square to `way` (a unit vector), within reach either side, from
        the left of `way` to its right (y down); crossings nearer than SAME_LINE are one line (a crossover's)."""
        nx, ny = -way[1], way[0]                       # square to the way, pointing to its right (y down)
        a = (p[0] - nx * reach, p[1] - ny * reach)
        b = (p[0] + nx * reach, p[1] + ny * reach)
        seen: set = set()
        found: List[Tuple[float, Point]] = []
        for cx in range(int(min(a[0], b[0]) // CELL), int(max(a[0], b[0]) // CELL) + 1):
            for cy in range(int(min(a[1], b[1]) // CELL), int(max(a[1], b[1]) // CELL) + 1):
                for k, s in self.grid.get((cx, cy), ()):
                    if (k, s) in seen:
                        continue
                    seen.add((k, s))
                    (ax, ay), (bx, by) = self.edges[k][s], self.edges[k][s + 1]
                    dx, dy = bx - ax, by - ay
                    den = nx * dy - ny * dx
                    if abs(den) < 1e-12:
                        continue
                    t = ((ax - p[0]) * dy - (ay - p[1]) * dx) / den       # along the square line from p
                    u = ((ax - p[0]) * ny - (ay - p[1]) * nx) / den       # along the segment
                    if 0.0 <= u <= 1.0 and abs(t) <= reach:
                        found.append((t, (p[0] + nx * t, p[1] + ny * t)))
        found.sort()
        out: List[Point] = []
        last = -math.inf
        for t, q in found:
            if t - last > SAME_LINE:
                out.append(q)
                last = t
        return out

    def _piece(self, k: int, s0: float, s1: float) -> List[Point]:
        """The points of edge k from distance s0 along it to s1 (either way)."""
        pts, run = self.edges[k], self.runs[k]
        lo, hi = min(s0, s1), max(s0, s1)
        i, j = bisect.bisect_right(run, lo), bisect.bisect_left(run, hi)
        out = [self._at(k, lo)] + pts[i:j] + [self._at(k, hi)]
        return out if s0 <= s1 else out[::-1]

    def around(self, k: int, s: float, each_way: float) -> List[Point]:
        """Edge k from `each_way` before distance s along it to `each_way` after (no further than its ends)."""
        return self._piece(k, max(0.0, s - each_way), min(self.runs[k][-1], s + each_way))

    def _at(self, k: int, s: float) -> Point:
        pts, run = self.edges[k], self.runs[k]
        i = min(max(bisect.bisect_right(run, s) - 1, 0), len(pts) - 2)
        seg = run[i + 1] - run[i]
        t = 0.0 if seg == 0 else (s - run[i]) / seg
        (ax, ay), (bx, by) = pts[i], pts[i + 1]
        return ax + (bx - ax) * t, ay + (by - ay) * t

    # ------------------------------------------------------------------------------------------------ the way
    def way(self, p: Point, q: Point, reach: float = REACH, exact: bool = False) -> Optional[List[Point]]:
        """The run along the lines from p to q (starting at p and ending at q), or None when either is not near a
        line, no run joins them, or the shortest is a long way round (DETOUR). Each place is on every line beside
        it (nearby): one search runs from all of p's to all of q's, led by the straight distance still to go (A*),
        so it looks along the way, not all round. With `exact`, p and q are each on the one line they are on (a
        train's own track), not on every line beside them."""
        spread = SAME_LINE if exact else 3.0
        starts, goals = self.nearby(p, reach, spread), self.nearby(q, reach, spread)
        if not starts or not goals:
            return None
        most = math.dist(p, q) * DETOUR + SLACK
        best_cost, best_path = math.inf, None
        for a in starts:                             # on the same line: straight along it
            for b in goals:
                if a[0] == b[0]:
                    cost = abs(a[1] - b[1]) + a[3] + b[3]
                    if cost < best_cost and cost <= most:
                        best_cost, best_path = cost, self._piece(a[0], a[1], b[1])
        dist: Dict[int, float] = {}
        origin: Dict[int, Tuple[int, float]] = {}    # a node reached first from a start: (its edge, distance along)
        for k, s_, _pt, d in starts:
            for node, c in ((self.ends[k][0], s_ + d), (self.ends[k][1], self.runs[k][-1] - s_ + d)):
                if c < dist.get(node, math.inf):
                    dist[node], origin[node] = c, (k, s_)
        goal: Dict[int, List[Tuple[float, int, float]]] = {}       # node -> (cost on to q, edge, distance along)
        for k, s_, _pt, d in goals:
            goal.setdefault(self.ends[k][0], []).append((s_ + d, k, s_))
            goal.setdefault(self.ends[k][1], []).append((self.runs[k][-1] - s_ + d, k, s_))
        targets = [g[2] for g in goals]

        def ahead(node: int) -> float:
            x, y = self.nodes[node]
            return min(math.hypot(x - tx, y - ty) for tx, ty in targets)
        prev: Dict[int, Tuple[int, int]] = {}
        heap = [(c + ahead(n), c, n) for n, c in dist.items()]
        heapq.heapify(heap)
        while heap:
            f, c, u = heapq.heappop(heap)
            if c > dist.get(u, math.inf):
                continue
            if f >= best_cost or f > most:
                break
            for extra, kb, sb in goal.get(u, ()):
                if c + extra < best_cost:
                    best_cost, best_path = c + extra, self._join(u, prev, origin, kb, sb)
            for k, v, length_ in self.adj.get(u, ()):
                nc = c + length_
                if nc < dist.get(v, math.inf):
                    dist[v], prev[v] = nc, (u, k)
                    heapq.heappush(heap, (nc + ahead(v), nc, v))
        if best_path is None or best_cost > most:
            return None
        return tidy([p] + best_path + [q])

    def _join(self, last: int, prev: Dict[int, Tuple[int, int]], origin: Dict[int, Tuple[int, float]], kb: int,
              sb: float) -> List[Point]:
        """The points from where the search started (on a line beside p), through the junctions to `last`, then
        along edge kb to q's place on it."""
        steps: List[Tuple[int, int]] = []            # (edge, the node it was entered from), last first
        node = last
        while node in prev:
            frm, k = prev[node]
            steps.append((k, frm))
            node = frm
        ka, sa = origin[node]                        # node: an end of the start's edge
        out = self._piece(ka, sa, 0.0 if node == self.ends[ka][0] else self.runs[ka][-1])
        for k, frm in reversed(steps):
            out += self.edges[k][1:] if self.ends[k][0] == frm else self.edges[k][::-1][1:]
        out += self._piece(kb, 0.0 if last == self.ends[kb][0] else self.runs[kb][-1], sb)
        return out


def tidy(pts: Sequence[Point]) -> List[Point]:
    """The points without repeats."""
    out: List[Point] = []
    for p in pts:
        if not out or math.dist(out[-1], p) > 1e-6:
            out.append(p)
    return out


def length(pts: Sequence[Point]) -> float:
    """How long a run of points is."""
    return sum(math.dist(p, q) for p, q in zip(pts, pts[1:]))


def seg_dist(p: Point, a: Point, b: Point) -> float:
    """How far the point p is from the segment a to b."""
    dx, dy = b[0] - a[0], b[1] - a[1]
    d2 = dx * dx + dy * dy
    t = 0.0 if d2 == 0 else max(0.0, min(1.0, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / d2))
    return math.hypot(p[0] - a[0] - t * dx, p[1] - a[1] - t * dy)


def along(pts: Sequence[Point], frac: float) -> Point:
    """The point a fraction of the way along a run of points."""
    total = length(pts)
    if total == 0:
        return pts[0]
    want, gone = total * min(max(frac, 0.0), 1.0), 0.0
    for p, q in zip(pts, pts[1:]):
        d = math.dist(p, q)
        if gone + d >= want and d > 0:
            t = (want - gone) / d
            return p[0] + (q[0] - p[0]) * t, p[1] + (q[1] - p[1]) * t
        gone += d
    return pts[-1]
