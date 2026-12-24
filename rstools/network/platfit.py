"""Platforms fitted to the shipped tracks. OpenStreetMap draws each platform against its own tracks, which can lie a
few metres from Network Rail's (and at a slightly different angle), so drawn as they are, Network Rail's tracks run
through the platforms. Each platform is redrawn along the track it sits by (`fit`): looked at across the railway every
STEP metres, it is moved sideways (one move for the whole platform, the least that clears the tracks) and its edges
are then put EDGE metres from the track beside them, so it follows that track's curve. A platform no track runs
beside (a concourse mapped as one, or a line Network Rail's model does not have) is left as it is."""
from __future__ import annotations

import math
from collections import defaultdict
from typing import Dict, List, Optional, Sequence, Tuple

from rstools.network.paths import seg_dist

Point = Tuple[float, float]

STEP = 4.0              # metres between the places along a platform where it is fitted
EDGE = 1.6              # metres from a track's centre line to the platform edge beside it
REACH = 25.0            # metres either side of the platform's track looked at for the tracks beside it
SHIFT_MOST = 10.0       # metres: the most a platform is moved sideways as a whole
SHIFT_STEP = 0.25
SNAP = 6.0              # metres: an edge this close to a track (after the move) is put EDGE from it
MOVE_MOST = 12.0        # metres: a fit that moves any point further than this is not used
PARALLEL = math.cos(math.radians(30.0))     # tracks at more than this angle to the platform are not beside it
NARROWEST = 1.0         # metres: an island narrower than this between its tracks keeps its own width instead
GAIN_LEAST = 2.0        # a fit is used only when it scores at least this much better than the platform as it was,
GAIN_PER_METRE = 0.25   # and this much for each metre round it (so lining up a platform again changes nothing)
# Platforms OpenStreetMap has beside the wrong track, moved first and then lined up as the rest: (number, a point on it
# as OpenStreetMap has it, the move, all in metres). Moorgate's 9 and 10 are the two edges of the platform between the
# Northern City line's tracks, about 11 m east of Network Rail's: each alone looked right beside the other's track.
MISPLACED = (("9", (532779.0, 181763.0), (-8.7, 2.4)), ("10", (532790.0, 181760.0), (-10.6, 3.0)))
AS_MAPPED = 3.0         # metres: a platform further than this from its point has been moved already, here or there
MISS = 2.0              # metres: an edge further than this from EDGE beside a track is scored as this far
SCORE_STEP = 2.0        # metres between the places on a platform's edges where its fit is scored
_CELL = 50.0


class Tracks:
    """The shipped tracks' segments, found by place, and the tracks meeting at each point."""

    def __init__(self, graph) -> None:
        nodes = graph.get("nodes", [])
        self.lines: List[List[Point]] = []
        self.ends: List[Tuple[int, int]] = []
        self.at: Dict[int, List[int]] = defaultdict(list)
        self.cells: Dict[Tuple[int, int], List[Tuple[int, int]]] = defaultdict(list)
        for k, (a, b, mid) in enumerate(graph.get("edges", [])):
            pts = [(float(nodes[a][0]), float(nodes[a][1]))]
            pts += [(float(mid[i]), float(mid[i + 1])) for i in range(0, len(mid) - 1, 2)]
            pts.append((float(nodes[b][0]), float(nodes[b][1])))
            self.lines.append(pts)
            self.ends.append((a, b))
            self.at[a].append(k)
            self.at[b].append(k)
            for j, (p, q) in enumerate(zip(pts, pts[1:])):
                for cell in _cells_of(p, q):
                    self.cells[cell].append((k, j))

    def near(self, p: Point, reach: float) -> List[Tuple[int, int]]:
        """The (track, segment) pairs in the cells within `reach` of p."""
        r = int(reach // _CELL) + 1
        ci, cj = int(p[0] // _CELL), int(p[1] // _CELL)
        seen: set = set()
        out = []
        for i in range(ci - r, ci + r + 1):
            for j in range(cj - r, cj + r + 1):
                for kj in self.cells.get((i, j), ()):
                    if kj not in seen:
                        seen.add(kj)
                        out.append(kj)
        return out

    def segment(self, kj: Tuple[int, int]) -> Tuple[Point, Point]:
        k, j = kj
        return self.lines[k][j], self.lines[k][j + 1]


def _cells_of(p: Point, q: Point) -> List[Tuple[int, int]]:
    n = max(1, int(math.dist(p, q) // (_CELL / 2)))
    return list({(int((p[0] + (q[0] - p[0]) * t / n) // _CELL), int((p[1] + (q[1] - p[1]) * t / n) // _CELL))
                 for t in range(n + 1)})


def _axis(pts: Sequence[Point]) -> Optional[Point]:
    """The platform's long direction (a unit vector), from the spread of its points."""
    n = len(pts)
    cx, cy = sum(p[0] for p in pts) / n, sum(p[1] for p in pts) / n
    sxx = sum((p[0] - cx) ** 2 for p in pts)
    syy = sum((p[1] - cy) ** 2 for p in pts)
    sxy = sum((p[0] - cx) * (p[1] - cy) for p in pts)
    if sxx + syy <= 0:
        return None
    angle = 0.5 * math.atan2(2 * sxy, sxx - syy)
    return math.cos(angle), math.sin(angle)


def _unit(a: Point, b: Point) -> Optional[Point]:
    d = math.dist(a, b)
    return ((b[0] - a[0]) / d, (b[1] - a[1]) / d) if d > 0 else None


def _chain(tracks: Tracks, first: int, u: Point, reach: float) -> List[Point]:
    """The track `first`, facing along u, carried on through the points at each end by the track that turns least,
    until it reaches `reach` metres past each end or there is none: the line the platform is measured along."""
    line = list(tracks.lines[first])
    a, b = tracks.ends[first]
    d = _unit(line[0], line[-1])
    if d and d[0] * u[0] + d[1] * u[1] < 0:
        line.reverse()
        a, b = b, a
    used = {first}
    for forward in (True, False):
        node, total = (b, 0.0) if forward else (a, 0.0)
        while total < reach:
            end = line[-1] if forward else line[0]
            prev = line[-2] if forward else line[1]
            heading = _unit(prev, end)
            best, best_cos, best_pts, best_far = None, PARALLEL, None, None
            for k in tracks.at.get(node, ()):
                if k in used:
                    continue
                pts = tracks.lines[k]
                ka, kb = tracks.ends[k]
                pts, far = (pts, kb) if ka == node else (pts[::-1], ka)
                step = _unit(pts[0], pts[1])
                if heading is None or step is None:
                    continue
                c = heading[0] * step[0] + heading[1] * step[1]     # (both facing out from the end)
                if c > best_cos:
                    best, best_cos, best_pts, best_far = k, c, pts, far
            if best is None or best_pts is None or best_far is None:
                break
            used.add(best)
            if forward:
                line += best_pts[1:]
            else:
                line = best_pts[::-1][:-1] + line
            total += sum(math.dist(p, q) for p, q in zip(best_pts, best_pts[1:]))
            node = best_far
    return line


class _Frame:
    """Places along a line (metres from its first point) and across it (metres, left positive)."""

    def __init__(self, line: Sequence[Point]) -> None:
        self.pts = [p for i, p in enumerate(line) if i == 0 or p != line[i - 1]]
        self.run = [0.0]
        for p, q in zip(self.pts, self.pts[1:]):
            self.run.append(self.run[-1] + math.dist(p, q))

    def project(self, p: Point) -> Tuple[float, float]:
        best = (math.inf, 0.0, 0.0)
        for i, (a, b) in enumerate(zip(self.pts, self.pts[1:])):
            dx, dy = b[0] - a[0], b[1] - a[1]
            d2 = dx * dx + dy * dy
            t = ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / d2
            lowest = -math.inf if i == 0 else 0.0                  # (carried straight on past either end)
            highest = math.inf if i == len(self.pts) - 2 else 1.0
            t = max(lowest, min(highest, t))
            ex, ey = a[0] + t * dx, a[1] + t * dy
            dist = math.hypot(p[0] - ex, p[1] - ey)
            if dist < best[0]:
                seg = math.sqrt(d2)
                across = (dx * (p[1] - a[1]) - dy * (p[0] - a[0])) / seg
                best = (dist, self.run[i] + t * seg, across)
        return best[1], best[2]

    def at(self, s: float) -> Tuple[Point, Point]:
        """The point s metres along (carried straight on past either end) and the way the line runs there."""
        i = 0
        while i < len(self.run) - 2 and self.run[i + 1] < s:
            i += 1
        a, b = self.pts[i], self.pts[i + 1]
        seg = self.run[i + 1] - self.run[i]
        t = (s - self.run[i]) / seg
        u = ((b[0] - a[0]) / seg, (b[1] - a[1]) / seg)
        return (a[0] + t * (b[0] - a[0]), a[1] + t * (b[1] - a[1])), u


def _crossings(p: Point, n: Point, reach: float, segments) -> List[float]:
    """Where the line through p along n (from -reach to reach) crosses the segments: metres along n."""
    out = []
    for a, b in segments:
        ex, ey = b[0] - a[0], b[1] - a[1]
        den = n[0] * ey - n[1] * ex
        if abs(den) < 1e-9:
            continue
        wx, wy = a[0] - p[0], a[1] - p[1]
        k = (wx * ey - wy * ex) / den
        t = (wx * n[1] - wy * n[0]) / den
        if -reach <= k <= reach and -1e-9 <= t <= 1 + 1e-9:
            out.append(k)
    return out


def fit(flat: Sequence[float], tracks: Tracks) -> Optional[List[float]]:
    """A platform ([e, n, ...], closed when an area) along the shipped tracks, as a new [e, n, ...] in whole metres,
    or None to keep it as it is."""
    pts = [(float(flat[i]), float(flat[i + 1])) for i in range(0, len(flat) - 1, 2)]
    closed = len(pts) > 3 and pts[0] == pts[-1]
    if len(pts) < 2:
        return None
    u = _axis(pts)
    if u is None:
        return None
    cx, cy = sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts)
    best, best_d = None, REACH
    for kj in tracks.near((cx, cy), REACH):
        a, b = tracks.segment(kj)
        d = _unit(a, b)
        if d is None or abs(d[0] * u[0] + d[1] * u[1]) < PARALLEL:
            continue
        dist = min(seg_dist(p, a, b) for p in pts + [(cx, cy)])
        if dist < best_d:
            best, best_d = kj[0], dist
    if best is None:
        return None
    long = max(math.dist(p, q) for p in pts for q in pts) if len(pts) < 60 else 400.0
    frame = _Frame(_chain(tracks, best, u, long + 40.0))
    if len(frame.pts) < 2:
        return None
    places = [frame.project(p) for p in pts]
    s0, s1 = min(s for s, _ in places), max(s for s, _ in places)
    if s1 - s0 < STEP:
        return None
    edges = [(pts[i], pts[i + 1]) for i in range(len(pts) - 1)]
    rows = []                                   # (s, its point, across unit, platform lo, hi, track crossings)
    n_steps = max(1, int(math.ceil((s1 - s0) / STEP)))
    for i in range(n_steps + 1):
        s = s0 + (s1 - s0) * i / n_steps
        base, t = frame.at(s)
        n = (-t[1], t[0])
        mine = _crossings(base, n, REACH * 2, edges)
        if not mine:
            continue
        near = []
        for kj in tracks.near(base, REACH):
            a, b = tracks.segment(kj)
            d = _unit(a, b)
            if d is not None and abs(d[0] * t[0] + d[1] * t[1]) >= PARALLEL:
                near.append((a, b))
        rows.append((s, base, n, min(mine), max(mine), sorted(_crossings(base, n, REACH, near))))
    if not rows:
        return None

    def cost(shift: float) -> float:
        total = 0.0
        for _s, _b, _n, lo, hi, ks in rows:
            lo2, hi2 = lo + shift - EDGE * 0.75, hi + shift + EDGE * 0.75
            for k in ks:
                if lo2 < k < hi2:
                    total += min(k - lo2, hi2 - k)
        return total + 0.05 * abs(shift) * len(rows)
    count = int(SHIFT_MOST / SHIFT_STEP)
    shift = min((i * SHIFT_STEP for i in range(-count, count + 1)), key=lambda d: (cost(d), abs(d)))
    perimeter = sum(math.dist(p, q) for p, q in zip(pts, pts[1:]))
    best_line, best_score = None, _score(pts, closed, tracks) - max(GAIN_LEAST, GAIN_PER_METRE * perimeter)
    tries = [[(b, n, lo + shift, hi + shift) for _s, b, n, lo, hi, _k in rows]]     # (the move alone)
    for move in sorted({shift, 0.0}):           # (and the edges put by the tracks, after the move or with none:
        for whole in (False, True):             # an island drawn wider than the room between its tracks)
            tries.append(_snapped(rows, move, closed, whole))
    for fitted in tries:
        line = _outline(fitted, closed)
        widest = max(hi - lo for _b, _n, lo, hi in fitted)
        if _apart(pts, line) > MOVE_MOST + widest or _apart(line, pts) > MOVE_MOST + widest:
            continue                            # (moved too far to be the same platform)
        got = _score(line, closed, tracks)
        if got < best_score:
            best_line, best_score = line, got
    if best_line is None:
        return None
    out: List[float] = []
    for p in best_line:
        e, nn = int(round(p[0])), int(round(p[1]))
        if not out or (out[-2], out[-1]) != (e, nn):
            out += [e, nn]
    return out if len(out) >= 4 else None


def _apart(line: Sequence[Point], other: Sequence[Point]) -> float:
    """The furthest any point of `line` is from `other` (metres)."""
    if len(other) < 2:
        return math.inf
    return max(min(seg_dist(q, a, b) for a, b in zip(other, other[1:])) for q in line)


def _outline(fitted: List[Tuple[Point, Point, float, float]], closed: bool) -> List[Point]:
    side_a = [(b[0] + n[0] * lo, b[1] + n[1] * lo) for b, n, lo, _hi in fitted]
    if not closed:
        return _simplify(side_a, 0.4)
    side_b = [(b[0] + n[0] * hi, b[1] + n[1] * hi) for b, n, _lo, hi in fitted]
    return _simplify(side_a + side_b[::-1] + [side_a[0]], 0.4)


def _score(line: Sequence[Point], closed: bool, tracks: Tracks) -> float:
    """How badly a platform sits by the tracks, the less the better: the metres of track inside it (ten each),
    and how far each of its edges, looked at every SCORE_STEP metres, is from EDGE beside the nearest track running
    the same way (squared, at most MISS squared: a platform's back edge, or one by a wall, counts the same wherever
    it is)."""
    x0, x1 = min(p[0] for p in line) - REACH, max(p[0] for p in line) + REACH
    y0, y1 = min(p[1] for p in line) - REACH, max(p[1] for p in line) + REACH
    segs = []
    seen: set = set()
    for p in list(line[::max(1, len(line) // 12)]) + [line[-1]]:
        for kj in tracks.near(p, REACH):
            if kj in seen:
                continue
            seen.add(kj)
            a, b = tracks.segment(kj)
            if max(a[0], b[0]) >= x0 and min(a[0], b[0]) <= x1 and max(a[1], b[1]) >= y0 and min(a[1], b[1]) <= y1:
                segs.append((a, b, _unit(a, b)))
    total = 0.0
    for p, q in zip(line, line[1:]):
        u = _unit(p, q)
        if u is None:
            continue
        steps = max(1, int(math.dist(p, q) // SCORE_STEP))
        for i in range(steps):
            m = (p[0] + (q[0] - p[0]) * (i + 0.5) / steps, p[1] + (q[1] - p[1]) * (i + 0.5) / steps)
            d = min((seg_dist(m, a, b) for a, b, v in segs if v and abs(v[0] * u[0] + v[1] * u[1]) >= PARALLEL),
                    default=SNAP + EDGE)
            total += min((d - EDGE) ** 2, MISS * MISS) * math.dist(p, q) / steps / SCORE_STEP
    if closed:
        xs0, xs1 = min(p[0] for p in line), max(p[0] for p in line)
        ys0, ys1 = min(p[1] for p in line), max(p[1] for p in line)
        for a, b, _v in segs:
            steps = max(1, int(math.dist(a, b) // 2.0))
            for i in range(steps):
                m = (a[0] + (b[0] - a[0]) * (i + 0.5) / steps, a[1] + (b[1] - a[1]) * (i + 0.5) / steps)
                if xs0 <= m[0] <= xs1 and ys0 <= m[1] <= ys1 and _inside(m, line):
                    total += 10.0 * math.dist(a, b) / steps
    return total


def _inside(p: Point, poly: Sequence[Point]) -> bool:
    x, y = p
    inside = False
    for (x1, y1), (x2, y2) in zip(poly, poly[1:]):
        if (y1 > y) != (y2 > y) and x < x1 + (y - y1) * (x2 - x1) / (y2 - y1):
            inside = not inside
    return inside


def _snapped(rows, shift: float, closed: bool, whole: bool) -> List[Tuple[Point, Point, float, float]]:
    """Each place's edges after the move, put EDGE from the tracks beside them. The platform first settles which
    side's track it sits by (or both, an island) from all its places, so it never changes partway; where that track
    is not found, the correction is carried across from the places either side, and the corrections are smoothed
    along the platform (a points' diverging track beside one place makes no kink). `whole`: the tracks beside are
    those either side of the platform's middle as a whole, else of each place's own middle."""
    plain = []                                  # (base, n, lo, hi after the move, lo's and hi's correction or None)
    lefts = rights = islands = 0
    mids = sorted((lo + hi) / 2 for _s, _b, _n, lo, hi, _k in rows)
    middle = mids[len(mids) // 2] + shift
    for _s, base, n, lo, hi, ks in rows:
        lo2, hi2 = lo + shift, hi + shift
        mid = middle if whole else (lo2 + hi2) / 2
        left = max((k for k in ks if k <= mid), default=None)
        right = min((k for k in ks if k > mid), default=None)
        fix_lo = left + EDGE - lo2 if left is not None and lo2 - left < SNAP else None
        fix_hi = right - EDGE - hi2 if right is not None and right - hi2 < SNAP else None
        lefts += fix_lo is not None
        rights += fix_hi is not None
        if fix_lo is not None and fix_hi is not None and (hi2 + fix_hi) - (lo2 + fix_lo) >= NARROWEST:
            islands += 1
        plain.append((base, n, lo2, hi2, fix_lo, fix_hi))
    count = len(plain)
    if closed and islands >= count / 2:
        side = "both"
    elif lefts >= rights and lefts >= count * 0.3:
        side = "lo"
    elif rights >= count * 0.3:
        side = "hi"
    else:
        return [(b, n, lo, hi) for b, n, lo, hi, _a, _c in plain]
    fix_lo = _filled([r[4] for r in plain]) if side in ("lo", "both") else None
    fix_hi = _filled([r[5] for r in plain]) if side in ("hi", "both") else None
    if fix_lo is None and fix_hi is not None:
        fix_lo = fix_hi
    if fix_hi is None and fix_lo is not None:
        fix_hi = fix_lo
    if fix_lo is None or fix_hi is None:
        return [(b, n, lo, hi) for b, n, lo, hi, _a, _c in plain]
    out = []
    for (b, n, lo, hi, _a, _c), a, c in zip(plain, fix_lo, fix_hi):
        new_lo, new_hi = lo + a, hi + c
        if not closed:
            new_lo = new_hi = lo + (a if side != "hi" else c)
        elif new_hi - new_lo < NARROWEST:
            new_hi = new_lo + max(NARROWEST, hi - lo)
        out.append((b, n, new_lo, new_hi))
    return out


def _filled(values: List[Optional[float]]) -> Optional[List[float]]:
    """The corrections with the gaps filled from the places either side (straight between, level past the ends),
    then smoothed: the middle of each five, then the mean of each three."""
    known = [(i, v) for i, v in enumerate(values) if v is not None]
    if not known:
        return None
    out: List[float] = []
    k = 0
    for i in range(len(values)):
        while k < len(known) - 1 and known[k + 1][0] <= i:
            k += 1
        i0, v0 = known[k]
        if i <= i0 or k == len(known) - 1:
            out.append(v0)
        else:
            i1, v1 = known[k + 1]
            out.append(v0 + (v1 - v0) * (i - i0) / (i1 - i0))
    mids = [sorted(out[max(0, i - 2):i + 3])[len(out[max(0, i - 2):i + 3]) // 2] for i in range(len(out))]
    return [sum(mids[max(0, i - 1):i + 2]) / len(mids[max(0, i - 1):i + 2]) for i in range(len(mids))]


def _simplify(pts: List[Point], tol: float) -> List[Point]:
    if len(pts) < 3:
        return pts
    keep = [False] * len(pts)
    keep[0] = keep[-1] = True
    stack = [(0, len(pts) - 1)]
    while stack:
        a, b = stack.pop()
        far, at = 0.0, -1
        for i in range(a + 1, b):
            d = seg_dist(pts[i], pts[a], pts[b])
            if d > far:
                far, at = d, i
        if at >= 0 and far > tol:
            keep[at] = True
            stack += [(a, at), (at, b)]
    return [p for p, k in zip(pts, keep) if k]


def put_right(row: Sequence) -> list:
    """A platform row ([[e, n, ...], ref]) moved to its own track when it is one of MISPLACED, else as it is."""
    flat, ref = row[0], row[1] if len(row) > 1 else ""
    pts = [(float(flat[i]), float(flat[i + 1])) for i in range(0, len(flat) - 1, 2)]
    for number, at, (de, dn) in MISPLACED:
        if ref == number and any(seg_dist(at, a, b) <= AS_MAPPED for a, b in zip(pts, pts[1:])):
            return [[v for e, n in pts for v in (int(round(e + de)), int(round(n + dn)))]] + list(row[1:])
    return list(row)


def fit_all(platforms: Sequence[list], graph) -> Tuple[List[list], int]:
    """The platforms ([[e, n, ...], ref], ...) fitted to the graph's tracks, and how many were moved."""
    tracks = Tracks(graph)
    out, moved = [], 0
    for given in platforms:
        row = put_right(given)
        new = fit(row[0], tracks)
        got = row if new is None else [new] + row[1:]
        if list(got[0]) == list(given[0]):
            out.append(given)
        else:
            out.append(got)
            moved += 1
    return out, moved
