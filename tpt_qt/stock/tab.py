"""The Stock Tools page: its header (with the task), the input card, the output card and the change types in two
columns, and the action bar at its foot.

Every decision is the backend's: what each task shows (stock_state.layout, berth_card), the
Options a run is made from (stock_state.collect), its checks (stock_checks, fsutil.check_output_folder), the jobs
(stock_jobs, on a helper thread, reporting through a SignalQueue: the tab reads it only when something arrives)
and the texts of the results. So every output is byte for byte the command line's."""
from __future__ import annotations

import os
from typing import Callable, Dict, List, Optional, Sequence

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (QButtonGroup, QCheckBox, QComboBox, QGridLayout, QHBoxLayout, QLabel, QLineEdit,
                               QListWidget, QMenu, QMessageBox, QPushButton, QRadioButton, QVBoxLayout, QWidget)

from cwn_compare import stock_checks, stock_drop, stock_jobs, stock_state
from cwn_compare.compare import CATEGORIES
from cwn_compare.days import DAY_LABELS
from cwn_compare.options import Options
from cwn_compare.stock_specs import (BERTH_MODES, BOOK_GROUPS, CATEGORY_GROUPS, DAY_MODES, REPORT_FORMATS, STOCK_GROUPS)
from rstools import run_texts
from tpt_qt import APP_TITLE, workers
from tpt_qt.widgets import card as _card, first_lower, note as _small
from tpt_qt.widgets import StatusLine, recent_present, seems_file
from tpt_qt.widgets import (ActionBar, CheckGrid, ColourPicker, FileBox, LogView, Pills, RunBar, TaskBox, TwoColumns,
                            folder_ready, keep, open_files, open_folder, open_many, open_when_done_tick, page_header)

CWN_FILTER = "CWN (*.xlsx *.xlsm *.xls *.xlsb *.xltx *.xltm);;All files (*.*)"
XML_FILTER = "Attune diagram XML (*.xml);;All files (*.*)"
CHART_FILTER = "Excel workbook (*.xlsx *.xlsm);;All files (*.*)"
OTHER_FILTER = "Attune XML, VPT or CIF (*.xml *.vpt *.cif *.mca *.txt);;All files (*.*)"
MERGE_FILTER = ("Other operators' files (*.xml *.vpt *.cif *.mca *.pdf *.docx *.docm);;Attune XML (*.xml);;"
                "Attune VPT export (*.vpt);;Network Rail CIF (*.cif *.mca);;Attune F3 print (*.pdf *.docx *.docm);;"
                "All files (*.*)")
DROP_NOTE_MS = 10000                           # a drop's note leaves the status line after 10 s
SHORT_DAYS = list(DAY_LABELS)                  # (the same day names on every page: rstools.days)
ABOUT = ("Compare CWNs and platform workings, put day variants in order, and make station working books and "
         "berthing charts.")


PARAS = "\n\n"


class StockTab(QWidget):
    def __init__(self, window) -> None:
        super().__init__()
        self.window_ = window
        self.setAccessibleName("Stock Tools")
        self.running = False
        self._pairing = False                  # (the batch folders being paired before the question)
        self.result: Optional[dict] = None
        self._run_task = ""
        self._last_mode = "compare"
        self._last = {"compare": "compare", "util": "reorder", "berth": "berth_make"}
        self.available_days: set = set()
        self.cwn_days: Dict[str, tuple] = {}
        self._pending_days: Optional[set] = None
        self._run_when_days_known = False
        self.tokens = {"days": 0, "prev": 0, "pairs": 0, "book": 0, "ops": 0}
        self.berth_leave_out: Dict[str, List[str]] = {}
        self.berth_add: Dict[str, List[str]] = {}
        self.book_hidden_ops: List[str] = []
        self._book_ops: List[str] = []
        self._book_stations: List[str] = []
        self._xml_note = ""                    # what the station book's XML holds (or why it cannot be read)
        self._merge_problems: List[str] = []   # other operators' files that cannot be merged into it
        self.q = workers.SignalQueue()
        self.dispatcher = workers.Dispatcher(self.q, {
            "prog": self._progress, "log": self.log_line, "days": self._days_read, "previnfo": self._prev_info_read,
            "done": self._compare_done, "bookxml": self._book_xml_read, "pairs": self._pairs_found,
            "batch_pairs": self._batch_paired, "berth_layout": self._layout_read,
            "road_ends": self._road_ends_read, "date_splits": self._date_splits_read, "bookops": self._book_ops_listed,
            "book_done": self._book_done, "berth_done": self._berth_done, "books_done": self._books_done,
            "reorder_done": self._reorder_done, "batch_one": self._batch_one, "batch_stopped": self._batch_stopped,
            "batch_done": self._batch_done, "stopped": self._stopped, "error": self._failed}, self)
        self._timers: Dict[str, QTimer] = {}
        self._build()
        self.load(self.window_.opts)

    # ================================================================================================ layout
    def _build(self) -> None:
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        self.task_box = TaskBox(STOCK_GROUPS)
        self.task_box.activated.connect(lambda _i: self._task_picked())
        outer.addWidget(page_header("Stock Tools", ABOUT, self.task_box, self))
        # two columns side by side when they fit, else one above the other (widgets.TwoColumns)
        self.page_scroll = TwoColumns(self)
        outer.addWidget(self.page_scroll, 1)
        self.left_col, self.right_col = self.page_scroll.left_col, self.page_scroll.right_col
        left, right = self.page_scroll.left, self.page_scroll.right
        self._build_compare(left)
        self._build_util(left)
        self._build_berthing(left)
        self._build_output(left)
        left.addStretch(1)
        self._build_book_card(right)
        self._build_categories(right)
        right.addStretch(1)
        outer.addWidget(self._build_run())

    def _recent(self, kind: str) -> Callable[[], List[str]]:
        def get() -> List[str]:          # (network files are looked at on a helper thread: widgets.present_now)
            return recent_present(self.window_.opts.recent.get(kind, []), bool(self.window_.opts.recent_full_path))
        return get

    def _file_box(self, label: str, kind: str, choose, multi: bool = False) -> FileBox:
        box = FileBox(label, self._recent(kind), choose, multi=multi)
        box.changed.connect(lambda _t: self._boxes_changed())
        return box

    def _build_compare(self, left: QVBoxLayout) -> None:
        self.cmp_card = _card("Input")
        grid = QGridLayout(self.cmp_card)
        self.orig_lbl, self.upd_lbl = QLabel("Original CWN:"), QLabel("Updated CWN:")
        self.orig = self._file_box("Original CWN", "cwn", self._choose_cwn(True))
        self.upd = self._file_box("Updated CWN", "cwn", self._choose_cwn(False))
        self.orig.dropped.connect(lambda p: self.take_files(p, self.orig))
        self.upd.dropped.connect(lambda p: self.take_files(p, self.upd))
        self.orig.changed.connect(lambda _t: self._later("prev", 400, self._read_prev_info)
                                  if self.mode() == "cumulative" else None)
        grid.addWidget(self.orig_lbl, 0, 0)
        grid.addWidget(self.orig, 0, 1)
        grid.addWidget(self.upd_lbl, 1, 0)
        grid.addWidget(self.upd, 1, 1)
        self.swap = QPushButton("Swap the two files")
        self.swap.clicked.connect(self._swap)
        grid.addWidget(self.swap, 2, 1, Qt.AlignmentFlag.AlignLeft)
        self.prev_info = _small()
        grid.addWidget(self.prev_info, 3, 0, 1, 2)
        left.addWidget(self.cmp_card)

    def _build_util(self, left: QVBoxLayout) -> None:
        self.util_card = _card("Input")
        grid = QGridLayout(self.util_card)
        self.util_lbl = QLabel("CWN:")
        self.util = self._file_box("CWN", "util", self._choose_util)
        self.util.dropped.connect(lambda p: self.take_files(p, self.util))
        self.util.changed.connect(lambda _t: self._later("book", 400, self._read_book_xml))
        grid.addWidget(self.util_lbl, 0, 0)
        grid.addWidget(self.util, 0, 1)
        left.addWidget(self.util_card)

    def _build_berthing(self, left: QVBoxLayout) -> None:
        from rstools.berthing.issues import ISSUES
        self.berth_card = _card("Input")
        lay = QVBoxLayout(self.berth_card)
        self.berth_rows: Dict[str, List[QWidget]] = {}
        self.berth_boxes: Dict[str, List[FileBox]] = {}
        self.berth_pages: Dict[str, QWidget] = {}
        self.berth_intros: Dict[str, QLabel] = {}
        for mode, (_t, rows, _r, intro) in BERTH_MODES.items():
            page = QWidget()
            grid = QGridLayout(page)
            grid.setContentsMargins(0, 0, 0, 0)
            boxes, row_widgets = [], []
            for i, (label, kind) in enumerate(rows):
                choose = (open_many("Choose other operators' files", OTHER_FILTER) if kind == "other" else
                          open_files("Choose the " + first_lower(label.rstrip(":").replace(" (optional)", "")),
                                     XML_FILTER if kind == "xml" else CHART_FILTER))
                box = self._file_box(label, f"berth_{kind}", choose, multi=kind == "other")
                box.dropped.connect(lambda p, b=box: self.take_files(p, b))
                lab = QLabel(label)
                grid.addWidget(lab, i, 0)
                grid.addWidget(box, i, 1)
                boxes.append(box)
                row_widgets += [lab, box]
            self.berth_intros[mode] = _small(intro)
            self.berth_boxes[mode], self.berth_rows[mode], self.berth_pages[mode] = boxes, row_widgets, page
            lay.addWidget(page)
        self.use_others = QCheckBox("Include other operators' trains")
        self.use_others.setToolTip("Untick to leave the other operators' files out of this run (they stay in the box "
                                   "for next time).")
        lay.addWidget(self.use_others)             # (under the other operators' box, before the task's note)
        for intro_label in self.berth_intros.values():
            lay.addWidget(intro_label)
        opts = QGridLayout()
        self.issue_lbl = QLabel("Issue on cover:")
        self.issue = QComboBox()
        self.issue.setEditable(True)
        self.issue.setAccessibleName("Issue on cover")
        self.issue.addItems(["", *ISSUES])
        issue_edit = self.issue.lineEdit()
        assert issue_edit is not None
        issue_edit.setPlaceholderText("none, or pick a proof")
        self.issue.currentTextChanged.connect(lambda _t: self._boxes_changed())
        self.edit_sets = QPushButton("Edit location sets...")
        self.edit_sets.clicked.connect(lambda: self.window_.open_settings("Berthing locations"))
        opts.addWidget(self.issue_lbl, 0, 0)
        opts.addWidget(self.issue, 0, 1)
        opts.addWidget(self.edit_sets, 0, 2)
        self.op_lbl = QLabel("Chart for:")
        self.operator = Pills([("SNGX", "SNGX"), ("TLGN", "TLGN")], exclusive=True, label="Chart for")
        self.operator.toggled.connect(self._operator_changed)
        self.places = QPushButton("Locations on this chart...")
        self.places.clicked.connect(self._choose_locations)
        opts.addWidget(self.op_lbl, 1, 0)
        opts.addWidget(self.operator, 1, 1)
        opts.addWidget(self.places, 1, 2)
        self.places_lbl = _small("Locations: the default")
        opts.addWidget(self.places_lbl, 2, 1, 1, 2)
        self.tt_lbl = QLabel("Timetable on cover:")
        self.timetable = QLineEdit()
        self.timetable.setAccessibleName("Timetable on cover")
        self.timetable.textChanged.connect(lambda _t: self._boxes_changed())
        opts.addWidget(self.tt_lbl, 3, 0)
        opts.addWidget(self.timetable, 3, 1)
        lay.addLayout(opts)
        self.counts = QCheckBox("Show unit counts for each siding location")
        self.notes = QCheckBox("Show location notes on the chart")
        self.edit_notes = QPushButton("Edit notes...")
        self.edit_notes.clicked.connect(lambda: self.window_.open_settings("Berthing notes"))
        self.summary = QCheckBox("Add a front page with each location's counts")
        notes_row = QHBoxLayout()
        notes_row.addWidget(self.notes)
        notes_row.addWidget(self.edit_notes)
        notes_row.addStretch(1)
        lay.addWidget(self.counts)
        lay.addLayout(notes_row)
        lay.addWidget(self.summary)
        from cwn_compare.stock_specs import NEXT_DAY_FROM
        next_row = QHBoxLayout()
        self.next_lbl = QLabel("Next-day workings from:")
        self.next_from = QComboBox()
        self.next_from.setAccessibleName("Next-day workings from")
        for key, words in NEXT_DAY_FROM:
            self.next_from.addItem(words, key)
        self.next_from.setToolTip("Attune's notes are often wrong. The berths way works each one out from where the "
                                  "units stand, and marks any that cannot work.")
        self.next_from.currentIndexChanged.connect(lambda _i: self._boxes_changed())
        self.road_ends = QPushButton("Road ends...")
        self.road_ends.setToolTip("Which end of each platform or road is closed (guessed, and yours to correct).")
        self.road_ends.clicked.connect(self._choose_road_ends)
        next_row.addWidget(self.next_lbl)
        next_row.addWidget(self.next_from, 1)
        next_row.addWidget(self.road_ends)
        lay.addLayout(next_row)
        split_row = QHBoxLayout()
        self.split = QCheckBox("Split tabs by date where the diagrams differ")
        self.split.setToolTip("Where the timetable has date splits, a tab that changes gets a tab for each part "
                              "beside it, named with the part's dates or the name you give it.")
        self.split.toggled.connect(lambda _on: self._boxes_changed())
        self.name_splits = QPushButton("Name the date splits...")
        self.name_splits.clicked.connect(self._name_date_splits)
        split_row.addWidget(self.split)
        split_row.addWidget(self.name_splits)
        split_row.addStretch(1)
        lay.addLayout(split_row)
        left.addWidget(self.berth_card)

    def _build_output(self, left: QVBoxLayout) -> None:
        self.out_card = _card("Output")
        lay = QVBoxLayout(self.out_card)
        # the order of each train's variants (putting variants in order)
        self.order_box = QWidget()
        ol = QVBoxLayout(self.order_box)
        ol.setContentsMargins(0, 0, 0, 0)
        ol.addWidget(QLabel("Order of each train's day variants:"))
        self.order_group = QButtonGroup(self)
        self.by_day = QRadioButton("By first day run - MO first, then TO, WO, ThO, FO (then SO, Su)")
        self.by_time = QRadioButton("By departure time - earliest first, then by day")
        for b in (self.by_day, self.by_time):
            self.order_group.addButton(b)
            ol.addWidget(b)
            b.toggled.connect(lambda _on: self._boxes_changed())
        self.merge = QCheckBox("Merge weekday variants that are the same apart from their days")
        self.merge_diag = QCheckBox("Also when only the diagram numbers differ")
        self.merge_berth = QCheckBox("Also when they berth for the same next working")
        self.merge_bdiag = QCheckBox("Also when that next working's diagram number differs")
        ol.addWidget(self.merge)

        def indented(widget, by: int = 24) -> None:
            row = QHBoxLayout()
            row.addSpacing(by)
            row.addWidget(widget, 1)
            ol.addLayout(row)
        # two sides, checked in this order: the train itself (timings), then its units (diagramming)
        self.merge_timings = QLabel("Timings side (individual trains):")
        indented(self.merge_timings)
        indented(_small(stock_jobs.MERGE_TIMINGS_NOTE))
        self.merge_diagramming = QLabel("Diagramming side (unit diagrams):")
        indented(self.merge_diagramming)
        for i, cb in enumerate((self.merge_diag, self.merge_berth, self.merge_bdiag)):
            indented(cb, 24 if i < 2 else 44)
        self.merge_first = _small(stock_jobs.MERGE_FIRST_NOTE)
        indented(self.merge_first)
        for cb in (self.merge, self.merge_berth):
            cb.toggled.connect(lambda _on: self._merge_options())
        self.merge.toggled.connect(lambda _on: self._boxes_changed())
        ol.addWidget(_small("Only each train's own variants move (or merge); nothing else in the CWN changes."))
        lay.addWidget(self.order_box)
        # comparison options
        self.cmp_options = QWidget()
        cl = QGridLayout(self.cmp_options)
        cl.setContentsMargins(0, 0, 0, 0)
        cl.addWidget(QLabel("Output type:"), 0, 0, Qt.AlignmentFlag.AlignTop)
        types = QVBoxLayout()
        self.type_group = QButtonGroup(self)
        self.out_types: Dict[str, QRadioButton] = {}
        for key, text, tip in (("full", "Full CWN with changes highlighted and noted",
                                "Changes are highlighted, with the previous values struck through and change notes "
                                "beside them (as set under Changes to include); cancelled trains are put back, "
                                "struck through."),
                               ("highlight", "Full CWN with new or changed items highlighted only",
                                "The updated CWN as it is, with anything new or changed highlighted. The original "
                                "versions are not shown: no previous values, no change notes and no cancelled trains "
                                "(they are still listed in the change report)."),
                               ("acwn", "ACWN (amended trains only)",
                                "Only the amended trains: unchanged trains, and tabs with no changes, are left "
                                "out.")):
            b = QRadioButton(text)
            b.setToolTip(tip)
            b.toggled.connect(lambda _on: self._out_type_changed())
            self.type_group.addButton(b)
            self.out_types[key] = b
            types.addWidget(b)
        cl.addLayout(types, 0, 1)
        cl.setColumnStretch(1, 1)                       # the choices beside their label, not pushed to the right
        self.tabs = QCheckBox("Highlight tabs that contain changes")
        cl.addWidget(self.tabs, 1, 0, 1, 2)
        rep = QHBoxLayout()
        self.report = QCheckBox("Create change report as")
        self.report_fmt = Pills(list(REPORT_FORMATS.items()), exclusive=True, label="Change report format")
        rep.addWidget(self.report)
        rep.addWidget(self.report_fmt)
        cl.addLayout(rep, 2, 0, 1, 2)
        self.links = QCheckBox("Keep links between tabs (makes the CWN much slower to open)")
        self.links.setToolTip("CWNs contain tens of thousands of clickable headcode links between tabs. Excel opens "
                              "the output far faster without them; the text is kept.")
        cl.addWidget(self.links, 3, 0, 1, 2)
        lay.addWidget(self.cmp_options)
        colour = QHBoxLayout()
        colour.setContentsMargins(0, 0, 0, 0)
        self.colour_lbl = QLabel("Highlight colour:")
        self.colour = ColourPicker(self.window_.opts.colour)
        colour.addWidget(self.colour_lbl)
        colour.addWidget(self.colour, 1)
        self.colour_row = QWidget()
        self.colour_row.setLayout(colour)
        lay.addWidget(self.colour_row)
        out = QGridLayout()
        out.addWidget(QLabel("Save to folder:"), 0, 0)
        self.out_dir = FileBox("Save to folder", lambda: [], open_folder("Choose the output folder"))
        self.out_dir.edit.setPlaceholderText("Downloads")
        out.addWidget(self.out_dir, 0, 1)
        out.addWidget(QLabel("Output name:"), 1, 0)
        self.out_name = QLineEdit()
        self.out_name.setAccessibleName("Output name")
        out.addWidget(self.out_name, 1, 1)
        lay.addLayout(out)
        self.days_row = QWidget()
        dl = QGridLayout(self.days_row)
        dl.setContentsMargins(0, 0, 0, 0)
        days_lbl = QLabel("Days to check:")
        dl.addWidget(days_lbl, 0, 0)
        # the output card's labels one width, so its boxes start on one line
        widest = max(QLabel(t).sizeHint().width() for t in ("Highlight colour:", "Save to folder:", "Output name:",
                                                             "Days to check:"))
        for grid in (out, dl):
            grid.setColumnMinimumWidth(0, widest)
        self.colour_lbl.setMinimumWidth(widest)
        self.days = Pills([(str(i), d) for i, d in enumerate(SHORT_DAYS)], label="Day")
        dl.addWidget(self.days, 0, 1)
        picks = QHBoxLayout()
        self.day_picks: List[QPushButton] = []
        for text, test in run_texts.DAY_PICKS:
            pick = QPushButton(text)
            pick.setProperty("role", "quiet")
            pick.setAccessibleName(f"Days: {text}")
            pick.clicked.connect(lambda _c=False, t=test: self._pick_days(t))
            self.day_picks.append(pick)
            picks.addWidget(pick)
        picks.addStretch(1)
        dl.addLayout(picks, 1, 1)
        self.day_note = _small()
        dl.addWidget(self.day_note, 2, 0, 1, 2)
        lay.addWidget(self.days_row)
        left.addWidget(self.out_card)

    def _build_book_card(self, right: QVBoxLayout) -> None:
        """The station book's stations and headings, in the right-hand column (beside its input and output)."""
        self.book_card = _card("Stations")
        self._build_book(QVBoxLayout(self.book_card))
        right.addWidget(self.book_card)

    def _build_book(self, lay: QVBoxLayout) -> None:
        self.book_box = QWidget()
        g = QGridLayout(self.book_box)
        g.setContentsMargins(0, 0, 0, 0)
        self.book: Dict[str, QLineEdit] = {}
        g.addWidget(QLabel("Station:"), 0, 0)
        self.station = QComboBox()
        self.station.setEditable(True)
        self.station.setAccessibleName("Station")
        station_edit = self.station.lineEdit()
        assert station_edit is not None
        self.book["station"] = station_edit
        add = QPushButton("Add to list")
        add.clicked.connect(self._add_station)
        g.addWidget(self.station, 0, 1)
        g.addWidget(add, 0, 2)
        for r, (key, label) in enumerate((("platforms", "Platforms (optional):"),), 1):
            g.addWidget(QLabel(label), r, 0)
            self.book[key] = QLineEdit()
            self.book[key].setAccessibleName(label.rstrip(":"))
            g.addWidget(self.book[key], r, 1)
        g.addWidget(QLabel("Stations to make:"), 2, 0, Qt.AlignmentFlag.AlignTop)
        self.stations = QListWidget()
        self.stations.setAccessibleName("Stations to make")
        self.stations.setMaximumHeight(70)
        self.stations.setSelectionMode(QListWidget.SelectionMode.ExtendedSelection)
        g.addWidget(self.stations, 2, 1)
        sl = QVBoxLayout()
        for text, slot in (("Remove", lambda: self._remove_from(self.stations, "list")),
                           ("Clear", lambda: self._set_list("list", ""))):
            b = QPushButton(text)
            b.clicked.connect(slot)
            sl.addWidget(b)
        sl.addStretch(1)
        g.addLayout(sl, 2, 2)
        g.addWidget(QLabel("Operator:"), 3, 0)
        self.book_group = QComboBox()
        self.book_group.setAccessibleName("Operator")
        self.book_group.addItems([shown for _k, shown in BOOK_GROUPS])
        self.book_group.activated.connect(lambda _i: self._book_group_changed())
        g.addWidget(self.book_group, 3, 1)
        for r, (key, label) in enumerate((("timetable", "Timetable:"), ("services", "Services line:"),
                                          ("label", "Sheet name:")), 4):
            g.addWidget(QLabel(label), r, 0)
            self.book[key] = QLineEdit()
            self.book[key].setAccessibleName(label.rstrip(":"))
            g.addWidget(self.book[key], r, 1)
        g.addWidget(QLabel("Other operators (optional):"), 7, 0, Qt.AlignmentFlag.AlignTop)
        self.merge_list = QListWidget()
        self.merge_list.setAccessibleName("Other operators' files")
        self.merge_list.setMaximumHeight(70)
        self.merge_list.setSelectionMode(QListWidget.SelectionMode.ExtendedSelection)
        self.merge_list.setToolTip("Their trains at the station are merged into the book, marked with the "
                                   "operator; an Attune XML gives their stock too (see the user guide, F1).")
        g.addWidget(self.merge_list, 7, 1)
        ml = QVBoxLayout()
        for text, slot in (("Add...", self._add_merge), ("Remove", lambda: self._remove_from(self.merge_list,
                                                                                                "merge"))):
            b = QPushButton(text)
            b.clicked.connect(slot)
            ml.addWidget(b)
        ml.addStretch(1)
        g.addLayout(ml, 7, 2)
        g.addWidget(QLabel("Operators shown:"), 8, 0)
        self.ops_button = QPushButton()       # (windows11 draws a tool button's arrow over its text)
        self.ops_button.setText("(none added)")
        self.ops_button.setAccessibleName("Operators shown")
        self.ops_menu = QMenu(self.ops_button)
        self.ops_button.setMenu(self.ops_menu)
        g.addWidget(self.ops_button, 8, 1, Qt.AlignmentFlag.AlignLeft)
        g.addWidget(QLabel("Sheets:"), 9, 0)
        self.sheets = Pills([("SX", "SX"), ("SO", "SO"), ("Su", "Su")], label="Sheet")
        g.addWidget(self.sheets, 9, 1)
        self.book_note = _small()
        g.addWidget(self.book_note, 10, 0, 1, 3)
        self.book_lists = {"list": "", "merge": ""}           # the ';' lists behind the two list boxes
        for key in ("station", "timetable", "services", "label"):
            self.book[key].textChanged.connect(lambda _t: self._boxes_changed())
        lay.addWidget(self.book_box)

    def _build_categories(self, right: QVBoxLayout) -> None:
        self.cats_card = _card("Changes to include")
        lay = QVBoxLayout(self.cats_card)
        heads = [("type", "Change type", ""),
                 ("cwn", "Show in\nCWN", "Highlight this type of change in the output CWN. For cancelled trains: "
                                         "re-insert them struck through; untick to remove them entirely."),
                 ("show_old", "Show previous\nvalue / note", "Show the old value struck through above the new one, "
                                                            "and add notes (e.g. what a train used to form). Untick "
                                                            "for highlight only."),
                 ("report", "Include in\nreport", "Untick to leave this type of change out of the change report.")]
        by_key = {c[0]: c for c in CATEGORIES}
        self.cat_grid = CheckGrid(heads, [[(key, by_key[key][1], by_key[key][3]) for key in keys]
                                          for keys in CATEGORY_GROUPS], {},
                                  fixed_off={(key, "show_old") for key in by_key if not by_key[key][2]})
        lay.addWidget(self.cat_grid)
        self.loose = QCheckBox("Ignore differences only in spacing or punctuation")
        self.loose.setToolTip("Destinations, routing and notes that differ only in spaces or punctuation (e.g. "
                              "'(via  Redhill.)' and '(via Redhill)') are not reported.")
        lay.addWidget(self.loose)
        bar = QHBoxLayout()
        reset = QPushButton("Back to built-in")
        reset.clicked.connect(self._reset_cats)
        hl = QPushButton("Highlight only (no previous values)")
        hl.clicked.connect(self._highlight_only)
        bar.addWidget(reset)
        bar.addWidget(hl)
        bar.addStretch(1)
        lay.addLayout(bar)
        right.addWidget(self.cats_card)

    def _build_run(self) -> ActionBar:
        """The action bar: run, Stop, progress, the status line, the open buttons and the run's details."""
        self.run_bar = RunBar("Compare")
        self.run_bar.run.clicked.connect(self.run)
        self.run_bar.stop.clicked.connect(self.stop_run)
        self.status = StatusLine(run_texts.READY)
        self.status.setAccessibleName("Status")
        self.log = LogView(self.window_.colours())
        self.open_cwn, self.open_rep, self.open_dir = (QPushButton("Open output"), QPushButton("Open report"),
                                                       QPushButton("Open folder"))
        self.open_cwn.clicked.connect(lambda: self._open(self.result and self.result.get("cwn")))
        self.open_rep.clicked.connect(lambda: self._open(self.result and self.result.get("report")))
        self.open_dir.clicked.connect(lambda: self._open(self.result and os.path.dirname(self.result["cwn"])))
        for b in (self.open_cwn, self.open_rep, self.open_dir):
            b.setEnabled(False)
        self.open_when_done = open_when_done_tick(self.window_)
        self.action_bar = ActionBar(self.run_bar, self.status, self.log,
                                    [self.open_cwn, self.open_rep, self.open_dir, self.open_when_done], self)
        return self.action_bar


    def side_by_side(self) -> bool:
        return self.page_scroll.side_by_side()

    # ================================================================================================ state
    def load(self, o: Options) -> None:
        """The boxes from settings (stock_state.fields_from checks each value)."""
        f = stock_state.fields_from(o)
        self._show_mode(f.mode)
        for mode, boxes in self.berth_boxes.items():
            for box, path in zip(boxes, f.berth_files[mode]):
                box.set_text(path)
        self.issue.setCurrentText(f.berth_issue)
        self.timetable.setText(f.berth_timetable)
        self.counts.setChecked(f.berth_counts)
        self.summary.setChecked(f.berth_summary)
        self.use_others.setChecked(f.use_others)
        self.operator.set_chosen([f.berth_operator])
        self.berth_leave_out, self.berth_add = f.berth_leave_out, f.berth_add
        self.notes.setChecked(f.berth_notes)
        self.next_from.setCurrentIndex(max(0, self.next_from.findData(f.berth_next)))
        self.split.setChecked(f.berth_split)
        for key in ("station", "platforms", "timetable", "services", "label"):
            self.book[key].setText(f.book[key])
        self._set_list("list", f.book["list"])
        self._set_list("merge", f.book["merge"])
        self.book_group.setCurrentText(stock_state.book_group_shown(f.book_group))
        self.book_hidden_ops = f.book_hidden_ops
        self.sheets.set_chosen(f.book_days)
        (self.by_time if f.variant_order == "time" else self.by_day).setChecked(True)
        self.merge.setChecked(f.merge_variants)
        self.merge_diag.setChecked(f.merge_diagrams)
        self.merge_berth.setChecked(f.merge_berths)
        self.merge_bdiag.setChecked(f.merge_berth_diagrams)
        self.out_types[f.output_type].setChecked(True)
        self.colour.set(f.colour)
        self.tabs.setChecked(f.highlight_tabs)
        self.report.setChecked(f.make_report)
        self.links.setChecked(f.keep_links)
        self.report_fmt.set_chosen([f.report_format])
        self.loose.setChecked(f.ignore_spacing)
        self.out_dir.set_text(f.output_dir)
        for key, values in f.categories.items():
            for what, on in values.items():
                self.cat_grid.set_value(key, what, on)
        self.open_when_done.setChecked(bool(self.window_.opts.open_when_done))
        self._show_services_default()
        self._merge_options()
        self._mode_changed()

    def mode(self) -> str:
        return self._mode

    def _fields(self) -> stock_state.Fields:
        mode = self.mode()
        return stock_state.Fields(
            mode=mode, original=self.orig.text(), updated=self.upd.text(), util=self.util.text(),
            variant_order="time" if self.by_time.isChecked() else "day", merge_variants=self.merge.isChecked(),
            merge_diagrams=self.merge_diag.isChecked(), merge_berths=self.merge_berth.isChecked(),
            merge_berth_diagrams=self.merge_bdiag.isChecked(),
            berth_files={m: [b.text() for b in boxes] for m, boxes in self.berth_boxes.items()},
            berth_issue=self.issue.currentText(), berth_timetable=self.timetable.text(),
            berth_counts=self.counts.isChecked(), berth_summary=self.summary.isChecked(),
            use_others=self.use_others.isChecked(), berth_operator=self.operator.value() or "SNGX",
            berth_leave_out=self.berth_leave_out, berth_add=self.berth_add, berth_notes=self.notes.isChecked(),
            berth_next=self.next_from.currentData() or "attune", berth_split=self.split.isChecked(),
            output_type=next((k for k, b in self.out_types.items() if b.isChecked()), "full"),
            colour=self.colour.value, highlight_tabs=self.tabs.isChecked(), make_report=self.report.isChecked(),
            keep_links=self.links.isChecked(), report_format=self.report_fmt.value() or "xlsx",
            ignore_spacing=self.loose.isChecked(), output_dir=self.out_dir.text(), output_name=self.out_name.text(),
            days=self.chosen_days() if mode in DAY_MODES else [], categories=self.cat_grid.values(),
            book={**{k: self.book[k].text() for k in ("station", "platforms", "timetable", "services", "label")},
                  **self.book_lists},
            book_group=stock_state.book_group_key(self.book_group.currentText()),
            book_hidden_ops=list(self.book_hidden_ops), book_days=self.sheets.chosen(),
            open_when_done=self.open_when_done.isChecked())

    def collect(self) -> Options:
        return stock_state.collect(self._fields(), self.window_.opts)

    def get_state(self) -> dict:
        return stock_state.state_of(self.collect())

    def set_state(self, s: dict) -> None:
        o = stock_state.options_from_state(s, self.window_.opts)
        self.load(o)
        if o.mode in ("reorder", "station"):
            self.util.set_text(o.original)
        else:
            self.orig.set_text(o.original)
            self.upd.set_text(o.updated)
        self.out_name.setText(o.output_name)
        self._pending_days = set(o.days) if o.days and o.mode in DAY_MODES else None

    @staticmethod
    def files_in_state(s: dict) -> List[str]:
        return stock_state.files_in_state(s)

    def run_when_ready(self, state: dict) -> None:
        """Load and run: a comparison with chosen days runs once the CWNs' days are read."""
        if state.get("days") and state.get("mode") in DAY_MODES:
            self._run_when_days_known = True
        else:
            QTimer.singleShot(300, self.run)

    def clear_inputs(self) -> None:
        """The boxes back to empty (and the station book's sheets to all three); options kept."""
        for box in (self.orig, self.upd, self.util, self.out_dir, *[b for bs in self.berth_boxes.values()
                                                                    for b in bs]):
            box.set_text("")
        for w in (self.out_name, self.timetable, *self.book.values()):
            w.setText("")
        self.issue.setCurrentText("")
        self._set_list("list", "")
        self._set_list("merge", "")
        self.berth_leave_out, self.berth_add, self.book_hidden_ops = {}, {}, []
        self.sheets.set_chosen(["SX", "SO", "Su"])
        self._pending_days, self._run_when_days_known = None, False
        self._book_stations = []
        self._xml_note, self._merge_problems = "", []
        self.book_note.setText("")
        self.tokens["prev"] += 1
        self.prev_info.setText("")
        self._operator_changed()

    # ================================================================================================ the task
    def _show_mode(self, mode: str) -> None:
        self._mode = mode if mode in stock_state.MODES else "compare"
        self.task_box.show_mode(self._mode)

    def _task_picked(self) -> None:
        self.action_bar.result.hide()             # (the last run's result is another task's)
        mode = self.task_box.mode()
        if mode and mode != self.mode():
            self.set_mode(mode)
        self.task_box.show_mode(self.mode())

    def set_mode(self, mode: str) -> None:
        if mode != self.mode():
            self._show_mode(mode)
            self._mode_changed()


    def _mode_changed(self) -> None:
        mode = self.mode()
        look = stock_state.layout(mode)
        boxes = {"original": self.orig, "updated": self.upd, "util": self.util}
        for name in stock_state.clears(self._last_mode, mode):
            boxes[name].set_text("")
        if mode != self._last_mode:
            self.tokens["prev"] += 1
            self.tokens["book"] += 1
            self._run_when_days_known = False
        self._last_mode = mode
        self._last[stock_state.section_of(mode)] = mode
        self.cmp_card.setVisible("compare" in look.cards)
        self.util_card.setVisible("util" in look.cards)
        self.berth_card.setVisible("berth" in look.cards)
        self.order_box.setVisible("order" in look.cards)
        self.book_card.setVisible("book" in look.cards)
        self.cats_card.setVisible("categories" in look.cards)
        self.cmp_options.setVisible("compare_options" in look.cards)
        self.days_row.setVisible(look.days)
        if not look.output_name:
            self.out_name.setText("")            # (a batch names each pair after its files)
        self.out_name.setEnabled(look.output_name)
        self.run_bar.stop.setToolTip(look.stop_tip)
        self.colour_row.setVisible(look.colour)
        for m, page in self.berth_pages.items():
            page.setVisible(m == mode)
            self.berth_intros[m].setVisible(m == mode)
        self.orig_lbl.setText(look.orig_label)
        self.upd_lbl.setText(look.upd_label)
        self.util_lbl.setText(look.util_label)
        self.orig.set_label(look.orig_label)
        self.upd.set_label(look.upd_label)
        self.util.set_label(look.util_label)
        for box in (self.orig, self.upd):
            box.edit.setPlaceholderText(look.drop_hint)
        self.run_bar.set_run_text(look.run_text)
        self.out_card.setTitle(look.out_card)
        self.open_rep.setVisible(look.report_button)
        self.swap.setVisible(look.swap)
        self.prev_info.setVisible(mode in ("cumulative", "batch"))   # (else an empty row under Swap)
        if not self.running:
            self.status.setText(run_texts.READY)
        self._operator_changed()
        if mode == "cumulative":
            self._read_prev_info()
        else:
            self.prev_info.setText("")
        if mode == "batch":
            self._show_pairs()
        if mode == "station":
            self._read_book_xml()
        self._boxes_changed()

    def _later(self, name: str, ms: int, fn: Callable[[], None]) -> None:
        """fn once the boxes have been still for ms (typing a path): one timer per job, restarted on each change."""
        t = self._timers.get(name)
        if t is None:
            t = self._timers[name] = QTimer(self)
            t.setSingleShot(True)
            t.timeout.connect(fn)
        t.start(ms)

    def _boxes_changed(self) -> None:
        if not hasattr(self, "days"):                 # (still being built)
            return
        self.out_name.setPlaceholderText(stock_state.default_output_name(self._fields()))
        self._later("days", 500, self._read_days)
        if self.mode() == "batch":
            self._later("pairs", 400, self._show_pairs)

    def _operator_changed(self) -> None:
        mode, op = self.mode(), self.operator.value() or "SNGX"
        card = stock_state.berth_card(mode, op)
        rows = self.berth_rows.get(mode, [])
        for i in range(len(rows) // 2):
            for w in rows[2 * i:2 * i + 2]:
                w.setVisible(i in card.rows)
        for key, ws in (("issue", (self.issue_lbl, self.issue)), ("edit_sets", (self.edit_sets,)),
                        ("counts", (self.counts,)), ("timetable", (self.tt_lbl, self.timetable)),
                        ("use_others", (self.use_others,)),
                        ("operator", (self.op_lbl, self.operator, self.places, self.places_lbl)),
                        ("notes", (self.notes, self.edit_notes)), ("summary", (self.summary,)),
                        ("next_day", (self.next_lbl, self.next_from, self.road_ends)),
                        ("split", (self.split,)), ("name_splits", (self.name_splits,))):
            for w in ws:
                w.setVisible(bool(getattr(card, key)) and mode in BERTH_MODES)
        self.places_lbl.setText(stock_state.places_text(self.berth_leave_out.get(op, []),
                                                        self.berth_add.get(op, [])))
        self._boxes_changed()

    def _merge_options(self) -> None:
        on = self.merge.isChecked()
        for label in (self.merge_timings, self.merge_diagramming, self.merge_first):
            label.setEnabled(on)
        for i, cb in enumerate((self.merge_diag, self.merge_berth, self.merge_bdiag)):
            cb.setEnabled(on and (i < 2 or self.merge_berth.isChecked()))

    def _out_type_changed(self) -> None:
        self.cat_grid.set_column_enabled("show_old", not self.out_types["highlight"].isChecked())

    def _reset_cats(self) -> None:
        from cwn_compare.options import default_categories
        for key, values in default_categories().items():
            for what, on in values.items():
                self.cat_grid.set_value(key, what, on)

    def _highlight_only(self) -> None:
        for key in self.cat_grid.keys:
            self.cat_grid.set_value(key, "show_old", False)

    def _swap(self) -> None:
        a, b = self.orig.text(), self.upd.text()
        self.orig.set_text(b)
        self.upd.set_text(a)

    def _choose_cwn(self, first: bool):
        def choose(parent: QWidget):
            from PySide6.QtWidgets import QFileDialog
            start = os.path.dirname((self.orig if first else self.upd).text()) or os.path.dirname(
                self.window_.opts.updated)
            if self.mode() == "batch":
                return QFileDialog.getExistingDirectory(parent, "Choose the folder of original CWNs" if first else
                                                        "Choose the folder of updated CWNs", start)
            title = ("Choose an earlier comparison CWN made by this app" if first and self.mode() == "cumulative"
                     else "Choose the original CWN" if first else "Choose the updated CWN")
            return QFileDialog.getOpenFileName(parent, title, start, CWN_FILTER)[0]
        return choose

    def _choose_util(self, parent: QWidget) -> str:
        from PySide6.QtWidgets import QFileDialog
        start = os.path.dirname(self.util.text())
        if self.mode() == "station":
            return QFileDialog.getOpenFileName(parent, "Choose the Attune XML", start, XML_FILTER)[0]
        return QFileDialog.getOpenFileName(parent, "Choose the multi-day CWN", start, CWN_FILTER)[0]

    # ================================================================================================ days
    def _read_days(self) -> None:
        paths = [b.text().strip().strip('"') for b in (self.orig, self.upd)]
        paths = [p for p in paths if seems_file(p)]      # (a file on a network drive is looked at by the reader)
        self.tokens["days"] += 1
        token = self.tokens["days"]
        if self.mode() == "batch":
            self._show_days(set(), "Every day is checked when comparing folders of CWNs.")
            return
        if self.mode() not in DAY_MODES:
            return
        if not paths:
            self._show_days(set(), "Days can be picked once both CWNs are chosen (all days are checked until then).")
            return
        self._show_days(set(), "Reading which days the CWNs cover...", reading=True)
        workers.start(lambda: stock_jobs.cwn_days(paths, dict(self.cwn_days), token, self.q))

    def _days_read(self, token, found) -> None:
        if token != self.tokens["days"]:
            return
        days, note, readings = stock_state.days_found(found)
        self.cwn_days.update(readings)
        self._show_days(days, note)

    def _show_days(self, days: set, note: str, reading: bool = False) -> None:
        """The days to offer. While they are being read (reading) a Load and run waits on; once known, it runs
        (with no days found too: the run's own checks then say what is wrong)."""
        self.available_days = set(days)
        pending = self._pending_days if days else None
        self.days.set_enabled_keys({str(i) for i in days})
        self.days.set_chosen({str(i) for i in range(7) if ((i in pending) if pending else (i in days or not days))})
        for b, (_text, test) in zip(self.day_picks, run_texts.DAY_PICKS):
            b.setEnabled(stock_state.pick_offered(days, test))
        self.day_note.setText(note)
        if reading:
            return
        if days:
            self._pending_days = None
        if self._run_when_days_known:
            self._run_when_days_known = False
            QTimer.singleShot(100, self.run)

    def _pick_days(self, test) -> None:
        self.days.set_chosen({str(i) for i in range(7) if i in self.available_days and test(i)})

    def chosen_days(self) -> List[int]:
        return stock_state.chosen_days(self.available_days, {int(k) for k in self.days.chosen()})

    def _read_prev_info(self) -> None:
        if self.mode() != "cumulative":
            return
        path = self.orig.text().strip().strip('"')
        if not path or not os.path.exists(path):
            self.prev_info.setText("Choose a comparison CWN made earlier by this app.")
            return
        self.tokens["prev"] += 1
        token = self.tokens["prev"]
        self.prev_info.setText("Reading previous comparison...")
        workers.start(lambda: stock_jobs.previous_rounds(path, token, self.q))

    def _prev_info_read(self, token, text: str, colours) -> None:
        if token != self.tokens["prev"]:
            return
        from cwn_compare.options import PRESET_COLOURS
        self.prev_info.setText(text)
        used = {c.upper()[-6:] for c in colours}
        if used and self.colour.value in used:
            free = next((v for v in PRESET_COLOURS.values() if v not in used), None)
            if free:
                self.colour.set(free)

    def _show_pairs(self) -> None:
        if self.mode() != "batch":
            return
        self.tokens["pairs"] += 1
        token = self.tokens["pairs"]
        a, b = self.orig.text().strip().strip('"'), self.upd.text().strip().strip('"')
        workers.start(lambda: stock_jobs.folder_pairs(a, b, token, self.q))

    def _pairs_found(self, token, found) -> None:
        if token == self.tokens["pairs"] and self.mode() == "batch":
            self.prev_info.setText(stock_state.pairs_text(found))

    # ================================================================================================ station book
    def _set_list(self, key: str, text: str) -> None:
        self.book_lists[key] = text
        box = self.stations if key == "list" else self.merge_list
        box.clear()
        for entry in stock_state.entries(text):
            box.addItem(os.path.basename(entry.strip('"')) if key == "merge" else entry)
        if key == "merge":
            self._later("ops", 400, self._read_book_ops)
        self._boxes_changed()

    def _remove_from(self, box: QListWidget, key: str) -> None:
        picked = {box.row(i) for i in box.selectedItems()}
        kept = [e for i, e in enumerate(stock_state.entries(self.book_lists[key])) if i not in picked]
        self._set_list(key, "; ".join(kept))

    def _add_station(self) -> None:
        if not self.book["station"].text().strip():
            return
        self._set_list("list", stock_state.add_station(self.book_lists["list"], self.book["station"].text(),
                                                       self.book["platforms"].text()))
        self.book["station"].setText("")
        self.book["platforms"].setText("")

    def _add_merge(self) -> None:
        from PySide6.QtWidgets import QFileDialog
        got = QFileDialog.getOpenFileNames(self, "Other operators' files (Attune XML preferred; VPT, CIF or F3 print)",
                                           "", MERGE_FILTER)[0]
        if not got:
            return
        keep(got)
        current = [os.path.normpath(e) for e in stock_state.entries(self.book_lists["merge"])]
        current += [p for p in (os.path.normpath(x) for x in got) if p not in current]
        self._set_list("merge", "; ".join(current))

    def _book_group_changed(self) -> None:
        if stock_state.is_services_default(self.book["services"].text()):
            self.book["services"].setText("")
        self._show_services_default()
        self._boxes_changed()

    def _show_services_default(self) -> None:
        default = stock_state.services_default(stock_state.book_group_key(self.book_group.currentText()))
        self.book["services"].setPlaceholderText(default or "(none)")

    def _read_book_xml(self) -> None:
        path = self.util.text().strip().strip('"')
        self.tokens["book"] += 1
        token = self.tokens["book"]
        self._xml_note = ""
        if self.mode() != "station" or not path.lower().endswith(".xml") or not seems_file(path):
            self._book_stations = []
            self.station.clear()
            self._xml_note = (stock_state.NOT_BOOK_XML if self.mode() == "station" and seems_file(path)
                              else "")
            self._show_book_note()
            return
        self.book_note.setText("Reading the XML...")
        workers.start(lambda: stock_jobs.book_xml(path, token, self.q))

    def _show_book_note(self) -> None:
        """What the XML holds, then any other operator's file that cannot be merged into it."""
        self.book_note.setText(" ".join(t for t in (self._xml_note, *self._merge_problems) if t))

    def _book_xml_read(self, token, stations, timetable, days, error, start="") -> None:
        if token != self.tokens["book"]:
            return
        if error:
            self._book_stations = []
            self._xml_note = stock_state.book_xml_problem(error)
            self._show_book_note()
            return
        self._book_stations = list(stations)
        typed = self.book["station"].text()
        self.station.clear()
        self.station.addItems(self._book_stations)
        self.book["station"].setText(typed)
        if timetable and not self.book["timetable"].text().strip():
            self.book["timetable"].setText(timetable)
        self._xml_note = stock_state.book_note(stations, days)
        self._show_book_note()
        if start:
            self.window_.rules_reminder(start)             # (a new timetable: are its rules loaded?)
        if self.book_lists["merge"]:
            self._later("ops", 100, self._read_book_ops)      # (the other operators' dates checked against it)

    def _read_book_ops(self) -> None:
        paths = [p for p in (e.strip('"') for e in stock_state.entries(self.book_lists["merge"])) if os.path.isfile(p)]
        self.tokens["ops"] += 1
        token = self.tokens["ops"]
        if not paths:
            self._book_ops_listed(token, [])
            return
        self.ops_button.setText("Reading the files...")
        xml = self.util.text().strip().strip('"') if self.mode() == "station" else ""
        workers.start(lambda: stock_jobs.book_operators(paths, token, self.q, xml))

    def _book_ops_listed(self, token: int, ops, problems: Sequence[str] = ()) -> None:
        if token != self.tokens["ops"]:
            return
        self._book_ops = list(ops)
        self.ops_menu.clear()
        for op in ops:
            act = self.ops_menu.addAction(op)
            act.setCheckable(True)
            act.setChecked(op not in self.book_hidden_ops)
            act.toggled.connect(lambda on, o=op: self._book_op_toggled(o, on))
        self.ops_button.setText(stock_state.ops_text(self._book_ops, self.book_hidden_ops))
        self._merge_problems = list(problems)
        self._show_book_note()

    def _book_op_toggled(self, op: str, on: bool) -> None:
        if on and op in self.book_hidden_ops:
            self.book_hidden_ops.remove(op)
        elif not on and op not in self.book_hidden_ops:
            self.book_hidden_ops.append(op)
        self.ops_button.setText(stock_state.ops_text(self._book_ops, self.book_hidden_ops))

    # ================================================================================================ berthing
    def _berth_paths(self, mode: str) -> List[str]:
        return [b.text().strip().strip('"') for b in self.berth_boxes[mode]]

    def _choose_locations(self) -> None:
        from cwn_compare.stock_specs import LAYOUT_ROW
        op = self.operator.value() or "SNGX"
        mode = self.mode() if self.mode() in LAYOUT_ROW else "berth_make"
        files = self._berth_paths(mode)
        at = LAYOUT_ROW[mode]
        xmls = [p for p in files[:at] if p and os.path.isfile(p)]
        layout = files[at] if op == "SNGX" and files[at] and os.path.isfile(files[at]) else ""
        self.places.setEnabled(False)
        workers.start(lambda: stock_jobs.chart_layout(op, xmls, layout, self.q))

    def _layout_read(self, op: str, xmls, layout: str, sheets, error: str) -> None:
        from rstools.berthing import auto, engine
        from tpt_qt.stock.locations import LocationsDialog
        self.places.setEnabled(True)
        if sheets is None:
            QMessageBox.warning(self, APP_TITLE, error)
            return
        rows = auto.initial_choices(op, sheets, self.berth_leave_out.get(op, []), self.berth_add.get(op, []))
        find = (lambda log: engine.find_places(xmls, op, layout, log=log)) if xmls else None
        dlg = LocationsDialog(self, op, rows, find)
        chosen = dlg.result_ if dlg.exec() else None
        dlg.deleteLater()                          # (a window opened each time: none kept once closed)
        if chosen is not None:
            self.berth_leave_out[op], self.berth_add[op] = chosen
            self._operator_changed()

    def _timetable_xmls(self) -> List[str]:
        """The task's Attune XMLs as chosen (the updated ones when adding a round)."""
        from rstools.fsutil import split_paths
        mode = self.mode()
        files = self._berth_paths(mode)
        picked = files[2:3] if mode == "berth_round" else files[1:3] if mode == "cwn_split" else files[:2]
        return [p for f in picked for p in split_paths(f) if p and os.path.isfile(p)]

    def _choose_road_ends(self) -> None:
        xmls = self._timetable_xmls()
        if not xmls:
            QMessageBox.information(self, APP_TITLE, "Choose the Attune XML first: the roads are those its units "
                                                     "berth on.")
            return
        self.road_ends.setEnabled(False)
        workers.start(lambda: stock_jobs.road_ends(xmls, self.q))

    def _road_ends_read(self, roads, error: str) -> None:
        from rstools.berthing import nextday
        from tpt_qt.stock.nextday_dialogs import RoadEndsDialog
        self.road_ends.setEnabled(True)
        if roads is None:
            QMessageBox.warning(self, APP_TITLE, error)
            return
        dlg = RoadEndsDialog(self, roads)
        chosen = dlg.result_ if dlg.exec() else None
        dlg.deleteLater()
        if chosen is not None and not nextday.save_ends(nextday.merge_ends(nextday.load_ends(), chosen)):
            QMessageBox.warning(self, APP_TITLE, "The road ends could not be saved. Check the settings folder can "
                                                 "be written to, then try again.")

    def _name_date_splits(self) -> None:
        xmls = self._timetable_xmls()
        if not xmls:
            QMessageBox.information(self, APP_TITLE, "Choose the Attune XML first: the date splits are found in "
                                                     "its diagrams.")
            return
        self.name_splits.setEnabled(False)
        workers.start(lambda: stock_jobs.date_splits(xmls, self.q))

    def _date_splits_read(self, spans, error: str) -> None:
        from rstools import datesplit
        from tpt_qt.stock.nextday_dialogs import DateSplitsDialog
        self.name_splits.setEnabled(True)
        if spans is None:
            QMessageBox.warning(self, APP_TITLE, error)
            return
        kept = datesplit.load_names()
        dlg = DateSplitsDialog(self, spans, kept)
        typed = dlg.result_ if dlg.exec() else None
        dlg.deleteLater()
        if typed and not datesplit.save_names(datesplit.merge_names(kept, typed)):
            QMessageBox.warning(self, APP_TITLE, "The names could not be saved. Check the settings folder can be "
                                                 "written to, then try again.")

    # ================================================================================================ drops
    def take_files(self, paths: Sequence[str], target) -> None:
        """Files dropped on a box replace what it holds; dropped elsewhere, each goes to an empty box that takes
        it, or else replaces the file in the box it belongs in (cwn_compare.stock_drop decides)."""
        from rstools.dropping import Slot, route_drop
        if self.running:
            self.window_.statusBar().showMessage("Files can be dropped once the run has finished.", DROP_NOTE_MS)
            return
        keep(paths)
        section = ("berth" if target is not None and any(target in bs for bs in self.berth_boxes.values()) else None)
        drop = stock_drop.route(list(paths), self.mode(), section, target is not None, target is self.util)
        if drop.action == "berth":
            xmls, charts = stock_drop.berth_files(drop.paths)
            if not xmls and not charts:
                QMessageBox.warning(self, APP_TITLE, stock_drop.BERTH_NOTHING)
                return
            mode = stock_drop.berth_mode_for(self.mode(), xmls, charts)
            self.set_mode(mode)

            def takes(e):
                return lambda p: p.lower().endswith(e)
            slots = [Slot(box.text(), takes(stock_drop.BOX_TYPES[kind]), key=box)
                     for box, (_l, kind) in zip(self.berth_boxes[mode], BERTH_MODES[mode][1])]
            _placed, left = route_drop(xmls + charts, slots, next((s for s in slots if s.key is target), None))
            self._fill(slots)
            if left:
                self.window_.statusBar().showMessage(stock_drop.left_out(len(left)), DROP_NOTE_MS)
        elif drop.action == "book_merge":
            self.set_mode("station")
            have = stock_state.entries(self.book_lists["merge"])
            self._set_list("merge", "; ".join(have + [p for p in drop.paths if p not in have]))
        elif drop.action in ("station", "reorder"):
            self.set_mode(drop.action)
            self.util.set_text(drop.paths[0])
        elif drop.action == "warn":
            QMessageBox.warning(self, APP_TITLE, drop.message)
        elif drop.action == "batch":
            self.set_mode("batch")
            slots = self._slots([self.orig, self.upd], os.path.isdir, [None, lambda p: True])
            route_drop(drop.paths, slots, next((s for s in slots if s.key is target), None))
            self._fill(slots)
        elif drop.action == "reorder_file":
            self.util.set_text(drop.paths[0])
        else:
            self._drop_cwns(drop.paths, target)

    @staticmethod
    def _slots(boxes, accepts, prefer=None) -> list:
        """The boxes as rstools.dropping slots (key: the box), each taking the files `accepts` says."""
        from rstools.dropping import Slot
        prefer = prefer or [None] * len(boxes)
        return [Slot(b.text(), accepts, prefer=pf, key=b) for b, pf in zip(boxes, prefer)]

    @staticmethod
    def _fill(slots) -> None:
        """The boxes a drop filled (rstools.dropping.route_drop) take their new text."""
        for slot in slots:
            if slot.touched:
                slot.key.set_text(slot.text)

    def _drop_cwns(self, files: Sequence[str], target) -> None:
        from cwn_compare.loader import SUPPORTED_EXT
        from cwn_compare.meta import is_comparison_output
        from rstools.dropping import route_drop
        if self.mode() not in ("compare", "cumulative"):
            self.set_mode(self._last["compare"] if self._last["compare"] != "batch" else "compare")
        if len(files) >= 2 and target is None:
            first, second = stock_drop.first_and_second(list(files[:2]), self.mode() == "cumulative")
            self.orig.set_text(first)
            self.upd.set_text(second)
            if len(files) > 2:
                self.window_.statusBar().showMessage(stock_drop.more_than_boxes(len(files) - 2), DROP_NOTE_MS)
        else:
            cumulative = self.mode() == "cumulative"

            def ok(p):
                return os.path.splitext(p)[1].lower() in SUPPORTED_EXT
            slots = self._slots([self.orig, self.upd], ok,
                                [lambda p: cumulative and is_comparison_output(p, quiet=True),
                                 lambda p: not (cumulative and is_comparison_output(p, quiet=True))])
            route_drop(list(files[:1]) if target is None else list(files), slots,
                       next((s for s in slots if s.key is target), None))
            self._fill(slots)
        if self.mode() == "cumulative":
            self._read_prev_info()

    # ================================================================================================ runs
    def _folder_ready(self, folder: str) -> bool:
        return folder_ready(self, APP_TITLE, folder)

    def _warn(self, problem: str) -> bool:
        if problem:
            QMessageBox.warning(self, APP_TITLE, problem)
            return True
        return False

    def run(self) -> None:
        if self.running or self._pairing:
            return
        o = self.collect()
        if o.mode == "batch":
            if self._warn(stock_checks.batch(o)) or not self._folder_ready(o.output_dir):
                return
            self._pairing = True                         # (a second Run meanwhile would ask, and start, twice)
            self.run_bar.run.setEnabled(False)
            self.window_.setCursor(Qt.CursorShape.WaitCursor)
            workers.start(lambda: stock_jobs.batch_pairs(o, self.q))
            return
        if o.mode == "reorder":
            if self._warn(stock_checks.reorder(o)) or not self._folder_ready(o.output_dir):
                return
            self.window_.add_recent("util", o.original)
            self._begin(o, "Putting day variants in order...", lambda: stock_jobs.reorder(o, self.q))
            return
        if o.mode == "station":
            problem, entries = stock_checks.station_book(o)
            if self._warn(problem) or not self._folder_ready(o.output_dir):
                return
            merge = stock_checks.merge_files(o)
            others = stock_state.shown_operators(self._book_ops, self.book_hidden_ops) if merge else None
            self.window_.add_recent("util", o.original)
            self._begin(o, "Making the station working book...",
                        lambda: stock_jobs.station_books(o, entries, merge, others, self.q))
            return
        if o.mode in BERTH_MODES:
            files = stock_checks.berthing_files(o, self._berth_paths(o.mode))
            if self._warn(stock_checks.berthing(o, files)) or not self._folder_ready(o.output_dir):
                return
            for path, (_l, kind) in zip(files, BERTH_MODES[o.mode][1]):
                for one in (p.strip() for p in path.split(";") if p.strip()):
                    self.window_.add_recent(f"berth_{kind}", one)
            self._begin(o, stock_state.berth_status(o.mode), lambda: stock_jobs.berthing(o.mode, files, o, self.q))
            return
        if self._warn(stock_checks.compare(o)) or not self._folder_ready(o.output_dir):
            return
        ticked = [int(k) for k in self.days.chosen()]
        if self._warn(stock_checks.compare_options(o, sorted(self.available_days), ticked)):
            return
        self.window_.add_recent("cwn", o.original, o.updated)
        self._begin(o, "", lambda: stock_jobs.compare(o, self.q))

    def _begin(self, o: Options, status: str, job: Callable[[], None]) -> None:
        """Common start of a run: the settings to start with next time saved, buttons, log and progress reset."""
        import time
        self.window_.opts = stock_state.saved_for_next_time(o)
        self.window_.save_app_settings()
        self.running = True
        self._run_task = stock_state.task_name(self.mode())
        self.result = None
        for b in (self.open_cwn, self.open_rep, self.open_dir):
            b.setEnabled(False)
        self.run_bar.run.setEnabled(False)
        self.task_box.setEnabled(False)                 # (no task change while a run goes)
        self.run_bar.stop.setEnabled(True)
        self.run_bar.bar.setValue(0)
        self.log.clear()
        self.q.reset()
        self._started = time.monotonic()
        self.status.setText(status or "Working...")
        self.window_.host.running(True)
        self.window_.host.progress(0.0)
        workers.start(job)

    def _progress(self, fraction, message: str = "") -> None:
        f = min(max(float(fraction or 0.0), 0.0), 1.0)
        self.run_bar.bar.setValue(round(f * 1000))
        self.window_.host.progress(f)
        if message:
            self.status.setText(message)

    def log_line(self, msg: str, tag: Optional[str] = None) -> None:
        self.log.add(msg, tag)

    def stop_run(self) -> None:
        if self.running and not self.q.stopping:
            self.q.stop()
            self.run_bar.stop.setEnabled(False)
            self.status.setText("Stopping...")

    def _finish(self, how: str = "done") -> None:
        import time
        self.running = False
        self.window_.setCursor(Qt.CursorShape.ArrowCursor)
        self.run_bar.run.setEnabled(True)
        self.task_box.setEnabled(True)                 # (no task change while a run goes)
        self.run_bar.stop.setEnabled(False)
        if how == "done":
            self.run_bar.bar.setValue(1000)
        self.window_.host.running(False)
        self.window_.host.clear(keep_failed=how == "failed")
        self.status.setText({"done": run_texts.took(time.monotonic() - getattr(self, "_started", time.monotonic())),
                             "stopped": run_texts.STOPPED, "failed": run_texts.FAILED}[how])

    def _open(self, path) -> None:
        if path:
            self.window_.open_outputs([path], force=True, remember=False)

    def _result(self, files: dict) -> None:
        self.result = files
        self.open_cwn.setEnabled(bool(files.get("cwn")))
        self.open_dir.setEnabled(bool(files.get("cwn")))
        self.open_rep.setEnabled(bool(files.get("report")))

    def _box(self, text: str, warn: bool = False) -> None:
        """A run's closing message, said in the result bar above the action bar (a Windows notification says it
        when the window is not in front)."""
        head, _sep, rest = text.partition("\n\n")
        self.action_bar.result.say(head, stock_state.short_result(rest.strip()), warn)

    # the jobs' answers (stock_jobs), one handler for each kind of message
    def _compare_done(self, r: dict) -> None:
        from rstools.fsutil import excel_warning
        from rstools.naming import plural
        self._finish()
        self._result({"cwn": r["cwn"], "report": r.get("report")})
        self.window_.notify_done(f"{self._run_task} finished", f"{plural(r['changes'], 'change')} found.")
        self.window_.open_outputs([r["cwn"]])
        warn = excel_warning([r["cwn"], r.get("report")])
        if warn:
            self.log_line("WARNING: " + warn)
        self._box(stock_jobs.comparison_message(r, warn), warn=bool(warn))

    def _book_done(self, path: str, warnings, summary: str) -> None:
        self._finish()
        self._result({"cwn": path})
        for w in warnings:
            self.log_line("WARNING: " + w)
        self.log_line(summary)
        self.window_.notify_done(f"{self._run_task} finished", summary)
        self.window_.open_outputs([path])
        self._box(f"{summary}\n\nSaved: {path}" + "".join(f"\n\n{w}" for w in warnings[:4]), warn=bool(warnings))

    def _berth_done(self, res) -> None:
        from rstools.fsutil import excel_warning
        if not res.chart:                         # (nothing to save: e.g. a CWN with no date splits)
            self._finish()
            for w in res.warnings:
                self.log_line("WARNING: " + w)
            self.log_line(res.summary)
            self._box(PARAS.join([res.summary, *res.warnings[:3]]), warn=bool(res.warnings))
            return
        self._finish()
        self._result({"cwn": res.chart, "report": res.report})
        for w in res.warnings:
            self.log_line("WARNING: " + w)
        self.log_line(res.summary)
        self.window_.notify_done(f"{self._run_task} finished", res.summary)
        self.window_.open_outputs([res.chart])
        warn = excel_warning([res.chart, res.report])
        notes = list(res.warnings) + ([warn] if warn else [])
        self._box(stock_jobs.chart_message(res.summary, res.chart, res.report, notes,
                                           self.mode() not in ("work_berth", "add_others")), warn=bool(notes))

    def _books_done(self, results) -> None:
        from rstools.naming import plural
        made = [r for r in results if r[1]]
        failed = [r for r in results if r[4]]
        self._finish("done" if made else "failed")
        if made:
            self._result({"cwn": made[0][1]})
        for station, _p, warns, summary, err in results:
            self.log_line(f"{station}: {summary or 'not made (' + err + ')'}")
            for w in warns:
                self.log_line(f"  Warning: {w}")
        text = (f"{plural(len(made), 'station working book')} made." if made
                else "No station working book was made.")
        self.window_.notify_done(f"{self._run_task} {'finished' if made else 'failed'}", text, bool(made))
        self.window_.open_outputs([r[1] for r in made])
        self._box(text + (f"\n\nSaved in: {os.path.dirname(made[0][1])}" if made else "")
                  + "".join(f"\n\n{st}: {err}" for st, _p, _w, _s, err in failed[:6]), warn=bool(failed))

    def _reorder_done(self, res: dict) -> None:
        from rstools.fsutil import excel_warning
        self._finish()
        n, tabs, path = res["trains"], res["tabs"], res["path"]
        text = stock_jobs.reorder_text(n, tabs, res.get("merged", 0), bool(res.get("merge")))
        if res.get("merge"):
            text += stock_jobs.apart_text(res.get("apart_timings", []), res.get("apart_diagrams", []))
        self.window_.notify_done(f"{self._run_task} finished", text)
        notes = list(res["warnings"])
        if path:
            self._result({"cwn": path})
            self.log_line(text)
            self.window_.open_outputs([path])
            warn = excel_warning([path])
            notes += [warn] if warn else []
            text += f"\n\nSaved: {path}"
        self._box(text + "".join(f"\n\n{w}" for w in notes[:5]), warn=bool(notes))

    def _batch_paired(self, o: Options, found, error: str) -> None:
        from cwn_compare.batch import workers_for
        from rstools.naming import plural
        self.window_.setCursor(Qt.CursorShape.ArrowCursor)
        try:
            if found is None:
                QMessageBox.warning(self, APP_TITLE, error)
                return
            if self.running:
                return
            pairs, left, right = found
            if not pairs:
                QMessageBox.warning(self, APP_TITLE, stock_state.NO_PAIRS)
                return
            if QMessageBox.question(self, APP_TITLE,
                                    stock_state.batch_question(pairs, left, right, workers_for(pairs))) \
                    != QMessageBox.StandardButton.Yes or self.running:
                return
        finally:
            self._pairing = False
            if not self.running:
                self.run_bar.run.setEnabled(True)
        self._begin(o, "", lambda: stock_jobs.batch(pairs, o, self.q))
        self.log_line(f"Comparing {plural(len(pairs), 'pair')}, {workers_for(pairs)} at a time")

    def _batch_one(self, n: int, total: int, a: str, b: str, res, err) -> None:
        from rstools.naming import plural
        self._progress(n / total)
        self.status.setText(f"Compared {n} of {total}")
        if res:
            self.log_line(f"{os.path.basename(b)}: {plural(res['changes'], 'change')} -> {res['cwn']}")
        else:
            self.log_line(f"{os.path.basename(b)}: not compared ({err})")

    def _batch_stopped(self, n: int, total: int) -> None:
        from rstools.naming import plural
        self._finish("stopped")
        self.status.setText(f"Stopped after {n} of {total}" if n else run_texts.STOPPED)
        if n:
            self.log_line(f"Stopped: {plural(n, 'pair')} of {total} compared and saved (listed above); the others "
                          "were not compared.")
        else:
            self.log_line("Stopped before any pair was compared: nothing was saved.")

    def _batch_done(self, all_results) -> None:
        from rstools.fsutil import excel_warning
        self._finish()
        results = [r for r in all_results if r]
        failed = len(all_results) - len(results)
        if results:
            self._result({"cwn": results[0]["cwn"]})
            self.open_cwn.setEnabled(False)
        warn = excel_warning([r["cwn"] for r in results])
        summary = stock_jobs.batch_summary(results, failed, warn)
        self.log_line(summary)
        self.window_.notify_done(f"{self._run_task} finished", summary, not failed)
        if results:
            cwns = [r["cwn"] for r in results]
            self.window_.open_outputs([os.path.dirname(cwns[0])], saved=cwns)
        self._box(summary, warn=bool(failed or warn))

    def _stopped(self, saved: Sequence[str] = ()) -> None:
        self._finish("stopped")
        if saved:                                 # (the stop came after the run had saved these)
            self.status.setText(run_texts.stopped(saved))
            for path in saved:
                self.log_line("Saved before the stop: " + path)
        else:
            self.log_line("Stopped: nothing was saved.")

    def _failed(self, text: str) -> None:
        self._finish("failed")
        self.log_line("ERROR: " + text)
        self.window_.notify_done(f"{self._run_task} failed", (text.splitlines() or ["Failed"])[0], False)
        self._box(text, warn=True)

    def close_page(self) -> None:
        if self.running:
            self.q.stop()
