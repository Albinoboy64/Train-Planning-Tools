"""The track map drawn by the GPU: Qt Quick's scene graph (Direct3D 11 on Windows, or Qt's software renderer).

A page is three layers under one view transform, built once and then only moved:
  * LineLayer: the track, one triangle mesh per colour (a line of any width is two triangles), built from plain
    float arrays, so a page of tens of thousands of strokes is copied to the GPU in well under a millisecond;
  * TextLayer: the map's names and numbers as Qt's distance-field text, sharp at every zoom;
  * MarkerLayer: trains, bars and badges: one small node each that keeps its geometry, and is only moved (its
    transform changed) from frame to frame, never rebuilt.
Pan and zoom change one transform (MapView.set_view): nothing is rebuilt and the Python side does almost no work per
frame. Lines keep their width in screen pixels when the zoom settles (MapView.settle rebuilds the meshes once).

The scene graph is used from updatePaintNode only (Qt's render thread, while the window's thread waits); everything
else here is plain data handed over by the window's thread."""
from __future__ import annotations

import array
import ctypes
import math
from typing import Dict, List, Optional, Sequence, Tuple

from PySide6.QtCore import QPointF, QRect, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QMatrix4x4, QTextLayout
from PySide6.QtQuick import (QQuickItem, QSGFlatColorMaterial, QSGGeometry, QSGGeometryNode, QSGNode,
                             QSGTransformNode)

RGB = Tuple[int, int, int]
# (x1, y1, x2, y2, width, colour): a stroke in page units; width in page units, or in pixels for a layer that keeps
# its widths on screen (LineLayer.pixel_widths)
Line = Tuple[float, float, float, float, float, RGB]


def quads(lines: Sequence[Line], scale: float = 1.0) -> Dict[RGB, array.array]:
    """{colour: the x, y floats of two triangles per stroke}. A width is divided by scale, so after the view's scale
    it comes out at its own size (pixels) on screen; a stroke of no length is a square dot of its width."""
    out: Dict[RGB, array.array] = {}
    for x1, y1, x2, y2, width, colour in lines:
        buf = out.get(colour)
        if buf is None:
            buf = out[colour] = array.array("f")
        half = width / scale / 2.0
        dx, dy = x2 - x1, y2 - y1
        length = math.hypot(dx, dy)
        if length == 0.0:
            ux, uy = half, 0.0
            x1 -= half
            x2 += half
        else:
            ux, uy = dx / length * half, dy / length * half
        nx, ny = -uy, ux                                   # the half width, across the stroke
        ax, ay, bx, by = x1 + nx, y1 + ny, x1 - nx, y1 - ny
        cx, cy, ex, ey = x2 + nx, y2 + ny, x2 - nx, y2 - ny
        buf.extend((ax, ay, bx, by, cx, cy, cx, cy, bx, by, ex, ey))
    return out


class _Keep:
    """Python references to what a node uses: PySide frees an object once Python holds no reference, even while
    the scene graph still draws with it (a freed attribute set ended the process in the first spike)."""
    attrs = QSGGeometry.defaultAttributes_Point2D()


def _mesh_node(points: array.array, colour: RGB, keep: list) -> QSGGeometryNode:
    node = QSGGeometryNode()
    count = len(points) // 2
    geometry = QSGGeometry(_Keep.attrs, count)
    geometry.setDrawingMode(QSGGeometry.DrawingMode.DrawTriangles)
    if count:
        ctypes.memmove(int(geometry.vertexData()), points.buffer_info()[0], count * 8)
    material = QSGFlatColorMaterial()
    material.setColor(QColor(*colour))
    node.setGeometry(geometry)
    node.setMaterial(material)
    keep.extend((geometry, material, node))
    return node


class LineLayer(QQuickItem):
    """Strokes drawn as triangle meshes, one per colour. set_lines() replaces them; the view's scale is passed to
    set_scale() when it settles, so widths given in pixels stay that wide on screen."""

    def __init__(self, parent: Optional[QQuickItem] = None) -> None:
        super().__init__(parent)
        self.setFlag(QQuickItem.Flag.ItemHasContents, True)
        self.pixel_widths = True
        self._lines: List[Line] = []
        self._scale = 1.0
        self._meshes: Optional[Dict[RGB, array.array]] = None
        self._dirty = True
        self._keep: list = []
        self.matrix = QMatrix4x4()

    def set_lines(self, lines: Sequence[Line]) -> None:
        self._lines = list(lines)
        self._rebuild()

    def set_scale(self, scale: float) -> None:
        """The view's scale once a zoom has settled: pixel widths are rebuilt for it."""
        if self.pixel_widths and scale > 0 and abs(scale - self._scale) > 1e-9:
            self._scale = scale
            self._rebuild()

    def set_matrix(self, matrix: QMatrix4x4) -> None:
        self.matrix = QMatrix4x4(matrix)
        self.update()

    def _rebuild(self) -> None:
        self._meshes = quads(self._lines, self._scale if self.pixel_widths else 1.0)
        self._dirty = True
        self.update()

    def updatePaintNode(self, old: Optional[QSGNode], _data) -> QSGNode:    # noqa: N802 (Qt's name)
        root = old if isinstance(old, QSGTransformNode) else QSGTransformNode()
        root.setMatrix(self.matrix)
        if old is None:                     # Qt dropped the old nodes (the window was hidden, say): build again
            self._dirty = True
        if self._dirty and self._meshes is not None:
            root.removeAllChildNodes()
            self._keep = []
            for colour, points in self._meshes.items():
                child = _mesh_node(points, colour, self._keep)
                root.appendChildNode(child)
            self._dirty = False
        return root

    def triangle_count(self) -> int:
        return sum(len(p) // 6 for p in (self._meshes or {}).values())


# (x, y, text, point size, colour): a label in page units, its point size in page units too (it scales with the map)
Label = Tuple[float, float, str, float, RGB]


class TextLayer(QQuickItem):
    """The map's own names and numbers: one text node holding every label, under the view's transform, so it is
    scaled by the GPU (Qt draws scalable text from distance fields: sharp at every zoom)."""

    def __init__(self, parent: Optional[QQuickItem] = None) -> None:
        super().__init__(parent)
        self.setFlag(QQuickItem.Flag.ItemHasContents, True)
        self._labels: List[Label] = []
        self._dirty = True
        self._layouts: list = []                          # the text layouts and nodes in use
        self.matrix = QMatrix4x4()
        self.family = ""

    def set_labels(self, labels: Sequence[Label]) -> None:
        self._labels = list(labels)
        self._dirty = True
        self.update()

    def set_matrix(self, matrix: QMatrix4x4) -> None:
        self.matrix = QMatrix4x4(matrix)
        self.update()

    def updatePaintNode(self, old: Optional[QSGNode], _data) -> QSGNode:    # noqa: N802
        root = old if isinstance(old, QSGTransformNode) else QSGTransformNode()
        root.setMatrix(self.matrix)
        window = self.window()
        if old is None:
            self._dirty = True
        if self._dirty and window is not None:
            root.removeAllChildNodes()
            self._layouts = []
            by_colour: Dict[RGB, list] = {}
            for label in self._labels:
                by_colour.setdefault(label[4], []).append(label)
            for colour, labels in by_colour.items():
                node = window.createTextNode()
                node.setColor(QColor(*colour))
                for x, y, text, size, _c in labels:
                    font = QFont(self.family) if self.family else QFont()
                    font.setPointSizeF(max(size, 0.5))
                    layout = QTextLayout(text, font)
                    layout.beginLayout()
                    layout.createLine()
                    layout.endLayout()
                    node.addTextLayout(QPointF(x, y), layout)
                    self._layouts.append(layout)
                root.appendChildNode(node)
                self._layouts.append(node)       # (kept: a node Python lets go of is freed)
            self._dirty = False
        return root


# a marker's shape: (width, height, colour) of a rectangle centred on its place, in pixels (it keeps its size at
# every zoom, as trains do today)
Marker = Tuple[float, float, RGB]


class MarkerLayer(QQuickItem):
    """Trains, bars, badges: each a node kept from frame to frame. move() sets where each one is (page units) and
    the frame only changes each node's transform: nothing is rebuilt while a timetable plays."""

    def __init__(self, parent: Optional[QQuickItem] = None) -> None:
        super().__init__(parent)
        self.setFlag(QQuickItem.Flag.ItemHasContents, True)
        self._shapes: Dict[str, Marker] = {}
        self._places: Dict[str, Tuple[float, float]] = {}
        self._view = (1.0, 0.0, 0.0)
        self._nodes: Dict[str, QSGTransformNode] = {}
        self._rebuild = True
        self._keep: list = []

    def set_markers(self, shapes: Dict[str, Marker]) -> None:
        self._shapes = dict(shapes)
        self._rebuild = True
        self.update()

    def move(self, places: Dict[str, Tuple[float, float]]) -> None:
        """Where each marker is now, in page units (one left out is hidden)."""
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
        far.translate(-1e6, -1e6)                         # a marker with no place is moved off the view
        for key, holder in self._nodes.items():
            place = self._places.get(key)
            m = QMatrix4x4()
            if place is None:
                holder.setMatrix(far)
                continue
            m.translate(place[0] * scale + dx, place[1] * scale + dy)
            holder.setMatrix(m)
        return root


class MapView(QQuickItem):
    """A page: track, labels and markers under one pan and zoom. set_view() moves them all (a transform each);
    settle() rebuilds the line widths for the new scale once the zoom stops."""

    MIN_SCALE, MAX_SCALE = 0.05, 64.0

    def __init__(self, parent: Optional[QQuickItem] = None) -> None:
        super().__init__(parent)
        self.lines = LineLayer(self)
        self.labels = TextLayer(self)
        self.markers = MarkerLayer(self)
        self.scale_, self.dx, self.dy = 1.0, 0.0, 0.0
        self.setAcceptedMouseButtons(Qt.MouseButton.LeftButton)
        self._press: Optional[QPointF] = None
        self.page = QRectF()

    def geometryChange(self, new: QRectF | QRect, old: QRectF | QRect) -> None:    # noqa: N802
        super().geometryChange(new, old)
        for layer in (self.lines, self.labels, self.markers):
            layer.setSize(new.size())

    def set_page(self, lines: Sequence[Line], labels: Sequence[Label], page: QRectF) -> None:
        self.page = QRectF(page)
        self.lines.set_lines(lines)
        self.labels.set_labels(labels)

    def set_view(self, scale: float, dx: float, dy: float) -> None:
        self.scale_ = min(max(scale, self.MIN_SCALE), self.MAX_SCALE)
        self.dx, self.dy = dx, dy
        m = QMatrix4x4()
        m.translate(dx, dy)
        m.scale(self.scale_, self.scale_)
        self.lines.set_matrix(m)
        self.labels.set_matrix(m)
        self.markers.set_view(self.scale_, dx, dy)

    def settle(self) -> None:
        self.lines.set_scale(self.scale_)

    def fit(self) -> None:
        """The whole page in view."""
        if self.page.isEmpty() or self.width() <= 0 or self.height() <= 0:
            return
        s = min(self.width() / self.page.width(), self.height() / self.page.height())
        self.set_view(s, (self.width() - self.page.width() * s) / 2 - self.page.left() * s,
                      (self.height() - self.page.height() * s) / 2 - self.page.top() * s)
        self.settle()

    def zoom_at(self, factor: float, x: float, y: float) -> None:
        """Zoom by factor keeping the page point under (x, y) where it is."""
        new = min(max(self.scale_ * factor, self.MIN_SCALE), self.MAX_SCALE)
        k = new / self.scale_
        self.set_view(new, x - (x - self.dx) * k, y - (y - self.dy) * k)

    def to_page(self, x: float, y: float) -> Tuple[float, float]:
        return (x - self.dx) / self.scale_, (y - self.dy) / self.scale_

    # pointer: drag to pan, the wheel to zoom about the pointer
    def mousePressEvent(self, event) -> None:    # noqa: N802
        self._press = event.position()
        event.accept()

    def mouseMoveEvent(self, event) -> None:    # noqa: N802
        if self._press is not None:
            p = event.position()
            self.set_view(self.scale_, self.dx + p.x() - self._press.x(), self.dy + p.y() - self._press.y())
            self._press = p

    def mouseReleaseEvent(self, event) -> None:    # noqa: N802
        self._press = None

    def wheelEvent(self, event) -> None:    # noqa: N802
        steps = event.angleDelta().y() / 120.0
        if steps:
            p = event.position()
            self.zoom_at(1.15 ** steps, p.x(), p.y())
            self.settle()
        event.accept()
