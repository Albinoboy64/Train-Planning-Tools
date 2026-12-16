"""Stage 12's window: Left, Right, Home and End on the option pills, Try it with sample files, and a blank
berthing chart's dates on the cover. Synthetic data only; skipped where PySide6 is not installed."""
import os
import sys

import pytest

pytest.importorskip("PySide6")

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtWidgets import QMessageBox  # noqa: E402

from cwn_compare.options import Options  # noqa: E402
from tpt_qt import app as qt_app, shell  # noqa: E402
from tpt_qt.widgets import Pills  # noqa: E402


@pytest.fixture
def window(qtbot, monkeypatch, tmp_path):
    qt_app.make_app()
    for name in ("information", "warning", "critical"):
        monkeypatch.setattr(QMessageBox, name, staticmethod(lambda *a, **k: QMessageBox.StandardButton.Ok))
    monkeypatch.setattr("rstools.branding.settings_dir", lambda: str(tmp_path / "data"))
    w = shell.MainWindow(Options(), save_settings=False)
    qtbot.addWidget(w)
    w.show()
    qtbot.waitExposed(w)
    return w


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
    stock.set_mode("batch")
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
    assert "31/02/2028 is not a date" in stock.action_bar.result.text.text()
    assert stock.window().focusWidget() is stock.cover_dates
    stock.cover_dates.setText("17/05/2027 to 11/12/2027")
    assert stock._fields().berth_dates == "17/05/2027 to 11/12/2027"
    stock.set_mode("compare")
    assert not stock.cover_dates.isVisibleTo(stock)
