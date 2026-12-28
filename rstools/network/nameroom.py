"""Room for a name on the network map (5.0.79): how much of the railway's drawn lines runs through a box, so a
station's or a town's name is written where no line strikes through it (tpt_qt/trackmap/network.py places them).

The lines are filed once in a grid of square cells; a box then looks only at the lines in the cells it covers."""
from __future__ import annotations

import math
from typing import Dict, List, Optional, Sequence, Tuple

Segment = Tuple[float, float, float, float]
Box = Tuple[float, float, float, float]


class Sorted:
    """Every line drawn, sorted once into large squares (`cell` units across, by its middle), so the lines round a
    view are found without looking at the whole railway's (5.0.81: filing all of Great Britain's for one view of
    London took 160 ms at each zoom). A line longer than a square is kept apart and always given."""

    def __init__(self, lines: Sequence[Sequence[float]], cell: float):
        self.cell = cell = max(cell, 1e-9)
        self.cells: Dict[Tuple[int, int], List[Segment]] = {}
        self.long: List[Segment] = []
        cells = self.cells
        for line in lines:
            ax, ay, bx, by = line[0], line[1], line[2], line[3]
            if abs(bx - ax) > cell or abs(by - ay) > cell:
                self.long.append((ax, ay, bx, by))
            else:
                cells.setdefault((int((ax + bx) / 2 // cell), int((ay + by) / 2 // cell)), []).append((ax, ay, bx, by))

    def near(self, box: Box) -> List[Segment]:
        """The lines that may pass through the box: those of its squares and the ones round them."""
        cell, cells = self.cell, self.cells
        out = list(self.long)
        for i in range(int(box[0] // cell) - 1, int(box[2] // cell) + 2):
            for j in range(int(box[1] // cell) - 1, int(box[3] // cell) + 2):
                out.extend(cells.get((i, j), ()))
        return out


class Ink:
    """The lines drawn (each (ax, ay, bx, by, ...) in the map's own units), filed in cells `cell` units across;
    with `box`, only the part of each inside it (a long straight zoomed in ran far past the view)."""

    def __init__(self, lines: Sequence[Sequence[float]], cell: float, box: Optional[Box] = None):
        self.cell = cell = max(cell, 1e-9)
        self.cells: Dict[Tuple[int, int], List[Segment]] = {}
        cells = self.cells
        for line in lines:
            ax, ay, bx, by = line[0], line[1], line[2], line[3]
            seg = (ax, ay, bx, by)
            t0, t1 = 0.0, 1.0
            if box is not None:
                part = _part(seg, box[0], box[1], box[2], box[3])
                if part is None:
                    continue
                t0, t1 = part
            steps = int(max(abs(bx - ax), abs(by - ay)) * (t1 - t0) / cell) + 1     # (a point in each cell it
            last = None                                                               # passes, or near)
            for n in range(steps + 1):
                t = t0 + (t1 - t0) * n / steps
                key = (int((ax + (bx - ax) * t) // cell), int((ay + (by - ay) * t) // cell))
                if key != last:
                    cells.setdefault(key, []).append(seg)
                    last = key

    def through(self, box: Box) -> float:
        """The length of line inside the box (x0, y0, x1, y1), in the map's units. A line passing a cell's corner
        without a filed point there can be missed by up to a cell's width: a name's room is no exact matter."""
        x0, y0, x1, y1 = box
        cell, cells = self.cell, self.cells
        seen: set = set()
        total = 0.0
        for i in range(int(x0 // cell), int(x1 // cell) + 1):
            for j in range(int(y0 // cell), int(y1 // cell) + 1):
                for seg in cells.get((i, j), ()):
                    if seg in seen:
                        continue
                    seen.add(seg)
                    total += _inside(seg, x0, y0, x1, y1)
        return total


def _part(seg: Segment, x0: float, y0: float, x1: float, y1: float) -> Optional[Tuple[float, float]]:
    """The part of a segment inside a box, as the shares of the way along it where it comes in and goes out
    (Liang and Barsky's clipping); None where none of it is."""
    ax, ay, bx, by = seg
    dx, dy = bx - ax, by - ay
    t0, t1 = 0.0, 1.0
    for p, q in ((-dx, ax - x0), (dx, x1 - ax), (-dy, ay - y0), (dy, y1 - ay)):
        if p == 0:
            if q < 0:
                return None
        else:
            t = q / p
            if p < 0:
                if t > t1:
                    return None
                t0 = max(t0, t)
            else:
                if t < t0:
                    return None
                t1 = min(t1, t)
    return (t0, t1) if t1 >= t0 else None


def _inside(seg: Segment, x0: float, y0: float, x1: float, y1: float) -> float:
    """The length of a segment inside a box."""
    part = _part(seg, x0, y0, x1, y1)
    return math.hypot(seg[2] - seg[0], seg[3] - seg[1]) * (part[1] - part[0]) if part is not None else 0.0
