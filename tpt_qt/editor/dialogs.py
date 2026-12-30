"""The Timetable editor's bulk changes: each shows every change it would make before any is made."""
from __future__ import annotations

from typing import Callable, List, Optional, Sequence, Tuple

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (QComboBox, QDialog, QHeaderView, QLabel, QLineEdit, QPushButton, QTableView,
                               QTableWidget, QTableWidgetItem, QWidget)

from rstools.naming import plural
from rstools.vptedit.fillin import Odd
from rstools.vptedit.model import BY_KEY, EDITABLE, Batch, Change, EditError, Timetable, Train, typed_minutes
from tpt_qt import APP_TITLE
from tpt_qt.editor.models import ChangeModel
from tpt_qt.widgets import Form, Pills, dialog_buttons, dialog_layout, fit_table, fit_window, note, set_enabled

WAIT = 250                              # ms after the last key before the changes are worked out again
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
    """A change to many trains: what to change, which trains (those selected, or all those listed), and every change
    it would make. `made` after OK: the changes made."""
    TITLE = ""

    def __init__(self, page: QWidget, tt: Timetable, selected: Sequence[Train], listed: Sequence[Train]) -> None:
        super().__init__(page)
        self.tt, self.selected, self.listed = tt, list(selected), list(listed)
        self.made: Optional[Batch] = None
        self.setWindowTitle(f"{APP_TITLE} - {self.TITLE}")
        lay = dialog_layout(self)
        top = QWidget()
        self.form = Form(top)
        self.scope = QComboBox()
        if self.selected:
            self.scope.addItem(f"The {plural(len(self.selected), 'train')} selected", self.selected)
        self.scope.addItem(f"Every train listed ({len(self.listed):,})", self.listed)
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.setInterval(WAIT)
        self.timer.timeout.connect(self.look)
        self.build()
        self.form.add_row("Trains", self.scope)
        self.scope.currentIndexChanged.connect(lambda _i: self.scope_changed())
        lay.addWidget(top)
        self.said = note("")
        self.said.setAccessibleName("What will change")
        lay.addWidget(self.said)
        self.model = ChangeModel(lambda: {}, self)
        self.view = table_view("Changes this would make")
        self.view.setModel(self.model)
        self.view.setMinimumSize(620, 260)
        lay.addWidget(self.view, 1)
        self.buttons = dialog_buttons(self, "Change trains", on_ok=self.make)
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

    def scope_changed(self) -> None:
        self.look()

    def trains(self) -> List[Train]:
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
                changes = self.tt.preview(action)
                trains = len({c.train for c in changes})
                words = (f"{plural(len(changes), 'change')} to {plural(trains, 'train')}"
                         + (f". The first {SHOWN} are listed." if len(changes) > SHOWN else ".")) if changes else \
                    "Nothing would change: every train has this already."
        except EditError as exc:
            words = str(exc)
        self.said.setText(words)
        self.model.show(self.tt, changes[:SHOWN])
        fit_table(self.view, numbers=())
        set_enabled(self.ok, bool(changes), "" if changes else "There is nothing to change yet.")

    def make(self) -> None:
        action = self.action()
        if action is None:
            return
        try:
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
        for f in EDITABLE:
            self.detail.addItem(f.name, f.key)
        self.how = Pills([("set", "Set to"), ("replace", "Find and replace")], exclusive=True, label="How")
        self.how.set_chosen(["set"])
        self.find_text = QLineEdit()
        self.value = QComboBox()
        self.value.setEditable(True)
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
        """The values the timetable has for the detail, the commonest first, with what each means where it is known."""
        from collections import Counter
        f = BY_KEY[self.detail.currentData()]
        meanings = dict(f.choices)
        have = Counter(t.shown(f.key, self.tt.places) for t in self.tt.trains)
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
            return None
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
        self.loc.currentIndexChanged.connect(lambda _i: self._platforms())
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

    def _platforms(self) -> None:
        from rstools.naming import natural_key
        loc = self.loc.currentData()
        have = self.tt.platforms(self.trains(), loc) if loc else {}
        self.was.blockSignals(True)
        self.was.clear()
        self.was.addItem(ANY, None)
        for plat in sorted(have, key=natural_key):
            self.was.addItem(f"{plat or 'None given'} ({plural(have[plat], 'call')})", plat)
        self.was.blockSignals(False)
        self.later()

    def action(self) -> Optional[Callable[[], Batch]]:
        loc, now = self.loc.currentData(), self.now.text()
        if not loc or not now.strip():
            return None
        was = self.was.currentData()
        return lambda: self.tt.replatform(self.trains(), loc, was, now)


INTRO = ("Each detail here is not what other trains on the same route with the same kind of headcode have. Blank ones "
         "are ticked to be filled in. The rest are listed for you to look at, as some will be right as they are: tick "
         "those to change.")
NONE_ODD = "Every train has the same details as the trains like it, so there is nothing to fill in or look at."


class FillDialog(QDialog):
    """Details that differ from the trains like them. `chosen` after OK: those ticked."""
    HEADS = ("Change", "Train", "Days", "From", "To", "Detail", "In the file", "Trains like it", "How many agree")

    def __init__(self, page: QWidget, tt: Timetable, odd: Sequence[Odd]) -> None:
        super().__init__(page)
        self.odd = list(odd)
        self.chosen: List[Odd] = []
        self.setWindowTitle(f"{APP_TITLE} - Fill in and check details")
        lay = dialog_layout(self)
        text = QLabel(INTRO if self.odd else NONE_ODD)
        text.setWordWrap(True)
        lay.addWidget(text)
        self.table = QTableWidget(len(self.odd), len(self.HEADS))
        self.table.setAccessibleName("Details to fill in or look at")
        self.table.setHorizontalHeaderLabels(list(self.HEADS))
        self.table.verticalHeader().hide()
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.setMinimumSize(920, 380)
        for row, o in enumerate(self.odd):
            tick = QTableWidgetItem("")
            tick.setFlags(Qt.ItemFlag.ItemIsUserCheckable | Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable)
            tick.setCheckState(Qt.CheckState.Checked if o.fill else Qt.CheckState.Unchecked)
            self.table.setItem(row, 0, tick)
            t = o.train
            cells: Tuple[str, ...] = (t.id, t.shown("days", tt.places), t.shown("origin", tt.places),
                                      t.shown("dest", tt.places), o.name, o.was or "(blank)", o.like or "(blank)",
                                      o.why)
            for col, words in enumerate(cells, 1):
                self.table.setItem(row, col, QTableWidgetItem(words))
        fit_table(self.table, numbers=())
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        self.table.setVisible(bool(self.odd))
        self.table.itemChanged.connect(lambda _item: self._count())
        lay.addWidget(self.table, 1)
        self.buttons = dialog_buttons(self, "Change the ticked details") if self.odd else dialog_buttons(self, "OK", "")
        self.ok: QPushButton = self.buttons.main                                        # type: ignore[attr-defined]
        lay.addWidget(self.buttons)
        self._count()
        fit_window(self)

    def ticked(self) -> List[Odd]:
        return [o for row, o in enumerate(self.odd)
                if (item := self.table.item(row, 0)) is not None and item.checkState() == Qt.CheckState.Checked]

    def _count(self) -> None:
        if self.odd:
            n = len(self.ticked())
            self.ok.setText(f"Change {plural(n, 'ticked detail')}" if n else "Change the ticked details")
            set_enabled(self.ok, bool(n), "" if n else "Tick the details to change.")

    def accept(self) -> None:
        self.chosen = self.ticked()
        super().accept()
