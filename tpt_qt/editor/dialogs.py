"""The Timetable editor's bulk changes: each shows every change it would make before any is made."""
from __future__ import annotations

from typing import Any, Callable, List, Optional, Sequence, Tuple

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import (QComboBox, QDialog, QHBoxLayout, QHeaderView, QLabel, QLineEdit, QPushButton, QTableView,
                               QTableWidget, QTableWidgetItem, QWidget)

from rstools.naming import plural
from rstools.vptedit.fillin import Odd
from rstools.vptedit.doc import Batch, Change, EditError
from rstools.vptedit.model import Timetable, Train, typed_minutes
from tpt_qt import APP_TITLE
from tpt_qt.editor.models import ChangeModel
from tpt_qt.widgets import Form, Pills, dialog_buttons, dialog_layout, fit_table, fit_window, note, set_enabled

WAIT = 250                              # ms after the last key before the changes are worked out again
LEAST = 240                             # a list to tick is never lower than this
SHOWN = 500                             # changes listed (the count says how many there are)


def table_view(name: str) -> QTableView:
    """A table to read: whole rows chosen, no grid of its own, its name for screen readers."""
    view = QTableView()
    view.setAccessibleName(name)
    view.setSelectionBehavior(QTableView.SelectionBehavior.SelectRows)
    view.setEditTriggers(QTableView.EditTrigger.NoEditTriggers)
    view.verticalHeader().hide()
    view.setAlternatingRowColors(True)
    view.setWordWrap(False)
    return view


class BulkDialog(QDialog):
    """A change to many trains or diagrams: what to change, which (those selected, or all those listed), and every
    change it would make. `made` after OK: the changes made."""
    TITLE = ""
    OK = ""                             # the button ('' Change trains)
    SAME = ""                           # said when nothing would change

    def __init__(self, page: QWidget, tt: Any, selected: Sequence[Any], listed: Sequence[Any]) -> None:
        super().__init__(page)
        self.tt, self.selected, self.listed = tt, list(selected), list(listed)
        self.made: Optional[Batch] = None
        self.setWindowTitle(f"{APP_TITLE} - {self.TITLE}")
        lay = dialog_layout(self)
        top = QWidget()
        self.form = Form(top)
        self.scope = QComboBox()
        if self.selected:
            self.scope.addItem(f"The {plural(len(self.selected), tt.noun)} selected", self.selected)
        self.scope.addItem(f"Every {tt.noun} listed ({len(self.listed):,})", self.listed)
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.setInterval(WAIT)
        self.timer.timeout.connect(self.look)
        self.build()
        self.form.add_row(f"{tt.noun.capitalize()}s", self.scope)
        self.scope.currentIndexChanged.connect(lambda _i: self.scope_changed())
        lay.addWidget(top)
        self.said = note("")
        self.said.setAccessibleName("What will change")
        lay.addWidget(self.said)
        self.model = ChangeModel(lambda: {}, self, tt.noun)
        self.view = table_view("Changes this would make")
        self.view.setModel(self.model)
        self.view.setMinimumSize(620, 260)
        lay.addWidget(self.view, 1)
        self.buttons = dialog_buttons(self, self.OK or f"Change {tt.noun}s", on_ok=self.make)
        self.ok: QPushButton = self.buttons.main                                        # type: ignore[attr-defined]
        lay.addWidget(self.buttons)
        self.look()
        fit_window(self)

    # what each window has of its own
    def build(self) -> None:
        raise NotImplementedError

    def action(self) -> Optional[Callable[[], Batch]]:
        """What it would do as it is filled in (None: not filled in yet)."""
        raise NotImplementedError

    def same(self) -> str:
        """Said when nothing would change."""
        return self.SAME or f"Nothing would change: every {self.tt.noun} has this already."

    def scope_changed(self) -> None:
        self.look()

    def trains(self) -> List[Any]:
        return self.scope.currentData() or []

    def later(self, *_args) -> None:
        self.timer.start()

    def look(self) -> None:
        """The changes worked out and listed, nothing changed."""
        self.timer.stop()
        changes: List[Change] = []
        words = "Fill in what to change, and the changes are listed here."
        try:
            action = self.action()
            if action is not None:
                QGuiApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
                try:
                    changes = self.tt.preview(action)
                finally:
                    QGuiApplication.restoreOverrideCursor()
                trains = len({c.train for c in changes})
                words = (f"{plural(len(changes), 'change')} to {plural(trains, self.tt.noun)}"
                         + (f". The first {SHOWN} are listed." if len(changes) > SHOWN else ".")) if changes else \
                    self.same()
        except EditError as exc:
            words = str(exc)
        self.said.setText(words)
        self.model.show(self.tt, changes[:SHOWN])
        fit_table(self.view, numbers=())
        set_enabled(self.ok, bool(changes), "" if changes else "There is nothing to change yet.")

    def make(self) -> None:
        try:
            action = self.action()
            if action is None:
                return
            self.made = action()
        except EditError as exc:
            self.said.setText(str(exc))
            return
        self.accept()


class DetailDialog(BulkDialog):
    """One detail set, or part of it found and replaced."""
    TITLE = "Change a detail"

    def build(self) -> None:
        self.detail = QComboBox()
        for f in self.tt.fields:
            if f.edit:
                self.detail.addItem(f.name, f.key)
        self.how = Pills([("set", "Set to"), ("replace", "Find and replace")], exclusive=True, label="How")
        self.how.set_chosen(["set"])
        self.find_text = QLineEdit()
        self.value = QComboBox()
        self.value.setEditable(True)
        # (its own put a listed value's words in place of those being typed)
        self.value.setCompleter(None)  # type: ignore[arg-type]
        self.value.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
        self.form.add_row("Detail", self.detail)
        self.form.add_row("Change", self.how)
        self.form.add_row("Find", self.find_text, key="find")
        self.form.add_row("New value", self.value)
        self.detail.currentIndexChanged.connect(lambda _i: self._offer())
        self.how.toggled.connect(self._how)
        self.find_text.textChanged.connect(self.later)
        self.value.editTextChanged.connect(self.later)
        self.value.activated.connect(self._picked)
        self._offer()
        self._how()

    def choose(self, key: str) -> None:
        """The detail to change (the column the planner is in)."""
        at = self.detail.findData(key)
        if at >= 0:
            self.detail.setCurrentIndex(at)

    def _offer(self) -> None:
        """The values the file has for the detail, the commonest first, with what each means where it is known."""
        from collections import Counter
        f = self.tt.field(self.detail.currentData())
        meanings = dict(f.choices)
        have = Counter(t.shown(f.key, self.tt.places) for t in self.tt.rows)
        values = [v for v, _n in have.most_common(20)] if len(have) <= 200 else []
        values += [v for v in meanings if v not in values]
        self.value.blockSignals(True)
        self.value.clear()
        for v in values:
            self.value.addItem(f"{v or '(blank)'} – {meanings[v]}" if v in meanings else v or "(blank)", v)
        self.value.setCurrentIndex(-1)
        self.value.setEditText("")
        self.value.blockSignals(False)
        edit = self.value.lineEdit()
        assert edit is not None                    # (an editable list has one)
        edit.setPlaceholderText({"date": "dd/mm/yyyy", "days": "SX, SO, Su or the day letters"}.get(f.kind, f.hint))
        self._blank = False
        self.later()

    def _picked(self, i: int) -> None:
        """A value picked from the list: the box holds the value alone, without its meaning."""
        value = str(self.value.itemData(i) or "")
        self.value.setEditText(value)
        self._blank = not value                    # ('(blank)' picked, not a box left empty)
        self.look()

    def _how(self) -> None:
        replacing = self.how.value() == "replace"
        for w in self.form.rows["find"][:2]:
            if w is not None:
                w.setVisible(replacing)
        self.later()

    def action(self) -> Optional[Callable[[], Batch]]:
        key, text = self.detail.currentData(), self.value.currentText().strip()
        if self.how.value() == "replace":
            find = self.find_text.text()
            return (lambda: self.tt.replace(self.trains(), key, find, text)) if find.strip() else None
        if not text and not self._blank:
            return None
        return lambda: self.tt.set_field(self.trains(), key, text)

    def same(self) -> str:
        if self.how.value() != "replace":
            return super().same()
        return f"Nothing would change: '{self.find_text.text().strip()}' is in none of these {self.tt.noun}s, or is " \
               "replaced with the same."


class RetimeDialog(BulkDialog):
    TITLE = "Retime trains"

    def build(self) -> None:
        self.minutes = QLineEdit()
        self.minutes.setPlaceholderText("e.g. 2 or 1½")
        self.way = Pills([("later", "Later"), ("earlier", "Earlier")], exclusive=True, label="Move")
        self.way.set_chosen(["later"])
        self.form.add_row("Minutes", self.minutes)
        self.form.add_row("Move", self.way)
        self.minutes.textChanged.connect(self.later)
        self.way.toggled.connect(self.later)

    def action(self) -> Optional[Callable[[], Batch]]:
        if not self.minutes.text().strip():
            return None
        secs = typed_minutes(self.minutes.text())
        if not secs:
            raise EditError("Type how many minutes, more than 0.")
        return lambda: self.tt.retime(self.trains(), -secs if self.way.value() == "earlier" else secs)


ANY = "Any platform"


class PlatformDialog(BulkDialog):
    TITLE = "Change platforms"

    def build(self) -> None:
        self.loc, self.was, self.now = QComboBox(), QComboBox(), QLineEdit()
        self.loc.setEditable(True)
        self.loc.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
        if (typing := self.loc.completer()) is not None:
            typing.setFilterMode(Qt.MatchFlag.MatchContains)
        self.form.add_row("Location", self.loc)
        self.form.add_row("Platform now", self.was)
        self.form.add_row("New platform", self.now)
        self.loc.editTextChanged.connect(lambda _t: self._platforms())
        self.was.currentIndexChanged.connect(lambda _i: self.later())
        self.now.textChanged.connect(self.later)
        self._locations()

    def scope_changed(self) -> None:
        self._locations()
        self.look()

    def _locations(self) -> None:
        """Where the trains stop, by name."""
        kept = self.loc.currentData()
        found = {c.loc for t in self.trains() for c in t.calls() if c.kind != "P" and c.leg is not None}
        self.loc.blockSignals(True)
        self.loc.clear()
        for name, loc in sorted((self.tt.place(loc), loc) for loc in found):
            self.loc.addItem(name, loc)
        self.loc.setCurrentIndex(max(0, self.loc.findData(kept)))
        self.loc.blockSignals(False)
        self._platforms()

    def _loc(self) -> str:
        """The TIPLOC of the location typed or picked ('' for one where none of the trains stops)."""
        text = self.loc.currentText().strip().casefold()
        if text == self.loc.itemText(self.loc.currentIndex()).casefold():
            return self.loc.currentData() or ""
        return next((self.loc.itemData(i) for i in range(self.loc.count())
                     if text in (self.loc.itemText(i).casefold(), str(self.loc.itemData(i)).casefold())), "")

    def _platforms(self) -> None:
        from rstools.naming import natural_key
        loc = self._loc()
        have = self.tt.platforms(self.trains(), loc) if loc else {}
        self.was.blockSignals(True)
        self.was.clear()
        self.was.addItem(ANY, None)
        for plat in sorted(have, key=natural_key):
            self.was.addItem(f"{plat or 'None given'} ({plural(have[plat], 'call')})", plat)
        self.was.blockSignals(False)
        self.later()

    def action(self) -> Optional[Callable[[], Batch]]:
        loc, now, typed = self._loc(), self.now.text(), self.loc.currentText().strip()
        if typed and not loc:
            raise EditError(f"None of these trains stops at '{typed}'. Pick a location from the list.")
        if not loc or not now.strip():
            return None
        was = self.was.currentData()
        return lambda: self.tt.replatform(self.trains(), loc, was, now)


INTRO = ("Each detail here is not what other trains on the same route with the same kind of headcode have. Blank ones "
         "are ticked to be filled in. The rest are listed for you to look at, as some will be right as they are: tick "
         "those to change.")
NONE_ODD = "Every train has the same details as the trains like it, so there is nothing to fill in or look at."


class TickDialog(QDialog):
    """A list to tick rows of. `chosen` after OK: the items ticked. `rows`: each item's cells, after its tick;
    `ticked`: None for one that is only to read."""
    HEADS: Tuple[str, ...] = ()
    TITLE = ""
    WHAT = "row"                        # what a row is, on the button ('Change 3 ticked rows')
    DO = "Change"
    SIZE = (920, 380)

    def __init__(self, page: QWidget, items: Sequence[Any], rows: Sequence[Sequence[str]],
                 ticked: Sequence[Optional[bool]], intro: str) -> None:
        super().__init__(page)
        self.items = list(items)
        self.chosen: List[Any] = []
        self.setWindowTitle(f"{APP_TITLE} - {self.TITLE}")
        lay = self.lay = dialog_layout(self)
        text = QLabel(intro)
        text.setWordWrap(True)
        lay.addWidget(text)
        self.table = QTableWidget(len(self.items), len(self.HEADS))
        self.table.setAccessibleName(self.TITLE)
        self.table.setHorizontalHeaderLabels(list(self.HEADS))
        self.table.verticalHeader().hide()
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.setMinimumSize(560, LEAST)
        for row, (cells, on) in enumerate(zip(rows, ticked)):
            tick = QTableWidgetItem("")
            tick.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable)
            if on is not None:
                tick.setFlags(tick.flags() | Qt.ItemFlag.ItemIsUserCheckable)
                tick.setCheckState(Qt.CheckState.Checked if on else Qt.CheckState.Unchecked)
            self.table.setItem(row, 0, tick)
            for col, words in enumerate(cells, 1):
                cell = QTableWidgetItem(words)
                cell.setToolTip(words if len(words) > 30 else "")               # (a long one is cut short)
                self.table.setItem(row, col, cell)
        fit_table(self.table, numbers=())
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        self.table.setVisible(bool(self.items))
        self.table.itemChanged.connect(lambda _item: self._count())
        lay.addWidget(self.table, 1)
        if self.items:
            row_of = QHBoxLayout()
            for words, state in (("Tick the rows selected", Qt.CheckState.Checked),
                                 ("Untick the rows selected", Qt.CheckState.Unchecked)):
                b = QPushButton(words)
                b.setAutoDefault(False)
                b.clicked.connect(lambda _c=False, to=state: self._set_selected(to))
                row_of.addWidget(b)
            row_of.addStretch(1)
            lay.addLayout(row_of)
        self.buttons = dialog_buttons(self, self._words(0)) if self.items else dialog_buttons(self, "OK", "")
        self.ok: QPushButton = self.buttons.main                                        # type: ignore[attr-defined]
        lay.addWidget(self.buttons)
        self._count()
        if self.items:
            fit_window(self, self.SIZE[0], self.sizeHint().height() + self.SIZE[1] - LEAST)
        else:
            fit_window(self)

    def _set_selected(self, state: Qt.CheckState) -> None:
        """Every row selected ticked, or not; those hidden are left."""
        self.table.blockSignals(True)
        for row in sorted({i.row() for i in self.table.selectedIndexes()}):
            item = self.table.item(row, 0)
            if item is not None and not self.table.isRowHidden(row) and item.flags() & Qt.ItemFlag.ItemIsUserCheckable:
                item.setCheckState(state)
        self.table.blockSignals(False)
        self._count()

    def ticked(self) -> List[Any]:
        return [it for row, it in enumerate(self.items) if not self.table.isRowHidden(row)
                and (item := self.table.item(row, 0)) is not None and item.checkState() == Qt.CheckState.Checked]

    def _words(self, n: int) -> str:
        return f"{self.DO} {plural(n, f'ticked {self.WHAT}')}" if n else f"{self.DO} the ticked {self.WHAT}s"

    def _count(self) -> None:
        if self.items:
            n = len(self.ticked())
            self.ok.setText(self._words(n))
            set_enabled(self.ok, bool(n), "" if n else f"Tick the {self.WHAT}s to {self.DO.lower()}.")

    def accept(self) -> None:
        self.chosen = self.ticked()
        super().accept()


class FillDialog(TickDialog):
    """Details that differ from the trains like them. `chosen` after OK: those ticked."""
    HEADS = ("Change", "Train", "Days", "From", "To", "Detail", "In the file", "Trains like it", "How many agree")
    TITLE, WHAT = "Fill in and check details", "detail"

    def __init__(self, page: QWidget, tt: Timetable, odd: Sequence[Odd]) -> None:
        def cells(t: Train, o: Odd) -> Tuple[str, ...]:
            return (t.id, t.shown("days", tt.places), t.shown("origin", tt.places), t.shown("dest", tt.places),
                    o.name, o.was or "(blank)", o.like or "(blank)", o.why)
        super().__init__(page, odd, [cells(o.train, o) for o in odd], [o.fill for o in odd],
                         INTRO if odd else NONE_ODD)
