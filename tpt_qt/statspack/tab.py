"""The Stats Pack page: its header (with the task), the input boxes, the options, the output and the days, operators
and fleets in two columns, and the action bar at its foot. Every rule is the shared one (rstools.statspack.choices)
and every run is engine.run_task, as in the command line, so the files it makes are the same. Its choices are kept
in statspack.json in the settings folder."""
from __future__ import annotations

import os
import time
from collections import Counter
from typing import Any, Dict, List, Optional, Sequence, Tuple

from PySide6.QtCore import QEvent, QTimer
from PySide6.QtWidgets import (QButtonGroup, QCheckBox, QComboBox, QDoubleSpinBox, QGridLayout, QHBoxLayout, QLabel,
                               QLineEdit, QMessageBox, QPushButton, QRadioButton, QVBoxLayout, QWidget)

from rstools import run_texts
from rstools.cancel import Cancelled
from rstools.days import DAY_LABELS, DAYS
from rstools.fsutil import split_paths
from rstools.naming import plural
from rstools.statspack import choices
from tpt_qt import APP_TITLE, workers
from tpt_qt.widgets import ActionBar, card as _card, note as _small, open_when_done_tick, page_header, set_warn
from tpt_qt.widgets import FileBox, LogView, Pills, RunBar, TaskBox, TwoColumns, folder_ready, open_files, open_many
from tpt_qt.widgets import first_lower

TITLE = f"{APP_TITLE} - Stats Pack"
FILTERS = {kind: ";;".join(f"{name} ({patterns})" for name, patterns in types)
           for kind, types in choices.FILETYPES.items()}
ABOUT = "Make stats packs, unit and capacity reports and mileage from an Attune XML and the TRENT VL29 print."
DAY_PICKS = (("all", "All"), ("weekdays", "Weekdays"), ("weekend", "Weekend"), ("none", "None"))
DAY_PICK_NAMES = {"all": "Tick every day", "weekdays": "Tick the weekdays only", "weekend": "Tick the weekend only",
                  "none": "Untick every day"}          # (for a screen reader: the fleets have an All and a None too)


def _if_on(on: bool, fn) -> None:
    """A radio button's or tick's slot that acts only when it is turned on."""
    if on:
        fn()


def _narrow(box: QComboBox) -> None:
    """A drop-down as wide as its column, not as its longest entry (a service group's routes run long): the
    capacity task's cards then stay side by side on an ordinary screen."""
    box.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
    box.setMinimumContentsLength(16)


def _version() -> str:
    try:
        from cwn_compare import __version__
        return __version__
    except Exception:                                # noqa: BLE001
        return ""




class StatsTab(QWidget):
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
        self._stations: list = []
        self._groups: list = []
        self._saved_fleets: Dict[str, bool] = {}
        self._reading: set = set()            # the kinds of input being read in the background ('trent', 'xml')
        self._run_when_read = False           # Run pressed while the TRENT print was still being read
        self._said_error: Dict[str, str] = {}  # the last reading error logged for each kind (logged once)
        self._last_dir = ""
        self._tokens: Counter = Counter()
        self._started = 0.0
        self.q = workers.SignalQueue()
        self.dispatcher = workers.Dispatcher(self.q, {
            "prog": self._progress, "log": self.log_line, "inputs": self._inputs_in, "missing_days": self._missing,
            "done": self._done, "stopped": self._stopped, "error": self._failed}, self)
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
        self.task_box = TaskBox(choices.TASK_GROUPS)
        self.task_box.activated.connect(lambda _i: self._task_picked())
        outer.addWidget(page_header("Stats Pack", ABOUT, self.task_box, self))
        self.page_scroll = TwoColumns(self)
        outer.addWidget(self.page_scroll, 1)
        left, right = self.page_scroll.left, self.page_scroll.right
        self._build_input(left)
        self._build_options(left)
        self._build_output(left)
        left.addStretch(1)
        self._build_selection(right)
        right.addStretch(1)
        outer.addWidget(self._build_run())

    @staticmethod
    def _label_width() -> int:
        """The Input and Output cards' label column: as wide as the widest label any task shows there."""
        texts = [label for boxes in choices.FILES.values() for _k, label in boxes]
        texts += ["Save to folder:", "Output name:", "Save as:"]
        return max(QLabel(t).sizeHint().width() for t in texts)

    def _build_input(self, left: QVBoxLayout) -> None:
        self.in_card = _card("Input")
        grid = QGridLayout(self.in_card)
        grid.setColumnMinimumWidth(0, self._label_width())
        self.box_labels: Dict[str, QLabel] = {}
        self.boxes: Dict[str, FileBox] = {}
        self.clears: Dict[str, QPushButton] = {}
        for r, key in enumerate(choices.BOXES):
            kind = choices.kind_of(key)
            label = QLabel("")
            multi = kind == "trent"

            def choose(parent, k=key, many=multi):          # the dialog named after the box as the task shows it
                title = f"Choose the {first_lower(self._box_name(k))}"
                return (open_many if many else open_files)(title, FILTERS[choices.kind_of(k)])(parent)
            box = FileBox(choices.box_label(key), self._recent(kind), choose, multi=multi)
            box.changed.connect(lambda _t, k=key: self._file_changed(k))
            box.dropped.connect(lambda paths, k=key: self.take_files(paths, k))
            grid.addWidget(label, r, 0)
            grid.addWidget(box, r, 1)
            self.box_labels[key], self.boxes[key] = label, box
            if multi:                                      # a box that can hold several prints can be emptied, by
                box.edit.setClearButtonEnabled(True)       # the field's own clear button (no column of its own,
                #                                            so the boxes line up with the Output card's)
        grid.setColumnStretch(1, 1)
        left.addWidget(self.in_card)

    def _box_name(self, key: str) -> str:
        """A file box's name as the task shown labels it ('Original stats pack'), for its dialog and screen reader."""
        return (self.box_labels[key].text() or choices.box_label(key)).rstrip(":")

    def _build_options(self, left: QVBoxLayout) -> None:
        self.opt_card = _card("Options")
        lay = QVBoxLayout(self.opt_card)
        # unit reports
        self.units_box = QWidget()
        ul = QGridLayout(self.units_box)
        ul.setContentsMargins(0, 0, 0, 0)
        self.unit_ticks: Dict[str, QCheckBox] = {}
        for i, (key, text) in enumerate(choices.UNIT_REPORT_CHOICES):
            tick = QCheckBox(text)
            self.unit_ticks[key] = tick
            ul.addWidget(tick, i // 3, i % 3)
        self.wash_carry = QCheckBox("Washes: carry over the week")
        self.wash_carry.setToolTip(choices.WASH_CARRY_TIP)
        ul.addWidget(self.wash_carry, 1, 2)
        self.possible_label = QLabel("Show where a wash, CET or fuel could be added:")
        ul.addWidget(self.possible_label, 2, 0, 1, 2)
        self.possible = QComboBox()
        self.possible.setAccessibleName("Show where a wash, CET or fuel could be added")
        for key, text in choices.UNIT_POSSIBLE:
            self.possible.addItem(text, key)
        self.possible.setToolTip(choices.POSSIBLE_TIP)
        ul.addWidget(self.possible, 2, 2)
        self.unit_period_group = QButtonGroup(self)
        self.unit_periods: Dict[str, QRadioButton] = {}
        for r, (key, text) in enumerate(choices.UNIT_PERIODS, start=3):
            b = QRadioButton(text)
            self.unit_period_group.addButton(b)
            self.unit_periods[key] = b
            b.toggled.connect(lambda _on: self._unit_period_changed())
            ul.addWidget(b, r, 0, 1, 3)
        self.two_plans = QCheckBox("Compare two timetables (original and updated XML and TRENT print)")
        self.two_plans.toggled.connect(lambda _on: self._mode_changed())
        ul.addWidget(self.two_plans, 6, 0, 1, 3)
        ran_tick = QCheckBox(choices.UNIT_REPORTS["ran"])
        ran_tick.setToolTip(choices.RAN_TIP)
        ran_tick.toggled.connect(lambda on: self.units_consists.setEnabled(on))
        self.unit_ticks["ran"] = ran_tick
        ul.addWidget(ran_tick, 7, 0, 1, 3)
        pick = open_many("Choose the PTAC archive files", FILTERS["consists"])
        self.units_consists: FileBox = FileBox("PTAC archive:", self._recent("consists"), pick, multi=True)
        self.units_consists.edit.setPlaceholderText("Days of the PTAC archive, for the diagrams run")
        self.units_consists.edit.setClearButtonEnabled(True)
        self.units_consists.dropped.connect(lambda paths: self.units_consists.set_text("; ".join(paths)))
        self.units_consists.setEnabled(False)
        ul.addWidget(self.units_consists, 8, 0, 1, 3)
        lay.addWidget(self.units_box)
        # capacity report
        self.seats_box = QWidget()
        self._build_seats(self.seats_box)
        lay.addWidget(self.seats_box)
        # mileage
        self.mileage_box = QWidget()
        ml = QGridLayout(self.mileage_box)
        ml.setContentsMargins(0, 0, 0, 0)
        ml.addWidget(QLabel("Add up the mileage tabs over:"), 0, 0, 1, 4)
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
        ml.addWidget(self.month, 2, 1, 1, 3)
        self.rail_period = QComboBox()
        self.rail_period.setEditable(True)
        self.rail_period.setAccessibleName("Rail period")
        self.rail_period.setToolTip(choices.RAIL_TIP)
        ml.addWidget(self.rail_period, 3, 1, 1, 3)
        self.date_from, self.date_to = QLineEdit(), QLineEdit()
        for box, name in ((self.date_from, "First date"), (self.date_to, "Last date")):
            box.setAccessibleName(name)
            box.setToolTip(choices.DATES_TIP)
            box.setMaximumWidth(120)
        ml.addWidget(self.date_from, 4, 1)
        ml.addWidget(QLabel("to"), 4, 2)
        ml.addWidget(self.date_to, 4, 3)
        self.month.editTextChanged.connect(lambda _t: self._period_typed("month"))
        self.rail_period.editTextChanged.connect(lambda _t: self._period_typed("rail_period"))
        self.date_from.textEdited.connect(lambda _t: self._period_typed("custom"))
        self.date_to.textEdited.connect(lambda _t: self._period_typed("custom"))
        ml.addWidget(_small(choices.MILEAGE_NOTE), 5, 0, 1, 4)
        ml.setColumnStretch(3, 1)
        lay.addWidget(self.mileage_box)
        left.addWidget(self.opt_card)

    def _build_seats(self, holder: QWidget) -> None:
        from rstools.statspack.seats import DIRECTIONS, JOURNEY
        grid = QGridLayout(holder)
        grid.setContentsMargins(0, 0, 0, 0)
        self.seat_kind_group = QButtonGroup(self)
        self.seat_kinds: Dict[str, QRadioButton] = {}
        self.seat_groups: Dict[str, QComboBox] = {}
        for r, kind in ((0, "Service group"), (2, "Corridor")):
            b = QRadioButton(choices.SEAT_KIND_LABELS[kind])
            b.toggled.connect(lambda on: _if_on(on, self._seat_kind_changed))
            self.seat_kind_group.addButton(b)
            self.seat_kinds[kind] = b
            box = QComboBox()
            box.setEditable(True)
            box.setAccessibleName(choices.SEAT_KIND_LABELS[kind].rstrip(":"))
            box.activated.connect(lambda _i, k=kind: self.seat_kinds[k].setChecked(True))
            box.editTextChanged.connect(lambda _t, k=kind: self._seat_group_typed(k))
            grid.addWidget(b, r, 0)
            grid.addWidget(box, r, 1)
            self.seat_groups[kind] = box
        self.group_note = _small(choices.GROUP_NOTE)
        grid.addWidget(self.group_note, 1, 1)
        edit = QPushButton("Edit corridors...")
        edit.clicked.connect(lambda: self.window_.open_settings("Corridors"))
        grid.addWidget(edit, 3, 0)
        self.corridor_dirs = QWidget()
        cdl = QHBoxLayout(self.corridor_dirs)
        cdl.setContentsMargins(0, 0, 0, 0)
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
        cdl.addStretch(1)
        grid.addWidget(self.corridor_dirs, 3, 1)
        b = QRadioButton(choices.SEAT_KIND_LABELS[JOURNEY])
        b.toggled.connect(lambda on: _if_on(on, self._seat_kind_changed))
        self.seat_kind_group.addButton(b)
        self.seat_kinds[JOURNEY] = b
        grid.addWidget(b, 4, 0)
        jl = QHBoxLayout()
        self.journey: List[QComboBox] = []
        for i, name in enumerate(("First station", "Second station")):
            box = QComboBox()
            box.setEditable(True)
            box.setAccessibleName(name)
            box.editTextChanged.connect(lambda _t: self._journey_typed())
            jl.addWidget(box, 1)
            if i == 0:
                jl.addWidget(QLabel("to"))
            self.journey.append(box)
        grid.addLayout(jl, 4, 1)
        show = QHBoxLayout()
        show.addWidget(QLabel("Show:"))
        self.seating, self.standing = QCheckBox("Seating capacity"), QCheckBox("Standing room")
        show.addWidget(self.seating)
        show.addWidget(self.standing)
        show.addStretch(1)
        grid.addLayout(show, 5, 0, 1, 2)
        week = QHBoxLayout()
        self.seat_week_group = QButtonGroup(self)
        self.seat_week = QRadioButton("Whole week (days, total, average)")
        self.seat_each = QRadioButton("Each day separately")
        for b in (self.seat_week, self.seat_each):
            self.seat_week_group.addButton(b)
            week.addWidget(b)
        week.addStretch(1)
        grid.addLayout(week, 6, 0, 1, 2)
        window = QHBoxLayout()
        self.seat_window = QCheckBox("Only trains between")
        self.seat_window.toggled.connect(lambda _on: self._seat_window_changed())
        self.seat_from, self.seat_to = QLineEdit(), QLineEdit()
        for line, name in ((self.seat_from, "From time"), (self.seat_to, "To time")):
            line.setAccessibleName(name)
            line.setMaximumWidth(70)
            line.textEdited.connect(lambda _t: self._update_name_hint())
        window.addWidget(self.seat_window)
        window.addWidget(self.seat_from)
        window.addWidget(QLabel("and"))
        window.addWidget(self.seat_to)
        window.addStretch(1)
        grid.addLayout(window, 7, 0, 1, 2)
        self.seat_at = QWidget()
        al = QHBoxLayout(self.seat_at)
        al.setContentsMargins(22, 0, 0, 0)
        self.seat_dir_group = QButtonGroup(self)
        self.seat_dirs: Dict[str, QRadioButton] = {}
        for k in ("arriving", "departing", "both"):
            b = QRadioButton(DIRECTIONS[k])
            self.seat_dir_group.addButton(b)
            self.seat_dirs[k] = b
            al.addWidget(b)
        self.seat_station = QComboBox()
        self.seat_station.setEditable(True)
        self.seat_station.setAccessibleName("Station for the time window")
        al.addWidget(self.seat_station, 1)
        grid.addWidget(self.seat_at, 8, 0, 1, 2)
        for box in (*self.seat_groups.values(), *self.journey, self.seat_station):
            _narrow(box)
        self.seat_at_note = _small(choices.JOURNEY_NOTE)
        grid.addWidget(self.seat_at_note, 9, 0, 1, 2)
        self.seats_two_plans = QCheckBox("Compare two timetables (original and updated XML and TRENT print)")
        self.seats_two_plans.toggled.connect(lambda on: self.two_plans.setChecked(on))
        self.two_plans.toggled.connect(lambda on: self.seats_two_plans.setChecked(on))
        grid.addWidget(self.seats_two_plans, 10, 0, 1, 2)
        self.loadings = FileBox("GTR loadings:", self._recent("loadings"),
                                open_many("Choose the GTR passenger loading files", FILTERS["loadings"]), multi=True)
        self.loadings.edit.setPlaceholderText("Optional: GTR passenger loading files, to add counted loads")
        self.loadings.edit.setClearButtonEnabled(True)
        self.loadings.dropped.connect(lambda paths: self.loadings.set_text("; ".join(paths)))
        grid.addWidget(QLabel("GTR loadings:"), 11, 0)
        grid.addWidget(self.loadings, 11, 1)
        self.loadings_note = _small(choices.LOADINGS_NOTE)
        grid.addWidget(self.loadings_note, 12, 1)
        self.consists = FileBox("PTAC archive:", self._recent("consists"),
                                open_many("Choose the PTAC archive files", FILTERS["consists"]), multi=True)
        self.consists.edit.setPlaceholderText("Optional: days of the PTAC archive, to add the formations run")
        self.consists.edit.setClearButtonEnabled(True)
        self.consists.dropped.connect(lambda paths: self.consists.set_text("; ".join(paths)))
        grid.addWidget(QLabel("PTAC archive:"), 13, 0)
        grid.addWidget(self.consists, 13, 1)
        self.consists_note = _small(choices.CONSISTS_NOTE)
        grid.addWidget(self.consists_note, 14, 1)
        for src, dst in ((self.consists, self.units_consists), (self.units_consists, self.consists)):
            src.changed.connect(lambda text, dst=dst: dst.edit.text() != text and dst.edit.setText(text))
        grid.setColumnStretch(1, 1)

    def _build_output(self, left: QVBoxLayout) -> None:
        from rstools.statspack.engine import OUTPUTS
        self.out_card = _card("Output")
        grid = QGridLayout(self.out_card)
        grid.setColumnMinimumWidth(0, self._label_width())          # (its boxes in line with the Input card's)
        self.output_group = QButtonGroup(self)
        self.outputs_shown: Dict[str, QRadioButton] = {}
        for i, (key, text) in enumerate(OUTPUTS.items()):
            b = QRadioButton(text)
            b.setToolTip(choices.ONE_DAY_TIP)
            self.output_group.addButton(b)
            self.outputs_shown[key] = b
            grid.addWidget(b, i, 0, 1, 3)
        self.cmp_box = QWidget()
        cl = QGridLayout(self.cmp_box)
        cl.setContentsMargins(0, 4, 0, 0)
        cl.addWidget(QLabel("Comparisons:"), 0, 0)
        self.cmp_ticks: Dict[str, QCheckBox] = {}
        for i, (key, text) in enumerate(choices.COMPARE_CHOICES):
            tick = QCheckBox(text)
            self.cmp_ticks[key] = tick
            cl.addWidget(tick, 0, i + 1)
        flag = QHBoxLayout()
        self.flag_on = QCheckBox("Flag mileage increases over")
        self.flag_miles = QDoubleSpinBox()
        self.flag_miles.setRange(0.5, 9999)
        self.flag_miles.setSingleStep(5)
        self.flag_miles.setDecimals(1)
        self.flag_miles.setAccessibleName("Miles")
        self.flag_on.toggled.connect(self.flag_miles.setEnabled)
        flag.addWidget(self.flag_on)
        flag.addWidget(self.flag_miles)
        flag.addWidget(QLabel("miles"))
        flag.addStretch(1)
        cl.addLayout(flag, 1, 1, 1, 3)
        grid.addWidget(self.cmp_box, 4, 0, 1, 3)
        grid.addWidget(QLabel("Save to folder:"), 5, 0)
        self.out_dir = QLineEdit()
        self.out_dir.setAccessibleName("Save to folder")
        self.out_dir.setPlaceholderText("Downloads")
        grid.addWidget(self.out_dir, 5, 1)
        browse = QPushButton("Browse...")
        browse.clicked.connect(self._browse_dir)
        grid.addWidget(browse, 5, 2)
        grid.addWidget(QLabel("Output name:"), 6, 0)
        self.out_name = QLineEdit()
        self.out_name.setAccessibleName("Output name")
        grid.addWidget(self.out_name, 6, 1, 1, 2)
        grid.addWidget(QLabel("Save as:"), 7, 0)
        self.fmt = Pills(choices.FORMATS, exclusive=True, label="Save as")
        self.fmt_hint = _small("")
        for pill in self.fmt.buttons.values():
            pill.clicked.connect(lambda _c=False: self.fmt_hint.setText(choices.fmt_hint(self.fmt.value())))
        grid.addWidget(self.fmt, 7, 1, 1, 2)
        grid.addWidget(self.fmt_hint, 8, 0, 1, 3)
        grid.setColumnStretch(1, 1)
        left.addWidget(self.out_card)

    def _build_selection(self, right: QVBoxLayout) -> None:
        self.sel_card = _card("Days, operators and fleets")
        lay = QVBoxLayout(self.sel_card)
        lay.addWidget(QLabel("Diagram days:"))
        self.days = Pills([(str(i), DAY_LABELS[i]) for i in range(len(DAYS))], label="Diagram day")
        for b in self.days.buttons.values():
            b.clicked.connect(lambda _c=False: self._days_changed())
        lay.addWidget(self.days)
        self.day_picks = Pills(DAY_PICKS, label="Pick days")
        for key, b in self.day_picks.buttons.items():
            b.setCheckable(False)
            b.setAccessibleName(DAY_PICK_NAMES[key])
            b.setProperty("role", "quiet")
            b.clicked.connect(lambda _c=False, k=key: self._pick_days(k))
        lay.addWidget(self.day_picks)
        self.day_note = _small("")
        lay.addWidget(self.day_note)
        lay.addWidget(QLabel("Operators and fleets:"))
        self.fleet_holder = QWidget()
        self.fleet_grid = QGridLayout(self.fleet_holder)
        self.fleet_grid.setContentsMargins(0, 0, 0, 0)
        self.fleet_holder.setToolTip(choices.FLEET_TIP)
        lay.addWidget(self.fleet_holder)
        self.op_ticks: Dict[str, QCheckBox] = {}
        bar = QHBoxLayout()
        for text, name, slot in (("All fleets", "Tick every fleet", lambda: self._set_fleets(True)),
                                 ("None", "Untick every fleet", lambda: self._set_fleets(False)),
                                 ("Fleet data...", "Fleet data...", lambda: self.window_.open_settings("Fleet data"))):
            b = QPushButton(text)
            b.setAccessibleName(name)
            b.setProperty("role", "quiet")
            b.clicked.connect(slot)
            bar.addWidget(b)
        bar.addStretch(1)
        lay.addLayout(bar)
        self.fleet_note = _small("")
        lay.addWidget(self.fleet_note)
        right.addWidget(self.sel_card)

    def _build_run(self) -> ActionBar:
        """The action bar: run, Stop, progress, the status line, the open buttons and the run's details."""
        self.run_bar = RunBar(choices.MODES["create"][1])
        self.run_bar.run.clicked.connect(self.run)
        self.run_bar.stop.clicked.connect(self.stop_run)
        self.run_bar.stop.setToolTip(choices.STOP_TIP)
        self.status = QLabel(run_texts.READY)
        self.status.setAccessibleName("Status")
        self.log = LogView(self.window_.colours())
        self.open_out, self.open_dir = QPushButton("Open output"), QPushButton("Open folder")
        self.open_out.clicked.connect(lambda: self.window_.open_outputs(self.outputs, force=True, remember=False))
        self.open_dir.clicked.connect(lambda: self.window_.open_outputs([os.path.dirname(self.outputs[0])],
                                                                        force=True, remember=False))
        for b in (self.open_out, self.open_dir):
            b.setEnabled(False)
        self.open_when_done = open_when_done_tick(self.window_)
        self.action_bar = ActionBar(self.run_bar, self.status, self.log,
                                    [self.open_out, self.open_dir, self.open_when_done], self)
        return self.action_bar

    def _recent(self, kind: str):
        def get() -> List[str]:
            from rstools.recent_choices import recent_choices
            got = recent_choices(self.window_.opts.recent.get(kind, []), bool(self.window_.opts.recent_full_path),
                                 os.path.exists)
            return [str(c) for c in got if not c.missing]
        return get

    # ================================================================================================ state
    def mode(self) -> str:
        return self._mode

    def set_mode(self, mode: str) -> None:
        if mode in choices.MODES and mode != getattr(self, "_mode", None):
            self._mode = mode
            self._mode_changed()

    def _state(self) -> Dict[str, Any]:
        """The tab's choices as the shared rules take them (rstools.statspack.choices)."""
        from rstools.statspack.seats import JOURNEY
        kind = next((k for k, b in self.seat_kinds.items() if b.isChecked()), "Service group")
        return {"mode": self._mode, "files": {k: b.text() for k, b in self.boxes.items()},
                "output": next((k for k, b in self.outputs_shown.items() if b.isChecked()), "totals_days"),
                "fmt": self.fmt.value() or "xlsx", "output_dir": self.out_dir.text(),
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
                "two_plans": self.two_plans.isChecked(),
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
        try:
            self._mode = st["mode"]
            for k, box in self.boxes.items():
                box.set_text(st["files"].get(k, ""))
            self.outputs_shown[st["output"]].setChecked(True)
            self.fmt.set_chosen([st["fmt"]])
            self.fmt_hint.setText(choices.fmt_hint(st["fmt"]))
            self.out_dir.setText(st["output_dir"])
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
            self.flag_miles.setEnabled(bool(st["flag_on"]))
            try:
                self.flag_miles.setValue(float(st["flag_miles"]))
            except (TypeError, ValueError):
                self.flag_miles.setValue(10.0)
            for k, tick in self.unit_ticks.items():
                tick.setChecked(bool(st["unit_reports"].get(k, k != "ran")))
            self.unit_periods[st["unit_period"]].setChecked(True)
            self.possible.setCurrentIndex(max(0, self.possible.findData(st["unit_possible"])))
            self.wash_carry.setChecked(bool(st["wash_carry"]))
            self.two_plans.setChecked(bool(st["two_plans"]))
            seats = st["seats"]
            self.seat_kinds[seats["kind"]].setChecked(True)
            for k, combo in self.seat_groups.items():
                combo.setEditText(seats["groups"].get(k, ""))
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
        return {f: b.isChecked() for f, b in self.fleet_boxes.items() if self.fleet_info.get(f, ("", True))[1]}

    def save_settings(self) -> None:
        from rstools.fsutil import write_json
        write_json(choices.settings_path(), choices.settings_of(self._state(), self._shown_fleets()))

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
        self.action_bar.result.hide()             # (the last run's result is another task's)
        mode = self.task_box.mode()
        if mode and mode != self._mode:
            self._mode = mode
            self._mode_changed()
        self.task_box.show_mode(self._mode)

    def _mode_changed(self) -> None:
        if self._quiet:
            return
        look = choices.layout(self._mode, self.two_plans.isChecked())
        shown = dict(look.boxes)
        for key, box in self.boxes.items():
            on = key in shown
            self.box_labels[key].setVisible(on)
            box.setVisible(on)
            if key in self.clears:
                self.clears[key].setVisible(on)
            if on:
                self.box_labels[key].setText(shown[key])
                box.edit.setAccessibleName(shown[key].rstrip(":"))
                box.browse.setAccessibleName(f"Browse for {first_lower(shown[key].rstrip(':'))}")
        self.run_bar.set_run_text(look.run_text)
        self.sel_card.setVisible(look.selection)
        self.days.setEnabled(look.days)
        self.day_picks.setEnabled(look.days)
        for b in self.outputs_shown.values():
            b.setVisible(look.pack_outputs)
        self.cmp_box.setVisible(look.compare)
        self.units_box.setVisible(look.units)
        self.seats_box.setVisible(look.seats)
        self.mileage_box.setVisible(look.mileage)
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
        if not self.running:
            self.status.setText(run_texts.READY)
        if self._mode != "packs":
            self._read_inputs()

    # ================================================================================================ files
    def _file_changed(self, key: str) -> None:
        if getattr(self, "_quiet", False):
            return
        kind = choices.kind_of(key)
        if kind in ("xml", "trent") and self._mode != "packs":     # read once typing in the box pauses
            self._later(f"read_{kind}", 400, lambda: self._read_inputs(only=kind))
        self._update_name_hint()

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
        """Files dropped on a box (`target`: its key) or anywhere on the tab: where choices.drop_plan says."""
        if self.running:
            self.window_.statusBar().showMessage("Files can be dropped once the run has finished.")
            return
        key = target if isinstance(target, str) else None
        plan = choices.drop_plan([os.path.normpath(p) for p in paths if os.path.isfile(p)], self._mode,
                                 self.two_plans.isChecked(), {k: b.text() for k, b in self.boxes.items()}, key)
        if plan.warning:
            QMessageBox.warning(self, TITLE, plan.warning)
            return
        if plan.mode != self._mode:
            self._mode = plan.mode
            self._mode_changed()
        for k, text in plan.files.items():
            if self.boxes[k].text() == text:
                self._file_changed(k)           # the same file dropped again: read again (it may have been saved)
            self.boxes[k].set_text(text)

    def _browse_dir(self) -> None:
        from PySide6.QtWidgets import QFileDialog

        from rstools.fsutil import output_folder
        path = QFileDialog.getExistingDirectory(self, "Choose the output folder", output_folder(self.out_dir.text()))
        if path:
            self.out_dir.setText(os.path.normpath(path))

    # ================================================================================================ reading
    def _read_inputs(self, only: Optional[str] = None) -> None:
        """Read the TRENT print(s) / XML(s) in the background to list fleets, days, groups and stations."""
        files = {k: b.text() for k, b in self.boxes.items()}
        for kind in ("trent", "xml"):
            if only and kind != only:
                continue
            paths = choices.box_paths(self._mode, self.two_plans.isChecked(), files, kind)
            self._tokens[kind] += 1
            token = self._tokens[kind]
            if not paths:
                self._inputs_in(kind, token, None, None)
                continue
            if kind == "trent":
                self.fleet_note.setText("Reading the TRENT print...")
                set_warn(self.fleet_note, False)
            self._reading.add(kind)

            def work(kind=kind, token=token, paths=paths) -> None:
                try:
                    result = choices.read_trents(paths) if kind == "trent" else choices.read_xmls(paths)
                    self.q.put(("inputs", kind, token, result, None))
                except Exception as exc:              # noqa: BLE001 - shown in the log and the note (unexpected
                    #                                    ones in the error log, never in Python's words)
                    failed = "The TRENT print could not be read" if kind == "trent" else "The XML could not be read"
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
            self._load_groups()
            for start in (result[3] if result and not error else []):
                QTimer.singleShot(200, lambda st=start: self.window_.rules_reminder(st))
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
                    self.log_line(f"TRENT print: {error}", "error")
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
        previous = {f: b.isChecked() for f, b in self.fleet_boxes.items()}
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

    def showEvent(self, event) -> None:    # noqa: N802 (Qt's name)
        super().showEvent(event)
        self.refresh_lists()

    def changeEvent(self, event) -> None:    # noqa: N802 (Qt's name)
        super().changeEvent(event)
        if event.type() == QEvent.Type.ActivationChange and self.isActiveWindow() and self.isVisible():
            self.refresh_lists()                     # (back from Settings: Fleet data or Corridors may have changed)

    def refresh_lists(self) -> None:
        """The fleets and the corridors again from Settings (Fleet data, Corridors), as they are now; nothing is
        rebuilt when they have not changed."""
        if self._quiet or self.running:
            return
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
        current = corridor.currentText()
        names = [g.name for g in self._groups]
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
            w.setEnabled(week)

    def _seat_kind_changed(self) -> None:
        self._seat_window_changed()
        self._update_name_hint()

    def _seat_window_changed(self) -> None:
        from rstools.statspack.seats import JOURNEY
        on = self.seat_window.isChecked()
        journey = self.seat_kinds[JOURNEY].isChecked()
        for w in (self.seat_from, self.seat_to, self.seat_station, *self.seat_dirs.values()):
            w.setEnabled(on)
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

    def _pick_days(self, key: str) -> None:
        pick = {"all": range(7), "weekdays": range(5), "weekend": (5, 6), "none": ()}[key]
        self.days.set_chosen([str(d) for d in pick])
        self._days_changed()

    def _update_day_note(self) -> None:
        text, info = choices.day_note(self._mode, [int(k) for k in self.days.chosen()], self.print_days,
                                      self.xml_days, self.train_days)
        self.day_note.setText(text)
        set_warn(self.day_note, bool(text) and not info)

    def _update_name_hint(self) -> None:
        if getattr(self, "_quiet", False) or not hasattr(self, "out_name"):
            return
        st = self._state()
        self.out_name.setPlaceholderText(choices.name_hint(self._mode, self._prints, st["files"],
                                                           [int(k) for k in self.days.chosen()],
                                                           choices.mileage_state(st), choices.seat_state(st)))

    # ================================================================================================ the run
    def run(self) -> None:
        if self.running:
            return
        if self._mode not in ("packs", "summary", "summaries") and self._trent_pending():
            self._run_when_read = True               # the fleets ticked are known once the print is read (Load
            self.status.setText("Reading the TRENT print...")   # and run straight after start-up, or F5)
            return
        self._run_when_read = False
        state = self._state()
        fleets = self.fleets()
        problem = choices.check(state, fleets, "before")
        if problem:
            QMessageBox.warning(self, TITLE, problem)
            return
        if not folder_ready(self, TITLE, state["output_dir"].strip().strip('"')):
            return
        problem = choices.check(state, fleets, "after")
        if problem:
            QMessageBox.warning(self, TITLE, problem)
            return
        files, opts, extra = choices.run_args(state, fleets)
        mode = state["mode"]
        for kind, path in choices.recent_files(state):
            self.window_.add_recent(kind, path)
        self.save_settings()
        self.window_.save_app_settings()
        self.running = True
        self.outputs = []
        for b in (self.open_out, self.open_dir):
            b.setEnabled(False)
        self.run_bar.run.setEnabled(False)
        self.task_box.setEnabled(False)                 # (no task change while a run goes)
        self.run_bar.stop.setEnabled(True)
        self.run_bar.bar.setValue(0)
        self.log.clear()
        self.q.reset()
        self._started = time.monotonic()
        self.status.setText("Working...")
        self.window_.host.running(True)
        self.window_.host.progress(0.0)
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
                    q.put(("log", "WARNING: " + msg, "warn"))
                q.put(("done", outs, warnings, summary))
            except Cancelled:
                return                            # (Stop: the queue has said 'stopped' already)
            except StatsPackError as exc:
                q.put(("error", str(exc)))
            except Exception as exc:              # noqa: BLE001 - shown, and in the error log
                q.put(("error", errorlog.describe(exc)))
        workers.start(work)

    def _trent_pending(self) -> bool:
        """A TRENT print is being read, or is about to be (typing in its box has just paused)."""
        timer = self._timers.get("read_trent")
        return "trent" in self._reading or (timer is not None and timer.isActive())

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

    def _finish(self, how: str) -> None:
        self.running = False
        self.run_bar.run.setEnabled(True)
        self.task_box.setEnabled(True)                 # (no task change while a run goes)
        self.run_bar.stop.setEnabled(False)
        if how == "done":
            self.run_bar.bar.setValue(1000)
        self.window_.host.running(False)
        self.window_.host.clear(keep_failed=how == "failed")
        self.status.setText({"done": run_texts.took(time.monotonic() - self._started), "stopped": run_texts.STOPPED,
                             "failed": run_texts.FAILED}[how])

    def _missing(self, flagged: List[str]) -> None:
        for m in flagged:
            self.log_line("Missing day: " + m, "warn")
        if self.window_.isActiveWindow():
            QMessageBox.warning(self, TITLE, choices.missing_days_text(flagged))

    def _done(self, outs: List[str], warnings: List[str], summary: str) -> None:
        from rstools.fsutil import excel_warning
        self._finish("done")
        self.outputs = list(outs)
        self.log_line(summary, "ok")
        for p in outs:
            self.log_line(f"Saved: {p}", "ok")
        self.open_out.setEnabled(bool(outs))
        self.open_dir.setEnabled(bool(outs))
        note = f"\n\n{plural(len(warnings), 'warning')} - see the log." if warnings else ""
        long_warn = excel_warning(outs)
        if long_warn:
            self.log_line("WARNING: " + long_warn, "warn")
            note += f"\n\n{long_warn}"
        self.window_.open_outputs(outs)
        self.window_.notify_done("Stats Pack finished", summary)
        self.action_bar.result.say(summary, "\n".join(outs) + note, bool(note))

    def _stopped(self, saved: Sequence[str] = ()) -> None:
        self._finish("stopped")
        if saved:                                 # (the stop came after the run had saved these)
            self.status.setText(run_texts.stopped(saved))
            for path in saved:
                self.log_line("Saved before the stop: " + path, "warn")
        else:
            self.log_line("Stopped: nothing was saved.", "warn")

    def _failed(self, text: str) -> None:
        self._finish("failed")
        self.log_line("ERROR: " + text, "error")
        self.window_.notify_done("Stats Pack failed", (text.splitlines() or ["Failed"])[0], False)
        if self.window_.isActiveWindow():
            QMessageBox.warning(self, TITLE, text)

    def close_page(self) -> None:
        if self.running:
            self.q.stop()
        self.save_settings()


__all__ = ["StatsTab"]
