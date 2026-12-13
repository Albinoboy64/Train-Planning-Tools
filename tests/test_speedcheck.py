"""The map speed check's figures, advice and report (rstools/speedcheck.py); the window's part is in
tests/test_qt_trackmap.py."""
import pytest

from rstools import speedcheck
from rstools.speedcheck import Phase


def _phase(name, gap, late=1.0, seconds=2.0, window=0.2):
    n = int(seconds * 1000 / gap)
    return Phase(name, seconds, frames=[gap] * n, late=[late] * 50, window_cpu=window, app_cpu=window * 1.5)


def test_the_figures_of_a_phase():
    p = _phase("Playing", 10.0)
    p.frames += [150.0]
    f = p.figures()
    assert round(f["fps"]) == 100 and f["median"] == 10.0 and f["worst"] == 150.0 and f["slow"] == 1
    assert f["window"] == pytest.approx(10.0) and f["app"] == pytest.approx(15.0)


def test_a_smooth_check_says_so_and_a_slow_one_says_why(monkeypatch):
    monkeypatch.setattr(speedcheck, "on_battery", lambda: False)
    good = [_phase("Playing", 7.0), _phase("Dragged", 7.0)]
    assert speedcheck.advice(good, {"Drawn by": "Direct3D 11"}) == [
        "The map kept up on this PC: every part of the check was smooth."]
    slow = [_phase("Playing", 50.0, late=80.0, window=1.6), _phase("Dragged", 7.0)]
    said = speedcheck.advice(slow, {"Drawn by": "software (Qt's own, no graphics card) - slow"})
    assert "without the graphics card" in said[0] and "qt-software-renderer" in said[0]
    assert any("stopped answering 50 times" in s for s in said)
    assert any("Playing: 20 frames a second" in s and "the app's own work" in s for s in said)
    assert not any(s.startswith("Dragged") for s in said)


def test_on_battery_is_said(monkeypatch):
    monkeypatch.setattr(speedcheck, "on_battery", lambda: True)
    assert "battery" in speedcheck.advice([_phase("Playing", 7.0)], {})[0]


def test_the_report_names_the_pc_and_every_part():
    text = speedcheck.report("Train Planning Tools", "9.9.9", "10/12/2026 09:00", "the network",
                             {"Drawn by": "Direct3D 11", "Graphics": "Some card"},
                             [_phase("Playing", 10.0), _phase("Zoomed", 20.0)])
    assert text.startswith("Train Planning Tools 9.9.9 \u2013 map speed check\nMade 10/12/2026 09:00, on the network.")
    for part in ("Processor:", "Processor cores:", "Memory:", "Graphics: Some card", "Playing (2 s): 100 frames",
                 "Zoomed (2 s): 50 frames", "What it shows"):
        assert part in text, part


def test_a_part_where_nothing_moved_is_not_called_slow(monkeypatch):
    monkeypatch.setattr(speedcheck, "on_battery", lambda: False)
    still = Phase("Playing", 5.0)
    assert speedcheck.advice([still], {}) == ["The map kept up on this PC: every part of the check was smooth."]
    assert "Playing (5 s): nothing moved on the map" in speedcheck.report("A", "1", "x", "y", {}, [still])
