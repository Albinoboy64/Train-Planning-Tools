"""TrainPlanningTools-cli.exe: the console exe, a small launcher for the app's own command line (4.37.21).

It runs TrainPlanningTools.exe beside it with the same arguments and CLI_ENV set, passes on what it prints (through
pipes, read as UTF-8 and written to this console's own streams, so the text is the same as when the app printed it
itself), waits for it and ends with its exit code. Before 4.37.21 it was a second copy of the whole app (8 MB of the
release zip). The app and every helper process it starts are in a Windows job that ends with this process, so
Ctrl+C or closing the console window stops them all, as before.
"""
from __future__ import annotations

import codecs
import os
import subprocess
import sys
import threading
from typing import BinaryIO, List, Optional, TextIO

APP_EXE = "TrainPlanningTools.exe"
CLI_ENV = "TPT_CLI_PIPE"          # read by TrainPlanningTools.py: print UTF-8 a line at a time, and no arguments
#                                   shows the options


def _job_for(proc: subprocess.Popen) -> Optional[int]:
    """A job holding proc that ends every process in it when its handle closes (when this process ends, however it
    ends). None off Windows or when Windows refuses (proc then runs as an ordinary child)."""
    if sys.platform != "win32":
        return None
    import ctypes
    from ctypes import wintypes

    class Basic(ctypes.Structure):
        _fields_ = [("PerProcessUserTimeLimit", ctypes.c_int64), ("PerJobUserTimeLimit", ctypes.c_int64),
                    ("LimitFlags", wintypes.DWORD), ("MinimumWorkingSetSize", ctypes.c_size_t),
                    ("MaximumWorkingSetSize", ctypes.c_size_t), ("ActiveProcessLimit", wintypes.DWORD),
                    ("Affinity", ctypes.c_size_t), ("PriorityClass", wintypes.DWORD),
                    ("SchedulingClass", wintypes.DWORD)]

    class Extended(ctypes.Structure):
        _fields_ = [("BasicLimitInformation", Basic), ("IoInfo", ctypes.c_uint64 * 6),
                    ("ProcessMemoryLimit", ctypes.c_size_t), ("JobMemoryLimit", ctypes.c_size_t),
                    ("PeakProcessMemoryUsed", ctypes.c_size_t), ("PeakJobMemoryUsed", ctypes.c_size_t)]

    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.CreateJobObjectW.argtypes = [ctypes.c_void_p, wintypes.LPCWSTR]
    kernel.CreateJobObjectW.restype = wintypes.HANDLE
    kernel.CloseHandle.argtypes = [wintypes.HANDLE]
    kernel.SetInformationJobObject.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD]
    kernel.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
    job = kernel.CreateJobObjectW(None, None)
    if not job:
        return None
    info = Extended()
    info.BasicLimitInformation.LimitFlags = 0x2000                    # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
    if (kernel.SetInformationJobObject(job, 9, ctypes.byref(info), ctypes.sizeof(info))      # extended limits
            and kernel.AssignProcessToJobObject(job, int(proc._handle))):                    # type: ignore[attr-defined]
        return job
    kernel.CloseHandle(job)
    return None


def _copy(source: BinaryIO, target: TextIO) -> None:
    """Pass on what the app prints, as it comes (a chunk at a time, decoded as UTF-8 across chunk ends)."""
    decoder = codecs.getincrementaldecoder("utf-8")("replace")
    with source:
        fd = source.fileno()
        while True:
            chunk = os.read(fd, 65536)
            text = decoder.decode(chunk, final=not chunk)
            if text:
                target.write(text)
                target.flush()
            if not chunk:
                return


def run(argv: List[str], exe: str, stdout: TextIO, stderr: TextIO) -> int:
    """Run exe with argv and CLI_ENV; its output goes to stdout and stderr. Its exit code."""
    if not os.path.isfile(exe):
        stderr.write(f"Error: {os.path.basename(exe)} is missing from this folder. Download the app again.\n")
        return 1
    for stream in (stdout, stderr):
        try:
            stream.reconfigure(errors="replace")                      # type: ignore[attr-defined]
        except (AttributeError, ValueError):
            pass
    env = dict(os.environ, **{CLI_ENV: "1"})
    proc = subprocess.Popen([exe, *argv], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                            stderr=subprocess.PIPE, env=env)
    _job = _job_for(proc)                                             # kept open until this process ends
    copies = [threading.Thread(target=_copy, args=(pipe, out), daemon=True)
              for pipe, out in ((proc.stdout, stdout), (proc.stderr, stderr))]
    for t in copies:
        t.start()
    try:
        code = proc.wait()
        for t in copies:
            t.join()
    except KeyboardInterrupt:                                         # Ctrl+C: the app and its helpers end
        proc.kill()
        return 130
    return code


def main() -> int:
    here = os.path.dirname(os.path.abspath(sys.executable))
    return run(sys.argv[1:], os.path.join(here, APP_EXE), sys.stdout, sys.stderr)


if __name__ == "__main__":
    sys.exit(main())
