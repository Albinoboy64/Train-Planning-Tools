"""Run the tests the quick way: spread over the PC's cores (pytest-xdist) and, on Windows, on a private desktop of
their own, so the windows the tests open never show on the screen (or take the keyboard) while you work.

    python packaging/run_tests.py                       every test (python -m pytest -q tests -n WORKERS)
    python packaging/run_tests.py tests/test_x.py       any pytest arguments; -n 4 sets the number of processes
    python packaging/run_tests.py --visible ...         on your own desktop (to watch a window test)
    python packaging/run_tests.py --serial ...          one process, as plain pytest

A private desktop is a second desktop in the same Windows session (as the sign-in screen is): the test windows are
made, shown, laid out, focused and closed exactly as on yours (checked: size, position, focus and key presses come
out the same), but nothing is drawn where you can see it. The desktop is closed when the run ends, and the tests are
stopped with this script (Ctrl+C included). Plain `python -m pytest` still runs on your own desktop, as before."""
from __future__ import annotations

import os
import subprocess
import sys
import uuid
from typing import List, Optional, Sequence

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))


MOST_WORKERS = 10                           # measured (8-core / 16-thread PC, whole suite, two rounds each): 4 workers
                                            # 117-129 s, 6 98-103, 8 100-106, 10 94-100, 12 96-101, 16 104-111. The
                                            # window tests queue for the screen drawing the session shares, so more
                                            # workers than this only add start-up and contention


def workers() -> int:
    """The number of test processes: one per logical core, at most MOST_WORKERS (GitHub's runners have 4)."""
    return max(1, min(os.cpu_count() or 1, MOST_WORKERS))


QT_WORKERS = 4                              # the Qt window's tests (marked `qt`): few, and quick


def pytest_commands(args: Sequence[str], serial: bool = False) -> List[List[str]]:
    """The python -m pytest runs for the arguments given (or `-q tests`): in parallel unless -n is given or serial,
    then the Qt window's tests (marked `qt`, tests/test_qt_*.py) in processes of their own, then the tests marked
    `focus` (they send key presses, which another process's new window could take) or `alone` (they time the window,
    which other windows being drawn would slow) on their own, all adding to the same coverage data. The Tk runs
    leave pytest-qt out (-p no:pytest-qt), so no process holds both Tk and Qt windows: a Tk window was destroyed
    with an access violation in a worker that had Qt loaded (CI, 2026-12-06). With -m given, or serial, one run
    exactly as asked."""
    rest = list(args) or ["-q", "tests"]
    base = [sys.executable, "-m", "pytest"]
    if serial or "-m" in rest:
        return [base + rest]
    alone: List[str] = []                   # the same arguments without a number of processes
    skip = False
    for a in rest:
        if skip:
            skip = False
        elif a in ("-n", "--numprocesses"):
            skip = True
        elif not a.startswith(("-n", "--numprocesses=")):
            alone.append(a)
    parallel = rest if alone != rest else rest + ["-n", str(workers())]
    quiet: List[str] = []
    if any(a == "--cov" or a.startswith("--cov=") for a in rest):
        alone.append("--cov-append")
        # coverage is reported, and its floor checked, once: by the last run, with all three runs' data (the first
        # run checking the floor alone counted the Qt window's modules as untested, as their tests run later)
        quiet = ["--cov-report=", "--cov-fail-under=0"]
    no_qt = ["-p", "no:pytest-qt"]
    qt = alone + quiet + ["-n", str(min(workers(), QT_WORKERS)), "-m", "qt"]
    return [base + parallel + quiet + no_qt + ["-m", "not focus and not alone and not qt"], base + qt,
            base + alone + no_qt + ["-m", "(focus or alone) and not qt"]]


NO_TESTS = 5                                # pytest's exit code when the selection has no tests


def combined(codes: Sequence[int]) -> int:
    """One exit code for the runs: the first failure, else 0 when any run had tests, else NO_TESTS."""
    bad = [c for c in codes if c not in (0, NO_TESTS)]
    if bad:
        return bad[0]
    return 0 if 0 in codes else NO_TESTS


def run_hidden(argv: Sequence[str], cwd: Optional[str] = None) -> int:
    """argv run on a new private desktop (Windows), its exit code returned; the desktop is closed afterwards and the
    process (with any it started) is ended if this one stops first (a job object that kills on close)."""
    import ctypes
    from ctypes import wintypes as W

    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    u32 = ctypes.WinDLL("user32", use_last_error=True)

    class STARTUPINFOW(ctypes.Structure):
        _fields_ = [("cb", W.DWORD), ("lpReserved", W.LPWSTR), ("lpDesktop", W.LPWSTR), ("lpTitle", W.LPWSTR),
                    ("dwX", W.DWORD), ("dwY", W.DWORD), ("dwXSize", W.DWORD), ("dwYSize", W.DWORD),
                    ("dwXCountChars", W.DWORD), ("dwYCountChars", W.DWORD), ("dwFillAttribute", W.DWORD),
                    ("dwFlags", W.DWORD), ("wShowWindow", W.WORD), ("cbReserved2", W.WORD),
                    ("lpReserved2", ctypes.c_void_p), ("hStdInput", W.HANDLE), ("hStdOutput", W.HANDLE),
                    ("hStdError", W.HANDLE)]

    class PROCESS_INFORMATION(ctypes.Structure):
        _fields_ = [("hProcess", W.HANDLE), ("hThread", W.HANDLE), ("dwProcessId", W.DWORD),
                    ("dwThreadId", W.DWORD)]

    class LIMITS(ctypes.Structure):           # JOBOBJECT_EXTENDED_LIMIT_INFORMATION, only LimitFlags is set
        _fields_ = [("PerProcessUserTimeLimit", ctypes.c_int64), ("PerJobUserTimeLimit", ctypes.c_int64),
                    ("LimitFlags", W.DWORD), ("MinimumWorkingSetSize", ctypes.c_size_t),
                    ("MaximumWorkingSetSize", ctypes.c_size_t), ("ActiveProcessLimit", W.DWORD),
                    ("Affinity", ctypes.c_size_t), ("PriorityClass", W.DWORD), ("SchedulingClass", W.DWORD),
                    ("IoInfo", ctypes.c_uint64 * 6), ("ProcessMemoryLimit", ctypes.c_size_t),
                    ("JobMemoryLimit", ctypes.c_size_t), ("PeakProcessMemoryUsed", ctypes.c_size_t),
                    ("PeakJobMemoryUsed", ctypes.c_size_t)]

    u32.CreateDesktopW.restype = W.HANDLE
    u32.CreateDesktopW.argtypes = [W.LPCWSTR, W.LPCWSTR, ctypes.c_void_p, W.DWORD, W.DWORD, ctypes.c_void_p]
    u32.CloseDesktop.argtypes = [W.HANDLE]
    k32.CreateJobObjectW.restype = W.HANDLE
    k32.CreateJobObjectW.argtypes = [ctypes.c_void_p, W.LPCWSTR]
    k32.SetInformationJobObject.argtypes = [W.HANDLE, ctypes.c_int, ctypes.c_void_p, W.DWORD]
    k32.AssignProcessToJobObject.argtypes = [W.HANDLE, W.HANDLE]
    k32.CreateProcessW.argtypes = [W.LPCWSTR, W.LPWSTR, ctypes.c_void_p, ctypes.c_void_p, W.BOOL, W.DWORD,
                                   ctypes.c_void_p, W.LPCWSTR, ctypes.POINTER(STARTUPINFOW),
                                   ctypes.POINTER(PROCESS_INFORMATION)]
    k32.ResumeThread.argtypes = [W.HANDLE]
    k32.WaitForSingleObject.argtypes = [W.HANDLE, W.DWORD]
    k32.GetExitCodeProcess.argtypes = [W.HANDLE, ctypes.POINTER(W.DWORD)]
    k32.CloseHandle.argtypes = [W.HANDLE]

    def fail() -> OSError:
        return ctypes.WinError(ctypes.get_last_error())

    name = f"tests-{uuid.uuid4().hex}"        # a new desktop for each run, never one another program made
    desk = u32.CreateDesktopW(name, None, None, 0, 0x10000000, None)        # GENERIC_ALL
    if not desk:
        raise fail()
    job = None
    try:
        job = k32.CreateJobObjectW(None, None)
        if not job:
            raise fail()
        limits = LIMITS(LimitFlags=0x2000)    # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
        if not k32.SetInformationJobObject(job, 9, ctypes.byref(limits), ctypes.sizeof(limits)):
            raise fail()
        si = STARTUPINFOW(cb=ctypes.sizeof(STARTUPINFOW), lpDesktop=name)
        pi = PROCESS_INFORMATION()
        line = ctypes.create_unicode_buffer(subprocess.list2cmdline(list(argv)))
        if not k32.CreateProcessW(None, line, None, None, True, 0x4, None, cwd, ctypes.byref(si),   # suspended
                                  ctypes.byref(pi)):
            raise fail()
        try:
            if not k32.AssignProcessToJobObject(job, pi.hProcess):
                raise fail()
            k32.ResumeThread(pi.hThread)
            while k32.WaitForSingleObject(pi.hProcess, 200) == 0x102:       # WAIT_TIMEOUT: Ctrl+C can arrive
                pass
            code = W.DWORD()
            k32.GetExitCodeProcess(pi.hProcess, ctypes.byref(code))
            return int(code.value)
        finally:
            k32.CloseHandle(pi.hThread)
            k32.CloseHandle(pi.hProcess)
    finally:
        if job:
            k32.CloseHandle(job)              # ends the tests if they are still running (Ctrl+C here)
        u32.CloseDesktop(desk)


def main(argv: Sequence[str]) -> int:
    args = list(argv)
    visible = "--visible" in args
    serial = "--serial" in args
    args = [a for a in args if a not in ("--visible", "--serial")]
    codes = []
    for command in pytest_commands(args, serial):
        if sys.platform == "win32" and not visible:
            codes.append(run_hidden(command, ROOT))
        else:
            codes.append(subprocess.call(command, cwd=ROOT))
        if codes[-1] not in (0, NO_TESTS):
            break                           # (the parallel run failed: its report is the one to read)
    return combined(codes)


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1:]))
    except KeyboardInterrupt:
        sys.exit(130)
