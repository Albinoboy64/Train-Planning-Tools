"""The Qt window's Side by side tab (tpt_qt 0.10): what each task shows, drops, and a comparison browsed: the list
matches adapters.compute item for item, filters and search narrow it, Next steps between differences, confirmations
are saved and come back, progress is saved and loaded, and the list is exported. Synthetic data only
(tests/test_timetable.py's timetables); skipped where PySide6 is not installed."""
import os
import sys

import pytest

pytest.importorskip("PySide6")

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from PySide6.QtWidgets import QMessageBox

from rstools.sidebyside import choices
from rstools.sidebyside.adapters import MODE_GROUPS
from rstools.sidebyside.specs import FILES


@pytest.fixture
def tab(main_window, monkeypatch):
    said = []

    def say(*a, **k):
        said.append(a[2] if len(a) > 2 else "")
        return QMessageBox.StandardButton.Ok
    for name in ("information", "warning", "critical"):
        monkeypatch.setattr(QMessageBox, name, staticmethod(say))
    w = main_window(recent=True, notify=True, outputs=True, size=(1300, 900))
    w.show_tool("live")
    t = w.page("live")
    t.said = said
    return t


def test_every_task_shows_its_own_boxes_options_and_run_button(tab):
    for _group, modes in MODE_GROUPS:
        for mode, label in modes:
            tab.set_mode(mode)
            shown = {k for k, b in tab.boxes.items() if b.isVisibleTo(tab)}
            assert shown == {k for k, *_r in FILES[mode]}, mode
            look = choices.layout(mode)
            assert tab.days.isVisibleTo(tab) == look.days and tab.pax.isVisibleTo(tab) == look.passenger
            assert tab.hdr.isVisibleTo(tab) == look.checks and tab.check.isVisibleTo(tab) == look.paired
            assert tab.run_bar.run.text() == choices.run_text(mode, label), mode     # (the tool page's words)
            assert tab.route_tick.isVisibleTo(tab) == choices.route_shown(mode), mode


def test_dropped_files_go_to_their_boxes(tab, tmp_path):
    tab.set_mode("prints")
    for name in ("a.pdf", "b.pdf", "c.pdf"):
        (tmp_path / name).write_text("x")
    tab.take_files([str(tmp_path / "a.pdf"), str(tmp_path / "b.pdf")], "a")
    assert tab.boxes["a"].text() == f"{tmp_path / 'a.pdf'} ; {tmp_path / 'b.pdf'}"
    tab.set_mode("cwn")
    tab.take_files([str(tmp_path / "a.pdf")], "a")
    assert tab.result_bar.accessibleDescription().startswith("The original CWN box takes")   # (on the page)


def _compared(tab, qtbot, d):
    import test_timetable as tt
    g_path, n_path = tt._books(d)
    tab.set_mode("timetables")
    tab.boxes["a"].set_text(g_path)
    tab.boxes["b"].set_text(n_path)
    tab.run()
    qtbot.waitUntil(lambda: not tab.running and tab.result is not None, timeout=60000)
    return g_path, n_path


def test_a_comparison_lists_what_the_engine_finds_and_can_be_browsed(tab, qtbot, tmp_path):
    from rstools.sidebyside.adapters import compute
    from rstools.sidebyside.model import DIFF_STATES, view
    d = str(tmp_path / "in")
    os.makedirs(d)
    g_path, n_path = _compared(tab, qtbot, d)
    want = view(compute("timetables", {"a": [g_path], "b": [n_path]}, None, loose=True), False, True)
    assert [(it.key, it.state, it.status) for it in tab.result.items] == \
        [(it.key, it.state, it.status) for it in want.items]
    diffs = [it.key for it in want.items if it.state in DIFF_STATES]
    tab.filter_box.setCurrentText("Differences only")
    tab._fill_list()
    assert tab.keys_listed() == diffs and tab.status.text().startswith("Compared ")
    assert tab.detail.topLevelItemCount() > 0 and tab.head.text()
    first = tab._selected_key()
    tab.step(1)
    assert tab._selected_key() != first or len(diffs) == 1
    tab.filter_box.setCurrentText("All")
    tab._fill_list()
    tab.find_box.setText("zzz-nothing")
    tab._fill_list()
    assert tab.keys_listed() == [] and tab.listv.hint.startswith("No trains match 'zzz-nothing'")


def test_confirmations_are_saved_and_come_back(tab, qtbot, tmp_path):
    d = str(tmp_path / "in")
    os.makedirs(d)
    _compared(tab, qtbot, d)
    key = tab._selected_key()
    tab.toggle_confirmed()
    assert key in tab.confirmed and tab.confirm_button.text() == choices.confirm_text(True)
    tab._autosave()                                          # (the timer's save, at once)
    tab._saver.close()
    from rstools.sidebyside.progress import Saver
    tab._saver = Saver()
    tab._clear()
    assert not tab.confirmed
    tab.run()
    qtbot.waitUntil(lambda: not tab.running and tab.result is not None, timeout=60000)
    assert key in tab.confirmed and "confirmed earlier (restored)" in tab.status.text()


def test_progress_saved_and_loaded_and_the_list_exported(tab, qtbot, tmp_path):
    d = str(tmp_path / "in")
    os.makedirs(d)
    _compared(tab, qtbot, d)
    tab.toggle_confirmed()
    from rstools.sidebyside.progress import save
    path = str(tmp_path / "progress.json")
    assert save(path, tab.mode(), choices.files_now(tab.mode(), tab._boxes()), tab.confirmed, tab.get_state(),
                tab.reopened)
    held = dict(tab.confirmed)
    tab.clear_inputs()
    assert tab.boxes["a"].text() == ""
    tab.load_progress(path)
    qtbot.waitUntil(lambda: not tab.running and tab.result is not None, timeout=60000)
    assert tab.confirmed == held and tab.boxes["a"].text()
    out = str(tmp_path / "out" / "Side by side.xlsx")
    os.makedirs(os.path.dirname(out))
    tab.export(out)
    qtbot.waitUntil(lambda: tab.status.text().startswith("Saved to"), timeout=30000)
    assert os.path.isfile(out)


def test_a_green_run_shows_no_result_bar_and_the_report_is_on_the_action_bar(tab, qtbot, tmp_path,
                                                                                    monkeypatch):
    """UXW-7: the result bar took the list's room to repeat the status line."""
    d = str(tmp_path / "in")
    os.makedirs(d)
    assert not tab.report_button.isVisibleTo(tab)
    monkeypatch.setattr(choices, "to_look_at", lambda *a: ["Something to look at."])
    _compared(tab, qtbot, d)
    assert tab.result_bar.isVisibleTo(tab) and tab.result_bar.state == "warn"
    monkeypatch.setattr(choices, "to_look_at", lambda *a: [])
    tab.run()
    qtbot.waitUntil(lambda: not tab.running, timeout=60000)
    assert not tab.result_bar.isVisibleTo(tab) and tab.status.text().startswith("Compared ")
    assert tab.report_button.isVisibleTo(tab) and tab.report_button.text() == "Make the report in Timing Tools..."
    tab.report_button.click()
    assert tab.window_.current_page() is tab.window_.page("timing")
    tab.clear_inputs()
    assert not tab.report_button.isVisibleTo(tab)


@pytest.mark.parametrize("size", ["normal", "xlarge"])
def test_the_foot_and_the_timetable_line_fit_the_smallest_window(tab, qtbot, size):
    """UXW-22: the status line was cut to a word or two, and the timetable line's two buttons lost their ends."""
    win, bar = tab.window_, tab.action_bar
    win.set_text_size(size)
    win.resize(1, 1)

    def buttons_whole() -> bool:
        line = tab.timetable_line
        shown = [bar.run_bar.run, bar.run_bar.stop, tab.auto, line.again, line.samples]
        shown += [tab.report_button] if tab.report_button.isVisibleTo(tab) else []
        return win.width() < 900 and all(w.width() >= min(w.sizeHint().width(), w.maximumWidth()) for w in shown)
    try:
        qtbot.waitUntil(lambda: buttons_whole() and tab.status.shown() == tab.status.full(), timeout=5000)
        tab.report_button.setText("Make the report in Timing Tools...")
        tab.report_button.show()                                       # (the status gives way, never a button)
        qtbot.waitUntil(buttons_whole, timeout=5000)
        shut = bar.more.isHidden()
        bar.run_bar.bar.show()                                         # (a run starting moves nothing)
        bar._arrange()
        assert bar.more.isHidden() == shut
    finally:
        win.set_text_size("normal")


def test_the_files_ticks_and_show_choice_come_back_next_time(tab, tmp_path):
    """UXW-17: only the task was remembered."""
    from cwn_compare.options import Options
    from rstools.remembered import clear_options
    here, gone = tmp_path / "a.pdf", tmp_path / "gone.pdf"
    here.write_text("x")
    tab.set_mode("prints")
    tab.boxes["a"].set_text(str(here))
    tab.boxes["b"].set_text(str(gone))
    tab.auto.setChecked(False)
    tab.ignore.setChecked(True)
    tab.filter_box.setCurrentText("Added")
    tab._remember()
    opts = tab.window_.opts
    assert opts.live_files == {"a": str(here), "b": str(gone)}
    tab.clear_inputs()
    tab.auto.setChecked(True)
    tab.ignore.setChecked(False)
    tab._bring_back_last()
    assert tab.boxes["a"].text() == str(here) and tab.boxes["b"].text() == str(gone)
    assert not tab.auto.isChecked() and tab.ignore.isChecked() and tab.filter_box.currentText() == "Added"
    assert tab.status.text() == "Not found since last time: gone.pdf. Choose it again."
    tab.boxes["b"].set_text(str(here))
    assert "Not found" not in tab.status.text()
    clear_options(opts)
    assert opts.live_files == Options().live_files == {}


def test_a_compared_file_that_goes_is_said_over_the_list(tab, qtbot, tmp_path):
    """UXW-18: the list stayed as it was with nothing said."""
    d = str(tmp_path / "in")
    os.makedirs(d)
    g_path, _n = _compared(tab, qtbot, d)
    away = g_path + ".away"
    os.rename(g_path, away)
    qtbot.waitUntil(lambda: "No longer found: " + os.path.basename(g_path) in tab.warn_note.text(), timeout=20000)
    os.rename(away, g_path)
    qtbot.waitUntil(lambda: "No longer found" not in tab.warn_note.text(), timeout=20000)


def test_browse_starts_where_the_last_folder_still_is(tab, tmp_path, monkeypatch):
    """PG-11: a remembered folder that has gone is not where the file window starts."""
    from tpt_qt.sidebyside import tab as module
    asked = []
    monkeypatch.setattr(module, "start_folder", lambda parent, start: asked.append(start) or str(tmp_path))
    monkeypatch.setattr(module.QFileDialog, "getOpenFileName", staticmethod(lambda *a, **k: ("", "")))
    monkeypatch.setattr(module.QFileDialog, "getOpenFileNames", staticmethod(lambda *a, **k: ([], "")))
    tab.window_.opts.live_folder = "Z:/gone"
    tab.set_mode("cwn")
    tab._choose(tab, "a")
    assert asked == ["Z:/gone"]


def test_saved_settings_round_trip(tab):
    tab.set_mode("prints")
    tab.boxes["a"].set_text("C:/a.pdf")
    tab.check.setChecked(False)
    state = tab.get_state()
    assert state["mode"] == "prints" and state["check"] is False and choices.files_in_state(state) == ["C:/a.pdf"]
    tab.set_mode("lists")
    tab.set_state(state)
    assert tab.mode() == "prints" and tab.boxes["a"].text() == "C:/a.pdf" and not tab.check.isChecked()
    assert tab.filter_box.currentText() == "All"                   # nothing judged: every train listed


def test_the_route_pane_shows_a_trains_journey_and_the_map_opens_at_it(tab, qtbot, tmp_path, monkeypatch):
    """0.11: Train route, from the task's own XML (the route reading is tests/test_route.py's plan)."""
    import test_route
    from types import SimpleNamespace
    xml = test_route._plan(tmp_path)
    tab.window_.opts.live_route_xml = xml
    tab.route_tick.setChecked(True)
    assert tab.route_pane.isVisibleTo(tab)
    pane = tab.route_pane
    item = SimpleNamespace(label="1A23 SX", key="1A23|SX", versions=(None, None), names=(), status="", group="",
                           notes=[])
    pane.show_item(item)
    qtbot.waitUntil(lambda: pane.route is not None, timeout=20000)
    assert pane.table.topLevelItemCount() == len(pane.route.points) and pane.title.text().startswith("1A23")
    start = pane.t
    pane.step(1)
    assert pane.t > start and pane.time_label.text() != "--:--"
    pane.strip.grab()                                           # the strip draws (routeview.strip_layout)
    shown = []
    from tpt_qt.trackmap import window as W
    monkeypatch.setattr(W.MapPage, "show_train", lambda self, *a, **k: shown.append((a, k)))
    pane.to_map(True)
    assert shown and shown[0][0][1] == pane.route.train and shown[0][1]["follow"] is True
    tab.route_tick.setChecked(False)
    assert not pane.isVisibleTo(tab) and tab.window_.opts.live_route is False


def test_the_results_pop_out_into_a_window_of_their_own_and_come_back(tab, qtbot):
    tab.toggle_window()
    win = tab.window_out
    assert win is not None and tab.results.window() is win and tab.out_note.isVisibleTo(tab)
    assert tab.pop_button.text() == "Bring back" and tab.full_button.isVisibleTo(win)
    qtbot.waitExposed(win)
    win.close()                                                 # its own X brings the results back
    qtbot.waitUntil(lambda: tab.window_out is None, timeout=5000)
    assert tab.results.window() is tab.window() and not tab.out_note.isVisibleTo(tab)
    assert tab.window_.opts.live_window_state                   # its place kept for next time (as Qt saves it)


def test_the_list_menu_offers_the_route_map_and_copying(tab, qtbot, tmp_path, monkeypatch):
    d = str(tmp_path / "in")
    os.makedirs(d)
    _compared(tab, qtbot, d)
    from PySide6.QtWidgets import QApplication
    menu = tab.list_menu_for(tab._selected_key())          # (made, not shown: a shown menu waits for a click)
    labels = [a.text() for a in menu.actions()]
    assert any("planned route" in t for t in labels) and "Copy the differences" in labels
    it = tab.selected_item()
    from rstools.sidebyside import routeview
    tab._copy(routeview.differences_text(it))
    assert QApplication.clipboard().text().startswith(it.label)


def test_audit_the_route_drops_a_lookup_for_a_train_no_longer_picked_and_the_pop_out_stands_alone(tab, qtbot,
                                                                                                    tmp_path):
    """Audit: moving on to a row that is not a train left the last train's lookup to land under it; the pop-out was
    owned by the main window (hidden with it) and the list's keys stayed behind in the tab."""
    from types import SimpleNamespace
    import test_route
    tab.window_.opts.live_route_xml = test_route._plan(tmp_path)
    tab.route_tick.setChecked(True)
    pane = tab.route_pane
    train = SimpleNamespace(label="1A23 SX", key="1A23|SX", versions=(None, None), names=(), status="", group="",
                            notes=[])
    notes = SimpleNamespace(label="Notes", key="notes", versions=(None, None), names=(), status="", group="", notes=[])
    pane.show_item(train)
    pane.show_item(notes)                               # before the first lookup has even started
    qtbot.waitUntil(lambda: "is not a train" in pane.status.text(), timeout=10000)
    from tpt_qt import workers
    workers.wait()                                      # the first lookup ends, and must not show its route
    qtbot.wait(50)                                      # (fixed wait: its late result reaches the pane, if sent)
    assert pane.route is None and "is not a train" in pane.status.text()
    tab.toggle_window()
    win = tab.window_out
    assert win is not None and win.parent() is None
    from PySide6.QtGui import QShortcut
    keys = {s.key().toString() for s in tab.results.findChildren(QShortcut)}
    assert {"F3", "Shift+F3", "Ctrl+F"} <= keys                      # (they went out with the results)
    tab.bring_back()
    assert tab.window_out is None


def test_saving_a_compared_file_refreshes_the_comparison(tab, qtbot, tmp_path, monkeypatch):
    """Windows says when a compared file is saved (QFileSystemWatcher), and the comparison runs again once the file
    has stopped changing; the files are also looked at every FALLBACK_MS for a folder that sends no notice."""
    import time
    from tpt_qt.sidebyside import tab as live_tab
    d = str(tmp_path / "in")
    os.makedirs(d)
    g_path, _n = _compared(tab, qtbot, d)
    assert tab.auto.isChecked() and os.path.normcase(g_path) in {os.path.normcase(p) for p in tab.fs_watch.files()}
    assert tab.watch_timer.interval() == live_tab.FALLBACK_MS          # nothing changing: the slow look only
    runs = []
    real = tab.run
    monkeypatch.setattr(tab, "run", lambda refresh=False: runs.append(refresh) or real(refresh))
    time.sleep(1.1)                                  # (a new modified time, whatever the file system's resolution)
    with open(g_path, "ab") as fh:
        fh.write(b" ")
    qtbot.waitUntil(lambda: runs == [True], timeout=15000)
    qtbot.waitUntil(lambda: not tab.running, timeout=60000)


def test_detail_columns_are_measured_and_a_width_set_by_hand_is_kept(tab, qtbot):
    """The detail columns fit their typical texts measured in the pane's font; a heading's edge dragged keeps that
    width for the same columns next time (in the settings); the last column takes the spare width."""
    cols = ["Item", "Original", "Updated"]
    tab.detail.setColumnCount(len(cols) + 1)
    tab.detail.setHeaderLabels([""] + cols)
    tab._size_columns(cols, [["Item", "Booked time"], ["Original", "W" * 10], ["Updated", "i"]])
    fm = tab.detail.fontMetrics()
    assert tab.detail.columnWidth(1) >= fm.horizontalAdvance("Booked time")
    assert tab.detail.columnWidth(2) >= fm.horizontalAdvance("W" * 10) > tab.detail.columnWidth(1) - 40
    tab.detail.header().resizeSection(1, 333)                          # dragged by hand
    key = tab._columns_key(cols)
    assert tab.window_.opts.live_widths[key][0] == 333
    tab._size_columns(cols, [["Item", "x"], ["Original", "y"], ["Updated", "z"]])
    assert tab.detail.columnWidth(1) == 333
    assert tab.detail.header().stretchLastSection()


def test_user_run_notes_shown_and_new_choices_mark_nothing_as_refreshed(tab, qtbot, tmp_path):
    """User run L1, L2, L3, L4: the comparison's notes are shown over the list; a changed option compares again
    without marking every item as updated by a refresh; a refresh says how many items went from the list; the
    status never widens the window."""
    from rstools.sidebyside.model import SideResult
    d = str(tmp_path / "in")
    os.makedirs(d)
    _compared(tab, qtbot, d)
    from tpt_qt.widgets import StatusLine
    assert isinstance(tab.status, StatusLine)                      # (cut short with '...', never wider)
    assert tab.warn_note.isVisibleTo(tab) == bool(tab.result.warnings)
    tab.check.setChecked(False)                                  # (view adds a note: nothing is judged)
    assert tab.warn_note.isVisibleTo(tab) and "Check for differences is off" in tab.warn_note.text()
    tab.check.setChecked(True)
    tab.hdr.setChecked(False)                                    # an option changed: compared again
    qtbot.waitUntil(lambda: not tab.running and tab.status.text().startswith("Compared again"), timeout=60000)
    assert tab.fresh == set()
    raw = tab.raw
    files = choices.files_now(tab.mode(), tab._boxes())
    fewer = SideResult(raw.title, raw.columns, raw.items[1:], list(raw.warnings))
    tab._started = 0.0
    tab._loaded(tab.mode(), fewer, choices.REFRESHED, {}, None, files)
    assert "1 train no longer listed" in tab.status.text() and tab.fresh == set()    # (the list's own word)


def test_user_run_boxes_in_task_order_tick_words_and_the_mark_column(tab):
    """User run L6, L7, L11, L13: the boxes follow the task's own order; the ticks name what is listed; no day
    ticked says so; the mark column has room for the tree's indentation."""
    tab.set_mode("capacity")
    rows = [tab.files_grid.getItemPosition(tab.files_grid.indexOf(tab.boxes[k]))[0] for k, *_r in FILES["capacity"]]
    assert rows == sorted(rows)
    tab.set_mode("sp_packs")
    from PySide6.QtCore import Qt
    assert "items" in tab.ignore.text() and "trains" not in tab.check.text()
    assert tab.trains.headerData(2, Qt.Orientation.Horizontal) == "Item"
    tab.set_mode("cwn")
    assert "trains" in tab.ignore.text() and tab.trains.headerData(2, Qt.Orientation.Horizontal) == "Train"
    tab._days_known = {0, 1}
    tab.days.set_chosen([])
    tab._days_changed()
    assert tab.status.text() == choices.NO_DAYS
    tab._size_columns(["A"], [["A", "x"]])
    fm = tab.detail.fontMetrics()
    assert tab.detail.columnWidth(0) >= fm.horizontalAdvance("~!") + tab.detail.indentation()


def test_user_run_pop_out_key_bring_back_button_and_full_screen_words(tab, qtbot):
    """User run L5, L14, L16: Ctrl+Shift+P pops the results out from the tab too; the tab offers its own Bring
    back; Full screen's words follow the window, also after it was brought back while full screen."""
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QShortcut
    key = [s for s in tab.findChildren(QShortcut) if s.key().toString() == "Ctrl+Shift+P" and s.parent() is tab]
    assert key and key[0].context() == Qt.ShortcutContext.WindowShortcut
    key[0].activated.emit()
    win = tab.window_out
    assert win is not None
    qtbot.waitExposed(win)
    tab.toggle_full_screen()
    qtbot.waitUntil(lambda: win.isFullScreen(), timeout=5000)
    assert tab.full_button.text() == "Leave full screen (Esc)"
    tab.back_button.click()                                      # the tab's own Bring back
    assert tab.window_out is None and not tab.out_note.isVisibleTo(tab)
    tab.toggle_window()
    assert tab.full_button.text() == "Full screen (F11)"
    tab.bring_back()


def test_audit4_the_route_panes_real_time_ticks_only_while_the_train_moves_and_is_seen(tab, qtbot, tmp_path):
    """Audit 4: Real time's one-second timer ran on after the train had arrived and while another tool was shown,
    until Real time was unticked. It now stops there, and starts again when the time is moved back or the pane is
    shown again."""
    import time
    from types import SimpleNamespace
    import test_route
    tab.window_.opts.live_route_xml = test_route._plan(tmp_path)
    tab.route_tick.setChecked(True)
    pane = tab.route_pane
    item = SimpleNamespace(label="1A23 SX", key="1A23|SX", versions=(None, None), names=(), status="", group="",
                           notes=[])
    tab.selected_item = lambda: item                            # (the train selected in the list)
    pane.show_item(item)
    qtbot.waitUntil(lambda: pane.route is not None, timeout=20000)
    pane.live.setChecked(True)
    assert pane.live_timer.isActive()
    pane.at(pane.route.end + 600)                               # arrived, and waiting there
    pane._live_last = time.monotonic() - 2
    pane._live_tick()
    assert not pane.live_timer.isActive()
    pane.at(pane.route.start)                                   # moved back: it runs again
    assert pane.live_timer.isActive()
    tab.window_.show_tool("stock")                              # another tool shown: no ticks unseen
    assert not pane.live_timer.isActive()
    tab.window_.show_tool("live")
    assert pane.live_timer.isActive()
    tab.route_tick.setChecked(False)                            # (5.0.75) Train route unticked and ticked again:
    assert not pane.live_timer.isActive()                       # Real time, still ticked, carries on
    tab.route_tick.setChecked(True)
    assert pane.live_timer.isActive()
    pane.live.setChecked(False)
    assert not pane.live_timer.isActive()


def test_a_task_that_lists_items_says_item_in_its_fixed_texts(tab):
    """(28 Dec 2026, the owner) The tooltips, the 'select one first' line and the screen-reader names said train on
    every task. A task that lists other things says item; a train task reads as before."""
    from rstools.sidebyside import choices
    from tpt_qt.sidebyside import tab as T
    tab.set_mode("berth_next")
    assert not choices.route_shown("berth_next")
    assert tab.listv.accessibleName() == "Items" and tab.head.accessibleName() == "Item shown"
    assert tab.export_button.property("tpt_tip") in (None, "Save the items listed, with their differences, as "
                                                     "Excel, PDF or Word.")
    assert "train" not in tab.auto.toolTip() and "selected item" in tab.changed_only.toolTip()
    assert tab.trains.headerData(0, T.Qt.Orientation.Horizontal, T.Qt.ItemDataRole.ToolTipRole).startswith(
        "Confirmed. Click an item's mark")
    assert choices.worded(T.NO_SELECTION, "berth_next") == "Select an item in the list first."
    tab.set_mode("cwn")
    assert tab.listv.accessibleName() == "Trains" and "selected train" in tab.changed_only.toolTip()
    assert "Click a train's mark" in tab.trains.headerData(0, T.Qt.Orientation.Horizontal,
                                                           T.Qt.ItemDataRole.ToolTipRole)
    assert choices.worded(T.NO_SELECTION, "cwn") == T.NO_SELECTION


def test_the_merge_check_takes_the_vpt_and_lists_the_near_misses(tab, qtbot, tmp_path, monkeypatch):
    """The day merge check's VPT and near misses moved into the merge check (stage 1 of the plan to 5.0): Side by
    side's merge check takes the plan's VPT in its own box and lists the same items as adapters.compute."""
    import test_daymerge as td
    from rstools.sidebyside.adapters import compute
    from rstools.statspack import merges as M
    monkeypatch.setattr(M, "_crew_turns", lambda: [])
    xml, vpt = td.write_xml(tmp_path / "p.xml"), td.write_vpt(tmp_path / "p.vpt")
    stock = tab.window_.page("stock")                       # (Stock Tools' choices since 5.0.8)
    stock.split_ops.set_chosen(["SNGX", "TLGN", "Other"])
    tab.set_mode("sp_merges")                               # (every operator: the made-up depot is no TOC's)
    assert tab.labels["tb"].text() == "VPT (optional):"
    tab.fill_boxes({"xa": xml, "tb": vpt})
    tab.run()
    qtbot.waitUntil(lambda: not tab.running, timeout=60000)
    assert tab.result is not None, tab.said
    want = compute("sp_merges", {"xa": [xml], "tb": [vpt]})
    assert [(i.key, i.status) for i in tab.result.items] == [(i.key, i.status) for i in want.items]
    assert any(i.group == "Nearly the same" for i in tab.result.items)


def test_overhaul_a_stops_menu_on_the_route_pane_is_made_by_a_function(tab, qtbot, tmp_path):
    """Menus are made by a function that returns the QMenu, so they are tested without being shown."""
    import test_route
    from types import SimpleNamespace
    tab.window_.opts.live_route_xml = test_route._plan(tmp_path)
    tab.route_tick.setChecked(True)
    pane = tab.route_pane
    pane.show_item(SimpleNamespace(label="1A23 SX", key="1A23|SX", versions=(None, None), names=(), status="",
                                   group="", notes=[]))
    qtbot.waitUntil(lambda: pane.route is not None, timeout=20000)
    p = pane.route.points[1]
    actions = pane.row_menu_for(1).actions()
    assert [a.text() for a in actions][0].startswith("Go to ") and p.name in actions[0].text()
    assert actions[1].text().startswith(f"Show {p.name} on the track map at ")
    actions[0].trigger()
    assert pane.t == p.first
    tab.route_tick.setChecked(False)


def test_a_small_window_gives_the_boxes_the_room_other_tasks_labels_held(tab, qtbot):
    """The label column was as wide as the longest label of any task, 250 of the card's 617 px in the smallest window
    beside labels half as long. In a small window only the task's own labels count; in a larger one it stays the
    same for every task, so the boxes do not move."""
    win = tab.window_
    win.resize(1, 1)
    qtbot.waitUntil(lambda: win.width() < 900, timeout=5000)
    tab.set_mode("cwn")
    small = tab.label_column.width
    widest = max(lab.sizeHint().width() for lab in tab.labels.values() if lab.isVisibleTo(tab))
    assert small <= widest + 4
    for mode in ("prints", "changesum", "cwn"):                 # (each task's labels whole)
        tab.set_mode(mode)
        assert all(lab.width() >= min(lab.sizeHint().width(), tab.label_column.width) - 1
                   for lab in tab.labels.values() if lab.isVisibleTo(tab)), mode
    win.resize(1500, 900)
    qtbot.waitUntil(lambda: tab.label_column.shown_on is None, timeout=5000)
    wide = tab.label_column.width
    tab.set_mode("changesum")
    assert tab.label_column.width == wide > small


def test_the_check_against_network_rail_follows_timing_tools_date_and_tick(tab, qtbot, tmp_path):
    """An Attune XML against Network Rail's timetable (5.0.55): the list is the report's own, on the date and with
    the STP choice of the Timing Tools page, which the note names."""
    import datetime as dt

    import test_schedulecheck as ts
    from rstools.sidebyside.adapters import compute
    xml, nr = ts.write_xml(tmp_path / "plan.xml"), ts.write_schedule(tmp_path / "nr.json.gz")
    timing = tab.window_.page("timing")
    timing.nr_day.setText("19/05/2027")
    timing.nr_stp.setChecked(True)
    tab.set_mode("schedule")
    assert tab.uses_note.text() == ("Follows Timing Tools' date and STP tick: 19/05/2027, with short-term (STP) "
                                    "changes.")
    tab.fill_boxes({"xa": xml, "b": nr})
    tab.run()
    qtbot.waitUntil(lambda: not tab.running, timeout=60000)
    assert tab.result is not None, tab.said
    want = compute("schedule", {"xa": [xml], "b": [nr]}, schedule={"day": dt.date(2027, 5, 19), "short": True})
    assert [(i.key, i.state, i.status) for i in tab.result.items] == [(i.key, i.state, i.status) for i in want.items]
    timing.nr_day.setText("")
    timing.nr_stp.setChecked(False)
    tab._show_uses()
    assert "the first Wednesday both cover, long-term timetables only" in tab.uses_note.text()
