"""Putting a new version of the app in place (the updater).

The app is a folder holding TrainPlanningTools.exe, TrainPlanningTools-cli.exe (the same app for a Command Prompt)
and TrainPlanningTools-app (Python, the libraries, the app's own data, its licence and notices), with the README,
beside TrainPlanningTools-data (settings, saved work, the error log), which an update never touches. A release's
TrainPlanningTools-portable.zip holds them in a folder named 'Train Planning Tools'.

A new version is unpacked beside the app into TrainPlanningTools-update, then put in place by renaming: each part of
the version in use is renamed '<name>.old' and the new part takes its name. Windows allows this while the app runs
(its Python code is read from inside the exe, and nothing in the app folder is kept open), so it takes a moment, and
if any rename fails every one already made is undone, leaving the version in use as it was. The '.old' parts are
deleted when the new version starts.

"""
from __future__ import annotations

import os
import shutil
import sys
import uuid
import zipfile
from typing import List, Optional, Tuple

EXE = "TrainPlanningTools.exe"
CLI = "TrainPlanningTools-cli.exe"          # the same app built for a Command Prompt (since 3.42.145)
APP_DIR = "TrainPlanningTools-app"          # PyInstaller's contents folder (contents_directory in the spec)
PARTS = (APP_DIR, CLI, EXE)                 # what makes up the app, in the order they are put in place
EXTRAS = ("README.md",)                     # shipped beside it, replaced too
# shipped beside the app by 3.42.143 and 3.42.144: the console exe took the .cmd's place, and the licence and notices
# are in TrainPlanningTools-app; removed by `clean` once the console exe is there
RETIRED = ("TrainPlanningTools-cli.cmd", "LICENSE.txt", "THIRD_PARTY_NOTICES.txt")
STAGING = "TrainPlanningTools-update"       # where a new version is unpacked before it is put in place
ZIP_FOLDER = "Train Planning Tools"         # the one folder at the top of the release zip


class InstallError(Exception):
    """A new version could not be unpacked or put in place (the message says why, in plain words)."""


def is_folder_app() -> bool:
    """True when running as the packaged folder app (not from source)."""
    base = getattr(sys, "_MEIPASS", "")
    return bool(getattr(sys, "frozen", False) and base) and os.path.basename(os.path.normpath(base)) == APP_DIR


def _member_path(name: str) -> Optional[str]:
    """The path inside the app folder for a zip member under 'Train Planning Tools/', or None for the top folder
    itself. Refuses a name that could land outside the folder it is unpacked to."""
    if "\\" in name or name.startswith("/") or ":" in name:
        raise InstallError("The download holds a file with an unsafe name, so it was not used.")
    head, _sep, rest = name.partition("/")
    if head != ZIP_FOLDER:
        raise InstallError("The download is not a copy of Train Planning Tools, so it was not used.")
    parts = [p for p in rest.split("/") if p]
    if any(p in (".", "..") for p in parts):
        raise InstallError("The download holds a file with an unsafe name, so it was not used.")
    return "/".join(parts) or None


def _to_disk(fh) -> None:
    """A file just unpacked put on the disk, not only in Windows' write cache, before the swap gives it the app's
    name: a power cut just after an update then cannot leave an empty or damaged exe or DLL in place (as
    fsutil.flush_to_disk; a drive that cannot do this is left to its own caching)."""
    fh.flush()
    try:
        os.fsync(fh.fileno())
    except OSError:
        pass


def unpack(zip_path: str, dest: str, max_bytes: int = 0, max_entries: int = 0) -> str:
    """Unpack a release zip into the empty folder `dest` (an older one there is removed first) and check it holds
    the whole app. Returns dest. Raises InstallError (nothing left in dest) when the zip is not a whole, safe copy.
    The limits on its unpacked size and number of files are rstools.limits' UPDATE_MAX_BYTES and ZIP_MAX_ENTRIES
    (the updater passes the ones in use; the defaults otherwise)."""
    from rstools.limits import DEFAULTS                  # (only json and os: nothing of the app's settings)
    max_bytes = max_bytes or DEFAULTS["UPDATE_MAX_BYTES"]
    max_entries = max_entries or DEFAULTS["ZIP_MAX_ENTRIES"]
    remove(dest)
    try:
        with zipfile.ZipFile(zip_path) as z:
            infos = z.infolist()
            if len(infos) > max_entries or sum(i.file_size for i in infos) > max_bytes:
                raise InstallError("The download unpacks to far more than the app, so it was not used.")
            os.makedirs(dest)
            for info in infos:
                rel = _member_path(info.filename)
                if rel is None:
                    continue
                target = os.path.join(dest, *rel.split("/"))
                if info.is_dir():
                    os.makedirs(target, exist_ok=True)
                    continue
                os.makedirs(os.path.dirname(target), exist_ok=True)
                with z.open(info) as src, open(target, "xb") as out:     # a new file: never over another
                    shutil.copyfileobj(src, out, 1024 * 1024)
                    _to_disk(out)
    except (OSError, zipfile.BadZipFile, RuntimeError, ValueError) as exc:
        remove(dest)
        if isinstance(exc, zipfile.BadZipFile):
            raise InstallError("The download is not a readable zip file, so it was not used.")
        raise InstallError(f"The new version could not be unpacked: {exc}")
    except InstallError:
        remove(dest)
        raise
    if not (os.path.isfile(os.path.join(dest, EXE)) and os.path.isfile(os.path.join(dest, CLI))
            and os.path.isdir(os.path.join(dest, APP_DIR))):
        remove(dest)
        raise InstallError("The download is not a whole copy of the app, so it was not used.")
    return dest


def others_running(root: str) -> int:
    """How many other copies of the app (either exe) run from the folder `root`, this process left out. Their files
    are in use, so swapping the folder would leave them running an old copy that moved under them (and the CLI
    started by a script would be put in place half-way). 0 where it cannot be told (not Windows)."""
    if not sys.platform.startswith("win"):
        return 0
    import ctypes
    from ctypes import wintypes

    class Entry(ctypes.Structure):
        _fields_ = [("dwSize", wintypes.DWORD), ("cntUsage", wintypes.DWORD), ("th32ProcessID", wintypes.DWORD),
                    ("th32DefaultHeapID", ctypes.c_size_t), ("th32ModuleID", wintypes.DWORD),
                    ("cntThreads", wintypes.DWORD), ("th32ParentProcessID", wintypes.DWORD),
                    ("pcPriClassBase", ctypes.c_long), ("dwFlags", wintypes.DWORD),
                    ("szExeFile", wintypes.WCHAR * 260)]

    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
    k32.CreateToolhelp32Snapshot.argtypes = [wintypes.DWORD, wintypes.DWORD]
    k32.Process32FirstW.argtypes = k32.Process32NextW.argtypes = [wintypes.HANDLE, ctypes.POINTER(Entry)]
    k32.OpenProcess.restype = wintypes.HANDLE
    k32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    k32.QueryFullProcessImageNameW.argtypes = [wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR,
                                               ctypes.POINTER(wintypes.DWORD)]
    k32.CloseHandle.argtypes = [wintypes.HANDLE]
    names = {EXE.lower(), CLI.lower()}
    want = {os.path.normcase(os.path.abspath(os.path.join(root, n))) for n in (EXE, CLI)}
    snap = k32.CreateToolhelp32Snapshot(0x2, 0)                 # TH32CS_SNAPPROCESS
    if not snap or snap == wintypes.HANDLE(-1).value:
        return 0
    count, me = 0, os.getpid()
    try:
        entry = Entry()
        entry.dwSize = ctypes.sizeof(Entry)
        ok = k32.Process32FirstW(snap, ctypes.byref(entry))
        while ok:
            # (this process's own helpers, started from the same exe, are not other copies)
            if me not in (entry.th32ProcessID, entry.th32ParentProcessID) and entry.szExeFile.lower() in names:
                proc = k32.OpenProcess(0x1000, False, entry.th32ProcessID)   # PROCESS_QUERY_LIMITED_INFORMATION
                if proc:
                    try:
                        buf = ctypes.create_unicode_buffer(32768)
                        size = wintypes.DWORD(len(buf))
                        if k32.QueryFullProcessImageNameW(proc, 0, buf, ctypes.byref(size)) and (
                                os.path.normcase(os.path.abspath(buf.value)) in want):
                            count += 1
                    finally:
                        k32.CloseHandle(proc)
            ok = k32.Process32NextW(snap, ctypes.byref(entry))
    finally:
        k32.CloseHandle(snap)
    return count


def remove(path: str) -> bool:
    """Delete a file or folder if it is there; True when it is gone."""
    try:
        if os.path.isdir(path) and not os.path.islink(path):
            shutil.rmtree(path)
        elif os.path.lexists(path):
            os.remove(path)
    except OSError:
        return False
    return not os.path.lexists(path)


def _clear(old: str):
    """Make room for '<part>.old': delete an earlier one, or rename it aside when it is still in use (an older
    copy that has not quite closed); `clean` deletes it later."""
    if not os.path.lexists(old) or remove(old):
        return
    os.rename(old, f"{old}-{uuid.uuid4().hex[:8]}")


def swap(staging: str, root: str) -> List[str]:
    """Put the unpacked version in `staging` in place in `root` by renaming (see the module notes). Returns the
    parts put in place. On failure every rename already made is undone and the OSError raised."""
    done: List[Tuple[str, str]] = []                # (renamed to, renamed from), to undo in reverse
    placed: List[str] = []
    try:
        for part in PARTS + EXTRAS:
            new = os.path.join(staging, part)
            if not os.path.lexists(new):
                continue
            cur = os.path.join(root, part)
            if os.path.lexists(cur):
                old = cur + ".old"
                _clear(old)
                os.rename(cur, old)
                done.append((old, cur))
            os.rename(new, cur)
            done.append((cur, new))
            placed.append(part)
    except OSError:
        for now, before in reversed(done):
            try:
                os.rename(now, before)
            except OSError:
                pass
        raise
    remove(staging)
    return placed


def clean(root: str, stale_after: float = 3600):
    """Delete what an update leaves behind: the parts of the version replaced ('<part>.old', and any renamed aside),
    the one-file exe an older version kept as 'TrainPlanningTools.exe.new' / '.old', and an unpacked update never put
    in place (the app closed after 'Cancel') once it is `stale_after` seconds old: a second copy of the app that has
    just unpacked one keeps it. Anything still in use is left for the next start."""
    import time
    try:
        names = os.listdir(root)
    except OSError:
        return
    for name in names:
        base, _dot, tail = name.rpartition(".old")
        if base in PARTS + EXTRAS + RETIRED and (not tail or tail.startswith("-")):
            remove(os.path.join(root, name))
        elif name == EXE + ".new" or (name in RETIRED and CLI in names):
            remove(os.path.join(root, name))
    staging = os.path.join(root, STAGING)
    try:
        if os.path.isdir(staging) and time.time() - os.path.getmtime(staging) > stale_after:
            remove(staging)
    except OSError:
        pass
