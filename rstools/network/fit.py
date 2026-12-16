"""Overlays laid on the shipped tracks: a stretch of TPS track (rstools.network.tps), placed on the map only roughly
(by its ELR mileage, every 250 m or so), drawn along the shipped track it is on (rstools.network.tracks), so line
speeds, gradients and how lines are signalled follow the tracks drawn, through curves and junctions, not straight
across them. Each point of a stretch is put on the shipped track TPS has it on (how far across the railway), and
the stretch is drawn along that track from point to point. All in network units, on a paths.Railway."""
from __future__ import annotations

import heapq
import math
from typing import Any, Dict, List, NamedTuple, Optional, Sequence, Tuple

from rstools.network.paths import length, tidy

Point = Tuple[float, float]
Spot = Tuple[int, float]            # a place on the railway: (edge, distance along it)
Seg = Tuple[int, float, float, float, float, float, float, float]   # a piece of an edge filed: (edge, start x and
#                                     y, its x and y lengths, its length squared and length, distance along its edge)

CELL = 1.0                           # network units (100 m): the squares the tracks are filed in to put points on them
REACH = 0.4                         # a point this far (40 m) from every track is not put on one (TPS's points are
#                                     on their tracks once matched: refit)
ON = 0.02                           # a point this near (2 m) a track is on it: that track first
PARALLEL = 0.7                      # a track crossing a stretch's way at more than about 45 degrees is not its
SAME = 0.015                        # tracks nearer than this (1.5 m) across are one (where two meet)
APART = 0.2                         # tracks further apart than this (20 m) across are not of one railway
LONGER, SLACK = 1.3, 0.3            # a run along the tracks longer than the stretch's by this (and 30 m) is not its
JOIN_SLACK = 0.8                    # ... or than a short stretch's by 80 m, its ends being found only roughly
SHORTER = 1.6                       # ... nor one shorter than the stretch's divided by this (less 30 m)
KEEP_WITHIN = 0.015                 # network units (1.5 m): an overlay is kept this near its track (fewer points)
DEAD_END = 1.5                      # network units (150 m): a stretch reaching this far past its track's end stops
WALK_BRANCHES = 12                  # most ways looked along from a point to a stretch's end


class Tracks:
    """The shipped tracks (a paths.Railway) filed in small squares, to put points on them quickly."""

    def __init__(self, rail) -> None:
        self.rail = rail
        self.grid: Dict[Tuple[int, int], List[Seg]] = {}
        for k, pts in enumerate(rail.edges):
            run = rail.runs[k]
            for s in range(len(pts) - 1):
                (ax, ay), (bx, by) = pts[s], pts[s + 1]
                dx, dy = bx - ax, by - ay
                d2 = dx * dx + dy * dy
                if d2 == 0:
                    continue
                seg = (k, ax, ay, dx, dy, d2, math.sqrt(d2), run[s])
                for cx in range(int(min(ax, bx) // CELL), int(max(ax, bx) // CELL) + 1):
                    for cy in range(int(min(ay, by) // CELL), int(max(ay, by) // CELL) + 1):
                        self.grid.setdefault((cx, cy), []).append(seg)

    # -------------------------------------------------------------------------------------------- a point on a track
    def put(self, p: Point, go: Point, frac: float, of: int, reach: float = REACH) -> List[Spot]:
        """Where a point of a stretch may go: on the track `frac` of the way across the railway nearest p (0 the far
        left, looking the way `go`) first, then the railway's other tracks from the nearest to that one (the map may
        have more or fewer tracks than TPS), the railway being the tracks beside one another, each within APART of
        the next, that holds the track nearest p. [] when no track running the way `go` is within reach."""
        g = math.hypot(go[0], go[1])
        if g == 0:
            return []
        gx, gy = go[0] / g, go[1] / g
        nx, ny = -gy, gx                                   # square to the way, to its right (y down)
        px, py = p
        best: Dict[int, Tuple[float, float, float]] = {}   # edge -> (distance from p, across, distance along)
        for cx in range(int((px - reach) // CELL), int((px + reach) // CELL) + 1):
            for cy in range(int((py - reach) // CELL), int((py + reach) // CELL) + 1):
                for k, ax, ay, dx, dy, d2, root, start in self.grid.get((cx, cy), ()):
                    if abs(dx * gx + dy * gy) < PARALLEL * root:
                        continue                           # (across the way: not this stretch's track)
                    t = ((px - ax) * dx + (py - ay) * dy) / d2
                    t = 0.0 if t < 0.0 else 1.0 if t > 1.0 else t
                    qx, qy = ax + dx * t, ay + dy * t
                    d = math.hypot(px - qx, py - qy)
                    if d <= reach and (k not in best or d < best[k][0]):
                        best[k] = (d, (qx - px) * nx + (qy - py) * ny, start + root * t)
        if not best:
            return []
        found = sorted(best.items(), key=lambda kv: kv[1][1])
        lines: List[List[Tuple[int, float, float, float]]] = []   # tracks across: [(edge, along, across, from p)]
        for k, (d, a, s) in found:
            if lines and a - lines[-1][0][2] <= SAME:
                lines[-1].append((k, s, a, d))
            else:
                lines.append([(k, s, a, d)])
        mine = min(range(len(lines)), key=lambda i: min(c[3] for c in lines[i]))
        lo = hi = mine
        while lo > 0 and lines[lo][0][2] - lines[lo - 1][0][2] <= APART:
            lo -= 1
        while hi + 1 < len(lines) and lines[hi + 1][0][2] - lines[hi][0][2] <= APART:
            hi += 1
        side = lines[lo:hi + 1]
        want = frac * (len(side) - 1) if of > 1 else mine - lo
        if min(c[3] for c in lines[mine]) <= ON:
            want = mine - lo                               # (on a track already: that one)
        order = sorted(range(len(side)), key=lambda i: (abs(i - want), i))
        out: List[Spot] = []
        for i in order:
            k, s, _a, _d = min(side[i], key=lambda c: c[3])
            out.append((k, s))
        return out

    def point(self, spot: Spot) -> Point:
        return self.rail._at(spot[0], spot[1])

    # -------------------------------------------------------------------------------------- the run between two
    def run(self, a: Spot, b: Spot, most: float) -> Optional[List[Point]]:
        """The shortest run along the tracks from a to b, None when it is longer than `most`."""
        rail = self.rail
        ka, sa = a
        kb, sb = b
        best: Optional[List[Point]] = None
        best_cost = math.inf
        if ka == kb and abs(sa - sb) <= most:
            best_cost, best = abs(sa - sb), rail._piece(ka, sa, sb)
        dist: Dict[int, float] = {}
        origin: Dict[int, Spot] = {}
        for node, c in ((rail.ends[ka][0], sa), (rail.ends[ka][1], rail.runs[ka][-1] - sa)):
            if c < dist.get(node, math.inf):
                dist[node], origin[node] = c, a
        goal = {rail.ends[kb][0]: sb, rail.ends[kb][1]: rail.runs[kb][-1] - sb}
        if rail.ends[kb][0] == rail.ends[kb][1]:
            goal = {rail.ends[kb][0]: min(sb, rail.runs[kb][-1] - sb)}
        prev: Dict[int, Tuple[int, int]] = {}
        heap = [(c, n) for n, c in dist.items()]
        heapq.heapify(heap)
        while heap:
            c, u = heapq.heappop(heap)
            if c > dist.get(u, math.inf):
                continue
            if c >= best_cost or c > most:
                break
            if u in goal and c + goal[u] < best_cost and c + goal[u] <= most:
                best_cost, best = c + goal[u], rail._join(u, prev, origin, kb, sb)
            for k, v, edge_len in rail.adj.get(u, ()):
                nc = c + edge_len
                if nc < dist.get(v, math.inf):
                    dist[v], prev[v] = nc, (u, k)
                    heapq.heappush(heap, (nc, v))
        return best

    # ---------------------------------------------------------------------------------- on to a stretch's end
    def walk(self, start: Spot, away: Point, far: float, aim: Point) -> Optional[Tuple[Spot, List[Point]]]:
        """From `start` along the tracks for `far` the way `away` (a vector), through points taking the way whose
        end is nearest `aim`: (where it ends, the run there). None when the track ends first."""
        rail = self.rail
        k, s = start
        hx, hy = rail.heading(k, s)
        forward = hx * away[0] + hy * away[1] >= 0
        ends: List[Tuple[float, Spot, List[Point]]] = []
        todo: List[Tuple[int, float, bool, float, List[Point]]] = [(k, s, forward, far, [])]
        looked = 0
        while todo and looked < WALK_BRANCHES:
            k, s, fwd, left, done = todo.pop()
            looked += 1
            room = rail.runs[k][-1] - s if fwd else s
            if room >= left:
                to = s + left if fwd else s - left
                pts = done + rail._piece(k, s, to)
                ends.append((math.dist(rail._at(k, to), aim), (k, to), pts))
                continue
            pts = done + rail._piece(k, s, rail.runs[k][-1] if fwd else 0.0)
            node = rail.ends[k][1] if fwd else rail.ends[k][0]
            ax, ay = rail.heading(k, rail.runs[k][-1] if fwd else 0.0)
            if not fwd:
                ax, ay = -ax, -ay
            if len(rail.adj.get(node, ())) == 1 and left - room <= DEAD_END:   # (the track ends a little short)
                end = rail.runs[k][-1] if fwd else 0.0
                ends.append((math.dist(rail._at(k, end), aim), (k, end), pts))
            for k2, _other, _length in rail.adj.get(node, ()):
                if k2 == k:
                    continue
                f2 = rail.ends[k2][0] == node
                bx, by = rail.heading(k2, 0.0 if f2 else rail.runs[k2][-1])
                if not f2:
                    bx, by = -bx, -by
                if ax * bx + ay * by < PARALLEL:
                    continue                               # (a sharp turn: no train's way)
                todo.append((k2, 0.0 if f2 else rail.runs[k2][-1], f2, left - room, pts))
        if not ends:
            return None
        _d, spot, pts = min(ends, key=lambda e: e[0])
        return spot, tidy(pts)


CROSSOVER = 0.6                     # a crossover's ends are no further apart than this (60 m) ...
CROSSING = 0.85                     # ... and it runs within about 30 degrees of the tracks it joins


def crossover(tracks: Tracks, ca: Sequence[Spot], cb: Sequence[Spot], want: float) -> Optional[Tuple[Point, Point]]:
    """A short stretch from one track to another the shipped tracks have no way between (they leave crossovers
    out): the nearest of its ends' places, when near enough and joined at a crossover's shallow angle; else None."""
    best: Optional[Tuple[float, Point, Point]] = None
    for a in ca:
        for b in cb:
            p, q = tracks.point(a), tracks.point(b)
            d = math.dist(p, q)
            if not 0 < d <= min(CROSSOVER, want * LONGER + SLACK) or (best is not None and d >= best[0]):
                continue
            hx, hy = tracks.rail.heading(*a)
            if abs((q[0] - p[0]) * hx + (q[1] - p[1]) * hy) < CROSSING * d:
                continue
            best = (d, p, q)
    return (best[1], best[2]) if best is not None else None


def fits(length: float, metres: float, unit: float) -> bool:
    """Whether a run along the tracks of `length` (network units) is a stretch's run of `metres`."""
    want = metres / unit
    return want / SHORTER - SLACK <= length <= want * LONGER + SLACK


def cut(pts: Sequence[Point], s: float, t: float, bounds: Sequence[float]
        ) -> List[Tuple[Point, Point, float]]:
    """A run of points (from s to t metres along a stretch) as straight pieces, each cut where the stretch's edges
    meet (`bounds`, metres along it) so each piece has one edge's figures: [(from, to, metres along its middle)]."""
    total = length(pts)
    out: List[Tuple[Point, Point, float]] = []
    if total <= 0 or t <= s:
        return out
    scale = (t - s) / total
    inner = [b for b in bounds if s < b < t]
    gone = 0.0
    for p, q in zip(pts, pts[1:]):
        d = math.dist(p, q)
        if d <= 0:
            continue
        m0, m1 = s + gone * scale, s + (gone + d) * scale
        a, start = p, m0
        for b in [b for b in inner if m0 < b < m1]:
            f = (b - m0) / (m1 - m0)
            c = (p[0] + (q[0] - p[0]) * f, p[1] + (q[1] - p[1]) * f)
            out.append((a, c, (start + b) / 2))
            a, start = c, b
        out.append((a, q, (start + m1) / 2))
        gone += d
    return out


# ------------------------------------------------------------------------------- TPS's points matched to the tracks
MATCH_REACH = 2.0                   # network units (200 m): the tracks a TPS point may be on (its mileage is rough)
MATCH_MOST = 12                     # ... the nearest this many of them looked at
SPREAD = 0.4                        # network units (40 m): how far off its track a point placed by mileage often is
MISMATCH = 0.25                     # network units (25 m): a run along the tracks this much longer or shorter than
#                                     TPS's between two points counts as much as a point SPREAD off its track
ORDER = 0.5                         # what each track across from the one TPS has a point on counts
MATCH_ROOM, MATCH_SLACK = 1.5, 0.5  # a run longer than this times TPS's (plus 50 m) is not looked for


class Option(NamedTuple):
    """A place on the tracks a TPS point may be: where, what it costs (how far off, and across from TPS's track)."""
    spot: Spot
    point: Point
    cost: float


def options(tracks: Tracks, p: Point, go: Point, frac: float, of: int,
            reach: float = MATCH_REACH) -> List[Option]:
    """The places on the tracks near p (each track's nearest point) running the way `go`, with their costs."""
    g = math.hypot(go[0], go[1])
    free = g == 0                                   # (a stretch with one point: which way it runs is not known)
    gx, gy = (go[0] / g, go[1] / g) if g else (1.0, 0.0)
    nx, ny = -gy, gx
    best: Dict[int, Tuple[float, float, float, Point]] = {}
    for cx in range(int((p[0] - reach) // CELL), int((p[0] + reach) // CELL) + 1):
        for cy in range(int((p[1] - reach) // CELL), int((p[1] + reach) // CELL) + 1):
            for k, ax, ay, dx, dy, d2, root, start in tracks.grid.get((cx, cy), ()):
                if not free and abs(dx * gx + dy * gy) < PARALLEL * root:
                    continue
                t = max(0.0, min(1.0, ((p[0] - ax) * dx + (p[1] - ay) * dy) / d2))
                q = (ax + dx * t, ay + dy * t)
                d = math.hypot(p[0] - q[0], p[1] - q[1])
                if d <= reach and (k not in best or d < best[k][0]):
                    best[k] = (d, (q[0] - p[0]) * nx + (q[1] - p[1]) * ny, start + root * t, q)
    near = sorted(best.items(), key=lambda kv: kv[1][0])[:MATCH_MOST]
    across = sorted(near, key=lambda kv: kv[1][1])
    out: List[Option] = []
    i = 0
    while i < len(across):                          # (each railway: tracks within APART of the next)
        j = i
        while j + 1 < len(across) and across[j + 1][1][1] - across[j][1][1] <= APART:
            j += 1
        group = across[i:j + 1]
        want = frac * (len(group) - 1) if of > 1 and not free else None
        for n, (k, (d, _a, s, q)) in enumerate(group):
            order = abs(n - want) * ORDER if want is not None else 0.0
            out.append(Option((k, s), q, 0.5 * (d / SPREAD) ** 2 + order))
        i = j + 1
    return out


def distances(tracks: Tracks, a: Spot, to: Sequence[Spot], most: float) -> List[float]:
    """How far along the tracks from a to each of `to` (math.inf beyond `most`)."""
    rail = tracks.rail
    ka, sa = a
    dist: Dict[int, float] = {}
    for node, c in ((rail.ends[ka][0], sa), (rail.ends[ka][1], rail.runs[ka][-1] - sa)):
        if c <= most and c < dist.get(node, math.inf):
            dist[node] = c
    heap = [(c, n) for n, c in dist.items()]
    heapq.heapify(heap)
    while heap:
        c, u = heapq.heappop(heap)
        if c > dist.get(u, math.inf):
            continue
        for _k, v, length_ in rail.adj.get(u, ()):
            nc = c + length_
            if nc <= most and nc < dist.get(v, math.inf):
                dist[v] = nc
                heapq.heappush(heap, (nc, v))
    out: List[float] = []
    for kb, sb in to:
        best = abs(sa - sb) if kb == ka else math.inf
        e0, e1 = rail.ends[kb]
        best = min(best, dist.get(e0, math.inf) + sb, dist.get(e1, math.inf) + rail.runs[kb][-1] - sb)
        out.append(best if best <= most else math.inf)
    return out


def match(tracks: Tracks, pts: Sequence[Point], ats: Sequence[float], fracs: Sequence[float],
          ofs: Sequence[int], unit: float) -> List[Optional[Option]]:
    """Where on the tracks each of a stretch's points is (None where not found): the run of places, one per point,
    best for how near each is to where TPS's mileage puts it and how well the runs along the tracks between them
    agree with TPS's distances (a hidden Markov model, solved by Viterbi). Where no run joins two points the
    stretch is matched in parts."""
    n = len(pts)
    opts: List[List[Option]] = []
    for i in range(n):
        a, b = pts[max(i - 1, 0)], pts[min(i + 1, n - 1)]
        opts.append(options(tracks, pts[i], (b[0] - a[0], b[1] - a[1]), fracs[i], ofs[i]))
    out: List[Optional[Option]] = [None] * n
    cost: List[float] = []
    back: List[List[int]] = []
    order: List[int] = []                           # the points of the part being matched

    def finish() -> None:
        if not order:
            return
        j = min(range(len(cost)), key=lambda x: cost[x])
        for k in range(len(order) - 1, -1, -1):
            out[order[k]] = opts[order[k]][j]
            j = back[k][j] if k else j

    for i in range(n):
        here = opts[i]
        if not here:
            continue
        if not order:
            order, cost, back = [i], [o.cost for o in here], [[-1] * len(here)]
            continue
        last = order[-1]
        want = (ats[i] - ats[last]) / unit
        most = want * MATCH_ROOM + MATCH_SLACK
        new = [math.inf] * len(here)
        came = [-1] * len(here)
        spots = [o.spot for o in here]
        for j, o in enumerate(opts[last]):
            if cost[j] == math.inf:
                continue
            for m, d in enumerate(distances(tracks, o.spot, spots, most)):
                if d == math.inf:
                    continue
                c = cost[j] + abs(d - want) / MISMATCH + here[m].cost
                if c < new[m]:
                    new[m], came[m] = c, j
        if min(new) == math.inf:                   # (no run joins them: match what came before on its own)
            finish()
            order, cost, back = [i], [o.cost for o in here], [[-1] * len(here)]
            continue
        order.append(i)
        cost = new
        back.append(came)
    finish()
    return out


def refit(model, rail, north: float, unit: float):
    """TPS's model (rstools.network.tps.Model) with each stretch's points moved onto the shipped tracks (`rail`, a
    paths.Railway made for the grid origin `north`) where match() finds them, each with how far across the railway
    its track is among the shipped tracks there (so it is picked again when trains are put on it), and the points
    it does not find left out: a point by mileage alone may be 100 m or more off its track, on another railway."""
    tracks = Tracks(rail)
    chains = []
    found: List[List[Tuple[Any, Option]]] = []      # each stretch's points matched, with their places
    for c in model.chains:
        if not c.marks:
            chains.append(c)
            found.append([])
            continue
        pts = [(m.east / unit, (north - m.north) / unit) for m in c.marks]
        got = match(tracks, pts, [m.at for m in c.marks], [m.frac for m in c.marks], [m.of for m in c.marks], unit)
        placed = [(m, o) for m, o in zip(c.marks, got) if o is not None]
        marks = []
        for i, (m, o) in enumerate(placed):
            a = placed[max(i - 1, 0)][1].point
            b = placed[min(i + 1, len(placed) - 1)][1].point
            go = (b[0] - a[0], b[1] - a[1])
            if go == (0.0, 0.0):
                go = rail.heading(*o.spot)
            q = o.point
            hx, hy = rail.heading(*o.spot)
            if hx * go[0] + hy * go[1] < 0:
                hx, hy = -hx, -hy
            frac, of = _across_of(rail, q, (hx, hy), m.frac, m.of)
            marks.append(m._replace(east=round(q[0] * unit), north=round(north - q[1] * unit), frac=frac, of=of))
        chains.append(c._replace(marks=tuple(marks)))
        found.append(placed)
    edges: Dict[Tuple[int, int], Tuple[int, int]] = {}
    for n, c in enumerate(model.chains):
        for i, (x, y) in enumerate(zip(c.nodes, c.nodes[1:])):
            edges[(x, y)] = edges[(y, x)] = (n, i)
    signals = []
    for sg in model.signals:
        hit = edges.get((sg.a, sg.b))
        at = _on_chain(tracks, model.chains[hit[0]], found[hit[0]], hit[1],
                       (sg.east / unit, (north - sg.north) / unit), unit) if hit is not None else None
        if at is None:
            signals.append(sg)
            continue
        way = (math.cos(math.radians(sg.heading)), -math.sin(math.radians(sg.heading)))
        frac, of = _across_of(rail, at, way, sg.frac, sg.of)
        signals.append(sg._replace(east=round(at[0] * unit), north=round(north - at[1] * unit), frac=frac, of=of))
    return _own_direction(model._replace(chains=chains), signals, rail, north, unit)


OWN_TRACK_REACH = 0.15              # network units (15 m): how far across a signal is moved to a track of its way


def _own_direction(model, signals, rail, north: float, unit: float):
    """Each line's Up learned from the signals (rstools.network.updown), and each signal on a track of the
    other direction moved to the nearest one of its own (stage 7 of the plan to 5.0)."""
    from rstools.network import updown

    def where(sg) -> Tuple[Point, Point]:
        return ((sg.east / unit, (north - sg.north) / unit),
                (math.cos(math.radians(sg.heading)), -math.sin(math.radians(sg.heading))))
    up = updown.learn(rail, [where(sg) for sg in signals]) if getattr(rail, "info", None) else {}
    moved = []
    for sg in signals:
        p, way = where(sg)
        q = updown.on_own_track(rail, up, p, way, OWN_TRACK_REACH) if up else p
        if q != p:
            frac, of = _across_of(rail, q, way, sg.frac, sg.of)
            sg = sg._replace(east=round(q[0] * unit), north=round(north - q[1] * unit), frac=frac, of=of)
        moved.append(sg)
    return model._replace(signals=sorted(set(moved)), up=up)


SIGNAL_SAMPLES = 8                  # places along its edge a signal is looked for at (the nearest its place by mileage)


def _on_chain(tracks: Tracks, c, placed, i: int, p: Point, unit: float) -> Optional[Point]:
    """Where a signal on edge i of stretch c is on the tracks: on the stretch's run along them between its matched
    points (`placed`), at the place along its edge nearest p (where its mileage puts it). None when its edge is not
    between two matched points the tracks join."""
    lo, hi = c.run[i], c.run[i + 1]
    best: Optional[Tuple[float, Point]] = None
    runs: Dict[int, Optional[List[Point]]] = {}
    for k in range(SIGNAL_SAMPLES + 1):
        x = lo + (hi - lo) * k / SIGNAL_SAMPLES
        j = next((j for j in range(len(placed) - 1) if placed[j][0].at <= x <= placed[j + 1][0].at), None)
        if j is None:
            continue
        (ma, oa), (mb, ob) = placed[j], placed[j + 1]
        if j not in runs:
            want = (mb.at - ma.at) / unit
            way = tracks.run(oa.spot, ob.spot, want * LONGER + SLACK)
            runs[j] = way if way is not None and fits(length(way), mb.at - ma.at, unit) else None
        way = runs[j]
        if way is None:
            continue
        q = _point_along(way, (x - ma.at) / ((mb.at - ma.at) or 1.0))
        if best is None or math.dist(q, p) < best[0]:
            best = (math.dist(q, p), q)
    return best[1] if best is not None else None


def _point_along(pts: Sequence[Point], frac: float) -> Point:
    want, gone = length(pts) * min(max(frac, 0.0), 1.0), 0.0
    for a, b in zip(pts, pts[1:]):
        d = math.dist(a, b)
        if d > 0 and gone + d >= want:
            t = (want - gone) / d
            return a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t
        gone += d
    return pts[-1]


def _across_of(rail, q: Point, way: Point, frac: float, of: int) -> Tuple[float, int]:
    """How far across the railway the track at q is among the shipped tracks there, looking the way `way` (so
    livefeed.position.across_tracks picks it again), as (frac, of); the given ones when it cannot be told."""
    from rstools.livefeed.position import ACROSS_EACH, ACROSS_EDGE, MID_REACH, across_tracks, _railway_at
    for count in (of, 1, 2, 4, 8):
        lines = _railway_at(rail.across(q, way, ACROSS_EDGE + ACROSS_EACH * count), q)
        if not lines:
            continue
        mine = min(range(len(lines)), key=lambda j: math.dist(lines[j], q))
        f = round(mine / (len(lines) - 1), 3) if len(lines) > 1 else 0.5
        pick = across_tracks(rail, q, way, f, count, MID_REACH)
        if pick and math.dist(pick[0], q) <= SAME:
            return f, count
    return frac, of
