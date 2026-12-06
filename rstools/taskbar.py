"""Progress on the app's taskbar button, as Windows' own programs show it (a file copy in Explorer, a download): the
button fills green as a run goes, turns red when a run fails and keeps that until the window is looked at, so a long
run can be followed with the window minimised or behind others.

Windows' ITaskbarList3 is used through ctypes (a COM object; no library is needed). Every call is on the window's own
thread; anything that goes wrong (another Windows, no taskbar) is left silent, as this is only an extra."""
from __future__ import annotations

import sys
import time
from typing import Any, Optional

NO_PROGRESS, INDETERMINATE, NORMAL, ERROR, PAUSED = 0, 1, 2, 4, 8      # TBPFLAG
_STEPS = 1000                                                          # the value is sent as so many thousandths

_list: Any = None                  # the ITaskbarList3 (a COM pointer), made once; False when it cannot be made
_refused_at = 0.0                  # when Windows last refused it
RETRY_AFTER = 60.0                 # seconds before asking again (the app started before Explorer, or it restarted)
_methods: dict = {}
_red: set = set()                  # windows whose button shows a failed run


def _taskbar():
    """The ITaskbarList3, made on first use (None off Windows or when Windows refuses it; asked again a minute
    later, as Explorer may not have been ready)."""
    global _list, _refused_at
    if _list is False and time.monotonic() - _refused_at >= RETRY_AFTER:
        _list = None
    if _list is not None:
        return _list or None
    _list, _refused_at = False, time.monotonic()
    if not sys.platform.startswith("win"):
        return None
    try:
        import ctypes
        from ctypes import wintypes as W
        ole32 = ctypes.WinDLL("ole32")
        ole32.CoInitializeEx(None, 0x2)                                   # (already done by Tk: harmless)

        class GUID(ctypes.Structure):
            _fields_ = [("a", W.DWORD), ("b", W.WORD), ("c", W.WORD), ("d", ctypes.c_ubyte * 8)]

        def guid(text: str) -> GUID:
            out = GUID()
            ole32.CLSIDFromString(ctypes.c_wchar_p(text), ctypes.byref(out))
            return out
        ptr = ctypes.c_void_p()
        hr = ole32.CoCreateInstance(ctypes.byref(guid("{56FDF344-FD6D-11d0-958A-006097C9A090}")), None, 1,
                                    ctypes.byref(guid("{EA1AFB91-9E28-4B86-90E9-9E9F8A5EEFAF}")), ctypes.byref(ptr))
        if hr != 0 or not ptr.value:
            return None
        table = ctypes.cast(ctypes.cast(ptr, ctypes.POINTER(ctypes.c_void_p))[0], ctypes.POINTER(ctypes.c_void_p))
        proto = ctypes.WINFUNCTYPE
        _methods["init"] = proto(ctypes.c_long, ctypes.c_void_p)(table[3])                         # HrInit
        _methods["value"] = proto(ctypes.c_long, ctypes.c_void_p, W.HWND, ctypes.c_ulonglong,
                                  ctypes.c_ulonglong)(table[9])                                    # SetProgressValue
        _methods["state"] = proto(ctypes.c_long, ctypes.c_void_p, W.HWND, ctypes.c_int)(table[10])  # SetProgressState
        if _methods["init"](ptr) != 0:
            return None
        _list = ptr
        return ptr
    except (OSError, AttributeError, ValueError):
        return None


def _hwnd(window) -> Optional[int]:
    """The window's outer (top-level) Windows handle: the one with the taskbar button."""
    try:
        return int(window.tk.call("wm", "frame", window.winfo_toplevel()), 16)
    except Exception:
        return None


def show(window, fraction: Optional[float]):
    """Fill the window's taskbar button to `fraction` (0 to 1), or a moving bar for None (length not known)."""
    show_hwnd(_hwnd(window), fraction)


def failed(window):
    """Show the button full and red: the run failed. It stays until `clear` (the window looked at, or a new run)."""
    failed_hwnd(_hwnd(window))


def has_failed(window) -> bool:
    """True while the window's button shows a failed run (`failed`, and no progress or clear since)."""
    return _hwnd(window) in _red


def clear(window, keep_failed: bool = False):
    """No progress on the button. With `keep_failed`, a failure shown stays (a run that ended well elsewhere, such
    as a Live View refresh, does not take away the red of one that failed while the window was not looked at)."""
    clear_hwnd(_hwnd(window), keep_failed)


# --- the same by the window's Windows handle (the Qt window gives int(window.winId()))
def show_hwnd(hwnd: Optional[int], fraction: Optional[float]):
    bar = _taskbar()
    if bar is None or hwnd is None:
        return
    _red.discard(hwnd)                       # a new run's progress takes the place of a failure shown
    try:
        if fraction is None:
            _methods["state"](bar, hwnd, INDETERMINATE)
        else:
            _methods["state"](bar, hwnd, NORMAL)
            _methods["value"](bar, hwnd, round(min(max(fraction, 0.0), 1.0) * _STEPS), _STEPS)
    except (OSError, ValueError):
        pass


def failed_hwnd(hwnd: Optional[int]):
    bar = _taskbar()
    if bar is None or hwnd is None:
        return
    _red.add(hwnd)
    try:
        _methods["value"](bar, hwnd, _STEPS, _STEPS)
        _methods["state"](bar, hwnd, ERROR)
    except (OSError, ValueError):
        pass


def has_failed_hwnd(hwnd: Optional[int]) -> bool:
    return hwnd in _red


def clear_hwnd(hwnd: Optional[int], keep_failed: bool = False):
    bar = _taskbar()
    if bar is None or hwnd is None or (keep_failed and hwnd in _red):
        return
    _red.discard(hwnd)
    try:
        _methods["state"](bar, hwnd, NO_PROGRESS)
    except (OSError, ValueError):
        pass


def flash(hwnd: Optional[int]) -> bool:
    """Flash the window's taskbar button until it is brought to the front (Windows); False where it cannot."""
    if hwnd is None or not sys.platform.startswith("win"):
        return False
    try:
        import ctypes
        from ctypes import wintypes

        class FlashInfo(ctypes.Structure):
            _fields_ = [("cbSize", wintypes.UINT), ("hwnd", wintypes.HWND), ("dwFlags", wintypes.DWORD),
                        ("uCount", wintypes.UINT), ("dwTimeout", wintypes.DWORD)]
        info = FlashInfo(ctypes.sizeof(FlashInfo), hwnd, 0x3 | 0xC, 0, 0)   # FLASHW_ALL | FLASHW_TIMERNOFG
        ctypes.windll.user32.FlashWindowEx(ctypes.byref(info))
        return True
    except Exception:
        return False
