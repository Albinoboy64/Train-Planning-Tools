"""The app's shortcut on the desktop (Settings > General > Add a desktop shortcut). No window code.

The desktop is where Windows says it is, so one IT or OneDrive has moved is found. Nothing is put there but on the
planner's press of the button, and a shortcut of the same name that opens something else is never written over."""
from __future__ import annotations

import ctypes
import os
from ctypes import wintypes as W
from typing import Optional, Tuple

from rstools import wincom

_IID_FILE = "{0000010b-0000-0000-C000-000000000046}"         # IPersistFile
_DESKTOP = "{B4BFCC3A-DB2C-424C-B029-7FE99A87C641}"          # FOLDERID_Desktop
NAME = "Train Planning Tools.lnk"
BUTTON = "Add a desktop shortcut"
TIP = "Put a shortcut to the app on your desktop. If you move the app's folder later, press this again."
DONE = "The shortcut is on your desktop."
ALREADY = "The shortcut is already on your desktop."
MOVED = "The shortcut on your desktop opened another copy of the app. It now opens this one."
ON_NETWORK = " It works while this PC can reach the network drive the app is on."
NO_APP = "There is no app to make a shortcut to: this copy is run from its source code."
NO_DESKTOP = "Windows did not say where your desktop is, so the shortcut was not added."
TAKEN = ("Your desktop has a shortcut called Train Planning Tools that opens something else, so it was left as it is. "
         "Rename or delete it, then press the button again.")
FAILED = ("The shortcut could not be added: Windows did not let the app write to your desktop. To add it yourself, "
          "right-click TrainPlanningTools.exe in its folder and choose Show more options > Send to > Desktop "
          "(create shortcut).")


def desktop_dir() -> str:
    """The user's desktop folder, where Windows keeps it now ('' when it cannot be found)."""
    from rstools import winapi
    try:
        out = ctypes.c_wchar_p()
        if winapi.dll("shell32").SHGetKnownFolderPath(ctypes.byref(wincom.guid(_DESKTOP)), 0, None,
                                                      ctypes.byref(out)) != 0:
            return ""
        path = out.value or ""
        winapi.dll("ole32").CoTaskMemFree(out)
        return path if os.path.isdir(path) else ""
    except (OSError, AttributeError):
        return ""


def target(link: str) -> str:
    """The file a shortcut opens ('' when it cannot be read)."""
    with wincom.apartment():
        shell = wincom.create(wincom.CLSID_LINK, wincom.IID_LINK)
        file = None
        try:
            file = wincom.query(shell, _IID_FILE)
            if wincom.method(file, 5, W.LPCWSTR, W.DWORD)(file, link, 0) != 0:                     # Load
                return ""
            buf = ctypes.create_unicode_buffer(1024)
            wincom.method(shell, 3, W.LPWSTR, ctypes.c_int, ctypes.c_void_p, W.DWORD)(shell, buf, 1024, None, 0)
            return buf.value                                                                        # GetPath
        finally:
            for obj in (file, shell):
                if obj is not None:
                    wincom.release(obj)


def _write(link: str, exe: str) -> None:
    with wincom.apartment():
        shell = wincom.create(wincom.CLSID_LINK, wincom.IID_LINK)
        file = None
        try:
            for index, text in ((20, exe), (9, os.path.dirname(exe)), (7, "Train Planning Tools")):
                if wincom.method(shell, index, W.LPCWSTR)(shell, text) < 0:     # SetPath, SetWorkingDirectory,
                    raise OSError("IShellLink")                                 # SetDescription (the tip)
            wincom.method(shell, 17, W.LPCWSTR, ctypes.c_int)(shell, exe, 0)                        # SetIconLocation
            file = wincom.query(shell, _IID_FILE)
            if wincom.method(file, 6, W.LPCWSTR, W.BOOL)(file, link, 1) != 0:                      # Save
                raise OSError("IPersistFile.Save")
        finally:
            for obj in (file, shell):
                if obj is not None:
                    wincom.release(obj)


def _same(a: str, b: str) -> bool:
    return os.path.normcase(os.path.normpath(a)) == os.path.normcase(os.path.normpath(b))


def add(exe: Optional[str] = None, folder: Optional[str] = None) -> Tuple[bool, str]:
    """Put a shortcut to `exe` (the running app) in `folder` (the desktop): whether it is there, and what to say."""
    from rstools import errorlog, updater
    from rstools.fsutil import is_network_path
    exe = exe or updater.running_exe()
    if not exe:
        return False, NO_APP
    folder = folder or desktop_dir()
    if not folder:
        return False, NO_DESKTOP
    link = os.path.join(folder, NAME)
    said = DONE
    try:
        if os.path.exists(link):
            now = target(link)
            if now and _same(now, exe):
                return True, ALREADY
            if now and os.path.basename(now).casefold() != os.path.basename(exe).casefold():
                return False, TAKEN
            said = MOVED if now else DONE
        _write(link, exe)
        if not os.path.isfile(link):
            raise OSError("the shortcut is not there after it was saved")
    except (OSError, AttributeError) as exc:
        errorlog.write(f"The desktop shortcut could not be added: {exc}")
        return False, FAILED
    return True, said + (ON_NETWORK if is_network_path(os.path.dirname(exe)) else "")
