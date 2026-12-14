"""Berthing charts > Road ends... (which end of each platform or road is closed, for working out next-day workings
from the berths) and Name the date splits... (the names a date split's tabs carry). The rules are
rstools.berthing.nextday's and rstools.datesplit's."""
from __future__ import annotations

from typing import Any, Dict, List, Optional, Sequence, Tuple

from PySide6.QtWidgets import (QComboBox, QDialog, QHBoxLayout, QLabel, QLineEdit, QPushButton, QTableWidget,
                               QTableWidgetItem)

from rstools.berthing.nextday import CLOSED, RoadEnd
from rstools.datesplit import Span
from tpt_qt import APP_TITLE
from tpt_qt.widgets import dialog_buttons, dialog_layout, fit_table

ROAD_ENDS_INTRO = ("Units leave a road in the order they stand, so working out next-day workings from the berths "
                   "needs to know which end of each platform or road is closed. Each is guessed from Network Rail's "
                   "track model (buffer stops) or from the trains using it. Change any that are wrong: your choice "
                   "is kept for every run.")
AS_GUESSED = "As guessed"
DATE_SPLITS_INTRO = ("The timetable's diagrams change on these dates. Each part's tabs are named with its dates "
                     "unless you give it a name here (for example Autumn A). Names are kept for next time.")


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
        for combo in self.choices:
            combo.setCurrentIndex(0)

    def accept(self) -> None:
        self.result_ = {(r.loc, r.road): c.currentData() for r, c in zip(self.roads, self.choices)}
        super().accept()


class DateSplitsDialog(QDialog):
    """`spans` from engine.describe_date_splits; `names`: the names kept (a part's dates -> name); `details`: what
    each part changes (engine.SplitInfo by its dates). `result_` after OK: the names typed for the spans listed
    (blank: its dates), else None."""

    def __init__(self, parent, spans: Sequence[Span], names: Dict[str, str],
                 details: Optional[Dict[str, Any]] = None) -> None:
        super().__init__(parent)
        self.spans = list(spans)
        self.result_: Optional[Dict[str, str]] = None
        self.setWindowTitle(f"{APP_TITLE} - Date splits")
        lay = dialog_layout(self)
        text = QLabel(DATE_SPLITS_INTRO if len(self.spans) > 1 else
                      "This timetable has no date splits: its diagrams are the same on every date it runs.")
        text.setWordWrap(True)
        lay.addWidget(text)
        self.boxes: List[QLineEdit] = []
        if len(self.spans) > 1:
            self.table = QTableWidget(len(self.spans), 3)
            self.table.setAccessibleName("Date splits")
            self.table.setHorizontalHeaderLabels(["Runs", "Name (blank: its dates)",
                                                  "Diagrams that differ, operator and service groups"])
            self.table.verticalHeader().setVisible(False)
            self.table.setMinimumSize(520, 40 + 34 * len(self.spans))
            for row, span in enumerate(self.spans):
                item = QTableWidgetItem(span.dates())
                item.setFlags(item.flags() & ~item.flags().ItemIsEditable)
                self.table.setItem(row, 0, item)
                box = QLineEdit(names.get(span.dates(), ""))
                box.setAccessibleName(f"Name for {span.dates()}")
                box.setMaxLength(40)
                box.setPlaceholderText(span.dates())
                self.table.setCellWidget(row, 1, box)
                self.boxes.append(box)
                info = (details or {}).get(span.dates())
                what = QTableWidgetItem(info.text(most=8) if info is not None else "")
                what.setFlags(what.flags() & ~what.flags().ItemIsEditable)
                if info is not None:
                    what.setToolTip(info.detail())
                self.table.setItem(row, 2, what)
            _fit(self.table)
            lay.addWidget(self.table, 1)
        lay.addLayout(_bar(self))

    def accept(self) -> None:
        self.result_ = {s.dates(): b.text().strip() for s, b in zip(self.spans, self.boxes)}
        super().accept()
