"""A made-up busy map page for measuring the drawing and for tests: tracks, names and moving trains, the same for
the same seed. No real track book or timetable is used."""
from __future__ import annotations

import math
import random
from typing import Dict, List, Tuple

from tpt_qt.trackmap.scene import Label, Line, Marker

WIDTH, HEIGHT = 4000.0, 2500.0
KINDS = [((40, 40, 40), 2.0), ((90, 90, 90), 1.0), ((200, 170, 0), 2.5), ((0, 110, 200), 1.5),
         ((160, 0, 0), 1.5), ((0, 140, 60), 2.0), ((120, 60, 160), 1.0), ((230, 120, 0), 3.0)]


def page(seed: int = 7, tracks: int = 600, segments: Tuple[int, int] = (10, 40), labels: int = 600):
    """(lines, labels, routes): strokes, names, and each track's points (for trains to run along)."""
    rnd = random.Random(seed)
    lines: List[Line] = []
    routes: List[List[Tuple[float, float]]] = []
    for _ in range(tracks):
        colour, width = KINDS[rnd.randrange(len(KINDS))]
        x, y = rnd.uniform(0, WIDTH), rnd.uniform(0, HEIGHT)
        heading = rnd.uniform(0, 2 * math.pi)
        pts = [(x, y)]
        for _s in range(rnd.randint(*segments)):
            heading += rnd.uniform(-0.3, 0.3)
            step = rnd.uniform(10, 40)
            nx = min(max(x + math.cos(heading) * step, 0.0), WIDTH)
            ny = min(max(y + math.sin(heading) * step, 0.0), HEIGHT)
            lines.append((x, y, nx, ny, width, colour))
            x, y = nx, ny
            pts.append((x, y))
        routes.append(pts)
    names: List[Label] = [(rnd.uniform(0, WIDTH), rnd.uniform(0, HEIGHT),
                           f"{rnd.choice('ABCDEFGH')}{rnd.randint(1, 999)}", rnd.choice((6.0, 8.0, 10.0)),
                           (20, 20, 20)) for _ in range(labels)]
    return lines, names, routes


def trains(routes: List[List[Tuple[float, float]]], count: int = 200, seed: int = 11) -> Dict[str, Marker]:
    rnd = random.Random(seed)
    return {f"T{i}": (14.0, 8.0, (rnd.randint(0, 200), rnd.randint(0, 200), rnd.randint(0, 200)))
            for i in range(min(count, len(routes)))}


def places(routes: List[List[Tuple[float, float]]], keys: List[str], t: float) -> Dict[str, Tuple[float, float]]:
    """Where each train is at time t (seconds): running up and down its track at a steady pace."""
    out = {}
    for i, key in enumerate(keys):
        pts = routes[i]
        span = len(pts) - 1
        if span < 1:
            continue
        pos = (t * 0.5 + i * 0.37) % (2 * span)
        pos = 2 * span - pos if pos > span else pos
        j = min(int(pos), span - 1)
        f = pos - j
        (x1, y1), (x2, y2) = pts[j], pts[j + 1]
        out[key] = (x1 + (x2 - x1) * f, y1 + (y2 - y1) * f)
    return out
