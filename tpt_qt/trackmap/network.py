"""The network view of the track map: every place the day's trains call at, at its real place, the lines between
them, and every train on its way at the time shown, drawn by the GPU in its own Qt Quick scene (the same map item,
corner and card as a track diagram page). The rules are rstools.network.model's; the track map page (window.py)
drives its time, day and Find, and opens a place's track diagram when one is double-clicked."""
from __future__ import annotations

from typing import Callable, Dict, List, Optional, Sequence, Tuple

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFontMetricsF, QImage, QPainter, QPen, QSurfaceFormat
from PySide6.QtQuick import QQuickView
from PySide6.QtWidgets import QSizePolicy, QVBoxLayout, QWidget

from rstools.network import model
from rstools.trackmap import style
from tpt_qt.trackmap.hud import OVERVIEW, HoverCard, MapCorner
from tpt_qt.trackmap.scene import MapView

TRAIN_PX = 9                         # a train's square, in pixels
NAMES_ALWAYS = 24                    # the busiest places named at any zoom ...
NAMES_FROM = 1.2                     # ... every station from this zoom (pixels per 100 m) ...
ALL_FROM = 4.0                       # ... and every other point (junctions, sidings) from this one


def _seen_on(colour: str, dark: bool) -> str:
    """An operator's colour as drawn: on the dark map a dark one (Great Northern's navy) is lightened so it shows."""
    c = QColor(colour)
    if dark and c.lightnessF() < 0.35:
        c = c.lighter(190)
    return c.name()


def _rgb(colour: str) -> Tuple[int, int, int]:
    c = QColor(colour)
    return c.red(), c.green(), c.blue()


class NetworkView(QWidget):
    """`openPlace(name)`: a place double-clicked, to be shown on its track diagram page."""

    openPlace = Signal(str)

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setAccessibleName("Network")
        self.net = model.Network()
        self.spots: List[model.Spot] = []
        self.t = 8 * 3600.0
        self.picked: Optional[int] = None
        self.colours: Dict[str, str] = dict(style.LIGHT)
        self._routes_key: tuple = ()
        self.op_colours: Dict[str, str] = {}             # other operators' colours (the track map's legend)
        self._train_colours: List[Tuple[int, int, int]] = []    # each train's colour, by its place in net.routes
        self._words: list = []                           # the places' names for the view now (screen pixels)
        self._wide: Dict[str, float] = {}                # each place's name's width in pixels (measured once)
        self._ov_origin = (0.0, 0.0)                     # the overview picture's top left, in network units
        self.has_page: Callable[[str], bool] = lambda _name: True    # a place has a track diagram page to open
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self.quick = QQuickView()
        fmt = QSurfaceFormat()
        fmt.setSamples(4)
        self.quick.setFormat(fmt)
        self.quick.setResizeMode(QQuickView.ResizeMode.SizeRootObjectToView)
        self.map = MapView(self.quick.contentItem())
        self.map.settled.connect(self._settled)
        self.map.viewChanged.connect(self._moved)
        self.map.hovered.connect(self._hovered)
        self.map.clicked.connect(self._clicked)
        self.map.doubleClicked.connect(self._double_clicked)
        self.corner = MapCorner(self.quick.contentItem(), self._view_box, self._page_size)
        self.corner.zoomIn.connect(lambda: self.zoom(1.25))
        self.corner.zoomOut.connect(lambda: self.zoom(1 / 1.25))
        self.corner.fitAll.connect(self.fit)
        self.corner.centreOn.connect(self._centre_on)
        self.card = HoverCard(self.quick.contentItem())
        self.map.left.connect(self.card.hide_card)
        self.container = QWidget.createWindowContainer(self.quick, self)
        self.container.setAccessibleName("Network map")
        self.container.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.container.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.container.setMinimumSize(400, 300)
        lay.addWidget(self.container, 1)
        self.quick.contentItem().widthChanged.connect(self._resized)
        self.quick.contentItem().heightChanged.connect(self._resized)

    # ------------------------------------------------------------------------------------------- what it shows
    def set_routes(self, routes: Sequence, colours: Dict[str, str], op_colours: Optional[Dict[str, str]] = None
                   ) -> None:
        """The day's trains (route.Route); the network is made again only when they changed, and the view kept
        where it was unless the network was empty."""
        key = tuple(id(r) for r in routes)
        self.colours = dict(colours)
        self.op_colours = dict(op_colours or {})
        self.quick.setColor(QColor(colours["background"]))
        if key == self._routes_key and self.net.routes:
            self._static()
            return
        self._routes_key = key
        was_empty = not self.net.places
        old = self.net.routes
        picked = old[self.picked] if self.picked is not None and self.picked < len(old) else None
        scale, dx, dy = self.map.scale_, self.map.dx, self.map.dy
        self.net = model.build(list(routes))
        self._wide = {}
        self.picked = next((i for i, r in enumerate(self.net.routes) if r is picked), None)
        x0, y0, x1, y1 = self.net.box
        self.map.set_page([], [], QRectF(x0 - 20, y0 - 20, x1 - x0 + 40, y1 - y0 + 40))
        self._colour_trains()
        if was_empty:
            self.fit()
        else:
            self.map.set_view(scale, dx, dy)
        self._static()
        self.set_time(self.t)

    def recolour(self, colours: Dict[str, str]) -> None:
        self.colours = dict(colours)
        self.quick.setColor(QColor(colours["background"]))
        self._colour_trains()
        self._static()
        self.set_time(self.t)

    def _colour_trains(self) -> None:
        default = style.UNIT[0]
        dark = QColor(self.colours.get("background", "#FFFFFF")).lightnessF() < 0.5
        self._train_colours = [_rgb(_seen_on(model.colour_of(r, default, self.op_colours), dark))
                               for r in self.net.routes]

    def _static(self) -> None:
        """The lines, the places' dots and their names for the zoom now (names that can be read at it)."""
        net, c, k = self.net, self.colours, max(self.map.scale_, 1e-6)
        line = _rgb(c.get("running", "#6E6E80"))
        ink = _rgb(c.get("map_text", "#404040"))
        lines = [(net.places[a][0], net.places[a][1], net.places[b][0], net.places[b][1], 2.0, line)
                 for a, b in net.lines]
        for tip, (x, y) in net.places.items():
            lines.append((x, y, x, y, 6.0 if net.stations.get(tip) else 3.0, ink))
        self.map.lines.set_lines(lines)
        self.map.lines.set_scale(k)
        self._names()
        self._overview()

    def _rescaled(self) -> None:
        """After a zoom: the lines' width for the new scale and the names that can be read at it."""
        self.map.lines.set_scale(max(self.map.scale_, 1e-6))
        self._names()

    def _names(self) -> None:
        """The places' names in screen pixels (sharp at any zoom), the busiest first, each left out where it would
        overlap one already written or share its place with another (a siding at its station)."""
        from tpt_qt.trackmap.window import _font
        net, k = self.net, max(self.map.scale_, 1e-6)
        ink = _rgb(self.colours.get("map_text", "#404040"))
        px = 11
        metrics = QFontMetricsF(_font(px))
        busiest = {t for t, _n in net.stops.most_common(NAMES_ALWAYS)}
        order = sorted(net.places, key=lambda t: (not net.stations.get(t), -net.stops[t], t))
        w, h = self.map.width(), self.map.height()
        cell = 64.0
        grid: Dict[Tuple[int, int], List[Tuple[float, float, float, float]]] = {}    # names written, by screen cell
        spots = set()
        words = []
        for tip in order:
            station = net.stations.get(tip, False)
            if not (tip in busiest or (station and k >= NAMES_FROM) or k >= ALL_FROM):
                continue
            place = net.places[tip]
            if place in spots:
                continue
            sx, sy = self.map.to_screen(place)
            if not (-100 <= sx <= w + 20 and -20 <= sy <= h + 20):
                continue
            text = net.names.get(tip, tip)
            wide = self._wide.get(tip)
            if wide is None:
                wide = self._wide[tip] = metrics.horizontalAdvance(text)
            box = (sx + 6, sy - metrics.height() / 2, sx + 8 + wide, sy + metrics.height() / 2)
            cells = [(i, j) for i in range(int(box[0] // cell), int(box[2] // cell) + 1)
                     for j in range(int(box[1] // cell), int(box[3] // cell) + 1)]
            if any(box[0] < b[2] and b[0] < box[2] and box[1] < b[3] and b[1] < box[3]
                   for c in cells for b in grid.get(c, ())):
                continue
            for c in cells:
                grid.setdefault(c, []).append(box)
            spots.add(place)
            words.append((sx + 8 + wide / 2, sy, text, px, ink, station and net.stops[tip] > 0))
        self._words = words
        self._draw()

    def _draw(self) -> None:
        """The trains running now as squares in screen pixels, one mesh per colour (only those in view; the one
        picked larger, in the picked colour, over the rest), under the places' names."""
        w, h = self.map.width(), self.map.height()
        edge = _rgb(self.colours.get("background", "#FFFFFF"))
        half = TRAIN_PX / 2
        boxes = []
        picked = None
        for s in self.spots:
            x, y = self.map.to_screen((s.x, s.y))
            if not (-10 <= x <= w + 10 and -10 <= y <= h + 10):
                continue
            if s.index == self.picked:
                picked = (x, y)
                continue
            colour = self._train_colours[s.index] if s.index < len(self._train_colours) else _rgb(style.UNIT[0])
            boxes.append((x - half, y - half, x + half, y + half, colour, edge, 1))
        if picked is not None:
            big = half + 3
            boxes.append((picked[0] - big, picked[1] - big, picked[0] + big, picked[1] + big, _rgb(style.PICKED),
                          edge, 2))
        self.map.overlay.set_items([], boxes, [], self._words)

    def _overview(self) -> None:
        net = self.net
        x0, y0, x1, y1 = net.box
        w, h = OVERVIEW
        k = min(w / max(x1 - x0 + 40, 1), h / max(y1 - y0 + 40, 1))
        image = QImage(max(int((x1 - x0 + 40) * k), 1) + 1, max(int((y1 - y0 + 40) * k), 1) + 1,
                       QImage.Format.Format_ARGB32)
        image.fill(QColor(self.colours["background"]))
        p = QPainter(image)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(QPen(QColor(self.colours.get("running", "#6E6E80")), 1))
        ox, oy = x0 - 20, y0 - 20
        for a, b in net.lines:
            (ax, ay), (bx, by) = net.places[a], net.places[b]
            p.drawLine(QPointF((ax - ox) * k, (ay - oy) * k), QPointF((bx - ox) * k, (by - oy) * k))
        p.end()
        self._ov_origin = (ox, oy)
        self.corner.set_image(image if net.places else None, k, self.colours)

    # ------------------------------------------------------------------------------------------- time
    def set_time(self, t: float) -> None:
        """Every train where it is at t (seconds from the day's midnight)."""
        self.t = t
        self.spots = model.trains_at(self.net, t)
        self._draw()

    def running(self) -> int:
        return len(self.spots)

    # ------------------------------------------------------------------------------------------- moving about
    def fit(self) -> None:
        x0, y0, x1, y1 = self.net.box
        self.map.fit(QRectF(x0 - 20, y0 - 20, x1 - x0 + 40, y1 - y0 + 40))

    def zoom(self, factor: float) -> None:
        self.map.ease_zoom(factor, self.map.width() / 2, self.map.height() / 2)

    def fly_to_place(self, tip: str) -> None:
        x, y = self.net.places[tip]
        self.map.fly_to(QRectF(x - 40, y - 30, 80, 60))

    def _resized(self) -> None:
        self.map.setSize(self.quick.contentItem().size())
        self.corner.place()
        if self.map.scale_ == 1.0 and self.net.places:
            self.fit()

    def _moved(self) -> None:
        self.corner.update()
        self.card.hide_card()
        self._names()

    def _settled(self) -> None:
        self._rescaled()

    def _view_box(self) -> Tuple[float, float, float, float]:
        ox, oy = self._ov_origin
        x0, y0 = self.map.to_page(0, 0)
        x1, y1 = self.map.to_page(self.map.width(), self.map.height())
        return x0 - ox, y0 - oy, x1 - ox, y1 - oy

    def _page_size(self) -> Tuple[float, float]:
        x0, y0, x1, y1 = self.net.box
        return x1 - x0 + 40, y1 - y0 + 40

    def _centre_on(self, x: float, y: float) -> None:
        ox, oy = self._ov_origin
        m = self.map
        m.stop(settle=False)
        m.set_view(m.scale_, m.width() / 2 - (x + ox) * m.scale_, m.height() / 2 - (y + oy) * m.scale_)
        m.settle()

    # ------------------------------------------------------------------------------------------- the pointer
    def _reach(self, px: float) -> float:
        return px / max(self.map.scale_, 1e-6)

    def _hovered(self, x: float, y: float) -> None:
        from rstools.trackmap.engine import clock
        here = self.map.to_page(x, y)
        spot = model.train_at(self.spots, here, self._reach(TRAIN_PX))
        if spot is not None:
            self.container.setCursor(Qt.CursorShape.PointingHandCursor)
            self.card.show_at(("train", spot.index, int(self.t)), model.card(self.net, spot, self.t, clock), x, y,
                              self.colours)
            return
        tip = model.place_at(self.net, here, self._reach(8))
        self.container.setCursor(Qt.CursorShape.PointingHandCursor if tip else Qt.CursorShape.ArrowCursor)
        if tip is not None:
            from rstools.naming import plural
            calls, name = self.net.stops[tip], self.net.names.get(tip, tip)
            rows = [(name, "title"),
                    (f"{plural(calls, 'call')} on this day" if calls else "Trains pass without stopping", "")]
            if self.has_page(name):
                rows.append(("Double-click to open its track diagram", ""))
            self.card.show_at(("place", tip), rows, x, y, self.colours)
        else:
            self.card.hide_card()

    def _clicked(self, x: float, y: float, button) -> None:
        spot = model.train_at(self.spots, self.map.to_page(x, y), self._reach(TRAIN_PX))
        self.pick(spot.index if spot is not None and spot.index != self.picked else None)

    def pick(self, index: Optional[int]) -> None:
        self.picked = index
        self._draw()

    def _double_clicked(self, x: float, y: float) -> None:
        tip = model.place_at(self.net, self.map.to_page(x, y), self._reach(10))
        if tip is not None:
            self.openPlace.emit(self.net.names.get(tip, tip))

    # ------------------------------------------------------------------------------------------- Find
    def find_on_network(self, text: str) -> str:
        """Glide to the train or place typed in Find; what it found, in words."""
        kind, what = model.find(self.net, text, self.t, None)
        if kind == "train" and isinstance(what, model.Spot):
            self.pick(what.index)
            self.map.fly_to(QRectF(what.x - 30, what.y - 20, 60, 40))
            return f"{self.net.routes[what.index].headcode} is running now."
        if kind == "route" and isinstance(what, int):
            r = self.net.routes[what]
            self.pick(what)
            from rstools.trackmap.engine import clock
            return f"{r.headcode} runs from {clock(r.start)} to {clock(r.end)}: move the time to see it."
        if kind == "place" and isinstance(what, str):
            self.fly_to_place(what)
            return f"{self.net.names.get(what, what)}."
        return str(what)


__all__ = ["NetworkView"]
