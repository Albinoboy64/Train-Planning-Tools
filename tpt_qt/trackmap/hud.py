"""What is drawn over the track map, inside its Qt Quick scene (a widget cannot sit over the map's window):

* MapCorner: in the bottom right corner, zoom in, zoom out and fit buttons beside an overview of the whole page, with
  the part in view outlined; a click or a drag on the overview moves the view there;
* HoverCard: the card beside the pointer over a train (what panel.card says about it);
* Credit: on the network view, the credit for the map data drawn, small, in the bottom left corner.

Both are QQuickPaintedItems: Qt keeps each as one texture and paints it again only when update() is called (the view
moved, the pointer went over another train), so an idle map does no work for them."""
from __future__ import annotations

from typing import Callable, Dict, List, Optional, Sequence, Tuple

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QImage, QPainter, QPainterPath, QPen
from PySide6.QtQuick import QQuickItem, QQuickPaintedItem

from rstools.trackmap import style
from tpt_qt import icons

MARGIN = 12                      # from the map's edges
BUTTON = 32                      # a zoom button's size
GAP = 6
OVERVIEW = (200, 130)            # the overview's largest size
ROUND = 8
LOW = 140                        # a map lower than this gives its hint longer, fewer lines


def _font(px: float, bold: bool = False) -> QFont:
    font = QFont("Segoe UI")
    font.setPixelSize(max(int(round(px)), 1))
    font.setBold(bold)
    return font


def overview_image(page, colours: Dict[str, str], size: Tuple[int, int] = OVERVIEW) -> QImage:
    """The whole page drawn small (its tracks, not its platforms), fitted in `size`."""
    from rstools.trackmap import raster
    w, h = size
    k = min(w / max(page.width, 1), h / max(page.height, 1))
    image = QImage(max(int(page.width * k), 1) + 1, max(int(page.height * k), 1) + 1, QImage.Format.Format_ARGB32)
    image.fill(QColor(colours["background"]))
    p = QPainter(image)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    for s in raster.strokes(page.tracks):
        if s.kind == "platform":
            continue
        p.setPen(QPen(QColor(colours.get(s.kind, "#777777")), 1))
        for a, b in zip(s.pts, s.pts[1:]):
            p.drawLine(QPointF(a[0] * k, a[1] * k), QPointF(b[0] * k, b[1] * k))
    p.end()
    return image


class MapCorner(QQuickPaintedItem):
    """Zoom in, zoom out and fit, and the overview, in the map's bottom right corner. `view_box()` gives the part of
    the page in view (page units) and `page_size()` the page's size; zoomIn, zoomOut, fitAll and centreOn(x, y in
    page units) ask the map to move."""

    zoomIn = Signal()
    zoomOut = Signal()
    fitAll = Signal()
    centreOn = Signal(float, float)
    hint = Signal(str)                       # the button under the pointer's tip ('' when it leaves them)

    BUTTONS = (("zoom_in", "Zoom in (+)"), ("zoom_out", "Zoom out (-)"), ("fit", "Fit the location in view (Home)"))

    def __init__(self, parent: QQuickItem, view_box: Callable[[], Tuple[float, float, float, float]],
                 page_size: Callable[[], Tuple[float, float]]) -> None:
        super().__init__(parent)
        self.tips = dict(self.BUTTONS)           # (the network view says what its own fit button shows)
        self.view_box, self.page_size = view_box, page_size
        self.image: Optional[QImage] = None
        self.k = 1.0
        self.colours: Dict[str, str] = {}
        self.show_overview = True
        self._hot = ""                        # the button under the pointer
        self._dragging = False
        self._flat = False                    # the buttons side by side, with no overview: a map too small for more
        self.setAcceptedMouseButtons(Qt.MouseButton.LeftButton)
        self.setAcceptHoverEvents(True)
        self.setAntialiasing(True)
        self.setVisible(False)

    # what it shows
    def set_page(self, page, colours: Dict[str, str]) -> None:
        self.colours = dict(colours)
        self.image = overview_image(page, colours) if page is not None else None
        if self.image is not None:
            self.k = self.image.width() / max(page.width, 1)
        self.place()
        self.update()

    def set_image(self, image: Optional[QImage], k: float, colours: Dict[str, str]) -> None:
        """An overview drawn elsewhere (the network's), `k` its pixels per unit of the map."""
        self.colours, self.image, self.k = dict(colours), image, k
        self.place()
        self.update()

    def set_colours(self, colours: Dict[str, str]) -> None:
        self.colours = dict(colours)
        self.update()

    def set_overview(self, on: bool) -> None:
        self.show_overview = on
        self.place()

    def _overview_size(self) -> Tuple[float, float]:
        if not self.show_overview or self.image is None or self._flat:
            return 0.0, 0.0
        return float(self.image.width()), float(self.image.height())

    def place(self) -> None:
        """Its size and place in the bottom right corner of the map: on a map too small for it, the buttons alone,
        side by side."""
        parent = self.parentItem()
        if parent is None:
            return
        flat, self._flat = self._flat, False
        ow, oh = self._overview_size()
        w = BUTTON + 2 * GAP + (ow + GAP if ow else 0)
        h = max(3 * BUTTON + 4 * GAP, oh + 2 * GAP)
        gap = float(MARGIN)
        if parent.width() <= w + 160 or parent.height() <= h + 80:
            self._flat = True
            w, h = 3 * BUTTON + 4 * GAP, BUTTON + 2 * GAP
            gap = min(gap, max((parent.height() - h) / 2, 0.0))
        self.setSize(QRectF(0, 0, w, h).size())
        self.setPosition(QPointF(parent.width() - w - gap, parent.height() - h - gap))
        self.setVisible(self.image is not None and parent.width() >= w and parent.height() >= h)
        if flat != self._flat:
            self.update()

    # where things are
    def _buttons(self) -> List[Tuple[str, QRectF]]:
        if self._flat:
            return [(name, QRectF(GAP + i * (BUTTON + GAP), GAP, BUTTON, BUTTON))
                    for i, (name, _tip) in enumerate(self.BUTTONS)]
        top = (self.height() - (3 * BUTTON + 2 * GAP)) / 2
        return [(name, QRectF(GAP, top + i * (BUTTON + GAP), BUTTON, BUTTON))
                for i, (name, _tip) in enumerate(self.BUTTONS)]

    def _overview_rect(self) -> QRectF:
        ow, oh = self._overview_size()
        return QRectF(BUTTON + 2 * GAP, (self.height() - oh) / 2, ow, oh)

    def tip(self, name: str) -> str:
        return self.tips.get(name, "")

    # drawing
    def paint(self, p: QPainter) -> None:
        c = self.colours
        if not c:
            return
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        card = QColor(c.get("label", "#FFFFFF"))
        edge = QColor(c.get("label_edge", "#A0A0A0"))
        ink = QColor(c.get("label_text", "#202020"))
        p.setPen(QPen(edge, 1))
        p.setBrush(card)
        p.drawRoundedRect(QRectF(0.5, 0.5, self.width() - 1, self.height() - 1), ROUND, ROUND)
        fam = icons.family()
        glyph = {"zoom_in": chr(0xE8A3), "zoom_out": chr(0xE71F), "fit": chr(0xE9A6)}
        text = {"zoom_in": "+", "zoom_out": "-", "fit": "[ ]"}
        for name, r in self._buttons():
            if name == self._hot:
                hot = QColor(ink)
                hot.setAlpha(28)
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(hot)
                p.drawRoundedRect(r, 6, 6)
            p.setPen(ink)
            if fam:
                font = QFont(fam)
                font.setPixelSize(16)
                p.setFont(font)
                p.drawText(r, Qt.AlignmentFlag.AlignCenter, glyph[name])
            else:
                p.setFont(_font(16, True))
                p.drawText(r, Qt.AlignmentFlag.AlignCenter, text[name])
        o = self._overview_rect()
        if self.image is not None and o.width() > 0:
            clip = QPainterPath()
            clip.addRoundedRect(o, 4, 4)
            p.save()
            p.setClipPath(clip)
            p.drawImage(o.topLeft(), self.image)
            x0, y0, x1, y1 = self.view_box()
            box = QRectF(o.left() + x0 * self.k, o.top() + y0 * self.k, (x1 - x0) * self.k, (y1 - y0) * self.k)
            if not box.contains(o.adjusted(3, 3, -3, -3)):     # (the whole page in view: nothing to outline)
                shown = box.intersected(o.adjusted(-2, -2, 2, 2))
                if shown.width() * shown.height() < 0.6 * o.width() * o.height():
                    fill = QColor(style.PICKED)                  # (most of the page in view: an outline alone,
                    fill.setAlpha(36)                            # not the whole picture tinted)
                    p.setBrush(fill)
                else:
                    p.setBrush(Qt.BrushStyle.NoBrush)
                p.setPen(QPen(QColor(style.PICKED), 1.5))
                p.drawRect(shown)
            p.restore()
            p.setPen(QPen(edge, 1))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRoundedRect(o, 4, 4)

    # the pointer
    def _button_at(self, pos: QPointF) -> str:
        return next((name for name, r in self._buttons() if r.contains(pos)), "")

    def _centre(self, pos: QPointF) -> None:
        o = self._overview_rect()
        x = min(max(pos.x(), o.left()), o.right()) - o.left()
        y = min(max(pos.y(), o.top()), o.bottom()) - o.top()
        self.centreOn.emit(x / self.k, y / self.k)

    def mousePressEvent(self, event) -> None:
        pos = event.position()
        name = self._button_at(pos)
        if name:
            {"zoom_in": self.zoomIn, "zoom_out": self.zoomOut, "fit": self.fitAll}[name].emit()
        elif self._overview_rect().contains(pos):
            self._dragging = True
            self._centre(pos)
        event.accept()

    def mouseMoveEvent(self, event) -> None:
        if self._dragging:
            self._centre(event.position())

    def mouseReleaseEvent(self, event) -> None:
        self._dragging = False

    def hoverMoveEvent(self, event) -> None:
        hot = self._button_at(event.position())
        if hot != self._hot:
            self._hot = hot
            self.hint.emit(self.tip(hot))
            self.update()

    def hoverLeaveEvent(self, event) -> None:
        if self._hot:
            self._hot = ""
            self.hint.emit("")
            self.update()


HINT = "hint"                    # a hover card row's kind: what a click or a right-click does, smaller and quieter
RIGHT_CLICK = ("Right-click for more", HINT)     # the card's last row where a right-click has a menu


def wrapped(text: str, width: float, advance: Callable[[str], float], most: int) -> List[str]:
    """The text on as many lines as it needs at that width (`advance` measures a piece of it), broken between
    words; `most` lines at the most, the last then ending '...'. A word wider than a line is left whole, for the
    caller to cut."""
    lines: List[str] = []
    for word in text.split():
        if lines and advance(f"{lines[-1]} {word}") <= width:
            lines[-1] = f"{lines[-1]} {word}"
        else:
            lines.append(word)
    if len(lines) > most:
        lines = lines[:most]
        while lines[-1] and advance(lines[-1] + "...") > width:
            lines[-1] = lines[-1][:-1].rstrip()
        lines[-1] += "..."
    return lines or [""]


class HoverCard(QQuickPaintedItem):
    """The card beside the pointer over a train: rows of (text, kind), kind 'title' (bold, larger), 'warn' (in the
    over-length colour), 'hint' (what a click or right-click does: smaller, in a quieter colour) or '' (a plain
    line). A row wider than the card goes on to more lines (5.0.72: it was cut short with '...'). Never takes the
    pointer: the map under it still gets it."""

    PAD = 10
    WIDTH_MAX = 320
    MOST_LINES = 6                            # of one row

    def __init__(self, parent: QQuickItem) -> None:
        super().__init__(parent)
        self.rows: List[Tuple[str, str]] = []
        self.lines: List[Tuple[str, str]] = []            # the rows as drawn: a long one on several lines
        self.colours: Dict[str, str] = {}
        self.key: object = None               # what it is about (the same train: not drawn again)
        self.setAntialiasing(True)
        self.setVisible(False)
        self.setZ(10)

    @staticmethod
    def _size(kind: str) -> int:
        return 14 if kind == "title" else 11 if kind == HINT else 12

    def _metrics(self, kind: str) -> QFontMetricsF:
        return QFontMetricsF(_font(self._size(kind), kind == "title"))

    def show_at(self, key: object, rows: Sequence[Tuple[str, str]], x: float, y: float,
                colours: Dict[str, str]) -> None:
        """Show the rows beside (x, y), kept inside the map; the same key again only moves it."""
        if not rows:
            self.hide_card()
            return
        if key != self.key or colours != self.colours:
            self.key, self.rows, self.colours = key, list(rows), dict(colours)
            w = min(max(self._metrics(k).horizontalAdvance(t) for t, k in self.rows) + 2 * self.PAD + 8,
                    self.WIDTH_MAX)
            room = w - 2 * self.PAD - 2
            self.lines = [(line, k) for t, k in self.rows
                          for line in wrapped(t, room, self._metrics(k).horizontalAdvance, self.MOST_LINES)]
            h = sum(self._metrics(k).lineSpacing() for _t, k in self.lines) + 2 * self.PAD + 2
            self.setSize(QRectF(0, 0, w, h).size())
            self.update()
        self._beside(x, y)

    def still(self, key: object, x: float, y: float, colours: Dict[str, str]) -> bool:
        """Whether the card already shows `key` in these colours: then it is only moved beside (x, y), and its
        rows need not be made again (5.0.76: they were made on every move of the mouse)."""
        if key != self.key or colours != self.colours or not self.isVisible():
            return False
        self._beside(x, y)
        return True

    def _beside(self, x: float, y: float) -> None:
        parent = self.parentItem()
        pw = parent.width() if parent is not None else 1e9
        ph = parent.height() if parent is not None else 1e9
        left = x + 16 if x + 16 + self.width() < pw - 4 else x - 16 - self.width()
        top = min(max(y + 16, 4), max(ph - self.height() - 4, 4))
        self.setPosition(QPointF(max(left, 4), top))
        self.setVisible(True)

    def hide_card(self) -> None:
        self.key = None
        self.setVisible(False)

    def paint(self, p: QPainter) -> None:
        c = self.colours
        if not c or not self.rows:
            return
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        shade = QColor(0, 0, 0, 40)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(shade)
        p.drawRoundedRect(QRectF(1.5, 2.5, self.width() - 2, self.height() - 2), ROUND, ROUND)
        p.setPen(QPen(QColor(c.get("label_edge", "#A0A0A0")), 1))
        p.setBrush(QColor(c.get("label", "#FFFFFF")))
        p.drawRoundedRect(QRectF(0.5, 0.5, self.width() - 2, self.height() - 2), ROUND, ROUND)
        y = float(self.PAD)
        ink = QColor(c.get("label_text", "#202020"))
        quiet = _between(ink, QColor(c.get("label", "#FFFFFF")), 0.62)
        for text, kind in self.lines:
            m = self._metrics(kind)
            p.setFont(_font(self._size(kind), kind == "title"))
            p.setPen(QColor(style.OVER) if kind == "warn" else quiet if kind == HINT else ink)
            p.drawText(QRectF(self.PAD, y, self.width() - 2 * self.PAD - 2, m.lineSpacing()),
                       Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                       m.elidedText(text, Qt.TextElideMode.ElideRight, self.width() - 2 * self.PAD - 2))
            y += m.lineSpacing()


__all__ = ["HoverCard", "MapCorner", "overview_image"]


class MapHint(QQuickPaintedItem):
    """What to do next, in the middle of an empty map (no place shown yet): a heading and a line or two, in the
    app's own type and colours as the window's page titles and notes are (`fonts`: the title's and the text's,
    `inks`: their colours; else the map's quiet text colour). Hidden once a page is shown; it takes no clicks, so
    files can still be dropped on the map."""

    WIDTH = 460                              # the text's widest line, in pixels

    def __init__(self, parent: QQuickItem) -> None:
        super().__init__(parent)
        self.title, self.text = "", ""
        self.ink, self.quiet = QColor("#404040"), QColor("#7A7A7A")
        self.fonts: Tuple[QFont, QFont] = (_font(18, True), _font(13))
        self.setAntialiasing(True)
        self.setAcceptedMouseButtons(Qt.MouseButton.NoButton)
        self.setVisible(False)

    def show_hint(self, title: str, text: str, colours: Dict[str, str],
                  fonts: Optional[Tuple[QFont, QFont]] = None, inks: Optional[Tuple[str, str]] = None) -> None:
        self.title, self.text = title, text
        if fonts is not None:
            self.fonts = (QFont(fonts[0]), QFont(fonts[1]))
        if inks is not None:
            self.ink, self.quiet = QColor(inks[0]), QColor(inks[1])
        else:
            self.ink = QColor(colours.get("label_text", "#404040"))
            self.quiet = _between(self.ink, QColor(colours.get("background", "#FFFFFF")), 0.62)
        self.setVisible(bool(title or text))
        self.place()
        self.update()

    def place(self) -> None:
        parent = self.parentItem()
        if parent is not None:
            self.setX(0)
            self.setY(0)
            self.setWidth(parent.width())
            self.setHeight(parent.height())

    def paint(self, p: QPainter) -> None:
        w, h = self.width(), self.height()
        width = min(self.WIDTH if h > LOW else 2 * self.WIDTH, max(w - 2 * MARGIN, 1.0))
        title_font, text_font = self.fonts
        flags = int(Qt.AlignmentFlag.AlignHCenter) | int(Qt.TextFlag.TextWordWrap)
        p.setFont(title_font)
        title_box = p.boundingRect(QRectF(0, 0, width, 1000), flags, self.title)
        p.setFont(text_font)
        text_box = p.boundingRect(QRectF(0, 0, width, 1000), flags, self.text)
        above = title_box.height() + 10
        if above + text_box.height() > h:            # (a map too low for both: what to do, without its heading)
            above = 0.0
        top = (h - above - text_box.height()) / 2
        left = (w - width) / 2
        if above:
            p.setFont(title_font)
            p.setPen(self.ink)
            p.drawText(QRectF(left, top, width, title_box.height()), flags, self.title)
        p.setFont(text_font)
        p.setPen(self.quiet)
        p.drawText(QRectF(left, top + above, width, text_box.height()), flags, self.text)


def _between(ink: QColor, back: QColor, share: float) -> QColor:
    """A colour `share` of the way from the background to the ink: quieter than the ink, still easy to read, in every
    theme."""
    return QColor(round(ink.red() * share + back.red() * (1 - share)),
                  round(ink.green() * share + back.green() * (1 - share)),
                  round(ink.blue() * share + back.blue() * (1 - share)))


class Credit(QQuickPaintedItem):
    """The credit for the map data drawn (rstools.network.credits), a line each, small and quiet in the bottom left
    corner over a band of the map's own colour; hidden when there is nothing to credit."""

    PX = 11                                  # the text's size

    def __init__(self, parent: QQuickItem) -> None:
        super().__init__(parent)
        self.lines: List[str] = []
        self.colours: Dict[str, str] = {}
        self.setAntialiasing(True)
        self.setAcceptedMouseButtons(Qt.MouseButton.NoButton)
        self.setVisible(False)

    def set_lines(self, lines: Sequence[str], colours: Dict[str, str]) -> None:
        if list(lines) == self.lines and dict(colours) == self.colours:
            return
        self.lines, self.colours = list(lines), dict(colours)
        self.place()
        self.update()

    def place(self) -> None:
        parent = self.parentItem()
        if parent is None:
            return
        metrics = QFontMetricsF(_font(self.PX))
        w = max((metrics.horizontalAdvance(line) for line in self.lines), default=0.0) + 2 * GAP
        h = metrics.height() * len(self.lines) + GAP
        self.setSize(QRectF(0, 0, w, h).size())
        self.setPosition(QPointF(0, parent.height() - h))
        self.setVisible(bool(self.lines))

    def paint(self, p: QPainter) -> None:
        back = QColor(self.colours.get("background", "#FFFFFF"))
        back.setAlpha(190)
        p.fillRect(QRectF(0, 0, self.width(), self.height()), back)
        p.setFont(_font(self.PX))
        p.setPen(QColor(self.colours.get("map_text", "#6E6E6E")))
        line_h = QFontMetricsF(p.font()).height()
        for i, line in enumerate(self.lines):
            p.drawText(QRectF(GAP, GAP / 2 + i * line_h, self.width() - 2 * GAP, line_h),
                       int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter), line)
