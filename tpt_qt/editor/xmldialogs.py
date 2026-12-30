"""The Timetable editor's windows for unit diagrams: split, merge, renumber, both at once and next-day numbers. The
rules are rstools.xmledit's."""
from __future__ import annotations

import os
from typing import Callable, Dict, List, Optional, Sequence, Tuple

from PySide6.QtWidgets import QCheckBox, QComboBox, QDialog, QLabel, QLineEdit, QPushButton, QWidget

from rstools.naming import plural
from rstools.vptedit.doc import typed_dates
from rstools.xmledit import fewest, nextday, versions
from rstools.xmledit.model import Diagram, Diagrams, Step, once
from tpt_qt import APP_TITLE
from tpt_qt.editor.dialogs import BulkDialog, TickDialog
from tpt_qt.widgets import FileBox, Form, Pills, dialog_buttons, dialog_layout, fit_window, note, remote

BY_DAY: Tuple[Tuple[str, str], ...] = (
    ("Each day on its own", "MO, TO, WO, ThO, FO, SO, Su"), ("Monday to Thursday, and Friday", "MTWThO, FO"),
    ("Monday to Friday, and Saturday", "SX, SO"))


class SplitDialog(BulkDialog):
    TITLE = "Split diagrams"
    OK = "Split diagrams"
    SAME = "Nothing would change: no diagram chosen runs in more than one of these parts."

    def build(self) -> None:
        self.starts = {f"{day:%Y-%m-%d}": day for day, _name in versions.starts_of(self.tt)}
        self.periods = Pills([(f"{day:%Y-%m-%d}", f"{name.split(' (')[0]} ({day:%d/%m/%Y})")
                              for day, name in versions.starts_of(self.tt)], label="New version from", wraps=True)
        self.dates = QLineEdit()
        self.dates.setPlaceholderText("dd/mm/yyyy, with commas between several")
        self.days = QComboBox()
        self.days.setEditable(True)
        self.days.setCompleter(None)  # type: ignore[arg-type]  # (it finished 'MO' as 'Monday to Thursday, and Friday')
        self.days.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
        for words, codes in BY_DAY:
            self.days.addItem(words, codes)
        self.days.setCurrentIndex(-1)
        self.days.setEditText("")
        edit = self.days.lineEdit()
        assert edit is not None                    # (an editable list has one)
        edit.setPlaceholderText("e.g. MTWThO, FO")
        if self.starts:
            self.form.add_row("New versions from", self.periods, tip="The timetable's own periods, as the file's dates "
                              "give them.")
        self.form.add_row("Other start dates" if self.starts else "New versions from", self.dates, optional=True,
                          tip="A new version starts on each date.")
        self.form.add_row("Split by day", self.days, optional=True, tip="A version for each group of days. Days left "
                          "out go in one more.")
        self.periods.toggled.connect(self.later)
        self.dates.textChanged.connect(self.later)
        self.days.editTextChanged.connect(self.later)
        self.days.activated.connect(lambda i: self.days.setEditText(str(self.days.itemData(i))))

    def action(self) -> Optional[Callable[[], Step]]:
        starts = sorted({*typed_dates(self.dates.text()), *(self.starts[k] for k in self.periods.chosen())})
        days = versions.days_of(self.days.currentText())
        if not starts and not days:
            return None
        return lambda: versions.split(self.tt, self.trains(), starts, days)


class RenumberDialog(BulkDialog):
    TITLE = "Renumber diagrams"
    OK = "Renumber diagrams"

    def build(self) -> None:
        self.first = QLineEdit()
        self.first.setPlaceholderText("e.g. 201")
        self.form.add_row("First number", self.first, tip="They are numbered from this one, in the order the page "
                          "lists them, every version of a diagram keeping one number.")
        self.first.textChanged.connect(self.later)

    def action(self) -> Optional[Callable[[], Step]]:
        if not self.first.text().strip():
            return None
        return lambda: versions.renumber(self.tt, versions.in_order(self.tt, self.trains(), self.first.text()))


FEWEST = ("Finds the numbers that let the most versions be one diagram, with as few renumbered as it can, and lists "
          "the merges before anything is changed. Versions are merged only where they are identical, as in the merge "
          "check: the same trains, notes, coupled units, next-day number and next-day train, Monday to Friday.")


class FewestDialog(QDialog):
    """Which diagrams to renumber and merge, and the VPT whose train splits are kept."""

    def __init__(self, page: QWidget, selected: Sequence[Diagram], listed: Sequence[Diagram], vpt: FileBox, path: str
                 ) -> None:
        super().__init__(page)
        self.setWindowTitle(f"{APP_TITLE} - Renumber and merge")
        lay = dialog_layout(self)
        text = QLabel(FEWEST)
        text.setWordWrap(True)
        lay.addWidget(text)
        top = QWidget()
        form = Form(top)
        self.scope = QComboBox()
        if len(selected) > 1:
            self.scope.addItem(f"The {plural(len(selected), 'diagram')} selected", list(selected))
        self.scope.addItem(f"Every diagram listed ({len(listed):,})", list(listed))
        form.add_row("Diagrams", self.scope, tip="No other diagram is renumbered or merged.")
        self.vpt = vpt
        vpt.setParent(top)
        vpt.set_text(path)
        form.add_row("VPT", vpt, optional=True)
        form.add_note("Give the VPT of the same timetable, and no days are merged where it has a train split between "
                      "them. Without it, only the train splits in the XML are known.")
        lay.addWidget(top)
        self.said = note("", warn=True)
        lay.addWidget(self.said)
        self.buttons = dialog_buttons(self, "Find merges", on_ok=self.look)
        self.ok: QPushButton = self.buttons.main                                        # type: ignore[attr-defined]
        lay.addWidget(self.buttons)
        fit_window(self, 640, lay.totalHeightForWidth(640))

    @property
    def path(self) -> str:
        return self.vpt.text().strip().strip('"')

    @property
    def rows(self) -> List[Diagram]:
        return self.scope.currentData() or []

    def look(self) -> None:
        from rstools.fsutil import no_file
        if self.path and not remote(self.path) and not os.path.isfile(self.path):
            self.said.setText(no_file(self.path))
            return
        self.accept()


class PlanDialog(TickDialog):
    """The merges a renumbering allows, and what a train split or the next day's train keeps apart."""
    HEADS = ("Merge", "Diagram", "Unit type", "Now", "Merged version", "Period", "How alike")
    TITLE, WHAT, DO = "Renumber and merge", "row", "Renumber and merge"
    SIZE = (1200, 380)

    def __init__(self, page: QWidget, doc: Diagrams, plan: fewest.Plan) -> None:
        def periods(rows: Sequence[Diagram]) -> str:
            return ", ".join(once(doc.period_of(d) for d in rows))
        held = len(plan.held)
        cells = [("", h.rows[0].raw.fleet, fewest.now(doc, h.rows), "Kept apart", periods(h.rows), h.why)
                 for h in plan.held]
        cells += [(plan.number(m), m.rows[0].raw.fleet, fewest.now(doc, m.rows), versions.merged_words(doc, m),
                   periods(m.rows), m.kind) for m in plan.merges]
        super().__init__(page, [*plan.held, *plan.merges], cells, [None] * held + [True] * len(plan.merges),
                         fewest.words(plan))
        self.held = QCheckBox(f"Show the {plural(held, 'group')} of diagrams kept apart only by a train split "
                              f"or the next day's train ({plural(sum(h.saves for h in plan.held), 'fewer diagram')} "
                              "if they were not)")
        self.held.setVisible(bool(held))
        self.lay.insertWidget(self.lay.count() - 1, self.held)

        def show(on: bool) -> None:
            for row in range(held):
                self.table.setRowHidden(row, not on)
            self.table.scrollToTop()
        self.held.toggled.connect(show)
        show(False)
        self.held.setChecked(not plan.merges)


MERGE_INTRO = ("Each row is one diagram whose versions could be a single one: together they run on every date the "
               "merged version would, and no others. Those that are identical are ticked. The rest differ only in a "
               "number, so look at them first: the merged version keeps each day's own next-day number. Leave any "
               "whose next-day train differs: the unit works something else the next day.")
NO_MERGES = "No versions here can be merged: they differ in their work, or merging them would add dates."


class MergeDialog(TickDialog):
    HEADS = ("Merge", "Diagram", "Unit type", "Versions", "Merged version", "How alike", "Numbers that differ")
    TITLE, WHAT, DO = "Merge diagrams", "row", "Merge"

    def __init__(self, page: QWidget, doc: Diagrams, found: Sequence[versions.Merge]) -> None:
        super().__init__(page, found, [
            (m.rows[0].key, m.rows[0].raw.fleet, m.words, versions.merged_words(doc, m), m.kind, m.numbers)
            for m in found], [m.kind == versions.SAME for m in found], MERGE_INTRO if found else NO_MERGES)


NEXT_INTRO = ("Worked out for each date from the diagrams that run on the days round it: which units stand on each "
              "road that night, and which can get out first. Those that are certain are ticked. The rest are for you "
              "to look at, with the reason beside each.")
NO_NEXT = "Every diagram here has the next-day number worked out for it, so there is nothing to put in."
ORDER = (nextday.NEW, nextday.DETAIL, nextday.DIFFERS, nextday.UNSURE, nextday.NONE, nextday.DEPOT)


class NextDayDialog(TickDialog):
    HEADS = ("Put in", "Diagram", "Days", "From", "To", "Stands at", "Next day now", "Worked out", "What it is",
             "Why")
    TITLE, WHAT, DO = "Next-day numbers", "number", "Put in"
    SIZE = (1000, 380)

    def __init__(self, page: QWidget, found: Sequence[nextday.Suggestion]) -> None:
        found = sorted(found, key=lambda s: ORDER.index(s.kind))
        places: Dict[str, str] = {}
        super().__init__(page, found, [
            (s.row.key, s.row.shown("days", places), s.row.shown("first", places), s.row.shown("last", places), s.where,
             s.was or "(none)", s.now or "(none)", nextday.KINDS[s.kind], s.why) for s in found],
            [s.ticked for s in found], NEXT_INTRO if found else NO_NEXT)
        changes = sum(bool(s.cuts and s.notes) for s in found)
        self.split = QCheckBox(f"Split those ticked where their next day changes part way "
                               f"({plural(changes, 'diagram')} here), so each version has its own number")
        self.split.setVisible(bool(changes))
        depots = [row for row, s in enumerate(found) if s.kind == nextday.DEPOT]
        self.depots = QCheckBox(f"Show the {plural(len(depots), 'diagram')} that end{'s' if len(depots) == 1 else ''} "
                                "at a depot, where a next-day number is often not wanted")
        self.depots.setVisible(bool(depots))
        for box in (self.split, self.depots):
            self.lay.insertWidget(self.lay.count() - 1, box)

        def show(on: bool) -> None:
            for row in depots:
                self.table.setRowHidden(row, not on)
            self._count()
        self.depots.toggled.connect(show)
        show(False)

    def split_too(self) -> bool:
        return self.split.isChecked()
