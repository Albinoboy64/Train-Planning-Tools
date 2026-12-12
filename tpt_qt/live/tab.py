"""The Live View page: any comparison in the app, browsed train by train. Pick a task and its files and press
Compare (F5): every train (or row) is listed, and the one picked is shown side by side with its differences coloured
and described. With 'Refresh when a file is saved' ticked, saving a compared file runs the comparison again, keeps
the train picked and marks what changed. The results can go out into a window of their own (Pop out), and the
picked train's planned route is shown under them (Train route).

The comparisons are rstools.live.adapters.compute and every rule is the shared one (rstools.live.choices, listing,
progress, export, watch)."""
from __future__ import annotations

import os
import time
from typing import Any, Dict, List, Optional, Sequence, Set

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QBrush, QColor, QKeySequence, QShortcut
from PySide6.QtWidgets import (QCheckBox, QComboBox, QFileDialog, QGridLayout, QHBoxLayout, QMenu, QHeaderView,
                               QLabel, QLineEdit, QMainWindow, QMessageBox, QPlainTextEdit, QPushButton, QSplitter,
                               QTreeView, QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget)

from rstools.days import DAY_LABELS
from rstools.live import choices, listing, watch
from rstools.live.adapters import MODE_GROUPS
from rstools.live.model import ADDED, CHANGED, ISSUE, REMOVED, SAME, marked, view
from rstools.live.specs import (DIFF_FILTERS, EMPTY_HINT, FILES, FILTERS, MAX_LIST, POLL_MS, READY, SEP,
                                STATS_MODES, TITLE, _TYPE_NAMES, run_label)
from rstools.naming import file_label, plural
from tpt_qt import workers
from tpt_qt import theme
from tpt_qt.widgets import FileBox, Pills, RunBar, TaskBox, card, first_lower, page_header
from tpt_qt.widgets import note as _small, recent_present, remote

ABOUT = "Browse any comparison train by train, mark what you have checked, and see a train's planned route."

ALL_BOXES = ("a", "b", "xa", "xb", "ta", "tb")
FALLBACK_MS = 10_000             # the compared files looked at this often when Windows says nothing
STATE_COLOUR = {CHANGED: "d_changed", ADDED: "d_added", REMOVED: "d_removed", ISSUE: "d_issue"}   # (rows' backgrounds)
LEGEND = ("~ changed   + added   - removed or missing   ? issue   * updated by the last refresh   "
          "! changed since confirmed")
TIPS = {
    "header": "Train header details (days run, train ID, UID, class...). Untick to ignore them: differences in them "
              "are greyed and do not make a train 'changed'.",
    "timing": "Arrival, departure and passing times. Untick to compare only the header and the calling points: time "
              "differences are greyed and do not make a train 'changed'.",
    "passenger": "Hide passing times and times shown in one file only (intermediate timing points), for comparing "
                 "timetables where one file does not show them.",
    "confirm": "Mark the selected train as confirmed (checked), or take the mark off. Marks are saved for these "
               "files, and a train that changes afterwards loses its mark.",
}



class OwnWindow(QMainWindow):
    """The Live View's results in a window of their own: closing it brings them back to the tab."""

    def __init__(self, parent: Optional[QWidget], closing, state_changed=None) -> None:
        super().__init__(parent)
        self.closing = closing
        self.state_changed = state_changed

    def changeEvent(self, event) -> None:    # noqa: N802
        super().changeEvent(event)
        from PySide6.QtCore import QEvent
        if event.type() == QEvent.Type.WindowStateChange and self.state_changed is not None:
            self.state_changed()                    # (full screen left by Windows' own keys too)

    def closeEvent(self, event) -> None:    # noqa: N802
        if self.closing is not None:
            closing, self.closing = self.closing, None
            closing()                                       # (bring_back closes this window again, then accepted)
        event.accept()


class LiveTab(QWidget):
    def __init__(self, window) -> None:
        super().__init__()
        self.window_ = window
        self.setAccessibleName("Live View")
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
        self._sigs: Dict[str, tuple] = {}              # each item's signature in the last run (made on its thread)
        from rstools.live.progress import Saver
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
        self._build()
        self.route_tick.setChecked(bool(window.opts.live_route))       # (as it was left)
        mode = window.opts.live_mode if window.opts.live_mode in {m for _g, ms in MODE_GROUPS for m, _l in ms} \
            else "cwn"
        self.task_box.show_mode(mode)
        self._mode_changed()

    # ================================================================================================ layout
    def _build(self) -> None:
        page = QVBoxLayout(self)
        page.setContentsMargins(0, 0, 0, 0)
        page.setSpacing(0)
        self.task_box = TaskBox(MODE_GROUPS)
        self.task_box.activated.connect(lambda _i: self._task_picked())
        page.addWidget(page_header("Live View", ABOUT, self.task_box, self))
        body = QWidget(self)
        lay = QVBoxLayout(body)
        lay.setContentsMargins(theme.PAGE_PAD, theme.GAP, theme.PAGE_PAD, theme.PAGE_PAD - 4)
        lay.setSpacing(theme.GAP)
        page.addWidget(body, 1)
        files = card("Files")
        grid = self.files_grid = QGridLayout(files)
        self.labels: Dict[str, QLabel] = {}
        self.boxes: Dict[str, FileBox] = {}
        self.clears: Dict[str, QPushButton] = {}
        for r, key in enumerate(ALL_BOXES, start=1):
            label = QLabel("")
            box = FileBox("File", self._recent(key), lambda parent, k=key: self._choose(parent, k))  # type: ignore[misc]
            box.changed.connect(lambda _t: self._files_changed())
            box.dropped.connect(lambda paths, k=key: self.take_files(paths, k))
            clear = QPushButton("Clear")
            clear.setAccessibleName("Clear")
            clear.clicked.connect(lambda _c=False, b=box: b.set_text(""))
            grid.addWidget(label, r, 0)
            grid.addWidget(box, r, 1, 1, 2)
            grid.addWidget(clear, r, 3)
            self.labels[key], self.boxes[key], self.clears[key] = label, box, clear
        self.days_label = QLabel("Days:")
        grid.addWidget(self.days_label, 7, 0)
        self.days = Pills([(str(i), d) for i, d in enumerate(DAY_LABELS)],
                          label="Day")
        for b in self.days.buttons.values():
            b.clicked.connect(lambda _c=False: self._days_changed())
        grid.addWidget(self.days, 7, 1)
        self.days_note = _small(choices.days_note(None))
        grid.addWidget(self.days_note, 8, 1, 1, 3)
        self.run_bar = RunBar("Compare")
        self.run_bar.run.clicked.connect(lambda: self.run())
        self.run_bar.stop.clicked.connect(self.stop_run)
        self.status = QLabel(READY)
        self.status.setProperty("role", "note")
        self.status.setAccessibleName("Status")
        self.status.setWordWrap(True)                # (a long status never widens the window)
        self.run_bar.add(self.status, 1)
        self.auto = QCheckBox("Refresh when a file is saved")
        self.auto.setChecked(True)
        self.auto.setToolTip("Compare again whenever one of the files is saved, keeping the train picked")
        self.auto.toggled.connect(lambda _on: self._keep_watching())
        self.run_bar.add(self.auto)
        grid.addWidget(self.run_bar, 10, 0, 1, 4)
        self.opts_box = QWidget()
        ol = QGridLayout(self.opts_box)
        ol.setContentsMargins(0, 0, 0, 0)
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
        ol.addWidget(self.ignore, 0, 0, 1, 2)
        ol.addWidget(self.check, 0, 2)
        ol.addWidget(self.pax, 1, 0)
        ol.addWidget(self.hdr, 1, 1)
        ol.addWidget(self.tim, 1, 2)
        grid.addWidget(self.opts_box, 9, 0, 1, 4)
        grid.setColumnStretch(1, 1)
        lay.addWidget(files)
        # results: the tools, the list, the details and the route, in one holder that can go out into a window of
        # its own (Pop out) and come back
        self.results = QWidget()
        res = QVBoxLayout(self.results)
        res.setContentsMargins(0, 0, 0, 0)
        tools = QHBoxLayout()
        tools.addWidget(QLabel("Show:"))
        self.filter_box = QComboBox()
        self.filter_box.setAccessibleName("Show")
        self.filter_box.addItems(list(FILTERS))
        self.filter_box.activated.connect(lambda _i: self._fill_list())
        tools.addWidget(self.filter_box)
        tools.addWidget(QLabel("Find:"))
        self.find_box = QLineEdit()
        self.find_box.setAccessibleName("Find")
        self.find_box.textChanged.connect(lambda _t: self.search_timer.start(250))
        self.find_box.setMinimumWidth(160)
        tools.addWidget(self.find_box, 1)
        self.changed_only = QCheckBox("Changed rows only")
        self.changed_only.setChecked(bool(self.window_.opts.live_changed_only))
        self.changed_only.toggled.connect(self._changed_only_toggled)
        tools.addWidget(self.changed_only)
        self.prev_button, self.next_button = QPushButton("Previous"), QPushButton("Next")
        self.prev_button.setToolTip("The previous train with a difference (Shift+F3)")
        self.next_button.setToolTip("The next train with a difference (F3)")
        self.prev_button.clicked.connect(lambda: self.step(-1))
        self.next_button.clicked.connect(lambda: self.step(1))
        tools.addWidget(self.prev_button)
        tools.addWidget(self.next_button)
        self.confirm_button = QPushButton(choices.confirm_text(False))
        self.confirm_button.setToolTip(TIPS["confirm"])
        self.confirm_button.clicked.connect(lambda: self.toggle_confirmed())
        self.progress_button = QPushButton("Progress")
        self.progress_button.setAccessibleName("Save or load progress")
        self.progress_button.setToolTip("Save the trains you have confirmed to a file, or load them again")
        progress_menu = QMenu(self.progress_button)
        progress_menu.addAction("Save progress...", self.save_progress)
        progress_menu.addAction("Load progress...", self.load_progress)
        self.progress_button.setMenu(progress_menu)
        self.export_button = QPushButton("Export...")
        self.export_button.clicked.connect(self.export)
        more = QHBoxLayout()                   # (the actions on a row of their own: a narrow window keeps Find)
        more.addWidget(self.confirm_button)
        more.addWidget(self.progress_button)
        more.addWidget(self.export_button)
        self.route_tick = QCheckBox("Train route")
        self.route_tick.setToolTip("Show the selected train's whole planned journey from the Attune XML below the "
                                   "list and details.")
        self.route_tick.toggled.connect(self._route_toggled)
        more.addWidget(self.route_tick)
        self.map_button = QPushButton("Track map")
        self.map_button.setToolTip("Show the picked train on the track map")
        self.map_button.clicked.connect(self.track_map)
        more.addWidget(self.map_button)
        self.pop_button = QPushButton("Pop out")
        self.pop_button.setToolTip("Show only the results (train list and details) in a window of their own, e.g. "
                                   "on a second screen.")
        self.pop_button.clicked.connect(self.toggle_window)
        more.addWidget(self.pop_button)
        self.full_button = QPushButton("Full screen (F11)")
        self.full_button.clicked.connect(self.toggle_full_screen)
        self.full_button.setVisible(False)
        more.addWidget(self.full_button)
        self.on_top = QCheckBox("Always on top")
        self.on_top.setChecked(bool(self.window_.opts.live_window_on_top))
        self.on_top.toggled.connect(self._on_top_toggled)
        self.on_top.setVisible(False)
        more.addWidget(self.on_top)
        more.addStretch(1)
        self.count_label = _small("")                     # (on this row: no row of its own, empty until a run)
        self.count_label.setAccessibleName("Trains shown")
        self.progress_label = _small("")
        self.progress_label.setAccessibleName("Trains confirmed")
        more.addWidget(self.count_label)
        more.addWidget(self.progress_label)
        res.addLayout(tools)
        res.addLayout(more)
        self.warn_note = _small("", warn=True)            # the comparison's own notes (result.warnings)
        self.warn_note.setAccessibleName("Notes on this comparison")
        self.warn_note.setVisible(False)
        res.addWidget(self.warn_note)
        split = QSplitter(Qt.Orientation.Horizontal)
        from tpt_qt.live.trains import TrainList
        self._brushes: Dict[str, Optional[QBrush]] = {}               # a list state -> its shading (this theme)
        self.trains = TrainList(self._brush, self)
        self.listv = QTreeView()
        self.listv.setModel(self.trains)
        self.listv.setAccessibleName("Trains")
        self.listv.setRootIsDecorated(False)
        self.listv.setUniformRowHeights(True)
        self.listv.setAllColumnsShowFocus(True)
        self.listv.header().setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        self.listv.header().setResizeContentsPrecision(0)     # (the tick column: measured on the rows in view only)
        self.listv.selectionModel().currentChanged.connect(lambda _a, _b: self._show_selected())
        self.listv.clicked.connect(self._list_clicked)
        self.listv.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.listv.customContextMenuRequested.connect(self._list_menu)
        split.addWidget(self.listv)
        right = QWidget()
        rl = QVBoxLayout(right)
        rl.setContentsMargins(0, 0, 0, 0)
        self.head = QLabel(EMPTY_HINT)
        self.head.setWordWrap(True)
        self.head.setAccessibleName("Train shown")
        font = self.head.font()
        font.setBold(True)
        self.head.setFont(font)
        rl.addWidget(self.head)
        self.detail = QTreeWidget()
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
        self.notes.setMaximumHeight(110)
        rl.addWidget(self.notes, 1)
        split.addWidget(right)
        split.setSizes([420, 900])
        res.addWidget(split, 1)
        legend = _small(LEGEND)                          # the key, on its own line under the results
        legend.setAccessibleName("Colour key")
        legend.setToolTip("Grey: not compared. * or bold: updated by the last refresh. !: changed since confirmed.")
        res.addWidget(legend)
        from tpt_qt.live.route import RoutePane
        self.route_pane = RoutePane(self)
        self.route_pane.setVisible(False)
        res.addWidget(self.route_pane, 1)
        lay.addWidget(self.results, 1)
        self.out_note = QWidget()
        out_lay = QVBoxLayout(self.out_note)
        out_lay.addStretch(1)
        out_text = QLabel("The results are shown in a window of their own.")
        out_text.setAlignment(Qt.AlignmentFlag.AlignCenter)
        out_lay.addWidget(out_text)
        self.back_button = QPushButton("Bring back")
        self.back_button.setToolTip("Show the results here again (Ctrl+Shift+P)")
        self.back_button.clicked.connect(lambda: self.bring_back())
        out_lay.addWidget(self.back_button, 0, Qt.AlignmentFlag.AlignHCenter)
        out_lay.addStretch(1)
        self.out_note.setVisible(False)
        lay.addWidget(self.out_note, 1)
        self.window_out: Optional["OwnWindow"] = None
        for keys, fn in (("F3", lambda: self.step(1)), ("Shift+F3", lambda: self.step(-1)),
                         ("Ctrl+F", self._find_key), ("Space", lambda: self.toggle_confirmed())):
            sc = QShortcut(QKeySequence(keys), self.listv if keys == "Space" else self.results)   # (go out with it)
            sc.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
            sc.activated.connect(fn)
        pop = QShortcut(QKeySequence("Ctrl+Shift+P"), self)        # (the page's own key: menus.PAGE_SHORTCUTS)
        pop.setContext(Qt.ShortcutContext.WindowShortcut)
        pop.activated.connect(self.toggle_window)
        self.setAcceptDrops(True)

    def _recent(self, key: str):
        def get() -> List[str]:          # (network files are looked at on a helper thread: widgets.present_now)
            return recent_present(self.window_.opts.recent.get(f"live_{key}", []),
                                  bool(self.window_.opts.recent_full_path))
        return get

    def _choose(self, parent: QWidget, key: str):
        spec = next((s for s in FILES[self.mode()] if s[0] == key), None)
        if spec is None:
            return ""
        _k, label, exts, many = spec
        kinds = " or ".join(dict.fromkeys(_TYPE_NAMES.get(e, e) for e in exts))
        filters = f"{kinds} files ({' '.join('*' + e for e in exts)});;All files (*.*)"
        start = self.window_.opts.live_folder or ""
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

    def _mode_changed(self) -> None:
        mode = self._mode_now = self.mode()
        self.window_.opts.live_mode = mode
        label = next((lab for _g, ms in MODE_GROUPS for m, lab in ms if m == mode), "")
        self.run_bar.set_run_text(run_label(label))
        spec = {s[0]: s for s in FILES[mode]}
        order = [s[0] for s in FILES[mode]] + [k for k in ALL_BOXES if k not in spec]
        for r, key in enumerate(order, start=1):            # the boxes in the task's own order
            for col, w, span in ((0, self.labels[key], 1), (1, self.boxes[key], 2), (3, self.clears[key], 1)):
                self.files_grid.removeWidget(w)
                self.files_grid.addWidget(w, r, col, 1, span)
        for key in ALL_BOXES:
            on = key in spec
            box = self.boxes[key]
            for w in (self.labels[key], box):
                w.setVisible(on)
            if on:
                _k, text, _exts, many = spec[key]
                self.labels[key].setText(text)
                box.edit.setAccessibleName(text.rstrip(":"))
                box.browse.setAccessibleName(f"{'Add' if many else 'Browse for'} {first_lower(text.rstrip(':'))}")
                self.clears[key].setAccessibleName(f"Clear {first_lower(text.rstrip(':'))}")
                box.multi = many
                box.browse.setText("Add..." if many else "Browse...")
                self.clears[key].setVisible(many)
                if box.text() and not choices.fits(mode, key, box.text()):
                    box.set_text("")
            else:
                self.clears[key].setVisible(False)
        look = choices.layout(mode)
        for part in (self.days_label, self.days, self.days_note):
            part.setVisible(look.days)
        self.pax.setVisible(look.passenger)
        self.hdr.setVisible(look.checks)
        self.tim.setVisible(look.checks)
        self.ignore.setVisible(look.paired)
        self.ignore.setText(choices.tick_texts(mode)[0])
        self.check.setText(choices.tick_texts(mode)[1])
        one = choices.items_word(mode)[:-1]                     # (train / item)
        self.trains.set_item_heading(one.capitalize())
        self.prev_button.setToolTip(f"The previous {one} with a difference (Shift+F3)")
        self.next_button.setToolTip(f"The next {one} with a difference (F3)")
        self.check.setVisible(look.paired)
        self.opts_box.setVisible(look.options)
        self._clear()
        self._borrow_files()

    def _files_elsewhere(self, mode: str) -> Dict[str, str]:
        """The files of the same check on the Stock Tools or Timing Tools tab, if built (nothing is built for it)."""
        made = getattr(self.window_, "made", {})
        try:
            stock, timing = made.get("stock"), made.get("timing")
            if mode == "cwn" and stock is not None and stock.mode() == "compare":
                return {"a": stock.orig.text(), "b": stock.upd.text()}
            if timing is None:
                return {}
            if mode == "associations":
                return {"a": timing.as_boxes["base"].text(), "xa": timing.as_boxes["xml"].text(),
                        "xb": timing.as_boxes["vpt"].text()}
            if mode == "s4check":
                s4 = timing.s4_boxes
                return {"xa": s4["xml"].text(), "a": s4["pdf"].text(), "xb": s4["vpt"].text(),
                        "tb": s4["others"].text()}
            if mode == "daymerge":
                return {"xa": timing.dm_boxes["xml"].text(), "xb": timing.dm_boxes["vpt"].text()}
            if mode == timing.mode():
                return {"a": timing.cmp_boxes["a"].text(), "b": timing.cmp_boxes["b"].text()}
        except (AttributeError, KeyError):
            pass
        return {}

    def _borrow_files(self) -> None:
        if self.running:
            return
        mode = self.mode()
        for key, text in choices.borrowed(mode, self._boxes(), self._files_elsewhere(mode)).items():
            self.boxes[key].set_text(text)

    def showEvent(self, event) -> None:    # noqa: N802
        super().showEvent(event)
        self._borrow_files()                         # the tab shown: the files just used elsewhere

    def _boxes(self) -> Dict[str, str]:
        return {k: self.boxes[k].text() for k in choices.boxes_of(self.mode())}

    def _files_changed(self) -> None:
        self._days_known = set()
        self.watching = {}
        self.days.setEnabled(False)

    def take_files(self, paths: Sequence[str], target=None) -> None:
        if self.running:
            self.window_.statusBar().showMessage("Files can be dropped once the run has finished.")
            return
        key = target if isinstance(target, str) else None
        placed = choices.place_files(self.mode(), [os.path.normpath(p) for p in paths if os.path.isfile(p)],
                                     self._boxes(), key)
        if placed.warning:
            QMessageBox.warning(self, TITLE, placed.warning)
            return
        for k, text in placed.files.items():
            if self.boxes[k].text() == text:
                self._files_changed()            # the same file dropped again: as a new one
            self.boxes[k].set_text(text)
        if placed.status:
            self.status.setText(placed.status)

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
        if s.get("mode") in modes:
            self.set_mode(s["mode"])
        files, opts = choices.from_state(s, self.pax.isChecked())
        for k, v in files.items():
            if k in self.boxes:
                self.boxes[k].set_text(v)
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
        files, problem = choices.files_for_run(mode, self._boxes())
        if problem:
            if kind == choices.COMPARED:
                QMessageBox.warning(self, TITLE, problem)
            return
        if kind == choices.COMPARED:
            for key, paths in files.items():
                self.window_.add_recent(f"live_{key}", *paths[:1])
        self.running = True
        self.run_bar.run.setEnabled(False)
        self.run_bar.stop.setEnabled(True)
        self.run_bar.bar.setValue(50)
        self._started = time.monotonic()
        self.status.setText("Refreshing..." if kind == choices.REFRESHED else "Comparing...")
        self.window_.host.running(True)
        days = self._days()
        stamps = {p: watch.stamp(p) for ps in files.values() for p in ps}
        seats = pack = None
        if mode in STATS_MODES:                       # the Stats Pack tab's choices (built for it if need be)
            from rstools.statspack import choices as sp
            stats = self.window_.page("stats")
            seats, pack = sp.seat_state(stats._state()), stats.pack_state()
        extra = choices.run_options(mode, self._view_options(), self._ignore_spacing(), seats, pack)
        known_needed = mode == "cwn" and not self._days_known
        q = self.q
        self.q.reset()

        def work() -> None:
            from rstools import errorlog
            from rstools.errors import user_errors
            from rstools.live.adapters import compute
            try:
                res = compute(mode, files, days, log=lambda m: q.put(("step", m)), **extra)
                sigs = {it.key: it.signature() for it in res.items}      # (here: slow for a big comparison)
                known = None
                if known_needed:
                    from cwn_compare.days import days_of_files
                    known = days_of_files(files[key][0] for key in ("a", "b"))
                q.put(("done", mode, res, kind, stamps, known, files, sigs))
            except Exception as exc:              # noqa: BLE001 - readable messages from the readers; else logged
                msg = str(exc) if isinstance(exc, user_errors()) else errorlog.describe(exc)
                q.put(("error", msg, kind == choices.REFRESHED, stamps))
        workers.start(work)

    def _ignore_spacing(self) -> bool:
        """Stock Tools' 'Ignore differences only in spacing or punctuation' as it is shown now (else as saved)."""
        stock = getattr(self.window_, "made", {}).get("stock")
        tick = getattr(stock, "loose", None)
        return bool(tick.isChecked()) if tick is not None else bool(getattr(self.window_.opts, "ignore_spacing", True))

    def _step(self, _message: str) -> None:
        value = self.run_bar.bar.value()
        self.run_bar.bar.setValue(value + (900 - value) // 3)

    def stop_run(self) -> None:
        if self.running and not self.q.stopping:
            self.q.stop()
            self.run_bar.stop.setEnabled(False)
            self.status.setText("Stopping...")

    def _finished(self) -> None:
        self.running = False
        self.run_bar.run.setEnabled(True)
        self.run_bar.stop.setEnabled(False)
        self.run_bar.bar.setValue(0)
        self.window_.host.running(False)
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
            self.status.setText("The files were changed - press F5 to run again.")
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
        self._keep_watching()
        if known is not None:
            self._days_known = set(known)
            self.days.set_chosen([str(d) for d in known])
            self.days.set_enabled_keys([str(d) for d in known])
            self.days.setEnabled(bool(known))
            self.days_note.setText(choices.days_note(set(known)))
        diffs = choices.differences(res.items)
        self.status.setText(choices.loaded_text(kind, time.strftime("%H:%M:%S"), time.monotonic() - self._started,
                                                len(res.items), len(self.fresh), diffs, len(res.warnings),
                                                len(self.confirmed), gone))
        self._show_warnings()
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
        self.export_button.setEnabled(bool(res.items))
        if kind == choices.COMPARED:
            self.window_.notify_done("Live View comparison finished",
                                     f"{plural(len(res.items), 'item')}, {diffs:,} with differences.")

    def _failed(self, msg: str, refresh: bool, stamps) -> None:
        self._finished()
        if refresh:                          # e.g. a file saved while half-written: try later
            self.watching.update(stamps)
            self._keep_watching()
            self.status.setText(choices.refresh_failed_text(time.strftime("%H:%M:%S"), msg))
            return
        from rstools import run_texts
        self.status.setText(run_texts.FAILED)
        self.window_.notify_done("Live View failed", (msg.splitlines() or ["Failed"])[0], False)
        if self.window_.isActiveWindow():
            QMessageBox.warning(self, TITLE, msg[:1500])

    def _stopped(self, _saved: Sequence[str] = ()) -> None:
        self._again = ""
        self._finished()
        self.status.setText("Stopped")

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
        """The comparison's notes (e.g. days a file does not cover) over the list, all of them in its tooltip."""
        text, full = choices.warnings_text(self.result.warnings if self.result is not None else [])
        self.warn_note.setText(text)
        self.warn_note.setToolTip(full)
        self.warn_note.setVisible(bool(text))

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
        from tpt_qt.live.trains import Row
        self.trains.set_rows([Row(it.key, listing.tick(it.key, self.confirmed, self.reopened), it.group, it.label,
                                  it.status, it.state, it.key in self.fresh) for it in rows])
        want = keep if keep and self.trains.row_of(keep) >= 0 else (rows[0].key if rows else None)
        if want is not None:
            self._select(want)
        else:
            self.detail.clear()
            self.head.setText("Nothing to show" if self.items else EMPTY_HINT)
            self._set_notes([])
            self._confirm_label()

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
        from rstools.live.model import step_target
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
            return
        self.head.setText(f"{it.label} ({it.group}): {it.status}")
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
        if self.route_tick.isChecked():
            self.route_pane.show_item(it)

    def _detail_item(self, values: Sequence[Any], state: str, parent: Optional[QTreeWidgetItem]) -> QTreeWidgetItem:
        cells = [str(values[-1])] + [str(v) for v in values[:-1]]      # the mark (last value) shown first
        item = QTreeWidgetItem(cells)
        brush = self._brush(state)
        if brush is not None:
            for c in range(len(cells)):
                item.setBackground(c, brush)
        if state == "muted":
            muted = QBrush(QColor(self.window_.colours().get("d_muted", "#888888")))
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
        from rstools.live.progress import fingerprint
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
        self.confirm_button.setEnabled(key in self.items)

    def _restore_progress(self, mode: str, files: Dict[str, List[str]]) -> None:
        from rstools.live.progress import comparison_id, load_auto, reconcile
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
        from rstools.live.progress import autosave_path
        mode, files = self._ticks_for
        if files and self.items:
            self._saver.save(autosave_path(mode, files), mode, files, dict(self.confirmed), self.get_state(),
                             set(self.reopened), wait=not background)

    def save_progress(self) -> None:
        from rstools.fsutil import NETWORK_REFUSED, is_network_path
        from rstools.live.progress import save
        if not self.items:
            QMessageBox.information(self, TITLE, "Compare first, then save your progress.")
            return
        path, _f = QFileDialog.getSaveFileName(self, "Save Live View progress",
                                               f"Live View progress {time.strftime('%d-%m-%Y %H%M')}.json",
                                               "Live View progress (*.json)")
        if not path:
            return
        if is_network_path(path):
            QMessageBox.warning(self, TITLE, NETWORK_REFUSED)
            return
        if save(path, self.mode(), choices.files_now(self.mode(), self._boxes()), self.confirmed, self.get_state(),
                self.reopened):
            self.status.setText(f"Progress saved: {path}")
        else:
            QMessageBox.warning(self, TITLE, f"The progress could not be saved to:\n{path}\n\nCheck the folder exists "
                                             "and you can save there, or choose another folder.")

    def load_progress(self, path: str = "") -> None:
        from rstools.live.progress import comparison_id, load
        if self.running:
            QMessageBox.information(self, TITLE, "A run is in progress. Wait for it to finish (or stop it), then load "
                                                 "the progress.")
            return
        if not path:
            path, _f = QFileDialog.getOpenFileName(self, "Load Live View progress", "",
                                                   "Live View progress (*.json);;All files (*.*)")
        if not path:
            return
        try:
            data = load(path)
        except ValueError as exc:
            QMessageBox.warning(self, TITLE, str(exc))
            return
        self._clear()
        state = dict(data["state"])
        state.setdefault("mode", data["mode"])
        state["files"] = {k: SEP.join(v) for k, v in data["files"].items()}
        self.set_state(state)
        self.confirmed, self.reopened = dict(data["confirmed"]), set(data["changed"])
        self._progress_for = comparison_id(self.mode(), choices.files_now(self.mode(), self._boxes()))
        self._save_loaded = True
        self.status.setText(f"Progress loaded ({len(self.confirmed)} confirmed, saved {data['saved']}).")
        self.run()

    # ================================================================================================ export
    def export(self, path: str = "") -> None:
        if not self.items or self.result is None:
            return
        from rstools.fsutil import NETWORK_REFUSED, is_network_path, output_folder
        from rstools.live.export import export_path
        if not path:
            start = os.path.join(output_folder(self.window_.opts.output_dir or ""),
                                 f"Live View {time.strftime('%d-%m-%Y %H%M')}.xlsx")
            path, _f = QFileDialog.getSaveFileName(self, "Export the Live View", start,
                                                   "Excel workbook (*.xlsx);;PDF (*.pdf);;Word document (*.docx)",
                                                   options=QFileDialog.Option.DontConfirmOverwrite)
        if not path:
            return
        if is_network_path(path):
            QMessageBox.warning(self, TITLE, NETWORK_REFUSED)
            return
        path = export_path(path)
        items = list(self._visible())
        res, filt, find = self.result, self.filter_box.currentText(), self.find_box.text().strip()
        confirmed = set(self.confirmed) & set(self.items)
        self.status.setText("Exporting...")
        q = self.q

        def work() -> None:
            from rstools import errorlog
            from rstools.live.export import export as write
            try:
                write(path, res, items, filt, find, confirmed)
                q.put(("exported", path, ""))
            except Exception as exc:              # noqa: BLE001 - shown
                errorlog.note_once("Live View export", exc)
                q.put(("exported", path, errorlog.file_problem(exc) or "The export could not be saved. Check the "
                                         "folder can be written to, then try again."))
        workers.start(work)

    def _exported(self, path: str, error: str) -> None:
        if error:
            self.status.setText(error)
            QMessageBox.warning(self, TITLE, error)
            return
        from rstools.fsutil import excel_warning
        self.status.setText(f"Saved to {path}")
        warn = excel_warning([path])
        if warn:
            QMessageBox.warning(self, TITLE, warn)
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
                due, self._pending_change = watch.settled(self.watching, stamps, self._pending_change)
                if due:
                    self.run(refresh=True)
        finally:
            self._keep_watching(stamps)

    def recolour(self) -> None:
        """The list's shading in the new theme's colours."""
        self._brushes.clear()
        self.trains.restyle()

    # ================================================================================================ clearing
    def _clear(self) -> None:
        if self.autosave_timer.isActive():               # ticks made just before: saved, not lost
            self.autosave_timer.stop()
            self._autosave(background=True)
        self.result, self.raw, self.items, self.fresh, self.watching = None, None, {}, set(), {}
        self.confirmed, self.reopened, self._progress_for = {}, set(), ""
        self._result_files = {}
        self._ticks_for, self._save_loaded = ("", {}), False
        self.days_note.setText(choices.days_note(None))
        self.progress_label.setText("")
        self._days_known = set()
        self.days.setEnabled(False)
        self.export_button.setEnabled(False)
        self.confirm_button.setEnabled(False)
        self.trains.clear()
        self.detail.clear()
        self.head.setText(EMPTY_HINT)
        self._set_notes([])
        self.count_label.setText("")
        self._sigs = {}
        self._show_warnings()
        self.watch_timer.stop()
        if hasattr(self, "route_pane"):
            self.route_pane.show_item(None)          # (no route of a train no longer listed)
        if not self.running:
            self.status.setText(READY)

    # ================================================================================================ route and map
    def selected_item(self):
        return self.items.get(self._selected_key())

    def task_xml_files(self) -> Dict[str, str]:
        from rstools.live import routeview
        return routeview.task_xml_files(self.mode(), self._boxes())

    def task_xmls(self):
        from rstools.live import routeview
        return routeview.task_xmls(self.mode(), self._boxes())

    def _route_toggled(self, on: bool) -> None:
        self.window_.opts.live_route = bool(on)
        self.window_.save_app_settings()
        self.route_pane.setVisible(on)
        if on:
            self.route_pane.show_item(self.selected_item())
        else:
            self.route_pane.stop()

    def track_map(self) -> None:
        """The track map, showing the Attune XML compared here (the newer one) when there is one."""
        from rstools.live import routeview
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

        from rstools.live import routeview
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
                                         self.task_xmls() is not None, placed):
            if entry.separator:
                menu.addSeparator()
                continue
            act = menu.addAction(entry.label)
            act.setEnabled(entry.enabled)
            act.triggered.connect(lambda _c=False, f=actions[entry.action]: f())
        return menu

    def marks_to_map(self) -> None:
        """Every item of the task that says where it is, marked on the track map's network in its state colour
        (rstools.mapdata.marks), with the task's Attune XML when the map has none."""
        from tpt_qt.trackmap.window import open_view
        page = open_view(self.window_)
        page.show_marks(list(self.items.values()), self.route_pane.xml_path())

    def _show_route(self) -> None:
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
        """The track map view at the place the train is: at the route pane's time when it shows this train, else
        just before it leaves its first station."""
        from rstools.trackmap.route import item_hint
        pane = self.route_pane
        if self.route_tick.isChecked() and pane.route is not None and pane._want[1:] == (it.label, it.key):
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
            for i, which in enumerate(("ORIGINAL", "UPDATED")):
                path, _f = QFileDialog.getOpenFileName(self, f"Choose the {which} Attune XML to compare",
                                                       os.path.dirname(pair[i] or pair[0] or ""),
                                                       "Attune diagram XML (*.xml);;All files (*.*)")
                if not path:
                    return None
                pair[i] = os.path.normpath(path)
            opts.live_compare_xa, opts.live_compare_xb = pair
            self.window_.save_app_settings()
        return pair[0], pair[1]

    def _compare_on_map(self, it, choose: bool = False) -> None:
        """The train's original and updated versions together on the track map (the original as a ghost)."""
        from rstools.live import routeview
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

        from rstools.live import routeview
        # a window of its own (not hidden with the main one)
        win = OwnWindow(None, self._own_window_closing, self._full_text)
        win.setWindowTitle(TITLE)
        win.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        win.setCentralWidget(self.results)
        self.results.setVisible(True)
        desk = QGuiApplication.primaryScreen().virtualGeometry()
        screen = QGuiApplication.primaryScreen().availableGeometry()
        monitors = [(g.left(), g.top(), g.right() + 1, g.bottom() + 1)
                    for g in (s.availableGeometry() for s in QGuiApplication.screens())]
        from PySide6.QtCore import QByteArray
        state = self.window_.opts.live_window_state
        restored = False
        if state:
            try:
                restored = win.restoreGeometry(QByteArray.fromBase64(state.encode("ascii"))) and any(
                    s.availableGeometry().intersects(win.frameGeometry()) for s in QGuiApplication.screens())
            except (ValueError, UnicodeEncodeError):
                restored = False
        if not restored:                              # (the place an earlier version kept, read once; else a size)
            place = routeview.parse_geometry(routeview.fit_geometry(
                self.window_.opts.live_window, (desk.x(), desk.y(), desk.width(), desk.height()),
                (screen.width(), screen.height()), monitors))
            if place:
                w, h, x, y = place
                win.setGeometry(x, y, w, h)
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
        self.layout().insertWidget(self.layout().indexOf(self.out_note), self.results, 1)    # type: ignore[union-attr]
        self.results.setVisible(True)
        self.out_note.setVisible(False)
        self.pop_button.setText("Pop out")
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
        if self.running:
            self.q.stop()
        if self.autosave_timer.isActive():
            self.autosave_timer.stop()
            self._autosave()
        self._saver.close()
        self.watch_timer.stop()
        self.route_pane.stop()
        self.bring_back()


__all__ = ["LiveTab"]
