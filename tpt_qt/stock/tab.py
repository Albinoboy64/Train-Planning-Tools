"""The Stock Tools page: its header (with the task), its cards in two columns (the input, the task's options and the
output on the left; a comparison's change types or a station book's stations on the right: stock_state.columns),
and the action bar at its foot.

Every decision is the backend's: what each task shows (stock_state.layout, berth_card, columns), the
Options a run is made from (stock_state.collect), its checks (stock_checks, fsutil.check_output_folder), the jobs
(stock_jobs, on a helper thread, reporting through a SignalQueue: the tab reads it only when something arrives)
and the texts of the results. So every output is byte for byte the command line's."""
from __future__ import annotations

import os
from typing import Callable, Collection, Dict, List, Optional, Sequence, Tuple

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (QButtonGroup, QCheckBox, QComboBox, QGridLayout, QHBoxLayout, QLabel, QLineEdit,
                               QListWidget, QMenu, QMessageBox, QPushButton, QRadioButton, QSizePolicy, QVBoxLayout,
                               QWidget)

from rstools.run_texts import warned
from cwn_compare import stock_checks, stock_drop, stock_jobs, stock_specs, stock_state
from cwn_compare.compare import CATEGORIES
from cwn_compare.options import Options
from cwn_compare.stock_specs import (BERTH_MODES, BOOK_GROUPS, CATEGORY_GROUPS, DAY_MODES, REPORT_FORMATS, STOCK_GROUPS)
from rstools import run_texts
from tpt_qt import APP_TITLE, theme, workers
from rstools.filetypes import dialog_filter
from tpt_qt.runpage import RunPage
from tpt_qt.widgets import alive, card as _card, first_lower, form_label_text, note as _small
from tpt_qt.widgets import (LABEL_MOST, ActionBar, CheckGrid, ColourPicker, DayPicker, FileBox, FlowLayout, Form,
                            LabelColumn, LogView, MoreOptions, OpenButton, OutputCard,
                            Pills, RunBar, StatusLine, TaskBox, TwoColumns, enter_runs,
                            finish_title, keep, open_actions, open_files, open_many, page_header, remote, seems_file,
                            set_enabled, settings_link, share_other_files, subheading)

CWN_FILTER = dialog_filter("cwn")                # (rstools.filetypes: one name and set of extensions per kind)
DAYS_LATER = "Days can be picked once both CWNs are chosen (all days are checked until then)."
CWN_EXTS = (".xlsx", ".xlsm", ".xls", ".xlsb", ".xltx", ".xltm")
XML_FILTER = dialog_filter("xml")
CHART_FILTER = dialog_filter("workbook")
VPT_FILTER = dialog_filter("vpt")
BOOK_FILTER = dialog_filter("xml", "vpt", name="Attune XML or VPT")
OTHER_FILTER = dialog_filter("xml", "vpt", "cif", "f3", name="Other operators' files")
MERGE_EXTS = (".xml", ".vpt", ".cif", ".mca", ".txt", ".pdf", ".docx", ".docm")
BOX_EXTS = {"xml": (".xml",), "xlsx": (".xlsx", ".xlsm"), "vpt": (".vpt",), "other": stock_drop.OTHERS,
            "plan": stock_drop.BOX_TYPES["plan"]}
KIND_FILTER = {"xml": XML_FILTER, "xlsx": CHART_FILTER, "vpt": VPT_FILTER,
               "plan": dialog_filter("xml", "vpt", "cif", "prints", name="Timetable files")}
LABELS_MOST = 170                              # px: the label column (a longer label wraps), so both columns fit
BOXES_LEAST = 340                              # px: a file box and its Browse button beside the label column
ONE_COLUMN = 760                               # px: a task with nothing for the right-hand column, at most this wide
ABOUT = ("Compare CWNs and platform workings, put day variants in order, and make station working books and "
         "berthing charts.")
OTHERS_SAVE_MS = 600                           # the other operators' files are shared once their box is still this long
CATS_EDIT, CATS_DONE = "Edit", "Done"          # the folded 'Changes to include' card's button, folded and open


def _row(*widgets: QWidget, indent: int = 0) -> QWidget:
    """Widgets side by side at their own widths, on the left of a row."""
    holder = QWidget()
    lay = QHBoxLayout(holder)
    lay.setContentsMargins(indent, 0, 0, 0)
    lay.setSpacing(theme.GAP)
    for w in widgets:
        lay.addWidget(w)
    lay.addStretch(1)
    return holder


def _wrap(*widgets: QWidget) -> QWidget:
    """As _row, onto a second line where the column is too narrow for one."""
    holder = QWidget()
    lay = FlowLayout(holder, theme.GAP, tall=True, between=theme.GAP)
    for w in widgets:
        lay.add(w)
    return holder


def _block(label: str, widget: QWidget, tip: str = "") -> QWidget:
    """A row too wide to sit beside the label column (the day pills, the output types): its label above it."""
    holder = QWidget()
    lay = QVBoxLayout(holder)
    lay.setContentsMargins(0, 0, 0, 0)
    lay.setSpacing(4)
    head = QLabel(label + ":")
    if tip:
        head.setToolTip(tip)
        widget.setToolTip(tip)
    lay.addWidget(head)
    lay.addWidget(widget)
    holder.setAccessibleName(label)
    return holder


def _beside(text: str) -> QLabel:
    """A few words before a box in the same row, always on one line."""
    label = _small(text if ":" in text else text + ":")      # (a colon, as every other label before a box has)
    label.setWordWrap(False)
    return label


def _top(form: Form, key: str) -> None:
    """A row's label at the top of a tall box (a list, choices one under another), in line with its first line."""
    label = form.label(key)
    form.grid.setAlignment(label, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)
    label.setContentsMargins(0, 5, 0, 0)


class StockTab(RunPage, QWidget):
    def __init__(self, window) -> None:
        super().__init__()
        self.window_ = window
        self.setAccessibleName("Stock Tools")
        self.running = False
        self._pairing = False                  # (the batch folders being paired before the run starts)
        self._batch_saved: Optional[Options] = None   # the batch's settings as saved (its own folder, not the one used)
        self._paired: Tuple[list, list, list] = ([], [], [])     # the batch's pairs and the files left unpaired
        self._syncing = False                  # (the other operators' boxes being made the same)
        self.other_boxes: List[FileBox] = []   # every box showing the other operators' files (Options.other_files)
        self.result: Optional[dict] = None
        self._run_task = ""
        self._ran: Tuple[str, Dict[str, str]] = ("", {})     # the last run's task and files (box_texts)
        self._mode = "compare"
        self._last_mode = "compare"
        self._last = {"compare": "compare", "util": "reorder", "berth": "berth_make"}
        self.available_days: set = set()
        self.cwn_days: Dict[str, tuple] = {}
        self._pending_days: Optional[set] = None
        self._run_when_days_known = False
        self.tokens = {"days": 0, "prev": 0, "pairs": 0, "book": 0, "ops": 0, "round": 0}
        self._round_chart = ""                           # the chart a round's colour was last worked out for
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
            "roundcolour": self._round_colour_read,
            "done": self._compare_done, "bookxml": self._book_xml_read, "pairs": self._pairs_found,
            "batch_pairs": self._batch_paired, "berth_layout": self._layout_read,
            "road_ends": self._road_ends_read, "date_splits": self._date_splits_read, "bookops": self._book_ops_listed,
            "book_done": self._book_done, "berth_done": self._berth_done, "berth_needs": self._berth_needs,
            "books_done": self._books_done,
            "reorder_done": self._reorder_done, "batch_one": self._batch_one, "batch_stopped": self._batch_stopped,
            "batch_done": self._batch_done, "dropped": self._dropped, "stopped": self._stopped,
            "error": self._failed}, self)
        self._timers: Dict[str, QTimer] = {}
        self._build()
        self.load(self.window_.opts)
        changed = getattr(self.window_, "option_changed", None)
        if changed is not None:                    # (another page changed the shared other operators' files)
            changed.connect(self._option_changed)

    # ================================================================================================ layout
    def _build(self) -> None:
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        self.task_box = TaskBox(STOCK_GROUPS)
        self.task_box.activated.connect(lambda _i: self._task_picked())
        outer.addWidget(page_header("Stock Tools", ABOUT, self.task_box, self))
        from tpt_qt.ttline import TimetableLine, padded
        self.timetable_line = TimetableLine(self.window_, "stock", self._task_key, self.box_texts, self.fill_boxes)
        outer.addWidget(padded(self.timetable_line))
        # two columns side by side when they fit, else one above the other (widgets.TwoColumns); every form on the
        # page shares one label column, so every box starts on one line whichever task is shown
        # (only the labels the task shows: a berthing task's long ones made a comparison's boxes too narrow for both
        # columns to fit)
        self.labels = LabelColumn(LABELS_MOST, shown_on=self)
        self.page_scroll = TwoColumns(self)
        self.page_scroll.turned.connect(self._place_cards)
        outer.addWidget(self.page_scroll, 1)
        self.left_col, self.right_col = self.page_scroll.left_col, self.page_scroll.right_col
        self._sampled_others = False                 # (the other operators' boxes hold sample files, not shared)
        left, right = self.page_scroll.left, self.page_scroll.right
        # (built in the order Tab goes through them: the input, the options, a station book's stations, the output,
        # then a comparison's change types)
        self._build_compare()
        self._build_util()
        self._build_berthing()
        self._build_options()
        self._build_book_card()
        self._build_output()
        self._build_categories()
        body = self.page_scroll.widget()
        for c in (self.cmp_card, self.util_card, self.berth_card, self.opts_card, self.book_card, self.out_card,
                  self.cats_card):
            c.setParent(body)                        # (Tab follows the order cards join the page, not the columns)
        for c in (self.cmp_card, self.util_card, self.berth_card, self.opts_card, self.out_card):
            left.addWidget(c)
        left.addStretch(1)
        right.addWidget(self.book_card)
        right.addWidget(self.cats_card)
        right.addStretch(1)
        outer.addWidget(self._build_run())
        self.file_keys(self.out_dir)
        enter_runs(self.run, self.orig, self.upd, self.util, self.earlier,
                   *[b for bs in self.berth_boxes.values() for b in bs],
                   self.issue, self.timetable, self.out_dir, self.out_name, self.book["timetable"],
                   self.book["services"], self.book["label"], self.merge_box)

    def _sub_form(self) -> Tuple[QWidget, Form]:
        """A part of a card shown for some tasks only: a form of its own, with the page's label column."""
        holder = QWidget()
        grid = QGridLayout(holder)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setHorizontalSpacing(theme.GAP + 4)
        grid.setVerticalSpacing(theme.GAP)
        return holder, Form(column=self.labels, grid=grid)

    def _recent(self, kind: str, exts: Sequence[str] = (), ftype: Optional[str] = None) -> Callable[[], List[str]]:
        """The recent files a box offers: its file type's from every page, then its own
        (MainWindow.recent_files; network files are looked at on a helper thread)."""
        return lambda: self.window_.recent_files(kind, exts, ftype)

    def _file_box(self, label: str, recent: Callable[[], List[str]], choose, multi: bool = False) -> FileBox:
        box = FileBox(label, recent, choose, multi=multi)
        box.changed.connect(lambda _t: self._boxes_changed())
        return box

    def _build_compare(self) -> None:
        self.cmp_card = _card("Input")
        self.cmp_form = form = Form(self.cmp_card, self.labels)
        cwns = self._recent("cwn", CWN_EXTS)
        recent = (lambda: [] if self.mode() == "batch" else cwns())     # (a batch takes folders)
        self.orig = self._file_box("Original CWN", recent, self._choose_cwn(True))
        self.upd = self._file_box("Updated CWN", recent, self._choose_cwn(False))
        self.orig.dropped.connect(lambda p: self.take_files(p, self.orig))
        self.upd.dropped.connect(lambda p: self.take_files(p, self.upd))
        self.orig.changed.connect(lambda _t: self._later("prev", 400, self._read_prev_info)
                                  if self.mode() == "cumulative" else None)
        self.orig_lbl = form.add_row("Original CWN", self.orig, key="orig")
        self.upd_lbl = form.add_row("Updated CWN", self.upd, key="upd")
        self.swap = QPushButton("Swap the two files")
        self.swap.setToolTip("Put the original CWN in the updated box, and the updated one in the original box.")
        self.swap.clicked.connect(self._swap)
        self.swap_row = form.add_full(_row(self.swap), under_label=True)
        self.prev_info = form.add_note()
        self.days = DayPicker("Day")
        self.day_picks: List[QPushButton] = self.days.picks
        self.day_note = self.days.note
        self._show_days(set(), DAYS_LATER)           # (as they will be shown: nothing moves a moment later)
        self.days_row = form.add_full(_block("Days to check", self.days,
                                             "Only the trains running on the ticked days are checked and output."))

    def _build_util(self) -> None:
        self.util_card = _card("Input")
        self.util_form = Form(self.util_card, self.labels)
        xmls, cwns = self._recent("util", (".xml",), "xml"), self._recent("util", CWN_EXTS, "cwn")
        self.util = self._file_box("CWN", lambda: xmls() if self.mode() == "station" else cwns(), self._choose_util)
        self.util.dropped.connect(lambda p: self.take_files(p, self.util))
        self.util.changed.connect(lambda _t: self._later("book", 400, self._read_book_xml))
        self.util_lbl = self.util_form.add_row("CWN", self.util, key="util")
        self.book_compare = QCheckBox(stock_specs.BOOK_COMPARE)            # (the station book's only)
        self.book_compare.setToolTip(stock_specs.BOOK_COMPARE_TIP)
        self.book_compare.toggled.connect(lambda _on: self._show_earlier())
        self.util_form.add_full(self.book_compare)
        self.earlier_row, form = self._sub_form()
        self.earlier = self._file_box("Earlier XML", self._recent("util", (".xml",), "xml"), self._choose_earlier)
        self.earlier.dropped.connect(self._earlier_dropped)
        self.earlier.edit.setToolTip(stock_specs.BOOK_EARLIER_TIP)
        form.add_row("Earlier XML", self.earlier, key="earlier")
        self.util_form.add_full(self.earlier_row)

    def _build_berthing(self) -> None:
        self.berth_card = _card("Input", "v")
        lay = self.berth_card.lay                                                    # type: ignore[attr-defined]
        self.berth_rows: Dict[str, List[QWidget]] = {}
        self.berth_boxes: Dict[str, List[FileBox]] = {}
        self.berth_pages: Dict[str, QWidget] = {}
        self.berth_intros: Dict[str, QLabel] = {}
        for mode, (_t, rows, _r, intro) in BERTH_MODES.items():
            page, form = self._sub_form()
            boxes, row_widgets = [], []
            for row, (label, kind) in enumerate(rows):
                words = label.rstrip(":").replace(" (optional)", "")
                plural_words = words.split(",")[0].split(" (")[0]               # ('VPTs, first period's first')
                multi = stock_specs.takes_many(mode, row)                         # (several of each)
                choose = (open_many("Choose other operators' files", OTHER_FILTER) if kind == "other" else
                          open_many("Choose the " + first_lower(plural_words), KIND_FILTER[kind]) if multi else
                          open_files("Choose the " + first_lower(words), KIND_FILTER[kind]))
                recent = self._recent(f"berth_{kind}", BOX_EXTS[kind],
                                      "cwn" if kind == "xlsx" and "CWN" in words else None)
                box = self._file_box(label, recent, choose, multi=multi)
                box.dropped.connect(lambda p, b=box: self.take_files(p, b))
                if kind == "other":
                    self._share_box(box)
                lab = form.add_row(label, box)
                boxes.append(box)
                row_widgets += [lab, box]
            self.berth_intros[mode] = _small(intro)
            self.berth_boxes[mode], self.berth_rows[mode], self.berth_pages[mode] = boxes, row_widgets, page
            lay.addWidget(page)
        self.use_others = QCheckBox("Include other operators' trains")
        self.use_others.setToolTip("Untick to leave the other operators' files out of this run. They stay in the box "
                                   "for next time.")
        lay.addWidget(self.use_others)             # (under the other operators' box, before the task's note)
        for intro_label in self.berth_intros.values():
            lay.addWidget(intro_label)

    def _build_options(self) -> None:
        """The task's own choices: a comparison's output, the order of day variants, a berthing task's chart."""
        self.opts_card = _card("Options", "v")
        lay = self.opts_card.lay                                                     # type: ignore[attr-defined]
        self._build_compare_options(lay)
        self._build_order(lay)
        self._build_chart_options(lay)

    def _build_compare_options(self, lay: QVBoxLayout) -> None:
        self.cmp_options, form = self._sub_form()
        types = QWidget()
        tl = QVBoxLayout(types)
        tl.setContentsMargins(0, 0, 0, 0)
        tl.setSpacing(4)
        self.type_group = QButtonGroup(self)
        self.out_types: Dict[str, QRadioButton] = {}
        for key, text, tip in (("full", "Full CWN with changes highlighted and noted",
                                "Changes are highlighted, with the previous values struck through and change notes "
                                "beside them (as set under Changes to include). Cancelled trains are put back, "
                                "struck through."),
                               ("highlight", "Full CWN with new or changed items highlighted only",
                                "The updated CWN as it is, with anything new or changed highlighted. No previous "
                                "values, change notes or cancelled trains are shown; the change report still lists "
                                "them."),
                               ("acwn", "ACWN (amended trains only)",
                                "Only the amended trains: unchanged trains, and tabs with no changes, are left "
                                "out.")):
            b = QRadioButton(text)
            b.setToolTip(tip)
            b.toggled.connect(lambda _on: self._out_type_changed())
            self.type_group.addButton(b)
            self.out_types[key] = b
            tl.addWidget(b)
        types.setAccessibleName("Output type")
        form.add_full(_block("Output type", types))
        self.tabs = QCheckBox("Highlight tabs that contain changes")
        form.add_full(self.tabs)
        self.cwn_only_changed = QCheckBox("Highlight only what changed")
        self.cwn_only_changed.setToolTip("Mark the changed words in bold in a darker shade of the highlight colour, "
                                         "in place of filling the whole cell.")
        form.add_full(self.cwn_only_changed)
        self.report = QCheckBox("Create a change report as")
        self.report.setToolTip("A list of every change found, in the format chosen beside it.")
        self.report_fmt = Pills(list(REPORT_FORMATS.items()), exclusive=True, label="Change report format")
        form.add_full(_row(self.report, self.report_fmt))
        self.links = QCheckBox("Keep links between tabs (makes the CWN much slower to open)")
        self.links.setToolTip("CWNs contain tens of thousands of clickable headcode links between tabs. Excel opens "
                              "the output far faster without them; the text is kept.")
        form.add_full(self.links)
        lay.addWidget(self.cmp_options)
        self.colour_row, colour_form = self._sub_form()
        self.colour = ColourPicker(self.window_.opts.colour)
        colour_form.add_row("Highlight colour", self.colour, key="colour",
                            tip="The colour this run's changes are highlighted in.")
        lay.addWidget(self.colour_row)

    def _build_order(self, lay: QVBoxLayout) -> None:
        """Putting variants in order: the order, and whether (and when) variants merge."""
        self.order_box = QWidget()
        ol = QVBoxLayout(self.order_box)
        ol.setContentsMargins(0, 0, 0, 0)
        ol.setSpacing(theme.GAP)
        ol.addWidget(subheading("Order of each train's day variants"))
        self.order_group = QButtonGroup(self)
        self.by_day = QRadioButton("By first day run: MO first, then TO, WO, ThO, FO (then SO, Su)")
        self.by_time = QRadioButton("By departure time: earliest first, then by day")
        for b in (self.by_day, self.by_time):
            self.order_group.addButton(b)
            ol.addWidget(b)
            b.toggled.connect(lambda _on: self._boxes_changed())
        self.merge = QCheckBox("Merge weekday variants that are the same apart from their days")
        self.merge_diag = QCheckBox("Also when only the diagram numbers differ")
        self.merge_berth = QCheckBox("Also when they berth for the same next working")
        self.merge_bdiag = QCheckBox("Also when that next working's diagram number differs")
        ol.addWidget(self.merge)
        # what the merge takes into account, under it (greyed together while it is unticked): the train itself
        # (timings) first, then its units (diagramming)
        self.merge_block = QWidget()
        ml = QVBoxLayout(self.merge_block)
        ml.setContentsMargins(24, 0, 0, 0)
        ml.setSpacing(theme.GAP)
        self.merge_timings = subheading("Timings side (individual trains)")
        ml.addWidget(self.merge_timings)
        self.merge_timings_note = _small(stock_jobs.MERGE_TIMINGS_NOTE)
        ml.addWidget(self.merge_timings_note)
        self.merge_diagramming = subheading("Diagramming side (unit diagrams)")
        ml.addWidget(self.merge_diagramming)
        ml.addWidget(self.merge_diag)
        ml.addWidget(self.merge_berth)
        deeper = QHBoxLayout()
        deeper.setContentsMargins(20, 0, 0, 0)
        deeper.addWidget(self.merge_bdiag, 1)
        ml.addLayout(deeper)
        self.merge_first = _small(stock_jobs.MERGE_FIRST_NOTE)
        ml.addWidget(self.merge_first)
        ol.addWidget(self.merge_block)
        for cb in (self.merge, self.merge_berth):
            cb.toggled.connect(lambda _on: self._merge_options())
        self.merge.toggled.connect(lambda _on: self._boxes_changed())
        ol.addWidget(_small("Only each train's own variants move (or merge); nothing else in the CWN changes."))
        lay.addWidget(self.order_box)

    def _build_chart_options(self, lay: QVBoxLayout) -> None:
        """A berthing task's choices (each shown for the tasks that use it: stock_state.berth_card)."""
        self.chart_options, form = self._sub_form()
        self._build_chart_cover(form)
        self._build_chart_nights(form)
        self._build_chart_ticks(form)
        self._build_split_ticks()
        self._build_cwn_tools(form)
        self._build_split_report(form)
        self._build_places(form)
        self._build_chart_marks(form)
        self._build_chart_notes()
        self._build_chart_groups(form)
        lay.addWidget(self.chart_options)

    def _build_chart_cover(self, form: Form) -> None:
        """What the chart is for and what its cover says: the issue, the operator and its locations, the timetable
        and the dates."""
        from rstools.berthing.issues import ISSUES
        self.issue = QComboBox()
        self.issue.setEditable(True)
        self.issue.addItems(["", *ISSUES])
        issue_edit = self.issue.lineEdit()
        assert issue_edit is not None
        issue_edit.setPlaceholderText("Pick a proof, or type the issue")
        self.issue.currentTextChanged.connect(lambda _t: self._boxes_changed())
        self.issue_lbl = form.add_row("Issue on cover", self.issue, optional=True, key="issue")
        self.operator = Pills([("SNGX", "SNGX"), ("TLGN", "TLGN")], exclusive=True, label="Chart for")
        self.operator.toggled.connect(self._operator_changed)
        self.places = QPushButton("Locations on this chart...")
        self.places.setToolTip("Leave some locations off this chart, or add others.")
        self.places.clicked.connect(self._choose_locations)
        self.op_lbl = form.add_row("Chart for", self.operator, key="operator")
        self.places_lbl = _beside("Locations: the usual set")
        form.add_full(_wrap(self.places_lbl, self.places), under_label=True)
        self.timetable = QLineEdit()
        self.timetable.setPlaceholderText("e.g. December 2026")
        self.tt_lbl = form.add_row("Timetable on cover", self.timetable, optional=True, key="timetable")
        self.timetable.textChanged.connect(lambda _t: self._boxes_changed())
        self.cover_dates = QLineEdit()
        self.cover_dates.setPlaceholderText("e.g. 17/05/2027 to 11/12/2027")
        self.cover_dates.setToolTip("The first and last dates on the cover, for a chart made without an Attune XML "
                                    "(an XML gives its own).")
        self.dates_lbl = form.add_row("Dates on cover", self.cover_dates, optional=True, key="cover_dates")

    def _build_chart_nights(self, form: Form) -> None:
        """The nights a chart for a period shows with its sheets, and the rows for each berth."""
        from cwn_compare.stock_specs import PERIOD_SHEETS
        self.period = QLineEdit()
        self.period.setPlaceholderText("e.g. 04/06/2027 to 17/06/2027")
        self.period.setToolTip("The first and last nights to show, up to a whole timetable. The XMLs must cover "
                               "every date; you are asked for more if they do not.")
        self.period.textChanged.connect(lambda _t: self._boxes_changed())
        self.period_sheets = QComboBox()
        for key, words in PERIOD_SHEETS:
            self.period_sheets.addItem(words, key)
        self.period_sheets.setAccessibleName("Sheets")
        self.period_sheets.setToolTip("One sheet for each location across every night, a sheet for each location "
                                      "and week (Friday night to Saturday morning), or both.")
        self.period_lbl = form.add_row("Nights", self.period, key="period")
        # (a row of its own: beside the nights it made the column too wide to stand beside the input at 1,280)
        self.sheets_lbl = form.add_row("Sheets", self.period_sheets, key="period_sheets")
        from cwn_compare.stock_specs import BOX_ROWS
        self.box_rows = QComboBox()
        for key, words in BOX_ROWS:
            self.box_rows.addItem(words, key)
        self.box_rows.setToolTip("How tall each berth's box is: as the layout has it, a row for each 4 cars the "
                                 "berth holds, or only the rows its units need. A note with no room goes in a hover "
                                 "note on the berth's name.")
        self.box_rows_lbl = QLabel(form_label_text("Rows for each berth"))
        self.box_rows_lbl.setBuddy(self.box_rows)
        self.box_rows.setAccessibleName("Rows for each berth")

    def _build_chart_ticks(self, form: Form) -> None:
        """The chart's own ticks (counts, notes, front page, MAINT units) and where next-day workings come from."""
        from cwn_compare.stock_specs import NEXT_DAY_FROM
        self.counts = QCheckBox("Show unit counts for each siding location")
        self.notes = QCheckBox("Show location notes on the chart")
        self.summary = QCheckBox("Add a front page with each location's counts")
        self.maint = QCheckBox("Show MAINT units")
        self.maint.setToolTip("Show the units of MAINT diagrams (maintenance moves) on the chart. They are left off "
                              "unless this is ticked.")
        self.next_from = QComboBox()
        for key, words in NEXT_DAY_FROM:
            self.next_from.addItem(words, key)
        # (as wide as the column gives it, not as its longest choice: that set the page's width)
        self.next_from.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.next_from.setMinimumContentsLength(16)
        self.next_from.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.next_from.setToolTip("Attune's next-working notes can be out of date. The berths option works each one "
                                  "out from where the units stand, and marks any that cannot work.")
        self.next_from.currentIndexChanged.connect(lambda _i: self._boxes_changed())
        self.road_ends = QPushButton("Road ends...")
        self.road_ends.setToolTip("Which end of each platform or road is closed. The app guesses, and you can correct "
                                  "it.")
        self.road_ends.clicked.connect(self._choose_road_ends)
        self.next_lbl = form.add_row("Next-day workings from", self.next_from, self.road_ends, key="next_day")

    def _build_split_ticks(self) -> None:
        """A chart's date split choices, the calendar and the operators, in their rows."""
        self.split = QCheckBox("Split tabs by date where the diagrams differ")
        self.split.setToolTip("Where the timetable has date splits, a tab that changes gets a tab for each part "
                              "beside it, named with the part's dates or the name you give it.")
        self.split.toggled.connect(lambda _on: self._boxes_changed())
        self.split.toggled.connect(lambda _on: self._marks_changed())
        self.name_splits = QPushButton("Name the date splits...")
        self.name_splits.setToolTip("Give each part of the timetable a name for its tabs, in place of its dates.")
        self.name_splits.clicked.connect(self._name_date_splits)
        self.short_weeks = QCheckBox("Show short weeks and small splits")
        self.short_weeks.setToolTip("A week or less is left out, a change that starts on different weekdays is taken "
                                    "into its period, and two weeks or less changing few diagrams is taken into the "
                                    "part beside it. Tick to show them all as parts of their own.")
        self.split_files = QCheckBox("Save each date split as its own file")
        self.split_files.setToolTip("A file for each part of the date splits shown, in place of one file. Each shows "
                                    "the diagrams that run then.")
        self.split_row = _row(self.split, self.name_splits)
        self.parts_row = _row(self.short_weeks, self.split_files)
        self.calendar = QCheckBox("Add a calendar of the date splits")
        self.calendar.setToolTip("A Calendar tab with every date filled in its part's colour (on a chart, with Split "
                                 "tabs by date ticked).")
        self.next_ops = Pills([(k, k) for k in stock_state.SPLIT_OPERATORS], label="Operators")
        self.next_ops.setToolTip("The operators whose units the list covers, worked out with every unit at the "
                                 "berths. None chosen: all of them.")
        self.next_ops_lbl = _beside("Operators")
        self.extra_row = _row(self.calendar, self.next_ops_lbl, self.next_ops)

    def _build_split_report(self, form: Form) -> None:
        """The date splits report's staggers and operators, and the merge check's day groups."""
        self.split_staggers = QCheckBox("Show staggered changes as their own part")
        self.split_staggers.setToolTip("A change that starts on different weekdays is shown in the part it "
                                       "belongs to, as in a chart. Tick to show it as a part of its own.")
        self.split_ops = Pills([(k, k) for k in stock_state.SPLIT_OPERATORS], label="Operators")
        self.split_ops.setToolTip("The operators whose diagrams the report covers. None chosen: all of them.")
        self.split_report_row = form.add_full(_wrap(self.split_staggers, _row(_beside("Operators"),
                                                                                          self.split_ops)))
        self.merge_days = Pills(list(stock_specs.MERGE_DAYS), exclusive=True, label="Day groups")
        self.merge_days.setToolTip(stock_specs.MERGE_DAYS_TIP)
        self.merge_row = form.add_full(_wrap(_beside("Day groups"), self.merge_days))

    def _build_chart_marks(self, form: Form) -> None:
        """The report's tabs to add, and what a chart highlights: missing activities, broken berthing rules and what
        each date split changes."""
        self.split_tabs = Pills(list(stock_state.SPLIT_TABS.items()), label="Add tabs", wraps=True)
        self.split_tabs.setToolTip("Tabs to add to the report: each train that changes, what the parts mean for "
                                   "crews, stations, stock, a calendar and service groups.")
        self.split_tabs_row = form.add_full(_wrap(_beside("Add tabs"), self.split_tabs))
        from rstools.crew.reliefs import PUT_AWAY_TEXT, PUT_AWAY_TIP
        self.split_put_away = QCheckBox(PUT_AWAY_TEXT)
        self.split_put_away.setToolTip(PUT_AWAY_TIP)
        self.put_away_row = form.add_full(_row(self.split_put_away))
        self.split_tabs.toggled.connect(self._crew_tab_changed)
        self._crew_tab_changed()
        self.mark_acts = QCheckBox("Highlight units missing an activity")
        self.mark_acts.setToolTip("Fill each unit whose diagram is missing STABLD, CET, WASH, ATTACH or DETACH, in a "
                                  "colour for each, and list them in the chart's Notes.")
        self.mark_acts.toggled.connect(lambda _on: self._marks_changed())
        self.act_colours = QPushButton("Activity colours...")
        self.act_colours.setToolTip("Choose the colour for each kind of missing activity.")
        self.act_colours.clicked.connect(self._choose_activity_colours)
        self.acts_row = _row(self.mark_acts, self.act_colours)
        self.depots_done = QCheckBox("Assume units at the major depots get a wash and CET")
        self.depots_done.setToolTip("List no missing CET or wash at Lovers Walk, Selhurst, Stewarts Lane, Hornsey, "
                                    "Three Bridges TL Up Depot or Bedford Cauldwell.")
        self.depots_row = _row(self.depots_done)
        self.mark_rules = QCheckBox("Highlight units that break a berthing rule")
        self.mark_rules.setToolTip("Fill each unit that attaches or detaches where it is not allowed, overfills or "
                                   "blocks a road, or is a 12-car Class 700 where one must not be planned, and list "
                                   "them in the chart's Notes.")
        self.rules_btn = QPushButton("Berthing rules...")
        self.rules_btn.setToolTip("Add TPRs and rule books to check against, and choose the colour for each kind of "
                                  "broken rule.")
        self.rules_btn.clicked.connect(self._choose_berthing_rules)
        self.rules_row = _row(self.mark_rules, self.rules_btn)
        self.berth_rule_files: List[str] = []
        self.mark_splits = QCheckBox("Highlight what each date split changes")
        self.mark_splits.setToolTip("On each part's tabs, fill what differs from the main part in the part's colour "
                                    "(chosen under Name the date splits...).")
        self.mark_splits.toggled.connect(lambda _on: self._marks_changed())
        self.split_all = QCheckBox("Include changes the chart does not show")
        self.split_all.setToolTip("Also split and fill for diagrams that changed in a part though the chart shows "
                                  "them the same, such as a new headcode.")
        self.marks_row = _row(self.mark_splits)
        self.split_all_row = _row(self.split_all)
        self.berth_act_colours: Dict[str, str] = {}

    def _crew_tab_changed(self) -> None:
        self.split_put_away.setEnabled("crew" in self.split_tabs.chosen())

    def _build_chart_notes(self) -> None:
        """The notes on each unit's cells, the last two ticks and the links to the Settings pages."""
        from cwn_compare.stock_specs import CELL_NOTES
        self.cell_notes = {key: QCheckBox(words) for key, words in CELL_NOTES}
        self.cell_notes["units"].setToolTip("A note on each unit's cells naming its units, coupled ones together.")
        self.cell_notes["acts"].setToolTip("A note on each unit's cells with its activities where it stands, such as "
                                           "CET or WASH, and their times.")
        self.cell_notes["trains"].setToolTip("A note on each unit's cells with the train it comes in on and the "
                                             "train it leaves on, their locations and times.")
        self.cell_notes_row = _row(*self.cell_notes.values())
        self.only_changed = QCheckBox("Highlight only what changed")
        self.only_changed.setToolTip("Mark the changed words in bold in a darker shade of the highlight colour, in "
                                     "place of filling the whole cell.")
        self.colour_key = QCheckBox("Add a colour key to each sheet")
        self.colour_key.setToolTip("Beside each sheet's grid, a key to the colours used on that sheet, such as "
                                   "STP trains, units not as planned at the berth and each round's changes.")
        # the Settings pages these choices come from
        self.edit_sets = settings_link("Berthing locations...", "Berthing locations", self.window_)
        self.edit_notes = settings_link("Berthing notes...", "Berthing notes", self.window_)
        self.links_row = _row(self.edit_sets, self.edit_notes)

    def _build_chart_groups(self, form: Form) -> None:
        """The ticks put in the form under their headings, the rest under More options."""
        # the ticks under four headings (Q-023, stage 12, as drawn), each heading shown while any of its rows is
        from tpt_qt.widgets import GroupHeading
        self.group_headings: List[GroupHeading] = []
        self.box_rows_row = _row(self.box_rows_lbl, self.box_rows)
        self.more_chart = MoreOptions(self._more_changed)
        for title, rows, add in (
                ("The chart", (self.counts, self.notes, self.links_row, self.summary), form.add_full),
                ("Date splits", (self.split_row, self.extra_row, self.marks_row), form.add_full),
                ("Highlights", (self.acts_row, self.rules_row), form.add_full),
                ("", (self.box_rows_row, self.maint, self.colour_key, self.parts_row, self.depots_row,
                      self.only_changed, self.split_all_row), self.more_chart.lay.addWidget),
                ("Notes on each unit's cell", (self.cell_notes_row,), self.more_chart.lay.addWidget)):
            if title:
                # (the links to Settings alone need no heading over them)
                heading = GroupHeading(title, [row for row in rows if row is not self.links_row])
                self.group_headings.append(heading)
                add(heading)
            for row in rows:
                add(row)
            if add != form.add_full:                 # (a bound method is a new object each time: never `is`)
                self.more_chart.members += rows
        form.add_full(self.more_chart)

    def _more_changed(self) -> bool:
        """Whether a choice the task shows under More options is not as built in."""
        ticks = ((self.maint, self.maint), (self.colour_key, self.colour_key), (self.only_changed, self.only_changed),
                 (self.short_weeks, self.parts_row), (self.split_files, self.parts_row),
                 (self.depots_done, self.depots_row), (self.split_all, self.split_all_row),
                 *((tick, self.cell_notes_row) for tick in self.cell_notes.values()))
        return any(tick.isChecked() and not row.isHidden() for tick, row in ticks) or (
            not self.box_rows_row.isHidden() and self.box_rows.currentData() != "full")

    def _build_output(self) -> None:
        self.out_card = OutputCard("Output", self._recent("output_dir"), column=self.labels, window=self.window_)
        self.out_dir, self.out_name = self.out_card.folder, self.out_card.name

    def _build_book_card(self) -> None:
        """The station book's stations and headings, in the right-hand column (beside its input and output)."""
        self.book_card = _card("Stations")
        self.book_box = self.book_card
        form = Form(self.book_card, self.labels)
        self.book: Dict[str, QLineEdit] = {}
        self.station = QComboBox()
        self.station.setEditable(True)
        station_edit = self.station.lineEdit()
        assert station_edit is not None
        station_edit.setPlaceholderText("Type or pick a station")
        self.book["station"] = station_edit
        add = QPushButton("Add to list")
        add.setToolTip("Add the station (and its platforms) to the stations to make, for a book of each.")
        add.clicked.connect(self._add_station)
        form.add_row("Station", self.station, add, key="station")
        self.book["platforms"] = QLineEdit()
        self.book["platforms"].setPlaceholderText("e.g. 1-4, 7")
        form.add_row("Platforms", self.book["platforms"], optional=True, key="platforms")
        self.stations = QListWidget()
        self.stations.setMaximumHeight(70)
        self.stations.setSelectionMode(QListWidget.SelectionMode.ExtendedSelection)
        buttons = QWidget()
        bl = QVBoxLayout(buttons)
        bl.setContentsMargins(0, 0, 0, 0)
        bl.setSpacing(4)
        for text, tip, slot in (("Remove", "Take the selected stations off the list.",
                                 lambda: self._remove_from(self.stations, "list")),
                                ("Clear", "Take every station off the list.", lambda: self._set_list("list", ""))):
            b = QPushButton(text)
            b.setToolTip(tip)
            b.clicked.connect(slot)
            bl.addWidget(b)
        bl.addStretch(1)
        form.add_row("Stations to make", self.stations, buttons, key="list")
        _top(form, "list")
        self.book_group = QComboBox()
        self.book_group.addItems([shown for _k, shown in BOOK_GROUPS])
        self.book_group.activated.connect(lambda _i: self._book_group_changed())
        form.add_row("Operator", self.book_group, key="operator")
        self.book_notes = Pills(list(stock_state.BOOK_NOTES), label="Notes on each train")
        self.book_notes.setToolTip("A note on each train with its unit diagrams and units, or the train each unit "
                                   "works next. None chosen: no notes.")
        form.add_row("Notes on each train", self.book_notes, optional=True, key="book_notes")
        for key, label in (("timetable", "Timetable name"), ("services", "Services line"), ("label", "Sheet name")):
            self.book[key] = QLineEdit()
            form.add_row(label, self.book[key], optional=True, key=key)
        self.book["timetable"].setToolTip("Filled in from the XML when it is read.")
        self.book["services"].setToolTip("The line under the station's name on the book's first page, such as the "
                                         "operators or routes in it. Blank: none.")
        self.book["label"].setToolTip("The name of the book's sheet in Excel. Blank: the station's name.")
        self.merge_box = FileBox("Other operators", self._recent("berth_other", MERGE_EXTS),
                                 open_many("Other operators' files (Attune XML preferred; VPT, CIF or F3 print)",
                                           OTHER_FILTER), multi=True)
        self.merge_box.edit.setToolTip("Their trains at the station are merged into the book, marked with the "
                                       "operator. An Attune XML gives their stock too (see the user guide, F1).")
        self.merge_box.changed.connect(lambda _t: self._merge_changed())
        self.merge_box.dropped.connect(self._merge_dropped)
        self._share_box(self.merge_box)
        form.add_row("Other operators", self.merge_box, optional=True, key="merge")
        at = int(form.grid.getItemPosition(form.grid.indexOf(self.merge_box))[0])  # type: ignore[index]
        form.grid.removeWidget(self.merge_box)                  # (across the buttons' column: the card fits beside
        form.grid.addWidget(self.merge_box, at, 1, 1, 2)       # the input at the default window size)
        self.ops_button = QPushButton()       # (windows11 draws a tool button's arrow over its text)
        self.ops_button.setText("(none added)")
        self.ops_button.setAccessibleName("Operators shown")
        self.ops_button.setToolTip("Which of the other operators' trains go in the book.")
        self.ops_menu = QMenu(self.ops_button)
        self.ops_button.setMenu(self.ops_menu)
        form.add_row("Operators shown", self.ops_button, key="ops")
        form.grid.setAlignment(self.ops_button, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        self.sheets = Pills([("SX", "SX"), ("SO", "SO"), ("Su", "Su")], label="Sheet")
        form.add_row("Sheets", self.sheets, key="sheets")
        self.book_note = form.add_note()
        self.book_lists = {"list": "", "merge": ""}           # the ';' lists behind the stations list and the box
        for key in ("station", "timetable", "services", "label"):
            self.book[key].textChanged.connect(lambda _t: self._boxes_changed())

    def _build_categories(self) -> None:
        self.cats_card = _card("Changes to include", "v")
        lay = self.cats_card.lay                                                     # type: ignore[attr-defined]
        # folded to one line ('All changes'), with Edit... to open the change types' grid in place
        self.cats_summary = QLabel()
        self.cats_summary.setWordWrap(True)
        self.cats_edit = QPushButton(CATS_EDIT)
        self.cats_edit.setCheckable(True)
        self.cats_edit.setAccessibleName("Edit the changes to include")
        self.cats_edit.setToolTip("Choose which types of change are shown in the CWN and listed in the report.")
        self.cats_edit.toggled.connect(self._show_cats)
        summary_row = QWidget()
        sl = QHBoxLayout(summary_row)
        sl.setContentsMargins(0, 0, 0, 0)
        sl.setSpacing(theme.GAP)
        sl.addWidget(self.cats_summary, 1)
        sl.addWidget(self.cats_edit, 0, Qt.AlignmentFlag.AlignTop)
        lay.addWidget(summary_row)
        self.cats_body = QWidget()
        body = QVBoxLayout(self.cats_body)
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(theme.GAP)
        heads = [("type", "Change type", ""),
                 ("cwn", "Show in\nCWN", "Highlight this type of change in the output CWN. For cancelled trains: "
                                         "put them back struck through, or untick to leave them out."),
                 ("show_old", "Show previous\nvalue / note", "Show the old value struck through above the new one, "
                                                            "and add notes (e.g. what a train used to form). Untick "
                                                            "for highlight only."),
                 ("report", "Include in\nreport", "Untick to leave this type of change out of the change report.")]
        by_key = {c[0]: c for c in CATEGORIES}
        self.cat_grid = CheckGrid(heads, [[(key, by_key[key][1], by_key[key][3]) for key in keys]
                                          for keys in CATEGORY_GROUPS], {},
                                  fixed_off={(key, "show_old") for key in by_key if not by_key[key][2]})
        self.cat_grid.itemChanged.connect(lambda _item: self._show_cats_summary())
        body.addWidget(self.cat_grid)
        reset = QPushButton("Back to built-in")
        reset.setToolTip("Every change type back to the built-in choices.")
        reset.clicked.connect(self._reset_cats)
        hl = QPushButton("Highlight only (no previous values)")
        hl.setToolTip("Untick Show previous value / note for every change type.")
        hl.clicked.connect(self._highlight_only)
        body.addWidget(_row(reset, hl))
        lay.addWidget(self.cats_body)
        self.cats_body.hide()
        self.loose = QCheckBox("Ignore differences only in spacing or punctuation")
        self.loose.setToolTip("Destinations, routing and notes that differ only in spaces or punctuation (e.g. "
                              "'(via  Redhill.)' and '(via Redhill)') are not reported.")
        lay.addWidget(self.loose)
        self.count_diagrams = QCheckBox("Count unit diagram changes")
        self.count_diagrams.setToolTip("Tick so a change to a unit's diagram number (DIAG) is a change too. The same "
                                       "diagram with a letter added (19 and 19A) is not one.")
        lay.addWidget(self.count_diagrams)
        self._show_cats_summary()

    def _build_run(self) -> ActionBar:
        """The action bar: run, Stop, progress, the status line, Open (the last run's files) and the run's details."""
        self.run_bar = RunBar(stock_state.COMPARE_WORDS)
        self.run_bar.run.clicked.connect(self.run)
        self.run_bar.stop.clicked.connect(self.stop_run)
        self.status = StatusLine(run_texts.READY)
        self.status.setAccessibleName("Status")
        self.log = LogView(self.window_.colours())
        # Open: what the last run made, its change report and their folder, with 'Open outputs when finished'
        self.open_button = OpenButton(self.window_, report=True)
        self.action_bar = ActionBar(self.run_bar, self.status, self.log, [self.open_button], self)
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
        self.cover_dates.setText(f.berth_dates)
        self.period.setText(f.berth_period)
        self.period_sheets.setCurrentIndex(max(0, self.period_sheets.findData(f.berth_period_sheets)))
        self.counts.setChecked(f.berth_counts)
        self.summary.setChecked(f.berth_summary)
        self.maint.setChecked(f.berth_maint)
        self.box_rows.setCurrentIndex(max(0, self.box_rows.findData(f.berth_box_rows)))
        self.use_others.setChecked(f.use_others)
        self.operator.set_chosen([f.berth_operator])
        self.berth_leave_out, self.berth_add = f.berth_leave_out, f.berth_add
        self.notes.setChecked(f.berth_notes)
        self.next_from.setCurrentIndex(max(0, self.next_from.findData(f.berth_next)))
        self.split.setChecked(f.berth_split)
        self.mark_acts.setChecked(f.berth_mark_acts)
        self.depots_done.setChecked(f.berth_depots_done)
        self.berth_act_colours = dict(f.berth_act_colours)
        self.mark_rules.setChecked(f.berth_mark_rules)
        self.berth_rule_files = list(f.berth_rule_files)
        self.mark_splits.setChecked(f.berth_mark_splits)
        self.split_all.setChecked(f.berth_split_all)
        self.short_weeks.setChecked(f.berth_short_weeks)
        self.split_files.setChecked(f.berth_split_files)
        for key, tick in self.cell_notes.items():
            tick.setChecked(key in f.berth_cell_notes)
        self.only_changed.setChecked(f.berth_only_changed)
        self.colour_key.setChecked(f.berth_colour_key)
        self.split_staggers.setChecked(f.split_staggers)
        self.split_ops.set_chosen(f.split_operators)
        self.merge_days.set_chosen([f.merge_days])
        self._set_places(f.places)
        self.split_tabs.set_chosen(f.split_tabs)
        self.split_put_away.setChecked(f.split_put_away)
        self._crew_tab_changed()
        self.calendar.setChecked(f.berth_calendar)
        self.next_ops.set_chosen(f.next_operators)
        self._set_cwn_tools(f.cwn_tools)
        self._marks_changed()
        for key in ("station", "platforms", "timetable", "services", "label"):
            self.book[key].setText(f.book[key])
        self.earlier.set_text(f.book["earlier"])
        self.book_compare.setChecked(f.book_compare)
        self._set_list("list", f.book["list"])
        self._set_list("merge", f.book["merge"])
        self.book_group.setCurrentText(stock_state.book_group_shown(f.book_group))
        self.book_notes.set_chosen(f.book_notes)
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
        self.cwn_only_changed.setChecked(f.only_changed)
        self.report.setChecked(f.make_report)
        self.links.setChecked(f.keep_links)
        self.report_fmt.set_chosen([f.report_format])
        self.loose.setChecked(f.ignore_spacing)
        self.count_diagrams.setChecked(f.count_diagrams)
        self.out_dir.set_text(f.output_dir)
        for key, values in f.categories.items():
            for what, on in values.items():
                self.cat_grid.set_value(key, what, on)
        if f.other_files is not None and f.other_files != self._other_paths():
            self.merge_box.set_text(stock_state.others_text(f.other_files))     # (every other box follows it)
        self._share_others()
        self._show_services_default()
        self._merge_options()
        self._mode_changed()

    def mode(self) -> str:
        return self._mode

    def _task_key(self) -> str:
        """The task as the Timetable line's lists name it."""
        return stock_state.task_key(self._mode, {"layout": self.period_layout.currentData()} if hasattr(
            self, "period_layout") else None)

    def _fields(self) -> stock_state.Fields:
        mode = self.mode()
        return stock_state.Fields(
            mode=mode, original=self.orig.text(), updated=self.upd.text(), util=self.util.text(),
            variant_order="time" if self.by_time.isChecked() else "day", merge_variants=self.merge.isChecked(),
            merge_diagrams=self.merge_diag.isChecked(), merge_berths=self.merge_berth.isChecked(),
            merge_berth_diagrams=self.merge_bdiag.isChecked(),
            berth_files={m: [b.text() for b in boxes] for m, boxes in self.berth_boxes.items()},
            berth_issue=self.issue.currentText(), berth_timetable=self.timetable.text(),
            berth_dates=self.cover_dates.text(), berth_period=self.period.text(),
            berth_period_sheets=self.period_sheets.currentData() or "whole",
            berth_counts=self.counts.isChecked(), berth_summary=self.summary.isChecked(),
            berth_maint=self.maint.isChecked(), berth_box_rows=self.box_rows.currentData() or "full",
            use_others=self.use_others.isChecked(), berth_operator=self.operator.value() or "SNGX",
            berth_leave_out=self.berth_leave_out, berth_add=self.berth_add, berth_notes=self.notes.isChecked(),
            berth_next=self.next_from.currentData() or "attune", berth_split=self.split.isChecked(),
            berth_mark_acts=self.mark_acts.isChecked(), berth_act_colours=dict(self.berth_act_colours),
            berth_depots_done=self.depots_done.isChecked(),
            berth_mark_rules=self.mark_rules.isChecked(), berth_rule_files=list(self.berth_rule_files),
            berth_mark_splits=self.mark_splits.isChecked(), berth_split_all=self.split_all.isChecked(),
            berth_short_weeks=self.short_weeks.isChecked(), berth_split_files=self.split_files.isChecked(),
            berth_cell_notes=[k for k, tick in self.cell_notes.items() if tick.isChecked()],
            berth_only_changed=self.only_changed.isChecked(), berth_colour_key=self.colour_key.isChecked(),
            split_staggers=self.split_staggers.isChecked(),
            split_operators=[k for k in stock_state.SPLIT_OPERATORS if k in self.split_ops.chosen()],
            split_tabs=[k for k in stock_state.SPLIT_TABS if k in self.split_tabs.chosen()],
            split_put_away=self.split_put_away.isChecked(),
            merge_days=(self.merge_days.chosen() or ["neighbours"])[0], places=self._places(),
            berth_calendar=self.calendar.isChecked(),
            next_operators=[k for k in stock_state.SPLIT_OPERATORS if k in self.next_ops.chosen()],
            cwn_tools=self._cwn_tools(),
            output_type=next((k for k, b in self.out_types.items() if b.isChecked()), "full"),
            colour=self.colour.value, highlight_tabs=self.tabs.isChecked(), make_report=self.report.isChecked(),
            only_changed=self.cwn_only_changed.isChecked(),
            keep_links=self.links.isChecked(), report_format=self.report_fmt.value() or "xlsx",
            ignore_spacing=self.loose.isChecked(), count_diagrams=self.count_diagrams.isChecked(),
            output_dir=self.out_dir.text(), output_name=self.out_name.text(),
            days=self.chosen_days() if mode in DAY_MODES else [], categories=self.cat_grid.values(),
            book={**{k: self.book[k].text() for k in ("station", "platforms", "timetable", "services", "label")},
                  **self.book_lists, "earlier": self.earlier.text()},
            book_group=stock_state.book_group_key(self.book_group.currentText()),
            book_notes=[k for k, _w in stock_state.BOOK_NOTES if k in self.book_notes.chosen()],
            book_compare=self.book_compare.isChecked(),
            book_hidden_ops=list(self.book_hidden_ops), book_days=self.sheets.chosen(),
            other_files=self._other_paths())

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
        for box in (self.orig, self.upd, self.util, self.earlier, self.out_dir,
                    *[b for bs in self.berth_boxes.values() for b in bs]):
            box.set_text("")
        for w in (self.out_name, self.timetable, self.cover_dates, self.period, self.period_names,
                  *self.pl_texts.values(), *self.book.values()):
            w.setText("")
        self._round_chart = ""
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
        mode = self.task_box.mode()
        if mode and mode != self.mode():
            self.set_mode(mode)
            self.timetable_line.task_picked()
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
            self.forget_run()                        # (the last run's result and files are another task's)
        self._last_mode = mode
        self._last[stock_state.section_of(mode)] = mode
        self.cmp_card.setVisible("compare" in look.cards)
        self.util_card.setVisible("util" in look.cards)
        self._show_earlier()
        self.berth_card.setVisible("berth" in look.cards)
        self.order_box.setVisible("order" in look.cards)
        self.book_card.setVisible("book" in look.cards)
        self.cats_card.setVisible("categories" in look.cards)
        self.cmp_options.setVisible("compare_options" in look.cards)
        self.chart_options.setVisible(mode in BERTH_MODES)
        self.days_row.setVisible(look.days)
        if not look.output_name:
            self.out_name.setText("")            # (a batch names each pair after its files)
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
        self.swap_row.setVisible(look.swap)
        self.prev_info.setVisible(mode in ("cumulative", "batch"))   # (else an empty row under Swap)
        self._operator_changed()
        self._place_cards()
        self.offer_samples()
        if mode == "cumulative":
            self._read_prev_info()
        else:
            self.prev_info.setText("")
        if mode == "batch":
            self._show_pairs()
        if mode == "station":
            self._read_book_xml()
        self._boxes_changed()

    def _place_cards(self) -> None:
        """The Options and Output cards in the columns the task puts them in (stock_state.columns): the options on the
        left under the input, or on the right when the task has no list or table there; the output last on the left,
        or above a comparison's change types; one column when nothing is on the right. Where the columns stand one
        above the other, the output goes under the options, so what a task needs is never below it."""
        left, right = stock_state.columns(self.mode(), self.operator.value() or "SNGX")
        cols = self.page_scroll
        cols.moves = self.out_card if tuple(right) == ("options",) else None
        under = cols.moves is not None and not cols.side_by_side()
        out_right = "output" in right or under
        to, off = (cols.right, cols.left) if out_right else (cols.left, cols.right)
        if to.indexOf(self.out_card) < 0:
            off.removeWidget(self.out_card)
            to.insertWidget(0 if out_right and not under else to.count() - 1, self.out_card)     # (above the stretch)
        on_right = "options" in right
        here, there = (cols.right, cols.left) if on_right else (cols.left, cols.right)
        if here.indexOf(self.opts_card) < 0:
            there.removeWidget(self.opts_card)
            at = here.indexOf(self.out_card)                                        # (above the output, if it is here)
            here.insertWidget(here.count() - 1 if at < 0 else at, self.opts_card)
        self.opts_card.setVisible(on_right or "options" in left)
        one = not right
        self.right_col.setVisible(not one)
        self.left_col.setMaximumWidth(ONE_COLUMN if one else (1 << 24) - 1)
        cols.cols.setAlignment(self.left_col, Qt.AlignmentFlag.AlignLeft if one else Qt.AlignmentFlag(0))
        self._fit_labels()

    def _fit_labels(self) -> None:
        """The label column: as wide as on the other tools for a task in one column, where there is room for its
        boxes beside it; else LABELS_MOST, so that both columns fit."""
        room = min(ONE_COLUMN, self.width() - 2 * theme.PAGE_PAD) - 2 * theme.CARD_PAD - 2 * theme.GAP
        self.labels.fit(LABEL_MOST if self.right_col.isHidden() else LABELS_MOST, room, BOXES_LEAST)
        self.labels.refit()

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._fit_labels()

    def _later(self, name: str, ms: int, fn: Callable[[], None]) -> None:
        """fn once the boxes have been still for ms (typing a path): one timer per job, restarted on each change."""
        t = self._timers.get(name)
        if t is None:
            t = self._timers[name] = QTimer(self)
            t.setSingleShot(True)
            t.timeout.connect(fn)
        t.start(ms)

    def _boxes_changed(self) -> None:
        if not hasattr(self, "action_bar"):           # (still being built)
            return
        self.out_card.set_hint(stock_state.default_output_name(self._fields()))
        self.out_name.setProperty("tpt_tip", self.out_name.toolTip())   # (set_hint's tooltip, kept under a why)
        set_enabled(self.out_name, stock_state.layout(self.mode()).output_name,
                    "A batch names each comparison after its pair of files.")
        self._later("days", 500, self._read_days)
        if self.mode() == "batch":
            self._later("pairs", 400, self._show_pairs)
        if self.mode() == "berth_round":
            self._later("round", 500, self._read_round_colour)

    def _read_round_colour(self) -> None:
        """A newly chosen chart's first unused colour, as the round's highlight colour (the planner can change it;
        the command line picks the same when --colour is left out)."""
        boxes = self.berth_boxes.get("berth_round", [])
        path = boxes[0].text().strip().strip('"') if boxes else ""
        if not path or path == self._round_chart or not seems_file(path):
            return
        self._round_chart = path
        self.tokens["round"] += 1
        token = self.tokens["round"]
        workers.start(lambda: stock_jobs.round_colour(path, token, self.q))

    def _round_colour_read(self, token: int, path: str, colour: str) -> None:
        if token == self.tokens["round"] and self.mode() == "berth_round":
            self.colour.set(colour)

    def _operator_changed(self) -> None:
        mode, op = self.mode(), self.operator.value() or "SNGX"
        card = stock_state.berth_card(mode, op, {"layout": self.period_layout.currentData()})
        rows = self.berth_rows.get(mode, [])
        for i in range(len(rows) // 2):
            for w in rows[2 * i:2 * i + 2]:
                w.setVisible(i in card.rows)
        for key, ws in (("issue", (self.issue_lbl, self.issue)), ("edit_sets", (self.edit_sets,)),
                        ("counts", (self.counts,)),
                        ("timetable", (self.tt_lbl, self.timetable, self.dates_lbl, self.cover_dates)),
                        ("dated", (self.period_lbl, self.period, self.sheets_lbl, self.period_sheets)),
                        ("use_others", (self.use_others,)),
                        ("operator", (self.op_lbl, self.operator, self.places, self.places_lbl)),
                        ("notes", (self.notes, self.edit_notes)), ("summary", (self.summary,)),
                        ("maint", (self.maint,)), ("box_rows", (self.box_rows_row,)),
                        ("next_day", (self.next_lbl, self.next_from, self.road_ends)),
                        ("split", (self.split,)),
                        ("name_splits", (self.name_splits,)), ("parts", (self.short_weeks, self.split_files))):
            for w in ws:
                w.setVisible(bool(getattr(card, key)) and mode in BERTH_MODES)
        self.links_row.setVisible(mode in BERTH_MODES and bool(card.edit_sets or card.notes))
        self.split_row.setVisible(mode in BERTH_MODES and bool(card.split or card.name_splits))
        self.parts_row.setVisible(mode in BERTH_MODES and card.parts)
        self.split_report_row.setVisible(mode in BERTH_MODES and (card.split_report or card.merges))
        self.split_staggers.setVisible(mode in BERTH_MODES and card.split_report)
        self.merge_row.setVisible(mode in BERTH_MODES and card.merges)
        for w in self.places_rows:
            w.setVisible(mode in BERTH_MODES and card.places)
        self._places_key()
        for row in (self.split_tabs_row, self.put_away_row):
            row.setVisible(mode in BERTH_MODES and card.split_report)
        self.cell_notes_row.setVisible(mode in BERTH_MODES and card.cell_notes)
        self.only_changed.setVisible(mode in BERTH_MODES and card.only_changed)
        self.colour_key.setVisible(mode in BERTH_MODES and card.colour_key)
        self.calendar.setVisible(mode in BERTH_MODES and card.calendar)
        for w in (self.next_ops_lbl, self.next_ops):
            w.setVisible(mode in BERTH_MODES and card.next_ops)
        self.extra_row.setVisible(mode in BERTH_MODES and (card.calendar or card.next_ops))
        self.build_row.setVisible(mode in BERTH_MODES and card.cwn_build)
        for n, w in enumerate(self.period_rows):
            w.setVisible(mode in BERTH_MODES and card.periods and (n == 0 or not card.own))   # (the layout itself)
        self.period_only.setVisible(not card.own)
        self.colour_row.setVisible(stock_state.layout(mode).colour or card.own)
        self.acts_row.setVisible(mode in BERTH_MODES and (card.marks or card.acts))
        self.depots_row.setVisible(mode in BERTH_MODES and (card.marks or card.acts))
        self.rules_row.setVisible(mode in BERTH_MODES and (card.rules or card.acts))
        self.mark_rules.setVisible(mode in BERTH_MODES and (card.marks or card.acts))
        self.marks_row.setVisible(mode in BERTH_MODES and card.marks)
        self.split_all_row.setVisible(mode in BERTH_MODES and card.marks)
        for heading in self.group_headings:
            heading.follow()
        self.more_chart.follow()
        self.places_lbl.setText(stock_state.places_text(self.berth_leave_out.get(op, []),
                                                        self.berth_add.get(op, [])))
        self.labels.refit()
        self._boxes_changed()

    def _build_cwn_tools(self, form) -> None:
        """The choices of Create a CWN from an Attune XML (its days) and Combine the CWNs of timetable periods."""
        self.build_days = Pills([("SX", "SX"), ("SO", "SO"), ("SU", "Su")], exclusive=True, label="Days")
        self.build_days.setToolTip("The days the CWN is for: Monday to Friday (SX), Saturday (SO) or Sunday (Su).")
        self.build_row = form.add_full(_row(_beside("Days"), self.build_days))
        self.period_layout = QComboBox()
        self.period_layout.setAccessibleName("Layout")
        for key, shown in stock_specs.PERIOD_LAYOUTS:
            self.period_layout.addItem(shown, key)
        self.period_layout.setToolTip("Own tabs: where the Attune XML's diagrams change part way through the "
                                      "timetable, each of the CWN's tabs that changes gets a copy for each part "
                                      "beside it, with that part's diagrams.")
        self.period_layout.currentIndexChanged.connect(lambda _i: self._layout_changed())
        self.period_only = QCheckBox("Only the trains a period changes")
        self.period_only.setToolTip("Separate layout: a period's tab lists only the trains it changes or adds.")
        self.period_mark = QCheckBox("Highlight changes")
        self.period_mark.setToolTip("Highlight what each period changes in its colour. Untick for the notes alone.")
        self.period_mark.toggled.connect(lambda _on: self._periods_changed())
        self.period_whole = QCheckBox("Highlight the whole row")
        self.period_whole.setToolTip("Highlight a changed train's whole rows, not only the cells that changed.")
        self.period_short = QCheckBox("Short notes")
        self.period_short.setToolTip("Say what changed in a few words (Retimed), not in full (Time 07.05 (was "
                                     "07.00)).")
        self.period_diagrams = QCheckBox("Count unit diagram changes")
        self.period_diagrams.setToolTip("Untick so a change to unit diagram numbers alone is not a change.")
        self.period_order = QCheckBox("Put day variants in order first")
        self.period_order.setToolTip("Put each CWN's day variants in order and merge the alike ones before comparing, "
                                     "as Put each train's day variants in order does.")
        self.period_all = QCheckBox("Mark changes the CWN does not show")
        self.period_all.setToolTip("Also mark trains that change only where the CWN does not show (other calls, "
                                   "lines, allowances...), from each period's VPT or the Attune XML's date splits.")
        self.period_names = QLineEdit()
        self.period_names.setAccessibleName("Period names")
        self.period_names.setPlaceholderText("Each cover's name")
        self.period_names.setToolTip("Other names for the periods, first period first, with ; between them. Leave "
                                     "one blank to keep its cover's name (or its dates, from the XML).")
        self.period_rows = [form.add_full(_wrap(_row(_beside("Layout"), self.period_layout), self.period_only)),
                            form.add_full(_wrap(self.period_mark, self.period_whole, self.period_short)),
                            form.add_full(_wrap(self.period_diagrams, self.period_order, self.period_all)),
                            form.add_full(_row(_beside("Period names"), self.period_names))]

    def _build_places(self, form) -> None:
        """The choices of List the trains at chosen locations (Timing Tools' task until 5.0.8)."""
        from rstools.timetable import choices as tt
        self.pl_texts: Dict[str, QLineEdit] = {}
        for key, name, tip in (("places", "Locations", tt.PL_PLACES_TIP), ("d1", "First date", tt.PL_DATES_TIP),
                               ("d2", "Last date", tt.PL_DATES_TIP), ("cdate", "Date to compare with",
                                                                      tt.PL_COMPARE_TIP)):
            line = QLineEdit()
            line.setAccessibleName(name)
            line.setToolTip(tip)
            line.setPlaceholderText("e.g. Brighton; HHE; London Victoria" if key == "places" else "dd/mm/yyyy")
            if key != "places":
                line.setFixedWidth(110)
            line.textChanged.connect(lambda _t: self._boxes_changed())
            self.pl_texts[key] = line
        self.pl_days = Pills(tt.DL_DAYS, label="Days")
        self.pl_show = Pills(tt.PL_SHOW, label="Show")
        self.pl_show.setToolTip(tt.PL_SHOW_TIP)
        self.pl_ops = Pills([(k, k) for k in stock_state.SPLIT_OPERATORS], label="Operators")
        self.pl_ops.setToolTip("Only these operators' trains. None chosen: all of them.")
        self.pl_real = Pills(tt.PL_REAL, exclusive=True, label="Real dwells")
        self.pl_real.setToolTip(tt.PL_REAL_TIP)
        self.pl_hsp_state = _small("")
        self.pl_hsp_state.setAccessibleName("HSP key")
        self.pl_hsp_link = settings_link("Add key...", "Accounts and keys", self.window_)
        self.pl_hsp_row = form.add_full(_row(self.pl_hsp_state, self.pl_hsp_link))
        self.pl_real.toggled.connect(lambda: self._places_key())
        self.places_rows = [form.add_full(_row(_beside("Locations"), self.pl_texts["places"])),
                            form.add_full(_row(_beside("Dates"), self.pl_texts["d1"], QLabel("to"),
                                               self.pl_texts["d2"])),
                            form.add_full(_row(_beside("Days"), self.pl_days)),
                            form.add_full(_row(_beside("Show"), self.pl_show)),
                            form.add_full(_row(_beside("Operators"), self.pl_ops)),
                            form.add_full(_row(_beside("Date to compare with (optional)"), self.pl_texts["cdate"])),
                            form.add_full(_row(_beside("Real dwells"), self.pl_real))]
        self.pl_texts["places"].setMinimumWidth(320)

    def _places_key(self) -> None:
        """The HSP key's state, shown while real dwells come from HSP."""
        from rstools.timetable.choices import hsp_key_text
        from tpt_qt.widgets import set_warn
        wanted = self.mode() == "places" and (self.pl_real.value() or "none") in ("hsp", "both")
        self.pl_hsp_row.setVisible(wanted)
        if not wanted:
            return
        try:
            from rstools.livefeed import account
            has = bool(account.hsp_key())
        except (OSError, ValueError):
            has = False
        text, link = hsp_key_text(has)
        self.pl_hsp_state.setText(text)
        set_warn(self.pl_hsp_state, not has)
        self.pl_hsp_link.setText(link)
        self.pl_hsp_link.setAccessibleName(link)

    def _set_places(self, saved) -> None:
        got = stock_state.place_choices(saved)
        for key, line in self.pl_texts.items():
            line.setText(got[key])
        self.pl_days.set_chosen(list(got["days"]))
        self.pl_show.set_chosen(got["show"].split(","))
        self.pl_ops.set_chosen([k for k in got["ops"].split(",") if k])
        self.pl_real.set_chosen([got["real"]])

    def _places(self) -> Dict[str, str]:
        return stock_state.place_choices({**{k: line.text() for k, line in self.pl_texts.items()},
                                          "days": "".join(self.pl_days.chosen()),
                                          "show": ",".join(self.pl_show.chosen()),
                                          "ops": ",".join(self.pl_ops.chosen()),
                                          "real": self.pl_real.value() or "none"})

    def _layout_changed(self) -> None:
        """The periods' layout decides the boxes and choices shown, and which files the timetable set fills."""
        self._periods_changed()
        if self.mode() == "cwn_periods" and hasattr(self, "action_bar"):
            self._operator_changed()
            self._place_cards()
            self.offer_samples()

    def _periods_changed(self) -> None:
        set_enabled(self.period_only, self.period_layout.currentData() == "separate", "Choose the separate layout "
                    "first.")
        set_enabled(self.period_whole, self.period_mark.isChecked(), "Tick Highlight changes first.")

    def _set_cwn_tools(self, saved) -> None:
        t = stock_state.cwn_tools(saved)
        self.build_days.set_chosen([str(t["days"])])
        self.period_layout.setCurrentIndex(max(0, self.period_layout.findData(t["layout"])))
        for tick, key in ((self.period_only, "only"), (self.period_mark, "mark"), (self.period_whole, "whole"),
                          (self.period_short, "short"), (self.period_diagrams, "diagrams"),
                          (self.period_order, "order"), (self.period_all, "all")):
            tick.setChecked(bool(t[key]))
        self.period_names.setText(str(t["names"]))
        self._periods_changed()

    def _cwn_tools(self) -> dict:
        days = self.build_days.chosen()
        return stock_state.cwn_tools({
            "days": days[0] if days else "SX", "layout": self.period_layout.currentData() or "merged",
            "only": self.period_only.isChecked(), "whole": self.period_whole.isChecked(),
            "mark": self.period_mark.isChecked(), "short": self.period_short.isChecked(),
            "diagrams": self.period_diagrams.isChecked(), "order": self.period_order.isChecked(),
            "all": self.period_all.isChecked(), "names": self.period_names.text()})

    def _merge_options(self) -> None:
        """What a merge takes into account, greyed (and saying why) while Merge is unticked."""
        on = self.merge.isChecked()
        set_enabled(self.merge_block, on, "Tick Merge weekday variants first.")
        set_enabled(self.merge_bdiag, self.merge_berth.isChecked(),
                    "Tick Also when they berth for the same next working first.")

    def _out_type_changed(self) -> None:
        self.cat_grid.set_column_enabled("show_old", not self.out_types["highlight"].isChecked())
        self._show_cats_summary()

    def _show_cats(self, on: bool) -> None:
        """The change types' grid opened in place under the card's line (Edit...), or folded again (Done)."""
        self.cats_body.setVisible(on)
        self.cats_edit.setText(CATS_DONE if on else CATS_EDIT)
        if self.cats_edit.isChecked() != on:
            self.cats_edit.setChecked(on)

    def _show_cats_summary(self) -> None:
        if not hasattr(self, "cats_summary"):          # (still being built)
            return
        highlight = hasattr(self, "out_types") and self.out_types["highlight"].isChecked()
        self.cats_summary.setText(stock_state.categories_summary(self.cat_grid.values(), highlight))

    def _reset_cats(self) -> None:
        from cwn_compare.options import default_categories
        from tpt_qt.widgets import sure
        if not sure(self, "Put every change type back to the built-in choices?"):
            return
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

    def _show_earlier(self) -> None:
        """The station book's tick for changes, and its box while ticked."""
        book = self.mode() == "station"
        self.book_compare.setVisible(book)
        self.earlier_row.setVisible(book and self.book_compare.isChecked())

    def _earlier_dropped(self, paths: Sequence[str]) -> None:
        """An XML (or a VPT) dropped on the station book's earlier box."""
        if self.drops_wait():
            return
        found = [p for p in paths if p.lower().endswith((".xml", ".vpt"))]
        if not found:
            self.say_problem("Drop the earlier timetable's Attune XML (.xml).")
            return
        keep(found[:1])
        self.earlier.set_text(found[0])
        if len(found) > 1:
            self.drop_note(stock_drop.more_than_boxes(len(found) - 1))

    def _choose_earlier(self, parent: QWidget) -> str:
        from PySide6.QtWidgets import QFileDialog
        start = os.path.dirname(self.earlier.text() or self.util.text())
        return QFileDialog.getOpenFileName(parent, "Choose the earlier timetable's Attune XML", start, BOOK_FILTER)[0]

    def _choose_util(self, parent: QWidget) -> str:
        from PySide6.QtWidgets import QFileDialog
        start = os.path.dirname(self.util.text())
        if self.mode() == "station":
            return QFileDialog.getOpenFileName(parent, "Choose the Attune XML (or a VPT)", start, BOOK_FILTER)[0]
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
            self._show_days(set(), DAYS_LATER)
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
        self.days.set_chosen({str(i) for i in range(7) if ((i in pending) if pending else (i in days or not days))})
        why = "" if days else ("Reading which days the CWNs cover." if reading else "Choose both CWNs first.")
        for k, b in self.days.days.buttons.items():
            set_enabled(b, int(k) in days, why or "The CWNs do not cover this day.")
        for b, (_text, test) in zip(self.day_picks, run_texts.DAY_PICKS):
            set_enabled(b, stock_state.pick_offered(days, test), why or "The CWNs do not cover these days.")
        self.days.offer_picks(bool(days))
        self.day_note.setText(note)
        if reading:
            return
        if days:
            self._pending_days = None
        if self._run_when_days_known:
            self._run_when_days_known = False
            QTimer.singleShot(100, self.run)

    def chosen_days(self) -> List[int]:
        return stock_state.chosen_days(self.available_days, {int(k) for k in self.days.chosen()})

    def _read_prev_info(self) -> None:
        if self.mode() != "cumulative":
            return
        path = self.orig.text().strip().strip('"')
        if not seems_file(path):
            self.prev_info.setText("Choose a comparison CWN made earlier by this app.")
            return
        self.tokens["prev"] += 1
        token = self.tokens["prev"]
        self.prev_info.setText("Reading the earlier comparison...")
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
        """The stations to make ('list'), or the other operators' files ('merge'), as a ';' list."""
        if key == "merge":
            self.merge_box.set_text(text)
            self._merge_changed()
            return
        self.book_lists[key] = text
        self.stations.clear()
        for entry in stock_state.entries(text):
            self.stations.addItem(entry)
        self._boxes_changed()

    # ------------------------------------------------------------------------------- the other operators' files
    def _share_box(self, box: FileBox) -> None:
        """A box showing the one list of other operators' files: what is typed, added or dropped in it shows in the
        others at once, and is saved for every tool (the track map, Section 4...) once the box is still."""
        self.other_boxes.append(box)
        box.changed.connect(lambda _t, b=box: self._others_changed(b))

    def _others_changed(self, box: FileBox) -> None:
        if self._syncing:
            return
        self._syncing = True
        try:
            for other in self.other_boxes:
                if other is not box:
                    other.set_text(box.edit.text())
        finally:
            self._syncing = False
        self._later("others", OTHERS_SAVE_MS, self._share_others)

    def _other_paths(self) -> List[str]:
        return stock_state.entries(self.merge_box.text())

    def _share_others(self) -> None:
        """The boxes' list saved as the one every tool shows (a page showing it follows: option_changed). Sample files
        in the boxes are not the planner's: they stay unshared, and the shared list comes back when they go."""
        from rstools.samplefill import any_sample
        paths, was = self._other_paths(), self._sampled_others
        self._sampled_others = any_sample(paths)
        if was and not paths:
            self._follow_others()
        else:
            share_other_files(self.window_, paths)

    def _follow_others(self) -> None:
        """The boxes show the shared list as another page (or Settings) left it."""
        if self._sampled_others:
            return
        shared = list(self.window_.opts.other_files or [])
        if shared != self._other_paths():
            self.merge_box.set_text(stock_state.others_text(shared))

    def _option_changed(self, key: str) -> None:
        if key == "other_files" and alive(self):
            self._follow_others()

    def showEvent(self, event) -> None:
        super().showEvent(event)
        if not self.running:
            self._follow_others()

    def _merge_changed(self) -> None:
        text = "; ".join(stock_state.entries(self.merge_box.text()))
        if text != self.book_lists["merge"]:
            self.book_lists["merge"] = text
            self._later("ops", 400, self._read_book_ops)
        self._boxes_changed()

    def _merge_dropped(self, paths: Sequence[str]) -> None:
        """Other operators' files dropped on their box join those in it."""
        if self.drops_wait():
            return
        have = [os.path.normpath(e) for e in stock_state.entries(self.book_lists["merge"])]
        self._set_list("merge", "; ".join(have + [p for p in (os.path.normpath(x) for x in paths) if p not in have]))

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
        if self.mode() != "station" or not path.lower().endswith((".xml", ".vpt")) or not seems_file(path):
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
        self._xml_note = stock_state.book_note(stations, days, self.util.text().strip().lower().endswith(".vpt"))
        self._show_book_note()
        if start:
            self.window_.rules_reminder(start)             # (a new timetable: are its rules loaded?)
        if self.book_lists["merge"]:
            self._later("ops", 100, self._read_book_ops)      # (the other operators' dates checked against it)

    def _read_book_ops(self) -> None:
        paths = [p for p in (e.strip('"') for e in stock_state.entries(self.book_lists["merge"])) if seems_file(p)]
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
        from rstools.fsutil import split_paths
        xmls = [p for f in files[:at] for p in split_paths(f) if seems_file(p)]
        layout = files[at] if op == "SNGX" and seems_file(files[at]) else ""
        self.places.setEnabled(False)
        workers.start(lambda: stock_jobs.chart_layout(op, xmls, layout, self.q))

    def _layout_read(self, op: str, xmls, layout: str, sheets, error: str) -> None:
        from rstools.berthing import auto, engine
        from tpt_qt.stock.locations import LocationsDialog
        self.places.setEnabled(True)
        if sheets is None:
            self.say_problem(error)
            return
        rows = auto.initial_choices(op, sheets, self.berth_leave_out.get(op, []), self.berth_add.get(op, []))
        find = (lambda log: engine.find_places(xmls, op, layout, log=log)) if xmls else None
        dlg = LocationsDialog(self, op, rows, find)
        chosen = dlg.result_ if dlg.exec() else None
        dlg.deleteLater()                          # (a window opened each time: none kept once closed)
        if chosen is not None:
            self.berth_leave_out[op], self.berth_add[op] = chosen
            self._operator_changed()

    def _xml_rows(self) -> Tuple[int, ...]:
        """The task's Attune XML boxes (the updated ones when adding a round)."""
        return stock_specs.xml_rows(self.mode())

    def _timetable_xmls(self) -> List[str]:
        """The task's Attune XMLs as chosen (the updated ones when adding a round)."""
        from rstools.fsutil import split_paths
        files = self._berth_paths(self.mode())
        picked = [files[i] for i in self._xml_rows() if i < len(files)]
        return [p for f in picked for p in split_paths(f) if seems_file(p)]

    def _ask_for_xml(self, words: str) -> None:
        self.say_problem(words, f"berth:{self._xml_rows()[0]}")

    def _marks_changed(self) -> None:
        """Activity colours... only with its tick box; the date-split marks only with Split tabs by date."""
        if not hasattr(self, "split_all"):          # (still being built)
            return
        set_enabled(self.act_colours, self.mark_acts.isChecked(), "Tick Highlight units missing an activity first.")
        set_enabled(self.depots_done, self.mark_acts.isChecked(), "Tick Highlight units missing an activity first.")
        set_enabled(self.mark_splits, self.split.isChecked(), "Tick Split tabs by date first.")
        set_enabled(self.split_all, self.split.isChecked() and self.mark_splits.isChecked(),
                    "Tick Highlight what each date split changes first.")

    def _choose_berthing_rules(self) -> None:
        from tpt_qt.stock.nextday_dialogs import BerthingRulesDialog
        dlg = BerthingRulesDialog(self, self.berth_rule_files, self.berth_act_colours)
        if dlg.exec() and dlg.result_ is not None:
            self.berth_rule_files, colours = dlg.result_
            self.berth_act_colours = {**self.berth_act_colours, **colours}
        dlg.deleteLater()

    def _choose_activity_colours(self) -> None:
        from tpt_qt.stock.nextday_dialogs import ActivityColoursDialog
        dlg = ActivityColoursDialog(self, self.berth_act_colours)
        if dlg.exec() and dlg.result_ is not None:
            self.berth_act_colours = dlg.result_
        dlg.deleteLater()

    def _choose_road_ends(self) -> None:
        xmls = self._timetable_xmls()
        if not xmls:
            self._ask_for_xml("Choose the Attune XML first. It lists the roads its units berth on.")
            return
        set_enabled(self.road_ends, False, "Reading the roads in the XML...")
        workers.start(lambda: stock_jobs.road_ends(xmls, self.q))

    def _road_ends_read(self, roads, error: str) -> None:
        from rstools.berthing import nextday
        from tpt_qt.stock.nextday_dialogs import RoadEndsDialog
        set_enabled(self.road_ends, True)
        if roads is None:
            self.say_problem(error)
            return
        dlg = RoadEndsDialog(self, roads)
        chosen = dlg.result_ if dlg.exec() else None
        dlg.deleteLater()
        if chosen is not None and not nextday.save_ends(nextday.merge_ends(nextday.load_ends(), chosen)):
            self.say_problem("The road ends could not be saved. Check the settings folder can be written to, then try "
                             "again.")

    def _name_date_splits(self) -> None:
        xmls = self._timetable_xmls()
        if not xmls:
            self._ask_for_xml("Choose the Attune XML first. The date splits are found in its diagrams.")
            return
        set_enabled(self.name_splits, False, "Reading the date splits in the XML...")
        op = (self.operator.value() or "SNGX") if self.mode() == "berth_make" else ""
        short = self.short_weeks.isChecked() and not self.parts_row.isHidden()
        files = self._berth_paths("berth_make") if op == "SNGX" else []
        layout = files[2].strip() if len(files) > 2 else ""
        workers.start(lambda: stock_jobs.date_splits(xmls, self.q, op, short, layout))

    def _date_splits_read(self, found, error: str) -> None:
        from rstools import datesplit
        from tpt_qt.stock.nextday_dialogs import DateSplitsDialog
        set_enabled(self.name_splits, True)
        if found is None:
            self.say_problem(error)
            return
        spans, details = found
        kept = datesplit.load_names()
        colours = datesplit.load_colours()
        from rstools.berthing import activities, rules
        marked = {**activities.COLOURS, **rules.RULE_COLOURS, **self.berth_act_colours}     # (never a mark's)
        dlg = DateSplitsDialog(self, spans, datesplit.carried(spans, kept), details,
                               datesplit.colours_for(spans, colours, list(marked.values())))
        typed = dlg.result_ if dlg.exec() else None
        chosen = dlg.colours_
        dlg.deleteLater()
        if typed and not (datesplit.save_names(datesplit.merge_names(kept, typed, spans))
                          and datesplit.save_colours(datesplit.merge_names(colours, chosen or {}, spans))):
            self.say_problem("The names and colours could not be saved. Check the settings folder can be written to, "
                             "then try again.")

    # ================================================================================================ drops
    def take_files(self, paths: Sequence[str], target=None) -> None:
        """Files dropped on a box replace what it holds; dropped elsewhere, each goes to an empty box that takes
        it, or else replaces the file in the box it belongs in (cwn_compare.stock_drop decides)."""
        if self.drops_wait():
            return
        keep(paths)
        section = ("berth" if target is not None and any(target in bs for bs in self.berth_boxes.values()) else None)
        files, args = list(paths), (self.mode(), section, target is not None, target is self.util)
        if any(remote(p) for p in files):          # (a slow share is looked at off the window's own thread)
            workers.start(lambda: stock_jobs.sorted_drop(files, args, target, self.q))
        else:
            self._dropped(stock_drop.sort_drop(files, *args), target)

    def _dropped(self, drop: stock_drop.Drop, target) -> None:
        """The files dropped put in their boxes, and the status bar says what was left out or why the task changed."""
        from rstools.dropping import Slot, route_drop
        if self.drops_wait():                      # (a run started while a slow share was looked at)
            return
        lost = drop.left
        if drop.action == "berth":
            xmls, charts = stock_drop.berth_files(drop.paths)
            if not xmls and not charts:
                self.say_problem(stock_drop.BERTH_NOTHING)
                return
            mode = stock_drop.berth_mode_for(self.mode(), xmls, charts)
            self.set_mode(mode)

            def takes(e):
                return lambda p: p.lower().endswith(e)
            shown = (stock_specs.period_rows(self.period_layout.currentData()) if mode == "cwn_periods"
                     else range(len(self.berth_boxes[mode])))            # (never into a box its layout does not use)
            slots = [Slot(box.text(), takes(stock_drop.BOX_TYPES[kind]), multi=box.multi, key=box)
                     for i, (box, (_l, kind)) in enumerate(zip(self.berth_boxes[mode], BERTH_MODES[mode][1]))
                     if i in shown]
            _placed, left = route_drop(xmls + charts, slots, next((s for s in slots if s.key is target), None),
                                       join=stock_state.others_text)       # (a box of several files adds them)
            self._fill(slots)
            lost += len(left)
        elif drop.action == "book_merge":
            self.set_mode("station")
            have = stock_state.entries(self.book_lists["merge"])
            self._set_list("merge", "; ".join(have + [p for p in drop.paths if p not in have]))
        elif drop.action in ("station", "reorder"):
            self.set_mode(drop.action)
            self._use_first(drop.paths)
        elif drop.action == "warn":
            self.say_problem(drop.message)
        elif drop.action == "batch":
            self.set_mode("batch")
            slots = self._slots([self.orig, self.upd], lambda p: True, [None, lambda p: True])
            _placed, left = route_drop(drop.paths, slots, next((s for s in slots if s.key is target), None))
            self._fill(slots)
            lost += len(left)
        elif drop.action == "reorder_file":
            self._use_first(drop.paths)
        else:
            self._drop_cwns(drop.paths, target, drop.made)
        if drop.action != "warn" and (drop.message or lost):
            self.drop_note(" ".join(t for t in (drop.message, stock_drop.left_out(lost) if lost else "") if t))

    def _use_first(self, paths: Sequence[str]) -> None:
        """The task's one box takes the first file dropped, and the status line says how many were not used."""
        self.util.set_text(paths[0])
        if len(paths) > 1:
            self.drop_note(stock_drop.more_than_boxes(len(paths) - 1))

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

    def _drop_cwns(self, files: Sequence[str], target, made: Collection[str]) -> None:
        """CWNs dropped: `made` are the comparisons this app made (stock_drop.sort_drop)."""
        from cwn_compare.loader import SUPPORTED_EXT
        from rstools.dropping import route_drop
        if self.mode() not in ("compare", "cumulative"):
            self.set_mode(self._last["compare"] if self._last["compare"] != "batch" else "compare")
        if len(files) >= 2 and target is None:
            first, second = stock_drop.first_and_second(list(files[:2]),
                                                        made if self.mode() == "cumulative" else ())
            self.orig.set_text(first)
            self.upd.set_text(second)
            if len(files) > 2:
                self.drop_note(stock_drop.more_than_boxes(len(files) - 2))
        else:
            cumulative = self.mode() == "cumulative"

            def ok(p):
                return os.path.splitext(p)[1].lower() in SUPPORTED_EXT
            # (a new round: the comparison made earlier goes first; else the first empty box, then the updated CWN's)
            slots = self._slots([self.orig, self.upd], ok,
                                [lambda p: p in made, lambda p: p not in made] if cumulative else None)
            _placed, left = route_drop(list(files[:1]) if target is None else list(files), slots,
                                       next((s for s in slots if s.key is target), None))
            if left:
                self.drop_note(stock_drop.more_than_boxes(len(left)))
            self._fill(slots)
        if self.mode() == "cumulative":
            self._read_prev_info()

    # ================================================================================================ runs
    def file_box(self, key: str) -> Optional[FileBox]:
        """A file box by its key: 'original', 'updated', 'util', 'earlier' (the station book's), or 'berth:0',
        'berth:1'... (the berthing task's boxes in the order BERTH_MODES lists them; rstools.sidebyside.crosslinks
        uses the same keys)."""
        if key.startswith("berth:"):
            boxes = self.berth_boxes.get(self.mode(), [])
            i = int(key.split(":")[1])
            return boxes[i] if i < len(boxes) else None
        return {"original": self.orig, "updated": self.upd, "util": self.util, "earlier": self.earlier}.get(key)

    def box_texts(self) -> Dict[str, str]:
        """The task's file boxes by key (file_box), for Side by side's button after a run."""
        keys = ["original", "updated", "util", "earlier"] + [
            f"berth:{i}" for i in range(len(self.berth_boxes.get(self.mode(), [])))]
        return {k: box.text() for k in keys if (box := self.file_box(k)) is not None}

    def fill_boxes(self, files: Dict[str, str]) -> None:
        """Files put in the task's boxes by key (file_box), as Side by side's 'Make the report...' gives them; the
        last run's result goes (it was another run's)."""
        self.action_bar.result.hide()
        for key, text in files.items():
            box = self.file_box(key) or self._typed_box(key)
            if isinstance(box, FileBox):
                box.set_text(text)
            elif key == "list":
                self._set_list(key, text)
            elif key == "operator":
                self.book_group.setCurrentText(text)
            elif box is not None:
                box.setText(text)
        self._share_others()          # at once: showing the page next follows the shared list (_follow_others)

    def _typed_box(self, key: str) -> Optional[QLineEdit]:
        """A typed box by its key (rstools.samplefill.TEXTS): a sample's station, dates and locations."""
        if key.startswith("pl_"):
            return self.pl_texts.get(key[3:])
        return self.period if key == "period" else self.book.get(key)

    def box_for(self, key: str) -> Optional[QWidget]:
        """The control a check's words are about (stock_checks.Problem.box), for the cursor to go to."""
        if key.startswith("berth:"):
            box = self.file_box(key)
            return box.edit if box is not None else None
        if key == "days":
            return next((b for b in self.days.days.buttons.values() if b.isEnabled()), None)
        if key == "sheets":
            return next(iter(self.sheets.buttons.values()), None)
        if key == "categories":
            self._show_cats(True)
        found = {"original": self.orig.edit, "updated": self.upd.edit, "util": self.util.edit,
                 "earlier": self.earlier.edit,
                 "categories": self.cat_grid, "station": self.station, "platforms": self.book["platforms"],
                 "cover_dates": self.cover_dates, "period": self.period,
                 "pl_places": self.pl_texts["places"], "pl_d1": self.pl_texts["d1"],
                 "pl_days": next(iter(self.pl_days.buttons.values()), None),
                 "pl_show": next(iter(self.pl_show.buttons.values()), None),
                 "pl_real": next(iter(self.pl_real.buttons.values()), None),
                 "output_dir": self.out_dir.edit}
        return found.get(key)

    def say_problem(self, text: str, box: str = "") -> None:
        """Something to put right before a task can run (or a button can do its work): said in the result bar (no
        message box to close), with the cursor put in the box it is about."""
        super().say_problem(text)
        widget = self.box_for(box) if box else None
        if widget is not None and widget.isVisibleTo(self):
            self.page_scroll.ensureWidgetVisible(widget)
            widget.setFocus(Qt.FocusReason.OtherFocusReason)

    def forget_run(self, status: str = run_texts.READY) -> None:
        super().forget_run(status)
        if not self.running:
            self.result = {}

    def _warn(self, problem: str) -> bool:
        """Whether a run was refused, `problem` saying why ('' when nothing stops it)."""
        if problem:
            self.refused(problem, stock_checks.box_of(problem))
            return True
        return False

    def _folder_ready(self, folder: str) -> bool:
        """The output folder can be written to: a network folder (or one that is not a full path) is refused in the
        result bar; a missing one is offered to be made (a question: the planner decides)."""
        from rstools.fsutil import check_output_folder, make_output_folder
        kind, message = check_output_folder(folder)
        if kind == "ok":
            return True
        if kind == "refuse":
            self.refused(message, "output_dir")
            return False
        if QMessageBox.question(self, APP_TITLE, message) != QMessageBox.StandardButton.Yes:
            self.forget_run()
            return False
        problem = make_output_folder(folder)
        if problem:
            self.refused(problem, "output_dir")
            return False
        return True

    def run(self) -> None:
        if self.running or self._pairing:
            return
        o = self.collect()                       # (saved as it is: the page's own folder, blank or not)
        r = stock_state.run_options(o)           # (run with the folder used: the page's own, else Settings')
        files = stock_checks.berthing_files(o, self._berth_paths(o.mode)) if o.mode in BERTH_MODES else []
        merge = stock_checks.merge_files(o) if o.mode == "station" else []
        ticked = [int(k) for k in self.days.chosen()]

        def check() -> Tuple[str, list, str]:
            """What stops the run, a station book's stations, and which of them its files do not have."""
            if o.mode == "station":
                problem, entries = stock_checks.station_book(o)
                return problem, entries, "" if problem else stock_checks.stations_known(o, entries, merge)
            look = {"batch": stock_checks.batch, "reorder": stock_checks.reorder}.get(o.mode, stock_checks.compare)
            return (stock_checks.berthing(o, files) if o.mode in BERTH_MODES else look(o)), [], ""
        self.look_first([o.original, o.updated, *files, *merge], check,
                        lambda found: self._start(o, r, files, merge, ticked, *found))

    def _start(self, o: Options, r: Options, files: List[str], merge: List[str], ticked: List[int], problem: str,
               entries: list, unknown: str) -> None:
        """The run itself, once its checks are done (run): `problem` and `unknown` are what they found."""
        if self._warn(problem) or not self._folder_ready(r.output_dir):
            return
        if o.mode == "batch":
            self._pairing = True                         # (a second Run meanwhile would start twice)
            self._batch_saved = o
            set_enabled(self.run_bar.run, False, "Pairing the CWNs in the two folders...")
            self.window_.setCursor(Qt.CursorShape.WaitCursor)
            workers.start(lambda: stock_jobs.batch_pairs(r, self.q))
            return
        if o.mode == "reorder":
            self.window_.add_recent("util", o.original)
            self._begin(o, "Putting day variants in order...", lambda: stock_jobs.reorder(r, self.q))
            return
        if o.mode == "station":
            if self._warn(unknown):
                return
            others = stock_state.shown_operators(self._book_ops, self.book_hidden_ops) if merge else None
            self.window_.add_recent("util", o.original, *([o.book_earlier] if o.book_compare else []))
            if merge:
                self.window_.add_recent("berth_other", *merge)
            self._begin(o, "Making the station working book...",
                        lambda: stock_jobs.station_books(r, entries, merge, others, self.q))
            return
        if o.mode in BERTH_MODES:
            for path, (_l, kind) in zip(files, BERTH_MODES[o.mode][1]):
                for one in (p.strip() for p in path.split(";") if p.strip()):
                    self.window_.add_recent(f"berth_{kind}", one)
            self._begin(o, stock_state.berth_status(o.mode), lambda: stock_jobs.berthing(o.mode, files, r, self.q))
            return
        if self._warn(stock_checks.compare_options(o, sorted(self.available_days), ticked)):
            return
        self.window_.add_recent("cwn", o.original, o.updated)
        self._begin(o, "", lambda: stock_jobs.compare(r, self.q))

    def _begin(self, o: Options, status: str, job: Callable[[], None]) -> None:
        """Common start of a run: the settings to start with next time saved (`o` as the page holds it: its own
        folder, blank when it uses Settings' one), buttons, log and progress reset."""
        self.window_.opts = stock_state.saved_for_next_time(o, self.window_.opts)
        if o.output_dir:
            self.window_.add_recent("output_dir", o.output_dir)
        self.window_.save_app_settings()
        self._run_task = stock_state.task_name(self.mode())
        self._ran = (self.mode(), self.box_texts())         # (for Side by side's button: the files this run used)
        self._result({})
        self.begin_run(status)
        self.start_run(job)

    def _result(self, files: dict) -> None:
        """What the last run made ({'cwn': output, 'report': its report, 'folder': where a batch saved}), for the
        Open button and its menu."""
        self.result = files
        main = files.get("cwn") or ""
        self.open_button.set_files([main] if main else [], files.get("report") or "", files.get("folder") or "")

    def _name_used(self) -> None:
        """A typed output name lasts one run: once the run has saved, the box is empty again and shows its hint."""
        self.out_card.name_used()

    def _tell(self, summary: str, look: Sequence[str] = (), opens: Sequence[str] = (), *, details: str = "",
              failed: bool = False, check: bool = False) -> None:
        """A run's closing message (RunPage.tell), titled '<task> finished' or '<task> failed', with Open and Open
        folder for what it made, and Browse side by side for a comparison Side by side also has (the files this run
        used)."""
        mode, files = self._ran
        merges = [("Renumber and merge in the Timetable editor", lambda: self.window_.edit_diagrams(
            files.get("berth:0", ""), files.get("berth:1", "")))] if mode == "merges" and not failed else []
        self.tell(f"{self._run_task} failed" if failed else finish_title(self._run_task), summary, look,
                  details=details, failed=failed, check=check,
                  actions=open_actions([p for p in opens if p], self.window_)
                  + self.window_.browse_action("stock", mode, files) + merges)

    def _warning_lines(self, warnings: Sequence[str]) -> None:
        for w in warnings:
            self.log_line(warned(w))

    # the jobs' answers (stock_jobs), one handler for each kind of message
    def _compare_done(self, r: dict) -> None:
        from rstools.fsutil import excel_warning
        self._finish()
        self._result({"cwn": r["cwn"], "report": r.get("report")})
        self._name_used()
        self.window_.open_outputs([r["cwn"]])
        warn = excel_warning([r["cwn"], r.get("report")])
        if warn:
            self._warning_lines([warn])
        self._tell(stock_jobs.comparison_words(r), [r.get("look", ""), warn], [r["cwn"]],
                   details=stock_jobs.saved_words(r["cwn"], r.get("report") or ""))

    def _book_done(self, path: str, warnings, summary: str) -> None:
        self._finish()
        self._result({"cwn": path})
        self._name_used()
        self._warning_lines(warnings)
        self.log_line(summary)
        self.window_.open_outputs([path])
        self._tell(summary, warnings, [path], details=stock_jobs.saved_words(path))

    def _berth_needs(self, text: str) -> None:
        """A dated chart whose nights run past the XMLs' dates: said, and the planner asked for the XMLs of the
        timetable that covers them (added to the XMLs box, and the chart made again)."""
        self._failed(text)
        box = self.berth_boxes.get("berth_dated", [None])[0]
        if box is None or self.mode() != "berth_dated":
            return
        if QMessageBox.question(self, APP_TITLE, text + "\n\nAdd the XMLs now?") != QMessageBox.StandardButton.Yes:
            return
        had = box.text()
        box._browse()
        if box.text() != had:
            self.run()

    def _berth_done(self, res) -> None:
        from rstools.fsutil import excel_warning
        self._finish()
        from rstools.berthing.engine import log_lines, to_look_at
        for line in log_lines(res):               # (notes that only inform as Note:, the rest Warning:)
            self.log_line(line)
        self.log_line(res.summary)
        if not res.chart:                         # (nothing to save: e.g. a CWN with no date splits)
            self._tell("", to_look_at(res) or [res.summary])
            return
        self._result({"cwn": res.chart, "report": res.report})
        self._name_used()
        self.window_.open_outputs([res.chart])
        warn = excel_warning([res.chart, res.report])
        if warn:
            self._warning_lines([warn])
        informs = [w for w in res.warnings if w in getattr(res, "notes", ())]
        self._tell(res.summary, [warn, *to_look_at(res)], [res.chart], check=res.check,
                   details="\n".join([stock_jobs.saved_words(res.chart, res.report), *informs[:2]]))

    def _books_done(self, results) -> None:
        from rstools.naming import plural
        made = [r for r in results if r[1]]
        failed = [r for r in results if r[4]]
        self._finish("failed" if failed else "done")
        if made:
            self._result({"cwn": made[0][1]})
            self._name_used()
        look = []
        for station, _p, warns, summary, err in results:
            self.log_line(f"{station}: {summary or 'not made (' + err + ')'}")
            for w in warns:
                self.log_line(f"  Warning: {w}", "warn")
                look.append(f"{station}: {w}")
        self.window_.open_outputs([r[1] for r in made])
        why = [f"{st}: {err}" for st, _p, _w, _s, err in failed]
        if failed and made:
            why.insert(0, f"{plural(len(failed), 'station working book')} could not be made.")
        self._tell(f"{plural(len(made), 'station working book')} made." if made
                   else "No station working book was made.", why or look, [r[1] for r in made], failed=bool(failed),
                   details=f"Saved in: {os.path.dirname(made[0][1])}" if made else "")

    def _reorder_done(self, res: dict) -> None:
        from rstools.fsutil import excel_warning
        self._finish()
        n, tabs, path = res["trains"], res["tabs"], res["path"]
        text = stock_jobs.reorder_text(n, tabs, res.get("merged", 0), bool(res.get("merge")))
        if res.get("merge"):
            text += stock_jobs.apart_text(res.get("apart_timings", []), res.get("apart_diagrams", []))
        notes = list(res["warnings"])
        if path:
            self._result({"cwn": path})
            self._name_used()
            self.log_line(text)
            self.window_.open_outputs([path])
            notes.insert(0, excel_warning([path]))
        self._tell(text, notes, [path] if path else [],
                   details=stock_jobs.saved_words(path) if path else "")

    def _batch_paired(self, o: Options, found, error: str) -> None:
        """The folders paired: the batch starts at once with the pairs as found (no question); the log lists them
        now, and the result bar says them, with any file left unpaired, after the run. `o`: the run's Options."""
        from cwn_compare.batch import workers_for
        from rstools.naming import plural
        self.window_.unsetCursor()
        saved, self._batch_saved = self._batch_saved or o, None
        try:
            if found is None:
                self.refused(error, "original")
                return
            if self.running:
                return
            pairs, left, right = found
            if not pairs:
                self.refused(stock_state.NO_PAIRS, "original")
                return
        finally:
            self._pairing = False
            if not self.running:
                set_enabled(self.run_bar.run, True)
        self._paired = (list(pairs), list(left), list(right))
        self._begin(saved, "", lambda: stock_jobs.batch(pairs, o, self.q))
        for line in stock_state.pairing_lines(pairs, left, right):
            self.log_line(line)
        self.log_line(f"Comparing {plural(len(pairs), 'pair')}, {workers_for(pairs)} at a time")

    def _batch_one(self, n: int, total: int, a: str, b: str, res, err) -> None:
        from rstools.naming import plural
        self._progress(n / total)
        self.status.setText(f"Compared {n} of {total}")
        if res:
            self.log_line(f"{os.path.basename(b)}: {plural(res['changes'], 'change')} -> {res['cwn']}")
            if res.get("look"):
                self.log_line(f"Warning: {os.path.basename(b)}: {res['look']}")
        else:
            self.log_line(f"Error: {os.path.basename(b)}: not compared ({err})")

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
        results = [r for r in all_results if r]
        failed = len(all_results) - len(results)
        self._finish("failed" if failed else "done")
        folder = os.path.dirname(results[0]["cwn"]) if results else ""
        if results:
            self._result({"folder": folder})
        summary = stock_jobs.batch_summary(results)
        self.log_line(summary)
        if results:
            self.window_.open_outputs([folder], saved=[r["cwn"] for r in results])
        pairs, left, right = self._paired
        note = stock_state.pairing_note(pairs, left, right) if pairs else ""
        self._tell(summary, [stock_jobs.not_compared(failed),
                             stock_jobs.nothing_matched(sum(1 for r in results if r.get("look"))),
                             note if left or right else "", excel_warning([r["cwn"] for r in results])],
                   [folder] if folder else [], failed=bool(failed), details="" if left or right else note)

    def _stopped(self, saved: Sequence[str] = ()) -> None:
        self.stopped_run(saved)
        if saved:                                 # (the stop came after the run had saved these)
            self._name_used()
            self.result = {"cwn": saved[0]}

    def _failed(self, text: str) -> None:
        self._finish("failed")
        self.log_line("Error: " + text)
        title = f"{self._run_task} failed"
        self.notify_end(title, (text.splitlines() or ["Failed"])[0], False)
        self.action_bar.result.fail(title, text.strip())

    def close_page(self) -> None:
        """The choices kept for next time, as the other pages do (the window saves the settings after this)."""
        self._share_others()
        self.window_.opts = stock_state.saved_for_next_time(self.collect(), self.window_.opts)
        if self.running:
            self.q.stop()
