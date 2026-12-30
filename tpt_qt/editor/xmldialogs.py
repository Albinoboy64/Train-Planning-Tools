"""The Timetable editor's windows for unit diagrams: split, merge, renumber and next-day numbers. The rules are
rstools.xmledit's."""
from __future__ import annotations

from typing import Callable, Dict, List, Optional, Sequence, Tuple

from PySide6.QtWidgets import QCheckBox, QComboBox, QLineEdit, QWidget

from rstools.naming import plural
from rstools.vptedit.doc import typed_dates
from rstools.xmledit import nextday, versions
from rstools.xmledit.model import Diagram, Diagrams, Step
from tpt_qt.editor.dialogs import BulkDialog, TickDialog
from tpt_qt.widgets import Pills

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
        self._suggested: Optional[List[Tuple[Diagram, str]]] = None
        self.how = Pills([("order", "In order"), ("merge", "So that more versions can merge")], exclusive=True,
                         label="How")
        self.how.set_chosen(["order"])
        self.first = QLineEdit()
        self.first.setPlaceholderText("e.g. 201")
        self.form.add_row("Number them", self.how, tip="In order: from the first number, in the order the page lists "
                          "them, every version of a diagram keeping one number. So that more can merge: the numbers "
                          "the merge check suggests.")
        self.form.add_row("First number", self.first, key="first")
        self.how.toggled.connect(self._how)
        self.first.textChanged.connect(self.later)

    def _how(self) -> None:
        for w in self.form.rows["first"][:2]:
            if w is not None:
                w.setVisible(self.how.value() == "order")
        self.later()

    def action(self) -> Optional[Callable[[], Step]]:
        if self.how.value() == "merge":
            return self._suggest
        if not self.first.text().strip():
            return None
        return lambda: versions.renumber(self.tt, versions.in_order(self.tt, self.trains(), self.first.text()))

    def _suggest(self) -> Step:
        if self._suggested is None:
            self._suggested = versions.numbering(self.tt)
        among = {d.n for d in self.trains()}
        return versions.renumber(self.tt, [(d, new) for d, new in self._suggested if d.n in among],
                                 "Renumbered so that more can merge")


MERGE_INTRO = ("Each row is one diagram whose versions could be a single one: together they run on every date the "
               "merged version would, and no others. Those that are identical are ticked. The rest differ only in a "
               "number, so look at them first: the merged version keeps each day's own next-day number.")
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
        self.split = QCheckBox(f"Split those ticked where their next day changes part way ({changes:,} here do), "
                               "so each version has its own number")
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
