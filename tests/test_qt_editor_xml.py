"""The Timetable editor page's unit diagrams side (tpt_qt.editor.diagrams): opening an XML, changing its diagrams in the
table and in the windows, and saving a copy. The engine has its own tests (test_xmledit)."""
import os

import pytest

pytest.importorskip("PySide6")

from PySide6.QtWidgets import QMessageBox

from rstools.xmledit import fewest, nextday, versions
from rstools.xmledit.model import FIELDS, Diagrams
from test_vptedit import train as vpt_train
from test_vptedit import write as write_vpt
from test_xmledit import night, week, write
from tpt_qt.editor import xmldialogs
from tpt_qt.editor.saving import SaveDialog

COL = {f.key: i for i, f in enumerate(FIELDS)}


@pytest.fixture
def side(main_window, qtbot, tmp_path, monkeypatch):
    monkeypatch.setattr(QMessageBox, "question",                     # (the window closing asks about changes left)
                        staticmethod(lambda *a, **k: QMessageBox.StandardButton.Yes))
    w = main_window(boxes_ok=True, recent=True, notify=True, outputs=True)
    w.opts.output_root = str(tmp_path)
    w.show_tool("editor")
    page = w.page("editor")
    page.show_side("xml")
    s = page.diagrams
    s.file.set_text(write(tmp_path, *night()))
    qtbot.waitUntil(lambda: s.tt is not None and not s.running)
    return s


def keys(s):
    return [d.key for d in s.table.rows]


def answered(monkeypatch, kind, do=lambda dlg: None):
    """A window filled in by `do`, then OK pressed where it can be."""
    seen = []

    def answer(dlg):
        do(dlg)
        if hasattr(dlg, "look"):
            dlg.look()
        seen.append(dlg)
        if dlg.ok.isEnabled() and not dlg.result():
            (dlg.make if hasattr(dlg, "make") else dlg.accept)()
        return dlg.result()
    monkeypatch.setattr(kind, "exec", answer)
    return seen


def test_an_xml_is_opened_beside_the_vpt_and_each_side_keeps_its_own(side, qtbot, tmp_path):
    page = side.page
    assert keys(side) == ["BI1", "BI2", "BI3", "BI4"] and page.guide_view() == "xml"
    assert side.row_name.text().startswith("BI1, 377/4, Daily 13/12/2026")
    assert [side.work.index(0, c).data() for c in (0, 1, 5)] == ["5A01", "Brighton", "BI1, BI2"]
    assert side.table.setData(side.table.index(0, COL["number"]), "19")
    assert keys(side)[0] == "BI19" and side.tabs.tabText(1).startswith("Changes (")
    page._take_found([write_vpt(tmp_path, vpt_train("1A01BT", "101"))], None)
    qtbot.waitUntil(lambda: page.trains.tt is not None and not page.running)
    assert page.side is page.trains and page.which.value() == "vpt"
    assert page.status.text() == "Nothing has been changed yet."
    page.which.buttons["xml"].click()
    assert page.side is side and "not saved" in page.status.text()
    side.undo()
    assert keys(side)[0] == "BI1" and not side.tt.changes()


def test_a_file_chosen_for_the_side_not_shown_waits_until_it_is(side, qtbot, tmp_path):
    page = side.page
    page.trains.file.set_text(write_vpt(tmp_path, vpt_train("1A01BT", "101")))
    assert not page.running and page.trains.tt is None
    page.show_side("vpt")
    qtbot.waitUntil(lambda: page.trains.tt is not None and not page.running)
    assert page.may_leave()


def test_split_then_merge_from_their_windows(side, qtbot, monkeypatch):
    def by_date(dlg):
        assert not dlg.ok.isEnabled()
        dlg.dates.setText("rubbish")
        dlg.look()
        assert "is not a date" in dlg.said.text()
        dlg.scope.setCurrentIndex(dlg.scope.count() - 1)
        dlg.dates.setText("01/03/2027")
        dlg.days.setEditText("MTWThO, FO")
    seen = answered(monkeypatch, xmldialogs.SplitDialog, by_date)
    side.split()
    assert seen[0].ok.text() == "Split diagrams"
    assert len(side.tt.rows) == 24 and side.count.text().startswith("24 diagrams")
    ticked = answered(monkeypatch, xmldialogs.MergeDialog)
    side.view.clearSelection()
    side.merge()
    qtbot.waitUntil(lambda: bool(ticked) and not side.running)
    assert len(ticked[0].chosen) == len(ticked[0].items) and {m.kind for m in ticked[0].items} == {versions.SAME}
    assert len(side.tt.rows) < 24


def test_versions_selected_that_cannot_be_merged_say_why(side, qtbot):
    side.view.selectRow(0)
    side.view.selectionModel().select(side.table.index(1, 0), side.view.selectionModel().SelectionFlag.Select)
    side.merge()
    qtbot.waitUntil(lambda: not side.running)
    assert "BI1 and BI2 have different numbers" in side.page.action_bar.result.text.text()


def test_next_day_numbers_are_listed_with_their_reasons_and_put_in(side, qtbot, monkeypatch):
    rows = {d.key: d for d in side.tt.rows}
    found = [nextday.Suggestion(rows["BI4"], nextday.DEPOT, "", ["BI1 22+00 (F)"], "Hove Yard"),
             nextday.Suggestion(rows["BI2"], nextday.NEW, "", ["BI4 05+00 (R)"], "Hove Yard")]
    monkeypatch.setattr(nextday, "work_out", lambda doc, some, tick: (tick(1, 2), found)[1])

    def look(dlg):
        assert dlg.table.isRowHidden(1) and dlg.ok.text() == "Put in 1 ticked number"
        dlg.depots.setChecked(True)
        assert not dlg.table.isRowHidden(1) and dlg.split.isHidden()
        dlg.table.selectRow(1)
        dlg._set_selected(dlg.table.item(0, 0).checkState())
        assert dlg.ok.text() == "Put in 2 ticked numbers"
        dlg.depots.setChecked(False)
    seen = answered(monkeypatch, xmldialogs.NextDayDialog, look)
    side.next_day()
    qtbot.waitUntil(lambda: bool(seen) and not side.running)
    assert [d.shown("next", {}) for d in side.tt.rows] == ["BI3 05+00 (F)", "BI4 05+00 (R)", "BI1 22+00 (F)", ""]


def test_renumbering_in_order(side, monkeypatch):
    def first(dlg):
        assert not dlg.ok.isEnabled()
        dlg.scope.setCurrentIndex(dlg.scope.count() - 1)
        dlg.first.setText("201")
    answered(monkeypatch, xmldialogs.RenumberDialog, first)
    side.renumber()
    assert keys(side) == ["BI201", "BI202", "BI203", "BI204"]


@pytest.fixture
def midweek(side, qtbot, tmp_path):
    """An XML whose two diagrams swap numbers midweek, open on the side."""
    side.file.set_text(write(tmp_path, *week(split=(2, 3)), name="week.xml"))
    qtbot.waitUntil(lambda: side.tt is not None and side.tt.name == "week.xml" and not side.running)
    return side


def test_renumbering_and_merging_at_once_with_the_vpt_of_the_other_side(midweek, qtbot, tmp_path, monkeypatch):
    side = midweek
    path = write_vpt(tmp_path, vpt_train("5A01", "1", 5 * 3600, days=6, last="20270515"),
                     vpt_train("5A01", "9", 5 * 3600, days=56, last="20270515"),
                     vpt_train("5A02", "2", 6 * 3600, last="20270515"))
    side.page.trains.file.set_text(path)

    def ask(dlg):
        assert dlg.path == path and dlg.scope.count() == 1 and dlg.ok.text() == "Find merges"
        dlg.vpt.set_text(path + "x")
        dlg.look()
        assert "x" in dlg.said.text() and dlg.result() == 0
        dlg.vpt.set_text(path)
    answered(monkeypatch, xmldialogs.FewestDialog, ask)

    def look(dlg):
        last = dlg.table.columnCount() - 1
        assert dlg.ok.text() == "Renumber and merge 3 ticked rows"
        assert dlg.table.item(1, 3).text() in ("BI1 MO, TO", "BI1 MO, TO; BI2 WO, ThO")
        assert dlg.held.text() == ("Show the 1 group of diagrams kept apart only by a train split "
                                   "or the next day's train (1 fewer diagram if they were not)")
        assert dlg.table.isRowHidden(0)
        dlg.held.setChecked(True)
        assert not dlg.table.isRowHidden(0) and dlg.table.item(0, last).text().startswith("5A01 is split (")
        dlg.table.selectAll()
        dlg._set_selected(dlg.table.item(1, 0).checkState())
        assert len(dlg.ticked()) == 3
    seen = answered(monkeypatch, xmldialogs.PlanDialog, look)
    side.merge_most()
    qtbot.waitUntil(lambda: bool(seen) and not side.running)
    assert len(side.tt.rows) == 5 and [d.key for d in side.tt.rows].count("BI1") == 3
    side.undo()
    assert len(side.tt.rows) == 10 and not side.tt.changes()


def test_renumbering_and_merging_uses_the_vpt_already_open_and_says_when_nothing_is_gained(side, qtbot, tmp_path,
                                                                                          monkeypatch):
    page = side.page
    page.trains.file.set_text(write_vpt(tmp_path, vpt_train("1A01BT", "101")))
    page.show_side("vpt")
    qtbot.waitUntil(lambda: page.trains.tt is not None and not page.running)
    page.show_side("xml")
    given = []
    real = fewest.work_out
    monkeypatch.setattr(fewest, "work_out", lambda doc, rows, vpt, tick: (given.append(vpt), tick(1, 2),
                                                                          real(doc, rows, vpt, tick))[2])
    answered(monkeypatch, xmldialogs.FewestDialog)
    seen = answered(monkeypatch, xmldialogs.PlanDialog, lambda dlg: given.append(dlg.held.isHidden()))
    side.merge_most()
    qtbot.waitUntil(lambda: bool(seen) and not side.running)
    assert given == [page.trains.tt, True] and not side.tt.changes()


def test_the_merge_checks_files_open_in_the_editor(side, qtbot, tmp_path):
    w = side.window_
    vpt = write_vpt(tmp_path, vpt_train("1A01BT", "101"))
    xml = write(tmp_path, *week(), name="other.xml")
    w.show_tool("stock")
    stock = w.page("stock")
    stock._run_task, stock._ran = "Merge check", ("merges", {"berth:0": xml, "berth:1": vpt})
    stock._tell("Done")
    button = next(b for b in stock.action_bar.result.buttons if b.text().startswith("Renumber and merge"))
    button.click()
    qtbot.waitUntil(lambda: side.tt.name == "other.xml" and not side.running)
    assert w.current_tool() == "editor" and side.page.trains.file.text() == vpt


def test_every_diagram_can_be_checked_not_only_those_changed(side):
    assert side.tabs.tabText(2) == "To check"
    side.tt.set_field([side.tt.rows[1]], "next", "BI3 05+00 (F)")
    side._edited()
    n = len(side.problem_model.rows)
    side.every.setChecked(True)
    assert n and len(side.problem_model.rows) >= n and side.tabs.tabText(2).startswith("To check (")


def test_a_copy_of_the_diagrams_is_saved_and_the_file_left_alone(side, qtbot, tmp_path, monkeypatch):
    with open(side.tt.path, "rb") as fh:
        was = fh.read()
    side.table.setData(side.table.index(1, COL["next"]), "4")
    seen = []
    monkeypatch.setattr(SaveDialog, "exec", lambda dlg: (dlg.look(), seen.append(dlg.said.text()), True)[2])
    side.page.run()
    qtbot.waitUntil(lambda: not side.running)
    assert seen == ["All 4 diagrams will be saved, 1 of them changed."] and not side.tt.unsaved
    assert {"plan – edited.xml", "plan – edited.xlsx"} <= set(os.listdir(tmp_path))
    assert Diagrams(str(tmp_path / "plan – edited.xml")).rows[1].shown("next", {}) == "BI4 05+00 (R)"
    with open(side.tt.path, "rb") as fh:
        assert fh.read() == was


def test_an_xml_that_cannot_be_read_says_so(side, qtbot, tmp_path):
    bad = tmp_path / "bad.xml"
    bad.write_text("not a timetable", encoding="utf8")
    side.file.set_text(str(bad))
    qtbot.waitUntil(lambda: not side.running)
    assert "could not be read as an Attune XML" in side.page.action_bar.result.text.text()
    assert side.file.text() == side.tt.path and keys(side)


def test_the_cell_stays_where_it_was_after_a_diagram_is_changed(side):
    """(5.0.95)"""
    at = side.table.index(2, COL["notes"])
    side.view.setCurrentIndex(at)
    side.table.setData(at, "Wash")
    now = side.view.currentIndex()
    assert (now.row(), now.column()) == (2, COL["notes"]) and side.current().key == "BI3"


def test_dates_the_same_for_every_version_are_said_once(side):
    one = side.tt.rows[0]
    assert versions.Merge(versions.SAME, [one, one], 0).words == "Daily + Daily 13/12/2026 to 15/05/2027"
