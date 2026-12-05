"""Windows that open and close leave nothing behind (callbacks, variable traces, the window's Python side), and an
open window with nothing to do does not keep waking up. Synthetic only."""
import gc


def _callbacks(root) -> set:
    """The app's Python callbacks known to Tcl, less its rolling timers (the queue reader's, and the once-a-minute
    check of Windows' light / dark setting, which takes a new name each time it runs: under a full parallel test
    run this test can last over a minute). Short timers (a resize waited out, say) are let run first: on a busy PC
    one can still be waiting here, and it is not a leak (it goes when it runs); a callback left behind stays."""
    import time
    end = time.monotonic() + 0.4
    while time.monotonic() < end:
        root.update()
        time.sleep(0.02)
    # a help tip waiting because the mouse rests on a control (as GitHub's Windows runner's pointer can, wherever the
    # window opens) is not something left behind: closed, as the app closes them when a window moves
    from rstools import widgets
    widgets.close_popups()
    gc.collect()
    rolling = ("_tick", "_follow_windows_theme")
    return {c for c in root.tk.splitlist(root.tk.call("info", "commands")) if not c.endswith(rolling)}


def test_a_trace_set_with_watch_goes_with_its_window(tk_root):
    """widgets.watch: the trace runs while its window is open and is removed with it (a trace left behind keeps the
    closed window and its variables in memory for as long as the app is open)."""
    import tkinter as tk
    from rstools.widgets import watch
    var = tk.StringVar(master=tk_root)
    frame = tk.Frame(tk_root)
    tk.Label(frame).pack()                       # (a child destroyed first must not remove it early)
    seen = []
    watch(var, frame, lambda: seen.append(var.get()))
    var.set("a")
    assert seen == ["a"] and len(var.trace_info()) == 1
    frame.destroy()
    var.set("b")
    assert seen == ["a"] and var.trace_info() == []


def test_closed_windows_leave_no_callbacks_behind(app, monkeypatch):
    """Settings (File limits), the user guide, the track map and Live View in its own window can be opened and
    closed again and again without leaving callbacks or traces behind (each did, before 3.42.102)."""
    from rstools import settings_dialog, widgets
    from rstools.trackmap import window as tm
    monkeypatch.setattr(tm.TrackMapWindow, "_check_outdated", lambda self: None)
    monkeypatch.setattr(tm.TrackMapWindow, "_warm_up", lambda self: None)

    def limits():
        app.open_settings("File limits")
        app.update()
        settings_dialog._OPEN["win"].close()

    def guide():
        app.open_guide()
        app.update()
        app._guide_win.destroy()

    def track_map():
        tm.open_view(app)
        app.update()
        tm._OPEN["win"]._close()

    def popped():
        app.show_page(3)
        app.update()
        app.live_window.pop_out()
        app.update()
        holder = str(app.live_window.holder)
        tips = app.__dict__.get("_tpt_tips", {})
        under = [path for path in tips if path.startswith(holder + ".")]
        if under:                               # the mouse resting on a box: its tip waits to show (it did on
            app.nametowidget(under[0]).event_generate("<Enter>")    # GitHub's Windows runner, 3.42.114)
        app.live_window.bring_back()
        assert not widgets._WAITING_TIPS and not widgets._SHOWN_TIPS     # closed: the controls have moved
        if under:                               # and the pointer arriving on a box once the window settles (it
            app.after(100, lambda: app.nametowidget(under[0]).event_generate("<Enter>"))    # did on the runner)

    for name, act in (("limits", limits), ("guide", guide), ("track map", track_map), ("popped out", popped)):
        act()
        before = _callbacks(app)
        act()
        act()
        left = _callbacks(app) - before
        assert not left, (name, sorted(left))


def test_an_idle_track_map_window_reads_its_queue_once_a_second(tk_root, monkeypatch):
    """The track map window reads its helpers' answers often only while a helper is working or answers are
    coming; with nothing going on, once a second."""
    import threading
    from rstools.trackmap import window as W
    monkeypatch.setattr(W.TrackMapWindow, "_check_outdated", lambda self: None)
    monkeypatch.setattr(W.TrackMapWindow, "_warm_up", lambda self: None)
    win = W.TrackMapWindow(tk_root)
    try:
        waits = []
        real_after = W.TrackMapWindow.after

        def after(self, ms, func=None, *args):
            if func is not None and getattr(func, "__name__", "") == "_poll":
                waits.append(ms)
            return real_after(self, ms, func, *args)
        monkeypatch.setattr(W.TrackMapWindow, "after", after)
        win._poll()
        assert waits[-1] == W.POLL_MS[1]                     # nothing going on
        go = threading.Event()
        win._spawn(lambda: go.wait(5))
        assert waits[-1] == W.POLL_MS[0]                     # a helper started: read soon
        win._poll()
        assert waits[-1] == W.POLL_MS[0]                     # ...and often while it works
        go.set()
        for w in win._workers:
            w.join(5)
        win.q.put(("nothing", None, ""))                     # an answer it sent before it finished
        win._poll()
        assert waits[-1] == W.POLL_MS[0]
        win._poll()
        assert waits[-1] == W.POLL_MS[1]                     # all read, nothing working: once a second
    finally:
        win._close()


def test_about_and_shortcuts_open_one_window_each(app):
    """Help > About and Shortcuts chosen again bring the open window to the front instead of opening another."""
    for open_it, attr in ((app._about, "about_win"), (app._shortcuts, "shortcuts_win")):
        open_it()
        first = getattr(app, attr)
        open_it()
        assert getattr(app, attr) is first and first.winfo_exists()
        first.destroy()
        open_it()
        assert getattr(app, attr) is not first
        getattr(app, attr).destroy()


def test_follow_is_offered_once_a_train_is_named(tk_root, monkeypatch):
    """The track map's Follow button is greyed out until a train is picked or a headcode typed."""
    from rstools.trackmap import window as W
    monkeypatch.setattr(W.TrackMapWindow, "_check_outdated", lambda self: None)
    monkeypatch.setattr(W.TrackMapWindow, "_warm_up", lambda self: None)
    win = W.TrackMapWindow(tk_root)
    try:
        assert win.follow_btn.instate(["disabled"])
        win.follow_var.set("1A23")
        assert win.follow_btn.instate(["!disabled"])
        win.follow_var.set("  ")
        assert win.follow_btn.instate(["disabled"])
    finally:
        win._close()


def test_a_touchpad_zooms_the_track_map(tk_root, monkeypatch):
    """Two fingers on a precision touchpad zoom the track map smoothly: in for fingers moving up, out for down, by
    about one wheel notch for a wheel step's travel."""
    from rstools.trackmap import window as W
    monkeypatch.setattr(W.TrackMapWindow, "_check_outdated", lambda self: None)
    monkeypatch.setattr(W.TrackMapWindow, "_warm_up", lambda self: None)
    win = W.TrackMapWindow(tk_root)
    try:
        zooms = []
        monkeypatch.setattr(win, "_zoom_at", lambda x, y, f: zooms.append(round(f, 3)))
        tk_root.deiconify()
        win.update()
        for d in (40, 0xFFFF & -40, 0):
            win.canvas.event_generate("<TouchpadScroll>", x=10, y=10, delta=d)
        win.update()
        assert zooms == [1.15, round(1 / 1.15, 3)]                       # (no movement: no zoom)
    finally:
        win._close()


def test_help_measures_the_drawing_speed_and_puts_everything_back(app, monkeypatch):
    """Help > Measure drawing speed... (for PCs where Python is not allowed): it asks first, times changing to each
    tool and redrawing each page, shows the table in a window with Copy, and leaves the tool shown, the icons and
    the callbacks as they were."""
    from cwn_compare import gui_dialogs, gui_timing
    monkeypatch.setattr(gui_timing, "ROUNDS", 1)
    real = gui_timing.measure
    monkeypatch.setattr(gui_timing, "measure", lambda a, rounds=1, step=None: real(a, rounds=1, step=step))
    asked = []
    monkeypatch.setattr(gui_dialogs.messagebox, "askokcancel", lambda *a, **k: asked.append(a) or False)
    app.show_page(2)
    app.update()
    app._measure_drawing()
    assert asked and app.notebook.index("current") == 2          # Cancel: nothing measured
    icons = {str(w): str(w.cget("image")) for w in gui_timing._widgets(app)
             if "image" in w.keys() and str(w.cget("image"))}
    shown = []
    monkeypatch.setattr(gui_dialogs.messagebox, "askokcancel", lambda *a, **k: True)
    monkeypatch.setattr(type(app), "_show_timing", lambda self, text: shown.append(text))
    app._measure_drawing()
    text = shown[0]
    for item in app.rail_items:
        assert f"\n{item.cget('text')}" in text
    assert "== as is" in text and "== no icons" in text and "Train Planning Tools" in text
    parts = text.split("== show_page in parts")[1].splitlines()
    assert all(f" {p} " in parts[1] + " " for p, _l in gui_timing.PARTS)
    assert len([row for row in parts if any(row.startswith(str(i.cget("text"))) for i in app.rail_items)]) == 4
    from rstools import theme, widgets
    assert theme.freeze_redraw.__module__ == "rstools.theme" and widgets.close_popups.__module__ == "rstools.widgets"
    assert "show_page" not in app.__dict__ and not {"select", "update_idletasks", "_make_shown_tab",
                                                    "_rail_follow"} & set(app.__dict__) - {"show_page"}
    assert "select" not in app.notebook.__dict__
    assert app.notebook.index("current") == 2 and str(app.cget("cursor")) == ""
    assert {str(w): str(w.cget("image")) for w in gui_timing._widgets(app)
            if "image" in w.keys() and str(w.cget("image"))} == icons
    monkeypatch.undo()
    before = _callbacks(app)
    for _ in range(2):
        win = app._show_timing(text)
        app.update()
        bar = win.grid_slaves(row=2)[0]
        copy, close = sorted(bar.winfo_children(), key=lambda b: b.grid_info()["column"])
        copy.invoke()
        assert app.clipboard_get() == text
        close.invoke()
        app.update()
        assert not win.winfo_exists()
    assert not _callbacks(app) - before


def test_measuring_the_drawing_speed_twice_or_closing_during_it_is_safe(app, monkeypatch):
    """BUG-4 (audit 3): the measurement handles the window's events as it goes, so Help > Measure drawing speed,
    F5 or closing the window can come in the middle of it. A second measurement or a run doesn't start, and a
    window closed part-way gets no error message or misleading entry in the error log."""
    import tkinter as tk
    from cwn_compare import gui_dialogs, gui_timing
    from rstools import errorlog
    asked, runs, errors = [], [], []
    monkeypatch.setattr(gui_dialogs.messagebox, "askokcancel", lambda *a, **k: asked.append(a) or True)
    monkeypatch.setattr(gui_dialogs.messagebox, "showerror", lambda *a, **k: errors.append(a))
    monkeypatch.setattr(type(app), "run", lambda self: runs.append(1))

    def nested(a, **_k):
        a._measure_drawing()                      # chosen again from the menu while it runs
        a._run_current_tab()                      # ...and F5
        return "table"
    monkeypatch.setattr(gui_timing, "measure", nested)
    shown = []
    monkeypatch.setattr(type(app), "_show_timing", lambda self, text: shown.append(text))
    app.show_page(0)
    app._measure_drawing()
    assert len(asked) == 1 and shown == ["table"] and not runs and not app._measuring

    def closed(a, **_k):
        monkeypatch.setattr(type(a), "_still_open", lambda self: False)
        raise tk.TclError('invalid command name ".!frame"')
    monkeypatch.setattr(gui_timing, "measure", closed)
    before = errorlog.read()
    app._measure_drawing()
    assert not errors and errorlog.read() == before and len(shown) == 1
