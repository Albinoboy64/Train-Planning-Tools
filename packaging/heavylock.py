"""The heavy run lock shared by every project on the owner's PC (Desktop\\Claude\\Heavy run lock.md, 15 Dec 2026):
full test suites, builds and exclusive jobs take one Windows named mutex, so two never slow each other into failing.
Windows frees the mutex when the process holding it ends, even after a crash. A status file beside the note says who
holds it. Children of the holder skip it (CLAUDE_HEAVY_RUN_HELD=1), and GitHub's runners (one job each) never take it.

    with HeavyRun("full test suite", "SUITE"):         # waits, saying once who holds it
        ...
    lock = HeavyRun("prepush full suite", "SUITE"); lock.take(wait=False)   # False: another run holds it
"""
from __future__ import annotations

import datetime
import json
import os
import sys
from typing import Callable, Optional

NAME = "Local\\Claude-HeavyRun"
HELD = "CLAUDE_HEAVY_RUN_HELD"
PROJECT = "Train Planning Tools"
BELOW_NORMAL = 0x4000                # BELOW_NORMAL_PRIORITY_CLASS: test runs never hold up a build or the owner's work


def status_path() -> str:
    """The status file: CLAUDE_HEAVY_RUN_STATUS, else Desktop\\Claude\\heavy-run.json where that folder exists."""
    given = os.environ.get("CLAUDE_HEAVY_RUN_STATUS", "")
    if given:
        return given
    folder = os.path.join(os.path.expanduser("~"), "Desktop", "Claude")
    return os.path.join(folder, "heavy-run.json") if os.path.isdir(folder) else ""


def _alive(pid: int) -> bool:
    import ctypes
    from ctypes import wintypes as W
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.OpenProcess.argtypes, k32.OpenProcess.restype = [W.DWORD, W.BOOL, W.DWORD], W.HANDLE
    k32.GetExitCodeProcess.argtypes = [W.HANDLE, ctypes.POINTER(W.DWORD)]
    k32.CloseHandle.argtypes = [W.HANDLE]
    h = k32.OpenProcess(0x1000, False, pid)              # PROCESS_QUERY_LIMITED_INFORMATION
    if not h:
        return False
    try:
        code = ctypes.c_ulong()
        return bool(k32.GetExitCodeProcess(h, ctypes.byref(code))) and code.value == 259      # STILL_ACTIVE
    finally:
        k32.CloseHandle(h)


def holder() -> str:
    """Who holds the lock, in words, from the status file ('' when it says nothing current)."""
    path = status_path()
    try:
        with open(path, encoding="utf-8") as f:
            s = json.load(f)
        if not _alive(int(s.get("pid", 0))):
            return ""
        since = datetime.datetime.fromisoformat(str(s.get("started", "")))
        mins = int((datetime.datetime.now() - since).total_seconds() // 60)
        return f"{s.get('project', '?')}: {s.get('what', '?')} ({s.get('kind', '?')}, for {mins} min)"
    except (OSError, ValueError, TypeError, AttributeError):
        return ""


class HeavyRun:
    def __init__(self, what: str, kind: str = "SUITE", name: str = NAME, say: Callable[[str], None] = print) -> None:
        self.what, self.kind, self.name, self.say = what, kind, name, say
        self.handle: Optional[int] = None
        self.skipped = False        # not taken because it need not be (not Windows, GitHub, or a parent holds it)

    def take(self, wait: bool = True) -> bool:
        """Take the lock (waiting in 5-second steps when `wait`, so Ctrl+C still works): False only when not waiting
        and another run holds it."""
        if sys.platform != "win32" or os.environ.get(HELD) == "1" or os.environ.get("GITHUB_ACTIONS"):
            self.skipped = True
            return True
        import ctypes
        from ctypes import wintypes as W
        k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        k32.CreateMutexW.restype = W.HANDLE
        k32.CreateMutexW.argtypes = [ctypes.c_void_p, W.BOOL, W.LPCWSTR]
        k32.WaitForSingleObject.argtypes = [W.HANDLE, W.DWORD]
        k32.WaitForSingleObject.restype = W.DWORD
        k32.CloseHandle.argtypes = [W.HANDLE]
        handle = k32.CreateMutexW(None, False, self.name)
        if not handle:
            raise ctypes.WinError(ctypes.get_last_error())
        told = False
        while True:
            got = k32.WaitForSingleObject(handle, 5000 if wait else 0)
            if got in (0, 0x80):                         # WAIT_OBJECT_0, WAIT_ABANDONED (its holder ended): ours
                break
            if not wait:
                k32.CloseHandle(handle)
                return False
            if not told:
                who = holder()
                self.say(f"Waiting for the PC: another heavy run holds it ({who or 'see heavy-run.json'}).")
                told = True
        self.handle = handle
        os.environ[HELD] = "1"                            # the children this run starts skip it
        path = status_path()
        if path:
            try:
                with open(path, "w", encoding="utf-8") as f:
                    json.dump({"project": PROJECT, "what": self.what, "kind": self.kind, "pid": os.getpid(),
                               "started": datetime.datetime.now().isoformat(timespec="seconds")}, f)
            except OSError:
                pass
        return True

    def release(self) -> None:
        if self.handle is None:
            return
        import ctypes
        from ctypes import wintypes as W
        k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        k32.ReleaseMutex.argtypes = [W.HANDLE]
        k32.CloseHandle.argtypes = [W.HANDLE]
        path = status_path()
        try:
            with open(path, encoding="utf-8") as f:
                mine = json.load(f).get("pid") == os.getpid()
            if mine:
                os.remove(path)
        except (OSError, ValueError, AttributeError):
            pass
        k32.ReleaseMutex(self.handle)
        k32.CloseHandle(self.handle)
        self.handle = None
        os.environ.pop(HELD, None)

    def __enter__(self) -> "HeavyRun":
        self.take()
        return self

    def __exit__(self, *exc) -> None:
        self.release()


def run_held(what: str, kind: str, fn: Callable[[], int]) -> int:
    """fn() with the lock held (a script's main: builds, benchmarks, map checks; audit 5 found several took none)."""
    with HeavyRun(what, kind):
        return fn()


def main(argv: list) -> int:
    """`heavylock.py hold WHAT KIND -- COMMAND...`: runs COMMAND with the lock held (build_windows.bat's whole
    build), its exit code passed on."""
    import subprocess
    if len(argv) < 5 or argv[0] != "hold" or argv[3] != "--":
        print("Use: heavylock.py hold WHAT SUITE|EXCLUSIVE -- COMMAND [ARGS...]")
        return 2
    return run_held(argv[1], argv[2], lambda: subprocess.call(argv[4:]))


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
