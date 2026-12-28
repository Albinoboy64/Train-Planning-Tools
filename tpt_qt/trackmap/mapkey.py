"""The track map's key, drawn: MapKey is the key in the network view's top left corner, and sheet() puts a title over
an exported or printed map and its key under it. What the key says is made in rstools.trackmap.mapkey."""
from __future__ import annotations

from typing import Dict, List, Optional, Sequence, Tuple

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFontMetricsF, QImage, QPainter, QPen
from PySide6.QtQuick import QQuickItem, QQuickPaintedItem

from rstools.trackmap.mapkey import DASH, DISC, RAMP, RING, Section
from tpt_qt.trackmap.hud import MARGIN, ROUND, _font

PX = 11                          # the key's text, in pixels
SWATCH = 22                      # the width of an entry's mark
SPACE = 6                        # between a mark and its words
PAD = 9                          # inside the key's edge
APART = 18                       # between columns, and between sections set side by side
HEAD = 24                        # the height of its heading, which a click opens and closes
SHARE = 0.45                     # the key opens by itself only where it takes up to this much of the map's width


def _line(px: float) -> float:
    return QFontMetricsF(_font(px)).height() + 0.25 * px


def _size(section: Section, px: float) -> Tuple[float, float]:
    """A section's width and height at a text size."""
    k = px / PX
    bold, plain = QFontMetricsF(_font(px, True)), QFontMetricsF(_font(px))
    wide = max([bold.horizontalAdvance(section.title)]
               + [(SWATCH + SPACE) * k + plain.horizontalAdvance(e.text) for e in section.entries])
    return wide + 1, _line(px) * (1 + len(section.entries))


def _paint_section(p: QPainter, section: Section, x: float, y: float, px: float, ink: QColor, back: QColor) -> None:
    k, high, wide = px / PX, _line(px), _size(section, px)[0]
    left = int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
    p.setPen(ink)
    p.setFont(_font(px, True))
    p.drawText(QRectF(x, y, wide + 2, high), left, section.title)
    swatch = SWATCH * k
    for e in section.entries:
        y += high
        mid = QPointF(x + swatch / 2, y + high / 2)
        colour = QColor(e.colours[0])
        if e.mark in (DISC, RING):
            p.setPen(QPen(colour, max(e.width, 1.0) * k) if e.mark == RING else Qt.PenStyle.NoPen)
            p.setBrush(back if e.mark == RING else colour)
            p.drawEllipse(mid, 4 * k, 4 * k)
        elif e.mark == RAMP:
            step = swatch / len(e.colours)
            for i, c in enumerate(e.colours):
                p.fillRect(QRectF(x + i * step, mid.y() - 3 * k, step, 6 * k), QColor(c))
        else:
            pen = QPen(colour, e.width * k, Qt.PenStyle.SolidLine, Qt.PenCapStyle.FlatCap)
            if e.mark == DASH:
                pen.setDashPattern([1.5, 1.0])                   # (in pen widths: three dashes in the mark)
            p.setPen(pen)
            p.drawLine(QPointF(x, mid.y()), QPointF(x + swatch, mid.y()))
        p.setPen(ink)
        p.setFont(_font(px))
        p.drawText(QRectF(x + swatch + SPACE * k, y, wide, high), left, e.text)


def columns(sections: Sequence[Section], height: float, px: float = PX) -> Tuple[List[Tuple[Section, float, float]],
                                                                                 float, float]:
    """The sections one under another, a new column begun where the next would pass `height`: each with its place,
    then the width and height they take."""
    placed: List[Tuple[Section, float, float]] = []
    gap = 0.5 * _line(px)
    x = y = column = low = 0.0
    for s in sections:
        w, h = _size(s, px)
        if y and y + h > height:
            x, y, column = x + column + APART * px / PX, 0.0, 0.0
        placed.append((s, x, y))
        column, low = max(column, w), max(low, y + h)
        y += h + gap
    return placed, x + column, low


def rows(sections: Sequence[Section], width: float, px: float = PX) -> Tuple[List[Tuple[Section, float, float]], float]:
    """The sections side by side, a new row begun where the next would pass `width`: each with its place, then the
    height they take."""
    placed: List[Tuple[Section, float, float]] = []
    x = y = high = 0.0
    for s in sections:
        w, h = _size(s, px)
        if x and x + w > width:
            x, y, high = 0.0, y + high + 0.5 * _line(px), 0.0
        placed.append((s, x, y))
        x, high = x + w + APART * px / PX, max(high, h)
    return placed, y + high


class MapKey(QQuickPaintedItem):
    """The key in the map's top left corner: a heading, which a click opens and closes, over the sections given to
    set_sections. Hidden while nothing on the map needs a key (or `wanted` is off, Show's tick). It opens by itself
    where the map has room for it; once clicked, it stays as the reader left it."""

    def __init__(self, parent: QQuickItem) -> None:
        super().__init__(parent)
        self.sections: List[Section] = []
        self.colours: Dict[str, str] = {}
        self.wanted = True
        self.asked: Optional[bool] = None            # opened or closed by a click (None: by the room there is)
        self.is_open = False
        self._placed: List[Tuple[Section, float, float]] = []
        self.setAcceptedMouseButtons(Qt.MouseButton.LeftButton)
        self.setAntialiasing(True)
        self.setVisible(False)

    def set_sections(self, sections: Sequence[Section], colours: Dict[str, str]) -> None:
        self.sections, self.colours = list(sections), dict(colours)
        self.place()
        self.update()

    def set_wanted(self, on: bool) -> None:
        self.wanted = on
        self.place()

    def place(self) -> None:
        parent = self.parentItem()
        if parent is None:
            return
        head = QFontMetricsF(_font(PX, True)).horizontalAdvance("Key") + 2 * PAD + 18
        room = parent.height() - 2 * MARGIN - HEAD - PAD
        self._placed, wide, high = columns(self.sections, max(room - 30, 1.0))       # (30: the credit under it)
        fits = wide + 2 * PAD <= SHARE * parent.width() and high <= room
        self.is_open = fits if self.asked is None else self.asked
        w, h = (max(wide + 2 * PAD, head), HEAD + high + PAD) if self.is_open else (head, HEAD)
        self.setSize(QRectF(0, 0, w, h).size())
        self.setPosition(QPointF(MARGIN, MARGIN))
        self.setVisible(self.wanted and bool(self.sections) and parent.width() >= head + 2 * MARGIN
                        and parent.height() >= HEAD + 2 * MARGIN)

    def paint(self, p: QPainter) -> None:
        c = self.colours
        if not c or not self.sections:
            return
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        card, ink = QColor(c.get("label", "#FFFFFF")), QColor(c.get("label_text", "#202020"))
        p.setPen(QPen(QColor(c.get("label_edge", "#A0A0A0")), 1))
        p.setBrush(card)
        p.drawRoundedRect(QRectF(0.5, 0.5, self.width() - 1, self.height() - 1), ROUND, ROUND)
        p.setPen(ink)
        p.setFont(_font(PX, True))
        p.drawText(QRectF(PAD, 0, self.width(), HEAD), int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter),
                   "Key")
        x, y = self.width() - PAD - 8, HEAD / 2                 # (the arrow: up to close it, down to open it)
        tip = -2.0 if self.is_open else 2.0
        p.setPen(QPen(ink, 1.4))
        p.drawPolyline([QPointF(x, y - tip), QPointF(x + 4, y + tip), QPointF(x + 8, y - tip)])
        if self.is_open:
            for section, sx, sy in self._placed:
                _paint_section(p, section, PAD + sx, HEAD + sy, PX, ink, card)

    def mousePressEvent(self, event) -> None:
        if event.position().y() <= HEAD:
            self.asked = not self.is_open
            self.place()
            self.update()
        event.accept()                                          # (a click on the key never reaches the map under it)


def sheet_size(image: QImage, sections: Sequence[Section], px: float) -> Tuple[float, float, float, float]:
    """An exported map's width and height with its title and key, then the title's height and the key's."""
    dpr = image.devicePixelRatio() or 1.0
    w, h = image.width() / dpr, image.height() / dpr
    k = px / PX
    title = 32.0 * k
    key = rows(sections, max(w - 2 * MARGIN * k, 1.0), px)[1] + 2 * PAD * k if sections else 0.0
    return w, title + h + key, title, key


def paint_sheet(p: QPainter, image: QImage, title: str, sections: Sequence[Section], colours: Dict[str, str],
                px: float = PX) -> None:
    """The title, the map under it and the key under that, from (0, 0) in the map's own pixels."""
    w, h, top, _key = sheet_size(image, sections, px)
    k = px / PX
    back, ink = QColor(colours.get("background", "#FFFFFF")), QColor(colours.get("label_text", "#202020"))
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
    p.fillRect(QRectF(0, 0, w, h), back)
    p.setPen(ink)
    p.setFont(_font(16 * k, True))
    p.drawText(QRectF(MARGIN * k, 0, w - 2 * MARGIN * k, top),
               int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter), title)
    dpr = image.devicePixelRatio() or 1.0
    high = image.height() / dpr
    p.drawImage(QRectF(0, top, w, high), image, QRectF(image.rect()))
    for section, x, y in rows(sections, max(w - 2 * MARGIN * k, 1.0), px)[0]:
        _paint_section(p, section, MARGIN * k + x, top + high + PAD * k + y, px, ink, back)


def sheet(image: QImage, title: str, sections: Sequence[Section], colours: Dict[str, str]) -> QImage:
    """The map with its title and key, as a picture at the map's own sharpness."""
    dpr = image.devicePixelRatio() or 1.0
    w, h, _top, _key = sheet_size(image, sections, PX)
    out = QImage(round(w * dpr), round(h * dpr), QImage.Format.Format_RGB32)
    out.setDevicePixelRatio(dpr)
    p = QPainter(out)
    paint_sheet(p, image, title, sections, colours)
    p.end()
    return out
