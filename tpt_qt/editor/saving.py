"""The Timetable editor's Save a copy window: which trains or diagrams go in the copy (rstools.vptedit.choose
decides)."""
from __future__ import annotations

from typing import List, Optional, Sequence, Tuple

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (QComboBox, QDialog, QHBoxLayout, QLabel, QLineEdit, QPushButton, QScrollArea,
                               QVBoxLayout, QWidget)

from rstools.vptedit import choose, report
from rstools.vptedit.doc import Document, EditError, Row
from tpt_qt import APP_TITLE, theme
from tpt_qt.editor.dialogs import WAIT
from tpt_qt.widgets import (DayPicker, Form, Pills, dialog_buttons, dialog_layout, fit_window, note, set_enabled)

INTRO = ("Choose which {} go in the new {}. Each is saved whole, with all its own days and dates, and the file "
         "you opened is not changed.")
HINTS = {"days": "e.g. SX, SO", "date": "dd/mm/yyyy", "time": "e.g. 07:00",
         "place": "e.g. Brighton, VICTRIC", "where": "e.g. Gatwick Airport, HYWRDSH"}


class RuleRow(QWidget):
    """One filter: a detail, how it is compared and what with, and a button to take it out."""

    def __init__(self, window: SaveDialog, rule: Optional[choose.Rule]) -> None:
        super().__init__()
        self.detail, self.how, self.text = QComboBox(), QComboBox(), QLineEdit()
        for box, name in ((self.detail, "Filter: detail"), (self.how, "Filter: how"), (self.text, "Filter: value")):
            box.setAccessibleName(name)
        self.doc = window.tt
        for key, words in choose.details(self.doc).items():
            self.detail.addItem(words, key)
        self.out = QPushButton("Remove")
        self.out.setProperty("role", "quiet")
        self.out.setAccessibleName("Remove this filter")
        self.out.setAutoDefault(False)
        keep = self.text.sizePolicy()
        keep.setRetainSizeWhenHidden(True)                 # (the rows stay in line with the box not shown)
        self.text.setSizePolicy(keep)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(theme.GAP)
        for w, stretch in ((self.detail, 0), (self.how, 0), (self.text, 1), (self.out, 0)):
            lay.addWidget(w, stretch)
        if rule is not None:
            self.detail.setCurrentIndex(self.detail.findData(rule.key))
        self._ways()
        if rule is not None:
            self.how.setCurrentIndex(max(0, self.how.findData(rule.how)))
            self.text.setText(rule.text)
        self._typed()
        self.detail.currentIndexChanged.connect(lambda _i: self._ways())
        self.how.currentIndexChanged.connect(lambda _i: self._typed())
        for sig in (self.detail.currentIndexChanged, self.how.currentIndexChanged, self.text.textChanged):
            sig.connect(window.later)
        self.out.clicked.connect(lambda: window.remove_rule(self))

    def _ways(self) -> None:
        kept, key = self.how.currentData(), self.detail.currentData()
        self.how.blockSignals(True)
        self.how.clear()
        for how, words in choose.ways(self.doc, key):
            self.how.addItem(words, how)
        self.how.setCurrentIndex(max(0, self.how.findData(kept)))
        self.how.blockSignals(False)
        self.text.setPlaceholderText(HINTS.get(choose.kind_of(self.doc, key), "commas between several"))
        self._typed()

    def _typed(self) -> None:
        self.text.setVisible(self.how.currentData() not in choose.NO_TEXT)

    def rule(self) -> choose.Rule:
        return choose.Rule(self.detail.currentData(), self.how.currentData(), self.text.text().strip())


class SaveDialog(QDialog):
    """Which trains or diagrams to save. `choice()` after OK; `before`: what was chosen last time (state())."""

    def __init__(self, page: QWidget, tt: Document, selected: Sequence[Row], listed: Sequence[Row],
                 before: Optional[Tuple[str, choose.Choice]] = None) -> None:
        super().__init__(page)
        self.tt = tt
        self.setWindowTitle(f"{APP_TITLE} - Save a copy")
        lay = dialog_layout(self)
        many = f"{tt.noun}s"
        text = QLabel(INTRO.format(many, tt.ext[1:].upper()))
        text.setWordWrap(True)
        lay.addWidget(text)
        top = QWidget()
        form = Form(top)
        self.scope = QComboBox()
        changed = {c.train for c in tt.changes()}
        self.among = {"all": None, "changed": frozenset(changed), "listed": frozenset(t.n for t in listed),
                      "selected": frozenset(t.n for t in selected)}
        self.scope.addItem(f"All of them ({len(tt.rows):,})", "all")
        if changed:
            self.scope.addItem(f"Only those changed ({len(changed):,})", "changed")
        if len(listed) < len(tt.rows):
            self.scope.addItem(f"Those listed on the page ({len(listed):,})", "listed")
        if selected:
            self.scope.addItem(f"Those selected on the page ({len(selected):,})", "selected")
        self.first, self.last = QLineEdit(), QLineEdit()
        for box, name in ((self.first, "Running from"), (self.last, "Running to")):
            box.setPlaceholderText("dd/mm/yyyy")
            box.setAccessibleName(name)
        dates = QWidget()
        row = QHBoxLayout(dates)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(theme.GAP)
        row.addWidget(self.first, 1)
        row.addWidget(QLabel("to"))
        row.addWidget(self.last, 1)
        self.days = DayPicker("Running on")
        form.add_row(many.capitalize(), self.scope)
        form.add_row("Running from", dates, optional=True, tip=f"{many.capitalize()} that run on any date from "
                     "the first to the last. Leave either blank for no limit.")
        form.add_row("Running on", self.days, tip=f"{many.capitalize()} that run on any of the days chosen.")
        lay.addWidget(top)
        head = QHBoxLayout()
        self.add_button = QPushButton("Add a filter")
        self.add_button.setAutoDefault(False)
        self.add_button.clicked.connect(lambda: self.add_rule())
        self.match = Pills([("all", "Match all"), ("any", "Match any")], exclusive=True, label="Filters")
        self.match.set_chosen(["all"])
        head.addWidget(self.add_button)
        head.addWidget(self.match)
        head.addStretch(1)
        lay.addLayout(head)
        self.rules: List[RuleRow] = []
        area = QScrollArea()                               # (many filters scroll; the buttons stay on the screen)
        area.setObjectName("settingsScroll")
        area.setWidgetResizable(True)
        area.setFrameShape(QScrollArea.Shape.NoFrame)
        area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        inner = QWidget()
        inner.setObjectName("pageBody")
        self.rows = QVBoxLayout(inner)
        self.rows.setContentsMargins(0, 0, 0, 0)
        self.rows.setSpacing(theme.GAP)
        self.rows.addStretch(1)
        area.setWidget(inner)
        area.setMinimumHeight(130)
        self.area = area
        lay.addWidget(area, 1)
        self.said = note("")
        self.said.setAccessibleName("What will be saved")
        lay.addWidget(self.said)
        self.buttons = dialog_buttons(self, "Save a copy", on_ok=self._save)
        self.ok: QPushButton = self.buttons.main                                        # type: ignore[attr-defined]
        lay.addWidget(self.buttons)
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.setInterval(WAIT)
        self.timer.timeout.connect(self.look)
        scope, choice = before if before is not None else ("all", report.EVERY)
        self.scope.setCurrentIndex(max(0, self.scope.findData(scope)))
        self.first.setText(choice.first)
        self.last.setText(choice.last)
        self.days.set_chosen(sorted(choice.days))
        self.match.set_chosen(["any" if choice.any_rule else "all"])
        for rule in choice.rules:
            self.add_rule(rule)
        self.scope.currentIndexChanged.connect(self.later)
        for box in (self.first, self.last):
            box.textChanged.connect(self.later)
        for sig in (self.days.toggled, self.match.toggled):
            sig.connect(self.later)
        self.look()
        fit_window(self, width=720)

    def add_rule(self, rule: Optional[choose.Rule] = None) -> RuleRow:
        row = RuleRow(self, rule)
        self.rules.append(row)
        self.rows.insertWidget(self.rows.count() - 1, row)
        if rule is None:
            row.detail.setFocus(Qt.FocusReason.OtherFocusReason)
            self.look()
        return row

    def remove_rule(self, row: RuleRow) -> None:
        self.rules.remove(row)
        self.rows.removeWidget(row)
        row.hide()
        row.deleteLater()
        self.add_button.setFocus(Qt.FocusReason.OtherFocusReason)
        self.look()

    def choice(self) -> choose.Choice:
        scope = self.scope.currentData()
        many = f"{self.tt.noun}s"
        named = {"changed": f"Only the {many} changed", "listed": f"The {many} listed on the page",
                 "selected": f"The {many} selected on the page"}.get(scope, "")
        return choose.Choice(self.among[scope], named, self.first.text().strip(), self.last.text().strip(),
                             frozenset(int(d) for d in self.days.chosen()), tuple(r.rule() for r in self.rules),
                             self.match.value() == "any")

    def state(self) -> Tuple[str, choose.Choice]:
        return self.scope.currentData(), self.choice()

    def later(self, *_args) -> None:
        self.timer.start()

    def look(self) -> bool:
        """How many trains it takes, said; whether they can be saved."""
        self.timer.stop()
        self.match.setVisible(len(self.rules) > 1)
        self.area.setVisible(bool(self.rules))
        try:
            trains = choose.pick(self.tt, self.choice())
            words = choose.count_words(self.tt, trains)
            fits = bool(trains)
            if len(trains) == len(self.tt.rows) and not self.tt.changes():
                words, fits = report.nothing(self.tt), False
        except EditError as exc:
            words, fits = str(exc), False
        self.said.setText(words)
        set_enabled(self.ok, fits, "" if fits else "There is nothing to save yet.")
        return fits

    def _save(self) -> None:
        if self.look():                                    # (typed since it was last looked at)
            self.accept()
