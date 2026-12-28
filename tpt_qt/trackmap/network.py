"""The network view of the track map: every place the day's trains call at, at its real place, the railway between
them along Network Rail's own lines, and every train on its way at the time shown, drawn by the GPU in its own Qt
Quick scene (the same map item, corner and card as a track diagram page). The rules are rstools.network.model's; the
track map page (window.py) drives its time, day and Find, opens a place's track diagram when one is double-clicked
or zoomed right into, and makes the menu a right-click asks for."""
from __future__ import annotations

import math
import time
from dataclasses import dataclass
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple, cast

from PySide6.QtCore import QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFontMetricsF, QImage, QPainter, QPainterPath, QPen, QSurfaceFormat
from PySide6.QtQuick import QQuickView
from PySide6.QtWidgets import QHBoxLayout, QSizePolicy, QWidget

from rstools.network import model, nameroom
from rstools.trackmap import style
from tpt_qt.trackmap.common import LEAST_MAP
from tpt_qt.trackmap.hud import HINT, OVERVIEW, RIGHT_CLICK, Credit, HoverCard, MapCorner
from tpt_qt.trackmap.scene import MapView

PICKED_MORE = 2.0                    # the picked train is this much bigger (pixels of radius; style.train_radius)
OVERVIEW_STEP = 0.75                  # pixels: the overview picture keeps a line's points this far apart
TRAIN_PX = 2 * (7.0 + 3)             # the size the pointer finds a train within
NAMES_ALWAYS = 24                    # the busiest places drawn as rings at any zoom (named with the rest) ...
NAMES_FROM = 1.2                     # ... every station from this zoom (pixels per 100 m) ...
ALL_FROM = 4.0                       # ... and every other point (junctions, sidings) from this one
RING_ROOM = 4.0                      # pixels round a named station kept clear of other names, for its ring
CITY_MOVES = (0.0, -1.2, 1.2, -2.4, 2.4, -3.6, 3.6)      # heights a city's name may move up or down for room
NAME_FREE = 3.0                      # pixels of line through a name's box that do not count as striking it out
INK_CELL = 40.0                      # pixels: the cells the drawn lines are filed in for that (nameroom.Ink) ...
INK_SQUARE = 100.0                   # network units (10 km): the squares all the lines are sorted into first
INK_AGAIN = 1.6                      # ... filed again once the zoom has changed by this much
SAME_NAME_NEAR = 120.0               # pixels: a town's name is not written this near its own station's
LABEL_UP = 10.0                      # pixels a signal's or milepost's label is written above its dot, clear of
#                                      a line running across the map (5.0.78: at 6 it lay on the line)
DETAIL_FULL = 40.0                   # pixels per 100 m: the railway's dots (signals, points, posts) are full size
#                                      from this zoom, and smaller below it down to model.POINTS_FROM, where they
#                                      crowded the lines (5.0.77)

RGB = Tuple[int, int, int]


def live_key(train) -> str:
    """A real train's own key (rstools.livefeed.model.live_key; loaded only once Live has trains)."""
    from rstools.livefeed.model import live_key as key
    return key(train)


def _seen_on(colour: str, dark: bool) -> str:
    """An operator's colour as drawn: on the dark map a dark one (Great Northern's navy) is lightened so it shows."""
    c = QColor(colour)
    if dark and c.lightnessF() < 0.35:
        c = c.lighter(190)
    return c.name()


def _rgb(colour: str) -> RGB:
    c = QColor(colour)
    return c.red(), c.green(), c.blue()


BRIDGE_QUIET = 0.65                 # how far a bridge's orange is taken toward the lines' own colour, and a platform's
PLATFORM_QUIET = 0.25               # purple toward the background: seen when looked for, never before the lines


def _mix(a: RGB, b: RGB, f: float) -> RGB:
    """a moved a fraction f of the way to b."""
    return (round(a[0] + (b[0] - a[0]) * f), round(a[1] + (b[1] - a[1]) * f), round(a[2] + (b[2] - a[2]) * f))


NAT_ROOM, NAT_SLACK = 2.0, 20.0     # a national stretch's way along the rails at most twice the straight distance
#                                     plus 2 km (network units), else a long way round: not drawn zoomed in
FIT_MARGIN = 40.0                   # pixels round the whole network when it is fitted to the window
GLIDE_MS = 16                       # Live: trains glide to their new places a frame at a time (the screen's own
#                                     frame, at its refresh rate; this when it is not known) ...
GLIDE_SHORTEST, GLIDE_LONGEST = 0.2, 2.0    # ... over this long (seconds; as long as placing them took) ...
WANTED_SECS = 30.0                  # a real train asked for before it was placed is flown to if placed within this
GLIDE_FURTHEST = 5.0                # ... unless moved further than this (network units, 500 m): put there at once
#                                     (a train moved that far between placings was placed afresh, not running: a
#                                     glide would streak it across the map)
GLIDE_PIXELS = 1.0                  # only trains in view moving at least this far on screen glide (zoomed out, none)
GLIDE_SHARE = 0.25                  # the glide's frames slowed so redrawing takes at most this share of the window
GLIDE_SLACK = 1.3                   # the glide lasts this much longer than placings come on average (they come
#                                     unevenly: a glide as long as the last gap stopped the trains after a short one)
NAMES_MARGIN = 240.0                # pixels round the screen whose names are placed too (ready for a pan)
LONGEST_STRETCH = 400.0            # network units (40 km): no two timing points of a train are further apart


def _to_segment(p, a, b) -> float:
    dx, dy = b[0] - a[0], b[1] - a[1]
    d2 = dx * dx + dy * dy
    t = 0.0 if d2 == 0 else max(0.0, min(1.0, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / d2))
    return math.hypot(p[0] - a[0] - dx * t, p[1] - a[1] - dy * t)


MADE_HERE = 300                 # a day of this many trains or fewer is made at once; more in a helper thread
BG_FIRST = 15.0                 # seconds each train's booked tracks wait for the background map's shapes, at most
BG_ASKED = 2.0                  # ... and for its painting to be asked for, when none is under way


_EXACT = "mileage"                  # rstools.livefeed.tsr.MILEAGE: a restriction drawn at its own mileages


def _half(text: str, px: float) -> float:
    """Half a small label's width, as model.labels_apart reckons it (no font is measured: this is every frame)."""
    return 0.28 * px * len(text)


def dashes(way: Sequence[Tuple[float, float]], on: float, off: float) -> List[List[Tuple[float, float]]]:
    """A line along `way` as dashes `on` long with `off` between them (screen pixels), each a line of its own."""
    out: List[List[Tuple[float, float]]] = []
    piece: List[Tuple[float, float]] = [way[0]]
    left, drawing = on, True
    for (ax, ay), (bx, by) in zip(way, way[1:]):
        length = math.hypot(bx - ax, by - ay)
        done = 0.0
        while length - done > left:
            done += left
            at = (ax + (bx - ax) * done / length, ay + (by - ay) * done / length)
            if drawing:
                out.append(piece + [at])
            piece = [at]
            drawing = not drawing
            left = on if drawing else off
        left -= length - done
        if drawing:
            piece.append((bx, by))
    if drawing and len(piece) > 1:
        out.append(piece)
    return out


@dataclass
class _Frame:
    """What the passes of one drawing of the network share (NetworkView._draw): the network, the zoom, the map's
    width and height, the background's, the text's and the lines' colours, and the functions that turn a place
    into screen pixels (`to`) and say whether a pixel is in view (`seen`)."""
    net: Any
    k: float
    w: float
    h: float
    back: RGB
    ink: RGB
    line: RGB
    to: Callable[..., Any]
    seen: Callable[..., bool]
    grown: float = 1.0              # how far the railway's dots have grown to their full size (DETAIL_FULL)


class NetworkView(QWidget):
    """`menuWanted(x, y, what)`: a right-click at (x, y) on the map, what is ('live', a live train), ('train',
    route index), ('place', TIPLOC) or None (a place's track diagram is opened from that menu)."""

    menuWanted = Signal(float, float, object)
    networkMade = Signal()                               # a network made in a helper thread is now shown
    loadingStarted = Signal()                            # something more is being read for it (busy() says what)

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setAccessibleName("Network")
        # the plan's network, the time shown and what is picked
        self.net = model.Network()
        self.spots: List[model.Spot] = []
        self.t = 8 * 3600.0
        self.is_playing: Callable[[], bool] = lambda: False   # (the page's: playing, each frame is drawn afresh)
        self.picked: Optional[int] = None
        self.route_shown: Optional[int] = None           # a train whose whole way is drawn (Show its route)
        self.colours: Dict[str, str] = dict(style.LIGHT)
        self._routes_key: tuple = ()
        self._made_asked = 0                             # networks asked for (only the last one made is shown) ...
        self._made_done = 0                              # ... and the last of them done with (shown, or failed)
        self._routes_due = False                         # a large plan's trains are still being read (routes_coming)
        self._shown_key: tuple = ()                      # the trains of the network shown (_routes_key once made)
        self._when_made: List[Callable[[], None]] = []   # what waits for the network being made (when_made)
        # the colours, the places' names and marks, and the overview
        self.op_colours: Dict[str, str] = {}             # other operators' colours (the track map's legend)
        self._train_colours: List[RGB] = []              # each train's colour, by its place in net.routes
        self._words: list = []                           # the places' names for the view now (screen pixels)
        self._tagged: Tuple[Any, set] = (None, set())    # the live trains labelled, and for which placing and view
        self._name_boxes: Tuple[Any, list] = (None, [])  # the stations' names' boxes, and for which view
        self._named: set = set()                         # ... and the places named (_draw_places: a ring for those)
        self._wide: Dict[str, float] = {}                # each place's name's width in pixels (measured once)
        self._name_order: Tuple[Any, List[str]] = (None, [])   # the places, the busiest first (see _names)
        self._bg_wide: Dict[Tuple[str, int], float] = {}  # a background name's width at its size (measured once)
        self._name_sides: Dict[str, int] = {}             # which side of its place each name was last written
        self._plat_room: Tuple[Any, Optional[nameroom.Ink], Dict[Any, float]] = (None, None, {})   # (_beside_lines)
        self._ink_lines: list = []                       # the railway's lines drawn (_static), for the names' room
        self._ink_sorted: Optional[nameroom.Sorted] = None       # ... sorted into large squares, when first asked
        self._ink: Optional[Tuple[float, Tuple[float, float, float, float], nameroom.Ink]] = None    # ... and those
        #                                                    round a view filed for its scale (_room)
        self._room_kept: Tuple[float, Dict[Any, float]] = (0.0, {})    # ... and each name's boxes' line, by scale
        self._metrics: Dict[int, QFontMetricsF] = {}     # the names' font metrics, by size
        self._bg_index: Any = None                       # the background's names by kind and grid cell (_bg_names)
        self._marks: List[Tuple[Tuple[float, float], bool, bool, bool, str]] = []   # (place, busy, a station,
        #                                                                                  quiet, TIPLOC)
        self.usage: Dict[str, float] = {}                # yearly entries and exits by TIPLOC (mapdata.usage)
        self.usage_year = ""
        self.kb_stations: Dict[str, Any] = {}            # National Rail's station details by TIPLOC (mapdata.kb)
        self._extras_read = False                        # (both read from the settings folder once, when first
        #                                                  wanted)
        self._ov_origin = (0.0, 0.0)                     # the overview picture's top left, in network units
        self._ov_key: tuple = ()                         # ... what it was drawn for (the plan and the colours)
        self._pointer: Optional[Tuple[float, float]] = None     # where the pointer last was on the map
        self.has_page: Callable[[str], bool] = lambda _name: True    # a place has a track diagram page to open
        # what Show asks for, and the data drawn over the lines
        self.detail = True                               # the railway's own details when zoomed in (Show)
        self.signs = True                                # its signals, points and crossings among them (Show)
        self.plan_lines = True                           # the plan's lines, wide where busy (Show: off, every track
        #                                                  is drawn plainly instead, at any zoom)
        self.tph = False                                 # the lines coloured by trains in their busiest hour
        self.seats = False                               # ... or by seats through the day (rstools.mapdata.seats)
        self.speed_overlay = ""                          # an overlay over the lines (rstools.network.overlays.KINDS:
        #                                                  line speeds, gradients, electrification...), '' for none
        self._speeds: Any = None                         # ... their pieces of track (linespeed.Lookup), once read
        self._layers: Dict[Tuple[str, float], Any] = {}  # ... the other overlays' pieces (overlays.layer), once read
        self._layers_making: set = set()                 # ... sources being read
        self._speeds_north = 0.0
        self._speeds_zoomed = False                      # ... drawn round the view (zoomed in), not all of them
        self._speeds_coarse: Tuple[Any, list] = (None, [])    # ... every one zoomed out, for the choice made
        self.bands: list = []                            # Section 4 possessions (rstools.mapdata.possessions)
        self.extra: Dict[str, list] = {}                 # other data's layers by name: delays, engineering works,
        #                                                  flood and weather warnings (rstools.mapdata.stretches)
        self.breaches: list = []                         # TPR breaches: (TIPLOC, how many, what) (tprcheck.on_map)
        self.day = 0                                     # the day shown (0 = Monday), for the possessions
        # Live: the real trains and their glide
        self.live: list = []                             # real trains now (rstools.livefeed.onmap.LiveSpot): Live
        self._glide_from: List[Optional[Tuple[float, float]]] = []   # ... where each was drawn when it came (it
        self._glide_at, self._glide_span = 0.0, 0.0      # glides from there to its new place over the time the
        self._live_came = 0.0                            # last placing took: never a jump a second)
        self._live_every = 0.0                           # (the time between placings, on average)
        self._base: Optional[Tuple[list, list, list]] = None    # the last drawing less the real trains (_draw)
        self._base_view: Tuple[float, ...] = ()
        self._glide_cost = 0.0                           # a glide frame's redraw, smoothed (seconds of this thread)
        self._live_framed: Tuple[Any, list] = (None, [])   # (_live_frame: what each glide frame draws, and for what)
        self._live_n = 0                                 # (placings drawn: each a new set of glides)
        self.live_picked: Optional[str] = None           # the real train clicked (live_key), in the panel
        self._live_wanted: Optional[str] = None          # a real train asked for before it was placed (show_live_train)
        self._wanted_at = 0.0                            # ... when (it is given up after WANTED_SECS)
        self.live_by_operator = False                    # real trains coloured by operator, not lateness (Show)
        self.live_glide = True                           # real trains glide to new places (Show: move smoothly), or
        #                                                  are put there at once
        self.live_show_plan = False                      # in Live, the plan's trains too, faint (Show)
        # more of Show's choices, and the national timetable
        self.tails = True                                # moving trains' tails, where each has just been (Show)
        self.show_headcodes = True                       # trains' headcodes written (Show)
        self.operator_colours = True                     # the plan's trains in their operators' colours (Show)
        self.crowding = False                            # ...or by how full they are (the last crowding check)
        self.big_trains = False                          # Show > Larger trains
        self.show_moving = True                          # trains between stations, not only standing ones (Show)
        self.hidden_ops: frozenset = frozenset()         # operators whose trains are hidden (the map's key)
        self.followed: Optional[int] = None              # the plan's train followed through its journey (its route)
        self._hidden_idx: Tuple[int, frozenset, set] = (0, frozenset(), set())   # (net, hidden) -> route indices
        self.restrictions: list = []                     # temporary speed restrictions (rstools.livefeed.tsr.Placed)
        self.national: Any = None                        # the day's national timetable (rstools.mapdata.national)
        self.national_on = False                         # ... every route coloured by its busiest hour (Show)
        self.plan_shown: List[Tuple[float, float]] = []  # a national train's planned way, drawn (Show its route)
        self._nat_ways: Dict[Tuple[str, str], Optional[List[Tuple[float, float]]]] = {}   # stretches' ways
        self._nat_wanted: List[Tuple[str, str]] = []     # ... still to find (a few each tick, while there are any)
        self._nat_place: Any = None                      # (place and way finders for the network now)
        self._nat_way: Any = None
        self._make_timers()
        # Live's signalling, the background map and what the helper threads send back
        self.signalling: list = []                       # learned signals, occupied track (onmap.SignalMark): Live
        self._signals_merged: set = set()                # ... those drawn as a signal's own dot (model.signal_dots)
        self.background_on = False                       # the background map under the network (Show)
        self._background: Any = None                     # its shapes (tpt_qt.trackmap.basemap.Background)
        self._theme: Dict[str, str] = {}                 # the theme's own colours (before the background's land)
        from tpt_qt import workers
        self._bg_asked = 0                               # backgrounds asked for (only the last one painted is shown)
        self._bg_making = False                          # a background is being painted (one at a time)
        import threading
        self._shapes_made = threading.Event()            # its painter has made (or failed to make) its shapes
        self._gone = threading.Event()                   # its page closed (or the view deleted): helper threads
        self.destroyed.connect(self._gone.set)           # stop early (an Event's own method: never this widget's)
        self._bg_again = False                           # ... and the view has moved since it was asked for
        self._booking = False                            # each train's booked tracks being worked out (busy) ...
        self.booked_share = 0.0                          # ... and the share of the trains done (_booking_on)
        self._bg_queue = workers.SignalQueue()
        self._bg_dispatcher = workers.Dispatcher(self._bg_queue, {"background": self._background_in,
                                                                    "speeds": self._speeds_in,
                                                                    "network": self._network_in,
                                                                    "booked": self._booked_in,
                                                                    "booking": self._booking_on,
                                                                    "detail": self._detail_in}, self)
        self._detail_making = False                      # the shipped details being sorted in a helper thread
        # other tools' results, a unit's day and the faint layer
        self.marks: list = []                            # other tools' results (rstools.mapdata.marks.Mark) ...
        self.stabled: list = []                          # ... and units stabled overnight (Show)
        self.unit_routes: List[int] = []                 # the trains of the unit whose day is shown, in order
        self.unit_shown = ""                             # ... that unit ('' for none)
        self.follow_unit = False                         # ... kept in view as the time moves
        self._track_mode = ""                            # what the faint layer draws: '', 'routes' or 'tracks'
        self._built_box: Optional[Tuple[float, float, float, float]] = None   # ... the tracks round this box
        self._build_view()

    def _make_timers(self) -> None:
        """The timers of the real trains' glide and of finding the national timetable's ways."""
        from PySide6.QtCore import QTimer
        self._glide_timer = QTimer(self)
        self._glide_timer.setTimerType(Qt.TimerType.PreciseTimer)
        self._glide_timer.setInterval(GLIDE_MS)
        self._glide_timer.timeout.connect(self._glide_step)
        self._nat_timer = QTimer(self)
        self._nat_timer.setInterval(100)
        self._nat_timer.timeout.connect(self._warm_national)

    def _corner_hint(self, text: str) -> None:
        from PySide6.QtGui import QCursor
        from PySide6.QtWidgets import QToolTip
        if text:
            QToolTip.showText(QCursor.pos(), text, self)
        else:
            QToolTip.hideText()

    def _build_view(self) -> None:
        """The map's Qt Quick view with its credit, corner and hover card, and the train panel beside it."""
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        self.quick = QQuickView()
        fmt = QSurfaceFormat()
        fmt.setSamples(4)
        self.quick.setFormat(fmt)
        self.quick.setResizeMode(QQuickView.ResizeMode.SizeRootObjectToView)
        self.map = MapView(self.quick.contentItem())
        self.map.MAX_SCALE = model.MOST_ZOOM             # (zoomed right in, the network stays: a track diagram is
        #                                                  opened from a place's right-click menu only)
        self.map.settled.connect(self._settled)
        self.map.viewChanged.connect(self._moved)
        self.map.hovered.connect(self._hovered)
        self.map.clicked.connect(self._clicked)
        self.map.doubleClicked.connect(self._double_clicked)
        self.credit = Credit(self.quick.contentItem())  # (the map data's credit: under the corner and the card)
        self.corner = MapCorner(self.quick.contentItem(), self._view_box, self._page_size)
        self.corner.zoomIn.connect(lambda: self.zoom(1.25))
        self.corner.zoomOut.connect(lambda: self.zoom(1 / 1.25))
        self.corner.fitAll.connect(self.fit)
        self.corner.centreOn.connect(self._centre_on)
        self.corner.tips["fit"] = "Show the whole network (Home)"
        self.corner.hint.connect(self._corner_hint)
        from tpt_qt.trackmap.mapkey import MapKey
        self.key = MapKey(self.quick.contentItem())      # (what the colours and marks drawn now mean)
        self._key_for: Any = None                        # ... and what it was made for (_key_now)
        self.map.overlay.outline_words = True            # (names read over the lines they cross)
        self.card = HoverCard(self.quick.contentItem())
        self.map.left.connect(self._left)
        self.container = QWidget.createWindowContainer(self.quick, self)
        self.container.setAccessibleName("Network map")
        self.container.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.container.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.container.setMinimumSize(*LEAST_MAP)
        lay.addWidget(self.container, 1)
        from tpt_qt.trackmap.trainpanel import PanelScroll, TrainPanel
        self.panel = TrainPanel(self)                    # the train clicked, its whole journey
        self.panel.hide()
        self.panel.closed.connect(self.close_panel)
        self.panel.followChanged.connect(self._follow_panel)
        lay.addWidget(PanelScroll(self.panel, self))
        self.reports: Callable[[str], list] = lambda _train_id: []    # a real train's TRUST reports (Live)
        self.panel_follow = False                        # the train in the panel kept in view
        self.quick.contentItem().widthChanged.connect(self._resized)
        self.quick.contentItem().heightChanged.connect(self._resized)

    # ------------------------------------------------------------------------------------------- what it shows
    def set_routes(self, routes: Sequence, colours: Dict[str, str], op_colours: Optional[Dict[str, str]] = None
                   ) -> None:
        """The day's trains (route.Route); the network is made again only when they changed, and the view kept
        where it was unless the network was empty. A day of many trains is made in a helper thread (about 0.3 to
        0.8 s for one of GTR's): the network shown stays until the new one is ready (networkMade)."""
        key = tuple(id(r) for r in routes)
        self._set_colours(colours)
        self.op_colours = dict(op_colours or {})
        self._routes_due = False
        if key == self._routes_key and (self.net.routes or self._making()):
            self._static()
            if not self._making():                       # (what waited for these trains: they are shown already)
                waiting, self._when_made = self._when_made, []
                for then in waiting:
                    then()
            return
        self._routes_key = key
        self._made_asked += 1
        asked, trains = self._made_asked, list(routes)
        if len(trains) <= MADE_HERE:
            self._network_in(asked, model.add_stations(model.build(trains)), trains, False)
            return

        def make() -> None:
            net: Optional[model.Network] = None
            from rstools import quietgc
            try:
                with quietgc.held():                     # (a large plan's network: no collection meanwhile)
                    net = model.add_stations(model.build(trains))
            finally:                                     # (an error is written to error.log by workers.start)
                self._bg_queue.put(("network", asked, net, trains, True))
        from tpt_qt import workers
        workers.start(make, name="tpt-network-build")

    def rest(self) -> bool:
        """Let go of the background map's shapes (made again, in a helper thread, when next painted); False while
        one is being painted."""
        if self._bg_making:
            return False
        self._background = None
        self._bg_index = None
        return True

    def wake(self) -> None:
        """Back in use after a rest: the tracks' index made again in a helper thread, not on the first zoom in."""
        net_now = self.net
        if not net_now.places:
            return

        def index_tracks() -> None:
            model.tracks_in(net_now, (0.0, 0.0, 0.0, 0.0))
        from tpt_qt import workers
        workers.start(index_tracks)
        self._paint_background()

    def busy(self) -> List[str]:
        """What is still being made for the map, for its progress bar: 'railway' (the network and its trains),
        'background' (the background map's shapes), 'booked' (each train's booked tracks), 'detail' (the signals,
        points and platforms shown zoomed in) and 'layers' (an overlay such as line speeds)."""
        out = []
        if self._making():
            out.append("railway")
        if self.background_on and self._bg_making and self._background_shapes() is None:
            out.append("background")
        if self._booking:
            out.append("booked")
        if self._detail_making:
            out.append("detail")
        if self._layers_making:
            out.append("layers")
        return out

    def routes_coming(self) -> None:
        """The page is reading a large plan and will give its trains (set_routes) when it has: what waits for the
        network (when_made) waits for that one, not the empty one shown meanwhile (5.0.74: *Show it on the
        network* and the checks' marks did nothing on a large plan opened straight on the network)."""
        self._routes_due = True

    def _making(self) -> bool:
        """A network asked for is still being made in a helper thread, or its trains are still being read."""
        return self._routes_due or self._made_done != self._made_asked

    def when_made(self, then: Callable[[], None]) -> None:
        """Run `then` once the network asked for is shown: now, or when the helper thread making it is done."""
        if self._making():
            self._when_made.append(then)
        else:
            then()

    def _network_in(self, asked: int, net: Optional[model.Network], trains: list, later: bool) -> None:
        """A network made (set_routes), shown unless another has been asked for since (None: it could not be made,
        so the one shown stays). (`trains` keeps the day's trains alive while it is made: the key is their ids.)"""
        if asked != self._made_asked:
            return                                       # (an older one, finished late: a newer one is coming)
        self._made_done = asked
        waiting, self._when_made = self._when_made, []
        if net is None:
            self._routes_key = self._shown_key           # (the same trains asked again try once more)
        else:
            self._shown_key = self._routes_key
            self._show_network(net, later)
        for then in waiting:
            then()

    def _booking_on(self, net: model.Network, done: float) -> None:
        """How far the trains of the network shown are on to their booked tracks (0 to 1), for the loading bar."""
        if net is self.net and self._booking:
            self.booked_share = done
            self.loadingStarted.emit()

    def _booked_in(self, net: model.Network, timelines: Optional[list]) -> None:
        """The trains' timelines on their booked tracks (model.booked_timelines), used if that network is still the
        one shown."""
        if net is self.net:
            self._booking, self.booked_share = False, 0.0
        if net is not self.net or not timelines or len(timelines) != len(net.routes):
            return
        net.timelines = timelines
        net.booked = True
        if net.routes:
            self.set_time(self.t)

    def _show_network(self, net: model.Network, later: bool) -> None:
        was_empty = not self.net.places
        old = self.net.routes
        picked = old[self.picked] if self.picked is not None and self.picked < len(old) else None
        followed = old[self.followed] if self.followed is not None and self.followed < len(old) else None
        shown = old[self.route_shown] if self.route_shown is not None and self.route_shown < len(old) else None
        unit_trains = [old[i] for i in self.unit_routes if i < len(old)]
        scale, dx, dy = self.map.scale_, self.map.dx, self.map.dy
        self.net = net                                   # (every station of GB, the plan's or not)
        self.spots = []                                  # (the last network's: placed again once it is all set)
        self._wide = {}
        net_now, gone = self.net, self._gone

        def index_tracks() -> None:                      # (every track's index made now, in a helper thread, not on
            got = None                                   # the first zoom in)
            try:
                model.tracks_in(net_now, (0.0, 0.0, 0.0, 0.0))
                start = time.monotonic()                 # (the background first: the two share Python, and this
                while (not self._shapes_made.is_set() and not gone.is_set()       # took 7 s of it, so the
                       and self._background_wanted()               # background came 8 s late), while its painter
                       and time.monotonic() < start + BG_FIRST):   # makes the shapes; not once the view has gone
                    if not self._bg_making and time.monotonic() > start + BG_ASKED:   # (one not asked for soon,
                        break                            # as on a closed page, is not waited for);
                    time.sleep(0.05)                     # then each train on its own booked tracks,
                from rstools import progress             # shown when ready (the bar told how far it is)
                with progress.listen(lambda f: self._bg_queue.put(("booking", net_now, f))):
                    got = None if gone.is_set() else model.booked_timelines(net_now, gone.is_set)
            finally:
                self._bg_queue.put(("booked", net_now, got))
        from tpt_qt import workers
        self._booking, self.booked_share = True, 0.0
        self._shapes_made.clear()
        workers.start(index_tracks)
        self.picked = next((i for i, r in enumerate(self.net.routes) if r is picked), None)
        self.route_shown = next((i for i, r in enumerate(self.net.routes) if r is shown), None)
        self.followed = next((i for i, r in enumerate(self.net.routes) if r is followed), None)
        if self.unit_routes:                             # the unit's trains found again in the new list (by
            now = {id(r): i for i, r in enumerate(self.net.routes)}   # the train, not its old place); gone ones
            self.unit_routes = [now[id(r)] for r in unit_trains if id(r) in now]   # left out
            if not self.unit_routes:
                self.unit_shown, self.follow_unit = "", False
        x0, y0, x1, y1 = self.net.box
        self.map.set_page([], [], QRectF(x0 - 20, y0 - 20, x1 - x0 + 40, y1 - y0 + 40))
        self._colour_trains()
        if was_empty:
            self.fit()
        else:
            self.map.set_view(scale, dx, dy)
        self._static()
        self.set_time(self.t)
        if later:
            self.networkMade.emit()

    def recolour(self, colours: Dict[str, str]) -> None:
        self._set_colours(colours)
        self._colour_trains()
        self._static()
        self.set_time(self.t)
        self._paint_background()

    def _set_colours(self, colours: Dict[str, str]) -> None:
        """The map's colours: the theme's, with the background map's land in place of the plain background (so
        the lines' casings and the stations' rings match it) and its sea round it, when it is shown."""
        self._theme = dict(colours)
        self.colours = dict(colours)
        sea = colours["background"]
        if self.background_on:
            from tpt_qt.trackmap.basemap import colours_for
            bg = colours_for(colours["background"])
            self.colours["background"], sea = bg["land"], bg["sea"]
        self.quick.setColor(QColor(sea))
        self.map.overlay.set_outline(QColor(self.colours["background"]))

    # ------------------------------------------------------------------------------------------- background map
    def set_background(self, on: bool) -> None:
        """The background map (coast, towns, rivers, roads, place names) under the network, or not."""
        if on == self.background_on:
            return
        self.background_on = on
        self._set_colours(self._theme or self.colours)
        self._colour_trains()
        if self.net.places:
            self._static()
            self.set_time(self.t)
        self._paint_background()
        self._credit()

    def _background_wanted(self) -> bool:
        """The background map is shown but its shapes are not made yet (read from helper threads too)."""
        import os

        from rstools.network import basemap
        return (self.background_on and bool(self.net.north) and self._background_shapes() is None
                and os.path.isfile(basemap.BASEMAP_FILE))

    def _background_shapes(self):
        """The background's shapes for this network, or None while they are still being made (in the helper thread
        that paints it: making them takes about a second)."""
        if self._background is not None and self._background.north == self.net.north:
            return self._background
        return None

    def closing(self) -> None:
        """Its page is closing: the background shapes, the booked tracks and the wait between them stop where they
        are (they took up to 11 s after the window had gone)."""
        self._gone.set()

    def _paint_background(self) -> None:
        """The background of the view (and a margin round it) painted for the zoom now, under the tracks (in a
        helper thread, which first makes the shapes when there are none for this network yet)."""
        import os

        from rstools.network import basemap
        if not self.background_on or not self.net.north or not os.path.isfile(basemap.BASEMAP_FILE):
            self._bg_asked += 1                          # (a painting still under way is not shown)
            self.map.backdrop.set_image(None, QRectF())
            return
        bg = self._background_shapes()
        if self.map.width() <= 0:
            self._bg_asked += 1                          # (a painting still under way is not shown)
            self.map.backdrop.set_image(None, QRectF())
            return
        from tpt_qt.trackmap.basemap import MARGIN, around, colours_for
        x0, y0 = self.map.to_page(0, 0)
        x1, y1 = self.map.to_page(self.map.width(), self.map.height())
        box = around((x0, y0, x1, y1))
        ratio = self.devicePixelRatioF() if hasattr(self, "devicePixelRatioF") else 1.0
        size = (self.map.width() * (1 + 2 * MARGIN) * ratio, self.map.height() * (1 + 2 * MARGIN) * ratio)
        scale, colours = self.map.scale_, colours_for(self._theme.get("background", "#FFFFFF"))
        self._bg_asked += 1
        asked = self._bg_asked

        north, gone = self.net.north, self._gone
        if self._bg_making:                              # (one painting at a time: Qt's shapes are not safe to draw
            self._bg_again = True                        # from two threads at once; the view now is painted next)
            return
        self._bg_making = True

        def paint() -> None:                             # (in a helper thread: the window never waits for it)
            try:
                shapes = bg
                if shapes is None:
                    from tpt_qt.trackmap.basemap import Background
                    try:
                        shapes = Background(basemap.load(keep=False), north, stop=gone.is_set)
                    finally:
                        self._shapes_made.set()          # (the booked tracks wait no longer, made or not)
                if gone.is_set():
                    return
                self._bg_queue.put(("background", asked, shapes.render(box, size, scale, colours), box, shapes))
            except Exception as exc:                     # logged; the next view is painted again
                from tpt_qt.trackmap.basemap import Stopped
                if isinstance(exc, Stopped):
                    return                               # (the view has gone: nothing to paint for)
                from rstools import errorlog
                errorlog.note_once("The background map could not be painted", exc)
                self._bg_queue.put(("background", asked, None, box, None))
        from tpt_qt import workers
        workers.start(paint)

    def _background_in(self, asked: int, image, box, shapes) -> None:
        """A background painted: shown, unless the view has been asked for again since (or it was turned off)."""
        from tpt_qt.trackmap.basemap import rect_of
        self._bg_making = False
        if shapes is not None and shapes.north == self.net.north:
            self._background = shapes                    # (the place names come from them too)
        if self._bg_again:                               # (moved again while it was painted: the view now next)
            self._bg_again = False
            self._paint_background()
            return
        if image is not None and asked == self._bg_asked and self.background_on:
            self.map.backdrop.set_image(image, rect_of(box))

    def _colour_trains(self) -> None:
        default = style.UNIT[0]
        dark = QColor(self.colours.get("background", "#FFFFFF")).lightnessF() < 0.5
        loads = None
        if self.crowding:
            from rstools.crowding import expected_loads, load_colour
            loads = expected_loads()

        def colour(r) -> str:
            if loads is not None:
                got = load_colour(r.train, r.start, loads)      # (its first time: a value, not a call)
                if got is not None:
                    return got
                return "#9AA5B8"                         # (not counted)
            return model.colour_of(r, default, self.op_colours) if self.operator_colours else default
        self._train_colours = [_rgb(_seen_on(colour(r), dark)) for r in self.net.routes]

    def _static(self) -> None:
        """The railway's lines along their real way, each as wide as it is busy, over a casing of the map's own
        colour (so lines that cross stay clear); the stations and other points as dots; their names."""
        net, c = self.net, self.colours
        line, back = _rgb(c.get("running", "#6E6E80")), _rgb(c.get("background", "#FFFFFF"))
        busiest = max(net.traffic.values(), default=0)
        casing, lines = [], []
        faint: list = []
        self._track_mode, self._built_box = self._wanted_tracks(), None
        if self._track_mode:                             # the railway itself: faint under the plan's lines, or plain
            pale = _mix(line, back, 0.6) if self.plan_lines and net.routes else line
            width = 1.0 if self.plan_lines and net.routes else 1.4
            unused = _mix(line, back, 0.8 if self.plan_lines and net.routes else 0.62)   # (out of use, heritage)
            if self._track_mode == "tracks":             # zoomed in: every track round the view
                self._built_box = self._around_view()
                drawn = model.marked_tracks_in(net, self._built_box)
            else:                                        # zoomed out: a line for each route
                drawn = model.overview_lines(net)
            for pts, out_of_use in drawn:
                colour, wide = (unused, 1.0) if out_of_use else (pale, width)
                for (ax, ay), (bx, by) in zip(pts, pts[1:]):
                    faint.append((ax, ay, bx, by, wide, colour))
        hours = model.busiest_hours(net) if self.tph else {}
        bands = [_rgb(x) for x in style.TPH_COLOURS]
        seated: dict = {}
        if self.seats and not self.tph:
            from rstools.mapdata.seats import line_seats, seat_band
            from rstools.statspack.fleet import FleetTable
            seated = {k: seat_band(v) for k, v in line_seats(net.routes, net.places, FleetTable.load()).items()}
        if self.national is not None and self.national_on:    # every route: its busiest hour's trains
            casing += self._national_lines(back)
        for key in net.lines if self.plan_lines else ():
            pts = net.shapes.get(key) or [net.places[key[0]], net.places[key[1]]]
            width = model.line_width(net.traffic.get(key, 0), busiest)
            colour = (bands[model.tph_band(hours.get(key, 0))] if self.tph else
                      bands[seated.get(key, 0)] if self.seats else line)
            for (ax, ay), (bx, by) in zip(pts, pts[1:]):
                casing.append((ax, ay, bx, by, width + 2.5, back))
                lines.append((ax, ay, bx, by, width, colour))
        over = self._speed_lines() if self.speed_overlay else []
        if over:                                         # (the plan's lines pale under line speeds or gradients)
            lines = [(ax, ay, bx, by, w, _mix(col, back, 0.7)) for ax, ay, bx, by, w, col in lines]
        self.map.lines.set_lines(faint + casing + lines + over, max(self.map.scale_, 1e-6), later=True)
        self._ink_lines, self._ink, self._room_kept = faint + lines, None, (0.0, {})
        self._ink_sorted = None
        busy = {t for t, _n in net.stops.most_common(NAMES_ALWAYS) if _n}
        self._marks = sorted(((net.places[t], t in busy, True, not net.stops[t], t) for t in net.places
                              if net.stations.get(t)), key=lambda m: m[1])
        self._marks += [(net.places[t], False, False, False, t) for t in net.places if not net.stations.get(t)]
        self._names()
        self._overview()
        self._credit()

    def _credit(self) -> None:
        """The credit for the map data drawn now (rstools.network.credits), in the bottom left corner."""
        import os

        from rstools.network import basemap, credits, overlays
        source = overlays.SOURCE.get(self.speed_overlay, "") if self.speed_overlay else ""
        background = self.background_on and bool(self.net.north) and os.path.isfile(basemap.BASEMAP_FILE)
        self.credit.set_lines(credits.map_credit(self._track_mode, source, background), self.colours)

    def _layer(self, source: str):
        """An overlay source's pieces (rstools.network.overlays.layer) if read for this network, else None (and
        read in a helper thread, drawn when they come)."""
        north = self.net.north
        if source == "tps":
            if self._speeds is not None and self._speeds_north == north:
                return self._speeds
        elif (source, north) in self._layers:
            return self._layers[(source, north)]
        self._read_layer(source)
        return None

    def _speed_lines(self) -> list:
        """The overlay chosen (line speeds, gradients, electrification, signalling, signal spacing or curves),
        each piece in its own colour: those round the view when zoomed in, every one zoomed out (joined into
        longer strokes, made once a choice)."""
        from rstools.network import linespeed, overlays
        kind = self.speed_overlay
        look = self._layer(overlays.SOURCE.get(kind, "tps"))
        if look is None:
            return []
        unknown = _rgb(self.colours.get("running", "#6E6E80"))
        pick, widths = overlays.colour_of(kind, self._dark()), overlays.widths(kind)
        wide = {_rgb(c): w for c, w in widths.items()}   # (the second cue beside the colour: see overlays.widths)
        made: Dict[str, RGB] = {}

        def colour_of(p) -> RGB:
            hexed = pick(p)
            if hexed is None:
                return unknown
            got = made.get(hexed)
            if got is None:
                got = made[hexed] = _rgb(hexed)
            return got
        dots = kind == "spacing"
        zoomed = self._speeds_zoomed = self.map.scale_ >= model.TRACKS_FROM
        if zoomed:                                       # (round the view: each piece as it is)
            self._built_box = self._built_box or self._around_view()
            found = [(p, colour_of(p)) for p in look.in_box(self._built_box)]
            return [(p.x0, p.y0, p.x1, p.y1, overlays.SIGNAL_DOT if dots else 2.2 * wide.get(c, 1.0), c)
                    for p, c in found]
        key = (kind, unknown, self._dark())
        if self._speeds_coarse[0] != key:                # (zoomed out: every piece, joined up, made once a choice)
            if dots:
                strokes = [(p.x0, p.y0, p.x1, p.y1, 3.0, colour_of(p)) for p in look.pieces if p.value]
            else:
                strokes = [(x0, y0, x1, y1, 1.6 * wide.get(cast(RGB, c), 1.0), cast(RGB, c))
                           for x0, y0, x1, y1, c in linespeed.coarse(look.pieces, colour_of)]
                strokes.sort(key=lambda s: s[4])         # (tracks side by side are one line here: the widest band
                #                                          over the rest, never a wide one edging a narrow one)
            self._speeds_coarse = (key, strokes)
        return self._speeds_coarse[1]

    def _dark(self) -> bool:
        return QColor(self.colours.get("background", "#FFFFFF")).lightnessF() < 0.5

    def _detail_colours(self) -> Dict[str, str]:
        """The railway's own details' colours, toned down so the lines and trains stand before them (the key's
        too)."""
        c = self.colours
        back, ink = c.get("background", "#FFFFFF"), c.get("map_text", "#404040")
        return {"tunnels": style.mixed(ink, back, 0.2),
                "bridges": style.mixed(style.CROSSING_MARK, c.get("running", "#6E6E80"), BRIDGE_QUIET),
                "platforms": style.mixed(style.PLATFORM_NET, back, PLATFORM_QUIET)}

    def key_shown(self) -> Any:
        """What the map draws now, for its key (rstools.trackmap.mapkey.Shown)."""
        from rstools.trackmap.mapkey import Shown
        k, c = self.map.scale_, self.colours
        live = bool(self.live) and not self.live_show_plan
        return Shown(dark=self._dark(), overlay=self.speed_overlay, tph=self.tph and self.plan_lines,
                     national=self.national is not None and self.national_on, seats=self.seats and self.plan_lines,
                     crowding=self.crowding and not live, possessions=bool(self.bands),
                     restrictions=any(r.how == _EXACT for r in self.restrictions),
                     restrictions_near=any(r.how != _EXACT for r in self.restrictions),
                     breaches=bool(self.breaches),
                     layers=tuple(name for name, items in self.extra.items() if items),
                     states=tuple(sorted({m.state for m in self.stabled + self.marks})),
                     heard=tuple(sorted({"track" if m.kind == "track" else "signal" for m in self.signalling}))
                     if k >= model.POINTS_FROM else (),
                     details=self.detail and k >= model.POINTS_FROM, signs=self.signs,
                     ink=c.get("map_text", "#404040"), line=c.get("running", "#6E6E80"),
                     back=c.get("background", "#FFFFFF"), detail_colours=self._detail_colours())

    def key_sections(self) -> list:
        from rstools.trackmap.mapkey import sections
        return sections(self.key_shown())

    def _key_now(self) -> None:
        """The key made again when what it explains has changed (asked each time the map is drawn)."""
        shown = self.key_shown()
        if shown != self._key_for:
            from rstools.trackmap.mapkey import sections
            self._key_for = shown
            self.key.set_sections(sections(shown), self.colours)

    def _read_speeds(self) -> None:
        """TPS's pieces of track read in a helper thread (for line speeds and gradients, and Live's cards)."""
        self._read_layer("tps")

    def _read_layer(self, source: str) -> None:
        north = self.net.north
        if source in self._layers_making or not north:
            return
        if source == "tps" and self._speeds is not None and self._speeds_north == north:
            return
        if source != "tps" and (source, north) in self._layers:
            return
        self._layers_making.add(source)
        self.loadingStarted.emit()

        def read() -> None:
            from rstools.network import overlays
            try:
                look = overlays.layer(source, north, apart=True)   # (TPS's fit: in a helper process)
            except Exception as exc:                     # logged; shown as nothing to draw
                from rstools import errorlog
                errorlog.note_once("A map overlay could not be read", exc)
                look = None
            self._bg_queue.put(("speeds", north, look, source))
        from tpt_qt import workers
        workers.start(read)

    def _make_detail(self) -> None:
        """The shipped details (points, signals, platforms...) sorted for this railway in a helper thread: about two
        seconds the first time, which would hold the window still as it is zoomed in."""
        if self._detail_making:
            return
        self._detail_making = True
        self.loadingStarted.emit()
        net = self.net

        def make() -> None:
            try:
                model.make_detail(net, apart=True)          # (sorted in a helper process)
            except Exception as exc:                     # logged; shown as no details
                from rstools import errorlog
                errorlog.note_once("The map's details could not be read", exc)
            self._bg_queue.put(("detail",))
        from tpt_qt import workers
        workers.start(make)

    def _detail_in(self) -> None:
        self._detail_making = False
        if model.detail_made(self.net):
            self._draw()

    def _speeds_in(self, north: float, look, source: str = "tps") -> None:
        """An overlay's pieces read (in a helper thread): drawn, if still wanted."""
        from rstools.network import overlays
        self._layers_making.discard(source)
        if source == "tps":
            self._speeds, self._speeds_north = look, north
        else:
            self._layers[(source, north)] = look
        if (look is not None and self.speed_overlay and overlays.SOURCE.get(self.speed_overlay) == source
                and north == self.net.north):
            self._speeds_coarse = (None, [])
            self._static()

    def speed_at(self, here: Tuple[float, float]):
        """The overlay's piece under a point of the map while one is shown (or None)."""
        from rstools.network import overlays
        if not self.speed_overlay:
            return None
        source = overlays.SOURCE.get(self.speed_overlay, "tps")
        look = self._speeds if source == "tps" else self._layers.get((source, self.net.north))
        if look is None:
            return None
        return look.nearest(here[0], here[1], max(self._reach(6), 0.05))

    def _rescaled(self) -> None:
        """After a zoom or a move: the lines' width for the new scale and the names that can be read at it (the
        railway drawn again as the zoom passes model.TRACKS_FROM, or when the view has moved off the tracks drawn
        round it)."""
        mode = self._wanted_tracks()
        box = self._built_box
        zoomed = self.map.scale_ >= model.TRACKS_FROM
        if (mode != self._track_mode or (mode == "tracks" and box is not None and not self._inside(box))
                or (self.speed_overlay and (zoomed != self._speeds_zoomed or zoomed and (box is None or
                                                                                    not self._inside(box))))):
            self._static()
            return
        self.map.lines.set_scale(max(self.map.scale_, 1e-6))
        self._names()

    @property
    def _tracks_on(self) -> bool:
        return bool(self._track_mode)

    def _wanted_tracks(self) -> str:
        """What the railway layer draws now: every track round the view zoomed in (with Show's details), a line for
        each route zoomed out when there are no plan's lines to show (they are off, or there is no plan), else
        nothing."""
        plain = not self.plan_lines or not self.net.routes
        if self.map.scale_ >= model.TRACKS_FROM and (self.detail or plain):
            return "tracks"
        return "routes" if plain else ""

    def _around_view(self) -> Tuple[float, float, float, float]:
        """The view's box (network units) with a view's width and height more on every side."""
        x0, y0 = self.map.to_page(0, 0)
        x1, y1 = self.map.to_page(self.map.width(), self.map.height())
        w, h = x1 - x0, y1 - y0
        return x0 - w, y0 - h, x1 + w, y1 + h

    def _inside(self, box: Tuple[float, float, float, float]) -> bool:
        x0, y0 = self.map.to_page(0, 0)
        x1, y1 = self.map.to_page(self.map.width(), self.map.height())
        return box[0] <= x0 and box[1] <= y0 and x1 <= box[2] and y1 <= box[3]

    def _names(self) -> None:
        """The places' names in screen pixels (sharp at any zoom), the busiest first, each left out where it would
        overlap one already written or share its place with another (a siding at its station)."""
        from tpt_qt.trackmap.window import _font
        net, k = self.net, max(self.map.scale_, 1e-6)
        ink = _rgb(self.colours.get("map_text", "#404040"))
        quiet = _mix(ink, _rgb(self.colours.get("background", "#FFFFFF")), 0.35)
        px = 11
        metrics = QFontMetricsF(_font(px))
        key = (id(net), len(net.places), id(net.stops), sum(net.stops.values()))
        if self._name_order[0] != key:                   # (sorted once for each network and plan, not every frame)
            self._name_order = (key, sorted(net.places, key=lambda t: (not net.stations.get(t), -net.stops[t], t)))
        order = self._name_order[1]
        w, h = self.map.width(), self.map.height()
        cell = 64.0
        grid: Dict[Tuple[int, int], List[Tuple[float, float, float, float]]] = {}    # names written, by screen cell
        spots = set()
        words: list = []
        boxes: list = []                                 # (the stations' names written: Live's headcodes clear them)
        named: set = set()

        def cells_of(box) -> list:
            return [(i, j) for i in range(int(box[0] // cell), int(box[2] // cell) + 1)
                    for j in range(int(box[1] // cell), int(box[3] // cell) + 1)]

        def clear(box) -> bool:
            return not any(box[0] < b[2] and b[0] < box[2] and box[1] < b[3] and b[1] < box[3]
                           for c in cells_of(box) for b in grid.get(c, ()))

        def take(box) -> None:
            for c in cells_of(box):
                grid.setdefault(c, []).append(box)
        written: Dict[str, List[Tuple[str, float, float]]] = {}       # stations' names written, by first word
        scale, dx, dy = self.map.scale_, self.map.dx, self.map.dy      # (map.to_screen, without a call a place)
        low_x, high_x, low_y, high_y = -NAMES_MARGIN, w + NAMES_MARGIN, -NAMES_MARGIN, h + NAMES_MARGIN
        stations, places = net.stations, net.places
        every = k >= ALL_FROM
        room = self._room()
        sides = self._name_sides
        for tip in order if every or k >= NAMES_FROM else ():
            station = stations.get(tip, False)
            if not (station or every):                   # (the plan's stations as the rest)
                continue
            place = places[tip]
            sx, sy = place[0] * scale + dx, place[1] * scale + dy
            if not (low_x <= sx <= high_x and low_y <= sy <= high_y) or place in spots:
                continue                                 # (those just off the screen too: they keep their room, so
            text = net.names.get(tip, tip)               # a pan does not change which are written, and are ready)
            wide = self._wide.get(tip)
            if wide is None:
                wide = self._wide[tip] = metrics.horizontalAdvance(text)
            half = metrics.height() / 2
            ring = (sx - RING_ROOM, sy - RING_ROOM, sx + RING_ROOM, sy + RING_ROOM)
            if station and not clear(ring):              # (its ring would sit on a name already written)
                continue
            right = (sx + 7, sy - half, sx + 9 + wide, sy + half)
            left = (sx - 9 - wide, sy - half, sx - 7, sy + half)
            # Right of its place, else left of it, as ever, where no line runs through the name there; else
            # above or below it, or off one of its corners: the first of them free of the lines, else the one
            # the least line runs through (5.0.79; 5.0.77 went by which way the line ran at the station).
            box, least, side = None, 0.0, 0
            was = sides.get(tip, 0)                      # (the side it had comes first, so a name does not change
            for n in ((was,) + tuple(i for i in range(8) if i != was)) if was else range(8):   # sides at each zoom)
                if n == 0:
                    b = right
                elif n == 1:
                    b = left
                elif n < 4:
                    y = sy - 7 - 2 * half if n == 2 else sy + 7
                    b = (sx - wide / 2 - 1, y, sx + wide / 2 + 1, y + 2 * half)
                else:
                    x = sx + 5 if n in (4, 5) else sx - 7 - wide
                    y = sy - 5 - 2 * half if n in (4, 6) else sy + 5
                    b = (x, y, x + wide + 2, y + 2 * half)
                if not clear(b):
                    continue
                through = room((tip, n), b)
                if box is None or through < least:
                    box, least, side = b, through, n
                if through <= NAME_FREE:
                    break
            if box is None:
                continue
            sides[tip] = side
            take(box)
            if station:
                take(ring)
                named.add(tip)
                low = text.casefold()
                written.setdefault(low.split(" ", 1)[0], []).append((low, sx, sy))
            spots.add(place)
            boxes.append(box)
            calls = station and net.stops[tip] > 0
            words.append(((box[0] + box[2]) / 2 + (1 if side == 0 else -1 if side == 1 else 0),
                          (box[1] + box[3]) / 2, text, px, ink if station else quiet, calls, sx, sy))
        self._named = named
        bg = self._background if self.background_on else None
        if bg is not None:                               # the background's place names, under the stations', quiet
            x0, y0 = self.map.to_page(-NAMES_MARGIN, -NAMES_MARGIN)
            x1, y1 = self.map.to_page(w + NAMES_MARGIN, h + NAMES_MARGIN)
            strong = _rgb(self.colours.get("label_text", "#202020"))      # (cities and towns: read across the lines)
            soft = _mix(ink, _rgb(self.colours.get("background", "#FFFFFF")), 0.2)
            for px_, py_, kind, text in self._bg_names(bg, (x0, y0, x1, y1), k):
                size = (14, 13, 11, 10, 10)[kind]
                bold = kind <= 1
                sx, sy = self.map.to_screen((px_, py_))
                wide = self._bg_wide.get((text, size))
                if wide is None:
                    metrics_ = self._metrics.get(size)
                    if metrics_ is None:
                        metrics_ = self._metrics[size] = QFontMetricsF(_font(size))
                    wide = self._bg_wide[(text, size)] = metrics_.horizontalAdvance(text)
                half = wide / 2
                box, least = None, 0.0                   # (where it is, else just above or below it, where a
                for n, up in enumerate((0.0, -size, size) if not bold else CITY_MOVES):   # line runs through it;
                    up = up * size if bold else up       # a city's or large town's, further, where names stand)
                    b = (sx - half, sy + up - size / 2, sx + half, sy + up + size / 2)
                    if not clear(b):
                        continue
                    through = room((px_, py_, text, n), b) if not bold else 0.0
                    if box is None or through < least:
                        box, least = b, through
                    if through <= NAME_FREE:
                        break
                if box is None:
                    continue
                sy = (box[1] + box[3]) / 2
                if not bold and self._station_says(written, text, sx, sy):
                    continue                             # (a town beside its own station: the name once)
                take(box)
                words.append((sx, sy, text, size, _mix(strong, soft, 0.35) if kind <= 1 else soft, kind <= 1))
        self._words = words
        self._name_boxes = (self._view_now(), boxes)
        self._draw()

    def _room(self) -> Callable[[Any, Tuple[float, float, float, float]], float]:
        """room(key, box): the pixels of the railway's drawn lines running through a name's box on the screen
        (rstools.network.nameroom). Worked out once for each name's box at a zoom (`key` names the box), so a move
        costs nothing; the lines are filed again when the zoom has changed much, or other lines are drawn."""
        scale, dx, dy = max(self.map.scale_, 1e-9), self.map.dx, self.map.dy
        if self._room_kept[0] != scale:
            self._room_kept = (scale, {})
        kept = self._room_kept[1]

        def room(key: Any, box: Tuple[float, float, float, float]) -> float:
            got = kept.get(key)
            if got is None:
                ink = self._ink
                if ink is None or not 1 / INK_AGAIN <= scale / ink[0] <= INK_AGAIN or not self._inside(ink[1]):
                    if self._ink_sorted is None:
                        self._ink_sorted = nameroom.Sorted(self._ink_lines, INK_SQUARE)
                    x0, y0 = self.map.to_page(0, 0)      # (the lines round the view only, half a view more each
                    x1, y1 = self.map.to_page(self.map.width(), self.map.height())      # way: not all the railway's)
                    around = (x0 - (x1 - x0) / 2, y0 - (y1 - y0) / 2, x1 + (x1 - x0) / 2, y1 + (y1 - y0) / 2)
                    ink = self._ink = (scale, around,
                                       nameroom.Ink(self._ink_sorted.near(around), INK_CELL / scale, around))
                got = kept[key] = ink[2].through(((box[0] - dx) / scale, (box[1] - dy) / scale,
                                                  (box[2] - dx) / scale, (box[3] - dy) / scale)) * scale
            return got
        return room

    @staticmethod
    def _station_says(written: Dict[str, List[Tuple[str, float, float]]], text: str, sx: float, sy: float) -> bool:
        """Whether a station's name written within SAME_NAME_NEAR pixels already says a town's name: the same
        name, or one that starts with it ('Crowborough', 'Leigh (Kent)' for Leigh)."""
        low = text.casefold()
        return any((name == low or name.startswith(low + " ")) and math.hypot(x - sx, y - sy) <= SAME_NAME_NEAR
                   for name, x, y in written.get(low.split(" ", 1)[0], ()))

    def _names_now(self) -> list:
        """The places' names for the view now. While the map moves they are not written afresh (that is done once it
        stops), but a Live train's glide draws every frame: the names written for the view before are moved with
        the map, each at its point and its own size, or they stood still on the screen while the map moved."""
        view = self._name_boxes[0]
        now = self._view_now()
        if view is None or view == now or not self._words or view[0] <= 0:
            return self._words
        from tpt_qt.trackmap.scene import words_moved
        k = now[0] / view[0]
        return words_moved(self._words, k, now[1] - k * view[1], now[2] - k * view[2])

    def _bg_names(self, bg: Any, box: Tuple[float, float, float, float], k: float) -> list:
        """The background's place names in the box shown at this zoom, the largest places first, found from a grid
        of them made once, so a pan or zoom looks at the few cells in view
        and only the kinds shown, not every name of Great Britain."""
        from tpt_qt.trackmap.basemap import NAME_FROM
        idx = self._bg_index
        if idx is None or idx[0] is not bg:
            names = bg.names
            if not names:
                return []
            ox, oy = min(n[0] for n in names), min(n[1] for n in names)
            span = max(max(n[0] for n in names) - ox, max(n[1] for n in names) - oy, 1.0)
            cell = span / 64
            grids: Dict[int, Dict[Tuple[int, int], List[int]]] = {}
            for i, n in enumerate(names):
                grids.setdefault(n[2], {}).setdefault((int((n[0] - ox) // cell), int((n[1] - oy) // cell)), []
                                                      ).append(i)
            idx = self._bg_index = (bg, ox, oy, cell, grids)
        _bg, ox, oy, cell, grids = idx
        x0, y0, x1, y1 = box
        i0, i1 = int((x0 - ox) // cell), int((x1 - ox) // cell)
        j0, j1 = int((y0 - oy) // cell), int((y1 - oy) // cell)
        found: List[int] = []
        for kind, grid in grids.items():
            if k < NAME_FROM[kind]:
                continue
            if (i1 - i0 + 1) * (j1 - j0 + 1) >= len(grid):
                found.extend(i for got in grid.values() for i in got)
            else:
                for i in range(i0, i1 + 1):
                    for j in range(j0, j1 + 1):
                        found.extend(grid.get((i, j), ()))
        names = bg.names
        return [names[i] for i in sorted(found)
                if x0 <= names[i][0] <= x1 and y0 <= names[i][1] <= y1]

    def _draw(self) -> None:
        """What moves with the time, in screen pixels over the lines: the way of the train whose route is shown,
        each running train's tail (where it was over the last minutes, so it shows which way it is going), the
        stations as rings and other points as dots, the trains as dots of their operator's colour (the one picked
        larger, over the rest), then the places' names. Only what is in view is drawn."""
        net, k = self.net, max(self.map.scale_, 1e-6)
        w, h = self.map.width(), self.map.height()
        c = self.colours
        back, ink = _rgb(c.get("background", "#FFFFFF")), _rgb(c.get("map_text", "#404040"))
        line = _rgb(c.get("running", "#6E6E80"))
        to = self.map.to_screen

        edge = 12.0 if self.is_playing() else NAMES_MARGIN    # (still, just off the screen too: a pan shows it
        #                                                       already there; playing, each frame is drawn anew)

        def seen(x: float, y: float, pad: float = edge) -> bool:
            return -pad <= x <= w + pad and -pad <= y <= h + pad
        f = _Frame(net, k, w, h, back, ink, line, to, seen)
        polys: list = []
        extra_dots, tsr_words = self._draw_data_lines(f, polys)
        dots: list = list(extra_dots)
        words: list = list(tsr_words)
        self._signals_merged = set()
        if self.detail and k >= model.POINTS_FROM and not model.detail_made(net):
            self._make_detail()                          # (sorted in a helper thread the first time: drawn then)
        elif self.detail and k >= model.POINTS_FROM:    # the railway's points, track ends and mileposts
            self._draw_detail(f, polys, dots, words)
        self._draw_places(f, dots)
        self._draw_results(f, dots, words)
        self._draw_plan_trains(f, polys, dots)
        self._draw_learned_signals(f, polys, dots)
        self._base = (polys, dots, words + self._names_now())   # (all but the real trains: kept for their glide's
        self._base_view = self._view_now()               # frames, with the view they were placed for)
        self._draw_live()
        self._key_now()

    def _draw_data_lines(self, f: _Frame, polys: list) -> Tuple[list, list]:
        """The lines under the places and trains: possessions, other data's layers, temporary speed
        restrictions, a unit's day and the route shown. Returns (the layers' dots, the restrictions' speeds)
        for the dots and words that follow."""
        net, k, back, to, seen = f.net, f.k, f.back, f.to, f.seen
        if self.bands:                                   # Section 4 possessions: grey, amber in force, red clashing
            from rstools.mapdata.possessions import CLASH, ON, state_at
            minute = int(self.day * 1440 + self.t // 60)
            shade = {ON: _rgb(style.POSSESSION_ON), CLASH: _rgb(style.POSSESSION_CLASH)}
            wide = k >= NAMES_FROM                       # (zoomed out, thinner: many sections side by side)
            for band in self.bands:
                state = state_at(band, minute)
                colour = shade.get(state, _mix(_rgb(style.POSSESSION_ON), back, 0.75))
                polys.append(([to(p) for p in band.path], (9.0 if state != "off" else 7.0) if wide else
                              (4.0 if state != "off" else 3.0), colour))
        extra_dots: list = []
        for items in self.extra.values():                # other data's layers: a colour and width for each level
            for st in items:
                way = [to(p) for p in st.way]
                if not any(seen(x, y, 200) for x, y in way):
                    continue
                colour = _rgb(st.colour)
                if len(way) == 1:
                    extra_dots.append((way[0][0], way[0][1], 4.0 + st.level, colour, back))
                else:
                    polys.append((way, (3.0 + 1.5 * st.level) if k >= NAMES_FROM else (2.0 + 0.6 * st.level),
                                  colour))
        tsr_words: list = []
        if self.restrictions:                            # temporary speed restrictions: red along the rails
            tsr_red = _rgb(style.POSSESSION_CLASH)
            for got in self.restrictions:
                way = [to(p) for p in got.way]
                if len(way) > 1 and any(seen(x, y, 200) for x, y in way):
                    thick = 6.0 if k >= NAMES_FROM / 2 else 4.0
                    if got.how == _EXACT:
                        polys.append((way, thick, tsr_red))
                    else:                                # (its exact place is not held: dashed)
                        polys.extend((piece, thick, tsr_red) for piece in dashes(way, 2.0 * thick, 1.5 * thick))
                    if k >= NAMES_FROM / 2:
                        mx, my = way[len(way) // 2]
                        sp = got.restriction.passenger or got.restriction.freight
                        if sp:
                            tsr_words.append((mx, my - 10, f"{sp}", 9, tsr_red, True, mx, my))
        if self.unit_routes:                             # a unit's whole day, its trains one after another
            day_ink = _mix(_rgb(style.PICKED), back, 0.6)
            for i in self.unit_routes:
                if i < len(net.timelines):
                    way = [to(p) for p in model.route_way(net, i)]
                    if len(way) > 1:
                        polys.append((way, 4.0, day_ink))
        if self.plan_shown:                              # a national train's planned way
            way = [to(p) for p in self.plan_shown]
            if len(way) > 1:
                polys.append((way, 6.0, _mix(_rgb(style.PICKED), back, 0.35)))
        if self.route_shown is not None and self.route_shown < len(net.timelines):
            way = [to(p) for p in model.route_way(net, self.route_shown)]
            if len(way) > 1:
                polys.append((way, 6.0, _mix(_rgb(style.PICKED), back, 0.35)))
        return extra_dots, tsr_words

    def _draw_detail(self, f: _Frame, polys: list, dots: list, words: list) -> None:
        """The railway's own details round the view, zoomed in: points, track ends, tunnels, bridges, platforms
        and their numbers, signals, crossings and mileposts, the labels written where they are clear."""
        net, k, w, h, back, ink, line, to = f.net, f.k, f.w, f.h, f.back, f.ink, f.line, f.to
        x0, y0 = self.map.to_page(-NAMES_MARGIN, -NAMES_MARGIN)       # (just off the screen too, as the names)
        x1, y1 = self.map.to_page(w + NAMES_MARGIN, h + NAMES_MARGIN)
        got = model.detail_in(net, (x0, y0, x1, y1), k)
        pts_ink = _mix(line, ink, 0.4)
        grown = min(1.0, max(0.0, (k - model.POINTS_FROM) / (DETAIL_FULL - model.POINTS_FROM)))
        f.grown = grown
        for p, links in got.points if self.signs else ():
            x, y = to(p)
            dots.append((x, y, (1.7 + 0.7 * grown) if links == 4 else (1.3 + 0.5 * grown), pts_ink, None))
        for p in got.ends:
            x, y = to(p)
            dots.append((x, y, 1.2 + 0.4 * grown, back, pts_ink))
        shades = self._detail_colours()
        for kind, width in (("tunnels", 2.0), ("bridges", 2.0),     # (thin, over the line: a wide one hides it)
                            ("platforms", min(3.0, max(1.0, k / 30.0)))):      # (thin while they crowd)
            colour = _rgb(shades[kind])
            for pts, _name in getattr(got, kind):
                polys.append(([to(p) for p in pts], width, colour))
        signal = ink                                 # (a signal Live does not know: the map's ink, not red)
        crowd: list = []                             # (signals' numbers and mileposts: written where clear)
        if k >= model.PLATFORM_NAMES_FROM:           # platform numbers, in the platforms' colour
            plat = _mix(_rgb(style.PLATFORM_NET), ink, 0.5)
            for pts, ref in got.platforms:
                label = model.platform_label(pts, ref)
                if label is not None:
                    x, y = to(label[0])
                    crowd.append((x, y, label[1], 9, plat, False, x, y))
        self._draw_detail_signals(f, got, (x0, y0, x1, y1), dots, crowd, signal)
        crossing = _rgb(style.CROSSING_MARK)
        for p, _name in got.crossings if self.signs else ():
            x, y = to(p)
            dots.append((x, y, 2.4 + 0.6 * grown, back, crossing))
        from rstools.network.mileage import miles_chains
        quiet = _mix(ink, back, 0.45)
        for p, elr, miles in got.posts:
            x, y = to(p)
            dots.append((x, y, 1.0 + 0.4 * grown, quiet, None))
            if model.post_written(miles, k):         # (whole miles only until well zoomed in)
                text = f"{elr} {miles_chains(miles)}"
                crowd.append((x + 5 + _half(text, 8), y - LABEL_UP, text, 8, quiet, False, x, y))
        self._beside_lines(crowd, got.platforms if k >= model.PLATFORM_NAMES_FROM else ())
        crowd.sort(key=lambda c: (c[4] != signal, c[7], c[6]))   # (signals first, then by place: the same
        #                                                          ones kept wherever the view is)
        # A word is drawn about its middle: its room is from its left and baseline (5.0.77: it was taken from
        # its middle, so labels met each other and sat on their own dots), and the stations' names are kept clear.
        names_view, names = self._name_boxes
        taken = list(names) if names_view == self._view_now() else None
        keep = model.labels_apart([(c[0] - _half(c[2], c[3]), c[1] + 0.35 * c[3], c[2], c[3]) for c in crowd], taken)
        words.extend(crowd[n] for n in keep)

    def _beside_lines(self, crowd: list, platforms: Sequence = ()) -> None:
        """A signal's number or a milepost's label, written up and to the right of its dot, is moved to the left
        of it, or below it, where a line runs through it there: the first of the four free of the lines, else the
        one the least line runs through (5.0.80; as a station's name, _room). A platform's number stays on it.
        The platforms' outlines count as lines too (5.0.81), filed once for the platforms in view at a zoom."""
        room = self._room()
        scale, dx, dy = max(self.map.scale_, 1e-9), self.map.dx, self.map.dy
        shown = (scale, len(platforms), id(platforms[0][0]) if platforms else 0,
                 id(platforms[-1][0]) if platforms else 0)
        if self._plat_room[0] != shown:
            edges = [(a[0], a[1], b[0], b[1]) for pts, _ref in platforms for a, b in zip(pts, pts[1:])]
            self._plat_room = (shown, nameroom.Ink(edges, INK_CELL / scale) if edges else None, {})
        _shown, outlines, kept = self._plat_room

        def on_platforms(key: Any, box: Tuple[float, float, float, float]) -> float:
            if outlines is None:
                return 0.0
            got = kept.get(key)
            if got is None:
                got = kept[key] = outlines.through(((box[0] - dx) / scale, (box[1] - dy) / scale,
                                                    (box[2] - dx) / scale, (box[3] - dy) / scale)) * scale
            return got
        for i, c in enumerate(crowd):
            text, x, y = c[2], c[6], c[7]
            if (c[0], c[1]) == (x, y):                   # (a platform's number, on its platform)
                continue
            out, half = c[0] - x, _half(text, c[3])
            key = (text, round((x - dx) / scale, 2), round((y - dy) / scale, 2))
            best: Optional[Tuple[float, float, float]] = None
            for n, (ox, oy) in enumerate(((out, -LABEL_UP), (-out, -LABEL_UP), (out, LABEL_UP), (-out, LABEL_UP))):
                box = (x + ox - half, y + oy - 5, x + ox + half, y + oy + 5)
                through = room(key + (n,), box) + on_platforms(key + (n,), box)
                if best is None or through < best[0]:
                    best = (through, ox, oy)
                if through <= NAME_FREE:
                    break
            if best is not None and (best[1], best[2]) != (out, -LABEL_UP):
                crowd[i] = (x + best[1], y + best[2]) + tuple(c[2:])

    def _draw_detail_signals(self, f: _Frame, got, box: Tuple[float, float, float, float], dots: list,
                             crowd: list, signal: RGB) -> None:
        """The signals in `box` as dots (when Show has them), their numbers added to `crowd`; the learned
        signals drawn as one of these are noted in _signals_merged."""
        k, back, to = f.k, f.back, f.to
        x0, y0, x1, y1 = box
        if self.signs:                               # one dot a signal: TPS's, else OpenStreetMap's, in Live's
            from rstools.livefeed.onmap import SIGNAL_COLOURS     # colour where Live knows it (model)
            tps_signals = self._layer("signals")     # (read in a helper thread the first time)
            named = k >= model.SIGNAL_NAMES_FROM     # (numbers only well zoomed in: fewer labels)
            in_view = list(tps_signals.in_box((x0, y0, x1, y1))) if tps_signals is not None else []
            numbered = [((q.x0, q.y0), q.name if named else "") for q in in_view]
            learned = [m for m in self.signalling if m.kind != "track"]
            found, taken = model.signal_dots(numbered, [(p, ref if named else "") for p, ref in got.signals],
                                             learned, [q.name for q in in_view])
            self._signals_merged = {id(learned[i]) for i in taken}
            squares = self.speed_overlay == "spacing"   # (TPS's squares are drawn by the overlay then)
            for n, (p, ref, mark) in enumerate(found):
                x, y = to(p)
                if mark is not None:
                    dots.append((x, y, 2.8 + 0.7 * f.grown, _rgb(SIGNAL_COLOURS[mark.off]), back))
                elif not (squares and n < len(numbered)):
                    dots.append((x, y, 1.8 + 0.8 * f.grown, signal, back))
                if ref:
                    crowd.append((x + 6 + _half(ref, 8), y - LABEL_UP, ref, 8, signal, False, x, y))

    def _draw_places(self, f: _Frame, dots: list) -> None:
        """The stations as rings and the other points as dots."""
        k, back, ink, line, to, seen = f.k, f.back, f.ink, f.line, f.to, f.seen
        close = k >= NAMES_FROM                          # zoomed out, a quiet station is a dot and a busy one a
        self._read_extras()
        usage = self.usage
        for place, busy, station, hushed, tip in self._marks:  # small ring, so the lines are not strings of beads
            if (not station and k < ALL_FROM) or (hushed and k < NAMES_FROM):
                continue                                 # (a station no train of the plan calls at: zoomed in)
            x, y = to(place)
            if not seen(x, y):
                continue
            if not station:
                dots.append((x, y, 1.6, line, None))
            elif busy or (close and (k >= ALL_FROM or tip in self._named)):    # (round London, a ring for every
                size = (4.0 if busy else 3.0) if close else 2.5                    # station hid the lines: named ones)
                if close and tip in usage:               # (busier stations, larger rings: the year's footfall)
                    from rstools.mapdata.usage import ring as ring_size
                    size = ring_size(usage[tip])
                    if k < ALL_FROM:                 # (smaller than the trains while the stations are close)
                        size = min(size, style.train_radius(k, self.big_trains) - 1.5)
                dots.append((x, y, size, back, ink))
            else:
                dots.append((x, y, 1.8, ink, None))

    def _draw_results(self, f: _Frame, dots: list, words: list) -> None:
        """TPR breaches, units stabled overnight and other tools' results: a ring or disc and a count at each
        place."""
        net, k, back, to, seen = f.net, f.k, f.back, f.to, f.seen
        if self.breaches:                                # TPR breaches: a red ring and how many at each place
            red = _rgb(style.POSSESSION_CLASH)
            for tip, n, _what in self.breaches:
                spot = net.places.get(tip)
                if spot is None:
                    continue
                x, y = to(spot)
                if not seen(x, y):
                    continue
                dots.append((x, y, 6.0 + min(6.0, n ** 0.5), back, red))
                if k >= NAMES_FROM / 2:
                    words.append((x, y - 14, str(n), 9, red, True, x, y))
        for m in self.stabled + self.marks:              # other tools' results: a disc of the state's colour, and how
            spot = net.places.get(m.tip)                 # many are there
            if spot is None:
                continue
            x, y = to(spot)
            if not seen(x, y):
                continue
            r = 7.0 + min(7.0, m.count ** 0.5)
            dots.append((x, y, r, _rgb(m.colour), back))
            words.append((x, y, str(m.count), 9, (255, 255, 255), True))

    def _draw_plan_trains(self, f: _Frame, polys: list, dots: list) -> None:
        """The plan's trains as dots with their tails, the one picked larger and over the rest."""
        net, k, back, ink, seen = f.net, f.k, f.back, f.ink, f.seen
        picked = None
        trains: list = []
        size = style.train_radius(k, self.big_trains)
        ring = ink                                       # (a thin ring of the map text's colour inside the edge)
        sc, ox, oy = self.map.scale_, self.map.dx, self.map.dy
        tail_inks: Dict[RGB, RGB] = {}                   # (each colour's tail, worked out once a frame)
        for s in self.spots if not self.live or self.live_show_plan else ():   # (Live: the real trains alone,
            x, y = s.x * sc + ox, s.y * sc + oy                                  # unless Show asks for the plan's)
            if not seen(x, y) or (not s.standing and not self.show_moving):
                continue
            colour = self._train_colours[s.index] if s.index < len(self._train_colours) else _rgb(style.UNIT[0])
            if not s.standing and self.tails:
                tail = [(px * sc + ox, py * sc + oy) for px, py in model.trail(net, s.index, self.t, model.TRAIL_SECS)]
                if len(tail) > 1:
                    tail_ink = tail_inks.get(colour)
                    if tail_ink is None:
                        tail_ink = tail_inks[colour] = _mix(colour, back, 0.45)
                    polys.append((tail, 3.0, tail_ink))
            if not seen(x, y):
                continue
            if s.index == self.picked:
                picked = (x, y)
                continue
            edge_ring = ring
            if self.live:                                # (Live: the plan's trains faint, the real ones over them)
                colour, edge_ring = _mix(colour, back, 0.65), _mix(ring, back, 0.65)
            trains.append((x, y, size, colour, back, None, edge_ring))
        dots += trains
        if picked is not None:
            dots.append((picked[0], picked[1], size + PICKED_MORE, _rgb(style.PICKED), back, None, ring))

    def _draw_learned_signals(self, f: _Frame, polys: list, dots: list) -> None:
        """Live: the learned signals and occupied track not already drawn as a signal's own dot."""
        k, back, to, seen = f.k, f.back, f.to, f.seen
        if self.signalling and k >= model.POINTS_FROM:   # Live: learned signals, red or green, and occupied track
            from rstools.livefeed.onmap import SIGNAL_COLOURS, TRACK_COLOUR
            merged = self._signals_merged if self.detail and self.signs else set()
            for m in self.signalling:
                if id(m) in merged:                      # (drawn as the dot of the signal it is: above)
                    continue
                x, y = to((m.x, m.y))
                if not seen(x, y):
                    continue
                if m.kind == "track":
                    polys.append(([(x - 5, y), (x + 5, y)], 4.0, _rgb(TRACK_COLOUR)))
                else:
                    dots.append((x, y, 3.5, _rgb(SIGNAL_COLOURS[m.off]), back))

    def _draw_live(self) -> None:
        """The real trains over the rest of the last drawing (_draw): a glide's frame moves them alone, so only
        they are worked out again."""
        if self._base is None or self._base_view != self._view_now():
            self._draw()                                 # (moved since: all of it placed again)
            return
        polys, dots, words = self._base
        moving: list = []                                # (drawn over the rest, and alone made again)
        tags: list = []
        if self.live:                                    # real trains: arrows the way they go, coloured by lateness
            k = max(self.map.scale_, 1e-6)
            w, h = self.map.width(), self.map.height()
            pad = NAMES_MARGIN
            chosen = self.live_picked
            named = (k >= NAMES_FROM / 2 or len(self.live) < 60) and self.show_headcodes
            ink, frame = self._live_frame()
            g = (time.monotonic() - self._glide_at) / self._glide_span if self._glide_span > 0 else 1.0
            g = min(max(g, 0.0), 1.0)
            placed: list = []                            # (index, x, y, radius, picked) of the trains in view
            for i, ax, ay, bx, by, r, fill, back, heading, mine in frame:
                x, y = (bx, by) if ax is None else (ax + (bx - ax) * g, ay + (by - ay) * g)
                if -pad <= x <= w + pad and -pad <= y <= h + pad:
                    moving.append((x, y, r, fill, back, heading, ink))
                    placed.append((i, x, y, r, mine))
            named_now = self._headcodes_shown(placed, named, chosen)
            for i, x, y, r, mine in placed:
                if mine or i in named_now:
                    tags.append((x + r + 8, y - r - 5, self.live[i].train.headcode, 9, ink, True, x, y))
        self.map.overlay.set_items(polys, [], dots, words, moving=moving, tags=tags)

    def _live_frame(self) -> Tuple[Any, list]:
        """What a glide's frames draw of each real train that may be in view, worked out once for each placing and
        view: (index, its screen point at the glide's start (None: not gliding) and end, radius, colours, heading,
        picked). A frame then only works out each train's point between the two."""
        k = max(self.map.scale_, 1e-6)
        size = style.train_radius(k, self.big_trains)
        back, ink = _rgb(self.colours.get("background", "#FFFFFF")), _rgb(self.colours.get("map_text", "#404040"))
        key = (self._live_n, len(self.live), self._view_now(), self.live_picked,
               self.live_by_operator, size, back, ink)
        if self._live_framed[0] == key:
            return ink, self._live_framed[1]
        from rstools.livefeed.onmap import colour as late_colour
        from rstools.livefeed.onmap import operator_colour
        w, h = self.map.width(), self.map.height()
        pad = NAMES_MARGIN
        to = self.map.to_screen
        chosen = self.live_picked
        picked_fill = _rgb(style.PICKED)
        frame = []
        for i, spot in enumerate(self.live):
            bx, by = to((spot.x, spot.y))
            start = self._glide_from[i] if i < len(self._glide_from) else None
            ax: Optional[float] = None
            ay: Optional[float] = None
            if start is not None:
                ax, ay = to(start)
            if not (-pad <= bx <= w + pad and -pad <= by <= h + pad) and not (
                    ax is not None and ay is not None and -pad <= ax <= w + pad and -pad <= ay <= h + pad):
                continue                                 # (out of view at both ends)
            mine = chosen is not None and live_key(spot.train) == chosen
            if mine:
                fill = picked_fill
            elif self.live_by_operator:
                plan = spot.plan
                fill = _rgb(operator_colour(plan.operator, getattr(plan, "service", "")) if plan is not None
                            else operator_colour(""))
            else:
                fill = _rgb(late_colour(spot.train.late))
            frame.append((i, ax, ay, bx, by, size + PICKED_MORE if mine else size, fill, back, spot.heading, mine))
        self._live_framed = (key, frame)
        return ink, frame

    def _headcodes_shown(self, placed: list, named: bool, chosen) -> set:
        """Which live trains are labelled with their headcode: none overlapping another (the picked train's first,
        then in the trains' order), decided once for each placing and view, not on each frame of a glide (a train
        crossing a screen grid's line made its label come and go)."""
        if not named:
            return set()
        key = (id(self.live), len(self.live), self._view_now(), chosen)
        if self._tagged[0] == key:
            return self._tagged[1]
        order = sorted(placed, key=lambda p: not p[4])
        labels = [(x + r + 8 - 2.6 * len(self.live[i].train.headcode), y - r - 2, self.live[i].train.headcode, 9.0)
                  for i, x, y, r, _mine in order]
        names_view, names = self._name_boxes             # (the stations' names, and the trains, stay readable: a
        taken = list(names) if names_view == key[2] else []         # headcode gives way to them)
        taken += [(x - r + 2, y - r + 2, x + r - 2, y + r - 2) for _i, x, y, r, _mine in placed]
        shown = {order[n][0] for n in model.labels_apart(labels, taken)}
        if chosen is not None:
            shown |= {i for i, *_rest, mine in placed if mine}
        self._tagged = (key, shown)
        return shown

    def _overview(self) -> None:
        """The overview corner's picture of the whole network (drawn again only when the plan or the colours have
        changed: it takes about a third of a second)."""
        net = self.net
        key = (id(net), len(net.lines), len(net.places), self.colours.get("background"), self.colours.get("running"))
        if key == self._ov_key:
            return
        self._ov_key = key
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
        ways = [net.shapes.get(key) or [net.places[key[0]], net.places[key[1]]] for key in net.lines]
        if not ways:                                     # (no plan: the railway)
            ways = [pts for pts, _faint in model.overview_lines(net)]
        path = QPainterPath()                            # (one path, drawn in one call: each call to the painter lets
        for pts in ways:                                 # go of Python's lock and waits for it back, behind any helper
            if len(pts) < 2:                             # thread at work; a call per line held the window 0.8 s)
                continue
            lx, ly = (pts[0][0] - ox) * k, (pts[0][1] - oy) * k
            path.moveTo(lx, ly)
            for n, (x, y) in enumerate(pts[1:], 2):
                sx, sy = (x - ox) * k, (y - oy) * k
                if abs(sx - lx) + abs(sy - ly) >= OVERVIEW_STEP or n == len(pts):   # (points a pixel apart)
                    path.lineTo(sx, sy)
                    lx, ly = sx, sy
        p.drawPath(path)
        p.end()
        self._ov_origin = (ox, oy)
        self.corner.set_image(image if net.places else None, k, self.colours)

    def set_hidden(self, hidden) -> None:
        """The operators whose trains are not drawn (rstools.trackmap.operators keys), from the map's key."""
        self.hidden_ops = frozenset(hidden)
        self.set_time(self.t)

    def hidden_routes(self) -> set:
        """The routes (net.routes indices) of the operators hidden, worked out once for each network and choice."""
        if not self.hidden_ops:
            return set()
        from rstools.trackmap.operators import route_key
        net_id, hidden, got = self._hidden_idx
        if net_id != id(self.net) or hidden != self.hidden_ops:
            got = {i for i, r in enumerate(self.net.routes) if route_key(r) in self.hidden_ops}
            self._hidden_idx = (id(self.net), self.hidden_ops, got)
        return got

    # ------------------------------------------------------------------------------------------- time
    def set_time(self, t: float) -> None:
        """Every train where it is at t (seconds from the day's midnight)."""
        self.t = t
        self.spots = model.trains_at(self.net, t)
        if self.hidden_ops:                              # (operators ticked off in the key under the map)
            hidden = self.hidden_routes()
            self.spots = [s for s in self.spots if s.index not in hidden]
        if self.unit_routes:                             # the unit's train now picked (and kept in view)
            from rstools.mapdata.marks import on_now
            self.picked = on_now(self.net, [i for i in self.unit_routes if i < len(self.net.routes)], t)
            if self.follow_unit:
                self._keep_in_view()
        if self.followed is not None and self.live_picked is None and not self.unit_routes:
            self.picked = self.followed                  # (the train followed through its journey, kept in view)
            self._keep_in_view()
        if self.picked is not None and self.live_picked is None and not self.panel.isHidden():
            self._show_panel()
        if self.live and not self.live_show_plan:        # (Live without the plan's trains: drawn when the real
            return                                       # ones come, not twice a tick)
        self._draw()

    def show_unit(self, unit: str, indexes: List[int], follow: bool = True) -> None:
        """A unit's whole day drawn, its train now picked and (follow) kept in view as the time moves; '' takes it
        off."""
        self.unit_shown, self.unit_routes, self.follow_unit = unit, list(indexes) if unit else [], follow
        if not unit:
            self.picked = None
        self.set_time(self.t)

    def _keep_in_view(self) -> None:
        """The picked train back in view when it nears the edge (the view glides so it is in the middle)."""
        spot = next((s for s in self.spots if s.index == self.picked), None)
        if spot is None:
            return
        x, y = self.map.to_screen((spot.x, spot.y))
        w, h = self.map.width(), self.map.height()
        if 0.15 * w <= x <= 0.85 * w and 0.15 * h <= y <= 0.85 * h:
            return
        m = self.map
        m.set_view(m.scale_, m.dx + w / 2 - x, m.dy + h / 2 - y)

    def status(self, day: str) -> str:
        """The page's status line for the network at the time shown (rstools.trackmap.session.network_text)."""
        from rstools.trackmap.session import network_text
        if self.spots:                                   # (asked for each frame while it plays)
            return network_text(len(self.spots), int(self.t), [])
        hidden = self.hidden_routes()
        drawn = [i for i, (times, _where) in enumerate(self.net.timelines) if times]
        shown = [self.net.routes[i] for i in drawn if i not in hidden]
        return network_text(0, int(self.t), shown, len(hidden), len(self.net.routes) - len(drawn), day)

    def set_live(self, found: list) -> None:
        """The real trains now (onmap.LiveSpot; [] takes them off). With `live_glide` (Show > Move smoothly between
        reports), each train already drawn glides from where it is drawn to its new place over about as long as the
        next placing will take (the last one's time); without it, each is put at its new place."""
        now = time.monotonic()
        was = {live_key(s.train): self.live_xy(i, now) for i, s in enumerate(self.live)} if found else {}
        span = now - self._live_came if self._live_came else 0.0
        self._live_came = now if found else 0.0
        if span > 0.0:
            if not self._live_every:
                self._live_every = span
            else:                                        # (a pause, the map dragged or the helper restarted, is
                share = 0.3 if span <= 3.0 * self._live_every else 0.05     # not the pace: it counts for little)
                self._live_every = (1.0 - share) * self._live_every + share * span
            span = max(min(span, 3.0 * self._live_every), GLIDE_SLACK * self._live_every)
        self.live = list(found)
        self._live_n += 1
        self._glide_from = []
        k, w, h = max(self.map.scale_, 1e-9), self.map.width(), self.map.height()
        to = self.map.to_screen
        for s in self.live:
            got = was.get(live_key(s.train))
            far = math.dist(got, (s.x, s.y)) if got is not None else 0.0
            if got is not None and self.live_glide and GLIDE_PIXELS <= far * k and far <= GLIDE_FURTHEST:
                (ax, ay), (bx, by) = to(got), to((s.x, s.y))
                if not any(-20 <= x <= w + 20 and -20 <= y <= h + 20 for x, y in ((ax, ay), (bx, by))):
                    got = None                           # (out of view at both ends: nothing to see move)
            else:
                got = None
            self._glide_from.append(got)
        self._glide_at, self._glide_span = now, min(max(span, GLIDE_SHORTEST), GLIDE_LONGEST)
        if any(p is not None for p in self._glide_from):
            self._glide_timer.start()
        else:
            self._glide_timer.stop()
        if self._live_wanted is not None and (not found or time.monotonic() - self._wanted_at > WANTED_SECS):
            self._live_wanted = None                     # (Live off, or not placed in time: not flown to later)
        if self._live_wanted is not None and self.show_live_train(self._live_wanted):
            self._live_wanted = None
        if self.live_picked is not None:
            self._show_panel()
        self._draw()

    def live_xy(self, i: int, now: float) -> Tuple[float, float]:
        """Where the real train self.live[i] is drawn at `now` (time.monotonic()): on its way from where it was
        drawn to its place, while it glides."""
        s = self.live[i]
        start = self._glide_from[i] if i < len(self._glide_from) else None
        f = (now - self._glide_at) / self._glide_span if self._glide_span > 0 else 1.0
        if start is None or f >= 1.0:
            return s.x, s.y
        f = max(f, 0.0)
        return start[0] + (s.x - start[0]) * f, start[1] + (s.y - start[1]) * f

    def _view_now(self) -> Tuple[float, float, float, float, float]:
        m = self.map
        return m.scale_, m.dx, m.dy, m.width(), m.height()

    def _glide_step(self) -> None:
        if time.monotonic() >= self._glide_at + self._glide_span:
            self._glide_timer.stop()                     # (one last frame, every train at its place)
        start = time.thread_time()                       # (this thread's own time: not the waits for Python's lock
        self._draw_live()                                # while Live's helper places trains)
        cost = time.thread_time() - start
        self._glide_cost = 0.8 * self._glide_cost + 0.2 * cost      # (a slow redraw, many trains in view: fewer
        self._glide_timer.setInterval(                   # frames, so the window still answers at once)
            max(self._frame_ms(), min(int(self._glide_cost / GLIDE_SHARE * 1000), 100)))

    def _frame_ms(self) -> int:
        """The screen's frame (milliseconds; 7 at 144 Hz): a glide's frames come no faster than it shows them."""
        window = self.map.window()
        screen = window.screen() if window is not None else None
        hz = screen.refreshRate() if screen is not None else 0.0
        return max(int(1000.0 / hz), 4) if hz >= 30.0 else GLIDE_MS

    def set_signalling(self, marks: list) -> None:
        """The learned signals and occupied track circuits now (onmap.SignalMark; [] takes them off)."""
        if marks or self.signalling:
            self.signalling = list(marks)
            self._draw()

    # ------------------------------------------------------------------------------------------- the panel
    def place_name(self, tip: str) -> str:
        """A timing point's name: the plan's, else Network Rail's (BPLAN), else its TIPLOC."""
        if tip in self.net.names:
            return self.net.names[tip]
        from rstools.network import places
        got = places.load().get(tip)
        return got.name if got is not None else tip

    def _show_panel(self) -> None:
        """The panel for the train picked: a real train's journey with its reported times, or a plan's train's."""
        from rstools.trackmap.engine import clock
        if self.live_picked is not None:
            spot = next((s for s in self.live if live_key(s.train) == self.live_picked), None)
            if spot is None:
                return                                   # (not heard of for a while: the panel keeps what it had)
            from rstools.livefeed.onmap import journey, summary
            self._read_speeds()
            title, lines, at = summary(spot, self.place_name, clock)
            if spot.speed > 0:
                lines = list(lines) + [model.speed_row(spot.speed, spot.x, spot.y, self.net.north,
                                                       "Speed over the last berth")[0]]
            rows = []
            if spot.plan:
                rows = journey(spot.plan, self.reports(spot.train.train_id), self.place_name, clock)
            self.panel.show_train(("live", self.live_picked), title, lines, rows, at)
            if self.panel_follow:
                self._keep_spot_in_view(spot.x, spot.y)
            return
        if self.picked is not None and self.picked < len(self.net.routes):
            spot = next((s for s in self.spots if s.index == self.picked), None)
            title, lines, rows, at = model.journey_rows(self.net, self.picked, self.t, clock,
                                                        (spot.x, spot.y) if spot is not None else None)
            from tpt_qt.trackmap.trainpanel import PLANNED_COLUMNS
            self.panel.show_train(("plan", self.picked), title, lines, rows, at, PLANNED_COLUMNS)
            if self.panel_follow and spot is not None:
                self._keep_spot_in_view(spot.x, spot.y)

    def close_panel(self) -> None:
        self.live_picked = None
        self.panel_follow = False
        self.panel.clear()
        self.pick(None)

    def _follow_panel(self, on: bool) -> None:
        self.panel_follow = on
        if on:
            self._show_panel()

    def _keep_spot_in_view(self, px: float, py: float) -> None:
        x, y = self.map.to_screen((px, py))
        w, h = self.map.width(), self.map.height()
        if 0.15 * w <= x <= 0.85 * w and 0.15 * h <= y <= 0.85 * h:
            return
        m = self.map
        m.set_view(m.scale_, m.dx + w / 2 - x, m.dy + h / 2 - y)

    # ------------------------------------------------------------------------------------------- moving about
    def fit(self) -> None:
        """The whole network in view, with a margin of about FIT_MARGIN pixels round it (a margin in network units
        was a few pixels zoomed out: the lines ran to the window's edges)."""
        x0, y0, x1, y1 = self.net.box
        w, h = max(x1 - x0, 1.0), max(y1 - y0, 1.0)
        width, height = max(self.map.width(), 1.0), max(self.map.height(), 1.0)
        scale = min(max(width - 2 * FIT_MARGIN, 1.0) / w, max(height - 2 * FIT_MARGIN, 1.0) / h)
        pad = FIT_MARGIN / max(scale, 1e-9)
        self.map.fit(QRectF(x0 - pad, y0 - pad, w + 2 * pad, h + 2 * pad))

    def zoom(self, factor: float) -> None:
        self.map.ease_zoom(factor, self.map.width() / 2, self.map.height() / 2)

    def fly_to_place(self, tip: str) -> None:
        x, y = self.net.places[tip]
        self.map.fly_to(QRectF(x - 40, y - 30, 80, 60))

    def zoom_to(self, tip: str) -> None:
        """Glide to a place, close enough in to tell its tracks and platforms apart."""
        x, y = self.net.places[tip]
        scale = model.PLACE_ZOOM
        w, h = max(self.map.width(), 1.0) / scale, max(self.map.height(), 1.0) / scale
        self.map.fly_to(QRectF(x - w / 2, y - h / 2, w, h))

    def _resized(self) -> None:
        self.map.setSize(self.quick.contentItem().size())
        self.corner.place()
        self.key.place()
        self.credit.place()
        if self.net.places and (self.map.scale_ == 1.0 or self.map.at_fit()):    # (still as fitted: fitted again)
            self.fit()
        self._paint_background()

    def _moved(self) -> None:
        self.corner.update()
        self.card.hide_card()
        if not self.map.moving:          # (while it is dragged or eased the GPU carries the names and trains with
            self._names()                # it: they are placed afresh once it stops)

    def _settled(self) -> None:
        """After a zoom or a move: the lines and names for it, and the background map (zooming never opens a track
        diagram)."""
        self._rescaled()
        self._paint_background()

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

    def what_at(self, x: float, y: float) -> Optional[Tuple[str, object]]:
        """What is under the screen point: ('mark', marks.Mark), ('live', onmap.LiveSpot), ('livesignal',
        onmap.SignalMark), ('train', route index), ('place', TIPLOC) or None."""
        here = self.map.to_page(x, y)
        if self.marks or self.stabled:
            reach = self._reach(10)
            for m in self.marks + self.stabled:
                at = self.net.places.get(m.tip)
                if at is not None and math.hypot(at[0] - here[0], at[1] - here[1]) <= reach:
                    return "mark", m
        if self.live:
            from rstools.livefeed.onmap import at_point
            got = at_point(self.live, here, self._reach(TRAIN_PX))
            if got is not None:
                return "live", got
        if self.signalling and self.map.scale_ >= model.POINTS_FROM:
            from rstools.livefeed.onmap import signal_at
            sig = signal_at(self.signalling, here, self._reach(8))
            if sig is not None:
                return "livesignal", sig
        if self.extra:
            reach = self._reach(6)
            for items in self.extra.values():
                for st in reversed(items):               # (the worst, drawn last, found first)
                    if len(st.way) == 1:
                        if math.hypot(st.way[0][0] - here[0], st.way[0][1] - here[1]) <= reach + self._reach(4):
                            return "stretch", st
                    elif any(_to_segment(here, a, b) <= reach for a, b in zip(st.way, st.way[1:])):
                        return "stretch", st
        if self.restrictions:
            reach = self._reach(6)
            for item in self.restrictions:
                if any(_to_segment(here, a, b) <= reach for a, b in zip(item.way, item.way[1:])):
                    return "tsr", item
        spot = model.train_at(self.spots, here, self._reach(TRAIN_PX))
        if spot is not None:
            return "train", spot.index
        tip = model.place_at(self.net, here, self._reach(8))
        return ("place", tip) if tip is not None else None

    def _left(self) -> None:
        self._pointer = None
        self.card.hide_card()

    def _line_mph(self, way: Sequence[Tuple[float, float]]) -> int:
        """The line speed (mph) at the middle of a run of points, 0 where it is not held or TPS's line speeds have
        not been read yet (they are asked for, in a helper thread, and are there for the next look)."""
        from rstools.network import linespeed, paths
        if len(way) < 1 or not self.net.north:
            return 0
        look = self._layer("tps")
        if look is None:
            return 0
        x, y = paths.along(way, 0.5) if len(way) > 1 else way[0]
        piece = look.nearest(x, y)
        sets = linespeed.speed_sets()
        if piece is None or not 0 <= piece.speeds < len(sets):
            return 0
        return linespeed.mph(linespeed.speed_for(sets[piece.speeds], ""))

    def _hovered(self, x: float, y: float) -> None:
        from rstools.trackmap.engine import clock
        self._pointer = (x, y)
        what = self.what_at(x, y)
        if what is not None and what[0] == "stretch":
            st: Any = what[1]
            self.container.setCursor(Qt.CursorShape.ArrowCursor)
            self.card.show_at(("stretch", st.key, id(st)), st.card, x, y, self.colours)
            return
        if what is not None and what[0] == "tsr":
            from rstools.livefeed.tsr import card as tsr_card
            item: Any = what[1]
            self.container.setCursor(Qt.CursorShape.ArrowCursor)
            rows = tsr_card(item.restriction, item.how, item.at, self._line_mph(item.way))
            self.card.show_at(("tsr", item.restriction.tsr_id, id(item)), rows, x, y, self.colours)
            return
        if what is not None and what[0] == "mark":
            mark: Any = what[1]
            self.container.setCursor(Qt.CursorShape.ArrowCursor)
            self.card.show_at(("mark", mark.tip, mark.state), mark.card(self.net.names.get(mark.tip, mark.tip)), x, y,
                              self.colours)
            return
        if what is not None and what[0] == "live":
            from rstools.livefeed.onmap import card as live_card
            self.container.setCursor(Qt.CursorShape.PointingHandCursor)
            got: Any = what[1]
            tr = got.train
            self._read_speeds()                          # (the line speed where it is, for its card: read once a
            #                                              card is wanted, not as Live starts, ~6 s of work)
            rows = live_card(got, self.net, lambda t: self.net.names.get(t, t), clock)
            self.card.show_at(("live", live_key(tr), int(tr.seen)), rows + [RIGHT_CLICK] if rows else rows, x, y,
                              self.colours)
            return
        if what is not None and what[0] == "livesignal":
            from rstools.livefeed.sclass import signal_card
            self.container.setCursor(Qt.CursorShape.ArrowCursor)
            m: Any = what[1]
            changed = max((b.changed or 0 for b in m.bits), default=0)
            self.card.show_at(("livesignal", m.area, m.berth, m.off, changed),
                              signal_card(m.name, m.bits, where=m.where), x, y, self.colours)
            return
        if what is not None and what[0] == "train":
            spot = next(s for s in self.spots if s.index == what[1])
            self._read_speeds()                          # (the line speed where it is, for its card next time)
            self.container.setCursor(Qt.CursorShape.PointingHandCursor)
            rows = model.card(self.net, spot, self.t, clock)
            self.card.show_at(("train", spot.index, int(self.t)), rows + [RIGHT_CLICK] if rows else rows, x, y,
                              self.colours)
            return
        tip = what[1] if what is not None else None
        self.container.setCursor(Qt.CursorShape.PointingHandCursor if tip else Qt.CursorShape.ArrowCursor)
        if isinstance(tip, str):
            from rstools.naming import plural
            calls, name = self.net.stops[tip], self.net.names.get(tip, tip)
            if tip in self.net.extra or not self.net.routes:       # (not on the plan: Network Rail's timetable)
                n = self.national.calls(tip) if self.national is not None else 0
                said = (f"{plural(n, 'call')} today, all operators" if n else
                        "No train calls here today" if self.national is not None else "No train of the plan calls here")
            else:
                said = f"{plural(calls, 'call')} on this day" if calls else "Trains pass without stopping"
            rows = [(name, "title"), (said, "")]
            guess = model.guess_text(self.net, tip)      # (a place the map does not know: where it is drawn instead)
            rows += ([(guess, "")] if guess else []) + self.place_extra_rows(tip, short=True)
            rows.append(("Right-click to open its track diagram, and more", HINT) if self.has_page(name) else
                        RIGHT_CLICK)
            self.card.show_at(("place", tip), rows, x, y, self.colours)
            return
        piece = self.speed_at(self.map.to_page(x, y)) if what is None else None
        if piece is not None:                            # (a track or signal, while an overlay is shown)
            from rstools.network.overlays import card as overlay_card
            self.card.show_at(("speed", id(piece)), overlay_card(self.speed_overlay, piece), x, y, self.colours)
            return
        rows = self.track_rows(self.map.to_page(x, y)) if what is None else []
        if rows:                                         # (a track's name, while every track is drawn)
            self.card.show_at(("track", rows[1][0], rows[2][0] if len(rows) > 2 else ""), rows, x, y, self.colours)
        else:
            self.card.hide_card()

    def track_rows(self, here: Tuple[float, float]) -> List[Tuple[str, str]]:
        """The hover card's rows for the track under a point of the map, zoomed in far enough to draw every track."""
        if self._track_mode != "tracks":
            return []
        from rstools.network import tracks as track_list
        return model.track_card(track_list.load(), self.net.north, here, self._reach(5))

    def _read_extras(self) -> None:
        """The station usage and National Rail's station details kept on this PC, read once."""
        if self._extras_read:
            return
        self._extras_read = True
        from rstools.mapdata import kb, usage
        if not self.usage:
            self.usage, self.usage_year = usage.load()
        if not self.kb_stations:
            self.kb_stations = kb.load_stations()

    def place_extra_rows(self, tip: str, short: bool = False) -> List[Tuple[str, str]]:
        """A place's rows from other data: its yearly entries and exits, National Rail's staffing and step-free
        access, and today's sunrise and sunset there. `short`: hover card rows (text, kind); otherwise Details rows
        (heading, text)."""
        import datetime as _dt

        from rstools.mapdata import sun, usage
        self._read_extras()
        rows: List[Tuple[str, str]] = []
        if tip in self.usage:
            said = usage.words(self.usage[tip], self.usage_year)
            rows.append((said, "") if short else ("Station usage", said.split(": ", 1)[-1] +
                                                   (f" ({self.usage_year})" if self.usage_year else "")))
        info = self.kb_stations.get(tip)
        if info is not None:
            details = info.rows()
            if short:
                said = "; ".join(t for _h, t in details if _h != "Station operator")
                if said:
                    rows.append((said if len(said) <= 120 else said[:117].rsplit(" ", 1)[0] + "...", ""))
            else:
                rows += details
        spot = self.net.places.get(tip)
        if spot is not None and self.net.north:
            east, north = spot[0] * model.UNIT, self.net.north - spot[1] * model.UNIT
            said = sun.words(*sun.at_grid(east, north, _dt.date.today()))
            rows.append((said, "") if short else ("Daylight today", said))
        return rows

    def _clicked(self, x: float, y: float, button) -> None:
        if button == Qt.MouseButton.RightButton:
            self.card.hide_card()
            self.menuWanted.emit(x, y, self.what_at(x, y))
            return
        what = self.what_at(x, y)
        if what is not None and what[0] == "live":       # a real train: its journey in the panel
            got: Any = what[1]
            self.live_picked, self.picked = live_key(got.train), None
            self._show_panel()
            self._draw()
            return
        spot = model.train_at(self.spots, self.map.to_page(x, y), self._reach(TRAIN_PX))
        index = spot.index if spot is not None and spot.index != self.picked else None
        self.live_picked = None
        self.pick(index)
        if index is not None:
            self._show_panel()
        elif not self.panel.isHidden():
            self.panel.clear()

    def pick(self, index: Optional[int]) -> None:
        self.picked = index
        self._draw()

    # ------------------------------------------------------------------------------------------- every route
    def set_national(self, national) -> None:
        """The day's national timetable (rstools.mapdata.national.National, or None): every route's stretches
        coloured by their busiest hour, and each station's trains in its Details."""
        self.national = national
        self._nat_ways, self._nat_wanted = {}, []
        if self.net.places:
            self._static()

    def _finders(self):
        if self._nat_place is None or getattr(self, "_nat_for", None) is not self.net:
            from rstools.livefeed.position import place_finder, way_finder
            self._nat_place, self._nat_way, self._nat_for = place_finder(self.net), way_finder(self.net), self.net
            self._nat_ways, self._nat_wanted = {}, []
        return self._nat_place, self._nat_way

    def national_leg(self, a: str, b: str, find: bool = False) -> List[Tuple[float, float]]:
        """A stretch's way between two timing points along the rails, once found (`find` finds it now; else it is
        queued to be found); [] until then, and when there is none (or only a long way round). Zoomed in, a
        stretch is never drawn straight: near junctions and depots straight strokes between timing points made a
        web of lines across the map."""
        place, way = self._finders()
        pa, pb = place(a), place(b)
        if pa is None or pb is None:
            return []
        key = (a, b) if a < b else (b, a)
        if key not in self._nat_ways and find:
            self._nat_ways[key] = self._nat_way_of(key)
        got = self._nat_ways.get(key)
        if got and len(got) > 1:
            return got if key == (a, b) else got[::-1]
        if key not in self._nat_ways and key not in self._nat_wanted:
            self._nat_wanted.append(key)
        return []

    def _nat_way_of(self, key: Tuple[str, str]) -> Optional[List[Tuple[float, float]]]:
        """A stretch's way along the rails, or None when there is none or it is a long way round
        (NAT_ROOM times the straight distance plus NAT_SLACK)."""
        place, way = self._finders()
        pa, pb = place(key[0]), place(key[1])
        if pa is None or pb is None:
            return None
        got = way(pa, pb)
        if not got or len(got) < 2:
            return None
        run = sum(math.dist(p, q) for p, q in zip(got, got[1:]))
        return got if run <= math.dist(pa, pb) * NAT_ROOM + NAT_SLACK else None

    def _national_lines(self, back) -> list:
        """The national stretches as strokes, coloured by their trains in the busiest hour: straight zoomed out,
        along the rails (as found) zoomed in, only round the view."""
        place, _way = self._finders()
        k = self.map.scale_
        bands = [_rgb(x) for x in style.TPH_COLOURS]
        box = self._around_view() if k >= model.TRACKS_FROM else None
        out = []
        for (a, b), n in self.national.busiest().items():
            pa, pb = place(a), place(b)
            if pa is None or pb is None or math.dist(pa, pb) > LONGEST_STRETCH:
                continue                                 # (a stretch this long is a place put wrongly)
            if box is not None:
                inside = lambda p: box[0] <= p[0] <= box[2] and box[1] <= p[1] <= box[3]
                if not inside(pa) and not inside(pb):
                    continue
                pts = self.national_leg(a, b)
            else:
                pts = [pa, pb]
            colour = bands[model.tph_band(n)]
            width = 1.4 + min(n, 12) * 0.15
            for (ax, ay), (bx, by) in zip(pts, pts[1:]):
                out.append((ax, ay, bx, by, width, colour))
        if self._nat_wanted and not self._nat_timer.isActive():
            self._nat_timer.start()
        return out

    def _warm_national(self) -> None:
        """A few more stretches' ways along the rails (60 ms a tick at most), drawn again when some were found."""
        import time as _time
        place, way = self._finders()
        end, found = _time.monotonic() + 0.015, 0      # (15 ms in every 100: the window stays quick)
        while self._nat_wanted and _time.monotonic() < end:
            key = self._nat_wanted.pop()
            if key not in self._nat_ways:
                self._nat_ways[key] = self._nat_way_of(key)
                found += 1
        if not self._nat_wanted:
            self._nat_timer.stop()
        if found and not self._nat_wanted:
            self._static()

    def show_plan(self, plan) -> None:
        """A national train's whole planned way drawn along the rails (None takes it off)."""
        if plan is None:
            self.plan_shown = []
        else:
            from rstools.mapdata.national import plan_way
            place, _way = self._finders()
            self.plan_shown = plan_way(plan, place, lambda a, b: self.national_leg(a, b, find=True))
        self._draw()

    def show_route(self, index: Optional[int]) -> None:
        """Draw a train's whole way (None: take it off), and pick it."""
        self.route_shown = index
        if index is not None:
            self.picked = index
        self._draw()

    def _double_clicked(self, x: float, y: float) -> None:
        """Zoom in about the point (a track diagram is opened from the right-click menu)."""
        self.map.ease_zoom(2.0, x, y)

    # ------------------------------------------------------------------------------------------- Find
    def show_live_train(self, key: str, follow: bool = True) -> bool:
        """The real train `key` (live_key) picked, glided to and its journey in the panel, kept in view (`follow`);
        False when it is not placed yet (it is then shown as soon as it is)."""
        spot = next((s for s in self.live if live_key(s.train) == key), None)
        if spot is None:
            self._live_wanted, self._wanted_at = key, time.monotonic()
            return False
        self._live_wanted = None
        self.live_picked, self.picked = key, None
        self.map.fly_to(QRectF(spot.x - 30, spot.y - 20, 60, 40))     # (as Find shows a plan's train: 6 km across)
        self._show_panel()
        if follow:
            self.panel.follow.setChecked(True)           # (Keep in view: the panel tells _follow_panel)
        self._draw()
        return True

    def find_live(self, text: str) -> str:
        """Find's words as a real train's headcode (Live): it is shown (show_live_train) and what was found said;
        '' when no real train has that headcode."""
        from rstools.livefeed.onmap import find_live, late_text
        from rstools.naming import plural
        got = find_live([s.train for s in self.live], text)
        if not got:
            return ""
        tr = got[0]
        self.show_live_train(live_key(tr))
        from rstools.naming import agree
        others = len(got) - 1
        more = (f" {plural(others, 'other train')} {agree(others, 'shows', 'show')} the same headcode."
                if others else "")
        where = self.place_name(tr.tiploc) if tr.tiploc else ""
        return (f"{tr.headcode} (live)" + (f" near {where}" if where else "") + f": {late_text(tr.late).lower()}."
                + more + " Its journey is beside the map; Keep in view follows it.")

    def show_train(self, index: int) -> None:
        """A train of the plan picked and glided to: where it is at the time shown, else where it starts (before it
        leaves) or ends."""
        self.pick(index)
        times, where = self.net.timelines[index]
        if not times:
            return
        spot = next((s for s in self.spots if s.index == index), None)
        x, y = (spot.x, spot.y) if spot is not None else where[0] if self.t < times[0] else where[-1]
        self.map.fly_to(QRectF(x - 30, y - 20, 60, 40))

    def follow_train(self, index: Optional[int]) -> None:
        """A train of the plan followed: it stays picked, and in view, as the time moves (None: no longer)."""
        if index is None:
            if self.followed is not None and self.picked == self.followed:
                self.pick(None)
            self.followed = None
            return
        if self.unit_routes:                             # (one thing kept in view at a time)
            self.show_unit("", [])
        self.followed = index
        self.show_train(index)


__all__ = ["NetworkView"]
