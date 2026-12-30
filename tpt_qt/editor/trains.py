"""The Timetable editor's trains: an Attune VPT's trains in a table and one train's calls under it."""
from __future__ import annotations

from typing import List, Optional, Sequence, Tuple

from PySide6.QtWidgets import QCheckBox, QHBoxLayout, QVBoxLayout

from rstools.vptedit import fillin
from rstools.vptedit.doc import EditError
from rstools.vptedit.model import FIELDS, Timetable, Train
from tpt_qt import theme
from tpt_qt.editor.dialogs import FillDialog, PlatformDialog, RetimeDialog
from tpt_qt.editor.models import CallModel
from tpt_qt.editor.side import Side, Tool
from tpt_qt.widgets import fit_table


class TrainSide(Side):
    NOUN, KIND, LABEL = "train", "vpt", "Attune VPT"
    FIELDS = FIELDS
    FIND = "Find trains, e.g. 1A Brighton SX"
    NO_ROW = "Select a train above to see its times."
    tt: Optional[Timetable]

    def open_doc(self, path: str) -> Timetable:
        return Timetable(path)

    def tool_list(self) -> List[Tool]:
        return [
            ("Change a detail...", "Set a detail, or find and replace in it, for the trains selected or listed.",
             self.change_detail),
            ("Retime...", "Move every time of the trains selected or listed.", self.retime),
            ("Change platforms...", "Change the platform at a location for the trains selected or listed.",
             self.replatform),
            ("Fill in and check...", "Fill in blank details, and list those that differ from trains like them.",
             self.fill_in),
            ("Fill in RSIDs...", "Give each GTR passenger train its RSID, by the rules the RSID check uses.",
             self.fill_rsids)]

    def lower_part(self, lay: QVBoxLayout) -> None:
        row = QHBoxLayout()
        self.follow = QCheckBox("Later times follow")
        self.follow.setToolTip("When a time is changed, move every later time of the train by as much.")
        row.addWidget(self.row_name, 1)
        row.addWidget(self.follow)
        lay.setSpacing(theme.GAP)
        lay.addLayout(row)
        self.calls = CallModel(self.window_.colours, self._edited, self._refused, self.follow.isChecked, self)
        self.call_view = self.lower_view(self.calls, "Times of the train selected")
        lay.addWidget(self.call_view, 1)

    def _refresh(self) -> None:
        self.calls.show(self.tt, self.current())
        super()._refresh()

    def _show_row(self) -> None:
        t = self.current()
        if t is not self.calls.train or t is None:
            self.calls.show(self.tt, t)
            fit_table(self.call_view, numbers=())
        if t is None or self.tt is None:
            self.row_name.setText(self.NO_ROW)
            return
        name = (f"{t.id}, {t.shown('dep', self.tt.places)} {t.shown('origin', self.tt.places)} to "
                f"{t.shown('dest', self.tt.places)}, {t.shown('days', self.tt.places)}")
        ways = [f"{n.text(7)} from {self.tt.place(n.text(6))}" for n in t.notes if n.text(4) == "CONTRACT"]
        self.row_name.setText(name + (f". Service code changes to {', '.join(ways)}" if ways else ""))

    def retime(self) -> None:
        self.ask(self.bulk(RetimeDialog))

    def replatform(self) -> None:
        self.ask(self.bulk(PlatformDialog))

    def fill_in(self) -> None:
        tt = self.tt
        if tt is not None and not self.running:
            self.page.work("Comparing each train with others like it...",
                           lambda: ("did", self.page.show_list, self._show_odd, fillin.look(tt)))

    def _show_odd(self, odd: Sequence[fillin.Odd]) -> None:
        if self.tt is None:
            return
        dlg = FillDialog(self, self.tt, odd)
        done = dlg.exec()
        chosen = dlg.chosen
        dlg.deleteLater()
        if done and chosen:
            try:
                fillin.put(self.tt, chosen)
            except EditError as exc:
                self._refused(str(exc))
                return
            self._edited()

    def fill_rsids(self) -> None:
        """The RSIDs filled in, from an earlier timetable's file when one is chosen."""
        tt = self.tt
        if tt is None or self.running:
            return
        from tpt_qt.editor.rsids import RsidDialog
        dlg = RsidDialog(self, self.window_)
        done, earlier = dlg.exec(), dlg.earlier.text().strip().strip('"')
        dlg.deleteLater()
        if done:
            self.page.work("Working out the RSIDs...",
                       lambda: ("did", self._put_rsids, (*fillin.rsids(tt, earlier), earlier)))

    def _put_rsids(self, found: Tuple[Sequence[Tuple[Train, str, str]], Sequence[Train], Sequence[Train], str]) -> None:
        rows, none, alone, earlier = found
        if not self._set_each(rows, "RSIDs filled in"):
            return
        for t in none:
            self.page.log_line(f"No RSID: {t.id} {t['origin']} to {t['dest']}")
        for t in alone:
            self.page.log_line(f"Portion with no partner: {t.id} {t['origin']} to {t['dest']}, {t['rsid']}")
        if none or alone:
            self._refused("\n".join(filter(None, [fillin.none_words(none, earlier), fillin.alone_words(alone)])))
        elif not rows:
            self._refused("No RSIDs were changed: every train the rules cover has one that fits.")

    def refont(self) -> None:
        super().refont()
        fit_table(self.call_view, numbers=())
