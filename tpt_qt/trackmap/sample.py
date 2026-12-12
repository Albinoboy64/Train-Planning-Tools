"""A made-up busy map page for measuring the drawing and for tests: tracks, names and moving trains, the same for
the same seed. No real track book or timetable is used. The trains are drawn by a layer of their own (Trains), laid
over a MapView by the timing script and the tests; the app's own trains are the map's overlay."""
from __future__ import annotations

import array
import math
import random
from typing import Dict, List, Optional, Tuple

from PySide6.QtGui import QMatrix4x4
from PySide6.QtQuick import QQuickItem, QSGNode, QSGTransformNode

from tpt_qt.trackmap.scene import RGB, Label, Line, MapView, _mesh_node

# a train's shape: (width, height, colour) of a rectangle centred on its place, in pixels (it keeps its size at every
# zoom)
Marker = Tuple[float, float, RGB]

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


class Trains(QQuickItem):
    """The made-up trains over a MapView, each a node kept from frame to frame: move() sets where each one is (page
    units) and the frame only changes each node's transform, so nothing is rebuilt while the page plays."""

    def __init__(self, view: MapView) -> None:
        super().__init__(view)
        self.setFlag(QQuickItem.Flag.ItemHasContents, True)
        self.setSize(view.size())
        self._shapes: Dict[str, Marker] = {}
        self._places: Dict[str, Tuple[float, float]] = {}
        self._view = (view.scale_, view.dx, view.dy)
        self._nodes: Dict[str, QSGTransformNode] = {}
        self._rebuild = True
        self._keep: list = []
        view.viewChanged.connect(lambda: self.set_view(view.scale_, view.dx, view.dy))
        view.widthChanged.connect(lambda: self.setSize(view.size()))
        view.heightChanged.connect(lambda: self.setSize(view.size()))

    def set_markers(self, shapes: Dict[str, Marker]) -> None:
        self._shapes = dict(shapes)
        self._rebuild = True
        self.update()

    def move(self, places: Dict[str, Tuple[float, float]]) -> None:
        """Where each train is now, in page units (one left out is hidden)."""
        self._places = places
        self.update()

    def set_view(self, scale: float, dx: float, dy: float) -> None:
        self._view = (scale, dx, dy)
        self.update()

    def updatePaintNode(self, old: Optional[QSGNode], _data) -> QSGNode:    # noqa: N802
        root = old if old is not None else QSGNode()
        if self._rebuild or old is None:
            root.removeAllChildNodes()
            self._nodes, self._keep = {}, []
            for key, (w, h, colour) in self._shapes.items():
                pts = array.array("f", (-w / 2, -h / 2, w / 2, -h / 2, -w / 2, h / 2,
                                        -w / 2, h / 2, w / 2, -h / 2, w / 2, h / 2))
                holder = QSGTransformNode()
                holder.appendChildNode(_mesh_node(pts, colour, self._keep))
                root.appendChildNode(holder)
                self._nodes[key] = holder
            self._rebuild = False
        scale, dx, dy = self._view
        far = QMatrix4x4()
        far.translate(-1e6, -1e6)                         # a train with no place is moved off the view
        for key, holder in self._nodes.items():
            place = self._places.get(key)
            m = QMatrix4x4()
            if place is None:
                holder.setMatrix(far)
                continue
            m.translate(place[0] * scale + dx, place[1] * scale + dy)
            holder.setMatrix(m)
        return root
