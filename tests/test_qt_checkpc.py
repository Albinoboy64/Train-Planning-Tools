"""Help > Check this PC... (tpt_qt/checkpc.py): the window runs the check on a helper thread, shows and saves the
report, and leaves nothing running. The check itself is rstools.checkpc's (tests/test_checkpc.py); here it is
stood in for, so the test takes a moment."""
from __future__ import annotations

import threading

import pytest

pytest.importorskip("PySide6")

from PySide6.QtWidgets import QAbstractButton, QLineEdit  # noqa: E402

from cwn_compare.options import Options  # noqa: E402
from rstools.checkpc import check  # noqa: E402
from tpt_qt import app as qt_app, checkpc, shell, workers  # noqa: E402


@pytest.fixture
def window(qtbot, monkeypatch):
    qt_app.make_app()
    monkeypatch.setattr("tpt_qt.winhost.open_path", lambda p: "")
    w = shell.MainWindow(Options(), save_settings=False)
    qtbot.addWidget(w)
    return w


def test_the_check_runs_off_the_window_and_saves_its_report(window, qtbot, monkeypatch, tmp_path):
    seen = {}

    def fake_run(opts, say, stop):
        seen["thread"] = threading.current_thread().name
        seen["opts"] = opts
        say("Sample files: 1 of 1 runs")
        return check.Outcome(when="16/12/2026 09:00", version="4.39.0", facts=[("Windows", "11")],
                             samples=[{"name": "01 a", "state": "same", "outputs": [], "seconds": 1, "code": 0}],
                             sample_prints={"01 a": {"a.xlsx": "0123456789abcdef"}})
    monkeypatch.setattr(check, "run", fake_run)
    win = checkpc.check_pc(window, str(tmp_path))
    assert win is not None and checkpc.check_pc(window, str(tmp_path)) is win      # one window only
    qtbot.waitExposed(win)
    for control in win.findChildren(QAbstractButton) + win.findChildren(QLineEdit):
        if control.isVisible():
            assert control.accessibleName() or control.text(), control
    win.map_tick.setChecked(False)
    win.office.setChecked(False)
    win.run_button.click()
    qtbot.waitUntil(lambda: win.open_button.isEnabled(), timeout=10_000)
    assert seen["thread"] == "tpt-check-pc" and seen["opts"].office is False and seen["opts"].real == {}
    assert "1 of 1 run gave the expected result" in win.box.toPlainText()
    saved = list(tmp_path.glob("*.txt"))
    assert len(saved) == 1 and saved[0].name.startswith(check.TITLE)
    assert win.run_button.isEnabled() and not win.stop_button.isEnabled()
    win.close()
    workers.wait()


def test_a_missing_file_is_said_before_anything_runs(window, qtbot, monkeypatch, tmp_path):
    monkeypatch.setattr(check, "run", lambda *a, **k: pytest.fail("the check should not start"))
    win = checkpc.check_pc(window, str(tmp_path))
    win.boxes["xml"].edit.setText(str(tmp_path / "not here.xml"))
    win.run_button.click()
    assert "could not be found" in win.state.text() and win.run_button.isEnabled()
    win.close()


def test_the_maps_speed_in_a_line():
    from rstools.speedcheck import Phase
    phases = [Phase("Playing", 5.0, frames=[16.0] * 300), Phase("Dragged", 5.0, frames=[16.0] * 250),
              Phase("Zoomed", 5.0)]
    text = checkpc.map_words(phases, {"Drawn by": "Direct3D 11", "Screen": "1920 x 1080 pixels"})
    assert text == ("playing 60 frames a second; dragged 50 frames a second (drawn by Direct3D 11, 1920 x 1080 "
                    "pixels)")
