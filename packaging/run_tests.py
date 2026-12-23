"""Run the tests the quick way: spread over the PC's cores (pytest-xdist) and, on Windows, on a private desktop of
their own, so the windows the tests open never show on the screen (or take the keyboard) while you work.

    python packaging/run_tests.py                       every test (python -m pytest -q tests -n WORKERS)
    python packaging/run_tests.py tests/test_x.py       any pytest arguments; -n 4 sets the number of processes
    python packaging/run_tests.py --visible ...         on your own desktop (to watch a window test)
    python packaging/run_tests.py --serial ...          one process, as plain pytest
    python packaging/run_tests.py --shard 1/2 ...       'tests' narrowed to this runner's share of the test files
                                                        (the workflow's test job runs two shards side by side)
    python packaging/run_tests.py --changed [...]       only the test files that cover what changed since this
                                                        branch left origin/main (packaging/changed_tests.py: the
                                                        files changed, those that import changed code, those that
                                                        name a changed file); the whole suite when the test set-up
                                                        or the pinned packages changed
    python packaging/run_tests.py --save-times A.json B.json
                                                        packaging/test_times.json made again from the per-file
                                                        times GitHub's test shards save (the test-times-* files of
                                                        a run), so --shard shares the files out evenly
    python packaging/run_tests.py --repeat 20 --busy tests/test_qt_x.py
                                                        a new or changed test run 20 times, each in a new random
                                                        order, with the PC kept busy (half its logical cores
                                                        spinning) as GitHub's slower runner is; it says how many
                                                        rounds failed and each failing round's seed

A private desktop is a second desktop in the same Windows session (as the sign-in screen is): the test windows are
made, shown, laid out, focused and closed exactly as on yours (checked: size, position, focus and key presses come
out the same), but nothing is drawn where you can see it. The desktop is closed when the run ends, and the tests are
stopped with this script (Ctrl+C included). Plain `python -m pytest` still runs on your own desktop, as before.

A full run (no test files named), --repeat and --busy take the PC's heavy run lock first (packaging/heavylock.py),
waiting while another project's full suite or build runs; every run goes at below-normal priority."""
from __future__ import annotations

import os
import subprocess
import sys
import uuid
from typing import Dict, List, Optional, Sequence

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from heavylock import BELOW_NORMAL  # noqa: E402  (the test workers inherit it)


MOST_WORKERS = 10                           # measured with the window tests (8-core / 16-thread PC, two rounds
                                            # each): 4 workers 117-129 s, 8 100-106, 10 94-100, 16 104-111


def workers() -> int:
    """The number of test processes: one per logical core, at most MOST_WORKERS (GitHub's runners have 4)."""
    return max(1, min(os.cpu_count() or 1, MOST_WORKERS))


TIMES = os.path.join(ROOT, "packaging", "test_times.json")    # seconds each test file took (summed over its tests)


def test_files() -> List[str]:
    """Every test file, as pytest finds them (tests/test_*.py), in name order."""
    folder = os.path.join(ROOT, "tests")
    return sorted(f"tests/{n}" for n in os.listdir(folder) if n.startswith("test_") and n.endswith(".py"))


def shard(which: int, of: int, files: Optional[Sequence[str]] = None,
          times: Optional[Dict[str, float]] = None) -> List[str]:
    """The test files runner `which` (1 to `of`) runs: every file goes to exactly one runner, the slowest first to
    whichever has least so far (by test_times.json; a file not in it counts as the median). Times out of date only
    make the shares less even, never leave a file out."""
    import json
    import statistics
    files = list(files if files is not None else test_files())
    if times is None:
        try:
            with open(TIMES, encoding="utf-8") as fh:
                times = json.load(fh)
        except (OSError, ValueError):
            times = {}
    known = times or {}
    usual = statistics.median(known.values()) if known else 1.0
    loads = [0.0] * of
    mine: List[str] = []
    for f in sorted(files, key=lambda f: (-known.get(f, usual), f)):
        k = min(range(of), key=lambda i: (loads[i], i))
        loads[k] += known.get(f, usual)
        if k == which - 1:
            mine.append(f)
    return sorted(mine)


def _with_shard(args: List[str]) -> List[str]:
    """--shard K/N taken out of args, and 'tests' (or nothing) replaced by that shard's files."""
    if "--shard" not in args:
        return args
    i = args.index("--shard")
    k, n = (int(x) for x in args[i + 1].split("/"))
    if not 1 <= k <= n:
        raise SystemExit(f"--shard {args[i + 1]}: give K/N with K from 1 to N")
    rest = args[:i] + args[i + 2:]
    picked = shard(k, n)
    if "tests" in rest:
        at = rest.index("tests")
        return rest[:at] + picked + rest[at + 1:]
    return ["-q"] + rest + picked


def pytest_command(args: Sequence[str], serial: bool = False) -> List[str]:
    """The python -m pytest run for the arguments given (or `-q tests`): in parallel (one process per logical core,
    at most MOST_WORKERS) unless -n is given or serial."""
    rest = list(args) or ["-q", "tests"]
    base = [sys.executable, "-m", "pytest"]
    if serial or any(a in ("-n", "--numprocesses") or a.startswith(("-n", "--numprocesses=")) for a in rest):
        return base + rest
    return base + rest + ["-n", str(workers())]


def run_hidden(argv: Sequence[str], cwd: Optional[str] = None, env: Optional[Dict[str, str]] = None,
               home: str = "") -> int:
    """argv run on a new private desktop (Windows), its exit code returned; the desktop is closed afterwards and the
    process (with any it started) is ended if this one stops first (a job object that kills on close). env: more
    variables for that process only. home: a temporary folder made with this prefix for its LOCALAPPDATA and
    APPDATA (never the owner's data), removed afterwards; a TPT_DATA_DIR set in this one's own environment is not
    passed on, as the app would keep its settings there instead (5.0.30: window pictures shared one error log)."""
    if not env and not home:
        return _on_desktop(argv, cwd)
    import shutil
    import tempfile
    folder = tempfile.mkdtemp(prefix=home) if home else ""
    old = dict(os.environ)
    os.environ.update(env or {})
    if folder:
        os.environ.update(LOCALAPPDATA=folder, APPDATA=folder)
        os.environ.pop("TPT_DATA_DIR", None)
    try:
        return _on_desktop(argv, cwd)
    finally:
        os.environ.clear()
        os.environ.update(old)
        if folder:
            shutil.rmtree(folder, ignore_errors=True)


def _on_desktop(argv: Sequence[str], cwd: Optional[str]) -> int:
    """run_hidden's work: the process inherits this one's environment (CreateProcessW is given none of its own)."""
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
    k32.WaitForSingleObject.restype = W.DWORD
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
        if not k32.CreateProcessW(None, line, None, None, True, 0x4 | BELOW_NORMAL, None, cwd,   # suspended
                                  ctypes.byref(si), ctypes.byref(pi)):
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


def _take(args: List[str], flag: str) -> Optional[str]:
    """The value after `flag`, taken out of args (None when the flag is not there)."""
    if flag not in args:
        return None
    i = args.index(flag)
    if i + 1 >= len(args):
        raise SystemExit(f"{flag} needs a number")
    value = args[i + 1]
    del args[i:i + 2]
    return value


def busy_load(count: Optional[int] = None) -> List[subprocess.Popen]:
    """Processes that keep `count` logical cores busy (half of them by default), at the tests' own below-normal
    priority, so the tests run as on a slower PC rather than not at all. End them with end_load."""
    count = count or max(1, (os.cpu_count() or 2) // 2)
    flags = BELOW_NORMAL if sys.platform == "win32" else 0
    return [subprocess.Popen([sys.executable, "-c", "while True: pass"], creationflags=flags,
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL) for _ in range(count)]


def end_load(load: Sequence[subprocess.Popen]) -> None:
    for p in load:
        p.kill()
    for p in load:
        p.wait()


def seed_of(round_no: int, base: int) -> int:
    """Each round's test order seed: different every round, and given so a failing round can be run again."""
    return base + round_no


def repeated(command: List[str], rounds: int, run, base: int, said=print) -> int:
    """The command run `rounds` times (`run` gives each round's exit code), each round in its own random order; 0
    when every round passed, else 1, saying which rounds failed and their seeds."""
    failed = []
    for n in range(1, rounds + 1):
        seed = seed_of(n, base)
        code = run(command + [f"--randomly-seed={seed}"])
        said(f"Round {n} of {rounds}: {'passed' if code == 0 else 'FAILED'} (--randomly-seed={seed})")
        if code != 0:
            failed.append(seed)
    if failed:
        said(f"{len(failed)} of {rounds} rounds failed: run one again with --randomly-seed="
             + ", ".join(str(s) for s in failed) + ".")
        return 1
    said(f"All {rounds} rounds passed.")
    return 0


def full_run(args: Sequence[str]) -> bool:
    """Whether the arguments run the whole suite: no test file or folder named other than 'tests'."""
    return not any(not a.startswith("-") and a.replace("\\", "/").rstrip("/") != "tests"
                   and os.path.exists(os.path.join(ROOT, a.split("::")[0])) for a in args)


def save_times(paths: Sequence[str], out: str = TIMES) -> Dict[str, float]:
    """test_times.json made from the per-file times of one or more runs (tests/conftest.py writes them where
    TPT_TEST_TIMES says): a file in several takes the largest time; files no longer in tests/ are left out."""
    import json
    times: Dict[str, float] = {}
    for p in paths:
        with open(p, encoding="utf-8") as fh:
            for name, secs in json.load(fh).items():
                times[name] = max(times.get(name, 0.0), float(secs))
    present = set(test_files())
    times = {k: round(v, 1) for k, v in sorted(times.items()) if k in present}
    with open(out, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("{\n" + ",\n".join(f"{json.dumps(k)}: {v}" for k, v in times.items()) + "\n}\n")
    return times


def changed_args(args: List[str]) -> Optional[List[str]]:
    """--changed's test files in place of 'tests' (None: nothing to run)."""
    import changed_tests
    import prepush
    files = prepush.changed_files()
    picked = None if files is None else changed_tests.tests_for(files)
    rest = [a for a in args if a != "tests"]
    if picked is None:
        print("Changed: the test set-up, the pinned packages or something unknown (or origin/main is not known): "
              "the whole suite runs.", flush=True)
        return rest + ["tests"]
    if not picked:
        print("Changed: nothing any test covers.", flush=True)
        return None
    print(f"Changed: {len(files or [])} files, covered by {len(picked)} test files.", flush=True)
    return rest + picked


def main(argv: Sequence[str]) -> int:
    from heavylock import HeavyRun
    args = list(argv)
    if args[:1] == ["--save-times"]:
        if len(args) < 2:
            raise SystemExit("--save-times takes the per-file times files of a run (test-times-1.json ...)")
        print(f"{TIMES}: {len(save_times(args[1:]))} test files' times.")
        return 0
    if "--changed" in args:
        args.remove("--changed")
        got = changed_args(args)
        if got is None:
            return 0
        args = got
    visible = "--visible" in args
    serial = "--serial" in args
    busy = "--busy" in args
    args = [a for a in args if a not in ("--visible", "--serial", "--busy")]
    rounds = _take(args, "--repeat")
    if rounds is not None and (not rounds.isdigit() or int(rounds) < 1):
        raise SystemExit("--repeat takes a number of rounds, e.g. --repeat 20")
    full = full_run(args)
    if full and (rounds or busy):
        raise SystemExit("--repeat and --busy are for the tests named (a new or changed test file), not the suite.")
    args = _with_shard(args)
    command = pytest_command(args, serial)
    lock = HeavyRun("test repeated under load" if rounds or busy else "full test suite", "SUITE")
    if full or rounds or busy:
        lock.take()

    def run(cmd: Sequence[str]) -> int:
        if sys.platform == "win32" and not visible:
            return run_hidden(cmd, ROOT)
        return subprocess.call(cmd, cwd=ROOT, creationflags=BELOW_NORMAL if sys.platform == "win32" else 0)
    load = busy_load() if busy else []
    try:
        if rounds:
            return repeated(command, int(rounds), run, int(uuid.uuid4().int % 1_000_000) * 100)
        return run(command)
    finally:
        end_load(load)
        lock.release()


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1:]))
    except KeyboardInterrupt:
        sys.exit(130)
