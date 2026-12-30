"""Stage 12's window: Left, Right, Home and End on the option pills, Try it with sample files, and a blank
berthing chart's dates on the cover. Synthetic data only; skipped where PySide6 is not installed."""
import os
import sys

import pytest

pytest.importorskip("PySide6")

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from PySide6.QtCore import Qt

from tpt_qt import app as qt_app
from tpt_qt.widgets import Pills


@pytest.fixture
def window(main_window, monkeypatch, tmp_path):
    monkeypatch.setattr("rstools.branding.settings_dir", lambda: str(tmp_path / "data"))
    return main_window(boxes_ok=True)


def test_arrows_home_and_end_move_along_the_pills(qtbot):
    qt_app.make_app()
    one = Pills([("a", "A"), ("b", "B"), ("c", "C"), ("d", "D")], exclusive=True, label="Pick")
    qtbot.addWidget(one)
    one.show()
    one.set_chosen(["a"])
    one.buttons["c"].setEnabled(False)
    qtbot.keyClick(one.buttons["a"], Qt.Key.Key_End)
    assert one.chosen() == ["d"] and one.window().focusWidget() is one.buttons["d"]
    qtbot.keyClick(one.buttons["d"], Qt.Key.Key_Left)               # (a pill that cannot be chosen is passed by)
    assert one.chosen() == ["b"]
    qtbot.keyClick(one.buttons["b"], Qt.Key.Key_Home)
    assert one.chosen() == ["a"]
    qtbot.keyClick(one.buttons["a"], Qt.Key.Key_Left)               # (the first stays the first)
    assert one.chosen() == ["a"]
    many = Pills([("mo", "Mon"), ("tu", "Tue")], label="Days")
    qtbot.addWidget(many)
    many.show()
    qtbot.keyClick(many.buttons["mo"], Qt.Key.Key_Right)            # (days: moved to, not ticked)
    assert many.chosen() == [] and many.window().focusWidget() is many.buttons["tu"]


def test_try_it_with_sample_files_fills_the_task_shown(window, tmp_path):
    stats = window.page("stats")
    stats.set_mode("plans")
    assert stats.timetable_line.try_samples()
    where = str(tmp_path / "data" / "Sample files")
    assert stats.boxes["xml_b"].text() == os.path.join(where, "sp.xml") and os.path.isfile(stats.boxes["xml_b"].text())
    stock = window.page("stock")
    stock.set_mode("cumulative")
    assert not stock.timetable_line.try_samples()                   # (no samples: a note, nothing filled)
    stock.set_mode("compare")
    assert stock.timetable_line.try_samples() and stock.orig.text() == os.path.join(where, "a.xlsx")
    timing = window.page("timing")
    timing.set_mode("changesum")
    assert timing.timetable_line.try_samples()
    assert timing.cs_boxes["new"].text() == os.path.join(where, "cs", "new.xml")


def test_a_blank_chart_takes_the_dates_on_its_cover(window):
    stock = window.page("stock")
    stock.set_mode("berth_blank")
    assert stock.cover_dates.isVisibleTo(stock)
    stock.cover_dates.setText("17/05/2027 to 31/02/2028")
    stock.run()
    assert "31/02/2028&#x27; is not a date" in stock.action_bar.result.text.text()
    assert stock.window().focusWidget() is stock.cover_dates
    stock.cover_dates.setText("17/05/2027 to 11/12/2027")
    assert stock._fields().berth_dates == "17/05/2027 to 11/12/2027"
    stock.set_mode("compare")
    assert not stock.cover_dates.isVisibleTo(stock)


def _headings(page):
    from tpt_qt.widgets import GroupHeading
    return [h.text() for h in page.chart_options.findChildren(GroupHeading) if not h.isHidden()]


def test_the_berthing_ticks_sit_under_headings_shown_only_over_their_ticks(window):
    """Q-023 as drawn: The chart, Date splits, Highlights and Notes on each unit's cell, a heading only over ticks
    the task shows."""
    stock = window.page("stock")
    stock.set_mode("berth_make")
    assert _headings(stock) == ["The chart", "Date splits", "Highlights", "Notes on each unit's cell"]
    stock.set_mode("berth_round")
    assert _headings(stock) == ["The chart", "Notes on each unit's cell"]      # (its one highlight is a rare choice)
    assert stock.split_row.isHidden() and stock.acts_row.isHidden() and not stock.only_changed.isHidden()
    stock.set_mode("date_check")
    assert _headings(stock) == ["Date splits"]                       # (over Name the date splits... alone)
    stock.set_mode("compare")
    assert _headings(stock) == []


def test_the_show_menu_network_section_is_grouped_as_drawn(window):
    from rstools.trackmap import style
    page = window.page("trackmap")
    texts = [a.text() for a in page.show_menu.actions() if not a.isSeparator()]
    net = texts[texts.index("Network"):texts.index("Live trains")]
    assert net[:7] == ["Network", "Key to the colours and marks",
                       "Railway details when zoomed in (every track, platforms and mileposts)",
                       style.INDENT + "Signals, points and crossings", "The plan's lines (wide where busy)",
                       "Background map (coast, towns, rivers, roads, place names)",
                       "Trains' tails (where each has just been)"]
    assert style.INDENT[:1] + "Colour the lines by" in net and style.INDENT[:1] + "From the plan" in net
    assert "Signals, points and crossings" not in texts[texts.index("Track diagram pages"):texts.index("Network")]
    assert set(page.show_ticks) == {k for k, _l, _on in style.SHOW}            # (every tick still there once)


@pytest.mark.parametrize("tool", ["stock", "stats", "timing"])
def test_every_task_with_sample_files_runs_on_them(window, qtbot, tmp_path, tool):
    """Pressing Run after Try it with sample files makes something, whichever task it is; a comparison finds
    differences; and the samples' made-up places never join the planner's own stabling locations."""
    from rstools import samplefill
    from rstools.statspack import stabling
    out = tmp_path / "out"
    out.mkdir()
    window.opts.output_root = str(out)
    listed = stabling.keys()
    page = window.page(tool)
    said = {}
    for mode in samplefill.SAMPLES[tool]:
        page.set_mode(mode)
        assert page.timetable_line.samples.isEnabled(), mode
        assert page.timetable_line.try_samples(), mode
        qtbot.waitUntil(lambda: not getattr(page, "_reading", None), timeout=30000)
        qtbot.wait(700)                                 # (the boxes' own timers: 400 and 600 ms)
        # (what those timers started is read too: Run pressed before then waits for it, and nothing is running yet)
        qtbot.waitUntil(lambda: not getattr(page, "_reading", None) and not getattr(page, "_trent_pending", bool)(),
                        timeout=30000)
        page.run()
        qtbot.waitUntil(lambda: not page.running and not getattr(page, "_pairing", False), timeout=120000)
        bar = page.action_bar.result
        said[mode] = (bar.state, bar.text.text())
    bad = {m: v for m, v in said.items() if v[0] not in ("ok", "warn")}
    assert not bad, bad
    assert os.listdir(out) and stabling.keys() == listed
