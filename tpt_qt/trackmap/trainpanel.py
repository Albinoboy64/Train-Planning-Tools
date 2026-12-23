"""The panel beside the network for the train clicked: its headcode, operator and journey in a line or two, then
every timing point of its journey (planned times, and for a real train the times Network Rail reported and how
late), the point it is at or last passed picked. Its words and rows come from the backend (rstools.livefeed.onmap,
rstools.trackmap.route); this only shows them."""
from __future__ import annotations

from typing import List, Optional, Sequence, Tuple

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtWidgets import (QAbstractItemView, QFrame, QHBoxLayout, QHeaderView, QLabel, QPushButton, QScrollArea,
                               QSizePolicy, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget)

PANEL_LEAST, PANEL_MOST = 430, 560       # its width
COLUMNS = ("Location", "Plat", "Planned", "Actual", "Late")
PLANNED_COLUMNS = COLUMNS[:3]            # a planned train has no actual times


class TrainPanel(QWidget):
    """`closed()`: the panel's Close was pressed; `followChanged(on)`: Keep in view ticked or not."""

    closed = Signal()
    followChanged = Signal(bool)
    shown = Signal(bool)                     # shown or hidden (the area it scrolls in goes with it)

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setAccessibleName("Train details")
        self.setMinimumWidth(PANEL_LEAST)               # (the journey's columns whole: a place's name, its
        self.setMaximumWidth(PANEL_MOST)                # arrival and departure, the times reported, how late)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(8, 8, 8, 8)
        self.title = QLabel("")
        self.title.setProperty("role", "title")
        self.title.setWordWrap(True)
        self.title.setAccessibleName("Train")
        self.summary = QLabel("")
        self.summary.setWordWrap(True)
        self.summary.setAccessibleName("Train summary")
        self.table = QTableWidget(0, len(COLUMNS))
        self.table.setAccessibleName("Train journey")
        self.table.setHorizontalHeaderLabels(list(COLUMNS))
        self.table.verticalHeader().setVisible(False)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        head = self.table.horizontalHeader()
        head.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        for i in range(1, len(COLUMNS)):
            head.setSectionResizeMode(i, QHeaderView.ResizeMode.ResizeToContents)
        buttons = QHBoxLayout()
        self.follow = QPushButton("Keep in view")
        self.follow.setCheckable(True)
        self.follow.setAccessibleName("Keep the train in view")
        self.follow.toggled.connect(self.followChanged.emit)
        close = QPushButton("Close")
        close.setAccessibleName("Close the train details")
        close.clicked.connect(self.closed.emit)
        buttons.addWidget(self.follow)
        buttons.addStretch(1)
        buttons.addWidget(close)
        lay.addWidget(self.title)
        lay.addWidget(self.summary)
        lay.addWidget(self.table, 1)
        lay.addLayout(buttons)
        self.key: Optional[tuple] = None                # what is shown (to keep the row picked as it refreshes)
        self._rows: List[Tuple[str, ...]] = []
        self._columns: Tuple[str, ...] = tuple(COLUMNS)

    def show_train(self, key: tuple, title: str, summary: Sequence[str], rows: Sequence[Tuple[str, ...]],
                   at: Optional[int] = None, columns: Sequence[str] = COLUMNS) -> None:
        """Show a train (or refresh it, when `key` is the one shown): rows of (place, platform, planned, actual,
        late); `at` the row it is at or last passed. Other tables (punctuality) give their own `columns`."""
        self.title.setText(title)
        self.summary.setText("\n".join(s for s in summary if s))
        if self._columns != tuple(columns):
            self._columns = tuple(columns)
            self._rows = []
            self.table.setColumnCount(len(columns))
            self.table.setHorizontalHeaderLabels(list(columns))
            head = self.table.horizontalHeader()
            head.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
            for i in range(1, len(columns)):
                head.setSectionResizeMode(i, QHeaderView.ResizeMode.ResizeToContents)
        self.follow.setVisible(key[0] in ("live", "plan"))
        rows = [tuple(r) + ("",) * (len(columns) - len(r)) for r in rows]
        if rows != self._rows:
            self._rows = rows
            self.table.setRowCount(len(rows))
            for i, row in enumerate(rows):
                for j, text in enumerate(row[:len(columns)]):
                    item = self.table.item(i, j)
                    if item is None:
                        item = QTableWidgetItem()
                        self.table.setItem(i, j, item)
                    item.setText(text)
                    item.setTextAlignment((Qt.AlignmentFlag.AlignLeft if j == 0 else Qt.AlignmentFlag.AlignCenter)
                                          | Qt.AlignmentFlag.AlignVCenter)
            self._fit_columns(columns, rows)
        if at is not None and 0 <= at < len(rows) and (key != self.key or self.table.currentRow() != at):
            self.table.selectRow(at)
            item = self.table.item(at, 0)
            if item is not None:
                self.table.scrollToItem(item, QAbstractItemView.ScrollHint.PositionAtCenter)
        self.key = key
        self.show()

    def _fit_columns(self, columns: Sequence[str], rows: Sequence[Tuple[str, ...]]) -> None:
        """Every column but the place's as wide as its widest text and the cell's padding (Qt's own sizing leaves
        the theme's padding out, so a time was cut short), the place's taking the rest."""
        metrics = self.table.fontMetrics()
        bold = self.table.horizontalHeader().fontMetrics()
        head = self.table.horizontalHeader()
        for j in range(1, len(columns)):
            widest = max([metrics.horizontalAdvance(r[j]) for r in rows if j < len(r)] + [0])
            head.setSectionResizeMode(j, QHeaderView.ResizeMode.Fixed)
            head.resizeSection(j, max(widest, bold.horizontalAdvance(columns[j]) + 6) + 22)

    def setVisible(self, visible: bool) -> None:
        super().setVisible(visible)
        self.shown.emit(visible)

    def clear(self) -> None:
        self.key = None
        self._rows = []
        self.table.setRowCount(0)
        self.follow.setChecked(False)
        self.hide()


class PanelScroll(QScrollArea):
    """The panel, scrolled where the map is too low for all of it (a small window); there only while the panel is."""

    def __init__(self, panel: TrainPanel, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.panel = panel
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setWidgetResizable(True)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setWidget(panel)
        self.viewport().setAutoFillBackground(False)
        panel.setAutoFillBackground(False)
        self.setMinimumWidth(PANEL_LEAST)
        self.setMaximumWidth(PANEL_MOST)
        self.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Preferred)
        panel.shown.connect(self.setVisible)
        self.hide()

    def sizeHint(self) -> QSize:
        return self.panel.sizeHint()

    def minimumSizeHint(self) -> QSize:
        return QSize(PANEL_LEAST, 0)


__all__ = ["PanelScroll", "TrainPanel"]
