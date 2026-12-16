"""Which way is Up on each line, and which of the tracks side by side a train or a signal going one way belongs on
(stage 7 of the plan to 5.0).

The track model gives every track its direction (tracks.py: the track ID's first digit, 1 Up, 2 Down, 3 both ways)
and its mileage, but not which way along the mileage Up is: on most lines Up runs to falling mileage, on some the
other way. TPS's numbered signals say which way they face along their ELR's mileage, so each line's Up is learned
from the signals placed on it (`learn`: a clear majority, LEARN_SHARE of at least LEARN_FROM signals). A train or a
signal going one way is then put on a track of its own direction, or one run both ways (`order`), where the line's
Up is known; elsewhere the tracks are taken as they come."""
from __future__ import annotations

import math
from collections import Counter
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

Point = Tuple[float, float]

ON = 0.008                     # network units (0.8 m): a point this near a track is on it
LEARN_FROM = 10                # signals on a line before its Up is taken from them ...
LEARN_SHARE = 0.8              # ... and the share that must agree


def _tag(rail, k: int):
    info = getattr(rail, "info", None)
    return info[k] if info is not None and k < len(info) else None


def falling(rail, k: int, s: float, go: Point) -> Optional[bool]:
    """Whether going `go` at distance s along edge k runs to falling mileage (None: not known there)."""
    tag = _tag(rail, k)
    if tag is None or tag[3] == tag[4]:
        return None
    hx, hy = rail.heading(k, s)
    along = hx * go[0] + hy * go[1] > 0               # (going the way the edge runs, first point to last)
    return (tag[4] < tag[3]) == along


def learn(rail, signals: Iterable[Tuple[Point, Point]]) -> Dict[str, bool]:
    """Each line's Up, from signals (where it is, the way trains pass it): {ELR: True where Up is falling
    mileage, False where rising}, for lines whose signals on Up or Down tracks agree clearly."""
    agree: Dict[str, Counter] = {}
    for p, go in signals:
        near = rail.locate(p, ON)
        if near is None:
            continue
        k, s, _q, _d = near
        tag = _tag(rail, k)
        down = falling(rail, k, s, go)
        if tag is None or down is None or tag[1][:1] not in ("1", "2"):
            continue
        agree.setdefault(tag[0], Counter())[(tag[1][0] == "1") == down] += 1
    out: Dict[str, bool] = {}
    for elr, got in agree.items():
        n = got[True] + got[False]
        if n >= LEARN_FROM and max(got[True], got[False]) >= LEARN_SHARE * n:
            out[elr] = got[True] > got[False]
    return dict(sorted(out.items()))


def way_of(rail, up: Dict[str, bool], k: int, s: float, go: Point) -> str:
    """'1' (Up) or '2' (Down): the way a train going `go` on edge k runs, where its line's Up is known ('')."""
    tag = _tag(rail, k)
    down = falling(rail, k, s, go)
    if tag is None or down is None or tag[0] not in up:
        return ""
    return "1" if down == up[tag[0]] else "2"


def fits(rail, k: int, way: str) -> bool:
    """Whether edge k may be run `way` ('1' or '2'): a track of that direction, one run both ways, or one whose
    direction is not given."""
    tag = _tag(rail, k)
    return tag is None or tag[1][:1] not in ("1", "2") or tag[1][0] == way


def order(rail, up: Dict[str, bool], points: Sequence[Point], go: Point) -> List[Point]:
    """`points` (tracks across the railway, the best first) with those a train going `go` may run on first, in
    their order: the way it runs taken from the first of them on a line whose Up is known."""
    if not up or len(points) < 2 or go == (0.0, 0.0):
        return list(points)
    spots = [rail.locate(p, ON) for p in points]
    way = next((w for w in (way_of(rail, up, sp[0], sp[1], go) for sp in spots if sp is not None) if w), "")
    if not way:
        return list(points)
    good = [p for p, sp in zip(points, spots) if sp is None or fits(rail, sp[0], way)]
    return good + [p for p in points if p not in good]


def on_own_track(rail, up: Dict[str, bool], p: Point, go: Point, reach: float) -> Point:
    """A signal at p passed going `go`, moved to the nearest track across the railway (within reach) it may be on
    when the one it is on is of the other direction; p itself otherwise."""
    near = rail.locate(p, ON)
    if near is None:
        return p
    k, s, _q, _d = near
    way = way_of(rail, up, k, s, go)
    if not way or fits(rail, k, way):
        return p
    d = math.hypot(*go)
    if d == 0:
        return p
    best: Optional[Point] = None
    for q in rail.across(p, (go[0] / d, go[1] / d), reach):
        spot = rail.locate(q, ON)
        if spot is not None and way_of(rail, up, spot[0], spot[1], go) == way and fits(rail, spot[0], way) and (
                best is None or math.dist(q, p) < math.dist(best, p)):
            best = q
    return best if best is not None else p
