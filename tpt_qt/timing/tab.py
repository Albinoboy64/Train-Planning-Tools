"""The Timing Tools page: its header (with the task), one column of cards (the task's input card: two files to
compare, the Section 4 check's files, the associations check's, the changes sheet's (with its review of the rows,
for notes) or the running check's query; then the Output card, where every tool has it) and the
action bar at its foot.
Every rule is the shared one (rstools.timetable.choices) and every run calls the same engines as the command line
(engine.run, section4.run_check, associations.engine.run, tovr.run), so the files it makes are the
same.

Its choices are kept in timetable.json in the settings folder."""
from __future__ import annotations

import datetime as _dt
import os
from functools import partial
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

from PySide6.QtCore import QDate, QEvent, QStringListModel, Qt
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QCompleter, QDateEdit, QFileDialog, QHBoxLayout,
                               QHeaderView, QLabel, QLineEdit, QPushButton, QTableWidget, QTableWidgetItem,
                               QVBoxLayout, QWidget)

from rstools import run_texts
from rstools.fsutil import split_paths
from rstools.naming import file_label
from rstools.timetable import choices
from tpt_qt import APP_TITLE, workers
from tpt_qt.runpage import RunPage
from tpt_qt.widgets import ActionBar, OpenButton, card as _card, note as _small, page_header, typing_in
from tpt_qt.widgets import FileBox, Form, LabelColumn, LogView, OutputCard, Pills, RunBar, TaskBox, TwoColumns
from tpt_qt.widgets import (StatusLine, alive, enter_runs, finish_title, folder_ready, open_actions, remote,
                            settings_link, share_other_files, start_folder)

TITLE = f"{APP_TITLE} - Timing Tools"

ABOUT = ("Check timetables, train prints, Section 4, Timetable Planning Rules, associations and past running, and "
         "create changes sheets.")
COLUMN_EMS = 64                     # the page's one column: at most this many text heights wide (wider reads badly)
DATE_FORMAT = "dd/MM/yyyy"          # (rstools.statspack.period.parse_date reads it)


def _pair(first: QWidget, second: QWidget) -> QWidget:
    """'[first] to [second]', with no gap between them."""
    row = QWidget()
    lay = QHBoxLayout(row)
    lay.setContentsMargins(0, 0, 0, 0)
    lay.addWidget(first)
    lay.addWidget(QLabel("to"))
    lay.addWidget(second)
    lay.addStretch(1)
    return row


class TimingTab(RunPage, QWidget):
    def __init__(self, window) -> None:
        super().__init__()
        self.window_ = window
        self.setAccessibleName("Timing Tools")
        self.running = False
        self.outputs: List[str] = []
        self._mode = "timetables"
        self._last_cmp = "timetables"
        self._last_dir = ""
        self._ran: Tuple[str, Dict[str, str]] = ("", {})   # the last run's task and files (box_texts)
        self._started = 0.0
        self._quiet = True
        self._stations_asked = False          # the station list for the running check's boxes (read once, off thread)
        self._following = False               # the Other operators box being set from the shared list (opts)
        self.q = workers.SignalQueue()
        self.dispatcher = workers.Dispatcher(self.q, {
            "prog": self._progress, "log": self.log_line, "dropped": self._pdfs_read, "listed": self._take_found,
            "done": self._done, "stations": self._stations_read,
            "s4done": self._s4_done, "asdone": self._as_done, "tvdone": self._tv_done, "tvread": self._tv_read,
            "rndone": self._rn_done,
            "dldone": self._rn_done,
            "csdone": self._rn_done,
            "ccdone": self._rn_done,
            "crdone": self._cr_done,
            "rbdone": self._cr_done,
            "pldone": self._rn_done,
            "wkdone": self._rn_done,
            "rsdone": self._rn_done,
            "stopped": self._stopped,
            "error": self._failed}, self)
        self._build()
        self._apply(self._load_settings())
        self._quiet = False
        changed = getattr(window, "option_changed", None)
        if changed is not None:                      # (settings every tool shares: shown here as they change)
            changed.connect(self._option_changed)
        self._mode_changed()

    # ================================================================================================ layout
    def _build(self) -> None:
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        self.task_box = TaskBox(choices.TASK_GROUPS)
        self.task_box.activated.connect(lambda _i: self._task_picked())
        outer.addWidget(page_header("Timing Tools", ABOUT, self.task_box, self))
        from tpt_qt.ttline import TimetableLine, padded
        self.timetable_line = TimetableLine(self.window_, "timing", self.mode, self.box_texts, self.fill_boxes)
        outer.addWidget(padded(self.timetable_line))
        self.page_scroll = TwoColumns(self)
        outer.addWidget(self.page_scroll, 1)
        # one column of cards, as wide as reads well: the input card, then the Output card under it as on the other
        # tools; the space to the right is left to the window
        self.page_scroll.cols.setStretchFactor(self.page_scroll.right_col, 0)
        self.labels = LabelColumn()                      # (every card's boxes start on one line)
        left = self.page_scroll.left
        self._build_compare(left)
        self._build_section4(left)
        self._build_associations(left)
        self._build_tovr(left)
        self._build_running(left)
        self._build_delays(left)
        self._build_changes(left)
        self._build_check(left)
        self._build_crowding(left)
        self._build_robust(left)
        self._build_places(left)
        self._build_work(left)
        self._build_rsids(left)
        self._build_output(left)
        left.addStretch(1)
        self.page_scroll.right.addStretch(1)
        outer.addWidget(self._build_run())
        self._fit_column()
        enter_runs(self.run, *self.cmp_boxes.values(), *self.s4_boxes.values(), *self.as_boxes.values(),
                   *self.tv_boxes.values(), self.tv_other, *self.rn_boxes.values(),
                   self.dl_xml, self.dl_trains, *self.cs_boxes.values(), *self.cc_boxes.values(),
                   *self.cr_boxes.values(), *self.cr_dates.values(), *self.rb_boxes.values(),
                   *self.rb_dates.values(), *self.pl_boxes.values(), *self.pl_texts.values(),
                   *self.wk_boxes.values(), *self.wk_texts.values(), *self.rs_boxes.values(), self.out.folder,
                   self.out.name)

    def _fit_column(self) -> None:
        """The column's widest, from the text size (looked at again when it changes)."""
        col = self.page_scroll.left_col
        col.setMaximumWidth(max(self.fontMetrics().height() * COLUMN_EMS, col.minimumSizeHint().width()))

    def changeEvent(self, event) -> None:    # noqa: N802 (Qt's name)
        super().changeEvent(event)
        kind = event.type()
        if kind == QEvent.Type.FontChange:
            self._fit_column()
        elif kind == QEvent.Type.ActivationChange and self._mode in (choices.RUNNING, choices.DELAYS,
                                                                     choices.CHECK, choices.CROWDING,
                                                                     choices.ROBUST, choices.PLACES) \
                and not self._quiet:
            self.show_hsp_key()                          # (back from Settings > Accounts and keys: a key added?)

    def _file_box(self, label: str, kind: str, choose, exts: Callable[[], Sequence[str]], multi: bool = False,
                  target: str = "") -> FileBox:
        box = FileBox(label, self._recent(kind, exts), choose, multi=multi)
        box.changed.connect(lambda _t: self._update_name_hint())
        box.dropped.connect(lambda paths, k=target: self.take_files(paths, k))
        return box

    def _cmp_exts(self, side: int) -> Sequence[str]:
        """The files a comparison box takes, for its recent files (the task shown, or the last comparison)."""
        return choices.EXTS[choices.layout(self._mode, self._last_cmp).cmp][side]

    def _build_compare(self, left: QVBoxLayout) -> None:
        self.cmp_card = _card("Input")
        self.cmp_form = Form(self.cmp_card, self.labels)
        self.cmp_labels: Dict[str, QLabel] = {}
        self.cmp_boxes: Dict[str, FileBox] = {}
        for side, key in enumerate(("a", "b")):
            box = self._file_box(key, f"tt_{key}", partial(self._choose_side, side=side),
                                 partial(self._cmp_exts, side), target=key)
            self.cmp_labels[key] = self.cmp_form.add_row(choices.SIDES["timetables"][side], box, key=key)
            self.cmp_boxes[key] = box
        self.swap = QPushButton("Swap the two files")
        self.swap.setToolTip("Put the first box's files in the second and the second's in the first.")
        self.swap.clicked.connect(self._swap)
        self.cmp_form.add_full(self.swap, under_label=True)
        self.cmp_form.grid.setAlignment(self.swap, Qt.AlignmentFlag.AlignLeft)
        self.pax = QCheckBox(choices.PAX_TEXT)
        self.pax.setToolTip(choices.PAX_TIP)
        self.cmp_form.add_full(self.pax, under_label=True)
        self.hl = QCheckBox(choices.HL_TEXT)
        self.hl.setToolTip(choices.HL_TIP)
        self.cmp_form.add_full(self.hl, under_label=True)
        left.addWidget(self.cmp_card)

    def _build_section4(self, left: QVBoxLayout) -> None:
        self.s4_card = _card("Input")
        form = Form(self.s4_card, self.labels)
        self.s4_boxes: Dict[str, FileBox] = {}
        exts = {"xml": (".xml",), "pdf": (".pdf",), "vpt": (".vpt",), "others": choices.OTHERS_EXTS}
        for key, text, multi in choices.S4_BOXES:
            box = self._file_box(text, f"s4_{key}", partial(self._choose_s4, key=key), partial(tuple, exts[key]),
                                 multi=multi, target=f"s4_{key}")
            form.add_row(text, box, key=key)
            self.s4_boxes[key] = box
        others = self.s4_boxes["others"]             # the shared list of other operators' files (opts.other_files)
        others.setToolTip(choices.OTHERS_TIP)
        others.changed.connect(self._others_edited)
        others.edit.editingFinished.connect(self._share_others)
        self.s4_boxes["pdf"].changed.connect(lambda _t: self.show_rule_set())
        row = QWidget()
        lay = QHBoxLayout(row)
        lay.setContentsMargins(0, 0, 0, 0)
        self.rule_note = _small("")
        self.rule_note.setAccessibleName("Section 4 rules used")
        self.rule_sets = settings_link("Rule sets...", "Section 4 rules", self.window_)
        lay.addWidget(self.rule_note, 1)
        lay.addWidget(self.rule_sets, 0, Qt.AlignmentFlag.AlignTop)
        form.add_full(row, under_label=True)
        left.addWidget(self.s4_card)

    def _build_associations(self, left: QVBoxLayout) -> None:
        self.as_card = _card("Input")
        form = Form(self.as_card, self.labels)
        self.as_boxes: Dict[str, FileBox] = {}
        for key, text, exts, ft in choices.ASSOC_BOXES:
            box = self._file_box(text, f"as_{key}", partial(self._choose_assoc, text=text, types=ft),
                                 partial(tuple, exts), target=f"as_{key}")
            form.add_row(text, box, key=key)
            self.as_boxes[key] = box
        form.add_note(choices.ASSOC_NOTE)
        left.addWidget(self.as_card)

    def _build_tovr(self, left: QVBoxLayout) -> None:
        self.tv_card = _card("Input")
        form = Form(self.tv_card, self.labels)
        self.tv_boxes: Dict[str, FileBox] = {}
        for key, text, exts, ft in choices.TOVR_BOXES:
            many = key in choices.TOVR_MULTI
            box = self._file_box(text, f"tv_{key}", partial(self._choose_many if many else self._choose_assoc,
                                                            text=text, types=ft),
                                 partial(tuple, exts), multi=many, target=f"tv_{key}")
            form.add_row(text, box, key=key)
            if key == "report":
                form.add_note(choices.TOVR_NOTE)
            elif key == "xml":
                form.add_note(choices.TOVR_XML_NOTE)
                ops = QWidget()
                row = QHBoxLayout(ops)
                row.setContentsMargins(0, 0, 0, 0)
                self.tv_ops: Dict[str, QCheckBox] = {}
                for name in choices.operators_chosen(""):
                    tick = QCheckBox(name)
                    tick.setChecked(True)
                    tick.setToolTip(choices.TOVR_OPS_TIP)
                    tick.setAccessibleName(f"Show {name} trains")
                    row.addWidget(tick)
                    self.tv_ops[name] = tick
                row.addStretch(1)
                form.add_row(choices.TOVR_OPS_TEXT, ops, key="ops")
            elif key == "trains":
                form.add_note(choices.TOVR_TRAINS_NOTE)
            elif key == "previous":
                form.add_note(choices.TOVR_PREVIOUS_NOTE)
            self.tv_boxes[key] = box
        self.tv_other = QLineEdit()
        self.tv_other.setPlaceholderText("e.g. Bid 5 or Signaller request")
        self.tv_other.setToolTip(choices.TOVR_OTHER_TIP)
        form.add_row(choices.TOVR_OTHER_TEXT, self.tv_other, key="other")
        self.tv_other.setAccessibleName("Other information")
        self.tv_merge = QCheckBox(choices.TOVR_MERGE_TEXT)
        self.tv_merge.setToolTip(choices.TOVR_MERGE_TIP)
        form.add_full(self.tv_merge, under_label=True)
        self.tv_opcol = QCheckBox(choices.TOVR_OPCOL_TEXT)
        self.tv_opcol.setToolTip(choices.TOVR_OPCOL_TIP)
        form.add_full(self.tv_opcol, under_label=True)
        form.add_note(choices.TOVR_ABOUT)
        left.addWidget(self.tv_card)
        self.tv_review = _card("Rows and notes", "v")
        lay = self.tv_review.lay                                                    # type: ignore[attr-defined]
        read = QPushButton(choices.TOVR_REVIEW_TEXT)
        read.setToolTip(choices.TOVR_REVIEW_TIP)
        read.setAccessibleName(choices.TOVR_REVIEW_TEXT)
        read.clicked.connect(self.read_report)
        top = QHBoxLayout()
        top.addWidget(read)
        top.addStretch(1)
        lay.addLayout(top)
        lay.addWidget(_small(choices.TOVR_REVIEW_NOTE))
        self.tv_table = QTableWidget(0, len(choices.TOVR_NOTES_HEADINGS))
        self.tv_table.setHorizontalHeaderLabels(list(choices.TOVR_NOTES_HEADINGS))
        self.tv_table.setAccessibleName("Rows of the changes sheet: reword an alteration, add a note or leave a "
                                        "row off")
        self.tv_table.verticalHeader().setVisible(False)
        self.tv_table.setWordWrap(True)
        self.tv_table.setEditTriggers(QAbstractItemView.EditTrigger.AllEditTriggers)
        head = self.tv_table.horizontalHeader()
        for col in range(len(choices.TOVR_NOTES_HEADINGS)):
            head.setSectionResizeMode(col, QHeaderView.ResizeMode.ResizeToContents)
        head.setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch)
        head.setSectionResizeMode(4, QHeaderView.ResizeMode.Stretch)
        self.tv_table.setMinimumHeight(self.fontMetrics().height() * 16)
        self.tv_table.hide()
        self.tv_table.itemChanged.connect(lambda _item: self._keep_review())
        lay.addWidget(self.tv_table)
        self._tv_keys: List[str] = []                 # each table row's key (tovr.row_key)
        self._tv_words: List[str] = []                # ...and its alteration as the report gives it
        self._tv_report = ""                          # the report the table was read from
        left.addWidget(self.tv_review)

    def _build_running(self, left: QVBoxLayout) -> None:
        """Check running against the plan: the HSP key, two stations, the booked departure times, the dates, the day
        type and the operators."""
        self.rn_card = _card("Input")
        form = Form(self.rn_card, self.labels)
        self.rn_boxes: Dict[str, QLineEdit] = {}

        def box(key: str, name: str, hint: str, tip: str, width: int = 0) -> QLineEdit:
            b = QLineEdit()
            b.setAccessibleName(name)
            b.setPlaceholderText(hint)
            b.setToolTip(tip)
            if width:
                b.setFixedWidth(width)
            b.textChanged.connect(lambda _t: self._update_name_hint())
            self.rn_boxes[key] = b
            return b

        def pair(first: QWidget, second: QWidget) -> QWidget:
            """'[first] to [second]', with no gap between them."""
            row = QWidget()
            lay = QHBoxLayout(row)
            lay.setContentsMargins(0, 0, 0, 0)
            lay.addWidget(first)
            lay.addWidget(QLabel("to"))
            lay.addWidget(second)
            lay.addStretch(1)
            return row
        self.hsp_state = _small("")
        self.hsp_state.setAccessibleName("HSP key")
        self.hsp_link = settings_link("Add key...", "Accounts and keys", self.window_)
        key_row = QWidget()
        lay = QHBoxLayout(key_row)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(self.hsp_state)
        lay.addWidget(self.hsp_link)
        lay.addStretch(1)
        form.add_row("HSP key", key_row, key="hsp")
        form.label("hsp").setBuddy(self.hsp_link)
        station_wide = self.fontMetrics().height() * 16
        self.station_list = QStringListModel(self)
        for key, label, name, hint in (("rn_from", "From station", "From station", "e.g. Brighton or BTN"),
                                       ("rn_to", "To station", "To station", "e.g. London Victoria or VIC")):
            b = box(key, name, hint, choices.RUN_TIP)
            b.setFixedWidth(station_wide)
            completer = QCompleter(self.station_list, b)
            completer.setCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
            completer.setFilterMode(Qt.MatchFlag.MatchContains)
            b.setCompleter(completer)
            form.add_row(label, b, key=key)
        wide = self.fontMetrics().horizontalAdvance("e.g. 00:00") + 24
        t1 = box("rn_t1", "First departure time", "e.g. 07:00", choices.RUN_TIMES_TIP, wide)
        t2 = box("rn_t2", "Last departure time", "e.g. 10:00", choices.RUN_TIMES_TIP, wide)
        form.add_row("Booked departures from", pair(t1, t2), key="times", tip=choices.RUN_TIMES_TIP)
        form.label("times").setBuddy(t1)
        self.rn_dates: Dict[str, QDateEdit] = {}
        for key, name in (("rn_d1", "First date"), ("rn_d2", "Last date")):
            d = QDateEdit()
            d.setDisplayFormat(DATE_FORMAT)
            d.setCalendarPopup(True)
            d.setAccessibleName(name)
            d.setToolTip(choices.RUN_DATES_TIP)
            d.setMaximumDate(QDate.currentDate().addDays(-1))       # (HSP holds trains that have run)
            d.dateChanged.connect(lambda _d: self._update_name_hint())
            self.rn_dates[key] = d
        form.add_row("Dates from", pair(self.rn_dates["rn_d1"], self.rn_dates["rn_d2"]), key="dates",
                     tip=choices.RUN_DATES_TIP)
        form.label("dates").setBuddy(self.rn_dates["rn_d1"])
        self.rn_days = Pills(choices.RUN_DAYS, exclusive=True, label="Days")
        self.rn_days.setToolTip(choices.RUN_DAYS_TIP)
        form.add_row("Days", self.rn_days, key="days")
        tocs = box("rn_tocs", "Operators", "All, or e.g. GX, SN", choices.RUN_TOCS_TIP, station_wide)
        form.add_row("Operators", tocs, optional=True, key="tocs")
        form.add_note(choices.RUN_NOTE)
        left.addWidget(self.rn_card)

    def _date_box(self, name: str, tip: str) -> QDateEdit:
        d = QDateEdit()
        d.setDisplayFormat(DATE_FORMAT)
        d.setCalendarPopup(True)
        d.setAccessibleName(name)
        d.setToolTip(tip)
        d.setMaximumDate(QDate.currentDate())
        d.dateChanged.connect(lambda _d: self._update_name_hint())
        return d

    def _build_delays(self, left: QVBoxLayout) -> None:
        """Check delays for chosen services: the XML, the trains, the dates and days, the source (HSP, Live records
        or both; HSP needs the key) and the options, each off until chosen."""
        self.dl_card = _card("Input")
        form = self._dl_form = Form(self.dl_card, self.labels)
        text = "Attune XML:"
        self.dl_xml = self._file_box(text, "dl_xml", partial(self._choose_assoc, text=text,
                                                             types=choices.FILETYPES[(".xml",)]),
                                     partial(tuple, (".xml",)), target="dl_xml")
        form.add_row(text, self.dl_xml, key="dl_xml")
        self.dl_trains = QLineEdit()
        self.dl_trains.setAccessibleName("Trains")
        self.dl_trains.setPlaceholderText("e.g. 1F23, 2H")
        self.dl_trains.setToolTip(choices.DL_TRAINS_TIP)
        self.dl_trains.textChanged.connect(lambda _t: self._update_name_hint())
        form.add_row("Trains", self.dl_trains, key="dl_trains", tip=choices.DL_TRAINS_TIP)
        self.dl_dates = {k: self._date_box(n, choices.DL_DATES_TIP) for k, n in (("dl_d1", "First date"),
                                                                                ("dl_d2", "Last date"))}
        form.add_row("Dates from", _pair(self.dl_dates["dl_d1"], self.dl_dates["dl_d2"]), key="dl_dates",
                     tip=choices.DL_DATES_TIP)
        form.label("dl_dates").setBuddy(self.dl_dates["dl_d1"])
        self.dl_days = Pills(choices.DL_DAYS, label="Days")
        form.add_row("Days", self.dl_days, key="dl_days")
        self.dl_source = Pills(choices.DL_SOURCES, exclusive=True, label="Source")
        self.dl_source.setToolTip(choices.DL_SOURCE_TIP)
        form.add_row("Source", self.dl_source, key="dl_source")
        from rstools.statspack.model import OPERATORS
        self.dl_ops = Pills([(k, k) for k in OPERATORS], label="Operators")
        self.dl_ops.setToolTip("Only the trains these operators' unit diagrams work. None chosen: all of them.")
        form.add_row("Operators", self.dl_ops, key="dl_ops")
        self.dl_hsp_state = _small("")
        self.dl_hsp_state.setAccessibleName("HSP key")
        self.dl_hsp_link = settings_link("Add key...", "Accounts and keys", self.window_)
        key_row = QWidget()
        lay = QHBoxLayout(key_row)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(self.dl_hsp_state)
        lay.addWidget(self.dl_hsp_link)
        lay.addStretch(1)
        form.add_row("HSP key", key_row, key="dl_hsp")
        form.label("dl_hsp").setBuddy(self.dl_hsp_link)
        self.dl_daily = QCheckBox(choices.DL_DAILY_TEXT)
        form.add_full(self.dl_daily, under_label=True)
        self.dl_sections = QCheckBox(choices.DL_SECTIONS_TEXT)
        form.add_full(self.dl_sections, under_label=True)
        self.dl_compare = QCheckBox(choices.DL_COMPARE_TEXT)
        self.dl_compare.setToolTip(choices.DL_COMPARE_TIP)
        form.add_full(self.dl_compare, under_label=True)
        self.dl_cdates = {k: self._date_box(n, choices.DL_COMPARE_TIP) for k, n in (
            ("dl_c1", "Second range's first date"), ("dl_c2", "Second range's last date"))}
        form.add_row("Second range", _pair(self.dl_cdates["dl_c1"], self.dl_cdates["dl_c2"]), key="dl_second",
                     tip=choices.DL_COMPARE_TIP)
        form.label("dl_second").setBuddy(self.dl_cdates["dl_c1"])
        self.dl_compare.toggled.connect(lambda on: self._dl_form.set_row_visible("dl_second", on))
        self.dl_source.toggled.connect(lambda: self._dl_form.set_row_visible(
            "dl_hsp", self.dl_source.value() != "live"))
        form.add_note(choices.DL_NOTE)
        left.addWidget(self.dl_card)

    def _build_changes(self, left: QVBoxLayout) -> None:
        """Summarise the changes between two timetables: each timetable's XMLs, then the optional evidence (both
        issues of the TPRs and of Section 4, loadings) and earlier summaries for their reasons."""
        self.cs_card = _card("Input")
        form = Form(self.cs_card, self.labels)
        self.cs_boxes: Dict[str, FileBox] = {}
        for key, text, exts, ft in choices.CS_BOXES:
            box = self._file_box(text, f"cs_{key}", partial(self._choose_many, text=text, types=ft),
                                 partial(tuple, exts), multi=True, target=f"cs_{key}")
            form.add_row(text, box, key=key)
            if key == "new":
                form.add_note(choices.CS_NOTE)
            elif key == "reasons":
                form.add_note(choices.CS_REASONS_NOTE)
            self.cs_boxes[key] = box
        self.cs_real = QCheckBox(choices.CS_REAL_TEXT)
        self.cs_real.setToolTip(choices.CS_REAL_TIP)
        self.cs_real.setChecked(True)
        form.add_full(self.cs_real, under_label=True)
        self.cs_crew = QCheckBox(choices.CS_CREW_TEXT)
        self.cs_crew.setToolTip(choices.CS_CREW_TIP)
        form.add_full(self.cs_crew, under_label=True)
        left.addWidget(self.cs_card)

    def _build_check(self, left: QVBoxLayout) -> None:
        """Check whether timetable changes worked: the change summary with its reasons, the two timetables, the
        dates before and after the change, the days, where the runs come from and, for crowding, the loadings."""
        self.cc_card = _card("Input")
        form = self._cc_form = Form(self.cc_card, self.labels)
        self.cc_boxes: Dict[str, FileBox] = {}
        for key, text, exts, ft in choices.CC_BOXES:
            if key == "summary":
                box = self._file_box(text, f"cc_{key}", partial(self._choose_assoc, text=text, types=ft),
                                     partial(tuple, exts), target=f"cc_{key}")
            else:
                box = self._file_box(text, f"cc_{key}", partial(self._choose_many, text=text, types=ft),
                                     partial(tuple, exts), multi=True, target=f"cc_{key}")
            if key.endswith("_load"):
                box.setToolTip(choices.CC_LOAD_TIP)
            form.add_row(text, box, key=key)
            self.cc_boxes[key] = box
        self.cc_dates = {k: self._date_box(n, choices.CC_DATES_TIP) for k, n in (
            ("cc_b1", "First date before the change"), ("cc_b2", "Last date before the change"),
            ("cc_a1", "First date after the change"), ("cc_a2", "Last date after the change"))}
        for key, label, a, b in (("cc_before", "Before the change", "cc_b1", "cc_b2"),
                                 ("cc_after", "After the change", "cc_a1", "cc_a2")):
            form.add_row(label, _pair(self.cc_dates[a], self.cc_dates[b]), key=key, tip=choices.CC_DATES_TIP)
            form.label(key).setBuddy(self.cc_dates[a])
        self.cc_days = Pills(choices.DL_DAYS, label="Days")
        form.add_row("Days", self.cc_days, key="cc_days")
        self.cc_source = Pills(choices.DL_SOURCES, exclusive=True, label="Source")
        self.cc_source.setToolTip(choices.DL_SOURCE_TIP)
        form.add_row("Source", self.cc_source, key="cc_source")
        self.cc_hsp_state = _small("")
        self.cc_hsp_state.setAccessibleName("HSP key")
        self.cc_hsp_link = settings_link("Add key...", "Accounts and keys", self.window_)
        key_row = QWidget()
        lay = QHBoxLayout(key_row)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(self.cc_hsp_state)
        lay.addWidget(self.cc_hsp_link)
        lay.addStretch(1)
        form.add_row("HSP key", key_row, key="cc_hsp")
        form.label("cc_hsp").setBuddy(self.cc_hsp_link)
        self.cc_source.toggled.connect(lambda: self._cc_form.set_row_visible(
            "cc_hsp", self.cc_source.value() != "live"))
        form.add_note(choices.CC_NOTE)
        left.addWidget(self.cc_card)

    def _build_crowding(self, left: QVBoxLayout) -> None:
        """Check crowding and performance: the Attune XMLs, GTR's loading files, the days, where real running comes
        from (the HSP key row for HSP) and its dates, blank for the loadings' own."""
        self.cr_card = _card("Input")
        form = self._cr_form = Form(self.cr_card, self.labels)
        self.cr_boxes: Dict[str, FileBox] = {}
        for key, text, exts, ft in choices.CR_BOXES:
            box = self._file_box(text, f"cr_{key}", partial(self._choose_many, text=text, types=ft),
                                 partial(tuple, exts), multi=True, target=f"cr_{key}")
            form.add_row(text, box, key=key)
            if key == "tprs":
                box.setToolTip(choices.CR_TPR_TIP)
            self.cr_boxes[key] = box
        self.cr_days = Pills(choices.DL_DAYS, label="Days")
        form.add_row("Days", self.cr_days, key="cr_days")
        self.cr_source = Pills(choices.CR_SOURCES, exclusive=True, label="Real running")
        self.cr_source.setToolTip(choices.CR_SOURCE_TIP)
        form.add_row("Real running", self.cr_source, key="cr_source")
        self.cr_hsp_state = _small("")
        self.cr_hsp_state.setAccessibleName("HSP key")
        self.cr_hsp_link = settings_link("Add key...", "Accounts and keys", self.window_)
        key_row = QWidget()
        lay = QHBoxLayout(key_row)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(self.cr_hsp_state)
        lay.addWidget(self.cr_hsp_link)
        lay.addStretch(1)
        form.add_row("HSP key", key_row, key="cr_hsp")
        form.label("cr_hsp").setBuddy(self.cr_hsp_link)
        self.cr_source.toggled.connect(lambda: self._cr_form.set_row_visible(
            "cr_hsp", self.cr_source.value() in ("hsp", "both")))
        wide = self.fontMetrics().horizontalAdvance("00/00/0000") + 24
        self.cr_dates: Dict[str, QLineEdit] = {}
        for key, name in (("cr_d1", "First running date"), ("cr_d2", "Last running date")):
            d = QLineEdit()
            d.setAccessibleName(name)
            d.setPlaceholderText("dd/mm/yyyy")
            d.setToolTip(choices.CR_DATES_TIP)
            d.setFixedWidth(wide)
            self.cr_dates[key] = d
        form.add_row("Running dates", _pair(self.cr_dates["cr_d1"], self.cr_dates["cr_d2"]), optional=True,
                     key="cr_dates", tip=choices.CR_DATES_TIP)
        form.label("cr_dates").setBuddy(self.cr_dates["cr_d1"])
        form.add_note(choices.CR_NOTE)
        left.addWidget(self.cr_card)

    def _build_robust(self, left: QVBoxLayout) -> None:
        """Check how robust the plan is: the Attune XML of the timetable that ran, a new one to compare, the TPRs,
        which check, the days, where real running comes from (the HSP key row for HSP) and its dates."""
        self.rb_card = _card("Input")
        form = self._rb_form = Form(self.rb_card, self.labels)
        self.rb_boxes: Dict[str, FileBox] = {}
        for key, text, exts, ft in choices.RB_BOXES:
            box = self._file_box(text, f"rb_{key}", partial(self._choose_many, text=text, types=ft),
                                 partial(tuple, exts), multi=True, target=f"rb_{key}")
            form.add_row(text, box, key=key, optional=key in choices.RB_OPTIONAL)
            if key == "tprs":
                box.setToolTip(choices.RB_TPR_TIP)
            self.rb_boxes[key] = box
        self.rb_check = Pills(choices.RB_CHECKS, exclusive=True, label="Check")
        self.rb_check.setToolTip(choices.RB_CHECK_TIP)
        form.add_row("Check", self.rb_check, key="rb_check")
        self.rb_check.toggled.connect(self._update_name_hint)
        self.rb_days = Pills(choices.DL_DAYS, label="Days")
        form.add_row("Days", self.rb_days, key="rb_days")
        self.rb_source = Pills(choices.RB_SOURCES, exclusive=True, label="Real running")
        self.rb_source.setToolTip(choices.RB_SOURCE_TIP)
        form.add_row("Real running", self.rb_source, key="rb_source")
        self.rb_hsp_state = _small("")
        self.rb_hsp_state.setAccessibleName("HSP key")
        self.rb_hsp_link = settings_link("Add key...", "Accounts and keys", self.window_)
        key_row = QWidget()
        lay = QHBoxLayout(key_row)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(self.rb_hsp_state)
        lay.addWidget(self.rb_hsp_link)
        lay.addStretch(1)
        form.add_row("HSP key", key_row, key="rb_hsp")
        form.label("rb_hsp").setBuddy(self.rb_hsp_link)
        self.rb_source.toggled.connect(lambda: self._rb_form.set_row_visible(
            "rb_hsp", self.rb_source.value() in ("hsp", "both")))
        wide = self.fontMetrics().horizontalAdvance("00/00/0000") + 24
        self.rb_dates: Dict[str, QLineEdit] = {}
        for key, name in (("rb_d1", "First running date"), ("rb_d2", "Last running date")):
            d = QLineEdit()
            d.setAccessibleName(name)
            d.setPlaceholderText("dd/mm/yyyy")
            d.setToolTip(choices.RB_DATES_TIP)
            d.setFixedWidth(wide)
            self.rb_dates[key] = d
        form.add_row("Running dates", _pair(self.rb_dates["rb_d1"], self.rb_dates["rb_d2"]), optional=True,
                     key="rb_dates", tip=choices.RB_DATES_TIP)
        form.label("rb_dates").setBuddy(self.rb_dates["rb_d1"])
        form.add_note(choices.RB_NOTE)
        left.addWidget(self.rb_card)

    def _build_places(self, left: QVBoxLayout) -> None:
        """List the trains at chosen locations: the timetable's files, the locations, the dates and days, what to
        show, the operators, a date or timetable to compare with and the real dwells (the HSP key row for HSP)."""
        self.pl_card = _card("Input")
        form = self._pl_form = Form(self.pl_card, self.labels)
        self.pl_boxes: Dict[str, FileBox] = {}
        for key, text, exts, ft in choices.PL_BOXES:
            box = self._file_box(text, f"pl_{key}", partial(self._choose_many, text=text, types=ft),
                                 partial(tuple, exts), multi=True, target=f"pl_{key}")
            form.add_row(text, box, key=key, optional=key in choices.PL_OPTIONAL)
            if key == "compare":
                box.setToolTip(choices.PL_COMPARE_TIP)
            self.pl_boxes[key] = box
        wide = self.fontMetrics().horizontalAdvance("00/00/0000") + 24
        self.pl_texts: Dict[str, QLineEdit] = {}
        for key, name, tip in (("pl_places", "Locations", choices.PL_PLACES_TIP),
                               ("pl_d1", "First date", choices.PL_DATES_TIP),
                               ("pl_d2", "Last date", choices.PL_DATES_TIP),
                               ("pl_cdate", "Date to compare with", choices.PL_COMPARE_TIP)):
            line = QLineEdit()
            line.setAccessibleName(name)
            line.setToolTip(tip)
            if key == "pl_places":
                line.setPlaceholderText("e.g. Brighton; HHE; London Victoria")
            else:
                line.setPlaceholderText("dd/mm/yyyy")
                line.setFixedWidth(wide)
            line.textChanged.connect(lambda _t: self._update_name_hint())
            self.pl_texts[key] = line
        form.add_row("Locations", self.pl_texts["pl_places"], key="pl_places", tip=choices.PL_PLACES_TIP)
        form.add_row("Dates", _pair(self.pl_texts["pl_d1"], self.pl_texts["pl_d2"]), key="pl_dates",
                     tip=choices.PL_DATES_TIP)
        form.label("pl_dates").setBuddy(self.pl_texts["pl_d1"])
        self.pl_days = Pills(choices.DL_DAYS, label="Days")
        form.add_row("Days", self.pl_days, key="pl_days")
        self.pl_show = Pills(choices.PL_SHOW, label="Show")
        self.pl_show.setToolTip(choices.PL_SHOW_TIP)
        form.add_row("Show", self.pl_show, key="pl_show")
        from rstools.statspack.model import OPERATORS
        self.pl_ops = Pills([(k, k) for k in OPERATORS], label="Operators")
        self.pl_ops.setToolTip("Only these operators' trains. None chosen: all of them.")
        form.add_row("Operators", self.pl_ops, key="pl_ops")
        form.add_row("Compare with date", self.pl_texts["pl_cdate"], optional=True, key="pl_cdate",
                     tip=choices.PL_COMPARE_TIP)
        self.pl_real = Pills(choices.PL_REAL, exclusive=True, label="Real dwells")
        self.pl_real.setToolTip(choices.PL_REAL_TIP)
        form.add_row("Real dwells", self.pl_real, key="pl_real")
        self.pl_hsp_state = _small("")
        self.pl_hsp_state.setAccessibleName("HSP key")
        self.pl_hsp_link = settings_link("Add key...", "Accounts and keys", self.window_)
        key_row = QWidget()
        lay = QHBoxLayout(key_row)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(self.pl_hsp_state)
        lay.addWidget(self.pl_hsp_link)
        lay.addStretch(1)
        form.add_row("HSP key", key_row, key="pl_hsp")
        form.label("pl_hsp").setBuddy(self.pl_hsp_link)
        self.pl_real.toggled.connect(lambda: self._pl_form.set_row_visible(
            "pl_hsp", self.pl_real.value() in ("hsp", "both")))
        form.add_note(choices.PL_NOTE)
        left.addWidget(self.pl_card)

    def _build_work(self, left: QVBoxLayout) -> None:
        """Measure the work of each timetable change: the timetables' XMLs, crew prints, schemes or periods and the
        weights for one overall figure."""
        self.wk_card = _card("Input")
        form = Form(self.wk_card, self.labels)
        self.wk_boxes: Dict[str, FileBox] = {}
        for key, text, exts, ft in choices.WK_BOXES:
            box = self._file_box(text, f"wk_{key}", partial(self._choose_many, text=text, types=ft),
                                 partial(tuple, exts), multi=True, target=f"wk_{key}")
            form.add_row(text, box, key=key, optional=key in choices.WK_OPTIONAL)
            box.setToolTip(choices.WK_XML_TIP if key == "xml" else choices.WK_PRINTS_TIP)
            self.wk_boxes[key] = box
        self.wk_texts: Dict[str, QLineEdit] = {}
        for key, name, tip, hint in (("wk_periods", "Schemes or periods", choices.WK_PERIODS_TIP,
                                      "e.g. Brighton blockade: 01/02/2027-14/02/2027"),
                                     ("wk_weights", "Weights", choices.WK_WEIGHTS_TIP,
                                      "e.g. trains=1, diagrams=4, crew=3")):
            line = QLineEdit()
            line.setAccessibleName(name)
            line.setToolTip(tip)
            line.setPlaceholderText(hint)
            self.wk_texts[key] = line
            form.add_row(name, line, optional=True, key=key, tip=tip)
        form.add_note(choices.WK_NOTE)
        left.addWidget(self.wk_card)

    def _build_rsids(self, left: QVBoxLayout) -> None:
        """Check every passenger train's RSID: the timetable's VPT or RSID list, and an earlier timetable's."""
        self.rs_card = _card("Input")
        form = Form(self.rs_card, self.labels)
        self.rs_boxes: Dict[str, FileBox] = {}
        for key, text, exts, ft in choices.RS_BOXES:
            box = self._file_box(text, f"rs_{key}", partial(self._choose_assoc, text=text, types=ft),
                                 partial(tuple, exts), target=f"rs_{key}")
            form.add_row(text, box, key=key, optional=key in choices.RS_OPTIONAL)
            box.setToolTip(choices.RS_FILE_TIP if key == "file" else choices.RS_EARLIER_TIP)
            self.rs_boxes[key] = box
        form.add_note(choices.RS_NOTE)
        left.addWidget(self.rs_card)

    def _build_output(self, left: QVBoxLayout) -> None:
        # the folder is an override: left blank, a run saves to the one in Settings > General (opts.output_root,
        # else Downloads), which the box's placeholder names
        self.out = OutputCard(formats=choices.FORMATS, column=self.labels, window=self.window_)
        assert self.out.formats is not None
        self.out_card, self.out_dir, self.out_name = self.out, self.out.folder, self.out.name
        self.fmt = self.out.formats
        left.addWidget(self.out)

    def _build_run(self) -> ActionBar:
        """The action bar: run, Stop, progress, the status line, the Open button (its menu holds 'Open outputs when
        finished') and the run's details."""
        self.run_bar = RunBar(choices.MODE_TEXT["timetables"][1])
        self.run_bar.run.clicked.connect(self.run)
        self.run_bar.stop.clicked.connect(self.stop_run)
        self.run_bar.stop.setToolTip(choices.STOP_TIP)
        self.status = StatusLine(run_texts.READY)
        self.status.setAccessibleName("Status")
        self.log = LogView(self.window_.colours())
        self.open_button = OpenButton(self.window_)
        self.action_bar = ActionBar(self.run_bar, self.status, self.log, [self.open_button], self)
        return self.action_bar

    def _recent(self, kind: str, exts: Callable[[], Sequence[str]]) -> Callable[[], List[str]]:
        def get() -> List[str]:          # (network files are looked at on a helper thread: widgets.present_now)
            return self.window_.recent_files(kind, tuple(exts()))
        return get

    def _choose_side(self, parent: QWidget, side: int):
        cmp = choices.layout(self._mode, self._last_cmp).cmp
        if self._mode in choices.SPECIAL:
            self.set_mode(cmp)
        exts = choices.EXTS[cmp][side]
        title = choices.choose_title(cmp, side)
        start = start_folder(parent, self._last_dir)
        got: Any
        if choices.MULTI.get(cmp, (False, False))[side]:
            got = QFileDialog.getOpenFileNames(parent, title, start, choices.FILETYPES[exts])[0]
        else:
            got = QFileDialog.getOpenFileName(parent, title, start, choices.FILETYPES[exts])[0]
        first = got[0] if isinstance(got, list) and got else got if isinstance(got, str) else ""
        if first:
            self._last_dir = os.path.dirname(first)
        return got

    def _choose_assoc(self, parent: QWidget, text: str, types) -> str:
        got = QFileDialog.getOpenFileName(parent, "Choose the " + file_label(text),
                                          start_folder(parent, self._last_dir), types)[0]
        if got:
            self._last_dir = os.path.dirname(got)
        return got

    def _choose_many(self, parent: QWidget, text: str, types) -> List[str]:
        got = QFileDialog.getOpenFileNames(parent, "Choose the " + file_label(text),
                                           start_folder(parent, self._last_dir), types)[0]
        if got:
            self._last_dir = os.path.dirname(got[0])
        return list(got)

    def _choose_s4(self, parent: QWidget, key: str):
        from rstools.filetypes import dialog_filter
        start = start_folder(parent, self._last_dir)
        if key == "xml":
            got: Any = QFileDialog.getOpenFileName(parent, "Choose the Attune XML", start, dialog_filter("xml"))[0]
        elif key == "others":
            got = QFileDialog.getOpenFileNames(parent, "Choose other operators' files", start,
                                               dialog_filter("vpt", "xml", "f3", "cif",
                                                             name="Other operators' files"))[0]
        elif key == "vpt":
            got = QFileDialog.getOpenFileName(parent, "Choose the GTR VPT", start, dialog_filter("vpt"))[0]
        else:
            got = QFileDialog.getOpenFileNames(parent, "Choose the Section 4 PDFs", start,
                                               dialog_filter("section4"))[0]
        first = got[0] if isinstance(got, list) and got else got if isinstance(got, str) else ""
        if first:
            self._last_dir = os.path.dirname(first)
            self.set_mode(choices.S4)
        return got

    # ================================================================================================ state
    def mode(self) -> str:
        return self._mode

    def set_mode(self, mode: str) -> None:
        if mode in choices.MODES_ALL and mode != self._mode:
            self._mode = mode
            self._mode_changed()

    def _file_boxes(self) -> Dict[str, FileBox]:
        """Every file box by key: 'a' and 'b' (the two files compared), then 's4_xml', 'as_base', 'tv_report',
        'dl_xml'... as the state names them (rstools.live.crosslinks uses the same keys)."""
        return {**self.cmp_boxes, **{f"s4_{k}": b for k, b in self.s4_boxes.items()},
                **{f"as_{k}": b for k, b in self.as_boxes.items()}, **{f"tv_{k}": b for k, b in self.tv_boxes.items()},
                "dl_xml": self.dl_xml, **{f"cs_{k}": b for k, b in self.cs_boxes.items()},
                **{f"cc_{k}": b for k, b in self.cc_boxes.items()}, **{f"cr_{k}": b for k, b in self.cr_boxes.items()},
                **{f"rb_{k}": b for k, b in self.rb_boxes.items()}, **{f"pl_{k}": b for k, b in self.pl_boxes.items()},
                **{f"wk_{k}": b for k, b in self.wk_boxes.items()}, **{f"rs_{k}": b for k, b in self.rs_boxes.items()}}

    def box_texts(self) -> Dict[str, str]:
        """The file boxes by key (_file_boxes), for Side by side's button after a run."""
        return {k: b.text() for k, b in self._file_boxes().items()}

    def fill_boxes(self, files: Dict[str, str]) -> None:
        """Files put in the boxes by key (_file_boxes), as Side by side's 'Make the report...' gives them; the last
        run's result goes (it was another run's)."""
        self.action_bar.result.hide()
        boxes = self._file_boxes()
        for key, text in files.items():
            if key in boxes:
                boxes[key].set_text(text)
        self._share_others()

    def _state(self) -> Dict[str, Any]:
        return {"mode": self._mode, "a": self.cmp_boxes["a"].text(), "b": self.cmp_boxes["b"].text(),
                **{f"s4_{k}": b.text() for k, b in self.s4_boxes.items()},
                **{f"as_{k}": b.text() for k, b in self.as_boxes.items()},
                **{f"tv_{k}": b.text() for k, b in self.tv_boxes.items()}, "tv_merge": self.tv_merge.isChecked(),
                "tv_other": self.tv_other.text(),
                "tv_ops": choices.operators_text([k for k, t in self.tv_ops.items() if t.isChecked()]),
                "tv_opcol": self.tv_opcol.isChecked(),
                "fmt": self.fmt.value() or "xlsx", "output_dir": self.out.folder_text(),
                "output_name": self.out_name.text(), "last_dir": self._last_dir,
                "passenger_only": self.pax.isChecked(), "highlight_pdfs": self.hl.isChecked(),
                **{k: b.text() for k, b in self.rn_boxes.items()},
                **{k: d.date().toString(DATE_FORMAT) for k, d in self.rn_dates.items()},
                "rn_days": self.rn_days.value() or "WEEKDAY",
                "dl_xml": self.dl_xml.text(), "dl_trains": self.dl_trains.text(),
                **{k: d.date().toString(DATE_FORMAT) for k, d in {**self.dl_dates, **self.dl_cdates}.items()},
                "dl_days": "".join(self.dl_days.chosen()), "dl_source": self.dl_source.value() or "both",
                "dl_ops": ",".join(self.dl_ops.chosen()),
                "dl_daily": self.dl_daily.isChecked(), "dl_sections": self.dl_sections.isChecked(),
                "dl_compare": self.dl_compare.isChecked(),
                **{f"cs_{k}": b.text() for k, b in self.cs_boxes.items()}, "cs_real": self.cs_real.isChecked(),
                "cs_crew": self.cs_crew.isChecked(),
                **{f"cc_{k}": b.text() for k, b in self.cc_boxes.items()},
                **{k: d.date().toString(DATE_FORMAT) for k, d in self.cc_dates.items()},
                "cc_days": "".join(self.cc_days.chosen()), "cc_source": self.cc_source.value() or "both",
                **{f"cr_{k}": b.text() for k, b in self.cr_boxes.items()},
                **{k: d.text() for k, d in self.cr_dates.items()},
                "cr_days": "".join(self.cr_days.chosen()), "cr_source": self.cr_source.value() or "live",
                **{f"rb_{k}": b.text() for k, b in self.rb_boxes.items()},
                **{k: d.text() for k, d in self.rb_dates.items()},
                "rb_days": "".join(self.rb_days.chosen()), "rb_source": self.rb_source.value() or "live",
                "rb_check": self.rb_check.value() or "turnarounds",
                **{f"pl_{k}": b.text() for k, b in self.pl_boxes.items()},
                **{k: line.text() for k, line in self.pl_texts.items()},
                "pl_days": "".join(self.pl_days.chosen()), "pl_show": ",".join(self.pl_show.chosen()),
                "pl_ops": ",".join(self.pl_ops.chosen()), "pl_real": self.pl_real.value() or "none",
                **{f"wk_{k}": b.text() for k, b in self.wk_boxes.items()},
                **{k: line.text() for k, line in self.wk_texts.items()},
                **{f"rs_{k}": b.text() for k, b in self.rs_boxes.items()}}

    def _apply(self, st: Dict[str, Any]) -> None:
        quiet, self._quiet = self._quiet, True
        try:
            self._mode = st["mode"]
            if self._mode not in choices.SPECIAL:
                self._last_cmp = self._mode
            self.cmp_boxes["a"].set_text(st["a"])
            self.cmp_boxes["b"].set_text(st["b"])
            for k, b in self.s4_boxes.items():
                if k != "others":                    # (it shows the shared list: _show_others)
                    b.set_text(st[f"s4_{k}"])
            self._show_others()
            for k, b in self.as_boxes.items():
                b.set_text(st[f"as_{k}"])
            for k, b in self.tv_boxes.items():
                b.set_text(st.get(f"tv_{k}", ""))
            self.tv_merge.setChecked(bool(st.get("tv_merge")))
            self.tv_other.setText(st.get("tv_other", ""))
            self.tv_opcol.setChecked(bool(st.get("tv_opcol")))
            chosen = choices.operators_chosen(st.get("tv_ops", ""))
            for k, tick in self.tv_ops.items():
                tick.setChecked(k in chosen)
            self.fmt.set_chosen([st["fmt"]])
            self.out_dir.set_text(st["output_dir"])
            self.out_name.setText(st["output_name"])
            self._last_dir = st["last_dir"]
            self.pax.setChecked(bool(st["passenger_only"]))
            self.hl.setChecked(bool(st["highlight_pdfs"]))
            for k, line in self.rn_boxes.items():
                line.setText(st.get(k, ""))
            for k, d in self.rn_dates.items():
                d.setDate(self._date_from(st.get(k, "")))
            self.rn_days.set_chosen([st.get("rn_days") or "WEEKDAY"])
            self.dl_xml.set_text(st.get("dl_xml", ""))
            self.dl_trains.setText(st.get("dl_trains", ""))
            for k, d in {**self.dl_dates, **self.dl_cdates}.items():
                d.setDate(self._date_from(st.get(k, "")))
            self.dl_days.set_chosen(list(st.get("dl_days") or "01234"))
            self.dl_source.set_chosen([st.get("dl_source") or "both"])
            self.dl_ops.set_chosen(choices.delay_operators(st.get("dl_ops", "")))
            self.dl_daily.setChecked(bool(st.get("dl_daily")))
            self.dl_sections.setChecked(bool(st.get("dl_sections")))
            self.dl_compare.setChecked(bool(st.get("dl_compare")))
            self._dl_form.set_row_visible("dl_second", self.dl_compare.isChecked())
            self._dl_form.set_row_visible("dl_hsp", (st.get("dl_source") or "both") != "live")
            for k, b in self.cs_boxes.items():
                b.set_text(st.get(f"cs_{k}", ""))
            self.cs_real.setChecked(st.get("cs_real", True) is not False)
            self.cs_crew.setChecked(st.get("cs_crew") is True)
            for k, b in self.cc_boxes.items():
                b.set_text(st.get(f"cc_{k}", ""))
            for k, d in self.cc_dates.items():
                d.setDate(self._date_from(st.get(k, "")))
            self.cc_days.set_chosen(list(st.get("cc_days") or "01234"))
            self.cc_source.set_chosen([st.get("cc_source") or "both"])
            self._cc_form.set_row_visible("cc_hsp", (st.get("cc_source") or "both") != "live")
            for k, b in self.cr_boxes.items():
                b.set_text(st.get(f"cr_{k}", ""))
            for k, line in self.cr_dates.items():
                line.setText(st.get(k, ""))
            self.cr_days.set_chosen(list(st.get("cr_days") or "01234"))
            self.cr_source.set_chosen([st.get("cr_source") or "live"])
            self._cr_form.set_row_visible("cr_hsp", (st.get("cr_source") or "live") in ("hsp", "both"))
            for k, b in self.rb_boxes.items():
                b.set_text(st.get(f"rb_{k}", ""))
            for k, line in self.rb_dates.items():
                line.setText(st.get(k, ""))
            self.rb_days.set_chosen(list(st.get("rb_days") or "01234"))
            self.rb_source.set_chosen([st.get("rb_source") or "live"])
            self.rb_check.set_chosen([st.get("rb_check") or "turnarounds"])
            self._rb_form.set_row_visible("rb_hsp", (st.get("rb_source") or "live") in ("hsp", "both"))
            for k, b in self.pl_boxes.items():
                b.set_text(st.get(f"pl_{k}", ""))
            for k, line in self.pl_texts.items():
                line.setText(st.get(k, ""))
            self.pl_days.set_chosen(list(st.get("pl_days") or ""))
            self.pl_show.set_chosen(str(st.get("pl_show") or "").split(","))
            self.pl_ops.set_chosen(choices.delay_operators(st.get("pl_ops", "")))
            self.pl_real.set_chosen([st.get("pl_real") or "none"])
            self._pl_form.set_row_visible("pl_hsp", (st.get("pl_real") or "none") in ("hsp", "both"))
            for k, b in self.wk_boxes.items():
                b.set_text(st.get(f"wk_{k}", ""))
            for k, line in self.wk_texts.items():
                line.setText(st.get(k, ""))
            for k, b in self.rs_boxes.items():
                b.set_text(st.get(f"rs_{k}", ""))
        finally:
            self._quiet = quiet

    @staticmethod
    def _date_from(text: str) -> QDate:
        """A date box's date from its saved text (yesterday when there is none or it cannot be read)."""
        from rstools.statspack.period import PeriodError, parse_date
        try:
            day = parse_date(text, "date") if text.strip() else None
        except PeriodError:
            day = None
        day = day or _dt.date.today() - _dt.timedelta(days=1)
        return QDate(day.year, day.month, day.day)

    def _load_settings(self) -> Dict[str, Any]:
        """timetable.json (the defaults when there is none or it cannot be read)."""
        for path in (choices.settings_path(),):
            try:
                from rstools.fsutil import read_json
                return choices.from_settings(read_json(path, "SETTINGS_MAX_BYTES"))
            except (OSError, ValueError, TypeError, AttributeError):
                continue
        return choices.defaults()

    def save_settings(self) -> None:
        from rstools.fsutil import write_json
        write_json(choices.settings_path(), choices.settings_of(self._state()))

    def get_state(self) -> dict:
        return choices.saved_state(self._state())

    def set_state(self, s: dict) -> None:
        self._apply(choices.from_saved(s, self._state()))
        others = choices.saved_others(s)
        if others:                                   # (one without any leaves the shared list as it is)
            self._set_others(others)
        self._mode_changed()

    @staticmethod
    def files_in_state(s: dict) -> List[str]:
        return choices.files_in_state(s)

    def clear_inputs(self) -> None:
        self._set_others([])
        self._apply(choices.cleared(self._state()))
        self._mode_changed()
        self.save_settings()

    # ================================================================================================ shared settings
    def _option_changed(self, key: str) -> None:
        """A setting every tool shares changed (here, on another page or in Settings): shown here too."""
        if not alive(self):
            return
        if key == "other_files":
            self._show_others()

    def _show_others(self) -> None:
        """The Other operators box shows the shared list of other operators' files (opts.other_files)."""
        text = choices.SEP.join(self.window_.opts.other_files)
        box = self.s4_boxes["others"]
        if choices.unique(split_paths(box.text())) == list(self.window_.opts.other_files):
            return
        following, self._following = self._following, True
        try:
            box.set_text(text)
        finally:
            self._following = following

    def _set_others(self, paths: Sequence[str]) -> None:
        """The shared list of other operators' files changed from this page (every page showing it follows)."""
        share_other_files(self.window_, choices.unique([p for p in paths if p.strip()]))
        self._show_others()

    def _others_edited(self, _text: str = "") -> None:
        """Files added, dropped, chosen or cleared in the Other operators box go in the shared list at once; typed
        ones when the typing ends (_share_others), not at each key."""
        if self._following or typing_in(self.s4_boxes["others"].edit):
            return
        self._share_others()

    def _share_others(self) -> None:
        if not self._following:
            self._set_others(split_paths(self.s4_boxes["others"].text()))

    # ================================================================================================ the task
    def _task_picked(self) -> None:
        self.action_bar.result.hide()             # (the last run's result is another task's)
        mode = self.task_box.mode()
        if mode:
            self.set_mode(mode)
        self.task_box.show_mode(self._mode)

    def _mode_changed(self) -> None:
        if self._quiet:
            return
        look = choices.layout(self._mode, self._last_cmp)
        self.cmp_card.setVisible(look.section == "compare")
        self.s4_card.setVisible(look.section == "s4")
        self.as_card.setVisible(look.section == "assoc")
        self.tv_card.setVisible(look.section == "tovr")
        self.tv_review.setVisible(look.section == "tovr")
        self.rn_card.setVisible(look.section == "running")
        self.dl_card.setVisible(look.section == "delays")
        self.cs_card.setVisible(look.section == "changesum")
        self.cc_card.setVisible(look.section == "changecheck")
        self.cr_card.setVisible(look.section == "crowding")
        self.rb_card.setVisible(look.section == "robustness")
        self.pl_card.setVisible(look.section == "places")
        self.wk_card.setVisible(look.section == "work")
        self.rs_card.setVisible(look.section == "rsids")
        self.out.form.set_row_visible("formats", look.formats)
        if self._mode not in choices.SPECIAL:
            self._last_cmp = self._mode
        for side, key in enumerate(("a", "b")):
            box = self.cmp_boxes[key]
            self.cmp_labels[key].setText(look.labels[side])
            box.set_label(look.labels[side], multi=look.multi[side])
            if box.text() and not choices.fits(look.cmp, side, box.text()):
                box.set_text("")
        self.pax.setVisible(look.pax)
        self.swap.setVisible(look.swap)
        self.hl.setVisible(look.highlight)
        self.run_bar.set_run_text(look.run_text)
        self.task_box.show_mode(self._mode)
        if not self.running:
            self.status.setText(run_texts.READY)
        self.show_rule_set()
        if look.section == "running":
            self.show_hsp_key()
            self._ask_stations()
        elif look.section in ("delays", "changecheck", "crowding", "robustness", "places"):
            self.show_hsp_key()
        self._update_name_hint()

    def show_rule_set(self) -> None:
        self.rule_note.setText(choices.rule_set_text(self.s4_boxes["pdf"].text()))

    def show_hsp_key(self) -> None:
        """Whether the running check's HSP key is added, said before Run (with the way to Settings > Accounts and
        keys)."""
        from tpt_qt.widgets import set_warn
        try:
            from rstools.livefeed import account
            has = bool(account.hsp_key())
        except (OSError, ValueError):
            has = False
        text, link = choices.hsp_key_text(has)
        for state, button in ((self.hsp_state, self.hsp_link), (self.dl_hsp_state, self.dl_hsp_link),
                              (self.cc_hsp_state, self.cc_hsp_link), (self.cr_hsp_state, self.cr_hsp_link),
                              (self.rb_hsp_state, self.rb_hsp_link), (self.pl_hsp_state, self.pl_hsp_link)):
            state.setText(text)
            set_warn(state, not has)
            button.setText(link)
            button.setAccessibleName(link)

    def _ask_stations(self) -> None:
        """The stations the running check's boxes offer, read once, off the window's thread."""
        if self._stations_asked:
            return
        self._stations_asked = True
        q = self.q
        workers.start(lambda: q.put(("stations", choices.station_choices())), "tpt-timing-stations")

    def _stations_read(self, names: List[str]) -> None:
        self.station_list.setStringList(names)

    def _update_name_hint(self) -> None:
        if self._quiet:
            return
        st = self._state()
        self.out.set_hint(choices.name_hint(self._mode, st["a"], st["b"], st["s4_xml"], st["as_xml"], st))

    def _swap(self) -> None:
        a, b = self.cmp_boxes["a"].text(), self.cmp_boxes["b"].text()
        self.cmp_boxes["a"].set_text(b)
        self.cmp_boxes["b"].set_text(a)

    # ================================================================================================ drops
    def take_files(self, paths: Sequence[str], target=None) -> None:
        """Files dropped on a box (`target`: 'a', 'b', 's4_pdf'...) or anywhere on the tab: where the shared rules say
        (choices.drop_route; PDFs are read first, off the window's thread, to tell Section 4 ones from prints)."""
        if self.running:
            self.window_.statusBar().showMessage("Files can be dropped once the run has finished.")
            return
        from rstools.dropping import expand_folders
        key = target if isinstance(target, str) else None
        if any(remote(p) for p in paths):
            # from a network drive: a folder is listed (and each file looked at) on a helper thread, as a server
            # that is slow to answer would hold the window up
            q, dropped = self.q, list(paths)
            workers.start(lambda: q.put(("listed", [os.path.normpath(p) for p in expand_folders(dropped)], key)))
            return
        self._take_found([os.path.normpath(p) for p in expand_folders(list(paths))], key)

    def _take_found(self, found: List[str], key: Optional[str]) -> None:
        """Dropped files, folders opened (take_files): placed where the shared rules say."""
        if self.running:
            self.window_.statusBar().showMessage("Files can be dropped once the run has finished.")
            return
        route = choices.drop_route(found, self._mode, bool(key and key.startswith("s4_")))
        if route == "tovr":
            self._place_tovr(found, key[3:] if key and key.startswith("tv_") else "")
        elif route == "delays":
            self.dl_xml.set_text(found[0])
        elif route == "changesum":
            placed = choices.place_changes(found, {k: b.text() for k, b in self.cs_boxes.items()},
                                           key[3:] if key and key.startswith("cs_") else "")
            if placed.warning:
                self.say_problem(placed.warning)
            for k, text in placed.files.items():
                self.cs_boxes[k].set_text(text)
        elif route == "changecheck":
            placed = choices.place_checks(found, {k: b.text() for k, b in self.cc_boxes.items()},
                                          key[3:] if key and key.startswith("cc_") else "")
            if placed.warning:
                self.say_problem(placed.warning)
            for k, text in placed.files.items():
                self.cc_boxes[k].set_text(text)
        elif route == "crowding":
            placed = choices.place_crowding(found, key[3:] if key and key.startswith("cr_") else "")
            if placed.warning:
                self.say_problem(placed.warning)
            for k, text in placed.files.items():           # (added to the box's own: several periods, in turn)
                box = self.cr_boxes[k]
                box.set_text(choices.join(box.text(), split_paths(text)))
        elif route == "robustness":
            placed = choices.place_robust(found, key[3:] if key and key.startswith("rb_") else "",
                                          bool(self.rb_boxes["xml"].text().strip()))
            if placed.warning:
                self.say_problem(placed.warning)
            for k, text in placed.files.items():
                box = self.rb_boxes[k]
                box.set_text(choices.join(box.text(), split_paths(text)) if k == "tprs" else text)
        elif route == "places":
            placed = choices.place_places(found, key[3:] if key and key.startswith("pl_") else "")
            if placed.warning:
                self.say_problem(placed.warning)
            for k, text in placed.files.items():
                box = self.pl_boxes[k]
                box.set_text(choices.join(box.text(), split_paths(text)))
        elif route == "work":
            placed = choices.place_work(found, key[3:] if key and key.startswith("wk_") else "")
            if placed.warning:
                self.say_problem(placed.warning)
            for k, text in placed.files.items():
                box = self.wk_boxes[k]
                box.set_text(choices.join(box.text(), split_paths(text)))
        elif route == "rsids":
            placed = choices.place_rsids(found, key[3:] if key and key.startswith("rs_") else "",
                                         [k for k, b in self.rs_boxes.items() if b.text().strip()])
            if placed.warning:
                self.say_problem(placed.warning)
            for k, text in placed.files.items():
                self.rs_boxes[k].set_text(text)
        elif route == "assoc":
            self._place_associations(found)
        elif route == "s4":
            self._place_section4(found, key[3:] if key and key.startswith("s4_") else "")
        elif route == "pdfs":
            q = self.q
            workers.start(lambda: q.put(("dropped", found, key, choices.all_section4(found))))
        else:
            self._place_files(found, key)

    def _pdfs_read(self, paths: List[str], key: Optional[str], s4: bool) -> None:
        if s4 and self._mode != "s4docs":
            self._place_section4(paths)
        else:
            self._place_files(paths, key if key in ("a", "b") else None)

    def _place_section4(self, paths: Sequence[str], key: str = "") -> None:
        placed = choices.place_section4(paths, {k: b.text() for k, b in self.s4_boxes.items()}, key)
        if placed.warning:
            self.say_problem(placed.warning)
            return
        self.set_mode(choices.S4)
        for k, text in placed.files.items():
            self.s4_boxes[k].set_text(text)
        self._share_others()                         # (even while the box has the focus: a drop is no typing)

    def _place_associations(self, paths: Sequence[str]) -> None:
        placed = choices.place_associations(paths)
        if placed.warning:
            self.say_problem(placed.warning)
            return
        for k, text in placed.files.items():
            self.as_boxes[k].set_text(text)
        self.set_mode(choices.ASSOC)

    def _place_tovr(self, paths: Sequence[str], box: str = "") -> None:
        placed = choices.place_tovr(paths, box)
        if placed.warning:
            self.say_problem(placed.warning)
            return
        for k, text in placed.files.items():
            self.tv_boxes[k].set_text(text)
        self.set_mode(choices.TOVR)

    def _place_files(self, paths: Sequence[str], key: Optional[str]) -> None:
        if self._mode in choices.SPECIAL:
            self.set_mode(self._last_cmp)
        placed = choices.place_files(paths, self._mode, {k: b.text() for k, b in self.cmp_boxes.items()}, key)
        if placed.warning:
            self.say_problem(placed.warning)
            return
        self.set_mode(placed.mode)
        for k, text in placed.files.items():
            self.cmp_boxes[k].set_text(text)
        if placed.status:
            self.status.setText(placed.status)

    # ================================================================================================ the run
    def run(self) -> None:
        if self.running:
            return
        if self._mode == choices.S4:
            self._share_others()                     # (typed in the box and not yet in the shared list)
        state = self._state()
        mode = state["mode"]
        if mode == choices.S4:
            xml, pdfs, vpt, others = choices.section4_inputs(state)
            problem = choices.check_section4(xml, pdfs, vpt, others)
        elif mode == choices.ASSOC:
            files = choices.associations_inputs(state)
            problem = choices.check_associations(files)
        elif mode == choices.TOVR:
            files = choices.tovr_inputs(state)
            problem = choices.check_tovr(files, bool(state["tv_opcol"]))
        elif mode == choices.RUNNING:
            from rstools.livefeed import account
            key = account.hsp_key()
            problem = choices.check_running(state, bool(key))
        elif mode == choices.DELAYS:
            from rstools.livefeed import account
            key = account.hsp_key() if state["dl_source"] != "live" else ""
            problem = choices.check_delays(state, bool(key))
        elif mode == choices.CHANGES:
            cs = choices.changes_inputs(state)
            problem = choices.check_changes(cs)
        elif mode == choices.CHECK:
            from rstools.livefeed import account
            key = account.hsp_key() if state["cc_source"] != "live" else ""
            problem = choices.check_check(state, bool(key))
        elif mode == choices.CROWDING:
            from rstools.livefeed import account
            key = account.hsp_key() if state["cr_source"] in ("hsp", "both") else ""
            problem = choices.check_crowding(state, bool(key))
        elif mode == choices.ROBUST:
            from rstools.livefeed import account
            key = account.hsp_key() if state["rb_source"] in ("hsp", "both") else ""
            problem = choices.check_robust(state, bool(key))
        elif mode == choices.PLACES:
            from rstools.livefeed import account
            key = account.hsp_key() if state["pl_real"] in ("hsp", "both") else ""
            problem = choices.check_places(state, bool(key))
        elif mode == choices.WORK:
            problem = choices.check_work(state)
        elif mode == choices.RSID:
            problem = choices.check_rsids(state)
        else:
            problem = choices.check_compare(mode, state["a"], state["b"])
        if problem:
            self.say_problem(problem)
            return
        folder = self.window_.opts.save_folder(state["output_dir"].strip().strip('"'))     # (blank: the default one)
        if not folder_ready(self, TITLE, folder):
            return
        from rstools.fsutil import output_folder
        from rstools.naming import output_stem
        out_dir, name, fmt = output_folder(folder), output_stem(state["output_name"]), state["fmt"]
        q = self.q
        if mode == choices.S4:
            self.window_.add_recent("s4_xml", xml)
            if pdfs:
                self.window_.add_recent("s4_pdf", pdfs[0])
            if vpt:
                self.window_.add_recent("s4_vpt", vpt)
            if others:
                self.window_.add_recent("s4_others", *others)

            def work() -> None:
                from rstools.timetable.section4 import run_check
                try:
                    path, res, st, start = run_check(xml, pdfs, out_dir, name, fmt, vpt=vpt, others=others,
                                                     progress=lambda f, m: q.put(("prog", f, m)),
                                                     log=lambda m: q.put(("log", m, None)))
                    lines, summary, nwarn = choices.section4_summary(res, st)
                    q.put(("s4done", path, lines, summary, nwarn, start))
                except Exception as exc:          # noqa: BLE001 - shown (choices.readable_error)
                    q.put(("error", choices.readable_error(exc, readers=False)))
        elif mode == choices.RUNNING:
            query = choices.running_inputs(state)

            def work() -> None:
                from rstools.livefeed.hsp import HspError
                from rstools.livefeed.running import run as run_running
                try:
                    path, summary, warning = run_running(key, query["frm"], query["to"], query["t1"], query["t2"],
                                                         query["d1"], query["d2"], query["days"], out_dir, name,
                                                         query["tocs"], progress=lambda f, m: q.put(("prog", f, m)),
                                                         log=lambda m: q.put(("log", m, None)),
                                                         stop=lambda: q.stopping)
                    q.put(("rndone", path, summary, warning))
                except HspError as exc:
                    q.put(("stopped",) if q.stopping else ("error", str(exc)))
                except Exception as exc:          # noqa: BLE001 - shown (choices.readable_error)
                    q.put(("error", choices.readable_error(exc)))
        elif mode == choices.DELAYS:
            query = choices.delays_query(state)
            self.window_.add_recent("dl_xml", query.xml)

            def work() -> None:
                from rstools.livefeed.delays import DelayError, run as run_delays
                try:
                    res = run_delays(query, out_dir, name, key, progress=lambda f, m: q.put(("prog", f, m)),
                                     log=lambda m: q.put(("log", m, None)),
                                     stop=lambda: q.stopping)
                    q.put(("dldone", res.path, res.summary, res.warning))
                except DelayError as exc:
                    q.put(("stopped",) if q.stopping else ("error", str(exc)))
                except Exception as exc:          # noqa: BLE001 - shown (choices.readable_error)
                    q.put(("error", choices.readable_error(exc)))
        elif mode == choices.CHANGES:
            for k in ("old", "new"):
                self.window_.add_recent(f"cs_{k}", *cs[k][:1])
            real, for_crew = bool(state["cs_real"]), bool(state.get("cs_crew"))

            def work() -> None:
                from rstools.changesummary import SummaryError, run as run_summary
                try:
                    res = run_summary(cs["old"], cs["new"], out_dir, name, (), (cs["old_tprs"], cs["new_tprs"]),
                                      (cs["old_s4"], cs["new_s4"]), cs["loadings"], cs["reasons"], real,
                                      log=lambda m: q.put(("log", m, None)),
                                      progress=lambda f, m: q.put(("prog", f, m)))
                    said, warns = res.summary, [w.removeprefix("Warning: ") for w in res.warnings]
                    if for_crew:
                        from rstools.crewchanges import CrewChangesError, run as run_crew
                        try:
                            got = run_crew(cs["old"], cs["new"], out_dir, log=lambda m: q.put(("log", m, None)))
                            said += f" Crew: {got.summary}"
                        except CrewChangesError as exc:
                            warns.append(f"The changes for crew were not saved: {exc}")
                    q.put(("csdone", res.path, said, "; ".join(warns)))
                except SummaryError as exc:
                    q.put(("error", str(exc)))
                except Exception as exc:          # noqa: BLE001 - shown (choices.readable_error)
                    q.put(("error", choices.readable_error(exc)))
        elif mode == choices.CHECK:
            cc, periods, source = choices.check_inputs(state), choices.check_periods(state), state["cc_source"]
            for k in ("summary", "old", "new"):
                self.window_.add_recent(f"cc_{k}", *cc[k][:1])

            def work() -> None:
                from rstools.changecheck import CheckError, run as run_check
                from rstools.livefeed.delays import DelayError
                from rstools.livefeed.hsp import HspError
                try:
                    res = run_check(cc["summary"][0], cc["old"], cc["new"], periods, out_dir, name, source, key,
                                    loadings=(cc["old_load"], cc["new_load"]),
                                    log=lambda m: q.put(("log", m, None)),
                                    progress=lambda f, m: q.put(("prog", f, m)), stop=lambda: q.stopping)
                    q.put(("ccdone", res.path, res.summary, ""))
                except (CheckError, DelayError, HspError) as exc:
                    q.put(("stopped",) if q.stopping else ("error", str(exc)))
                except Exception as exc:          # noqa: BLE001 - shown (choices.readable_error)
                    q.put(("error", choices.readable_error(exc)))
        elif mode == choices.CROWDING:
            crowd = choices.crowding_query(state)
            for k, paths in (("xml", crowd.xmls), ("loads", crowd.loadings)):
                self.window_.add_recent(f"cr_{k}", *paths[:1])

            def work() -> None:
                from rstools.crowding import CrowdingError
                from rstools.crowdreport import run as run_crowding
                from rstools.livefeed.delays import DelayError
                from rstools.livefeed.hsp import HspError
                try:
                    res = run_crowding(crowd, out_dir, name, key,
                                       log=lambda m: q.put(("log", m, None)),
                                       progress=lambda f, m: q.put(("prog", f, m)), stop=lambda: q.stopping)
                    q.put(("crdone", res.path, res.workbook, res.summary))
                except (CrowdingError, DelayError, HspError) as exc:
                    q.put(("stopped",) if q.stopping else ("error", str(exc)))
                except Exception as exc:          # noqa: BLE001 - shown (choices.readable_error)
                    q.put(("error", choices.readable_error(exc)))
        elif mode == choices.ROBUST:
            robust_q = choices.robust_query(state)
            for k, paths in (("xml", robust_q.xmls), ("new", robust_q.new_xmls)):
                if paths:
                    self.window_.add_recent(f"rb_{k}", *paths[:1])

            def work() -> None:
                from rstools.livefeed.delays import DelayError
                from rstools.livefeed.hsp import HspError
                from rstools.robust import RobustError
                from rstools.robustreport import run as run_robust
                try:
                    res = run_robust(robust_q, out_dir, name, key,
                                     log=lambda m: q.put(("log", m, None)),
                                     progress=lambda f, m: q.put(("prog", f, m)), stop=lambda: q.stopping)
                    q.put(("rbdone", res.path, res.workbook, res.summary))
                except (RobustError, DelayError, HspError) as exc:
                    q.put(("stopped",) if q.stopping else ("error", str(exc)))
                except Exception as exc:          # noqa: BLE001 - shown (choices.readable_error)
                    q.put(("error", choices.readable_error(exc)))
        elif mode == choices.PLACES:
            places_q = choices.places_query(state)
            for k, paths in (("files", places_q.files), ("compare", places_q.compare_files)):
                if paths:
                    self.window_.add_recent(f"pl_{k}", *paths[:1])

            def work() -> None:
                from rstools.livefeed.delays import DelayError
                from rstools.placelist import PlaceListError, run as run_places
                try:
                    res = run_places(places_q, out_dir, name, key,
                                     log=lambda m: q.put(("log", m, None)),
                                     progress=lambda f, m: q.put(("prog", f, m)), stop=lambda: q.stopping)
                    q.put(("pldone", res.path, res.summary, "; ".join(res.warnings)))
                except (PlaceListError, DelayError) as exc:
                    q.put(("stopped",) if q.stopping else ("error", str(exc)))
                except Exception as exc:          # noqa: BLE001 - shown (choices.readable_error)
                    q.put(("error", choices.readable_error(exc)))
        elif mode == choices.WORK:
            wk = choices.work_inputs(state)
            for k, paths in wk.items():
                if paths:
                    self.window_.add_recent(f"wk_{k}", *paths[:1])
            periods, weights = state["wk_periods"], state["wk_weights"]

            def work() -> None:
                from rstools.workload import WorkError, run as run_work
                try:
                    res = run_work(wk["xml"], out_dir, name, wk["prints"], [periods], weights,
                                   log=lambda m: q.put(("log", m, None)),
                                   progress=lambda f, m: q.put(("prog", f, m)))
                    q.put(("wkdone", res.path, res.summary, "; ".join(res.warnings)))
                except WorkError as exc:
                    q.put(("stopped",) if q.stopping else ("error", str(exc)))
                except Exception as exc:          # noqa: BLE001 - shown (choices.readable_error)
                    q.put(("error", choices.readable_error(exc)))
        elif mode == choices.RSID:
            rs = choices.rsid_inputs(state)
            for k, p in rs.items():
                if p:
                    self.window_.add_recent(f"rs_{k}", p)

            def work() -> None:
                from rstools.rsid import RsidError, run as run_rsids
                try:
                    res = run_rsids(rs["file"], rs["earlier"], out_dir, name,
                                    log=lambda m: q.put(("log", m, None)),
                                    progress=lambda f, m: q.put(("prog", f, m)))
                    q.put(("rsdone", res.path, res.summary, "; ".join(res.warnings)))
                except RsidError as exc:
                    q.put(("stopped",) if q.stopping else ("error", str(exc)))
                except Exception as exc:          # noqa: BLE001 - shown (choices.readable_error)
                    q.put(("error", choices.readable_error(exc)))
        elif mode == choices.TOVR:
            for key, p in files.items():
                if p:
                    self.window_.add_recent(f"tv_{key}", *split_paths(p)[:1])
            merge, other, opcol = bool(state["tv_merge"]), state["tv_other"], bool(state["tv_opcol"])
            ops, previous = choices.operators_chosen(state["tv_ops"]), split_paths(files["previous"])
            same = self._tv_report == files["report"]                 # (the table is this report's)
            notes, edits, leave = (self.notes(), self.edits(), self.leave()) if same else ({}, {}, [])
            if same:
                self._keep_review()

            def work() -> None:
                from rstools.timetable.tovr import run as run_tovr
                try:
                    res = run_tovr(files["report"], files["vpt"], out_dir, name,
                                   log=lambda m: q.put(("log", m, None)),
                                   progress=lambda f, m: q.put(("prog", f, m)), tracker=files["tracker"],
                                   merge=merge, other=other, xml=files["xml"], operators=ops, notes=notes,
                                   trains=files["trains"], previous=previous, operator_column=opcol,
                                   edits=edits, leave=leave)
                    q.put(("tvdone", res.path, res.summary,
                           len(res.warnings) + sum(c.startswith("No entry") for c in res.checked)))
                except Exception as exc:          # noqa: BLE001 - shown (choices.readable_error)
                    q.put(("error", choices.readable_error(exc)))
        elif mode == choices.ASSOC:
            for key, p in files.items():
                self.window_.add_recent(f"as_{key}", p)

            def work() -> None:
                from rstools.associations.engine import run as run_assoc
                try:
                    res = run_assoc(files["base"], files["xml"], files["vpt"], out_dir, name,
                                    log=lambda m: q.put(("log", m, None)),
                                    progress=lambda f, m: q.put(("prog", f, m)))
                    q.put(("asdone", res.path, res.summary, choices.associations_issues(res)))
                except Exception as exc:          # noqa: BLE001 - shown (choices.readable_error)
                    q.put(("error", choices.readable_error(exc)))
        else:
            first, second = choices.unique(split_paths(state["a"])), choices.unique(split_paths(state["b"]))
            for key, side in (("a", first), ("b", second)):
                self.window_.add_recent(f"tt_{key}", *side[:1])
            pax = mode == "prints" and state["passenger_only"]
            hl = mode in ("s4docs", "tprs") and state["highlight_pdfs"]

            def work() -> None:
                from rstools.timetable.engine import run as run_compare
                try:
                    res = run_compare(mode, first, second, out_dir, name, fmt,
                                      progress=lambda f, m: q.put(("prog", f, m)),
                                      log=lambda m: q.put(("log", m, None)),
                                      passenger_only=pax, highlight_pdfs=hl)
                    q.put(("done", res))
                except Exception as exc:          # noqa: BLE001 - shown (choices.readable_error)
                    q.put(("error", choices.readable_error(exc)))
        self.save_settings()
        self.window_.save_app_settings()
        self._ran = (mode, self.box_texts())       # (for Side by side's button after the run: the files it used)
        self._begin()
        workers.start(work)

    def _begin(self) -> None:
        self.outputs = []
        self.open_button.clear_files()
        self.begin_run()

    def _settings_actions(self, text: str) -> list:
        """An Open Settings button for words that name a Settings page ('...in Settings > Accounts and keys')."""
        page = choices.settings_page(text)
        return [("Open Settings...", lambda: self.window_.open_settings(page))] if page else []

    def say_problem(self, text: str) -> None:
        """What stops a run, or files that cannot be used, said in the result bar (with Open Settings when the words
        name a Settings page), not in a box to close."""
        first, rest = choices.problem_parts(text)
        self.action_bar.result.say(first, rest, state="warn", actions=self._settings_actions(text))

    def _title(self) -> str:
        return choices.done_title(self._mode) or finish_title(choices.task_name(self._mode))

    def _finished(self, outputs: List[str], summary: str, note: str = "") -> None:
        self.outputs = outputs
        if outputs:
            self.out.name_used()                     # (a typed name is for one run: the hint shows again)
        self.open_button.set_files(outputs)
        self.window_.open_outputs(outputs)
        title = self._title()
        self.window_.notify_done(title, summary)
        shown = [os.path.basename(p) for p in outputs[:6]] + ([f"and {len(outputs) - 6} more"] if outputs[6:] else [])
        details = "\n".join([summary] + (["Saved: " + ", ".join(shown)] if shown else []) + ([note] if note else []))
        mode, files = self._ran
        self.action_bar.result.say(title, details, bool(note), actions=open_actions(outputs, self.window_)
                                   + self.window_.browse_action("timing", mode, files))

    def _done(self, res) -> None:
        from rstools.fsutil import excel_warning
        self._finish("done")
        for line in res.lines:
            self.log_line(line)
        summary = res.summary or choices.compare_summary(res.differences)
        self.log_line(summary, "ok")
        self.log_line(f"Saved: {res.path}", "ok")
        notes = [choices.warnings_note(len(res.warnings))]
        long_warn = excel_warning([res.path])
        if long_warn:
            self.log_line("Warning: " + long_warn, "warn")
            notes.append(long_warn)
        self._finished([res.path] + list(res.extra), summary, "\n".join(n for n in notes if n))

    def _s4_done(self, path: str, lines: List[str], summary: str, nwarn: int, start) -> None:
        self._finish("done")
        for line in lines:
            self.log_line(line)
        self.log_line(summary, "ok")
        self.log_line(f"Saved: {path}", "ok")
        self._finished([path], summary, choices.warnings_note(nwarn))
        self.window_.rules_reminder(start)

    def _as_done(self, path: str, summary: str, _issues: int) -> None:
        self._finish("done")
        self.log_line(summary, "ok")              # (the check's own log already said where it saved)
        self._finished([path], summary)

    # ------------------------------------------------------------------------------------- the changes sheet's notes
    def read_report(self) -> None:
        """Read the report (and the other files given) and list the sheet's rows, for the planner's notes, rewording
        and rows to leave off (kept for the report: tovr.load_review)."""
        if self.running:
            return
        state = self._state()
        files = choices.tovr_inputs(state)
        problem = choices.check_tovr(files)
        if problem:
            self.say_problem(problem)
            return
        self.action_bar.result.hide()
        merge, ops, q = bool(state["tv_merge"]), choices.operators_chosen(state["tv_ops"]), self.q
        previous = split_paths(files["previous"])

        def work() -> None:
            from rstools.timetable.tovr import hhmm, load_review, prepare, row_key
            try:
                got = prepare(files["report"], files["vpt"], log=lambda m: q.put(("log", m, None)),
                              progress=lambda f, m: q.put(("prog", f, m)), merge=merge, xml=files["xml"],
                              operators=ops, trains=files["trains"], previous=previous)
                lines, nwarn = got.log_lines()
                for line in lines:
                    q.put(("log", line, None))           # (LogView marks the Warning: lines itself)
                rows = [(row_key(r), r.tid, r.days, hhmm(r.time) + (f"-{hhmm(r.until)}" if r.until is not None
                                                                    else ""), r.alteration,
                         (r.before[:1].upper() + r.before[1:]) if r.before else "") for r in got.rows]
                q.put(("tvread", files["report"], rows, load_review(files["report"]),
                       nwarn))
            except Exception as exc:          # noqa: BLE001 - shown (choices.readable_error)
                q.put(("error", choices.readable_error(exc)))
        self._ran = (choices.TOVR, self.box_texts())
        self._begin()
        workers.start(work)

    def _tv_read(self, report: str, rows: List[Tuple[str, str, str, str, str, str]],
                 saved: Dict[str, Dict[str, Any]], nwarn: int) -> None:
        self._finish("done")
        mine = self._review() if self._tv_report == report else {}     # (typed here: newer than what was kept)
        kept = {**saved, **mine}
        table = self.tv_table
        table.blockSignals(True)
        try:
            table.setRowCount(0)
            table.setRowCount(len(rows))
            self._tv_keys = [r[0] for r in rows]
            self._tv_words = [r[4] for r in rows]
            self._tv_report = report
            for n, (key, tid, days, time_text, words, before) in enumerate(rows):
                had = kept.get(key, {})
                cells = (tid, days, time_text, had.get("alteration") or words, had.get("note", ""), before)
                for col, text in enumerate(cells):
                    item = QTableWidgetItem(text)
                    if col not in choices.TOVR_EDITABLE:
                        item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEditable)
                    table.setItem(n, col, item)
                leave = QTableWidgetItem("")
                leave.setFlags((leave.flags() | Qt.ItemFlag.ItemIsUserCheckable) & ~Qt.ItemFlag.ItemIsEditable)
                leave.setCheckState(Qt.CheckState.Checked if had.get("leave") else Qt.CheckState.Unchecked)
                leave.setData(Qt.ItemDataRole.AccessibleTextRole, f"Leave {tid} {days} off the sheet")
                table.setItem(n, choices.TOVR_LEAVE_COL, leave)
        finally:
            table.blockSignals(False)
        table.setVisible(bool(rows))
        table.resizeRowsToContents()
        from rstools.naming import plural
        text = (f"{plural(len(rows), 'row')} read. Type any notes, then "
                f"{choices.layout(choices.TOVR, self._last_cmp).run_text.lower()}.")
        self.status.setText(text)
        self.action_bar.result.say("Report read", text + ("\n" + choices.warnings_note(nwarn) if nwarn else ""),
                                   bool(nwarn))

    def _cell(self, n: int, col: int) -> str:
        item = self.tv_table.item(n, col)
        return " ".join((item.text() if item is not None else "").split())

    def notes(self) -> Dict[str, str]:
        """The notes typed in the review table, by row (tovr.row_key)."""
        return {key: self._cell(n, 4) for n, key in enumerate(self._tv_keys) if self._cell(n, 4)}

    def edits(self) -> Dict[str, str]:
        """The alterations reworded in the review table, by row."""
        return {key: self._cell(n, 3) for n, key in enumerate(self._tv_keys)
                if self._cell(n, 3) and self._cell(n, 3) != " ".join(self._tv_words[n].split())}

    def leave(self) -> List[str]:
        """The rows ticked to leave off the sheet."""
        out = []
        for n, key in enumerate(self._tv_keys):
            item = self.tv_table.item(n, choices.TOVR_LEAVE_COL)
            if item is not None and item.checkState() == Qt.CheckState.Checked:
                out.append(key)
        return out

    def _review(self) -> Dict[str, Dict[str, Any]]:
        notes, edits, leave = self.notes(), self.edits(), set(self.leave())
        return {k: {"note": notes.get(k, ""), "alteration": edits.get(k, ""), "leave": k in leave}
                for k in self._tv_keys if k in notes or k in edits or k in leave}

    def _keep_review(self) -> None:
        """The table's notes, rewording and rows left off kept for its report (tovr.save_review), as they are
        typed."""
        if self._tv_report:
            from rstools.timetable.tovr import save_review
            save_review(self._tv_report, self._review())

    def _tv_done(self, path: str, summary: str, nwarn: int) -> None:
        self._finish("done")
        self.log_line(summary, "ok")              # (the run's own log already said where it saved)
        self._finished([path], summary, choices.warnings_note(nwarn))

    def _rn_done(self, path: str, summary: str, warning: str = "") -> None:
        self._finish("done")
        self.log_line(summary, "ok")
        if warning:
            self.log_line("Warning: " + warning, "warn")
        self.log_line("Saved: " + path)
        self._finished([path], summary, warning)

    def _cr_done(self, path: str, workbook: str, summary: str) -> None:
        """The crowding or robustness check's Word report (opened by Open) and its workbook."""
        self._finish("done")
        self.log_line(summary, "ok")
        for saved in (path, workbook):
            self.log_line("Saved: " + saved)
        self._finished([path, workbook], summary)

    def _stopped(self, saved: Sequence[str] = ()) -> None:
        self._finish("stopped")
        if saved:                                 # (the stop came after the run had saved these)
            self.out.name_used()
            self.open_button.set_files(list(saved))
            self.status.setText(run_texts.stopped(saved))
            for path in saved:
                self.log_line("Saved before the stop: " + path, "warn")
        else:
            self.log_line("Stopped: nothing was saved.", "warn")

    def _failed(self, text: str) -> None:
        self._finish("failed")
        self.log_line("Error: " + text, "error")
        title = choices.failed_title(self._mode)
        self.window_.notify_done(title, (text.splitlines() or ["Failed"])[0], False)
        self.action_bar.result.fail(title, text, actions=self._settings_actions(text))

    def close_page(self) -> None:
        if self.running:
            self.q.stop()
        self.save_settings()
