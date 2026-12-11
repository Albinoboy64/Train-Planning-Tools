"""Berthing charts > Road ends... (which end of each platform or road is closed, for working out next-day workings
from the berths) and Name the date splits... (the names a date split's tabs carry). The rules are
rstools.berthing.nextday's and rstools.datesplit's."""
from __future__ import annotations

from typing import Dict, List, Optional, Sequence, Tuple

from PySide6.QtWidgets import (QComboBox, QDialog, QHBoxLayout, QHeaderView, QLabel, QLineEdit, QPushButton,
                               QTableWidget, QTableWidgetItem, QVBoxLayout)

from rstools.berthing.nextday import CLOSED, RoadEnd
from rstools.datesplit import Span
from tpt_qt import APP_TITLE

ROAD_ENDS_INTRO = ("Units leave a road in the order they stand, so working out next-day workings from the berths "
                   "needs to know which end of each platform or road is closed. Each is guessed from Network Rail's "
                   "track model (buffer stops) or from the trains using it. Change any that are wrong: your choice "
                   "is kept for every run.")
AS_GUESSED = "As guessed"
DATE_SPLITS_INTRO = ("The timetable's diagrams change on these dates. Each part's tabs are named with its dates "
                     "unless you give it a name here (for example Autumn A). Names are kept for next time.")


def _bar(dlg: QDialog, ok_text: str = "OK") -> QHBoxLayout:
    bar = QHBoxLayout()
    ok, cancel = QPushButton(ok_text), QPushButton("Cancel")
    ok.setDefault(True)
    ok.clicked.connect(dlg.accept)
    cancel.clicked.connect(dlg.reject)
    bar.addStretch(1)
    bar.addWidget(ok)
    bar.addWidget(cancel)
    return bar


class RoadEndsDialog(QDialog):
    """`roads` from nextday.road_ends. `result_` after OK: {(TIPLOC, road): closed end} for the roads listed
    (a road left as guessed is not in it), else None."""

    def __init__(self, parent, roads: Sequence[RoadEnd]) -> None:
        super().__init__(parent)
        self.roads = list(roads)
        self.result_: Optional[Dict[Tuple[str, str], Optional[str]]] = None
        self.setWindowTitle(f"{APP_TITLE} - Road ends")
        lay = QVBoxLayout(self)
        text = QLabel(ROAD_ENDS_INTRO)
        text.setWordWrap(True)
        lay.addWidget(text)
        self.table = QTableWidget(len(self.roads), 4)
        self.table.setAccessibleName("Road ends")
        self.table.setHorizontalHeaderLabels(["Location", "Platform or road", "Guessed", "Use"])
        self.table.verticalHeader().setVisible(False)
        self.table.setMinimumSize(720, 360)
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        header.setStretchLastSection(True)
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
    """`spans` from engine.find_date_splits; `names`: the names kept (a part's dates -> name). `result_` after OK:
    the names typed for the spans listed (blank: its dates), else None."""

    def __init__(self, parent, spans: Sequence[Span], names: Dict[str, str]) -> None:
        super().__init__(parent)
        self.spans = list(spans)
        self.result_: Optional[Dict[str, str]] = None
        self.setWindowTitle(f"{APP_TITLE} - Date splits")
        lay = QVBoxLayout(self)
        text = QLabel(DATE_SPLITS_INTRO if len(self.spans) > 1 else
                      "This timetable has no date splits: its diagrams are the same on every date it runs.")
        text.setWordWrap(True)
        lay.addWidget(text)
        self.boxes: List[QLineEdit] = []
        if len(self.spans) > 1:
            self.table = QTableWidget(len(self.spans), 2)
            self.table.setAccessibleName("Date splits")
            self.table.setHorizontalHeaderLabels(["Runs", "Name (blank: its dates)"])
            self.table.verticalHeader().setVisible(False)
            self.table.setMinimumSize(520, 40 + 34 * len(self.spans))
            self.table.horizontalHeader().setStretchLastSection(True)
            self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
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
            lay.addWidget(self.table, 1)
        lay.addLayout(_bar(self))

    def accept(self) -> None:
        self.result_ = {s.dates(): b.text().strip() for s, b in zip(self.spans, self.boxes)}
        super().accept()
