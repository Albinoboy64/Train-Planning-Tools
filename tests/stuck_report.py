"""What a stuck test was waiting on, beyond its Python stack (Windows only; used by conftest's stuck-test guard).

A test stuck inside the window's own event handling shows nothing above it in faulthandler's dump: the toolkit is
waiting inside Windows. This report adds the main thread's native call stack (module!function+offset, from the exports,
no symbol files needed), the windows Windows marks as not responding (whose process, title, class) and who owns the
clipboard, which together name what the call is waiting for. It runs on its own thread a few seconds before faulthandler
ends the process, and anything it cannot find is left out rather than raised."""
from __future__ import annotations

import sys
import threading
from typing import Callable, List

LEAD = 5.0             # seconds before faulthandler's own dump and exit


def start(stuck_after: float, write: Callable[[str], None]) -> Callable[[], None]:
    """Report after stuck_after - LEAD seconds unless the returned function (cancel) is called first."""
    if sys.platform != "win32" or stuck_after <= LEAD:
        return lambda: None
    main_id = threading.main_thread().native_id
    timer = threading.Timer(stuck_after - LEAD, lambda: _report(main_id, write))
    timer.daemon = True
    timer.start()
    return timer.cancel


def _report(thread_id: int, write: Callable[[str], None]) -> None:
    import os
    lines: List[str] = ["", f"Stuck test (process {os.getpid()}): what the main thread is waiting on"]
    parts = (("native stack", lambda: native_stack(thread_id)), ("windows", hung_windows),
             ("clipboard", clipboard_owner))
    for name, part in parts:
        try:
            lines += part()
        except Exception as exc:               # a report that fails says so and the rest still prints
            lines.append(f"  ({name}: failed, {exc!r})")
    write("\n".join(lines) + "\n")


def native_stack(thread_id: int, most: int = 48) -> List[str]:
    """The thread's native call stack, innermost first."""
    import ctypes
    from ctypes import wintypes as W
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    dbg = ctypes.WinDLL("dbghelp", use_last_error=True)
    k32.OpenThread.restype = W.HANDLE
    k32.GetCurrentProcess.restype = W.HANDLE
    k32.CloseHandle.argtypes = [W.HANDLE]
    k32.GetModuleFileNameW.argtypes = [W.HMODULE, W.LPWSTR, W.DWORD]
    dbg.SymInitializeW.argtypes = [W.HANDLE, W.LPCWSTR, W.BOOL]
    dbg.SymCleanup.argtypes = [W.HANDLE]
    dbg.SymFunctionTableAccess64.restype = ctypes.c_void_p
    dbg.SymFunctionTableAccess64.argtypes = [W.HANDLE, ctypes.c_uint64]
    dbg.SymGetModuleBase64.restype = ctypes.c_uint64
    dbg.SymGetModuleBase64.argtypes = [W.HANDLE, ctypes.c_uint64]
    access = ctypes.WINFUNCTYPE(ctypes.c_void_p, W.HANDLE, ctypes.c_uint64)(dbg.SymFunctionTableAccess64)
    base_of = ctypes.WINFUNCTYPE(ctypes.c_uint64, W.HANDLE, ctypes.c_uint64)(dbg.SymGetModuleBase64)
    dbg.StackWalk64.argtypes = [W.DWORD, W.HANDLE, W.HANDLE, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p,
                                ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p]
    if ctypes.sizeof(ctypes.c_void_p) != 8:
        return ["  (native stack: 64-bit Python only)"]
    proc = k32.GetCurrentProcess()
    dbg.SymSetOptions(0x2 | 0x4)                 # SYMOPT_UNDNAME | SYMOPT_DEFERRED_LOADS
    dbg.SymInitializeW(proc, None, True)
    thread = k32.OpenThread(0x0002 | 0x0008 | 0x0040, False, thread_id)  # suspend/resume, get context, query
    if not thread:
        return [f"  (native stack: thread not opened, error {ctypes.get_last_error()})"]
    raw = ctypes.create_string_buffer(0x4D0 + 16)                       # CONTEXT (x64), 16-byte aligned
    ctx = (ctypes.addressof(raw) + 15) & ~15
    ctypes.c_uint32.from_address(ctx + 0x30).value = 0x10000B            # CONTEXT_FULL
    frame = ctypes.create_string_buffer(512)                             # STACKFRAME64, flat addresses
    pcs: List[int] = []
    # Held only for its registers, through Python's lock: PyDLL calls keep the GIL, so the thread can never be
    # paused while holding it with this one waiting to take it back (a deadlock: the report never came, CI
    # 2026-12-06). The stack is walked after it runs on: a stuck thread has not moved, so it reads the same.
    held = ctypes.PyDLL("kernel32")
    held.SuspendThread.argtypes = held.ResumeThread.argtypes = [W.HANDLE]
    held.GetThreadContext.argtypes = [W.HANDLE, ctypes.c_void_p]
    try:
        held.SuspendThread(thread)
        got = held.GetThreadContext(thread, ctx)
        held.ResumeThread(thread)
        if not got:
            return ["  (native stack: no context)"]
        fa = ctypes.addressof(frame)
        for off, reg in ((0, 0xF8), (32, 0xA0), (48, 0x98)):           # AddrPC=Rip, AddrFrame=Rbp, AddrStack=Rsp
            ctypes.c_uint64.from_address(fa + off).value = ctypes.c_uint64.from_address(ctx + reg).value
            ctypes.c_uint32.from_address(fa + off + 12).value = 3      # AddrModeFlat
        while len(pcs) < most and dbg.StackWalk64(0x8664, proc, thread, fa, ctx, None,
                                                   ctypes.cast(access, ctypes.c_void_p),
                                                   ctypes.cast(base_of, ctypes.c_void_p), None):
            pc = ctypes.c_uint64.from_address(fa).value
            if not pc:
                break
            pcs.append(pc)
    finally:
        k32.CloseHandle(thread)

    class SYMBOL_INFO(ctypes.Structure):
        _fields_ = [("SizeOfStruct", W.ULONG), ("TypeIndex", W.ULONG), ("Reserved", ctypes.c_uint64 * 2),
                    ("Index", W.ULONG), ("Size", W.ULONG), ("ModBase", ctypes.c_uint64), ("Flags", W.ULONG),
                    ("Value", ctypes.c_uint64), ("Address", ctypes.c_uint64), ("Register", W.ULONG),
                    ("Scope", W.ULONG), ("Tag", W.ULONG), ("NameLen", W.ULONG), ("MaxNameLen", W.ULONG),
                    ("Name", ctypes.c_char * 256)]
    dbg.SymFromAddr.argtypes = [W.HANDLE, ctypes.c_uint64, ctypes.POINTER(ctypes.c_uint64),
                                ctypes.POINTER(SYMBOL_INFO)]
    out = ["  Native stack of the main thread (innermost first):"]
    for pc in pcs:
        base = dbg.SymGetModuleBase64(proc, pc)
        module = "?"
        if base:
            buf = ctypes.create_unicode_buffer(260)
            if k32.GetModuleFileNameW(W.HMODULE(base), buf, 260):
                module = buf.value.rsplit("\\", 1)[-1]
        sym = SYMBOL_INFO(SizeOfStruct=88, MaxNameLen=255)
        disp = ctypes.c_uint64(0)
        if dbg.SymFromAddr(proc, pc, ctypes.byref(disp), ctypes.byref(sym)):
            out.append(f"    {module}!{sym.Name.decode(errors='replace')}+0x{disp.value:x}")
        else:
            out.append(f"    {module}+0x{pc - base:x}" if base else f"    0x{pc:x}")
    dbg.SymCleanup(proc)
    return out


def _window_text(hwnd) -> str:
    import ctypes
    u32 = ctypes.windll.user32
    title = ctypes.create_unicode_buffer(200)
    cls = ctypes.create_unicode_buffer(100)
    u32.InternalGetWindowText(hwnd, title, 200)    # (GetWindowText sends a message: a stuck window never answers)
    u32.GetClassNameW(hwnd, cls, 100)
    pid = ctypes.c_ulong(0)
    u32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    return f"process {pid.value}, class {cls.value!r}, title {title.value!r}"


def hung_windows() -> List[str]:
    """Top-level windows of this desktop that Windows marks as not responding."""
    import ctypes
    from ctypes import wintypes as W
    u32 = ctypes.windll.user32
    found: List[str] = []

    @ctypes.WINFUNCTYPE(W.BOOL, W.HWND, W.LPARAM)
    def each(hwnd, _):
        if u32.IsHungAppWindow(hwnd):
            found.append("    " + _window_text(hwnd))
        return True
    u32.EnumWindows(each, 0)
    return ["  Windows not responding:"] + (found or ["    none"])


def clipboard_owner() -> List[str]:
    import ctypes
    u32 = ctypes.windll.user32
    u32.GetClipboardOwner.restype = ctypes.c_void_p
    u32.GetOpenClipboardWindow.restype = ctypes.c_void_p
    owner, held = u32.GetClipboardOwner(), u32.GetOpenClipboardWindow()
    return [f"  Clipboard owner: {_window_text(owner) if owner else 'none'}",
            f"  Clipboard held open by: {_window_text(held) if held else 'nobody'}"]
