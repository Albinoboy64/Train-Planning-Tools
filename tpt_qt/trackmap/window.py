"""The track map in Qt: a place on its track diagram page, its units at the time shown, played through the day, drawn
by the GPU (tpt_qt.trackmap.scene, Qt Quick on Direct3D 11).

Everything the map shows comes from the backend: the XML's places and trains
(rstools.trackmap.session), the page and its scene at a time (engine.build, view.at), where labels go
(scene.place_labels), the side panel's rows (panel), following a train (route, follow), the colours and sizes
(style) and the play clock (playclock). The page is a tool page of the main window, and any number more open in
windows of their own (New window), side by side."""
from __future__ import annotations

import os
import threading
import time
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

from PySide6.QtCore import QEvent, QRectF, QStringListModel, Qt, QTimer
from PySide6.QtGui import (QAction, QColor, QFont, QIcon, QKeySequence, QShortcut,
                           QSurfaceFormat)
from PySide6.QtQuick import QQuickView
from PySide6.QtWidgets import (QComboBox, QCompleter, QFileDialog, QFrame, QGroupBox, QHBoxLayout, QHeaderView,
                               QLabel, QLineEdit, QMainWindow, QMenu, QPushButton, QSizePolicy, QSlider,
                               QSplitter, QTableWidget, QTabWidget, QTextBrowser, QToolTip,
                               QVBoxLayout, QWidget)

from rstools.filetypes import dialog_filter
from rstools.fsutil import look_again, there, waiting_for
from rstools.days import DAY_NAMES
from rstools.palette import rgb
from rstools.run_texts import settings_page_in
from rstools.trackmap import playclock, style
from tpt_qt import icons, workers
from tpt_qt.trackmap.renderer import SOFTWARE_FLAG, software_renderer, use_renderer  # noqa: F401 (as before)
from tpt_qt.trackmap.hud import HINT, RIGHT_CLICK, HoverCard, MapCorner
from tpt_qt.trackmap.opkey import MAX_LINES
from tpt_qt.trackmap.scene import MapView, OverlayLayer
from tpt_qt.widgets import JobControls, LoadingBar, NaturalItem
from tpt_qt.trackmap.common import (  # noqa: F401 (the parts' and the tests')
    TITLE, ABOUT, MSAA, PLAY_WATCH_MS, SETTLE_MS, ASK_AGAIN_MS, XML_SETTLE_MS, WARM_AFTER_MS, WARM_LATEST_MS, EDGE,
    LOAD_LOOK_MS, LOAD_GRACE, KEY_EVERY, LOAD_ORDER, LOAD_NAMES, LAYER_OFF, NET_STEPS, MOVE_TEXT, MOVE_TOLD, _UPKEEP,
    _ShortenedLabel,
    _StatusLine, one_paragraph, map_others, save_failed, _keeps_up_down, _keeps_space, _pass_key, REST_AFTER_MS,
    _stopped_text, _font, _METRICS, _WIDTHS, WIDTHS_KEPT, _metrics, _advance, _legible, _point, _fill, _narrow,
    _TwoRowBar, TimeBox, FollowLine, ShortWords, LEAST_MAP, SHORT_PAGE)
from tpt_qt.trackmap import unitdraw as _unitdraw
from tpt_qt.trackmap import liveview as _liveview
from tpt_qt.trackmap import netmenus as _netmenus
from tpt_qt.trackmap import playback as _playback
from tpt_qt.trackmap import datalayers as _datalayers
from tpt_qt.trackmap import mapfiles as _mapfiles
from tpt_qt.trackmap import export as _export

#                                     running: False, or the job's own token (only that job lets it go)


def _window_state(win: QWidget, how: str) -> None:
    """The window full screen, maximised or normal ('showFullScreen'...), asked of Qt through its queue, never called
    from Python: Windows resizes the window inside that call and the map's Qt Quick render thread then draws it at
    once, running the map's Python drawing code, which waits for Python's lock this thread would be holding (the
    window stopped for good when it left full screen)."""
    from PySide6.QtCore import QMetaObject
    QMetaObject.invokeMethod(win, how, Qt.ConnectionType.QueuedConnection)






class MapPage(QWidget):
    """The map with its controls, side panel and list. `window`: the main window (its settings and outputs).
    Most of its methods live in the parts beside this module (unitdraw, liveview, netmenus, playback, datalayers,
    mapfiles, export: stage 13 of the plan to 5.0), set on the class below; `self` there is this page."""

    # set first in the parts (each read with getattr until then)
    _run_hit: List[Tuple[Any, Any, Any]]
    _appendix_cache: Optional[Tuple[Any, Any]]
    _live_hid: List[QWidget]
    _stretch_from: str
    _stretch_win: Any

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
        self._out_of_sight = False                       # another tool is shown, or the window is minimised
        self._counts_at = 0.0                            # when the key's operators were last counted in Live
        self._brands: Tuple[Any, Dict[str, int]] = (None, {})   # (the plan's routes, and their GTR brands counted)
        self._choices: List[Any] = []
        self._pages: List[Tuple[Tuple[str, int], str]] = []
        self._ops: Dict[tuple, Optional[str]] = {}
        self._run_places: Any = None
        self._run_seen: Dict[int, Any] = {}
        self._ends: Dict[int, Any] = {}
        self._page_routes: Any = None
        self._req = self._places_req = self._others_req = self._poss_req = 0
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
        self._move_hint = False                 # the network's line says how to move the map (the first map shown)
        self._xml_missing = ""                  # a file typed in the XML box that is not there
        self._xml_bad = self._xml_why = ""      # ... or could not be read, and why
        self._turning: Optional[Tuple[int, int]] = None   # play is going on to this day, at this time (playback)
        self._turn_read = False                 # ... and that day's trains are in
        self._late: List[Any] = []              # the day before's trains still running after midnight (on the pages)
        self._run_days: List[int] = []          # the weekdays the plan has trains on (play goes on to the next)
        self._plan_read = ""                    # the XML whose trains are shown ('': none)
        self._sample_timed = ""                 # the sample plan the time was moved for (once: _sample_opened)
        self._net_words: Tuple[Any, List[str]] = (None, [])   # (a network, what Find offers on it)
        self._pages_for: Dict[str, bool] = {}   # a network place's name -> it has a track diagram page (found once)
        opts = window.opts
        self._vpt = opts.trackmap_vpt if isinstance(opts.trackmap_vpt, str) and there(opts.trackmap_vpt) \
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
                                                      "xml_report": self._xml_report_in,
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
        self.files_button.setChecked(not (xml and there(xml)))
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

    def showEvent(self, event) -> None:
        super().showEvent(event)
        self._rest_timer.stop()
        if self._out_of_sight:
            self._out_of_sight = False
            self._live_moved()                           # (Live trains placed again now, not at the next tick)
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
        elif xml and there(xml):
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
        self._build_controls(lay)
        self._build_status(lay)
        self._build_time_controls()
        self._build_show_menu()
        self._build_map_and_side(lay)
        self._build_action_bar(lay)
        self._build_shortcuts()
        for box, top_pad in ((lay, 4), (self._control_rows, 2)):
            self._tight[box] = (box.contentsMargins(), box.spacing(), top_pad)
        self._short = False
        self.setAcceptDrops(True)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._fit_height()

    def changeEvent(self, event) -> None:
        super().changeEvent(event)
        if event.type() == QEvent.Type.FontChange and hasattr(self, "_short"):
            self._fit_height()

    def _fit_height(self) -> None:
        """A short page (a small window, or a larger one with larger text) keeps its rows closer together, its title
        no larger than at normal text and the operators' key to one line, so its controls keep their height and the
        map has what is left."""
        from tpt_qt import theme
        short = self.height() < SHORT_PAGE * theme.text_scale()
        if short == self._short:
            return
        self._short = short
        for box, (pad, gap, top) in self._tight.items():
            low = min(pad.bottom(), top)
            box.setContentsMargins(pad.left(), top if short else pad.top(), pad.right(), low if short else pad.bottom())
            box.setSpacing(4 if short else gap)
        self.title_label.setProperty("short", short)
        self.title_label.style().polish(self.title_label)
        self.key.set_lines(1 if short else MAX_LINES)
        self.status.set_short(short)
        self.loading.set_brief(short)

    def _build_controls(self, lay: QVBoxLayout) -> None:
        """The box at the top: the plan's files, the place, page, day and mode, and the bar's buttons."""
        from tpt_qt import theme
        top = QGroupBox()
        top.setObjectName("mapControls")
        top.setAccessibleName("Plan and location")
        self.controls = top
        rows = self._control_rows = QVBoxLayout(top)
        rows.setSpacing(theme.GAP)
        self._build_file_boxes()
        self._build_files_row()
        self._build_place_boxes()
        self._build_menu_buttons()
        self._build_find_box()
        self._build_top_bar(top, rows)
        lay.addWidget(top)

    def _build_file_boxes(self) -> None:
        """The Attune XML and VPT file boxes and the other operators' files button."""
        from tpt_qt.widgets import FileBox, open_files
        recent = getattr(self.window_, "recent_files", None)

        def recent_of(kind: str, ext: str) -> Callable[[], List[str]]:
            return lambda: list(recent(kind, (ext,))) if callable(recent) else []
        # the plan's files: file boxes as on every page (recent files of their type, Browse..., the clear button)
        self.xml_box = FileBox("Attune XML", recent_of("trackmap_xml", ".xml"),
                               open_files("Choose the Attune XML", dialog_filter("xml")))
        self.xml = self.xml_box.edit                     # (its text box: read and set as before)
        self.xml.textChanged.connect(self._xml_changed)
        self.xml_box.again.connect(self._xml_changed)    # (the same file chosen again: looked for again at once)
        self.xml_box.submitted.connect(self._xml_entered)
        self.xml_box.dropped.connect(self.take_files)    # (a VPT or PDFs dropped on it go where they belong)
        self.vpt_box = FileBox("VPT of the same plan", recent_of("trackmap_vpt", ".vpt"),
                               open_files("Choose the VPT of the same plan", dialog_filter("vpt")))
        self.vpt = self.vpt_box.edit
        self.vpt.setText(self._vpt)
        self.vpt_box.setToolTip("Keeps moving trains on their booked running lines (fast, slow...). A VPT in "
                                "the XML's folder is used without being chosen.")
        self.vpt.editingFinished.connect(self._vpt_typed)
        self.vpt_timer = QTimer(self)                    # (Browse..., a recent file or the clear button: used once
        self.vpt_timer.setSingleShot(True)               # the box has settled)
        self.vpt_timer.timeout.connect(self._vpt_typed)
        self.vpt.textChanged.connect(self._vpt_changed)
        self.vpt_box.again.connect(self._vpt_changed)
        self.vpt_box.dropped.connect(self.take_files)
        self.others_button = QPushButton()       # (windows11 draws a tool button's arrow over its text)
        self.others_button.setAccessibleName("Other operators' files")
        self.others_button.setToolTip("Other operators' Attune XML, VPT, CIF or F3 print files, drawn with the plan.")
        self.others_menu = QMenu(self.others_button)
        self.others_menu.aboutToShow.connect(self._fill_others_menu)
        self.others_button.setMenu(self.others_menu)

    def _build_files_row(self) -> None:
        """The row the file boxes sit in (shown and hidden by Files)."""
        from tpt_qt import theme
        from tpt_qt.widgets import form_label_text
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
            box.edit.setMinimumWidth(90)               # (the two and the button fit a 1024 px window side by side)
        files.addWidget(self.others_button)
        self._file_words = ShortWords(self.files_row)  # (... and an 880 px one with these two said shorter)
        self._file_words.set_words(name_label, name_label.text(), form_label_text("&VPT"))
        self._others_note()

    def _build_place_boxes(self) -> None:
        """The place, page, day and mode boxes."""
        self.place = QComboBox()
        self.place.setEditable(True)
        self.place.setAccessibleName("Location")
        self.place.setMinimumWidth(130)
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
            line.setPlaceholderText("Type a location")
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
        self.mode.setCurrentIndex(1 if self.window_.opts.trackmap_night else 0)
        self.mode.activated.connect(lambda _i: self._mode_picked())

    def _build_menu_buttons(self) -> None:
        """The Maps and Reports buttons with their menus, and New window (or Move to the main window)."""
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
                                       "stretch, speed restrictions, waits at signals, the Timetable Planning Rules "
                                       "and the map's speed.")
        self.reports_menu = QMenu(self.reports_button)
        self.reports_menu.setToolTipsVisible(True)
        self.reports_menu.aboutToShow.connect(self._fill_reports_menu)
        self.reports_button.setMenu(self.reports_menu)
        if self.in_window:
            self.new_window = QPushButton("Move to the main window")
            self.new_window.setToolTip("Show this map in the main window, at the same location, page, time and zoom, "
                                       "and close this window.")
            self.new_window.clicked.connect(self.move_to_main)
        else:
            self.new_window = QPushButton("New window")
            self.new_window.setToolTip("Open another map in a window of its own, at this location.")
            self.new_window.clicked.connect(lambda: open_window(self.window_, self.xml.text(),
                                                                self.place.currentText()))

    def _build_find_box(self) -> None:
        """The Find box with its suggestions, and the Files button."""
        from tpt_qt.widgets import search_box
        # Find: a train or a place, and the map glides there (the search box every page has)
        self.find_box = search_box("Find a train or location", "Find a train or location")
        self.find_box.setToolTip("A headcode (e.g. 2C08), a location or, on the network, a unit diagram: the map moves "
                                 "there (Ctrl+F).")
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

    def _build_top_bar(self, top: QGroupBox, rows: QVBoxLayout) -> None:
        """The bar of the box at the top (place, page, day, mode, Network, Live trains, Plans and the rest), its
        second row for a narrow window, and the files' row under it."""
        from tpt_qt import theme
        from tpt_qt.widgets import form_label_text
        bar_row = QHBoxLayout()
        bar_row.setSpacing(theme.GAP)
        place_label = QLabel(form_label_text("&Location"))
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
        second = QHBoxLayout()
        second.setSpacing(theme.GAP)
        rows.addLayout(second)
        self._bars = [_TwoRowBar(top, bar_row, second, [self.network_button, self.live_button, self.plans_button,
                                                        self.maps_button, self.new_window, self.files_button],
                                 spare=(place_label, self._page_label))]
        rows.addWidget(self.files_row)

    def _build_status(self, lay: QVBoxLayout) -> None:
        """The notes and the status line with its buttons, the jobs' progress and what is still loading."""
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

    def _build_time_controls(self) -> None:
        """The time's and following's controls (placed in the bar under the map: _build_action_bar)."""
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
        if self.window_.opts.trackmap_speed in style.SPEED_CHOICES:
            self.speed.setCurrentText(self.window_.opts.trackmap_speed)
        self.speed.activated.connect(lambda _i: self._speed_picked())
        self.slider = QSlider(Qt.Orientation.Horizontal)
        self.slider.setAccessibleName("Time of day")
        self.slider.setRange(0, playclock.DAY_END)
        self.slider.setValue(self.t)
        self.slider.valueChanged.connect(self._slid)
        self.time_label = TimeBox()                      # (the time shown, and typed in; as wide as its words need)
        self.time_label.setFixedWidth(110)
        self.time_label.setAccessibleName("Time shown")
        self.time_label.setToolTip("The time shown. Type another, such as 07:30, and press Enter.")
        self.time_label.typed.connect(self._time_typed)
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
        self.follow_label = FollowLine()
        self.follow_label.setAccessibleName("Train followed")
        self.follow_label.setProperty("role", "note")

    def _build_show_menu(self) -> None:
        """The Show button and its menu of ticks, and the operators' key."""
        # what is shown: a menu of ticks (each an action that keeps its tick)
        flags = style.show_flags(self.window_.opts.trackmap_show)
        self.show_button = QPushButton("Show")
        self.show_button.setAccessibleName("What the map shows")
        self.show_button.setToolTip("What the map shows: the words beside each train, the network's layers and "
                                    "Live trains' choices.")
        self.show_menu = QMenu(self.show_button)
        self.show_menu.setToolTipsVisible(True)          # (why a greyed one cannot be ticked)
        self.show_menu.aboutToShow.connect(self._show_can)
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
        self.train_key: List[Tuple[str, str]] = []       # the trains' colours and what each means (_legend)
        self._key_keys: Tuple[frozenset, list] = (frozenset(), [])   # (the operators in the key, in its order)
        self.key.changed.connect(self._ops_hidden)

    def _build_map_and_side(self, lay: QVBoxLayout) -> None:
        """The map and the side panel, side by side."""
        # the map, the minimap and the side panel
        split = QSplitter(Qt.Orientation.Horizontal)
        self._build_map(split)
        self._build_side_panel(split)
        split.setSizes([900, 340])
        split.setCollapsible(0, False)
        self.split = split
        self.side.setVisible(bool(self.window_.opts.trackmap_side))
        lay.addWidget(split, 1)

    def _build_map(self, split: QSplitter) -> None:
        """The map's Qt Quick view in its frame, with the corner, the hover card and the hint drawn in it."""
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
        self.container.setMinimumSize(*LEAST_MAP)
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

    def _build_side_panel(self, split: QSplitter) -> None:
        """The side panel: the trains at the place shown, and their list."""
        from tpt_qt.widgets import search_box
        side = QTabWidget()
        self.side = side
        side.setAccessibleName("Side panel")
        side.setMinimumHeight(LEAST_MAP[1] + 2)          # (its lists scroll: no taller than the least map beside it)
        self.side_head = QLabel("")
        self.side_head.setAccessibleName("Location shown")       # (its heading, once it has one)
        self.side_head.hide()                         # (shown with the place's heading)
        trains = QWidget()
        tl = QVBoxLayout(trains)
        tl.setContentsMargins(0, 0, 0, 0)
        tl.addWidget(self.side_head)
        self.info = QTextBrowser()
        self.info.setAccessibleName("Trains here")
        self.info.setOpenLinks(False)
        self.info.setPlaceholderText("No trains listed.")     # (short: Qt does not wrap a placeholder)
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
        self.table.setAccessibleName("Trains at the location")
        self.table.setHorizontalHeaderLabels(["Road", "Train", "Units", "Length"])
        self.table.setToolTip("Train: the working the units came in as > the one they leave as, then the times they "
                              "stand there. 'start' and 'end': their day starts or ends here; '..': no time.")
        self.table.setSortingEnabled(True)
        self.table.verticalHeader().hide()
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.cellClicked.connect(lambda r, _c: self._table_picked(r))
        ll.addWidget(self.table, 1)
        side.addTab(listing, "List")
        split.addWidget(side)

    def _build_action_bar(self, lay: QVBoxLayout) -> None:
        """The bar under the map, its buttons' icons and the operators' key."""
        from tpt_qt import theme
        from tpt_qt.widgets import form_label_text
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
        self.print_button.setToolTip("Print the map as shown, with its location, day and time.")
        self.print_button.clicked.connect(self.print_map)
        more.addWidget(self.export_button)
        more.addWidget(self.print_button)
        self.side_button = QPushButton()
        self.side_button.setCheckable(True)
        self.side_button.setChecked(self.side.isVisibleTo(self) or bool(self.window_.opts.trackmap_side))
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
        self._find_icon.setToolTip("Find the train or location typed.")   # (search_box's icon: a click finds, as
        self._find_icon.triggered.connect(lambda: self.find_on_map(self.find_box.text()))   # Enter does)
        self._button_icons()
        bl.addLayout(more)
        under = QHBoxLayout()
        bl.addLayout(under)
        self._bars.append(_TwoRowBar(bar, more, under, [self.show_button, self.reports_button, self.export_button,
                                                        self.print_button, self.side_button, self.full_button],
                                     self.follow_label))
        self._tight = {bl: (bl.contentsMargins(), bl.spacing(), 2)}     # (a short page's bars and gaps: _fit_height)
        bl.addWidget(self.key)                           # (a row of its own, at most opkey.MAX_LINES lines)
        lay.addWidget(bar)

    def _build_shortcuts(self) -> None:
        """The page's keys."""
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
        from rstools.trackmap.session import not_found_text
        xml = self.xml.text().strip()
        chosen, missing = there(xml), ""
        if xml and not chosen and waiting_for(xml):
            title, text = "Waiting for the network drive", ("The drive the Attune XML is on has not answered yet. "
                                                            "It is tried again every few seconds.")
            self.xml_timer.start(ASK_AGAIN_MS)
        elif xml and not chosen:
            title, text = "Attune XML not found", not_found_text(xml)
            missing = text
        elif self._xml_bad and xml == self._xml_bad:
            title, text = "Attune XML could not be read", one_paragraph(self._xml_why)
            missing = text
        elif not stored_maps():
            title = "No track maps yet"
            first = ("Press Network to see every train of the plan on the whole railway" if chosen else
                     "Press Network to see the whole railway, and choose the Attune XML to see its trains on it")
            text = (f"{first}: it needs no PDFs. To see units at a location, drop its track diagram PDF here (or "
                    "Maps > Add PDFs...).")
        elif not chosen:
            title, text = "Choose a timetable", "Choose the Attune XML (Browse..., or drop it here), then a location."
        else:
            title, text = "Choose a location", "Type or pick a location, or open the network to see every train."
        if self.view is None:
            self.empty_hint.show_hint(title, text, self.colours(), *self._hint_look())
            self.status.setText("")                   # (said once, on the map)
        if self.network_shown():                      # (the network's own line, not the Place box's)
            self._network_status()
        elif self.view is None:
            pass
        elif missing:
            self.tell(missing)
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
        look_again(self.xml.text().strip())              # (chosen now: a network file missing before is asked for)
        self.xml_timer.start(XML_SETTLE_MS)              # (no look at the disk for each key typed)

    def _xml_entered(self) -> None:
        """Enter in the XML box: a file not read yet (missing, or not readable, when it was tried) is tried again."""
        if self.xml.text().strip() and self.xml.text().strip() != self._plan_read and not self.xml_timer.isActive():
            self._xml_changed()

    def _vpt_changed(self) -> None:
        look_again(self.vpt.text().strip())
        self.vpt_timer.start(XML_SETTLE_MS)

    def _xml_settled(self) -> None:
        """The XML box has stopped changing: the VPT beside the XML looked for (unless one was chosen by hand), then
        the XML read."""
        if not self._vpt_by_hand:
            from rstools.trackmap.otherops import vpt_beside
            xml = self.xml.text().strip()
            found = vpt_beside(xml) if there(xml) else ""
            if found != self._vpt:
                self._set_vpt(found, by_hand=False, read=False)
        self._read_places(True)

    def _day_name(self) -> str:
        return self.day.currentText()

    def _read_places(self, then_show: bool = True, words: str = "") -> None:
        from rstools.naming import plain_file_name
        xml = self.xml.text().strip()
        self._xml_missing = xml if xml and not there(xml) and not waiting_for(xml) else ""
        self._xml_bad, self._turning = "", None
        if not there(xml):
            if self._plan_read and not waiting_for(xml):  # (emptied, or a file that is not there: what is drawn is
                self._forget_plan()                       # not left as if it were the box's)
            else:
                self._hint()
            return
        self.status.setText("")                         # (the loading bar says what is read, and how far)
        self._places_req += 1
        req, day, chosen, vpt = self._places_req, self._day_name(), self._day_chosen, self._vpt
        self._loading_set("xml", words or f"Reading {plain_file_name(xml)}", 0.0)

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
            except Exception as exc:          # shown, and in the error log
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
            self._xml_bad, self._xml_why = self.xml.text().strip(), error
            if self._plan_read:                        # (the last timetable's trains are not left as if they were
                self._forget_plan()                    # this file's)
            else:
                self._hint()
            self.tell(error)
            return
        from rstools.trackmap.pdfmap import stored_maps
        _r, places, trains, day, matched, note, late, run_days, then_show = value
        self._routes, self._late, self._run_days = trains, late, run_days
        self._page_routes = None                       # (looked for on the page again)
        if self._turning is not None:
            self._follow_on()
        self._plan_read = self.xml.text().strip()
        self._sample_opened()
        self._remember_files(matched is not None)
        self._pages_for = {}
        self._legend()
        if day != self._plans_day:                     # another day: the plans' trains of that day, read again
            self._plan_routes, self._plans_day = [], -1
        if self.network_shown():
            if self.window_.opts.network_plans or self._xml_here():
                self._read_plans()
            if self._turning is None:                  # (play waits for the plans' trains, and draws once)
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
            if self.network_shown():                   # (the Place box is for the track diagrams)
                self._network_status()
            elif self.view is None and not stored_maps():
                self._hint()                           # (no page to show a place on: what to do is on the map)
            else:
                if self.view is None:
                    self._hint()
                self.status.setText(f"{plural(busy, 'location')} where units stand between trains: type or pick one.")
        self._sticky_status = ""
        self._turn_page()
        if note:                                       # (the VPT could not be found or read: said, not in a box)
            if then_show and typed.strip():
                self._said_before_view, self._said_warn = note.rstrip(".") + ".", True
            else:
                self.tell(note)

    def _sample_opened(self) -> None:
        """The sample plan just put in the box (Try it with sample files): the time moved, once, to when its trains
        run."""
        from rstools.samplefill import is_sample
        if self._plan_read == self._sample_timed or not is_sample(self._plan_read) or self._live_running():
            return
        from rstools.trackmap.session import sample_time
        self._sample_timed = self._plan_read
        self.t = sample_time(self._routes, self.t)
        self.part = 0.0

    def _xml_here(self) -> bool:
        """The XML box names a file that is there, and that was not found unreadable."""
        xml = self.xml.text().strip()
        return xml != self._xml_bad and there(xml) if xml else False

    def _forget_plan(self) -> None:
        """The timetable shown let go: the XML box was emptied, or names a file that is not there or cannot be read. Its
        trains, places, the train followed and its units on the page shown go with it (a page stays, without them)."""
        self._places_req += 1                            # (one still being read is not wanted)
        self._loading_end("xml")
        if "place" in self._loads:                       # (5.0.75: nor a page being read with its trains, which
            self._req += 1                               # came back after the plan was let go)
            self._loading_end("place")
            self.unsetCursor()
        self._plan_read = self._sample_timed = ""
        self._routes, self._plan_routes, self._plans_day = [], [], -1
        self._late, self._run_days, self._turning = [], [], None
        self._pages_for = {}
        self._page_routes = None
        if self.following is not None and not self._route_only():
            self.stop_following()
        if self.playing and not self.network_shown():
            self.toggle_play()
        _fill(self.follow_box, [])
        self.follow_box.setCurrentText("")
        typed = self.place.currentText()
        _fill(self.place, sorted(set(self._all_names().values()), key=lambda n: (n.casefold(), n))
              if self._live_on() else [])                # (Live, with no plan: every station, as show_live gives)
        self.place.setCurrentText(typed)
        self._legend()
        if self.view is not None and not self._route_only():
            if typed.strip():
                self.show_place()                        # (the page without the plan's units)
            else:
                self._clear_view("")
        if self.network_shown():
            self._read_plans()                           # (the more plans' trains stay)
            self._refresh_network()
        self._hint()
        if self.view is not None:                        # (said in front of the page's own report)
            self._said_before_view, self._said_warn = self.status.text() if self.status.warn else "", self.status.warn

    def _remember_files(self, vpt_read: bool) -> None:
        """The XML read (and the VPT, when its running lines were read) first in the recent files of their boxes and
        of every box of their type (MainWindow.add_recent)."""
        add = getattr(self.window_, "add_recent", None)
        if not callable(add):
            return
        xml = self.xml.text().strip()
        if there(xml):
            add("trackmap_xml", os.path.normpath(xml))
        if vpt_read and self._vpt and there(self._vpt):
            add("trackmap_vpt", self._vpt)

    def _day_picked(self) -> None:
        self._day_chosen = True
        self._read_places(then_show=False)
        self.show_place()

    def _mode_picked(self) -> None:
        self.window_.opts.trackmap_night = self.mode.currentText() == style.NIGHT_MODE    # (remembered)
        self._mode_changed()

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
        alone = not only and (alone or not self._xml_here())
        if not ((only or alone or self._xml_here()) and place and stored_maps()):
            self._hint()
            return
        names, keys = extra(self._shown_routes())
        if alone:
            names, xml, only = {**self._all_names(), **names}, "", True
        night = self.mode.currentText() == style.NIGHT_MODE
        self._req += 1
        req, day = self._req, self._day_name()
        self.status.setText("")                         # (said on the loading bar)
        self._loading_set("place", f"Finding {place} on the track maps")
        self.setCursor(Qt.CursorShape.BusyCursor)
        self._remember_plan()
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
            except Exception as exc:          # shown, and in the error log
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
            if self._turning is not None and not self.network_shown():
                self._turning = None                     # (nothing to play on)
                if self.playing:
                    self.toggle_play()
            if self._from_network is not None and self.network is not None:   # (opened from the network, and no
                name, self._from_network = self._from_network, None             #  page kept shows it: back there)
                self.show_network(True)
                self.status.setText(f"No track diagram kept shows {name}: add the PDF that does (Maps > Add "
                                    "PDFs...).")
                return
            if self.network_shown():                     # (the network's own line, not a page's)
                self._network_status()
            else:
                self.status.setText(first)
            self._clear_view(first)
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
        if self._turning is not None and view.day == self._turning[0] and not self.network_shown():
            self.t, self.part = self._turning[1], 0.0    # (play goes on into this day: its page drawn at its time)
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
        elif self._first_map() and not self.network_shown():
            self.status.setText(f"{self.status.text()} {MOVE_TEXT}")
        if self._want is not None:
            train, self._want = self._want, None
            self.set_time(self.t)
            from rstools.trackmap.panel import index_of
            i = index_of(self.scene, train)
            if i is not None and self.following is None:
                self.pick(i)
        self._turn_step()
        if self._play_when_shown:
            self._play_when_shown = False
            if not self.playing and not view.night:
                self.toggle_play()

    @staticmethod
    def _first_map() -> bool:
        """The first map shown since the app opened (once: how to move it is said with it)."""
        first, MOVE_TOLD["yes"] = not MOVE_TOLD["yes"], True
        return first

    def _clear_view(self, said: str) -> None:
        """No page shown: nothing left of the last place (its pages, overview and heading went with its map)."""
        self.view = self.ghost = self.scene = None
        self.map.set_page([], [], QRectF())
        self.map.overlay.set_items([], [], [], [])
        self.info.setPlainText(said)
        self.table.setRowCount(0)
        self._choices, self._pages = [], []
        self.page_box.clear()
        self.minimap.set_page(None, self.colours())
        self.side_head.setText("")
        self.side_head.setAccessibleName("Location shown")

    def _report(self) -> None:
        from rstools.trackmap.follow import report_text
        if self.network_shown():
            self._network_status()
        elif self.view is not None:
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

    # (in unitdraw.py)
    _draw_units_held = _unitdraw._draw_units_held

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
        self.side_head.setAccessibleName(self.side_head.text() or "Location shown")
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
        colours = self.colours()         # (a card already showing the same thing is only moved: card.still)
        if real is not None:
            from rstools.livefeed.model import live_key
            key: object = ("live", live_key(real), int(real.seen))
            if self.card.still(key, x, y, colours):
                return
            from rstools.livefeed.onmap import card as live_card
            from rstools.trackmap.engine import clock
            names = self._all_names()
            net = self.network.net if self.network is not None else None
            rows = live_card(self._live_spot_of(real), net, lambda t: names.get(t, t), clock)
            self.card.show_at(key, rows + [("Click for its journey on the network; right-click for more", HINT)],
                              x, y, colours)
        elif i is not None and self.scene is not None and self.view is not None:
            key = (self.t, i, self.view.night)
            if self.card.still(key, x, y, colours):
                return
            rows = self.card_rows(i)                     # (a right-click: follow it, pick its track, and more)
            self.card.show_at(key, rows + [RIGHT_CLICK] if rows else rows, x, y, colours)
        elif moving is not None:
            route, run = moving
            key = ("run", self.t, route.train)
            if self.card.still(key, x, y, colours):
                return
            from rstools.trackmap.engine import clock
            from rstools.trackmap.follow import run_card
            from rstools.statspack.fleet import FleetTable
            rows = run_card(route, run, self.t, clock, FleetTable.load())
            self.card.show_at(key, rows + [RIGHT_CLICK] if rows else rows, x, y, colours)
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
        return card(self.view, self.scene.trains[i], self._routes + self._late, self.day.currentIndex(), clock)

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
        from rstools.trackmap.find import network_suggestions, suggestions
        if self.network_shown():
            net = self.network.net
            if self._net_words[0] is not net:            # (made once for each network: it has every station)
                self._net_words = (net, network_suggestions(net))
            words = self._net_words[1]
        else:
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
            self.find_on_network(text)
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
        why = "" if on else "Show a location or the network first."  # moves in Night mode too)
        if on and night:
            why = "Overnight berthing is one picture: choose Through the day to move the time."
        groups: List[Tuple[Tuple[QWidget, ...], bool, str]] = [
            ((self.back, self.fwd, self.slider, self.play_button, self.speed, self.time_label),
             on and (net or not night), why),
            ((self.follow_box, self.follow_button, self.export_button, self.print_button), on,
             "Show a location or the network first.")]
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
        if "booked" in busy and net is not None:         # (the longest step, up to 10 s: by the trains done)
            left -= NET_STEPS["booked"][1] * net.booked_share
        self._loading_set("network", NET_STEPS[busy[0]][0], (total - left) / total
                          if len(self._net_seen) > 1 or left < total else None)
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
        if self.network_shown() and self._turning is not None:
            self._turn_step()                            # (play is going on to another day: drawn when all is read)
        elif self.network_shown():
            self.network.set_routes(self._network_routes(), self.colours(), self._other_colours)
            self.network.set_time(self.t + self.part)
            self._network_status()
            self._network_loading()
            self._follow_on_network()

    def _fill_plans_menu(self) -> None:
        m = self.plans_menu
        m.clear()
        shown = m.addAction("Shown: " + (os.path.basename(self.xml.text().strip()) or "no Attune XML"))
        shown.setEnabled(False)
        for path in self.window_.opts.network_plans:
            missing = "" if there(path) else " (not found)"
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
        req, paths, day = self._plans_req, [p for p in self.window_.opts.network_plans if there(p)], \
            self.day.currentIndex()
        self._plans_day = day
        main = self.xml.text().strip()
        main = main if self._xml_here() else ""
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
                except Exception as exc:          # shown in the status line, and in the error log
                    from rstools import errorlog
                    problems.append(f"{os.path.basename(p)}: {errorlog.describe(exc).splitlines()[0]}")
            self.q.put(("plans", (req, got, problems), ""))
        workers.start(work)

    def _plans_in(self, value, error: str) -> None:
        req, routes, problems = value
        if req != self._plans_req:
            return
        self._plans_got, self._plan_routes = req, routes
        if self._turning is not None:
            self._turn_step()
        elif self.network_shown():                       # (made now if it was waiting for them: show_network)
            reading = self.status.text().startswith("Reading the plans")
            self.network.set_routes(self._network_routes(), self.colours(), self._other_colours)
            self.network.set_time(self.t + self.part)
            if reading:                        # (another message shown meanwhile, e.g. a check's result, stays)
                self._network_status()
            self._follow_on_network()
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
            self._move_hint = self._first_map()
            self.container.hide()
            self.side.hide()
            self.network.show()
            from tpt_qt.trackmap.network import MADE_HERE
            plans = self._plans_day != self.day.currentIndex() and (
                self.window_.opts.network_plans or self._xml_here())
            routes = self._network_routes()
            if not plans or len(routes) <= MADE_HERE:   # (a large plan's network is made once the plans are read:
                self.network.set_routes(routes, self.colours(), self._other_colours)    # made now too, it was made
                self.network.set_time(self.t + self.part)     # twice in helper threads, the first thrown away)
            else:
                self.network.routes_coming()
            self._network_status()
            self._network_loading()
            self.time_label.setText(clock_day(self.t))
            self.network.container.setFocus()
            if plans:
                self._read_plans()
            self._follow_on_network()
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
    # (in liveview.py)
    show_live = _liveview.show_live
    _live_layout = _liveview._live_layout
    _live_state = _liveview._live_state
    _live_moved = _liveview._live_moved
    _live_spots_in = _liveview._live_spots_in
    _signalling_marks = staticmethod(_liveview._signalling_marks)
    _network_signalling = _liveview._network_signalling
    _live_restrictions = _liveview._live_restrictions
    _live_punctuality = _liveview._live_punctuality
    show_punctuality = _liveview.show_punctuality
    _live_on = _liveview._live_on
    _all_names = _liveview._all_names
    _live_spot_of = _liveview._live_spot_of
    _live_train_under = _liveview._live_train_under
    live_on_network = _liveview.live_on_network
    live_on_diagram = _liveview.live_on_diagram
    _live_page_in = _liveview._live_page_in
    _live_place_name = _liveview._live_place_name
    live_on_page = _liveview.live_on_page
    live_signalling_on_page = _liveview.live_signalling_on_page
    live_on_page_index = _liveview.live_on_page_index
    _live_mark_under = _liveview._live_mark_under

    def _network_status(self) -> None:
        if not self.network_shown():
            return
        if self._plan_read or self.network.net.routes:
            self.status.setText(self.network.status(self._day_name()) + (f" {MOVE_TEXT}" if self._move_hint else ""))
        elif "xml" in self._loads:
            self.status.setText("")                     # (the loading bar says what is read)
        elif self._xml_missing:
            from rstools.trackmap.session import not_found_text
            self.tell(not_found_text(self._xml_missing))
        elif self._xml_bad:
            self.tell(self._xml_why)
        else:
            self.status.setText("The railway of Great Britain. Choose the Attune XML to see its trains, or press "
                                "Live trains for the real trains now." + (f" {MOVE_TEXT}" if self._move_hint else ""))

    def _has_page(self, name: str) -> bool:
        """A place of the network has a place of the track map to open (rstools.trackmap.find); in Live, or with no
        plan, any place may be (its page is looked for when it is opened)."""
        from rstools.trackmap.find import find
        if self._live_on() or not self._xml_here():
            return True
        if name not in self._pages_for:
            self._pages_for[name] = find(name, None, [], [], self._places()).kind == "place"
        return self._pages_for[name]

    def _open_from_network(self, name: str) -> None:
        """A place double-clicked on the network: its track diagram page (the network stays when there is none; in
        Live, or with no plan, the page is looked for once opened, and the network comes back if none shows it)."""
        from rstools.trackmap.find import find
        got = find(name, None, [], [], self._places())
        alone = got.kind != "place" and (self._live_on() or not self._xml_here())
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

    # (in netmenus.py)
    network_menu_for = _netmenus.network_menu_for
    place_details = _netmenus.place_details
    _load_national = _netmenus._load_national
    _national_in = _netmenus._national_in
    _appendix = _netmenus._appendix
    _table_a_page = _netmenus._table_a_page
    _table_a_in = _netmenus._table_a_in
    show_original = _netmenus.show_original
    place_menu_for = _netmenus.place_menu_for
    _stretch_start = _netmenus._stretch_start
    stretch_seats = _netmenus.stretch_seats
    late_running = _netmenus.late_running
    _late_in = _netmenus._late_in
    restrictions_report = _netmenus.restrictions_report
    waits_report = _netmenus.waits_report
    _xml_report = _netmenus._xml_report
    _xml_report_in = _netmenus._xml_report_in
    _stretch_saved = _netmenus._stretch_saved
    _details_from_page = _netmenus._details_from_page
    _place_on_network = _netmenus._place_on_network
    _open_web = _netmenus._open_web

    def _network_menu(self, x: float, y: float, what) -> None:
        menu = self.network_menu_for(what)
        menu.exec(self.network.container.mapToGlobal(_point(x, y)))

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

    def _show_can(self) -> None:
        """Show's ticks that would draw nothing now, greyed with why in their tooltip; one ticked already can still be
        unticked."""
        from rstools.trackmap.session import show_cannot
        why = show_cannot(plan=self._xml_here() or bool(self.window_.opts.network_plans),
                          lines=self.show_ticks["planlines"].isChecked(), contrast=self._contrast is not None)
        for key, tick in self.show_ticks.items():
            tick.setEnabled(key not in why or tick.isChecked())
            tick.setToolTip(why.get(key, ""))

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
                                    "crowding", "mapkey"):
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
                self.status.setText(f"Overnight: {plural(units, 'unit')} at {plural(len(net.stabled), 'location')}, "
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
        if self.following is not None:                   # (one thing kept in view at a time)
            self.stop_following()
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
            if xml and there(xml):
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
        text = (f"Side by side: {plural(shown, 'difference')} at {plural(len(net.marks), 'location')} on the network."
                if net.marks else "Side by side: none of the differences is at a location on this network.")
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
        self._poss_req += 1                             # (5.0.75: an earlier check still running is not drawn over
        req = self._poss_req                            # this one's when it ends last)
        if self._live_on() or not self._xml_here():
            self._loading_set("possessions", "Placing today's Section 4 possessions")
            plan_net = net.net

            def alone() -> None:
                from datetime import date

                from rstools import rules
                from rstools.livefeed import position
                from rstools.mapdata import possessions as P
                try:
                    statement = rules.load_set()
                    if statement is None:                # (an ordinary state: said plainly, not logged as a fault)
                        self.q.put(("possessions", (req, None), "No Section 4 rule set could be read. Add one in "
                                                                "Settings > Section 4 rules."))
                        return
                    today = date.today()
                    got, lost = P.rule_bands(P.in_force_on(statement, today), plan_net,
                                             position.place_finder(plan_net), position.way_finder(plan_net))
                    self.q.put(("possessions", (req, ("today", got, lost, today,
                                                      P.next_start(statement, today))), ""))
                except Exception as exc:      # shown, and in the error log
                    from rstools import errorlog
                    self.q.put(("possessions", (req, None), errorlog.describe(exc)))
            workers.start(alone)
            return
        self._loading_set("possessions", "Checking the trains against Section 4")
        vpt = self._vpt

        def work() -> None:
            from rstools.mapdata.possessions import check_plan
            try:
                self.q.put(("possessions", (req, check_plan(xml, vpt)), ""))
            except Exception as exc:          # shown, and in the error log
                from rstools import errorlog
                self.q.put(("possessions", (req, None), errorlog.describe(exc)))
        workers.start(work)

    def _possessions_in(self, value, error: str) -> None:
        req, value = value
        if req != self._poss_req:
            return                                       # (an earlier check: the one asked for last is still to come)
        self._loading_end("possessions")
        net = self.network
        if net is None:
            return
        if error or value is None:
            self.tell("Section 4 could not be checked", error or "It failed.")     # (5.0.76: in the warning colour)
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
                                    f"start on {starts:%A} {starts:%d/%m/%Y}.")
                return
            text = f"Section 4 today: {plural(len(bands), 'possession')} on the network"
            if lost:
                text += f" ({lost} could not be placed)"
            self.status.setText(text + ". Amber: in force now. Live trains are not checked against them.")
            return
        from rstools.mapdata.possessions import bands as plan_bands
        net.bands = plan_bands(value, net.net)
        net.day = self.day.currentIndex()
        net._draw()
        if not net.bands:
            self.status.setText("Section 4: no possession of the rules chosen is on the network on this day.")
            return
        self.status.setText(f"Section 4: {plural(len(net.bands), 'possession')} on the network, "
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
        net.key.set_wanted(self.show_ticks["mapkey"].isChecked())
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
        if plan and seats and not tph:
            self.status.setText("Lines coloured by seats through the day.")
        if plan and tph:
            self.status.setText("Lines coloured by trains in their busiest hour.")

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
        if not pdf or not there(pdf):
            self.status.setText("The page as drawn cannot be shown: the PDF this map was read from is not where it "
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
            except Exception as exc:          # said on the status line, and in the error log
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
            self.train_key = list(zip(LATE_COLOURS, LATE_NAMES))
        else:
            self.key.set_lead("")
            self.train_key = []
        counts = self._operator_counts()
        if frozenset(counts) != self._key_keys[0]:       # (the order is kept while the same operators are there)
            self._key_keys = (frozenset(counts), ops.key_order(counts, counts))
        self.key.set_items([(k, ops.key_name(k), ops.key_colour(k, self._other_colours) if by_operator else None)
                            for k in self._key_keys[1]], self._hidden_ops)
        if by_operator:                                  # (what an exported map's key says of its trains)
            self.train_key = [(ops.key_colour(k, self._other_colours), ops.key_name(k)) for k in self._key_keys[1]
                              if k not in self._hidden_ops]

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
            self._network_status()                       # (it counts the trains shown)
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
    # (in playback.py)
    _real_time = _playback._real_time
    _live_running = _playback._live_running
    toggle_play = _playback.toggle_play
    play_real_time = _playback.play_real_time
    _speed_changed = _playback._speed_changed
    _speed_picked = _playback._speed_picked
    _restart_play = _playback._restart_play
    _start_play = _playback._start_play
    _turn_day = _playback._turn_day
    _follow_on = _playback._follow_on
    _turn_page = _playback._turn_page
    _turn_step = _playback._turn_step
    _turned = _playback._turned
    _swapped = _playback._swapped
    _play_watch = _playback._play_watch
    _shown_quick = _playback._shown_quick
    _frame = _playback._frame
    _slid = _playback._slid
    set_time = _playback.set_time
    _time_typed = _playback._time_typed
    _network_time = _playback._network_time
    step = _playback.step
    follow_train = _playback.follow_train
    _follow_picked = _playback._follow_picked
    show_train = _playback.show_train
    _train_in = _playback._train_in
    follow = _playback.follow
    _train_on_network = _playback._train_on_network
    _follow_on_network = _playback._follow_on_network
    find_on_network = _playback.find_on_network
    _follow_check = _playback._follow_check
    stop_following = _playback.stop_following
    _end_compare = _playback._end_compare
    _follow_text = _playback._follow_text
    compare_train = _playback.compare_train
    compare_versions = _playback.compare_versions
    _compare_in = _playback._compare_in
    start_compare = _playback.start_compare
    _ghost_trains = _playback._ghost_trains
    _view_places = _playback._view_places
    _locate = _playback._locate
    _page_trains = _playback._page_trains
    _runs = _playback._runs
    _keep_in_sight = _playback._keep_in_sight

    # ================================================================================================ VPT and others
    def _vpt_typed(self) -> None:
        path = self.vpt_box.text().strip().strip('"')
        if not path:
            if self._vpt:                                # (emptied by hand; not when the page emptied it)
                self._set_vpt("", by_hand=True)
        elif not there(path):
            if not waiting_for(path):                    # (said; the running lines stay as they are)
                from rstools.trackmap.session import not_found_text
                self.tell(not_found_text(path))
        elif os.path.normpath(path) != self._vpt:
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
        self.find_box.clear()
        self._forget_plan()                              # (what they drew goes too)

    def _set_vpt(self, path: str, by_hand: bool = True, read: bool = True) -> None:
        self._vpt, self._vpt_by_hand = path, by_hand and bool(path)
        opts = self.window_.opts
        opts.trackmap_vpt, opts.trackmap_vpt_by_hand = path, self._vpt_by_hand
        if self.vpt.text().strip() != path:
            self.vpt.setText(path)
        if read and there(self.xml.text().strip()):
            self._read_places(then_show=True)

    def _others_note(self) -> None:
        n = len(self._others)
        count = f" ({n})" if n else ""
        self._file_words.set_words(self.others_button, f"Other operators' files{count}", f"Others{count}")

    def _fill_others_menu(self) -> None:
        self.sync_others()
        self.others_menu.clear()
        self.others_menu.addAction("Add...").triggered.connect(self._add_others)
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
                from rstools.trackmap.otherops import national_day
                try:
                    routes, why = national_day(day, set(names), lambda t: names.get(t, ""))
                    self.q.put(("others", (req, routes, why), ""))
                except Exception as exc:      # said on the status line, and in the error log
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
            except Exception as exc:          # shown, and in the error log
                from rstools import errorlog
                self.q.put(("others", (req, []), errorlog.describe(exc)))
        workers.start(work)

    def _others_in(self, value: tuple, error: str) -> None:
        req, routes = value[0], value[1]
        note = value[2] if len(value) == 3 else ""     # (the note is left out when there is none)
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
        self._turn_step()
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
        appendix.setToolTip("Read line speeds and signalling for the network view's location details.")
        appendix.triggered.connect(self._add_appendix)
        appendix.setEnabled(not busy)
        from rstools.network.appendix import path as appendix_path
        forget = m.addAction("Forget the Sectional Appendix...")
        forget.triggered.connect(self._forget_appendix)
        forget.setEnabled(not busy and there(appendix_path()))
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
        cover.setToolTip("An Excel list of every location the XML's units stand at, with the kept map page that shows "
                         "it and the platforms or roads it leaves out.")
        cover.triggered.connect(lambda _c=False: self._coverage())
        late = m.addAction("Late running report")
        late.setToolTip("An Excel report of each location's late running, from the real times kept with Live trains "
                        "on.")
        late.triggered.connect(lambda _c=False: self.late_running())
        seats = m.addAction("Seats on a stretch...")
        seats.setToolTip("The trains, seats and standing room each hour between two locations picked on the network.")
        seats.triggered.connect(lambda _c=False: self.seats_on_a_stretch())
        slow = m.addAction("Trains passing speed restrictions")
        slow.setToolTip("An Excel report of the XML's trains planned to pass each temporary speed restriction Live "
                        "trains holds. The time lost is not given: a restriction's length is not known.")
        slow.triggered.connect(lambda _c=False: self.restrictions_report())
        held = m.addAction("Where trains wait at signals")
        held.setToolTip("An Excel report of the signals trains were held at, by hour, on the routes the XML's trains "
                        "run over, from the recordings kept with Live trains on.")
        held.triggered.connect(lambda _c=False: self.waits_report())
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
        if not there(self.xml.text().strip()):
            self.tell("Choose the Attune XML first: the seats of its trains are counted.")
            return
        self.show_network(True)
        self.status.setText("Seats on a stretch: right-click the first location on the network and choose Seats from "
                            "here to..., then right-click the second location.")

    # ------------------------------------------------------------------------------------------- other data
    # (in datalayers.py)
    _fill_data_menu = _datalayers._fill_data_menu
    _data_menu = _datalayers._data_menu
    _open_link = _datalayers._open_link
    clear_layer = _datalayers.clear_layer
    show_lateness = _datalayers.show_lateness
    show_weather = _datalayers.show_weather
    service_status = _datalayers.service_status
    _kb_status_in = _datalayers._kb_status_in
    fetch_station_details = _datalayers.fetch_station_details
    _kb_stations_in = _datalayers._kb_stations_in
    _ask_usage = _datalayers._ask_usage
    add_usage = _datalayers.add_usage
    _usage_in = _datalayers._usage_in
    _ask_delays = _datalayers._ask_delays
    show_delays = _datalayers.show_delays
    _delays_rows = _datalayers._delays_rows
    _delays_in = _datalayers._delays_in
    _delays_menu = _datalayers._delays_menu
    _delay_choice = _datalayers._delay_choice
    clear_delays = _datalayers.clear_delays
    _draw_delays = _datalayers._draw_delays
    _delays_drawn_in = _datalayers._delays_drawn_in
    _fetch_layer = _datalayers._fetch_layer
    _layer_data_in = _datalayers._layer_data_in
    _place_layer = _datalayers._place_layer
    _layer_in = _datalayers._layer_in
    _ask_works = _datalayers._ask_works
    show_works = _datalayers.show_works
    _works_in = _datalayers._works_in
    clear_works = _datalayers.clear_works
    show_floods = _datalayers.show_floods
    _floods_failed = _datalayers._floods_failed
    _floods_in = _datalayers._floods_in
    clear_floods = _datalayers.clear_floods
    _ask_tpr = _datalayers._ask_tpr
    check_tpr = _datalayers.check_tpr
    _tpr_in = _datalayers._tpr_in
    _add_appendix = _datalayers._add_appendix
    add_appendix = _datalayers.add_appendix
    _forget_appendix = _datalayers._forget_appendix
    _add_pdfs = _datalayers._add_pdfs
    _import = _datalayers._import
    _added_in = _datalayers._added_in
    _coverage = _datalayers._coverage
    _coverage_in = _datalayers._coverage_in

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

    # (in mapfiles.py)
    _check_outdated = _mapfiles._check_outdated
    _outdated_ask = _mapfiles._outdated_ask
    _maps_work = _mapfiles._maps_work
    _maps_stopped = _mapfiles._maps_stopped
    _maps_end = _mapfiles._maps_end
    _maps_progress = _mapfiles._maps_progress
    _ask_regenerate = _mapfiles._ask_regenerate
    _ask_trim = _mapfiles._ask_trim
    _untrim = _mapfiles._untrim
    _maps_done = _mapfiles._maps_done
    _add_problems = _mapfiles._add_problems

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
        if xmls and xmls[-1] == self.xml.text():
            self._xml_changed()                          # (the same file dropped again: read again)
        elif xmls:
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

    def dragEnterEvent(self, event) -> None:
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dragMoveEvent(self, event) -> None:
        self.dragEnterEvent(event)                     # (each move is answered too: a real drag asks again)

    def dropEvent(self, event) -> None:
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

    # (in export.py)
    picture = _export.picture
    _paint_page = _export._paint_page
    key_sections = _export.key_sections
    sheet = _export.sheet
    sheet_colours = _export.sheet_colours
    heading = _export.heading
    default_stem = _export.default_stem
    title_text = _export.title_text
    export = _export.export
    save_picture = _export.save_picture
    print_map = _export.print_map
    _graphics_failed = _export._graphics_failed

    def hideEvent(self, event) -> None:
        super().hideEvent(event)
        if self._started and not self.in_window:
            self._out_of_sight = True                    # (Live trains are heard and kept, not placed: liveview)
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
        """Reports > Check map speed: the map shown plays, is moved and zoomed for a few seconds each, and a report of
        how it kept up on this PC is saved and opened (rstools.speedcheck)."""
        if self._speed is not None:
            return
        if not self.network_shown() and self.view is None:
            self.tell("Show a location or the network on the track map first, then check the map's speed again.")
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
        where = ("the network" if self.network_shown() else
                 f"the track map of {self.place.currentText() or 'a location'}")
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

    def _remember_plan(self) -> None:
        """The XML and place in the boxes remembered: as a place is shown, and as the page closes (an XML seen only
        on the network). The sample plan, a path mistyped and a file on a drive that is away change nothing."""
        from rstools.samplefill import is_sample
        opts, xml = self.window_.opts, self.xml.text().strip()
        if (is_sample(xml) or not there(xml)) if xml else (opts.trackmap_xml and not there(opts.trackmap_xml)):
            return
        opts.trackmap_xml, opts.trackmap_place = xml, self.place.currentText().strip()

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
            self.feed.stop(closing=True)
        if self._started and not self.in_window:         # (not before the page was first shown: its boxes are empty)
            self._remember_plan()
        self.playing = False
        self.play_timer.stop()
        self.map.stop(settle=False)
        if self.network is not None:
            self.network.map.stop(settle=False)
            self.network.closing()
        self.window_.save_app_settings()






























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

    def closeEvent(self, event) -> None:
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
    return page


__all__ = ["MapPage", "MapWindow", "OverlayLayer", "open_view", "open_window"]




