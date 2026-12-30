"""The Timetable editor's tables: every train of a VPT or unit diagram of an XML, one train's calls or one diagram's
work, and the changes made."""
from __future__ import annotations

from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

from PySide6.QtCore import QAbstractTableModel, QModelIndex, QPersistentModelIndex, Qt
from PySide6.QtGui import QBrush, QColor, QFont

from rstools.naming import natural_key
from rstools.vptedit.doc import Change, Document, EditError, Field, Row
from rstools.vptedit.model import ALL_TIMES, CALL_NAMES, Call, Timetable, Train

Index = QModelIndex | QPersistentModelIndex
ROLE = Qt.ItemDataRole
ROOT = QModelIndex()
READ_ONLY = "Read from the file: it cannot be changed here."
Say = Callable[[str], object]


class _Table(QAbstractTableModel):
    """A table of rows given whole. `colours`: the window's colours, for what has been changed."""
    HEADS: Tuple[str, ...] = ()

    def __init__(self, colours: Callable[[], Dict[str, str]], parent=None) -> None:
        super().__init__(parent)
        self.colours = colours

    def columnCount(self, parent: Index = ROOT) -> int:
        return 0 if parent.isValid() else len(self.HEADS)

    def headerData(self, section: int, orientation: Qt.Orientation, role: int = ROLE.DisplayRole) -> Any:
        if orientation == Qt.Orientation.Horizontal and role == ROLE.DisplayRole and section < len(self.HEADS):
            return self.HEADS[section]
        return None

    def marked(self, role: int) -> Any:
        """How a changed cell is shown: shaded, and bold (so it does not rest on colour alone)."""
        if role == ROLE.BackgroundRole:
            return QBrush(QColor(self.colours()["d_changed"]))
        if role == ROLE.FontRole:
            font = QFont()
            font.setBold(True)
            return font
        return None

    def greyed(self) -> QBrush:
        return QBrush(QColor(self.colours()["muted"]))


class RowModel(_Table):
    """The trains or diagrams, those the search leaves, in the order of the column chosen. Typing in a cell changes
    one."""

    def __init__(self, fields: Sequence[Field], colours, edited: Callable[[], object], refused: Say, parent=None
                 ) -> None:
        super().__init__(colours, parent)
        self.fields = tuple(fields)
        self.HEADS = tuple(f.name for f in fields)
        self.tt: Optional[Document] = None
        self.rows: List[Any] = []
        self.changed: Dict[int, set] = {}
        self.ends: set = set()                            # (train, location, detail) of the calls changed
        self._words: Dict[int, str] = {}                  # each train's row in lower case, for the search
        self._edited, self._refused = edited, refused
        self._find, self._only = "", False
        self._sort = (-1, Qt.SortOrder.AscendingOrder)

    def rowCount(self, parent: Index = ROOT) -> int:
        return 0 if parent.isValid() else len(self.rows)

    def flags(self, index: Index) -> Qt.ItemFlag:
        flags = super().flags(index)
        return flags | Qt.ItemFlag.ItemIsEditable if index.isValid() and self.fields[index.column()].edit else flags

    def headerData(self, section: int, orientation: Qt.Orientation, role: int = ROLE.DisplayRole) -> Any:
        if orientation == Qt.Orientation.Horizontal and role == ROLE.ToolTipRole and not self.fields[section].edit:
            return READ_ONLY
        return super().headerData(section, orientation, role)

    def data(self, index: Index, role: int = ROLE.DisplayRole) -> Any:
        if not index.isValid() or self.tt is None:
            return None
        t, f = self.rows[index.row()], self.fields[index.column()]
        if role in (ROLE.DisplayRole, ROLE.EditRole):
            return t.shown(f.key, self.tt.places)
        if role in (ROLE.BackgroundRole, ROLE.FontRole):
            what = self.changed.get(t.n, ())
            if f.name in what or what and f.key in END and (ALL_TIMES in what or (
                    t.n, t.shown(END[f.key], self.tt.places), CALL_NAMES[f.key]) in self.ends):
                return self.marked(role)
        if role == ROLE.ForegroundRole and not f.edit:
            return self.greyed()
        return None

    def setData(self, index: Index, value: Any, role: int = ROLE.EditRole) -> bool:
        if role != ROLE.EditRole or self.tt is None or not index.isValid():
            return False
        t, f = self.rows[index.row()], self.fields[index.column()]
        if str(value).strip() == t.shown(f.key, self.tt.places):
            return True
        try:
            self.tt.set_field([t], f.key, str(value), f"{self.tt.row_name(t.n)}: {f.words}")
        except EditError as exc:
            self._refused(str(exc))
            return False
        self._edited()
        return True

    # ------------------------------------------------------------------------------------------- what the page sets
    def show(self, tt: Optional[Document]) -> None:
        self.tt = tt
        self._words.clear()
        self._find, self._only = "", False
        self.refresh(tt.changes() if tt is not None else [])

    def refresh(self, changes: Sequence[Change]) -> None:
        """After a change: the rows looked for again. `changes`: all that differs from the file now."""
        before, self.changed = self.changed, {}
        for c in changes:
            self.changed.setdefault(c.train, set()).add("" if c.place else c.what)
        self.ends = {(c.train, c.place, c.what) for c in changes if c.place}
        for n in (*before, *self.changed):               # (one changed back reads as it did in the file)
            self._words.pop(n, None)
        self._arrange(keep=True)

    def forget_words(self) -> None:
        """After an undo: any row may read as it did before."""
        self._words.clear()

    def look_for(self, text: str, only_changed: bool) -> None:
        self._find, self._only = text.casefold(), only_changed
        self._arrange()

    def _row_words(self, t: Row) -> str:
        got = self._words.get(t.n)
        if got is None and self.tt is not None:
            got = self._words[t.n] = "\n".join(t.shown(f.key, self.tt.places) for f in self.fields).casefold()
        return got or ""

    def sort(self, column: int, order: Qt.SortOrder = Qt.SortOrder.AscendingOrder) -> None:
        self._sort = (column, order)
        self._arrange()

    def _arrange(self, keep: bool = False) -> None:
        """The rows to list, in order. `keep`: while they are the same ones they stay where they are, so a value typed
        in the column sorted by does not move its row from under the planner."""
        trains: List[Any] = list(self.tt.rows) if self.tt is not None else []
        if self._only:
            trains = [t for t in trains if t.n in self.changed]
        looked = self._find.split()
        if looked and self.tt is not None:
            days = {t.n: t.shown("days", self.tt.places).casefold() for t in trains}
            runs = [w for w in looked if w in days.values()]          # ('sx' is a train that runs SX, not MSX)
            rest = [w for w in looked if w not in runs]
            trains = [t for t in trains if all(days[t.n] == w for w in runs)
                      and all(w in self._row_words(t) for w in rest)]
        column, order = self._sort
        at = {t.n: i for i, t in enumerate(self.rows)}
        same = len(at) == len(trains) and all(t.n in at for t in trains)
        if keep and same:
            trains.sort(key=lambda t: at[t.n])
        elif 0 <= column < len(self.fields):
            f = self.fields[column]

            def key(t: Row) -> Any:
                if f.kind in ("date", "time"):
                    return int(t[f.key] or 0)
                if f.kind == "days":
                    return sorted(t.days)
                return natural_key(t.shown(f.key, self.tt.places if self.tt is not None else {}))
            trains.sort(key=key, reverse=order == Qt.SortOrder.DescendingOrder)
        if same and trains:                          # (the same rows: the cells selected stay so)
            now = {t.n: i for i, t in enumerate(trains)}
            self.layoutAboutToBeChanged.emit()
            was = self.persistentIndexList()
            to = [self.index(now[self.rows[i.row()].n], i.column()) for i in was]
            self.rows = trains
            self.changePersistentIndexList(was, to)
            self.layoutChanged.emit()
            return
        self.beginResetModel()
        self.rows = trains
        self.endResetModel()

    def row_of(self, n: int) -> int:
        return next((i for i, t in enumerate(self.rows) if t.n == n), -1)


CALL_KEYS = ("loc", *CALL_NAMES)
END = {"dep": "origin", "arr": "dest"}            # a train's first and last times are of the calls at these


class CallModel(_Table):
    """One train's locations and times."""
    HEADS = ("Location", *CALL_NAMES.values())

    def __init__(self, colours, edited: Callable[[], object], refused: Say, follow: Callable[[], bool],
                 parent=None) -> None:
        super().__init__(colours, parent)
        self.tt: Optional[Timetable] = None
        self.train: Optional[Train] = None
        self.calls: List[Call] = []
        self._edited, self._refused, self._follow = edited, refused, follow
        self.was: Dict[Tuple[int, str], str] = {}

    def rowCount(self, parent: Index = ROOT) -> int:
        return 0 if parent.isValid() else len(self.calls)

    def show(self, tt: Optional[Timetable], train: Optional[Train]) -> None:
        calls = train.calls() if train is not None else []
        was = tt.path_changes(train) if tt is not None and train is not None else {}
        if calls and tt is self.tt and train is self.train and len(calls) == len(self.calls):
            self.calls, self.was = calls, was            # (the train shown, changed: the cell the planner is in stays)
            self.dataChanged.emit(self.index(0, 0), self.index(len(calls) - 1, len(self.HEADS) - 1))
            return
        self.beginResetModel()
        self.tt, self.train, self.calls, self.was = tt, train, calls, was
        self.endResetModel()

    def flags(self, index: Index) -> Qt.ItemFlag:
        flags = super().flags(index)
        if index.isValid() and index.column() and self.train is not None and not self.train.shared \
                and self.calls[index.row()].editable(CALL_KEYS[index.column()]):
            flags |= Qt.ItemFlag.ItemIsEditable
        return flags

    def data(self, index: Index, role: int = ROLE.DisplayRole) -> Any:
        if not index.isValid() or self.tt is None:
            return None
        call, key = self.calls[index.row()], CALL_KEYS[index.column()]
        if role in (ROLE.DisplayRole, ROLE.EditRole):
            if key == "loc":
                return self.tt.place(call.loc)
            shown = call.shown(key)
            return f"{shown} pass" if key == "dep" and call.kind == "P" and role == ROLE.DisplayRole else shown
        if role == ROLE.ForegroundRole and call.kind == "P":
            return self.greyed()
        if (index.row(), key) in self.was:
            if role == ROLE.ToolTipRole:
                return f"Was {self.was[(index.row(), key)] or 'blank'}"
            return self.marked(role)
        return None

    def setData(self, index: Index, value: Any, role: int = ROLE.EditRole) -> bool:
        if role != ROLE.EditRole or self.tt is None or self.train is None or not index.isValid():
            return False
        key = CALL_KEYS[index.column()]
        if str(value).strip() == self.calls[index.row()].shown(key):
            return True
        try:
            self.tt.set_call(self.train, index.row(), key, str(value), self._follow())
        except EditError as exc:
            self._refused(str(exc))
            return False
        self._edited()
        return True


class ChangeModel(_Table):
    """Changes, one row each: those made, or those an action would make."""

    def __init__(self, colours, parent=None, noun: str = "train") -> None:
        super().__init__(colours, parent)
        self.HEADS = (noun.capitalize(), "Location" if noun == "train" else "On trains", "Detail", "Was", "Now")
        self.rows: List[Tuple[int, Tuple[str, ...]]] = []

    def rowCount(self, parent: Index = ROOT) -> int:
        return 0 if parent.isValid() else len(self.rows)

    def show(self, tt: Optional[Document], changes: Sequence[Change]) -> None:
        self.beginResetModel()
        self.rows = [] if tt is None else [
            (c.train, (tt.row_name(c.train), c.place, c.what, c.was or "(blank)", c.now or "(blank)"))
            for c in changes]
        self.endResetModel()

    def data(self, index: Index, role: int = ROLE.DisplayRole) -> Any:
        return self.rows[index.row()][1][index.column()] if index.isValid() and role == ROLE.DisplayRole else None


class ProblemModel(_Table):
    """What to look at before the copy is used."""

    def __init__(self, colours, parent=None, noun: str = "train") -> None:
        super().__init__(colours, parent)
        self.HEADS = (noun.capitalize(), "Days", "Dates", "What to check")
        self.rows: List[Tuple[int, Tuple[str, ...]]] = []

    def rowCount(self, parent: Index = ROOT) -> int:
        return 0 if parent.isValid() else len(self.rows)

    def show(self, tt: Optional[Document], problems: Sequence[Tuple[Any, str]] = ()) -> None:
        self.beginResetModel()
        self.rows = [] if tt is None else [
            (t.n, (tt.row_name(t.n), t.shown("days", tt.places), f"{t.shown('first', tt.places)} to "
                   f"{t.shown('last', tt.places)}", text)) for t, text in problems]
        self.endResetModel()

    def data(self, index: Index, role: int = ROLE.DisplayRole) -> Any:
        return self.rows[index.row()][1][index.column()] if index.isValid() and role == ROLE.DisplayRole else None


class WorkModel(_Table):
    """One unit diagram's work, in order: the trains it works and what it does where it stands. To read only."""
    HEADS = ("Train or activity", "From", "Departs", "To", "Arrives", "Units, front first")

    def __init__(self, colours, parent=None) -> None:
        super().__init__(colours, parent)
        self.rows: List[Tuple[str, ...]] = []

    def rowCount(self, parent: Index = ROOT) -> int:
        return 0 if parent.isValid() else len(self.rows)

    def show(self, rows: Sequence[Tuple[str, ...]]) -> None:
        self.beginResetModel()
        self.rows = list(rows)
        self.endResetModel()

    def data(self, index: Index, role: int = ROLE.DisplayRole) -> Any:
        if not index.isValid():
            return None
        row = self.rows[index.row()]
        if role == ROLE.DisplayRole:
            return row[index.column()]
        return self.greyed() if role == ROLE.ForegroundRole and not row[2] else None
