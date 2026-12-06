"""Putting a new version of the app in place: by the updater, and by the single TrainPlanningTools.exe that moves a
copy from before 3.42.143 (one file) to the folder app.

The app is a folder holding TrainPlanningTools.exe, TrainPlanningTools-cli.exe (the same app for a Command Prompt)
and TrainPlanningTools-app (Python, the libraries, the app's own data, its licence and notices), with the README,
beside TrainPlanningTools-data (settings, saved work, the error log), which an update never touches. A release's
TrainPlanningTools-portable.zip holds them in a folder named 'Train Planning Tools'.

A new version is unpacked beside the app into TrainPlanningTools-update, then put in place by renaming: each part of
the version in use is renamed '<name>.old' and the new part takes its name. Windows allows this while the app runs
(its Python code is read from inside the exe, and nothing in the app folder is kept open), so it takes a moment, and
if any rename fails every one already made is undone, leaving the version in use as it was. The '.old' parts are
deleted when the new version starts.

Only the standard library is used here, so the small exe that moves an older copy can carry this module alone.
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
    """True when running as the packaged folder app (not from source, not the one-file mover)."""
    base = getattr(sys, "_MEIPASS", "")
    return bool(getattr(sys, "frozen", False) and base) and os.path.basename(os.path.normpath(base)) == APP_DIR


def app_root() -> Optional[str]:
    """The folder holding the app (TrainPlanningTools.exe and TrainPlanningTools-app); None from source."""
    return os.path.dirname(os.path.abspath(sys.executable)) if getattr(sys, "frozen", False) else None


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


def unpack(zip_path: str, dest: str, max_bytes: int = 0, max_entries: int = 0) -> str:
    """Unpack a release zip into the empty folder `dest` (an older one there is removed first) and check it holds
    the whole app. Returns dest. Raises InstallError (nothing left in dest) when the zip is not a whole, safe copy.
    The limits on its unpacked size and number of files are rstools.limits' UPDATE_MAX_BYTES and ZIP_MAX_ENTRIES
    (the updater passes the ones in use; the mover, which reads no settings, takes the defaults)."""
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
    except (OSError, zipfile.BadZipFile, RuntimeError, ValueError) as exc:
        remove(dest)
        if isinstance(exc, zipfile.BadZipFile):
            raise InstallError("The download is not a readable zip file, so it was not used.")
        raise InstallError(f"The new version could not be unpacked: {exc}")
    except InstallError:
        remove(dest)
        raise
    if not (os.path.isfile(os.path.join(dest, EXE)) and os.path.isdir(os.path.join(dest, APP_DIR))):
        remove(dest)
        raise InstallError("The download is not a whole copy of the app, so it was not used.")
    return dest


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
