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
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple, Union

from PySide6.QtCore import QDate, QEvent, QStringListModel, Qt
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QCompleter, QDateEdit, QFileDialog, QHBoxLayout,
                               QHeaderView, QLabel, QLineEdit, QPushButton, QSpinBox, QTableWidget,
                               QTableWidgetItem, QVBoxLayout, QWidget)

from rstools.run_texts import informs, warned
from rstools import run_texts
from rstools.fsutil import split_paths
from rstools.naming import file_label
from rstools.timetable import choices
from tpt_qt import APP_TITLE, theme, workers
from tpt_qt.runpage import RunPage
from tpt_qt.widgets import ActionBar, OpenButton, card as _card, note as _small, page_header, typing_in
from tpt_qt.widgets import LABEL_MOST, FileBox, FlowLayout, Form, LabelColumn, LogView, OutputCard, Pills, RunBar
from tpt_qt.widgets import QWIDGETSIZE_MAX, TaskBox, TwoColumns, count_suffix, wrap_ticks
from tpt_qt.widgets import (StatusLine, alive, enter_runs, finish_title, folder_ready, open_actions, remote,
                            settings_link, share_other_files, start_folder)

TITLE = f"{APP_TITLE} - Timing Tools"

ABOUT = ("Check timetables, train prints, Section 4, Timetable Planning Rules, associations and past running, and "
         "create changes sheets.")
COLUMN_EMS = 66                     # the page's one column: at most this many text heights wide (wider reads badly)
DATE_FORMAT = "dd/MM/yyyy"          # (rstools.statspack.period.parse_date reads it)
# the tasks that may ask HSP, and which of their choices says so (the delay check's: choices.delay_source)
HSP_SOURCE = {choices.DELAYS: "dl_source", choices.CHECK: "cc_source", choices.CROWDING: "cr_source",
              choices.ROBUST: "rb_source"}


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
        self._date_boxes: List[QDateEdit] = []       # (each one's latest date is kept at today)
        self.window_ = window
        self.setAccessibleName("Timing Tools")
        self.running = False
        self.outputs: List[str] = []
        self._mode = "timetables"
        self._last_cmp = "timetables"
        self._shown_mode = ""                       # the task the page last showed (another: the last run's traces go)
        self._last_dir = ""
        self._ran: Tuple[str, Dict[str, str]] = ("", {})   # the last run's task and files (box_texts)
        self._started = 0.0
        self._quiet = True
        self._stations_asked = False          # the station list for the delay check's boxes (read once, off thread)
        self._following = False               # the Other operators box being set from the shared list (opts)
        self.q = workers.SignalQueue()
        self.dispatcher = workers.Dispatcher(self.q, {
            "prog": self._progress, "log": self.log_line, "dropped": self._pdfs_read, "listed": self._take_found,
            "done": self._done, "stations": self._stations_read,
            "s4done": self._s4_done, "asdone": self._as_done, "tvdone": self._tv_done, "tvread": self._tv_read,
            "dldone": self._report_done,
            "csdone": self._report_done,
            "ccdone": self._report_done,
            "crdone": self._cr_done,
            "rbdone": self._cr_done,
            "wkdone": self._report_done,
            "rsdone": self._report_done,
            "crewdone": self._report_done,
            "stopped": self._stopped,
            "tvfailed": lambda text: self._failed(text, "Report not read"),
            "error": self._failed}, self)
        self._build()
        self._apply(choices.saved_choices())
        self.fill_boxes(window.opts.moved_files)     # (left in Side by side, which had the change summary until 5.0.49)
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
        self._build_delays(left)
        self._build_changes(left)
        self._build_check(left)
        self._build_crowding(left)
        self._build_robust(left)
        self._build_work(left)
        self._build_rsids(left)
        self._build_schedule(left)
        self._build_crewcheck(left)
        self._build_reliefs(left)
        self._build_cancels(left)
        self._build_late(left)
        self._build_output(left)
        left.addStretch(1)
        self.page_scroll.right_col.hide()                # (its gap would hold the cards' edge in)
        outer.addWidget(self._build_run())
        self._fit_column()
        self.file_keys(self.out_dir)
        enter_runs(self.run, *self.cmp_boxes.values(), *self.s4_boxes.values(), *self.as_boxes.values(),
                   *self.tv_boxes.values(), self.tv_other, self.dl_xml, self.dl_trains,
                   *self.dl_boxes.values(), *self.cs_boxes.values(), *self.cc_boxes.values(),
                   *self.cr_boxes.values(), *self.cr_dates.values(), *self.rb_boxes.values(),
                   *self.rb_dates.values(),
                   *self.wk_boxes.values(), *self.wk_texts.values(), *self.rs_boxes.values(),
                   *self.nr_boxes.values(), self.nr_day, *self.ck_boxes.values(), *self.kr_boxes.values(),
                   self.kr_least.lineEdit(), self.out.folder,
                   self.out.name)

    def _fit_column(self) -> None:
        """The column's widest, from the text size (looked at again when it changes)."""
        col = self.page_scroll.left_col
        col.setMaximumWidth(max(self.fontMetrics().height() * COLUMN_EMS, col.minimumSizeHint().width()))

    def changeEvent(self, event) -> None:
        super().changeEvent(event)
        kind = event.type()
        if kind == QEvent.Type.FontChange:
            self._fit_column()
        elif kind == QEvent.Type.ActivationChange and self._mode in (choices.DELAYS, choices.CHECK,
                                                                     choices.CROWDING,
                                                                     choices.ROBUST) \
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
        self.tpr_stations = QCheckBox(choices.STATIONS_TEXT)
        self.tpr_stations.setToolTip(choices.STATIONS_TIP)
        self.cmp_form.add_full(self.tpr_stations, under_label=True)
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
                row = FlowLayout(ops, tall=True)
                self.tv_ops: Dict[str, QCheckBox] = {}
                for name in choices.operators_chosen(""):
                    tick = QCheckBox(name)
                    tick.setChecked(True)
                    tick.setToolTip(choices.TOVR_OPS_TIP)
                    tick.setAccessibleName(f"Show {name} trains")
                    row.add(tick)
                    self.tv_ops[name] = tick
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

    def _date_box(self, name: str, tip: str) -> QDateEdit:
        d = QDateEdit()
        d.setDisplayFormat(DATE_FORMAT)
        d.setCalendarPopup(True)
        d.setAccessibleName(name)
        d.setToolTip(tip)
        d.setMaximumDate(QDate.currentDate())
        d.dateChanged.connect(lambda _d: self._update_name_hint())
        self._date_boxes.append(d)
        return d

    def _build_delays(self, left: QVBoxLayout) -> None:
        """Check delays for chosen services: the XML and the trains, or two stations and times with no XML; the dates
        and days, the source (HSP, Live records or both; HSP needs the key) and the options, each off until chosen."""
        self.dl_card = _card("Input")
        form = self._dl_form = Form(self.dl_card, self.labels)
        self.dl_by = Pills(choices.DL_BY, exclusive=True, label="Trains from")
        self.dl_by.setToolTip(choices.DL_BY_TIP)
        form.add_row("Trains from", self.dl_by, key="dl_by", tip=choices.DL_BY_TIP)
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
        self._build_stations(form)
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
        form.add_row("Operators", self.dl_boxes["dl_tocs"], optional=True, key="dl_tocs")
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
        self.dl_dwells = QCheckBox(choices.DL_DWELLS_TEXT)
        form.add_full(self.dl_dwells, under_label=True)
        self.dl_runs = QCheckBox(choices.DL_RUNS_TEXT)
        form.add_full(self.dl_runs, under_label=True)
        self.dl_plats = QCheckBox(choices.DL_PLATS_TEXT)
        self.dl_plats.setToolTip(choices.DL_PLATS_TIP)
        form.add_full(self.dl_plats, under_label=True)
        self.dl_compare = QCheckBox(choices.DL_COMPARE_TEXT)
        self.dl_compare.setToolTip(choices.DL_COMPARE_TIP)
        form.add_full(self.dl_compare, under_label=True)
        self.dl_cdates = {k: self._date_box(n, choices.DL_COMPARE_TIP) for k, n in (
            ("dl_c1", "Second range's first date"), ("dl_c2", "Second range's last date"))}
        form.add_row("Second range", _pair(self.dl_cdates["dl_c1"], self.dl_cdates["dl_c2"]), key="dl_second",
                     tip=choices.DL_COMPARE_TIP)
        form.label("dl_second").setBuddy(self.dl_cdates["dl_c1"])
        for choice in (self.dl_compare.toggled, self.dl_source.toggled, self.dl_by.toggled):
            choice.connect(lambda *_a: self._show_delay_rows())
        self.dl_by.toggled.connect(lambda *_a: self._update_name_hint())
        self.dl_note = form.add_note(choices.DL_NOTE)
        left.addWidget(self.dl_card)

    def _build_stations(self, form: Form) -> None:
        """The delay check's boxes for every train between two stations, in place of the XML and its trains."""
        self.dl_boxes: Dict[str, QLineEdit] = {}
        station_wide = self.fontMetrics().height() * 16
        time_wide = self.fontMetrics().horizontalAdvance("e.g. 00:00") + 24
        for key, name, hint, tip, width in (
                ("dl_from", "From station", "e.g. Brighton or BTN", choices.DL_STATION_TIP, station_wide),
                ("dl_to", "To station", "e.g. London Victoria or VIC", choices.DL_STATION_TIP, station_wide),
                ("dl_t1", "First departure time", "e.g. 07:00", choices.DL_TIMES_TIP, time_wide),
                ("dl_t2", "Last departure time", "e.g. 10:00", choices.DL_TIMES_TIP, time_wide),
                ("dl_tocs", "Operators by Darwin code", "All, or e.g. GX, SN", choices.DL_TOCS_TIP, station_wide)):
            b = self.dl_boxes[key] = QLineEdit()
            b.setAccessibleName(name)
            b.setPlaceholderText(hint)
            b.setToolTip(tip)
            b.setFixedWidth(width)
            b.textChanged.connect(lambda _t: self._update_name_hint())
        self.station_list = QStringListModel(self)
        for key, label in (("dl_from", "From station"), ("dl_to", "To station")):
            completer = QCompleter(self.station_list, self.dl_boxes[key])
            completer.setCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
            completer.setFilterMode(Qt.MatchFlag.MatchContains)
            self.dl_boxes[key].setCompleter(completer)
            form.add_row(label, self.dl_boxes[key], key=key)
        form.add_row("Booked departures from", _pair(self.dl_boxes["dl_t1"], self.dl_boxes["dl_t2"]), key="dl_times",
                     tip=choices.DL_TIMES_TIP)
        form.label("dl_times").setBuddy(self.dl_boxes["dl_t1"])

    def _show_delay_rows(self) -> None:
        """The delay check's rows for its choice of trains (an XML's, or every one between two stations), its source
        and its second range."""
        stations = self.dl_by.value() == "stations"
        for key, on in (("dl_xml", not stations), ("dl_trains", not stations), ("dl_source", not stations),
                        ("dl_ops", not stations), ("dl_from", stations), ("dl_to", stations), ("dl_times", stations),
                        ("dl_tocs", stations), ("dl_hsp", stations or self.dl_source.value() != "live"),
                        ("dl_second", self.dl_compare.isChecked() and not stations)):
            self._dl_form.set_row_visible(key, on)
        self.dl_compare.setVisible(not stations)
        self.dl_plats.setVisible(not stations and self.dl_source.value() != "hsp")
        self.dl_note.setText(choices.DL_STATIONS_NOTE if stations else choices.DL_NOTE)
        if stations and self._mode == choices.DELAYS and not self._quiet:
            self._ask_stations()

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
        from rstools.crew.reliefs import PUT_AWAY_TEXT, PUT_AWAY_TIP
        self.cs_put_away = QCheckBox(PUT_AWAY_TEXT)
        self.cs_put_away.setToolTip(PUT_AWAY_TIP)
        self.cs_put_away.setEnabled(False)
        self.cs_crew.toggled.connect(self.cs_put_away.setEnabled)
        form.add_full(self.cs_put_away, under_label=True)
        # what the summary shows (5.0.8)
        self.cs_pax = QCheckBox(choices.CS_PAX_TEXT)
        self.cs_pax.setToolTip(choices.CS_PAX_TIP)
        self.cs_major = QCheckBox(choices.CS_MAJOR_TEXT)
        self.cs_major.setToolTip(choices.CS_MAJOR_TIP)
        shown = QWidget()
        row = QHBoxLayout(shown)
        row.setContentsMargins(0, 0, 0, 0)
        row.addWidget(self.cs_pax)
        row.addWidget(self.cs_major)
        row.addStretch(1)
        form.add_row("Show", shown, key="cs_show")
        self.cs_groups = QLineEdit()
        self.cs_groups.setAccessibleName("Service groups")
        self.cs_groups.setPlaceholderText("All, or e.g. 1A, 2H")
        self.cs_groups.setToolTip(choices.CS_GROUPS_TIP)
        form.add_row("Service groups", self.cs_groups, optional=True, key="cs_groups", tip=choices.CS_GROUPS_TIP)
        self.cs_layout = Pills(list(choices.CS_LAYOUTS), exclusive=True, label="Layout")
        self.cs_layout.setToolTip(choices.CS_LAYOUT_TIP)
        form.add_row("Layout", self.cs_layout, key="cs_layout")
        self.cs_order = Pills(list(choices.CS_ORDERS), exclusive=True, label="Order")
        form.add_row("Order", self.cs_order, key="cs_order")
        self.cs_layout.set_chosen(["full"])
        self.cs_order.set_chosen(["size"])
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
        self.cr_source = Pills(choices.CR_SOURCES, exclusive=True, label="Real running", wraps=True)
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
        self.rb_check = Pills(choices.RB_CHECKS, exclusive=True, label="Check", wraps=True)
        self.rb_check.setToolTip(choices.RB_CHECK_TIP)
        form.add_row("Check", self.rb_check, key="rb_check")
        self.rb_check.toggled.connect(self._update_name_hint)
        self.rb_days = Pills(choices.DL_DAYS, label="Days")
        form.add_row("Days", self.rb_days, key="rb_days")
        self.rb_source = Pills(choices.RB_SOURCES, exclusive=True, label="Real running", wraps=True)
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
                                      "e.g. trains=1, diagrams=4, crew=3"),
                                     ("wk_cutoffs", "Cut-off dates", choices.WK_CUTOFFS_TIP, "e.g. 01/09/2026")):
            line = QLineEdit()
            line.setAccessibleName(name)
            line.setToolTip(tip)
            line.setPlaceholderText(hint)
            self.wk_texts[key] = line
            form.add_row(name, line, optional=True, key=key, tip=tip)
        self.wk_rework = QCheckBox(choices.WK_REWORK_TEXT)
        self.wk_rework.setToolTip(choices.WK_REWORK_TIP)
        form.add_full(self.wk_rework, under_label=True)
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

    def _build_schedule(self, left: QVBoxLayout) -> None:
        """Check an Attune XML against Network Rail's timetable: the XML, a SCHEDULE file (blank: Live's), the date
        and whether short-term changes are taken in."""
        self.nr_card = _card("Input")
        form = Form(self.nr_card, self.labels)
        self.nr_boxes: Dict[str, FileBox] = {}
        for key, text, exts, ft in choices.NR_BOXES:
            many = key in choices.NR_MULTI
            box = self._file_box(text, f"nr_{key}", partial(self._choose_many if many else self._choose_assoc,
                                                            text=text, types=ft), partial(tuple, exts), multi=many,
                                 target=f"nr_{key}")
            form.add_row(text, box, key=key, optional=key in choices.NR_OPTIONAL)
            box.setToolTip(choices.NR_XML_TIP if key == "xml" else choices.NR_FILE_TIP)
            self.nr_boxes[key] = box
        self.nr_day = QLineEdit()
        self.nr_day.setAccessibleName("Date to compare")
        self.nr_day.setPlaceholderText("dd/mm/yyyy")
        self.nr_day.setToolTip(choices.NR_DAY_TIP)
        self.nr_day.setFixedWidth(self.fontMetrics().horizontalAdvance("00/00/0000") + 24)
        self.nr_day.textChanged.connect(lambda _t: self._update_name_hint())
        form.add_row("Date", self.nr_day, optional=True, key="nr_day", tip=choices.NR_DAY_TIP)
        self.nr_stp = QCheckBox(choices.NR_STP_TEXT)
        self.nr_stp.setToolTip(choices.NR_STP_TIP)
        form.add_full(self.nr_stp, under_label=True)
        form.add_note(choices.NR_NOTE)
        left.addWidget(self.nr_card)

    def _build_crewcheck(self, left: QVBoxLayout) -> None:
        """Check crew prints against the timetable: its XML and its TRENT crew prints."""
        self.ck_card = _card("Input")
        form = Form(self.ck_card, self.labels)
        self.ck_boxes: Dict[str, FileBox] = {}
        for key, text, exts, ft in choices.CK_BOXES:
            many = key in choices.CK_MULTI
            box = self._file_box(text, f"ck_{key}", partial(self._choose_many if many else self._choose_assoc,
                                                            text=text, types=ft), partial(tuple, exts), multi=many,
                                 target=f"ck_{key}")
            form.add_row(text, box, key=key)
            box.setToolTip(choices.CK_XML_TIP if key == "xml" else choices.CK_PRINTS_TIP)
            self.ck_boxes[key] = box
        form.add_note(choices.CK_NOTE)
        left.addWidget(self.ck_card)

    def _build_reliefs(self, left: QVBoxLayout) -> None:
        """List crew reliefs and their walks: the timetable's XMLs, the days, the least stand and the operators."""
        self.kr_card = _card("Input")
        form = Form(self.kr_card, self.labels)
        self.kr_boxes: Dict[str, FileBox] = {}
        for key, text, exts, ft in choices.KR_BOXES:
            box = self._file_box(text, f"kr_{key}", partial(self._choose_many, text=text, types=ft),
                                 partial(tuple, exts), multi=True, target=f"kr_{key}")
            form.add_row(text, box, key=key)
            box.setToolTip(choices.KR_XML_TIP)
            self.kr_boxes[key] = box
        self.kr_days = Pills(choices.DL_DAYS, label="Days")
        form.add_row("Days", self.kr_days, key="kr_days")
        self.kr_least = QSpinBox()
        self.kr_least.setRange(*choices.KR_LEAST[:2])
        self.kr_least.setValue(choices.KR_LEAST[2])
        count_suffix(self.kr_least, "minute")
        self.kr_least.setAccessibleName("Least stand")
        self.kr_least.setToolTip(choices.KR_LEAST_TIP)
        self.kr_least.setMaximumWidth(140)
        form.add_row("Least stand", self.kr_least, key="kr_least", tip=choices.KR_LEAST_TIP)
        from rstools.statspack.model import OPERATORS
        self.kr_ops = Pills([(k, k) for k in OPERATORS], label="Operators")
        self.kr_ops.setToolTip(choices.KR_OPS_TIP)
        form.add_row("Operators", self.kr_ops, key="kr_ops")
        form.add_note(choices.KR_NOTE)
        left.addWidget(self.kr_card)

    def _build_cancels(self, left: QVBoxLayout) -> None:
        """List crew cancellations: the dates and days of the running record (no files)."""
        self.kc_card = _card("Input")
        form = Form(self.kc_card, self.labels)
        self.kc_dates = {k: self._date_box(n, choices.KC_DATES_TIP)
                         for k, n in zip(choices.KC_DATES, ("First date", "Last date"))}
        form.add_row("Dates from", _pair(self.kc_dates["kc_d1"], self.kc_dates["kc_d2"]), key="kc_dates",
                     tip=choices.KC_DATES_TIP)
        form.label("kc_dates").setBuddy(self.kc_dates["kc_d1"])
        self.kc_days = Pills(choices.DL_DAYS, label="Days")
        form.add_row("Days", self.kc_days, key="kc_days")
        form.add_note(choices.KC_NOTE)
        left.addWidget(self.kc_card)

    def _build_late(self, left: QVBoxLayout) -> None:
        """Report late running: the dates and days of the real times kept (no files)."""
        self.lr_card = _card("Input")
        form = Form(self.lr_card, self.labels)
        self.lr_dates = {k: self._date_box(n, choices.LR_DATES_TIP)
                         for k, n in zip(choices.LR_DATES, ("First date", "Last date"))}
        self._lr_every = ("", "")                    # the dates shown for 'every day kept' (_apply): kept as blank
        form.add_row("Dates from", _pair(self.lr_dates["lr_d1"], self.lr_dates["lr_d2"]), key="lr_dates",
                     tip=choices.LR_DATES_TIP)
        form.label("lr_dates").setBuddy(self.lr_dates["lr_d1"])
        self.lr_days = Pills(choices.DL_DAYS, label="Days")
        form.add_row("Days", self.lr_days, key="lr_days")
        form.add_note(choices.LR_NOTE)
        left.addWidget(self.lr_card)

    def _late_dates(self) -> Dict[str, str]:
        """The late running report's dates as kept: blank while they are the ones shown for every day kept, so the
        next days kept are taken in too."""
        shown = tuple(d.date().toString(DATE_FORMAT) for d in self.lr_dates.values())
        return dict(zip(choices.LR_DATES, ("", "") if shown == self._lr_every else shown))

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
        'dl_xml'... as the state names them (rstools.sidebyside.crosslinks uses the same keys)."""
        return {**self.cmp_boxes, **{f"s4_{k}": b for k, b in self.s4_boxes.items()},
                **{f"as_{k}": b for k, b in self.as_boxes.items()}, **{f"tv_{k}": b for k, b in self.tv_boxes.items()},
                "dl_xml": self.dl_xml, **{f"cs_{k}": b for k, b in self.cs_boxes.items()},
                **{f"cc_{k}": b for k, b in self.cc_boxes.items()}, **{f"cr_{k}": b for k, b in self.cr_boxes.items()},
                **{f"rb_{k}": b for k, b in self.rb_boxes.items()},
                **{f"wk_{k}": b for k, b in self.wk_boxes.items()}, **{f"rs_{k}": b for k, b in self.rs_boxes.items()},
                **{f"kr_{k}": b for k, b in self.kr_boxes.items()}, **{f"ck_{k}": b for k, b in self.ck_boxes.items()},
                **{f"nr_{k}": b for k, b in self.nr_boxes.items()}}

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
        by = files.get("dl_by") or ("xml" if files.get("dl_xml") else "")
        if by:                                       # (an XML given for the delay check: its trains, not two stations')
            self.dl_by.set_chosen([by])
            self._show_delay_rows()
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
                "tpr_stations": self.tpr_stations.isChecked(),
                "dl_by": self.dl_by.value() or "xml", **{k: b.text() for k, b in self.dl_boxes.items()},
                "dl_dwells": self.dl_dwells.isChecked(), "dl_runs": self.dl_runs.isChecked(),
                "dl_plats": self.dl_plats.isChecked(),
                "dl_xml": self.dl_xml.text(), "dl_trains": self.dl_trains.text(),
                **{k: d.date().toString(DATE_FORMAT) for k, d in {**self.dl_dates, **self.dl_cdates}.items()},
                "dl_days": "".join(self.dl_days.chosen()), "dl_source": self.dl_source.value() or "both",
                "dl_ops": ",".join(self.dl_ops.chosen()),
                "dl_daily": self.dl_daily.isChecked(), "dl_sections": self.dl_sections.isChecked(),
                "dl_compare": self.dl_compare.isChecked(),
                **{f"cs_{k}": b.text() for k, b in self.cs_boxes.items()}, "cs_real": self.cs_real.isChecked(),
                "cs_crew": self.cs_crew.isChecked(), "cs_put_away": self.cs_put_away.isChecked(),
                "cs_pax": self.cs_pax.isChecked(), "cs_major": self.cs_major.isChecked(),
                "cs_groups": self.cs_groups.text(),
                "cs_layout": self.cs_layout.value() or "full", "cs_order": self.cs_order.value() or "size",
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
                **{f"wk_{k}": b.text() for k, b in self.wk_boxes.items()},
                **{k: line.text() for k, line in self.wk_texts.items()}, "wk_rework": self.wk_rework.isChecked(),
                **{f"rs_{k}": b.text() for k, b in self.rs_boxes.items()},
                **{f"kr_{k}": b.text() for k, b in self.kr_boxes.items()},
                **{f"ck_{k}": b.text() for k, b in self.ck_boxes.items()},
                **{f"nr_{k}": b.text() for k, b in self.nr_boxes.items()}, "nr_day": self.nr_day.text(),
                "nr_stp": self.nr_stp.isChecked(),
                "kr_days": "".join(self.kr_days.chosen()), "kr_least": self.kr_least.value(),
                "kr_ops": ",".join(self.kr_ops.chosen()),
                **{k: d.date().toString(DATE_FORMAT) for k, d in self.kc_dates.items()},
                "kc_days": "".join(self.kc_days.chosen()), **self._late_dates(),
                "lr_days": "".join(self.lr_days.chosen())}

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
            self.tpr_stations.setChecked(st.get("tpr_stations") is True)
            self.dl_by.set_chosen([st.get("dl_by") or "xml"])
            for k, line in self.dl_boxes.items():
                line.setText(st.get(k, ""))
            self.dl_dwells.setChecked(bool(st.get("dl_dwells")))
            self.dl_runs.setChecked(bool(st.get("dl_runs")))
            self.dl_plats.setChecked(bool(st.get("dl_plats")))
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
            self._show_delay_rows()
            for k, b in self.cs_boxes.items():
                b.set_text(st.get(f"cs_{k}", ""))
            self.cs_real.setChecked(st.get("cs_real", True) is not False)
            self.cs_crew.setChecked(st.get("cs_crew") is True)
            self.cs_put_away.setChecked(st.get("cs_put_away") is True)
            self.cs_pax.setChecked(st.get("cs_pax") is True)
            self.cs_major.setChecked(st.get("cs_major") is True)
            self.cs_groups.setText(str(st.get("cs_groups") or ""))
            self.cs_layout.set_chosen([st.get("cs_layout") or "full"])
            self.cs_order.set_chosen([st.get("cs_order") or "size"])
            for k, b in self.cc_boxes.items():
                b.set_text(st.get(f"cc_{k}", ""))
            cc_dates = choices.check_dates(st)
            for k, d in self.cc_dates.items():
                d.setDate(self._date_from(cc_dates[k]))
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
            for k, b in self.wk_boxes.items():
                b.set_text(st.get(f"wk_{k}", ""))
            for k, line in self.wk_texts.items():
                line.setText(st.get(k, ""))
            self.wk_rework.setChecked(st.get("wk_rework") is True)
            for k, b in self.rs_boxes.items():
                b.set_text(st.get(f"rs_{k}", ""))
            for k, b in self.kr_boxes.items():
                b.set_text(st.get(f"kr_{k}", ""))
            for k, b in self.ck_boxes.items():
                b.set_text(st.get(f"ck_{k}", ""))
            for k, b in self.nr_boxes.items():
                b.set_text(st.get(f"nr_{k}", ""))
            self.nr_day.setText(str(st.get("nr_day") or ""))
            self.nr_stp.setChecked(st.get("nr_stp") is True)
            self.kr_days.set_chosen(list(st.get("kr_days") or "01234"))
            self.kr_least.setValue(int(st.get("kr_least") or choices.KR_LEAST[2]))
            self.kr_ops.set_chosen(choices.delay_operators(st.get("kr_ops", "")))
            try:
                kc_dates = choices.cancel_dates(st)
            except ValueError:                       # (kept text that is no longer a date: the usual four weeks)
                kc_dates = choices.cancel_dates({})
            for d, day in zip(self.kc_dates.values(), kc_dates):
                d.setDate(QDate(day.year, day.month, day.day))
            self.kc_days.set_chosen(list(st.get("kc_days") or "0123456"))
            try:
                lr_dates = choices.late_dates(st)
            except ValueError:
                lr_dates = None
            every = lr_dates is None
            for d, day in zip(self.lr_dates.values(), lr_dates or choices.late_span()):
                d.setDate(QDate(day.year, day.month, day.day))
            shown = [d.date().toString(DATE_FORMAT) for d in self.lr_dates.values()]
            self._lr_every = (shown[0], shown[1]) if every else ("", "")
            self.lr_days.set_chosen(list(st.get("lr_days") or "0123456"))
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

    def resizeEvent(self, event) -> None:
        """The label column narrower, its longer labels wrapped, where a small window has no room for the longest tick
        beside it."""
        super().resizeEvent(event)
        self.refont()

    def refont(self) -> None:
        """The labels and ticks fitted to the page's width (a change of its size or of the text's)."""
        ticks = self.page_scroll.left_col.findChildren(QCheckBox)
        wrap_ticks(ticks, QWIDGETSIZE_MAX)
        # (from the page's own width: the scroll area in it is given its size after a resize)
        across = self.width() - self.page_scroll.verticalScrollBar().sizeHint().width()
        inside = across - 2 * (theme.PAGE_PAD + theme.CARD_PAD) - 3 * theme.GAP
        self.labels.fit(LABEL_MOST, inside, max(t.sizeHint().width() for t in ticks) + theme.GAP)
        wrap_ticks(ticks, inside - self.labels.width - theme.GAP)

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
        mode = self.task_box.mode()
        if mode and mode != self._mode:
            self.set_mode(mode)
            # (the boxes shown only: the delay check's XML would turn its choice of trains, and is not asked for)
            self.timetable_line.task_picked({k: b.text() for k, b in self._file_boxes().items()
                                             if b.isVisibleTo(self)})
        self.task_box.show_mode(self._mode)

    def _mode_changed(self) -> None:
        if self._quiet:
            return
        for d in self._date_boxes:                   # (the app left open past midnight: today can be chosen)
            d.setMaximumDate(QDate.currentDate())
        if self._mode == "changesum":
            self.window_.opts.moved_files = {}       # (its boxes have shown what Side by side had left in them)
        look = choices.layout(self._mode, self._last_cmp)
        self.cmp_card.setVisible(look.section == "compare")
        self.s4_card.setVisible(look.section == "s4")
        self.as_card.setVisible(look.section == "assoc")
        self.tv_card.setVisible(look.section == "tovr")
        self.tv_review.setVisible(look.section == "tovr")
        self.dl_card.setVisible(look.section == "delays")
        self.cs_card.setVisible(look.section == "changesum")
        self.cc_card.setVisible(look.section == "changecheck")
        self.cr_card.setVisible(look.section == "crowding")
        self.rb_card.setVisible(look.section == "robustness")
        self.wk_card.setVisible(look.section == "work")
        self.rs_card.setVisible(look.section == "rsids")
        self.nr_card.setVisible(look.section == "schedule")
        self.ck_card.setVisible(look.section == "crewcheck")
        self.kr_card.setVisible(look.section == "crewreliefs")
        self.kc_card.setVisible(look.section == "crewcancels")
        self.lr_card.setVisible(look.section == "laterunning")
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
        self.tpr_stations.setVisible(look.stations)
        self.run_bar.set_run_text(look.run_text)
        self.task_box.show_mode(self._mode)
        if self._mode != self._shown_mode:            # (what is on the page is never another task's run)
            self._shown_mode = self._mode
            self.forget_run()
        self.show_rule_set()
        if look.section == "delays":
            self._show_delay_rows()                   # (its station list is read once two stations are chosen)
        if look.section in ("delays", "changecheck", "crowding", "robustness"):
            self.show_hsp_key()
        self._update_name_hint()
        self.offer_samples()

    def show_rule_set(self) -> None:
        self.rule_note.setText(choices.rule_set_text(self.s4_boxes["pdf"].text()))

    def show_hsp_key(self) -> None:
        """Whether the HSP key is added, said before Run (with the way to Settings > Accounts and
        keys)."""
        from tpt_qt.widgets import set_warn
        try:
            from rstools.livefeed import account
            has = bool(account.hsp_key())
        except (OSError, ValueError):
            has = False
        text, link = choices.hsp_key_text(has)
        for state, button in ((self.dl_hsp_state, self.dl_hsp_link),
                              (self.cc_hsp_state, self.cc_hsp_link), (self.cr_hsp_state, self.cr_hsp_link),
                              (self.rb_hsp_state, self.rb_hsp_link)):
            state.setText(text)
            set_warn(state, not has)
            button.setText(link)
            button.setAccessibleName(link)

    def _ask_stations(self) -> None:
        """The stations the delay check's boxes offer, read once, off the window's thread."""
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
        if self.drops_wait():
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
        if self.drops_wait():
            return
        route = choices.drop_route(found, self._mode, bool(key and key.startswith("s4_")))
        if route == "tovr":
            self._place_tovr(found, key[3:] if key and key.startswith("tv_") else "")
        elif route == "delays":
            self.fill_boxes({"dl_xml": found[0]})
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
        elif route == "work":
            placed = choices.place_work(found, key[3:] if key and key.startswith("wk_") else "")
            if placed.warning:
                self.say_problem(placed.warning)
            for k, text in placed.files.items():
                box = self.wk_boxes[k]
                box.set_text(choices.join(box.text(), split_paths(text)))
        elif route == "crewcheck":
            placed = choices.place_crewcheck(found, key[3:] if key and key.startswith("ck_") else "")
            if placed.warning:
                self.say_problem(placed.warning)
            for k, text in placed.files.items():
                box = self.ck_boxes[k]
                box.set_text(choices.join(box.text(), split_paths(text)) if k in choices.CK_MULTI else text)
        elif route == "schedule":
            placed = choices.place_schedule(found, key[3:] if key and key.startswith("nr_") else "")
            if placed.warning:
                self.say_problem(placed.warning)
            for k, text in placed.files.items():
                box = self.nr_boxes[k]
                box.set_text(choices.join(box.text(), split_paths(text)) if k in choices.NR_MULTI else text)
        elif route == "crew":
            placed = choices.place_crew(found, self._mode)
            if placed.warning:
                self.say_problem(placed.warning)
            for k, text in placed.files.items():
                box = self.kr_boxes[k]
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

        def check() -> Tuple[str, Any, str]:
            """What stops the run, the task's files as the run takes them, and the HSP key when it asks for one."""
            files: Any = None
            key = ""
            if mode in HSP_SOURCE:
                from rstools.livefeed import account
                source = choices.delay_source(state) if mode == choices.DELAYS else state.get(HSP_SOURCE[mode], "")
                if source in ("hsp", "both"):
                    key = account.hsp_key()
            if mode == choices.S4:
                files = choices.section4_inputs(state)
                problem = choices.check_section4(*files)
            elif mode == choices.ASSOC:
                files = choices.associations_inputs(state)
                problem = choices.check_associations(files)
            elif mode == choices.TOVR:
                files = choices.tovr_inputs(state)
                problem = choices.check_tovr(files, bool(state["tv_opcol"]))
            elif mode == choices.CHANGES:
                files = choices.changes_inputs(state)
                problem = choices.check_changes(files)
            elif mode in (choices.WORK, choices.RSID, choices.RELIEFS, choices.CANCELS,
                          choices.CREWCHECK, choices.SCHED, choices.LATE):
                problem = {choices.WORK: choices.check_work, choices.RSID: choices.check_rsids,
                           choices.RELIEFS: choices.check_reliefs, choices.CREWCHECK: choices.check_crewcheck,
                           choices.SCHED: choices.check_schedule,
                           choices.CANCELS: choices.check_cancels, choices.LATE: choices.check_late}[mode](state)
            elif mode in HSP_SOURCE:
                look = {choices.DELAYS: choices.check_delays, choices.CHECK: choices.check_check,
                        choices.CROWDING: choices.check_crowding,
                        choices.ROBUST: choices.check_robust}[mode]
                problem = look(state, bool(key))
            else:
                problem = choices.check_compare(mode, state["a"], state["b"])
            return problem, files, key
        self.look_first(self.box_texts().values(), check, lambda found: self._start(state, *found))

    def _start(self, state: Dict[str, Any], problem: str, files: Any, key: str) -> None:
        """The run itself, once its checks are done (run): `problem`, `files` and `key` are what they found."""
        mode = state["mode"]
        if problem:
            self.refused(problem)
            return
        folder = self.window_.opts.save_folder(state["output_dir"].strip().strip('"'))     # (blank: the default one)
        if not folder_ready(self, TITLE, folder):
            self.forget_run(run_texts.NOT_RUN)
            return
        from rstools.fsutil import output_folder
        from rstools.naming import output_stem
        out_dir, name, fmt = output_folder(folder), output_stem(state["output_name"]), state["fmt"]
        if mode == choices.S4:
            xml, pdfs, vpt, others = files
            work = self._job_section4(xml, pdfs, vpt, others, out_dir, name, fmt)
        elif mode == choices.DELAYS:
            work = self._job_delays(state, key, out_dir, name)
        elif mode == choices.CHANGES:
            work = self._job_changes(state, files, out_dir, name)
        elif mode == choices.CHECK:
            work = self._job_check(state, key, out_dir, name)
        elif mode == choices.CROWDING:
            work = self._job_crowding(state, key, out_dir, name)
        elif mode == choices.ROBUST:
            work = self._job_robust(state, key, out_dir, name)
        elif mode == choices.WORK:
            work = self._job_work(state, out_dir, name)
        elif mode == choices.RSID:
            work = self._job_rsids(state, out_dir, name)
        elif mode == choices.RELIEFS:
            work = self._job_reliefs(state, out_dir, name)
        elif mode == choices.CANCELS:
            work = self._job_cancels(state, out_dir, name)
        elif mode == choices.CREWCHECK:
            work = self._job_crewcheck(state, out_dir, name)
        elif mode == choices.SCHED:
            work = self._job_schedule(state, out_dir, name)
        elif mode == choices.LATE:
            work = self._job_late(state, out_dir, name)
        elif mode == choices.TOVR:
            work = self._job_tovr(state, files, out_dir, name)
        elif mode == choices.ASSOC:
            work = self._job_associations(files, out_dir, name)
        else:
            work = self._job_compare(mode, state, out_dir, name, fmt)
        self.save_settings()
        self.window_.save_app_settings()
        self._ran = (mode, self.box_texts())       # (for Side by side's button after the run: the files it used)
        self._begin()
        self.start_run(work)

    def _job_section4(self, xml: str, pdfs: List[str], vpt: str, others: List[str], out_dir: str, name: str,
                      fmt: str) -> Callable[[], None]:
        """The Section 4 check's files remembered, and its work for the helper thread."""
        q = self.q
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
                q.put(("s4done", path, lines, summary, nwarn, start, bool(res.clashes or res.nothing())))
            except Exception as exc:          # shown (choices.readable_error)
                q.put(("error", choices.readable_error(exc, readers=False)))
        return work

    def _job_delays(self, state: Dict[str, Any], key: str, out_dir: str, name: str) -> Callable[[], None]:
        """The delay check's XML remembered, and its work for the helper thread."""
        q = self.q
        query = choices.delays_query(state)
        if query.xml and not query.stations:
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
            except Exception as exc:          # shown (choices.readable_error)
                q.put(("error", choices.readable_error(exc)))
        return work

    def _job_changes(self, state: Dict[str, Any], cs: Dict[str, List[str]], out_dir: str,
                     name: str) -> Callable[[], None]:
        """The change summary's files remembered, and its work for the helper thread (the changes for crew after it,
        when asked for)."""
        q = self.q
        for k in ("old", "new"):
            self.window_.add_recent(f"cs_{k}", *cs[k][:1])
        real, for_crew = bool(state["cs_real"]), bool(state.get("cs_crew"))
        put_away = for_crew and bool(state.get("cs_put_away"))
        view = choices.cs_view(state)

        def work() -> None:
            from rstools.changesummary import SummaryError, run as run_summary
            try:
                res = run_summary(cs["old"], cs["new"], out_dir, name, (), (cs["old_tprs"], cs["new_tprs"]),
                                  (cs["old_s4"], cs["new_s4"]), cs["loadings"], cs["reasons"], real,
                                  log=lambda m: q.put(("log", m, None)),
                                  progress=lambda f, m: q.put(("prog", f, m)), view=view, put_away=put_away)
                said, warns = res.summary, choices.plain_warnings(res.warnings)
                if for_crew:
                    from rstools.crewchanges import CrewChangesError, run as run_crew
                    try:
                        got = run_crew(cs["old"], cs["new"], out_dir, log=lambda m: q.put(("log", m, None)),
                                       put_away=put_away)
                        said += f" Crew: {got.summary}"
                    except CrewChangesError as exc:
                        warns.append(f"The changes for crew were not saved: {exc}")
                q.put(("csdone", res.path, said, warns))
            except SummaryError as exc:
                q.put(("error", str(exc)))
            except Exception as exc:          # shown (choices.readable_error)
                q.put(("error", choices.readable_error(exc)))
        return work

    def _job_check(self, state: Dict[str, Any], key: str, out_dir: str, name: str) -> Callable[[], None]:
        """The change check's files remembered, and its work for the helper thread."""
        q = self.q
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
                q.put(("ccdone", res.path, res.summary, res.look))
            except (CheckError, DelayError, HspError) as exc:
                q.put(("stopped",) if q.stopping else ("error", str(exc)))
            except Exception as exc:          # shown (choices.readable_error)
                q.put(("error", choices.readable_error(exc)))
        return work

    def _job_crowding(self, state: Dict[str, Any], key: str, out_dir: str, name: str) -> Callable[[], None]:
        """The crowding check's files remembered, and its work for the helper thread."""
        q = self.q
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
                q.put(("crdone", res.path, res.workbook, res.summary, res.look))
            except (CrowdingError, DelayError, HspError) as exc:
                q.put(("stopped",) if q.stopping else ("error", str(exc)))
            except Exception as exc:          # shown (choices.readable_error)
                q.put(("error", choices.readable_error(exc)))
        return work

    def _job_robust(self, state: Dict[str, Any], key: str, out_dir: str, name: str) -> Callable[[], None]:
        """The robustness check's files remembered, and its work for the helper thread."""
        q = self.q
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
                q.put(("rbdone", res.path, res.workbook, res.summary, res.look))
            except (RobustError, DelayError, HspError) as exc:
                q.put(("stopped",) if q.stopping else ("error", str(exc)))
            except Exception as exc:          # shown (choices.readable_error)
                q.put(("error", choices.readable_error(exc)))
        return work

    def _job_work(self, state: Dict[str, Any], out_dir: str, name: str) -> Callable[[], None]:
        """The work measure's files remembered, and its work for the helper thread."""
        q = self.q
        wk = choices.work_inputs(state)
        for k, paths in wk.items():
            if paths:
                self.window_.add_recent(f"wk_{k}", *paths[:1])
        periods, weights, cutoffs = (state[k] for k in choices.WK_TEXTS)
        rework = bool(state["wk_rework"])

        def work() -> None:
            from rstools.workload import WorkError, run as run_work
            try:
                res = run_work(wk["xml"], out_dir, name, wk["prints"], [periods], weights,
                               log=lambda m: q.put(("log", m, None)),
                               progress=lambda f, m: q.put(("prog", f, m)), rework=rework, cutoffs=cutoffs)
                q.put(("wkdone", res.path, res.summary, choices.plain_warnings(res.warnings)))
            except WorkError as exc:
                q.put(("stopped",) if q.stopping else ("error", str(exc)))
            except Exception as exc:          # shown (choices.readable_error)
                q.put(("error", choices.readable_error(exc)))
        return work

    def _job_rsids(self, state: Dict[str, Any], out_dir: str, name: str) -> Callable[[], None]:
        """The RSID check's files remembered, and its work for the helper thread."""
        q = self.q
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
                q.put(("rsdone", res.path, res.summary, choices.plain_warnings(res.warnings), bool(res.issues)))
            except RsidError as exc:
                q.put(("stopped",) if q.stopping else ("error", str(exc)))
            except Exception as exc:          # shown (choices.readable_error)
                q.put(("error", choices.readable_error(exc)))
        return work

    def _job_crewcheck(self, state: Dict[str, Any], out_dir: str, name: str) -> Callable[[], None]:
        """The crew print check's files remembered, and its work for the helper thread."""
        q = self.q
        get = choices.crewcheck_inputs(state)
        for k, paths in get.items():
            self.window_.add_recent(f"ck_{k}", *paths[:1])

        def work() -> None:
            from rstools.crewcheck import CrewCheckError, run as run_check
            try:
                res = run_check(get["xml"][0], get["prints"], out_dir, name, log=lambda m: q.put(("log", m, None)),
                                progress=lambda f, m: q.put(("prog", f, m)), stop=lambda: q.stopping)
                q.put(("crewdone", res.path, res.summary, choices.plain_warnings(res.warnings)))
            except CrewCheckError as exc:
                q.put(("stopped",) if q.stopping else ("error", str(exc)))
            except Exception as exc:          # shown (choices.readable_error)
                q.put(("error", choices.readable_error(exc)))
        return work

    def _job_schedule(self, state: Dict[str, Any], out_dir: str, name: str) -> Callable[[], None]:
        """The files of the check against Network Rail's timetable remembered, and its work for the helper thread."""
        q = self.q
        get, day, short = choices.schedule_inputs(state), choices.schedule_day(state), bool(state["nr_stp"])
        for k, paths in get.items():
            self.window_.add_recent(f"nr_{k}", *paths[:1])

        def work() -> None:
            from rstools.schedulecheck import ScheduleCheckError, run as run_check
            try:
                res = run_check(get["xml"], out_dir, (get["file"] or [""])[0], day, short, name,
                                log=lambda m: q.put(("log", m, None)), progress=lambda f, m: q.put(("prog", f, m)),
                                stop=lambda: q.stopping)
                q.put(("crewdone", res.path, res.summary, []))
            except ScheduleCheckError as exc:
                q.put(("stopped",) if q.stopping else ("error", str(exc)))
            except Exception as exc:          # shown (choices.readable_error)
                q.put(("error", choices.readable_error(exc)))
        return work

    def _job_reliefs(self, state: Dict[str, Any], out_dir: str, name: str) -> Callable[[], None]:
        """The crew reliefs' first XML remembered, and their work for the helper thread."""
        q = self.q
        get = choices.relief_inputs(state)
        self.window_.add_recent("kr_xml", *get["xmls"][:1])

        def work() -> None:
            from rstools.crewstands import CrewStandsError, run as run_reliefs
            try:
                res = run_reliefs(get["xmls"], out_dir, name, get["weekdays"], get["operators"], get["least"],
                                  log=lambda m: q.put(("log", m, None)),
                                  progress=lambda f, m: q.put(("prog", f, m)))
                q.put(("crewdone", res.path, res.summary, choices.plain_warnings(res.warnings)))
            except CrewStandsError as exc:
                q.put(("stopped",) if q.stopping else ("error", str(exc)))
            except Exception as exc:          # shown (choices.readable_error)
                q.put(("error", choices.readable_error(exc)))
        return work

    def _job_cancels(self, state: Dict[str, Any], out_dir: str, name: str) -> Callable[[], None]:
        """The crew cancellations' work for the helper thread."""
        q = self.q
        dates, days = choices.cancel_dates(state), choices.cancel_days(state)

        def work() -> None:
            from rstools.crewcancels import CrewCancelsError, run as run_cancels
            try:
                res = run_cancels(dates, out_dir, name, days, log=lambda m: q.put(("log", m, None)),
                                  progress=lambda f, m: q.put(("prog", f, m)))
                q.put(("crewdone", res.path, res.summary))
            except CrewCancelsError as exc:
                q.put(("stopped",) if q.stopping else ("error", str(exc)))
            except Exception as exc:          # shown (choices.readable_error)
                q.put(("error", choices.readable_error(exc)))
        return work

    def _job_late(self, state: Dict[str, Any], out_dir: str, name: str) -> Callable[[], None]:
        """The late running report's work for the helper thread."""
        q = self.q
        dates, days = choices.late_dates(state), choices.late_days(state)

        def work() -> None:
            from rstools.livefeed.report import LateRunningError, run as run_late
            try:
                res = run_late(out_dir, name, dates, days, log=lambda m: q.put(("log", m, None)),
                               progress=lambda f, m: q.put(("prog", f, m)))
                q.put(("crewdone", res.path, res.summary))
            except LateRunningError as exc:
                q.put(("stopped",) if q.stopping else ("error", str(exc)))
            except Exception as exc:          # shown (choices.readable_error)
                q.put(("error", choices.readable_error(exc)))
        return work

    def _job_tovr(self, state: Dict[str, Any], files: Dict[str, str], out_dir: str, name: str) -> Callable[[], None]:
        """The changes sheet's files remembered, the review's notes and edits taken while the table is this report's,
        and its work for the helper thread."""
        q = self.q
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
            except Exception as exc:          # shown (choices.readable_error)
                q.put(("error", choices.readable_error(exc)))
        return work

    def _job_associations(self, files: Dict[str, str], out_dir: str, name: str) -> Callable[[], None]:
        """The associations check's files remembered, and its work for the helper thread."""
        q = self.q
        for key, p in files.items():
            self.window_.add_recent(f"as_{key}", p)

        def work() -> None:
            from rstools.associations.engine import run as run_assoc
            try:
                res = run_assoc(files["base"], files["xml"], files["vpt"], out_dir, name,
                                log=lambda m: q.put(("log", m, None)),
                                progress=lambda f, m: q.put(("prog", f, m)))
                q.put(("asdone", res.path, res.summary, res.issues, res.look))
            except Exception as exc:          # shown (choices.readable_error)
                q.put(("error", choices.readable_error(exc)))
        return work

    def _job_compare(self, mode: str, state: Dict[str, Any], out_dir: str, name: str, fmt: str) -> Callable[[], None]:
        """A comparison's files remembered, and its work for the helper thread."""
        q = self.q
        first, second = choices.unique(split_paths(state["a"])), choices.unique(split_paths(state["b"]))
        for key, side in (("a", first), ("b", second)):
            self.window_.add_recent(f"tt_{key}", *side[:1])
        pax = mode == "prints" and state["passenger_only"]
        hl = mode in ("s4docs", "tprs") and state["highlight_pdfs"]
        stations = mode == "tprcheck" and state["tpr_stations"]

        def work() -> None:
            from rstools.timetable.engine import run as run_compare
            try:
                res = run_compare(mode, first, second, out_dir, name, fmt,
                                  progress=lambda f, m: q.put(("prog", f, m)),
                                  log=lambda m: q.put(("log", m, None)),
                                  passenger_only=pax, highlight_pdfs=hl, station_checks=stations)
                q.put(("done", res))
            except Exception as exc:          # shown (choices.readable_error)
                q.put(("error", choices.readable_error(exc)))
        return work

    def _begin(self) -> None:
        self.outputs = []
        self.open_button.clear_files()
        self.begin_run()

    def _title(self) -> str:
        return choices.done_title(self._mode) or finish_title(choices.task_name(self._mode))

    def _finished(self, outputs: List[str], summary: str, look: Sequence[str] = (), check: bool = False) -> None:
        """A run that saved `outputs`, said as every page says it (RunPage.tell: `look` is what needs looking at,
        `check` that the summary itself is)."""
        self.outputs = outputs
        if outputs:
            self.out.name_used()                     # (a typed name is for one run: the hint shows again)
        self.open_button.set_files(outputs)
        self.window_.open_outputs(outputs)
        shown = [os.path.basename(p) for p in outputs[:6]] + ([f"and {len(outputs) - 6} more"] if outputs[6:] else [])
        mode, files = self._ran
        self.tell(self._title(), summary, look, check=check, details="Saved: " + ", ".join(shown) if shown else "",
                  actions=open_actions(outputs, self.window_) + self.window_.browse_action("timing", mode, files))

    def _done(self, res) -> None:
        from rstools.fsutil import excel_warning
        self._finish("done")
        for line in res.lines:
            self.log_line(line)
        summary = "" if res.look and not res.differences else res.summary or choices.compare_summary(res.differences)
        if summary:
            self.log_line(summary, "ok")
        self.log_line(f"Saved: {res.path}", "ok")
        look = list(res.look) + [choices.warnings_note(len(run_texts.to_heed(res.warnings)))]
        long_warn = excel_warning([res.path])
        if long_warn:
            self.log_line("Warning: " + long_warn, "warn")
            look.append(long_warn)
        self._finished([res.path] + list(res.extra), summary, look, res.check)

    def _s4_done(self, path: str, lines: List[str], summary: str, nwarn: int, start, check: bool = False) -> None:
        self._finish("done")
        for line in lines:
            self.log_line(line)
        self.log_line(summary, "warn" if check else "ok")
        self.log_line(f"Saved: {path}", "ok")
        self._finished([path], summary, [choices.section4_unchecked(nwarn)], check)
        self.window_.rules_reminder(start)

    def _as_done(self, path: str, summary: str, issues: int, nothing: str = "") -> None:
        self._finish("done")
        self.log_line(summary, "ok")              # (the check's own log already said where it saved)
        self._finished([path], summary, [nothing], check=bool(issues))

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
            except Exception as exc:          # shown (choices.readable_error); no sheet was asked for yet
                q.put(("tvfailed", choices.readable_error(exc)))
        self._ran = (choices.TOVR, self.box_texts())
        self._begin()
        self.start_run(work)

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
        self._finished([path], summary, [choices.warnings_note(nwarn)])

    def _report_done(self, path: str, summary: str, warnings: Union[str, Sequence[str]] = (),
                 check: bool = False) -> None:
        self._finish("done")
        look = [warnings] if isinstance(warnings, str) else list(warnings)
        self.log_line(summary, "ok")
        for w in look:
            if w and not self.log.has(warned(w)):         # (a run may have logged it as it went)
                self.log_line(warned(w), None if informs(w) else "warn")
        if len(look) > 3:                         # (each is in the log: the bar keeps to the first)
            look = look[:1] + [choices.warnings_note(len(look))]
        self.log_line("Saved: " + path)
        self._finished([path], summary, look, check)

    def _cr_done(self, path: str, workbook: str, summary: str, look: Sequence[str] = ()) -> None:
        """The crowding or robustness check's Word report (opened by Open) and its workbook."""
        self._finish("done")
        self.log_line(summary, "ok")
        for saved in (path, workbook):
            self.log_line("Saved: " + saved)
        self._finished([path, workbook], summary, look)

    def _stopped(self, saved: Sequence[str] = ()) -> None:
        self.stopped_run(saved)
        if saved:                                 # (the stop came after the run had saved these)
            self.out.name_used()

    def _failed(self, text: str, title: str = "") -> None:
        self._finish("failed")
        self.log_line("Error: " + text, "error")
        title = title or choices.failed_title(self._mode)
        self.window_.notify_done(title, (text.splitlines() or ["Failed"])[0], False)
        self.action_bar.result.fail(title, text)

    def close_page(self) -> None:
        if self.running:
            self.q.stop()
        self.save_settings()
