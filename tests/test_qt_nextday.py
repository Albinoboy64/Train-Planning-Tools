"""The Qt window's next-day and date-split controls: Next-day workings from, Road ends..., Split tabs by date and
Name the date splits... (synthetic data only; skipped where PySide6 is not installed)."""
import datetime
import os
import sys

import pytest

pytest.importorskip("PySide6")

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from cwn_compare import stock_state  # noqa: E402
from rstools import datesplit as DS  # noqa: E402
from rstools.berthing.nextday import RoadEnd  # noqa: E402
from shared_fixtures import result_text  # noqa: E402
from tpt_qt.stock.nextday_dialogs import DateSplitsDialog, RoadEndsDialog  # noqa: E402


def test_the_controls_show_for_the_tasks_that_use_them(tab):  # noqa: F811
    tab.more_chart.button.setChecked(True)                  # (the rarely changed ones are folded)
    for mode in ("berth_make", "berth_next", "berth_round", "cwn_split", "berth_blank", "berth_compare",
                 "date_check"):
        tab.set_mode(mode)
        card = stock_state.berth_card(mode, "SNGX")
        assert tab.next_from.isVisibleTo(tab) == card.next_day == (mode in ("berth_make", "berth_next",
                                                                            "berth_round")), mode
        assert tab.road_ends.isVisibleTo(tab) == card.next_day, mode
        assert tab.split.isVisibleTo(tab) == card.split == (mode in ("berth_make", "berth_next")), mode
        assert tab.name_splits.isVisibleTo(tab) == (mode in ("berth_make", "berth_next", "cwn_split",
                                                             "date_check")), mode
        parts = mode in ("berth_make", "berth_next", "cwn_split")
        assert tab.short_weeks.isVisibleTo(tab) == tab.split_files.isVisibleTo(tab) == parts, mode
        assert tab.mark_acts.isVisibleTo(tab) == tab.mark_splits.isVisibleTo(tab) == (mode == "berth_make"), mode
        assert tab.mark_rules.isVisibleTo(tab) == (mode == "berth_make"), mode
        assert tab.rules_btn.isVisibleTo(tab) == (mode in ("berth_make", "berth_next")), mode
        notes = mode in ("berth_make", "berth_round", "berth_next", "work_berth")   # (4.37.31: next-day, workings)
        assert all(t.isVisibleTo(tab) == notes for t in tab.cell_notes.values()), mode
        assert tab.only_changed.isVisibleTo(tab) == (mode in ("berth_make", "berth_round", "berth_compare",
                                                              "cwn_split")), mode
        assert tab.calendar.isVisibleTo(tab) == (mode in ("berth_make", "cwn_split")), mode
        assert tab.next_ops.isVisibleTo(tab) == (mode == "berth_next"), mode


def test_the_calendar_and_next_day_operators_go_into_the_settings(tab):  # noqa: F811
    tab.set_mode("berth_next")
    assert not tab.calendar.isChecked() and tab.next_ops.chosen() == []
    tab.next_ops.set_chosen(["TLGN"])
    tab.calendar.setChecked(True)
    o = stock_state.collect(tab._fields(), tab.window_.opts)
    assert o.next_operators == ["TLGN"] and o.berth_calendar
    tab.next_ops.set_chosen([])
    tab.calendar.setChecked(False)
    tab.load(stock_state.collect(stock_state.fields_from(o), o))
    assert tab.next_ops.chosen() == ["TLGN"] and tab.calendar.isChecked()


def test_the_cell_notes_and_only_changed_go_into_the_settings(tab):  # noqa: F811
    tab.set_mode("berth_round")
    assert not any(t.isChecked() for t in tab.cell_notes.values()) and not tab.only_changed.isChecked()
    tab.cell_notes["trains"].setChecked(True)
    tab.cell_notes["units"].setChecked(True)
    tab.only_changed.setChecked(True)
    o = stock_state.collect(tab._fields(), tab.window_.opts)
    assert o.berth_cell_notes == ["units", "trains"] and o.berth_only_changed
    tab.cell_notes["units"].setChecked(False)
    tab.only_changed.setChecked(False)
    tab.load(stock_state.collect(stock_state.fields_from(o), o))
    assert [k for k, t in tab.cell_notes.items() if t.isChecked()] == ["units", "trains"]
    assert tab.only_changed.isChecked()


def test_the_choices_go_into_the_settings(tab):  # noqa: F811
    tab.set_mode("berth_make")
    tab.next_from.setCurrentIndex(tab.next_from.findData("berths"))
    tab.split.setChecked(True)
    tab.short_weeks.setChecked(True)
    tab.split_files.setChecked(True)
    f = tab._fields()
    assert f.berth_next == "berths" and f.berth_split and f.berth_short_weeks and f.berth_split_files
    o = stock_state.collect(f, tab.window_.opts)
    assert o.berth_next == "berths" and o.berth_split and o.berth_short_weeks
    tab.short_weeks.setChecked(False)
    tab.load(stock_state.collect(stock_state.fields_from(o), o))
    assert tab.next_from.currentData() == "berths" and tab.split.isChecked() and tab.short_weeks.isChecked()


def test_the_highlight_choices_go_into_the_settings(tab):  # noqa: F811
    tab.set_mode("berth_make")
    tab.split.setChecked(False)
    assert not tab.mark_splits.isEnabled() and not tab.act_colours.isEnabled()
    tab.split.setChecked(True)
    tab.mark_acts.setChecked(True)
    tab.mark_splits.setChecked(True)
    assert tab.act_colours.isEnabled() and tab.split_all.isEnabled()
    tab.split_all.setChecked(True)
    tab.berth_act_colours = {"cet": "FF7C80"}
    o = stock_state.collect(tab._fields(), tab.window_.opts)
    assert o.berth_mark_acts and o.berth_mark_splits and o.berth_split_all and o.berth_act_colours == {"cet": "FF7C80"}
    from cwn_compare.stock_jobs import _activity_colours
    assert _activity_colours(o)["cet"] == "FF7C80"
    tab.mark_acts.setChecked(False)
    tab.load(stock_state.collect(stock_state.fields_from(o), o))
    assert tab.mark_acts.isChecked() and tab.split_all.isChecked() and tab.berth_act_colours == {"cet": "FF7C80"}


def test_road_ends_and_date_splits_buttons_ask_for_the_xml_first(tab):  # noqa: F811
    tab.set_mode("berth_next")
    tab.road_ends.click()
    assert result_text(tab).startswith("Choose the Attune XML first")
    tab.action_bar.result.hide()
    tab.name_splits.click()
    assert result_text(tab).startswith("Choose the Attune XML first") and not tab.said


def test_the_road_ends_window(qtbot):
    roads = [RoadEnd("HOVEY36", "Hove Yard", "S3", "C", "trains"),
             RoadEnd("BRGHTN", "Brighton", "1", "", "", set_to="L")]
    dlg = RoadEndsDialog(None, roads)
    qtbot.addWidget(dlg)
    assert dlg.table.rowCount() == 2 and dlg.table.item(0, 2).text() == "Closed at the Country end (the trains " \
                                                                         "using it)"
    assert dlg.choices[1].currentData() == "L" and dlg.choices[0].currentData() is None
    dlg.choices[0].setCurrentIndex(dlg.choices[0].findData(""))
    dlg.choices[1].setCurrentIndex(0)
    dlg.accept()
    assert dlg.result_ == {("HOVEY36", "S3"): "", ("BRGHTN", "1"): None}


def test_the_date_splits_window(qtbot):
    d = datetime.date
    spans = [DS.Span(d(2027, 5, 16), d(2027, 9, 15)), DS.Span(d(2027, 9, 16), d(2027, 12, 11))]
    from rstools.berthing.engine import SplitInfo
    details = {"16/05/27 to 15/09/27": SplitInfo(main=True),
               "16/09/27 to 11/12/27": SplitInfo(2, 1, ("SNGX",), ("2A",), cause="Trains renumbered",
                                                 kind="stagger")}
    dlg = DateSplitsDialog(None, spans, {"16/09/27 to 11/12/27": "Autumn"}, details,
                           DS.colours_for(spans, {}))
    qtbot.addWidget(dlg)
    assert dlg.boxes[1].text() == "Autumn" and dlg.boxes[0].placeholderText() == "16/05/27 to 15/09/27"
    row = [dlg.table.item(1, c).text() for c in (0, 3, 4, 5, 6)]
    assert row == ["16/09/27 to 11/12/27", "Staggered change", "2 diagrams", "Trains renumbered", "SNGX – 2A"]
    assert dlg.table.item(0, 3).text() == "Main part" and dlg.table.item(0, 4).text() == ""
    tip = dlg.table.item(1, 5).toolTip()
    assert "no version in these dates" in tip and tip.startswith("A change that starts or ends on different weekdays")
    assert dlg.table.columnWidth(1) >= dlg.fontMetrics().horizontalAdvance("16/09/27 to 11/12/27")
    assert list(dlg.pickers) == ["16/09/27 to 11/12/27"]
    assert dlg.pickers["16/09/27 to 11/12/27"].value == "00B0F0"         # (4.46.1: never a mark's colour)
    dlg.pickers["16/09/27 to 11/12/27"].set("FF7C80")
    dlg.boxes[0].setText("Summer")
    dlg.boxes[1].setText("")
    dlg.accept()
    assert dlg.result_ == {"16/05/27 to 15/09/27": "Summer", "16/09/27 to 11/12/27": ""}
    assert dlg.colours_ == {"16/09/27 to 11/12/27": "FF7C80"}
    one = DateSplitsDialog(None, spans[:1], {})
    qtbot.addWidget(one)
    assert not one.boxes


@pytest.fixture
def yes(monkeypatch):
    from PySide6.QtWidgets import QMessageBox
    monkeypatch.setattr(QMessageBox, "question", staticmethod(lambda *a, **k: QMessageBox.StandardButton.Yes))


def test_the_activity_colours_window(qtbot, yes):
    from rstools.berthing.activities import COLOURS
    from tpt_qt.stock.nextday_dialogs import ActivityColoursDialog
    dlg = ActivityColoursDialog(None, {"cet": "FF7C80"})
    qtbot.addWidget(dlg)
    assert dlg.pickers["cet"].value == "FF7C80" and dlg.pickers["wash"].value == COLOURS["wash"]
    dlg._built_in()
    dlg.accept()
    assert dlg.result_ == COLOURS


def test_merging_shows_the_timings_side_then_the_diagramming_side(tab):  # noqa: F811
    from cwn_compare import stock_jobs
    tab.set_mode("reorder")
    tab.merge.setChecked(False)
    assert not tab.merge_timings.isEnabled() and not tab.merge_diag.isEnabled()
    tab.merge.setChecked(True)
    assert tab.merge_timings.isEnabled() and tab.merge_diagramming.isEnabled() and tab.merge_diag.isEnabled()
    assert tab.merge_timings.y() < tab.merge_diagramming.y() < tab.merge_diag.y() < tab.merge_first.y()
    assert "Check the timings side first" in tab.merge_first.text()
    assert stock_jobs.apart_text(["a", "b"], ["c"]) == ("\n\nKept apart: 2 variants on the timings side (check these "
                                                        "first) and 1 variant on the diagramming side. The run log "
                                                        "lists each one.")
    assert stock_jobs.apart_text([], []) == ""


def test_the_berthing_rule_choices_go_into_the_settings(tab):  # noqa: F811
    tab.set_mode("berth_make")
    tab.mark_rules.setChecked(True)
    tab.berth_rule_files = ["C:/rules/TPR.pdf", "C:/rules/Book.docx"]
    o = stock_state.collect(tab._fields(), tab.window_.opts)
    assert o.berth_mark_rules and o.berth_rule_files == ["C:/rules/TPR.pdf", "C:/rules/Book.docx"]
    from cwn_compare.stock_jobs import _rule_colours
    assert _rule_colours(o)["over"] == "CCC0DA"
    tab.mark_rules.setChecked(False)
    tab.berth_rule_files = []
    tab.load(stock_state.collect(stock_state.fields_from(o), o))
    assert tab.mark_rules.isChecked() and tab.berth_rule_files == ["C:/rules/TPR.pdf", "C:/rules/Book.docx"]


def test_the_berthing_rules_window(qtbot, yes):
    from tpt_qt.stock.nextday_dialogs import BerthingRulesDialog
    dlg = BerthingRulesDialog(None, ["C:/rules/TPR.pdf"], {"over": "FF0000"})
    qtbot.addWidget(dlg)
    dlg.add_paths(["C:/rules/Book.docx", "C:/rules/TPR.pdf", "C:/rules/notes.txt"])
    assert dlg.paths() == ["C:/rules/TPR.pdf", "C:/rules/Book.docx"]          # no copies, only TPRs and books
    dlg.files.setCurrentRow(0)
    dlg._remove()
    assert dlg.paths() == ["C:/rules/Book.docx"]
    assert dlg.pickers["over"].value == "FF0000"
    dlg._built_in()
    dlg.accept()
    assert dlg.result_ is not None and dlg.result_[0] == ["C:/rules/Book.docx"]
    assert dlg.result_[1]["over"] == "CCC0DA"


def test_the_station_books_notes_go_into_the_settings(tab):  # noqa: F811
    tab.set_mode("station")
    assert tab.book_notes.isVisibleTo(tab) and tab.book_notes.chosen() == []
    tab.book_notes.set_chosen(["trains"])
    o = stock_state.collect(tab._fields(), tab.window_.opts)
    assert o.book_notes == ["trains"]
    tab.book_notes.set_chosen([])
    tab.load(stock_state.collect(stock_state.fields_from(o), o))
    assert tab.book_notes.chosen() == ["trains"]
