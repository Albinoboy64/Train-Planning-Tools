"""Safe file writing: a file is replaced only once its new version is complete, so a crash, power cut or
full disk part-way through never leaves a damaged output or settings file behind."""
from __future__ import annotations

import errno
import json
import os
import re
from contextlib import contextmanager
from typing import Sequence


EXCEL_MAX_PATH = 218         # Excel cannot open a file whose full path is longer than this
MIN_STEM = 30                # names are never cut shorter than this (a deeper folder gets a warning instead)


def long_path(path: str) -> str:
    """The path in Windows' extended form ('\\\\?\\C:\\...') when it is long, so it can be written even
    beyond Windows' usual 260-character limit (deep OneDrive / SharePoint folders). Unchanged elsewhere."""
    if os.name != "nt":
        return path
    full = os.path.abspath(path)
    if len(full) < 240 or full.startswith("\\\\?\\"):
        return path
    if full.startswith("\\\\"):                                # \\server\share\... -> \\?\UNC\server\share\...
        return "\\\\?\\UNC\\" + full[2:]
    return "\\\\?\\" + full


def downloads_dir() -> str:
    """The user's Downloads folder - where Windows really keeps it, even when IT has moved it - or ~/Downloads,
    or the home folder."""
    if os.name == "nt":
        try:
            import ctypes
            from ctypes import wintypes
            import uuid

            from rstools import winapi

            class GUID(ctypes.Structure):
                _fields_ = [("Data1", wintypes.DWORD), ("Data2", wintypes.WORD), ("Data3", wintypes.WORD),
                            ("Data4", ctypes.c_ubyte * 8)]
            u = uuid.UUID("374DE290-123F-4565-9164-39C4925E467B")       # FOLDERID_Downloads
            g = GUID(u.time_low, u.time_mid, u.time_hi_version, (ctypes.c_ubyte * 8)(*u.bytes[8:]))
            out = ctypes.c_wchar_p()
            if winapi.dll("shell32").SHGetKnownFolderPath(ctypes.byref(g), 0, None, ctypes.byref(out)) == 0:
                path = out.value
                winapi.dll("ole32").CoTaskMemFree(out)
                if path and os.path.isdir(path) and not is_network_path(path):
                    return path
        except Exception:
            pass
    home = os.path.expanduser("~")
    for folder in (os.path.join(home, "Downloads"), home):     # a home folder redirected to a share is not used
        if os.path.isdir(folder) and not is_network_path(folder):
            return folder
    local = os.environ.get("LOCALAPPDATA", "")
    if local and os.path.isdir(local) and not is_network_path(local):
        return local
    import tempfile
    return tempfile.gettempdir()


def is_network_path(path: str) -> bool:
    """A folder on a network or shared drive: a \\\\server\\share path (also written \\\\?\\UNC\\...), a drive
    letter mapped to one (also written \\\\?\\Z:\\...), or a folder that is a link (junction) to one of those."""
    if not path:
        return False
    full = path.strip().strip('"')
    if os.name != "nt":
        return _is_unc(full)
    import ntpath
    full = ntpath.abspath(full)
    for p in dict.fromkeys((full, _real(full))):
        if _is_unc(p):
            return True
        local = p.removeprefix("\\\\?\\")
        if len(local) >= 2 and local[1] == ":" and _drive_is_remote(local[:2]):
            return True
    return False


_ASKED: dict = {}                       # path -> [the last answer (None: none yet), when, whether being asked now]
GONE_AGAIN = 30.0                       # seconds before a network file that was not there is looked for again


def there(path: str, wait: float = 0.7) -> bool:
    """os.path.isfile for the window's own thread: a file on a network drive is looked for in a helper thread,
    `wait` seconds at most, as a server that has gone holds the asker for 20 seconds or more. No answer in time
    counts as not there (waiting_for says so)."""
    import threading
    import time
    if os.name != "nt" or not path.strip():
        return os.path.isfile(path)
    import ntpath
    full = ntpath.abspath(path)                       # (its letters alone: following a link would ask the server)
    if not (_is_unc(full) or full[1:2] == ":" and _drive_is_remote(full[:2])):
        return os.path.isfile(path)
    said = _ASKED.setdefault(full, [None, 0.0, False])
    if said[2] or said[0] is False and time.monotonic() - said[1] < GONE_AGAIN:
        return bool(said[0])
    said[2] = True
    done = threading.Event()

    def ask() -> None:
        got = os.path.isfile(full)
        said[:] = [got, time.monotonic(), False]
        done.set()
    threading.Thread(target=ask, name="tpt-there", daemon=True).start()
    return bool(said[0]) if done.wait(wait) else False


def look_again(path: str) -> None:
    """The file was chosen (or typed, or dropped) just now: there() looks for it at once, not GONE_AGAIN seconds after
    it was last found missing."""
    if os.name != "nt" or not path.strip():
        return
    import ntpath
    full = ntpath.abspath(path)
    said = _ASKED.get(full)
    if said is not None and said[0] is False and not said[2]:
        _ASKED.pop(full, None)


def waiting_for(path: str) -> bool:
    """Whether there() is still waiting for a network drive to answer about this file."""
    if os.name != "nt" or not path.strip():
        return False
    import ntpath
    return bool(_ASKED.get(ntpath.abspath(path), (None, 0.0, False))[2])


def _is_unc(p: str) -> bool:
    if p.startswith("//"):
        return True
    return p.startswith("\\\\") and (not p.startswith("\\\\?\\") or p[4:].upper().startswith("UNC\\"))


def _real(path: str) -> str:
    """Where a path really leads (a junction or link followed), or the path itself if that cannot be told."""
    try:
        return os.path.realpath(path)
    except (OSError, ValueError):
        return path


def _drive_is_remote(drive: str) -> bool:
    try:
        from rstools import winapi
        return winapi.dll("kernel32").GetDriveTypeW(drive + "\\") == 4      # DRIVE_REMOTE
    except Exception:
        return False


NETWORK_REFUSED = ("Outputs are saved on this PC only, not on a network or shared drive. Choose a local folder, "
                   "or leave the box empty to save to your Downloads folder.")


def output_folder(chosen: str = "") -> str:
    """Where an output is saved: the folder chosen if it is on this PC and exists, else Downloads."""
    chosen = (chosen or "").strip().strip('"')
    if chosen and os.path.isdir(chosen) and not is_network_path(chosen):
        return chosen
    return downloads_dir()


def check_output_folder(folder: str, blank: str = "Downloads") -> "tuple[str, str]":
    """(what to do, message) before a run, for the output folder typed in (UI audit C16): ('ok', '') when it is blank
    (Downloads) or exists; ('refuse', message) for a network folder or one that is not a full path (outputs stay on
    this PC); ('ask', question) for a folder on this PC that is not there yet: make it with make_output_folder() if
    the answer is yes. Every window asks the same. `blank`: what the box left empty means (no_folder)."""
    folder = folder.strip().strip('"')
    if not folder or os.path.isdir(folder):
        return "ok", ""
    if os.path.isfile(folder):
        return "refuse", (f"The output folder is a file, not a folder:\n{folder}\n\nChoose a folder, or leave the box "
                          "empty for Downloads.")
    if is_network_path(folder) or not os.path.isabs(folder):
        return "refuse", no_folder(folder, blank)
    return "ask", f"The folder {folder} could not be found.\n\nCreate it?"


def make_output_folder(folder: str, blank: str = "Downloads") -> str:
    """Make the output folder: '' when it is there, else the message to show."""
    folder = folder.strip().strip('"')
    try:
        os.makedirs(folder, exist_ok=True)
    except OSError as exc:
        return (f"The folder could not be made:\n{folder}\n\n{_why_no_folder(exc)}Choose another folder, or leave the "
                f"box empty for {blank}.")
    return ""


def _why_no_folder(exc: OSError) -> str:
    """Why Windows refused to make a folder, in plain words ('' when it is not one of the usual reasons)."""
    if getattr(exc, "winerror", None) == 123:               # (a name with a character that is not allowed)
        return "Its name has a character that Windows does not allow in one. "
    if isinstance(exc, PermissionError):
        return "Windows does not let you make a folder there. "
    if isinstance(exc, (FileExistsError, NotADirectoryError)):
        return "Part of the path is a file, not a folder. "
    if isinstance(exc, FileNotFoundError):
        return "The drive or folder it goes in could not be found. "
    return ""


def no_file(path: str) -> str:
    """What is said of a path chosen in a file box that is not a file there: a folder is said to be one."""
    if os.path.isdir(path):
        return f"This is a folder, not a file:\n{path}\nChoose the file inside it."
    return (f"{os.path.basename(path) or 'The file'} could not be found. Check it has not been moved or renamed, then "
            f"choose it again.\n{path}")


DATES_WRONG_WAY = "The dates are the wrong way round: put the earlier date first."
RUNNING_WRONG_WAY = "The running dates are the wrong way round: put the earlier date first."      # (of two sets)


def no_folder(folder: str, blank: str = "Downloads") -> str:
    """What is said of a folder typed or kept that is not there; `blank`: what the box left empty means."""
    return f"The folder {folder} could not be found. Choose another, or leave the box empty for {blank}."


def open_elsewhere(path: str) -> str:
    """What is said of a workbook Windows will not open."""
    return f"{os.path.basename(path)} could not be opened: it may be open in Excel. Close it and try again."


def damaged(path: str) -> str:
    """What is said of a workbook that cannot be read."""
    return (f"{os.path.basename(path)} could not be read: it may be damaged. Open it in Excel, save it and try "
            "again.")


def temp_path(path: str) -> str:
    """A short temporary name in the same folder (a long '<name>.tmp' could pass the path limit). It begins with the
    process that made it, so those of a helper process that was ended can be found (remove_temps_of)."""
    import secrets
    return os.path.join(os.path.dirname(os.path.abspath(path)),
                        f"~tpt{os.getpid() & 0xffffff:06x}{secrets.token_hex(3)}.tmp")


_TEMP_NAME = re.compile(r"~tpt[0-9a-f]{12}\.tmp", re.IGNORECASE)     # exactly what temp_path makes


def remove_temps_of(folder: str, pids: Sequence[int]) -> None:
    """Delete the temporary files (`temp_path`) in `folder` that these processes of ours, now ended, left there."""
    marks = {f"{pid & 0xffffff:06x}" for pid in pids}
    try:
        names = os.listdir(folder)
    except OSError:
        return
    for name in names:
        if _TEMP_NAME.fullmatch(name) and name[4:10].lower() in marks:
            try:
                os.remove(os.path.join(folder, name))
            except OSError:
                pass


def remove_stale_temps(*folders: str, older_than: float = 86400) -> None:
    """Delete this app's own temporary files (`temp_path`) older than a day, left in an output folder when the
    app was closed or stopped mid-save. Only names `temp_path` makes are touched, and only on this PC."""
    import time
    for folder in dict.fromkeys(f for f in folders if f):
        try:
            if is_network_path(folder) or not os.path.isdir(folder):
                continue
            names = os.listdir(folder)
        except OSError:
            continue
        for name in names:
            if not _TEMP_NAME.fullmatch(name):
                continue
            path = os.path.join(folder, name)
            try:
                if os.path.isfile(path) and time.time() - os.path.getmtime(path) > older_than:
                    os.remove(path)
            except OSError:
                pass


# the working folders the app makes in Windows' temporary folder, as tempfile.mkdtemp names them (rstools.checkpc,
# cwn_compare.periods, rstools.stpmacro, rstools.livefeed.sharing). Not tpt_icons_: another copy of the app, open for
# days, may still be drawing from its own
_WORK_FOLDER = re.compile(r"(?:tpt-pc-check-(?:data-)?|tpt-periods-|tpt-macro-|tpt-learned-)[a-z0-9_]{8}")


def remove_stale_folders(folder: str = "", older_than: float = 86400) -> None:
    """Delete the app's own working folders over a day old in Windows' temporary folder (`folder`: another, for a
    test), left when the app or its helper process was ended before it could. Only names the app makes are touched,
    never a link to another folder."""
    import shutil
    import tempfile
    import time
    folder = folder or tempfile.gettempdir()
    try:
        names = [] if is_network_path(folder) else os.listdir(folder)
    except OSError:
        return
    for name in names:
        path = os.path.join(folder, name)
        try:
            if _WORK_FOLDER.fullmatch(name) and os.path.isdir(path) and not os.path.islink(path) \
                    and not os.path.isjunction(path) and time.time() - os.path.getmtime(path) > older_than:
                shutil.rmtree(path, ignore_errors=True)
        except OSError:
            pass


_BAD_NAME = None


def safe_stem(stem: str) -> str:
    """A file name only: characters Windows does not allow (including the folder separators, so a typed
    name such as '..\\x' cannot save outside the chosen folder) become '-'; trailing dots and spaces go."""
    import re
    global _BAD_NAME
    _BAD_NAME = _BAD_NAME or re.compile(r'[<>:"/\\|?*\x00-\x1f]')
    stem = _BAD_NAME.sub("-", stem).strip().rstrip(". ")
    if stem.upper().split(".")[0] in ("CON", "PRN", "AUX", "NUL", *(f"COM{i}" for i in range(1, 10)),
                                      *(f"LPT{i}" for i in range(1, 10))):
        stem = "_" + stem                     # names Windows reserves for devices
    return stem.strip(".") or "output"


def fit_stem(folder: str, stem: str, tails=(".xlsx",), reserve: int = 5) -> str:
    """`stem` shortened (at a word break where possible) so that folder + stem + each tail stays within
    the length Excel can open, keeping `reserve` characters for a ' (2)' ... ' (99)' added to make it unique."""
    stem = safe_stem(stem)
    room = EXCEL_MAX_PATH - len(os.path.abspath(folder or ".")) - 1 - max(len(t) for t in tails) - reserve
    if len(stem) <= room:
        return stem
    if room < MIN_STEM:              # the folder itself is too deep: keep the full name (see excel_warning)
        return stem
    from rstools import formats
    from rstools.naming import cut_words
    short = cut_words(stem, room)    # at a word break, with no dangling 'vs' or part of a list
    formats.say(f"Note: the output name was shortened to {short}, as the folder's path is long and Excel cannot open a "
                f"file whose full path is over {EXCEL_MAX_PATH} characters.")
    return short


def unique_stem(folder: str, stem: str, tails=(".xlsx",), taken=()) -> str:
    """A name (shortened to fit, see fit_stem) for which none of folder/name+tail exists yet: existing
    outputs are never overwritten - ' (2)', ' (3)'... is added instead. `taken`: names already handed out to
    outputs not written yet (several made at once), compared ignoring case as Windows does."""
    stem = fit_stem(folder, stem, tails)
    used = {t.casefold() for t in taken}
    n = 1
    while True:
        name = stem if n == 1 else f"{stem} ({n})"
        if name.casefold() not in used and \
                not any(os.path.exists(long_path(os.path.join(folder, name + t))) for t in tails):
            return name
        n += 1


def too_long(path: str) -> bool:
    """True when Excel will not be able to open the file (the folder alone is too deep)."""
    return len(os.path.abspath(path)) > EXCEL_MAX_PATH


def excel_warning(paths) -> str:
    """A warning to show when outputs were saved where Excel cannot open them ('' if all is well)."""
    long = [p for p in paths if p and p.lower().endswith((".xlsx", ".xlsm", ".docx")) and too_long(p)]
    if not long:
        return ""
    folder = os.path.dirname(os.path.abspath(long[0]))
    return (f"The output was saved, but the folder path is {len(folder)} characters long, so Excel or Word may not "
            f"open it (they cannot open files whose full path is over {EXCEL_MAX_PATH} characters). Choose a "
            "shorter 'Save to folder' (e.g. Documents or the desktop), or move the file to a shorter folder.")


def flush_to_disk(path: str) -> None:
    """Make sure a finished file's contents are on the disk, not only in Windows' write cache, before it is moved
    into place: a power cut or crash just after a save then cannot leave an output that is empty or damaged under
    its final name. A drive that cannot do this (some network shares) is left to its own caching."""
    try:
        with open(path, "rb+") as fh:
            os.fsync(fh.fileno())
    except OSError:
        pass


def move_new(tmp: str, final: str):
    """Move a finished temporary file to `final` only if nothing is there yet (an output is never written over,
    even when another run took the same name after unique_stem chose it): FileExistsError instead. A run stopped
    meanwhile ends here, saving nothing (rstools.cancel)."""
    from rstools import cancel
    flush_to_disk(tmp)
    cancel.before_save()
    _move_new(tmp, final)
    if not _TEMP_NAME.fullmatch(os.path.basename(final)):      # (a temporary file of the caller's is no output)
        cancel.saved(final)


def _move_new(tmp: str, final: str):
    if os.name == "nt":
        os.rename(tmp, final)            # Windows: refuses (FileExistsError) when `final` exists
        return
    try:
        os.link(tmp, final)              # elsewhere: a hard link is made only if `final` does not exist
    except FileExistsError:
        raise
    except OSError:                      # a file system without hard links
        if os.path.exists(final):
            raise FileExistsError(errno.EEXIST, "A file with this name was saved meanwhile", final) from None
        os.replace(tmp, final)
        return
    os.remove(tmp)


def same_file(a: str, b: str) -> bool:
    """True when two paths name the same file (Windows paths ignore letter case: C:\\A.xlsx is c:\\a.xlsx)."""
    try:
        return os.path.samefile(a, b)
    except OSError:
        return os.path.normcase(os.path.abspath(a)) == os.path.normcase(os.path.abspath(b))


def given_twice(paths: Sequence[str]) -> str:
    """The first file given a second time in `paths` ('' when each is given once)."""
    for n, path in enumerate(paths):
        if path and any(p and same_file(p, path) for p in paths[:n]):
            return path
    return ""


@contextmanager
def atomic_new_path(path: str):
    """Like atomic_path, for a new output: the finished file is moved to `path` only if nothing is there yet
    (FileExistsError otherwise), so an output that appeared meanwhile is never written over."""
    tmp = long_path(temp_path(path))
    taken = os.path.lexists(tmp)
    try:
        yield tmp
        move_new(tmp, long_path(path))
    except BaseException:
        if not taken:
            try:
                os.remove(tmp)
            except OSError:
                pass
        raise


@contextmanager
def atomic_path(path: str):
    """Yield a temporary path next to `path`; on success it replaces `path`, on failure it is removed. For the app's
    own settings and data files: a run's outputs use atomic_new_path or move_new, which tell a Stop what was saved
    (rstools.cancel)."""
    tmp = long_path(temp_path(path))
    taken = os.path.lexists(tmp)         # (a random name, so almost never) someone else's file: never removed
    try:
        yield tmp
        flush_to_disk(tmp)
        from rstools import cancel
        cancel.before_save()
        os.replace(tmp, long_path(path))
    except BaseException:
        if not taken:
            try:
                os.remove(tmp)
            except OSError:
                pass
        raise


def copy_default(src: str, dest: str) -> bool:
    """Make the user's editable copy of a built-in text file (UTF-8 with a BOM, so Excel shows it correctly).
    Written to a temporary file first, so a half-written copy is never left; False if it could not be made."""
    try:
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        with open(src, encoding="utf-8") as fh:
            text = fh.read()
        with atomic_path(dest) as tmp, open(tmp, "x", encoding="utf-8-sig", newline="") as out:
            out.write(text)
        return True
    except OSError:
        return False


def save_output(fn, path: str, error_cls=OSError):
    """Run fn() (which writes `path`), turning the usual failures into one plain message raised as error_cls: the
    file open in Excel or a read-only folder, or another disk error (with a hint when the folder path is very long,
    a common cause on Windows)."""
    try:
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        fn()
    except PermissionError:
        raise error_cls(f"{path} could not be saved.\nThe folder may be read-only, or a file with that name is open in "
                        "Excel.")
    except OSError as exc:
        hint = ("\n\nThe folder path is very long. Choose a shorter 'Save to folder' (e.g. Documents) and run "
                "again." if len(os.path.abspath(path)) > 240 else "")
        raise error_cls(f"{path} could not be saved.\n{exc.strerror or exc}{hint}")


def write_json(path: str, data, compact: bool = False) -> bool:
    """Save settings as JSON safely; False (and the old file kept) if the folder cannot be written. compact: with
    no spaces or new lines, for a long list no one reads by eye."""
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        text = json.dumps(data, separators=(",", ":")) if compact else json.dumps(data, indent=2)
        with atomic_path(path) as tmp, open(tmp, "x", encoding="utf-8") as fh:      # a new file only
            fh.write(text)
        return True
    except (OSError, TypeError, ValueError):
        return False


def read_most(fh, most: int) -> bytes:
    """Up to most + 1 bytes of an open (often gzip) file, read a megabyte at a time: fh.read(most + 1) would set
    aside the whole limit in memory first, however small the file. More than `most` back means the file is over. A
    damaged gzip block is an OSError, as every other damage to one is (Python gives a bare zlib.error)."""
    import zlib
    out = bytearray()
    while len(out) <= most:
        try:
            chunk = fh.read(min(1 << 20, most + 1 - len(out)))
        except zlib.error :
            raise OSError("The file is damaged.") from None
        if not chunk:
            break
        out += chunk
    return bytes(out)


def read_json(path: str, limit: str = "SETTINGS_CSV_MAX_BYTES", what: str = "settings file"):
    """A small JSON file the app keeps in its data folder, refused (OSError) when over the size limit `limit` so a
    damaged or planted file cannot hang the app; ValueError when it is not JSON."""
    from rstools import limits
    limits.check_size(path, limit, what)
    with open(path, encoding="utf-8") as fh:
        return loads_json(fh.read())


def loads_json(text):
    """json.loads, with JSON nested too deeply for Python's reader (RecursionError at about 23,000 levels, far under
    any size limit) raised as ValueError, as any other damaged JSON is (audit 5)."""
    try:
        return json.loads(text)
    except RecursionError:
        raise ValueError("The file is nested too deeply to be read.") from None


def plain_text(ws, keep=None):
    """Store every formula-looking value on a sheet the app generated as text. openpyxl turns any string
    starting with '=' into a live formula, so text copied from an input file (a destination, a note, a
    cell of an Attune list) could otherwise run as a formula - e.g. a DDE command - when the output is
    opened. `keep`: the coordinates of the app's own formulas on this sheet (the berthing chart's front
    page, berthing.summary), which stay formulas; every other one is stored as text.
    Only cells that exist are visited (iter_rows would make every empty cell of the used range)."""
    keep = keep or ()
    cells = getattr(ws, "_cells", None)
    for cell in (cells.values() if isinstance(cells, dict) else (c for row in ws.iter_rows() for c in row)):
        if cell.data_type == "f" and cell.coordinate not in keep:
            cell.data_type = "s"



class UnsafeFileError(OSError):          # an OSError, so every reader reports it as an unreadable file
    pass


def check_zip(z, name: str = "", most_bytes: int = 0, what: str = "Office file"):
    """Refuse an Office file (a zip) that would unpack to far more than any real one - a 'zip bomb'
    that could fill the memory or disk of the PC. Checks the sizes recorded in the zip, before
    anything is unpacked. A zip of something else (`what`, such as a zip of CSVs) gives its own limit,
    `most_bytes`, for a part and for the whole, in place of an Office file's."""
    from rstools import limits
    part, whole, most = limits.get("ZIP_PART_LIMIT"), limits.get("ZIP_TOTAL_LIMIT"), limits.get("ZIP_RATIO_LIMIT")
    if most_bytes:
        part = whole = most_bytes
    big = limits.get("ZIP_RATIO_FROM")
    infos = [z.getinfo(name)] if name else z.infolist()
    zname = os.path.basename(str(z.filename))
    if len(infos) > limits.get("ZIP_MAX_ENTRIES"):
        raise UnsafeFileError(f"'{zname}' holds {len(infos):,} parts, far more than any real {what}, so it was "
                              f"not opened. It may be damaged or not a genuine {what}.")
    total = packed = 0
    for info in infos:
        if info.flag_bits & 0x1:
            raise UnsafeFileError(f"'{zname}' is password-protected (encrypted), so it could not be opened. Save "
                                  "a copy without a password and use that.")
        total += info.file_size
        packed += info.compress_size
        ratio = info.file_size / max(info.compress_size, 1)
        if info.file_size > part or (info.file_size > big and ratio > most):
            raise UnsafeFileError(f"'{os.path.basename(str(z.filename))}' unpacks to an unrealistic size "
                                  f"({info.file_size // (1024 * 1024)} MB in one part), so it was not opened. It "
                                  f"may be damaged or not a genuine {what}.")
    if total > whole:
        raise UnsafeFileError(f"'{os.path.basename(str(z.filename))}' unpacks to over {limits.size_text(whole)}, so "
                              "it was not opened.")
    if not name:
        packed = min(packed, z.start_dir)                  # (parts that overlap in the file: only its real size counts)
    if total > big and total / max(packed, 1) > most:      # (many parts, each small enough by itself)
        raise UnsafeFileError(f"'{zname}' unpacks to an unrealistic size ({total // (1024 * 1024)} MB, over {most} "
                              f"times its size), so it was not opened. It may be damaged or not a genuine {what}.")


def zip_read(z, name: str) -> bytes:
    """z.read(name) after checking the part's unpacked size (see check_zip)."""
    check_zip(z, name)
    return z.read(name)


_XML_PARTS = (".xml", ".rels", ".vml")
_PICTURES = (".svg", ".png", ".jpg", ".jpeg", ".gif", ".emf", ".wmf", ".tif", ".tiff", ".bmp", ".wdp")


def check_parts(z):
    """check_zip, then the start of every XML part is checked for a document type declaration (DOCTYPE /
    ENTITY), which real Office files never have (rstools.safexml), before any reader unpacks the file: openpyxl
    parses the parts itself. Only the first 64 KB of each part is unpacked for this."""
    import zipfile
    import zlib
    from rstools import safexml
    check_zip(z)
    for info in z.infolist():
        if info.is_dir():
            continue
        named = info.filename.lower().endswith(_XML_PARTS)
        if not named and info.filename.lower().endswith(_PICTURES):
            continue
        try:
            with z.open(info) as fh:
                head = fh.read(safexml.HEAD_BYTES)
                # (a part under another name is read as XML too when the file says it is a sheet: told by its start)
                if not named and not head.lstrip(b"\xef\xbb\xbf\xff\xfe\0 \t\r\n").startswith(b"<"):
                    continue
        except (zlib.error, zipfile.BadZipFile, EOFError, NotImplementedError, RuntimeError):
            raise UnsafeFileError(f"'{os.path.basename(str(z.filename))}' is damaged, so it was not opened "
                                  f"(its part {info.filename}).") from None
        try:
            safexml.check_head(head, f"{os.path.basename(str(z.filename))}: {info.filename}")
        except safexml.UnsafeXMLError as exc:
            # (a web page embedded in the file, which Word and Excel take in as their own when they save it)
            out = (". It is a web page embedded in the file: open the file in Word or Excel, save it again and use "
                   "that." if info.filename.lower().endswith((".htm", ".html", ".xhtml")) else "")
            raise UnsafeFileError(f"{exc}{out}") from None


def word_body(path: str, name: str = ""):
    """A Word file's document.xml, parsed, after the guards of every Office reader: its size (OFFICE_MAX_BYTES),
    check_parts, and safexml's (`name` names the file in its messages). Its errors are the zip's and safexml's
    (BadZipFile, KeyError, NotImplementedError, UnsafeXMLError, ParseError, RecursionError, OSError): each reader
    turns them into its own words."""
    import zipfile
    from rstools import limits, safexml
    limits.check_size(path, "OFFICE_MAX_BYTES", "Office file")
    with zipfile.ZipFile(path) as z:
        check_parts(z)
        return safexml.fromstring(z.read("word/document.xml"), name or os.path.basename(path))


def check_office_file(path: str):
    """For a file on disk that is a zip (xlsx, xlsm, xlsb, docx): its size (OFFICE_MAX_BYTES), then check_parts;
    other files are left alone."""
    import zipfile
    try:
        if not zipfile.is_zipfile(path):
            return
    except OSError:
        return                               # unreadable: the reader itself reports it
    from rstools import limits
    limits.check_size(path, "OFFICE_MAX_BYTES", "Office file")     # before its whole directory is read
    try:
        z = zipfile.ZipFile(path)
    except (OSError, zipfile.BadZipFile):
        return
    except NotImplementedError:              # (audit 5: a zip "version needed" above what Python reads)
        raise UnsafeFileError(f"'{os.path.basename(path)}' is damaged or saved in a form that cannot be read, so it "
                              "was not opened. Save it again from Word or Excel and use that.") from None
    with z:
        try:
            check_parts(z)                   # UnsafeFileError goes to the caller
        except (zipfile.BadZipFile, EOFError, NotImplementedError, RuntimeError):
            raise UnsafeFileError(f"'{os.path.basename(path)}' is damaged, so it was not opened.")


MAX_CELL_TEXT = 32767                   # the longest text Excel holds in one cell
# the control characters an Excel file cannot hold: openpyxl's own ILLEGAL_CHARACTERS_RE, the same pattern, so the
# window can clean a name without loading openpyxl (a quarter of a second)
_EXCEL_ILLEGAL = re.compile(r"[\000-\010]|[\013-\014]|[\016-\037]")


def clean_cell(value):
    """A value safe to put in a workbook cell: strings lose the control characters Excel files cannot
    hold (openpyxl would refuse the whole file), and text longer than a cell holds is cut short with a note
    saying so (Excel would otherwise call the whole file damaged and 'repair' it); everything else is returned
    unchanged."""
    if isinstance(value, str):
        value = _NOT_XML.sub("", _EXCEL_ILLEGAL.sub("", value))
        if len(value) > MAX_CELL_TEXT:
            note = f" ... [cut short: {len(value):,} characters, more than an Excel cell holds]"
            value = value[:MAX_CELL_TEXT - len(note)] + note
    return value


_NOT_XML = re.compile("[\ud800-\udfff\ufffe\uffff]")     # lone surrogates and non-characters: no XML file holds them


_SHEET_BAD = str.maketrans({"/": "-", "\\": "-", "?": "", "*": "", "[": "(", "]": ")", ":": "."})


def split_paths(text: str) -> "list[str]":
    """The files in one box, separated by ';' (several prints, PDFs or XMLs), each without surrounding quotes."""
    return [p.strip().strip('"') for p in (text or "").split(";") if p.strip().strip('"')]


def sheet_title(name: str, taken=None) -> str:
    """A worksheet name Excel accepts: no \\ / ? * [ ] :, no leading or trailing apostrophe, 31 characters at most,
    and different (ignoring case) from every name in `taken` (a ' (2)' is added where needed)."""
    t = "".join(ch for ch in str(name or "") if ch >= " " and ch != "\x7f").translate(_SHEET_BAD)
    t = " ".join(t.split()).strip("' ")[:31].strip("' ") or "Sheet"
    used = {x.lower() for x in (taken or ())} | {"history"}     # Excel keeps 'History' for itself (and repairs it)
    out, n = t, 1
    while out.lower() in used:
        n += 1
        tail = f" ({n})"
        out = t[:31 - len(tail)].rstrip("' ") + tail
    return out


def keep_damaged_copy(path: str) -> str:
    """Copy a settings file that cannot be read aside, beside it, as 'name (damaged).ext' (' (damaged 2)' and so on:
    never over an earlier copy), before the app writes a fresh one over it. Returns the copy's path, or '' when it
    could not be made."""
    import shutil
    folder = os.path.dirname(path) or "."
    stem, ext = os.path.splitext(os.path.basename(path))
    n = 1
    while True:
        copy = os.path.join(folder, f"{stem} (damaged{'' if n == 1 else f' {n}'}){ext}")
        if not os.path.exists(copy):
            break
        n += 1
    try:
        shutil.copyfile(path, copy)
    except OSError:
        return ""
    return copy
