"""The taskbar button shows a run's progress (rstools.taskbar), and a file box shows where dragged files will go
(widgets.drop_cue)."""
from __future__ import annotations


import pytest


@pytest.fixture
def calls(monkeypatch):
    """What Windows is told about the button, through the module's own logic (only the COM calls are recorded):
    ('state', flag) and ('value', fraction)."""
    from rstools import taskbar, winshell
    seen: list = []
    monkeypatch.setattr(winshell, "thumb_stop", lambda running: None)     # (it would use the made-up taskbar)
    monkeypatch.setattr(taskbar, "_taskbar", lambda: "list")
    monkeypatch.setattr(taskbar, "_hwnd", lambda w: 1)
    monkeypatch.setattr(taskbar, "_red", set())
    monkeypatch.setattr(taskbar, "_methods", {
        "state": lambda bar, hwnd, flag: seen.append(("state", flag)),
        "value": lambda bar, hwnd, done, total: seen.append(("value", round(done / total, 2)))})
    return seen


def test_windows_is_asked_again_for_the_taskbar_a_minute_after_it_refused(monkeypatch):
    """At login the app can start before Explorer: one refusal is not kept for the whole session."""
    from rstools import taskbar
    clock = [1000.0]
    monkeypatch.setattr(taskbar.time, "monotonic", lambda: clock[0])
    monkeypatch.setattr(taskbar, "_list", False)
    monkeypatch.setattr(taskbar, "_refused_at", 990.0)
    monkeypatch.setattr(taskbar.sys, "platform", "linux")    # (where asking ends at once, refused again)
    assert taskbar._taskbar() is None and taskbar._refused_at == 990.0     # too soon: not asked
    clock[0] = 990.0 + taskbar.RETRY_AFTER
    assert taskbar._taskbar() is None and taskbar._refused_at == clock[0]  # asked again
