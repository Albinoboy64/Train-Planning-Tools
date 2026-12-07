"""The taskbar button shows a run's progress (rstools.taskbar): green as it goes, red when it fails until the
window is looked at."""
from __future__ import annotations

import pytest


@pytest.fixture
def calls(monkeypatch):
    """What Windows is told about the button, through the module's own logic (only the COM calls are recorded):
    ('state', flag) and ('value', fraction)."""
    from rstools import taskbar
    seen: list = []
    monkeypatch.setattr(taskbar, "_taskbar", lambda: "list")
    monkeypatch.setattr(taskbar, "_red", set())
    monkeypatch.setattr(taskbar, "_methods", {
        "state": lambda bar, hwnd, flag: seen.append(("state", flag)),
        "value": lambda bar, hwnd, done, total: seen.append(("value", round(done / total, 2)))})
    return seen


def test_progress_failure_and_clearing_by_window_handle(calls):
    from rstools import taskbar
    taskbar.show_hwnd(7, 0.25)
    taskbar.show_hwnd(7, None)
    assert calls == [("state", taskbar.NORMAL), ("value", 0.25), ("state", taskbar.INDETERMINATE)]
    calls.clear()
    taskbar.failed_hwnd(7)
    assert taskbar.has_failed_hwnd(7) and calls == [("value", 1.0), ("state", taskbar.ERROR)]
    calls.clear()
    taskbar.clear_hwnd(7, keep_failed=True)              # a run that ended well elsewhere keeps the red
    assert calls == [] and taskbar.has_failed_hwnd(7)
    taskbar.clear_hwnd(7)
    assert calls == [("state", taskbar.NO_PROGRESS)] and not taskbar.has_failed_hwnd(7)
    calls.clear()
    taskbar.failed_hwnd(7)
    taskbar.show_hwnd(7, 0.5)                            # a new run's progress takes the place of the failure
    assert not taskbar.has_failed_hwnd(7)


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
