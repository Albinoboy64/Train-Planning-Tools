"""The background map under the network (rstools.network.basemap): the part in view painted by Qt's painter into a
picture each time the map settles, laid under the tracks (MapView.backdrop) and scaled by the graphics card while
the map moves. Its colours follow the light or dark theme; it is off in high contrast."""
from __future__ import annotations

from typing import Dict, List, Tuple

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QBrush, QColor, QImage, QPainter, QPainterPath, QPen, QTransform

LIGHT = {"sea": "#DCE6EE", "land": "#F6F4EF", "urban": "#E9E4DA", "parks": "#E6EDDD", "water": "#C9D9E6",
         "rivers": "#B3CADF", "primary": "#DCD2C0", "motorways": "#CDB78F"}
DARK = {"sea": "#15181C", "land": "#212429", "urban": "#2A2D33", "parks": "#222924", "water": "#1A2631",
        "rivers": "#24384C", "primary": "#383B42", "motorways": "#4E4A43"}
AREAS = ("land", "parks", "urban", "water")
LINES = (("rivers", 0.9, 0.3), ("primary", 1.0, 0.5), ("motorways", 1.6, 0.15))   # (layer, pixel width, from zoom)
NAME_FROM = (0.0, 0.0, 0.6, 4.0, 3.0)  # pixels per 100 m: each kind of name shown from here (capital to village)
MARGIN = 0.25                       # the picture covers this much of the view more on every side


def colours_for(background: str) -> Dict[str, str]:
    return DARK if QColor(background).lightnessF() < 0.5 else LIGHT


class Background:
    """The background's shapes as painter paths in the network's units (made once for a grid origin)."""

    def __init__(self, data: dict, north: float, unit: float = 100.0) -> None:
        self.north, self.unit = north, unit
        self.paths: Dict[str, QPainterPath] = {}
        for layer in AREAS + tuple(name for name, _w, _z in LINES):
            path = QPainterPath()
            path.setFillRule(Qt.FillRule.OddEvenFill)       # (a lake inside land is a hole in it)
            closed = layer in AREAS
            for shape in data.get(layer, []):
                for ring in shape:
                    if len(ring) < 2:
                        continue
                    path.moveTo(self._to(ring[0]))
                    for p in ring[1:]:
                        path.lineTo(self._to(p))
                    if closed:
                        path.closeSubpath()
            self.paths[layer] = path
        self.names: List[Tuple[float, float, int, str]] = [
            (e / unit, (north - n) / unit, kind, name) for e, n, kind, name in data.get("names", [])]

    def _to(self, p: Tuple[float, float]) -> QPointF:
        return QPointF(p[0] / self.unit, (self.north - p[1]) / self.unit)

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
        for layer in AREAS:
            p.setBrush(QBrush(QColor(colours[layer])))
            p.drawPath(self.paths[layer])
        p.setBrush(Qt.BrushStyle.NoBrush)
        for layer, width, least in LINES:
            if scale < least:
                continue
            pen = QPen(QColor(colours[layer]), width * (1.6 if scale >= 8 else 1.0))
            pen.setCosmetic(True)                            # (pixels wide on screen at any zoom)
            p.setPen(pen)
            p.drawPath(self.paths[layer])
        p.end()
        return image

    def names_in(self, box: Tuple[float, float, float, float], scale: float) -> List[Tuple[float, float, int, str]]:
        """The place names in the box that are shown at this zoom, the largest places first."""
        x0, y0, x1, y1 = box
        return [n for n in self.names if x0 <= n[0] <= x1 and y0 <= n[1] <= y1 and scale >= NAME_FROM[n[2]]]


def around(view: Tuple[float, float, float, float]) -> Tuple[float, float, float, float]:
    x0, y0, x1, y1 = view
    dx, dy = (x1 - x0) * MARGIN, (y1 - y0) * MARGIN
    return x0 - dx, y0 - dy, x1 + dx, y1 + dy


def rect_of(box: Tuple[float, float, float, float]) -> QRectF:
    return QRectF(box[0], box[1], box[2] - box[0], box[3] - box[1])


__all__ = ["Background", "around", "colours_for", "rect_of"]
