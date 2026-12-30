"""The Timetable editor's unit diagrams: an Attune XML's diagrams in a table and one diagram's work under it."""
from __future__ import annotations

from typing import List, Optional, Sequence

from PySide6.QtWidgets import QCheckBox, QVBoxLayout, QWidget

from rstools.filetypes import dialog_filter, exts
from rstools.naming import plural
from rstools.xmledit import fewest, nextday, versions
from rstools.xmledit.model import FIELDS, Diagrams
from tpt_qt import theme
from tpt_qt.editor.models import WorkModel
from tpt_qt.editor.side import Side, Tool
from tpt_qt.editor.xmldialogs import FewestDialog, MergeDialog, NextDayDialog, PlanDialog, RenumberDialog, SplitDialog
from tpt_qt.widgets import FileBox, fit_table, open_files

EVERY = "Every diagram, not only those changed"


class DiagramSide(Side):
    NOUN, KIND, LABEL = "diagram", "xml", "Attune XML"
    FIELDS = FIELDS
    FIND = "Find diagrams, e.g. BI 377/4 SX"
    NO_ROW = "Select a diagram above to see its work."
    tt: Optional[Diagrams]

    def open_doc(self, path: str) -> Diagrams:
        doc = Diagrams(path)
        for d in doc.rows:                                 # (read here, off the window's thread, not as it is shown)
            d.shown("period", doc.places)
        return doc

    def tool_list(self) -> List[Tool]:
        return [
            ("Change a detail...", "Set a detail, or find and replace in it, for the diagrams selected or listed.",
             self.change_detail),
            ("Split...", "Make each diagram into a version for each part of the timetable, or for some of its days.",
             self.split),
            ("Merge...", "Make versions of a diagram that are the same into one: those selected (two or more), else "
             "all listed.", self.merge),
            ("Next-day numbers...", "Work out which diagram each unit works next, date by date, and put its number in, "
             "for those selected (two or more), else all listed.", self.next_day),
            ("Renumber...", "Give diagrams new numbers in order.", self.renumber),
            ("Renumber and merge...", "Make the fewest diagrams: renumber where that lets more versions be one, and "
             "merge them. Train splits in the VPT are kept.", self.merge_most)]

    def lower_part(self, lay: QVBoxLayout) -> None:
        self.row_name.setWordWrap(True)
        lay.addWidget(self.row_name)
        self.work = WorkModel(self.window_.colours, self)
        self.work_view = self.lower_view(self.work, "Work of the diagram selected")
        lay.addWidget(self.work_view, 1)

    def check_tab(self) -> QWidget:
        holder = QWidget()
        lay = QVBoxLayout(holder)
        lay.setContentsMargins(theme.GAP, theme.GAP, theme.GAP, theme.GAP)
        lay.setSpacing(theme.GAP)
        self.every = QCheckBox(EVERY)
        self.every.setToolTip("Check the diagrams nothing was changed on as well, as the file has them.")
        self.every.toggled.connect(lambda _on: self._check())
        lay.addWidget(self.every)
        lay.addWidget(self.problem_view, 1)
        return holder

    def problems(self):
        if self.tt is None or not self.every.isChecked():
            return super().problems()
        from rstools.xmledit.checks import problems
        return problems(self.tt)

    def _show_row(self) -> None:
        d, doc = self.current(), self.tt
        if d is None or doc is None:
            self.work.show([])
            self.row_name.setText(self.NO_ROW)
            return
        self.work.show(d.work())
        fit_table(self.work_view, numbers=())
        others = len(doc.versions(d.key)) - 1
        words = [f"{d.key}, {d.raw.fleet}, {d.dates_words()}"]
        words += [f"next day {said}"] if (said := d.shown("next", doc.places)) else []
        words += [f"{plural(others, 'other version')} of it"] if others else []
        self.row_name.setText(", ".join(words))

    # ------------------------------------------------------------------------------------------------ the tools
    def split(self) -> None:
        self.ask(self.bulk(SplitDialog))

    def renumber(self) -> None:
        self.ask(self.bulk(RenumberDialog))

    def merge(self) -> None:
        """What can be merged among the diagrams selected (two or more), else among those listed."""
        doc, chosen = self.tt, self.selected()
        if doc is None or self.running:
            return
        rows = chosen if len(chosen) > 1 else list(self.table.rows)

        def look() -> List[versions.Merge]:
            found = versions.merges(doc, rows, weekend=rows is chosen)
            return found or ([versions.pick(doc, rows)] if rows is chosen else [])
        self.page.work("Looking for versions that can be merged...",
                       lambda: ("did", self.page.show_list, self._show_merges, look()))

    def _show_merges(self, found: Sequence[versions.Merge]) -> None:
        doc = self.tt
        if doc is None:
            return
        dlg = MergeDialog(self, doc, found)
        done, chosen = dlg.exec(), dlg.chosen
        dlg.deleteLater()
        if done and chosen:
            self.do(lambda: versions.merge(doc, chosen))

    def merge_most(self) -> None:
        """The diagrams chosen renumbered and merged into the fewest, the VPT's train splits kept."""
        doc, page = self.tt, self.page
        if doc is None or self.running:
            return
        box = FileBox("VPT", lambda: self.window_.recent_files("editor_vpt", exts("vpt")),
                      open_files("Choose the VPT", dialog_filter("vpt")))
        dlg = FewestDialog(self, self.selected(), list(self.table.rows), box, page.trains.file.text())
        done, rows, path = dlg.exec(), dlg.rows, dlg.path
        dlg.deleteLater()
        if not done:
            return
        vpt, q = page.trains.tt, page.q

        def tick(n: int, of: int) -> None:
            q.put(("progress", n / max(of, 1), f"Looking for the fewest diagrams: {100 * n // max(of, 1)}%..."))

        def look() -> fewest.Plan:
            from rstools.vptedit.model import Timetable
            trains = None if not path else vpt if vpt is not None and vpt.path == path else Timetable(path)
            return fewest.work_out(doc, rows, trains, tick)
        page.work("Looking for the fewest diagrams...", lambda: ("did", page.show_list, self._show_plan, look()))

    def _show_plan(self, plan: fewest.Plan) -> None:
        doc = self.tt
        if doc is None:
            return
        dlg = PlanDialog(self, doc, plan)
        done, chosen = dlg.exec(), dlg.chosen
        dlg.deleteLater()
        if done and chosen:
            self.do(lambda: fewest.apply(doc, plan, chosen))

    def next_day(self) -> None:
        """The next-day numbers of the diagrams selected (two or more), else of those listed."""
        doc, chosen = self.tt, self.selected()
        if doc is None or self.running:
            return
        rows, q = chosen if len(chosen) > 1 else list(self.table.rows), self.page.q

        def tick(n: int, of: int) -> None:
            q.put(("progress", n / max(of, 1), f"Working out the next-day numbers: {n:,} of {plural(of, 'date')}..."))
        self.page.work("Working out the next-day numbers...",
                       lambda: ("did", self.page.show_list, self._show_next, nextday.work_out(doc, rows, tick)))

    def _show_next(self, found: Sequence[nextday.Suggestion]) -> None:
        doc = self.tt
        if doc is None:
            return
        dlg = NextDayDialog(self, found)
        done, chosen, split = dlg.exec(), dlg.chosen, dlg.split_too()
        dlg.deleteLater()
        if done and chosen:
            self.do(lambda: nextday.apply(doc, chosen, split))

    def refont(self) -> None:
        super().refont()
        fit_table(self.work_view, numbers=())
