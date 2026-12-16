"""The track map in Qt: a place on its track diagram page, its units at the time shown, played through the day, drawn
by the GPU (tpt_qt.trackmap.scene, Qt Quick on Direct3D 11).

Everything the map shows comes from the backend: the XML's places and trains
(rstools.trackmap.session), the page and its scene at a time (engine.build, view.at), where labels go
(scene.place_labels), the side panel's rows (panel), following a train (route, follow), the colours and sizes
(style) and the play clock (playclock). The page is a tool page of the main window, and any number more open in
windows of their own (New window), side by side."""
from __future__ import annotations

import math
import os
import threading
import time
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

from PySide6.QtCore import QRectF, QStringListModel, Qt, QTimer
from PySide6.QtGui import (QAction, QColor, QFont, QFontMetricsF, QIcon, QImage, QKeySequence, QPainter, QShortcut,
                           QSurfaceFormat)
from PySide6.QtQuick import QQuickView
from PySide6.QtWidgets import (QComboBox, QCompleter, QFileDialog, QFrame, QGroupBox, QHBoxLayout, QHeaderView,
                               QLabel, QLineEdit, QMainWindow, QMenu, QMessageBox, QPushButton, QSizePolicy, QSlider,
                               QSplitter, QTableWidget, QTabWidget, QTextBrowser, QToolTip,
                               QVBoxLayout, QWidget)

from rstools.filetypes import dialog_filter
from rstools.days import DAY_NAMES
from rstools.palette import rgb
from rstools.run_texts import settings_page_in
from rstools.trackmap import playclock, style
from tpt_qt import APP_TITLE, icons, workers
from tpt_qt.trackmap.renderer import SOFTWARE_FLAG, software_renderer, use_renderer  # noqa: F401 (as before)
from tpt_qt.trackmap.hud import HINT, RIGHT_CLICK, HoverCard, MapCorner
from tpt_qt.trackmap.scene import MapView, OverlayLayer
from tpt_qt.widgets import JobControls, LoadingBar, NaturalItem

TITLE = f"{APP_TITLE} - Track map"
ABOUT = "See a plan's units on the track diagrams and its trains on the network, through the day or overnight."
MSAA = 4
PLAY_WATCH_MS = 40                   # play is kept going by this watch when no frame has come (the map hidden)
SETTLE_MS = 180                      # a zoom is settled when the wheel has been still this long
XML_SETTLE_MS = 400                 # the XML box is settled (the VPT beside it looked for, the XML read) when
#                                     typing has stopped this long
WARM_AFTER_MS = 300                 # the warm-ups start this long after the map's first frame...
WARM_LATEST_MS = 3000               # ... or this long after the page was first shown, if no frame came
EDGE = 200                          # what lies this many pixels off the screen is drawn too, so a pan shows it
LOAD_LOOK_MS = 150                  # how often the network's pieces still loading are looked at (only while any is)
LOAD_GRACE = 8                      # ... and for this many looks after none is (the next may not have started yet)
KEY_EVERY = 5.0                     # seconds between counts of the real trains' operators for the key, in Live
# which loading the bar shows when several are under way (the rest are named after it, LOAD_NAMES)
LOAD_ORDER = ("xml", "place", "others", "original", "possessions", "delays", "works", "floods", "weather",
              "punctuality", "live", "timetable", "network")
LOAD_NAMES = {"xml": "the plan", "place": "the track diagram", "others": "other operators' trains",
              "original": "the page as drawn", "possessions": "Section 4", "delays": "the delays",
              "works": "engineering works", "floods": "flood warnings", "weather": "weather warnings",
              "punctuality": "the punctuality", "live": "Live trains",
              "timetable": "today's timetable",
              "network": "the network"}
LAYER_OFF = (("delays", "Take the delays off"), ("punctuality", "Take the punctuality off"),
             ("works", "Take the engineering works off"), ("floods", "Take the flood warnings off"),
             ("weather", "Take the weather warnings off"))      # (Show > Data on the network, while shown)
NET_STEPS = {"railway": ("Making the network and its trains", 3.0),      # the network's pieces as they load: the
             "background": ("Drawing the background map", 2.0),         # words, and about how long each takes
             "booked": ("Putting the trains on their booked tracks", 4.0),   # (shares of the bar)
             "national": ("Reading today's national timetable", 2.0),
             "detail": ("Sorting the signals, points and platforms", 2.0),
             "layers": ("Reading the map's layer", 1.0)}
#                                     already in place (not popping in once the map stops)
_UPKEEP: Dict[str, Any] = {"busy": False}   # a track map upkeep job (regenerate, trim, untrim, refresh) is
#                                     running: False, or the job's own token (only that job lets it go)


def _window_state(win: QWidget, how: str) -> None:
    """The window full screen, maximised or normal ('showFullScreen'...), asked of Qt through its queue, never called
    from Python: Windows resizes the window inside that call and the map's Qt Quick render thread then draws it at
    once, running the map's Python drawing code, which waits for Python's lock this thread would be holding (the
    window stopped for good when it left full screen)."""
    from PySide6.QtCore import QMetaObject
    QMetaObject.invokeMethod(win, how, Qt.ConnectionType.QueuedConnection)


class _ShortenedLabel(QLabel):
    """One line of text that never asks for more width than it is given: shortened with an ellipsis when narrow,
    with the whole line in its tooltip then."""

    def __init__(self, text: str, parent: Optional[QWidget] = None) -> None:
        super().__init__(text, parent)
        self._full = text
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.setMinimumWidth(0)

    def resizeEvent(self, event) -> None:    # noqa: N802 (Qt's name)
        super().resizeEvent(event)
        shown = self.fontMetrics().elidedText(self._full, Qt.TextElideMode.ElideRight, max(self.width(), 0))
        if shown != self.text():
            super().setText(shown)
        self.setToolTip("" if shown == self._full else self._full)


class _StatusLine(QLabel):
    """The page's status line, shown only while it says something (an empty one left a gap over the map). `warn`:
    a failure, or what to do first, in the warning colour (the map has no result bar: a box to close is kept only
    where the planner must decide); `said(text)` is told each time it changes (the buttons beside it)."""

    def __init__(self, text: str = "", said: Optional[Callable[[str], None]] = None) -> None:
        super().__init__(text)
        self.warn = False
        self._said = said

    def setText(self, text: str, warn: bool = False) -> None:   # noqa: N802 (Qt's name)
        super().setText(text)
        self.setVisible(bool(text))
        if warn != self.warn:                    # (restyled only when it changes: the line changes every second
            self.warn = warn                     #  while Live trains runs)
            from tpt_qt.widgets import set_warn
            set_warn(self, warn)
        if self._said is not None:
            self._said(text)


class MapPage(QWidget):
    """The map with its controls, side panel and list. `window`: the main window (its settings and outputs)."""

    def __init__(self, window, parent: Optional[QWidget] = None, in_window: bool = False) -> None:
        super().__init__(parent)
        self.window_ = window
        self.in_window = in_window        # in a window of its own (Move to the main window), not the main window's
        self.setAccessibleName("Track map")
        self.view: Any = None             # the page shown (engine.build), or None
        self.ghost: Any = None            # a comparison's original plan on the same page
        self.scene: Any = None            # the view at the time shown (view.at)
        self.t = 8 * 3600
        self.part = 0.0                   # the part second after t, while playing
        self.playing = False
        self.clock = playclock.PlayClock()
        self._live_last = 0.0
        self.picked: Optional[int] = None
        self._pick_key: Optional[tuple] = None
        self.following = None             # route.Route followed through its journey
        self._follow_place = ""
        self.compare = None               # route.Comparison
        self._play_when_shown = False
        self._want: Optional[str] = None
        self._routes: List[Any] = []
        self._other_routes: List[Any] = []
        self._other_colours: Dict[str, str] = {}
        self._live_all: Optional[list] = None            # the real trains last placed (the key may hide some)
        self._counts_at = 0.0                            # when the key's operators were last counted in Live
        self._brands: Tuple[Any, Dict[str, int]] = (None, {})   # (the plan's routes, and their GTR brands counted)
        self._choices: List[Any] = []
        self._pages: List[Tuple[Tuple[str, int], str]] = []
        self._ops: Dict[tuple, Optional[str]] = {}
        self._run_places: Any = None
        self._run_seen: Dict[int, Any] = {}
        self._ends: Dict[int, Any] = {}
        self._page_routes: Any = None
        self._req = self._places_req = self._others_req = 0
        self._before_live: Optional[tuple] = None        # (day, time, day chosen) before Live moved them to now
        self._live_refused = ""                          # why Live went off, kept over the plan's own messages
        self._sticky_status = ""                # (problems with other operators' files already shown)
        self._said_before_view = ""             # a maps job's result, kept when the page it brought in is shown
        self._said_warn = False                 # ... a problem (said in the warning colour)
        self._day_chosen = False
        self._hand_keys: List[Tuple[str, str, str]] = []
        self._picking: Optional[Tuple[str, str, str]] = None
        self._hit: List[Tuple[int, List[Tuple[float, float]]]] = []
        self._names: List[Tuple[Tuple[float, float], str, float]] = []
        self._track_labels: List[Tuple[Tuple[float, float], str, float]] = []
        self._outdated: List[str] = []    # kept maps an older version read (drop their PDFs again)
        self._restore: Optional[Dict[str, Any]] = None    # the page and view to show again (a map moved here)
        self._full: Optional[Tuple[List[QWidget], bool]] = None   # full screen: what was hidden, and if maximised
        self._folded_for = ""             # the XML whose files were last folded away
        self.network: Any = None          # the network view (made the first time it is shown)
        self._plan_routes: List[Any] = []  # the trains of the more GTR plans shown on the network (Plans)
        self._marks_waiting: Optional[List[Any]] = None   # Side by side items to mark once the XML is read
        self._spots_asked = False          # Live's trains are being placed in a helper thread
        self._plans_req = 0
        self._plans_day = -1               # the day the plans' trains were read for (-1: read them again)
        self._from_network: Optional[str] = None   # the network place whose page is shown (zoom out: back to it)
        self._pages_for: Dict[str, bool] = {}   # a network place's name -> it has a track diagram page (found once)
        opts = window.opts
        self._vpt = opts.trackmap_vpt if isinstance(opts.trackmap_vpt, str) and os.path.isfile(opts.trackmap_vpt) \
            else ""
        self._vpt_by_hand = bool(opts.trackmap_vpt_by_hand)
        self._others = map_others(opts.other_files)     # (the other operators' files every tool shares)
        changed = getattr(window, "option_changed", None)
        if changed is not None:                         # (changed on another page: drawn here too)
            changed.connect(self._option_changed)
        self.q = workers.SignalQueue()
        self.dispatcher = workers.Dispatcher(self.q, {"places": self._places_in, "view": self._view_in,
                                                      "train": self._train_in, "compare": self._compare_in,
                                                      "others": self._others_in, "coverage": self._coverage_in,
                                                      "added": self._added_in,
                                                      "plans": self._plans_in, "table_a": self._table_a_in,
                                                      "backdrop": self._backdrop_in,
                                                      "possessions": self._possessions_in, "tpr": self._tpr_in,
                                                      "delays_drawn": self._delays_drawn_in,
                                                      "works": self._works_in, "layer": self._layer_in,
                                                      "layer_data": self._layer_data_in, "usage": self._usage_in,
                                                      "kb_status": self._kb_status_in,
                                                      "kb_stations": self._kb_stations_in,
                                                      "status_note": lambda words: self.status.setText(words),
                                                      "live_spots": self._live_spots_in, "late": self._late_in,
                                                      "national": self._national_in, "loading": self._xml_loading,
                                                      "live_page": self._live_page_in,
                                                      "outdated_ask": self._outdated_ask}, self)
        self.maps_q = workers.SignalQueue()      # the Maps jobs' own queue: their Stop stops no other helper here
        self._maps_token: Any = None             # the Maps job started here (_UPKEEP)
        self.delays_q = workers.SignalQueue()    # reading delay files, with its own Stop (delays_job)
        self.delays_dispatcher = workers.Dispatcher(self.delays_q, {"delays": self._delays_in,
                                                                    "delays_rows": self._delays_rows}, self)
        self.maps_dispatcher = workers.Dispatcher(self.maps_q, {"done": self._maps_done,
                                                                "maps_progress": self._maps_progress,
                                                                "stopped": self._maps_stopped}, self)
        self.play_timer = QTimer(self)                   # (only a watch: frames are made as the screen shows
        self.play_timer.setTimerType(Qt.TimerType.PreciseTimer)   # the last one, _swapped)
        self.play_timer.timeout.connect(self._play_watch)
        self._swapped_at = 0.0                            # when the map last showed a new frame
        self._drawn_at, self._draw_cost = 0.0, 0.0        # when a frame was last drawn, how long one takes
        self._static_at: Tuple[int, float] = (0, 0.0)     # the page and zoom the track was last built for
        self.settle_timer = QTimer(self)
        self._label_spots: Tuple[int, Dict[tuple, Tuple[float, float, bool]]] = (0, {})   # (page, each label's
        #                                     offset from its train's middle): a label stays where it was
        self.settle_timer.setSingleShot(True)
        self.settle_timer.timeout.connect(self._settled)
        self.xml_timer = QTimer(self)                    # (the XML box settled: the VPT beside it looked for, and
        self.xml_timer.setSingleShot(True)               # the XML read, once typing stops; _xml_settled)
        self.xml_timer.timeout.connect(self._xml_settled)
        self._warm_waiting = self._warm_soon = False     # (the warm-ups wait for the map's first frame: _warm)
        self._build()
        self._dark = False
        self._contrast: Optional[Dict[str, str]] = None   # the map in high contrast (recolour)
        self.recolour()
        xml = opts.trackmap_xml if isinstance(opts.trackmap_xml, str) else ""
        self.files_button.setChecked(not (xml and os.path.isfile(xml)))
        self.files_row.setVisible(self.files_button.isChecked())
        self._fill_notes()
        self._warm_stop = threading.Event()   # (ends the kept maps' warm-up when the page closes)
        self._speed: Any = None                  # the map speed check while it runs (speed_check)
        self._rest_timer = QTimer(self)        # the network's larger data let go while no map is shown (_rest)
        self._rest_timer.setSingleShot(True)
        self._rest_timer.setInterval(REST_AFTER_MS)
        self._rest_timer.timeout.connect(self._rest)
        self._rested = False
        self._started = False             # the saved XML read, the network warmed and maps checked: on first showing

    def showEvent(self, event) -> None:    # noqa: N802
        super().showEvent(event)
        self._rest_timer.stop()
        self.sync_others()                               # (changed on another tool's page meanwhile)
        if self._rested:
            self._rested = False
            if self.network is not None:
                self.network.wake()
        if not self._started and not getattr(self.window_, "prebuild_switch", False):
            self._start_up()

    def _start_up(self) -> None:
        """What the page does when first shown, not when the app builds it ahead (shell's prebuild): the saved
        Attune XML read (unless one was given meanwhile), the network view's railway warmed in a helper thread and,
        on the main window's map, the maps checked once against the plans."""
        self._started = True
        opts = self.window_.opts
        xml = opts.trackmap_xml if isinstance(opts.trackmap_xml, str) else ""
        if self.xml.text().strip():
            pass                                         # (Side by side or a test gave one before the page was shown)
        elif xml and os.path.isfile(xml):
            self.xml.setText(xml)
            self.place.setCurrentText(opts.trackmap_place or "")
        else:
            self._hint()
        self._warm_waiting = True                        # (the warm-ups start once the map has shown a frame)
        QTimer.singleShot(WARM_LATEST_MS, self, self._warm)
        if not self.in_window:            # (once, on the main window's map on opening)
            QTimer.singleShot(200, self, self._check_outdated)

    def _warm(self) -> None:
        """The network view's railway and (on the main window's map) the kept maps read ahead in helper threads, so
        the network opens and the first place is found quickly. Started WARM_AFTER_MS after the map's first frame
        (or WARM_LATEST_MS after the page was first shown, if no frame came): started with the page they held
        Python from the scene graph, and the first frame came 942 ms after the click rather than 363 ms."""
        if not self._warm_waiting or self._warm_stop.is_set():
            return
        self._warm_waiting = False
        from rstools.network import model as network_model
        workers.start(network_model.warm)
        if not self.in_window:
            from rstools.trackmap import engine
            stop = self._warm_stop

            def warm_up() -> None:                       # the kept maps read ahead, so the first place found is quick
                engine.warm_up(stop)
            workers.start(warm_up, name="tpt-trackmap-warm-up")

    # ================================================================================================ layout
    def _build(self) -> None:
        from tpt_qt import theme
        from tpt_qt.widgets import FileBox, form_label_text, open_files, search_box
        lay = QVBoxLayout(self)
        lay.setContentsMargins(theme.PAGE_PAD, theme.PAGE_PAD - 6, theme.PAGE_PAD, 0)
        lay.setSpacing(theme.GAP)
        self.header = self._page_header()
        lay.addWidget(self.header)
        from tpt_qt.ttline import TimetableLine
        self.timetable_line = TimetableLine(self.window_, "trackmap", lambda: "", lambda: {"xml": self.xml.text()},
                                            lambda files: self.xml.setText(files.get("xml", self.xml.text())))
        self.timetable_line.setVisible(not self.in_window)
        lay.addWidget(self.timetable_line)
        top = QGroupBox()
        top.setObjectName("mapControls")
        top.setAccessibleName("Plan and place")
        self.controls = top
        rows = QVBoxLayout(top)
        rows.setSpacing(theme.GAP)
        recent = getattr(self.window_, "recent_files", None)

        def recent_of(kind: str, ext: str) -> Callable[[], List[str]]:
            return lambda: list(recent(kind, (ext,))) if callable(recent) else []
        # the plan's files: file boxes as on every page (recent files of their type, Browse..., the clear button)
        self.xml_box = FileBox("Attune XML", recent_of("trackmap_xml", ".xml"),
                               open_files("Choose the Attune XML", dialog_filter("xml")))
        self.xml = self.xml_box.edit                     # (its text box: read and set as before)
        self.xml.textChanged.connect(self._xml_changed)
        self.xml_box.dropped.connect(self.take_files)    # (a VPT or PDFs dropped on it go where they belong)
        self.vpt_box = FileBox("VPT of the same plan", recent_of("trackmap_vpt", ".vpt"),
                               open_files("Choose the VPT of the same plan", dialog_filter("vpt")))
        self.vpt = self.vpt_box.edit
        self.vpt.setText(self._vpt)
        self.vpt_box.setToolTip("Keeps moving trains on their booked running lines (fast, slow...). A VPT beside "
                                "the XML is used by itself.")
        self.vpt.editingFinished.connect(self._vpt_typed)
        self.vpt_timer = QTimer(self)                    # (Browse..., a recent file or the clear button: used once
        self.vpt_timer.setSingleShot(True)               # the box has settled)
        self.vpt_timer.timeout.connect(self._vpt_typed)
        self.vpt.textChanged.connect(lambda _t: self.vpt_timer.start(XML_SETTLE_MS))
        self.vpt_box.dropped.connect(self.take_files)
        self.others_button = QPushButton()       # (windows11 draws a tool button's arrow over its text)
        self.others_button.setAccessibleName("Other operators' files")
        self.others_button.setToolTip("Other operators' Attune XML, VPT, CIF or F3 print files, drawn with the plan.")
        self.others_menu = QMenu(self.others_button)
        self.others_menu.aboutToShow.connect(self._fill_others_menu)
        self.others_button.setMenu(self.others_menu)
        self._others_note()
        # the files (folded away once the XML is chosen: Files shows them again)
        self.files_row = QWidget()
        files = QHBoxLayout(self.files_row)
        files.setContentsMargins(0, 0, 0, 0)
        files.setSpacing(theme.GAP)
        for words, box, stretch in (("Attune &XML", self.xml_box, 3), ("&VPT", self.vpt_box, 2)):
            name_label = QLabel(form_label_text(words, optional=box is self.vpt_box))
            name_label.setBuddy(box.edit)
            files.addWidget(name_label)
            files.addWidget(box, stretch)
        files.addWidget(self.others_button)
        self.place = QComboBox()
        self.place.setEditable(True)
        self.place.setAccessibleName("Place")
        self.place.setMinimumWidth(140)
        _narrow(self.place, 16)
        self.place.activated.connect(lambda _i: self._manual_show())
        self.place.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
        place_finder = self.place.completer()
        if place_finder is not None:                  # any part of the name: 'victoria' finds London Victoria
            place_finder.setFilterMode(Qt.MatchFlag.MatchContains)
            place_finder.setCompletionMode(QCompleter.CompletionMode.PopupCompletion)
        line = self.place.lineEdit()
        if line is not None:
            line.returnPressed.connect(self._manual_show)
            line.setPlaceholderText("Type a place")
        self.page_box = QComboBox()
        self.page_box.setAccessibleName("Page")
        self.page_box.setMinimumWidth(100)
        _narrow(self.page_box, 26)
        self.page_box.currentTextChanged.connect(self.page_box.setToolTip)    # (the whole name, when cut short)
        self.page_box.activated.connect(lambda _i: self._page_picked())
        self.day = QComboBox()
        self.day.setAccessibleName("Day")
        self.day.addItems(list(DAY_NAMES))
        self.day.setCurrentIndex(time.localtime().tm_wday)
        self.day.activated.connect(lambda _i: self._day_picked())
        self.mode = QComboBox()
        self.mode.setAccessibleName("Through the day or overnight")
        self.mode.addItems([style.DAY_MODE, style.NIGHT_MODE])
        self.mode.activated.connect(lambda _i: self._mode_changed())
        self.maps_button = QPushButton()       # (windows11 draws a tool button's arrow over its text)
        self.maps_button.setText("Maps")
        self.maps_button.setAccessibleName("Maps")
        self.maps_button.setToolTip("Add the track maps and keep them up to date: the Sectional Appendix, names, "
                                    "trimming and reading them again.")
        self.maps_menu = QMenu(self.maps_button)
        self.maps_menu.setToolTipsVisible(True)
        self.maps_menu.aboutToShow.connect(self._fill_maps_menu)
        self.maps_button.setMenu(self.maps_menu)
        self.reports_button = QPushButton("Reports")
        self.reports_button.setAccessibleName("Reports")
        self.reports_button.setToolTip("Reports and checks made from the map: coverage, late running, seats on a "
                                       "stretch, the Timetable Planning Rules and the map's speed.")
        self.reports_menu = QMenu(self.reports_button)
        self.reports_menu.setToolTipsVisible(True)
        self.reports_menu.aboutToShow.connect(self._fill_reports_menu)
        self.reports_button.setMenu(self.reports_menu)
        if self.in_window:
            self.new_window = QPushButton("Move to the main window")
            self.new_window.setToolTip("Show this map in the main window, at the same place, page, time and zoom, "
                                       "and close this window.")
            self.new_window.clicked.connect(self.move_to_main)
        else:
            self.new_window = QPushButton("New window")
            self.new_window.setToolTip("Open another map in a window of its own, at this place.")
            self.new_window.clicked.connect(lambda: open_window(self.window_, self.xml.text(),
                                                                self.place.currentText()))
        # Find: a train or a place, and the map glides there (the search box every page has)
        self.find_box = search_box("Find a train or place", "Find a train or place")
        self.find_box.setToolTip("A headcode (e.g. 2C08) or a place: the map moves there (Ctrl+F).")
        self.find_box.setMinimumWidth(160)               # (the bar is full: narrower than a list's search box)
        self._find_words = QStringListModel(self)
        finder = QCompleter(self._find_words, self.find_box)
        finder.setCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        finder.setFilterMode(Qt.MatchFlag.MatchContains)
        finder.setMaxVisibleItems(12)
        finder.activated.connect(self.find_on_map)
        self.find_box.setCompleter(finder)
        self.find_box.returnPressed.connect(lambda: self.find_on_map(self.find_box.text()))
        self.find_box.textEdited.connect(lambda _t: self._find_suggestions())
        self.files_button = QPushButton("Files")
        self.files_button.setCheckable(True)
        self.files_button.setAccessibleName("Show the files")
        self.files_button.setToolTip("Show or hide the Attune XML, VPT and other operators' files.")
        self.files_button.toggled.connect(self.files_row.setVisible)
        bar_row = QHBoxLayout()
        bar_row.setSpacing(theme.GAP)
        place_label = QLabel(form_label_text("&Place"))
        place_label.setBuddy(self.place)
        bar_row.addWidget(place_label)
        bar_row.addWidget(self.place, 3)
        self._page_label = QLabel(form_label_text("Pa&ge"))
        self._page_label.setBuddy(self.page_box)
        bar_row.addWidget(self._page_label)
        bar_row.addWidget(self.page_box, 2)
        bar_row.addWidget(self.day)
        bar_row.addWidget(self.mode)
        if self.in_window:                               # (a map's own window: no header, the bar has room)
            bar_row.addWidget(self.find_box, 2)
        else:                                            # (at the header's right, as a page's search: the bar
            self.find_box.setMinimumWidth(220)           #  overflowed a 1,280 px window with it)
            self._header_row.addWidget(self.find_box, 0, Qt.AlignmentFlag.AlignVCenter)
        self.network_button = QPushButton("Network")
        self.network_button.setCheckable(True)
        self.network_button.setAccessibleName("Network")
        self.network_button.setToolTip("Every train of the day on a map of the network, at the time shown (N).")
        self.network_button.toggled.connect(self.show_network)
        bar_row.addWidget(self.network_button)
        self.live_button = QPushButton("Live trains")
        self.live_button.setCheckable(True)
        self.live_button.setAccessibleName("Live trains")
        self.live_button.setToolTip("Real trains now on the network and the track diagrams, from Network Rail's feeds "
                                    "with your Network Rail open data account (Settings > Accounts and keys).")
        self.live_button.toggled.connect(self.show_live)
        bar_row.addWidget(self.live_button)
        self.feed: Any = None                           # the live feed (tpt_qt.trackmap.live; made when first used)
        self._live_signals: Tuple[Any, Dict[str, Any]] = (None, {})   # (a page, its signals by name), for Live
        self._page_signals: Any = None                  # (the kept maps, every page's signals): a train's page
        self._live_boxes: List[Tuple[float, float, float, float, Any]] = []   # real trains drawn on the page
        self._signalling_at = 0.0                                  # when the network's signals were last placed
        self._live_marks: List[Tuple[float, float, Any]] = []   # learned signals drawn: (screen x, y, SignalMark)
        self._track_near: Tuple[Any, Dict[Any, list]] = (None, {})    # (a page, the track by each signal shown)
        self.plans_button = QPushButton("Plans")
        self.plans_button.setAccessibleName("Plans on the network")
        self.plans_button.setToolTip("More Attune XMLs shown on the network with this one (the rest of GTR).")
        self.plans_menu = QMenu(self.plans_button)
        self.plans_menu.aboutToShow.connect(self._fill_plans_menu)
        self.plans_button.setMenu(self.plans_menu)
        self.plans_button.hide()                       # (with the network)
        bar_row.addWidget(self.plans_button)
        bar_row.addWidget(self.maps_button)
        bar_row.addWidget(self.new_window)
        bar_row.addWidget(self.files_button)
        rows.addLayout(bar_row)
        rows.addWidget(self.files_row)
        lay.addWidget(top)
        self.old_note = QLabel("")
        self.old_note.setWordWrap(True)
        self.old_note.setAccessibleName("Track map notes")
        self.old_note.setProperty("role", "warn")
        self.old_note.hide()
        lay.addWidget(self.old_note)
        self.status = _StatusLine("", self._status_said)
        self.status.setWordWrap(True)
        self.status.setProperty("role", "note")
        self.status.setAccessibleName("Status")
        # beside the status line: Settings at the page its words name, and Open / Open folder after a save
        self.status_settings = QPushButton("Open Settings...")
        self.status_settings.setProperty("role", "quiet")
        self.status_settings.setAutoDefault(False)
        self.status_settings.clicked.connect(self._open_named_settings)
        self.status_settings.hide()
        self.status_open: List[QPushButton] = []
        self._status_actions: List[Callable[[], object]] = []
        self._keep_actions = False                       # (the status line set with its own next steps)
        for n, words in enumerate(("Open", "Open folder")):
            b = QPushButton(words)
            b.setProperty("role", "quiet")
            b.setAutoDefault(False)
            b.setAccessibleName("Open the file just saved" if words == "Open" else "Open the folder it is in")
            b.clicked.connect(lambda _c=False, i=n: self._status_action(i))
            b.hide()
            self.status_open.append(b)
        self.job = JobControls(self.status, self, "Stop once the maps being read are done: the rest are kept as "
                                                  "they were.")       # the upkeep jobs' progress and Stop
        self.delays_job = JobControls(self.status, self, "Stop reading the delay files. No delays are shown.")
        self.loading = LoadingBar(self)                  # what is still being got ready, and how far it has got
        self._loads: Dict[str, Tuple[str, Optional[float]]] = {}    # each piece loading: (its words, share done)
        self._delays: Any = None                         # Network Rail's delay files read (mapdata.delays.Delays)
        self._delay_hours: str = "day"                   # ... the hours and operators shown (Delays shown)
        self._delay_ops: Optional[tuple] = None
        self._delays_asked = 0
        self._placer: Any = None                         # (network, mapdata.stretches.Placer): ways found once
        self._placer_lock = threading.Lock()             # (one helper thread at a time places a layer)
        self._layer_asked: Dict[str, int] = {}           # each layer's latest placing asked for (stale ones dropped)
        self._works: Any = None                          # National Rail's incidents shown (mapdata.works)
        self._works_find: Any = None                     # (placer, possessions.end_finder): names to TIPLOCs
        self._net_seen: set = set()                      # the network's pieces seen loading since it was opened
        self._net_idle = 0                               # ... and looks since the last of them was done
        self._plans_got = 0                              # the last plans read asked for (_plans_req) that came in
        self._national_busy = False                      # today's national timetable being read
        self._load_timer = QTimer(self)                  # (the network's pieces looked at while any is loading)
        self._load_timer.setInterval(LOAD_LOOK_MS)
        self._load_timer.timeout.connect(self._network_loading)
        status_row = QHBoxLayout()
        status_row.addWidget(self.job)
        status_row.addWidget(self.delays_job)
        status_row.addWidget(self.loading)
        status_row.addWidget(self.status, 1)
        status_row.addWidget(self.status_settings)
        for b in self.status_open:
            status_row.addWidget(b)
        lay.addLayout(status_row)
        # time (built here, placed in the bar under the map)
        self.back = QPushButton("Previous")
        self.back.setToolTip("The previous time something happens here (Left).")
        self.back.clicked.connect(lambda: self.step(-1))
        self.play_button = QPushButton("Play")
        self.play_button.setProperty("role", "primary")
        self.play_button.setToolTip("Play through the day (Space).")
        self.play_button.clicked.connect(self.toggle_play)
        self.fwd = QPushButton("Next")
        self.fwd.setToolTip("The next time something happens here (Right).")
        self.fwd.clicked.connect(lambda: self.step(1))
        self.speed = QComboBox()
        self.speed.setAccessibleName("Speed")
        self.speed.addItems(style.SPEED_CHOICES)
        self.speed.setCurrentText("5 min / s")
        self.speed.activated.connect(lambda _i: self._speed_changed())
        self.slider = QSlider(Qt.Orientation.Horizontal)
        self.slider.setAccessibleName("Time of day")
        self.slider.setRange(0, playclock.DAY_END)
        self.slider.setValue(self.t)
        self.slider.valueChanged.connect(self._slid)
        self.time_label = QLabel("")
        self.time_label.setMinimumWidth(110)
        self.time_label.setAccessibleName("Time shown")
        self.follow_box = QComboBox()
        self.follow_box.setEditable(True)
        self.follow_box.setAccessibleName("Train to follow")
        self.follow_box.setMinimumWidth(160)            # (it can give way in high contrast, whose wider buttons
        #  fill the row in a 1,280 px window; it is wider when there is room)
        _narrow(self.follow_box, 22)
        self.follow_button = QPushButton("Follow")
        self.follow_button.setToolTip("The map moves with the train from place to place as the time moves.")
        self.follow_button.clicked.connect(self._follow_picked)
        self.stop_button = QPushButton("Stop following")
        self.stop_button.setEnabled(False)
        self.stop_button.clicked.connect(self.stop_following)
        self.follow_label = QLabel("")
        self.follow_label.setAccessibleName("Train followed")
        self.follow_label.setProperty("role", "note")
        self.follow_label.setWordWrap(True)              # (a long journey wraps: it widened the window to 2,145 px)
        self.follow_label.setMinimumWidth(80)
        # what is shown: a menu of ticks (each an action that keeps its tick)
        flags = style.show_flags(self.window_.opts.trackmap_show)
        self.show_button = QPushButton("Show")
        self.show_button.setAccessibleName("What the map shows")
        self.show_button.setToolTip("What the map shows: the words beside each train, the network's layers and "
                                    "Live trains' choices.")
        self.show_menu = QMenu(self.show_button)
        self.show_ticks: Dict[str, QAction] = {}
        labels = {key: label for key, label, _on in style.SHOW}
        placed = set()
        for section, section_keys in style.SHOW_SECTIONS:     # (in sections: what each tick acts on is plain)
            if self.show_menu.actions():                  # (a heading the reader can see: Windows 11's menus draw
                self.show_menu.addSeparator()             # a section as a bare line, without its name)
            heading = self.show_menu.addAction(section)
            heading.setEnabled(False)
            heading.setProperty("heading", True)
            for kind, key, indented in style.show_items(section_keys):
                if kind == "heading":
                    sub = self.show_menu.addAction(style.INDENT[:1] + key)
                    sub.setEnabled(False)
                    continue
                if key not in labels:
                    continue
                placed.add(key)
                tick = QAction((style.INDENT if indented else "") + style.show_label(labels[key]), self.show_menu)
                tick.setCheckable(True)
                tick.setChecked(flags[key])
                tick.toggled.connect(lambda _on, k=key: self._shown_changed(k))
                self.show_menu.addAction(tick)
                self.show_ticks[key] = tick
        for key, label, _on in style.SHOW:            # (any not in a section yet: at the end)
            if key not in placed:
                tick = QAction(label, self.show_menu)
                tick.setCheckable(True)
                tick.setChecked(flags[key])
                tick.toggled.connect(lambda _on, k=key: self._shown_changed(k))
                self.show_menu.addAction(tick)
                self.show_ticks[key] = tick
        self.show_menu.addSeparator()                     # the data layers read from other data (filled as opened)
        self.data_menu = self.show_menu.addMenu("Data on the network")
        self.data_menu.aboutToShow.connect(self._fill_data_menu)
        self._fill_data_menu()                            # (filled now too: a menu with no items shows no arrow)
        self.show_button.setMenu(self.show_menu)
        from tpt_qt.trackmap.opkey import OperatorKey
        self.key = OperatorKey()
        self.legend = self.key.lead                      # (the colours' words: lateness in Live)
        self._hidden_ops = frozenset(self.window_.opts.trackmap_hidden_operators)
        self._key_keys: Tuple[frozenset, list] = (frozenset(), [])   # (the operators in the key, in its order)
        self.key.changed.connect(self._ops_hidden)
        # the map, the minimap and the side panel
        split = QSplitter(Qt.Orientation.Horizontal)
        holder = QFrame()
        holder.setObjectName("mapFrame")              # (a thin edge, as the cards have)
        hl = QVBoxLayout(holder)
        hl.setContentsMargins(1, 1, 1, 1)
        self.quick = QQuickView()
        self.quick.sceneGraphError.connect(self._graphics_failed)
        self.quick.frameSwapped.connect(self._swapped, Qt.ConnectionType.QueuedConnection)
        fmt = QSurfaceFormat()
        fmt.setSamples(MSAA)
        self.quick.setFormat(fmt)
        self.quick.setResizeMode(QQuickView.ResizeMode.SizeRootObjectToView)
        self.map = MapView(self.quick.contentItem())
        self.map.viewChanged.connect(self._view_moved)
        self.map.settled.connect(self._settled)
        self.map.clicked.connect(self._clicked)
        self.map.hovered.connect(self._hovered)
        self.map.filesDropped.connect(self._files_dropped)
        self.container = QWidget.createWindowContainer(self.quick, holder)
        self.container.setAccessibleName("Map")
        self.container.setMinimumSize(400, 300)
        self.container.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.container.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        hl.addWidget(self.container, 1)
        self._map_holder = hl
        self.quick.contentItem().widthChanged.connect(self._resized)
        self.quick.contentItem().heightChanged.connect(self._resized)
        self.minimap = MapCorner(self.quick.contentItem(), self._view_box, self._page_size)
        self.minimap.zoomIn.connect(lambda: self._zoom_key(1.25))
        self.minimap.zoomOut.connect(lambda: self._zoom_key(1 / 1.25))
        self.minimap.fitAll.connect(self.fit)
        self.minimap.centreOn.connect(self._centre_on)
        self.minimap.hint.connect(self._corner_hint)
        self.card = HoverCard(self.quick.contentItem())
        self.map.left.connect(self.card.hide_card)
        from tpt_qt.trackmap.hud import MapHint
        self.empty_hint = MapHint(self.quick.contentItem())   # (what to do next, while no place is shown)
        split.addWidget(holder)
        side = QTabWidget()
        self.side = side
        side.setAccessibleName("Side panel")
        self.side_head = QLabel("")
        self.side_head.setAccessibleName("Place shown")
        self.side_head.hide()                         # (shown with the place's heading)
        trains = QWidget()
        tl = QVBoxLayout(trains)
        tl.setContentsMargins(0, 0, 0, 0)
        tl.addWidget(self.side_head)
        self.info = QTextBrowser()
        self.info.setAccessibleName("Trains here")
        self.info.setOpenLinks(False)
        self.info.setPlaceholderText("The trains at the place shown are listed here.")   # (one line: Qt does not
        #                                                                     wrap a placeholder)
        self.info.anchorClicked.connect(self._link)
        tl.addWidget(self.info, 1)
        side.addTab(trains, "Trains")
        listing = QWidget()
        ll = QVBoxLayout(listing)
        ll.setContentsMargins(0, 0, 0, 0)
        self.filter = search_box("Filter the list", "Filter the list")
        self.filter.setMinimumWidth(120)                 # (the panel's width, not a list's search box's)
        self.filter.setMaximumWidth(16777215)
        self.filter.textChanged.connect(self._filter_list)
        ll.addWidget(self.filter)
        self.table = QTableWidget(0, 4)
        self.table.setAccessibleName("Trains at the place")
        self.table.setHorizontalHeaderLabels(["Road", "Train", "Units", "Length"])
        self.table.setSortingEnabled(True)
        self.table.verticalHeader().hide()
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.cellClicked.connect(lambda r, _c: self._table_picked(r))
        ll.addWidget(self.table, 1)
        side.addTab(listing, "List")
        split.addWidget(side)
        split.setSizes([900, 340])
        split.setCollapsible(0, False)
        self.split = split
        side.setVisible(bool(self.window_.opts.trackmap_side))
        lay.addWidget(split, 1)
        # the bar under the map: the time on its first row; following, what is shown, export and print on its second
        bar = QFrame()
        bar.setObjectName("actionBar")
        bl = QVBoxLayout(bar)
        bl.setContentsMargins(0, theme.GAP, 0, theme.GAP)
        bl.setSpacing(theme.GAP)
        times = QHBoxLayout()
        for w in (self.back, self.play_button, self.fwd, self.speed):
            times.addWidget(w)
        times.addWidget(self.slider, 1)
        times.addWidget(self.time_label)
        bl.addLayout(times)
        more = QHBoxLayout()
        self._follow_title = QLabel(form_label_text("&Follow a train"))
        self._follow_title.setBuddy(self.follow_box)
        more.addWidget(self._follow_title)
        for w in (self.follow_box, self.follow_button, self.stop_button):
            more.addWidget(w)
        more.addWidget(self.follow_label, 1)
        more.addStretch(1)                               # (in Live, where following is put away, the buttons keep
        #  their size at the right)
        more.addWidget(self.show_button)
        more.addWidget(self.reports_button)              # (with Export and Print: what the map makes; the bar at the
        #  top has no room for it in a 1,280 px window)
        self.export_button = QPushButton("Export...")
        self.export_button.setToolTip("Save the map as shown as a PNG picture or a PDF page.")
        self.export_button.clicked.connect(self.export)
        self.print_button = QPushButton("Print...")
        self.print_button.setToolTip("Print the map as shown, with its place, day and time.")
        self.print_button.clicked.connect(self.print_map)
        more.addWidget(self.export_button)
        more.addWidget(self.print_button)
        self.side_button = QPushButton()
        self.side_button.setCheckable(True)
        self.side_button.setChecked(side.isVisibleTo(self) or bool(self.window_.opts.trackmap_side))
        self.side_button.setAccessibleName("Side panel")
        self.side_button.setToolTip("Show or hide the side panel (F9).")
        self.side_button.toggled.connect(self.show_side)
        self.full_button = QPushButton()
        self.full_button.setAccessibleName("Full screen")
        self.full_button.setToolTip("Fill the screen with the map (F11).")
        self.full_button.clicked.connect(self.toggle_full_screen)
        for b in (self.side_button, self.full_button):
            b.setFixedWidth(36)
            more.addWidget(b)
        self._find_icon = next((a for a in self.find_box.actions() if a.objectName() != "_q_qlineeditclearaction"),
                               None) or self.find_box.addAction(QIcon(), QLineEdit.ActionPosition.LeadingPosition)
        self._find_icon.setToolTip("Find the train or place typed.")   # (search_box's icon: a click finds, as
        self._find_icon.triggered.connect(lambda: self.find_on_map(self.find_box.text()))   # Enter does)
        self._button_icons()
        bl.addLayout(more)
        bl.addWidget(self.key)                           # (a row of its own, at most opkey.MAX_LINES lines)
        lay.addWidget(bar)
        arrows = _keeps_up_down()                        # (controls Up, Down and Space are passed on to)
        for keys, fn in (("Left", lambda: self.step(-1)), ("Right", lambda: self.step(1)),
                         ("Space", self._key_for(Qt.Key.Key_Space, " ", _keeps_space(), self.toggle_play)),
                         ("+", lambda: self._zoom_key(1.25)), ("=", lambda: self._zoom_key(1.25)),
                         ("-", lambda: self._zoom_key(1 / 1.25)), ("Home", self._home),
                         ("Escape", self._escape), ("Up", self._key_for(Qt.Key.Key_Up, "", arrows,
                                                                         lambda: self._pan(0, 60))),
                         ("Down", self._key_for(Qt.Key.Key_Down, "", arrows, lambda: self._pan(0, -60))),
                         ("Ctrl+Left", lambda: self._pan(60, 0)),
                         ("Ctrl+Right", lambda: self._pan(-60, 0)), ("F9", lambda: self.side_button.toggle()),
                         ("F11", self.toggle_full_screen), ("Ctrl+F", self._focus_find),
                         ("N", self._n_key)):
            sc = QShortcut(QKeySequence(keys), self)
            sc.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
            sc.activated.connect(fn)
        self.setAcceptDrops(True)

    def _page_header(self) -> QWidget:
        """The page's name and what it is for, as every tool page starts (widgets.page_header's title and
        subtitle), on one line so the map keeps its height. Not in a map's own window, whose title says it."""
        from tpt_qt import theme
        head = QWidget()
        head.setObjectName("pageHeader")
        row = QHBoxLayout(head)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(theme.GAP * 2)
        name = QLabel("Track map", head)
        name.setProperty("role", "title")
        name.setFont(theme.title_font(name.font()))
        name.setAccessibleName("Track map")
        about = _ShortenedLabel(ABOUT, head)            # (never widens the window: shortened with "..." when
        about.setProperty("role", "subtitle")            #  narrow, the whole line in its tooltip)
        about.setAccessibleName(ABOUT)
        drop = max(name.fontMetrics().descent() - about.fontMetrics().descent(), 0)
        about.setContentsMargins(0, 0, 0, drop)          # (on the title's baseline)
        row.addWidget(name, 0, Qt.AlignmentFlag.AlignBottom)
        row.addWidget(about, 1, Qt.AlignmentFlag.AlignBottom)
        self.title_label, self.about_label, self._header_row = name, about, row
        head.setVisible(not self.in_window)
        return head

    def guide_view(self) -> str:
        """Which part of the guide's Track map chapter F1 opens (rstools.guide.place_for): Live trains while they
        are on, the network view while it is shown, else places and pages."""
        return "live" if self.live_button.isChecked() else "network" if self.network_shown() else "place"

    # ================================================================================================ the status line
    def tell(self, text: str, why: str = "") -> None:
        """A failure, or what to do first, on the status line in the warning colour: no box to close (one is kept
        only where the planner must decide). `why`: the error's words, its first line said after `text`."""
        first = next((line.strip() for line in (why or "").splitlines() if line.strip()), "")
        if first and first != "failed" and first.rstrip(".") not in text:
            text = f"{text.rstrip()} {first}" if text.rstrip().endswith((".", ":")) else f"{text}: {first}"
        self.status.setText(one_paragraph(text), warn=True)

    def save_folder(self) -> str:
        """Where the map saves its reports, pictures and checks: the output folder in Settings > General ('' for
        Downloads, as rstools.fsutil.output_folder reads it)."""
        return self.window_.opts.save_folder("")

    def say_saved(self, path: str, words: str = "") -> None:
        """A file the map saved: said on the status line, with Open and Open folder beside it (widgets.open_actions,
        as Recent outputs opens them), until the line says something else."""
        from tpt_qt.widgets import open_actions
        acts = open_actions([path], self.window_)
        self._keep_actions = True
        try:
            # the file's name on the line (a full path wraps it onto two lines and the map under it moves); the
            # whole path in its tooltip
            self.status.setText((words or f"Saved: {path}").replace(path, os.path.basename(path)))
            self.status.setToolTip(path)
        finally:
            self._keep_actions = False
        self._status_actions = [go for _w, go in acts]
        names = [w for w, _go in acts]
        for b in self.status_open:
            b.setVisible(b.text() in names)

    def _status_action(self, n: int) -> None:
        if n < len(self._status_actions):
            self._status_actions[n]()

    def _status_said(self, text: str) -> None:
        """The status line changed: its next-step buttons go (unless say_saved set them), and a Settings page its
        words name ('Settings > Accounts and keys') gets Open Settings... beside it."""
        if not hasattr(self, "status_settings"):
            return
        if not self._keep_actions:
            self.status.setToolTip("")
        if not self._keep_actions and self._status_actions:
            self._status_actions = []
            for b in self.status_open:
                b.hide()
        page = settings_page_in(text)
        self.status.setMinimumHeight(max(b.sizeHint().height()                  # (the same height with its
                                         for b in [self.status_settings, *self.status_open]))
        self.status_settings.setVisible(bool(page))                               # buttons or without: the map
        #                                                                           under it does not jump)
        if page:
            self.status_settings.setToolTip(f"Open Settings > {page}.")
            self.status_settings.setAccessibleName(f"Open Settings at {page}")
            self.status_settings.setProperty("settings_page", page)

    def _open_named_settings(self) -> None:
        from tpt_qt.widgets import open_settings_at
        page = str(self.status_settings.property("settings_page") or "")
        if page:
            open_settings_at(self, page)

    # ================================================================================================ colours
    def recolour(self) -> None:
        """Light or dark map, as the window is; in high contrast the dark map on the palette's own window and text
        colours (Windows' high contrast ones)."""
        from PySide6.QtGui import QGuiApplication, QPalette
        from tpt_qt import theme
        name = theme.current(self.window_.opts.theme)
        self._dark = name in ("dark", "contrast")
        self._contrast = None
        if name == "contrast":
            pal = QGuiApplication.palette()
            self._contrast = dict(style.DARK, background=pal.color(QPalette.ColorRole.Window).name(),
                                  map_text=pal.color(QPalette.ColorRole.WindowText).name())
        colours = self.colours()
        self.quick.setColor(QColor(colours["background"]))
        if self.view is not None:
            self.minimap.set_page(self.view.page, colours)
        self.minimap.set_colours(colours)
        self.card.hide_card()
        if self.empty_hint.isVisible():                  # (the hint in the new theme's colours)
            self.empty_hint.show_hint(self.empty_hint.title, self.empty_hint.text, colours, *self._hint_look())
        self._button_icons()
        if self.network is not None:
            self.network.set_background(self.show_ticks["background"].isChecked() and self._contrast is None)
            self.network.recolour(colours)
        self._rebuild_static()
        self._draw_units()

    def colours(self) -> Dict[str, str]:
        if self._contrast is not None:
            return self._contrast
        return style.DARK if self._dark else style.LIGHT

    # ================================================================================================ the XML
    def _hint(self) -> None:
        from rstools.trackmap.pdfmap import stored_maps
        if not stored_maps():
            title, text = ("No track maps yet", "Drop track diagram PDFs on the map (or Maps > Add PDFs...) to "
                           "keep their track maps, then choose the Attune XML and a place.")
        elif not os.path.isfile(self.xml.text().strip()):
            title, text = "Choose a timetable", "Choose the Attune XML (Browse..., or drop it here), then a place."
        else:
            title, text = "Choose a place", "Type or pick a place, or open the network to see every train."
        if self.view is None:
            self.empty_hint.show_hint(title, text, self.colours(), *self._hint_look())
            self.status.setText("")                   # (said once, on the map)
        else:
            self.status.setText(text)
        self._controls_state()

    def _hint_look(self) -> Tuple[Tuple[QFont, QFont], Tuple[str, str]]:
        """The empty map's hint in the window's own type and colours: a page title's font over the body text, in the
        theme's text and quiet colours (high contrast: the palette's own text colour for both)."""
        from tpt_qt import theme
        base = QFont(self.font())
        if self._contrast is not None:
            ink = quiet = self._contrast["map_text"]
        else:
            c = theme.colours(theme.current(self.window_.opts.theme))
            ink, quiet = c.get("fg", "#1B1B1B"), c.get("muted", "#5A5A5A")
        return (theme.title_font(base), base), (ink, quiet)

    def _xml_changed(self) -> None:
        self.xml_timer.start(XML_SETTLE_MS)              # (no look at the disk for each key typed)

    def _xml_settled(self) -> None:
        """The XML box has stopped changing: the VPT beside the XML looked for (unless one was chosen by hand), then
        the XML read."""
        if not self._vpt_by_hand:
            from rstools.trackmap.otherops import vpt_beside
            xml = self.xml.text().strip()
            found = vpt_beside(xml) if os.path.isfile(xml) else ""
            if found != self._vpt:
                self._set_vpt(found, by_hand=False, read=False)
        self._read_places(True)

    def _day_name(self) -> str:
        return self.day.currentText()

    def _read_places(self, then_show: bool = True) -> None:
        from rstools.naming import plain_file_name
        xml = self.xml.text().strip()
        if not os.path.isfile(xml):
            self._hint()
            return
        self.status.setText("")                         # (the loading bar says what is read, and how far)
        self._places_req += 1
        req, day, chosen, vpt = self._places_req, self._day_name(), self._day_chosen, self._vpt
        self._loading_set("xml", f"Reading {plain_file_name(xml)}", 0.0)

        def work() -> None:
            from rstools import progress, quietgc
            from rstools.trackmap.pdfmap import TrackMapError
            from rstools.trackmap.session import read_places
            try:                                         # (no collection while the XML is read: each full one looked
                with quietgc.held(), progress.listen(lambda f: self.q.put(("loading", req, f))):   # through all of
                    got = read_places(xml, day, chosen, vpt)     # it, holding the window up to 0.3 s, 1.3 s in all)
                self.q.put(("places", (req, *got, then_show), ""))
            except TrackMapError as exc:
                self.q.put(("places", (req,), str(exc)))
            except Exception as exc:          # noqa: BLE001 - shown, and in the error log
                from rstools import errorlog
                self.q.put(("places", (req,), errorlog.describe(exc)))
        workers.start(work)

    def _xml_loading(self, req: int, done: float) -> None:
        if req == self._places_req and "xml" in self._loads:
            self._loading_set("xml", self._loads["xml"][0], done)

    def _places_in(self, value, error: str) -> None:
        if value[0] != self._places_req:
            return
        self._loading_end("xml")
        if error:
            self.tell(error)
            return
        _r, places, trains, day, matched, note, then_show = value
        self._routes = trains
        self._remember_files(matched is not None)
        self._pages_for = {}
        self._legend()
        if day != self._plans_day:                     # another day: the plans' trains of that day, read again
            self._plan_routes, self._plans_day = [], -1
        if self.network_shown():
            if self.window_.opts.network_plans or os.path.isfile(self.xml.text().strip()):
                self._read_plans()
            self._refresh_network()
        xml = self.xml.text().strip()
        if xml != self._folded_for:                    # a new XML read: its files fold away (Files shows them)
            self._folded_for = xml
            self.files_button.setChecked(False)
        if self.day.currentIndex() != day:
            self.day.setCurrentIndex(day)
        if self.network_shown() and self.network is not None:   # Show's overnight units and Section 4 made
            self.network.day = day                     # again for this plan and day (not the last one's)
            if self.show_ticks["stabling"].isChecked():
                self._stabling(say=False)
            if self.show_ticks["possessions"].isChecked():
                self._possessions()
        _fill(self.follow_box, [r.label() for r in self._routes])   # (the same trains every day of a plan:
        self.follow_box.setCurrentText("")                          # not filled again on a day change)
        waiting, self._marks_waiting = self._marks_waiting, None
        if waiting:                                    # (Side by side's marks, asked for before the XML was read: once
            QTimer.singleShot(0, self, lambda: self.show_marks(waiting))      # the page is shown, so they are said)
        self._read_others()
        typed = self.place.currentText()
        _fill(self.place, sorted((p for p, _n in places), key=lambda p: (p.casefold(), p)))
        self.place.setCurrentText(typed)
        if then_show and typed.strip():
            self.show_place(self._restore.get("page") if self._restore else None)
        elif self._sticky_status:
            self.status.setText(self._sticky_status)
        elif not typed.strip():
            from rstools.naming import plural
            busy = sum(1 for _p, n in places if n)
            self.status.setText(f"{plural(busy, 'place')} where units stand between trains: type or pick one.")
        self._sticky_status = ""
        if note:                                       # (the VPT could not be found or read: said, not in a box)
            if then_show and typed.strip():
                self._said_before_view, self._said_warn = note.rstrip(".") + ".", True
            else:
                self.tell(note)

    def _remember_files(self, vpt_read: bool) -> None:
        """The XML read (and the VPT, when its running lines were read) first in the recent files of their boxes and
        of every box of their type (MainWindow.add_recent)."""
        add = getattr(self.window_, "add_recent", None)
        if not callable(add):
            return
        xml = self.xml.text().strip()
        if os.path.isfile(xml):
            add("trackmap_xml", os.path.normpath(xml))
        if vpt_read and self._vpt and os.path.isfile(self._vpt):
            add("trackmap_vpt", self._vpt)

    def _day_picked(self) -> None:
        self._day_chosen = True
        self._read_places(then_show=False)
        self.show_place()

    def _mode_changed(self) -> None:
        night = self.mode.currentText() == style.NIGHT_MODE
        self._controls_state()                          # (overnight: one picture)
        if night and self.playing:
            self.toggle_play()
        self.show_place()

    def _manual_show(self) -> None:
        self._from_network = None
        if self.network_shown():                       # a place chosen: its track diagram
            self.show_network(False)
        if self.following is not None:
            self.stop_following()
        self.show_place()

    def _page_picked(self) -> None:
        i = self.page_box.currentIndex()
        if 0 <= i < len(self._pages):
            self.show_place(self._pages[i][0])

    # ================================================================================================ showing a place
    def _route_only(self) -> bool:
        from rstools.trackmap.follow import route_only
        return route_only(self.compare)

    def _shown_routes(self) -> list:
        from rstools.trackmap.follow import shown_routes
        return shown_routes(self.following, self.compare)

    def show_place(self, page: Optional[Tuple[str, int]] = None, alone: bool = False) -> None:
        """Show the place typed: on the page given, else the page showing most of its platforms and roads. `alone`
        (and whenever no Attune XML is chosen): the page without the plan's units, the place found among every
        station's names (Live's real trains are drawn on it)."""
        from rstools.trackmap.follow import extra
        from rstools.trackmap.pdfmap import stored_maps
        xml, place = self.xml.text().strip(), self.place.currentText().strip()
        only = self._route_only()
        if only:
            xml = ""
        alone = not only and (alone or not os.path.isfile(xml))
        if not ((only or alone or os.path.isfile(xml)) and place and stored_maps()):
            self._hint()
            return
        names, keys = extra(self._shown_routes())
        plan_xml = xml
        if alone:
            names, xml, only = {**self._all_names(), **names}, "", True
        night = self.mode.currentText() == style.NIGHT_MODE
        self._req += 1
        req, day = self._req, self._day_name()
        self.status.setText("")                         # (said on the loading bar)
        self._loading_set("place", f"Finding {place} on the track maps")
        self.setCursor(Qt.CursorShape.BusyCursor)
        opts = self.window_.opts
        opts.trackmap_xml, opts.trackmap_place = plan_xml, place
        cmp = self.compare
        ghost_xml = cmp.xml_a if cmp is not None and cmp.a is not None and cmp.xml_a != xml else ""

        def work() -> None:
            from rstools.trackmap.pdfmap import TrackMapError
            from rstools.trackmap.session import build_view
            try:
                if req != self._req:
                    return
                view, pages, ghost = build_view(xml, place, day, night, page, names, keys, only, ghost_xml)
                self.q.put(("view", (req, view, pages, ghost), ""))
            except TrackMapError as exc:
                self.q.put(("view", (req, None, None, None), str(exc)))
            except Exception as exc:          # noqa: BLE001 - shown, and in the error log
                from rstools import errorlog
                self.q.put(("view", (req, None, None, None), errorlog.describe(exc)))
        workers.start(work)

    def _view_in(self, value, error: str) -> None:
        req, view, pages, ghost = value
        if req != self._req:
            return
        self._loading_end("place")
        self.unsetCursor()
        if error:
            first = (error.splitlines() or ["Failed"])[0]
            if self.following is not None and self.view is not None:
                self.status.setText(f"{first} The map stays where it was while the train is followed.")
                return
            self._live_boxes = []
            if self._from_network is not None and self.network is not None:   # (opened from the network, and no
                name, self._from_network = self._from_network, None             #  page kept shows it: back there)
                self.show_network(True)
                self.status.setText(f"No track diagram kept shows {name}: add the PDF that does (Maps > Add "
                                    "PDFs...).")
                return
            self.status.setText(first)
            self.view = self.ghost = self.scene = None
            self.map.set_page([], [], QRectF())
            self.map.overlay.set_items([], [], [], [])
            self.info.setPlainText(first)
            self.table.setRowCount(0)
            self._choices, self._pages = [], []          # (nothing left of the last place: its pages, overview and
            self.page_box.clear()                        # heading went with its map)
            self.minimap.set_page(None, self.colours())
            self.side_head.setText("")
            return
        from rstools.trackmap.session import page_labels
        if pages is not None:
            self._choices = pages
            self._pages = page_labels(pages)
            self.page_box.clear()
            self.page_box.addItems([label for _i, label in self._pages])
        shown = (view.map_name, view.page.index)
        index = next((i for i, (key, _l) in enumerate(self._pages) if key == shown), -1)
        if index >= 0:
            self.page_box.setCurrentIndex(index)
        self.view, self.ghost = view, ghost
        self.empty_hint.setVisible(False)
        self._controls_state()
        self.picked = self._pick_key = None
        self._run_places = None
        self._page_routes = None
        self._names = self._track_labels = []
        self.map.set_page([], [], QRectF(0, 0, view.page.width, view.page.height))
        self._backdrop()
        self.minimap.set_page(view.page, self.colours())
        self.minimap.set_overview(self.show_ticks["overview"].isChecked())
        self.card.hide_card()
        restore, self._restore = self._restore, None
        if restore is not None and restore.get("view") and (restore.get("page") in (None, shown)):
            self.map.set_view(*restore["view"])
            self.map.settle()
        else:
            self.fit()
        self._report()
        said, self._said_before_view = self._said_before_view, ""
        warn, self._said_warn = self._said_warn, False
        if said:                                       # (what a maps job said stays in front of the place's report)
            self.status.setText(f"{said} {self.status.text()}", warn=warn)
        if self._want is not None:
            train, self._want = self._want, None
            self.set_time(self.t)
            from rstools.trackmap.panel import index_of
            i = index_of(self.scene, train)
            if i is not None and self.following is None:
                self.pick(i)
        if self._play_when_shown:
            self._play_when_shown = False
            if not self.playing and not view.night:
                self.toggle_play()

    def _report(self) -> None:
        from rstools.trackmap.follow import report_text
        if self.view is not None:
            self.status.setText(report_text(self.view, self.compare, self._route_only()))

    def fit(self) -> None:
        """The place in view (Home: the whole page)."""
        if self.view is None:
            return
        box = self.view.focus()
        page = self.view.page
        x0, y0, x1, y1 = box or (0.0, 0.0, page.width, page.height)
        self.map.fit(QRectF(x0, y0, max(x1 - x0, 1), max(y1 - y0, 1)))

    def _resized(self) -> None:
        self.map.setSize(self.quick.contentItem().size())
        self.minimap.place()
        self.empty_hint.place()
        if self.view is not None and (self.map.scale_ == 1.0 or self.map.at_fit()):
            self.fit()                                 # (full screen and back keep a fitted map fitted)

    def _zoom_key(self, factor: float) -> None:
        if self.network_shown():
            self.network.zoom(factor)
            return
        self.map.ease_zoom(factor, self.map.width() / 2, self.map.height() / 2)
        self.settle_timer.start(SETTLE_MS)

    def _home(self) -> None:
        if self.network_shown():
            self.network.fit()
        else:
            self.fit()

    def _pan(self, dx: float, dy: float) -> None:
        if self.network_shown():
            self.network.map.pan(dx, dy)
            self.network.map.settle()
        else:
            self.map.pan(dx, dy)

    def _n_key(self) -> None:
        """N: the network shown or hidden; in a list or a box that is not typed in, the letter goes to it."""
        from PySide6.QtWidgets import QAbstractItemView
        if not _pass_key(Qt.Key.Key_N, "n", (QAbstractItemView, QComboBox)):
            self.network_button.toggle()

    @staticmethod
    def _key_for(key: Qt.Key, text: str, kinds: tuple, fn: Callable[[], None]) -> Callable[[], None]:
        """A page shortcut that leaves its key to a focused control of these kinds (Space to a button, Up and Down
        to a list or box), as N does; elsewhere the key does fn."""
        def act() -> None:
            if not _pass_key(key, text, kinds):
                fn()
        return act

    # ================================================================================================ drawing
    def _view_moved(self) -> None:
        if not self.map.moving:          # (while it is dragged or eased the GPU carries the trains with it: they
            self._draw_units()           # are placed afresh once it stops)
        self.minimap.update()
        self.card.hide_card()
        self.settle_timer.start(SETTLE_MS)

    def _settled(self) -> None:
        self.settle_timer.stop()                 # (settled once: not again when the timer would have fired)
        if self._from_network and self.view is not None and not self.network_shown():
            from rstools.network.model import RETURN_BELOW
            page = self.view.page
            whole = min(self.map.width() / max(page.width, 1.0), self.map.height() / max(page.height, 1.0))
            if self.map.scale_ < RETURN_BELOW * whole:
                self._back_to_network()
                return
        if self._static_at == (id(self.view), self.map.scale_):
            self.map.lines.set_scale(self.map.scale_)   # (only moved: the track stays as built, measured again
        else:                                            # from the view's centre when it has gone far)
            self._rebuild_static()
        self._draw_units()

    def _rebuild_static(self) -> None:
        """The track and the map's names for the zoom now: line widths in screen pixels, dashes cut to their length
        on screen, and names at a size that can be read (pdfmap.legible: zoomed out, only the large ones)."""
        from rstools.trackmap import raster
        from rstools.trackmap.pdfmap import apart, legible, map_text, shown_names, track_label
        if self.view is None:
            return
        page, k = self.view.page, max(self.map.scale_, 1e-6)
        colours = self.colours()
        lines = []
        for s in raster.strokes(page.tracks):
            colour = rgb(raster.PLATFORM_EDGE if s.kind == "platform" else colours.get(s.kind, "#777777"))
            width = raster.line_width(s.kind, k)
            parts = raster.dashes(s.pts, raster.DASH[0] / k, raster.DASH[1] / k) if s.dashed and \
                s.kind != "platform" else [list(s.pts)]
            for pts in parts:
                for a, b in zip(pts, pts[1:]):
                    lines.append((a[0], a[1], b[0], b[1], width, colour))
        self.map.lines.set_lines(lines, k)
        every = self.show_ticks["alltext"].isChecked()
        if not self._names or getattr(self, "_names_every", None) != every:
            names = [((lb.x, lb.y), lb.text if every else map_text(lb.text), lb.size)
                     for lb in (page.labels if every else shown_names(page))]
            self._names = names if every else apart(names)
            self._track_labels = [] if every else [((lb.x, lb.y), map_text(lb.text), lb.size) for lb in page.labels
                                                   if track_label(lb.text, page.title)]
            self._names_every = every
        shown = self._names if every else [n for n in self._names if legible(n[2], k)]
        text = rgb(colours["map_text"])
        labels = []
        for (x, y), words, size in shown:               # (each held at its place: while the map zooms it keeps
            px = style.map_font_px(size, k)              # there, at the size it will settle at)
            labels.append((x - _advance(px, words) / 2 / k, y - px * 0.6 / k, words,
                           px * 0.75 / k, text, x, y, size))
        self.map.labels.sizer = style.map_font_size
        self.map.labels.set_labels(labels, k)
        self._static_at = (id(self.view), self.map.scale_)

    def _show_flags(self) -> Dict[str, bool]:
        return {k: t.isChecked() for k, t in self.show_ticks.items()}

    def _draw_units(self) -> None:
        """The trains and units at the time shown: bars, labels placed clear of each other (scene.place_labels),
        counted roads' badges, depot counts; then the side panel and the list."""
        if self.view is None:                          # (nothing shown: no names file to read)
            return
        from rstools.trackmap.mapnames import holding
        holding(self._draw_units_held)()

    def _xy(self, p) -> Tuple[float, float]:
        return self.map.to_screen((p[0], p[1]))

    def _unit_colours(self, stand) -> Tuple[str, str]:
        return style.unit_colours(style.operator_of(stand, self._ops))

    def _draw_units_held(self) -> None:
        from rstools.trackmap.engine import clock, clock_day
        from rstools.trackmap.scene import near_paths, place_labels, train_text
        view = self.view
        if view is None:
            self._live_boxes = []
            return
        sc = self.scene = view.at(self.t)
        if self._hidden_ops:                             # (operators ticked off in the key: their units not drawn)
            from rstools.trackmap.operators import brand_key
            shown = [tr for tr in sc.trains
                     if brand_key(style.operator_of(tr.stands[0], self._ops)) not in self._hidden_ops]
            if len(shown) != len(sc.trains):
                ids = {id(s) for tr in shown for s in tr.stands}
                sc.trains, sc.units = shown, [u for u in sc.units if id(u.stand) in ids]
        key = self._pick_key
        self.picked = next((i for i, tr in enumerate(sc.trains)
                            if key is not None and (tr.stands[0].unit, tr.stands[0].start) == key), None)
        if self.following is not None:
            from rstools.trackmap.panel import index_of
            self.picked = index_of(sc, self.following.train)
            self.follow_label.setText(self._follow_text())
        self.time_label.setText("Night" if view.night else clock_day(self.t))
        show = self._show_flags()
        k = self.map.scale_
        width = style.bar_width(k, self.show_ticks["bigtrains"].isChecked())
        colours = self.colours()
        polys: list = []
        boxes: list = []
        dots: list = []
        words: list = []
        bars: List[Tuple[float, float, float, float]] = []
        self._hit = []
        ops = show.get("operators", False)

        def bar(path, colour: str, i: int, edge: bool = False) -> None:
            pts = [self._xy(p) for p in path]
            if edge:
                polys.append((pts, width + 4, rgb(style.OVER)))
            polys.append((pts, width, rgb(colour)))
            if i >= 0:
                self._hit.append((i, pts))
            for p, q in zip(pts, pts[1:] or pts):
                bars.append((min(p[0], q[0]) - 2, min(p[1], q[1]) - 2, max(p[0], q[0]) + 2, max(p[1], q[1]) + 2))

        ghosts = self._ghost_trains() if not view.night else []
        for path, _a, _b, _lines, _same in ghosts:
            pts = [self._xy(p) for p in path]
            polys.append((pts, width + 8, rgb(style.GHOST)))
            for p, q in zip(pts, pts[1:] or pts):
                bars.append((min(p[0], q[0]) - 6, min(p[1], q[1]) - 6, max(p[0], q[0]) + 6, max(p[1], q[1]) + 6))
        runs = self._runs(bool(ghosts))
        if runs and self._keep_in_sight(runs):
            QTimer.singleShot(0, self._draw_units)
        self._run_hit = []
        for run, kind, _lines, col, route in runs:
            pts = [self._xy(p) for p in run.body]
            if kind != "ghost":
                self._run_hit.append((route, run, pts))
            if kind == "ghost":
                polys.append((pts, width + 8, rgb(style.GHOST)))
            else:
                polys.append((pts, width + 2, rgb(col)))
            fx, fy = self._xy(run.front)
            dots.append((fx, fy, width / 2 + 3, rgb(style.GHOST_LINE if kind == "ghost" else col), (255, 255, 255)))
            arrow = style.arrow_head(pts, (fx, fy), width / 2 + 3)       # which way it is going
            if arrow:
                polys.append((arrow, 2, rgb(style.GHOST_LINE if kind == "ghost" else col)))
            reach = width / 2 + 12                                        # labels keep clear of the dot and arrow
            bars.append((fx - reach, fy - reach, fx + reach, fy + reach))
            for p, q in zip(pts, pts[1:] or pts):
                bars.append((min(p[0], q[0]) - 6, min(p[1], q[1]) - 6, max(p[0], q[0]) + 6, max(p[1], q[1]) + 6))
        if show["length"]:
            for i, tr in enumerate(sc.trains):
                base = self._unit_colours(tr.stands[0])[0] if ops else style.UNIT[0]
                colour = style.PICKED if i == self.picked else (base if ops else (style.OVER if tr.over
                                                                                    else style.UNIT[0]))
                bar(tr.path or [tr.a, tr.b], colour, i, ops and tr.over)
        else:
            index = {id(s): (i, j) for i, tr in enumerate(sc.trains) for j, s in enumerate(tr.stands)}
            for u in sc.units:
                i, j = index.get(id(u.stand), (-1, 0))
                own = self._unit_colours(u.stand)[j % 2] if ops else (style.OVER if u.beyond else style.UNIT[j % 2])
                bar(u.path or [u.a, u.b], style.PICKED if i == self.picked else own, i, ops and u.beyond)
        font_px = 11
        metrics = _metrics(font_px)
        bold_metrics = _metrics(font_px, True)
        line_h = metrics.lineSpacing()
        tagged = set()
        for tr in sc.trains:                         # a counted road's number (not on the map) at its stop end
            road = view.roads.get(tr.key)
            if road is None or not road.counted or id(road) in tagged:
                continue
            tagged.add(id(road))
            x, y = style.badge_spot(self._xy(road.pts[0]), self._xy(road.pts[min(1, len(road.pts) - 1)]))
            text = f"Rd {road.number}"
            half, tall = metrics.horizontalAdvance(text) / 2 + 3, line_h / 2 + 1
            badge_fill, badge_edge, badge_ink = style.ROAD_BADGE
            boxes.append((x - half, y - tall, x + half, y + tall, rgb(badge_fill), rgb(badge_edge), 1))
            words.append((x, y, text, font_px, rgb(badge_ink), False))
            bars.append((x - half, y - tall, x + half, y + tall))
        if show.get("signs") and k >= style.SIGNS_FROM:     # every signal, set of points and crossing named
            from rstools.trackmap.running import graph_of   # (zoomed in: style.SIGNS_FROM)
            from rstools.trackmap.signs import signs_of
            cw0, ch0 = self.map.width(), self.map.height()
            ink = rgb(colours["track_text"])
            mark = {"signal": rgb(style.SIGNAL_MARK), "points": rgb(style.POINTS_MARK),
                    "crossing": rgb(style.CROSSING_MARK)}
            px = style.map_font_px(4.5, k)
            for s in signs_of(view.page, graph_of(view.page)):
                x, y = self._xy(s.on)
                if not (-EDGE <= x <= cw0 + EDGE and -EDGE <= y <= ch0 + EDGE):
                    continue
                dots.append((x, y, 3.5, mark[s.kind], (255, 255, 255)))
                tx, ty = self._xy(s.at)
                words.append((tx, ty, s.text, px, ink, s.kind == "signal"))
                half = _advance(px, s.text) / 2 + 1
                bars.append((tx - half, ty - px / 2, tx + half, ty + px / 2))
        if self._track_labels and sc.units:          # signal and points numbers only on the trains' way
            paths = [u.path or [u.a, u.b] for u in sc.units]
            for i in near_paths([w for w, _t, _s in self._track_labels], paths):
                (x, y), text = self._xy(self._track_labels[i][0]), self._track_labels[i][1]
                px = style.map_font_px(self._track_labels[i][2], k)
                words.append((x, y, text, px, rgb(colours["track_text"]), False))
                half = _advance(px, text) / 2 + 1
                bars.append((x - half, y - px / 2, x + half, y + px / 2))
        cw, ch = self.map.width(), self.map.height()
        names = []
        for where, text, size in (self._names if show["alltext"] else
                                  [n for n in self._names if _legible(n[2], k)]):
            x, y = self._xy(where)
            if -EDGE <= x <= cw + EDGE and -EDGE <= y <= ch + EDGE:
                px = style.map_font_px(size, k)
                half = _advance(px, text) / 2
                names.append((x - half, y - px / 2, x + half, y + px / 2))
        texts = [train_text(tr, show, clock, view.night) for tr in sc.trains]
        n = len(texts)
        cmp = self.compare
        if cmp is not None and cmp.b is not None:
            same = any(g[4] for g in ghosts)
            for i, tr in enumerate(sc.trains):
                if any(cmp.b.train in (st.leaves_as, st.arrived_as) for st in tr.stands):
                    texts[i] = [f"{cmp.names[1]} & {cmp.names[0]} (same place)" if same else cmp.names[1]] + texts[i]
                    break
        ghost_items = [(a, b, lines) for _p, a, b, lines, _s in ghosts if lines]
        kinds = ["ghost"] * len(ghost_items)
        for run, kind, lines, col, _route in runs:
            ghost_items.append((run.body[0], run.front, lines))
            kinds.append(kind if kind == "ghost" else col)
        texts += [lines for _a, _b, lines in ghost_items]
        items = [(self._xy(tr.a), self._xy(tr.b), max((bold_metrics.horizontalAdvance(t) for t in lines),
                                                      default=0) + 8, line_h * len(lines) + 2)
                 for tr, lines in zip(sc.trains, texts)]
        items += [(self._xy(a), self._xy(b), max((bold_metrics.horizontalAdvance(t) for t in lines), default=0) + 8,
                   line_h * len(lines) + 2) for a, b, lines in ghost_items]
        live_signs = []                              # Live: real trains at their berths' signals (placed first:
        if self.feed is not None and self.feed.on:   # the plan's labels keep clear of them)
            at_sign: Dict[int, int] = {}                 # trains already shown at a signal (a queue in one berth)
            for sign, tr in self.live_on_page():
                x, y = self._xy(sign.on)                 # (on the track at its signal, not where the number is)
                if not (-EDGE <= x <= cw + EDGE and -EDGE <= y <= ch + EDGE):
                    continue
                stacked = at_sign.get(id(sign), 0)       # (not n: that is how many of the labels are the plan's)
                at_sign[id(sign)] = stacked + 1
                y -= stacked * (line_h + 8)              # (each one more stacked over the last, never on it)
                w = bold_metrics.horizontalAdvance(tr.headcode) + 8
                live_signs.append((x, y, w, tr))
                bars.append((x - w / 2, y - line_h - 6, x + w / 2, y - 4))
        keys = [("t", tr.stands[0].unit, tr.stands[0].start) for tr in sc.trains]
        keys += [("r", lines[0] if lines else "", kinds[j]) for j, (_a, _b, lines) in enumerate(ghost_items)]
        if self._label_spots[0] != id(view):             # (a new page: no spots kept)
            self._label_spots = (id(view), {})
        kept = self._label_spots[1]
        mids = [((a[0] + b[0]) / 2, (a[1] + b[1]) / 2) for a, b, _w, _h in items]
        prefer = []
        for key_, (mx, my) in zip(keys, mids):           # (each label where it was beside its train, while clear)
            got = kept.get(key_)
            prefer.append(((mx + got[0], my + got[1]), got[2]) if got is not None else None)
        spots = place_labels(items, bars, (0, 0, cw, ch), names, prefer)
        self._label_spots = (id(view), {key_: (cx - mx, cy - my, far) for key_, (mx, my), ((cx, cy), far)
                                        in zip(keys, mids, spots)})
        label_fill, label_edge, label_ink = (rgb(colours["label"]), rgb(colours["label_edge"]),
                                             rgb(colours["label_text"]))
        for i, ((cx, cy), far) in enumerate(spots):
            lines = texts[i]
            if not lines:
                continue
            (ax, ay), (bx, by), w, h = items[i]
            kind = kinds[i - n] if i >= n else ""
            ghost = kind == "ghost"
            plan_tr = sc.trains[i] if i < n else None        # (a standing train of the plan; else a moving one's label)
            mx, my = mids[i]                             # (held to its train while the map zooms)
            if far:
                polys.append(([(mx, my), (cx, cy, mx, my)], 1, rgb(style.LEADER), True))
            edge = rgb(kind) if kind and not ghost else rgb(style.GHOST_LINE) if ghost else \
                rgb(style.PICKED) if i == self.picked else label_edge
            boxes.append((cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2, label_fill, edge, 2 if kind else 1,
                          mx, my))
            head = 1 if cmp is not None and not ghost and lines and lines[0].startswith(cmp.names[1]) else 0
            for j, text in enumerate(lines):
                if kind and not ghost:
                    ink = rgb(kind) if j == 0 else label_ink
                elif ghost:
                    ink = rgb(style.GHOST_LINE)
                elif plan_tr is not None and plan_tr.over and j == len(lines) - 1:
                    ink = rgb(style.OVER)
                elif plan_tr is not None and j == head and show["headcodes"] and ops:
                    from rstools.trackmap.operators import colour as op_colour
                    ink = rgb(op_colour(style.operator_of(plan_tr.stands[0], self._ops), style.TEXT))
                elif j < head:
                    ink = rgb(style.PICKED)
                else:
                    ink = label_ink
                bold = (j == 0 and kind != "") or (j == head and show["headcodes"]) or j < head
                words.append((cx, cy - h / 2 + 1 + line_h * (j + 0.5), text, font_px, ink, bold, mx, my))
        written = {where: (text, size) for where, text, size in self._names}
        for name, where, count in sc.counts:         # depots: how many units are there
            x, y = self._xy(where)
            r = 10
            if where in written:
                px = style.map_font_px(written[where][1], k)
                x -= _advance(px, written[where][0]) / 2 + r + 3
            dots.append((x, y, r, rgb(style.DEPOT), None))
            words.append((x, y, str(count), font_px, (255, 255, 255), True))
            if where not in written:
                half = bold_metrics.horizontalAdvance(name) / 2
                words.append((x + r + 4 + half, y, name, font_px, rgb(style.DEPOT), True, x, y))
        self._live_marks = []
        if self.feed is not None and self.feed.on and self.view is not None:   # Live: learned signalling
            from rstools.livefeed.onmap import SIGNAL_COLOURS, TRACK_COLOUR, track_near
            page = self.view.page
            if self._track_near[0] is not page:
                self._track_near = (page, {})
            near = self._track_near[1]
            show_track = self.show_ticks["livetrack"].isChecked()
            show_signals = self.show_ticks["livesignals"].isChecked() and self.map.scale_ >= style.SIGNS_FROM
            for m in self.live_signalling_on_page():     # (signals zoomed in only, as the plan's: style.SIGNS_FROM)
                if m.kind == "track" and not show_track or m.kind != "track" and not show_signals:
                    continue                             # (Show: either may be taken away)
                if m.kind == "track":                    # an occupied track circuit: its track by the signal
                    if m.sign not in near:
                        near[m.sign] = track_near(page, m.sign.on)
                    pts = [self._xy(p) for p in near[m.sign]]
                    if len(pts) > 1:
                        polys.append((pts, 6.0, rgb(TRACK_COLOUR)))
                    continue
                x, y = self._xy(m.sign.on)
                if -20 <= x <= cw + 20 and -20 <= y <= ch + 20:
                    dots.append((x, y, 5.0, rgb(SIGNAL_COLOURS[m.off]), label_edge))
                    self._live_marks.append((x, y, m))
        self._live_boxes = [(x - w / 2, y - line_h - 6, x + w / 2, y - 4, tr) for x, y, w, tr in live_signs]
        if live_signs:
            from rstools.livefeed.onmap import colour as late_colour
            for x, y, w, tr in live_signs:
                edge = rgb(late_colour(tr.late))
                boxes.append((x - w / 2, y - line_h - 6, x + w / 2, y - 4, label_fill, edge, 2))
                words.append((x, y - line_h / 2 - 5, tr.headcode, font_px, edge, True))
        self.map.overlay.set_items(polys, boxes, dots, words)
        self._fill_panel(sc)

    # ================================================================================================ the side panel
    def _elsewhere(self, key: Tuple[str, str]) -> Optional[int]:
        from rstools.trackmap.follow import elsewhere
        v = self.view
        return elsewhere(self._choices, (v.map_name, v.page.index) if v is not None else None, key)

    def _compare_rows(self) -> List[Tuple[str, str]]:
        from rstools.trackmap.follow import compare_rows
        cmp = self.compare
        if cmp is None:
            return []
        missing = cmp.a is not None and self.ghost is None and cmp.xml_a != self.xml.text().strip()
        return compare_rows(cmp, self.t, self._route_only(), missing)

    def _fill_panel(self, sc) -> None:
        from html import escape

        from rstools.trackmap.panel import heading, rows as panel_rows
        view = self.view
        self.side_head.setText(heading(view, self.t))
        self.side_head.setVisible(bool(self.side_head.text()))
        rows, self._hand_keys = panel_rows(view, sc, self.t, self._show_flags(), self.picked,
                                           self.following is not None, self._route_only(), self._elsewhere,
                                           [c.name for c in self._choices], self._compare_rows())
        key = (tuple(rows), self.picked)
        if key == getattr(self, "_shown_rows", None):
            return
        self._shown_rows = key
        warn = "#FF7B72" if self._dark else style.OVER
        from PySide6.QtGui import QPalette
        pal = self.palette()                         # (the picked train as the theme marks a choice, high contrast too)
        self._picked_colours = (pal.color(QPalette.ColorRole.Highlight).name(),
                                pal.color(QPalette.ColorRole.HighlightedText).name())
        out = []
        for text, tag in rows:
            body = escape(text).replace("\n", "<br>")
            if tag.startswith("train"):
                i = int(tag[5:])
                style_ = (f' style="background-color:{self._picked_colours[0]};color:{self._picked_colours[1]}"'
                          if i == self.picked else "")
                out.append(f'<a href="pick:{i}"{style_}>{body}</a>')
            elif tag[:6] in ("follow",) or tag[:4] in ("hand", "goto"):
                out.append(f'<a href="{tag}">{body}</a>')
            elif tag == "head":
                out.append(f"<b>{body}</b>")
            elif tag == "warn":
                out.append(f'<span style="color:{warn}">{body}</span>')
            elif tag == "note":
                out.append(f'<span style="color:gray">{body}</span>')
            else:
                out.append(body)
        self.info.setHtml("".join(out))
        self._fill_table(sc)

    def _fill_table(self, sc) -> None:
        from rstools.naming import plural
        from rstools.trackmap.engine import clock
        from rstools.trackmap.pdfmap import map_text
        from rstools.trackmap.scene import train_text
        view = self.view
        self.table.setSortingEnabled(False)
        self.table.setRowCount(len(sc.trains))
        flags = dict(self._show_flags(), headcodes=True, diagrams=False, types=True, times=False)
        for r, tr in enumerate(sc.trains):
            road = view.roads.get(tr.key)
            where = map_text(road.name) if road else (view.locations.get(tr.key[0], tr.key[0]) + " " + tr.key[1])
            lines = train_text(tr, flags, clock, view.night)
            cells = [where, lines[0] if lines else "", " ".join(lines[1:]), plural(tr.cars, "car")]
            for c, text in enumerate(cells):
                item = NaturalItem(text)
                item.setData(Qt.ItemDataRole.UserRole, r)
                self.table.setItem(r, c, item)
        self.table.setSortingEnabled(True)
        self._filter_list(self.filter.text())

    def _filter_list(self, text: str) -> None:
        t = text.strip().casefold()
        for r in range(self.table.rowCount()):
            cells = [self.table.item(r, c) for c in range(self.table.columnCount())]
            shown = not t or any(c is not None and t in c.text().casefold() for c in cells)
            self.table.setRowHidden(r, not shown)

    def _table_picked(self, row: int) -> None:
        item = self.table.item(row, 0)
        if item is not None:
            self.pick(int(item.data(Qt.ItemDataRole.UserRole)))

    def _link(self, url) -> None:
        target = url.toString()
        if target.startswith("pick:"):
            self.pick(int(target[5:]))
        elif target.startswith("follow"):
            self.follow_train(target[6:])
        elif target.startswith("hand"):
            self.pick_track(*self._hand_keys[int(target[4:])])
        elif target.startswith("goto"):
            j = int(target[4:])
            if 0 <= j < len(self._choices):
                c = self._choices[j]
                self.show_place((c.map_name, c.page.index))

    # ================================================================================================ pointer
    def _train_under(self, x: float, y: float) -> Optional[int]:
        from rstools.trackmap.picking import train_at
        return train_at(self._hit, (x, y), max(6.0, style.bar_width(self.map.scale_, self._big())))

    def _run_under(self, x: float, y: float):
        """The train drawn on its way under the pointer: (route, running.Running), or None."""
        from rstools.trackmap.picking import train_at
        hits = getattr(self, "_run_hit", [])
        i = train_at([(k, pts) for k, (_r, _run, pts) in enumerate(hits)], (x, y),
                     max(6.0, style.bar_width(self.map.scale_, self._big())))
        return (hits[i][0], hits[i][1]) if i is not None else None

    def _hovered(self, x: float, y: float) -> None:
        """The card beside a train under the pointer (panel.card, or follow.run_card for one on its way), and the
        pointer shows what a click does."""
        if self._picking is not None:
            self.container.setCursor(Qt.CursorShape.CrossCursor)
            return
        real = self._live_train_under(x, y)
        i = self._train_under(x, y) if real is None else None
        moving = self._run_under(x, y) if i is None and real is None else None
        self.container.setCursor(Qt.CursorShape.PointingHandCursor if i is not None or moving is not None
                                 or real is not None else Qt.CursorShape.ArrowCursor)
        if real is not None:
            from rstools.livefeed.model import live_key
            from rstools.livefeed.onmap import card as live_card
            from rstools.trackmap.engine import clock
            names = self._all_names()
            net = self.network.net if self.network is not None else None
            rows = live_card(self._live_spot_of(real), net, lambda t: names.get(t, t), clock)
            self.card.show_at(("live", live_key(real), int(real.seen)),
                              rows + [("Click for its journey on the network; right-click for more", HINT)], x, y,
                              self.colours())
        elif i is not None and self.scene is not None and self.view is not None:
            rows = self.card_rows(i)                     # (a right-click: follow it, pick its track, and more)
            self.card.show_at((self.t, i, self.view.night), rows + [RIGHT_CLICK] if rows else rows, x, y,
                              self.colours())
        elif moving is not None:
            from rstools.trackmap.engine import clock
            from rstools.trackmap.follow import run_card
            from rstools.statspack.fleet import FleetTable
            route, run = moving
            rows = run_card(route, run, self.t, clock, FleetTable.load())
            self.card.show_at(("run", self.t, route.train), rows + [RIGHT_CLICK] if rows else rows,
                              x, y, self.colours())
        elif (mark := self._live_mark_under(x, y)) is not None:
            from rstools.livefeed.sclass import signal_card
            changed = max((b.changed or 0 for b in mark.bits), default=0)
            self.card.show_at(("livesignal", mark.area, mark.berth, mark.off, changed),
                              signal_card(mark.name, mark.bits, where=mark.where), x, y, self.colours())
        elif (sign := self._sign_under(x, y)) is not None:
            from rstools.trackmap.running import graph_of
            from rstools.trackmap.signs import card as sign_card
            line = graph_of(self.view.page).line_at(sign.on) if self.view is not None else ("", "")
            self.card.show_at(("sign", sign), sign_card(sign, line), x, y, self.colours())
        else:
            self.card.hide_card()

    def _sign_under(self, x: float, y: float):
        """The signal, points or crossing shown under the pointer (Show > Signals, points and crossings, zoomed in)."""
        v = self.view
        if v is None or not self.show_ticks["signs"].isChecked() or self.map.scale_ < style.SIGNS_FROM:
            return None
        from rstools.trackmap.running import graph_of
        from rstools.trackmap.signs import sign_near, signs_of
        return sign_near(signs_of(v.page, graph_of(v.page)), self.map.to_page(x, y),
                         6.0 / self.map.scale_)

    def card_rows(self, i: int) -> List[Tuple[str, str]]:
        """What the card says about the ith train drawn (panel.card)."""
        from rstools.trackmap.engine import clock
        from rstools.trackmap.panel import card
        if self.scene is None or self.view is None or not 0 <= i < len(self.scene.trains):
            return []
        return card(self.view, self.scene.trains[i], self._routes, self.day.currentIndex(), clock)

    # ================================================================================================ find
    def _focus_find(self) -> None:
        if self._full is not None:
            self.toggle_full_screen()
        self.find_box.setFocus()
        self.find_box.selectAll()

    def _page_names(self) -> List[Tuple[Tuple[float, float], str]]:
        from rstools.trackmap.pdfmap import map_text
        if self.view is None:
            return []
        return [((lb.x, lb.y), map_text(lb.text)) for lb in self.view.page.labels if map_text(lb.text).strip()]

    def _places(self) -> List[str]:
        return [self.place.itemText(i) for i in range(self.place.count())]

    def find_live_train(self, headcode: str) -> bool:
        """A real train by its headcode, shown where it is (the train menu's Show where it is now); False when
        Live has no such train."""
        return self._find_live(headcode)

    def _find_live(self, text: str) -> bool:
        """Find's words as a real train's headcode (Live): on the page shown when it is drawn there, else on the
        network with its journey; False when no real train has it."""
        from rstools.livefeed.onmap import find_live
        if not self.network_shown():
            drawn = find_live([box[4] for box in self._live_boxes], text)
            if drawn:
                x0, y0, x1, y1, tr = next(box for box in self._live_boxes if box[4] is drawn[0])
                px0, py0 = self.map.to_page(x0, y0)
                px1, py1 = self.map.to_page(x1, y1)
                self.map.fly_to(QRectF(px0 - 60, py0 - 40, px1 - px0 + 120, py1 - py0 + 80))
                self.status.setText(f"{tr.headcode} (live) is on this page. Click it for its journey on the "
                                    "network.")
                return True
        net = self.network
        if self.network_shown() and net is not None:
            said = net.find_live(text)
            if said:
                self.status.setText(said)
                return True
        trains = find_live(self.feed.trains(), text) if self.feed is not None else []
        if not trains:
            return False
        self.live_on_network(trains[0])               # (shown once it is placed there)
        return True

    def _find_suggestions(self) -> None:
        from rstools.livefeed.onmap import live_headcodes
        from rstools.trackmap.find import suggestions
        words = suggestions(self.scene, self._routes, [t for _w, t in self._page_names()], self._places(),
                            self.day.currentIndex())
        if self._live_on() and self.network is not None:     # (the real trains' headcodes too)
            live = live_headcodes(self.network.live)
            seen = set(live)
            words = live + [w for w in words if w not in seen]
        if words != self._find_words.stringList():
            self._find_words.setStringList(words)

    def find_on_map(self, text: str) -> None:
        """Go to the train or place typed in Find (rstools.trackmap.find): a train drawn now is picked and the map
        glides to it; a train elsewhere is followed; a name on the page is glided to and ringed; another place is
        shown."""
        from rstools.trackmap.find import find
        if self._live_on() and self._find_live(text):
            return
        if self.network_shown():
            self.status.setText(self.network.find_on_network(text))
            return
        got = find(text, self.scene, self._routes, self._page_names(), self._places(), self.day.currentIndex())
        self.status.setText(got.text)
        if got.kind == "train" and self.scene is not None:
            tr = self.scene.trains[got.index]
            pts = tr.path or [tr.a, tr.b]
            xs, ys = [p[0] for p in pts], [p[1] for p in pts]
            first = tr.stands[0]
            self._pick_key = (first.unit, first.start)
            self.map.fly_to(QRectF(min(xs) - 40, min(ys) - 40, max(xs) - min(xs) + 80, max(ys) - min(ys) + 80))
            self._draw_units()
        elif got.kind == "route":
            self.follow_train(got.train)
        elif got.kind == "name":
            x, y = got.where
            self.map.fly_to(QRectF(x - 60, y - 40, 120, 80))
        elif got.kind == "place":
            self.place.setCurrentText(got.place)
            self._manual_show()

    # ================================================================================================ room for the map
    def _button_icons(self) -> None:
        """The buttons' icons in the theme's ink: every button of the map's two bars has one (the views, the menus,
        the time and following, what is shown, saving and printing), and the search box its search glyph in the
        quiet colour, as on every page."""
        from PySide6.QtGui import QPalette

        from tpt_qt import theme
        ink = self.palette().color(QPalette.ColorRole.ButtonText).name()      # (light, dark or high contrast)
        full = self._full is not None
        self.side_button.setIcon(icons.icon("side_panel", ink))
        for b, name in ((self.back, "previous"), (self.fwd, "next"), (self.network_button, "network"),
                        (self.live_button, "live_feed"), (self.export_button, "save"),
                        (self.print_button, "print"), (self.follow_button, "follow"), (self.show_button, "show"),
                        (self.stop_button, "stop")):
            b.setIcon(icons.icon(name, ink, 16, 4))
        shown = theme.current(self.window_.opts.theme)
        muted = ink if shown == "contrast" else theme.colours(shown).get("muted", ink)   # (high contrast: the
        self._find_icon.setIcon(icons.icon("search", muted, 14))                          # palette's own ink)
        for act in self.filter.actions():
            if act.objectName() != "_q_qlineeditclearaction":
                act.setIcon(icons.icon("search", muted, 14))
        self._play_icon()
        self.full_button.setIcon(icons.icon("back_to_window" if full else "full_screen", ink))
        for b, text in ((self.side_button, "Panel"), (self.full_button, "Full")):
            b.setText("" if not b.icon().isNull() else text)
        self.full_button.setToolTip("Back to the window (F11 or Esc)." if full else
                                    "Fill the screen with the map (F11).")

    def _play_icon(self) -> None:
        from PySide6.QtGui import QPalette
        from tpt_qt import theme
        fg = theme.colours(theme.current(self.window_.opts.theme))["accent_fg"]
        grey = self.play_button.palette().color(QPalette.ColorGroup.Disabled, QPalette.ColorRole.ButtonText).name()
        self.play_button.setIcon(icons.icon("pause" if self.playing else "play", fg, 16, 4, disabled=grey))

    def _controls_state(self) -> None:
        """The time, follow, export and print controls work only with a map shown (a place, or the network);
        greyed, each says why (widgets.set_enabled)."""
        from tpt_qt.widgets import set_enabled
        on, net = self.view is not None or self.network_shown(), self.network_shown()
        night = self.mode.currentText() == style.NIGHT_MODE       # (overnight: one picture; the network's time
        why = "" if on else "Show a place or the network first."  # moves in Night mode too)
        if on and night:
            why = "Overnight berthing is one picture: choose Through the day to move the time."
        groups: List[Tuple[Tuple[QWidget, ...], bool, str]] = [
            ((self.back, self.fwd, self.slider), on and (net or not night), why),
            ((self.play_button, self.speed), on and not night, why),
            ((self.follow_box, self.follow_button, self.export_button, self.print_button), on,
             "Show a place or the network first.")]
        for widgets, enabled, reason in groups:
            for w in widgets:
                set_enabled(w, enabled, reason)

    def show_side(self, on: bool) -> None:
        """The side panel (Trains, List) shown or hidden; remembered (with the network, shown when it is left)."""
        self.side.setVisible(on and not self.network_shown())
        self.window_.opts.trackmap_side = bool(on)
        if self.side_button.isChecked() != on:
            self.side_button.setChecked(on)

    def toggle_full_screen(self) -> None:
        """The map fills the screen: the window goes full screen and hides its tools list, menus, status bar, the
        map's controls and side panel (the time bar under the map stays). Again (or Esc): back as it was."""
        host = self.window()
        if self._full is None:
            hide: List[QWidget] = [w for w in (self.header, self.controls, self.old_note, self.side)
                                   if w.isVisible()]
            if isinstance(host, QMainWindow):
                rail = getattr(host, "rail", None)
                hide += [w for w in (rail, host.menuBar(), host.statusBar()) if w is not None and w.isVisible()]
            for w in hide:
                w.hide()
            self._full = (hide, host.isMaximized())
            _window_state(host, "showFullScreen")
        else:
            shown, was_max = self._full
            self._full = None
            for w in shown:
                w.show()
            self.side.setVisible(self.side_button.isChecked() and not self.network_shown())
            _window_state(host, "showMaximized" if was_max else "showNormal")
        self._button_icons()

    # ================================================================================================ loading
    def _loading_set(self, key: str, words: str, done: Optional[float] = None) -> None:
        """Something is loading (LOAD_ORDER's key): shown on the loading bar, filled to `done` (None: not known)."""
        self._loads[key] = (words, done)
        self._loading_show()

    def _loading_end(self, key: str) -> None:
        if self._loads.pop(key, None) is not None:
            self._loading_show()

    def _loading_show(self) -> None:
        key = next((k for k in LOAD_ORDER if k in self._loads), None)
        if key is None:
            self.loading.end()
            return
        words, done = self._loads[key]
        more = [LOAD_NAMES[k] for k in LOAD_ORDER if k in self._loads and k != key]
        if more:                                         # (what else is still loading, after it)
            words += f". Still loading: {', '.join(more)}"
        self.loading.show_step(words, done)

    def _network_loading(self) -> None:
        """The network's pieces still being made (NetworkView.busy, and today's national timetable), on the loading
        bar as a share of those seen since it was opened; the bar goes when none is left."""
        net = self.network
        busy = net.busy() if net is not None and self.network_shown() else []
        if self._plans_got != self._plans_req and self.network_shown() and "railway" not in busy:
            busy.insert(0, "railway")                    # (the plans being read: the network is made with them)
        if self._national_busy and self.network_shown():
            busy.append("national")
        if not busy:
            self._net_idle += 1
            if self._net_idle >= LOAD_GRACE or not self.network_shown():
                self._net_seen, self._net_idle = set(), 0
                self._load_timer.stop()
                self._loading_end("network")
            elif not self._load_timer.isActive():
                self._load_timer.start()
            return
        self._net_idle = 0
        self._net_seen |= set(busy)
        total = sum(NET_STEPS[k][1] for k in self._net_seen)
        left = sum(NET_STEPS[k][1] for k in busy)
        self._loading_set("network", NET_STEPS[busy[0]][0], (total - left) / total if len(self._net_seen) > 1
                          else None)
        if not self._load_timer.isActive():
            self._load_timer.start()

    # ================================================================================================ the network
    def network_shown(self) -> bool:
        return self.network is not None and not self.network.isHidden()

    def _network_routes(self) -> list:
        """The day's trains on the network: the XML's, the more GTR plans' (Plans), and other operators' when they
        are shown, each train once (rstools.network.model.merged)."""
        from rstools.network.model import merged
        theirs = self._other_routes if self.show_ticks["otherops"].isChecked() else []
        return merged(self._routes, self._plan_routes, theirs)

    def _refresh_network(self) -> None:
        if self.network_shown():
            self.network.set_routes(self._network_routes(), self.colours(), self._other_colours)
            self.network.set_time(self.t + self.part)
            self._network_status()
            self._network_loading()

    def _fill_plans_menu(self) -> None:
        m = self.plans_menu
        m.clear()
        shown = m.addAction("Shown: " + (os.path.basename(self.xml.text().strip()) or "no Attune XML"))
        shown.setEnabled(False)
        for path in self.window_.opts.network_plans:
            missing = "" if os.path.isfile(path) else " (not found)"
            m.addAction(f"Remove {os.path.basename(path)}{missing}").triggered.connect(
                lambda _c=False, p=path: self._set_plans([x for x in self.window_.opts.network_plans if x != p]))
        m.addSeparator()
        m.addAction("Add an Attune XML...").triggered.connect(self._add_plans)
        if self.window_.opts.network_plans:
            m.addAction("Remove all").triggered.connect(lambda: self._set_plans([]))

    def _add_plans(self) -> None:
        paths, _f = QFileDialog.getOpenFileNames(self, "More Attune XMLs to show on the network (the rest of GTR)",
                                                 os.path.dirname(self.xml.text()), dialog_filter("xml"))
        have = list(self.window_.opts.network_plans)
        main = os.path.normcase(os.path.abspath(self.xml.text().strip())) if self.xml.text().strip() else ""
        for p in paths:
            p = os.path.normpath(p)
            if os.path.normcase(os.path.abspath(p)) != main and p not in have:
                have.append(p)
        if paths:
            self._set_plans(have)

    def _set_plans(self, paths: List[str]) -> None:
        self.window_.opts.network_plans = list(paths)
        self.window_.save_app_settings()
        self._read_plans()

    def _read_plans(self) -> None:
        """The more plans' trains on the day shown, and the day before's trains of every plan (the XML's too) still
        running after midnight, read off the window's thread."""
        self._plans_req += 1
        req, paths, day = self._plans_req, [p for p in self.window_.opts.network_plans if os.path.isfile(p)], \
            self.day.currentIndex()
        self._plans_day = day
        main = self.xml.text().strip()
        main = main if main and os.path.isfile(main) else ""
        if not paths and not main:
            self._plan_routes, self._plans_got = [], req
            self._refresh_network()
            return
        if paths:
            self.status.setText("Reading the plans for the network...")

        def work() -> None:
            from rstools.trackmap.route import still_running, trains_on
            got, problems = [], []
            for p in ([main] if main else []) + paths:
                try:
                    if p != main:
                        got += trains_on(p, day)
                    got += still_running(p, day)    # (on their way in the small hours)
                except Exception as exc:          # noqa: BLE001 - shown in the status line, and in the error log
                    from rstools import errorlog
                    problems.append(f"{os.path.basename(p)}: {errorlog.describe(exc).splitlines()[0]}")
            self.q.put(("plans", (req, got, problems), ""))
        workers.start(work)

    def _plans_in(self, value, error: str) -> None:
        req, routes, problems = value
        if req != self._plans_req:
            return
        self._plans_got, self._plan_routes = req, routes
        if self.network_shown():                       # (made now if it was waiting for them: show_network)
            reading = self.status.text().startswith("Reading the plans")
            self.network.set_routes(self._network_routes(), self.colours(), self._other_colours)
            self.network.set_time(self.t + self.part)
            if reading:                        # (another message shown meanwhile, e.g. a check's result, stays)
                self._network_status()
        if problems:
            self.status.setText("Not read: " + "; ".join(problems))

    def show_network(self, on: bool) -> None:
        """The network in place of the track diagram page (the time, day, Find and play work on it), or back."""
        from rstools.trackmap.engine import clock_day
        if on:
            if self.network is None:
                from tpt_qt.trackmap.network import NetworkView
                self.network = NetworkView(self)
                self.network.hidden_ops = self._hidden_ops
                self.network.loadingStarted.connect(self._network_loading)
                self.network.is_playing = lambda: self.playing
                self.network.quick.frameSwapped.connect(self._swapped, Qt.ConnectionType.QueuedConnection)
                self.network.menuWanted.connect(self._network_menu)
                self.network.map.filesDropped.connect(self._files_dropped)   # (its own window: the page sees none)
                self.network.networkMade.connect(self._network_status)
                self._map_holder.addWidget(self.network, 1)
                self.network.has_page = self._has_page
                self._network_flags()
                self._load_national()
            if not self.network.isHidden():
                return
            self.container.hide()
            self.side.hide()
            self.network.show()
            from tpt_qt.trackmap.network import MADE_HERE
            plans = self._plans_day != self.day.currentIndex() and (
                self.window_.opts.network_plans or os.path.isfile(self.xml.text().strip()))
            routes = self._network_routes()
            if not plans or len(routes) <= MADE_HERE:   # (a large plan's network is made once the plans are read:
                self.network.set_routes(routes, self.colours(), self._other_colours)    # made now too, it was made
                self.network.set_time(self.t + self.part)     # twice in helper threads, the first thrown away)
            self._network_status()
            self._network_loading()
            self.time_label.setText(clock_day(self.t))
            self.network.container.setFocus()
            if plans:
                self._read_plans()
        else:
            if self.network is None or self.network.isHidden():
                return
            self.network.hide()
            self.container.show()
            self.side.setVisible(self.side_button.isChecked() and self._full is None)
            if self.playing and (self.view is None or self.view.night):
                self.toggle_play()                     # (nothing left to play on)
            self._draw_units()
            self._follow_check()
            self._report()
        for w in (self.page_box, self.mode):
            w.setEnabled(not on)
        self._controls_state()
        self.plans_button.setVisible(on)
        if self.network_button.isChecked() != on:
            self.network_button.setChecked(on)

    # ================================================================================================ Live
    def show_live(self, on: bool) -> None:
        """Real trains now from Network Rail's feeds (the planner's own account): the network shown at today's time,
        the plan's trains faint under the real ones, which move as the feed tells of them; off, back to the plan."""
        if not on:
            self._loading_end("live")
            self._loading_end("timetable")
            self._live_layout(False)
            said = self._live_refused or "Live trains is off: the plan's trains are shown."
            self._live_refused = ""
            before, self._before_live = self._before_live, None
            if before is not None:                       # the planner's own day and time back (Live moved them to
                day, t, chosen = before                  # now)
                if self.day.currentIndex() != day:
                    self.day.setCurrentIndex(day)
                    self._day_chosen = chosen
                    self._sticky_status = said           # (kept over the place hint once the day is read)
                    self._read_places(then_show=False)
                self.set_time(t)
                from rstools.trackmap.engine import clock_day
                self.time_label.setText(clock_day(self.t))
                self.status.setText(said)
            if self.feed is not None and self.feed.on:
                self.feed.stop()
                net = self.network
                if net is not None:
                    net.restrictions = []                # (taken off before the redraw, so no TSR is left drawn)
                    net.signalling = []
                    if net.panel.key is not None and net.panel.key[0] in ("live", "ppm"):
                        net.close_panel()                # (a real train's journey or today's punctuality)
                    net.live_picked = None
                    net.set_live([])
                self._live_all = None
                self._legend()
                self._draw_units()
                self.status.setText(said)
                if self.show_ticks["possessions"].isChecked():
                    self._possessions()                  # (the plan's again, checked; the status line kept)
                    self.status.setText(said)
            return
        if self.feed is None:
            from tpt_qt.trackmap.live import LiveFeed
            self.feed = LiveFeed(self)
            self.feed.changed.connect(self._live_moved)
            self.feed.stateChanged.connect(self._live_state)
            self.feed.restrictionsChanged.connect(self._live_restrictions)
            self.feed.timetableRead.connect(self._load_national)
            self.feed.timetableRead.connect(self._national_others)
            self.feed.punctualityChanged.connect(self._live_punctuality)
        why = self.feed.start()
        if why:
            self.status.setText(why)
            self.live_button.setChecked(False)
            return
        if self.playing:
            self.toggle_play()
        self._before_live = (self.day.currentIndex(), self.t, self._day_chosen)
        if not self.network_shown() and self.view is None:     # (a track diagram shown stays: its real trains are
            self.show_network(True)                            # drawn at their signals)
        if not self._places():                         # (no plan read: every station, to open its track diagram)
            _fill(self.place, sorted(set(self._all_names().values()), key=lambda n: (n.casefold(), n)))
        self._live_layout(True)
        self._loading_set("live", "Connecting to Network Rail")
        self.status.setText("Live trains: connecting...")
        self._live_moved()
        self._live_restrictions()
        if self.show_ticks["possessions"].isChecked():
            self._possessions()                          # (today's, from the rule set alone)

    def _live_layout(self, on: bool) -> None:
        """While Live is on, the controls for the plan's time (day, mode, play, the time bar, following a train,
        more plans) are put away: Live is now; they come back when it goes off."""
        plan_only = (self.day, self.mode, self.back, self.play_button, self.fwd,   # (the page box stays: a place's
                     self.speed, self.slider, self._follow_title, self.follow_box, self.follow_button,   # other pages
                     self.stop_button, self.follow_label, self.plans_button)                      # show Live too)
        if on:
            self._live_hid = [w for w in plan_only if not w.isHidden()]
            for w in self._live_hid:
                w.hide()
        else:
            for w in getattr(self, "_live_hid", []):
                w.show()
            self._live_hid = []
            if self.network_shown():
                self.plans_button.setVisible(True)
        self._legend()                                   # (Live's trains are coloured by lateness)

    def _live_state(self, text: str) -> None:
        if text.startswith("Account refused"):        # (only a refused account ends Live; anything else is tried
            from rstools import errorlog            # again; Network Rail's own words go to the error log)
            errorlog.write(f"Live trains: {text}")
            self._live_refused = ("Live trains is off: Network Rail refused the sign-in. Check the email and "
                                  "password of the Network Rail open data account in Settings > Accounts and keys.")
            self.status.setText(self._live_refused, warn=True)
            self.live_button.setChecked(False)
            return
        if self.feed is None or not self.feed.on:      # (a message from a feed already switched off)
            return
        if text == "Connected":
            self._loading_end("live")
        elif text.startswith(("Fetching Network Rail's timetable", "Reading today's")):
            self._loading_set("timetable", text.rstrip("."))   # (today's timetable, read while the trains come)
        elif text.startswith(("Timetable read", "Network Rail's timetable could not")):
            self._loading_end("timetable")
        elif "live" in self._loads:
            self._loading_set("live", text.split(";")[0])
        self.status.setText(f"Live trains: {text}")

    def _live_moved(self) -> None:
        """The map's clock to now, then the live trains drawn where they are now: where last reported, or with Show >
        Move smoothly between reports, moved on between reports several times a second."""
        from rstools.livefeed.onmap import now_on_the_day
        feed = self.feed
        if feed is None or not feed.on:
            return
        t, weekday = now_on_the_day()
        if self.day.currentIndex() != weekday:         # (past midnight: the new day's plan read)
            self.day.setCurrentIndex(weekday)
            self._day_chosen = True                    # (as _day_picked, without a track map page: Live shows
            self._read_places(then_show=False)         # the network)
        if self.t != t:
            self.set_time(t)
        from rstools.trackmap.engine import clock
        self.time_label.setText(f"Now {clock(t)}")         # (Live trains: the real time, not the plan's)
        net = self.network
        if net is not None and self.network_shown():
            net.reports = feed.reports_of
            if net.map.moving or self._spots_asked:      # (not while the map is dragged or zooming, and one at a
                return                                   # time: the trains catch up when it stops)
            self._spots_asked = True
            plan_net, when = net.net, t + (time.time() % 1)
            feed.smooth = self.show_ticks["livesmooth"].isChecked()
            due = time.monotonic() - self._signalling_at >= 1.0  # (signals change far less often)
            if due:
                self._signalling_at = time.monotonic()
            shown = self.show_ticks["livesignals"].isChecked(), self.show_ticks["livetrack"].isChecked()

            def place() -> None:                         # (in a helper thread, which waits for Live's helper
                try:                                     # process: the window only draws them)
                    spots, marks = feed.spots_and_marks(plan_net, when, shown if due else None)
                    self.q.put(("live_spots", spots, plan_net, None, marks))
                except Exception as exc:      # noqa: BLE001 - in the error log once; the trains stay where they were
                    self.q.put(("live_spots", None, plan_net, exc, None))
            workers.start(place)

    def _live_spots_in(self, spots, plan_net, error: Optional[BaseException], marks=None) -> None:
        """The live trains placed (in the helper thread): drawn, if Live is still on that network; an error is
        logged once a session (it may come again at every tick)."""
        self._spots_asked = False
        net = self.network
        if error is not None:
            from rstools import errorlog
            errorlog.note_once("Live trains could not be placed", error)
            return
        if spots is not None and net is not None and net.net is plan_net and self.feed is not None and self.feed.on:
            net.live_glide = self.show_ticks["livesmooth"].isChecked()
            self._live_all = spots
            net.set_live(self._without_hidden(spots))
            if self._operator_keys_changed():
                self._legend()
            if marks is not None:
                net.set_signalling(marks)

    @staticmethod
    def _signalling_marks(feed, plan_net, signals: bool, tracks: bool, build: bool = True) -> list:
        """The learned signals (and occupied track circuits) to draw on the network `plan_net` (safe to make in a
        helper thread: the feed's state is read under its lock); `build` False uses the berth places only if the
        helper thread has made them."""
        from rstools.livefeed.onmap import network_signalling
        states = feed.signalling() if feed is not None and feed.on and (signals or tracks) else []
        if not states:
            return []
        return network_signalling(plan_net, states, feed.live.ref, signals, tracks,
                                  berth_at=feed.berth_places(plan_net, build=build), links=feed.steps())

    def _network_signalling(self) -> None:
        """Live: the learned signals (and, ticked, the occupied track circuits) on the network (Show), now (when
        a tick changes; while Live runs they are made in the helper thread with the trains)."""
        net = self.network
        if net is None:
            return
        self._signalling_at = time.monotonic()
        net.set_signalling(self._signalling_marks(self.feed, net.net, self.show_ticks["livesignals"].isChecked(),
                                                  self.show_ticks["livetrack"].isChecked(), build=False))

    def _live_restrictions(self) -> None:
        """Network Rail's temporary speed restrictions in force, along the rails on the network (Show)."""
        net, feed = self.network, self.feed
        if net is None:
            return
        if feed is None or not feed.on or not self.show_ticks["livetsr"].isChecked():
            net.restrictions = []
            net._draw()
            return
        from rstools.livefeed import position, tsr
        from rstools.naming import plural
        net.restrictions, lost = tsr.placed(net.net, feed.tsr.now(), position.place_finder(net.net),
                                            position.way_finder(net.net))
        net._draw()
        if not feed.tsr.by_route:
            self.status.setText("Speed restrictions: none received yet. Network Rail sends them once a week, on "
                                "Friday at 06:00; Live trains fetches the week's when it starts, and keeps them on "
                                "this PC.")
            return
        text = f"Speed restrictions: {plural(len(net.restrictions), 'restriction')} in force on the map"
        note = tsr.coverage_note(dict(feed.tsr.received))
        self.status.setText(text + (f" ({lost} could not be placed)." if lost else ".") +
                            " Hover one for its speed, dates and reason." + (f" {note}" if note else ""))

    def _live_punctuality(self) -> None:
        net, feed = self.network, self.feed
        if feed is None or feed.ppm is None:
            return
        if net is not None and net.panel.key == ("ppm",):
            self.show_punctuality()

    def show_punctuality(self) -> None:
        """Network Rail's punctuality today (RTPPM) in the panel beside the network: the country, each operator,
        and GTR's service groups."""
        net, feed = self.network, self.feed
        if net is None or feed is None or feed.ppm is None:
            return
        from rstools.livefeed import rtppm
        snap = feed.ppm
        when = time.strftime("%H:%M", time.localtime(snap.at)) if snap.at else ""
        net.live_picked = None
        net.panel.show_train(("ppm",), "Punctuality today", [rtppm.summary(snap), f"At {when}" if when else "",
                                                             "PPM: trains reaching their destination on time; "
                                                             "the day runs from 02:00."],
                             rtppm.table(snap), None, rtppm.COLUMNS)

    def _live_on(self) -> bool:
        return self.feed is not None and self.feed.on

    def _all_names(self) -> Dict[str, str]:
        """Every place's name by TIPLOC: the network's (the plan's and every station of Great Britain) once it is
        made, else the shipped stations' (rstools.network.stations)."""
        net = self.network
        if net is not None and net.net.names:
            return dict(net.net.names)
        from rstools.network import stations
        return {tip: st[0] for tip, st in stations.load().items()}

    def _live_spot_of(self, tr):
        """The network's placing of the real train `tr` (onmap.LiveSpot), else one of its own with no place."""
        from rstools.livefeed.model import live_key
        from rstools.livefeed.onmap import LiveSpot
        net, key = self.network, live_key(tr)
        got = next((s for s in net.live if live_key(s.train) == key), None) if net is not None else None
        return got if got is not None else LiveSpot(0.0, 0.0, tr, None)

    def _live_train_under(self, x: float, y: float):
        """The real train drawn on the page under the pointer (model.LiveTrain), or None."""
        for x0, y0, x1, y1, tr in getattr(self, "_live_boxes", []):
            if x0 - 3 <= x <= x1 + 3 and y0 - 3 <= y <= y1 + 3:
                return tr
        return None

    def live_on_network(self, tr) -> None:
        """A real train on the network: picked, glided to and followed, its journey beside the map."""
        from rstools.livefeed.model import live_key
        self.show_network(True)
        net = self.network
        if net is not None:
            key = live_key(tr)
            net.when_made(lambda: net.show_live_train(key))
            self.status.setText(f"{tr.headcode} (live) on the network: its journey is beside the map.")

    def live_on_diagram(self, tr) -> None:
        """A real train's track diagram: the page drawing the signal its berth is named after (looked for on every
        kept page, in a helper thread; the pages' signals found once a session)."""
        feed = self.feed
        plates = feed.plates() if feed is not None and feed.on else None
        if plates is None or not tr.berth:
            self.status.setText(f"Where {tr.headcode} is on the track diagrams is not known yet: Network Rail's "
                                "berth details are still being read.")
            return
        self.status.setText("")                         # (said on the loading bar)
        self._loading_set("place", f"Finding {tr.headcode}'s signal on the track diagrams")
        kept = self._page_signals

        def work() -> None:
            from rstools.livefeed.onmap import berth_pages, page_signals
            from rstools.trackmap.pdfmap import stored_maps
            try:
                maps = tuple(stored_maps())
                pages = kept[1] if kept is not None and kept[0] == maps else page_signals()
                self.q.put(("live_page", tr, (maps, pages), berth_pages(pages, tr.area, tr.berth, plates)))
            except Exception as exc:          # noqa: BLE001 - in the error log; said in the status line
                from rstools import errorlog
                errorlog.note_once("A train's track diagram could not be found", exc)
                self.q.put(("live_page", tr, None, None))
        workers.start(work)

    def _live_page_in(self, tr, pages, found) -> None:
        self._loading_end("place")
        if pages is not None:
            self._page_signals = pages
        if found is None:
            self.status.setText(f"{tr.headcode}'s track diagram could not be looked for. Try again; Help > Error "
                                "log... has the details.")
            return
        if not found:
            self.status.setText(f"No track diagram kept draws the signal of {tr.headcode}'s berth ({tr.area} "
                                f"{tr.berth}).")
            return
        name = self._live_place_name(tr)
        self.show_network(False)
        if self.following is not None:
            self.stop_following()
        self.place.setCurrentText(name)
        self._from_network = None
        self.show_place(found[0], alone=name not in self._places())
        self._from_network = name or None

    def _live_place_name(self, tr) -> str:
        """The name of the place a real train is at or by: its last reported place, else the network's place
        nearest where it is drawn."""
        names = self._all_names()
        if tr.tiploc and tr.tiploc in names:
            return names[tr.tiploc]
        net = self.network
        spot = self._live_spot_of(tr)
        if net is not None and net.net.places and (spot.x or spot.y):
            tip = min(net.net.places, key=lambda t: math.dist(net.net.places[t], (spot.x, spot.y)))
            return names.get(tip, tip)
        return ""

    def live_on_page(self) -> list:
        """The live trains on the page shown, at the signals their berths are named after: (Sign, LiveTrain)."""
        from rstools.livefeed.onmap import berth_signal
        feed, v = self.feed, self.view
        if feed is None or not feed.on or v is None:
            return []
        index = self.live_on_page_index()
        plates = feed.plates() if index else None
        if not index or plates is None:
            return []
        out = []
        hidden, plans = self._hidden_ops, {}
        if hidden:
            from rstools.trackmap.operators import live_key
            plans = {(s.train.headcode, s.train.area, s.train.berth): s.plan    # (each train's timetable, as
                     for s in self._live_all or ()}                            # matched for the network)
        for tr in feed.trains():
            if hidden and live_key(plans.get((tr.headcode, tr.area, tr.berth))) in hidden:
                continue                                 # (its operator ticked off in the key)
            sign = berth_signal(index, tr.area, tr.berth, plates)
            if sign is not None:
                out.append((sign, tr))
        return out

    def live_signalling_on_page(self) -> list:
        """The signals on the page shown whose state is learned, and its occupied track circuits (onmap.SignalMark),
        each at the signal its berth is named after."""
        from rstools.livefeed.onmap import page_signalling
        if self.feed is None or not self.feed.on or not self.live_on_page_index():
            return []
        states, plates = self.feed.signalling(), self.feed.plates()
        return page_signalling(self._live_signals[1], states, plates) if states and plates is not None else []

    def live_on_page_index(self) -> Dict[str, Any]:
        """The page's signals by what a berth may call them (signs.signal_index), made once a page."""
        v = self.view
        if v is None:
            return {}
        page, index = self._live_signals
        if page is not v.page:
            from rstools.trackmap.signs import signal_index
            index = signal_index(v.page)
            self._live_signals = (v.page, index)
        return index

    def _live_mark_under(self, x: float, y: float):
        """The learned signal drawn under the pointer (Live), or None."""
        best, best_d = None, 9.0
        for mx, my, m in self._live_marks:
            d = math.hypot(mx - x, my - y)
            if d <= best_d:
                best, best_d = m, d
        return best

    def _network_status(self) -> None:
        from rstools.naming import plural
        from rstools.trackmap.engine import clock_day
        if self.network_shown() and not self._routes:
            self.status.setText("The railway of Great Britain. Choose the Attune XML to see its trains, or press "
                                "Live trains for the real trains now.")
            return
        if self.network_shown():
            n = self.network.running()
            self.status.setText(f"Network: {plural(n, 'train')} running at {clock_day(self.t)}. Right-click a "
                                "place to open its track diagram.")

    def _has_page(self, name: str) -> bool:
        """A place of the network has a place of the track map to open (rstools.trackmap.find); in Live, or with no
        plan, any place may be (its page is looked for when it is opened)."""
        from rstools.trackmap.find import find
        if self._live_on() or not os.path.isfile(self.xml.text().strip()):
            return True
        if name not in self._pages_for:
            self._pages_for[name] = find(name, None, [], [], self._places()).kind == "place"
        return self._pages_for[name]

    def _open_from_network(self, name: str) -> None:
        """A place double-clicked on the network: its track diagram page (the network stays when there is none; in
        Live, or with no plan, the page is looked for once opened, and the network comes back if none shows it)."""
        from rstools.trackmap.find import find
        got = find(name, None, [], [], self._places())
        alone = got.kind != "place" and (self._live_on() or not os.path.isfile(self.xml.text().strip()))
        if got.kind != "place" and not alone:
            self.status.setText(f"No track diagram kept shows {name}: add the PDF that does (Maps > Add "
                                "PDFs...).")
            return
        self.show_network(False)
        self.place.setCurrentText(name if alone else got.place)
        self._from_network = None
        if self.following is not None:
            self.stop_following()
        self.show_place(alone=alone)
        self._from_network = name                      # (zoomed out past the whole page: back to the network)

    def _back_to_network(self) -> None:
        """Zoomed well out of a page opened from the network: the network again, at that place."""
        name, self._from_network = self._from_network, None
        self.show_network(True)
        net = self.network

        def there() -> None:
            tip = next((t for t, n in net.net.names.items() if n == name), None) if name else None
            if tip is not None and tip in net.net.places:
                net.fly_to_place(tip)
        if net is not None:
            net.when_made(there)

    def network_menu_for(self, what) -> QMenu:
        """The network's right-click menu for what is under the pointer (NetworkView.what_at): a train's route,
        following it and its ID; a place's track diagram and a closer look; and the whole network, a picture of it
        and the way back to the track diagram. Made, not shown, so the tests can use it."""
        net = self.network
        menu = QMenu(self)
        if what is not None and what[0] == "stretch" and getattr(what[1], "link", ""):
            link = what[1].link                         # (a warning or works: its own page, then the network's menu)
            site = "the Met Office website" if "metoffice.gov.uk" in link else "National Rail's website"
            menu.addAction(f"Open on {site}").triggered.connect(lambda _c=False, u=link: self._open_link(u))
            menu.addSeparator()
        if what is not None and what[0] == "mark":     # (a mark is at a place: that place's menu)
            what = ("place", what[1].tip)
        if what is not None and what[0] in ("livesignal", "stretch", "tsr"):    # (the whole network's menu)
            what = None
        if what is not None and what[0] == "live":
            tr = what[1].train
            head = menu.addAction(f"{tr.headcode} (live)")
            head.setEnabled(False)
            planned = what[1].planned
            national_plan = what[1].plan
            shown = bool(net.plan_shown) or net.route_shown is not None
            plan = menu.addAction("Hide its planned route" if shown else "Show its planned route")
            plan.setEnabled(shown or planned is not None or national_plan is not None)
            if shown:
                plan.triggered.connect(lambda _c=False: (net.show_route(None), net.show_plan(None)))
            elif planned is not None:
                plan.triggered.connect(lambda _c=False: net.show_route(planned))
            else:
                plan.triggered.connect(lambda _c=False: net.show_plan(national_plan))
            from rstools.livefeed.model import live_key
            key = live_key(tr)
            kept = net.live_picked == key and net.panel_follow
            keep = menu.addAction("Stop keeping it in view" if kept else "Keep it in view")
            keep.triggered.connect(lambda _c=False: net.panel.follow.setChecked(False) if kept
                                   else net.show_live_train(key))
            diagram = menu.addAction("Show it on its track diagram")
            diagram.setEnabled(bool(tr.berth))
            diagram.triggered.connect(lambda _c=False: self.live_on_diagram(tr))
            menu.addAction("Copy its headcode").triggered.connect(lambda _c=False: self._copy(tr.headcode))
            menu.addSeparator()
        elif what is not None and what[0] == "train" and 0 <= what[1] < len(net.net.routes):
            i = what[1]
            r = net.net.routes[i]
            pts = r.points
            head = menu.addAction(f"{r.headcode} {pts[0].name} to {pts[-1].name}" if pts else r.headcode)
            head.setEnabled(False)
            shown = net.route_shown == i
            menu.addAction("Hide its route" if shown else "Show its route").triggered.connect(
                lambda _c=False: net.show_route(None if shown else i))
            ours = any(x is r for x in self._routes)
            follow = menu.addAction(f"Follow {r.headcode} through its journey")
            follow.setEnabled(ours)                    # (a train of another plan or operator is not in this XML)
            follow.triggered.connect(lambda _c=False: self._follow_from_network(r.train))
            fleets = list(getattr(r, "fleets", ())) + [""] * len(r.units or ())
            for unit, fleet in zip(r.units or (), fleets):
                if unit:
                    menu.addAction(f"Show diagram {unit}'s day{f' ({fleet})' if fleet else ''}").triggered.connect(
                        lambda _c=False, u=unit: self.show_unit_day(u))
            menu.addAction("Copy its train ID").triggered.connect(lambda _c=False: self._copy(r.train))
            menu.addSeparator()
            if ours:                                   # the menu every page shares for a train (tpt_qt.trainmenu)
                from tpt_qt.trainmenu import add_items, train_for
                add_items(menu, self.window_, train_for(self.window_, r.headcode, self.xml.text().strip(),
                                                        self.day.currentIndex()), skip=("map",))
                menu.addSeparator()
        elif what is not None and what[0] == "place":
            tip = what[1]
            name = net.net.names.get(tip, tip)
            head = menu.addAction(name)
            head.setEnabled(False)
            open_it = menu.addAction("Open its track diagram")
            open_it.setEnabled(self._has_page(name))
            open_it.triggered.connect(lambda _c=False: self._open_from_network(name))
            menu.addAction("Details...").triggered.connect(lambda _c=False: self.place_details(tip))
            menu.addAction("Zoom in here").triggered.connect(lambda _c=False: net.zoom_to(tip))
            start = getattr(self, "_stretch_from", "")
            if start and start != tip and start in net.net.places:
                menu.addAction(f"Seats between {net.net.names.get(start, start)} and here...").triggered.connect(
                    lambda _c=False: self.stretch_seats(start, tip))
            menu.addAction("Seats from here to...").triggered.connect(lambda _c=False: self._stretch_start(tip))
            from rstools.trackmap.placemenu import live_links
            live = menu.addMenu("Live trains here")
            for site, url in live_links(tip):
                live.addAction(f"On {site}").triggered.connect(lambda _c=False, u=url: self._open_web(u))
            menu.addAction("Copy its name").triggered.connect(lambda _c=False: self._copy(name))
            menu.addAction("Copy its TIPLOC").triggered.connect(lambda _c=False: self._copy(tip))
            menu.addSeparator()
        if net.route_shown is not None:
            menu.addAction("Hide the route shown").triggered.connect(lambda _c=False: net.show_route(None))
        if net.unit_shown:
            menu.addAction(f"Stop showing diagram {net.unit_shown}'s day").triggered.connect(
                lambda _c=False: self.show_unit_day(""))
        if net.marks:
            menu.addAction("Take off the Side by side marks").triggered.connect(lambda _c=False: self.show_marks([]))
        if self.feed is not None and self.feed.on:
            ppm = menu.addAction("Punctuality today")
            ppm.setEnabled(self.feed.ppm is not None)
            ppm.triggered.connect(lambda _c=False: self.show_punctuality())
        menu.addAction("Show the whole network").triggered.connect(lambda _c=False: net.fit())
        menu.addAction("Export...").triggered.connect(lambda _c=False: self.export())
        back = menu.addAction("Back to the track diagram")
        back.setEnabled(self.view is not None)
        back.triggered.connect(lambda _c=False: self.show_network(False))
        return menu

    def place_details(self, tip: str):
        """The Details window of a network place: its routes and mileages, the day's trains, platforms, service
        groups, the next places along the rails, and what the Sectional Appendix PDFs read say about it
        (rstools.network.model.place_details), with its Table A page a click away."""
        from rstools.network.model import appendix_entry, place_details
        from rstools.trackmap.engine import clock_day
        from tpt_qt.dialogs import place_details as show
        net = self.network.net
        appendix = self._appendix()
        entry = appendix_entry(net, tip, appendix)
        page = None
        if entry is not None and appendix is not None:
            pdf, number = appendix.file_of(entry), int(entry[1].get("page", 0))
            title = f"{entry[2].get('name', '')}: {os.path.basename(pdf)} page {number + 1}"
            page = (lambda: self._table_a_page(pdf, number, title))
        rows = place_details(net, tip, clock=clock_day, appendix=appendix)
        rows += self.network.place_extra_rows(tip)     # (station usage, National Rail's details, daylight)
        if self.network.national is not None:         # every route's trains, from Network Rail's timetable
            rows += self.network.national.place_rows(tip, self.t, self.network.place_name, clock_day)
        return show(self, net.names.get(tip, tip), rows, page)

    def _load_national(self) -> None:
        """The day's national timetable on the network, when Live has fetched it today (kept on this PC)."""
        if self.network is None:
            return
        self.network.national_on = self.show_ticks["nationallines"].isChecked()

        self._national_busy = True
        self._network_loading()

        def load() -> None:                              # (in a helper thread: about 1.5 s for the whole country)
            from rstools import quietgc
            from rstools.mapdata import national
            try:
                with quietgc.held():                     # (some 600,000 calls: out of the collector's sight once
                    nat = national.load_today()          # read, or each full collection looked through them all,
                    if nat is not None:                  # holding the window for 200 ms; rstools.quietgc)
                        nat.busiest()                    # (worked out once, with the points placed wrongly)
            except Exception as exc:      # noqa: BLE001 - in the error log; the map shows the routes without it
                from rstools import errorlog
                errorlog.note_once("Network Rail's timetable could not be read", exc)
                nat = None
            self.q.put(("national", nat))
        workers.start(load)

    def _national_in(self, nat) -> None:
        """The day's national timetable, read in a helper thread."""
        self._national_busy = False
        if self.network is not None:
            self.network.set_national(nat)

    def _appendix(self):
        """What the Sectional Appendix PDFs read hold (rstools.network.appendix.Appendix), read again only when its
        file has changed; None when none have been read."""
        from rstools.network import appendix
        where = appendix.path()
        try:
            stamp = os.stat(where).st_mtime_ns
        except OSError:
            self._appendix_cache = None
            return None
        cached = getattr(self, "_appendix_cache", None)
        if cached is None or cached[0] != stamp:
            cached = (stamp, appendix.Appendix(appendix.load(where)))
            self._appendix_cache = cached
        return cached[1] or None

    def _table_a_page(self, pdf: str, page: int, title: str, original: bool = False) -> None:
        """A PDF page in its window: a Sectional Appendix's Table A page, or (`original`) a track diagram page in
        colour, as Network Rail drew it."""
        if not os.path.isfile(pdf):
            self.tell(f"The track diagram PDF this map was read from is no longer at {pdf}. Add it again from "
                      "Maps > Add PDFs..." if original else
                      f"The Sectional Appendix it was read from is no longer at {pdf}. Add it again from Maps > "
                      "Add Sectional Appendix PDFs...")
            return
        self.status.setText("Opening the page as drawn..." if original else "Opening the Table A page...")

        def work() -> None:
            from rstools.isolate import ReaderCrashed, run
            from rstools.network.appendix import render_page
            try:
                got = run(render_page, pdf, page, 2400, original, name=os.path.basename(pdf))
                self.q.put(("table_a", (got, title, original), ""))
            except (OSError, ValueError, ReaderCrashed) as exc:
                from rstools import errorlog
                plain = errorlog.file_problem(exc)
                if not plain:
                    errorlog.describe(exc)               # (the detail in the error log; the message stays plain)
                self.q.put(("table_a", None, plain or "failed"))
        workers.start(work)

    def _table_a_in(self, value, error: str) -> None:
        if error or value is None:
            if error and error != "failed":
                self.tell("The page could not be shown.", error)
            else:
                self.tell("The page could not be shown: its PDF could not be read. Check the PDF opens in a PDF "
                          "reader, then add it again. Details are in the error log.")
            return
        from tpt_qt.dialogs import table_a_page
        (pixels, w, h), title, original = value
        self.status.setText("")
        table_a_page(self, title, pixels, w, h, "Track diagram as drawn" if original else "Table A page")

    def show_original(self) -> None:
        """The page shown, as Network Rail drew it (its PDF page in colour), in a window of its own."""
        from rstools.trackmap.pdfmap import map_source
        v = self.view
        if v is None:
            return
        name = v.map_name.split(":", 1)[-1] if v.map_name.startswith("joined:") else v.map_name
        pdf = map_source(name)[1]
        if not pdf:
            self.tell("It is not known which PDF this map was read from. Add the PDF again from Maps > Add PDFs... "
                      "to see its pages as drawn.")
            return
        title = f"{v.page.title or 'Page ' + str(v.page.index + 1)}: {os.path.basename(pdf)} page {v.page.index + 1}"
        self._table_a_page(pdf, v.page.index, title, original=True)

    def place_menu_for(self, name: str) -> QMenu:
        """The track map's right-click menu for a place named on the page (placemenu.place_at): the page as drawn,
        the place on the network and its details there, live trains there on the web, and its name and TIPLOC.
        Made, not shown, so the tests can use it."""
        from rstools.trackmap.placemenu import live_links, tiploc_of
        menu = QMenu(self)
        tip = tiploc_of(self._routes, name)
        head = menu.addAction(name + (f" ({tip})" if tip else ""))
        head.setEnabled(False)
        menu.addAction("Show the page as drawn...").triggered.connect(lambda _c=False: self.show_original())
        net = self.network.net if self.network is not None else None
        on_net = menu.addAction("Show it on the network")
        on_net.setEnabled(bool(self._routes) and bool(tip))
        on_net.triggered.connect(lambda _c=False: self._place_on_network(tip))
        details = menu.addAction("Details...")
        details.setEnabled(net is not None and tip in net.places or bool(self._routes) and bool(tip))
        details.triggered.connect(lambda _c=False: self._details_from_page(tip))
        live = menu.addMenu("Live trains here")
        for site, url in live_links(tip):
            live.addAction(f"On {site}").triggered.connect(lambda _c=False, u=url: self._open_web(u))
        menu.addSeparator()
        menu.addAction("Copy its name").triggered.connect(lambda _c=False: self._copy(name))
        copy_tip = menu.addAction("Copy its TIPLOC")
        copy_tip.setEnabled(bool(tip))
        copy_tip.triggered.connect(lambda _c=False: self._copy(tip))
        return menu

    def _stretch_start(self, tip: str) -> None:
        self._stretch_from = tip
        name = self.network.net.names.get(tip, tip) if self.network is not None else tip
        self.status.setText(f"Seats from {name}: right-click another place for the seats between the two.")

    def stretch_seats(self, a: str, b: str):
        """The seats window for the stretch between two network places (tpt_qt.trackmap.stretch)."""
        from tpt_qt.trackmap.stretch import StretchSeats
        from tpt_qt.widgets import alive
        win = getattr(self, "_stretch_win", None)
        if win is None or not alive(win):
            win = self._stretch_win = StretchSeats(self, self._stretch_saved,
                                                   self.save_folder)
        net = self.network.net
        win.show_stretch(net.routes, a, b, net.names, self.day.currentIndex())
        return win

    def late_running(self) -> None:
        """The late running report from the real times kept (rstools.livefeed.report), read and saved as Excel in
        the output folder in a helper thread (the kept days are read one at a time), then opened."""
        names = dict(self.network.net.names) if self.network is not None else {}
        out = self.save_folder()
        self.status.setText("Making the late running report...")

        def work() -> None:
            from rstools.fsutil import output_folder, unique_stem
            from rstools.livefeed import model, report
            folder = output_folder(out)
            try:
                if not any(day for day in model.kept_by_day()):     # (any kept at all? stops at the first day
                    #                                                  with reports, not reading every day twice)
                    self.q.put(("late", "", "No live times are kept yet: switch Live trains on, and the real times are "
                                            "kept as trains run."))
                    return
                os.makedirs(folder, exist_ok=True)
                path = os.path.join(folder, unique_stem(folder, "Late running", (".xlsx",)) + ".xlsx")
                report.write(path, (m for day in model.kept_by_day() for m in day), lambda tip: names.get(tip, tip))
                self.q.put(("late", path, ""))
            except OSError as exc:
                from rstools import errorlog
                errorlog.note_once("Late running report", exc)
                self.q.put(("late", "", errorlog.file_problem(exc) or save_failed("The late running report", folder)))
            except Exception as exc:                # noqa: BLE001 - shown, and in the error log
                from rstools import errorlog
                self.q.put(("late", "", errorlog.describe(exc)))
        workers.start(work)

    def _late_in(self, path: str, message: str) -> None:
        if path:
            self._stretch_saved(path)
        else:
            self.status.setText(message.split("\n\n")[0], warn=True)

    def _stretch_saved(self, path: str) -> None:
        self.window_.open_outputs([path])
        self.say_saved(path, f"Saved to {path}")

    def _details_from_page(self, tip: str) -> None:
        """Details of a place on the page: the network holds them, so it is opened at the place first if it has
        not been opened yet."""
        def details() -> None:
            if self.network is not None and tip in self.network.net.places:
                self.place_details(tip)
        if self.network is None or tip not in self.network.net.places:
            self._place_on_network(tip, details)
        else:
            details()

    def _place_on_network(self, tip: str, then: Optional[Callable[[], None]] = None) -> None:
        self.show_network(True)
        net = self.network

        def there() -> None:
            if tip in net.net.places:
                net.fly_to_place(tip)
            if then is not None:
                then()
        if net is not None:
            net.when_made(there)            # (a big day's network is made in a helper thread)

    def _open_web(self, url: str) -> None:
        from PySide6.QtCore import QUrl
        from PySide6.QtGui import QDesktopServices
        QDesktopServices.openUrl(QUrl(url))
        self.status.setText("Opened in your browser.")

    def _network_menu(self, x: float, y: float, what) -> None:
        menu = self.network_menu_for(what)
        menu.exec(self.network.container.mapToGlobal(_point(x, y)))

    def _follow_from_network(self, train: str) -> None:
        self.show_network(False)
        self.follow_train(train)

    def _copy(self, text: str) -> None:
        from PySide6.QtGui import QGuiApplication
        QGuiApplication.clipboard().setText(text)
        self.status.setText(f"Copied: {text}")

    # ================================================================================================ the overview
    def _view_box(self) -> Tuple[float, float, float, float]:
        m = self.map
        x0, y0 = m.to_page(0, 0)
        x1, y1 = m.to_page(m.width(), m.height())
        return x0, y0, x1, y1

    def _page_size(self) -> Tuple[float, float]:
        page = self.view.page if self.view is not None else None
        return (page.width, page.height) if page is not None else (1.0, 1.0)

    def _centre_on(self, x: float, y: float) -> None:
        m = self.map
        m.stop(settle=False)
        m.set_view(m.scale_, m.width() / 2 - x * m.scale_, m.height() / 2 - y * m.scale_)
        self.settle_timer.start(SETTLE_MS)

    def _corner_hint(self, text: str) -> None:
        from PySide6.QtGui import QCursor
        if text:
            QToolTip.showText(QCursor.pos(), text, self.container)
        else:
            QToolTip.hideText()

    def _clicked(self, x: float, y: float, button) -> None:
        if button == Qt.MouseButton.RightButton:
            self._menu(x, y)
            return
        if self._picking is not None:
            self._picked_track(x, y)
            return
        real = self._live_train_under(x, y)
        if real is not None:                           # a real train: its journey, on the network
            self.live_on_network(real)
            return
        i = self._train_under(x, y)
        if i is not None:
            self.pick(i)
        elif self.picked is not None:
            self.picked = self._pick_key = None
            self._draw_units()

    def pick(self, i: int) -> None:
        """A train clicked (on the map or in the list): highlighted, its units in full in the panel, kept picked as
        the time moves while it is still there; clicked again, let go."""
        sc = self.scene
        if sc is None or not 0 <= i < len(sc.trains) or self.picked == i:
            self._pick_key = None
        else:
            first = sc.trains[i].stands[0]
            self._pick_key = (first.unit, first.start)
        self._draw_units()

    def _menu(self, x: float, y: float) -> None:
        real = self._live_train_under(x, y)
        if real is not None:
            menu = self.live_menu_for(real)
            menu.exec(self.container.mapToGlobal(_point(x, y)))
            return
        i = self._train_under(x, y)
        moving = self._run_under(x, y) if i is None else None
        name: Optional[str] = None
        if i is None and moving is None and self.view is not None:
            from rstools.trackmap.placemenu import place_at
            name = place_at(self.view.page.labels, self.map.to_page(x, y), self._places(), 40.0)
        if name:
            menu = self.place_menu_for(name)
            if self.following is not None:             # (kept: the place's menu took the whole menu's place)
                menu.addSeparator()
                menu.addAction(f"Stop following {self.following.headcode}").triggered.connect(self.stop_following)
        else:
            menu = self.train_menu_for(i, moving)
            if i is None and moving is None and self.view is not None:
                menu.addAction("Show the page as drawn...").triggered.connect(lambda _c=False: self.show_original())
        if not menu.isEmpty():
            menu.exec(self.container.mapToGlobal(_point(x, y)))

    def train_menu_for(self, i: Optional[int], moving=None) -> QMenu:
        """The right-click menu of a planned train on a track diagram page (`i`: its index in the scene) or of one
        running between places (`moving`, _run_under's): follow it, copy its ID, pick or forget the track it
        stands on; and Stop following. Made, not shown, so the tests can use it."""
        from rstools.trackmap.panel import trains_at
        menu = QMenu(self)
        if moving is not None:
            route = moving[0]
            head = menu.addAction(f"{route.headcode} {route.points[0].name} to {route.points[-1].name}"
                                  if route.points else route.headcode)
            head.setEnabled(False)
            ours = not route.operator
            follow = menu.addAction(f"Follow {route.headcode} through its journey")
            follow.setEnabled(ours)
            follow.triggered.connect(lambda _c=False, n=route.train: self.follow_train(n))
            menu.addAction("Copy its train ID").triggered.connect(lambda _c=False, n=route.train: self._copy(n))
        if i is not None:
            for train in trains_at(self.scene, i):
                menu.addAction(f"Follow {train[:4]} through its journey").triggered.connect(
                    lambda _c=False, n=train: self.follow_train(n))
            sc, view = self.scene, self.view
            if sc is not None and view is not None:
                key = sc.trains[i].key
                where = view.locations.get(key[0], key[0]) + (f" {key[1]}" if key[1] else "")
                road = view.roads.get(key)
                if road is not None and not road.depot:
                    menu.addSeparator()
                    menu.addAction(f"Wrong track? Pick the track for {where}...").triggered.connect(
                        lambda: self.pick_track(key[0], key[1], where))
                    if road.hand:
                        menu.addAction(f"Forget the track picked for {where}").triggered.connect(
                            lambda: self._forget_track(key[0], key[1]))
        if self.following is not None:
            menu.addAction(f"Stop following {self.following.headcode}").triggered.connect(self.stop_following)
        return menu

    def live_menu_for(self, tr) -> QMenu:
        """A real train's right-click menu on a track diagram page: it on the network (its journey), and its
        headcode copied. Made, not shown, so the tests can use it."""
        menu = QMenu(self)
        head = menu.addAction(f"{tr.headcode} (live)")
        head.setEnabled(False)
        menu.addAction("Show it on the network").triggered.connect(lambda _c=False: self.live_on_network(tr))
        menu.addAction("Copy its headcode").triggered.connect(lambda _c=False: self._copy(tr.headcode))
        return menu

    def pick_track(self, loc: str, road: str, name: str) -> None:
        """The next click on a track is kept as the track a platform or road of the XML is, on this page."""
        if self.view is None:
            return
        self._picking = (loc, road, name)
        self._picking_page = (self.view.map_name, self.view.page.index)
        self.container.setCursor(Qt.CursorShape.CrossCursor)
        self.status.setText(f"Click the track {name} is on (Esc to cancel). It is kept for this page of the map; "
                            "right-click a train on it to change or forget it.")

    def _escape(self) -> None:
        if self._full is not None:
            self.toggle_full_screen()
            return
        if self._picking is not None:
            self._picking = None
            self.container.setCursor(Qt.CursorShape.ArrowCursor)
            self._report()

    def _picked_track(self, x: float, y: float) -> None:
        from rstools.trackmap import mapnames
        from rstools.trackmap.picking import track_at
        assert self._picking is not None
        loc, road, name = self._picking
        view = self.view
        if view is None or (view.map_name, view.page.index) != self._picking_page:
            self._escape()
            return
        at = self.map.to_page(x, y)
        if track_at(view.page, at, self.map.scale_) is None:
            self.status.setText(f"No track there: click on the line {name} is on (Esc to cancel).")
            return
        self._picking = None
        self.container.setCursor(Qt.CursorShape.ArrowCursor)
        if not mapnames.set_hand(view.map_name, view.page.index, loc, road, at, name):
            self.tell("The track picked could not be saved in the settings folder. Check the folder can be written "
                      "to, then try again.")
            return
        self.status.setText(f"{name} is kept on the track picked (on this page of the map).")
        self.show_place((view.map_name, view.page.index))

    def _forget_track(self, loc: str, road: str) -> None:
        from rstools.trackmap import mapnames
        view = self.view
        if view is not None:
            mapnames.forget_hand(view.map_name, view.page.index, loc, road)
            self.show_place((view.map_name, view.page.index))

    def _shown_changed(self, key: str) -> None:
        self.window_.opts.trackmap_show = self._show_flags()
        if key == "overview":
            self.minimap.set_overview(self.show_ticks["overview"].isChecked())
        self._legend()
        if key == "alltext":
            self._names = []
            self._rebuild_static()
        if key == "otherops":
            self._refresh_network()
        if key == "original":
            self._backdrop()
        if key == "livetsr":
            self._live_restrictions()
        if key == "livesmooth" and self.feed is not None:
            self.feed.smooth = self.show_ticks["livesmooth"].isChecked()
            self._live_moved()                           # (placed the new way now, not at the next tick)
        if key == "nationallines" and self.network is not None:
            self.network.national_on = self.show_ticks["nationallines"].isChecked()
            self.network._static()
        if key in style.OVERLAYS and self.show_ticks[key].isChecked():
            for other in style.OVERLAYS:                 # (one overlay at a time)
                if other != key and self.show_ticks[other].isChecked():
                    self.show_ticks[other].setChecked(False)
        if key in style.OVERLAYS + ("netdetail", "signs", "tph", "seats", "planlines", "liveoperators", "background",
                                    "liveplan", "tails", "headcodes", "operators", "moving", "overview", "bigtrains",
                                    "crowding"):
            self._network_flags()
        if key in ("livesignals", "livetrack"):
            self._network_signalling()
        if key == "stabling":
            self._stabling()
        if key == "possessions":
            self._possessions()
        self._draw_units()

    def _stabling(self, say: bool = True) -> None:
        """Show > Network: units stabled overnight: each place's count of units whose last train ends there
        (`say` False: made again for another plan or day, without a word in the status line)."""
        net = self.network
        if net is None:
            return
        if not self.show_ticks["stabling"].isChecked():
            net.stabled = []
        else:
            from rstools.mapdata.marks import stabling
            from rstools.naming import plural
            net.stabled = stabling(net.net, self.day.currentIndex())
            units = sum(m.count for m in net.stabled)
            if say:
                    self.status.setText(f"Overnight: {plural(units, 'unit')} at {plural(len(net.stabled), 'place')}, "
                                    "where each unit's last train of the day ends. Hover a count for its units.")
        net._draw()

    def show_unit_day(self, unit: str) -> None:
        """One unit diagram's whole day on the network: its trains drawn, the one it is on now picked and kept in
        view as the time moves (Play to watch it); '' takes it off."""
        net = self.network
        if net is None:
            return
        if not unit:
            net.show_unit("", [])
            self.status.setText("The diagram's day is no longer shown.")
            return
        from rstools.mapdata.marks import unit_day
        from rstools.naming import plural
        from rstools.trackmap.engine import clock
        got = unit_day(net.net, unit, self.day.currentIndex())
        if not got:
            self.status.setText(f"Diagram {unit} works no train on this day.")
            return
        first, last = net.net.routes[got[0]], net.net.routes[got[-1]]
        if not first.start <= self.t <= last.end:
            self.set_time(int(first.start))
        net.show_unit(unit, got)
        self.status.setText(f"Diagram {unit} works {plural(len(got), 'train')} from {clock(first.start)} to "
                            f"{clock(last.end)}. Play to watch its day; it stays in view.")

    def show_marks(self, items: Sequence[Any], xml: str = "") -> None:
        """Side by side's items that say where they are, marked on the network in their state colour (the task's
        Attune XML is read first when the map has none); [] takes the marks off."""
        if items and not self._routes:
            if xml and os.path.isfile(xml):
                self._marks_waiting = list(items)
                self.xml.setText(xml)
                self.status.setText("Reading the Attune XML for the network...")
                return
            self.status.setText("Choose the Attune XML first: the differences are marked on the network of its "
                                "plan.")
            return
        if items and not self.network_shown():
            self.show_network(True)
        if self.network is not None:
            self.network.when_made(lambda: self._live_marks_on(items))

    def _live_marks_on(self, items) -> None:
        net = self.network
        if net is None:
            return
        from rstools.mapdata.marks import live_marks
        from rstools.naming import plural
        net.marks, lost = live_marks(items, net.net) if items else ([], 0)
        net._draw()
        if not items:
            self.status.setText("The Side by side marks are off.")
            return
        shown = sum(m.count for m in net.marks)
        text = (f"Side by side: {plural(shown, 'difference')} at {plural(len(net.marks), 'place')} on the network."
                if net.marks else "Side by side: none of the differences is at a place on this network.")
        if lost:
            text += f" {plural(lost, 'difference')} could not be placed."
        self.status.setText(text + " Hover a mark for what is there.")

    def _possessions(self) -> None:
        """Section 4 possessions on the network (Show): the plan checked against the rule set in use in a helper
        thread, then drawn; taken away when unticked. With Live trains on, or no Attune XML chosen, the rule set's
        possessions for today are drawn alone (no plan to check: no clashes)."""
        net = self.network
        if net is None:
            return
        if not self.show_ticks["possessions"].isChecked():
            net.bands = []
            net._draw()
            return
        xml = self.xml.text().strip()
        self.status.setText("")                         # (said on the loading bar)
        if self._live_on() or not os.path.isfile(xml):
            self._loading_set("possessions", "Placing today's Section 4 possessions")
            plan_net = net.net

            def alone() -> None:
                from datetime import date

                from rstools import rules
                from rstools.livefeed import position
                from rstools.mapdata import possessions as P
                try:
                    statement = rules.load_set()
                    if statement is None:
                        raise OSError("No Section 4 rule set could be read. Add one in Settings > Rules.")
                    today = date.today()
                    got, lost = P.rule_bands(P.in_force_on(statement, today), plan_net,
                                             position.place_finder(plan_net), position.way_finder(plan_net))
                    self.q.put(("possessions", ("today", got, lost, today, P.next_start(statement, today)), ""))
                except Exception as exc:      # noqa: BLE001 - shown, and in the error log
                    from rstools import errorlog
                    self.q.put(("possessions", None, errorlog.describe(exc)))
            workers.start(alone)
            return
        self._loading_set("possessions", "Checking the trains against Section 4")
        vpt = self._vpt

        def work() -> None:
            from rstools.mapdata.possessions import check_plan
            try:
                self.q.put(("possessions", check_plan(xml, vpt), ""))
            except Exception as exc:          # noqa: BLE001 - shown, and in the error log
                from rstools import errorlog
                self.q.put(("possessions", None, errorlog.describe(exc)))
        workers.start(work)

    def _possessions_in(self, value, error: str) -> None:
        self._loading_end("possessions")
        net = self.network
        if error or value is None or net is None:
            self.status.setText("Section 4 could not be checked: " + (error.splitlines() or ["failed"])[0])
            return
        if not self.show_ticks["possessions"].isChecked():
            return                                       # (unticked while it was being made)
        from rstools.naming import plural
        if isinstance(value, tuple):                     # the rule set alone, for today
            from rstools.mapdata.possessions import Band
            _today, got, lost, today, starts = value
            bands: List[Band] = got
            net.bands = bands
            net.day = today.weekday()
            net._draw()
            if not bands and starts is not None and not lost:
                self.status.setText(f"Section 4: no possession of the rule set in use applies today. Its periods "
                                    f"start on {starts:%A} {starts.day} {starts:%B %Y}.")
                return
            text = f"Section 4 today: {plural(len(bands), 'possession section')} on the network"
            if lost:
                text += f" ({lost} could not be placed)"
            self.status.setText(text + ". Amber: in force now. Live trains are not checked against them.")
            return
        from rstools.mapdata.possessions import bands as plan_bands
        net.bands = plan_bands(value, net.net)
        net.day = self.day.currentIndex()
        net._draw()
        self.status.setText(f"Section 4: {plural(len(net.bands), 'possession section')} on the network, "
                            f"{plural(len(value.clashes), 'clash', 'clashes')}. Amber: in force at the time shown; "
                            "red: a train runs through it then.")

    def _big(self) -> bool:
        return self.show_ticks["bigtrains"].isChecked()

    def _network_flags(self) -> None:
        """The network view's Show ticks: its details when zoomed in, and how its lines are coloured."""
        net = self.network
        if net is None:
            return
        detail, tph = self.show_ticks["netdetail"].isChecked(), self.show_ticks["tph"].isChecked()
        seats = self.show_ticks["seats"].isChecked()
        plan = self.show_ticks["planlines"].isChecked()
        wanted = (self.show_ticks["liveplan"].isChecked(), self.show_ticks["tails"].isChecked(),
                  self.show_ticks["headcodes"].isChecked(), self.show_ticks["operators"].isChecked(),
                  self.show_ticks["moving"].isChecked(), self._big(), self.show_ticks["crowding"].isChecked())
        if (net.live_show_plan, net.tails, net.show_headcodes, net.operator_colours, net.show_moving,
                net.big_trains, net.crowding) != wanted:
            recolour = (net.operator_colours, net.crowding) != (wanted[3], wanted[6])
            (net.live_show_plan, net.tails, net.show_headcodes, net.operator_colours, net.show_moving,
             net.big_trains, net.crowding) = wanted
            if recolour:
                net._colour_trains()
            net._draw()
        if net.signs != self.show_ticks["signs"].isChecked():   # (the network's signals, points and crossings too)
            net.signs = not net.signs
            net._draw()
        net.corner.setVisible(self.show_ticks["overview"].isChecked())   # (the overview and zoom buttons)
        net.set_background(self.show_ticks["background"].isChecked() and self._contrast is None)
        if net.live_by_operator != self.show_ticks["liveoperators"].isChecked():
            net.live_by_operator = not net.live_by_operator
            net._draw()
        overlay = next((k for k in style.OVERLAYS if self.show_ticks[k].isChecked()), "")
        if (detail, tph, seats, plan, overlay) != (net.detail, net.tph, net.seats, net.plan_lines, net.speed_overlay):
            net.detail, net.tph, net.seats, net.plan_lines, net.speed_overlay = detail, tph, seats, plan, overlay
            if net.net.places:
                net._static()
        if overlay:
            from rstools.network.overlays import legend
            self.status.setText(legend(overlay))
            return
        if seats and not tph:
            self.status.setText("Lines coloured by seats through the day: pale blue up to 5,000, blue to 15,000, "
                                "orange to 30,000, red more than 30,000.")
        if tph:
            self.status.setText("Lines coloured by trains in their busiest hour: pale blue up to 2, blue 3 to 4, "
                                "orange 5 to 8, red more than 8.")

    def _backdrop(self) -> None:
        """The page as drawn under the map when Show asks for it (its PDF page rendered once by a helper process,
        kept for the last few pages), the map's own lines faded over it; taken away otherwise."""
        v = self.view
        on = self.show_ticks["original"].isChecked() and v is not None
        self.map.lines.setOpacity(style.ORIGINAL_LINES if on else 1.0)
        if not on or v is None:
            self.map.backdrop.set_image(None, QRectF())
            return
        key = (v.map_name, v.page.index)
        kept = getattr(self, "_backdrops", {})
        self._backdrops = kept
        if key in kept:
            self.map.backdrop.set_image(kept[key], QRectF(0, 0, v.page.width, v.page.height))
            return
        self.map.backdrop.set_image(None, QRectF())
        from rstools.trackmap.pdfmap import map_source
        name = v.map_name.split(":", 1)[-1] if v.map_name.startswith("joined:") else v.map_name
        pdf = map_source(name)[1]
        if not pdf or not os.path.isfile(pdf):
            self.status.setText("The page as drawn can't be shown: the PDF this map was read from is not where it "
                                "was. Add it again from Maps > Add PDFs...")
            return

        def work() -> None:
            from rstools.isolate import run
            from rstools.network.appendix import AppendixError, render_page
            try:
                got = run(render_page, pdf, v.page.index, style.ORIGINAL_PX, True, name=os.path.basename(pdf))
                self.q.put(("backdrop", (key, got), ""))
            except OSError as exc:            # (the reader's own words, or a file problem in plain words)
                self.q.put(("backdrop", None, workers.problem(exc, "The PDF could not be read", (AppendixError,))))
            except Exception as exc:          # noqa: BLE001 - said on the status line, and in the error log
                from rstools import errorlog
                errorlog.note_once("The page as drawn could not be shown", exc)
                self.q.put(("backdrop", None, errorlog.describe(exc)))
        self._loading_set("original", "Drawing the page as Network Rail drew it")
        workers.start(work)

    def _backdrop_in(self, value, error: str) -> None:
        self._loading_end("original")
        if error or value is None:
            self.status.setText("The page as drawn could not be shown: " + (error.splitlines() or ["failed"])[0])
            return
        from PySide6.QtGui import QImage
        key, (pixels, w, h) = value
        image = QImage(pixels, w, h, w * 3, QImage.Format.Format_RGB888).copy()
        kept = self._backdrops
        if len(kept) >= 3:
            kept.pop(next(iter(kept)))
        kept[key] = image
        v = self.view
        if v is not None and (v.map_name, v.page.index) == key and self.show_ticks["original"].isChecked():
            self.map.backdrop.set_image(image, QRectF(0, 0, v.page.width, v.page.height))

    def _legend(self) -> None:
        """The key under the map: the lateness colours in Live (unless the trains are coloured by operator), and a
        tick box for each operator with trains on the map (in its colour when the trains are drawn in it)."""
        from html import escape

        from rstools.trackmap import operators as ops

        def item(c: str, op: str) -> str:               # (each square kept with its name: the key wraps only
            name = escape(op).replace(" ", "&nbsp;")    # between them, never inside one)
            return f'<span style="color:{c}">&#9632;</span>&nbsp;{name}'
        live = self.live_button.isChecked()
        by_operator = self.show_ticks["liveoperators"].isChecked() if live else self.show_ticks["operators"].isChecked()
        if live and not by_operator:
            from rstools.livefeed.onmap import LATE_COLOURS, LATE_NAMES
            self.key.set_lead("&nbsp;&nbsp; ".join(item(c, n) for c, n in zip(LATE_COLOURS, LATE_NAMES)))
        else:
            self.key.set_lead("")
        counts = self._operator_counts()
        if frozenset(counts) != self._key_keys[0]:       # (the order is kept while the same operators are there)
            self._key_keys = (frozenset(counts), ops.key_order(counts, counts))
        self.key.set_items([(k, ops.key_name(k), ops.key_colour(k, self._other_colours) if by_operator else None)
                            for k in self._key_keys[1]], self._hidden_ops)

    def _operator_counts(self) -> Dict[str, int]:
        """The operators with trains on the map, and how many each: the plan's (GTR's brands and the other
        operators loaded) and, in Live, the real trains' (by their timetables)."""
        from collections import Counter

        from rstools.trackmap import operators as ops
        out: Counter = Counter()
        live = self.feed is not None and self.feed.on and self.live_button.isChecked()
        if not live or self.show_ticks["liveplan"].isChecked():
            routes = self._routes
            if self._brands[0] is not routes:            # (GTR's brands in the plan: counted once per plan read)
                self._brands = (routes, Counter(ops.route_key(r) for r in routes))
            out.update(self._brands[1])
            out.update(ops.route_key(r) for r in self._other_routes)
        if live and self._live_all is not None:          # (the real trains as drawn, each by the timetable it was
            out.update(ops.live_key(s.plan) for s in self._live_all)   # matched to: most carry no train ID)
        return dict(out)

    def _operator_keys_changed(self) -> bool:
        """Time to count the real trains' operators for the key again (KEY_EVERY)."""
        now = time.monotonic()
        if now - self._counts_at < KEY_EVERY:
            return False
        self._counts_at = now
        return True

    def _ops_hidden(self, hidden) -> None:
        """Operators ticked off (or on) in the key: their trains hidden everywhere on the map, and remembered."""
        self._hidden_ops = frozenset(hidden)
        self.window_.opts.trackmap_hidden_operators = sorted(self._hidden_ops)
        if self.network is not None:
            self.network.set_hidden(self._hidden_ops)
            self._live_shown()
        self._page_routes = None
        self._draw_units()

    def _live_shown(self) -> None:
        """The real trains last placed on the network, less those of operators hidden in the key."""
        net = self.network
        if net is not None and self._live_all is not None and self.feed is not None and self.feed.on:
            net.set_live(self._without_hidden(self._live_all))

    def _without_hidden(self, spots: list) -> list:
        if not self._hidden_ops:
            return spots
        from rstools.trackmap.operators import live_key
        return [s for s in spots if live_key(s.plan) not in self._hidden_ops]

    # ================================================================================================ time
    def _real_time(self) -> bool:
        return self.speed.currentText() == style.REAL_TIME

    def _live_running(self) -> bool:
        """Live is on: the map's clock is now, so play, the time keys and Real time leave it alone."""
        return self.feed is not None and self.feed.on

    def toggle_play(self) -> None:
        if self._live_running() and not self.playing:
            return
        if not self.playing and not self.network_shown() and (self.view is None or self.view.night):
            return
        self.playing = not self.playing
        self.play_button.setText("Pause" if self.playing else "Play")
        self._play_icon()
        if self.playing:
            self._restart_play()
        else:
            self.play_timer.stop()
            self.clock.reset()
            if self.network_shown():                     # (paused: what is just off the screen drawn too)
                self.network._draw()

    def play_real_time(self) -> None:
        """Play in Real time from the time shown (as Side by side's route pane does)."""
        if self._live_running():
            return
        self.speed.setCurrentText(style.REAL_TIME)
        if self.mode.currentText() == style.NIGHT_MODE:
            self.mode.setCurrentText(style.DAY_MODE)
            self._mode_changed()
        self.playing = True
        self.play_button.setText("Pause")
        self._play_icon()
        self._restart_play()

    def _speed_changed(self) -> None:
        if self.playing:
            self._restart_play()

    def _restart_play(self) -> None:
        self.clock.reset()
        self._live_last = time.monotonic()
        self.play_timer.start(PLAY_WATCH_MS)
        self._frame()

    def _swapped(self) -> None:
        """The map has shown a new frame: while playing, the next picture is made now, so play keeps in step with
        the screen (144 frames a second on a 144 Hz screen) rather than with a timer of its own."""
        self._swapped_at = time.monotonic()
        if self._warm_waiting and not self._warm_soon:
            self._warm_soon = True                       # (the first frame is on the screen: the warm-ups a moment
            QTimer.singleShot(WARM_AFTER_MS, self, self._warm)   # later, not fighting it for Python)
        if self.playing:
            self._frame()

    def _play_watch(self) -> None:
        """Play goes on when no frame has come for a while (the map hidden, or nothing changed to draw)."""
        if time.monotonic() - self._swapped_at >= PLAY_WATCH_MS / 1000:
            self._frame()

    def _shown_quick(self):
        return self.network.quick if self.network_shown() else self.quick

    def _frame(self) -> None:
        if not self.playing:
            self.play_timer.stop()
            return
        now = time.monotonic()
        if now - self._drawn_at < self._draw_cost:      # a busy map: frames are left out so drawing takes at
            self._shown_quick().update()                 # most half the time (the clock still keeps time; the
            return                                       # screen is asked for the next frame all the same)
        if self._real_time():
            gone, self._live_last, part = playclock.real_time(self._live_last, now)
        else:
            gone = self.clock.advance(style.SPEEDS.get(self.speed.currentText(), 300), now)
            part = self.clock.carry
        if playclock.past_end(self.t + gone):
            self.toggle_play()
            return
        if self.view is None and not self.network_shown():
            self.t += gone
            return
        if gone or part != self.part:
            self.set_time(self.t + gone, part)

    def _slid(self, value: int) -> None:
        if getattr(self, "_quiet", False):
            return
        self.t, self.part = int(value), 0.0
        if self.network_shown():
            self._network_time()
            return
        if self.view is not None and not self.view.night:
            self._draw_units()
        self._follow_check()

    def set_time(self, t: int, part: float = 0.0) -> None:
        self.t = playclock.clamp(t)
        self.part = part if 0 <= self.t < playclock.DAY_END else 0.0
        self._quiet = True
        try:
            self.slider.setValue(self.t)
        finally:
            self._quiet = False
        began = time.monotonic()
        if self.network_shown():
            self._network_time()
        else:
            self._draw_units()
            self._follow_check()
        self._drawn_at = done = time.monotonic()
        self._draw_cost = 0.8 * self._draw_cost + 0.2 * min(done - began, 0.25)

    def _network_time(self) -> None:
        from rstools.trackmap.engine import clock_day
        self.network.set_time(self.t + self.part)
        self._network_status()
        self.time_label.setText(clock_day(self.t))

    def step(self, direction: int) -> None:
        if self._live_running():
            return
        if self.network_shown():                       # the network: a minute at a time
            self.set_time(self.t + 60 * direction)
            return
        if self.view is None or self.view.night:
            return
        nxt = playclock.step_to(self.view.events(), self.t, direction)
        if nxt is not None:
            self.set_time(nxt)

    # ================================================================================================ following
    def follow_train(self, train: str) -> None:
        day = self.view.day if self.view is not None else None
        self.show_train(self.xml.text().strip(), train, day, self.t, follow=True)

    def _follow_picked(self) -> None:
        text = self.follow_box.currentText().strip()
        if not text:
            return
        route = next((r for r in self._routes if r.label() == text), None)
        if route is not None:
            self._end_compare()
            self.follow(route)
            return
        from rstools.trackmap.route import headcode_in
        code = headcode_in(text)
        if not code:
            self.follow_label.setText("Type a headcode (e.g. 1A23), or pick a train from the list.")
            return
        self.follow_train(code)

    def show_train(self, xml: str, train: str, day: Optional[int] = None, t: Optional[int] = None,
                   follow: bool = False, near: Optional[int] = None) -> None:
        """Show a train on the map (from Side by side, or followed): the place it is at, at t, picked; with
        `follow`, the map then moves with it from place to place as the time moves."""
        if not os.path.isfile(xml):
            self.tell("Choose the Attune XML first (Browse..., or drop it on the map).")
            return
        day_name, asked = self._day_name(), time.monotonic()

        def work() -> None:
            from rstools.trackmap.pdfmap import TrackMapError
            from rstools.trackmap.route import RouteError, routes_for, running_now
            from rstools.trackmap.session import day_of
            try:
                d = day if day is not None else day_of(xml, day_name)
                found = routes_for(xml, train, d, near)
                if not found:
                    raise RouteError(f"{train[:4]} is not a train in {os.path.basename(xml)}.")
                pick, when, on = found[0], t, None
                if t is not None and near is None:
                    running, on, when = running_now(found, d, t)
                    pick = running or pick
                exact = [r for r in found if r.train == train]
                if exact and pick.train != train:
                    pick, on = exact[0], None
                self.q.put(("train", (pick, when, xml, follow, on, asked), ""))
            except (RouteError, TrackMapError) as exc:
                self.q.put(("train", None, str(exc)))
            except Exception as exc:          # noqa: BLE001 - shown, and in the error log
                from rstools import errorlog
                self.q.put(("train", None, errorlog.describe(exc)))
        workers.start(work)

    def _train_in(self, value, error: str) -> None:
        if error:
            self.tell(error)
            return
        route, t, xml, keep, on, asked = value
        if t is not None and self.playing and self._real_time():
            t += int(time.monotonic() - asked)
        self._end_compare()
        self.follow(route, t, xml, keep, day=on)

    def follow(self, route, t: Optional[int] = None, xml: Optional[str] = None, keep: bool = True,
               day: Optional[int] = None) -> None:
        from rstools.trackmap.route import RouteError, follow_target, follow_when
        if xml and xml != self.xml.text().strip():
            self.xml.blockSignals(True)
            self.xml.setText(xml)
            self.xml.blockSignals(False)
            self._read_places(then_show=False)
        xml = "" if self._route_only() else self.xml.text().strip()
        shown = self.day.currentIndex()
        day, t = follow_when(route, shown, self.t, t, day)
        self._day_chosen = True
        if self.day.currentIndex() != day:
            self.day.setCurrentIndex(day)
            self._read_places(then_show=False)
        if self.mode.currentText() == style.NIGHT_MODE:
            self.mode.setCurrentText(style.DAY_MODE)
            self._controls_state()
        try:
            place = follow_target(xml, route, t)[0]
        except RouteError as exc:
            self.status.setText(str(exc))
            return
        self.following = route if keep else None
        self.stop_button.setEnabled(keep)
        if keep:
            self.follow_box.setCurrentText(route.label())
            self.follow_label.setText(f"Following {route.label()}: {route.describe(t)}")
        self.t = playclock.clamp(t)
        self._follow_place = place
        v = self.view
        if v is not None and not v.night and v.day == day and place == self.place.currentText().strip():
            self.set_time(self.t)
            from rstools.trackmap.panel import index_of
            i = index_of(self.scene, route.train)
            if i is not None and not keep:
                self.pick(i)
            return
        self._want = route.train
        self.place.setCurrentText(place)
        self.show_place()

    def _follow_check(self) -> None:
        r = self.following
        if r is None or self.mode.currentText() == style.NIGHT_MODE:
            return
        from rstools.trackmap.follow import lead
        from rstools.trackmap.route import RouteError, follow_target
        xml = "" if self._route_only() else self.xml.text().strip()
        r, xml = lead(self.compare, r, xml, self.t)
        self.following = r
        try:
            place = follow_target(xml, r, self.t)[0]
        except RouteError:
            return
        self.follow_label.setText(self._follow_text())
        if place != self._follow_place and self.show_ticks["moving"].isChecked() and self.view is not None and \
                not self.view.night and self._locate(r) is not None:
            return
        if place != self._follow_place:
            self._follow_place = place
            self._want = r.train
            self.place.setCurrentText(place)
            self.show_place()

    def stop_following(self) -> None:
        self.following = None
        self._follow_place = ""
        self.compare = self.ghost = None
        self._play_when_shown = False
        self.stop_button.setText("Stop following")
        self.stop_button.setEnabled(False)
        self.follow_label.setText("")
        if self.view is not None:
            self._draw_units()

    def _end_compare(self) -> None:
        if self.compare is not None:
            self.compare = self.ghost = None
            self.stop_button.setText("Stop following")

    def _follow_text(self) -> str:
        from rstools.trackmap.follow import follow_text
        return follow_text(self.following, self.compare, self.t)

    # ================================================================================================ comparing
    def compare_train(self, xml_a: str, xml_b: str, train: str, day: Optional[int] = None,
                      near: Optional[int] = None, names: Tuple[str, str] = ("Original", "Updated"),
                      notes: Sequence[str] = ()) -> None:
        missing = [p for p in (xml_a, xml_b) if not os.path.isfile(p)]
        if missing:
            self.tell(f"Both Attune XMLs are needed to compare a train on the map. This file could not be found: "
                      f"{missing[0]}")
            return
        self.status.setText(f"Reading {train[:4]} from both plans...")
        day_name = self._day_name()

        def work() -> None:
            from rstools.trackmap.pdfmap import TrackMapError
            from rstools.trackmap.route import RouteError, compare_for, headcode_in
            from rstools.trackmap.session import day_of
            try:
                d = day if day is not None else day_of(xml_b, day_name)
                code = headcode_in(train) or train[:4]
                cmp = compare_for(xml_a, xml_b, code, d, near, train if len(train) > 4 else "", names, notes)
                self.q.put(("compare", (cmp, d), ""))
            except (RouteError, TrackMapError) as exc:
                self.q.put(("train", None, str(exc)))
            except Exception as exc:          # noqa: BLE001 - shown, and in the error log
                from rstools import errorlog
                self.q.put(("train", None, errorlog.describe(exc)))
        workers.start(work)

    def compare_versions(self, a, b, day: Optional[int] = None, names: Tuple[str, str] = ("Original", "Updated"),
                         notes: Sequence[str] = ()) -> None:
        from rstools.trackmap.route import RouteError, compare_trains
        try:
            cmp = compare_trains(a, b, names, notes)
        except RouteError as exc:
            self.tell(str(exc))
            return
        lead = cmp.b or cmp.a
        if lead is not None and day is not None and not lead.runs(day):
            day = None
        self.start_compare(cmp, day if day is not None else (min(lead.days) if lead is not None and lead.days
                                                              else None))

    def _compare_in(self, value, error: str) -> None:
        self.start_compare(*value)

    def start_compare(self, cmp, day: Optional[int] = None) -> None:
        if self.playing:
            self.toggle_play()
        if self._real_time():
            self.speed.setCurrentText("5 min / s")
        lead_route = cmp.b or cmp.a
        if day is not None and day in lead_route.days and self.day.currentIndex() != day:
            self.day.setCurrentIndex(day)
            self._day_chosen = True
        self.compare, self.ghost = cmp, None
        t = max(0, cmp.start - 120)
        lead, _xml = cmp.lead(t)
        self._play_when_shown = True
        self._follow_place = ""
        self.follow(lead or lead_route, t, cmp.xml_b, keep=True)
        if self.compare is not cmp:
            return
        self.stop_button.setText("Stop comparing")
        self.follow_label.setText(self._follow_text())
        if self.view is not None and self._want is None:
            self.show_place()

    def _ghost_trains(self) -> List[tuple]:
        from rstools.trackmap.follow import ghost_trains
        if self.compare is None:
            return []
        return ghost_trains(self.compare, self.ghost, self.view, self.scene, self.t, self._show_flags())

    # ======================================================================================== trains on their way
    def _view_places(self):
        from rstools.trackmap.running import Places, book_of, graph_of
        v = self.view
        if v is None:
            return None
        if self._run_places is None or self._run_places[0] is not v:
            self._run_places = (v, Places(v.page, graph_of(v.page), v.roads, {}, book_of(v.map_name)))
            self._run_seen, self._ends = {}, {}
        return self._run_places[1]

    def _locate(self, r, linger: int = 0):
        v = self.view
        if v is None or v.night or r is None:
            return None
        from rstools.trackmap.running import locate, places_of, stand_ends
        places = self._view_places()
        if id(r) not in self._run_seen:
            self._run_seen[id(r)] = r
            for loc, place in places_of(r.points).items():
                places.places.setdefault(loc, place)
        kept = self._ends.get(id(r))
        if kept is None or kept[0] is not r:
            kept = self._ends[id(r)] = (r, stand_ends(v, places, r))
        try:
            return locate(r, self.t + self.part, places, linger=linger, ends=kept[1])
        except (ValueError, IndexError) as exc:
            from rstools import errorlog
            errorlog.note_once("Track map: a train could not be placed between stations", exc)
            return None

    def _page_trains(self) -> list:
        v = self.view
        routes = self._routes + self._other_routes
        if v is None or v.night or not routes:
            return []
        if self._page_routes is None or self._page_routes[0] is not v or self._page_routes[1] != len(routes):
            places = self._view_places()
            mine = [r for r in routes if places is not None and places.touches(r)]
            self._page_routes = (v, len(routes), mine)
        from rstools.trackmap.follow import OTHER_LINGER
        return [r for r in self._page_routes[2] if r.start - (OTHER_LINGER if r.operator else 0) <= self.t
                <= r.end + (OTHER_LINGER if r.operator else 0)]

    def _runs(self, ghosts_drawn: bool) -> List[tuple]:
        v = self.view
        if v is None or v.night:
            return []
        from rstools.trackmap.follow import runs
        from rstools.trackmap.panel import index_of
        moving = self.show_ticks["moving"].isChecked()
        theirs = self.show_ticks["otherops"].isChecked()
        others = [r for r in self._page_trains() if (theirs if r.operator else moving)] if moving or theirs else []
        if self._hidden_ops:
            from rstools.trackmap.operators import route_key
            others = [r for r in others if route_key(r) not in self._hidden_ops]
        return runs(self.compare, self.following, self._route_only(), ghosts_drawn, moving,
                    self.show_ticks["operators"].isChecked(), self._locate,
                    lambda train: index_of(self.scene, train) is not None, style.UNIT[0], style.PICKED,
                    others=others, op_colours=self._other_colours,
                    standing=[tr.path or [tr.a, tr.b] for tr in self.scene.trains] if self.scene else ())

    def _keep_in_sight(self, runs: List[tuple]) -> bool:
        lead = next((x[0] for x in runs if x[1] == "run"), next((x[0] for x in runs if x[1] == "ghost"), None))
        if lead is None or self.following is None:
            return False
        cw, ch = self.map.width(), self.map.height()
        if cw < 50 or ch < 50:
            return False
        x, y = self._xy(lead.front)
        m = min(80, cw / 5, ch / 5)
        if m <= x <= cw - m and m <= y <= ch - m:
            return False
        k = self.map.scale_
        self.map.set_view(k, cw / 2 - lead.front[0] * k, ch / 2 - lead.front[1] * k)
        return True

    # ================================================================================================ VPT and others
    def _vpt_typed(self) -> None:
        path = self.vpt_box.text().strip().strip('"')
        if not path:
            if self._vpt:                                # (emptied by hand; not when the page emptied it)
                self._set_vpt("", by_hand=True)
        elif os.path.isfile(path) and os.path.normpath(path) != self._vpt:
            self._set_vpt(os.path.normpath(path), by_hand=True)

    def clear_inputs(self) -> None:
        """Settings > Clear remembered inputs: the XML, the running-line VPT, the place, other operators' files and
        the network's more plans emptied (what Show shows is a choice, and kept)."""
        self._set_vpt("", by_hand=False, read=False)
        self.place.setCurrentText("")
        self.xml.setText("")
        self._others = []
        self._others_note()
        self._other_routes = []
        self.window_.opts.network_plans = []
        self._plan_routes = []

    def _set_vpt(self, path: str, by_hand: bool = True, read: bool = True) -> None:
        self._vpt, self._vpt_by_hand = path, by_hand and bool(path)
        opts = self.window_.opts
        opts.trackmap_vpt, opts.trackmap_vpt_by_hand = path, self._vpt_by_hand
        if self.vpt.text().strip() != path:
            self.vpt.setText(path)
        if read and os.path.isfile(self.xml.text().strip()):
            self._read_places(then_show=True)

    def _others_note(self) -> None:
        n = len(self._others)
        self.others_button.setText(f"Other operators' files ({n})" if n else "Other operators' files")

    def _fill_others_menu(self) -> None:
        self.sync_others()
        self.others_menu.clear()
        self.others_menu.addAction("Add files...").triggered.connect(self._add_others)
        if self._others:
            self.others_menu.addSeparator()
            for p in self._others:
                self.others_menu.addAction(f"Remove {os.path.basename(p)}").triggered.connect(
                    lambda _c=False, q=p: self._set_others([x for x in self._others if x != q]))
            self.others_menu.addAction("Remove all").triggered.connect(lambda: self._set_others([]))
        self.others_menu.addSeparator()
        nat = self.others_menu.addAction("Use Network Rail's timetable when no files are added")
        nat.setCheckable(True)
        nat.setChecked(self.window_.opts.trackmap_others_national)
        nat.setToolTip("Shows freight and other operators' trains from today's timetable, which Live trains fetches. "
                       "It is a real day's timetable, so it shows only on the same day of the week.")
        nat.toggled.connect(self._set_others_national)

    def _add_others(self) -> None:
        paths, _f = QFileDialog.getOpenFileNames(self, "Choose other operators' files", "",
                                                 dialog_filter("xml", "vpt", "cif", "f3",
                                                               name="Other operators' files"))
        from rstools.trackmap.otherops import DRAWN
        wrong = [os.path.basename(p) for p in paths if not p.lower().endswith(DRAWN)]
        paths = [p for p in paths if p.lower().endswith(DRAWN)]
        if paths:
            self._set_others(list(dict.fromkeys(self._others + [os.path.normpath(p) for p in paths])))
        if wrong:                                        # (after the reading starts: not hidden by its words)
            self.tell("These files are not an Attune XML, VPT, CIF or F3 print, so they were not added: "
                      + ", ".join(wrong))

    def _set_others(self, paths: List[str]) -> None:
        """The map's other operators' files made `paths`, in the list every tool shares (opts.other_files): a file
        the map does not draw (a station book's own, or one not found now) stays in it for the other tools."""
        from rstools.trackmap.otherops import shared_after
        from tpt_qt.widgets import share_other_files
        shared = shared_after(self.window_.opts.other_files, self._others, paths)
        self._others = list(paths)                       # (first: the change sent to every page is already here)
        share_other_files(self.window_, shared)
        self._others_note()
        self._read_others()

    def _option_changed(self, key: str) -> None:
        from tpt_qt.widgets import alive
        if key == "other_files" and alive(self):
            self.sync_others()

    def sync_others(self) -> None:
        """The shared other operators' files changed on another tool's page (or another map): drawn again here."""
        now = map_others(self.window_.opts.other_files)
        if now != self._others:
            self._others = now
            self._others_note()
            self._read_others()

    def _national_others(self) -> None:
        """Live has fetched today's timetable: other operators read from it, when that is chosen and no files are."""
        if self.window_.opts.trackmap_others_national and not self._others:
            self._read_others()

    def _set_others_national(self, on: bool) -> None:
        self.window_.opts.trackmap_others_national = bool(on)
        self._read_others()

    def _read_others(self) -> None:
        self._others_req += 1
        req, paths, day = self._others_req, list(self._others), self.day.currentIndex()
        if not paths and self.window_.opts.trackmap_others_national and self._routes:
            names = {p.loc: p.name for r in self._routes for p in r.points}

            def national() -> None:
                from rstools.trackmap.otherops import national_plans, national_routes
                try:
                    plans, why = national_plans(day)
                    routes = national_routes(plans, day, set(names), lambda t: names.get(t, "")) if plans else []
                    self.q.put(("others", (req, routes, why), ""))
                except Exception as exc:      # noqa: BLE001 - said on the status line, and in the error log
                    from rstools import errorlog
                    why = (errorlog.describe(exc).splitlines() or [""])[0]
                    self.q.put(("others", (req, [], "Network Rail's timetable could not be read. " + why), ""))
            self._loading_set("others", "Reading other operators' trains from Network Rail's timetable")
            workers.start(national)
            return
        if not paths:
            self._others_in((req, []), "")
            return
        self._loading_set("others", "Reading other operators' trains")

        def work() -> None:
            from rstools.trackmap.otherops import routes_each
            try:
                routes, problems = routes_each(paths, day)
                self.q.put(("others", (req, routes), "\n\n".join(problems)))
            except Exception as exc:          # noqa: BLE001 - shown, and in the error log
                from rstools import errorlog
                self.q.put(("others", (req, []), errorlog.describe(exc)))
        workers.start(work)

    def _others_in(self, value, error: str) -> None:
        req, routes, note = value if len(value) == 3 else (*value, "")
        if req != self._others_req:
            return
        self._loading_end("others")
        from rstools.trackmap.operators import other_colours
        from rstools.trackmap.otherops import NATIONAL_PLAN, operators_in
        self._other_routes = routes
        self._other_colours = other_colours(operators_in(routes))
        self._page_routes = None
        self._legend()
        self._refresh_network()
        if note:                                             # (Network Rail's timetable not kept for this day)
            self.status.setText(note)
        elif routes and routes[0].plan == NATIONAL_PLAN and not self._others:
            from rstools.naming import plural
            self.status.setText(f"Other operators from Network Rail's timetable: {plural(len(routes), 'train')}")
        if error:
            self.tell("Other operators' files: " + (error.splitlines() or ["Failed"])[0].rstrip(".") + ". The other "
                      "files are still drawn: remove the one that cannot be read in the Other operators' files "
                      "menu.")
        if self.view is not None:
            self._draw_units()

    # ================================================================================================ the kept maps
    def _fill_maps_menu(self) -> None:
        self.maps_menu_in(self.maps_menu)

    def maps_menu_in(self, m: QMenu) -> QMenu:
        """Maps: only the maps' upkeep (adding them, the Sectional Appendix, their names and tracks picked by hand,
        trimming and reading them again). Filled into `m`, not shown, so the tests can use it."""
        from rstools.trackmap.trim import trimmed_maps
        m.clear()
        m.setToolTipsVisible(True)
        busy = _UPKEEP["busy"]                    # one upkeep job at a time, from any map
        add = m.addAction("Add PDFs...")
        add.setToolTip("Add track diagram PDFs to the kept maps, or Timetable Planning Rules PDFs for their "
                       "lengths (each read once).")
        add.triggered.connect(self._add_pdfs)
        add.setEnabled(not busy)                  # (not while the kept maps are read again or trimmed)
        appendix = m.addAction("Add Sectional Appendix PDFs...")
        appendix.setToolTip("Read line speeds and signalling for the network view's place details.")
        appendix.triggered.connect(self._add_appendix)
        appendix.setEnabled(not busy)
        from rstools.network.appendix import path as appendix_path
        forget = m.addAction("Forget the Sectional Appendix...")
        forget.triggered.connect(self._forget_appendix)
        forget.setEnabled(not busy and os.path.isfile(appendix_path()))
        m.addSeparator()
        names = m.addAction("Track map names...")
        names.setToolTip("What the maps call the XML's sidings, and the tracks picked by hand (Settings > Track map "
                         "names).")
        names.triggered.connect(self._open_map_names)
        regen = m.addAction("Read maps again...")
        regen.triggered.connect(self._ask_regenerate)
        regen.setEnabled(not busy)
        trim = m.addMenu("Trim maps")
        trim.setEnabled(not busy)
        trim.addAction("Trim to the pages this XML's trains use...").triggered.connect(self._ask_trim)
        if trimmed_maps():
            trim.addAction("Include all pages again...").triggered.connect(self._untrim)
        return m

    def _open_map_names(self) -> None:
        from tpt_qt.widgets import open_settings_at
        open_settings_at(self, "Track map names")

    def _fill_reports_menu(self) -> None:
        self.reports_menu_in(self.reports_menu)

    def reports_menu_in(self, m: QMenu) -> QMenu:
        """Reports: what the map makes or checks, each saved in the output folder or marked on the network. Filled
        into `m`, not shown, so the tests can use it."""
        m.clear()
        m.setToolTipsVisible(True)
        cover = m.addAction("Track map coverage report")
        cover.setToolTip("An Excel list of every place the XML's units stand at, with the kept map page that shows "
                         "it and the platforms or roads it leaves out.")
        cover.triggered.connect(lambda _c=False: self._coverage())
        late = m.addAction("Late running report")
        late.setToolTip("An Excel report of each place's late running, from the real times kept with Live trains "
                        "on.")
        late.triggered.connect(lambda _c=False: self.late_running())
        seats = m.addAction("Seats on a stretch...")
        seats.setToolTip("The trains, seats and standing room each hour between two places picked on the network.")
        seats.triggered.connect(lambda _c=False: self.seats_on_a_stretch())
        m.addSeparator()
        tpr = m.addAction("Check the trains against the Timetable Planning Rules...")
        tpr.setToolTip("Mark on the network where trains break the Timetable Planning Rules' headways or run faster "
                       "than BPLAN's running times.")
        tpr.triggered.connect(lambda _c=False: self._ask_tpr())
        speed = m.addAction("Check map speed")
        speed.setToolTip("The map plays, moves and zooms by itself for a few seconds, and a report of how it kept up "
                         "on this PC is saved and opened.")
        speed.triggered.connect(lambda _c=False: self.speed_check())
        return m

    def seats_on_a_stretch(self) -> None:
        """Reports > Seats on a stretch: the network shown, and the two places to pick said on the status line (the
        seats window opens from the second place's right-click menu)."""
        if not os.path.isfile(self.xml.text().strip()):
            self.tell("Choose the Attune XML first: the seats of its trains are counted.")
            return
        self.show_network(True)
        self.status.setText("Seats on a stretch: right-click the first place on the network and choose Seats from "
                            "here to..., then right-click the second place.")

    # ------------------------------------------------------------------------------------------- other data
    def _fill_data_menu(self) -> None:
        self.data_menu.clear()
        self._data_menu(self.data_menu)

    def _data_menu(self, m: QMenu) -> QMenu:
        """Show > Data on the network: the layers read from other data (delays, engineering works, flood and
        weather warnings, punctuality), station details, station usage and operators' service status. Made, not
        shown, so the tests can use it."""
        m.setToolTipsVisible(True)
        delays = m.addAction("Show delays from Network Rail's delay files...")
        delays.setToolTip("Colour the network by delay minutes from Network Rail's historic delay attribution files "
                          "(CSV or zip, from the Rail Data Marketplace).")
        delays.triggered.connect(self._ask_delays)
        if self._delays is not None:
            self._delays_menu(m.addMenu("Delays shown"))
        punct = m.addAction("Show punctuality from Live trains' kept times")
        punct.setToolTip("Colour each place by its average lateness, from the real times kept with Live trains on.")
        punct.triggered.connect(lambda _c=False: self.show_lateness())
        m.addSeparator()
        works = m.addAction("Show engineering works and disruption")
        works.setToolTip("National Rail's engineering works and disruption for the next week, fetched with your "
                         "Rail Data Marketplace key (Settings > Accounts and keys).")
        works.triggered.connect(lambda _c=False: self._ask_works(False))
        saved = m.addAction("Show engineering works from a saved file...")
        saved.setToolTip("National Rail's engineering works and disruption from an incidents XML saved from the Rail "
                         "Data Marketplace.")
        saved.triggered.connect(lambda _c=False: self._ask_works(True))
        floods = m.addAction("Show flood warnings near the railway")
        floods.setToolTip("The Environment Agency's flood warnings in force in England, near stations and timing "
                          "points.")
        floods.triggered.connect(lambda _c=False: self.show_floods())
        weather = m.addAction("Show Met Office weather warnings")
        weather.setToolTip("The Met Office's severe weather warnings for each region of Great Britain.")
        weather.triggered.connect(lambda _c=False: self.show_weather())
        m.addSeparator()
        status = m.addAction("Operators' service status...")
        status.setToolTip("Each operator's service status from National Rail, fetched with your Rail Data "
                          "Marketplace key (Settings > Accounts and keys).")
        status.triggered.connect(lambda _c=False: self.service_status())
        kb = m.addAction("Fetch station details from National Rail")
        kb.setToolTip("Staffing and step-free access for each station's card and Details, kept on this PC.")
        kb.triggered.connect(lambda _c=False: self.fetch_station_details())
        usage = m.addAction("Add station usage from the Office of Rail and Road...")
        usage.setToolTip("Each station's yearly entries and exits (Table 1410), for larger rings at busier "
                         "stations.")
        usage.triggered.connect(self._ask_usage)
        shown = [(name, words) for name, words in LAYER_OFF if self.network is not None and name in self.network.extra]
        if shown:
            m.addSeparator()
            for name, words in shown:
                m.addAction(words).triggered.connect(lambda _c=False, n=name: self.clear_layer(n))
        return m

    def _open_link(self, url: str) -> None:
        """A layer's web page in the planner's browser: only the Met Office's or National Rail's own https pages."""
        import re

        from PySide6.QtCore import QUrl
        from PySide6.QtGui import QDesktopServices
        if re.match(r"https://(www\.|weather\.)?(metoffice\.gov\.uk|nationalrail\.co\.uk)/", url):
            QDesktopServices.openUrl(QUrl(url))

    def clear_layer(self, name: str) -> None:
        """Take a layer off the network (a placing under way is dropped)."""
        if name == "delays":
            self.clear_delays()
            return
        if name == "works":
            self._works = None
        self._layer_asked[name] = self._layer_asked.get(name, 0) + 1
        self._loading_end(name)
        if self.network is not None:
            self.network.extra.pop(name, None)
            self.network._draw()
        self.status.setText("")

    def show_lateness(self) -> None:
        """Each place's lateness from the real times kept (read in a helper thread), as discs."""
        self.show_network(True)
        self._loading_set("punctuality", "Reading Live trains' kept times")
        net = self.network

        def read(stop: Callable[[], bool]):
            from rstools.mapdata import punctuality
            return punctuality.tallies(stop)

        def place(value) -> None:
            places, days = value

            def make(placer) -> Tuple[list, str]:
                from rstools.mapdata import punctuality
                names = dict(net.net.names) if net is not None else {}
                got, lost = punctuality.stretches(places, placer, lambda t: names.get(t, t), days)
                return got, punctuality.summary(got, places, days, lost)
            self._place_layer("punctuality", make)
        self._fetch_layer("punctuality", read, place)

    def show_weather(self, opener: Optional[Callable] = None) -> None:
        """The Met Office's warnings for each region, fetched in a helper thread (`opener`: the tests' stand-in for
        the web), then placed as a disc in each region with warnings."""
        self.show_network(True)
        self._loading_set("weather", "Fetching the Met Office's weather warnings")
        self.status.setText("")

        def fetch(stop: Callable[[], bool]):
            from rstools.mapdata import metoffice
            return metoffice.fetch(opener, stop=stop)

        def place(value) -> None:
            found, pages = value

            def make(placer) -> Tuple[list, str]:
                from rstools.mapdata import metoffice
                got = metoffice.stretches(found, pages, placer)
                return got, metoffice.summary(found, got)
            self._place_layer("weather", make)
        self._fetch_layer("weather", fetch, place)

    def service_status(self, opener: Optional[Callable] = None) -> None:
        """Each operator's service status (National Rail's national service indicator), fetched in a helper thread
        and shown in a window, GTR's operators first."""
        self.status.setText("Fetching the operators' service status...")

        def work() -> None:
            from rstools.livefeed import account
            from rstools.mapdata import kb
            try:
                data = kb.fetch("status", account.kb_url("status"), account.kb_key("status"), opener=opener)
                self.q.put(("kb_status", kb.status_rows(kb.service_status(data)), ""))
            except kb.KbError as exc:
                self.q.put(("kb_status", None, str(exc)))
            except Exception as exc:          # noqa: BLE001 - shown, and in the error log
                from rstools import errorlog
                self.q.put(("kb_status", None, errorlog.describe(exc)))
        workers.start(work)

    def _kb_status_in(self, rows, error: str):
        if error or rows is None:
            self.tell("The operators' service status could not be fetched.",
                      error or "The service status could not be read.")
            return None
        from tpt_qt.dialogs import place_details as show
        self.status.setText("Operators' service status from National Rail Enquiries.")
        return show(self, "Operators' service status", rows or [("Operators", "None listed")])

    def fetch_station_details(self, opener: Optional[Callable] = None, where: str = "") -> None:
        """National Rail's stations feed fetched in a helper thread, each station's staffing and step-free access
        kept on this PC (kb_stations.json) for the network's place cards and Details."""
        self.status.setText("Fetching the station details from National Rail...")

        def work() -> None:
            from rstools.livefeed import account
            from rstools.mapdata import kb
            try:
                def progress(code: str, n: int, of: int) -> None:
                    self.q.put(("status_note", f"Fetching the station details from National Rail ({n} of {of} "
                                               "station operators)..."))
                found = kb.fetch_stations(account.kb_url("stations"), account.kb_key("stations"), opener=opener,
                                          progress=progress)
                if not kb.save_stations(found, where):
                    raise kb.KbError("The station details could not be kept: check the settings folder can be "
                                     "written to.")
                self.q.put(("kb_stations", found, ""))
            except kb.KbError as exc:
                self.q.put(("kb_stations", None, str(exc)))
            except Exception as exc:          # noqa: BLE001 - shown, and in the error log
                from rstools import errorlog
                self.q.put(("kb_stations", None, errorlog.describe(exc)))
        workers.start(work)

    def _kb_stations_in(self, found, error: str) -> None:
        if error or found is None:
            self.tell("The station details could not be fetched.", error or "The station details could not be read.")
            return
        from rstools.naming import plural
        if self.network is not None:
            self.network.kb_stations = found
        crs = {s.crs for s in found.values()}
        self.status.setText(f"Station details: {plural(len(crs), 'station')} from National Rail Enquiries, kept "
                            "on this PC. Hover a station, or open its Details, to see them.")

    def _ask_usage(self) -> None:
        path, _f = QFileDialog.getOpenFileName(self, "Choose the Office of Rail and Road's station usage table", "",
                                               dialog_filter("station_usage"))
        if path:
            self.add_usage(os.path.normpath(path))

    def add_usage(self, path: str, where: str = "") -> None:
        """The station usage table read in a helper thread; the totals by TIPLOC kept on this PC."""
        self.status.setText("Reading the station usage...")

        def work() -> None:
            from rstools.fsutil import UnsafeFileError
            from rstools.mapdata import usage
            from rstools.statspack.loadings import crs_table
            try:
                found, year = usage.read(path)
                tips = usage.by_tiploc(found, crs_table())
                usage.save(tips, year, path, where)
                self.q.put(("usage", (tips, year, usage.summary(tips, found, year)), ""))
            except (usage.UsageError, UnsafeFileError) as exc:
                self.q.put(("usage", None, str(exc)))
            except OSError as exc:            # (a file problem in plain words, never '[Errno 13] ...')
                self.q.put(("usage", None, workers.problem(exc, "The station usage file could not be read")))
            except Exception as exc:          # noqa: BLE001 - shown, and in the error log
                from rstools import errorlog
                self.q.put(("usage", None, errorlog.describe(exc)))
        workers.start(work)

    def _usage_in(self, value, error: str) -> None:
        if error or value is None:
            self.tell("The station usage could not be added.", error or "The station usage could not be read.")
            return
        tips, year, words = value
        if self.network is not None:
            self.network.usage, self.network.usage_year = tips, year
            self.network._draw()
        self.status.setText(words)

    # ------------------------------------------------------------------------------------------- delays
    def _ask_delays(self) -> None:
        paths, _f = QFileDialog.getOpenFileNames(self, "Choose Network Rail's delay files", "",
                                                 dialog_filter("delay_files"))
        if paths:
            self.show_delays([os.path.normpath(p) for p in paths])

    def show_delays(self, paths: Sequence[str]) -> None:
        """Network Rail's delay attribution files read in a helper thread (only totals are kept), then drawn on
        the network: every operator, all day, until another choice is made (Delays shown)."""
        if self.delays_job.running:
            self.status.setText("The delay file is still being read: wait for it, or press Stop, then try again.")
            return
        self.show_network(True)
        q = self.delays_q
        q.reset()
        self.delays_job.begin(q, "Reading the delay files..." if len(paths) > 1 else "Reading the delay file...")
        failed = "The delay file could not be read"

        def work() -> None:
            from rstools.fsutil import UnsafeFileError
            from rstools.mapdata import delays
            try:
                found = delays.read(paths, stop=lambda: q.stopping,
                                    progress=lambda rows: q.put(("delays_rows", rows)))
                q.put(("delays", found, ""))
            except (delays.DelayFileError, UnsafeFileError) as exc:
                q.put(("delays", None, "" if q.stopping else str(exc)))
            except OSError as exc:            # (a file problem in plain words, never '[Errno 13] ...')
                q.put(("delays", None, workers.problem(exc, failed)))
            except (UnicodeError, ValueError):    # not text a delay file holds: said plainly, details logged
                from rstools import errorlog
                errorlog.write("Delay file not read: " + errorlog.format_exc())
                q.put(("delays", None, f"{failed}: it is not a CSV file (or a zip of them) as Network Rail "
                                       "publishes them."))
            except Exception as exc:          # noqa: BLE001 - shown, and in the error log
                from rstools import errorlog
                q.put(("delays", None, errorlog.describe(exc)))
        workers.start(work)

    def _delays_rows(self, rows: int) -> None:
        self.delays_job.step(f"Reading the delay file ({rows:,} rows so far)...")

    def _delays_in(self, found, error: str) -> None:
        stopped = self.delays_q.stopping
        self.delays_job.end()
        self.delays_q.reset()
        self.status.setText("")
        if stopped and found is None:
            self.status.setText("Stopped: no delays were shown.")
            return
        if error or found is None:
            self.tell("The delays could not be shown.", error or "The delay file could not be read.")
            return
        if not found.sections:
            self.status.setText("The delay file holds no delays (only cancellations, or no rows).")
            return
        self._delays, self._delay_hours, self._delay_ops = found, "day", None
        self._draw_delays()

    def _delays_menu(self, menu: QMenu) -> None:
        """Show > Data on the network > Delays shown: the hours and operators counted, and taking them off."""
        from rstools.mapdata.delays import HOUR_NAMES
        found = self._delays
        if found is None:
            return
        for key, name in HOUR_NAMES.items():
            act = menu.addAction(name)
            act.setCheckable(True)
            act.setChecked(self._delay_hours == key)
            act.triggered.connect(lambda _c=False, k=key: self._delay_choice(hours=k))
        menu.addSeparator()
        every = menu.addAction("Every operator")
        every.setCheckable(True)
        every.setChecked(self._delay_ops is None)
        every.triggered.connect(lambda _c=False: self._delay_choice(ops=()))
        from rstools.naming import plural
        from rstools.mapdata.delays import most
        for code, mins in most(found.operators, 15):
            act = menu.addAction(f"Operator {code or '(not given)'}: {plural(round(mins), 'minute')}")
            act.setCheckable(True)
            act.setChecked(self._delay_ops == (code,))
            act.triggered.connect(lambda _c=False, c=code: self._delay_choice(ops=(c,)))
        menu.addSeparator()
        menu.addAction("Take the delays off").triggered.connect(self.clear_delays)

    def _delay_choice(self, hours: Optional[str] = None, ops: Optional[tuple] = None) -> None:
        if hours is not None:
            self._delay_hours = hours
        if ops is not None:
            self._delay_ops = tuple(ops) or None
        self._draw_delays()

    def clear_delays(self) -> None:
        self._delays = None
        if self.network is not None:
            self.network.extra.pop("delays", None)
            self.network._draw()
        self.status.setText("")

    def _draw_delays(self) -> None:
        """The delays chosen placed along the rails in a helper thread (each way found once), then drawn."""
        net, found = self.network, self._delays
        if net is None or found is None:
            return
        from rstools.mapdata import delays
        hours, ops = delays.HOURS[self._delay_hours], self._delay_ops
        self._loading_set("delays", "Placing the delays on the network")
        asked = self._delays_asked = self._delays_asked + 1

        def place() -> None:
            from rstools.mapdata.stretches import Placer
            try:
                plan_net = net.net
                if self._placer is None or self._placer[0] is not plan_net:
                    self._placer = (plan_net, Placer(plan_net))
                got, lost = delays.stretches(found, self._placer[1], hours, ops)
                self.q.put(("delays_drawn", (asked, found, got, lost), ""))
            except Exception as exc:          # noqa: BLE001 - shown, and in the error log
                from rstools import errorlog
                self.q.put(("delays_drawn", None, errorlog.describe(exc)))
        net.when_made(lambda: workers.start(place))

    def _delays_drawn_in(self, value, error: str) -> None:
        if value is None or error:
            self._loading_end("delays")
            self.status.setText("The delays could not be placed: " + (error.splitlines() or ["failed"])[0])
            return
        asked, found, got, lost = value
        if asked != self._delays_asked or found is not self._delays:
            return                                       # (another choice since: its own placing follows)
        self._loading_end("delays")
        net = self.network
        if net is None:
            return
        from rstools.mapdata.delays import HOUR_NAMES, summary
        net.extra["delays"] = got
        net._draw()
        which = HOUR_NAMES[self._delay_hours].lower() if self._delay_hours != "day" else "all day"
        ops = f", operator {', '.join(self._delay_ops)}" if self._delay_ops else ""
        self.status.setText(summary(found, got, lost) + f" Shown: {which}{ops} (Show > Data on the network > "
                            "Delays shown).")

    # ------------------------------------------------------------------------------------------- layers
    def _fetch_layer(self, name: str, fetch: Callable[[Callable[[], bool]], Any], then: Callable[[Any], None],
                     failed: Optional[Callable[[str], None]] = None) -> None:
        """A layer's data had in a helper thread of its own first (`fetch(stop)`: from the web, or Live's kept days
        read), never inside the placing (which holds the placer's lock), then `then(data)` on the window's thread
        to place it. Asking again, taking the layer off or closing the page stops it; a failure is said in its own
        words (`failed(words)`, else on the status line)."""
        asked = self._layer_asked[name] = self._layer_asked.get(name, 0) + 1
        closing = self._warm_stop

        def stop() -> bool:
            return self._layer_asked.get(name) != asked or closing.is_set()

        def work() -> None:
            try:
                got = fetch(stop)
            except Exception as exc:          # noqa: BLE001 - shown (a web service's own words), else logged
                self.q.put(("layer_data", (name, asked, None, then, failed), workers.problem(exc)))
            else:
                self.q.put(("layer_data", (name, asked, got, then, failed), ""))
        workers.start(work)

    def _layer_data_in(self, value, error: str) -> None:
        name, asked, got, then, failed = value
        if asked != self._layer_asked.get(name):
            return                                       # (asked again, or taken off, meanwhile)
        if error or got is None:
            self._loading_end(name)
            if failed is not None:
                failed(error)
            else:
                self.status.setText(f"The {LOAD_NAMES.get(name, name)} could not be shown: "
                                    + (error.splitlines() or ["failed"])[0])
            return
        then(got)

    def _place_layer(self, name: str, make: Callable[[Any], Tuple[list, str]]) -> None:
        """A layer's stretches placed along the rails in a helper thread (`make(placer)` -> (stretches, status
        words)), then drawn as net.extra[name]; a placing asked for since replaces it."""
        net = self.network
        if net is None:
            self._loading_end(name)
            return
        asked = self._layer_asked[name] = self._layer_asked.get(name, 0) + 1

        def place() -> None:
            from rstools.mapdata.stretches import Placer
            try:
                with self._placer_lock:
                    plan_net = net.net
                    if self._placer is None or self._placer[0] is not plan_net:
                        self._placer = (plan_net, Placer(plan_net))
                    got, words = make(self._placer[1])
                self.q.put(("layer", (name, asked, got, words), ""))
            except Exception as exc:          # noqa: BLE001 - shown, and in the error log
                self.q.put(("layer", (name, asked, None, ""), workers.problem(exc)))
        net.when_made(lambda: workers.start(place))

    def _layer_in(self, value, error: str) -> None:
        name, asked, got, words = value
        if asked != self._layer_asked.get(name):
            return
        self._loading_end(name)
        net = self.network
        if got is None or error:
            self.status.setText(f"The {LOAD_NAMES.get(name, name)} could not be placed: "
                                + (error.splitlines() or ["failed"])[0])
            return
        if net is not None:
            net.extra[name] = got
            net._draw()
        self.status.setText(words)

    def _ask_works(self, from_file: bool) -> None:
        from rstools.livefeed import account
        if not from_file and account.kb_url("incidents") and account.kb_key("incidents"):
            self.show_works()
            return
        if not from_file:                                # (said, not asked: the file is chosen from its own item)
            self.tell("To fetch the engineering works, add the incidents address and key in Settings > Accounts and "
                      "keys. An incidents XML saved from the Rail Data Marketplace can be shown instead: Show > Data "
                      "on the network > Show engineering works from a saved file...")
            return
        path, _f = QFileDialog.getOpenFileName(self, "Choose National Rail's incidents XML", "",
                                               dialog_filter("incidents"))
        if path:
            self.show_works(os.path.normpath(path))

    def show_works(self, path: str = "") -> None:
        """National Rail's incidents (fetched with the planner's key, or a saved copy) read in a helper thread, then
        placed on the network by their 'between X and Y'."""
        self.show_network(True)
        self._loading_set("works", "Reading the engineering works" if path else "Fetching the engineering works")
        self.status.setText("")

        def work() -> None:
            from rstools.livefeed import account
            from rstools.mapdata import works
            try:
                data = works.read_file(path) if path else works.fetch(account.kb_url("incidents"),
                                                                      account.kb_key("incidents"))
                self.q.put(("works", works.parse(data, os.path.basename(path) or "incidents"), ""))
            except works.WorksError as exc:
                self.q.put(("works", None, str(exc)))
            except OSError as exc:            # (a file problem in plain words; a fetch says it was one)
                self.q.put(("works", None, workers.problem(exc, "The incidents file could not be read" if path
                                                           else "National Rail's incidents could not be fetched")))
            except Exception as exc:          # noqa: BLE001 - shown, and in the error log
                from rstools import errorlog
                self.q.put(("works", None, errorlog.describe(exc)))
        workers.start(work)

    def _works_in(self, found, error: str) -> None:
        if error or found is None:
            self._loading_end("works")
            self.tell("The engineering works could not be shown.", error or "The incidents could not be read.")
            return
        self._works = found
        self._loading_set("works", "Placing the engineering works on the network")

        def make(placer) -> Tuple[list, str]:
            from rstools.mapdata import possessions, works
            if self._works_find is None or self._works_find[0] is not placer:
                self._works_find = (placer, possessions.end_finder(self._placer[0]))
            got, lost = works.stretches(found, placer, self._works_find[1])
            return got, works.summary(got, lost, found)
        self._place_layer("works", make)

    def clear_works(self) -> None:
        self.clear_layer("works")

    def show_floods(self, opener: Optional[Callable] = None) -> None:
        """The Environment Agency's flood warnings fetched in a helper thread (`opener`: the tests' stand-in for
        the web), then those near the railway drawn as discs."""
        self.show_network(True)
        self._loading_set("floods", "Fetching the flood warnings")
        self.status.setText("")

        def fetch(stop: Callable[[], bool]):
            from rstools.mapdata import floods
            return floods.fetch(opener, stop=stop)
        self._fetch_layer("floods", fetch, lambda value: self._floods_in(value, ""), self._floods_failed)

    def _floods_failed(self, error: str) -> None:
        self.tell("The flood warnings could not be shown.", error or "The flood warnings could not be read.")

    def _floods_in(self, value, error: str) -> None:
        if error or value is None:
            self._loading_end("floods")
            self._floods_failed(error)
            return
        found, centres = value
        self._loading_set("floods", "Placing the flood warnings")

        def make(placer) -> Tuple[list, str]:
            from rstools.mapdata import floods
            got, unknown = floods.stretches(found, centres, placer)
            return got, floods.summary(found, got, unknown)
        self._place_layer("floods", make)

    def clear_floods(self) -> None:
        self.clear_layer("floods")

    def _ask_tpr(self) -> None:
        xml = self.xml.text().strip()
        if not os.path.isfile(xml):
            self.tell("Choose the Attune XML first: its trains are checked against the rules.")
            return
        paths, _f = QFileDialog.getOpenFileNames(self, "Choose the route Timetable Planning Rules PDFs", "",
                                                 dialog_filter("tpr"))
        if paths:
            self.check_tpr(xml, [os.path.normpath(p) for p in paths])

    def check_tpr(self, xml: str, pdfs: Sequence[str]) -> None:
        """The trains checked against the TPRs (rstools.timetable.tprcheck, as Timing Tools' task) in a helper
        thread, the breaches then marked on the network."""
        self.status.setText("Checking the trains against the Timetable Planning Rules...")

        def work() -> None:
            from rstools.timetable.tprcheck import TPRCheckError, check
            try:
                self.q.put(("tpr", check(xml, pdfs), ""))
            except TPRCheckError as exc:
                self.q.put(("tpr", None, str(exc)))
            except Exception as exc:          # noqa: BLE001 - shown, and in the error log
                from rstools import errorlog
                self.q.put(("tpr", None, errorlog.describe(exc)))
        workers.start(work)

    def _tpr_in(self, value, error: str) -> None:
        if error or value is None:
            self.tell(error or "The Timetable Planning Rules could not be checked.")
            return
        from rstools.naming import plural
        from rstools.timetable.tprcheck import on_map
        self.show_network(True)
        net = self.network
        if net is None:
            return

        def mark() -> None:
            net.breaches = on_map(value, net.net.places)
            net._draw()
        net.when_made(mark)
        heads = sum(1 for b in value.breaches if b.kind == "Headway")
        self.status.setText(f"Timetable Planning Rules: {plural(heads, 'headway')} closer than the rules and "
                            f"{plural(len(value.breaches) - heads, 'leg')} faster than BPLAN, at "
                            f"{plural(len(self.network.breaches), 'place')} (red). Timing Tools' task saves them "
                            "all as a report.")

    def _add_appendix(self) -> None:
        paths, _f = QFileDialog.getOpenFileNames(self, "Choose Network Rail Sectional Appendix PDFs", "",
                                                 dialog_filter("appendix"))
        if paths:
            self.add_appendix([os.path.normpath(p) for p in paths])

    def add_appendix(self, pdfs: Sequence[str]) -> None:
        """Read Sectional Appendix PDFs for the network view's place details (rstools.network.appendix), with
        progress and Stop; what is read stays in the settings folder on this PC."""
        from rstools.network.appendix import add_books
        self._maps_work("appendix", "Reading the Sectional Appendix (about half a minute a book)...",
                        lambda progress, stop: add_books(pdfs, progress, stop))

    def _forget_appendix(self) -> None:
        if QMessageBox.question(self, TITLE, "Forget the line speeds and signalling read from Sectional Appendix "
                                             "PDFs? The PDFs themselves are not changed.") == \
                QMessageBox.StandardButton.Yes:
            from rstools.network.appendix import forget
            try:
                forget()
            except OSError as exc:
                self.tell(f"The Sectional Appendix's details could not be removed: {exc.strerror or exc}")
                return
            self._appendix_cache = None
            self._fill_maps_menu()
            self.status.setText("The line speeds and signalling read from the Sectional Appendix are forgotten.")

    def _add_pdfs(self) -> None:
        paths, _f = QFileDialog.getOpenFileNames(self, "Choose track diagram or Timetable Planning Rules PDFs", "",
                                                 dialog_filter("pdf"))
        if paths:
            self._import([os.path.normpath(p) for p in paths])

    def _import(self, pdfs: Sequence[str]) -> None:
        self.status.setText(f"Reading {', '.join(os.path.basename(p) for p in pdfs)} (once; only the track layout or "
                            "the lengths are kept)...")

        def work() -> None:
            from rstools.trackmap.engine import add_pdf
            from rstools.trackmap.pdfmap import TrackMapError, outdated_maps
            done, errors = [], []
            for p in pdfs:
                try:
                    done.append(add_pdf(p))
                except TrackMapError as exc:
                    errors.append(str(exc))
                except Exception as exc:      # noqa: BLE001 - shown, and in the error log
                    from rstools import errorlog
                    errors.append(errorlog.describe(exc))
            self.q.put(("added", (done, errors, [n for n, _s in outdated_maps()]), ""))
        workers.start(work)

    def _added_in(self, value, error: str) -> None:
        done, errors, self._outdated = value
        self._fill_notes()
        said = "Added: " + "; ".join(done) + "." if done else "Nothing was added."
        if errors:                                       # (what could not be added, after what was)
            said += " " + " ".join(e.strip().rstrip(".") + "." for e in errors)
        self.status.setText(said, warn=bool(errors))
        self._said_warn = bool(errors)
        if done and self.place.currentText().strip():
            self._said_before_view = self.status.text().rstrip(".") + "."
            self.show_place()

    def _coverage(self) -> None:
        xml = self.xml.text().strip()
        if not os.path.isfile(xml):
            self.tell("Choose the Attune XML first: the places its units stand at are checked.")
            return
        self.status.setText("Checking every place units stand at against the track maps...")
        day_name, folder = self._day_name(), self.save_folder()

        def work() -> None:
            from rstools.trackmap.engine import ALL_MAPS, coverage, save_coverage
            from rstools.trackmap.pdfmap import TrackMapError
            from rstools.trackmap.session import day_of
            try:
                d = day_of(xml, day_name)
                rows = coverage(xml, d, ALL_MAPS)
                self.q.put(("coverage", (save_coverage(rows, folder, d), rows), ""))
            except TrackMapError as exc:
                self.q.put(("coverage", None, str(exc)))
            except Exception as exc:          # noqa: BLE001 - shown, and in the error log
                from rstools import errorlog
                self.q.put(("coverage", None, errorlog.describe(exc)))
        workers.start(work)

    def _coverage_in(self, value, error: str) -> None:
        if error:
            self.tell(error)
            return
        from rstools.trackmap.follow import coverage_summary
        path, rows = value
        text, lines = coverage_summary(rows, path)
        self.info.setPlainText("".join(t for t, _tag in lines) if lines and isinstance(lines[0], tuple)
                               else "\n".join(str(x) for x in lines))
        self.window_.open_outputs([path])
        self.say_saved(path, text)

    def _fill_notes(self) -> None:
        """The line under the files: maps an older version read, and maps to fix (session.fix_notes)."""
        from rstools.trackmap.session import fix_notes
        notes = []
        if self._outdated:
            notes.append("Read by an older version, so some track may be missing. Drop these PDFs again: "
                         + ", ".join(self._outdated))
        try:
            notes += fix_notes()
        except OSError:
            pass
        self.old_note.setText("\n".join(notes))
        self.old_note.setVisible(bool(notes))

    def _check_outdated(self) -> None:
        """Kept maps read by an older version (which missed track on some pages): the user is asked whether to read
        them again from their PDF where it still is (it can take a while), else to drop it again."""
        def work() -> None:
            try:
                from rstools.trackmap.engine import can_refresh
                from rstools.trackmap.pdfmap import outdated_maps
                self.q.put(("outdated_ask", ([n for n, _s in can_refresh()], [n for n, _s in outdated_maps()]), ""))
            except Exception as exc:          # noqa: BLE001 - never stops the window; in the error log
                from rstools import errorlog
                errorlog.describe(exc)
        workers.start(work)

    def _outdated_ask(self, value, error: str) -> None:
        again, self._outdated = value
        self._fill_notes()
        if again and QMessageBox.question(
                self, TITLE, "Read again from its PDF each track map an older version of the app read (it may miss "
                             "some track)? It can take a few minutes.\n\n" + "\n".join(again)) == \
                QMessageBox.StandardButton.Yes:
            from rstools.trackmap.engine import refresh_outdated
            self._maps_work("outdated", "Reading the older track maps again from their PDFs...",
                            lambda progress, stop: refresh_outdated(again, progress=progress, stop=stop))

    def _maps_work(self, kind: str, start: str, job) -> None:
        if _UPKEEP["busy"]:
            self.status.setText("Another track map job is still running: wait for it to finish, then try again.")
            return
        token = _UPKEEP["busy"] = object()      # (this job's: a page closed mid-job, the job still lets it go)
        self._maps_token = token
        q = self.maps_q
        q.reset()
        self.job.begin(q, start)

        def progress(fraction: float, msg: str) -> None:
            # ('maps_progress' is not one of the messages that end a stopped job where it is: a book under way is
            # always finished, and the job itself asks stop() between books)
            q.put(("maps_progress", (fraction, msg), ""))

        def work() -> None:
            from rstools.trackmap.trim import TrimStopped
            try:
                q.put(("done", (kind, job(progress, lambda: q.stopping)), ""))
            except TrimStopped:
                q.put(("done", (kind, None), ""))
            except Exception as exc:          # noqa: BLE001 - shown, and in the error log
                from rstools import errorlog
                q.put(("done", (kind, None), errorlog.describe(exc)))
            finally:
                if _UPKEEP["busy"] is token:  # (the page may have gone, so its 'done' is never handled)
                    _UPKEEP["busy"] = False
        workers.start(work)

    def _maps_stopped(self, *_saved) -> None:
        """A Maps job stopped just as it saved a map (fsutil's before_save): it ends there, the rest kept."""
        self._maps_end()
        self.status.setText(_stopped_text(True).strip())

    def _maps_end(self) -> bool:
        """A Maps job has ended: the other maps may start one again. True if Stop was pressed during it."""
        if _UPKEEP["busy"] is self._maps_token:
            _UPKEEP["busy"] = False
        stopped = self.maps_q.stopping
        self.job.end()
        self.maps_q.reset()
        return stopped

    def _maps_progress(self, value, error: str) -> None:
        fraction, msg = value
        self.job.fraction(fraction)
        self.status.setText(f"{msg} ({fraction:.0%})" if msg else f"{fraction:.0%}")

    def _ask_regenerate(self) -> None:
        from rstools.naming import plural
        from rstools.trackmap.pdfmap import stored_maps
        maps = stored_maps()
        if not maps:
            self.tell("There are no track maps to read again yet: drop track diagram PDFs on the map, or use Maps > "
                      "Add PDFs...")
            return
        if QMessageBox.question(self, TITLE, f"Read {plural(len(maps), 'track map')} again from their PDFs, and the "
                                             "XMLs afresh? It can take a few minutes; the window can be used meanwhile."
                                             "\n\nA map whose PDF has moved is kept as it is (drop the PDF again to "
                                             "read it).") == QMessageBox.StandardButton.Yes:
            from rstools.trackmap.engine import regenerate_maps
            self._maps_work("regenerated", "Reading the track maps again...",
                            lambda progress, stop: regenerate_maps(progress, stop))

    def _ask_trim(self) -> None:
        xml = self.xml.text().strip()
        if not os.path.isfile(xml):
            self.tell("Choose the Attune XML first: the maps are trimmed to the pages its trains use.")
            return
        vpt = [self._vpt] if self._vpt else []
        from rstools.trackmap.trim import plan_trim
        self._maps_work("trim_plan", "Finding the pages the trains use...",
                        lambda progress, stop: plan_trim(xml, vpt, progress, stop))

    def _untrim(self) -> None:
        if QMessageBox.question(self, TITLE, "Bring back every page of the trimmed track maps, reading their PDFs "
                                             "again? It can take a few minutes.") != QMessageBox.StandardButton.Yes:
            return
        from rstools.trackmap.trim import untrim_all
        self._maps_work("untrimmed", "Reading the trimmed track maps again...",
                        lambda progress, stop: untrim_all(progress, stop))

    def _maps_done(self, value, error: str) -> None:
        from rstools.naming import plural
        stopped = self._maps_end()
        kind, result = value
        if result is None and not error:                # plan_trim stopped: nothing changed
            self.status.setText("Stopped: nothing was changed.")
            return
        if error:
            self.tell(error)
            return
        if kind == "trim_plan":
            plan = result
            drop = plan.pages - plan.kept
            if drop <= 0:
                self.status.setText("Every page of the track maps is in use: nothing to trim.")
                return
            question = (f"Keep {plural(plan.kept, 'page')} of {plan.pages} (those the XML's trains use, and the next "
                        f"page each way) and drop {drop} from the kept track maps"
                        + (f" (including {plural(plan.copies, 'copy', 'copies')} of pages another book also draws)"
                           if plan.copies else "")
                        + "?\n\nA place another timetable uses may then not be found: Trim maps > Include all pages "
                          "again... brings every page back from the PDFs.")
            if QMessageBox.question(self, TITLE, question) == QMessageBox.StandardButton.Yes:
                from rstools.trackmap.trim import apply_trim
                self._maps_work("trimmed", "Trimming the track maps...", lambda _p, _s: apply_trim(plan))
            else:
                self.status.setText("Nothing was trimmed: every page is kept.")
            return
        if kind == "outdated":
            done, self._outdated = result
            self._fill_notes()
            self.status.setText(_stopped_text(stopped) + (f"{plural(len(done), 'track map')} read again." if done
                                                         else "No track map was read again."))
            if done and self.view is not None:
                self.show_place()
            return
        if kind == "appendix":
            done, problems = result
            self._appendix_cache = None
            self._fill_maps_menu()
            self.status.setText(_stopped_text(stopped) + (("Read: " + "; ".join(done) + ". Right-click a place on "
                                                           "the network for its Details...") if done
                                                          else "No Sectional Appendix was read."))
            if problems:
                self._add_problems(problems)
            return
        if kind == "trimmed":
            self.status.setText(("Trimmed: " + "; ".join(result)) if result else "Nothing was trimmed.")
        elif kind == "untrimmed":
            done, problems = result
            self.status.setText(_stopped_text(stopped) + f"{plural(len(done), 'track map')} read again with all "
                                                         "their pages.")
            if problems:
                self._add_problems(problems)
        elif kind == "regenerated":
            done, missing, failed = result
            from rstools.trackmap.pdfmap import outdated_maps
            self._outdated = [n for n, _s in outdated_maps()]
            self._fill_notes()
            self.status.setText(_stopped_text(stopped) + f"{plural(len(done), 'track map')} read again.")
            if missing or failed:
                self._add_problems(([f"Kept as they were, as their PDF is no longer where it was (drop it again to "
                                     f"read it): {', '.join(missing)}"] if missing else [])
                                   + ([f"These could not be read again (see the error log): {', '.join(failed)}"]
                                      if failed else []))
        if self.view is not None:
            self._said_before_view = self.status.text().rstrip(".") + "."
            self._said_warn = self.status.warn
            self.show_place()

    def _add_problems(self, problems: Sequence[str]) -> None:
        """What a maps job could not do, said after what it did, in the warning colour."""
        said = self.status.text().rstrip()
        said = (said if said.endswith((".", ":")) else said + ".") if said else ""
        self.status.setText(" ".join([said] * bool(said) + [p.strip().rstrip(".") + "." for p in problems]),
                            warn=True)

    # ================================================================================================ files
    def take_files(self, paths: Sequence[str], target=None) -> None:
        """Files given to the map: an Attune XML is shown, a VPT gives the running lines, PDFs are added (a
        Sectional Appendix to the network's place details, by its name)."""
        from rstools.network.appendix import looks_like_appendix
        xmls = [p for p in paths if p.lower().endswith(".xml")]
        vpts = [p for p in paths if p.lower().endswith(".vpt")]
        pdfs = [p for p in paths if p.lower().endswith(".pdf")]
        appendices = [p for p in pdfs if looks_like_appendix(p)]
        other = [os.path.basename(p) for p in paths if p not in xmls and p not in vpts and p not in pdfs]
        if xmls:
            self.xml.setText(xmls[-1])
        if vpts:
            self._set_vpt(vpts[-1], by_hand=True)
        if appendices:
            self.add_appendix(appendices)
        if [p for p in pdfs if p not in appendices]:
            self._import([p for p in pdfs if p not in appendices])
        if other:
            self.tell("Only track diagram or Timetable Planning Rules PDFs, the Attune XML and its VPT can be used "
                      "here, not: " + ", ".join(other))

    def dragEnterEvent(self, event) -> None:    # noqa: N802
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dragMoveEvent(self, event) -> None:    # noqa: N802
        self.dragEnterEvent(event)                     # (each move is answered too: a real drag asks again)

    def dropEvent(self, event) -> None:    # noqa: N802
        paths = [os.path.normpath(u.toLocalFile()) for u in event.mimeData().urls() if u.isLocalFile()]
        if paths:
            self._files_dropped(paths)
            event.acceptProposedAction()

    def _files_dropped(self, paths: Sequence[str]) -> None:
        """Files dropped on the page, the track map or the network: copied to Imported files (when kept), then
        used."""
        from tpt_qt.widgets import keep
        keep(paths)
        self.take_files(paths)

    # ================================================================================================ export and print
    # ================================================================================================ moving
    def state(self) -> Dict[str, Any]:
        """What the map shows, to show it again elsewhere (move_to_main): files, day, place, page, time and view."""
        page = None
        if self.view is not None:
            page = (self.view.map_name, self.view.page.index)
        return {"xml": self.xml.text().strip(), "vpt": self._vpt, "vpt_by_hand": self._vpt_by_hand,
                "day": self.day.currentIndex(), "day_chosen": self._day_chosen, "mode": self.mode.currentText(),
                "place": self.place.currentText().strip(), "page": page, "t": self.t,
                "view": (self.map.scale_, self.map.dx, self.map.dy) if self.view is not None else None}

    def apply_state(self, st: Dict[str, Any]) -> None:
        """Show what state() gave: the XML is read again and the place shown on the same page, time and view."""
        if self.playing:
            self.toggle_play()
        if self.following is not None:
            self.stop_following()
        self.show_network(False)
        self._restore = {"page": st.get("page"), "view": st.get("view")}
        self._set_vpt(st.get("vpt", ""), by_hand=bool(st.get("vpt_by_hand")), read=False)
        self.day.setCurrentIndex(int(st.get("day", self.day.currentIndex())))
        self._day_chosen = bool(st.get("day_chosen"))
        self.mode.setCurrentText(st.get("mode", style.DAY_MODE))
        self._controls_state()                          # (overnight: one picture)
        self.t = playclock.clamp(int(st.get("t", self.t)))
        self._quiet = True
        try:
            self.slider.setValue(self.t)
        finally:
            self._quiet = False
        self.place.setCurrentText(st.get("place", ""))
        self.xml.blockSignals(True)
        self.xml.setText(st.get("xml", ""))
        self.xml.blockSignals(False)
        self._read_places(then_show=True)

    def move_to_main(self) -> None:
        """This map in the main window's map page (same place, page, time and zoom), and this window closed."""
        st = self.state()
        page = open_view(self.window_)
        if isinstance(page, MapPage):
            page.apply_state(st)
        self.window_.raise_()
        self.window_.activateWindow()
        holder = self.window()
        if holder is not self.window_:
            holder.close()

    def picture(self) -> QImage:
        """The map as shown: the network when it is shown, else the track diagram page, without what sits over it
        (the overview corner and zoom buttons, the hover card)."""
        if self.network_shown():
            quick, over = self.network.quick, (self.network.corner, self.network.card)
        else:
            quick, over = self.quick, (self.minimap, self.card)
        shown = [item for item in over if item.isVisible()]
        for item in shown:
            item.setVisible(False)
        try:
            from tpt_qt.trackmap import scene
            return scene.grab_scene(quick)
        finally:
            for item in shown:
                item.setVisible(True)

    def _paint_page(self, painter: QPainter, image: QImage) -> None:
        """A PDF or printed page: the map's title (place, day and time) at the top, the map under it, centred."""
        target = painter.viewport()
        font = painter.font()
        font.setPointSizeF(12)
        painter.setFont(font)
        line = painter.fontMetrics().height()
        title = QRectF(0, 0, target.width(), line * 1.5)
        painter.drawText(title, int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter),
                         self.title_text().replace(" – ", ", "))
        room = target.size()
        room.setHeight(max(1, int(target.height() - title.height())))
        size = image.size().scaled(room, Qt.AspectRatioMode.KeepAspectRatio)
        painter.drawImage(QRectF((target.width() - size.width()) / 2, title.height(), size.width(), size.height()),
                          image)

    def default_stem(self) -> str:
        """The map's name for a file: its title with the time written without its colon (08:30 as 0830)."""
        return self.title_text(for_file=True)

    def title_text(self, for_file: bool = False) -> str:
        """What the map shows: the place (or the network), the day and the time, as a printed page is headed."""
        from rstools.trackmap.engine import clock
        when = clock(self.t).replace(":", "") if for_file else clock(self.t)
        if self.network_shown():
            return f"Network – {DAY_NAMES[self.day.currentIndex()][:3]} {when}"
        v = self.view
        if v is None:
            return "Track map"
        return f"Track map – {v.place} – {DAY_NAMES[v.day][:3]} {'night' if v.night else when}"

    def export(self) -> Optional[str]:
        """The map as shown, saved as a PNG picture or a PDF page in the output folder (never over a file there)."""
        from rstools.fsutil import output_folder, unique_stem
        if self.view is None and not self.network_shown():
            self.tell("Show a place or the network first, then export it.")
            return None
        folder = output_folder(self.save_folder())
        start = os.path.join(folder, unique_stem(folder, self.default_stem(), (".png",)) + ".png")
        path, _chosen = QFileDialog.getSaveFileName(self, "Export the map", start, "PNG picture (*.png);;PDF (*.pdf)")
        if not path:
            return None
        from rstools.fsutil import NETWORK_REFUSED, is_network_path
        if is_network_path(path):
            self.tell(NETWORK_REFUSED)
            return None
        try:
            return self.save_picture(path)
        except OSError as exc:
            from rstools import errorlog
            errorlog.note_once("Map export", exc)
            self.tell(errorlog.file_problem(exc) or "The map could not be saved there. Check the folder can be "
                      "written to, then try again.")
            return None

    def save_picture(self, path: str) -> Optional[str]:
        from rstools.fsutil import atomic_new_path, unique_stem
        folder, name = os.path.split(path)
        stem, ext = os.path.splitext(name)
        ext = ext.lower() if ext.lower() in (".png", ".pdf") else ".png"
        final = os.path.join(folder, unique_stem(folder, stem, (ext,)) + ext)
        image = self.picture()
        if image.isNull():
            self.tell("The map could not be drawn to save it. Try again in a moment.")
            return None
        with atomic_new_path(final) as tmp:
            if ext == ".pdf":
                from PySide6.QtGui import QPageSize, QPdfWriter
                writer = QPdfWriter(tmp)
                writer.setPageSize(QPageSize(QPageSize.PageSizeId.A4))
                writer.setPageOrientation(writer.pageLayout().orientation().Landscape)
                painter = QPainter(writer)
                if not painter.isActive():                 # (the PDF could not be started: nothing is saved)
                    raise OSError(f"The PDF could not be saved: {final}")
                self._paint_page(painter, image)
                painter.end()
            elif not image.save(str(tmp), "PNG"):  # type: ignore[call-overload]  # (its stub says bytes)
                raise OSError(f"The picture could not be saved: {final}")
        self.window_.open_outputs([final])
        self.say_saved(final, f"Saved: {final}")
        return final

    def print_map(self) -> None:
        if self.view is None and not self.network_shown():
            self.tell("Show a place or the network first, then print it.")
            return
        from PySide6.QtPrintSupport import QPrintDialog, QPrinter
        printer = QPrinter(QPrinter.PrinterMode.HighResolution)
        from PySide6.QtGui import QPageLayout
        printer.setPageOrientation(QPageLayout.Orientation.Landscape)      # (as the PDF is)
        if QPrintDialog(printer, self).exec():
            image = self.picture()
            if image.isNull():
                self.tell("The map could not be drawn to print it. Try again in a moment.")
                return
            painter = QPainter(printer)
            self._paint_page(painter, image)
            painter.end()

    def _graphics_failed(self, _error, message: str) -> None:
        """Direct3D 11 could not draw the map (a broken driver, or no GPU): the map is drawn by Qt's software renderer
        from the next start, said once, and the cause kept in the error log."""
        from rstools import errorlog
        errorlog.write(f"Track map: the graphics card could not draw the map ({message}); Qt's software renderer is "
                       "used from the next start.")
        if software_renderer(True):
            self.tell("The graphics card could not draw the map, so it will be drawn without it from the next start "
                      "(a little slower). The cause is in the error log.")

    def hideEvent(self, event) -> None:    # noqa: N802
        super().hideEvent(event)
        if self._started and not self.in_window:
            self._rest_timer.start()                     # (another tool shown, or the window minimised)

    def _rest(self) -> None:
        """No track map shown for a while: the network's larger data let go (rstools.network.release, about
        400 MB), read again when next needed. Not while Live is on, a train plays or a helper thread works."""
        from tpt_qt import workers
        from tpt_qt.widgets import alive
        def seen(w) -> bool:                             # (Qt counts a minimised window as visible)
            return w.isVisible() and not w.window().isMinimized()
        if seen(self) or any(alive(w) and seen(w) for w in _OPEN):
            return
        if (self.feed is not None and self.feed.on) or self.playing or workers.busy():
            self._rest_timer.start()                     # (tried again later)
            return
        if self.network is not None and not self.network.rest():
            self._rest_timer.start()
            return
        import gc

        from rstools import network as network_data
        network_data.release()
        gc.collect()
        self._rested = True

    def speed_check(self) -> None:
        """Help > Check map speed: the map shown plays, is moved and zoomed for a few seconds each, and a report of
        how it kept up on this PC is saved and opened (rstools.speedcheck)."""
        if self._speed is not None:
            return
        if not self.network_shown() and self.view is None:
            self.tell("Show a place or the network on the track map first, then check the map's speed again.")
            return
        from tpt_qt.trackmap import speedcheck
        self.status.setText(f"Checking the map's speed: it plays, moves and zooms by itself for about "
                            f"{len(speedcheck.PARTS) * speedcheck.SECONDS:.0f} seconds. Leave the mouse still until "
                            "it is done.")
        self._speed = speedcheck.SpeedCheck(self, self._speed_done)
        self._speed.start()

    def _speed_done(self, phases: list, graphics: Dict[str, str]) -> None:
        import datetime

        from cwn_compare import __version__
        from rstools import errorlog, speedcheck
        from rstools.branding import APP_NAME
        from rstools.fsutil import atomic_new_path, output_folder, unique_stem
        self._speed = None
        where = "the network" if self.network_shown() else f"the track map of {self.place.currentText() or 'a place'}"
        text = speedcheck.report(APP_NAME, __version__, datetime.datetime.now().strftime("%d/%m/%Y %H:%M"), where,
                                 graphics, phases)
        folder = output_folder(self.save_folder())
        path = os.path.join(folder, unique_stem(folder, "Map speed check", (".txt",)) + ".txt")
        try:
            with atomic_new_path(path) as tmp, open(tmp, "w", encoding="utf-8") as fh:
                fh.write(text)
        except OSError as exc:
            self.tell(errorlog.file_problem(exc) or save_failed("The speed check's report", folder))
            return
        self.window_.open_outputs([path], force=True)
        self.say_saved(path, f"Map speed check saved: {path}")

    def close_page(self) -> None:
        if self._speed is not None:
            self._speed.stop()
            self._speed = None
        if self.job.running:                     # a Maps job ends at its next book; the job lets the others
            self.maps_q.stop()                   # start theirs once it has (its 'done' comes to no one)
        if self.delays_job.running:
            self.delays_q.stop()
        self._warm_stop.set()
        self._rest_timer.stop()
        if self.feed is not None:
            self.feed.stop()
        self.playing = False
        self.play_timer.stop()
        self.map.stop(settle=False)
        if self.network is not None:
            self.network.map.stop(settle=False)
            self.network.closing()
        self.window_.save_app_settings()


def one_paragraph(text: str) -> str:
    """A message of several lines as one paragraph for the status line: a line that ends a sentence (or opens a
    list with ':') is followed by a space, a list's items by '; '."""
    out = ""
    for line in (s.strip() for s in text.splitlines()):
        if line:
            out = line if not out else f"{out} {line}" if out.endswith((".", ":", "?", ";", ",")) else f"{out}; {line}"
    return out


def map_others(shared: Sequence[str]) -> List[str]:
    """The other operators' files the map draws, out of the list every tool shares (rstools.trackmap.otherops)."""
    from rstools.trackmap.otherops import drawn_files
    return drawn_files(shared)


def save_failed(what: str, folder: str) -> str:
    """`what` (a report the map saves in the output folder) could not be saved there, in words: that folder is
    the output folder in Settings > General (Downloads when it is blank)."""
    return (f"{what} could not be saved in {folder}. Check that folder can be written to, or choose another as the "
            "output folder in Settings > General.")


def _keeps_up_down() -> tuple:
    """The controls that use Up and Down themselves: lists and tables, and boxes. (Left and Right always step the
    time: Qt's boxes leave those keys unused, and the slider is the time itself, a second a key.)"""
    from PySide6.QtWidgets import QAbstractItemView
    return (QAbstractItemView, QComboBox)


def _keeps_space() -> tuple:
    """The controls Space presses: buttons and tick boxes."""
    from PySide6.QtWidgets import QAbstractButton
    return (QAbstractButton,)


def _pass_key(key: Qt.Key, text: str, kinds: tuple) -> bool:
    """A page shortcut's key handed on to the focused control when it is one of these kinds (a box typed in counts
    as its box) and the control uses it; False when not, so the shortcut does its own thing."""
    from PySide6.QtGui import QKeyEvent
    from PySide6.QtWidgets import QApplication
    focus = QApplication.focusWidget()
    if isinstance(focus, QLineEdit) and isinstance(focus.parentWidget(), QComboBox):
        focus = focus.parentWidget()
    if not isinstance(focus, kinds):
        return False
    press = QKeyEvent(QKeyEvent.Type.KeyPress, key, Qt.KeyboardModifier.NoModifier, text)
    QApplication.sendEvent(focus, press)
    if not press.isAccepted():                   # (left unused, as a button in no group leaves the arrows)
        return False
    QApplication.sendEvent(focus, QKeyEvent(QKeyEvent.Type.KeyRelease, key, Qt.KeyboardModifier.NoModifier, text))
    return True


REST_AFTER_MS = 120_000          # how long no track map is shown before the network's larger data is let go


def _stopped_text(stopped: bool) -> str:
    return "Stopped: the maps not yet read are kept as they were. " if stopped else ""


def _font(px: int, bold: bool = False) -> QFont:
    font = QFont("Segoe UI")
    font.setPixelSize(max(px, 1))
    font.setBold(bold)
    return font


_METRICS: Dict[Tuple[int, bool], QFontMetricsF] = {}
_WIDTHS: Dict[Tuple[str, int], float] = {}
WIDTHS_KEPT = 20000                     # words measured, kept for the next frames (forgotten all at once past this)


def _metrics(px: int, bold: bool = False) -> QFontMetricsF:
    """The map's font metrics at a pixel size (made once for each size)."""
    got = _METRICS.get((px, bold))
    if got is None:
        got = _METRICS[(px, bold)] = QFontMetricsF(_font(px, bold))
    return got


def _advance(px: int, text: str) -> float:
    """How wide text is in the map's font at px (measured once, then remembered)."""
    got = _WIDTHS.get((text, px))
    if got is None:
        if len(_WIDTHS) >= WIDTHS_KEPT:
            _WIDTHS.clear()
        got = _WIDTHS[(text, px)] = _metrics(px).horizontalAdvance(text)
    return got


def _legible(size: float, k: float) -> bool:
    from rstools.trackmap.pdfmap import legible
    return legible(size, k)


def _point(x: float, y: float):
    from PySide6.QtCore import QPoint
    return QPoint(int(x), int(y))


_OPEN: List[QMainWindow] = []


class MapWindow(QMainWindow):
    """A track map in a window of its own (any number, side by side)."""

    def __init__(self, window) -> None:
        super().__init__()
        self.setWindowTitle(TITLE)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.page = MapPage(window, self, in_window=True)
        self.setCentralWidget(self.page)
        self.resize(1320, 860)

    def closeEvent(self, event) -> None:    # noqa: N802
        self.page.close_page()
        if self in _OPEN:
            _OPEN.remove(self)
        main = self.page.window_.made.get("trackmap")
        if isinstance(main, MapPage) and main._started and not main.isVisible():
            main._rest_timer.start()                     # (the last map shown closed: its data let go in a while)
        super().closeEvent(event)


def open_window(window, xml: str = "", place: str = "") -> MapWindow:
    win = MapWindow(window)
    _OPEN.append(win)
    if xml:
        win.page.xml.setText(xml)
        win.page.place.setCurrentText(place)
    win.show()
    return win


def open_view(window, xml: str = "") -> MapPage:
    """The track map page of the main window, shown (with this XML)."""
    window.show_tool("trackmap")
    page = window.page("trackmap")
    if xml and isinstance(page, MapPage):
        page.xml.setText(xml)
    return page                                   # type: ignore[return-value]


__all__ = ["MapPage", "MapWindow", "OverlayLayer", "open_view", "open_window"]


def _fill(box: QComboBox, items: List[str]) -> None:
    """A combo box's list made `items`, left as it is when it already holds them (a day change refilled 2,400
    trains' labels and stalled the window). The text typed in it is the caller's to set."""
    if [box.itemText(i) for i in range(box.count())] != items:
        box.clear()
        box.addItems(items)


def _narrow(box: QComboBox, chars: int) -> None:
    """A combo box as wide as `chars` characters, not its longest item (2,400 trains' labels, or a long page name,
    kept the window wider than many screens)."""
    box.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
    box.setMinimumContentsLength(chars)
