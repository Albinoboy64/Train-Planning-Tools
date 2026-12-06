"""The taskbar button shows a run's progress (rstools.taskbar), and a file box shows where dragged files will go
(widgets.drop_cue)."""
from __future__ import annotations

import sys
from types import SimpleNamespace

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


def _last_state(calls):
    return next(c[1] for c in reversed(calls) if c[0] == "state")


def test_a_run_fills_the_taskbar_button_and_nothing_else_does(tk_root, calls):
    """Only a run on a tab with `taskbar` moves the button; the bar filling and emptying after a run, and Live
    View's refreshes (no `taskbar`), leave it alone."""
    from tkinter import ttk
    from rstools import taskbar
    from rstools.widgets import Progress
    bar = ttk.Progressbar(tk_root, maximum=1.0)
    p = Progress(bar, taskbar=True)
    p.set(0.3)                                       # not running: nothing on the taskbar
    assert calls == []
    p.begin()
    p.set(0.25)
    p.set(0.2)                                       # never goes back
    p.set(0.6)
    assert [c[1] for c in calls if c[0] == "value"] == [0.0, 0.25, 0.6]
    assert _last_state(calls) == taskbar.NORMAL
    calls.clear()
    p.finish()                                       # the window cleared the button already (set_busy): it stays so
    p._draw(0.0)
    assert calls == []
    live = Progress(ttk.Progressbar(tk_root), taskbar=False)
    live.begin()
    live.set(0.5)
    live.finish()
    assert calls == []


def test_the_button_is_empty_after_a_run_that_went_well(app, calls):
    """A tab ends its run with set_busy(False) and then the bar's finish(): the button was left full and green
    after nearly every run when finish() drew it again."""
    from tkinter import ttk
    from rstools import taskbar
    from rstools.widgets import Progress
    p = Progress(ttk.Progressbar(app), taskbar=True)
    p.begin()
    p.set(0.9)
    app.set_busy(False)
    p.finish()
    assert _last_state(calls) == taskbar.NO_PROGRESS


def test_the_button_is_cleared_when_runs_end_and_red_only_after_a_failure_in_the_background(app, calls,
                                                                                           monkeypatch):
    from tkinter import ttk
    from rstools import notify, taskbar
    from rstools.widgets import Progress
    app.set_busy(False)
    assert _last_state(calls) == taskbar.NO_PROGRESS
    monkeypatch.setattr(notify, "app_in_front", lambda root: True)
    app.notify_done("Stats Pack failed", "The XML could not be read.", False)
    app.update()
    assert ("state", taskbar.ERROR) not in calls     # seen in the window already: no red button
    monkeypatch.setattr(notify, "app_in_front", lambda root: False)
    app.notify_done("Stats Pack finished", "Saved.", True)
    app.update()
    assert ("state", taskbar.ERROR) not in calls
    app.notify_done("Stats Pack failed", "The XML could not be read.", False)
    app.update()
    assert _last_state(calls) == taskbar.ERROR
    app.set_busy(False)                              # a Live View refresh ending meanwhile: the red stays
    assert _last_state(calls) == taskbar.ERROR
    app.event_generate("<FocusIn>")                  # the window used again: the red goes
    assert _last_state(calls) == taskbar.NO_PROGRESS
    app.notify_done("Stats Pack failed", "The XML could not be read.", False)
    app.update()
    p = Progress(ttk.Progressbar(app), taskbar=True)
    p.begin()                                        # a new run takes the button over
    p.set(0.5)
    app.event_generate("<FocusIn>")                  # coming back to the window leaves the run's progress alone
    assert _last_state(calls) == taskbar.NORMAL
    app.set_busy(False)
    assert _last_state(calls) == taskbar.NO_PROGRESS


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


def test_the_taskbar_calls_reach_windows(tk_root):
    """The real COM object: made once, and its calls go through. Where Windows has no taskbar (the tests' private
    desktop, a build server) it refuses the object, and every call does nothing, without an error."""
    from rstools import taskbar
    if not sys.platform.startswith("win"):
        pytest.skip("Windows taskbar")
    tk_root.deiconify()
    tk_root.update()
    if taskbar._taskbar() is None:
        for call in (lambda: taskbar.show(tk_root, 0.5), lambda: taskbar.failed(tk_root),
                     lambda: taskbar.clear(tk_root)):
            call()
        pytest.skip("no taskbar on this desktop (checked by hand on the real one)")
    assert taskbar._taskbar() is taskbar._taskbar()
    hwnd = taskbar._hwnd(tk_root)
    bar = taskbar._taskbar()
    assert taskbar._methods["state"](bar, hwnd, taskbar.NORMAL) == 0
    assert taskbar._methods["value"](bar, hwnd, 500, 1000) == 0
    taskbar.show(tk_root, 0.5)
    taskbar.show(tk_root, None)
    taskbar.failed(tk_root)
    taskbar.clear(tk_root)


def test_a_file_box_shows_where_dragged_files_will_go(tk_root):
    """drop_cue binds the row's widgets: files over the label, box or Browse button give the box its focus line;
    leaving or dropping takes it away (not from a box being typed in); each handler hands the action back."""
    import tkinter as tk
    from tkinter import ttk
    from rstools.widgets import drop_cue
    label, box, button = ttk.Label(tk_root, text="XML:"), ttk.Combobox(tk_root), ttk.Button(tk_root, text="Browse")
    bound: dict = {}

    class Target:
        def __init__(self, w):
            self.w = w

        def dnd_bind(self, seq, func, add=None):
            assert add == "+"                        # after the tab's own drop handler, never in its place
            bound.setdefault(self.w, {})[seq] = func
    for w in (label, box, button):
        drop_cue(Target(w), [label, box, button])
    event = SimpleNamespace(action="copy")
    assert "<<DropEnter>>" not in bound[label]         # tkdnd would give that widget the keyboard focus
    assert bound[label]["<<DropPosition>>"](event) == "copy" and box.instate(["focus"])
    assert bound[label]["<<DropLeave>>"](event) == "copy" and not box.instate(["focus"])
    bound[button]["<<DropPosition>>"](event)
    assert box.instate(["focus"])
    assert bound[button]["<<Drop>>"](event) == "copy" and not box.instate(["focus"])
    drop_cue(Target(tk.Frame(tk_root)), None)        # not a file row: nothing bound
    drop_cue(Target(label), [label, button])          # a row with no box: nothing bound
    assert len(bound) == 3


def test_dragging_files_over_the_window_leaves_the_keyboard_focus_alone(app):
    """tkdnd's Windows code gave the focus to each drop target files were dragged over (a Browse button, say), so
    Alt+Tab back and Space opened a file dialog. Its own drag-enter handler is run here, as Windows calls it."""
    import tkinter as tk
    if not app.tk.call("info", "procs", "::tkdnd::olednd::HandleDragEnter"):
        pytest.skip("tkdnd's Windows code")
    assert "focus $drop_target" not in app.tk.call("info", "body", "::tkdnd::olednd::HandleDragEnter")
    entry = tk.Entry(app)
    target = tk.Button(app, text="Browse...")
    entry.pack()
    target.pack()
    app.tkdnd_test_target = target                       # (kept alive for Tcl)
    target.drop_target_register("DND_Files")
    app.update()
    entry.focus_force()
    app.update()
    try:
        app.tk.call("::tkdnd::olednd::HandleDragEnter", str(target), ["DND_Files"], ["copy"], [], 10, 10, ["CF_HDROP"])
        app.tk.call("::tkdnd::olednd::HandleDragLeave", str(target))
        app.update()
        assert app.focus_get() is entry
    finally:
        entry.destroy()
        target.destroy()
        del app.tkdnd_test_target
