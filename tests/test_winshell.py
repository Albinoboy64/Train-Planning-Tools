"""Recent outputs (the menu and its list), the taskbar preview's Stop button and Windows' notifications
(rstools.winshell), and the taskbar button's jump list (rstools.jumplist)."""
from __future__ import annotations

import os
import queue
import sys

import pytest

from rstools import recent_outputs, winshell


def test_recent_outputs_put_the_newest_first_once_each_and_keep_twelve(tmp_path):
    a, b = str(tmp_path / "a.xlsx"), str(tmp_path / "b.xlsx")
    saved = recent_outputs.add([a], [])
    saved = recent_outputs.add([b, a.upper()], saved)            # the same file in other letters: once
    assert saved == [b, os.path.abspath(a.upper())] or saved == [b, a]
    many = recent_outputs.add([str(tmp_path / f"{i}.xlsx") for i in range(20)], saved)
    assert many[:recent_outputs.PER_RUN] == [str(tmp_path / f"{i}.xlsx") for i in range(recent_outputs.PER_RUN)]
    assert many[recent_outputs.PER_RUN:] == saved                 # a big run leaves the earlier outputs listed
    for n in range(3):
        many = recent_outputs.add([str(tmp_path / f"run{n}-{i}.xlsx") for i in range(5)], many)
    assert len(many) == recent_outputs.KEEP and many[0].endswith("run2-0.xlsx")


def test_two_outputs_of_one_name_show_their_folders_and_a_missing_one_is_marked(tmp_path):
    (tmp_path / "x").mkdir()
    (tmp_path / "y").mkdir()
    p1, p2 = str(tmp_path / "x" / "Pack.xlsx"), str(tmp_path / "y" / "Pack.xlsx")
    open(p1, "w").close()
    rows = recent_outputs.entries([p1, p2, str(tmp_path / "Book.docx")])
    assert [r[0] for r in rows] == ["Pack.xlsx (x)", "Pack.xlsx (y)", "Book.docx"]
    assert [r[2] for r in rows] == [True, False, False]


def test_the_recent_outputs_menu_lists_opens_and_clears(app, tmp_path, monkeypatch):
    from cwn_compare import gui_shell
    opened, jump = [], []
    monkeypatch.setattr(gui_shell, "_open_path", lambda p, parent=None: opened.append(p))
    monkeypatch.setattr("rstools.jumplist.update", lambda paths, app_id=None: jump.append(list(paths)) or True)
    there = tmp_path / "Stats pack.xlsx"
    there.write_text("x")
    app.open_var.set(False)
    app.open_outputs([str(tmp_path / "gone.pdf")])               # a run's outputs are remembered
    app.open_outputs([str(there)])
    app.update()
    assert app.opts.recent_outputs[:2] == [str(there), str(tmp_path / "gone.pdf")]
    assert jump and jump[-1][0] == str(there)                    # and the jump list follows
    app._fill_outputs_menu()
    m = app.outputs_menu
    labels = [m.entrycget(i, "label") for i in range(m.index("end") + 1) if m.type(i) == "command"]
    assert labels[:2] == ["Stats pack.xlsx", "gone.pdf (moved or deleted)"]
    assert m.entrycget(1, "state") == "disabled"
    m.invoke(0)
    assert opened == [str(there)]
    m.invoke(labels.index("Clear list") + 1)                     # (+1: the separator)
    assert app.opts.recent_outputs == [] and jump[-1] == []
    app._fill_outputs_menu()
    assert m.entrycget(0, "label") == "No outputs yet"
    app.open_outputs([str(there)], force=True)                   # an Open button: not a new output
    assert app.opts.recent_outputs == []


def test_the_taskbar_preview_stop_button_and_notification_messages(monkeypatch):
    """The window procedure's part: the Stop button's click becomes 'stop' for the window (no Tk call inside it); a
    click on the notification brings the window to the front; anything else is passed on."""
    events: list = []
    shown: list = []

    class U:
        def IsIconic(self, h):
            return True

        def ShowWindow(self, h, how):
            shown.append(("show", how))

        def SetForegroundWindow(self, h):
            shown.append(("front", h))
    monkeypatch.setitem(winshell._state, "dll", (U(), None, None))
    click = (0x1800 << 16) | winshell.STOP_ID
    assert winshell._handle(5, 0x0111, click, 0, 0xC123, events.append) == 0 and events == ["stop"]
    assert winshell._handle(5, 0x0111, (0x1800 << 16) | 9, 0, 0xC123, events.append) is None    # not our button
    assert winshell._handle(5, 0x0111, 1, 0, 0xC123, events.append) is None                      # a menu's command
    assert winshell._handle(5, winshell._TRAY_MSG, 0, 0x0405, 0xC123, events.append) == 0    # (event in lParam)
    assert shown == [("show", 9), ("front", 5)]
    assert winshell._handle(5, 0x000F, 0, 0, 0xC123, events.append) is None                      # WM_PAINT
    assert events == ["stop"]


def test_the_stop_button_stops_the_run_the_button_shows(app):
    """The taskbar button shows a tool's run (Stats Pack here), not a Live View refresh going at the same time: Stop
    stops that run only. A refresh on its own is stopped when nothing else runs."""
    import queue as q
    app._shell_q = q.Queue()
    stopped = []
    tabs = {"stats": app.stats_tab, "live": app.live_tab}
    for name, tab in tabs.items():
        tab.running = True
        tab.stop_run = (lambda n: lambda: stopped.append(n))(name)
    try:
        app._shell_q.put("stop")
        app._shell_events()
        assert stopped == ["stats"]
        app.stats_tab.running = False
        app._shell_q.put("stop")
        app._shell_events()
        assert stopped == ["stats", "live"]
    finally:
        for tab in tabs.values():
            tab.running = False
            del tab.stop_run


def test_a_windows_notification_takes_the_place_of_the_corner_notice(tk_root, monkeypatch):
    import tkinter as tk
    from rstools import notify
    monkeypatch.setattr(notify, "app_in_front", lambda root: False)
    monkeypatch.setattr(notify, "flash_taskbar", lambda root: None)
    sent = []
    monkeypatch.setattr(winshell, "notify", lambda title, text, ok=True: sent.append((title, ok)) or True)
    before = len([w for w in tk_root.winfo_children() if isinstance(w, tk.Toplevel)])
    notify.notify(tk_root, "Stats Pack finished", "Saved.", True)
    assert sent == [("Stats Pack finished", True)]
    assert len([w for w in tk_root.winfo_children() if isinstance(w, tk.Toplevel)]) == before
    monkeypatch.setattr(winshell, "notify", lambda title, text, ok=True: False)       # Windows cannot show one
    notify.notify(tk_root, "Stats Pack finished", "Saved.", True)
    corner = [w for w in tk_root.winfo_children() if isinstance(w, tk.Toplevel)]
    assert len(corner) == before + 1
    for w in corner:
        w.destroy()


def test_nothing_is_done_before_the_window_has_joined_the_shell():
    winshell._state.pop("hwnd", None)
    assert winshell.notify("x", "y") is False
    winshell.thumb_stop(True)                                   # no error, nothing kept
    assert "thumb_wanted" not in winshell._state


def test_the_jump_list_is_written_and_removed(tmp_path):
    """The real jump list, under an app ID of its own (not the app's own list, nor Python's)."""
    from rstools import jumplist
    if not sys.platform.startswith("win"):
        pytest.skip("Windows jump lists")
    out = tmp_path / "Stats pack for May 26.xlsx"
    out.write_text("x")
    app_id = "TrainPlanningTools.TestJumpList"
    # Windows keeps jump lists in the user's Recent folder, found through %USERPROFILE% (or APPDATA): the tests' own
    # (temporary folders) have none, and the list could not be saved there ('path not found')
    folders = [os.path.join(os.environ["USERPROFILE"], "AppData", "Roaming", "Microsoft", "Windows", "Recent",
                            "CustomDestinations"),
               os.path.join(os.environ["APPDATA"], "Microsoft", "Windows", "Recent", "CustomDestinations")]
    for folder in folders:
        os.makedirs(folder, exist_ok=True)
    if not jumplist.update([str(out), str(tmp_path / "gone.xlsx")], app_id=app_id):
        pytest.skip("this Windows session keeps no jump lists")
    try:
        files = [os.path.join(f, n) for f in folders for n in os.listdir(f)]
        def holds(p, path):
            with open(p, "rb") as fh:
                return str(path).encode("utf-16-le") in fh.read()
        held = [p for p in files if holds(p, out)]
        assert held                                              # the output is in it
        assert not any(holds(p, tmp_path / "gone.xlsx") for p in held)      # (one no longer there is left out)
    finally:
        assert jumplist.update([], app_id=app_id)


def test_after_explorer_restarts_the_next_notification_adds_its_icon_again(monkeypatch):
    """'TaskbarCreated' (Explorer started again) means the notification-area icon is gone: without adding it again,
    every notification failed and the corner notice showed for the rest of the session."""
    monkeypatch.setattr(winshell, "_state", {"hwnd": 7, "tray": True, "restarted": 0xC0DE})
    assert winshell._handle(7, 0xC0DE, 0, 0, 0xC123, lambda e: None) is None      # passed on to Tk as well
    assert winshell._state["tray"] is False


def test_the_window_procedure_lets_a_closed_window_go(monkeypatch):
    """After WM_NCDESTROY the module forgets the window (a new one can join), keeping its procedure alive."""
    monkeypatch.setattr(winshell, "_state", dict(winshell._state))         # (the app's own window keeps its state)
    winshell._state.update(hwnd=7, old=1, proc=object(), thumb_added=True, thumb_wanted=True, tray=True)
    proc = winshell._state["proc"]
    winshell._forget(proc)
    assert not any(k in winshell._state for k in ("hwnd", "old", "proc", "thumb_added", "thumb_wanted", "tray"))
    assert proc in winshell._state["kept"]
    _ = queue                                                    # (used by the app's own queue, above)


def test_a_shortcut_is_made_while_the_window_stays_usable(app, monkeypatch):
    """PowerShell takes about a second to start: the shortcut is made by a helper thread, the window answering
    meanwhile, and a second click while it is made does nothing."""
    import threading
    import time
    from rstools import settings_dialog
    said = []
    monkeypatch.setattr(settings_dialog.messagebox, "showinfo", lambda title, text, **k: said.append(text))
    release = threading.Event()
    made = []

    def slow(where):
        made.append(where)
        release.wait(5)
        return "C:\\links\\Train Planning Tools.lnk"
    win = app.open_settings("General")
    try:
        page = win.pages["General"]
        page._shortcut("desktop", make=slow)
        page._shortcut("desktop", make=slow)                  # (already being made)
        app.update()                                           # the window answers: the thread holds nothing
        assert said == []
        release.set()
        end = time.monotonic() + 5
        while not said and time.monotonic() < end:
            app.update()
            time.sleep(0.02)
        assert made == ["desktop"] and said and "desktop" in said[0]
    finally:
        release.set()
        win.close()
