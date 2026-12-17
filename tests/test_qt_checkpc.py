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
    assert text == ("playing 60 frames a second; dragged 50 frames a second (the network view over London and the "
                    "South East, drawn by Direct3D 11, 1920 x 1080 pixels)")
    quiet = [Phase("Playing", 5.0, frames=[900.0]), Phase("Zoomed", 5.0, frames=[16.0] * 100)]
    assert checkpc.map_words(quiet, {}) == ("zoomed 20 frames a second (the network view over London and the South "
                                            "East)")


def test_the_map_is_measured_on_the_network_at_one_place_and_put_back(window, qtbot, monkeypatch, tmp_path):
    """Every PC measures the same map (the network view at check.MAP_PLACE), whatever the track map showed, and the
    track diagram page comes back afterwards (16 Dec 2026: a local map at home and the network at work did not
    compare)."""
    from tpt_qt.trackmap import speedcheck
    monkeypatch.setattr(speedcheck, "SECONDS", 0.3)
    monkeypatch.setattr(checkpc, "MAP_WAIT_MS", 50)
    places = []

    class Spy(speedcheck.SpeedCheck):
        def start(self) -> None:
            places.append((self.map.scale_, round(self.map.dx), round(self.map.dy)))
            super().start()
    monkeypatch.setattr(speedcheck, "SpeedCheck", Spy)
    monkeypatch.setattr(check, "run", lambda opts, say, stop: check.Outcome(when="16/12/2026 09:00",
                                                                             version="4.40.1"))
    page = window.page("trackmap")
    assert not page.network_shown()
    win = checkpc.check_pc(window, str(tmp_path))
    win.map_tick.setChecked(True)
    win.run_button.click()
    qtbot.waitUntil(lambda: win.outcome is not None and bool(win.outcome.map_text), timeout=120000)
    net = page.network
    _title, x, y, scale = check.MAP_PLACE
    assert places and places[0][0] == scale
    assert places[0][1:] == (round(net.map.width() / 2 - x * scale), round(net.map.height() / 2 - y * scale))
    assert "the network view over London and the South East" in win.outcome.map_text
    assert not page.network_shown()                  # (the page it showed before, back)
    win.close()
    workers.wait()

def test_audit5_stop_during_the_maps_speed_check_saves_the_report_and_puts_the_map_back(window, qtbot, monkeypatch,
                                                                                         tmp_path):
    """UI-1: Stop while the map is measured ends the measuring, saves the report without the map's line, frees the
    buttons and shows the page the track map showed before; closing the window mid-check ends it too."""
    from tpt_qt.trackmap import speedcheck
    monkeypatch.setattr(speedcheck, "SECONDS", 30)
    monkeypatch.setattr(checkpc, "MAP_WAIT_MS", 50)
    monkeypatch.setattr(checkpc, "MAP_MOST_WAIT_MS", 50)
    monkeypatch.setattr(check, "run", lambda opts, say, stop: check.Outcome(when="17/12/2026 09:00",
                                                                             version="4.58.0"))
    page = window.page("trackmap")
    assert not page.network_shown()
    win = checkpc.check_pc(window, str(tmp_path))
    win.map_tick.setChecked(True)
    win.office.setChecked(False)
    win.run_button.click()
    qtbot.waitUntil(lambda: win._speed is not None, timeout=120000)
    speed = win._speed
    win.stop_button.click()
    assert speed.finished and win._speed is None
    assert win.outcome.map_text == "not measured (stopped)"
    assert win.open_button.isEnabled() and win.run_button.isEnabled() and not win.stop_button.isEnabled()
    assert win.state.text().startswith("Done. The report is saved as")
    assert len(list(tmp_path.glob("*.txt"))) == 1
    assert not page.network_shown()
    win.run_button.click()                                         # (again, then the window closed while measuring)
    qtbot.waitUntil(lambda: win._speed is not None, timeout=120000)
    speed = win._speed
    win.close()
    assert speed.finished and not page.network_shown()
    workers.wait()
