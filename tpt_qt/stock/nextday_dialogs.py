"""Berthing charts > Road ends... (which end of each platform or road is closed, for working out next-day workings
from the berths), Name the date splits... (the names a date split's tabs carry, and the colour of their changes)
Activity colours... (the fill for each kind of missing activity) and Berthing rules... (the TPRs and rule books
read, and the fill for each kind of broken rule). The rules are rstools.berthing.nextday's, rstools.datesplit's,
rstools.berthing.activities' and rstools.berthing.rules'."""
from __future__ import annotations

from typing import Any, Dict, List, Optional, Sequence, Tuple

from PySide6.QtWidgets import (QComboBox, QDialog, QFormLayout, QHBoxLayout, QLabel, QLineEdit, QPushButton,
                               QTableWidget, QTableWidgetItem)

from rstools.filetypes import dialog_filter
from rstools.berthing.nextday import CLOSED, RoadEnd
from rstools.datesplit import Span
from tpt_qt import APP_TITLE
from tpt_qt.widgets import ColourPicker, dialog_buttons, dialog_layout, fit_table, sure

ROAD_ENDS_INTRO = ("Units leave a road in the order they stand, so working out next-day workings from the berths "
                   "needs to know which end of each platform or road is closed. Each is guessed from the berthing "
                   "chart's LE and CE notes, Network Rail's track model (buffer stops) or the trains using it. "
                   "Change any that are wrong: your choice is kept for every run.")
AS_GUESSED = "As guessed"
DATE_SPLITS_INTRO = ("The timetable's diagrams change on these dates. Each part's tabs are named with its dates "
                     "unless you give it a name here (for example Autumn A). Names are kept for next time. Point at "
                     "a part to see what changes in it.")


def _bar(dlg: QDialog, ok_text: str = "OK") -> QHBoxLayout:
    bar = QHBoxLayout()
    bar.addStretch(1)
    bar.addWidget(dialog_buttons(dlg, ok_text))
    return bar


def _fit(table: QTableWidget, most: int = 480) -> None:
    """The table's columns fitted to their words (headings never cut short), and the table as wide as that."""
    fit_table(table, most=most)
    wide = sum(table.columnWidth(c) for c in range(table.columnCount())) + 2 * table.frameWidth() + 24
    table.setMinimumWidth(min(max(wide, table.minimumWidth()), 1100))


class RoadEndsDialog(QDialog):
    """`roads` from nextday.road_ends. `result_` after OK: {(TIPLOC, road): closed end} for the roads listed
    (a road left as guessed is not in it), else None."""

    def __init__(self, parent, roads: Sequence[RoadEnd]) -> None:
        super().__init__(parent)
        self.roads = list(roads)
        self.result_: Optional[Dict[Tuple[str, str], Optional[str]]] = None
        self.setWindowTitle(f"{APP_TITLE} - Road ends")
        lay = dialog_layout(self)
        text = QLabel(ROAD_ENDS_INTRO)
        text.setWordWrap(True)
        lay.addWidget(text)
        self.table = QTableWidget(len(self.roads), 4)
        self.table.setAccessibleName("Road ends")
        self.table.setHorizontalHeaderLabels(["Location", "Platform or road", "Guessed", "Use"])
        self.table.verticalHeader().setVisible(False)
        self.table.setMinimumSize(720, 360)
        self.choices: List[QComboBox] = []
        for row, road in enumerate(self.roads):
            for col, text_ in enumerate((road.name, road.road, road.guess_words())):
                item = QTableWidgetItem(text_)
                item.setFlags(item.flags() & ~item.flags().ItemIsEditable)
                self.table.setItem(row, col, item)
            combo = QComboBox()
            combo.setAccessibleName(f"Ends of {road.name} {road.road}")
            combo.addItem(AS_GUESSED, None)
            for key, words in CLOSED.items():
                combo.addItem(words, key)
            if road.set_to is not None:
                combo.setCurrentIndex(combo.findData(road.set_to))
            self.table.setCellWidget(row, 3, combo)
            self.choices.append(combo)
        _fit(self.table)
        if not self.roads:
            text.setText("No units berth on a named platform or road in this XML, so there are no ends to set.")
        lay.addWidget(self.table, 1)
        tools = QHBoxLayout()
        reset = QPushButton("Back to built-in")
        reset.setToolTip("Use the guessed ends for every road listed.")
        reset.clicked.connect(self._all_guessed)
        tools.addWidget(reset)
        tools.addLayout(_bar(self))
        lay.addLayout(tools)

    def _all_guessed(self) -> None:
        if sure(self, "Use the guessed ends for every road listed?\n\nThe ends you set are forgotten."):
            for combo in self.choices:
                combo.setCurrentIndex(0)
            self.accept()

    def accept(self) -> None:
        self.result_ = {(r.loc, r.road): c.currentData() for r, c in zip(self.roads, self.choices)}
        super().accept()


class DateSplitsDialog(QDialog):
    """`spans` from engine.describe_date_splits; `names`: the names kept (a part's dates -> name); `details`: what
    each part changes (engine.SplitInfo by its dates). `result_` after OK: the names typed for the spans listed
    (blank: its dates), else None."""

    def __init__(self, parent, spans: Sequence[Span], names: Dict[str, str],
                 details: Optional[Dict[str, Any]] = None, colours: Optional[Dict[str, str]] = None) -> None:
        super().__init__(parent)
        self.spans = list(spans)
        self.result_: Optional[Dict[str, str]] = None
        self.colours_: Optional[Dict[str, str]] = None     # after OK: each part's colour (not the main part's)
        self.pickers: Dict[str, ColourPicker] = {}
        self.setWindowTitle(f"{APP_TITLE} - Date splits")
        lay = dialog_layout(self)
        text = QLabel(DATE_SPLITS_INTRO if len(self.spans) > 1 else
                      "This timetable has no date splits: its diagrams are the same on every date it runs.")
        text.setWordWrap(True)
        lay.addWidget(text)
        self.boxes: List[QLineEdit] = []
        if len(self.spans) > 1:
            self.table = QTableWidget(len(self.spans), 7)
            self.table.setAccessibleName("Date splits")
            self.table.setHorizontalHeaderLabels(["Runs", "Name", "Colour of its changes", "Kind", "Differ",
                                                  "Likely cause", "Service groups"])
            self.table.verticalHeader().setVisible(False)
            self.table.setMinimumHeight(40 + 34 * len(self.spans))
            for row, span in enumerate(self.spans):
                info = (details or {}).get(span.dates())
                self._text(row, 0, span.dates(), info)
                box = QLineEdit(names.get(span.dates(), ""))
                box.setAccessibleName(f"Name for {span.dates()}")
                box.setMaxLength(40)
                box.setPlaceholderText(span.dates())
                self.table.setCellWidget(row, 1, box)
                self.boxes.append(box)
                if info is not None:
                    for col, text in ((3, info.kind_text()), (4, info.count_text()), (5, info.cause),
                                      (6, info.groups_text(most=4))):
                        self._text(row, col, text, info)
                if colours and span.dates() in colours:
                    pick = ColourPicker(colours[span.dates()])
                    pick.combo.setAccessibleName(f"Colour for {span.dates()}")
                    self.table.setCellWidget(row, 2, pick)
                    self.pickers[span.dates()] = pick
            _fit(self.table)
            name_width = self.fontMetrics().horizontalAdvance("00/00/00 to 00/00/00") + 32
            if self.table.columnWidth(1) < name_width:        # (the placeholder dates shown whole)
                self.table.setColumnWidth(1, name_width)
                wide = sum(self.table.columnWidth(c) for c in range(7)) + 2 * self.table.frameWidth() + 24
                self.table.setMinimumWidth(min(wide, 1100))
            lay.addWidget(self.table, 1)
        lay.addLayout(_bar(self))

    def _text(self, row: int, col: int, text: str, info) -> None:
        """A cell that cannot be edited, with the part's full detail as its tooltip."""
        item = QTableWidgetItem(text)
        item.setFlags(item.flags() & ~item.flags().ItemIsEditable)
        if info is not None:
            item.setToolTip(info.detail())
        self.table.setItem(row, col, item)

    def accept(self) -> None:
        self.result_ = {s.dates(): b.text().strip() for s, b in zip(self.spans, self.boxes)}
        self.colours_ = {k: p.value for k, p in self.pickers.items()}
        super().accept()


class ActivityColoursDialog(QDialog):
    """The colour each kind of missing activity is filled in on a berthing chart. `colours`: the planner's (a kind
    left out takes the built-in). `result_` after OK: every kind's colour, else None."""

    def __init__(self, parent, colours: Dict[str, str]) -> None:
        super().__init__(parent)
        from rstools.berthing.activities import COLOURS, KIND_NAMES
        self.result_: Optional[Dict[str, str]] = None
        self.setWindowTitle(f"{APP_TITLE} - Activity colours")
        lay = dialog_layout(self)
        text = QLabel("The fill for each unit whose diagram is missing an activity of this kind.")
        text.setWordWrap(True)
        lay.addWidget(text)
        form = QFormLayout()
        self.pickers: Dict[str, ColourPicker] = {}
        for kind, built_in in COLOURS.items():
            pick = ColourPicker(colours.get(kind) or built_in)
            pick.combo.setAccessibleName(f"{KIND_NAMES[kind]} colour")
            form.addRow(KIND_NAMES[kind], pick)
            self.pickers[kind] = pick
        lay.addLayout(form)
        reset = QPushButton("Back to built-in")
        reset.clicked.connect(self._built_in)
        tools = QHBoxLayout()
        tools.addWidget(reset)
        tools.addLayout(_bar(self))
        lay.addLayout(tools)

    def _built_in(self) -> None:
        from rstools.berthing.activities import COLOURS
        if sure(self, "Put every activity colour back to the built-in one?"):
            for kind, pick in self.pickers.items():
                pick.set(COLOURS[kind])
            self.accept()

    def accept(self) -> None:
        self.result_ = {k: p.value for k, p in self.pickers.items()}
        super().accept()


RULES_INTRO = ("Units are checked against the berthing chart's own notes and capacities, and against the rules of "
               "each TPR (PDF) or rule book (Word) added here: attaching or detaching where it is not allowed, more "
               "cars on a road than it holds, a road blocked by another's units, and 12-car Class 700s where they "
               "must not be planned. The files are read when the chart or list is made, never kept in the app.")


class BerthingRulesDialog(QDialog):
    """The TPRs and rule books berthing rules are read from, and the colour each kind of broken rule is filled in
    (rstools.berthing.rules). `result_` after OK: (files, colours), else None."""

    def __init__(self, parent, files: Sequence[str], colours: Dict[str, str]) -> None:
        super().__init__(parent)
        from PySide6.QtWidgets import QListWidget
        from rstools.berthing.rules import RULE_COLOURS, RULE_NAMES
        self.result_: Optional[Tuple[List[str], Dict[str, str]]] = None
        self.setWindowTitle(f"{APP_TITLE} - Berthing rules")
        lay = dialog_layout(self)
        text = QLabel(RULES_INTRO)
        text.setWordWrap(True)
        lay.addWidget(text)
        self.files = QListWidget()
        self.files.setAccessibleName("TPRs and rule books")
        self.files.addItems(list(files))
        lay.addWidget(self.files)
        add = QPushButton("Add files...")
        add.clicked.connect(self._add)
        remove = QPushButton("Remove")
        remove.clicked.connect(self._remove)
        row = QHBoxLayout()
        row.addWidget(add)
        row.addWidget(remove)
        row.addStretch(1)
        lay.addLayout(row)
        form = QFormLayout()
        self.pickers: Dict[str, ColourPicker] = {}
        for kind, built_in in RULE_COLOURS.items():
            pick = ColourPicker(colours.get(kind) or built_in)
            pick.combo.setAccessibleName(f"{RULE_NAMES[kind]} colour")
            form.addRow(RULE_NAMES[kind], pick)
            self.pickers[kind] = pick
        lay.addLayout(form)
        reset = QPushButton("Back to built-in")
        reset.setToolTip("The built-in colours. The files are kept.")
        reset.clicked.connect(self._built_in)
        tools = QHBoxLayout()
        tools.addWidget(reset)
        tools.addLayout(_bar(self))
        lay.addLayout(tools)

    def paths(self) -> List[str]:
        return [self.files.item(i).text() for i in range(self.files.count())]

    def add_paths(self, paths: Sequence[str]) -> None:
        have = set(self.paths())
        self.files.addItems([p for p in paths if p and p not in have and p.lower().endswith((".pdf", ".docx"))])

    def _add(self) -> None:
        from PySide6.QtWidgets import QFileDialog
        paths, _f = QFileDialog.getOpenFileNames(self, "TPRs and rule books", "",
                                                 dialog_filter("rules"))
        self.add_paths(paths)

    def _remove(self) -> None:
        for item in self.files.selectedItems():
            self.files.takeItem(self.files.row(item))

    def _built_in(self) -> None:
        from rstools.berthing.rules import RULE_COLOURS
        if not sure(self, "Put every rule's colour back to the built-in one?\n\nThe files stay as listed."):
            return
        for kind, pick in self.pickers.items():
            pick.set(RULE_COLOURS[kind])
        self.accept()

    def accept(self) -> None:
        self.result_ = (self.paths(), {k: p.value for k, p in self.pickers.items()})
        super().accept()
