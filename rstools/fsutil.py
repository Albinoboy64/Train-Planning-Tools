"""Safe file writing: a file is replaced only once its new version is complete, so a crash, power cut or
full disk part-way through never leaves a damaged output or settings file behind."""
from __future__ import annotations

import errno
import json
import os
import re
from contextlib import contextmanager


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

            class GUID(ctypes.Structure):
                _fields_ = [("Data1", wintypes.DWORD), ("Data2", wintypes.WORD), ("Data3", wintypes.WORD),
                            ("Data4", ctypes.c_ubyte * 8)]
            u = uuid.UUID("374DE290-123F-4565-9164-39C4925E467B")       # FOLDERID_Downloads
            g = GUID(u.time_low, u.time_mid, u.time_hi_version, (ctypes.c_ubyte * 8)(*u.bytes[8:]))
            out = ctypes.c_wchar_p()
            if ctypes.windll.shell32.SHGetKnownFolderPath(ctypes.byref(g), 0, None, ctypes.byref(out)) == 0:
                path = out.value
                ctypes.windll.ole32.CoTaskMemFree(out)
                if path and os.path.isdir(path) and not is_network_path(path):
                    return path
        except Exception:
            pass
    home = os.path.expanduser("~")
    dl = os.path.join(home, "Downloads")
    return dl if os.path.isdir(dl) else home


def is_network_path(path: str) -> bool:
    """A folder on a network or shared drive: a \\\\server\\share path, or a drive letter mapped to one."""
    if not path:
        return False
    full = path.strip().strip('"')
    if os.name == "nt":
        full = os.path.abspath(full)
    if full.startswith("\\\\") or full.startswith("//"):
        return not full.startswith("\\\\?\\") or full[4:].upper().startswith("UNC\\")
    if os.name == "nt" and len(full) >= 2 and full[1] == ":":
        try:
            import ctypes
            return ctypes.windll.kernel32.GetDriveTypeW(full[:2] + "\\") == 4      # DRIVE_REMOTE
        except Exception:
            return False
    return False


NETWORK_REFUSED = ("Outputs are saved on this PC only, not on a network or shared drive. Choose a local folder, "
                   "or leave the box empty to save to your Downloads folder.")


def output_folder(chosen: str = "") -> str:
    """Where an output is saved: the folder chosen if it is on this PC and exists, else Downloads."""
    chosen = (chosen or "").strip().strip('"')
    if chosen and os.path.isdir(chosen) and not is_network_path(chosen):
        return chosen
    return downloads_dir()


def temp_path(path: str) -> str:
    """A short temporary name in the same folder (a long '<name>.tmp' could pass the path limit)."""
    import secrets
    return os.path.join(os.path.dirname(os.path.abspath(path)), f"~tpt{secrets.token_hex(6)}.tmp")


_TEMP_NAME = re.compile(r"~tpt[0-9a-f]{12}\.tmp", re.IGNORECASE)     # exactly what temp_path makes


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
    cut = stem[:room].rstrip()
    space = cut.rfind(" ")
    if space >= MIN_STEM // 2:       # a word break, but never one that leaves only a few characters
        cut = cut[:space]
    return cut.rstrip(" -.,(") or stem[:room]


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


def move_new(tmp: str, final: str):
    """Move a finished temporary file to `final` only if nothing is there yet (an output is never written over,
    even when another run took the same name after unique_stem chose it): FileExistsError instead."""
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


@contextmanager
def atomic_new_path(path: str):
    """Like atomic_path, for a new output: the finished file is moved to `path` only if nothing is there yet
    (FileExistsError otherwise), so an output that appeared meanwhile is never written over."""
    tmp = long_path(temp_path(path))
    try:
        yield tmp
        move_new(tmp, long_path(path))
    except BaseException:
        try:
            os.remove(tmp)
        except OSError:
            pass
        raise


@contextmanager
def atomic_path(path: str):
    """Yield a temporary path next to `path`; on success it replaces `path`, on failure it is removed."""
    tmp = long_path(temp_path(path))
    try:
        yield tmp
        os.replace(tmp, long_path(path))
    except BaseException:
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
        raise error_cls(f"Cannot save {path}\nThe folder may be read-only, or a file with that name is open in "
                        "Excel.")
    except OSError as exc:
        hint = ("\n\nThe folder path is very long. Choose a shorter 'Save to folder' (e.g. Documents) and run "
                "again." if len(os.path.abspath(path)) > 240 else "")
        raise error_cls(f"Cannot save {path}\n{exc.strerror or exc}{hint}")


def write_json(path: str, data) -> bool:
    """Save settings as JSON safely; False (and the old file kept) if the folder cannot be written."""
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with atomic_path(path) as tmp, open(tmp, "w", encoding="utf-8") as fh:
            json.dump(data, fh, indent=2)
        return True
    except (OSError, TypeError, ValueError):
        return False


def plain_text(ws):
    """Store every formula-looking value on a sheet the app generated as text. openpyxl turns any string
    starting with '=' into a live formula, so text copied from an input file (a destination, a note, a
    cell of an Attune list) could otherwise run as a formula - e.g. a DDE command - when the output is
    opened. The app never writes formulas of its own, so this changes nothing else.
    Only cells that exist are visited (iter_rows would make every empty cell of the used range)."""
    cells = getattr(ws, "_cells", None)
    for cell in (cells.values() if isinstance(cells, dict) else (c for row in ws.iter_rows() for c in row)):
        if cell.data_type == "f":
            cell.data_type = "s"



class UnsafeFileError(OSError):          # an OSError, so every reader reports it as an unreadable file
    pass


def check_zip(z, name: str = ""):
    """Refuse an Office file (a zip) that would unpack to far more than any real one - a 'zip bomb'
    that could fill the memory or disk of the PC. Checks the sizes recorded in the zip, before
    anything is unpacked."""
    from rstools import limits
    part, whole, most = limits.get("ZIP_PART_LIMIT"), limits.get("ZIP_TOTAL_LIMIT"), limits.get("ZIP_RATIO_LIMIT")
    big = limits.get("ZIP_RATIO_FROM")
    infos = [z.getinfo(name)] if name else z.infolist()
    total = 0
    for info in infos:
        total += info.file_size
        ratio = info.file_size / max(info.compress_size, 1)
        if info.file_size > part or (info.file_size > big and ratio > most):
            raise UnsafeFileError(f"'{os.path.basename(str(z.filename))}' unpacks to an unrealistic size "
                                  f"({info.file_size // (1024 * 1024)} MB in one part), so it was not opened. It "
                                  "may be damaged or not a genuine Office file.")
    if total > whole:
        raise UnsafeFileError(f"'{os.path.basename(str(z.filename))}' unpacks to over {limits.size_text(whole)}, so "
                              "it was not opened.")


def zip_read(z, name: str) -> bytes:
    """z.read(name) after checking the part's unpacked size (see check_zip)."""
    check_zip(z, name)
    return z.read(name)


def check_office_file(path: str):
    """check_zip for a file on disk, if it is a zip (xlsx, xlsm, docx); other files are left alone."""
    import zipfile
    try:
        if not zipfile.is_zipfile(path):
            return
        z = zipfile.ZipFile(path)
    except (OSError, zipfile.BadZipFile):
        return                               # unreadable: the reader itself reports it
    with z:
        check_zip(z)                         # UnsafeFileError goes to the caller


def clean_cell(value):
    """A value safe to put in a workbook cell: strings lose the control characters Excel files cannot
    hold (openpyxl would refuse the whole file); everything else is returned unchanged."""
    if isinstance(value, str):
        from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
        return ILLEGAL_CHARACTERS_RE.sub("", value)
    return value


_SHEET_BAD = str.maketrans({"/": "-", "\\": "-", "?": "", "*": "", "[": "(", "]": ")", ":": "."})


def sheet_title(name: str, taken=None) -> str:
    """A worksheet name Excel accepts: no \\ / ? * [ ] :, no leading or trailing apostrophe, 31 characters at most,
    and different (ignoring case) from every name in `taken` (a ' (2)' is added where needed)."""
    t = "".join(ch for ch in str(name or "") if ch >= " " and ch != "\x7f").translate(_SHEET_BAD)
    t = " ".join(t.split()).strip("' ")[:31].strip("' ") or "Sheet"
    used = {x.lower() for x in (taken or ())}
    out, n = t, 1
    while out.lower() in used:
        n += 1
        tail = f" ({n})"
        out = t[:31 - len(tail)].rstrip("' ") + tail
    return out
