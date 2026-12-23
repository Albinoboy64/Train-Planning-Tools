"""The window's faults found by the audit of 5.0.24 (UI-2 to UI-28): each test fails on 5.0.25. Synthetic data only;
skipped where PySide6 is not installed."""
import os

import pytest

pytest.importorskip("PySide6")

from PySide6.QtCore import QRect  # noqa: E402
from PySide6.QtWidgets import (QApplication, QDialog, QInputDialog, QMessageBox, QPushButton,  # noqa: E402
                               QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget)

from cwn_compare.options import Options  # noqa: E402
from rstools import palette, ttset  # noqa: E402
from tpt_qt import app as qt_app, dialogs, shell, theme, widgets  # noqa: E402

YES, NO = QMessageBox.StandardButton.Yes, QMessageBox.StandardButton.No


@pytest.fixture
def window(main_window):
    return main_window(boxes_ok=True)


@pytest.fixture
def asked(monkeypatch):
    """Every yes or no question asked, answered from `answers` (Yes once they run out)."""
    class Asked(list):
        answers: list = []
    found = Asked()
    found.answers = []

    def question(*a, **_k):
        found.append(a[2])
        return found.answers.pop(0) if found.answers else YES
    monkeypatch.setattr(QMessageBox, "question", staticmethod(question))
    return found


def _named(monkeypatch, *names):
    left = list(names)
    monkeypatch.setattr(QInputDialog, "getText", staticmethod(lambda *a, **k: (left.pop(0), True) if left
                                                              else ("", False)))


def _file(tmp_path, name, text="x"):
    path = tmp_path / name
    path.write_text(text, encoding="utf-8")
    return os.path.normpath(str(path))


# ------------------------------------------------------------------------------------------------ Timetables
def test_audit5_removing_a_timetable_set_asks_first(window, monkeypatch, asked):
    page = window.page("timetables")
    _named(monkeypatch, "May 27")
    page.new_set()
    asked.answers = [NO]
    page.remove_set()
    assert len(asked) == 1 and "May 27" in asked[0] and [s.name for s in ttset.load()[0]] == ["May 27"]
    page.remove_set()
    assert ttset.load()[0] == []


def test_audit5_a_new_copy_opens_on_timetables_with_a_start_here_card(window, monkeypatch):
    window.opts.last_tool = ""                                   # (a new copy: nothing run or remembered)
    assert window.first_tool() == "timetables"
    window.buttons["stock"].setFocus()
    window.show_tool("timetables", remember=False)               # (the keyboard's ring goes with the page shown)
    assert window.focusWidget() is window.buttons["timetables"]
    page = window.page("timetables")
    assert not page.start_card.isHidden() and page.sets_card.isHidden()
    _named(monkeypatch, "May 27")
    page.start_button.click()
    assert page.start_card.isHidden() and not page.sets_card.isHidden()
    window.opts.recent = {"cwn": ["C:/x/a.xlsx"]}                 # (a copy already in use opens as it did)
    assert window.first_tool() == "stock"


def test_audit5_files_dropped_on_the_timetables_page_go_to_their_own_boxes(window, monkeypatch, tmp_path):
    page = window.page("timetables")
    window.show_tool("timetables")
    xml, vpt, book = _file(tmp_path, "a.xml"), _file(tmp_path, "a.vpt"), _file(tmp_path, "b.xlsx")
    window.take_dropped([xml])
    assert page.status.text().startswith("Make a timetable set first") or "set" in page.status.text()
    _named(monkeypatch, "May 27")
    page.new_set()
    window.take_dropped([xml, vpt, book])
    kept = ttset.load()[0][0]
    assert kept.xmls == [xml] and kept.vpts == [vpt] and not kept.cwns
    assert "1 file was left out" in page.status.text()
    assert page.boxes["xmls"].recent() == [xml]                    # (and its box remembers it: UI-16)


def test_audit5_a_set_name_already_used_is_said_and_asked_again(window, monkeypatch):
    said = []
    monkeypatch.setattr(QMessageBox, "warning", staticmethod(lambda *a, **k: said.append(a[2])))
    page = window.page("timetables")
    _named(monkeypatch, "May 27", "May 27", "Dec 27")
    page.new_set()
    page.new_set()
    assert len(said) == 1 and [s.name for s in ttset.load()[0]] == ["May 27", "Dec 27"]


# ------------------------------------------------------------------------------------------------ the look
def test_audit5_words_in_windows_accent_colour_can_be_read():
    for dark in (False, True):
        for accent in ("#FFB900", "#0078D4", "#107C10", "#E3008C", "#69797E", "#000000", "#FFFFFF"):
            name = "dark" if dark else "light"
            base = dict(palette.PALETTES[name], name=name)
            got = palette.accent_for(accent, base)
            assert min(palette.contrast_ratio(got["link"], base[g]) for g in ("bg", "card")) >= 4.5, (accent, dark)


def test_audit5_the_keyboards_place_shows_on_navigation_and_pills(window):
    sheet = window.styleSheet() or QApplication.instance().styleSheet()
    assert 'QToolButton[role="nav"]:focus' in sheet and 'QPushButton[role="pill"]:focus' in sheet
    assert "QScrollArea#pageScroll > QWidget > QWidget" not in sheet          # (it painted over the scroll bar)


# ------------------------------------------------------------------------------------------------ small windows
class _Screen:
    def __init__(self, w, h):
        self.room = QRect(0, 0, w, h)

    def availableGeometry(self):    # noqa: N802
        return self.room


def test_audit5_small_windows_fit_a_laptop_screen(window, monkeypatch, qtbot):
    from tpt_qt.checkpc import CheckPCDialog
    monkeypatch.setattr(QDialog, "screen", lambda _self: _Screen(1024, 560))
    dialogs.shortcuts(window)
    dialogs.licences(window)
    opened = [window.shortcuts_win, window.licences_win, CheckPCDialog(window),
              dialogs.ErrorLogDialog(window, "2026-12-23 00:00:00\nValueError: made up\n")]
    for win in opened:
        win.show()
        qtbot.waitExposed(win)
        assert win.height() <= 560 and win.minimumSizeHint().height() <= 560, win.windowTitle()
        foot = [b for b in win.findChildren(QPushButton) if b.isVisible() and b.text() in ("Close", "OK")]
        assert foot and all(b.mapTo(win, b.rect().bottomLeft()).y() < win.height() for b in foot), win.windowTitle()
        win.close()


def test_audit5_the_error_logs_kinds_are_all_in_view(window, qtbot, monkeypatch):
    from rstools import errorlog
    for n, kind in enumerate((ValueError, KeyError, OSError)):
        try:
            raise kind(f"made up {n}")
        except kind as exc:
            errorlog.describe(exc)
    win = dialogs.ErrorLogDialog(window, errorlog.read())
    win.show()
    qtbot.waitExposed(win)
    qtbot.waitUntil(lambda: win.summary.topLevelItemCount() >= 2)
    last = win.summary.topLevelItem(win.summary.topLevelItemCount() - 1)
    QApplication.processEvents()
    QApplication.processEvents()
    seen = (win.summary.visualItemRect(last).bottom(), win.summary.viewport().height(), len(win.kinds))
    assert seen[0] <= seen[1], seen
    win.close()


def test_audit5_a_name_is_not_cut_beside_an_empty_column(qtbot):
    holder = QWidget()
    qtbot.addWidget(holder)
    lay = QVBoxLayout(holder)
    table = QTableWidget(1, 2)
    lay.addWidget(table)
    long = "A location with a name a good deal longer than most of the others in the list of locations"
    table.setItem(0, 0, QTableWidgetItem(long))
    holder.resize(1100, 200)
    widgets.fit_table(table)
    holder.show()
    qtbot.waitExposed(holder)
    qtbot.waitUntil(lambda: table.columnWidth(0) >= table.fontMetrics().horizontalAdvance(long))


def test_audit5_a_long_path_in_the_result_bar_is_shortened_and_kept_whole_in_the_tooltip(qtbot):
    holder = QWidget()
    qtbot.addWidget(holder)
    lay = QVBoxLayout(holder)
    bar = widgets.ResultBar(holder)
    lay.addWidget(bar)
    holder.resize(500, 200)
    holder.show()
    qtbot.waitExposed(holder)
    path = "C:\\" + "\\".join(["A-folder-with-no-spaces"] * 12) + "\\book.xlsx"
    bar.say("Saved.", path)
    qtbot.waitUntil(lambda: "…" in bar.text.text())
    assert path in bar.text.toolTip() and bar.accessibleDescription().endswith(path)


def test_audit5_the_track_maps_bars_take_two_rows_in_a_narrow_window(window, qtbot):
    window.show_tool("trackmap")
    page = window.page("trackmap")
    top, _foot = page._bars
    top.holder.setFixedWidth(1500)
    qtbot.waitUntil(lambda: not top.below)
    top.holder.setFixedWidth(max(top.need() - 40, 300))
    qtbot.waitUntil(lambda: top.below)
    QApplication.processEvents()
    shown = [w for w in top.moved if not w.isHidden()]
    assert all(w.width() >= w.minimumSizeHint().width() for w in shown)
    assert min(w.y() for w in shown) > page.place.y()
    top.holder.setFixedWidth(1500)
    qtbot.waitUntil(lambda: not top.below)


def test_audit5_side_by_sides_results_keep_their_height_in_a_short_window(window, qtbot):
    window.resize(1024, 600)
    window.show_tool("live")
    page = window.page("live")
    qtbot.waitUntil(lambda: page.results.height() >= 300)
    page._show_results()
    seen = page.page_scroll.verticalScrollBar().value() + page.page_scroll.viewport().height()
    assert page.results.y() < seen and page.results.y() + 200 <= seen


# ------------------------------------------------------------------------------------------------ Settings
def _settings(window, qtbot, page):
    from tpt_qt.settings_window import open_settings
    win = open_settings(window, page)
    qtbot.waitExposed(win)
    return win, win.pages[page]


def test_audit5_every_back_to_built_in_asks_then_applies(window, qtbot, asked):
    from rstools import limits
    win, page = _settings(window, qtbot, "File limits")
    name = next(iter(page.boxes))
    built_in = page.boxes[name].text()
    page.boxes[name].setText("7")
    assert page.apply(name)
    asked.answers = [NO]
    page.reset()
    assert page.boxes[name].text() == "7" and len(asked) == 1
    page.reset()
    assert page.boxes[name].text() == built_in and limits.get(name) == limits.DEFAULTS[name]
    win.show_page("Corridors")
    lists = win.pages["Corridors"]
    before = lists.rows()
    lists.model.removeRow(0)
    lists.dirty = True
    assert lists.save()
    asked.answers = [NO]
    lists.reset()
    assert len(lists.rows()) == len(before) - 1
    lists.reset()                                                  # Yes: kept at once, no Save
    assert lists.rows() == before and not lists.dirty and lists._read(lists.path) == lists._read(lists.spec.default)
    win.close()


def test_audit5_remove_all_tables_asks(window, qtbot, asked, monkeypatch):
    from rstools.livefeed import sclass
    gone = []
    monkeypatch.setattr(sclass, "remove_tables", lambda: gone.append(1))
    win, page = _settings(window, qtbot, "Accounts and keys")
    asked.answers = [NO]
    page.remove_tables()
    assert not gone and len(asked) == 1
    page.remove_tables()
    assert gone == [1]
    win.close()


def test_audit5_the_running_record_is_not_called_optional(window, qtbot):
    from PySide6.QtWidgets import QLabel
    win, page = _settings(window, qtbot, "Accounts and keys")
    assert not [lab for lab in page.findChildren(QLabel) if lab.text().startswith("Running record (optional)")]
    QApplication.processEvents()
    size = (page.record.height(), page.record.heightForWidth(page.record.width()), page.record.width())
    assert size[0] >= size[1], size
    win.close()


def test_audit5_closing_settings_stops_what_it_is_reading(window, qtbot, asked):
    win, page = _settings(window, qtbot, "Section 4 rules")

    class Queue:
        stopped = 0

        def stop(self):
            self.stopped += 1
    q = Queue()
    page.job.begin(q, "Reading...")
    asked.answers = [NO]
    win.close()
    assert win.isVisible() and not q.stopped
    win.close()
    assert q.stopped == 1 and not (widgets.alive(win) and win.isVisible())


# ------------------------------------------------------------------------------------------------ faults said
def test_audit5_a_fault_that_repeats_is_shown_once(monkeypatch):
    from rstools import errorlog
    shown, logged = [], []
    monkeypatch.setattr(errorlog, "describe", lambda exc, tb="": logged.append(1) or "Unexpected error")
    monkeypatch.setattr(QMessageBox, "critical", staticmethod(lambda *a, **k: shown.append(1)))
    monkeypatch.setattr(QMessageBox, "exec", lambda self: shown.append(1), raising=False)
    monkeypatch.setattr(qt_app, "_faults", {}, raising=False)

    def fail():
        raise RuntimeError("made up")
    for _ in range(5):
        try:
            fail()
        except RuntimeError as exc:
            qt_app._excepthook(type(exc), exc, exc.__traceback__)
    assert len(logged) == 1


def test_audit5_settings_that_could_not_be_read_are_said_on_screen(window, tmp_path):
    path = _file(tmp_path, "settings.json", "{not json")
    assert Options.load(path) is not None
    window.say_settings_problem()
    assert window.banner.isVisibleTo(window)
    assert "Your settings could not be read" in " ".join(
        w.text() for w in window.banner.findChildren(QWidget) if hasattr(w, "text") and callable(w.text))


def test_audit5_files_dropped_and_not_used_are_counted(window, tmp_path):
    window.show_tool("stock")
    tab = window.page("stock")
    tab.set_mode("station")
    files = [_file(tmp_path, f"{i}.xml") for i in range(3)]
    tab.take_files(files, None)
    assert tab.util.text() and "2 files left out" in window.statusBar().currentMessage()


# ------------------------------------------------------------------------------------------------ the tool pages
def test_audit5_tab_reaches_the_fleets_before_the_run_button(window):
    from collections import Counter
    window.show_tool("stats")
    tab = window.page("stats")
    tab._show_fleets(Counter({("700/0", "TLGN"): 3, ("377/1", "SNGX"): 2}))
    seen, w = [], tab.days.buttons[next(iter(tab.days.buttons))]
    for _ in range(400):
        w = w.nextInFocusChain()
        seen.append(w)
        if w is tab.run_bar.run:
            break
    assert tab.run_bar.run in seen and set(tab.fleet_boxes.values()) <= set(seen)


def test_audit5_rarely_changed_options_fold_and_open_when_changed(window):
    window.show_tool("stock")
    tab = window.page("stock")
    tab.set_mode("berth_make")
    more = tab.more_chart
    assert not more.isHidden() and not more.button.isChecked() and not tab.maint.isVisibleTo(tab)
    tab.cell_notes["units"].setChecked(True)                      # (as saved settings do)
    tab.set_mode("berth_round")
    assert more.button.isChecked() and tab.cell_notes_row.isVisibleTo(tab)
    tab.cell_notes["units"].setChecked(False)
    tab.set_mode("station")
    assert not tab.more_chart.isVisibleTo(tab)
    window.show_tool("stats")
    stats = window.page("stats")
    stats.set_mode("seats")
    assert not stats.seating.isVisibleTo(stats) and not stats.fleet_holder.isVisibleTo(stats)
    assert stats.fleet_line.text() == "All operators and fleets"
    stats.fleet_edit.click()
    assert stats.fleet_holder.isVisibleTo(stats)
    stats.set_mode("create")
    assert stats.fleet_holder.isVisibleTo(stats) and not stats.fleet_row.isVisibleTo(stats)


def test_audit5_every_side_by_side_task_has_its_guide_section():
    from rstools import guide
    from rstools.live.adapters import MODE_GROUPS
    names = {name for name, _p in guide.sections("Side by side")}
    for _group, modes in MODE_GROUPS:
        for mode, _label in modes:
            assert guide.TASK_SECTIONS.get(("Side by side", mode)) in names, mode
    assert not [p for _n, ps in guide.sections("Timetables") for p in ps if p.startswith("Command line")]


def test_audit5_the_navigations_name_is_clear_of_the_logo(window, qtbot):
    gap = window.app_name.x() - window.logo.geometry().right()
    assert gap >= theme.GAP and isinstance(window, shell.MainWindow)
