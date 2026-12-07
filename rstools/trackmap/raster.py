"""The track map's page tracks as the window draws them: which tracks are drawn (signal heads and other small
symbols left out, platforms first), each line's width at a zoom, and a dashed track's dashes along its bends. The
window draws them on the GPU (tpt_qt/trackmap/scene.py). No window code here."""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import List, Sequence, Tuple

Point = Tuple[float, float]

SYMBOL = 10.0                       # a track shorter than this both ways (in page points) is a symbol: not drawn
PLATFORM_EDGE = "#C9A3C6"


@dataclass(frozen=True)
class Stroke:
    kind: str                       # running, siding, points or platform (pdfmap.Track.kind)
    pts: Tuple[Point, ...]
    box: Tuple[float, float, float, float]
    dashed: bool = False            # drawn dashed in the book (pdfmap.Track.dashed)


def strokes(tracks: Sequence) -> List[Stroke]:
    """The page's tracks worth drawing (pdfmap.Track: kind, pts): signal heads and other small symbols left out,
    platforms first so the lines are drawn over their edges."""
    out = []
    for tr in tracks:
        if len(tr.pts) < 2:
            continue
        xs, ys = [p[0] for p in tr.pts], [p[1] for p in tr.pts]
        box = (min(xs), min(ys), max(xs), max(ys))
        if tr.kind != "platform" and max(box[2] - box[0], box[3] - box[1]) < SYMBOL:
            continue
        out.append(Stroke(tr.kind, tuple((float(x), float(y)) for x, y in tr.pts), box,
                          bool(getattr(tr, "dashed", False))))
    out.sort(key=lambda s: s.kind != "platform")
    return out


def line_width(kind: str, k: float) -> float:
    """A line's width in screen pixels at `k` pixels a page point: a little bolder as the map is zoomed in."""
    if kind == "platform":
        return 1.0
    base = 2.0 if kind == "running" else 1.5
    return max(base, min(base * 2, base * k / 2))


DASH = (7, 4)                       # a dashed track's dashes and gaps, in screen pixels (for a line 2 pixels wide)


def dashes(pts: Sequence[Point], on: float, off: float) -> List[List[Point]]:
    """A line as its dashes: `on` long with `off` between, along its bends."""
    out: List[List[Point]] = []
    cur: List[Point] = []
    left, drawing = on, True
    for a, b in zip(pts, pts[1:]):
        seg = math.dist(a, b)
        pos = 0.0
        while seg - pos > 1e-9:
            step = min(left, seg - pos)
            u0, u1 = pos / seg, (pos + step) / seg
            p = (a[0] + (b[0] - a[0]) * u0, a[1] + (b[1] - a[1]) * u0)
            q = (a[0] + (b[0] - a[0]) * u1, a[1] + (b[1] - a[1]) * u1)
            if drawing:
                if not cur:
                    cur.append(p)
                cur.append(q)
            pos += step
            left -= step
            if left <= 1e-9:
                if drawing and len(cur) >= 2:
                    out.append(cur)
                cur, drawing = [], not drawing
                left = on if drawing else off
    if drawing and len(cur) >= 2:
        out.append(cur)
    return out

