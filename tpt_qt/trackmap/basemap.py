"""The background map under the network (rstools.network.basemap): the part in view painted by Qt's painter into a
picture each time the map settles, laid under the tracks (MapView.backdrop) and scaled by the graphics card while
the map moves. Its colours follow the light or dark theme; it is off in high contrast."""
from __future__ import annotations

from typing import Callable, Dict, List, Tuple

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QBrush, QColor, QImage, QPainter, QPainterPath, QPen, QTransform

LIGHT = {"sea": "#DCE6EE", "land": "#F6F4EF", "urban": "#E9E4DA", "parks": "#E6EDDD", "water": "#C9D9E6",
         "rivers": "#B3CADF", "primary": "#DCD2C0", "motorways": "#CDB78F"}
DARK = {"sea": "#15181C", "land": "#212429", "urban": "#2A2D33", "parks": "#222924", "water": "#1A2631",
        "rivers": "#24384C", "primary": "#383B42", "motorways": "#4E4A43"}
AREAS = ("land", "parks", "urban", "water")
LINES = (("rivers", 0.9, 0.3), ("primary", 1.0, 0.5), ("motorways", 1.6, 0.15))   # (layer, pixel width, from zoom)
NAME_FROM = (0.0, 0.0, 0.6, 4.0, 3.0)  # pixels per 100 m: each kind of name shown from here (capital to village)
CHUNK = 200.0                       # network units (20 km): shapes are painted in chunks of about this size
MARGIN = 0.25                       # the picture covers this much of the view more on every side


def colours_for(background: str) -> Dict[str, str]:
    return DARK if QColor(background).lightnessF() < 0.5 else LIGHT


class Stopped(Exception):
    """The background's shapes were not finished: the view they were for has gone."""


class Background:
    """The background's shapes as painter paths in the network's units (made once for a grid origin), each layer in
    chunks of nearby shapes with their bounds: only the chunks in view are painted, and each in a short call, so
    the window's thread is never kept waiting long by the painter thread (Qt's painter holds Python's lock while it
    draws one path: a whole layer of Great Britain held it for a quarter of a second)."""

    def __init__(self, data: dict, north: float, unit: float = 100.0, stop: Callable[[], bool] = lambda: False
                 ) -> None:
        """`stop()` is asked as the shapes are made (about 2 s of work): True (the view has gone) raises Stopped."""
        self.north, self.unit = north, unit
        self.chunks: Dict[str, List[Tuple[QRectF, QPainterPath]]] = {}
        for layer in AREAS + tuple(name for name, _w, _z in LINES):
            closed = layer in AREAS
            cells: Dict[Tuple[int, int], List[Tuple[list, Tuple[float, float, float, float]]]] = {}
            for n, shape in enumerate(data.get(layer, [])):
                if n % 500 == 0 and stop():
                    raise Stopped()
                rings = [[self._xy(p) for p in ring] for ring in shape if len(ring) >= 2]
                if not rings:
                    continue
                if closed:                                   # (the outer ring one way round, its holes the other)
                    rings = [r if (_area(r) >= 0) == (k == 0) else r[::-1] for k, r in enumerate(rings)]
                xs = [x for ring in rings for x, _y in ring]
                ys = [y for ring in rings for _x, y in ring]
                x0, y0, x1, y1 = min(xs), min(ys), max(xs), max(ys)
                big = max(x1 - x0, y1 - y0) > CHUNK          # (a large shape is a chunk of its own)
                key = (id(shape), 0) if big else (int((x0 + x1) / 2 // CHUNK), int((y0 + y1) / 2 // CHUNK))
                cells.setdefault(key, []).append((rings, (x0, y0, x1, y1)))
            out: List[Tuple[QRectF, QPainterPath]] = []
            for shapes in cells.values():
                if stop():
                    raise Stopped()
                path = QPainterPath()
                path.setFillRule(Qt.FillRule.WindingFill)   # (a hole is a hole in its own shape; where two shapes
                #                                             overlap, both are filled)
                for rings, _box in shapes:
                    for ring in rings:
                        path.moveTo(QPointF(*ring[0]))
                        for x, y in ring[1:]:
                            path.lineTo(QPointF(x, y))
                        if closed:
                            path.closeSubpath()
                bx0 = min(b[0] for _r, b in shapes)
                by0 = min(b[1] for _r, b in shapes)
                bx1 = max(b[2] for _r, b in shapes)
                by1 = max(b[3] for _r, b in shapes)
                out.append((QRectF(bx0, by0, bx1 - bx0, by1 - by0), path))
            self.chunks[layer] = out
        self.names: List[Tuple[float, float, int, str]] = [
            (e / unit, (north - n) / unit, kind, name) for e, n, kind, name in data.get("names", [])]

    def _xy(self, p: Tuple[float, float]) -> Tuple[float, float]:
        return p[0] / self.unit, (self.north - p[1]) / self.unit

    def render(self, box: Tuple[float, float, float, float], size: Tuple[int, int], scale: float,
               colours: Dict[str, str]) -> QImage:
        """The background of the box (network units) as a picture `size` pixels big; `scale` is the view's pixels
        per unit (line widths and what is shown depend on it)."""
        w, h = max(int(size[0]), 1), max(int(size[1]), 1)
        image = QImage(w, h, QImage.Format.Format_RGB32)
        image.fill(QColor(colours["sea"]))
        p = QPainter(image)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        x0, y0, x1, y1 = box
        sx, sy = w / max(x1 - x0, 1e-9), h / max(y1 - y0, 1e-9)
        p.setTransform(QTransform(sx, 0, 0, sy, -x0 * sx, -y0 * sy))
        p.setPen(Qt.PenStyle.NoPen)
        seen = rect_of(box).adjusted(-1, -1, 1, 1)           # (a line's width past the edge)
        for layer in AREAS:
            p.setBrush(QBrush(QColor(colours[layer])))
            for bounds, path in self.chunks[layer]:
                if bounds.intersects(seen):
                    p.drawPath(path)
        p.setBrush(Qt.BrushStyle.NoBrush)
        for layer, width, least in LINES:
            if scale < least:
                continue
            pen = QPen(QColor(colours[layer]), width * (1.6 if scale >= 8 else 1.0))
            pen.setCosmetic(True)                            # (pixels wide on screen at any zoom)
            p.setPen(pen)
            for bounds, path in self.chunks[layer]:
                if bounds.intersects(seen):
                    p.drawPath(path)
        p.end()
        return image


def _area(ring: List[Tuple[float, float]]) -> float:
    """Twice a ring's area, positive one way round and negative the other."""
    return sum(x1 * y2 - x2 * y1 for (x1, y1), (x2, y2) in zip(ring, ring[1:] + ring[:1]))


def around(view: Tuple[float, float, float, float]) -> Tuple[float, float, float, float]:
    x0, y0, x1, y1 = view
    dx, dy = (x1 - x0) * MARGIN, (y1 - y0) * MARGIN
    return x0 - dx, y0 - dy, x1 + dx, y1 + dy


def rect_of(box: Tuple[float, float, float, float]) -> QRectF:
    return QRectF(box[0], box[1], box[2] - box[0], box[3] - box[1])


__all__ = ["Background", "around", "colours_for", "rect_of"]
