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
