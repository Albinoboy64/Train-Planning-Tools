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
import sys
import time
from typing import Any, Dict, List, Optional, Sequence, Tuple

from PySide6.QtCore import QEasingCurve, QPointF, QRect, QRectF, Qt, QVariantAnimation, Signal
from PySide6.QtGui import QColor, QFont, QImage, QMatrix4x4, QTextLayout
from PySide6.QtQuick import (QQuickItem, QSGFlatColorMaterial, QSGGeometry, QSGGeometryNode, QSGNode, QSGTextNode,
                             QSGTexture, QSGTransformNode)
import shiboken6

RGB = Tuple[int, int, int]
# (x1, y1, x2, y2, width, colour): a stroke in page units; width in page units, or in pixels for a layer that keeps
# its widths on screen (LineLayer.pixel_widths)
Line = Tuple[float, float, float, float, float, RGB]


def quads(lines: Sequence[Line], scale: float = 1.0, origin: Tuple[float, float] = (0.0, 0.0)
          ) -> Dict[RGB, array.array]:
    """{colour: the x, y floats of two triangles per stroke}, measured from `origin`. A width is divided by scale,
    so after the view's scale it comes out at its own size (pixels) on screen; a stroke of no length is a square dot
    of its width."""
    out: Dict[RGB, array.array] = {}
    ox, oy = origin
    for x1, y1, x2, y2, width, colour in lines:
        x1, y1, x2, y2 = x1 - ox, y1 - oy, x2 - ox, y2 - oy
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


def _free(node: Any) -> None:
    """A node Qt's window made (an image or text node), taken off the scene graph: deleted now. Python never deletes
    one (it is not Python's), so each one replaced was left in memory, a picture's texture with it. (A node made
    here in Python is Python's: PySide is told when Qt deletes it with its parent.)"""
    if node is not None and shiboken6.isValid(node) and not shiboken6.ownedByPython(node):
        shiboken6.delete(node)


MESH_MOST = 65532                   # corners in one mesh (two triangles a stroke: 10,922 strokes): Qt Quick numbers a
#                                     batch's corners in 16 bits, so a larger mesh joins triangles to the wrong
#                                     corners (grey wedges and long straight lines across the network, 4.6.0 to 4.9.1)


def _mesh_nodes(points: array.array, colour: RGB, keep: list) -> List[QSGGeometryNode]:
    """One colour's triangles as nodes of at most MESH_MOST corners each."""
    step = MESH_MOST * 2
    return [_mesh_node(points[i:i + step], colour, keep) for i in range(0, max(len(points), 1), step)]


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


class ImageLayer(QQuickItem):
    """A picture laid under the map at the page's size (the PDF page as Network Rail drew it): one texture, drawn
    by the graphics card, scaled with the view. set_image(None) takes it away."""

    def __init__(self, parent: Optional[QQuickItem] = None) -> None:
        super().__init__(parent)
        self.setFlag(QQuickItem.Flag.ItemHasContents, True)
        self.image: Optional[QImage] = None
        self.rect = QRectF()
        self.matrix = QMatrix4x4()
        self._dirty = True
        self._keep: list = []               # the node and texture handed to Qt (freed by Python otherwise)
        self._gone: list = []               # ... and the last ones taken off, kept until the next change (the
        #                                     renderer may still hold them for the frame it is drawing)
        self._watched: Any = None           # the window whose scene graph's end lets the textures go
        self._ending: Any = None            # ... the function it calls (kept while connected)

    def set_image(self, image: Optional[QImage], rect: QRectF) -> None:
        self.image, self.rect = image, QRectF(rect)
        self._dirty = True
        self.update()

    def set_matrix(self, matrix: QMatrix4x4) -> None:
        self.matrix = QMatrix4x4(matrix)
        self.update()

    def _release(self) -> None:
        """The scene graph is ending (the window closes or loses its graphics): the textures go now, while the
        graphics they belong to are still there, and are made again if it starts again (the one on the graph goes
        with it: Qt deletes it)."""
        for gone in getattr(self, "_gone", ()):          # (Qt may ask before the layer is made, or after it
            _free(gone)                                   # has gone from Python)
        self._keep, self._gone = [], []
        self._dirty = True

    def releaseResources(self) -> None:    # noqa: N802 (Qt's name)
        self._release()

    def updatePaintNode(self, old: Optional[QSGNode], _data) -> QSGNode:    # noqa: N802 (Qt's name)
        root = old if isinstance(old, QSGTransformNode) else QSGTransformNode()
        root.setMatrix(self.matrix)
        if old is None:
            self._dirty = True
        win = self.window()
        if win is not None and win is not self._watched:   # (textures freed while the graphics are still there,
            import weakref                                  # never after; by a weak reference, so a layer gone
            me = weakref.ref(self)                          # first is not called)

            def ending() -> None:
                layer = me()
                if layer is not None:
                    layer._release()
            win.sceneGraphInvalidated.connect(ending, Qt.ConnectionType.DirectConnection)
            self._watched, self._ending = win, ending
        if old is None:                                  # (Qt deleted the one on the graph, with its texture)
            for gone in self._gone:
                _free(gone)
            self._keep, self._gone = [], []
        if self._dirty and win is not None:
            root.removeAllChildNodes()
            for gone in self._gone:                      # (off the graph since the last change: deleted now)
                _free(gone)
            self._gone, self._keep = [n for n in self._keep if isinstance(n, QSGNode)], []
            if self.image is not None and not self.image.isNull():
                texture = win.createTextureFromImage(self.image)
                node = win.createImageNode()
                node.setTexture(texture)
                node.setOwnsTexture(True)                # (the texture goes with the node)
                node.setFiltering(QSGTexture.Filtering.Linear)
                node.setRect(self.rect)
                root.appendChildNode(node)
                self._keep = [texture, node]
            self._dirty = False
        return root


class LineLayer(QQuickItem):
    """Strokes drawn as triangle meshes, one per colour. set_lines() replaces them; the view's scale is passed to
    set_scale() when it settles, so widths given in pixels stay that wide on screen."""

    REBASE_PX = 4096.0                  # the view moved this far (screen pixels) from the strokes' origin: built again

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
        self._view = (1.0, 0.0, 0.0)            # (scale, dx, dy): the view, as MapView.set_view gives it
        self._origin = (0.0, 0.0)               # the page point the strokes are measured from (the view's centre
        #                                         when they were last built): 32-bit floats far from it cannot hold
        #                                         a stroke a fraction of a millimetre wide, zoomed right in

    def set_lines(self, lines: Sequence[Line], scale: float = 0.0) -> None:
        """New strokes, built once (at `scale`, the view's now, when given: not again by set_scale after)."""
        self._lines = list(lines)
        if scale > 0 and self.pixel_widths:
            self._scale = scale
        self._rebuild()

    def set_scale(self, scale: float) -> None:
        """The view's scale once a zoom (or a move) has settled: pixel widths are rebuilt for it, and the strokes
        measured again from the view's centre when it has moved far from where they were."""
        if scale <= 0:
            return
        if self.pixel_widths and abs(scale - self._scale) > 1e-9:
            self._scale = scale
            self._rebuild()
            return
        _s, dx, dy = self._view
        cx, cy = (self.width() / 2 - dx) / scale, (self.height() / 2 - dy) / scale
        if math.hypot(cx - self._origin[0], cy - self._origin[1]) * scale > self.REBASE_PX:
            self._rebuild()

    def set_view(self, scale: float, dx: float, dy: float) -> None:
        self._view = (scale, dx, dy)
        self._place()

    def _place(self) -> None:
        scale, dx, dy = self._view
        m = QMatrix4x4()
        m.translate(dx + self._origin[0] * scale, dy + self._origin[1] * scale)
        m.scale(scale, scale)
        self.matrix = m
        self.update()

    def _rebuild(self) -> None:
        scale, dx, dy = self._view
        if scale > 0:
            self._origin = ((self.width() / 2 - dx) / scale, (self.height() / 2 - dy) / scale)
        self._meshes = quads(self._lines, self._scale if self.pixel_widths else 1.0, self._origin)
        self._dirty = True
        self._place()

    def updatePaintNode(self, old: Optional[QSGNode], _data) -> QSGNode:    # noqa: N802 (Qt's name)
        root = old if isinstance(old, QSGTransformNode) else QSGTransformNode()
        root.setMatrix(self.matrix)
        if old is None:                     # Qt dropped the old nodes (the window was hidden, say): build again
            self._dirty = True
        if self._dirty and self._meshes is not None:
            root.removeAllChildNodes()
            self._keep = []
            for colour, points in self._meshes.items():
                for child in _mesh_nodes(points, colour, self._keep):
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
        if old is None:                                  # (Qt deleted the last text nodes)
            self._layouts = []
        if self._dirty and window is not None:
            root.removeAllChildNodes()
            for gone in self._layouts:
                if isinstance(gone, QSGNode):
                    _free(gone)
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
    """A page: track, names, markers and the overlay under one pan and zoom. set_view() moves them all (a transform
    each) and emits viewChanged; settled says the zoom has stopped (line widths and names are rebuilt for it).
    Pointer: drag to pan, the wheel to zoom about the pointer; a click (no drag) emits clicked(x, y, button), the
    pointer's place hovered(x, y) (and left() when it goes), and files dropped on the map filesDropped(paths).

    Zooming, coasting after a flick and flying to a place are Qt animations (QVariantAnimation), each running only
    while it moves the map; with Windows' animation effects off they happen at once."""

    viewChanged = Signal()
    settled = Signal()
    clicked = Signal(float, float, object)
    doubleClicked = Signal(float, float)
    hovered = Signal(float, float)
    left = Signal()
    filesDropped = Signal(list)

    MIN_SCALE, MAX_SCALE = 0.05, 64.0

    ZOOM_STEP = 1.15                     # one notch of the wheel
    ZOOM_MS = 180                        # an eased zoom reaches its goal in this many milliseconds
    FLY_MS = 650                         # flying to a place or a train
    FLICK_MIN, FLICK_STOP = 250.0, 15.0  # px/s: a release faster than this coasts; it stops below the second
    FLICK_FADE = 0.3                     # seconds for a coast to lose most of its speed

    def __init__(self, parent: Optional[QQuickItem] = None) -> None:
        super().__init__(parent)
        self.backdrop = ImageLayer(self)     # (first: under everything else)
        self.lines = LineLayer(self)
        self.labels = TextLayer(self)
        self.markers = MarkerLayer(self)
        self.overlay = OverlayLayer(self)
        self.scale_, self.dx, self.dy = 1.0, 0.0, 0.0
        self.setAcceptedMouseButtons(Qt.MouseButton.LeftButton | Qt.MouseButton.RightButton)
        self.setAcceptHoverEvents(True)
        self._press: Optional[QPointF] = None
        self._moved = False
        self._trail: List[Tuple[float, float, float]] = []      # (time, x, y) of the last moves of a drag
        self.animations = animations_on()
        self._goal: Optional[Tuple[float, float, float]] = None  # (scale, x, y): the zoom being eased to, about x, y
        self._zoom = QVariantAnimation(self)
        self._zoom.setDuration(self.ZOOM_MS)
        self._zoom.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._zoom.valueChanged.connect(self._zoom_step)
        self._zoom.finished.connect(self._zoomed)
        self._coast_v = (0.0, 0.0)                               # px/s of a flick, and how far it has gone
        self._coasted = (0.0, 0.0)
        self._coast = QVariantAnimation(self)
        self._coast.setStartValue(0.0)
        self._coast.setEndValue(1.0)
        self._coast.valueChanged.connect(self._coast_step)
        self._coast.finished.connect(self.settle)
        self._fly_from = self._fly_to = (1.0, 0.0, 0.0)         # (scale, centre x, centre y in page units)
        self._fly = QVariantAnimation(self)
        self._fly.setStartValue(0.0)
        self._fly.setEndValue(1.0)
        self._fly.setDuration(self.FLY_MS)
        self._fly.setEasingCurve(QEasingCurve.Type.InOutCubic)
        self._fly.valueChanged.connect(self._fly_step)
        self._fly.finished.connect(self.settle)
        self.page = QRectF()
        self._fitted: Optional[tuple] = None             # (scale, dx, dy) the last fit left
        # files dropped on the map (it is a window of its own inside the page, so the page's drops never see them)
        self.setFlag(QQuickItem.Flag.ItemAcceptsDrops, True)

    def geometryChange(self, new: QRectF | QRect, old: QRectF | QRect) -> None:    # noqa: N802
        super().geometryChange(new, old)
        for layer in (self.backdrop, self.lines, self.labels, self.markers, self.overlay):
            layer.setSize(QRectF(new).size())
        self.viewChanged.emit()

    @property
    def moving(self) -> bool:
        """The map is being dragged, or a zoom, coast or glide is under way."""
        running = QVariantAnimation.State.Running
        return (self._press is not None and self._moved) or any(
            a.state() == running for a in (self._zoom, self._coast, self._fly))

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
        self.backdrop.set_matrix(m)
        self.lines.set_view(self.scale_, dx, dy)
        self.labels.set_matrix(m)
        self.markers.set_view(self.scale_, dx, dy)
        self.overlay.follow(self.scale_, dx, dy)
        self.viewChanged.emit()

    def settle(self) -> None:
        self.lines.set_scale(self.scale_)
        self.settled.emit()

    def fit(self, box: Optional[QRectF] = None) -> None:
        """The box given (page points), else the whole page, in view."""
        self.stop(settle=False)
        area = QRectF(box) if box is not None else self.page
        if area.isEmpty() or self.width() <= 0 or self.height() <= 0:
            return
        s = min(self.width() / area.width(), self.height() / area.height())
        self.set_view(s, (self.width() - area.width() * s) / 2 - area.left() * s,
                      (self.height() - area.height() * s) / 2 - area.top() * s)
        self._fitted = (self.scale_, self.dx, self.dy)
        self.settle()

    def at_fit(self) -> bool:
        """Whether the view is still as the last fit left it (not zoomed or moved since): a resize fits again."""
        return self._fitted == (self.scale_, self.dx, self.dy)

    def zoom_at(self, factor: float, x: float, y: float) -> None:
        """Zoom by factor keeping the page point under (x, y) where it is."""
        new = min(max(self.scale_ * factor, self.MIN_SCALE), self.MAX_SCALE)
        k = new / self.scale_
        self.set_view(new, x - (x - self.dx) * k, y - (y - self.dy) * k)

    def pan(self, ddx: float, ddy: float) -> None:
        self.set_view(self.scale_, self.dx + ddx, self.dy + ddy)

    # eased zoom, coasting and flying (Qt animations)
    def ease_zoom(self, factor: float, x: float, y: float) -> None:
        """Zoom by factor about (x, y), eased (at once when Windows' animation effects are off). Turns that come
        while it eases add to its goal."""
        if not self.animations:
            self.zoom_at(factor, x, y)
            self.settle()
            return
        base = self._goal[0] if self._goal is not None and self._zoom.state() == QVariantAnimation.State.Running \
            else self.scale_
        self._coast.stop()
        self._fly.stop()
        self._goal = (min(max(base * factor, self.MIN_SCALE), self.MAX_SCALE), x, y)
        self._zoom.stop()
        self._zoom.setStartValue(self.scale_)
        self._zoom.setEndValue(self._goal[0])
        self._zoom.start()

    def _zoom_step(self, value) -> None:
        if self._goal is not None and float(value) > 0:
            self.zoom_at(float(value) / self.scale_, self._goal[1], self._goal[2])

    def _zoomed(self) -> None:
        self._goal = None
        self.settle()

    def flick(self, vx: float, vy: float) -> None:
        """Coast on from a drag let go at (vx, vy) px/s, slowing to a stop."""
        speed = math.hypot(vx, vy)
        if not self.animations or speed < self.FLICK_MIN:
            return
        self._zoom.stop()
        self._goal = None
        self._coast_v, self._coasted = (vx, vy), (0.0, 0.0)
        self._coast.setDuration(max(1, round(1000 * self.FLICK_FADE * math.log(speed / self.FLICK_STOP))))
        self._coast.start()

    def _coast_step(self, _value) -> None:
        t = self._coast.currentTime() / 1000.0
        k = self.FLICK_FADE * (1.0 - math.exp(-t / self.FLICK_FADE))     # how far a speed of 1 px/s has gone
        x, y = self._coast_v[0] * k, self._coast_v[1] * k
        self.pan(x - self._coasted[0], y - self._coasted[1])
        self._coasted = (x, y)

    def fly_to(self, box: QRectF, margin: float = 0.15) -> None:
        """Glide to the box (page units) with a little room round it: zooming out on the way when it is far off,
        as a map does. At once when Windows' animation effects are off."""
        if self.width() <= 0 or self.height() <= 0:
            return
        c = box.center()
        w, h = max(box.width(), 1.0) * (1 + 2 * margin), max(box.height(), 1.0) * (1 + 2 * margin)
        goal = min(max(min(self.width() / w, self.height() / h), self.MIN_SCALE), self.MAX_SCALE)
        self.stop(settle=False)
        cx, cy = self.to_page(self.width() / 2, self.height() / 2)
        self._fly_from, self._fly_to = (self.scale_, cx, cy), (goal, c.x(), c.y())
        if not self.animations:
            self._fly_step(1.0)
            self.settle()
            return
        self._fly.start()

    def _fly_step(self, value) -> None:
        t = float(value)
        (s0, x0, y0), (s1, x1, y1) = self._fly_from, self._fly_to
        far = math.hypot(x1 - x0, y1 - y0) * min(s0, s1) / max(self.width(), self.height(), 1.0)
        dip = 1.0 / (1.0 + min(far, 3.0) * 0.6)                # how far out it zooms on the way (1: not at all)
        log_s = math.log(s0) * (1 - t) + math.log(s1) * t + math.log(dip) * 4 * t * (1 - t)
        scale = min(max(math.exp(log_s), self.MIN_SCALE), self.MAX_SCALE)
        cx, cy = x0 + (x1 - x0) * t, y0 + (y1 - y0) * t
        self.set_view(scale, self.width() / 2 - cx * scale, self.height() / 2 - cy * scale)

    def animating(self) -> bool:
        return any(a.state() == QVariantAnimation.State.Running for a in (self._zoom, self._coast, self._fly))

    def stop(self, settle: bool = True) -> None:
        """End an eased zoom or a flight (at its goal) or a coast (where it is)."""
        if not self.animating():
            return
        goal, self._goal = self._goal, None
        flying = self._fly.state() == QVariantAnimation.State.Running
        for anim in (self._zoom, self._coast, self._fly):
            anim.blockSignals(True)
            anim.stop()
            anim.blockSignals(False)
        if goal is not None:
            self.zoom_at(goal[0] / self.scale_, goal[1], goal[2])
        if flying:
            self._fly_step(1.0)
        if settle:
            self.settle()

    def _release_speed(self) -> Tuple[float, float]:
        """The drag's speed over its last 80 ms (px/s), or nothing if the pointer had stopped before it was let go."""
        now = time.perf_counter()
        recent = [m for m in self._trail if now - m[0] <= 0.08]
        if len(recent) < 2 or now - recent[-1][0] > 0.05:
            return 0.0, 0.0
        span = recent[-1][0] - recent[0][0]
        if span <= 0:
            return 0.0, 0.0
        return (recent[-1][1] - recent[0][1]) / span, (recent[-1][2] - recent[0][2]) / span

    def to_page(self, x: float, y: float) -> Tuple[float, float]:
        return (x - self.dx) / self.scale_, (y - self.dy) / self.scale_

    def to_screen(self, p: Tuple[float, float]) -> Tuple[float, float]:
        return p[0] * self.scale_ + self.dx, p[1] * self.scale_ + self.dy

    # pointer
    def mousePressEvent(self, event) -> None:    # noqa: N802
        self.stop(settle=False)                   # a press catches a coasting map
        self._press = event.position()
        self._moved = False
        self._trail = [(time.perf_counter(), self._press.x(), self._press.y())]
        event.accept()

    def mouseMoveEvent(self, event) -> None:    # noqa: N802
        if self._press is not None:
            p = event.position()
            if self._moved or abs(p.x() - self._press.x()) + abs(p.y() - self._press.y()) > 3:
                self._moved = True
                self.pan(p.x() - self._press.x(), p.y() - self._press.y())
                self._press = p
            self._trail = self._trail[-7:] + [(time.perf_counter(), p.x(), p.y())]

    def mouseReleaseEvent(self, event) -> None:    # noqa: N802
        press, moved, self._press = self._press, self._moved, None
        if press is not None and moved and event.button() == Qt.MouseButton.LeftButton:
            self.flick(*self._release_speed())
            if not self.animating():              # (let go without a flick: it has stopped where it is)
                self.settle()
        elif press is not None and not moved:
            p = event.position()
            self.clicked.emit(p.x(), p.y(), event.button())
        self._trail = []

    def mouseDoubleClickEvent(self, event) -> None:    # noqa: N802
        p = event.position()
        self.doubleClicked.emit(p.x(), p.y())
        event.accept()

    def hoverMoveEvent(self, event) -> None:    # noqa: N802
        p = event.position()
        self.hovered.emit(p.x(), p.y())

    def hoverLeaveEvent(self, event) -> None:    # noqa: N802
        self.left.emit()

    @staticmethod
    def _files(event) -> List[str]:
        data = event.mimeData()
        if data is None or not data.hasUrls():
            return []
        import os
        return [os.path.normpath(u.toLocalFile()) for u in data.urls() if u.isLocalFile()]

    def dragEnterEvent(self, event) -> None:    # noqa: N802
        if self._files(event):
            event.acceptProposedAction()
        else:
            event.ignore()

    def dragMoveEvent(self, event) -> None:    # noqa: N802
        self.dragEnterEvent(event)

    def dropEvent(self, event) -> None:    # noqa: N802
        files = self._files(event)
        if files:
            event.acceptProposedAction()
            self.filesDropped.emit(files)

    def wheelEvent(self, event) -> None:    # noqa: N802
        steps = event.angleDelta().y() / 120.0
        if steps:
            p = event.position()
            self.ease_zoom(self.ZOOM_STEP ** steps, p.x(), p.y())
        event.accept()


def animations_on() -> bool:
    """False when Windows' animation effects are turned off (Settings > Accessibility > Visual effects): the map
    then zooms at once and does not coast."""
    if sys.platform != "win32":
        return True
    try:
        on = ctypes.c_int(1)
        if ctypes.windll.user32.SystemParametersInfoW(0x1042, 0, ctypes.byref(on), 0):   # SPI_GETCLIENTAREAANIMATION
            return bool(on.value)
    except (AttributeError, OSError):
        pass
    return True


# ------------------------------------------------------------------------------------------------- the overlay
# shapes in screen pixels, rebuilt each frame from the backend's scene (trains, their labels, badges, counts)
Poly = Tuple[Sequence[Tuple[float, float]], float, RGB]                 # points, width, colour
Box = Tuple[float, float, float, float, RGB, Optional[RGB], float]       # x0, y0, x1, y1, fill, edge, edge width
Dot = Tuple                                     # (x, y, radius, fill, edge[, heading[, ring]]): with a heading
#                                                 (radians), a pointer that way (a round body with a nose) instead
#                                                 of a round dot; with a ring colour, a thin ring of it inside the
#                                                 edge (so it shows on lines of any colour)
Words = Tuple[float, float, str, int, RGB, bool]                         # centre x, centre y, text, px, colour, bold


def _poly_lines(polys: Sequence[Poly]) -> List[Line]:
    out: List[Line] = []
    for pts, width, colour in polys:
        pts = list(pts)
        if len(pts) == 1:
            pts = pts * 2
        for (x1, y1), (x2, y2) in zip(pts, pts[1:]):
            out.append((x1, y1, x2, y2, width, colour))
    return out


def _box_points(boxes: Sequence[Box]) -> Dict[Tuple[int, RGB], array.array]:
    """The boxes' edges (key (0, colour)) and then their fills (key (1, colour)): every edge is drawn before any
    fill, so a box's fill always covers the inside of its own edge, whatever colours other boxes use (a mesh per
    colour once mixed them: a label with a coloured edge drew as a solid block when white had been used before)."""
    edges: Dict[Tuple[int, RGB], array.array] = {}
    fills: Dict[Tuple[int, RGB], array.array] = {}
    for x0, y0, x1, y1, fill, edge, ew in boxes:
        if edge is not None and ew > 0:
            buf = edges.setdefault((0, edge), array.array("f"))
            ex0, ey0, ex1, ey1 = x0 - ew, y0 - ew, x1 + ew, y1 + ew
            buf.extend((ex0, ey0, ex1, ey0, ex0, ey1, ex0, ey1, ex1, ey0, ex1, ey1))
        buf = fills.setdefault((1, fill), array.array("f"))
        buf.extend((x0, y0, x1, y0, x0, y1, x0, y1, x1, y0, x1, y1))
    return {**edges, **fills}


NOSE, NOSE_SIDE = 1.8, 0.9          # a pointer's nose: its tip this many radii ahead, meeting the body this far
#                                     (radians) either side of the way it points


def _circle(sides: int) -> List[float]:
    """A circle of radius 1 about (0, 0) as triangles from its centre (x, y pairs; made once for each count of
    sides): a dot is this scaled and moved, with no sine or cosine worked out for it."""
    out: List[float] = []
    for i in range(sides):
        a0, a1 = 2 * math.pi * i / sides, 2 * math.pi * (i + 1) / sides
        out.extend((0.0, 0.0, math.cos(a0), math.sin(a0), math.cos(a1), math.sin(a1)))
    return out


_CIRCLES: Dict[int, List[float]] = {}


def _dot_points(dots: Sequence[Dot], sides: int = 16) -> Dict[Tuple[int, RGB], array.array]:
    """The dots' edges (key (0, colour)), then their rings (key (1, colour)), then their fills (key (2, colour)),
    as with the boxes: every edge is drawn before any ring and every ring before any fill, so a dot's fill is never
    covered by another dot's edge or ring of a colour used earlier."""
    layers: Tuple[Dict[Tuple[int, RGB], array.array], ...] = ({}, {}, {})
    for dot in dots:
        x, y, r, fill, edge = dot[:5]
        heading = dot[5] if len(dot) > 5 else None
        ring = dot[6] if len(dot) > 6 else None
        for layer, colour, radius in ((0, edge, r + (3.0 if ring is not None else 2.0)), (1, ring, r + 1.2),
                                      (2, fill, r)):
            if colour is None:
                continue
            buf = layers[layer].setdefault((layer, colour), array.array("f"))
            ring_of = _CIRCLES.get(sides)
            if ring_of is None:
                ring_of = _CIRCLES[sides] = _circle(sides)
            buf.extend([v * radius + (x if i % 2 == 0 else y) for i, v in enumerate(ring_of)])
            if heading is not None:                     # a pointer: a nose ahead of the round body
                tip = (x + math.cos(heading) * radius * NOSE, y + math.sin(heading) * radius * NOSE)
                left = (x + math.cos(heading + NOSE_SIDE) * radius, y + math.sin(heading + NOSE_SIDE) * radius)
                right = (x + math.cos(heading - NOSE_SIDE) * radius, y + math.sin(heading - NOSE_SIDE) * radius)
                buf.extend((*tip, *left, x, y, *tip, x, y, *right))
    return {**layers[0], **layers[1], **layers[2]}


class OverlayLayer(QQuickItem):
    """What moves with the time shown, drawn in screen pixels over the map: bars, label boxes, dots and words, in
    the order given (bars, then boxes and dots, then words). set_items() replaces them all.

    Its nodes are kept from frame to frame: a colour's mesh is refilled in place (its geometry is only made larger
    when it must be), a text node is cleared and refilled from laid-out words kept by text and font, and a frame
    whose items are the same as the last one's draws nothing new. A new node is made only for a colour or a size of
    words not drawn before."""

    LAYOUTS_KEPT = 4000                 # laid-out words kept for the next frames (forgotten all at once past this)

    def __init__(self, parent: Optional[QQuickItem] = None) -> None:
        super().__init__(parent)
        self.setFlag(QQuickItem.Flag.ItemHasContents, True)
        self._items: Tuple[list, list, list, list] = ([], [], [], [])
        self._changed = True
        self._groups: List[QSGNode] = []                         # bars; boxes; dots; words (in that order)
        self._meshes: List[Dict[Any, QSGGeometryNode]] = [{}, {}, {}]      # by colour ((layer, colour): boxes)
        self._texts: Dict[Tuple[RGB, bool, int], QSGTextNode] = {}
        self._layouts: Dict[Tuple[str, bool, int, str], Tuple[QTextLayout, float, float]] = {}
        self._keep: list = []
        self._parts: Dict[int, list] = {}
        self._shown: List[List[QSGNode]] = [[], [], [], []]
        self.family = ""
        self.nodes_made = 0                                      # (for the tests: nodes made since the start)
        self.drawn_at: Optional[Tuple[float, float, float]] = None   # the view (scale, dx, dy) the items were made for
        self.matrix = QMatrix4x4()                               # from that view to the view now (follow())

    def set_items(self, polys: Sequence[Poly], boxes: Sequence[Box], dots: Sequence[Dot],
                  words: Sequence[Words], view: Optional[Tuple[float, float, float]] = None) -> None:
        """The items, in screen pixels of `view` (the map's view now when not given)."""
        if view is None:
            parent = self.parentItem()
            view = (parent.scale_, parent.dx, parent.dy) if isinstance(parent, MapView) else None
        self.drawn_at = view
        moved = not self.matrix.isIdentity()
        self.matrix = QMatrix4x4()
        items = (list(polys), list(boxes), list(dots), list(words))
        if items == self._items:
            if moved:
                self.update()
            return
        self._items = items
        self._changed = True
        self.update()

    def follow(self, scale: float, dx: float, dy: float) -> None:
        """The view has moved since the items were made: they are carried with it by the GPU (a transform), not made
        again, until the map stops and they are drawn afresh. A screen point p of the old view is at
        (s / s0) (p - d0) + d now."""
        if self.drawn_at is None:
            return
        s0, dx0, dy0 = self.drawn_at
        if s0 <= 0:
            return
        k = scale / s0
        m = QMatrix4x4()
        m.translate(dx - k * dx0, dy - k * dy0)
        m.scale(k, k)
        self.matrix = m
        self.update()

    def _mesh(self, group: int, key, points: array.array, colour: RGB) -> QSGGeometryNode:
        """The node of one part of one colour of a group (`key`: (part, the colour, or (layer, colour) for the
        boxes)); a part holds at most MESH_MOST corners."""
        node = self._meshes[group].get(key)
        count = len(points) // 2
        if node is None:
            parts: list = []
            node = _mesh_node(points, colour, parts)
            self._parts[id(node)] = parts                         # its geometry and material, kept while it is
            self._meshes[group][key] = node
            self.nodes_made += 1
            return node
        geometry = node.geometry()
        if geometry.vertexCount() != count:
            geometry.allocate(count)
        if count:
            ctypes.memmove(int(geometry.vertexData()), points.buffer_info()[0], count * 8)
        node.markDirty(QSGNode.DirtyStateBit.DirtyGeometry)
        return node

    def _layout(self, text: str, font: QFont, bold: bool, px: int) -> Tuple[QTextLayout, float, float]:
        key = (text, bold, px, self.family)
        got = self._layouts.get(key)
        if got is None:
            if len(self._layouts) >= self.LAYOUTS_KEPT:
                self._layouts = {}
            layout = QTextLayout(text, font)
            layout.beginLayout()
            line = layout.createLine()
            layout.endLayout()
            got = self._layouts[key] = (layout, line.naturalTextWidth(), line.height())
        return got

    @staticmethod
    def _order(parent: QSGNode, nodes: Sequence[QSGNode], had: Sequence[QSGNode]) -> None:
        """parent's children made `nodes`, in that order (moved, not made again, when only the order changed)."""
        if [id(n) for n in nodes] == [id(n) for n in had]:
            return
        parent.removeAllChildNodes()
        for n in nodes:
            parent.appendChildNode(n)

    def updatePaintNode(self, old: Optional[QSGNode], _data) -> QSGNode:    # noqa: N802
        if not isinstance(old, QSGTransformNode) or not self._groups:   # first frame, or Qt dropped the nodes
            root = old if isinstance(old, QSGTransformNode) else QSGTransformNode()
            root.removeAllChildNodes()
            self._keep = []
            self._groups = [QSGNode(), QSGNode(), QSGNode(), QSGNode()]
            self._keep.extend(self._groups)
            for g in self._groups:
                root.appendChildNode(g)
            self._meshes, self._texts, self._parts, self._shown = [{}, {}, {}], {}, {}, [[], [], [], []]
            self._changed = True
        else:
            root = old
        root.setMatrix(self.matrix)
        if not self._changed:
            return root
        self._changed = False
        polys, boxes, dots, words = self._items
        meshes: List[Dict[Any, array.array]] = [quads(_poly_lines(polys)), _box_points(boxes), _dot_points(dots)]
        step = MESH_MOST * 2
        for group in (0, 1, 2):
            pieces = {(n, key): points[i:i + step] for key, points in meshes[group].items()
                      for n, i in enumerate(range(0, max(len(points), 1), step))}
            wanted: List[QSGNode] = [self._mesh(group, k, points, k[1][1] if len(k[1]) == 2 else k[1])
                                     for k, points in pieces.items()]
            for colour in [c for c in self._meshes[group] if c not in pieces]:
                gone = self._meshes[group].pop(colour)
                self._groups[group].removeChildNode(gone)
                self._parts.pop(id(gone), None)
                self._shown[group] = [n for n in self._shown[group] if n is not gone]
            self._order(self._groups[group], wanted, self._shown[group])
            self._shown[group] = wanted
        window = self.window()
        wanted_text: List[QSGNode] = []
        if window is not None:
            groups: Dict[Tuple[RGB, bool, int], list] = {}
            for w in words:
                groups.setdefault((w[4], w[5], w[3]), []).append(w)
            for key, group_words in groups.items():
                colour, bold, px = key
                node = self._texts.get(key)
                if node is None:
                    node = self._texts[key] = window.createTextNode()
                    node.setColor(QColor(*colour))
                    self.nodes_made += 1
                else:
                    node.clear()
                font = QFont(self.family) if self.family else QFont()
                font.setPixelSize(max(px, 1))
                font.setBold(bold)
                for x, y, text, _px, _c, _b in group_words:
                    layout, width, height = self._layout(text, font, bold, px)
                    node.addTextLayout(QPointF(x - width / 2, y - height / 2), layout)
                wanted_text.append(node)
            for key in [k for k in self._texts if k not in groups]:
                dropped = self._texts.pop(key)
                self._groups[3].removeChildNode(dropped)
                self._shown[3] = [n for n in self._shown[3] if n is not dropped]
                _free(dropped)
        self._order(self._groups[3], wanted_text, self._shown[3])
        self._shown[3] = wanted_text
        return root
