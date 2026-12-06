"""The taskbar button shows a run's progress (rstools.taskbar), and a file box shows where dragged files will go
(widgets.drop_cue)."""
from __future__ import annotations

import sys
from types import SimpleNamespace

import pytest


@pytest.fixture
def calls(monkeypatch):
    from rstools import taskbar
    seen: list = []
    monkeypatch.setattr(taskbar, "show", lambda w, f: seen.append(("show", None if f is None else round(f, 2))))
    monkeypatch.setattr(taskbar, "failed", lambda w: seen.append(("failed",)))
    monkeypatch.setattr(taskbar, "clear", lambda w: seen.append(("clear",)))
    return seen


def test_a_run_fills_the_taskbar_button_and_nothing_else_does(tk_root, calls):
    """Only a run on a tab with `taskbar` moves the button; the bar emptying after a run, and Live View's
    refreshes (no `taskbar`), leave it alone."""
    from tkinter import ttk
    from rstools.widgets import Progress
    bar = ttk.Progressbar(tk_root, maximum=1.0)
    p = Progress(bar, taskbar=True)
    p.set(0.3)                                       # not running: nothing on the taskbar
    assert calls == []
    p.begin()
    p.set(0.25)
    p.set(0.2)                                       # never goes back
    p.set(0.6)
    p.finish()
    assert calls == [("show", 0.0), ("show", 0.25), ("show", 0.6), ("show", 1.0)]
    p._draw(0.0)                                     # the bar emptied a moment later: the taskbar is not touched
    assert len(calls) == 4
    live = Progress(ttk.Progressbar(tk_root), taskbar=False)
    live.begin()
    live.set(0.5)
    live.finish()
    assert len(calls) == 4


def test_the_button_is_cleared_when_runs_end_and_red_only_after_a_failure_in_the_background(app, calls,
                                                                                           monkeypatch):
    from rstools import notify
    calls.clear()
    app.set_busy(False)
    assert calls == [("clear",)]
    monkeypatch.setattr(notify, "app_in_front", lambda root: True)
    app.notify_done("Stats Pack failed", "The XML could not be read.", False)
    app.update()
    assert ("failed",) not in calls                  # seen in the window already: no red button
    monkeypatch.setattr(notify, "app_in_front", lambda root: False)
    app.notify_done("Stats Pack finished", "Saved.", True)
    app.update()
    assert ("failed",) not in calls
    app.notify_done("Stats Pack failed", "The XML could not be read.", False)
    app.update()
    assert calls[-1] == ("failed",)
    app.event_generate("<FocusIn>")                  # the window used again: the red goes
    assert calls[-1] == ("clear",)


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
    assert bound[label]["<<DropEnter>>"](event) == "copy" and box.instate(["focus"])
    assert bound[label]["<<DropLeave>>"](event) == "copy" and not box.instate(["focus"])
    bound[button]["<<DropEnter>>"](event)
    assert box.instate(["focus"])
    assert bound[button]["<<Drop>>"](event) == "copy" and not box.instate(["focus"])
    drop_cue(Target(tk.Frame(tk_root)), None)        # not a file row: nothing bound
    drop_cue(Target(label), [label, button])          # a row with no box: nothing bound
    assert len(bound) == 3
