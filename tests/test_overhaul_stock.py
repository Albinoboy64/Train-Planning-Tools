"""The Stock Tools page after the UI overhaul: checks said in the result bar with the cursor put in the box at fault,
one Open button with a menu, a finish title per task, the Options card in the column its task puts it in, greyed
controls that say why, and the shared pieces (OutputCard, DayPicker, Form). Synthetic data only; skipped where
PySide6 is not installed."""
import os
import sys

import pytest

pytest.importorskip("PySide6")

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from cwn_compare import stock_checks, stock_state
from cwn_compare.options import Options
from cwn_compare.stock_specs import STOCK_TASKS
from shared_fixtures import result_text


def test_a_check_names_its_box_and_the_words_stay_the_same():
    problem = stock_checks.compare(Options(original="", updated=""))
    assert problem == "Choose the original and the updated CWN." and stock_checks.box_of(problem) == "original"
    assert stock_checks.box_of("") == "" and stock_checks.box_of("plain words") == ""


def test_every_task_has_its_own_name_for_its_result_and_notification():
    names = [stock_state.task_name(mode) for mode, _label in STOCK_TASKS]
    assert len(set(names)) == len(names) and all(names)
    assert stock_state.task_name("berth_next") == "Next-day diagram numbers"


def test_the_run_button_says_what_the_task_does(tab):
    for mode in ("berth_next", "compare", "work_berth", "add_others"):
        tab.set_mode(mode)
        label = dict(STOCK_TASKS)[mode]
        assert label.startswith(tab.run_bar.run.text()), mode


def test_a_check_goes_to_the_box_it_is_about(tab, qtbot):
    tab.set_mode("berth_round")
    tab.run()
    assert result_text(tab) == "Choose the berthing chart." and tab.action_bar.result.state == "warn"
    qtbot.waitUntil(lambda: tab.window().focusWidget() is tab.berth_boxes["berth_round"][0].edit, timeout=2000)
    assert not tab.said                                     # (no message box to close)


def test_a_failed_run_is_said_in_the_result_bar(tab, monkeypatch):
    told: list = []
    monkeypatch.setattr(tab.window_, "notify_done", lambda *a, **k: told.append(a))
    tab._run_task = stock_state.task_name("reorder")
    tab._failed("The CWN could not be read.")
    assert tab.action_bar.result.state == "error" and not tab.said
    assert told[0][0] == "Day variants in order failed"


def test_one_open_button_with_a_menu_of_what_the_last_run_made(tab, monkeypatch, tmp_path):
    from tpt_qt.widgets import OpenButton

    def items():
        return [(words, usable) for words, usable, _do in tab.open_button.entries()]
    assert isinstance(tab.open_button, OpenButton) and tab.action_bar.open_button is tab.open_button
    assert not tab.open_button.usable() and tab.open_button.toolTip()       # (it says why)
    assert items() == [("Open output", False), ("Open report", False), ("Open folder", False)]
    assert tab.open_button.when_done.text() == "Open outputs when finished"     # (in its menu, not on the bar)
    out, rep = str(tmp_path / "Example.xlsx"), str(tmp_path / "Example report.xlsx")
    told: list = []
    monkeypatch.setattr(tab.window_, "notify_done", lambda *a, **k: told.append(a))
    monkeypatch.setattr(tab.window_, "open_outputs", lambda *a, **k: None)
    tab._run_task = stock_state.task_name("compare")
    tab._compare_done({"cwn": out, "report": rep, "changes": 2, "trains": 1})
    assert items() == [("Open output", True), ("Open report", True), ("Open folder", True)]
    assert tab.open_button.usable()
    assert told[0][0] == "CWN comparison finished"
    assert result_text(tab).startswith("CWN comparison finished")
    tab._result({"folder": str(tmp_path)})                 # (a batch: only its folder)
    assert items() == [("Open output", False), ("Open report", False), ("Open folder", True)]
    texts = [b.text() for b in tab.action_bar.findChildren(type(tab.run_bar.run))
             if not tab.action_bar.result.isAncestorOf(b) and b.isVisibleTo(tab.action_bar)]
    assert not {"Open output", "Open report", "Open folder"} & set(texts)


@pytest.mark.parametrize("width", [1280, 900])
def test_the_options_card_sits_in_the_column_its_task_puts_it_in(tab, qtbot, width):
    """At both widths, whatever the screen's own (GitHub's is 1,024 wide): where the columns stand one above the
    other, a task with only its options on the right has the output under them (UXS-3)."""
    cols = tab.page_scroll
    tab.window_.resize(width, 800)
    tab.set_mode("berth_dated")
    qtbot.waitUntil(lambda: cols.side_by_side() == (width == 1280), timeout=5000)
    for mode, _label in STOCK_TASKS:
        tab.set_mode(mode)
        cols.reflow()
        left, right = stock_state.columns(mode, tab.operator.value() or "SNGX")
        if "options" in right:
            assert cols.right.indexOf(tab.opts_card) >= 0, mode
        else:
            assert cols.left.indexOf(tab.opts_card) >= 0, mode
            if "output" in left:
                assert cols.left.indexOf(tab.opts_card) < cols.left.indexOf(tab.out_card), mode
        if "output" in right:                                    # (UI-25: above a comparison's change types)
            assert cols.left.indexOf(tab.out_card) < 0, mode
            assert 0 <= cols.right.indexOf(tab.out_card) < cols.right.indexOf(tab.cats_card), mode
        elif tuple(right) == ("options",) and not cols.side_by_side():
            assert cols.left.indexOf(tab.out_card) < 0, mode
            assert 0 <= cols.right.indexOf(tab.opts_card) < cols.right.indexOf(tab.out_card), mode
        else:
            assert cols.right.indexOf(tab.out_card) < 0 <= cols.left.indexOf(tab.out_card), mode
        assert ("output" in right) == ("categories" in stock_state.layout(mode).cards), mode
        assert tab.right_col.isVisibleTo(tab) == bool(right), mode
        assert tab.opts_card.isVisibleTo(tab) == stock_state.options_shown(mode, tab.operator.value() or "SNGX")


def _reachable(tab, control) -> bool:
    """A control the planner can get to: on the page, or under a 'More options' button that is."""
    if control.isVisibleTo(tab):
        return True
    more = tab.more_chart
    return (more.body.isAncestorOf(control) and control.isVisibleTo(more.body) and more.button.isVisibleTo(tab))


def test_every_choice_a_task_has_can_be_reached(tab):
    """PG-1: the Options card was hidden for five tasks whose choices are in it, so trains at locations had no
    Locations or Dates box and the others ran on their defaults. For every task and operator, every control the
    task switches on in the Options card is on the page (or under a More options button that is)."""
    from PySide6.QtWidgets import QAbstractButton, QComboBox, QLineEdit, QWidget
    for mode, _label in STOCK_TASKS:
        tab.set_mode(mode)
        for op in ("SNGX", "TLGN"):
            tab.operator.set_chosen([op])
            tab._operator_changed()
            card, more = tab.opts_card, tab.more_chart
            on = [w for w in card.findChildren(QWidget)
                  if isinstance(w, (QAbstractButton, QLineEdit, QComboBox)) and w is not more.button
                  and (w.isVisibleTo(card) or (more.body.isAncestorOf(w) and w.isVisibleTo(more.body)
                                               and more.isVisibleTo(card)))]
            lost = [w.accessibleName() or getattr(w, "text", lambda: "")() or type(w).__name__
                    for w in on if not _reachable(tab, w)]
            assert not lost, (mode, op, lost)
            assert card.isVisibleTo(tab) == bool(on), (mode, op)          # (and no empty card)


def test_the_five_tasks_show_the_choices_their_runs_read(tab, qtbot, tmp_path):
    """PG-1, task by task: what each run reads from the Options card is there to set."""
    tab.set_mode("places")
    for key in ("places", "d1", "d2", "cdate"):
        assert tab.pl_texts[key].isVisibleTo(tab), key
    for pills in (tab.pl_days, tab.pl_show, tab.pl_real):
        assert pills.isVisibleTo(tab)
    xml = tmp_path / "plan.xml"
    xml.write_text("<x/>", encoding="utf-8")
    tab.berth_boxes["places"][0].set_text(str(xml))
    tab.run()                                   # (the date it asks for can be typed: the cursor goes to its box)
    assert result_text(tab).startswith("Type the date to list")
    qtbot.waitUntil(lambda: tab.window().focusWidget() is tab.pl_texts["d1"], timeout=2000)
    tab.set_mode("cwn_build")
    assert tab.build_days.isVisibleTo(tab)
    tab.set_mode("cwn_periods")
    assert all(row.isVisibleTo(tab) for row in tab.period_rows) and tab.period_layout.isVisibleTo(tab)
    tab.set_mode("merges")
    assert tab.merge_days.isVisibleTo(tab) and tab.split_ops.isVisibleTo(tab)
    tab.set_mode("work_berth")
    assert tab.more_chart.button.isVisibleTo(tab)
    assert all(_reachable(tab, tick) for tick in tab.cell_notes.values())
    tab.more_chart.button.setChecked(True)
    assert all(tick.isVisibleTo(tab) for tick in tab.cell_notes.values())


def test_greyed_controls_say_why(tab):
    tab.set_mode("batch")
    assert not tab.out_name.isEnabled() and "batch" in tab.out_name.toolTip()
    tab.set_mode("reorder")
    tab.merge.setChecked(False)
    assert not tab.merge_block.isEnabled() and tab.merge_block.toolTip().startswith("Tick Merge")
    tab.merge.setChecked(True)
    assert tab.merge_block.isEnabled()
    tab.set_mode("compare")
    tab._show_days(set(), "")
    pill = tab.days.days.buttons["0"]
    assert not pill.isEnabled() and pill.toolTip() == "Choose both CWNs first."


def test_the_shared_pieces_are_used(tab):
    from tpt_qt.widgets import DayPicker, FileBox, OutputCard, mnemonic_clashes
    assert isinstance(tab.out_card, OutputCard) and isinstance(tab.days, DayPicker)
    assert isinstance(tab.merge_box, FileBox) and tab.merge_box.multi
    assert tab.edit_sets.text() == "Berthing locations..." and tab.edit_notes.text() == "Berthing notes..."
    for mode, _label in STOCK_TASKS:
        tab.set_mode(mode)
        assert mnemonic_clashes(tab) == [], mode


def test_the_xmls_of_a_round_of_changes_take_more_than_one_file(tab):
    tab.set_mode("berth_round")
    chart, before, after, _others = tab.berth_boxes["berth_round"]
    assert not chart.multi and before.multi and after.multi


def test_a_chart_comparison_hints_at_its_output_name(tab):
    tab.set_mode("berth_compare")
    assert tab.out_name.placeholderText() == "[today's date] [original] vs [updated]"


def test_the_station_book_is_filled_in_from_top_to_bottom(tab):
    tab.set_mode("station")
    order, w = [], tab.util.edit
    for _ in range(800):
        order.append(w)
        w = w.nextInFocusChain()
        if w is tab.util.edit:
            break
    at = order.index
    assert at(tab.util.edit) < at(tab.station) < at(tab.book["platforms"]) < at(tab.book["timetable"]) \
        < at(tab.merge_box.edit) < at(tab.out_dir.edit)


def test_other_operators_dropped_on_their_box_join_those_in_it(tab, tmp_path):
    tab.set_mode("station")
    a, b = str(tmp_path / "a.vpt"), str(tmp_path / "b.cif")
    tab._merge_dropped([a])
    tab._merge_dropped([b, a])
    assert stock_state.entries(tab.book_lists["merge"]) == [os.path.normpath(a), os.path.normpath(b)]


@pytest.mark.parametrize("size", [(1280, 820)])
def test_a_comparison_shows_without_scrolling_at_the_default_size(tab, qtbot, size):
    """UI-25: the Output card is beside the input, above the change types, so the whole task fits the window."""
    if tab.screen().availableSize().width() < size[0]:
        pytest.skip("the screen is narrower than the window's default size")
    tab.window_.resize(*size)
    for mode in ("compare", "batch", "cumulative"):
        tab.set_mode(mode)
        tab._read_days()                                   # (the days' note, shown a moment later: until 5.0.86 it made
        assert tab.day_note.isVisibleTo(tab) == (mode != "batch")         #  the page 15 px too tall, seen only by
        #  a late look; folders are compared for every day)
        assert not any(b.isVisibleTo(tab) for b in tab.day_picks)            # (no days to pick yet)
        qtbot.waitUntil(lambda: tab.page_scroll.side_by_side() and not tab.page_scroll.verticalScrollBar().maximum())
    tab._show_days({0, 1, 2}, "")
    assert all(b.isVisibleTo(tab) for b in tab.day_picks)


@pytest.mark.parametrize("tool", ["stock", "stats", "timing", "live"])
def test_alt_f_goes_to_the_first_file_box_and_alt_o_to_the_output_folder(tab, qtbot, tool):
    """UI-27. The first box is the highest one the task shows; no label on the page uses the same letters."""
    from PySide6.QtCore import QPoint
    from PySide6.QtGui import QShortcut
    from tpt_qt.widgets import FileBox, mnemonics
    win = tab.window_
    win.show_tool(tool)
    page = win.page(tool)
    keys = {s.key().toString(): s for s in page.findChildren(QShortcut)}
    assert not {"F", "O"} & set(mnemonics(page))
    out = getattr(getattr(page, "out_card", None), "folder", None)
    keys["Alt+F"].activated.emit()
    box = win.focusWidget().parentWidget()
    assert isinstance(box, FileBox) and box is not out
    shown = [b for b in page.findChildren(FileBox) if b.isVisibleTo(page) and b is not out]
    assert box.mapTo(page, QPoint(0, 0)).y() == min(b.mapTo(page, QPoint(0, 0)).y() for b in shown)
    if tool == "live":
        assert "Alt+O" not in keys                           # (Side by side saves nothing by itself)
    else:
        keys["Alt+O"].activated.emit()
        assert win.focusWidget() is out.edit
