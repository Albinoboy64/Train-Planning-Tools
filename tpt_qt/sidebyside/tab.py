"""The Side by side page (once called Live View; `live` in the settings): any comparison in the app, browsed train by
train. Pick a task and its files and press the run button (F5; it says the tool page's own words for the task):
every train (or row) is listed, and the one picked is shown side by side with its differences coloured
and described. With 'Refresh when a file is saved' ticked, saving a compared file runs the comparison again, keeps
the train picked and marks what changed. The results can go out into a window of their own (Pop out), and the
picked train's planned route is shown under them (Train route, for a task whose items are trains).

The comparisons are rstools.sidebyside.adapters.compute and every rule is the shared one (rstools.sidebyside.choices,
listing, progress, export, watch)."""
from __future__ import annotations

import os
import time
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QBrush, QColor, QKeySequence, QShortcut
from PySide6.QtWidgets import (QCheckBox, QComboBox, QFileDialog, QFrame, QGridLayout, QHBoxLayout, QHeaderView,
                               QLabel, QMainWindow, QMenu, QPlainTextEdit, QPushButton, QSplitter,
                               QTreeWidgetItem, QVBoxLayout, QWidget)

from rstools.filetypes import dialog_filter
from rstools.sidebyside import choices, listing, watch
from rstools.sidebyside.adapters import MODE_GROUPS
from rstools.sidebyside.progress import saved_text
from rstools.sidebyside.model import ADDED, CHANGED, ISSUE, REMOVED, SAME, marked, view
from rstools.sidebyside.specs import (DIFF_FILTERS, FILES, FILTERS, MAX_LIST, NAME, OTHERS, OTHERS_TIP, POLL_MS, READY,
                                SEP, STATS_MODES, TITLE, type_words)
from rstools.naming import file_label
from rstools.retired import moved, moved_files, task_now
from tpt_qt import workers
from tpt_qt import theme
from tpt_qt.runpage import RunPage
from tpt_qt.widgets import (LABEL_MOST, ActionBar, DayPicker, FileBox, Form, LabelColumn, RunBar, StatusLine,
                            TaskBox, alive, card, enter_runs, finish_title, form_label_text, open_actions,
                            page_header, search_box, seems_file, set_enabled, set_tip, start_folder)
from tpt_qt.widgets import SteadyScroll, note as _small, remote, share_other_files, typing_in

ABOUT = "Browse any comparison train by train, mark what you have checked, and see a train's planned route."

ALL_BOXES = ("a", "b", "xa", "xb", "ta", "tb")
FALLBACK_MS = 10_000             # the compared files looked at this often when Windows says nothing
MAX_LIST_COLUMN = 170            # the list's group and train columns, at their widest
DAYS_AFTER_MS = 400              # a CWN's days read this long after its box last changed (as Stock Tools)
STATE_COLOUR = {CHANGED: "d_changed", ADDED: "d_added", REMOVED: "d_removed", ISSUE: "d_issue"}   # (rows' backgrounds)
LEGEND = ("Marks:   ~ changed   + added   - removed or missing   ? to look at   * updated by the last refresh   "
          "! changed since confirmed")
TIPS = {
    "header": "Train header details (days run, train ID, UID, class...). Untick to ignore them: differences in them "
              "are greyed and do not make a train 'changed'.",
    "timing": "Arrival, departure and passing times. Untick to compare only the header and the calling points: time "
              "differences are greyed and do not make a train 'changed'.",
    "passenger": "Hide passing times and times shown in one file only (intermediate timing points), for comparing "
                 "timetables where one file does not show them.",
    "confirm": "Mark the selected train as confirmed, or take off its confirmed mark. Confirmed marks are saved for "
               "these files, and a train that changes afterwards loses its mark.",
    "auto": "Compare again whenever one of the files is saved, keeping the train selected.",
    "progress": "Save the trains you have confirmed to a file, or load them again.",
    "export": "Save the trains listed, with their differences, as Excel, PDF or Word.",
    "map": "Show the selected train on the track map.",
    "pop": "Show only the results (train list and details) in a window of their own, e.g. on a second screen "
           "(Ctrl+Shift+P).",
    "back": "Show the results here again (Ctrl+Shift+P).",
    "legend": "Grey: not compared. * or bold: updated by the last refresh. !: changed since confirmed.",
    "changed_only": "Show only the rows that differ in the details of the selected train.",
}
NO_SELECTION = "Select a train in the list first."
# each box's longest label of any task, held by its label while another task hides it: the label column is as wide as
# the widest of every task's, so switching task never moves a box (widgets.LabelColumn)
WIDEST = {key: max((lab for spec in FILES.values() for k, lab, _e, _m in spec if k == key), key=len)
          for key in ALL_BOXES}
SMALL_CARD = 3 * LABEL_MOST       # px inside the Files card: narrower, the boxes need the room those labels held



class OwnWindow(QMainWindow):
    """Side by side's results in a window of their own: closing it brings them back to the tab."""

    def __init__(self, parent: Optional[QWidget], closing, state_changed=None) -> None:
        super().__init__(parent)
        self.closing = closing
        self.state_changed = state_changed

    def changeEvent(self, event) -> None:
        super().changeEvent(event)
        from PySide6.QtCore import QEvent
        if event.type() == QEvent.Type.WindowStateChange and self.state_changed is not None:
            self.state_changed()                    # (full screen left by Windows' own keys too)

    def closeEvent(self, event) -> None:
        if self.closing is not None:
            closing, self.closing = self.closing, None
            closing()                                       # (bring_back closes this window again, then accepted)
        event.accept()


class _BodyLayout(QVBoxLayout):
    """The page body's layout, which tells its scroll area it has no height for width: the body is then as tall as
    the page shows, not the height its wrapped notes would like (which scrolled an ordinary window)."""

    def hasHeightForWidth(self) -> bool:
        return False


RESULTS_LEAST = 340         # px: the results never squeezed below this (a short window scrolls the page to them)


class _Holder(QWidget):
    """A part of the page body measured by its least and wanted heights, never by height for width: the body's layout
    then took the results' wanted height as their least, squeezed the Files card (sized by _fit_card) below its
    rows and drew the results over its last row."""

    def hasHeightForWidth(self) -> bool:
        return False


class SideTab(RunPage, QWidget):
    LOCKS_TASK = False      # (its list refreshes by itself when a file is saved: the task stays free to change)

    def __init__(self, window) -> None:
        super().__init__()
        self.window_ = window
        self.setAccessibleName(NAME)
        self.running = False
        self.result: Any = None
        self.raw: Any = None
        self.items: Dict[str, Any] = {}
        self.fresh: Set[str] = set()
        self.watching: Dict[str, Any] = {}
        self._pending_change: Any = None
        self._days_known: Set[int] = set()
        self.confirmed: Dict[str, str] = {}
        self.reopened: Set[str] = set()
        self._progress_for = ""
        self._ticks_for: tuple = ("", {})
        self._save_loaded = False
        self._result_files: Dict[str, List[str]] = {}
        self._again = ""                                 # a run asked for while one goes (choices.REFRESHED / RERUN)
        self._mode_now = ""
        self._started = 0.0
        self._item_notes: List[str] = []
        self._gone: tuple = ()                         # compared files no longer there (said over the list)
        self._not_found = ""                           # what was said of remembered files gone since last time
        self._sigs: Dict[str, tuple] = {}              # each item's signature in the last run (made on its thread)
        from rstools.sidebyside.progress import Saver
        self._saver = Saver()
        self.q = workers.SignalQueue()
        self.dispatcher = workers.Dispatcher(self.q, {
            "step": self._step, "done": self._loaded, "error": self._failed, "stopped": self._stopped,
            "stamps": self._stamps_read, "exported": self._exported}, self)
        self.watch_timer = QTimer(self)
        self.watch_timer.setSingleShot(True)
        self.watch_timer.timeout.connect(self._watch_files)
        # Windows says when a compared file is saved (QFileSystemWatcher); the files are also looked at every
        # FALLBACK_MS, for a folder that sends no such notice (some network shares)
        from PySide6.QtCore import QFileSystemWatcher
        self.fs_watch = QFileSystemWatcher(self)
        self.fs_watch.fileChanged.connect(self._file_saved)
        self.autosave_timer = QTimer(self)
        self.autosave_timer.setSingleShot(True)
        self.autosave_timer.timeout.connect(lambda: self._autosave(background=True))
        self.search_timer = QTimer(self)
        self.search_timer.setSingleShot(True)
        self.search_timer.timeout.connect(self._fill_list)
        # a CWN comparison's days are read as soon as both CWNs are chosen (flow 17: they were read only by Compare),
        # on a helper thread with a queue of its own (a run's Stop never drops the answer)
        self._days_cache: Dict[str, tuple] = {}
        self._days_token = 0
        self.days_q = workers.SignalQueue()
        self.days_dispatcher = workers.Dispatcher(self.days_q, {"days": self._days_read}, self)
        self.days_timer = QTimer(self)
        self.days_timer.setSingleShot(True)
        self.days_timer.timeout.connect(self._read_days)
        self._following = False          # the Other operators box being set from the shared list (opts.other_files)
        self._build()
        self.route_tick.setChecked(bool(window.opts.live_route))       # (as it was left)
        last = task_now("live", window.opts.live_mode)
        mode = last if last in {m for _g, ms in MODE_GROUPS for m, _l in ms} else "cwn"
        self.task_box.show_mode(mode)
        self._mode_changed()
        self._bring_back_last()
        changed = getattr(window, "option_changed", None)
        if changed is not None:                      # (another page changed the shared other operators' files)
            changed.connect(self._shared_changed)

    def _bring_back_last(self) -> None:
        """The files, ticks and Show choice as they were when the app last closed; a file gone since stays in its
        box (its drive may only be away) and is said in the status line."""
        opts = self.window_.opts
        self.auto.setChecked(bool(opts.live_auto))
        self.ignore.setChecked(bool(opts.live_leave_out))
        self.check.setChecked(bool(opts.live_check))
        if opts.live_show in FILTERS and FILTERS[opts.live_show] != "fresh":       # (nothing is fresh at first)
            self.filter_box.setCurrentText(opts.live_show)
        files = choices.files_back(self.mode(), opts.live_files)
        for key, text in files.items():
            self.boxes[key].set_text(text)
        gone = [p for paths in choices.files_now(self.mode(), files).values() for p in paths if not seems_file(p)]
        self._not_found = choices.not_found_text(gone)
        if self._not_found:
            self.status.setText(self._not_found)

    def _remember(self) -> None:
        """The files, ticks and Show choice kept for the next session (window_.opts)."""
        opts = self.window_.opts
        opts.live_files = choices.files_kept(self.mode(), self._boxes())
        opts.live_auto, opts.live_leave_out = self.auto.isChecked(), self.ignore.isChecked()
        opts.live_check, opts.live_show = self.check.isChecked(), self.filter_box.currentText()

    # ================================================================================================ layout
    def _build(self) -> None:
        """The page as every tool page: its header and task, the Files card, the results (their toolbar, the list,
        the details and the route), and the action bar at its foot (run, Stop, status, the result bar)."""
        page = QVBoxLayout(self)
        page.setContentsMargins(0, 0, 0, 0)
        page.setSpacing(0)
        self.task_box = TaskBox(MODE_GROUPS)
        self.task_box.activated.connect(lambda _i: self._task_picked())
        page.addWidget(page_header(NAME, ABOUT, self.task_box, self))
        from tpt_qt.ttline import TimetableLine, padded
        self.timetable_line = TimetableLine(self.window_, "live", self.mode,
                                            lambda: {k: b.text() for k, b in self.boxes.items()}, self.fill_boxes)
        page.addWidget(padded(self.timetable_line))
        # the body fills the page and scrolls down only in a window too short for it (as the other tools' pages):
        # a short window squeezed the Files card's rows into each other
        self.page_scroll = SteadyScroll(self)
        self.page_scroll.setObjectName("pageScroll")
        self.page_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        body = QWidget()
        body.setObjectName("pageBody")
        self.page_scroll.setWidget(body)
        lay = self.body_lay = self.page_scroll.inside = _BodyLayout(body)
        lay.setContentsMargins(theme.PAGE_PAD, theme.GAP, theme.PAGE_PAD, theme.GAP)
        lay.setSpacing(theme.GAP)
        page.addWidget(self.page_scroll, 1)
        self._build_files(lay)
        self._build_results(lay)
        self._build_out_note(lay)
        self._build_foot(page)
        self._build_keys()
        self.setAcceptDrops(True)
        self._paint_icons()

    def _build_files(self, lay: QVBoxLayout) -> None:
        """The Files card: the task's boxes, the days, the option ticks and the note on another page's choices."""
        # ---- the Files card: the task's boxes (in its own order), the days, the options
        files = self.files_card = card("Files")
        self.label_column = LabelColumn()
        self.form = Form(files, self.label_column)
        grid = self.files_grid = self.form.grid
        self.labels: Dict[str, QLabel] = {}
        self.boxes: Dict[str, FileBox] = {}
        for key in ALL_BOXES:
            box = FileBox("File", self._recent(key), lambda parent, k=key: self._choose(parent, k))  # type: ignore[misc]
            box.changed.connect(lambda _t: self._files_changed())
            box.dropped.connect(lambda paths, k=key: self.take_files(paths, k))
            if key in OTHERS.values():               # (the other operators' files: the list every tool shares)
                box.changed.connect(lambda _t, k=key: self._others_edited(k))
                box.edit.editingFinished.connect(lambda k=key: self._share_others(k))
            self.labels[key], self.boxes[key] = self.form.add_row("File", box, key=key), box
        self.days = DayPicker("Day")
        self.days.toggled.connect(self._days_changed)
        self.days_label = self.form.add_row("Days", self.days, key="days")
        grid.setAlignment(self.days_label, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)
        self.days_note = self.days.note
        self.days_note.setText(choices.DAYS_LATER)
        self._days_unknown()
        self._build_option_ticks()
        self._build_uses_row()
        files.installEventFilter(self)       # (as tall as its rows need at its width: _fit_card)
        holder = _Holder()
        hl = QVBoxLayout(holder)
        hl.setContentsMargins(0, 0, 0, 0)
        hl.addWidget(files)
        lay.addWidget(holder)

    def _build_option_ticks(self) -> None:
        """The Files card's option ticks, in a grid of their own (placed by _place_options)."""
        self.opts_box = QWidget()
        self.opts_grid = ol = QGridLayout(self.opts_box)
        ol.setContentsMargins(0, 0, 0, 0)
        ol.setHorizontalSpacing(theme.GAP * 3)
        self._opts_stacked: Optional[bool] = None
        self._opts_first = 1                             # (the form's column they start in: _reflow)
        self.ignore = QCheckBox("Leave out trains only in the first file (the original or reference)")
        self.check = QCheckBox("Check for differences (untick to pair trains for checking by eye)")
        self.check.setChecked(True)
        for tick in (self.ignore, self.check):
            tick.toggled.connect(lambda _on: self._view_changed())
        self.pax = QCheckBox("Passenger times only")
        self.pax.setChecked(bool(self.window_.opts.live_passenger_only))
        self.pax.setToolTip(TIPS["passenger"])
        self.pax.toggled.connect(lambda on: self._option_changed("live_passenger_only", on))
        self.hdr = QCheckBox("Check header differences")
        self.hdr.setChecked(bool(self.window_.opts.live_check_header))
        self.hdr.setToolTip(TIPS["header"])
        self.hdr.toggled.connect(lambda on: self._option_changed("live_check_header", on))
        self.tim = QCheckBox("Check timing differences")
        self.tim.setChecked(bool(self.window_.opts.live_check_timing))
        self.tim.setToolTip(TIPS["timing"])
        self.tim.toggled.connect(lambda on: self._option_changed("live_check_timing", on))
        self._place_options(False)
        self.form.add_full(self.opts_box, under_label=True)

    def _build_uses_row(self) -> None:
        """The Files card's note saying which other page's choices the task follows, with its button."""
        uses = QWidget()                     # which other page's choices the task follows, and a way to that page
        ul = QHBoxLayout(uses)
        ul.setContentsMargins(0, 0, 0, 0)
        ul.setSpacing(theme.GAP)
        self.uses_note = _small("")
        self.uses_note.setWordWrap(True)
        ul.addWidget(self.uses_note, 1)
        self.uses_link = QPushButton("")
        self.uses_link.setProperty("role", "quiet")
        self.uses_link.setAutoDefault(False)
        self.uses_link.clicked.connect(self._to_page_used)
        ul.addWidget(self.uses_link, 0, Qt.AlignmentFlag.AlignTop)
        self.uses_row = self.form.add_full(uses, under_label=True)
        self._uses_page = ""

    def _build_results(self, lay: QVBoxLayout) -> None:
        """The results in their holder: the toolbar rows, the comparison's notes, the list and details, the colour
        key and the route."""
        # ---- the results: their toolbar, the list, the details and the route, in one holder that can go out into a
        # window of its own (Pop out) and come back
        self.results = _Holder()
        res = QVBoxLayout(self.results)
        res.setContentsMargins(0, 0, 0, 0)
        res.setSpacing(theme.GAP)
        tools = self._build_find_row()
        self._build_actions()
        res.addLayout(tools)
        res.addLayout(self.acts_row)
        res.addLayout(self.more_row)
        self.results.installEventFilter(self)            # (a change of width moves the groups: _reflow)
        self.warn_note = _small("", warn=True)            # the comparison's own notes (result.warnings)
        self.warn_note.setAccessibleName("Notes on this comparison")
        res.addWidget(self.warn_note)
        split = self._build_panes()
        res.addWidget(split, 1)
        legend = _small(LEGEND)                          # the key, on its own line under the results
        legend.setAccessibleName("Colour key")
        legend.setToolTip(TIPS["legend"])
        res.addWidget(legend)
        from tpt_qt.sidebyside.route import RoutePane
        self.route_pane = RoutePane(self)
        self.route_pane.setVisible(False)
        res.addWidget(self.route_pane, 1)
        self.results.setMinimumHeight(RESULTS_LEAST)
        lay.addWidget(self.results, 1)

    def _build_find_row(self) -> QHBoxLayout:
        """The results' first row (Show, Find, and how many are shown and confirmed), not yet added."""
        tools = QHBoxLayout()                 # what is listed: Show, Find, and how many
        tools.setSpacing(theme.GAP)
        self.find_group = QWidget()           # (Show and Find: one group, kept together)
        show_label = QLabel(form_label_text("Show"))
        self.filter_box = QComboBox()
        self.filter_box.setAccessibleName("Show")
        self.filter_box.addItems(list(FILTERS))
        self.filter_box.activated.connect(lambda _i: self._fill_list())
        show_label.setBuddy(self.filter_box)
        fl = self._group_layout(self.find_group)
        fl.addWidget(show_label)
        fl.addWidget(self.filter_box)
        self.find_box = search_box(choices.find_hint("cwn"), "Find")
        self.find_box.textChanged.connect(lambda _t: self.search_timer.start(250))
        fl.addWidget(self.find_box)
        fl.addStretch(1)
        tools.addWidget(self.find_group, 1)
        self.count_label = _small("")                     # (empty, so hidden, until a run)
        self.count_label.setAccessibleName("Trains shown")
        self.progress_label = _small("")
        self.progress_label.setAccessibleName("Trains confirmed")
        for label in (self.count_label, self.progress_label):
            label.setWordWrap(False)                     # ('4 shown of 5' never split over two lines)
        tools.addWidget(self.count_label)
        tools.addWidget(self.progress_label)
        return tools

    def _build_actions(self) -> None:
        """The results' two rows of buttons and their two groups (stepping, confirming and keeping; the views)."""
        # what can be done with them, in two groups that share a row when the width allows (else the second goes on
        # a row of its own: _reflow): stepping, confirming and keeping; and the views elsewhere
        self.acts_row = QHBoxLayout()
        self.acts_row.setSpacing(theme.GAP)
        self.more_row = QHBoxLayout()
        self.more_row.setSpacing(theme.GAP)
        self._build_step_group()
        self._build_view_group()
        self.acts_row.addWidget(self.step_group)
        self.acts_row.addStretch(1)
        self.acts_row.addWidget(self.view_group)
        self.more_row.addStretch(1)
        self._views_below = False

    def _build_step_group(self) -> None:
        """The first group of the results' buttons: Previous, Next, confirming, Progress and Export."""
        self.step_group = QWidget()
        acts = self._group_layout(self.step_group)
        self.prev_button, self.next_button = QPushButton("Previous"), QPushButton("Next")
        self.prev_button.setToolTip("Go to the previous train with a difference (Shift+F3).")
        self.next_button.setToolTip("Go to the next train with a difference (F3).")
        self.prev_button.clicked.connect(lambda: self.step(-1))
        self.next_button.clicked.connect(lambda: self.step(1))
        acts.addWidget(self.prev_button)
        acts.addWidget(self.next_button)
        acts.addWidget(self._divider())
        self.confirm_button = QPushButton(choices.confirm_text(False))
        self.confirm_button.setToolTip(TIPS["confirm"])
        self.confirm_button.clicked.connect(lambda: self.toggle_confirmed())
        acts.addWidget(self.confirm_button)
        self.progress_button = QPushButton("Progress")
        self.progress_button.setAccessibleName("Save or load progress")
        self.progress_button.setToolTip(TIPS["progress"])
        progress_menu = QMenu(self.progress_button)
        progress_menu.addAction("Save progress...", self.save_progress)
        progress_menu.addAction("Load progress...", self.load_progress)
        self.progress_button.setMenu(progress_menu)
        acts.addWidget(self.progress_button)
        self.export_button = QPushButton("Export...")
        self.export_button.setToolTip(TIPS["export"])
        self.export_button.clicked.connect(lambda: self.export())
        acts.addWidget(self.export_button)

    def _build_view_group(self) -> None:
        """The second group of the results' buttons: Train route, Track map, Pop out and its window's choices."""
        self.view_group = QWidget()
        views = self._group_layout(self.view_group)
        self.route_tick = QCheckBox("Train route")
        self.route_tick.setToolTip("Show the selected train's whole planned journey from the Attune XML below the "
                                   "list and details.")
        self.route_tick.toggled.connect(self._route_toggled)
        views.addWidget(self.route_tick)
        self.route_divider = self._divider()
        views.addWidget(self.route_divider)
        self.map_button = QPushButton("Track map")
        self.map_button.setToolTip(TIPS["map"])
        self.map_button.clicked.connect(self.track_map)
        views.addWidget(self.map_button)
        self.pop_button = QPushButton("Pop out...")
        self.pop_button.setToolTip(TIPS["pop"])
        self.pop_button.clicked.connect(self.toggle_window)
        views.addWidget(self.pop_button)
        self.full_button = QPushButton("Full screen (F11)")
        self.full_button.clicked.connect(self.toggle_full_screen)
        self.full_button.setVisible(False)
        views.addWidget(self.full_button)
        self.on_top = QCheckBox("Always on top")
        self.on_top.setChecked(bool(self.window_.opts.live_window_on_top))
        self.on_top.toggled.connect(self._on_top_toggled)
        self.on_top.setVisible(False)
        views.addWidget(self.on_top)

    def _build_panes(self) -> QSplitter:
        """The list of trains and the picked train's details side by side, in a splitter not yet added."""
        split = QSplitter(Qt.Orientation.Horizontal)
        self._build_train_list(split)
        self._build_details(split)
        split.setSizes([420, 900])
        for pane in (self.listv, self.detail):
            pane.setMinimumHeight(52)
        return split

    def _build_train_list(self, split: QSplitter) -> None:
        """The list of trains, on the splitter's left."""
        from tpt_qt.sidebyside.trains import HintTree, TrainList
        self._brushes: Dict[str, Optional[QBrush]] = {}               # a list state -> its shading (this theme)
        self.trains = TrainList(self._brush, self)
        self.listv = HintTree()
        self.listv.setModel(self.trains)
        self.listv.setAccessibleName("Trains")
        self.listv.setRootIsDecorated(False)
        self.listv.setUniformRowHeights(True)
        self.listv.setAllColumnsShowFocus(True)
        self.listv.header().setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        self.listv.header().setResizeContentsPrecision(0)     # (the mark column: measured on the rows in view only)
        self.listv.selectionModel().currentChanged.connect(lambda _a, _b: self._show_selected())
        self.listv.clicked.connect(self._list_clicked)
        self.listv.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.listv.customContextMenuRequested.connect(self._list_menu)
        split.addWidget(self.listv)

    def _build_details(self, split: QSplitter) -> None:
        """The picked train's heading, details and notes, on the splitter's right."""
        from tpt_qt.sidebyside.trains import HintTreeWidget
        right = QWidget()
        rl = QVBoxLayout(right)
        rl.setContentsMargins(0, 0, 0, 0)
        rl.setSpacing(theme.GAP)
        self.head = QLabel("")
        self.head.setWordWrap(True)
        self.head.setAccessibleName("Train shown")
        self.head.setProperty("role", "subhead")
        self.head.setVisible(False)                      # (shown with a train: the empty pane says the rest)
        head_row = QHBoxLayout()                         # the train shown, and how much of it
        head_row.setContentsMargins(0, 0, 0, 0)
        head_row.addWidget(self.head, 1)
        head_row.addStretch(0)
        self.changed_only = QCheckBox("Changed rows only")
        self.changed_only.setToolTip(TIPS["changed_only"])
        self.changed_only.setChecked(bool(self.window_.opts.live_changed_only))
        self.changed_only.toggled.connect(self._changed_only_toggled)
        head_row.addWidget(self.changed_only, 0, Qt.AlignmentFlag.AlignTop)
        rl.addLayout(head_row)
        self.detail = HintTreeWidget()
        self.detail.setAccessibleName("Details")
        self.detail.setHeaderLabels([""])                # (the columns come with a comparison: no empty
        self.detail.setHeaderHidden(True)                #  heading strip before one)
        self.detail.setRootIsDecorated(True)
        self.detail.setUniformRowHeights(True)
        self.detail.header().setStretchLastSection(True)           # the last column takes the spare width
        self.detail.header().sectionResized.connect(self._column_resized)
        self._sizing = False                                         # (the app is setting the widths)
        self.detail.currentItemChanged.connect(lambda _a, _b: self._row_picked())
        self.detail.itemClicked.connect(self._detail_clicked)
        rl.addWidget(self.detail, 3)
        self.notes = QPlainTextEdit()
        self.notes.setReadOnly(True)
        self.notes.setAccessibleName("Notes")
        self.notes.setPlaceholderText("Notes on the selected train or row are shown here.")
        self.notes.setMaximumHeight(110)
        self.notes.setMinimumHeight(40)                  # (a short window takes room from the panes, not the card)
        rl.addWidget(self.notes, 1)
        split.addWidget(right)

    def _build_out_note(self, lay: QVBoxLayout) -> None:
        """What the page shows in the results' place while they are in a window of their own."""
        self.out_note = QWidget()
        out_lay = QVBoxLayout(self.out_note)
        out_lay.addStretch(1)
        out_text = QLabel("The results are shown in a window of their own.")
        out_text.setAlignment(Qt.AlignmentFlag.AlignCenter)
        out_lay.addWidget(out_text)
        self.back_button = QPushButton("Bring back")
        self.back_button.setToolTip(TIPS["back"])
        self.back_button.clicked.connect(lambda: self.bring_back())
        out_lay.addWidget(self.back_button, 0, Qt.AlignmentFlag.AlignHCenter)
        out_lay.addStretch(1)
        self.out_note.setVisible(False)
        lay.addWidget(self.out_note, 1)

    def _build_foot(self, page: QVBoxLayout) -> None:
        """The action bar at the page's foot (run, Stop, status, the refresh tick, the result bar)."""
        # ---- the action bar at the page's foot, as on the other tools
        self.run_bar = RunBar("Compare")
        self.run_bar.stop.clicked.connect(self.stop_run)
        self.status = StatusLine(READY)
        self.status.setAccessibleName("Status")
        self.auto = QCheckBox("Refresh when a file is saved")
        self.auto.setChecked(True)
        self.auto.setToolTip(TIPS["auto"])
        self.auto.toggled.connect(lambda _on: self._keep_watching())
        self.report_button = QPushButton("")             # the same files in the tool that writes them as a report
        self.report_button.setAccessibleName("Make the report")
        self.report_button.clicked.connect(self._make_report)
        self.report_button.hide()                        # (until a run: _offer_report)
        self.action_bar = ActionBar(self.run_bar, self.status, None, [self.report_button, self.auto])
        self.result_bar = self.action_bar.result
        self.run_bar.run.clicked.connect(lambda: self.run())     # (after the bar's own: its last result goes first)
        page.addWidget(self.action_bar)
        enter_runs(lambda: self.run(), *self.boxes.values())
        self.file_keys()

    def _offer_report(self) -> None:
        """'Make the report in Stock Tools...' (or Stats Pack, Timing Tools) on the action bar while a run's results
        are listed, for a task one of those tools has."""
        acts = self.window_.report_action(self.mode(), self._result_box_texts()) if self.result is not None else []
        if acts:
            self.report_button.setText(acts[0][0])
            self.report_button.setAccessibleName(acts[0][0])
        self.report_button.setVisible(bool(acts))

    def _make_report(self) -> None:
        for _words, go in self.window_.report_action(self.mode(), self._result_box_texts()):
            go()

    def _build_keys(self) -> None:
        """The results' own keys (F3, Shift+F3, Ctrl+F, Space) and the page's Ctrl+Shift+P."""
        self.window_out: Optional["OwnWindow"] = None
        for keys, fn in (("F3", lambda: self.step(1)), ("Shift+F3", lambda: self.step(-1)),
                         ("Ctrl+F", self._find_key), ("Space", lambda: self.toggle_confirmed())):
            sc = QShortcut(QKeySequence(keys), self.listv if keys == "Space" else self.results)   # (go out with it)
            sc.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
            sc.activated.connect(fn)
        pop = QShortcut(QKeySequence("Ctrl+Shift+P"), self)        # (the page's own key: menus.PAGE_SHORTCUTS)
        pop.setContext(Qt.ShortcutContext.WindowShortcut)
        pop.activated.connect(self.toggle_window)

    @staticmethod
    def _group_layout(holder: QWidget) -> QHBoxLayout:
        row = QHBoxLayout(holder)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(theme.GAP)
        return row

    def _place_options(self, stacked: bool) -> None:
        """The option ticks two to a row (three on the second), or one under the other in a narrow page (their
        words were cut off)."""
        if stacked == self._opts_stacked:
            return
        self._opts_stacked = stacked
        ol = self.opts_grid
        for w in (self.ignore, self.check, self.pax, self.hdr, self.tim):
            ol.removeWidget(w)
        if stacked:
            places = ((self.ignore, 0, 0, 1, 2), (self.check, 1, 0, 1, 2), (self.pax, 2, 0, 1, 2),
                      (self.hdr, 3, 0, 1, 1), (self.tim, 3, 1, 1, 1))
        else:
            places = ((self.ignore, 0, 0, 1, 2), (self.check, 0, 2, 1, 1), (self.pax, 1, 0, 1, 1),
                      (self.hdr, 1, 1, 1, 1), (self.tim, 1, 2, 1, 1))
        for w, r, c, rs, cs in places:
            ol.addWidget(w, r, c, rs, cs)
        for c in range(4):
            ol.setColumnStretch(c, 1 if c == 3 else 0)

    def eventFilter(self, obj, event) -> bool:
        from PySide6.QtCore import QEvent
        if obj is getattr(self, "results", None) and event.type() == QEvent.Type.Resize:
            self._reflow()
        elif obj is self.files_card and event.type() in (QEvent.Type.Resize, QEvent.Type.LayoutRequest):
            QTimer.singleShot(0, self, self._fit_card)
        return False

    def _fit_card(self) -> None:
        """The Files card exactly as tall as its rows need at its width (a short window once drew the day pills over
        their quick picks)."""
        card = self.files_card
        need = card.heightForWidth(card.width()) if card.hasHeightForWidth() else -1
        if need <= 0:
            need = card.sizeHint().height()
        if card.minimumHeight() != need or card.maximumHeight() != need:
            card.setFixedHeight(need)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._reflow()

    def _reflow(self) -> None:
        """What goes where for the width there is: the results' view buttons beside or under the others, the option
        ticks side by side or one under the other (nothing cut short in a narrow window, or a narrow pop-out)."""
        if not hasattr(self, "view_group"):
            return                                       # (still being built)
        gap = theme.GAP
        need = self.step_group.sizeHint().width() + self.view_group.sizeHint().width() + 4 * gap
        below = self.results.width() < need
        if below != self._views_below:
            self._views_below = below
            if below:
                self.acts_row.removeWidget(self.view_group)
                self.more_row.insertWidget(0, self.view_group)
            else:
                self.more_row.removeWidget(self.view_group)
                self.acts_row.addWidget(self.view_group)
        ticks = [w for w in (self.ignore, self.check) if not w.isHidden()]
        row2 = [w for w in (self.pax, self.hdr, self.tim) if not w.isHidden()]
        wide = max(sum(w.sizeHint().width() for w in ticks) + gap * 3 * len(ticks),
                   sum(w.sizeHint().width() for w in row2) + gap * 3 * len(row2))
        # (the page's width, never the card's own: ticks too wide for it made the card wider than the page, and the
        # boxes' Browse... buttons went off its edge)
        across = min(self.files_card.width(), self.page_scroll.width() - 2 * theme.PAGE_PAD)
        inside = across - 2 * theme.CARD_PAD - gap * 2
        shown_on = self if inside < SMALL_CARD else None       # (a small window: only the labels this task shows)
        if shown_on is not None or self.label_column.shown_on is not None:
            self.label_column.shown_on = shown_on
            self.label_column.refit()
        self.label_column.fit(LABEL_MOST, inside, self.days.days.sizeHint().width())
        room = inside - self.label_column.width
        self._place_options(room < wide)
        least = max(self.ignore.sizeHint().width(), self.check.sizeHint().width(),
                    self.hdr.sizeHint().width() + self.tim.sizeHint().width() + gap * 3)
        grid = self.files_grid
        first = 0 if room < least else 1                 # (still too wide in line with the boxes: from the card's edge)
        if first != self._opts_first:
            self._opts_first = first
            row = grid.getItemPosition(grid.indexOf(self.opts_box))[0]  # type: ignore[index]
            grid.removeWidget(self.opts_box)
            grid.addWidget(self.opts_box, row, first, 1, 3 - first)

    @staticmethod
    def _divider() -> QFrame:
        """A thin upright line between groups of the results' buttons."""
        line = QFrame()
        line.setFrameShape(QFrame.Shape.VLine)
        line.setFrameShadow(QFrame.Shadow.Plain)
        line.setProperty("role", "divider")
        line.setFixedWidth(1)
        line.setAccessibleName("Divider")
        return line

    def _paint_icons(self) -> None:
        """Previous and Next with the track map's arrows, in the theme's text colour (again after a change of theme)."""
        from tpt_qt import icons
        ink = self.window_.colours().get("fg", "#202020")
        self.prev_button.setIcon(icons.icon("previous", ink, 16, 4))
        self.next_button.setIcon(icons.icon("next", ink, 16, 4))

    def _recent(self, key: str):
        def get() -> List[str]:          # (network files are looked at on a helper thread: widgets.present_now)
            exts = next((e for k, _l, e, _m in FILES[self.mode()] if k == key), ())
            return self.window_.recent_files(f"live_{key}", exts, choices.recent_type(self.mode(), key))
        return get

    def _choose(self, parent: QWidget, key: str):
        spec = next((s for s in FILES[self.mode()] if s[0] == key), None)
        if spec is None:
            return ""
        _k, label, exts, many = spec
        kinds = type_words(exts)
        filters = f"{kinds} files ({' '.join('*' + e for e in exts)});;All files (*.*)"
        start = start_folder(parent, self.window_.opts.live_folder)
        title = "Choose the " + file_label(label)
        got: Any = (QFileDialog.getOpenFileNames(parent, title, start, filters)[0] if many
                    else QFileDialog.getOpenFileName(parent, title, start, filters)[0])
        first = got[0] if isinstance(got, list) and got else got if isinstance(got, str) else ""
        if first:
            self.window_.opts.live_folder = os.path.dirname(os.path.normpath(first))
        return got

    # ================================================================================================ the task
    def mode(self) -> str:
        return self.task_box.mode() or "cwn"

    def set_mode(self, mode: str) -> None:
        self.task_box.show_mode(mode)
        if mode != self._mode_now:
            self._mode_changed()

    def _task_picked(self) -> None:
        mode = self.mode()
        self.task_box.show_mode(mode)
        if mode != self._mode_now:
            self._mode_changed()
            self.timetable_line.task_picked()

    def task_name(self) -> str:
        """The task's words in the Task list (the finish title's and the notification's)."""
        mode = self.mode()
        return next((lab for _g, ms in MODE_GROUPS for m, lab in ms if m == mode), NAME)

    def end_titles(self) -> Tuple[str, str]:
        """A finished run's title and a failed one's, as the tool page making the same comparison says them."""
        from rstools.sidebyside import crosslinks
        link = crosslinks.for_live(self.mode())
        name = self.task_name()
        return crosslinks.end_titles(link) if link is not None else (finish_title(name), f"{name} failed")

    def _mode_changed(self) -> None:
        before, mode = self._mode_now, self.mode()
        self._mode_now = mode
        was, now = choices.others_box(before), choices.others_box(mode)
        if was and was != now:                       # the shared list is not carried into another kind of box
            self._quietly(self.boxes[was], "")
        self.window_.opts.live_mode = mode
        self.result_bar.hide()                       # (the last run's result is another task's)
        self.run_bar.set_run_text(choices.run_text(mode, self.task_name()))
        spec = {s[0]: s for s in FILES[mode]}
        order = [s[0] for s in FILES[mode]] + [k for k in ALL_BOXES if k not in spec]
        for r, key in enumerate(order):                     # the boxes in the task's own order
            label, box = self.labels[key], self.boxes[key]
            self.files_grid.removeWidget(label)
            self.files_grid.removeWidget(box)
            self.files_grid.addWidget(label, r, 0, Qt.AlignmentFlag.AlignVCenter)      # (as Form.add_row places it)
            self.files_grid.addWidget(box, r, 1, 1, 2)
        for key in ALL_BOXES:
            on = key in spec
            box = self.boxes[key]
            for w in (self.labels[key], box):
                w.setVisible(on)
            if on:
                _k, text, _exts, many = spec[key]
                self.labels[key].setText(text)               # (the form's colon rule; '(optional)' is in the words)
                box.set_label(text, multi=many)              # its names, 'Drop files here' and Add... for several
                if key != now and box.text() and not choices.fits(mode, key, box.text()):
                    box.set_text("")
            else:
                self.labels[key].setText(WIDEST[key])
            box.setToolTip(OTHERS_TIP if key == now else "")
        self._show_others()                                  # (the shared list, whatever the box held before)
        look = choices.layout(mode)
        self.form.set_row_visible("days", look.days)
        self.pax.setVisible(look.passenger)
        self.hdr.setVisible(look.checks)
        self.tim.setVisible(look.checks)
        self.ignore.setVisible(look.paired)
        self.ignore.setText(choices.tick_texts(mode)[0])
        self.check.setText(choices.tick_texts(mode)[1])
        one = choices.items_word(mode)[:-1]                     # (train / item)
        self.trains.set_item_heading(one.capitalize())
        self.trains.words = lambda text: choices.worded(text, mode)        # (its two mark tooltips)
        tipped: Tuple[Tuple[QWidget, str], ...] = (
            (self.confirm_button, "confirm"), (self.auto, "auto"), (self.progress_button, "progress"),
            (self.export_button, "export"), (self.changed_only, "changed_only"))
        for widget, key in tipped:
            set_tip(widget, choices.worded(TIPS[key], mode))    # (also while greyed with a reason)
        named: Tuple[Tuple[QWidget, str], ...] = ((self.listv, "Trains"), (self.head, "Train shown"))
        for shown, name in named:                               # (the two counts' names follow their own text)
            shown.setAccessibleName(choices.worded(name, mode))
        self.prev_button.setToolTip(f"Go to the previous {one} with a difference (Shift+F3).")
        self.next_button.setToolTip(f"Go to the next {one} with a difference (F3).")
        self.find_box.setPlaceholderText(choices.find_hint(mode))
        self.notes.setPlaceholderText(f"Notes on the selected {one} or row are shown here.")
        self.check.setVisible(look.paired)
        self.opts_box.setVisible(look.options)
        self._align_days_label()
        self._reflow()
        self._show_uses()
        self._clear()
        self._show_route_tick()
        self._borrow_files()
        self._files_changed()

    def _align_days_label(self) -> None:
        """'Days:' level with the day pills' words (the picker under it is taller than one row)."""
        self.days_label.setContentsMargins(0, 0, 0, 0)
        for part in (self.days.days, *self.days.picks):  # (never squeezed: pills and picks drew over each other)
            part.setMinimumHeight(0)
            part.setMinimumHeight(part.sizeHint().height())
        pad = max(0, (self.days.days.sizeHint().height() - self.days_label.sizeHint().height()) // 2)
        self.days_label.setContentsMargins(0, pad, 0, 0)

    def refont(self) -> None:
        """After a change of text size: the days' label level with the pills again, and the rows refitted."""
        self._align_days_label()
        self._reflow()

    def _show_uses(self) -> None:
        """The note saying which other page's choices the task follows (Stock Tools' spacing tick, the Stats Pack
        page's days, fleets and reports), with a button to that page."""
        text, key = choices.uses_note(self.mode(), self._ignore_spacing(), self._next_day_from(),
                                      self._split_choices(), self._count_diagrams(), self._schedule_choices())
        self.uses_note.setText(text)
        self._uses_page = key
        from rstools.sidebyside.crosslinks import TOOL_NAMES
        name = TOOL_NAMES.get(key, "")
        self.uses_link.setText(f"Show {name}" if name else "")
        self.uses_link.setAccessibleName(f"Show {name}" if name else "Show the page")
        self.uses_link.setToolTip(f"Show the {name} page, to change its choices." if name else "")
        self.uses_row.setVisible(bool(text))

    def _to_page_used(self) -> None:
        if self._uses_page:
            self.window_.show_tool(self._uses_page)

    def _files_elsewhere(self, mode: str) -> Dict[str, str]:
        """The files of the same check on the Stock Tools or Timing Tools tab, if built (nothing is built for it),
        each in its own box (rstools.sidebyside.crosslinks): a CWN comparison's while Stock Tools shows it, a Timing
        Tools comparison's while that tab shows it, and the Section 4, associations checks' and changes
        sheet's always."""
        from rstools.sidebyside import crosslinks
        link = crosslinks.for_live(mode)
        page = getattr(self.window_, "made", {}).get(link.tool) if link is not None else None
        if link is None or page is None or link.tool == "stats":
            return {}
        try:
            shown = page.mode() == link.mode
            if (link.tool == "stock" and (mode != "cwn" or not shown)) or \
                    (link.tool == "timing" and not shown and link.mode not in ("section4", "associations",
                                                                                "tovr")):
                return {}
            return crosslinks.live_files(link, page.box_texts())
        except (AttributeError, KeyError):
            return {}

    def fill_boxes(self, files: Dict[str, str]) -> None:
        """Files put in the task's boxes by key (FILES), as a tool page's 'Browse side by side' gives
        them, without running (F5 does); the options are kept, and the last result bar goes (another run's)."""
        self.result_bar.hide()
        for key, text in files.items():
            if key in self.boxes:
                self.boxes[key].set_text(text)
        self._share_others()          # at once: the other pages follow the shared list (opts.other_files)

    def _result_box_texts(self) -> Dict[str, str]:
        """The last run's files by box, as box texts (for its 'Make the report in ...' button)."""
        return {k: SEP.join(paths) for k, paths in self._result_files.items()}

    def _borrow_files(self) -> None:
        if self.running:
            return
        mode = self.mode()
        for key, text in choices.borrowed(mode, self._boxes(), self._files_elsewhere(mode)).items():
            self.boxes[key].set_text(text)

    def showEvent(self, event) -> None:
        super().showEvent(event)
        if not self.running:
            self._show_others()                      # the shared other operators' files as another page left them
        self._borrow_files()                         # the tab shown: the files just used elsewhere
        self._show_uses()                            # (Stock Tools' spacing tick may have changed meanwhile)

    def _boxes(self) -> Dict[str, str]:
        return {k: self.boxes[k].text() for k in choices.boxes_of(self.mode())}

    def _files_changed(self) -> None:
        if self._not_found and self.status.text() == self._not_found:
            self.status.setText(READY)               # (the files have been changed since it was said)
        self._not_found = ""
        self._days_known = set()
        self.watching = {}
        self._days_unknown()
        self._days_token += 1                        # (a reading of the files before is no longer wanted)
        if self.mode() == "cwn":
            self.days_note.setText(choices.DAYS_LATER)
            self.days_timer.start(DAYS_AFTER_MS)

    def _read_days(self) -> None:
        """Which days the two CWNs cover, read on a helper thread once both are chosen (as Stock Tools does:
        cwn_compare.stock_jobs.cwn_days), so days can be picked before Compare."""
        if self.mode() != "cwn" or self.running:
            return
        paths = [self.boxes[k].text() for k in ("a", "b")]
        if not all(seems_file(p) for p in paths):
            self.days_note.setText(choices.DAYS_LATER)
            return
        from cwn_compare import stock_jobs
        self._days_token += 1
        token, cache, q = self._days_token, dict(self._days_cache), self.days_q
        self.days_note.setText(choices.DAYS_READING)
        workers.start(lambda: stock_jobs.cwn_days(paths, cache, token, q), "tpt-live-days")

    def _days_read(self, token: int, found: Dict[str, Any]) -> None:
        if token != self._days_token or self.running or self.mode() != "cwn":
            return                                   # (files changed since, or a run finds them itself)
        days: Set[int] = set()
        for path, hit in found.items():
            if hit:
                self._days_cache[path] = hit
                days |= set(hit[1])
        if not days:
            self.days_note.setText(choices.days_note(None))   # (Compare reads them again)
            return
        self._set_days(days)

    def _days_unknown(self) -> None:
        """The days greyed and all chosen, as in Stock Tools: every day is compared until the CWNs' own are known."""
        self.days.set_chosen(range(7))
        self.days.setEnabled(False)
        self.days.offer_picks(False)

    def _set_days(self, known: Set[int]) -> None:
        """The days the CWNs cover offered (all ticked), the rest greyed."""
        self._days_known = set(known)
        self.days.set_chosen(sorted(known))
        self.days.set_enabled_keys(sorted(known))
        self.days.setEnabled(bool(known))
        self.days.offer_picks(bool(known))
        self.days_note.setText(choices.days_note(set(known)))

    def take_files(self, paths: Sequence[str], target=None) -> None:
        if self.drops_wait():
            return
        key = target if isinstance(target, str) else None
        placed = choices.place_files(self.mode(), [os.path.normpath(p) for p in paths if os.path.isfile(p)],
                                     self._boxes(), key)
        if placed.warning:
            self.result_bar.say(placed.warning, state="warn")
            return
        for k, text in placed.files.items():
            if self.boxes[k].text() == text:
                self._files_changed()            # the same file dropped again: as a new one
            self.boxes[k].set_text(text)
        self._share_others()                     # (even while the box has the focus: a drop is no typing)
        if placed.status:
            self.status.setText(placed.status)

    # ================================================================================================ other operators
    def _quietly(self, box: FileBox, text: str) -> None:
        """A box set without its change going to the shared list (it is being set from it, or emptied)."""
        following, self._following = self._following, True
        try:
            box.set_text(text)
        finally:
            self._following = following

    def _show_others(self) -> None:
        """The task's Other operators box shows the list of other operators' files every tool shares."""
        key = choices.others_box(self.mode())
        if not key:
            return
        shared = list(self.window_.opts.other_files or [])
        if choices.others_list(self.boxes[key].text()) != shared:
            self._quietly(self.boxes[key], SEP.join(shared))

    def _set_others(self, paths: Sequence[str]) -> None:
        """The shared list changed from this page (every page showing it follows: option_changed)."""
        share_other_files(self.window_, paths)
        self._show_others()

    def _share_others(self, key: str = "") -> None:
        """The Other operators box's files saved as the shared list (`key`: the box that finished editing)."""
        mine = choices.others_box(self.mode())
        if mine and not self._following and key in ("", mine):
            self._set_others(choices.others_list(self.boxes[mine].text()))

    def _others_edited(self, key: str) -> None:
        """Files added, dropped, chosen or cleared go in the shared list at once; typed ones when the typing ends
        (_share_others), not at each key."""
        if not self._following and not typing_in(self.boxes[key].edit):
            self._share_others(key)

    def _shared_changed(self, key: str) -> None:
        if key == "other_files" and alive(self):
            self._show_others()

    def _view_options(self) -> Dict[str, bool]:
        return {"auto": self.auto.isChecked(), "ignore_source_only": self.ignore.isChecked(),
                "check": self.check.isChecked(), "passenger_only": self.pax.isChecked(),
                "check_header": self.hdr.isChecked(), "check_timing": self.tim.isChecked()}

    def _option_changed(self, name: str, on: bool) -> None:
        setattr(self.window_.opts, name, bool(on))
        self.window_.save_app_settings()
        if self.result is not None:
            self.run(rerun=True)

    # ================================================================================================ saved settings
    def get_state(self) -> dict:
        return choices.saved_state(self.mode(), self._boxes(), self._view_options())

    def set_state(self, s: dict) -> None:
        modes = {m for _g, ms in MODE_GROUPS for m, _l in ms}
        mode = task_now("live", s.get("mode"))
        if mode in modes:
            self.set_mode(mode)
        files, opts = choices.from_state(s, self.pax.isChecked())
        others = choices.others_box(self.mode())
        for k, v in files.items():
            if k in self.boxes and k != others:
                self.boxes[k].set_text(v)
        named = choices.saved_others(self.mode(), files)
        if named:                                    # (one naming none leaves the shared list as it is)
            self._set_others(named)
        for tick, key in ((self.auto, "auto"), (self.ignore, "ignore_source_only"), (self.check, "check"),
                          (self.pax, "passenger_only"), (self.hdr, "check_header"), (self.tim, "check_timing")):
            tick.blockSignals(True)
            tick.setChecked(opts[key])
            tick.blockSignals(False)
        self._view_changed()

    @staticmethod
    def files_in_state(s: dict) -> List[str]:
        return choices.files_in_state(s)

    def clear_inputs(self) -> None:
        for box in self.boxes.values():
            box.set_text("")
        self._clear()

    # ================================================================================================ days
    def _days_changed(self) -> None:
        known = self._days_known
        if known and not ({int(k) for k in self.days.chosen()} & known):
            if not self.running:
                self.status.setText(choices.NO_DAYS)
            return
        if self.result is not None:
            self.run(rerun=True)

    def _days(self) -> Optional[List[int]]:
        return choices.days_shown(self.mode(), self._days_known, {int(k) for k in self.days.chosen()})

    # ================================================================================================ the run
    def run(self, refresh: bool = False, rerun: bool = False) -> None:
        """Compare (F5); refresh: again after a compared file was saved (what changed is marked); rerun: again with
        new days or options (nothing marked: no file changed)."""
        kind = choices.RERUN if rerun else choices.REFRESHED if refresh else choices.COMPARED
        if self.running:
            if kind != choices.COMPARED:
                self._again = choices.RERUN if choices.RERUN in (self._again, kind) else kind
            return
        mode = self.mode()
        self._share_others()                             # (typed in the box and not yet in the shared list)
        boxes = self._boxes()
        texts = [str(v) for v in boxes.values()]

        def check() -> Tuple[Dict[str, List[str]], str, str, Dict[str, watch.Stamp]]:
            """The files, what stops the run and its box, and each file as it is now."""
            files, problem = choices.files_for_run(mode, boxes)
            if problem:
                return files, problem, choices.problem_box(mode, boxes), {}
            return files, "", "", {p: watch.stamp(p) for ps in files.values() for p in ps}
        self.look_first(texts, check, lambda found: self._start(mode, kind, *found))

    def _start(self, mode: str, kind: str, files: Dict[str, List[str]], problem: str, key: str,
               stamps: Dict[str, watch.Stamp]) -> None:
        """The run itself, once its checks are done (run): what they found."""
        if mode != self.mode():                          # (another task chosen while a network drive was looked at)
            self._again = ""
            self.status.setText(READY)
            return
        if problem:
            self._again = ""
            if kind == choices.COMPARED:                # said on the page, the cursor put in the box at fault
                from rstools.run_texts import NOT_RUN, problem_parts
                self._clear()                               # (the list was another run's)
                self.status.setText(NOT_RUN)
                first, rest = problem_parts(problem)
                self.result_bar.say(first, rest, state="warn")
                if key in self.boxes:
                    self.boxes[key].edit.setFocus()
            return
        if kind == choices.COMPARED:
            self.result_bar.hide()                     # (what it said was of the run before)
            self._remember()
            for key, paths in files.items():
                self.window_.add_recent(f"live_{key}", *paths[:1])
        self.begin_run("Refreshing..." if kind == choices.REFRESHED
                       else "Checking..." if not choices.layout(mode).paired else "Comparing...")
        self.run_bar.bar.setValue(50)                  # (a comparison does not know its length: _step moves it on)
        days = self._days()
        seats = pack = None
        if mode in STATS_MODES:                       # the Stats Pack tab's choices (built for it if need be)
            from rstools.statspack import choices as sp
            stats = self.window_.page("stats")
            seats, pack = sp.seat_state(stats._state()), stats.pack_state()
        extra = choices.run_options(mode, self._view_options(), self._ignore_spacing(), seats, pack,
                                    self._next_day_from(), self._split_choices(), self._show_maint(),
                                    self._count_diagrams(), self._schedule_choices())
        known_needed = mode == "cwn" and not self._days_known
        q = self.q

        def work() -> None:
            from rstools import errorlog
            from rstools.errors import user_errors
            from rstools.sidebyside.adapters import compute
            try:
                res = compute(mode, files, days, log=lambda m: q.put(("step", m)), **extra)
                sigs = {it.key: it.signature() for it in res.items}      # (here: slow for a big comparison)
                known = None
                if known_needed:
                    from cwn_compare.days import days_of_files
                    known = days_of_files(files[key][0] for key in ("a", "b"))
                q.put(("done", mode, res, kind, stamps, known, files, sigs))
            except Exception as exc:              # readable messages from the readers; else logged
                msg = str(exc) if isinstance(exc, user_errors()) else errorlog.describe(exc)
                q.put(("error", msg, kind == choices.REFRESHED, stamps))
        self.start_run(work)

    def _next_day_from(self) -> str:
        """Stock Tools' 'Next-day workings from' as it is shown now (else as saved): 'attune' or 'berths'."""
        stock = getattr(self.window_, "made", {}).get("stock")
        box = getattr(stock, "next_from", None)
        got = box.currentData() if box is not None else getattr(self.window_.opts, "berth_next", "attune")
        return got if got in ("attune", "berths") else "attune"

    def _show_maint(self) -> bool:
        """Stock Tools' 'Show MAINT units' as it is shown now (else as saved)."""
        stock = getattr(self.window_, "made", {}).get("stock")
        tick = getattr(stock, "maint", None)
        return tick.isChecked() if tick is not None else bool(getattr(self.window_.opts, "berth_maint", False))

    def _split_choices(self) -> dict:
        """Stock Tools' date splits report and merge check choices as shown now (else as saved): show_staggers,
        operators (the two share them), merge_days."""
        stock = getattr(self.window_, "made", {}).get("stock")
        if stock is not None and hasattr(stock, "split_staggers"):
            return {"show_staggers": stock.split_staggers.isChecked(), "operators": stock.split_ops.chosen(),
                    "merge_days": (stock.merge_days.chosen() or ["neighbours"])[0]}
        o = self.window_.opts
        return {"show_staggers": bool(getattr(o, "split_staggers", False)),
                "operators": list(getattr(o, "split_operators", []) or []),
                "merge_days": getattr(o, "merge_days", "neighbours")}

    def _schedule_choices(self) -> dict:
        """Timing Tools' date and STP tick for the check against Network Rail's timetable, as shown now (else as
        saved)."""
        if self.mode() != "schedule":
            return {}
        timing = getattr(self.window_, "made", {}).get("timing")
        if timing is not None and hasattr(timing, "nr_day"):
            return choices.schedule_choices({"nr_day": timing.nr_day.text(), "nr_stp": timing.nr_stp.isChecked()})
        from rstools.timetable.choices import saved_choices
        return choices.schedule_choices(saved_choices())

    def _ignore_spacing(self) -> bool:
        """Stock Tools' 'Ignore differences only in spacing or punctuation' as it is shown now (else as saved)."""
        stock = getattr(self.window_, "made", {}).get("stock")
        tick = getattr(stock, "loose", None)
        return bool(tick.isChecked()) if tick is not None else bool(getattr(self.window_.opts, "ignore_spacing", True))

    def _count_diagrams(self) -> bool:
        """Stock Tools' 'Count unit diagram changes' for two CWNs as it is shown now (else as saved)."""
        stock = getattr(self.window_, "made", {}).get("stock")
        tick = getattr(stock, "count_diagrams", None)
        return bool(tick.isChecked()) if tick is not None else bool(getattr(self.window_.opts, "count_diagrams", False))

    def _step(self, _message: str) -> None:
        value = self.run_bar.bar.value()
        self.run_bar.bar.setValue(value + (900 - value) // 3)

    def _show_results(self) -> None:
        """The page scrolled to a run's results, when a short window or large text has them below its foot."""
        bar = self.page_scroll.verticalScrollBar()
        foot = self.results.geometry().bottom()
        if self.window_out is None and foot > bar.value() + self.page_scroll.viewport().height():
            bar.setValue(min(self.results.y(), bar.maximum()))

    def _finished(self, how: str = "done") -> None:
        """The page after a run (runpage.RunPage._finish), the bar emptied, and any run asked for meanwhile."""
        self._finish(how)
        self.run_bar.bar.setValue(0)
        if self._again:
            again, self._again = self._again, ""
            QTimer.singleShot(50, self, lambda: self.run(refresh=again == choices.REFRESHED,
                                                         rerun=again == choices.RERUN))

    def _loaded(self, mode, res, kind, stamps, known, files=None, sigs=None) -> None:
        self._finished()
        if mode != self.mode():
            self.status.setText(READY)
            return
        if files and files != choices.files_now(mode, self._boxes()):
            self._clear()
            self.status.setText("The files were changed. Press F5 to run again.")
            return
        if sigs is None:
            sigs = {it.key: it.signature() for it in res.items}
        refresh = kind == choices.REFRESHED
        old, self._sigs = (self._sigs if refresh else {}), dict(sigs)
        self._result_files = dict(files or {})
        self.raw = res
        self.result = res = self._viewed(res, mode)
        self.items = {it.key: it for it in res.items}
        self._restore_progress(mode, files or {})
        self.fresh = {k for k in self.items if old.get(k) != sigs.get(k)} if refresh else set()
        gone = len(set(old) - set(sigs)) if refresh else 0
        self.watching = dict(stamps)
        self._gone = ()
        self._keep_watching()
        if not refresh and self.window_out is None:
            QTimer.singleShot(0, self, self._show_results)
        if known is not None:
            self._set_days(set(known))
        diffs = choices.differences(res.items)
        self.status.setText(choices.loaded_text(kind, time.strftime("%H:%M:%S"), time.monotonic() - self._started,
                                                len(res.items), len(self.fresh), diffs, len(res.warnings),
                                                len(self.confirmed), gone, choices.items_word(mode)[:-1],
                                                not choices.layout(mode).paired))
        self._show_warnings()
        self._offer_report()
        cols = list(res.columns)
        self._sizing = True                                       # (Qt resizes the old last column: not by hand)
        try:
            self.detail.setColumnCount(len(cols) + 1)
            self.detail.setHeaderLabels([""] + cols)              # the change mark first (IMP-15)
            self.detail.setHeaderHidden(False)
        finally:
            self._sizing = False
        self._size_columns(cols, choices.column_texts(res))
        self._fill_list()
        if kind == choices.COMPARED:
            title, summary = self.end_titles()[0], choices.finish_summary(mode, len(res.items), diffs)
            look = choices.to_look_at(mode, res)
            if look:
                said = self.status.text()
                self.tell(title, summary, look)
                self.status.setText(said)              # (its own words: when, how many, what differs)
            else:                                      # (the status line and the list say it: no bar over them)
                self.window_.notify_done(title, summary)
                self.window_.show_status("")           # (nor a third time at the window's foot)

    def _failed(self, msg: str, refresh: bool, stamps) -> None:
        self._finished("failed")
        if refresh:                          # e.g. a file saved while half-written: try later
            self.watching.update(stamps)
            self._keep_watching()
            self.status.setText(choices.refresh_failed_text(time.strftime("%H:%M:%S"), msg))
            return
        from rstools import run_texts
        self.status.setText(run_texts.FAILED)
        title = self.end_titles()[1]
        self.notify_end(title, (msg.splitlines() or ["Failed"])[0], False)
        self.result_bar.fail(title, msg[:1500])          # (on the page, never a message box)

    def _stopped(self, _saved: Sequence[str] = ()) -> None:
        self._again = ""
        self._finished("stopped")
        self.status.setText("Stopped.")

    # ================================================================================================ the list
    def _view_changed(self) -> None:
        want = choices.filter_after_check(self.check.isChecked(), self.filter_box.currentText())
        if want != self.filter_box.currentText():
            self.filter_box.setCurrentText(want)
        if self.raw is None:
            return
        self.result = self._viewed(self.raw, self.mode())
        self.items = {it.key: it for it in self.result.items}
        self.fresh &= set(self.items)
        self._show_warnings()
        self._fill_list()

    def _viewed(self, raw, mode: str):
        paired = choices.layout(mode).paired
        return view(raw, paired and self.ignore.isChecked(), self.check.isChecked() or not paired,
                    choices.items_word(mode))

    def _show_warnings(self) -> None:
        """The comparison's notes (e.g. days a file does not cover) over the list, all of them in its tooltip (the
        note hides itself while it has none)."""
        gone = watch.gone_text(self._gone) if self.result is not None else ""
        text, full = choices.warnings_text([gone] + list(self.result.warnings if self.result is not None else []))
        self.warn_note.setText(text)
        self.warn_note.setToolTip(full)

    def _visible(self):
        return listing.visible(self.items.values(), self.filter_box.currentText(), self.find_box.text(), self.fresh,
                               self.confirmed, self.reopened)

    def _fill_list(self) -> None:
        """The trains for the filter and search, at once (the list's model gives Qt only the rows in view)."""
        keep = self._selected_key()
        self.trains.clear()
        rows: List[Any] = []
        total = 0
        for it in self._visible():
            total += 1
            if len(rows) < MAX_LIST:
                rows.append(it)
        self.count_label.setText(choices.count_text(total, len(self.items), len(rows)))
        self.progress_label.setText(listing.progress_text(self.items, self.confirmed, self.reopened))
        from tpt_qt.sidebyside.trains import Row
        self.trains.set_rows([Row(it.key, listing.tick(it.key, self.confirmed, self.reopened), it.group, it.label,
                                  it.status, it.state, it.key in self.fresh) for it in rows])
        for col in (1, 2):                                     # (the group and train as wide as their words, up to
            self.listv.resizeColumnToContents(col)             # a point: the Result column has the rest)
            if self.listv.columnWidth(col) > MAX_LIST_COLUMN:
                self.listv.setColumnWidth(col, MAX_LIST_COLUMN)
        self._show_hints()
        want = keep if keep and self.trains.row_of(keep) >= 0 else (rows[0].key if rows else None)
        if want is not None:
            self._select(want)
        else:
            self.detail.clear()
            self._show_head(None)
            self._set_notes([])
            self._confirm_label()

    def _show_hints(self) -> None:
        """What the empty list and details pane say (before a run, nothing found, no differences, nothing matching
        the search), and the result's buttons greyed, saying why, until there is something to act on."""
        mode, ran = self.mode(), self.result is not None
        listed = self.trains.rowCount()
        self.listv.set_hint("" if listed else choices.empty_text(mode, ran, len(self.items),
                                                                 self.filter_box.currentText(), self.find_box.text()))
        self.detail.set_hint(choices.detail_hint(mode, ran, listed))
        why = choices.before_run_why(mode)
        set_enabled(self.export_button, bool(self.items), why if not ran else "Nothing is listed to export.")
        for b in (self.prev_button, self.next_button):
            set_enabled(b, listed > 0, why if not ran else "Nothing is listed.")

    def _show_head(self, it) -> None:
        """The heading over the details: the train shown and its result (hidden while none is)."""
        self.head.setText(f"{it.label} ({it.group}): {it.status}" if it is not None else "")
        self.head.setVisible(it is not None)

    def _brush(self, state: str) -> Optional[QBrush]:
        """A list row's shading for its state, made once per theme (each row drawn asks for it: working out the
        colours, Windows' accent read from the registry, for every row made a long list slow to search)."""
        if state not in self._brushes:
            key = STATE_COLOUR.get(state)
            colours = self.window_.colours()
            self._brushes[state] = QBrush(QColor(colours[key])) if key is not None and key in colours else None
        return self._brushes[state]

    def _select(self, key: Optional[str]) -> bool:
        """Pick the train in the list (and bring it into view); False when it is not listed."""
        r = self.trains.row_of(key)
        if r < 0:
            return False
        at = self.trains.index(r, 0)
        self.listv.setCurrentIndex(at)
        self.listv.scrollTo(at)
        return True

    def _selected_key(self) -> str:
        at = self.listv.currentIndex()
        return self.trains.key_at(at.row()) if at.isValid() else ""

    def keys_listed(self) -> List[str]:
        return self.trains.keys()

    def step(self, direction: int) -> None:
        from rstools.sidebyside.model import step_target
        keys = self.keys_listed()
        every = not self.check.isChecked() or self.filter_box.currentText() not in DIFF_FILTERS
        k = step_target(keys, {k: self.items[k].state for k in keys if k in self.items}, self._selected_key(),
                        direction, every)
        if k is not None:
            self._select(k)

    def _find_key(self) -> None:
        self.find_box.setFocus()
        self.find_box.selectAll()

    # ================================================================================================ details
    def _changed_only_toggled(self, on: bool) -> None:
        self.window_.opts.live_changed_only = bool(on)
        self._show_selected()

    def _show_selected(self) -> None:
        it = self.items.get(self._selected_key())
        self.detail.clear()
        self._confirm_label()
        if it is None or self.result is None:
            self._show_head(None)
            return
        self._show_head(it)
        width = len(self.result.columns)
        shown = choices.shown_rows(it, self.changed_only.isChecked())
        details = choices.details_rows(it)
        parent: Optional[QTreeWidgetItem] = None
        if details and (not self.changed_only.isChecked() or any(r in shown for r in details)):
            is_open = bool(self.window_.opts.live_details_open)
            heading = choices.details_heading(details, is_open, width, choices.DETAILS_TITLES[0])
            parent = self._detail_item(heading, CHANGED if any(r.state not in (SAME, "muted") for r in details)
                                       else SAME, None)
            parent.setData(0, Qt.ItemDataRole.UserRole, "details")
            parent.setExpanded(is_open)
        for row in shown:
            item = self._detail_item(marked(row.cells, width, row.state), row.state,
                                     parent if row.group == "details" else None)
            item.setData(0, Qt.ItemDataRole.UserRole + 1, list(row.cells))
        if self.changed_only.isChecked() and it.rows and not shown:
            self._detail_item(marked([choices.SAME_ROWS], width, SAME), "muted", None)
        self._item_notes = choices.item_notes(it)
        self._set_notes(self._item_notes)
        if self._route_on():
            self.route_pane.show_item(it)

    def _detail_item(self, values: Sequence[Any], state: str, parent: Optional[QTreeWidgetItem]) -> QTreeWidgetItem:
        cells = [str(values[-1])] + [str(v) for v in values[:-1]]      # the mark (last value) shown first
        item = QTreeWidgetItem(cells)
        brush = self._brush(state)
        if brush is not None:
            for c in range(len(cells)):
                item.setBackground(c, brush)
        if state == "muted":
            if "muted text" not in self._brushes:    # (made once per theme, as _brush: never for every row)
                self._brushes["muted text"] = QBrush(QColor(self.window_.colours().get("d_muted", "#888888")))
            muted = self._brushes["muted text"]
            assert muted is not None
            for c in range(len(cells)):
                item.setForeground(c, muted)
        if parent is None:
            self.detail.addTopLevelItem(item)
        else:
            parent.addChild(item)
        return item

    def _detail_clicked(self, item: QTreeWidgetItem, _column: int) -> None:
        if item.data(0, Qt.ItemDataRole.UserRole) == "details":
            self.window_.opts.live_details_open = not bool(self.window_.opts.live_details_open)
            self.window_.save_app_settings()
            self._show_selected()

    def _row_picked(self) -> None:
        item = self.detail.currentItem()
        if item is None or self.result is None:
            return
        if item.data(0, Qt.ItemDataRole.UserRole) == "details":
            self._set_notes([choices.DETAILS_NOTE, ""] + self._item_notes)
            return
        cells = item.data(0, Qt.ItemDataRole.UserRole + 1)
        if cells:
            self._set_notes(choices.row_notes(self.result.columns, cells, self._item_notes))

    def _set_notes(self, lines: Sequence[str]) -> None:
        self.notes.setPlainText("\n".join(lines))

    # ================================================================================================ confirming
    def _list_clicked(self, at) -> None:
        if at.isValid() and at.column() == 0:
            self.toggle_confirmed(self.trains.key_at(at.row()))

    def toggle_confirmed(self, key: str = "") -> None:
        from rstools.sidebyside.progress import fingerprint
        key = key or self._selected_key()
        it = self.items.get(key)
        if it is None:
            return
        if key in self.confirmed:
            del self.confirmed[key]
        else:
            self.confirmed[key] = fingerprint(it)
            self.reopened.discard(key)
        self.trains.set_tick(key, listing.tick(key, self.confirmed, self.reopened))
        self.progress_label.setText(listing.progress_text(self.items, self.confirmed, self.reopened))
        self._confirm_label()
        self.autosave_timer.start(800)

    def _confirm_label(self) -> None:
        key = self._selected_key()
        self.confirm_button.setText(choices.confirm_text(key in self.confirmed))
        why = (choices.before_run_why(self.mode()) if self.result is None
               else choices.worded(NO_SELECTION, self.mode()))
        set_enabled(self.confirm_button, key in self.items, why)

    def _restore_progress(self, mode: str, files: Dict[str, List[str]]) -> None:
        from rstools.sidebyside.progress import comparison_id, load_auto, reconcile
        ident = comparison_id(mode, files) if files else ""
        self._ticks_for = (mode, dict(files))
        if self._save_loaded and ident == self._progress_for:
            self._save_loaded = False
            self.autosave_timer.start(800)
        if ident != self._progress_for:
            self._progress_for = ident
            saved = load_auto(mode, files) if files else None
            self.confirmed = dict(saved["confirmed"]) if saved else {}
            self.reopened = set(saved["changed"]) if saved else set()
        kept, changed = reconcile(self.confirmed, self.items.values())
        if changed:
            self.confirmed = kept
            self.reopened |= changed
            self.autosave_timer.start(800)

    def _autosave(self, background: bool = False) -> None:
        from rstools.sidebyside.progress import autosave_path
        mode, files = self._ticks_for
        if files and self.items:
            self._saver.save(autosave_path(mode, files), mode, files, dict(self.confirmed), self.get_state(),
                             set(self.reopened), wait=not background)

    def save_progress(self) -> None:
        from rstools.fsutil import NETWORK_REFUSED, is_network_path
        from rstools.sidebyside.progress import save
        if not self.items:
            self.result_bar.say("No progress to save yet.", choices.before_run_why(self.mode()), state="warn")
            return
        from rstools.fsutil import output_folder
        start = os.path.join(output_folder(self.window_.opts.save_folder("")),
                             f"{NAME} progress {time.strftime('%d-%m-%Y %H%M')}.json")
        path, _f = QFileDialog.getSaveFileName(self, f"Save {NAME} progress", start, f"{NAME} progress (*.json)")
        if not path:
            return
        if is_network_path(path):
            self.result_bar.say("The progress was not saved.", NETWORK_REFUSED, state="warn")
            return
        if save(path, self.mode(), choices.files_now(self.mode(), self._boxes()), self.confirmed, self.get_state(),
                self.reopened):
            self.status.setText(f"Progress saved: {path}")
        else:
            self.result_bar.fail("The progress could not be saved.", f"{path}\nCheck the folder exists and you can "
                                                                      "save there, or choose another folder.")

    def load_progress(self, path: str = "") -> None:
        from rstools.sidebyside.progress import comparison_id, load
        if self.running:
            self.result_bar.say("A run is in progress. Wait for it to finish (or stop it), then load the progress.",
                                state="warn")
            return
        if not path:
            path, _f = QFileDialog.getOpenFileName(self, f"Load {NAME} progress", "",
                                                   f"{NAME} progress (*.json);;All files (*.*)")
        if not path:
            return
        try:
            data = load(path)
        except ValueError as exc:
            self.result_bar.fail("The progress could not be loaded.", str(exc))
            return
        state = dict(data["state"])
        state.setdefault("mode", data["mode"])
        state["files"] = {k: SEP.join(v) for k, v in data["files"].items()}
        to = moved(state["mode"])
        if to is not None:                           # (a task Side by side no longer lists: the tool page's own)
            self.window_.open_task(to.tool, to.mode, moved_files(to, state["files"]))
            return
        self._clear()
        self.set_state(state)
        self.confirmed, self.reopened = dict(data["confirmed"]), set(data["changed"])
        self._progress_for = comparison_id(self.mode(), choices.files_now(self.mode(), self._boxes()))
        self._save_loaded = True
        self.status.setText(f"Progress loaded ({len(self.confirmed)} confirmed, saved {saved_text(data['saved'])}).")
        self.run()

    # ================================================================================================ export
    def export(self, path: str = "") -> None:
        if not self.items or self.result is None:
            return
        from rstools.fsutil import NETWORK_REFUSED, is_network_path, output_folder
        from rstools.sidebyside.export import export_path
        if not path:
            start = os.path.join(output_folder(self.window_.opts.save_folder("")),     # (Settings > General's)
                                 f"{NAME} {time.strftime('%d-%m-%Y %H%M')}.xlsx")
            path, _f = QFileDialog.getSaveFileName(self, "Export the list", start,
                                                   "Excel workbook (*.xlsx);;PDF (*.pdf);;Word document (*.docx)",
                                                   options=QFileDialog.Option.DontConfirmOverwrite)
        if not path:
            return
        if is_network_path(path):
            self.result_bar.say("The export was not saved.", NETWORK_REFUSED, state="warn")
            return
        path = export_path(path)
        items = list(self._visible())
        res, filt, find = self.result, self.filter_box.currentText(), self.find_box.text().strip()
        confirmed = set(self.confirmed) & set(self.items)
        self.status.setText("Exporting...")
        q = self.q

        def work() -> None:
            from rstools import errorlog
            from rstools.sidebyside.export import export as write
            try:
                write(path, res, items, filt, find, confirmed)
                q.put(("exported", path, ""))
            except Exception as exc:              # shown
                errorlog.note_once(f"{NAME} export", exc)
                q.put(("exported", path, errorlog.file_problem(exc) or "The export could not be saved. Check the "
                                         "folder can be written to, then try again."))
        workers.start(work)

    def _exported(self, path: str, error: str) -> None:
        if error:
            self.status.setText(error)
            self.result_bar.fail("The export could not be saved.", error)
            return
        from rstools.fsutil import excel_warning
        self.status.setText(f"Saved to {path}")
        warn = excel_warning([path])
        self.result_bar.say("Export saved", path + (f"\n{warn}" if warn else ""), state="warn" if warn else "ok",
                            actions=open_actions([path], self.window_))
        self.window_.open_outputs([path])

    # ================================================================================================ watching
    def _keep_watching(self, stamps=None) -> None:
        """Look at the compared files again soon: at once after Windows says one was saved, every POLL_MS while one
        is settling (a file still being saved is never read half-written: watch.settled), else every FALLBACK_MS.
        `stamps`: the files' stamps just read on a helper thread (watch.read_stamps; None for a file not there), so
        the window's thread never waits on a network drive to see which are there."""
        if not (self.auto.isChecked() and self.result is not None and self.watching):
            if self.fs_watch.files():
                self.fs_watch.removePaths(self.fs_watch.files())
            return
        if stamps is not None:
            wanted = [p for p in self.watching if stamps.get(p) is not None]
        else:                            # (just compared: a network file was read a moment ago, so it is there)
            wanted = [p for p in self.watching if remote(p) or os.path.exists(p)]
        missing = [p for p in wanted if p not in set(self.fs_watch.files())]     # (a save by renaming drops one)
        if missing:
            self.fs_watch.addPaths(missing)
        if not self.watch_timer.isActive():
            self.watch_timer.start(POLL_MS if self._pending_change else FALLBACK_MS)

    def _file_saved(self, _path: str) -> None:
        if self.auto.isChecked() and self.result is not None and self.watching:
            self.watch_timer.start(150)                 # look now (and again POLL_MS later, while it settles)

    def _watch_files(self) -> None:
        if not (self.auto.isChecked() and self.result is not None and not self.running and self.watching):
            self._keep_watching()
            return
        paths, q = list(self.watching), self.q
        workers.start(lambda: q.put(("stamps", watch.read_stamps(paths))))

    def _stamps_read(self, stamps) -> None:
        try:
            if self.auto.isChecked() and self.result is not None and not self.running and self.watching:
                gone = watch.gone(stamps, self._pending_change)
                due, self._pending_change = watch.settled(self.watching, stamps, self._pending_change)
                if gone != self._gone:                 # (or there again)
                    self._gone = gone
                    self._show_warnings()
                if due:
                    self.run(refresh=True)
        finally:
            self._keep_watching(stamps)

    def recolour(self) -> None:
        """The list's shading and the buttons' icons in the new theme's colours."""
        self._brushes.clear()
        self.trains.restyle()
        self._paint_icons()

    # ================================================================================================ clearing
    def _clear(self) -> None:
        if self.autosave_timer.isActive():               # ticks made just before: saved, not lost
            self.autosave_timer.stop()
            self._autosave(background=True)
        self.result, self.raw, self.items, self.fresh, self.watching = None, None, {}, set(), {}
        self.confirmed, self.reopened, self._progress_for = {}, set(), ""
        self._result_files, self._gone = {}, ()
        self.report_button.hide()
        self._ticks_for, self._save_loaded = ("", {}), False
        self.progress_label.setText("")                # (the days stay: they go with the files, _files_changed)
        self.trains.clear()
        self.detail.clear()
        self.detail.setHeaderHidden(True)
        self._show_head(None)
        self._set_notes([])
        self.count_label.setText("")
        self._sigs = {}
        self._show_warnings()
        self.watch_timer.stop()
        if hasattr(self, "route_pane"):
            self.route_pane.show_item(None)          # (no route of a train no longer listed)
        self._show_hints()
        self._confirm_label()
        if not self.running:
            self.status.setText(READY)

    # ================================================================================================ route and map
    def selected_item(self):
        return self.items.get(self._selected_key())

    def task_xml_files(self) -> Dict[str, str]:
        from rstools.sidebyside import routeview
        return routeview.task_xml_files(self.mode(), self._boxes())

    def task_xmls(self):
        from rstools.sidebyside import routeview
        return routeview.task_xmls(self.mode(), self._boxes())

    def _route_on(self) -> bool:
        """The Train route is shown: ticked, for a task whose items are trains (choices.route_shown)."""
        return self.route_tick.isChecked() and choices.route_shown(self.mode())

    def _show_route_tick(self) -> None:
        """The Train route tick only for a task whose items are trains; hidden, its pane goes too (the tick stays as
        it was left, for the next train task)."""
        shown = choices.route_shown(self.mode())
        self.route_tick.setVisible(shown)
        self.route_divider.setVisible(shown)
        self._show_route_pane()

    def _show_route_pane(self) -> None:
        on = self._route_on()
        self.route_pane.setVisible(on)
        if on:
            self.route_pane.show_item(self.selected_item())
        else:
            self.route_pane.stop()

    def _route_toggled(self, on: bool) -> None:
        self.window_.opts.live_route = bool(on)
        self.window_.save_app_settings()
        self._show_route_pane()

    def track_map(self) -> None:
        """The track map, showing the Attune XML compared here (the newer one) when there is one."""
        from rstools.sidebyside import routeview
        from tpt_qt.trackmap.window import open_view
        open_view(self.window_, routeview.map_xml(choices.files_now(self.mode(), self._boxes())))

    def _list_menu(self, pos) -> None:
        """Right-click on a train: its route, the track map, confirming and copying (routeview.list_menu)."""

        at = self.listv.indexAt(pos)
        if not at.isValid():
            return
        self.listv.setCurrentIndex(at)
        menu = self.list_menu_for(self.trains.key_at(at.row()))
        if menu is not None:
            menu.exec(self.listv.viewport().mapToGlobal(pos))

    def list_menu_for(self, key: str):
        """The right-click menu for a train (made, not shown: tests read it)."""
        from PySide6.QtWidgets import QMenu

        from rstools.sidebyside import routeview
        it = self.items.get(key)
        if it is None:
            return None
        actions = {"route": self._show_route, "show": lambda: self._item_to_map(it, False),
                   "follow": lambda: self._item_to_map(it, True), "compare": lambda: self._compare_on_map(it),
                   "choose": lambda: self._compare_on_map(it, True), "confirm": lambda: self.toggle_confirmed(key),
                   "copy_name": lambda: self._copy(it.label), "marks": self.marks_to_map,
                   "copy_differences": lambda: self._copy(routeview.differences_text(it)),
                   "next": lambda: self.step(1), "previous": lambda: self.step(-1)}
        menu = QMenu(self)
        placed = any(getattr(x, "where", ()) for x in self.items.values())
        for entry in routeview.list_menu(it, key in self.confirmed, self.route_pane.xml_path(),
                                         self.task_xmls() is not None, placed, choices.route_shown(self.mode())):
            if entry.separator:
                menu.addSeparator()
                continue
            act = menu.addAction(entry.label)
            act.setEnabled(entry.enabled)
            act.triggered.connect(lambda _c=False, f=actions[entry.action]: f())
        from rstools.trackmap.route import item_hint
        code, days, _near = item_hint(it.label, it.key)
        if code:                                  # the menu every page shares for a train (tpt_qt.trainmenu)
            from tpt_qt.trainmenu import add_items, train_for
            menu.addSeparator()
            add_items(menu, self.window_, train_for(self.window_, code, self.route_pane.xml_path(),
                                                    min(days) if days else None), skip=("map", "copy"))
        return menu

    def marks_to_map(self) -> None:
        """Every item of the task that says where it is, marked on the track map's network in its state colour
        (rstools.mapdata.marks), with the task's Attune XML when the map has none."""
        from tpt_qt.trackmap.window import open_view
        page = open_view(self.window_)
        page.show_marks(list(self.items.values()), self.route_pane.xml_path())

    def _show_route(self) -> None:
        if not choices.route_shown(self.mode()):
            return
        if not self.route_tick.isChecked():
            self.route_tick.setChecked(True)
        else:
            self.route_pane.show_item(self.selected_item())

    def _copy(self, text: str) -> None:
        from PySide6.QtWidgets import QApplication

        from rstools.fsutil import clean_cell
        board = QApplication.clipboard()
        if board is not None:
            board.setText(clean_cell(text))

    def _item_to_map(self, it, follow: bool) -> None:
        """The track map view at the place the train is: at the Train route's time when it shows this train, else
        just before it leaves its first station."""
        from rstools.trackmap.route import item_hint
        pane = self.route_pane
        if self._route_on() and pane.route is not None and pane._want[1:] == (it.label, it.key):
            pane.to_map(follow)
            return
        code, days, near = item_hint(it.label, it.key)
        xml = pane.xml_path()
        if not code or not xml:
            return
        from tpt_qt.trackmap.window import open_view
        page = open_view(self.window_)
        if follow and pane.live.isChecked():
            page.play_real_time()
        page.show_train(xml, code, min(days) if days else None, None, follow=follow, near=near)

    def _compare_xmls(self, choose: bool = False):
        """The two XMLs to compare a train between: the task's own, else the two chosen before (asked for once, or
        again with `choose`). None when the user cancels."""
        own = self.task_xmls()
        if own and not choose:
            return own
        opts = self.window_.opts
        pair = [getattr(opts, "live_compare_xa", ""), getattr(opts, "live_compare_xb", "")]
        if choose or not all(p and os.path.isfile(p) for p in pair):
            for i, which in enumerate(("original", "updated")):
                path, _f = QFileDialog.getOpenFileName(self, f"Choose the {which} Attune XML to compare",
                                                       os.path.dirname(pair[i] or pair[0] or ""),
                                                       dialog_filter("xml"))
                if not path:
                    return None
                pair[i] = os.path.normpath(path)
            opts.live_compare_xa, opts.live_compare_xb = pair
            self.window_.save_app_settings()
        return pair[0], pair[1]

    def _compare_on_map(self, it, choose: bool = False) -> None:
        """The train's original and updated versions together on the track map (the original as a ghost)."""
        from rstools.sidebyside import routeview
        from rstools.trackmap.route import item_hint
        from tpt_qt.trackmap.window import open_view
        code, days, near = item_hint(it.label, it.key)
        if not code and not any(it.versions):
            return
        day = min(days) if days else None
        notes = routeview.compare_notes(it)
        if not choose and not self.task_xmls() and any(it.versions):      # both trains are here: no XML needed
            open_view(self.window_).compare_versions(it.versions[0], it.versions[1], day,
                                                     routeview.version_names(it), notes)
            return
        pair = self._compare_xmls(choose)
        if pair is not None:
            open_view(self.window_).compare_train(pair[0], pair[1], code, day, near, ("Original", "Updated"), notes)

    # ================================================================================================ own window
    def toggle_window(self) -> None:
        if self.window_out is None:
            self.pop_out()
        else:
            self.bring_back()

    def pop_out(self) -> None:
        """The results (list, details and route) in a window of their own, where they were last (on a screen)."""
        from PySide6.QtGui import QGuiApplication

        from rstools.sidebyside import routeview
        # a window of its own (not hidden with the main one)
        win = OwnWindow(None, self._own_window_closing, self._full_text)
        win.setWindowTitle(TITLE)
        win.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        win.setCentralWidget(self.results)
        self.results.setVisible(True)
        screen = QGuiApplication.primaryScreen().availableGeometry()
        from PySide6.QtCore import QByteArray
        state = self.window_.opts.live_window_state
        restored = False
        if state:
            try:
                restored = win.restoreGeometry(QByteArray.fromBase64(state.encode("ascii"))) and any(
                    s.availableGeometry().intersects(win.frameGeometry()) for s in QGuiApplication.screens())
            except (ValueError, UnicodeEncodeError):
                restored = False
        if not restored:
            win.setGeometry(*routeview.first_place((screen.width(), screen.height())))
        self.window_out = win
        self.out_note.setVisible(True)
        self.pop_button.setText("Bring back")
        self._full_text()
        self.full_button.setVisible(True)
        self.on_top.setVisible(True)
        self._apply_on_top()
        for keys, fn in (("F11", self.toggle_full_screen), ("F5", lambda: self.run()),
                         ("Ctrl+Return", lambda: self.run()), ("Ctrl+Shift+P", self.bring_back),
                         ("Escape", lambda: self.toggle_full_screen() if win.isFullScreen() else self.stop_run())):
            sc = QShortcut(QKeySequence(keys), win)        # the main window's keys, in this window too
            sc.activated.connect(fn)
        win.show()

    def bring_back(self) -> None:
        win, self.window_out = self.window_out, None
        if win is None:
            return
        self._save_place(win)
        win.takeCentralWidget()
        self.body_lay.insertWidget(self.body_lay.indexOf(self.out_note), self.results, 1)
        self.results.setVisible(True)
        self.out_note.setVisible(False)
        self.pop_button.setText("Pop out...")
        self.full_button.setVisible(False)
        self.on_top.setVisible(False)
        win.closing = win.state_changed = None              # (closed from here: nothing more to do)
        win.close()

    def _own_window_closing(self) -> None:
        """The window of its own closed by its own X: the results come back to the tab."""
        self.bring_back()

    def _save_place(self, win) -> None:
        if win.isFullScreen():
            return
        self.window_.opts.live_window_state = bytes(win.saveGeometry().toBase64().data()).decode("ascii")
        self.window_.save_app_settings()

    # ------------------------------------------------------------------------------------------- detail columns
    def _size_columns(self, cols: Sequence[str], texts: Sequence[Sequence[str]]) -> None:
        """Each detail column as wide as its typical texts (choices.column_texts) measured in the pane's own font,
        never wider than about half the pane; the last one takes the spare width. Widths set by hand for these
        columns (dragging a heading's edge) are kept from one comparison to the next, and in the settings."""
        from PySide6.QtGui import QFontMetrics
        values = QFontMetrics(self.detail.font())
        heads = QFontMetrics(self.detail.header().font())
        pad = 2 * self.detail.style().pixelMetric(self.detail.style().PixelMetric.PM_HeaderMargin) + 18
        most = max(160, int(max(self.detail.viewport().width(), 600) * 0.45))
        kept = self.window_.opts.live_widths.get(self._columns_key(cols))
        self._sizing = True
        try:
            self.detail.setColumnWidth(0, values.horizontalAdvance("~!") + pad + self.detail.indentation())
            for i, group in enumerate(texts, start=1):
                head, rest = (group[0], list(group[1:])) if group else ("", [])
                want = max([heads.horizontalAdvance(head)] + [values.horizontalAdvance(t) for t in rest]) + pad
                want = max(40, min(want, most))
                if kept and i - 1 < len(kept):
                    want = max(24, kept[i - 1])                # set by hand: kept as it was
                self.detail.setColumnWidth(i, want)
        finally:
            self._sizing = False

    @staticmethod
    def _columns_key(cols: Sequence[str]) -> str:
        return " | ".join(cols)

    def _column_resized(self, index: int, _old: int, new: int) -> None:
        """A heading's edge dragged: that width is kept for these columns (not the last, which takes what is left)."""
        if self._sizing or index == 0 or self.detail.columnCount() < 2 or index >= self.detail.columnCount() - 1:
            return
        cols = [self.detail.headerItem().text(i) for i in range(1, self.detail.columnCount())]
        key = self._columns_key(cols)
        widths = list(self.window_.opts.live_widths.get(key, []))
        while len(widths) < len(cols):
            widths.append(self.detail.columnWidth(len(widths) + 1))
        widths[index - 1] = new
        self.window_.opts.live_widths.pop(key, None)              # (last used last: the oldest sets are let go)
        self.window_.opts.live_widths[key] = widths

    def toggle_full_screen(self) -> None:
        win = self.window_out
        if win is None:
            return
        if win.isFullScreen():
            win.showNormal()
        else:
            win.showFullScreen()
        self._full_text()

    def _full_text(self) -> None:
        """Full screen's button says what it does now (the window may have left full screen by itself)."""
        full = self.window_out is not None and self.window_out.isFullScreen()
        self.full_button.setText("Leave full screen (Esc)" if full else "Full screen (F11)")

    def _on_top_toggled(self, on: bool) -> None:
        self.window_.opts.live_window_on_top = bool(on)
        self.window_.save_app_settings()
        self._apply_on_top()

    def _apply_on_top(self) -> None:
        win = self.window_out
        if win is not None:
            win.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, self.on_top.isChecked())
            win.show()

    def close_page(self) -> None:
        self._remember()
        if self.running:
            self.q.stop()
        if self.autosave_timer.isActive():
            self.autosave_timer.stop()
            self._autosave()
        self._saver.close()
        self.watch_timer.stop()
        self.route_pane.stop()
        self.bring_back()


__all__ = ["SideTab"]
