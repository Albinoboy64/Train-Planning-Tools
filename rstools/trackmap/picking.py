"""Clicks on the track map (no window code): the track a click picks when a platform or road is matched by hand, and
the train drawn nearest a point."""
from __future__ import annotations

import math
from typing import Optional, Sequence, Tuple

Point = Tuple[float, float]


def track_at(page, at: Point, k: float):
    """The running line or siding (at least 20 points long) nearest the page point `at`, if a click there is close
    enough to it (scene.NEAR, or 12 screen pixels at zoom k); else None."""
    from .scene import NEAR, _nearest
    tracks = [t for t in page.tracks if t.kind in ("running", "siding") and t.length >= 20]
    best = min(((_nearest(t.pts, at)[0], t) for t in tracks), key=lambda d: d[0], default=None)
    if best is None or best[0] > max(NEAR, 12 / k):
        return None
    return best[1]


def distance_to(path: Sequence[Point], at: Point) -> float:
    """The shortest distance from `at` to a polyline (screen points)."""
    best = math.inf
    pts = list(path) or [at]
    if len(pts) == 1:
        return math.hypot(at[0] - pts[0][0], at[1] - pts[0][1])
    for (x1, y1), (x2, y2) in zip(pts, pts[1:]):
        dx, dy = x2 - x1, y2 - y1
        length2 = dx * dx + dy * dy
        f = 0.0 if length2 == 0 else max(0.0, min(1.0, ((at[0] - x1) * dx + (at[1] - y1) * dy) / length2))
        best = min(best, math.hypot(at[0] - (x1 + f * dx), at[1] - (y1 + f * dy)))
    return best


def train_at(paths: Sequence[Tuple[int, Sequence[Point]]], at: Point, reach: float) -> Optional[int]:
    """The train (its index) whose drawn bar is nearest `at`, within `reach`; the last drawn wins a tie."""
    best: Optional[Tuple[float, int]] = None
    for i, path in paths:
        d = distance_to(path, at)
        if d <= reach and (best is None or d <= best[0]):
            best = (d, i)
    return best[1] if best else None
