"""Side by side's list of trains as a model (Qt asks for only the rows in view, so a long list shows at once): its
confirmed mark, group, train and result columns, each row shaded by its state, a train updated by the last refresh in
bold and starred. The rows and their texts are the shared ones (rstools.sidebyside.listing). The list and the details
pane say in words why they are empty (HintTree, HintTreeWidget)."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable, Dict, List, Optional

from PySide6.QtCore import QAbstractTableModel, QModelIndex, QPersistentModelIndex, Qt
from PySide6.QtGui import QBrush, QFont, QPainter, QPalette
from PySide6.QtWidgets import QTreeView, QTreeWidget, QWidget

from rstools.sidebyside.specs import TICK

HEADINGS = (TICK, "Group", "Train", "Result")          # the first: the confirmed mark (look item 40: it had no name)
MARK_TIP = "Confirmed. Click a train's mark (or press Space) to confirm it or take the confirmed mark off."
ROW_MARK_TIP = "Click to mark this train as confirmed, or to take off the confirmed mark (Space)."
KEY_ROLE = Qt.ItemDataRole.UserRole
NO_PARENT = QModelIndex()


@dataclass
class Row:
    key: str
    tick: str
    group: str
    label: str
    status: str
    state: str
    fresh: bool


class TrainList(QAbstractTableModel):
    def __init__(self, brush: Callable[[str], Optional[QBrush]], parent=None) -> None:
        super().__init__(parent)
        self.rows: List[Row] = []
        self.where: Dict[str, int] = {}
        self.brush = brush
        self.headings = list(HEADINGS)
        self.words: Callable[[str], str] = lambda text: text      # a tooltip said for what the task lists (the tab)

    def set_item_heading(self, text: str) -> None:
        """The name column's heading: Train, or Item for a task that lists other things."""
        if self.headings[2] != text:
            self.headings[2] = text
            self.headerDataChanged.emit(Qt.Orientation.Horizontal, 2, 2)

    # -------------------------------------------------------------------------------------- the model's answers
    def rowCount(self, parent: Any = NO_PARENT) -> int:
        return 0 if parent.isValid() else len(self.rows)

    def columnCount(self, parent: Any = NO_PARENT) -> int:
        return 0 if parent.isValid() else len(HEADINGS)

    def headerData(self, section: int, orientation, role: int = Qt.ItemDataRole.DisplayRole):
        if orientation == Qt.Orientation.Horizontal and role == Qt.ItemDataRole.DisplayRole:
            return self.headings[section]
        if orientation == Qt.Orientation.Horizontal and role == Qt.ItemDataRole.ToolTipRole and section == 0:
            return self.words(MARK_TIP)
        return None

    def data(self, index: "QModelIndex | QPersistentModelIndex", role: int = Qt.ItemDataRole.DisplayRole):
        if not index.isValid():
            return None
        row = self.rows[index.row()]
        col = index.column()
        if role == Qt.ItemDataRole.DisplayRole:
            return (row.tick, row.group, ("* " if row.fresh else "") + row.label, row.status)[col]
        if role == KEY_ROLE:
            return row.key
        if role == Qt.ItemDataRole.BackgroundRole:
            return self.brush(row.state)
        if role == Qt.ItemDataRole.FontRole and col == 2 and row.fresh:
            font = QFont()
            font.setBold(True)
            return font
        if role == Qt.ItemDataRole.ToolTipRole and col == 0:
            return self.words(ROW_MARK_TIP)
        return None

    # -------------------------------------------------------------------------------------- the tab's calls
    def set_rows(self, rows: List[Row]) -> None:
        self.beginResetModel()
        self.rows = rows
        self.where = {r.key: i for i, r in enumerate(rows)}
        self.endResetModel()

    def clear(self) -> None:
        self.set_rows([])

    def row_of(self, key: Optional[str]) -> int:
        return self.where.get(key, -1) if key else -1

    def key_at(self, row: int) -> str:
        return self.rows[row].key if 0 <= row < len(self.rows) else ""

    def keys(self) -> List[str]:
        return [r.key for r in self.rows]

    def set_tick(self, key: str, tick: str) -> None:
        r = self.row_of(key)
        if r >= 0:
            self.rows[r].tick = tick
            at = self.index(r, 0)
            self.dataChanged.emit(at, at, [Qt.ItemDataRole.DisplayRole])

    def restyle(self) -> None:
        """The rows' shading again (after a change of theme)."""
        if self.rows:
            self.dataChanged.emit(self.index(0, 0), self.index(len(self.rows) - 1, len(HEADINGS) - 1),
                                  [Qt.ItemDataRole.BackgroundRole])


def _draw_hint(viewport: QWidget, text: str) -> None:
    """Words in an empty list or pane: centred near its top, in the theme's placeholder colour, wrapped."""
    painter = QPainter(viewport)
    painter.setPen(viewport.palette().color(QPalette.ColorRole.PlaceholderText))
    rect = viewport.rect().adjusted(16, 20, -16, -12)
    painter.drawText(rect, int(Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop)
                     | int(Qt.TextFlag.TextWordWrap), text)
    painter.end()


class HintTree(QTreeView):
    """The train list: while it is empty it says why (before a run, nothing found, nothing under the filter)."""

    hint = ""

    def set_hint(self, text: str) -> None:
        if text != self.hint:
            self.hint = text
            self.setAccessibleDescription(text)
            self.viewport().update()

    def paintEvent(self, event) -> None:
        super().paintEvent(event)
        model = self.model()
        if self.hint and (model is None or model.rowCount() == 0):
            _draw_hint(self.viewport(), self.hint)


class HintTreeWidget(QTreeWidget):
    """The details pane: while it is empty it says what it shows."""

    hint = ""

    def set_hint(self, text: str) -> None:
        if text != self.hint:
            self.hint = text
            self.setAccessibleDescription(text)
            self.viewport().update()

    def paintEvent(self, event) -> None:
        super().paintEvent(event)
        if self.hint and self.topLevelItemCount() == 0:
            _draw_hint(self.viewport(), self.hint)
