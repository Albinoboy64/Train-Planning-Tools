"""The PC check's measurements apart from the tools (stage 2 of the plan to 5.0): whether the addresses the app uses
can be reached through this PC's network, how long a save to the output folder takes, how long the app takes to
show its window, the PC itself in broad terms, and the error log by kind. Nothing here names the user, the PC or a
file: the report goes home by email."""
from __future__ import annotations

import ctypes
import os
import platform
import re
import socket
import ssl
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Callable, Dict, List, Optional, Sequence, Tuple


# --------------------------------------------------------------------------------------------- the network
@dataclass
class Reach:
    what: str                 # what the app uses it for, in words
    ok: bool
    seconds: float
    detail: str               # why not, in a few words ('' when reached)


def _https(url: str, timeout: float) -> Tuple[bool, str]:
    """Reached when the server answers at all (any HTTP status: a 401 or 404 still came through the network)."""
    req = urllib.request.Request(url, method="HEAD", headers={"User-Agent": "TrainPlanningTools-check"})
    try:
        with urllib.request.urlopen(req, timeout=timeout):        # noqa: S310 - fixed https addresses only
            return True, ""
    except urllib.error.HTTPError:
        return True, ""
    except (urllib.error.URLError, OSError, ValueError) as exc:
        reason = getattr(exc, "reason", exc)
        return False, _plain(reason)


def _tcp(host: str, port: int, timeout: float) -> Tuple[bool, str]:
    """Reached when a connection is made to the Live feeds' own port, as Live makes it (plain STOMP; nothing is
    sent, so no account is needed)."""
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True, ""
    except OSError as exc:
        return False, _plain(exc)


def _plain(exc: object) -> str:
    """A short reason, without addresses or names."""
    if isinstance(exc, socket.timeout) or "timed out" in str(exc).lower():
        return "no answer (timed out)"
    if isinstance(exc, socket.gaierror) or "getaddrinfo" in str(exc):
        return "the name could not be looked up (the network may need a proxy, or it is blocked)"
    if isinstance(exc, ConnectionRefusedError) or "refused" in str(exc).lower():
        return "the connection was refused"
    if isinstance(exc, ssl.SSLError) or "certificate" in str(exc).lower():
        return "the secure connection failed (a work network may inspect secure traffic)"
    if isinstance(exc, ConnectionResetError) or "forcibly closed" in str(exc).lower():
        return "the connection was closed at once (a firewall may block it)"
    if isinstance(exc, PermissionError) or getattr(exc, "winerror", 0) == 10013:
        return "blocked on this PC (a firewall or security software)"
    code = getattr(exc, "winerror", None) or getattr(exc, "errno", None)
    return f"the connection failed (Windows error {code})" if code else "the connection failed"


def targets() -> List[Tuple[str, Callable[[float], Tuple[bool, str]]]]:
    """What the app reaches, each with a way to try it."""
    from rstools import updater
    from rstools.livefeed import hsp, shared, stomp
    return [
        ("Live's feeds (Network Rail's data feeds)", lambda t: _tcp(stomp.HOST, stomp.PORT, t)),
        ("Updates (GitHub)", lambda t: _https(updater.API, t)),
        ("Weekly shared data and update downloads (GitHub)", lambda t: _https(shared.WEEKLY_URL, t)),
        ("Historical running for the delay check (Rail Data Marketplace)", lambda t: _https(hsp.BASE, t)),
    ]


def network(timeout: float = 15.0) -> List[Reach]:
    out = []
    for what, attempt in targets():
        start = time.monotonic()
        ok, detail = attempt(timeout)
        out.append(Reach(what, ok, round(time.monotonic() - start, 2), detail))
    return out


# ------------------------------------------------------------------------------------------------- saving
def save_seconds(folder: str, source: str) -> Optional[float]:
    """How long a copy of `source` (a sample workbook) takes to save in `folder` as the app saves (a temporary file
    flushed to the disk, then named); None when the folder cannot be written. The copy is removed afterwards."""
    from rstools import fsutil
    with open(source, "rb") as fh:
        data = fh.read()
    fd, path = tempfile.mkstemp(prefix="~tpt-check-", suffix=".xlsx", dir=folder) if os.path.isdir(folder) \
        else (-1, "")
    if fd < 0:
        return None
    os.close(fd)
    tmp = fsutil.temp_path(path)
    try:
        start = time.perf_counter()
        with open(tmp, "wb") as fh:           # (as fsutil.atomic_path saves, without noting it as an output)
            fh.write(data)
        fsutil.flush_to_disk(tmp)
        os.replace(tmp, path)
        return round(time.perf_counter() - start, 3)
    except OSError:
        return None
    finally:
        for p in (tmp, path):
            try:
                os.remove(p)
            except OSError:
                pass


# ------------------------------------------------------------------------------------------------ start-up
def _visible_window(pid: int) -> bool:
    """Whether the process has a visible top-level window (Windows only)."""
    user32 = ctypes.windll.user32                                     # type: ignore[attr-defined]
    found = [False]
    proc = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)

    def each(hwnd, _l):
        owner = ctypes.c_ulong()
        user32.GetWindowThreadProcessId(ctypes.c_void_p(hwnd), ctypes.byref(owner))
        if owner.value == pid and user32.IsWindowVisible(ctypes.c_void_p(hwnd)) \
                and user32.GetWindowTextLengthW(ctypes.c_void_p(hwnd)) > 0:
            found[0] = True
            return False
        return True
    user32.EnumWindows(proc(each), None)
    return found[0]


def start_seconds(command: Sequence[str], data: str, timeout: float = 60.0,
                  extra_env: Optional[Dict[str, str]] = None) -> Optional[float]:
    """Seconds from starting another copy of the app (with a data folder of its own) until its window shows; the
    copy is closed straight away. None when it did not show (or not on Windows)."""
    if sys.platform != "win32":
        return None
    from rstools.branding import DATA_DIR_ENV
    env = dict(os.environ, **{DATA_DIR_ENV: data}, **(extra_env or {}))
    start = time.perf_counter()
    proc = subprocess.Popen(list(command), env=env, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                            stderr=subprocess.DEVNULL)
    try:
        while time.perf_counter() - start < timeout:
            if _visible_window(proc.pid):
                return round(time.perf_counter() - start, 2)
            if proc.poll() is not None:
                return None
            time.sleep(0.01)
        return None
    finally:
        proc.terminate()
        try:
            proc.wait(10)
        except subprocess.TimeoutExpired:
            proc.kill()


def window_command() -> Tuple[List[str], Dict[str, str]]:
    """How to open this app's window, and what its environment needs: the exe when packaged; from source, the real
    Python with the virtual environment's packages (a venv's python.exe starts the real one as a child, whose
    window would not be the process timed: packaging/qt_timing.py does the same)."""
    if getattr(sys, "frozen", False):
        return [sys.executable], {}
    root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    real = getattr(sys, "_base_executable", "") or sys.executable
    env = {}
    if sys.prefix != sys.base_prefix:
        env["PYTHONPATH"] = os.pathsep.join([root, os.path.join(sys.prefix, "Lib", "site-packages")])
    return [real, "-m", "tpt_qt"], env


# ---------------------------------------------------------------------------------------------- the PC itself
def pc_facts() -> List[Tuple[str, str]]:
    """Windows' version, the processor count and the memory, in broad terms (no names)."""
    facts = [("Windows", f"{platform.release()} ({platform.version()}, {platform.machine()})"),
             ("Logical processors", str(os.cpu_count() or "?"))]
    if sys.platform == "win32":
        class MEM(ctypes.Structure):
            _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong),
                        ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
                        ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
                        ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
                        ("ullAvailExtendedVirtual", ctypes.c_ulonglong)]
        m = MEM(dwLength=ctypes.sizeof(MEM))
        if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m)):          # type: ignore[attr-defined]
            facts.append(("Memory", f"{m.ullTotalPhys / 1e9:.0f} GB, {m.dwMemoryLoad}% in use"))
    return facts


# ------------------------------------------------------------------------------------------------ the error log
def error_kinds() -> List[Tuple[str, int, str, bool]]:
    """The error log by kind: (what, how many times, last version, a fault in the app), with paths, names and file
    contents taken out (errorlog.redact)."""
    from rstools import errorlog
    out = []
    for kind in errorlog.summary(errorlog.read()):
        what = errorlog.redact(kind.what, paths=True, user=True, content=True).strip()
        # (not even a file's name, and a name with spaces to its end)
        what = re.sub(r"<path>[\\/](?:[^\\/:*?\"<>|\r\n']+?\.[A-Za-z0-9]{1,5}(?=$|[\s'\",;:.)\]])|[^\s'\"]+)",
                      "<file>", what)
        # without Python's name for the error ('OSError: ', the owner's choice, 16 Dec)
        what = re.sub(r"^[A-Za-z_][\w.]*(?:Error|Exception|Warning|Exit|Interrupt):\s*", "", what) or what
        what = what[:1].upper() + what[1:]
        out.append((what, kind.times, kind.last_version, kind.fault))
    return out
