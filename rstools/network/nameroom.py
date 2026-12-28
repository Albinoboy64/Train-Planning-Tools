"""Room for a name on the network map (5.0.79): how much of the railway's drawn lines runs through a box, so a
station's or a town's name is written where no line strikes through it (tpt_qt/trackmap/network.py places them).

The lines are filed once in a grid of square cells; a box then looks only at the lines in the cells it covers."""
from __future__ import annotations

import math
from typing import Dict, List, Sequence, Tuple

Segment = Tuple[float, float, float, float]
Box = Tuple[float, float, float, float]


class Ink:
    """The lines drawn (each (ax, ay, bx, by, ...) in the map's own units), filed in cells `cell` units across."""

    def __init__(self, lines: Sequence[Sequence[float]], cell: float):
        self.cell = cell = max(cell, 1e-9)
        self.cells: Dict[Tuple[int, int], List[Segment]] = {}
        cells = self.cells
        for line in lines:
            ax, ay, bx, by = line[0], line[1], line[2], line[3]
            seg = (ax, ay, bx, by)
            steps = int(max(abs(bx - ax), abs(by - ay)) / cell) + 1     # (a point in each cell it passes, or near)
            last = None
            for n in range(steps + 1):
                t = n / steps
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


def _inside(seg: Segment, x0: float, y0: float, x1: float, y1: float) -> float:
    """The length of a segment inside a box (Liang and Barsky's clipping)."""
    ax, ay, bx, by = seg
    dx, dy = bx - ax, by - ay
    t0, t1 = 0.0, 1.0
    for p, q in ((-dx, ax - x0), (dx, x1 - ax), (-dy, ay - y0), (dy, y1 - ay)):
        if p == 0:
            if q < 0:
                return 0.0
        else:
            t = q / p
            if p < 0:
                if t > t1:
                    return 0.0
                t0 = max(t0, t)
            else:
                if t < t0:
                    return 0.0
                t1 = min(t1, t)
    return math.hypot(dx, dy) * (t1 - t0) if t1 > t0 else 0.0
