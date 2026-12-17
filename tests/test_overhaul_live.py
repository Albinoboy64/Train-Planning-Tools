"""The UI overhaul's Side by side page: the footer action bar and its result bar (problems before a run, failures),
the empty list's and details' hints, the tick column's heading, boxes taking several files, the Timing tasks in
Timing Tools' order, a CWN's days read before Compare, the note saying which other page's choices a task follows,
the finish notification's words, the page's texts (titles with a colon, sentence case, tooltips ending with a full
stop) and its layout in a narrow or short window. Synthetic data only; menus are never shown. Skipped where PySide6
is not installed."""
import os
import sys

import pytest

pytest.importorskip("PySide6")

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtWidgets import QAbstractButton, QMessageBox, QWidget  # noqa: E402

from cwn_compare.options import Options  # noqa: E402
from rstools.live import choices, routeview  # noqa: E402
from rstools.live.adapters import MODE_GROUPS  # noqa: E402
from rstools.live.specs import FILES  # noqa: E402
from tpt_qt import app as qt_app, shell, widgets  # noqa: E402
from tpt_qt.live import trains  # noqa: E402


@pytest.fixture
def tab(qtbot, monkeypatch, tmp_path):
    for name in ("information", "warning", "critical", "question"):
        monkeypatch.setattr(QMessageBox, name, staticmethod(lambda *a, **k: QMessageBox.StandardButton.Ok))
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "appdata"))
    qt_app.make_app()
    w = shell.MainWindow(Options(), save_settings=False)
    monkeypatch.setattr(w.host, "recent", lambda paths: True)
    monkeypatch.setattr(w.host, "notify", lambda *a, **k: True)
    monkeypatch.setattr(w, "open_outputs", lambda *a, **k: None)
    told = []
    monkeypatch.setattr(w, "notify_done", lambda title, message, ok=True: told.append((title, message, ok)))
    qtbot.addWidget(w)
    w.resize(1300, 900)
    w.show()
    qtbot.waitExposed(w)
    w.show_tool("live")
    t = w.page("live")
    t.told = told
    return t


def _compared(tab, qtbot, d):
    import test_timetable as tt
    g_path, n_path = tt._books(d)
    tab.set_mode("timetables")
    tab.boxes["a"].set_text(g_path)
    tab.boxes["b"].set_text(n_path)
    tab.run()
    qtbot.waitUntil(lambda: not tab.running and tab.result is not None, timeout=60000)


def test_the_page_ends_with_an_action_bar_and_a_problem_is_said_in_its_result_bar(tab, qtbot):
    assert isinstance(tab.action_bar, widgets.ActionBar) and tab.result_bar is tab.action_bar.result
    assert tab.action_bar.run_bar is tab.run_bar and isinstance(tab.status, widgets.StatusLine)
    tab.set_mode("cwn")
    tab.run()                                            # nothing chosen
    assert not tab.running and tab.result_bar.isVisibleTo(tab)
    assert tab.result_bar.state == "warn"
    assert tab.result_bar.accessibleDescription().startswith("Choose the original CWN")
    qtbot.waitUntil(lambda: tab.boxes["a"].isAncestorOf(tab.window_.focusWidget()), timeout=3000)  # (the box)
    tab.set_mode("timetables")                           # another task: the old problem goes
    assert not tab.result_bar.isVisibleTo(tab)


def test_a_failed_run_is_told_in_the_result_bar_and_the_notification(tab):
    tab.set_mode("timetables")
    tab._failed("The updated timetable could not be read: it has no timetable sheets.", False, {})
    title = "Check the GTR timetable against Network Rail failed"
    assert tab.result_bar.isVisibleTo(tab) and tab.result_bar.state == "error"
    assert tab.result_bar.accessibleDescription().startswith(title)
    assert tab.told[-1] == (title, "The updated timetable could not be read: it has no timetable sheets.", False)


def test_a_finished_run_names_the_task_and_leaves_out_counts_of_nothing(tab, qtbot, tmp_path):
    _compared(tab, qtbot, str(tmp_path))
    title, message, ok = tab.told[-1]
    assert ok and title == widgets.finish_title("Check the GTR timetable against Network Rail")
    items = tab.result.items
    assert message == choices.finish_summary("timetables", len(items), choices.differences(items))
    assert " 0 " not in f" {message} " and "(s)" not in message
    assert choices.finish_summary("cwn", 3, 0) == "3 trains."
    assert choices.finish_summary("capacity", 1, 1) == "1 item, 1 with differences."
    assert choices.finish_summary("cwn", 0, 0).startswith("No trains")


def test_the_empty_list_and_details_say_what_to_do(tab, qtbot, tmp_path):
    tab.set_mode("cwn")
    assert tab.listv.hint == "Choose the files above and press F5."
    assert tab.listv.accessibleDescription() == tab.listv.hint
    assert tab.detail.hint
    for b in (tab.export_button, tab.prev_button, tab.next_button):    # greyed, saying why
        assert not b.isEnabled() and b.toolTip() == choices.before_run_why("cwn")
    _compared(tab, qtbot, str(tmp_path))
    assert tab.listv.hint == "" and tab.export_button.isEnabled()
    tab.find_box.setText("zzz-nothing")
    tab._fill_list()
    assert tab.trains.rowCount() == 0
    assert tab.listv.hint == "No trains match 'zzz-nothing'. Clear the search to list them again."
    assert not tab.next_button.isEnabled() and tab.next_button.toolTip().endswith(".")
    tab.find_box.setText("")
    tab._fill_list()
    assert tab.trains.rowCount() > 0 and tab.listv.hint == ""
    assert choices.empty_text("cwn", True, 4, "Differences only", "") == (
        "No differences found. Choose All under Show to list every train.")
    assert choices.empty_text("capacity", True, 0, "All", "") == "The comparison found no items to list."


def test_the_tick_column_has_a_heading_and_says_what_it_is_for(tab):
    model = tab.trains
    assert model.headerData(0, Qt.Orientation.Horizontal, Qt.ItemDataRole.DisplayRole) == trains.TICK
    tip = model.headerData(0, Qt.Orientation.Horizontal, Qt.ItemDataRole.ToolTipRole)
    assert tip and tip.endswith(".")
    assert trains.HEADINGS[1:] == ("Group", "Train", "Result")
    assert "confirmed" in trains.ROW_MARK_TIP and trains.ROW_MARK_TIP.endswith(".")


def test_boxes_taking_several_files_say_so(tab):
    for _g, modes in MODE_GROUPS:
        for mode, _l in modes:
            tab.set_mode(mode)
            for key, _label, _exts, many in FILES[mode]:
                box = tab.boxes[key]
                hint = box.edit.placeholderText()
                if many:
                    assert hint == "Drop files here", (mode, key)
                    assert any(b.text() == "Add..." for b in box.findChildren(QAbstractButton)), (mode, key)
                else:
                    assert hint == "Drop a file here", (mode, key)


def test_the_timing_tasks_are_in_timing_tools_order(tab):
    from rstools.timetable.choices import TASK_GROUPS
    timing = [t for _g, tasks in TASK_GROUPS for _k, t in tasks]
    live = [label for _k, label in dict(MODE_GROUPS)["Timing Tools"]]
    assert set(live) <= set(timing)                      # the same names as on Timing Tools
    assert live == [t for t in timing if t in live]      # and in its order


def test_a_cwns_days_are_read_before_compare(tab, qtbot, tmp_path):
    from test_nextday import write_cwn
    a, b = tmp_path / "a.xlsx", tmp_path / "b.xlsx"
    write_cwn(str(a))
    write_cwn(str(b))
    tab.set_mode("cwn")
    assert tab.days_note.text() == choices.DAYS_LATER and not tab.days.isEnabled()
    tab.boxes["a"].set_text(str(a))
    assert tab.days_note.text() == choices.DAYS_LATER             # (one CWN is not enough)
    tab.boxes["b"].set_text(str(b))
    qtbot.waitUntil(lambda: tab.days_note.text() not in (choices.DAYS_LATER, choices.DAYS_READING), timeout=20000)
    assert tab.days.isEnabled() and tab.days.chosen()
    assert not tab.running and tab.result is None                 # read without a Compare


def test_a_task_says_which_other_pages_choices_it_follows(tab):
    tab.set_mode("cwn")
    assert tab.uses_note.isVisibleTo(tab) and "Stock Tools" in tab.uses_note.text()
    assert tab.uses_link.text() == "Show Stock Tools"
    tab.set_mode("capacity")
    assert "Stats Pack" in tab.uses_note.text() and tab.uses_link.text() == "Show Stats Pack"
    tab.set_mode("timetables")
    assert not tab.uses_row.isVisibleTo(tab)
    tab.set_mode("sp_packs")
    tab.uses_link.click()
    assert tab.window_.current_tool() == "stats"


def test_the_pages_texts_follow_the_words_rules(tab):
    assert choices.DETAILS_TITLES[0] == "Train header details"
    assert choices.DETAILS_NOTE.startswith("Train header details:")
    assert routeview.PICK.startswith("Select a train")
    assert "picked" not in routeview.PICK and "route pane" not in routeview.PICK
    assert widgets.mnemonic_clashes(tab) == []
    for _g, modes in MODE_GROUPS:
        for mode, _l in modes:
            tab.set_mode(mode)
            for w in tab.findChildren(QWidget):
                tip = w.toolTip()
                if tip and w.isVisibleTo(tab):
                    assert tip.rstrip().endswith((".", ")")), (mode, type(w).__name__, tip)
            assert "ORIGINAL" not in " ".join(b.edit.placeholderText() for b in tab.boxes.values())


def test_result_titles_use_a_colon():
    import inspect

    from rstools.live import adapters
    src = inspect.getsource(adapters)
    for start in ("Section 4 check", "Associations and RSIDs", "Merge check"):
        assert f'{start}: {{' in src or f"{start}: " in src, start
        assert f"{start} - " not in src, start


def test_a_narrow_or_short_window_cuts_nothing_and_draws_nothing_over_the_files(tab, qtbot, tmp_path):
    _compared(tab, qtbot, str(tmp_path))
    w = tab.window_
    card, results = tab.files_card, tab.results
    body = tab.page_scroll.widget()

    def clear() -> bool:
        return card.mapTo(body, card.rect().bottomLeft()).y() < results.mapTo(body, results.rect().topLeft()).y()

    def laid_out() -> bool:
        ticks = [t for t in (tab.ignore, tab.check, tab.pax, tab.hdr, tab.tim) if t.isVisibleTo(tab)]
        return (clear() and all(t.width() >= t.sizeHint().width() for t in ticks)
                and (not card.hasHeightForWidth() or card.height() >= card.heightForWidth(card.width())))
    for size in ((1300, 900), (900, 820), (1280, 600)):
        w.resize(*size)
        try:                                            # (laid out again after the resize, which takes a few
            qtbot.waitUntil(laid_out, timeout=3000)     # passes and is slower on CI's runner; the checks below
        except qtbot.TimeoutError:                      # then say which part did not fit)
            pass
        assert clear(), size
        if card.hasHeightForWidth():
            assert card.height() >= card.heightForWidth(card.width()), size
        for tick in (tab.ignore, tab.check, tab.pax, tab.hdr, tab.tim):
            if tick.isVisibleTo(tab):
                assert tick.width() >= tick.sizeHint().width(), (size, tick.text())
        for b in (tab.prev_button, tab.confirm_button, tab.export_button, tab.map_button, tab.pop_button):
            assert b.width() >= b.minimumSizeHint().width(), (size, b.text())
    w.resize(900, 820)                                   # (the layout catches up in a few passes: on a busy PC
    qtbot.waitUntil(lambda: tab._views_below, timeout=3000)          # more than 50 ms; the view buttons below)
    w.resize(1600, 900)
    qtbot.waitUntil(lambda: not tab._views_below, timeout=3000)
