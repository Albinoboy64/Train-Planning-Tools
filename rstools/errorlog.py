"""Unexpected errors: the details are kept in error.log (in the app's data folder) for support, and the user
sees a short message. Files that are open in another program, read-only folders and full disks get a plain
explanation instead, as they are not faults in the app.

Privacy: the log holds tracebacks only, never the contents of a timetable XML, workbook or PDF - a line longer than
LINE_LIMIT (which would be text from a file in an error message) is cut short when it is written. Before the log is
shared (Help > Error log...), redact() hides file paths, the Windows user and computer names, email addresses and
text quoted from input files; export() saves that redacted copy, never overwriting a file."""
from __future__ import annotations

import datetime
import errno
import os
import re
import socket
import threading
from dataclasses import dataclass, field
from typing import Dict, List, Tuple

LOG_NAME = "error.log"
LOG_LIMIT = 1024 * 1024              # keep the log small: past this only the newest half is kept
LINE_LIMIT = 500                    # characters kept of one line: longer lines are file contents, not a traceback


def _format(exc: BaseException) -> list:
    """The exception's traceback, as lines. (traceback, with its colour code, is loaded only when there is an
    error to log: not at start-up.)"""
    import traceback
    return traceback.format_exception(type(exc), exc, exc.__traceback__)


def format_exc() -> str:
    """The traceback of the exception being handled (traceback.format_exc), loaded only when needed."""
    import traceback
    return traceback.format_exc()


def log_path() -> str:
    from .branding import settings_dir
    return os.path.join(settings_dir(), LOG_NAME)


_LOCK = threading.Lock()            # one entry (and one trim of the log) at a time, from any thread


def write(text: str) -> str:
    """Add an entry to the log; returns its path ('' if it could not be written)."""
    with _LOCK:
        return _write(text)


def _write(text: str) -> str:
    try:
        from cwn_compare import __version__
        path = log_path()
        os.makedirs(os.path.dirname(path), exist_ok=True)
        if os.path.exists(path) and os.path.getsize(path) > LOG_LIMIT:
            with open(path, "rb") as fh:
                fh.seek(-LOG_LIMIT // 2, os.SEEK_END)
                tail = fh.read()
            from .fsutil import atomic_path
            with atomic_path(path) as tmp, open(tmp, "xb") as fh:     # the old log stays until the new one is whole
                fh.write(b"(older entries removed)\n" + tail[tail.find(b"\n=====") + 1:])
        with open(path, "a", encoding="utf-8") as fh:
            fh.write(f"\n===== {datetime.datetime.now():%d/%m/%Y %H:%M:%S}  v{__version__} =====\n"
                     f"{shorten_lines(text)}\n")
        return path
    except OSError:
        return ""


def file_problem(exc: BaseException) -> str:
    """A plain message for a file that could not be opened or saved, or '' for any other error."""
    if isinstance(exc, PermissionError):
        name = exc.filename or ""
        return ("A file could not be opened or saved. Close it in Excel or Word if it is open, check the folder "
                "can be written to, then try again." + (f"\n\n{name}" if name else ""))
    if isinstance(exc, OSError) and exc.errno == errno.ENOSPC:
        return "The disk is full, so the output could not be saved. Free some space, then try again."
    if isinstance(exc, FileExistsError):
        where = f"\n\n{exc.filename}" if exc.filename else ""
        return ("A file with the output's name appeared in the folder while it was being saved, so nothing was "
                "written over. Run it again to save under a new name." + where)
    if isinstance(exc, FileNotFoundError) and exc.filename:
        return ("The output could not be saved: its folder is missing or the path is too long for Windows. Choose a "
                f"shorter output name or a folder nearer the top of the drive.\n\n{exc.filename}")
    if isinstance(exc, ValueError) and "too large" in str(exc).lower():
        return f"The output is too large to save as one Excel file ({exc}). Choose fewer days or tabs and try again."
    return ""


def not_a_workbook(exc: BaseException) -> bool:
    """True for the errors a file that is simply not an Excel workbook gives (not a zip, not an Office file): an
    expected bad input, said in plain words without the library's own ('File is not a zip file') and not logged."""
    return type(exc).__name__ in ("BadZipFile", "InvalidFileException")


def detail(exc: BaseException) -> str:
    """' (the error's words)' to add to a message, or '' when they would only repeat it in a library's terms."""
    return "" if not_a_workbook(exc) or not str(exc) else f" ({exc})"


def workbook_problem(path: str, exc: BaseException) -> str:
    """A plain message for an Excel input that could not be opened (the details go to the log)."""
    import os
    name = os.path.basename(path)
    if isinstance(exc, PermissionError):
        from rstools.fsutil import open_elsewhere
        return open_elsewhere(path)
    if path.lower().endswith(".xls"):
        return (f"'{name}' is an older Excel 97-2003 (.xls) file, which this task cannot read. Open it in Excel, "
                "save it as an Excel Workbook (.xlsx) and choose that file.")
    from rstools.fsutil import UnsafeFileError
    from rstools.limits import TooLargeError
    if isinstance(exc, (UnsafeFileError, TooLargeError)):
        return str(exc)
    where = write(f"Reading {path} failed:\n{''.join(_format(exc))}")    # (the reader's own words name its classes)
    return (f"{name} could not be read: it may be damaged, password-protected or not an Excel workbook. Open it in "
            "Excel, save it and try again."
            + (" The details are in the error log." if where else f" (Details: {exc})"))


def describe(exc: BaseException, tb: str = "") -> str:
    """The message to show for an error no reader explained: a file problem in plain words, otherwise
    'Unexpected error' with the log's location (or the details themselves if the log cannot be written)."""
    plain = file_problem(exc)
    if plain:
        return plain
    tb = tb or "".join(_format(exc))
    where = write(tb)
    return f"Unexpected error: {exc}" + (f"\n\nDetails were saved to:\n{where}" if where else f"\n\n{tb}")


_NOTED: set = set()


def note_once(where: str, exc: BaseException) -> None:
    """Log an error that is not shown (a help only failed, the work carries on), once per place and error kind a
    session, so it can be diagnosed without filling the log."""
    key = (where, type(exc).__name__)
    if key in _NOTED:
        return
    _NOTED.add(key)
    write(f"{where} (carried on without it):\n"
          + "".join(_format(exc)))


def shorten_lines(text: str, limit: int = LINE_LIMIT) -> str:
    """Each line cut to `limit` characters: a traceback's lines are short; a long one is text quoted from a file
    (a whole XML element, a cell, a page) and is not kept."""
    out = []
    for line in text.splitlines():
        if len(line) > limit:
            line = line[:limit] + f" ...({len(line) - limit:,} characters left out)"
        out.append(line)
    return "\n".join(out)


def read() -> str:
    """The whole log, or '' when there is none."""
    try:
        with open(log_path(), encoding="utf-8", errors="replace") as fh:
            return fh.read()
    except OSError:
        return ""


def clear() -> bool:
    """Empty the log (True when done or there was none)."""
    try:
        os.remove(log_path())
    except FileNotFoundError:
        pass
    except OSError:
        return False
    return True


_SHARE = re.compile(r"(?<![:\w/])//(?=[\w.\-]+/)")                # a share's path written //server/folder/file
_ADDRESS = re.compile(r"(?<![\w.])(?:\d{1,3}\.){3}\d{1,3}(?::\d{1,5})?(?![\w]|\.\d)|"
                      r"(?<![\w:])(?:[0-9A-Fa-f]{1,4}:){3,7}[0-9A-Fa-f]{1,4}(?![\w:])")   # this network's addresses
_WIN_FILE = re.compile(r"(?:\\\\[^\\\s'\"<>|]+|\b[A-Za-z]:)(?:[\\/][^\\/:*?\"<>|\r\n']+?)*?[\\/]"
                       r"[^\\/:*?\"<>|\r\n']+?\.[A-Za-z0-9]{1,5}(?=$|[\s'\",;:.)\]])")   # a file: may have spaces
_WIN_PATH = re.compile(r"(?:\\\\[^\\\s'\"<>|]+\\[^\s'\"<>|]*|\b[A-Za-z]:[\\/][^\s'\"<>|]*)")
_POSIX_PATH = re.compile(r"(?<![\w.:/])/(?:[\w.\-~]+/)+[\w.\-~]*")
_EMAIL = re.compile(r"\b[\w.+-]+@[\w-]+(?:\.[\w-]+)+\b")
_QUOTED = re.compile(r"'([^'\n]{4,})'|\"([^\"\n]{4,})\"")
_FILE_LINE = re.compile(r'^\s*File "')


def _short_path(m: "re.Match") -> str:
    """'<path>' plus the file name (kept: it says which part of the app failed), '<folder>' for a folder."""
    text = m.group(0).rstrip(".,;:)")
    tail = m.group(0)[len(text):]
    name = re.split(r"[\\/]", text.rstrip("\\/"))[-1]
    sep = "\\" if "\\" in text else "/"
    return (f"<path>{sep}{name}" if "." in name and not text.endswith(("\\", "/")) else "<folder>") + tail


def _hide_quoted(m: "re.Match") -> str:
    inner = m.group(1) if m.group(1) is not None else m.group(2)
    if inner.startswith(("<path>", "<folder>", "<user>", "<email>")):
        return m.group(0)                                  # already hidden: the redacted path is kept
    return "'<text>'" if m.group(1) is not None else '"<text>"'


def _who() -> List[str]:
    """The user and computer names to hide (from the environment), longest first; very short names are left, as
    hiding them would garble the log."""
    names = {os.environ.get(k, "") for k in ("USERNAME", "USER", "LOGNAME", "COMPUTERNAME", "USERDOMAIN")}
    try:
        names.add(socket.gethostname())
    except OSError:
        pass
    home = os.path.basename(os.path.expanduser("~").rstrip("\\/"))
    names.add(home)
    return sorted((n for n in names if n and len(n) >= 3), key=len, reverse=True)


def redact(text: str, paths: bool = True, user: bool = True, content: bool = True) -> str:
    """The log with personal and file details hidden, for sharing.
    paths: absolute file paths become '<path>\\name.ext' (the file name is kept) or '<folder>';
    user: the Windows user and computer names, email addresses and network (IP) addresses become '<user>', '<email>'
    and '<address>';
    content: text quoted in error messages (a value from a file) becomes '<text>'. The app's own source lines in a
    traceback (the line after 'File "..."') are kept as they are."""
    out = []
    after_file = False
    names = _who() if user else []
    for line in text.splitlines():
        is_file = bool(_FILE_LINE.match(line))
        is_source = after_file and line.startswith("    ") and not is_file
        if paths:
            if re.search(r"[A-Za-z]:\\\\", line):         # a path as Python shows it, with doubled backslashes
                line = line.replace("\\\\", "\\")
            line = _SHARE.sub(lambda _m: "\\\\", line)
            line = _WIN_FILE.sub(_short_path, line)
            line = _WIN_PATH.sub(_short_path, line)
            line = _POSIX_PATH.sub(_short_path, line)
        if user:
            line = _EMAIL.sub("<email>", line)
            line = _ADDRESS.sub("<address>", line)
            for n in names:
                line = re.sub(rf"(?i)(?<![\w]){re.escape(n)}(?![\w])", "<user>", line)
        if content and not is_file and not is_source:
            line = _QUOTED.sub(_hide_quoted, line)
        out.append(line)
        after_file = is_file
    return "\n".join(out) + ("\n" if text.endswith("\n") else "")


def export(text: str, folder: str = "") -> str:
    """Save `text` (the redacted log) as 'error log YYYY-MM-DD.txt' in `folder` (this PC only; default
    Downloads), next to and never over an existing file. Returns the path."""
    from .fsutil import atomic_new_path, is_network_path, output_folder, unique_stem
    if folder and is_network_path(folder):
        raise OSError("The error log is saved on this PC only: choose a local folder.")
    folder = output_folder(folder)
    stem = unique_stem(folder, f"error log {datetime.date.today():%Y-%m-%d}", (".txt",))
    path = os.path.join(folder, stem + ".txt")
    with atomic_new_path(path) as tmp:
        with open(tmp, "x", encoding="utf-8", newline="\r\n") as fh:
            fh.write(text)
    return path


# ------------------------------------------------------------------------------------------- the log in summary
_HEADER = re.compile(r"^===== (\d\d)/(\d\d)/(\d{4}) (\d\d:\d\d):\d\d  v([\d.]+) =====$", re.M)
_FRAME = re.compile(r'^\s*File "([^"]+)", line \d+, in (\S+)')
_LAST = re.compile(r"^([A-Za-z_][\w.]*(?:Error|Exception|Exit|Interrupt|Warning|Ended|Closed)\b[^\n]*|"
                   r"[A-Za-z_][\w.]*Error)$", re.M)


@dataclass
class Kind:
    """Entries of the error log that are the same problem: the same error raised at the same place."""
    what: str                        # the error's own last line (e.g. 'OSError: Live's helper process has ended')
    where: str                       # the innermost place in the app's code it came from ('' when unknown)
    times: int = 0
    first: str = ""                  # dd/mm/yyyy hh:mm of the first and last entries
    last: str = ""
    last_version: str = ""
    advice: str = ""                 # what it means and what to do, in plain words
    fault: bool = False              # a fault in the app (not the network, an account or a file)
    at: List[int] = field(default_factory=list)   # where each entry starts in the log text


# the part of the app a fault came from, for the list of errors: the folder or file its place in the code is in
_PARTS = (("berthing", "berthing charts"), ("statspack", "the Stats Pack"), ("trackmap", "the track map"),
          ("livefeed", "Live trains"), ("network", "the track map's network"), ("mapdata", "the track map's data"),
          ("sidebyside", "Side by side"), ("crew", "crew tasks"), ("vptedit", "the Timetable editor"),
          ("xmledit", "the Timetable editor"),
          ("editor", "the Timetable editor"), ("timing", "Timing Tools"),
          ("timetable", "Timing Tools"), ("associations", "the associations check"), ("stock", "Stock Tools"),
          ("cwn_compare", "Stock Tools"), ("stationbook", "station working books"), ("settings", "Settings"),
          ("updater", "updates"), ("exchange", "the file exchange"))


def plain_what(kind: Kind) -> str:
    """A kind of error in the list, for a planner: 'Fault in berthing charts' in place of 'IndexError: list index out
    of range' (which its tooltip and the log keep); an error that is not a fault loses only its class's name."""
    if kind.fault:
        where = next((words for key, words in _PARTS if key in kind.where.lower()), "")
        return f"Fault in {where}" if where else "Fault in the app"
    head, sep, rest = kind.what.partition(": ")
    return rest if sep and rest and re.fullmatch(r"[\w.]*(Error|Exception)", head) else kind.what


def _version(text: str) -> tuple:
    try:
        return tuple(int(x) for x in text.split("."))
    except ValueError:
        return ()


def _advice(what: str, last_version: str, version: str) -> Tuple[str, bool]:
    low = what.lower()
    if "refused" in low and ("network rail" in low or "(401)" in low or "(403)" in low or "(400)" in low):
        return ("Network Rail turned the request down. Check the account's email and password in Settings > "
                "Accounts and keys, and that the account has the feed turned on at Network Rail.", False)
    if (any(w in low for w in ("urlerror", "timed out", "timeout", "getaddrinfo", "connection", "http 5", "http 404",
                               "could not be fetched", "ssl"))
            or low.startswith(("socket.", "http.client"))):
        return ("A download did not get through (no connection, or the site was busy or had moved the file). It "
                "usually passes on its own; the app carried on without it.", False)
    if low.startswith("exchangeerror") or (low.startswith("runtimeerror: github") and any(
            w in low for w in ("refused", "could not find", "did not accept"))):
        return ("GitHub turned the file exchange or Share what Live trains learns down, or could not be reached: check "
                "the repository and key in Settings > Accounts and keys. The app carried on without it.", False)
    if low.startswith("warning: today's backup was not made"):
        return ("A daily backup was not made: check the folder in Settings > General > Backups. The app tries again "
                "later.", False)
    if low.startswith(("permissionerror", "filenotfounderror", "fileexistserror")) or "no space left" in low:
        return ("A file could not be opened or saved: open in another program, a folder that cannot be written "
                "to, or a full disk. Close the file or choose another folder, then try again.", False)
    if _version(last_version) and _version(version) and _version(last_version) < _version(version):
        return (f"A fault in the app, last seen in version {last_version}. It has not happened since, so an update "
                "may have mended it. If it happens again, press Copy and send the log to whoever gave you the app, "
                "with what you were doing.", True)
    return ("A fault in the app. Press Copy (with the privacy ticks on) and send the log to whoever gave you the app, "
            "with what you were doing, so it can be mended.", True)


def summary(raw: str, version: str = "") -> List[Kind]:
    """The log's entries grouped by kind (the same error from the same place), the most recent kind first: how
    often each happened, when, in which version, and what it means. `version` is the app's own (default: this
    one), to tell a fault an update may have mended from one still happening."""
    if not version:
        from cwn_compare import __version__ as version
    heads = list(_HEADER.finditer(raw))
    kinds: Dict[Tuple[str, str], Kind] = {}
    order: List[Tuple[str, str]] = []
    for n, head in enumerate(heads):
        body = raw[head.end():heads[n + 1].start() if n + 1 < len(heads) else len(raw)]
        lasts = _LAST.findall(body)
        what = (lasts[-1] if lasts else next((ln for ln in body.splitlines() if ln.strip()), "")).strip()
        frames = [m for m in (_FRAME.match(ln) for ln in body.splitlines()) if m]
        own = [m for m in frames if m.group(1).replace("/", "\\").split("\\")[0] in ("rstools", "cwn_compare",
                                                                                  "tpt_qt", "TrainPlanningTools.py")]
        place = (own or frames)[-1] if (own or frames) else None
        where = f"{place.group(1)} ({place.group(2)})" if place else ""
        key = (what, where)
        kind = kinds.get(key)
        if kind is None:
            kind = kinds[key] = Kind(what, where)
        else:
            order.remove(key)
        order.append(key)
        day, month, year, clock, ver = head.groups()
        stamp = f"{day}/{month}/{year} {clock}"
        kind.times += 1
        kind.first = kind.first or stamp
        kind.last, kind.last_version = stamp, ver
        kind.at.append(head.start())
    for kind in kinds.values():
        kind.advice, kind.fault = _advice(kind.what, kind.last_version, version)
    return [kinds[k] for k in reversed(order)]


def newest_mark(raw: str) -> str:
    """The newest entry's time ('yyyy-mm-dd hh:mm:ss', '' when none): kept when the log is looked at, so later
    entries can be counted as new."""
    marks = [_mark(m) for m in _FULL_HEADER.finditer(raw)]
    return max(marks, default="")


def new_since(raw: str, seen: str) -> int:
    """The entries newer than `seen` (newest_mark when the log was last looked at; '' = never: all are new)."""
    return sum(1 for m in _FULL_HEADER.finditer(raw) if _mark(m) > seen)


_FULL_HEADER = re.compile(r"^===== (\d\d)/(\d\d)/(\d{4}) (\d\d:\d\d:\d\d)  v[\d.]+ =====$", re.M)


def _mark(m: "re.Match") -> str:
    day, month, year, clock = m.groups()
    return f"{year}-{month}-{day} {clock}"
