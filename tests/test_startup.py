"""Start-up: with the window's place saved, only the tab shown is built before the window opens; the others are built
just after (or the moment one is chosen), and come out exactly as if built at start-up."""
from __future__ import annotations

import sys

import pytest


def _app(tmp_path, monkeypatch, compact: bool):
    tk = pytest.importorskip("tkinter")
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("TPT_COMPACT", "1" if compact else "0")
    from cwn_compare import gui
    monkeypatch.setattr(gui.App, "_startup_update_check", lambda self: None)
    try:
        return gui.App()
    except tk.TclError:
        pytest.skip("no display")


def _close_shown(app):
    """Close the window once it is on screen, so its place is saved (the next start then builds tabs later)."""
    for _ in range(200):
        app.update()
        if app.winfo_ismapped():
            break
    app._on_close(ask=False)
    assert app.opts.window


def _look(app) -> dict:
    """Each later tab's widgets as drawn: class, wrapping, column widths, colours, sizes, drop targets, shown."""
    import tkinter as tk
    out = {}
    for name, page in app._pages.items():
        rows = []
        stack = [page]
        while stack:
            w = stack.pop(0)
            stack.extend(w.winfo_children())
            row = [w.winfo_class(), w.winfo_manager()]
            for opt in ("wraplength", "background", "foreground", "height", "padding"):
                try:
                    row.append(str(w.cget(opt)))
                except tk.TclError:
                    pass
            try:
                row.append(str([w.columnconfigure(c)["minsize"] for c in (0, 1)]))
                info = w.grid_info() or w.pack_info() if w.winfo_manager() in ("grid", "pack") else {}
                row.append(str(sorted((k, str(v)) for k, v in info.items() if k != "in")))
            except tk.TclError:
                pass
            rows.append(tuple(row))
        out[name] = rows
    return out


def _differences(before: dict, after: dict) -> str:
    out = []
    for name in before:
        if len(before[name]) != len(after[name]):
            out.append(f"{name}: {len(before[name])} widgets, then {len(after[name])}")
        out += [f"{name} #{i}: {a} -> {b}" for i, (a, b) in enumerate(zip(before[name], after[name])) if a != b][:4]
    return "\n".join(out)


def _tips(app) -> dict:
    """For each tab built: how many of its controls show help when the mouse rests on them."""
    out = {}
    for name, tab in app._made.items():
        stack, n = [tab], 0
        while stack:
            w = stack.pop()
            stack.extend(w.winfo_children())
            n += bool(getattr(w, "_has_tip", False))
        out[name] = n
    return out


def test_tabs_built_after_start_match_those_built_at_start(tmp_path, monkeypatch):
    """In the compact layout, which a tab built late takes every step for (the normal layout skips one)."""
    compact = True
    first = _app(tmp_path, monkeypatch, compact)
    try:
        assert set(first._made) == {"stats", "timing", "live"}       # first start: every tab sizes the window
        first.update()
        size = first.geometry().split("+")[0]
        before = _look(first)                                         # (at the size it will open at again)
        dnd = {n: getattr(t, "_dnd", None) for n, t in first._made.items()}
        assert first._dnd, "drag and drop did not load for the first window (see the error log)"
        tips = _tips(first)
        assert min(tips.values()) > 40
    finally:
        _close_shown(first)
    again = _app(tmp_path, monkeypatch, compact)
    try:
        assert again._made == {}                                      # Stock Tools shown: no other tab yet
        assert again._dnd, "drag and drop did not load for the second window (see the error log)"
        again.update()                                                # just after the window shows
        while set(again._made) != {"stats", "timing", "live"}:
            again.update()
        again.update()
        assert again.geometry().split("+")[0] == size              # the same size: the same layout
        after = _look(again)
        assert after == before, _differences(before, after)
        assert {n: getattr(t, "_dnd", None) for n, t in again._made.items()} == dnd     # drops work there too
        assert _tips(again) == tips                                   # and their help shows
    finally:
        again._on_close(ask=False)


def test_the_last_tab_comes_first_and_a_chosen_tab_at_once(tmp_path, monkeypatch):
    first = _app(tmp_path, monkeypatch, False)
    first.notebook.select(2)
    _close_shown(first)                                               # remembers Timing Tools
    app = _app(tmp_path, monkeypatch, False)
    try:
        assert set(app._made) == {"timing"}                           # built before the window opens
        assert app.notebook.index("current") == 2
        # every start-up timer cancelled: on a busy machine the window takes over 4 s to build, and the tidy-up
        # then due reads every tab's output folder (building them, as the timer here would)
        app._cancel_jobs()
        app.notebook.select(3)
        app.update()
        assert set(app._made) == {"timing", "live"} and app.live_page.body.winfo_children()
        assert app.stats_tab is app._made["stats"]                    # asked for in code: built then
        assert not app.running and not any(t.running for t in app.built_tabs())
    finally:
        app._on_close(ask=False)


def test_the_window_opens_in_the_same_place_each_time_on_a_small_screen(tmp_path, monkeypatch):
    """A first start places the window inside the screen's free area, so its place is used again next time. Left to
    Windows, a window nearly the screen's height opened partly under the taskbar, that place was refused at the next
    start, and each start opened it further down and right."""
    import tkinter as tk
    monkeypatch.setattr(tk.Misc, "winfo_screenwidth", lambda self: 1366)
    monkeypatch.setattr(tk.Misc, "winfo_screenheight", lambda self: 768)
    from cwn_compare import gui
    monkeypatch.setattr(gui.theme, "window_dpi", lambda root: 96)
    monkeypatch.setattr(gui.theme, "displays", lambda: [])
    monkeypatch.setattr(gui.theme, "work_area", lambda root: (0, 0, 1366, 728))
    places = []
    for _ in range(3):
        app = _app(tmp_path, monkeypatch, False)
        app.update()
        places.append(app.geometry())
        w, h, x, y = (int(v) for v in places[-1].replace("x", "+").split("+"))
        assert 0 <= x and x + w <= 1366 and 0 <= y and y + h <= 728, places[-1]       # all of it on the screen
        _close_shown(app)
    assert places[0] == places[1] == places[2], places


def test_drag_and_drop_that_fails_to_load_is_tried_again_then_logged(tmp_path, monkeypatch):
    """A failed tkdnd load is tried once more (it once failed for one window on a busy CI PC and loaded for the
    next); if it still fails, the window opens without drops and the error log says why."""
    pytest.importorskip("tkinterdnd2")
    from rstools import errorlog
    from cwn_compare import gui_shell
    real = gui_shell.require_tkdnd
    calls = []

    def flaky(root):
        calls.append(1)
        if len(calls) == 1:
            raise RuntimeError("busy")
        # the app's second try: the real load, which can itself fail once on a busy PC (the reason for the
        # retry). What is tested here is that the app tries again, so the real load gets a few tries of its own.
        for _ in range(4):
            try:
                return real(root)
            except Exception:
                pass
        return real(root)
    monkeypatch.setattr(gui_shell, "require_tkdnd", flaky)
    app = _app(tmp_path, monkeypatch, False)
    try:
        assert app._dnd and len(calls) == 2                       # loaded at the second try
    finally:
        app._on_close(ask=False)
    calls.clear()
    monkeypatch.setattr(gui_shell, "require_tkdnd", lambda root: (calls.append(1), 1 / 0))
    app = _app(tmp_path, monkeypatch, False)
    try:
        assert app._dnd == "" and len(calls) == 2
        assert "Drag and drop could not be loaded" in errorlog.read() and "ZeroDivisionError" in errorlog.read()
    finally:
        app._on_close(ask=False)


def test_tkdnd_loads_from_tkinterdnd2s_own_folder_without_asking_windows_what_machine_it_is(monkeypatch):
    """Drag and drop is loaded without platform.system / platform.machine (two WMI queries, about 40 ms of every
    start), from the same folder tkinterdnd2's own loader picks, and to the same version."""
    tk = pytest.importorskip("tkinter")
    pytest.importorskip("tkinterdnd2")
    import platform
    from tkinterdnd2 import TkinterDnD
    from cwn_compare import gui_shell
    try:
        theirs, ours = tk.Tk(), tk.Tk()
    except tk.TclError:
        pytest.skip("no display")
    try:
        theirs.withdraw()
        ours.withdraw()
        want = TkinterDnD._require(theirs)
        if sys.platform == "win32":
            def asked():
                raise AssertionError("platform was asked")
            monkeypatch.setattr(platform, "system", asked)
            monkeypatch.setattr(platform, "machine", asked)
        assert gui_shell.require_tkdnd(ours) == want
        added = [p for p in ours.tk.splitlist(ours.tk.call("set", "auto_path")) if "tkdnd" in str(p)]
        assert added == [p for p in theirs.tk.splitlist(theirs.tk.call("set", "auto_path")) if "tkdnd" in str(p)]
    finally:
        ours.destroy()
        theirs.destroy()


def test_tabs_built_in_steps_can_be_chosen_part_way_and_come_out_the_same(tmp_path, monkeypatch):
    """Just after start-up the tabs not shown are built a part at a time, with the window's events handled between
    the parts. A tab chosen while it is part-built is finished there and then, and every tab comes out as one built
    at start-up does."""
    first = _app(tmp_path, monkeypatch, False)
    try:
        first.update()
        before = _look(first)
    finally:
        _close_shown(first)
    app = _app(tmp_path, monkeypatch, False)
    try:
        assert app._made == {}
        app.after_cancel(app._rest_id)                    # the parts are run here, one at a time
        parts = 0
        while not (app._building and app._building[0] == "live" and parts > 6):
            app._make_rest()
            app.after_cancel(app._rest_id)
            parts += 1
        assert set(app._made) == {"stats", "timing"} and parts >= 6       # more than one part a tab
        app._make_rest()                                  # Live View part-built...
        app.after_cancel(app._rest_id)
        assert "live" not in app._made and app.live_page.body.winfo_children()
        app.notebook.select(3)                            # ...and chosen: finished at once
        app.update_idletasks()
        app._make_shown_tab()
        assert "live" in app._made
        app._make_rest()                                  # nothing left: the window is fitted once
        assert app._rest_id == "" and app._building is None
        app.update()
        after = _look(app)
        assert after == before, _differences(before, after)
    finally:
        app._on_close(ask=False)


def test_a_tab_whose_build_fails_part_way_is_built_again_when_chosen(tmp_path, monkeypatch):
    """BUG-1 (audit 3): a step that raised while a tab was built in steps left its dead steps behind, so choosing
    the tab gave "Unexpected error: 'timing'" every time, and F5, Esc and Saved settings failed on every tool. Now
    the failure is logged, what was half-built goes, the other tabs are still built, and the tab is built afresh
    when it is chosen; Esc and F5 look up only the tool shown."""
    from rstools import errorlog
    from rstools.timetable import gui_tab
    _close_shown(_app(tmp_path, monkeypatch, False))    # a saved place: the tabs not shown are built in steps
    real = gui_tab.TimetableTab.__init__
    calls = []

    def fails_once(self, *a, **kw):
        calls.append(1)
        if len(calls) == 1:
            raise RuntimeError("a bad rules index")
        return real(self, *a, **kw)
    monkeypatch.setattr(gui_tab.TimetableTab, "__init__", fails_once)
    app = _app(tmp_path, monkeypatch, False)
    try:
        app.after_cancel(app._rest_id)
        for _ in range(200):
            app._make_rest()
            if not app._rest_id:
                break
            app.after_cancel(app._rest_id)
        assert app._rest_id == ""                         # the build went on to the end
        assert set(app._made) == {"stats", "live"} and app._build_failed == {"timing"}
        assert not app._pages["timing"].body.winfo_children()
        assert "a bad rules index" in errorlog.read()
        app.notebook.select(0)
        assert app._current_tab() is app and "timing" not in app._made     # Esc / F5 build nothing else
        assert app.tt_tab is app._made["timing"] and not app._build_failed
        assert len(app._pages["timing"].body.winfo_children()) == 1
    finally:
        app._on_close(ask=False)


def test_tkdnd_quick_load_works_with_the_exes_folders(monkeypatch):
    """PKG-1 (audit 3): the exe keeps only tkdnd's folder for its Tcl version ('win-x64-tcl9'), so the quick load
    (without asking Windows what machine it is) has to work when the plain 'win-x64' folder is missing."""
    tk = pytest.importorskip("tkinter")
    pytest.importorskip("tkinterdnd2")
    import os
    from tkinterdnd2 import TkinterDnD
    from cwn_compare import gui_shell
    if sys.platform != "win32" or int(str(tk.Tcl().call("info", "tclversion")).split(".")[0]) < 9:
        pytest.skip("Windows with Tcl 9 only")
    real_isdir = os.path.isdir
    monkeypatch.setattr(os.path, "isdir", lambda p: False if str(p).rstrip(r"\/").endswith(("win-x64", "win-arm64",
                                                                                          "win-x86"))
                        else real_isdir(p))

    def slow_path(_root):
        raise AssertionError("tkinterdnd2's own loader (with the WMI queries) was used")
    monkeypatch.setattr(TkinterDnD, "_require", slow_path)
    try:
        root = tk.Tk()
    except tk.TclError:
        pytest.skip("no display")
    try:
        root.withdraw()
        # the real load can fail once on a busy build PC (the app tries it twice, see the test above): a few tries,
        # each a real load from the -tcl9 folder (the slow loader would fail the test with its AssertionError)
        for attempt in range(4):
            try:
                assert gui_shell.require_tkdnd(root)
                break
            except RuntimeError:
                if attempt == 3:
                    raise
    finally:
        root.destroy()


def test_selftest_opens_the_app_window_with_every_tool(tmp_path, monkeypatch, capsys):
    """PKG-2 (audit 3): the exe's selftest (run by the build and build_windows.bat) opens the app's own window and
    builds every tool, so a tool's code left out of the exe fails the build. Its settings go to a temporary folder
    that is removed afterwards."""
    pytest.importorskip("tkinter")
    import os
    import TrainPlanningTools as cli
    from cwn_compare import gui
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))      # restored afterwards (the selftest sets its own)
    monkeypatch.setenv("APPDATA", str(tmp_path))
    monkeypatch.setattr(gui.App, "_startup_update_check", gui.App._startup_update_check)
    try:
        cli._selftest_app_window()
    except SystemExit as exc:
        pytest.fail(f"selftest failed: {capsys.readouterr().out} ({exc})")
    out = capsys.readouterr().out
    assert "App window OK: 3 tools built" in out
    assert not os.path.exists(os.environ["LOCALAPPDATA"])   # its temporary settings folder is gone
