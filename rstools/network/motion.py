"""How far along a leg a train has gone part way through its time: it picks up speed leaving a stop and slows
coming into one, as a train does, instead of running at one even speed from the moment it leaves until it stands
again. Used by every map (the network view's trains, Live's planned trains, the track diagrams), so a train moves
the same way on each.

The speed is a trapezium: it rises evenly for `ta` seconds, holds, then falls evenly for `tb` seconds, the area
under it being the leg's length. When the length in metres is known, ta and tb follow from the cruising speed the
time allows (ACCEL and BRAKE, m/s/s); when it is not, they are taken as a share of the time (TA_SHARE, TB_SHARE, at
most TA_MOST and TB_MOST seconds). A train passing (not stopping) at an end runs through it at speed."""
from __future__ import annotations

import math
from typing import List, Optional, Tuple

ACCEL = 0.5                         # m/s/s: an electric unit pulling away (0 to 60 mph in about a minute)
BRAKE = 0.6                         # m/s/s: a normal brake application into a station
TA_SHARE, TA_MOST = 0.35, 60.0      # length not known: picking up speed takes this share of the time, at most this
TB_SHARE, TB_MOST = 0.30, 50.0      # ... and slowing to a stand this share, at most this many seconds
SAMPLES = 6                         # points put in each part where the speed changes (the maps join them straight)


def phases(secs: float, from_stop: bool, to_stop: bool, metres: Optional[float] = None) -> Tuple[float, float]:
    """(ta, tb): the seconds spent picking up speed and slowing down on a leg of `secs` seconds."""
    if secs <= 0 or not (from_stop or to_stop):
        return 0.0, 0.0
    if metres is not None and metres > 0:
        c = (1 / (2 * ACCEL) if from_stop else 0.0) + (1 / (2 * BRAKE) if to_stop else 0.0)
        disc = secs * secs - 4 * c * metres
        if disc >= 0:                   # the cruising speed v: secs = metres / v + c v
            v = (secs - math.sqrt(disc)) / (2 * c)
            return (v / ACCEL if from_stop else 0.0), (v / BRAKE if to_stop else 0.0)
        # the time is too short to do it at these rates: speeding up and slowing down all the way (a triangle)
        up, down = (1 / ACCEL if from_stop else 0.0), (1 / BRAKE if to_stop else 0.0)
        share = up / (up + down)
        return secs * share if from_stop else 0.0, secs * (1 - share) if to_stop else 0.0
    ta = min(secs * TA_SHARE, TA_MOST) if from_stop else 0.0
    tb = min(secs * TB_SHARE, TB_MOST) if to_stop else 0.0
    return ta, tb


def gone(f: float, secs: float, from_stop: bool, to_stop: bool, metres: Optional[float] = None) -> float:
    """The share of the leg's length gone a share `f` (0 to 1) of the way through its time."""
    f = min(max(f, 0.0), 1.0)
    ta, tb = phases(secs, from_stop, to_stop, metres)
    if ta <= 0 and tb <= 0:
        return f
    t = f * secs
    cruise = secs - ta / 2 - tb / 2         # the distance at the cruising speed of 1, over the whole leg
    if cruise <= 0:
        return f
    if t < ta:
        d = t * t / (2 * ta)
    elif t <= secs - tb:
        d = ta / 2 + (t - ta)
    else:
        left = secs - t
        d = cruise - (left * left / (2 * tb) if tb > 0 else 0.0)
    return min(max(d / cruise, 0.0), 1.0)


def when(d: float, secs: float, from_stop: bool, to_stop: bool, metres: Optional[float] = None) -> float:
    """The share of the time when the train has gone a share `d` of the leg (gone's opposite)."""
    d = min(max(d, 0.0), 1.0)
    ta, tb = phases(secs, from_stop, to_stop, metres)
    if secs <= 0 or (ta <= 0 and tb <= 0):
        return d
    cruise = secs - ta / 2 - tb / 2
    if cruise <= 0:
        return d
    x = d * cruise
    if x < ta / 2:
        t = math.sqrt(2 * ta * x)
    elif x <= cruise - tb / 2:
        t = ta + (x - ta / 2)
    else:
        left = max(cruise - x, 0.0)
        t = secs - math.sqrt(2 * tb * left)
    return min(max(t / secs, 0.0), 1.0)


def samples(secs: float, from_stop: bool, to_stop: bool, metres: Optional[float] = None
            ) -> List[Tuple[float, float]]:
    """(time share, length share) points inside the parts where the speed changes, for maps that join points
    straight: a train drawn through them picks up speed and slows down."""
    ta, tb = phases(secs, from_stop, to_stop, metres)
    out: List[Tuple[float, float]] = []
    if secs <= 0:
        return out
    for i in range(1, SAMPLES + 1) if ta > 0 else ():
        f = ta * i / (SAMPLES + 1) / secs
        out.append((f, gone(f, secs, from_stop, to_stop, metres)))
    for i in range(1, SAMPLES + 1) if tb > 0 else ():
        f = (secs - tb + tb * i / (SAMPLES + 1)) / secs
        out.append((f, gone(f, secs, from_stop, to_stop, metres)))
    return out
