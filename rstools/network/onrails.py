"""Tunnels and bridges put on the shipped tracks. OpenStreetMap draws each one along its own tracks, which can lie
some metres from Network Rail's (10 to 30 m in places, such as the Northern City Line's tunnels to Moorgate), so
drawn as they are, each looks like another track beside the real one. Each is redrawn as the stretches of the tracks
it runs along (`along`): every STEP metres of each track near it, the track is in it when it runs the same way and
lies within the reach of that tunnel or bridge (its own distance from the tracks, so one mapped 20 m off still finds
its tracks, while one mapped on them never takes in the track beside it). One that runs along no track is left
out: it would be drawn with no track under it."""
from __future__ import annotations

import math
from collections import defaultdict
from typing import Dict, List, Optional, Sequence, Tuple

from rstools.network import platfit

Point = Tuple[float, float]

STEP = 2.0              # metres between the places along a track looked at
LOOK = 2.0              # metres between the places along a tunnel or bridge where its distance from the tracks is found
REACH_LEAST = 2.5       # metres: a track this near one mapped on the tracks is in it (the next track is 3.4 m away)
FARTHER = 0.9           # ... else from the distance from the tracks this share of the line is within
REACH_TIMES = 1.25      # (this many times it,
REACH_MORE = 2.0        # plus this many metres,
REACH_MOST = 30.0       # at most this many)
ON = 0.8                # metres: a line all this near the tracks is on them already, and is kept as it is (the
#                         layer keeps whole metres, so one put on them is up to 0.71 m off once stored)
PARALLEL = math.cos(math.radians(30.0))     # a track at more than this angle to it only crosses it
SHORTEST = 1.0          # metres: a stretch of track shorter than this is not drawn
END = 0.5               # metres: a track's place this far past either end of the line is still in it


def _points(flat: Sequence[float]) -> List[Point]:
    return [(float(flat[i]), float(flat[i + 1])) for i in range(0, len(flat) - 1, 2)]


def _dense(pts: Sequence[Point], step: float) -> List[Point]:
    out = [pts[0]] if pts else []
    for p, q in zip(pts, pts[1:]):
        n = max(1, int(math.dist(p, q) // step))
        out += [(p[0] + (q[0] - p[0]) * i / n, p[1] + (q[1] - p[1]) * i / n) for i in range(1, n + 1)]
    return out


def _nearest_track(p: Point, tracks: platfit.Tracks) -> float:
    best = math.inf
    for kj in tracks.near(p, 0.0):
        a, b = tracks.segment(kj)
        best = min(best, platfit._seg_dist(p, a, b))
    return best


def reach(pts: Sequence[Point], tracks: platfit.Tracks) -> Optional[float]:
    """How far from the line a track can be and still be in it: from how far the line is from the tracks along
    most of it (FARTHER), so a part mapped further off than the rest still finds its track (0.0: the line is on the
    tracks already; None: no track within REACH_MOST of most of it)."""
    found = sorted(_nearest_track(p, tracks) for p in _dense(pts, LOOK))
    if not found or found[len(found) // 2] > REACH_MOST:
        return None
    if found[-1] <= ON:
        return 0.0
    far = found[min(len(found) - 1, int(len(found) * FARTHER))]
    return min(REACH_MOST, max(REACH_LEAST, REACH_TIMES * far + REACH_MORE))


def _beside(p: Point, u: Point, line: Sequence[Point], cum: Sequence[float], most: float) -> bool:
    """Whether p is within `most` of the line, across it (its place along the line inside the line's length) and
    running its way (u, either way along it)."""
    for i, (a, b) in enumerate(zip(line, line[1:])):
        dx, dy = b[0] - a[0], b[1] - a[1]
        length = math.hypot(dx, dy)
        if length == 0:
            continue
        t = ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / length
        first, last = i == 0, i == len(line) - 2
        if (t < 0 and not first) or (t > length and not last) or t < -END or t > length + END:
            continue
        if abs(((p[0] - a[0]) * dy - (p[1] - a[1]) * dx) / length) > most:
            continue
        if abs(u[0] * dx + u[1] * dy) / length >= PARALLEL:
            return True
    return False


def along(items: Sequence[list], graph) -> List[list]:
    """Each tunnel or bridge ([[e, n, ...], name]) as the stretches of the tracks it runs along, each [[e, n, ...],
    name], in the order of the tracks, after those on the tracks already (kept as they are, so a second run changes
    nothing); one that runs along no track is left out."""
    tracks = platfit.Tracks(graph)
    kept: List[list] = []
    marked: Dict[int, Dict[int, str]] = defaultdict(dict)     # track -> its place's number (every STEP m) -> name
    for flat, name in items:
        line = _points(flat)
        if len(line) < 2:
            continue
        most = reach(line, tracks)
        if most is None:
            continue
        if most == 0.0:
            kept.append([list(flat), name])
            continue
        cum = [0.0]
        for a, b in zip(line, line[1:]):
            cum.append(cum[-1] + math.dist(a, b))
        segments = set()
        for p in _dense(line, LOOK):
            segments.update(tracks.near(p, most))
        for k, j in sorted(segments):
            pts = tracks.lines[k]
            start = sum(math.dist(x, y) for x, y in zip(pts[:j], pts[1:j + 1]))
            a, b = pts[j], pts[j + 1]
            length = math.dist(a, b)
            if length == 0:
                continue
            u = ((b[0] - a[0]) / length, (b[1] - a[1]) / length)
            first = math.ceil(start / STEP)
            for n in range(first, int((start + length) // STEP) + 1):
                s = n * STEP - start
                p = (a[0] + u[0] * s, a[1] + u[1] * s)
                if n not in marked[k] and _beside(p, u, line, cum, most):
                    marked[k][n] = name
    out: List[list] = kept
    for k in sorted(marked):
        if marked[k]:
            out += _runs(tracks.lines[k], marked[k])
    return out


def _runs(pts: Sequence[Point], marks: Dict[int, str]) -> List[list]:
    """The stretches of a track whose places (numbers every STEP metres) are marked, each [[e, n, ...], name]: a
    stretch is the marked places in a row of one name, from half a step before the first to half after the last."""
    cum = [0.0]
    for a, b in zip(pts, pts[1:]):
        cum.append(cum[-1] + math.dist(a, b))
    total = cum[-1]
    out: List[list] = []
    numbers = sorted(marks)
    run = [numbers[0]] if numbers else []
    for n in numbers[1:] + [None]:
        if n is not None and n == run[-1] + 1 and marks[n] == marks[run[0]]:
            run.append(n)
            continue
        lo = max(0.0, run[0] * STEP - STEP / 2)
        hi = min(total, run[-1] * STEP + STEP / 2)
        if hi - lo >= SHORTEST:
            flat: List[float] = []
            for e, nn in _cut(pts, cum, lo, hi):
                flat += [round(e), round(nn)]          # (whole metres, as the layer stores them)
            out.append([flat, marks[run[0]]])
        if n is not None:
            run = [n]
    return out


def _cut(pts: Sequence[Point], cum: Sequence[float], lo: float, hi: float) -> List[Point]:
    """The part of a line from `lo` to `hi` metres along it."""
    def at(s: float) -> Point:
        for i in range(len(pts) - 1):
            if cum[i + 1] >= s:
                d = cum[i + 1] - cum[i]
                t = 0.0 if d == 0 else (s - cum[i]) / d
                return (pts[i][0] + (pts[i + 1][0] - pts[i][0]) * t, pts[i][1] + (pts[i + 1][1] - pts[i][1]) * t)
        return pts[-1]
    return [at(lo)] + [p for p, c in zip(pts, cum) if lo < c < hi] + [at(hi)]


def onto(rows: Sequence[list], graph, reach: float) -> List[list]:
    """Signals or level crossings ([e, n, ...]) each moved onto the nearest track within `reach` metres (OpenStreetMap
    puts a signal beside its own track, which can lie metres from Network Rail's, so it was drawn off the line); one
    already within ON of a track, or with none in reach, is kept as it is."""
    tracks = platfit.Tracks(graph)
    out: List[list] = []
    for row in rows:
        p = (float(row[0]), float(row[1]))
        best: Optional[Tuple[float, Point]] = None
        for kj in tracks.near(p, reach):
            a, b = tracks.segment(kj)
            dx, dy = b[0] - a[0], b[1] - a[1]
            d2 = dx * dx + dy * dy
            t = 0.0 if d2 == 0 else max(0.0, min(1.0, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / d2))
            q = (a[0] + dx * t, a[1] + dy * t)
            d = math.dist(p, q)
            if d <= reach and (best is None or d < best[0]):
                best = (d, q)
        if best is None or best[0] <= ON:
            out.append(list(row))
        else:
            out.append([round(best[1][0]), round(best[1][1])] + list(row[2:]))
    return out
