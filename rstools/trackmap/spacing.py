"""Trains on their way kept apart on a track map page. Each train is placed by its own timetable, so two that the
plan has close together (a depot's shunts all timed to one point, two trains through a junction a minute apart) can be
drawn one over the other. Before they are drawn, a train whose front would lie on another's body is held back along
its own way, behind it, as a following train would wait at the signal; the one further on (or first in the list:
the train followed) keeps its place. Only trains moving are moved; one at a stop stands where its units are."""
from __future__ import annotations

import math
from typing import List, Optional, Sequence, Tuple

Point = Tuple[float, float]
CLEAR = 2.5                         # page points: a front this near another train's body is on its track (tracks drawn
#                                     side by side are further apart than this)
STEP = 1.5                          # ... looked for this far back at a time


def _near(p: Point, body: Sequence[Point]) -> float:
    """How far p is from a train's body (a line through its points)."""
    if len(body) < 2:
        return math.dist(p, body[0]) if body else math.inf
    best = math.inf
    for a, b in zip(body, body[1:]):
        dx, dy = b[0] - a[0], b[1] - a[1]
        n = dx * dx + dy * dy
        u = 0.0 if n == 0 else max(0.0, min(1.0, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / n))
        best = min(best, math.dist(p, (a[0] + u * dx, a[1] + u * dy)))
    return best


def held_back(body: Sequence[Point], by: float) -> Optional[List[Point]]:
    """A train's body (tail first, front last) moved `by` back along itself, or None when it is not that long."""
    pts = list(body)
    left = by
    while len(pts) >= 2:
        a, b = pts[-2], pts[-1]
        seg = math.dist(a, b)
        if seg >= left:
            u = 0.0 if seg == 0 else (seg - left) / seg
            pts[-1] = (a[0] + u * (b[0] - a[0]), a[1] + u * (b[1] - a[1]))
            return pts
        left -= seg
        pts.pop()
    return None


def _behind(run, placed: Sequence[Sequence[Point]], clear: float):
    """The train held back along its own way until its front is clear of every train placed (Running.back), or
    within its own body where its way is not known; None when it cannot be."""
    from .running import Running
    by = STEP
    if getattr(run, "way", None):
        while by <= run.upto:
            moved = run.back(by)
            if moved is None:
                return None
            if all(_near(moved.front, b) >= clear for b in placed):
                return moved
            by += STEP
        return None
    most = _length(run.body) / 2              # (never more than half its length: it would look cut short)
    body: Optional[List[Point]] = list(run.body)
    while body is not None and by <= most:
        body = held_back(run.body, by)
        if body is not None and len(body) >= 2 and all(_near(body[-1], b) >= clear for b in placed):
            return Running(body[-1], body, True, run.frm, run.to)
        by += STEP
    return None


def _length(body: Sequence[Point]) -> float:
    return sum(math.dist(a, b) for a, b in zip(body, body[1:]))


def separate(runs: Sequence, clear: float = CLEAR, standing: Sequence[Sequence[Point]] = ()) -> list:
    """`runs` (running.Running, or tuples whose first item is one) with each moving train that would be drawn on
    another's body held back behind it (a new Running; the others as they were). Every train is looked at against
    every other, whichever comes first in the list (a follower listed before its leader is still held back), and
    against `standing`: the bodies of units standing on the page, which never move. The first in the list (the train
    followed) keeps its place."""
    out = list(runs)
    fixed = [list(b) for b in standing if b]

    def run_of(item):
        return item[0] if isinstance(item, tuple) else item

    def body_of(run) -> List[Point]:
        return list(run.body) if len(run.body) >= 2 else [run.front]
    bodies: List[Optional[List[Point]]] = [body_of(run_of(x)) if run_of(x) is not None else None for x in out]
    for _pass in range(3):                     # (one held back can clear the way for another: looked at again)
        changed = False
        for i, item in enumerate(out):
            run = run_of(item)
            if run is None or not run.moving or i == 0:
                continue
            others = fixed + [b for j, b in enumerate(bodies) if j != i and b is not None]
            if not any(_near(run.front, b) < clear for b in others):
                continue
            moved = _behind(run, others, clear)
            if moved is None:
                continue
            out[i] = (moved,) + tuple(item[1:]) if isinstance(item, tuple) else moved
            bodies[i] = body_of(moved)
            changed = True
        if not changed:
            break
    return out
