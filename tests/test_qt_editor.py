"""The Timetable editor page (tpt_qt.editor): opening a VPT, finding trains, changing them in the tables and in the
bulk windows, and saving a copy. The engine has its own tests (test_vptedit)."""
import os

import pytest

pytest.importorskip("PySide6")

from PySide6.QtCore import Qt
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QMessageBox

from rstools.vptedit import report
from rstools.vptedit.choose import Rule
from rstools.vptedit.model import FIELDS, Timetable
from test_vptedit import CODE, HOUR, OTHER, SO, SOUTHERN, train, write
from tpt_qt.editor import dialogs
from tpt_qt.editor.saving import SaveDialog

COL = {f.key: i for i, f in enumerate(FIELDS)}


@pytest.fixture
def page(main_window, qtbot, tmp_path, monkeypatch):
    monkeypatch.setattr(QMessageBox, "question",                     # (the window closing asks about changes left)
                        staticmethod(lambda *a, **k: QMessageBox.StandardButton.Yes))
    w = main_window(boxes_ok=True, recent=True, notify=True, outputs=True)
    w.opts.output_root = str(tmp_path)
    w.show_tool("editor")
    p = w.page("editor").trains
    p.file.set_text(write(tmp_path, train("1A01BT", "101"), train("1A03BT", "103", 9 * HOUR),
                          train("2B05BT", "105", 10 * HOUR), train("2B05BU", "106", 10 * HOUR, days=SO)))
    qtbot.waitUntil(lambda: p.tt is not None and not p.running)
    return p


def ids(p):
    return [t.id for t in p.table.rows]


def cell(p, row, key):
    return p.table.index(row, COL[key])


def test_a_vpt_is_opened_as_it_is_chosen_and_its_first_train_shown(page):
    assert ids(page) == ["1A01BT", "1A03BT", "2B05BT", "2B05BU"]
    assert page.calls.rowCount() == 4 and page.row_name.text().startswith("1A01BT, 08:00 ")
    assert not page.undo_button.isEnabled() and all(b.isEnabled() for b in page.tools)


@pytest.mark.parametrize("size", ["normal", "xlarge"])
def test_every_control_is_in_reach_in_the_smallest_window(page, qtbot, size):
    w = page.window_
    w.set_text_size(size)
    w.resize(1, 1)
    row = page.search.parentWidget()
    qtbot.waitUntil(lambda: all(row.rect().contains(b.geometry()) for b in [page.search, page.only, *page.tools]))
    assert page.view.height() >= 170 and page.call_view.height() >= 130
    assert w.app_name.fontMetrics().horizontalAdvance("Timetable editor") < w.buttons["editor"].width() - 38
    w.set_text_size("normal")


def test_the_search_finds_words_in_any_detail_and_days_whole(page):
    page.search.setText("2b so")
    page._list()
    assert ids(page) == ["2B05BU"] and page.count.text() == "1 of 4 trains listed."
    page.search.setText("")
    page._list()
    page.table.sort(COL["dep"], Qt.SortOrder.DescendingOrder)
    assert ids(page)[-1] == "1A01BT"


def test_typing_in_a_cell_changes_the_train_and_undo_takes_it_back(page):
    assert page.table.setData(cell(page, 0, "service"), OTHER)
    assert page.tt.trains[0]["service"] == OTHER and page.tabs.tabText(1) == "Changes (1)"
    assert page.page.status.text() == "1 change to 1 train, not saved."
    assert cell(page, 0, "service").data(Qt.ItemDataRole.BackgroundRole) is not None
    assert not page.table.setData(cell(page, 0, "service"), "12")
    assert "8 digits" in page.page.action_bar.result.text.text()
    assert not cell(page, 0, "origin").flags() & Qt.ItemFlag.ItemIsEditable
    page.undo()
    assert page.tt.trains[0]["service"] == CODE and page.tabs.tabText(1) == "Changes"
    page.redo()
    page.only.setChecked(True)
    assert ids(page) == ["1A01BT"]
    page.go_to(4)                                           # (not listed: the search is cleared to show it)
    assert page.current().id == "2B05BU" and not page.only.isChecked()


def test_a_time_typed_for_a_call_moves_the_later_ones_when_ticked(page):
    page.follow.setChecked(True)
    assert page.calls.setData(page.calls.index(2, 2), "08:45")
    assert page.calls.index(3, 1).data() == "09:05"
    assert page.calls.index(3, 1).data(Qt.ItemDataRole.ToolTipRole) == "Was 09:01"
    assert cell(page, 0, "arr").data() == "09:05"


def test_rows_copied_in_excel_are_pasted_and_a_cell_filled_down(page, qtbot):
    view = page.view
    QGuiApplication.clipboard().setText("24999007\tEE\r\n24999008\tOO\r\n")
    view.setCurrentIndex(cell(page, 1, "service"))
    page.paste_cells()
    assert [(t["service"], t["category"]) for t in page.tt.trains] == [
        (CODE, "XX"), ("24999007", "EE"), ("24999008", "OO"), (CODE, "XX")]
    assert len(page.tt.done) == 1                           # (one paste, one undo)
    view.clearSelection()
    for row in (1, 2, 3):
        view.selectionModel().select(cell(page, row, "category"), view.selectionModel().SelectionFlag.Select)
    qtbot.keyClick(view, Qt.Key.Key_D, Qt.KeyboardModifier.ControlModifier)
    assert [t["category"] for t in page.tt.trains] == ["XX", "EE", "EE", "EE"]
    page.copy_cells()
    assert QGuiApplication.clipboard().text() == "EE\nEE\nEE"


def test_each_bulk_window_lists_its_changes_before_making_them(page):
    tt, listed = page.tt, page.table.rows
    detail = dialogs.DetailDialog(page, tt, listed[:2], listed)
    assert not detail.ok.isEnabled()
    detail.choose("service")
    detail.value.setEditText(OTHER)
    detail.look()
    assert detail.said.text() == "2 changes to 2 trains." and tt.changes() == []
    detail.scope.setCurrentIndex(1)
    assert detail.said.text() == "4 changes to 4 trains."
    detail.value.setEditText("12")
    detail.look()
    assert "8 digits" in detail.said.text() and not detail.ok.isEnabled()
    detail.how.set_chosen(["replace"])
    detail._how()
    detail.find_text.setText("9001")
    detail.value.setEditText("9003")
    detail.make()
    assert detail.made is not None and {t["service"] for t in tt.trains} == {"24999003"}
    retime = dialogs.RetimeDialog(page, tt, [], listed)
    retime.minutes.setText("1½")
    retime.way.set_chosen(["earlier"])
    retime.make()
    assert tt.trains[0].shown("dep", {}) == "07:58½"
    plats = dialogs.PlatformDialog(page, tt, listed[:1], listed)
    assert plats.was.count() == 2                           # (any platform, and the one the train has)
    plats.loc.setCurrentIndex(plats.loc.findData("BRGHTN"))
    plats.now.setText("8")
    plats.make()
    assert tt.trains[0].calls()[0].shown("plat") == "8" and tt.trains[1].calls()[0].shown("plat") == "4"
    for dlg in (detail, retime, plats):
        dlg.deleteLater()


def test_blank_details_are_ticked_to_fill_in(page, monkeypatch):
    from rstools.vptedit.fillin import Odd
    t, u = page.tt.trains[:2]
    page.tt.set_field([t], "category", "")
    odd = [Odd(t, "category", "", "XX", 9, 9), Odd(u, "load", "377", "700", 9, 9)]
    seen = []

    def shown(dlg):
        seen.append((dlg.ok.text(), dlg.table.rowCount()))
        dlg.accept()
        return 1
    monkeypatch.setattr(dialogs.FillDialog, "exec", shown)
    page._show_odd(odd)
    assert seen == [("Change 1 ticked detail", 2)] and (t["category"], u["load"]) == ("XX", "377")


def test_the_checks_run_on_a_helper_thread_and_end(page, qtbot, monkeypatch):
    got = []
    monkeypatch.setattr(page, "_show_odd", got.append)
    page.fill_in()
    qtbot.waitUntil(lambda: bool(got) and not page.running)
    assert got == [[]] and all(b.isEnabled() for b in page.tools)
    monkeypatch.setattr("tpt_qt.editor.rsids.RsidDialog.exec", lambda self: 1)
    page.tt.set_field(page.tt.trains, "service", SOUTHERN)
    page.fill_rsids()
    qtbot.waitUntil(lambda: not page.running)
    assert all(t["rsid"] for t in page.tt.trains)


def test_the_page_says_which_trains_could_not_be_given_an_rsid(page):
    t = page.tt.trains[0]
    page._put_rsids(([(page.tt.trains[1], "rsid", "0230")], [t], [page.tt.trains[1]], ""))
    said = page.page.action_bar.result.text.text()
    assert "1 passenger train still has no RSID." in said and page.tt.trains[1]["rsid"] == "0230"
    assert "1 portion of trains that attach or divide has an RSID that no other portion has" in said
    log = page.page.log.toPlainText()
    assert f"No RSID: {t.id}" in log and f"Portion with no partner: {page.tt.trains[1].id}" in log
    page._put_rsids(([], [t, page.tt.trains[1]], [], "before.vpt"))
    assert "2 passenger trains still have no RSID." in page.page.action_bar.result.text.text()


def saving(monkeypatch, do=lambda dlg: None):
    """The Save a copy window filled in by `do` and answered: OK where it can be pressed, else Cancel."""
    seen = []

    def answer(dlg):
        do(dlg)
        dlg.look()
        seen.append(dlg.said.text())
        return dlg.ok.isEnabled()
    monkeypatch.setattr(SaveDialog, "exec", answer)
    return seen


def test_a_copy_is_saved_with_its_workbook_and_the_file_left_alone(page, qtbot, tmp_path, monkeypatch):
    seen = saving(monkeypatch)
    page.save()
    assert not page.running and seen == [report.nothing(page.tt)]
    with open(page.tt.path, "rb") as fh:
        was = fh.read()
    page.table.setData(cell(page, 0, "service"), OTHER)
    page.save()
    qtbot.waitUntil(lambda: not page.running)
    assert {"plan – edited.vpt", "plan – edited.xlsx"} <= set(os.listdir(tmp_path)) and not page.tt.unsaved
    assert seen[1] == "All 4 trains will be saved, 1 of them changed."
    with open(page.tt.path, "rb") as fh:
        assert fh.read() == was


def test_only_the_trains_chosen_are_saved_and_the_choice_is_offered_again(page, qtbot, tmp_path, monkeypatch):
    page.table.setData(cell(page, 0, "service"), OTHER)
    page.table.setData(cell(page, 3, "service"), OTHER)

    def weekday(dlg):
        assert [dlg.scope.itemData(i) for i in range(dlg.scope.count())][:2] == ["all", "changed"]
        dlg.scope.setCurrentIndex(1)
        dlg.days.set_chosen(["0"])
        row = dlg.add_rule()
        assert not dlg.match.isVisibleTo(dlg) and row.isVisibleTo(dlg)
        dlg.look()
        assert "Type what to look for in Train" in dlg.said.text() and not dlg.ok.isEnabled()
        row.how.setCurrentIndex(row.how.findData("starts"))
        row.text.setText("1a")
        dlg.remove_rule(dlg.add_rule())
    seen = saving(monkeypatch, weekday)
    page.save()
    qtbot.waitUntil(lambda: not page.running)
    assert seen == ["1 of 4 trains will be saved, 1 of them changed. 1 train you changed is not in it."]
    assert [t.id for t in Timetable(str(tmp_path / "plan – chosen trains.vpt")).trains] == ["1A01BT"]
    said = page.page.action_bar.result.text.text()
    assert "1 of 4 trains saved in plan – chosen trains.vpt" in said and page.tt.unsaved
    again = SaveDialog(page, page.tt, [], page.table.rows, page._chose)
    qtbot.addWidget(again)
    assert again.state() == page._chose and again.scope.currentData() == "changed" and len(again.rules) == 1


def test_a_filter_offers_only_what_suits_its_detail(page, qtbot):
    dlg = SaveDialog(page, page.tt, page.tt.trains[:1], page.tt.trains[:2])
    qtbot.addWidget(dlg)
    assert [dlg.scope.itemData(i) for i in range(dlg.scope.count())] == ["all", "listed", "selected"]
    row = dlg.add_rule(Rule("dep", "after", "09:00"))
    assert row.rule() == Rule("dep", "after", "09:00") and row.how.findData("has") < 0
    row.detail.setCurrentIndex(row.detail.findData("service"))
    row.how.setCurrentIndex(row.how.findData("blank"))
    assert not row.text.isVisibleTo(dlg)
    dlg.first.setText("rubbish")
    dlg.look()
    assert "is not a date" in dlg.said.text() and not dlg.ok.isEnabled()


def test_changes_not_saved_are_asked_about_before_they_are_left(page, monkeypatch):
    asked = []
    yes = QMessageBox.question

    def answer(*args, **_kw):
        asked.append(args[2])
        return QMessageBox.StandardButton.No
    monkeypatch.setattr(QMessageBox, "question", staticmethod(answer))
    assert page.page.may_leave() and not asked
    page.table.setData(cell(page, 0, "service"), OTHER)
    assert not page.page.may_leave() and "plan.vpt have not been saved" in asked[0]
    page.window_.close()
    assert page.window_.isVisible() and len(asked) == 2
    monkeypatch.setattr(QMessageBox, "question", staticmethod(yes))


def test_a_file_that_cannot_be_opened_says_why_and_keeps_the_one_open(page, qtbot, tmp_path):
    bad = tmp_path / "bad.vpt"
    bad.write_text("not a timetable", encoding="utf8")
    page.file.set_text(str(bad))
    qtbot.waitUntil(lambda: not page.running)
    assert "not an Attune Voyager plan train export" in page.page.action_bar.result.text.text()
    assert page.tt.name == "plan.vpt" and ids(page) and page.file.text() == page.tt.path


def test_the_sample_vpt_opens_with_its_trains(page, qtbot):
    from PySide6.QtWidgets import QPushButton
    buttons = page.page.timetable_line.findChildren(QPushButton)
    sample = next(b for b in buttons if b.text() == "Try it with sample files")
    sample.click()
    qtbot.waitUntil(lambda: page.tt.name == "cwnbuild.vpt" and not page.running)
    assert ids(page) and page.calls.rowCount()


# ---------------------------------------------------------------------------------- what the check of 5.0.95 found
def test_the_cell_stays_where_it_was_after_a_change_in_a_sorted_column(page):
    """(5.0.95) The table went back to its first row after every change."""
    page.view.sortByColumn(COL["service"], Qt.SortOrder.AscendingOrder)
    page.view.setCurrentIndex(cell(page, 2, "service"))
    page.table.setData(cell(page, 2, "service"), "00000001")
    at = page.view.currentIndex()
    assert (at.row(), at.column()) == (2, COL["service"]) and ids(page)[2] == "2B05BT"
    page.call_view.setCurrentIndex(page.calls.index(2, 2))
    page.calls.setData(page.calls.index(2, 2), "10:43")
    assert (page.call_view.currentIndex().row(), page.call_view.currentIndex().column()) == (2, 2)
    page.view.sortByColumn(-1, Qt.SortOrder.AscendingOrder)
    assert ids(page)[0] == "1A01BT"


def test_a_cell_still_being_typed_in_is_part_of_what_is_saved(page, qtbot, monkeypatch):
    seen = saving(monkeypatch)
    page.view.setCurrentIndex(cell(page, 0, "service"))
    page.view.edit(cell(page, 0, "service"))
    page.view.indexWidget(cell(page, 0, "service")).setText(OTHER)
    page.save()
    qtbot.waitUntil(lambda: not page.running)
    assert seen == ["All 4 trains will be saved, 1 of them changed."] and page.tt.trains[0]["service"] == OTHER
    page.view.edit(cell(page, 0, "service"))
    page.view.indexWidget(cell(page, 0, "service")).setText("12")
    page.save()
    assert len(seen) == 1 and "8 digits" in page.page.action_bar.result.text.text()


def test_a_whole_row_copied_goes_back_and_blank_cells_are_pasted(page):
    """(5.0.95) A row with the grey columns in it was refused, and blank cells at the end were left out."""
    page.view.selectRow(1)
    page.copy_cells()
    page.paste_cells()
    assert page.tt.changes() == []
    page.view.setCurrentIndex(cell(page, 1, "service"))
    QGuiApplication.clipboard().setText("24999007\r\n\r\n")
    page.view.clearSelection()
    page.paste_cells()
    assert [t["service"].strip() for t in page.tt.trains] == [CODE, "24999007", "", CODE]


def test_the_search_is_gone_when_another_file_is_opened_and_follows_a_change_typed_back(page):
    page.search.setText(OTHER)
    page._list()
    assert not ids(page)
    page.search.setText("")
    page._list()
    page.table.setData(cell(page, 0, "service"), OTHER)
    page.search.setText(OTHER)
    page._list()
    assert ids(page) == ["1A01BT"]
    page.undo()
    page._list()
    assert not ids(page)


def test_lists_in_the_bulk_windows_take_what_is_typed(page, qtbot):
    """(5.0.95) The list finished the typing with one of its own, and a location no train stops at was passed over."""
    detail = dialogs.DetailDialog(page, page.tt, page.table.rows[:1], page.table.rows)
    qtbot.addWidget(detail)
    detail.choose("service")
    box = detail.value.lineEdit()
    box.selectAll()
    qtbot.keyClicks(box, CODE[:4])
    assert box.text() == CODE[:4]
    plats = dialogs.PlatformDialog(page, page.tt, page.table.rows[:1], page.table.rows)
    qtbot.addWidget(plats)
    plats.loc.setEditText("Nowhere at all")
    plats.now.setText("8")
    plats.look()
    assert not plats.ok.isEnabled() and "Nowhere at all" in plats.said.text()


def test_stop_while_a_file_is_read_keeps_the_one_open(page, qtbot, tmp_path, monkeypatch):
    import threading
    go, real = threading.Event(), page.open_doc
    monkeypatch.setattr(page, "open_doc", lambda path: (go.wait(10), real(path))[1])
    page.file.set_text(write(tmp_path, train("1Z99BT", "199"), name="other.vpt"))
    assert page.running and not page.page.timetable_line.isEnabled()
    page.page.stop_run()
    go.set()
    qtbot.waitUntil(lambda: not page.running)
    assert page.tt.name == "plan.vpt" and page.file.text() == page.tt.path


def test_a_list_worked_out_while_another_tool_is_shown_waits_for_the_page(page, qtbot):
    shown = []
    page.window_.show_tool("timing")
    page.page.show_list(shown.append, "found")
    assert not shown
    page.window_.show_tool("editor")
    qtbot.waitUntil(lambda: shown == ["found"])


def test_a_dropped_file_that_is_already_open_is_read_again(page, qtbot, tmp_path):
    write(tmp_path, train("1Z99BT", "199"))
    page.take(page.tt.path)
    qtbot.waitUntil(lambda: not page.running)
    assert ids(page) == ["1Z99BT"]
