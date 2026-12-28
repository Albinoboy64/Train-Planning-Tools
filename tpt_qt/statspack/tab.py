"""The Stats Pack page: its header (with the task), the Input card (the task's files, then the capacity report's
optional GTR loadings and PTAC archive), the Options card, the Output card (OutputCard), the days, operators and
fleets in the right column, and the action bar at its foot. Every rule is the shared one (rstools.statspack.choices)
and every run is engine.run_task, as in the command line, so the files it makes are the same. Its choices are kept
in statspack.json in the settings folder."""
from __future__ import annotations

import os
from collections import Counter
from typing import Any, Dict, List, Optional, Sequence, Tuple

from PySide6.QtCore import QEvent, Qt, QTimer
from PySide6.QtWidgets import (QButtonGroup, QCheckBox, QComboBox, QDoubleSpinBox, QGridLayout, QHBoxLayout, QLabel,
                               QLineEdit, QPushButton, QRadioButton, QVBoxLayout, QWidget)

from rstools.run_texts import informs, warned
from rstools import run_texts
from rstools.cancel import Cancelled
from rstools.fsutil import split_paths
from rstools.naming import plural
from rstools.statspack import choices
from tpt_qt import APP_TITLE, theme, workers
from tpt_qt.runpage import RunPage
from tpt_qt.widgets import ActionBar, OpenButton, card as _card, note as _small, page_header
from tpt_qt.widgets import (DayPicker, FileBox, Form, LabelColumn, LogView, MoreOptions, OutputCard, Pills, RunBar,
                            StatusLine)
from tpt_qt.widgets import TaskBox, TwoColumns, enter_runs, finish_title, first_lower, folder_ready, form_label_text
from tpt_qt.widgets import QWIDGETSIZE_MAX, open_actions, open_files, open_many, plain_label, remote, set_enabled
from tpt_qt.widgets import LABEL_MOST, set_warn, settings_link, subheading, wrap_ticks
from rstools.filetypes import dialog_filter

TITLE = f"{APP_TITLE} - Stats Pack"
FILTERS = {kind: dialog_filter(kind) for kind in choices.EXT}          # (rstools.filetypes)
ABOUT = ("Create stats packs, mileage, unit and capacity reports and timetable summaries from Attune XMLs and TRENT "
         "unit prints.")
ONE_COLUMN = 760                                      # px: the cards' width when the right column is empty
INDENT = 26                                           # px: choices that belong to the tick above them


def _if_on(on: bool, fn) -> None:
    """A radio button's or tick's slot that acts only when it is turned on."""
    if on:
        fn()


def _narrow(box: QComboBox, chars: int = 16) -> None:
    """A drop-down as wide as its column, not as its longest entry (a service group's routes run long): the
    capacity task's cards then stay side by side on an ordinary screen."""
    box.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
    box.setMinimumContentsLength(chars)


def _row(*widgets, indent: int = 0, stretch: bool = True) -> QHBoxLayout:
    """Controls side by side on one line (a word between boxes is a plain label), the rest of the line empty."""
    lay = QHBoxLayout()
    lay.setContentsMargins(indent, 0, 0, 0)
    for w in widgets:
        lay.addWidget(QLabel(w) if isinstance(w, str) else w)
    if stretch:
        lay.addStretch(1)
    return lay


def _version() -> str:
    try:
        from cwn_compare import __version__
        return __version__
    except Exception:
        return ""


class StatsTab(RunPage, QWidget):
    def __init__(self, window) -> None:
        super().__init__()
        self.window_ = window
        self.setAccessibleName("Stats Pack")
        self.running = False
        self.outputs: List[str] = []
        self.fleet_boxes: Dict[str, QCheckBox] = {}
        self.fleet_info: Dict[str, Tuple[str, bool]] = {}
        self._fleet_key: Optional[tuple] = None
        self._found: Optional[Counter] = None
        self.print_days = None
        self.xml_days = None
        self.train_days = None                # the days the XML's trains run (a timetable summary's days)
        self._prints: list = []
        self._headcode_groups: list = []
        self._places: list = []                     # (each XML's places, to check a typed station before the run)
        self._stations: list = []
        self._groups: list = []
        self._saved_fleets: Dict[str, bool] = {}
        self._reading: set = set()            # the kinds of input being read in the background ('trent', 'xml')
        self._run_when_read = False           # Run pressed while the TRENT print was still being read
        self._said_error: Dict[str, str] = {}  # the last reading error logged for each kind (logged once)
        self._last_dir = ""
        self._run_mode = "create"             # the task of the run going (or last run)
        self._ran: Dict[str, str] = {}        # its files (box_texts), for Side by side's button after it
        self._missing_days: List[str] = []    # ticked days the run's files do not have (said after the run)
        self._own_days: Optional[List[str]] = None  # the planner's days while the sample files' days are ticked
        self._tokens: Counter = Counter()
        self._started = 0.0
        self.q = workers.SignalQueue()
        self.dispatcher = workers.Dispatcher(self.q, {
            "prog": self._progress, "log": self.log_line, "inputs": self._inputs_in, "missing_days": self._missing,
            "done": self._done, "stopped": self._stopped, "error": self._failed, "listed": self._take_found}, self)
        self._timers: Dict[str, QTimer] = {}
        self._timer_fns: Dict[str, Any] = {}
        self._mode = "create"
        self._quiet = True                   # (while being built and filled: no reading, no hints)
        self._build()
        self._apply(self._load_settings())
        self._mode_changed()

    # ================================================================================================ layout
    def _build(self) -> None:
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        self.task_box = TaskBox(choices.TASK_GROUPS, tips=choices.TASK_TIPS)
        self.task_box.activated.connect(lambda _i: self._task_picked())
        outer.addWidget(page_header("Stats Pack", ABOUT, self.task_box, self))
        from tpt_qt.ttline import TimetableLine, padded
        self.timetable_line = TimetableLine(self.window_, "stats", self.mode, self.box_texts, self.fill_boxes)
        outer.addWidget(padded(self.timetable_line))
        self.page_scroll = TwoColumns(self)
        outer.addWidget(self.page_scroll, 1)
        self.labels = LabelColumn()                   # (one label column for every card's form)
        left, right = self.page_scroll.left, self.page_scroll.right
        self._build_input(left)
        self._build_options(left)
        self._build_output(left)
        left.addStretch(1)
        self._build_selection(right)
        right.addStretch(1)
        outer.addWidget(self._build_run())
        enter_runs(self.run, *self.boxes.values(), *self.extra_boxes.values(), self.out.folder, self.out.name)
        self.file_keys(self.out.folder)
        self._even_buttons()

    def _even_buttons(self) -> None:
        """Browse... and Add... the same width, so every box on the page ends on one line too (a theme with wider
        button edges made the two differ)."""
        buttons = [b.browse for b in (*self.boxes.values(), *self.extra_boxes.values(), self.out.folder)]
        for b in buttons:
            b.setMinimumWidth(0)
        wide = max(b.sizeHint().width() for b in buttons)
        for b in buttons:
            b.setMinimumWidth(wide)

    def _build_input(self, left: QVBoxLayout) -> None:
        self.in_card = _card("Input")
        self.in_form = Form(self.in_card, self.labels)
        self.boxes: Dict[str, FileBox] = {}
        for key in choices.BOXES:
            kind = choices.kind_of(key)
            multi = kind == "trent"

            def choose(parent, k=key, many=multi):          # the dialog named after the box as the task shows it
                title = f"Choose the {first_lower(self._box_name(k))}"
                return (open_many if many else open_files)(title, FILTERS[choices.kind_of(k)])(parent)
            box = FileBox(choices.box_label(key), self._recent(kind), choose, multi=multi)
            box.changed.connect(lambda _t, k=key: self._file_changed(k))
            box.dropped.connect(lambda paths, k=key: self.take_files(paths, k))
            self.in_form.add_row(choices.box_label(key), box, key=key)
            self.boxes[key] = box
        # the capacity report's optional files (the PTAC archive is the unit reports' Diagrams run too)
        self.extra_boxes: Dict[str, FileBox] = {}
        self.extra_notes: Dict[str, QLabel] = {}
        titles = {"loadings": "Choose the GTR passenger loading files", "consists": "Choose the PTAC archive files"}
        tips = {"loadings": choices.LOADINGS_NOTE, "consists": choices.CONSISTS_NOTE}
        for key in choices.EXTRAS:
            box = FileBox(choices.EXTRA_LABELS[key], self._recent(key), open_many(titles[key], FILTERS[key]),
                          multi=True)
            box.dropped.connect(lambda paths, k=key: self.take_files(paths, k))
            self.in_form.add_row(choices.EXTRA_LABELS[key], box, optional=True, key=key)
            self.extra_notes[key] = self.in_form.add_note(tips[key])
            self.extra_boxes[key] = box
        self.loadings, self.consists = self.extra_boxes["loadings"], self.extra_boxes["consists"]
        left.addWidget(self.in_card)

    def _folder_dropped(self, paths: List[str]) -> None:
        """A folder dropped on Save to folder (or a file: its folder)."""
        if paths:
            self.out.folder.set_text(paths[0] if os.path.isdir(paths[0]) else os.path.dirname(paths[0]))

    def _box_name(self, key: str) -> str:
        """A file box's name as the task shown labels it ('Original stats pack'), for its dialog and screen reader."""
        return plain_label(self.in_form.label(key).text() or choices.box_label(key))

    def _build_options(self, left: QVBoxLayout) -> None:
        self.opt_card = _card("Options", "v")
        lay = self.opt_card.lay                                                       # type: ignore[attr-defined]
        # unit reports
        self.units_box = QWidget()
        ul = QVBoxLayout(self.units_box)
        ul.setContentsMargins(0, 0, 0, 0)
        ul.addWidget(subheading("Reports"))
        self.unit_grid = ticks = QGridLayout()
        ticks.setContentsMargins(0, 0, 0, 0)
        self.unit_ticks: Dict[str, QCheckBox] = {}
        for i, (key, text) in enumerate(choices.UNIT_REPORT_CHOICES):
            tick = QCheckBox(text)
            self.unit_ticks[key] = tick
            ticks.addWidget(tick, i // 3, i % 3)
        ran_tick = QCheckBox(choices.UNIT_REPORTS["ran"])
        ran_tick.setToolTip(choices.RAN_TIP)
        ran_tick.toggled.connect(lambda _on: self._consists_usable())
        self.unit_ticks["ran"] = ran_tick
        ticks.addWidget(ran_tick, 1, 2)
        allow_tick = QCheckBox(choices.UNIT_REPORTS["allowances"])
        allow_tick.setToolTip(choices.ALLOWANCES_TIP)
        self.unit_ticks["allowances"] = allow_tick
        ticks.addWidget(allow_tick, 2, 0)
        prep_tick = QCheckBox(choices.UNIT_REPORTS["prep"])
        prep_tick.setToolTip(choices.PREP_TIP)
        self.unit_ticks["prep"] = prep_tick
        ticks.addWidget(prep_tick, 2, 1)
        ul.addLayout(ticks)
        ul.addWidget(subheading("Period"))
        self.unit_period_group = QButtonGroup(self)
        self.unit_periods: Dict[str, QRadioButton] = {}
        for key, text in choices.UNIT_PERIODS:
            b = QRadioButton(text)
            self.unit_period_group.addButton(b)
            self.unit_periods[key] = b
            b.toggled.connect(lambda _on: self._unit_period_changed())
            ul.addWidget(b)
        self.wash_carry = QCheckBox(choices.WASH_CARRY)
        self.wash_carry.setToolTip(choices.WASH_CARRY_TIP)
        self.more_units = MoreOptions(lambda: self.wash_carry.isChecked() or self.depot_acts.isChecked()
                                      or self.possible.currentIndex() > 0)
        self.more_units.lay.addWidget(self.wash_carry)
        self.depot_acts = QCheckBox(choices.DEPOT_ACTS)
        self.depot_acts.setToolTip(choices.DEPOT_ACTS_TIP)
        self.more_units.lay.addWidget(self.depot_acts)
        self.possible_label = QLabel(form_label_text("Show where a wash, CET or fuel could be added"))
        self.possible = QComboBox()
        self.possible.setAccessibleName("Show where a wash, CET or fuel could be added")
        for key, text in choices.UNIT_POSSIBLE:
            self.possible.addItem(text, key)
        self.possible.setToolTip(choices.POSSIBLE_TIP)
        self.possible_label.setBuddy(self.possible)
        self.more_units.lay.addLayout(_row(self.possible_label, self.possible))
        self.more_units.members = [self.wash_carry]
        ul.addWidget(self.more_units)
        lay.addWidget(self.units_box)
        # capacity report
        self.seats_box = QWidget()
        self._build_seats(self.seats_box)
        lay.addWidget(self.seats_box)
        # mileage
        self.mileage_box = QWidget()
        self._build_mileage(self.mileage_box)
        lay.addWidget(self.mileage_box)
        left.addWidget(self.opt_card)

    def _build_mileage(self, holder: QWidget) -> None:
        ml = QGridLayout(holder)
        ml.setContentsMargins(0, 0, 0, 0)
        ml.addWidget(subheading("Add up the mileage tabs over"), 0, 0, 1, 2)
        self.mileage_group = QButtonGroup(self)
        self.mileage_kinds: Dict[str, QRadioButton] = {}
        for r, (key, text) in enumerate(choices.MILEAGE_PERIODS, start=1):
            b = QRadioButton(text)
            b.toggled.connect(lambda on: _if_on(on, self._update_name_hint))
            self.mileage_group.addButton(b)
            self.mileage_kinds[key] = b
            ml.addWidget(b, r, 0)
        self.month = QComboBox()
        self.month.setEditable(True)
        self.month.setAccessibleName("Month")
        self.month.setToolTip(choices.MONTH_TIP)
        self.rail_period = QComboBox()
        self.rail_period.setEditable(True)
        self.rail_period.setAccessibleName("Rail period")
        self.rail_period.setToolTip(choices.RAIL_TIP)
        for r, box in ((2, self.month), (3, self.rail_period)):
            _narrow(box)
            ml.addLayout(_row(box), r, 1)
        self.date_from, self.date_to = QLineEdit(), QLineEdit()
        for line, name in ((self.date_from, "First date"), (self.date_to, "Last date")):
            line.setAccessibleName(name)
            line.setToolTip(choices.DATES_TIP)
            line.setPlaceholderText("dd/mm/yyyy")
            line.setFixedWidth(line.fontMetrics().horizontalAdvance("00/00/00000") + 24)
        ml.addLayout(_row(self.date_from, "to", self.date_to), 4, 1)
        self.month.editTextChanged.connect(lambda _t: self._period_typed("month"))
        self.rail_period.editTextChanged.connect(lambda _t: self._period_typed("rail_period"))
        self.date_from.textEdited.connect(lambda _t: self._period_typed("custom"))
        self.date_to.textEdited.connect(lambda _t: self._period_typed("custom"))
        ml.addWidget(_small(choices.MILEAGE_NOTE), 5, 0, 1, 2)
        ml.setColumnStretch(1, 1)

    def _build_seats(self, holder: QWidget) -> None:
        """The capacity report's choices, in one column narrow enough for the cards to stay side by side: what is
        counted (a service group, a corridor and its direction, or station to station), then what is shown, the days'
        totals and the time window."""
        from rstools.statspack.seats import DIRECTIONS, JOURNEY
        grid = QGridLayout(holder)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.addWidget(subheading("Trains counted"), 0, 0, 1, 2)
        self.seat_kind_group = QButtonGroup(self)
        self.seat_kinds: Dict[str, QRadioButton] = {}
        self.seat_groups: Dict[str, QComboBox] = {}
        for r, kind in ((1, "Service group"), (3, "Corridor")):
            b = QRadioButton(choices.SEAT_KIND_LABELS[kind])
            b.toggled.connect(lambda on: _if_on(on, self._seat_kind_changed))
            self.seat_kind_group.addButton(b)
            self.seat_kinds[kind] = b
            box = QComboBox()
            box.setEditable(True)
            box.setAccessibleName(choices.SEAT_KIND_LABELS[kind])
            box.activated.connect(lambda _i, k=kind: self.seat_kinds[k].setChecked(True))
            box.editTextChanged.connect(lambda _t, k=kind: self._seat_group_typed(k))
            grid.addWidget(b, r, 0)
            grid.addWidget(box, r, 1)
            self.seat_groups[kind] = box
        self.group_note = _small(choices.GROUP_NOTE)
        grid.addWidget(self.group_note, 2, 1)
        self.corridor_dirs = QWidget()                 # the corridor's two directions or both, one under the other
        cdl = QVBoxLayout(self.corridor_dirs)
        cdl.setContentsMargins(0, 0, 0, 0)
        cdl.setSpacing(2)
        self.corridor_dir_group = QButtonGroup(self)
        self.corridor_dir_buttons: Dict[str, QRadioButton] = {}
        for k in choices.CORRIDOR_DIRS:
            b = QRadioButton(k)
            # a direction picked ticks Corridor; one shown from the settings (quiet) leaves the saved kind alone
            b.toggled.connect(lambda on: _if_on(on and not self._quiet,
                                                lambda: self.seat_kinds["Corridor"].setChecked(True)))
            self.corridor_dir_group.addButton(b)
            self.corridor_dir_buttons[k] = b
            cdl.addWidget(b)
        grid.addWidget(self.corridor_dirs, 4, 1)
        self.corridors_link = settings_link("Corridors...", "Corridors", self.window_)
        grid.addLayout(_row(self.corridors_link), 5, 1)
        b = QRadioButton(choices.SEAT_KIND_LABELS[JOURNEY])
        b.toggled.connect(lambda on: _if_on(on, self._seat_kind_changed))
        self.seat_kind_group.addButton(b)
        self.seat_kinds[JOURNEY] = b
        grid.addWidget(b, 6, 0)
        self.journey: List[QComboBox] = []
        for name in ("First station", "Second station"):
            box = QComboBox()
            box.setEditable(True)
            box.setAccessibleName(name)
            box.editTextChanged.connect(lambda _t: self._journey_typed())
            self.journey.append(box)
        jl = QHBoxLayout()
        jl.setContentsMargins(0, 0, 0, 0)
        jl.addWidget(self.journey[0], 1)
        jl.addWidget(QLabel("to"))
        jl.addWidget(self.journey[1], 1)
        grid.addLayout(jl, 6, 1)
        self.more_seats = MoreOptions(lambda: not (self.seating.isChecked() and self.standing.isChecked()
                                                   and self.seat_week.isChecked()))
        show = QLabel(form_label_text("Show"))
        self.seating, self.standing = QCheckBox("Seating capacity"), QCheckBox("Standing room")
        self.more_seats.lay.addLayout(_row(show, self.seating, self.standing))
        self.more_seats.members = [self.seating]
        self.seat_week_group = QButtonGroup(self)
        self.seat_week = QRadioButton("Whole week (days, total, average)")
        self.seat_each = QRadioButton("Each day separately")
        for b in (self.seat_week, self.seat_each):
            self.seat_week_group.addButton(b)
        self.more_seats.lay.addLayout(_row(self.seat_week, self.seat_each))
        grid.addWidget(self.more_seats, 13, 0, 1, 2)
        self.seat_window = QCheckBox("Only trains between")
        self.seat_window.toggled.connect(lambda _on: self._seat_window_changed())
        self.seat_from, self.seat_to = QLineEdit(), QLineEdit()
        for line, name in ((self.seat_from, "From time"), (self.seat_to, "To time")):
            line.setAccessibleName(name)
            line.setFixedWidth(line.fontMetrics().horizontalAdvance("00:000") + 24)
            line.textEdited.connect(lambda _t: self._update_name_hint())
        grid.addLayout(_row(self.seat_window, self.seat_from, "and", self.seat_to), 10, 0, 1, 2)
        self.seat_at = QWidget()                       # the station of the time window, and which way the trains go
        al = QVBoxLayout(self.seat_at)
        al.setContentsMargins(0, 0, 0, 0)
        al.setSpacing(4)
        self.seat_dir_group = QButtonGroup(self)
        self.seat_dirs: Dict[str, QRadioButton] = {}
        for k in ("arriving", "departing", "both"):
            b = QRadioButton(DIRECTIONS[k])
            self.seat_dir_group.addButton(b)
            self.seat_dirs[k] = b
        al.addLayout(_row(*self.seat_dirs.values(), indent=INDENT))
        self.seat_station = QComboBox()
        self.seat_station.setEditable(True)
        self.seat_station.setAccessibleName("Station for the time window")
        at = QLabel("at")
        al.addLayout(_row(at, self.seat_station, indent=INDENT))
        grid.addWidget(self.seat_at, 11, 0, 1, 2)
        for box in (*self.seat_groups.values(), self.seat_station):
            _narrow(box)
        for box in self.journey:
            _narrow(box, 10)
        self.seat_at_note = _small(choices.JOURNEY_NOTE)
        self.seat_at_note.setContentsMargins(INDENT, 0, 0, 0)
        grid.addWidget(self.seat_at_note, 12, 0, 1, 2)
        grid.setColumnStretch(1, 1)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self.refont()

    def refont(self) -> None:
        """The labels, choices and the reports' ticks fitted to the page's width (a change of its size or of the
        text's)."""
        beside = [*self.outputs_shown.values(), *self.cmp_ticks.values()]
        wrap_ticks(beside, QWIDGETSIZE_MAX)
        across = self.width() - self.page_scroll.verticalScrollBar().sizeHint().width()
        inside = across - 2 * (theme.PAGE_PAD + theme.CARD_PAD) - 3 * theme.GAP
        self.labels.fit(LABEL_MOST, inside, max(b.sizeHint().width() for b in beside) + theme.GAP)
        wrap_ticks(beside, inside - self.labels.width - theme.GAP)
        ticks = list(self.unit_ticks.values())
        each = max(t.sizeHint().width() for t in ticks) + theme.GAP
        columns = max(1, min(3, inside // each))
        for i, tick in enumerate(ticks):
            at = self.unit_grid.itemAtPosition(i // columns, i % columns)
            if at is None or at.widget() is not tick:
                self.unit_grid.removeWidget(tick)
                self.unit_grid.addWidget(tick, i // columns, i % columns)

    def _build_output(self, left: QVBoxLayout) -> None:
        from rstools.statspack.labels import OUTPUTS
        self.out = OutputCard(recent=self._recent("stats_out"), formats=choices.FORMATS, column=self.labels,
                              window=self.window_)            # (blank folder: Settings > General's)
        self.out_card, self.out_name = self.out, self.out.name
        fmt = self.out.formats
        assert fmt is not None
        self.fmt: Pills = fmt
        self.out.folder.dropped.connect(self._folder_dropped)
        self.fmt.toggled.connect(lambda: self.out.note.setText(choices.fmt_hint(self.fmt.value())))
        # a stats pack's workbooks, and what a comparison shows
        self.layout_box = QWidget()
        ll = QVBoxLayout(self.layout_box)
        ll.setContentsMargins(0, 0, 0, 0)
        ll.setSpacing(4)
        self.output_group = QButtonGroup(self)
        self.outputs_shown: Dict[str, QRadioButton] = {}
        for key, text in OUTPUTS.items():
            b = QRadioButton(text)
            b.setToolTip(choices.ONE_DAY_TIP)
            self.output_group.addButton(b)
            self.outputs_shown[key] = b
            ll.addWidget(b)
        self._top_label(self.out.form.add_row("Workbook", self.layout_box, key="layout"))
        self.out.form.label("layout").setToolTip(choices.ONE_DAY_TIP)
        self.cmp_box = QWidget()
        cl = QVBoxLayout(self.cmp_box)
        cl.setContentsMargins(0, 0, 0, 0)
        cl.setSpacing(4)
        self.cmp_ticks: Dict[str, QCheckBox] = {}
        for key, text in choices.COMPARE_CHOICES:
            tick = QCheckBox(text)
            self.cmp_ticks[key] = tick
            cl.addWidget(tick)
        self.flag_on = QCheckBox("Flag mileage increases over")
        self.flag_miles = QDoubleSpinBox()
        self.flag_miles.setRange(0.5, 9999)
        self.flag_miles.setSingleStep(5)
        self.flag_miles.setDecimals(1)
        self.flag_miles.setAccessibleName("Miles")
        self.flag_on.toggled.connect(lambda on: set_enabled(self.flag_miles, on, "Tick Flag mileage increases "
                                                                                    "over to use it."))
        cl.addLayout(_row(self.flag_on, self.flag_miles, "miles"))
        self._top_label(self.out.form.add_row("Comparison", self.cmp_box, key="compare"))
        left.addWidget(self.out)

    def _top_label(self, label: QLabel) -> None:
        """A form label beside a list of choices: level with the first one, not the middle of the list."""
        self.out.form.grid.setAlignment(label, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)
        label.setContentsMargins(0, 3, 0, 0)

    def _build_selection(self, right: QVBoxLayout) -> None:
        self.sel_card = _card("Days, operators and fleets", "v")
        lay = self.sel_card.lay                                                       # type: ignore[attr-defined]
        lay.addWidget(subheading("Diagram days"))
        self.day_picker = DayPicker("Diagram day")
        self.day_picker.toggled.connect(self._days_changed)
        self.days, self.day_note = self.day_picker.days, self.day_picker.note
        lay.addWidget(self.day_picker)
        lay.addWidget(subheading("Operators and fleets"))
        self.fleet_edit = QPushButton("Choose fleets")       # (the unit and capacity reports: folded to one line)
        self.fleet_edit.setCheckable(True)
        self.fleet_edit.setProperty("role", "quiet")
        self.fleet_edit.setAutoDefault(False)
        self.fleet_edit.setToolTip("Show or hide the operators and fleets to leave out of the report.")
        self.fleet_edit.toggled.connect(lambda _on: self._fold_fleets())
        self.fleet_line = _small("")
        self.fleet_line.setAccessibleName("Fleets chosen")
        self.fleet_row = QWidget()
        fold = QHBoxLayout(self.fleet_row)
        fold.setContentsMargins(0, 0, 0, 0)
        fold.addWidget(self.fleet_line, 1)
        fold.addWidget(self.fleet_edit)
        lay.addWidget(self.fleet_row)
        self.fleet_holder = QWidget()
        self.fleet_grid = QGridLayout(self.fleet_holder)
        self.fleet_grid.setContentsMargins(0, 0, 0, 0)
        self.fleet_holder.setToolTip(choices.FLEET_TIP)
        lay.addWidget(self.fleet_holder)
        self.op_ticks: Dict[str, QCheckBox] = {}
        self.fleet_bar = QWidget()
        bar = QHBoxLayout(self.fleet_bar)
        bar.setContentsMargins(0, 0, 0, 0)
        bar.setSpacing(2)
        for text, name, slot in (("All fleets", "Tick every fleet", lambda: self._set_fleets(True)),
                                 ("None", "Untick every fleet", lambda: self._set_fleets(False))):
            b = QPushButton(text)
            b.setAccessibleName(name)
            b.setProperty("role", "quiet")
            b.setAutoDefault(False)
            b.clicked.connect(slot)
            bar.addWidget(b)
            if text == "All fleets":
                self.all_fleets = b
        self.fleet_link = settings_link("Fleet data...", "Fleet data", self.window_)
        bar.addWidget(self.fleet_link)
        bar.addStretch(1)
        lay.addWidget(self.fleet_bar)
        self.fleet_note = _small("")
        lay.addWidget(self.fleet_note)
        right.addWidget(self.sel_card)

    def _build_run(self) -> ActionBar:
        """The action bar: run, Stop, progress, the status line, the Open button and the run's details."""
        self.run_bar = RunBar(choices.MODES["create"][1])
        self.run_bar.stop.clicked.connect(self.stop_run)
        self.run_bar.stop.setToolTip(choices.STOP_TIP)
        self.status = StatusLine(run_texts.READY)
        self.status.setAccessibleName("Status")
        self.log = LogView(self.window_.colours())
        self.open_button = OpenButton(self.window_)     # (its menu holds 'Open outputs when finished' too)
        self.action_bar = ActionBar(self.run_bar, self.status, self.log, [self.open_button], self)
        # (after the action bar's own: the click hides the last result first, then a check's words can show)
        self.run_bar.run.clicked.connect(self.run)
        return self.action_bar

    def _recent(self, kind: str):
        def get() -> List[str]:          # (network files are looked at on a helper thread: widgets.present_now)
            return self.window_.recent_files(kind, choices.EXT.get(kind, ()))
        return get

    # ================================================================================================ state
    def mode(self) -> str:
        return self._mode

    def set_mode(self, mode: str) -> None:
        if mode in choices.MODES and mode != getattr(self, "_mode", None):
            self._mode = mode
            self._mode_changed()

    def box_texts(self) -> Dict[str, str]:
        """The file boxes by key (choices.BOXES), for Side by side's button after a run."""
        return {k: b.text() for k, b in self.boxes.items()}

    def fill_boxes(self, files: Dict[str, str]) -> None:
        """Files put in the boxes by key (choices.BOXES), as Side by side's 'Make the report...' gives them; the last
        run's result goes (it was another run's). With the sample files, only the days they have are ticked."""
        from rstools import samplefill
        self.forget_run()
        if samplefill.any_sample(list(files.values())) and self._own_days is None:
            self._own_days = self.days.chosen()
            self.days.set_chosen(samplefill.STATS_DAYS)
            self._days_changed()
        for key, text in files.items():
            if key in self.boxes:
                self.boxes[key].set_text(text)

    def _state(self) -> Dict[str, Any]:
        """The tab's choices as the shared rules take them (rstools.statspack.choices)."""
        from rstools.statspack.seats import JOURNEY
        kind = next((k for k, b in self.seat_kinds.items() if b.isChecked()), "Service group")
        return {"mode": self._mode, "files": {k: b.text() for k, b in self.boxes.items()},
                "output": next((k for k, b in self.outputs_shown.items() if b.isChecked()), "totals_days"),
                "fmt": self.fmt.value() or "xlsx", "output_dir": self.out.folder_text(),
                "output_name": self.out_name.text(), "last_dir": self._last_dir,
                "days": [int(k) for k in self.days.chosen()],
                "operators": {op: t.isChecked() for op, t in self.op_ticks.items()} or
                             {op: True for op in choices.OPERATORS},
                "fleets": dict(self._saved_fleets),
                "compare": {k: t.isChecked() for k, t in self.cmp_ticks.items()}, "flag_on": self.flag_on.isChecked(),
                "flag_miles": f"{self.flag_miles.value():g}",
                "unit_reports": {k: t.isChecked() for k, t in self.unit_ticks.items()},
                "unit_period": next((k for k, b in self.unit_periods.items() if b.isChecked()), "week"),
                "unit_possible": self.possible.currentData() or "every", "wash_carry": self.wash_carry.isChecked(),
                "depot_acts": self.depot_acts.isChecked(),
                "seats": {"kind": kind if kind in choices.SEAT_KINDS else JOURNEY,
                          "groups": {k: b.currentText() for k, b in self.seat_groups.items()},
                          "corridor_dir": next((k for k, b in self.corridor_dir_buttons.items() if b.isChecked()),
                                               "both"),
                          "journey": [b.currentText() for b in self.journey], "week": self.seat_week.isChecked(),
                          "window": self.seat_window.isChecked(), "from": self.seat_from.text(),
                          "to": self.seat_to.text(), "station": self.seat_station.currentText(),
                          "direction": next((k for k, b in self.seat_dirs.items() if b.isChecked()), "arriving"),
                          "seating": self.seating.isChecked(), "standing": self.standing.isChecked(),
                          "loadings": split_paths(self.loadings.text()),
                          "consists": split_paths(self.consists.text())},
                "mileage": {"kind": next((k for k, b in self.mileage_kinds.items() if b.isChecked()), "timetable"),
                            "month": self.month.currentText(), "rail": self.rail_period.currentText(),
                            "from": self.date_from.text(),
                            "to": self.date_to.text()}}

    def _apply(self, st: Dict[str, Any]) -> None:
        """Show a complete state (choices.normalise gives one)."""
        self._quiet = True
        self._own_days = None
        try:
            self._mode = st["mode"]
            for k, box in self.boxes.items():
                box.set_text(st["files"].get(k, ""))
            self.outputs_shown[st["output"]].setChecked(True)
            self.fmt.set_chosen([st["fmt"]])
            self.out.note.setText(choices.fmt_hint(st["fmt"]))
            self.out.folder.set_text(st["output_dir"])
            self.out_name.setText(st["output_name"])
            self._last_dir = st["last_dir"]
            self.days.set_chosen([str(d) for d in st["days"]])
            self._operators = dict(st["operators"])
            for op, tick in self.op_ticks.items():
                tick.setChecked(bool(self._operators.get(op, True)))
            self._saved_fleets = dict(st["fleets"])
            for k, tick in self.cmp_ticks.items():
                tick.setChecked(bool(st["compare"].get(k)))
            self.flag_on.setChecked(bool(st["flag_on"]))
            set_enabled(self.flag_miles, bool(st["flag_on"]), "Tick Flag mileage increases over to use it.")
            try:
                self.flag_miles.setValue(float(st["flag_miles"]))
            except (TypeError, ValueError):
                self.flag_miles.setValue(10.0)
            for k, tick in self.unit_ticks.items():
                tick.setChecked(bool(st["unit_reports"].get(k, k != "ran")))
            self.unit_periods[st["unit_period"]].setChecked(True)
            self.possible.setCurrentIndex(max(0, self.possible.findData(st["unit_possible"])))
            self.wash_carry.setChecked(bool(st["wash_carry"]))
            self.depot_acts.setChecked(bool(st["depot_acts"]))
            seats = st["seats"]
            self.seat_kinds[seats["kind"]].setChecked(True)
            for k, combo in self.seat_groups.items():
                name = seats["groups"].get(k, "")
                combo.setEditText(choices.corridor_name(self._groups, name) if k == "Corridor" else name)
            self.corridor_dir_buttons.get(seats["corridor_dir"], self.corridor_dir_buttons["both"]).setChecked(True)
            for combo, text in zip(self.journey, seats["journey"]):
                combo.setEditText(text)
            (self.seat_week if seats["week"] else self.seat_each).setChecked(True)
            self.seat_window.setChecked(bool(seats["window"]))
            self.seat_from.setText(seats["from"])
            self.seat_to.setText(seats["to"])
            self.seat_station.setEditText(seats["station"])
            self.seat_dirs.get(seats["direction"], self.seat_dirs["arriving"]).setChecked(True)
            self.seating.setChecked(bool(seats["seating"]))
            self.standing.setChecked(bool(seats["standing"]))
            self.loadings.set_text("; ".join(seats.get("loadings") or []))
            self.consists.set_text("; ".join(seats.get("consists") or []))
            mileage = st["mileage"]
            self.month.setEditText(mileage["month"])
            self.rail_period.setEditText(mileage.get("rail", ""))
            self.date_from.setText(mileage["from"])
            self.date_to.setText(mileage["to"])
            self.mileage_kinds[mileage["kind"]].setChecked(True)
        finally:
            self._quiet = False
        self._seat_window_changed()
        self._unit_period_changed()
        self._consists_usable()
        self.task_box.show_mode(self._mode)

    def _load_settings(self) -> Dict[str, Any]:
        """statspack.json (the defaults when there is none or it cannot be read)."""
        for path in (choices.settings_path(),):
            try:
                from rstools.fsutil import read_json
                return choices.normalise(read_json(path, "SETTINGS_MAX_BYTES"))
            except (OSError, ValueError, TypeError, AttributeError):
                continue
        return choices.defaults()

    def _shown_fleets(self) -> Dict[str, bool]:
        return choices.own_ticks(self.fleet_info, {f: b.isChecked() for f, b in self.fleet_boxes.items()})

    def save_settings(self) -> None:
        from rstools.fsutil import write_json
        state = self._state()
        if self._own_days is not None:                    # (a sample run's days are not the planner's)
            state["days"] = [int(k) for k in self._own_days]
        write_json(choices.settings_path(), choices.settings_of(state, self._shown_fleets()))

    def fleets(self) -> Optional[set]:
        return choices.chosen_fleets(self.fleet_info, {f: b.isChecked() for f, b in self.fleet_boxes.items()})

    def get_state(self) -> dict:
        return choices.saved_state(self._state())

    def set_state(self, s: dict) -> None:
        st = choices.normalise(s, self._state())
        self._apply(st)
        self._mode_changed()

    @staticmethod
    def files_in_state(s: dict) -> List[str]:
        return choices.files_in_state(s)

    def clear_inputs(self) -> None:
        """Settings > Clear remembered inputs (choices.cleared): the task and the options are kept."""
        self._apply(choices.cleared(self._state()))
        self._saved_fleets = {}
        self._run_when_read = False
        for f, b in self.fleet_boxes.items():
            b.setChecked(f.upper() != "MAINT" and self.fleet_info.get(f, ("", True))[1])
        for box in (self.month, self.rail_period):    # (emptied, not typed in: the period kind is kept)
            box.blockSignals(True)
            box.clear()
            box.blockSignals(False)
        self._said_error = {}
        self._mode_changed()                          # the boxes are empty: the fleets, notes and name hint follow
        if self._mode == "packs":                     # (which reads nothing itself)
            self._read_inputs()
        self.save_settings()

    def pack_state(self) -> dict:
        return choices.pack_state(self._state(), self.fleets())

    # ================================================================================================ the task
    def _task_picked(self) -> None:
        mode = self.task_box.mode()
        if mode and mode != self._mode:
            self._mode = mode
            self._mode_changed()
            self.timetable_line.task_picked()
        self.task_box.show_mode(self._mode)

    def _mode_changed(self) -> None:
        if self._quiet:
            return
        self.forget_run()                          # (the last run was another task's)
        if self._run_when_read:                    # (5.0.75: Run was waiting for the TRENT unit print to be read;
            self._run_when_read = False            # the task chosen since is not run unasked)
            self.status.setText(run_texts.READY)
        self._said_error = {}                      # (its log is empty now: a file that cannot be read is said again)
        look = choices.layout(self._mode)
        report = choices.report_of(self._mode)
        shown = dict(look.boxes)
        for key, box in self.boxes.items():
            on = key in shown
            self.in_form.set_row_visible(key, on)
            if on:
                self.in_form.label(key).setText(shown[key])
                box.set_label(shown[key], multi=choices.kind_of(key) == "trent")
        extras = choices.extras_for(self._mode)
        for key, box in self.extra_boxes.items():
            on = key in extras
            label = self.in_form.label(key)
            label.optional = report == "seats" or not self.unit_ticks["ran"].isChecked()                                       # type: ignore[attr-defined]
            label.setText(choices.EXTRA_LABELS[key])
            box.set_label(choices.EXTRA_LABELS[key])
            self.in_form.set_row_visible(key, on)
            self.extra_notes[key].setVisible(on and report == "seats")          # (the unit reports: its tooltip)
        self.in_form.label("consists").setToolTip(choices.RAN_TIP if report == "units" else "")
        self._consists_usable()
        self.run_bar.set_run_text(look.run_text)
        self.sel_card.setVisible(look.selection)
        self._one_column(not look.selection)
        set_enabled(self.day_picker, look.days, choices.DAYS_OFF.get(self._mode, ""))
        self.out.form.set_row_visible("layout", look.pack_outputs)
        self.out.form.set_row_visible("compare", look.compare)
        self.units_box.setVisible(look.units)
        self.seats_box.setVisible(look.seats)
        self.mileage_box.setVisible(look.mileage)
        self.more_units.follow()
        self.more_seats.follow()
        self._fold_fleets()
        self.opt_card.setVisible(look.options)
        for card, key in ((self.in_card, "input"), (self.opt_card, "options"), (self.out_card, "output"),
                          (self.sel_card, "selection")):
            if key in look.titles:
                card.setTitle(look.titles[key])
                card.setAccessibleName(look.titles[key])
        if look.seats:
            self._load_groups()
        self.task_box.show_mode(self._mode)
        self._update_day_note()
        self._update_name_hint()
        self.offer_samples()
        if self._mode != "packs":
            self._read_inputs()

    def _one_column(self, on: bool) -> None:
        """A task with nothing for the right column (Compare two stats pack files you already have): its cards in one
        column of a
        readable width, not stretched across the page beside an empty one."""
        scroll = self.page_scroll
        scroll.right_col.setVisible(not on)
        scroll.left_col.setMaximumWidth(max(ONE_COLUMN, scroll.left_col.minimumSizeHint().width()) if on else
                                        QWIDGETSIZE_MAX)
        scroll.cols.setAlignment(scroll.left_col, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop if on else
                                 Qt.AlignmentFlag(0))

    def _consists_usable(self) -> None:
        """The PTAC archive box: for the capacity report always; for the unit reports while Diagrams run is ticked."""
        on = choices.report_of(self._mode) != "units" or self.unit_ticks["ran"].isChecked()
        set_enabled(self.consists, on, "Tick Diagrams run (PTAC archive) under Options to use it.")
        label = self.in_form.label("consists")                  # (needed once Diagrams run is ticked)
        label.optional = choices.report_of(self._mode) != "units" or not on              # type: ignore[attr-defined]
        label.setText(choices.EXTRA_LABELS["consists"])

    # ================================================================================================ files
    def _file_changed(self, key: str) -> None:
        if getattr(self, "_quiet", False):
            return
        self._samples_gone()
        kind = choices.kind_of(key)
        if kind in ("xml", "trent") and self._mode != "packs":     # read once typing in the box pauses
            self._later(f"read_{kind}", 400, lambda: self._read_inputs(only=kind))
        self._update_name_hint()

    def _samples_gone(self) -> None:
        """The planner's own days ticked again once no box has a sample file (days they changed since are kept)."""
        from rstools.samplefill import STATS_DAYS, any_sample
        if self._own_days is None or any_sample(list(self.box_texts().values())):
            return
        own, self._own_days = self._own_days, None
        if tuple(self.days.chosen()) == STATS_DAYS:
            self.days.set_chosen(own)
            self._days_changed()

    def _later(self, name: str, ms: int, fn) -> None:
        """fn once, `ms` after the last of a burst of calls (each key typed in a box)."""
        self._timer_fns[name] = fn
        timer = self._timers.get(name)
        if timer is None:
            timer = self._timers[name] = QTimer(self)
            timer.setSingleShot(True)
            timer.timeout.connect(lambda n=name: self._timer_fns[n]())
        timer.start(ms)

    def take_files(self, paths: Sequence[str], target=None) -> None:
        """Files dropped on a box (`target`: its key) or anywhere on the tab: where choices.drop_plan says, a folder
        dropped giving the files in it."""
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
        held = {k: b.text() for k, b in (*self.boxes.items(), *self.extra_boxes.items())}
        plan = choices.drop_plan(found, self._mode, held, key)
        if plan.warning:
            self.say_problem(plan.warning)
            return
        self.action_bar.result.hide()
        if plan.mode != self._mode:
            self._mode = plan.mode
            self._mode_changed()
        for k, text in plan.files.items():
            box = self.boxes.get(k) or self.extra_boxes[k]
            if k in self.boxes and box.text() == text:
                self._file_changed(k)           # the same file dropped again: read again (it may have been saved)
            box.set_text(text)
        if "consists" in plan.files and choices.report_of(self._mode) == "units":
            self.unit_ticks["ran"].setChecked(True)      # (PTAC days dropped on the unit reports: Diagrams run)

    def say_problem(self, text: str, box: str = "") -> None:
        """What stops a run or a drop, said in the result bar, the cursor put in the box it is about."""
        super().say_problem(text)
        target = self.boxes.get(box) or self.extra_boxes.get(box)
        typed = {"month": self.month, "rail": self.rail_period, "station": self.seat_station, **self.seat_groups,
                 "journey_0": self.journey[0], "journey_1": self.journey[1]}.get(box)
        if target is not None and target.isVisibleTo(self) and target.isEnabled():
            target.edit.setFocus()
        elif typed is not None and typed.isVisibleTo(self) and typed.isEnabled():
            typed.setFocus()

    # ================================================================================================ reading
    def _read_inputs(self, only: Optional[str] = None) -> None:
        """Read the TRENT print(s) / XML(s) in the background to list fleets, days, groups and stations."""
        files = {k: b.text() for k, b in self.boxes.items()}
        for kind in ("trent", "xml"):
            if only and kind != only:
                continue
            paths = choices.box_paths(self._mode, files, kind)
            self._tokens[kind] += 1
            token = self._tokens[kind]
            if not paths:
                self._inputs_in(kind, token, None, None)
                continue
            if kind == "trent":
                self.fleet_note.setText("Reading the TRENT unit print...")
                set_warn(self.fleet_note, False)
            self._reading.add(kind)

            def work(kind=kind, token=token, paths=paths) -> None:
                try:
                    result = choices.read_trents(paths) if kind == "trent" else choices.read_xmls(paths)
                    self.q.put(("inputs", kind, token, result, None))
                except Exception as exc:              # shown in the log and the note (unexpected
                    #                                    ones in the error log, never in Python's words)
                    failed = f"The {'TRENT unit print' if kind == 'trent' else 'XML'} could not be read"
                    self.q.put(("inputs", kind, token, None, workers.problem(exc, failed)))
            workers.start(work)

    def _inputs_in(self, kind: str, token: int, result, error) -> None:
        if token != self._tokens[kind]:
            return
        self._reading.discard(kind)
        if kind == "xml":
            self.xml_days = result[0] if result and not error else None
            self.train_days = result[4] if result and not error else None
            self._headcode_groups, self._stations = (result[1], result[2]) if result and not error else ([], [])
            self._places = result[5] if result and not error else []
            self._load_groups()
            for start in (result[3] if result and not error else []):
                self.window_.rules_reminder(start)
            if error and self._said_error.get(kind) != error:      # (said once, not again on each task change)
                self.log_line(f"XML: {error}", "error")
            self._said_error[kind] = error or ""
        else:
            self._prints = []
            if error:
                self.print_days = None
                self._found = None
                self._show_fleets(None)
                self.fleet_note.setText(error)           # by the fleets, as a warning, the fleets unusable until
                set_warn(self.fleet_note, True)          # the print is changed
                self.fleet_holder.setEnabled(False)
                if self._said_error.get(kind) != error:
                    self.log_line(f"TRENT unit print: {error}", "error")
            elif result is None:
                self.print_days = None
                self._found = None
                self._show_fleets(None)
            else:
                fleets, days, self._prints = result
                self.print_days = days
                self._found = fleets
                self._show_fleets(fleets)
            self._said_error[kind] = error or ""
            if self._run_when_read:                      # (Run pressed while the print was being read)
                self._run_when_read = False
                self.status.setText(run_texts.READY)
                QTimer.singleShot(0, self.run)
            # the months and rail periods the print covers, after every read (what was typed stays)
            for box, items in ((self.month, choices.months_of(self._prints)),
                               (self.rail_period, choices.rail_periods_of(self._prints))):
                current = box.currentText()
                box.blockSignals(True)
                box.clear()
                box.addItems(items)
                box.setEditText(current)
                box.blockSignals(False)
        self._update_day_note()
        self._update_name_hint()

    def _show_fleets(self, found: Optional[Counter]) -> None:
        """One group per operator: its tick, then its fleets' ticks (choices.fleet_list; greyed when not in the
        TRENT print)."""
        previous = self._shown_fleets()                    # (not a greyed fleet's blank: choices.own_ticks)
        self._saved_fleets.update(previous)                # (kept while a later print lacks the fleet)
        listing = choices.fleet_list(found, previous, self._saved_fleets)
        self.fleet_note.setText(listing.note)              # (also when the list is the same: 'Reading...' goes)
        set_warn(self.fleet_note, False)
        self.fleet_holder.setEnabled(True)
        if listing.key == self._fleet_key:
            return
        self._fleet_key = listing.key
        operators = {op: t.isChecked() for op, t in self.op_ticks.items()} or getattr(self, "_operators", {})
        while self.fleet_grid.count():
            item = self.fleet_grid.takeAt(0)
            w = item.widget() if item is not None else None
            if w is not None:
                w.deleteLater()
        self.fleet_boxes, self.op_ticks = {}, {}
        self.fleet_info = listing.info
        row = 0
        per_row = 6
        for op, label, rows in listing.groups:
            tick = QCheckBox(label)
            font = tick.font()
            font.setBold(True)
            tick.setFont(font)
            tick.setChecked(bool(operators.get(op, True)))
            tick.clicked.connect(lambda on, o=op: self._operator_clicked(o, on))
            self.op_ticks[op] = tick
            self.fleet_grid.addWidget(tick, row, 0, 1, per_row)
            row += 1
            for i, fr in enumerate(rows):
                box = QCheckBox(fr.fleet)
                box.setChecked(fr.ticked)
                box.setEnabled(fr.present)
                box.setToolTip(choices.FLEET_TIP)
                self.fleet_boxes[fr.fleet] = box
                self.fleet_grid.addWidget(box, row + i // per_row, i % per_row)
            row += (len(rows) + per_row - 1) // per_row
        self._order_tabs()

        self._fold_fleets()

    def _fold_fleets(self) -> None:
        """The fleets on one line for the unit and capacity reports (seldom fewer than all, and most of the page's
        controls), with Choose fleets to show them; shown outright once any present fleet is not ticked."""
        folds = choices.report_of(self._mode) in ("units", "seats") if self._mode else False
        present = [f for f, (_op, here) in self.fleet_info.items() if here and f.upper() != "MAINT"]
        off = [f for f in present if not self.fleet_boxes[f].isChecked()]
        if folds and off and not self.fleet_edit.isChecked():
            self.fleet_edit.setChecked(True)             # (comes back here)
            return
        shown = not folds or self.fleet_edit.isChecked()
        self.fleet_row.setVisible(folds)
        self.fleet_holder.setVisible(shown)
        self.fleet_bar.setVisible(shown)
        self.fleet_line.setText(f"{len(present) - len(off)} of {plural(len(present), 'fleet')}" if off else
                                "All operators and fleets")

    def _order_tabs(self) -> None:
        """Tab goes down the fleets where they are, after the days and before All fleets: ticks made later than the
        page came last, after the run button."""
        ticks: List[QWidget] = []
        for op, tick in self.op_ticks.items():
            ticks += [tick, *(self.fleet_boxes[f] for f, (fop, _p) in self.fleet_info.items()
                              if fop == op and f in self.fleet_boxes)]
        chain = [*self.day_picker.findChildren(QPushButton)[-1:], *ticks, self.all_fleets]
        for a, b in zip(chain, chain[1:]):
            QWidget.setTabOrder(a, b)

    def showEvent(self, event) -> None:
        super().showEvent(event)
        self.refresh_lists()

    def changeEvent(self, event) -> None:
        super().changeEvent(event)
        if event.type() == QEvent.Type.ActivationChange and self.isActiveWindow() and self.isVisible():
            self.refresh_lists()                     # (back from Settings: Fleet data or Corridors may have changed)
        elif event.type() in (QEvent.Type.StyleChange, QEvent.Type.FontChange) and hasattr(self, "out"):
            self._even_buttons()                     # (a theme or text size change)

    def _allowances_usable(self) -> None:
        """The attach, detach and change-ends tick, greyed until a compendium's allowances have been read, and the prep
        and dispose tick, until the crew prints have been as well."""
        from rstools.crew import compendium
        from rstools.statspack import allowances, preps
        lists = compendium.load()
        for key, have, why in (("allowances", allowances.known(lists), choices.NO_ALLOWANCES),
                               ("prep", preps.known(lists), choices.NO_PREPS)):
            tick = self.unit_ticks[key]
            set_enabled(tick, have, why)
            if not have:
                tick.setChecked(False)

    def refresh_lists(self) -> None:
        """The fleets and the corridors again from Settings (Fleet data, Corridors), as they are now; nothing is
        rebuilt when they have not changed."""
        if self._quiet or self.running:
            return
        self._allowances_usable()
        if not self._trent_pending():
            self._show_fleets(self._found)
            if self._said_error.get("trent"):         # (the print could not be read: its message stays)
                self.fleet_note.setText(self._said_error["trent"])
                set_warn(self.fleet_note, True)
                self.fleet_holder.setEnabled(False)
        if self.seats_box.isVisibleTo(self):
            self._load_groups()

    def _operator_clicked(self, op: str, on: bool) -> None:
        for f, (fop, present) in self.fleet_info.items():
            if fop == op and present and f.upper() != "MAINT":
                self.fleet_boxes[f].setChecked(on)

    def _set_fleets(self, on: bool) -> None:
        for f, box in self.fleet_boxes.items():
            if self.fleet_info.get(f, ("", True))[1]:
                box.setChecked(on)
        for tick in self.op_ticks.values():
            tick.setChecked(on)

    # ================================================================================================ capacity
    def _load_groups(self) -> None:
        """The lists: headcode groups and stations from the XML, corridors from Settings > Corridors."""
        self._groups = choices.corridor_list()
        corridor = self.seat_groups["Corridor"]
        names = [g.name for g in self._groups]
        current = choices.corridor_name(self._groups, corridor.currentText())
        self._refill(corridor, names, current if current in names else (names[0] if names else ""))
        heads, built_in = choices.headcode_list(self._headcode_groups)
        group = self.seat_groups["Service group"]
        self._refill(group, heads, choices.matching_group(heads, group.currentText()))
        self.group_note.setVisible(built_in)
        group.setToolTip(choices.GROUP_NOTE if built_in else "")
        stations = choices.station_list(self._stations, self._groups)
        for box in (self.seat_station, *self.journey):
            self._refill(box, stations, box.currentText())
        self._fill_corridor_dirs()

    @staticmethod
    def _refill(box: QComboBox, items: Sequence[str], text: str) -> None:
        box.blockSignals(True)
        box.clear()
        box.addItems(list(items))
        box.setEditText(text)
        box.blockSignals(False)

    def _fill_corridor_dirs(self) -> None:
        opts = choices.corridor_directions(self._groups, self.seat_groups["Corridor"].currentText())
        self.corridor_dirs.setVisible(opts is not None)
        if opts:
            for k, text in opts.items():
                self.corridor_dir_buttons[k].setText(text)

    def _seat_group_typed(self, kind: str) -> None:
        if getattr(self, "_quiet", False):
            return
        self.seat_kinds[kind].setChecked(True)
        if kind == "Corridor":
            self._fill_corridor_dirs()
        self._update_name_hint()

    def _journey_typed(self) -> None:
        if getattr(self, "_quiet", False):
            return
        from rstools.statspack.seats import JOURNEY
        self.seat_kinds[JOURNEY].setChecked(True)
        self._update_name_hint()

    def _unit_period_changed(self) -> None:
        """The wash carry-over and the 'could be added' notes are for whole-week reports only."""
        week = self.unit_periods["week"].isChecked()
        for w in (self.wash_carry, self.possible_label, self.possible):
            set_enabled(w, week, "For whole-week reports only: choose Whole week under Period.")

    def _seat_kind_changed(self) -> None:
        self._seat_window_changed()
        self._update_name_hint()

    def _seat_window_changed(self) -> None:
        from rstools.statspack.seats import JOURNEY
        on = self.seat_window.isChecked()
        journey = self.seat_kinds[JOURNEY].isChecked()
        for w in (self.seat_from, self.seat_to, self.seat_station, *self.seat_dirs.values()):
            set_enabled(w, on, "Tick Only trains between to use it.")
        self.seat_at.setVisible(not journey)
        self.seat_at_note.setVisible(journey)

    def _period_typed(self, kind: str) -> None:
        if getattr(self, "_quiet", False):
            return
        self.mileage_kinds[kind].setChecked(True)
        self._update_name_hint()

    # ================================================================================================ notes
    def _days_changed(self) -> None:
        self._update_day_note()
        self._update_name_hint()

    def _update_day_note(self) -> None:
        text, info = choices.day_note(self._mode, [int(k) for k in self.days.chosen()], self.print_days,
                                      self.xml_days, self.train_days)
        self.day_note.setText(text)
        set_warn(self.day_note, bool(text) and not info)

    def _update_name_hint(self) -> None:
        if getattr(self, "_quiet", False) or not hasattr(self, "out_name"):
            return
        st = self._state()
        self.out.set_hint(choices.name_hint(self._mode, self._prints, st["files"], [int(k) for k in self.days.chosen()],
                                            choices.mileage_state(st), choices.seat_state(st)))

    # ================================================================================================ the run
    def run(self) -> None:
        if self.running:
            return
        if self._mode not in ("packs", "summary", "summaries") and self._trent_pending():
            self._run_when_read = True               # the fleets ticked are known once the print is read (Load
            self.status.setText("Reading the TRENT unit print...")   # and run straight after start-up, or F5)
            return
        self._run_when_read = False
        state = self._state()
        fleets = self.fleets()
        places = self._places

        def check() -> Tuple[str, str, str]:
            """What stops the run before the output folder is asked about, what does after it, and the box."""
            before = choices.check(state, fleets, "before")
            if before:
                return before, "", choices.problem_box(state, "before")
            after = choices.check(state, fleets, "after", places)
            return "", after, choices.problem_box(state, "after", places) if after else ""
        self.look_first([*state["files"].values(), *state["seats"]["loadings"], *state["seats"]["consists"]], check,
                        lambda found: self._start(state, fleets, *found))

    def _start(self, state: Dict[str, Any], fleets: Optional[set], problem: str, later: str, box: str) -> None:
        """The run itself, once its checks are done (run): `problem`, `later` and `box` are what they found."""
        if problem:
            self.refused(problem, box)
            return
        own = state["output_dir"].strip().strip('"')
        folder = self.window_.opts.save_folder(own)   # (left blank: the output folder in Settings > General)
        if not folder_ready(self, TITLE, folder):
            self.refused("Choose another output folder, then run again.")
            return
        if later:
            self.refused(later, box)
            return
        files, opts, extra = choices.run_args(dict(state, output_dir=folder), fleets)
        mode = self._run_mode = state["mode"]
        self._ran = dict(state["files"])               # (for Side by side's button after the run)
        self._missing_days = []
        for kind, path in choices.recent_files(state):
            self.window_.add_recent(kind, path)
        if own:
            self.window_.add_recent("stats_out", own)
        self.save_settings()
        self.window_.save_app_settings()
        self.outputs = []
        self.action_bar.result.hide()
        self.open_button.clear_files()
        self.begin_run()
        q, version = self.q, _version()

        def work() -> None:
            from rstools import errorlog
            from rstools.statspack.engine import StatsPackError, run_task
            try:
                outs, warnings, summary = run_task(mode, files, opts, extra, version,
                                                   lambda f, m: q.put(("prog", f, m)),
                                                   lambda m, tag=None: q.put(("log", m, tag)),
                                                   lambda flagged: q.put(("missing_days", flagged)))
                for msg in warnings:
                    q.put(("log", warned(msg), None if informs(msg) else "warn"))
                q.put(("done", outs, warnings, summary))
            except Cancelled:
                return                            # (Stop: the queue has said 'stopped' already)
            except StatsPackError as exc:
                q.put(("error", str(exc)))
            except Exception as exc:              # shown, and in the error log
                q.put(("error", errorlog.describe(exc)))
        self.start_run(work)

    def _trent_pending(self) -> bool:
        """A TRENT print is being read, or is about to be (typing in its box has just paused)."""
        timer = self._timers.get("read_trent")
        return "trent" in self._reading or (timer is not None and timer.isActive())

    def _missing(self, flagged: List[str]) -> None:
        """Ticked days a plan does not have: logged now, and said in the result bar once the run has finished (the
        run goes on without them, as it always has; there is nothing to answer)."""
        self._missing_days += list(flagged)
        for m in flagged:
            self.log_line("Missing days: " + m, "warn")

    def _done(self, outs: List[str], warnings: List[str], summary: str) -> None:
        from rstools.fsutil import excel_warning
        self._finish("done")
        self.outputs = list(outs)
        look = choices.to_look_at(warnings, self._missing_days)
        self.log_line(summary, None if look else "ok")
        for p in outs:
            self.log_line(f"Saved: {p}", "ok")
        self.open_button.set_files(outs)
        if outs:
            self.out.name_used()                       # (a typed name lasts one run)
            self._update_name_hint()
        long_warn = excel_warning(outs)
        if long_warn:
            self.log_line("Warning: " + long_warn, "warn")
            look.append(long_warn)
        self.window_.open_outputs(outs)
        title = finish_title(choices.FINISHED.get(self._run_mode, "Stats Pack"))
        self.tell(title, summary, look, details=run_texts.saved_words(outs),
                  actions=open_actions(outs, self.window_)
                  + self.window_.browse_action("stats", self._run_mode, self._ran))

    def _stopped(self, saved: Sequence[str] = ()) -> None:
        self.stopped_run(saved)

    def _failed(self, text: str) -> None:
        """A run that failed: said in the result bar (no message box), and as a notification when the window is not
        in front."""
        self._finish("failed")
        self.log_line("Error: " + text, "error")
        title = finish_title(choices.FINISHED.get(self._run_mode, "Stats Pack")).replace(" finished", " failed")
        self.notify_end(title, (text.splitlines() or ["Failed"])[0], False)
        self.action_bar.result.fail(title, text)

    def close_page(self) -> None:
        if self.running:
            self.q.stop()
        self.save_settings()


__all__ = ["StatsTab"]
