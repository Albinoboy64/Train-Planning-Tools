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
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

from PySide6.QtCore import QEasingCurve, QPointF, QRect, QRectF, Qt, QVariantAnimation, Signal
from PySide6.QtGui import QColor, QFont, QImage, QMatrix4x4, QPainter, QPainterPath, QPolygonF, QTextLayout
from PySide6.QtQuick import (QQuickItem, QQuickWindow, QSGFlatColorMaterial, QSGGeometry, QSGGeometryNode, QSGMaterial,
                             QSGNode, QSGTextNode, QSGTexture, QSGTextureMaterial, QSGTransformNode)
import shiboken6

RGB = Tuple[int, int, int]
# (x1, y1, x2, y2, width, colour): a stroke in page units; width in page units, or in pixels for a layer that keeps
# its widths on screen (LineLayer.pixel_widths)
Line = Tuple[float, float, float, float, float, RGB]
MITRE_MOST = 3.0                    # a mitre (where two strokes of a line meet) at most this many half widths long: a
#                                     sharper bend keeps each stroke's square end


def quads(lines: Sequence[Line], scale: float = 1.0, origin: Tuple[float, float] = (0.0, 0.0)
          ) -> Dict[RGB, array.array]:
    """{colour: the x, y floats of two triangles per stroke}, measured from `origin`. A width is divided by scale,
    so after the view's scale it comes out at its own size (pixels) on screen; a stroke of no length is a square dot
    of its width.

    A stroke that carries on from the one before (it starts where that one ended, as wide and the same colour) is
    joined to it with a mitre: the two share their corners there, so a line of many short pieces is one smooth band
    (each piece's own square end once stuck out of the band wherever it bent, a fringe of hairs along busy lines).
    A bend sharper than MITRE_MOST allows keeps its square ends."""
    out: Dict[RGB, array.array] = {}
    ox, oy = origin
    last: Optional[Tuple[float, float, float, RGB, float, float]] = None    # the stroke before: end, width, colour,
    #                                                                         its half width across
    most = MITRE_MOST * MITRE_MOST
    for x1, y1, x2, y2, width, colour in lines:
        joins = last is not None and last[0] == x1 and last[1] == y1 and last[2] == width and last[3] == colour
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
            joins = False
        else:
            ux, uy = dx / length * half, dy / length * half
        nx, ny = -uy, ux                                   # the half width, across the stroke
        ax, ay, bx, by = x1 + nx, y1 + ny, x1 - nx, y1 - ny
        if joins and last is not None:
            px, py = last[4], last[5]
            sx, sy = px + nx, py + ny                      # the mitre's way: between the two strokes' normals
            dot = sx * nx + sy * ny
            if dot > 0.0:
                k = half * half / dot                      # (the mitre's corner is half a width from both edges)
                mx, my = sx * k, sy * k
                if (mx * mx + my * my) <= most * half * half:
                    ax, ay, bx, by = x1 + mx, y1 + my, x1 - mx, y1 - my
                    n = len(buf)                           # the stroke before ends at the same two corners
                    buf[n - 8], buf[n - 7], buf[n - 6], buf[n - 5] = ax, ay, ax, ay
                    buf[n - 2], buf[n - 1] = bx, by
        cx, cy, ex, ey = x2 + nx, y2 + ny, x2 - nx, y2 - ny
        buf.extend((ax, ay, bx, by, cx, cy, cx, cy, bx, by, ex, ey))
        last = (x2 + ox, y2 + oy, width, colour, nx, ny) if length else None
    return out


class _Keep:
    """Python references to what a node uses: PySide frees an object once Python holds no reference, even while
    the scene graph still draws with it (a freed attribute set ended the process in the first spike)."""
    attrs = QSGGeometry.defaultAttributes_Point2D()
    textured = QSGGeometry.defaultAttributes_TexturedPoint2D()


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
    set_scale() when it settles, so widths given in pixels stay that wide on screen.

    With `background` on, building for a new scale (and set_lines(later=True)) is done in a helper thread: the
    strokes shown stay, carried by the view's transform, until the new ones are made (the whole railway's 80,000
    strokes take a fifth of a second, which held the window still each time a zoom settled)."""

    REBASE_PX = 4096.0                  # the view moved this far (screen pixels) from the strokes' origin: built again
    built = Signal(object)              # (a helper's meshes, to the window's thread)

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
        self.background = False
        self._asked = 0                         # builds asked for (a helper's result older than the last is dropped)
        self._building = False
        self._wanted: Optional[Tuple[int, List[Line], float, Tuple[float, float]]] = None
        self.built.connect(self._built_in, Qt.ConnectionType.QueuedConnection)
        self._origin = (0.0, 0.0)               # the page point the strokes are measured from (the view's centre
        #                                         when they were last built): 32-bit floats far from it cannot hold
        #                                         a stroke a fraction of a millimetre wide, zoomed right in

    def set_lines(self, lines: Sequence[Line], scale: float = 0.0, later: bool = False) -> None:
        """New strokes, built once (at `scale`, the view's now, when given: not again by set_scale after); later:
        in the helper thread when `background` is on and something is shown meanwhile."""
        self._lines = list(lines)
        if scale > 0 and self.pixel_widths:
            self._scale = scale
        self._rebuild(later)

    def set_scale(self, scale: float) -> None:
        """The view's scale once a zoom (or a move) has settled: pixel widths are rebuilt for it, and the strokes
        measured again from the view's centre when it has moved far from where they were."""
        if scale <= 0:
            return
        if self.pixel_widths and abs(scale - self._scale) > 1e-9:
            self._scale = scale
            self._rebuild(True)
            return
        _s, dx, dy = self._view
        cx, cy = (self.width() / 2 - dx) / scale, (self.height() / 2 - dy) / scale
        if math.hypot(cx - self._origin[0], cy - self._origin[1]) * scale > self.REBASE_PX:
            self._rebuild(True)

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

    def _rebuild(self, later: bool = False) -> None:
        scale, dx, dy = self._view
        origin = self._origin
        if scale > 0:
            origin = ((self.width() / 2 - dx) / scale, (self.height() / 2 - dy) / scale)
        width_scale = self._scale if self.pixel_widths else 1.0
        self._asked += 1
        if later and self.background and self._meshes is not None:
            self._wanted = (self._asked, self._lines, width_scale, origin)
            if not self._building:
                self._build_next()
            return
        self._wanted = None                     # (built here and now: a helper's older result is dropped)
        self._origin = origin
        self._meshes = quads(self._lines, width_scale, origin)
        self._dirty = True
        self._place()

    def _build_next(self) -> None:
        wanted, self._wanted = self._wanted, None
        if wanted is None:
            return
        self._building = True
        asked, lines, width_scale, origin = wanted
        signal = self.built

        def build() -> None:
            meshes = None
            try:
                meshes = quads(lines, width_scale, origin)
            finally:
                try:
                    signal.emit((asked, meshes, origin))
                except RuntimeError:            # (the layer has gone)
                    pass
        from tpt_qt import workers
        workers.start(build, name="tpt-qt-lines")

    def _built_in(self, got) -> None:
        asked, meshes, origin = got
        self._building = False
        if asked == self._asked and meshes is not None:     # (the last asked for: shown)
            self._origin, self._meshes = origin, meshes
            self._dirty = True
            self._place()
        self._build_next()

    def settled(self) -> bool:
        """No build is waiting or under way (for the tests)."""
        return not self._building and self._wanted is None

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


# (x, y, text, point size, colour): a label in page units, its point size in page units too (it scales with the
# map). Or (x, y, text, point size, colour, ax, ay, size): one held at its point (ax, ay) on the page, written at
# the size TextLayer.sizer gives the page's `size` at each zoom, not scaled with the map.
Label = Tuple[Any, ...]


class TextLayer(QQuickItem):
    """The map's own names and numbers, each its own text node held at its place on the page. Panned, the GPU moves
    them all (one transform). Zoomed, each stays at its point and takes the size it will have once the map settles
    (`sizer`): scaled with the map they grew and shrank, then jumped back to a size that can be read."""

    def __init__(self, parent: Optional[QQuickItem] = None) -> None:
        super().__init__(parent)
        self.setFlag(QQuickItem.Flag.ItemHasContents, True)
        self._labels: List[Label] = []
        self._dirty = True
        self._layouts: list = []                          # the text layouts and nodes in use
        self._holders: List[Tuple[QSGTransformNode, float, float, Optional[float], float]] = []
        self._k0 = 1.0                                    # the zoom the labels were laid out for
        self._view = (1.0, 0.0, 0.0)
        self._placed_at: Optional[float] = None           # the zoom the holders were last placed for
        self.sizer: Optional[Callable[[float, float], float]] = None   # (page size, zoom) -> pixels
        self.family = ""

    def set_labels(self, labels: Sequence[Label], scale: Optional[float] = None) -> None:
        """The labels, laid out for the zoom `scale` (the view's now when not given)."""
        self._labels = list(labels)
        self._k0 = scale if scale is not None else self._view[0]
        self._dirty = True
        self.update()

    def set_view(self, scale: float, dx: float, dy: float) -> None:
        self._view = (scale, dx, dy)
        self.update()

    def _place(self, scale: float) -> None:
        """Each label's holder: at its point for the zoom, at the size it has there."""
        k0, sizer = self._k0, self.sizer
        for holder, ax, ay, size, px0 in self._holders:
            m = QMatrix4x4()
            m.translate(ax * scale, ay * scale)
            if size is None:                              # (a plain label: with the map)
                f = scale / k0
            else:
                f = sizer(size, scale) / px0 if sizer is not None and px0 > 0 else 1.0
            if f != 1.0:
                m.scale(f, f)
            holder.setMatrix(m)
        self._placed_at = scale

    def updatePaintNode(self, old: Optional[QSGNode], _data) -> QSGNode:    # noqa: N802
        root = old if isinstance(old, QSGTransformNode) else QSGTransformNode()
        window = self.window()
        if old is None:                                  # (Qt deleted the last text nodes)
            self._dirty = True
            self._layouts, self._holders = [], []
        scale, dx, dy = self._view
        if self._dirty and window is not None:
            root.removeAllChildNodes()
            for gone in self._layouts:
                if isinstance(gone, QSGNode):
                    _free(gone)
            self._layouts, self._holders = [], []
            k0 = self._k0
            fonts: Dict[float, QFont] = {}
            for label in self._labels:
                x, y, text, size, colour = label[:5]
                anchored = len(label) > 7
                ax, ay = (label[5], label[6]) if anchored else (x, y)
                pt = max(size * k0, 0.5)                  # (laid out in pixels of the zoom k0)
                font = fonts.get(pt)
                if font is None:
                    font = fonts[pt] = QFont(self.family) if self.family else QFont()
                    font.setPointSizeF(pt)
                layout = QTextLayout(text, font)
                layout.beginLayout()
                layout.createLine()
                layout.endLayout()
                node = window.createTextNode()
                node.setColor(QColor(*colour))
                node.addTextLayout(QPointF((x - ax) * k0, (y - ay) * k0), layout)
                holder = QSGTransformNode()
                holder.appendChildNode(node)
                root.appendChildNode(holder)
                self._layouts += [layout, node, holder]   # (kept: a node Python lets go of is freed)
                self._holders.append((holder, ax, ay, label[7] if anchored else None, pt / 0.75))
            self._dirty = False
            self._placed_at = None
        if self._placed_at is None or abs(self._placed_at - scale) > 1e-12:
            self._place(scale)
        m = QMatrix4x4()
        m.translate(dx, dy)
        root.setMatrix(m)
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
        self.lines.background = True              # (a zoom settled: widths made again in a helper thread)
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
        self.labels.set_view(self.scale_, dx, dy)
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
Poly = Tuple                     # points, width, colour[, True: points may be (x, y, ax, ay), held at (ax, ay)]
Box = Tuple                                 # x0, y0, x1, y1, fill, edge, edge width[, ax, ay: held at that point]
Dot = Tuple                                     # (x, y, radius, fill, edge[, heading[, ring]]): with a heading
#                                                 (radians), a pointer that way (a round body with a nose) instead
#                                                 of a round dot; with a ring colour, a thin ring of it inside the
#                                                 edge (so it shows on lines of any colour)
Words = Tuple                                   # (centre x, centre y, text, px, colour, bold[, anchor x, anchor y])
#                                                 the anchor: the point the words belong to (a station's dot, a
#                                                 train), kept with the map while it zooms (default: the centre)


POLY_STEP = 1.5                     # a polyline's points closer than this (pixels) to the last kept are left out:
#                                     a tail of a whole day's train seen from afar has many in one pixel


def _poly_lines(polys: Sequence[Poly]) -> List[Line]:
    out: List[Line] = []
    near = POLY_STEP * POLY_STEP
    for pts, width, colour in polys:
        pts = list(pts)
        if len(pts) == 1:
            pts = pts * 2
        x1, y1 = pts[0]
        last = len(pts) - 1
        for i in range(1, last + 1):
            x2, y2 = pts[i]
            if i < last and (x2 - x1) * (x2 - x1) + (y2 - y1) * (y2 - y1) < near:
                continue
            out.append((x1, y1, x2, y2, width, colour))
            x1, y1 = x2, y2
    return out


def _box_points(boxes: Sequence[Box]) -> Dict[Tuple[int, RGB], array.array]:
    """The boxes' edges (key (0, colour)) and then their fills (key (1, colour)): every edge is drawn before any
    fill, so a box's fill always covers the inside of its own edge, whatever colours other boxes use (a mesh per
    colour once mixed them: a label with a coloured edge drew as a solid block when white had been used before)."""
    edges: Dict[Tuple[int, RGB], array.array] = {}
    fills: Dict[Tuple[int, RGB], array.array] = {}
    for x0, y0, x1, y1, fill, edge, ew, *_anchor in boxes:
        if edge is not None and ew > 0:
            buf = edges.setdefault((0, edge), array.array("f"))
            ex0, ey0, ex1, ey1 = x0 - ew, y0 - ew, x1 + ew, y1 + ew
            buf.extend((ex0, ey0, ex1, ey0, ex0, ey1, ex0, ey1, ex1, ey0, ex1, ey1))
        buf = fills.setdefault((1, fill), array.array("f"))
        buf.extend((x0, y0, x1, y0, x0, y1, x0, y1, x1, y0, x1, y1))
    return {**edges, **fills}


NOSE, NOSE_SIDE = 1.8, 0.9          # a pointer's nose: its tip this many radii ahead, meeting the body this far
#                                     (radians) either side of the way it points


def dot_discs(dot: Dot) -> List[Tuple[RGB, float]]:
    """A dot's discs, bottom first: its edge (wider round a ring), its ring if it has one, then its fill."""
    r, fill, edge = dot[2], dot[3], dot[4]
    ring = dot[6] if len(dot) > 6 else None
    out: List[Tuple[RGB, float]] = []
    if edge is not None:
        out.append((edge, r + (3.0 if ring is not None else 2.0)))
    if ring is not None:
        out.append((ring, r + 1.2))
    if fill is not None:
        out.append((fill, r))
    return out


def dot_outline(radius: float, pointer: bool) -> QPainterPath:
    """A disc of this radius about (0, 0); a pointer has a nose too, its tip NOSE radii ahead along x, meeting the
    body NOSE_SIDE radians either side."""
    path = QPainterPath()
    path.setFillRule(Qt.FillRule.WindingFill)
    path.addEllipse(QPointF(0.0, 0.0), radius, radius)
    if pointer:
        path.addPolygon(QPolygonF([QPointF(radius * NOSE, 0.0),
                                   QPointF(math.cos(NOSE_SIDE) * radius, math.sin(NOSE_SIDE) * radius),
                                   QPointF(math.cos(NOSE_SIDE) * radius, -math.sin(NOSE_SIDE) * radius)]))
        path = path.simplified()
    return path


SpriteKey = Tuple[float, Optional[RGB], Optional[RGB], Optional[RGB], bool]     # radius, fill, edge, ring, pointer
Cell = Tuple[float, float, float, float, float]                                   # u0, v0, u1, v1, half size (px)


class Sprites:
    """Every kind of dot drawn so far, each once, as a small antialiased picture in one image (an atlas the graphics
    card keeps as one texture): a frame then draws each train as one square of it, four corners moved, not a disc
    of corners worked out in Python for its edge, ring and fill (a whole network's trains took 16 ms a frame)."""

    SIZE = 1024                         # the atlas's width and height (pixels); full, it starts again

    def __init__(self) -> None:
        self.dpr = 0.0
        self.cells: Dict[SpriteKey, Cell] = {}
        self.image: Optional[QImage] = None
        self.changed = False
        self._x = self._y = self._row = 0

    def reset(self, dpr: float) -> None:
        self.dpr, self.cells, self.image, self.changed = dpr, {}, None, True
        self._x = self._y = self._row = 0

    def cell(self, key: SpriteKey) -> Optional[Cell]:
        """Where the dot is in the atlas (drawn into it the first time); None when the atlas is full."""
        got = self.cells.get(key)
        return got if got is not None else self._add(key)

    def _add(self, key: SpriteKey) -> Optional[Cell]:
        radius, fill, edge, ring, pointer = key
        discs = dot_discs((0.0, 0.0, radius, fill, edge, None, ring))
        reach = max((r for _c, r in discs), default=radius) * (NOSE if pointer else 1.0) + 1.0
        px = int(math.ceil(2 * reach * self.dpr)) + 2                  # (a clear pixel round each)
        if self._x + px > self.SIZE:
            self._x, self._y, self._row = 0, self._y + self._row, 0
        if self._y + px > self.SIZE or px > self.SIZE:
            return None
        if self.image is None:
            self.image = QImage(self.SIZE, self.SIZE, QImage.Format.Format_ARGB32_Premultiplied)
            self.image.fill(Qt.GlobalColor.transparent)
        painter = QPainter(self.image)
        try:
            painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
            painter.translate(self._x + px / 2, self._y + px / 2)
            painter.scale(self.dpr, self.dpr)
            painter.setPen(Qt.PenStyle.NoPen)
            for colour, r in discs:
                painter.fillPath(dot_outline(r, pointer), QColor(*colour))
        finally:
            painter.end()
        n = float(self.SIZE)
        cell = (self._x / n, self._y / n, (self._x + px) / n, (self._y + px) / n, px / 2 / self.dpr)
        self.cells[key] = cell
        self._x += px
        self._row = max(self._row, px)
        self.changed = True
        return cell


def sprite_keys(dots: Sequence[Dot]) -> List[SpriteKey]:
    """Each dot's kind of picture (its radius to a quarter pixel)."""
    return [(round(d[2] * 4) / 4, d[3], d[4], d[6] if len(d) > 6 else None, len(d) > 5 and d[5] is not None)
            for d in dots]


def sprites_for(keys, sprites: Sprites) -> bool:
    """Every kind of dot in keys drawn into the atlas; True when it had to start again (full), so pictures placed
    from it before are out of date."""
    cells = sprites.cells
    wanted = set(keys)
    if all(cells.get(k) is not None or sprites.cell(k) is not None for k in wanted):
        return False
    sprites.reset(sprites.dpr)                           # (full: only this frame's kinds of dot are kept)
    for k in wanted:
        sprites.cell(k)
    return True


def sprite_points(dots: Sequence[Dot], sprites: Sprites, keys: Optional[List[SpriteKey]] = None) -> array.array:
    """Two triangles a dot (x, y, u, v at each corner), in the order given: each dot whole over the ones before.
    The atlas starts again when it is full."""
    if keys is None:
        keys = sprite_keys(dots)
        sprites_for(keys, sprites)
    cells = sprites.cells
    buf = array.array("f")
    put = buf.extend
    cos, sin = math.cos, math.sin
    for dot, key in zip(dots, keys, strict=True):
        cell = cells.get(key)
        if cell is None:
            continue
        u0, v0, u1, v1, h = cell
        x, y = dot[0], dot[1]
        if not key[4]:
            x0, y0, x1, y1 = x - h, y - h, x + h, y + h
            put((x0, y0, u0, v0, x1, y0, u1, v0, x0, y1, u0, v1, x0, y1, u0, v1, x1, y0, u1, v0, x1, y1, u1, v1))
        else:                                            # (turned the way it heads: the picture points along x)
            c, s = cos(dot[5]) * h, sin(dot[5]) * h
            ax, ay, bx, by = x - c + s, y - s - c, x + c + s, y + s - c
            cx, cy, ex, ey = x - c - s, y - s + c, x + c - s, y + s + c
            put((ax, ay, u0, v0, bx, by, u1, v0, cx, cy, u0, v1, cx, cy, u0, v1, bx, by, u1, v0, ex, ey, u1, v1))
    return buf


GROUPS = 6                          # the overlay's groups: bars, boxes, dots, words, moving dots, tags


def _plain_words(words: list) -> list:
    """Words without their anchors (as the text nodes take them)."""
    return [w[:6] if len(w) > 6 else w for w in words] if any(len(w) > 6 for w in words) else words


def _plain_polys(polys: list) -> list:
    """Lines without their points' anchors: a line given a fourth item, True, may have points (x, y, ax, ay), each
    (x, y) held at (ax, ay) while zooming (a label's leader). Only those are looked through: a network's trains'
    tails have thousands of points, every frame."""
    if not any(len(p) > 3 for p in polys):
        return polys
    return [([(pt[0], pt[1]) for pt in p[0]], p[1], p[2]) if len(p) > 3 else p for p in polys]


def words_moved(words: Sequence[Any], k: float, tx: float, ty: float) -> list:
    """Words written in screen pixels of one view, for a view zoomed by k and moved by (tx, ty) from it: each moved
    with its anchor (its point on the map), at its own size, its anchor kept (moved too)."""
    out = []
    for w in words:
        ax, ay = (w[6], w[7]) if len(w) > 7 else (w[0], w[1])
        ox, oy = (k - 1.0) * ax + tx, (k - 1.0) * ay + ty
        if len(w) > 7:
            out.append((w[0] + ox, w[1] + oy, *w[2:6], ax + ox, ay + oy, *w[8:]))
        else:
            out.append((w[0] + ox, w[1] + oy, *w[2:]))
    return out


def _placed_for(items: Tuple[list, ...], k: float, tx: float, ty: float) -> Tuple[list, ...]:
    """The overlay's items (screen pixels of one view) placed for a view zoomed by k and moved by (tx, ty) from it:
    lines' points with the map (their widths kept), and each dot, box and word moved with its point (a box's
    centre or its anchor, a word's anchor) at its own size. A point, box or word given an anchor (a train's label,
    its leader) keeps its offset from that point in pixels."""
    polys, boxes, dots, words, moving, tags = items
    p = [([(k * x + tx, k * y + ty) for x, y in poly[0]], poly[1], poly[2]) if len(poly) < 4 else
         ([(k * pt[0] + tx, k * pt[1] + ty) if len(pt) < 4 else
           (pt[0] + (k - 1.0) * pt[2] + tx, pt[1] + (k - 1.0) * pt[3] + ty) for pt in poly[0]], poly[1], poly[2])
         for poly in polys]
    b = []
    for x0, y0, x1, y1, *rest in boxes:
        ax, ay = (rest[3], rest[4]) if len(rest) > 4 else ((x0 + x1) / 2, (y0 + y1) / 2)
        ox, oy = (k - 1.0) * ax + tx, (k - 1.0) * ay + ty
        b.append((x0 + ox, y0 + oy, x1 + ox, y1 + oy, *rest))

    def at(ds: list) -> list:
        return [(k * d[0] + tx, k * d[1] + ty, *d[2:]) for d in ds]

    def said(ws: list) -> list:
        out = []
        for w in ws:
            ax, ay = (w[6], w[7]) if len(w) > 7 else (w[0], w[1])
            ox, oy = (k - 1.0) * ax + tx, (k - 1.0) * ay + ty
            out.append((w[0] + ox, w[1] + oy, w[2], w[3], w[4], w[5]))
        return out
    return p, b, at(dots), said(words), at(moving), said(tags)


class OverlayLayer(QQuickItem):
    """What moves with the time shown, drawn in screen pixels over the map: bars, label boxes, dots and words, in
    the order given (bars, then boxes and dots, then words), and over them dots and labels that move every frame
    (Live's real trains and their headcodes: `moving` and `tags`). set_items() replaces them all.

    Only the groups that changed are made again: a Live glide moves its trains and their labels alone. A tag (a
    moving label) keeps its own laid-out text node, which is only moved (a transform), not laid out again.

    Its nodes are kept from frame to frame: a colour's mesh is refilled in place (its geometry is only made larger
    when it must be), a text node is cleared and refilled from laid-out words kept by text and font, and a frame
    whose items are the same as the last one's draws nothing new. A new node is made only for a colour or a size of
    words not drawn before."""

    LAYOUTS_KEPT = 4000                 # laid-out words kept for the next frames (forgotten all at once past this)

    def __init__(self, parent: Optional[QQuickItem] = None) -> None:
        super().__init__(parent)
        self.setFlag(QQuickItem.Flag.ItemHasContents, True)
        self._items: Tuple[list, ...] = ([], [], [], [], [], [])
        self._source: Tuple[list, ...] = self._items             # as given (words with their anchors)
        self._given: Tuple[Any, ...] = (None,) * GROUPS         # the lists themselves as given (the same list given
        #                                                          again is taken to be unchanged: not compared)
        self._replaced = False                                   # _items placed for a zoom under way (follow)
        self._changed = True
        self._dirty = set(range(GROUPS))                         # which groups changed (bars, boxes, dots, words,
        self._groups: List[QSGNode] = []                         # moving dots, tags; drawn in that order)
        self._tags: Dict[Tuple[Any, ...], Tuple[QSGTransformNode, Any]] = {}    # a tag's node and its text node
        self._meshes: List[Dict[Any, QSGGeometryNode]] = [{}, {}, {}]      # by colour ((layer, colour): boxes)
        self._texts: Dict[Tuple[RGB, bool, int], QSGTextNode] = {}
        self._layouts: Dict[Tuple[str, bool, int, str], Tuple[QTextLayout, float, float]] = {}
        self._keep: list = []
        self._parts: Dict[int, list] = {}
        self._shown: List[List[QSGNode]] = [[] for _ in range(GROUPS)]
        self.family = ""
        self.nodes_made = 0                                      # (for the tests: nodes made since the start)
        self.drawn_at: Optional[Tuple[float, float, float]] = None   # the view (scale, dx, dy) the items were made for
        self.matrix = QMatrix4x4()                               # from that view to the view now (follow())
        self.sprites = Sprites()                                 # the dots' pictures (one texture: _sprite_texture)
        self._texture: Any = None                                # ... the texture made from them, and its material
        self._sprite_material: Any = None
        self._sprite_nodes: Dict[int, List[QSGGeometryNode]] = {2: [], 4: []}   # ... the dots' meshes by group
        self._old_textures: list = []                            # textures replaced, deleted at the next frame
        self._watched: Any = None                                # the window whose scene graph's end frees them
        self._ending: Any = None

    def _release(self) -> None:
        """The scene graph is ending (the window closes or loses its graphics): the dots' textures go now, while
        the graphics they belong to are still there; they are made again if it starts again."""
        for texture in [getattr(self, "_texture", None)] + list(getattr(self, "_old_textures", ())):
            if texture is not None and shiboken6.isValid(texture):
                shiboken6.delete(texture)
        self._texture, self._old_textures = None, []
        if getattr(self, "_sprite_material", None) is not None:
            self._sprite_material = None
            self._groups = []                            # (the nodes are made again with the next texture)
        if hasattr(self, "sprites"):
            self.sprites.reset(0.0)

    def releaseResources(self) -> None:    # noqa: N802 (Qt's name)
        self._release()

    def _watch(self, win: QQuickWindow) -> None:
        if win is self._watched:
            return
        import weakref
        me = weakref.ref(self)

        def ending() -> None:
            layer = me()
            if layer is not None:
                layer._release()
        win.sceneGraphInvalidated.connect(ending, Qt.ConnectionType.DirectConnection)
        self._watched, self._ending = win, ending

    def _sprite_texture(self, win: QQuickWindow) -> Any:
        """The dots' material, its texture made again from the atlas when a new kind of dot was drawn into it."""
        if self.sprites.changed and self.sprites.image is not None:
            texture = win.createTextureFromImage(self.sprites.image,
                                                 QQuickWindow.CreateTextureOption.TextureHasAlphaChannel)
            texture.setFiltering(QSGTexture.Filtering.Linear)
            if self._texture is not None:
                self._old_textures.append(self._texture)    # (deleted at the next frame: this one may still use it)
            self._texture = texture
            self.sprites.changed = False
            if self._sprite_material is None:
                self._sprite_material = QSGTextureMaterial()
                self._sprite_material.setFlag(QSGMaterial.Flag.Blending, True)
            self._sprite_material.setTexture(texture)
            self._sprite_material.setFiltering(QSGTexture.Filtering.Linear)
            for nodes in self._sprite_nodes.values():
                for node in nodes:
                    node.markDirty(QSGNode.DirtyStateBit.DirtyMaterial)
        return self._sprite_material

    def _dots(self, win: QQuickWindow, dots: Sequence[Dot], group: int, keys: List[SpriteKey]) -> List[QSGNode]:
        """A group's dots' meshes, refilled in place (a node is made only when there are more dots than ever
        before); keys: their kinds, already in the atlas (sprites_for)."""
        points = sprite_points(dots, self.sprites, keys)
        material = self._sprite_texture(win)
        if material is None:
            return []
        step = MESH_MOST * 4                              # (x, y, u, v a corner)
        pieces = [points[i:i + step] for i in range(0, len(points), step)]
        nodes = self._sprite_nodes[group]
        while len(nodes) < len(pieces):
            node = QSGGeometryNode()
            geometry = QSGGeometry(_Keep.textured, 0)
            geometry.setDrawingMode(QSGGeometry.DrawingMode.DrawTriangles)
            node.setGeometry(geometry)
            node.setMaterial(material)
            self._parts[id(node)] = [geometry, node]
            nodes.append(node)
            self.nodes_made += 1
        for node, piece in zip(nodes, pieces):
            geometry = node.geometry()
            count = len(piece) // 4
            if geometry.vertexCount() != count:
                geometry.allocate(count)
            if count:
                ctypes.memmove(int(geometry.vertexData()), piece.buffer_info()[0], count * 16)
            node.markDirty(QSGNode.DirtyStateBit.DirtyGeometry)
        return list(nodes[:len(pieces)])

    def set_items(self, polys: Sequence[Poly], boxes: Sequence[Box], dots: Sequence[Dot],
                  words: Sequence[Words], view: Optional[Tuple[float, float, float]] = None,
                  moving: Sequence[Dot] = (), tags: Sequence[Words] = ()) -> None:
        """The items, in screen pixels of `view` (the map's view now when not given); moving and tags are drawn
        over the rest (the class's note)."""
        if view is None:
            parent = self.parentItem()
            view = (parent.scale_, parent.dx, parent.dy) if isinstance(parent, MapView) else None
        self.drawn_at = view
        moved = not self.matrix.isIdentity()
        self.matrix = QMatrix4x4()
        given = (polys, boxes, dots, words, moving, tags)
        same = [given[n] is self._given[n] for n in range(GROUPS)]       # (a glide's frame gives the map's lines,
        items = tuple(self._source[n] if same[n] else list(given[n]) for n in range(GROUPS))   # dots and words
        self._given = given                                              # again: thousands, not compared)
        replaced, self._replaced = self._replaced, False
        changed = {n for n in range(GROUPS) if not same[n] and items[n] != self._source[n]}
        if replaced:                                     # (placed for a zoom under way: all placed as given again)
            changed = set(range(GROUPS))
        if not changed:
            if moved:
                self.update()
            return
        self._source = items
        plain = list(self._items) if not replaced else [[]] * GROUPS
        for n in changed:                                # (only those changed made plain again)
            plain[n] = _plain_polys(items[n]) if n == 0 else _plain_words(items[n]) if n in (3, 5) else items[n]
        self._items = tuple(plain)
        self._dirty |= changed                           # (only those made again: a Live glide moves the dots alone)
        self._changed = True
        self.update()

    def follow(self, scale: float, dx: float, dy: float) -> None:
        """The view has moved since the items were made, until the map stops and they are drawn afresh. Only moved:
        carried by the GPU (a transform, nothing made again). Zoomed: each item placed where its point now is at
        its own size (words, dots and boxes are pixels on the screen: scaled with the map they grew and shrank, and
        jumped back when it stopped). A screen point p of the old view is at (s / s0) (p - d0) + d now."""
        if self.drawn_at is None:
            return
        s0, dx0, dy0 = self.drawn_at
        if s0 <= 0:
            return
        k = scale / s0
        if abs(k - 1.0) <= 1e-9:
            if self._replaced:                           # (zoomed back to where it was drawn: as drawn)
                self._replaced = False
                src = self._source
                self._items = (_plain_polys(src[0]), src[1], src[2], _plain_words(src[3]), src[4],
                               _plain_words(src[5]))
                self._dirty |= set(range(GROUPS))
                self._changed = True
            m = QMatrix4x4()
            m.translate(dx - dx0, dy - dy0)
            self.matrix = m
            self.update()
            return
        self._items = _placed_for(self._source, k, dx - k * dx0, dy - k * dy0)
        self._replaced = True
        self.matrix = QMatrix4x4()
        self._dirty |= {n for n in range(GROUPS) if self._source[n]} | {n for n in range(GROUPS) if self._shown[n]}
        self._changed = True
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
            self._groups = [QSGNode() for _ in range(GROUPS)]
            self._keep.extend(self._groups)
            for g in self._groups:
                root.appendChildNode(g)
            self._meshes, self._texts, self._parts = [{}, {}, {}], {}, {}
            self._shown = [[] for _ in range(GROUPS)]
            self._tags = {}
            self._sprite_nodes, self._sprite_material = {2: [], 4: []}, None
            if self._texture is not None:
                self._old_textures.append(self._texture)
                self._texture = None
            self.sprites.changed = self.sprites.image is not None
            self._changed = True
            self._dirty = set(range(GROUPS))
        else:
            root = old
        root.setMatrix(self.matrix)
        window = self.window()
        if window is not None:
            self._watch(window)
        for texture in self._old_textures:               # (off the graph since the last frame: deleted now)
            if shiboken6.isValid(texture):
                shiboken6.delete(texture)
        self._old_textures = []
        if not self._changed:
            return root
        self._changed = False
        dirty, self._dirty = self._dirty, set()
        polys, boxes, dots, words, moving, tags = self._items
        meshes: List[Dict[Any, array.array]] = [quads(_poly_lines(polys)) if 0 in dirty else {},
                                                _box_points(boxes) if 1 in dirty else {}]
        step = MESH_MOST * 2
        for group in (0, 1):
            if group not in dirty:
                continue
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
        if window is not None and (2 in dirty or 4 in dirty):
            dpr = window.effectiveDevicePixelRatio() or 1.0
            if self.sprites.dpr != dpr:
                self.sprites.reset(dpr)
                dirty |= {2, 4}
            keys = {2: sprite_keys(dots) if 2 in dirty else [], 4: sprite_keys(moving) if 4 in dirty else []}
            if sprites_for(keys[2] + keys[4], self.sprites) and dirty & {2, 4} != {2, 4}:
                dirty |= {2, 4}                          # (the atlas started again: both groups placed anew)
                keys = {2: sprite_keys(dots), 4: sprite_keys(moving)}
                sprites_for(keys[2] + keys[4], self.sprites)
            for group, those in ((2, dots), (4, moving)):
                if group in dirty:
                    dot_nodes = self._dots(window, those, group, keys[group]) if those else []
                    self._order(self._groups[group], dot_nodes, self._shown[group])
                    self._shown[group] = dot_nodes
        if 5 in dirty and window is not None:
            self._place_tags(window, tags)
        if 3 not in dirty:
            return root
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

    def _place_tags(self, window: QQuickWindow, tags: Sequence[Words]) -> None:
        """The moving labels: each one's text node made once (by text, colour, weight and size, and which copy of
        it), then only moved; those gone are freed."""
        wanted: List[QSGNode] = []
        seen: Dict[Tuple[Any, ...], int] = {}
        keep: Dict[Tuple[Any, ...], Tuple[QSGTransformNode, Any]] = {}
        for x, y, text, px, colour, bold in tags:
            base = (text, colour, bold, px, self.family)
            n = seen[base] = seen.get(base, -1) + 1
            key = base + (n,)
            got = self._tags.pop(key, None)
            if got is None:
                holder = QSGTransformNode()
                node = window.createTextNode()
                node.setColor(QColor(*colour))
                font = QFont(self.family) if self.family else QFont()
                font.setPixelSize(max(px, 1))
                font.setBold(bold)
                layout, width, height = self._layout(text, font, bold, px)
                node.addTextLayout(QPointF(-width / 2, -height / 2), layout)
                holder.appendChildNode(node)
                got = (holder, node)
                self.nodes_made += 1
            keep[key] = got
            m = QMatrix4x4()
            m.translate(x, y)
            got[0].setMatrix(m)
            wanted.append(got[0])
        for holder, node in self._tags.values():            # (labels no longer shown)
            self._groups[5].removeChildNode(holder)
            holder.removeChildNode(node)
            _free(node)
        self._tags = keep
        self._shown[5] = [n for n in self._shown[5] if any(n is h for h, _t in keep.values())]
        self._order(self._groups[5], wanted, self._shown[5])
        self._shown[5] = wanted


GRAB_MS = 5000                      # the longest a picture of the map is waited for


def grab_scene(quick: QQuickWindow, timeout_ms: int = GRAB_MS) -> QImage:
    """A picture of a Qt Quick window's scene, at its pixels on the screen (a null image if none came in time).
    Made by the scene graph's own render loop (QQuickItem.grabToImage), waited for with an event loop of its own:
    QQuickWindow.grabWindow waits for the render thread while holding Python's lock, which the render thread needs
    to update the map's items (they are Python), so it never returned while the map had something new to draw
    (Live's trains gliding, the map playing)."""
    from PySide6.QtCore import QEventLoop, QSize, QTimer
    item = quick.contentItem()
    dpr = quick.effectiveDevicePixelRatio() or 1.0
    if not quick.isExposed() or item.width() < 1 or item.height() < 1:
        return quick.grabWindow()                    # (not on the screen: no render thread draws it)
    result: Any = item.grabToImage(QSize(max(1, round(item.width() * dpr)), max(1, round(item.height() * dpr))))
    if result is None:
        return QImage()
    done: List[bool] = []
    loop = QEventLoop()

    def ready() -> None:
        done.append(True)
        loop.quit()
    result.ready.connect(ready)
    QTimer.singleShot(timeout_ms, loop.quit)
    if not done:
        loop.exec()
    image = result.image() if done else QImage()
    if not image.isNull():
        image.setDevicePixelRatio(dpr)
    return image
