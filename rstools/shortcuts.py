"""Shortcuts to the app on the Start menu and the desktop (Settings > General > Add to Start menu / Add to desktop).

The app is a folder (since 3.42.143), so a shortcut is the easy way to open it: on the Start menu it can be found by
typing its name. A shortcut (.lnk) is made by Windows' own shortcut object (WScript.Shell), asked through PowerShell,
which every Windows 10 and 11 PC has, so no library is needed. The paths go to PowerShell in environment variables,
never in the command text. Made for the packaged app only (from source there is no exe to point to). A shortcut made
again replaces the app's own one of the same name, so it points to wherever the app is now; the updater refreshes its
icon after an update (rstools.updater.refresh_icons looks for shortcuts named after the app)."""
from __future__ import annotations

import os
import subprocess
from typing import Callable, Optional

NAME = "Train Planning Tools.lnk"
PLACES = {"start": "Programs", "desktop": "Desktop"}        # [Environment]::GetFolderPath's names for them
_SCRIPT = ("$ErrorActionPreference = 'Stop'; "
           "[Console]::OutputEncoding = [Text.Encoding]::UTF8; "       # a folder named with an accent comes back whole
           "$dir = if ($env:TPT_SHORTCUT_DIR) { $env:TPT_SHORTCUT_DIR } "
           "else { [Environment]::GetFolderPath($env:TPT_SHORTCUT_PLACE) }; "
           f"$lnk = Join-Path $dir '{NAME}'; "
           "$s = (New-Object -ComObject WScript.Shell).CreateShortcut($lnk); "
           "$s.TargetPath = $env:TPT_SHORTCUT_TARGET; "
           "$s.WorkingDirectory = Split-Path -Parent $env:TPT_SHORTCUT_TARGET; "
           "$s.IconLocation = $env:TPT_SHORTCUT_TARGET + ',0'; "
           "$s.Description = 'Train Planning Tools'; "
           "$s.Save(); "
           "[Console]::Out.Write($lnk)")


class ShortcutError(Exception):
    """The shortcut could not be made (the message says why, in plain words)."""


def app_exe() -> Optional[str]:
    """The packaged app's TrainPlanningTools.exe (not the console exe), or None when running from source."""
    from rstools import install
    root = install.app_root()
    if not root or not install.is_folder_app():
        return None
    exe = os.path.join(root, install.EXE)
    return exe if os.path.isfile(exe) else None


def make(where: str, exe: Optional[str] = None, run: Callable = subprocess.run, folder: str = "") -> str:
    """Make (or replace) the app's shortcut on the Start menu ('start') or the desktop ('desktop'); its path.
    `folder` puts it in another folder instead (for the tests)."""
    if where not in PLACES:
        raise ValueError(where)
    exe = exe or app_exe()
    if not exe:
        raise ShortcutError("Shortcuts can only be made from TrainPlanningTools.exe, not when the app is run from "
                            "its source code.")
    powershell = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32", "WindowsPowerShell", "v1.0",
                              "powershell.exe")
    env = dict(os.environ, TPT_SHORTCUT_PLACE=PLACES[where], TPT_SHORTCUT_TARGET=exe, TPT_SHORTCUT_DIR=folder)
    try:
        done = run([powershell, "-NoProfile", "-NonInteractive", "-Command", _SCRIPT], env=env, capture_output=True,
                   encoding="utf-8", errors="replace", timeout=60,
                   creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except (OSError, subprocess.SubprocessError) as exc:
        raise ShortcutError(f"Windows could not make the shortcut ({exc}).")
    path = (done.stdout or "").strip()
    if done.returncode != 0 or not path:
        reason = (done.stderr or "").strip().splitlines()
        raise ShortcutError("Windows could not make the shortcut" + (f" ({reason[0]})" if reason else "") + ".")
    return path
