"""This PC's processor cores, threads and memory, and how many helpers a job is given: one rule for every tool.

threads() is how many the app may run at once (logical processors, less any Windows keeps from it); cores() the
physical cores among them. A tool's helpers get every thread but one, which is left for the window: the helper
processes run below normal priority, so the PC stays easy to use while they work. Where each helper needs a lot of
memory, only as many are started as free memory holds (helpers(..., mb_each=...)).

Measured on a Ryzen 7 7800X3D (8 cores, 16 threads): reading seven real track diagram books took 19 s with 8
helpers and 16 s with 15 (rstools.trackmap.pdfmap)."""
from __future__ import annotations

import functools
import os
import sys
from typing import Optional

MEMORY_SHARE = 0.7                  # the share of free memory helpers may take between them
LEAST_MB = 300                      # what a helper process takes at the least (Python and the app's code)


@functools.lru_cache(maxsize=1)
def threads() -> int:
    """The logical processors this process may use (Windows' processor groups and any limit set on the app
    included), at least 1."""
    count = getattr(os, "process_cpu_count", os.cpu_count)()
    return max(1, count or 1)


@functools.lru_cache(maxsize=1)
def cores() -> int:
    """The physical cores among threads() (each may run two threads at once), at least 1; threads() when Windows
    cannot say."""
    got = _physical() if sys.platform == "win32" else None
    return max(1, min(got or threads(), threads()))


def _physical() -> Optional[int]:
    """Physical cores from GetLogicalProcessorInformationEx (RelationProcessorCore records), None on failure."""
    import ctypes
    from ctypes import wintypes
    try:
        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        call = kernel.GetLogicalProcessorInformationEx
        call.argtypes = [ctypes.c_int, ctypes.c_void_p, ctypes.POINTER(wintypes.DWORD)]
        call.restype = wintypes.BOOL
        size = wintypes.DWORD(0)
        call(0, None, ctypes.byref(size))                # (0: RelationProcessorCore; first asks for the size)
        if not size.value or size.value > 1 << 20:
            return None
        buf = ctypes.create_string_buffer(size.value)
        if not call(0, buf, ctypes.byref(size)):
            return None
        count, at = 0, 0
        while at + 8 <= size.value:                      # (each record: relationship DWORD, size DWORD, ...)
            length = int.from_bytes(buf.raw[at + 4:at + 8], "little")
            if length <= 0:
                break
            count += 1
            at += length
        return count or None
    except (OSError, AttributeError, ValueError):
        return None


def memory_mb() -> tuple:
    """(total, free) memory in MB; (None, None) when it cannot be told."""
    try:
        if os.name == "nt":
            import ctypes

            from rstools import winapi

            class Status(ctypes.Structure):
                _fields_ = [("length", ctypes.c_ulong), ("load", ctypes.c_ulong), ("total", ctypes.c_ulonglong),
                            ("free", ctypes.c_ulonglong), ("page_total", ctypes.c_ulonglong),
                            ("page_free", ctypes.c_ulonglong), ("virtual_total", ctypes.c_ulonglong),
                            ("virtual_free", ctypes.c_ulonglong), ("extended", ctypes.c_ulonglong)]
            st = Status()
            st.length = ctypes.sizeof(Status)
            if winapi.dll("kernel32").GlobalMemoryStatusEx(ctypes.byref(st)):
                return int(st.total // 2 ** 20), int(st.free // 2 ** 20)
            return None, None
        total = free = None
        with open("/proc/meminfo") as fh:
            for line in fh:
                if line.startswith("MemTotal:"):
                    total = int(line.split()[1]) // 1024
                elif line.startswith("MemAvailable:"):
                    free = int(line.split()[1]) // 1024
        return total, free
    except (OSError, ValueError, AttributeError):
        return None, None


def helpers(jobs: Optional[int] = None, mb_each: float = 0.0, most: Optional[int] = None) -> int:
    """How many helpers (processes or threads) to run `jobs` jobs on: every thread but one (left for the window),
    no more than there are jobs, nor than `most`, nor (mb_each: MB each needs) than free memory holds; at least 1."""
    got = max(1, threads() - 1)
    if jobs is not None:
        got = min(got, max(1, jobs))
    if most is not None:
        got = min(got, max(1, most))
    if mb_each > 0:
        free = memory_mb()[1]
        if free:
            got = min(got, max(1, int(MEMORY_SHARE * free // max(mb_each, LEAST_MB))))
    return got


def describe() -> str:
    """This PC's processor as the speed check names it: '8 cores, 16 threads'."""
    from rstools.naming import plural
    c, t = cores(), threads()
    return plural(c, "core") if c == t else f"{plural(c, 'core')}, {plural(t, 'thread')}"


__all__ = ["cores", "describe", "helpers", "memory_mb", "threads"]
