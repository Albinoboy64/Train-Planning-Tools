"""The command line from a Command Prompt (IMP-12).

The exe is a windowed program, so it has no console of its own: started from a Command Prompt without its output
sent to a file, what it prints went nowhere. In command-line mode it now joins the console of the program that
started it (AttachConsole on the nearest process above it that has a console), so the summary, Warning: and
Error: lines show there. A stream that was already sent to a file or a pipe is left as it is.
TrainPlanningTools-cli.exe, the console exe beside it, is the one a prompt waits for: since 4.37.21 a small launcher
(packaging/cli_launcher.py) that runs this exe with its output piped to it, so nothing here is needed then.
"""
import sys
from typing import Any, Callable, Dict, List, Optional, TextIO

MAX_LEVELS = 4          # how far up the processes that started this one a console is looked for


def ancestors(pid: int, parents: Dict[int, int], levels: int = MAX_LEVELS) -> List[int]:
    """The processes above pid, nearest first, from a {process: parent} map: at most `levels`, stopping at a loop
    (Windows reuses the numbers of processes that have ended)."""
    out: List[int] = []
    while len(out) < levels:
        pid = parents.get(pid, 0)
        if not pid or pid in out:
            break
        out.append(pid)
    return out


def _parents() -> Dict[int, int]:
    """{process id: parent process id} for every running process (a Toolhelp snapshot)."""
    import ctypes
    from ctypes import wintypes

    class Entry(ctypes.Structure):
        _fields_ = [("dwSize", wintypes.DWORD), ("cntUsage", wintypes.DWORD),
                    ("th32ProcessID", wintypes.DWORD), ("th32DefaultHeapID", ctypes.c_size_t),
                    ("th32ModuleID", wintypes.DWORD), ("cntThreads", wintypes.DWORD),
                    ("th32ParentProcessID", wintypes.DWORD), ("pcPriClassBase", ctypes.c_long),
                    ("dwFlags", wintypes.DWORD), ("szExeFile", ctypes.c_char * 260)]

    kernel = ctypes.WinDLL("kernel32")
    kernel.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
    snap = kernel.CreateToolhelp32Snapshot(0x2, 0)              # TH32CS_SNAPPROCESS
    if not snap or snap == wintypes.HANDLE(-1).value:
        return {}
    out: Dict[int, int] = {}
    try:
        entry = Entry()
        entry.dwSize = ctypes.sizeof(Entry)
        ok = kernel.Process32First(wintypes.HANDLE(snap), ctypes.byref(entry))
        while ok:
            out[entry.th32ProcessID] = entry.th32ParentProcessID
            ok = kernel.Process32Next(wintypes.HANDLE(snap), ctypes.byref(entry))
    finally:
        kernel.CloseHandle(wintypes.HANDLE(snap))
    return out


def _attach_parent() -> bool:
    """Join the console of the nearest process above this one that has one. The exe runs as two processes (the
    packaged exe unpacks itself, then starts the app), so the Command Prompt is usually two levels up. False when
    none has a console (started from Explorer, say), when this process already has one, or off Windows."""
    if sys.platform != "win32":
        return False
    import ctypes
    import os
    try:
        kernel = ctypes.WinDLL("kernel32")
        return any(kernel.AttachConsole(p) for p in ancestors(os.getpid(), _parents()))
    except (OSError, AttributeError, ValueError):
        return False


def _open_console() -> Optional[TextIO]:
    """The console's output as a text stream ('CONOUT$' is the console the process is attached to), written a
    line at a time so lines appear as they are printed."""
    try:
        return open("CONOUT$", "w", encoding="utf-8", errors="replace", buffering=1)
    except OSError:
        return None


def attach(stdout_missing: bool, stderr_missing: bool, *,
           attach_parent: Callable[[], bool] = _attach_parent,
           open_console: Callable[[], Optional[TextIO]] = _open_console, streams: Any = sys) -> bool:
    """Show the missing streams (the ones a windowed exe started without redirection has not got) in the parent's
    console (set on `streams`, the sys module). Returns True when the console was joined."""
    if not (stdout_missing or stderr_missing) or not attach_parent():
        return False
    stream = open_console()
    if stream is None:
        return False
    if stdout_missing:
        streams.stdout = stream
    if stderr_missing:
        streams.stderr = stream
    return True
