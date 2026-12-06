"""The app window's place in the Windows shell, beyond its progress (rstools.taskbar):

* a Stop button in the window's taskbar preview (hover over its taskbar button) while a run goes;
* Windows' own notifications when a run finishes in the background (they go in the notification centre and follow
  Do not disturb), made from a notification-area icon (Shell_NotifyIcon), which needs no registration, so the app
  stays portable; clicking one brings the app to the front.

The app's top-level window is subclassed (its window procedure) to receive the Stop button's click, the shell's
'TaskbarButtonCreated' (Explorer restarted: the button is added again) and the notification icon's messages. That
procedure runs inside Tk's own event handling, where calling Tk again would deadlock, so it makes only Windows calls
and hands what Tk must do to `events` (a queue the window reads). Windows only; elsewhere every call does nothing.
"""
from __future__ import annotations

import sys
from typing import Any, Callable, Dict, List, Optional, Tuple

STOP_ID = 1
_TRAY_MSG = 0x8000 + 0x51                  # WM_APP + 0x51: the notification icon's messages
_state: Dict[str, Any] = {}               # hwnd, old procedure, the callbacks kept alive, the tray state
_STOP_ICONS: Dict[int, Any] = {}          # the Stop button's picture by size in pixels (a screen of each scaling)


def _win():
    """user32, shell32, gdi32 with the prototypes used here (private copies)."""
    if "dll" in _state:
        return _state["dll"]
    import ctypes
    from ctypes import wintypes as W
    u, s, g = ctypes.WinDLL("user32"), ctypes.WinDLL("shell32"), ctypes.WinDLL("gdi32")
    protos: List[Tuple[Any, Any, Any]] = [
            (u.SetWindowLongPtrW, [W.HWND, ctypes.c_int, ctypes.c_void_p], ctypes.c_void_p),
            (u.CallWindowProcW, [ctypes.c_void_p, W.HWND, W.UINT, W.WPARAM, W.LPARAM], ctypes.c_ssize_t),
            (u.RegisterWindowMessageW, [W.LPCWSTR], W.UINT),
            (u.SendMessageW, [W.HWND, W.UINT, W.WPARAM, W.LPARAM], ctypes.c_ssize_t),
            (u.ShowWindow, [W.HWND, ctypes.c_int], W.BOOL), (u.IsIconic, [W.HWND], W.BOOL),
            (u.SetForegroundWindow, [W.HWND], W.BOOL), (u.LoadIconW, [W.HINSTANCE, ctypes.c_void_p], W.HICON),
            (u.CreateIconIndirect, [ctypes.c_void_p], W.HICON), (u.DestroyIcon, [W.HICON], W.BOOL),
            (u.GetDpiForWindow, [W.HWND], W.UINT),
            (s.Shell_NotifyIconW, [W.DWORD, ctypes.c_void_p], W.BOOL),
            (g.CreateDIBSection, [W.HDC, ctypes.c_void_p, W.UINT, ctypes.POINTER(ctypes.c_void_p), W.HANDLE,
                                  W.DWORD], W.HBITMAP),
            (g.CreateBitmap, [ctypes.c_int, ctypes.c_int, W.UINT, W.UINT, ctypes.c_void_p], W.HBITMAP),
            (g.DeleteObject, [W.HGDIOBJ], W.BOOL)]
    for fn, args, res in protos:
        fn.argtypes, fn.restype = args, res
    _state["dll"] = (u, s, g)
    return _state["dll"]


# ------------------------------------------------------------------ the window procedure
def install(hwnd: int, events: Callable[[str], None]) -> bool:
    """Subclass the app's top-level window (`hwnd`, its outer handle); `events` gets 'stop' (the taskbar preview's
    Stop button) from inside the window procedure: it must not call Tk (a queue's put). True when done."""
    if not sys.platform.startswith("win") or _state.get("hwnd"):
        return bool(_state.get("hwnd"))
    try:
        import ctypes
        from ctypes import wintypes as W
        u, _s, _g = _win()
        proto = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, W.HWND, W.UINT, W.WPARAM, W.LPARAM)
        created = u.RegisterWindowMessageW("TaskbarButtonCreated")
        _state["restarted"] = u.RegisterWindowMessageW("TaskbarCreated")     # Explorer started again
        prev = [0]                     # this window's own previous procedure (never another window's, nor none)

        @proto
        def proc(h, msg, wp, lp):
            old = prev[0]
            try:
                handled = _handle(h, msg, wp, lp, created, events)
                if handled is not None:
                    return handled
            except Exception:
                pass
            result = u.CallWindowProcW(old, h, msg, wp, lp) if old else 0
            if msg == 0x0082:                                    # WM_NCDESTROY: this window is gone
                _forget(proc)
            return result
        old = u.SetWindowLongPtrW(hwnd, -4, ctypes.cast(proc, ctypes.c_void_p))   # GWLP_WNDPROC
        if not old:
            return False
        prev[0] = old
        _state.update(hwnd=hwnd, old=old, proc=proc, created=created)
        return True
    except (OSError, AttributeError, ValueError):
        return False


def _forget(proc):
    """The window closed: a new window (the tests make many) can be joined; the procedure itself is kept alive, as
    Windows may still call it while the window goes."""
    _state.setdefault("kept", []).append(proc)
    for key in ("hwnd", "old", "proc", "thumb_added", "thumb_wanted", "tray"):
        _state.pop(key, None)


def _handle(h, msg, wp, lp, created, events) -> Optional[int]:
    """One message to the app's window: the result when it is ours, None to pass it on."""
    if msg == created:                                           # Explorer (re)made the taskbar button
        _state["thumb_added"] = False
        if _state.get("thumb_wanted") is not None:
            _thumb_apply()
        return None
    if msg and msg == _state.get("restarted"):                  # Explorer restarted: the notification icon is
        _state["tray"] = False                                   # gone, so the next notification adds it again
        return None
    if msg == 0x0111 and (wp >> 16) & 0xFFFF == 0x1800 and wp & 0xFFFF == STOP_ID:   # WM_COMMAND, THBN_CLICKED
        events("stop")
        return 0
    if msg == _TRAY_MSG:
        event = lp & 0xFFFF
        if event in (0x0405, 0x0202, 0x0400, 0x0401):             # notification or icon clicked
            u, _s, _g = _win()
            if u.IsIconic(h):
                u.ShowWindow(h, 9)                                # SW_RESTORE
            u.SetForegroundWindow(h)
        return 0
    if msg == 0x0002:                                            # WM_DESTROY: the notification icon goes too
        remove_tray()
    return None


# ------------------------------------------------------------------ the taskbar preview's Stop button
def _stop_icon(size: int):
    """A small Windows-red square on a clear ground: the Stop button's picture (no image file needed)."""
    import ctypes
    from ctypes import wintypes as W
    u, _s, g = _win()

    class BMI(ctypes.Structure):
        _fields_ = [("biSize", W.DWORD), ("biWidth", W.LONG), ("biHeight", W.LONG), ("biPlanes", W.WORD),
                    ("biBitCount", W.WORD), ("biCompression", W.DWORD), ("biSizeImage", W.DWORD),
                    ("biXPelsPerMeter", W.LONG), ("biYPelsPerMeter", W.LONG), ("biClrUsed", W.DWORD),
                    ("biClrImportant", W.DWORD)]

    class ICONINFO(ctypes.Structure):
        _fields_ = [("fIcon", W.BOOL), ("xHotspot", W.DWORD), ("yHotspot", W.DWORD), ("hbmMask", W.HBITMAP),
                    ("hbmColor", W.HBITMAP)]
    bits = ctypes.c_void_p()
    colour = g.CreateDIBSection(None, ctypes.byref(BMI(40, size, -size, 1, 32, 0, 0, 0, 0, 0, 0)), 0,
                                ctypes.byref(bits), None, 0)
    if not colour or not bits.value:
        return None
    pixels = (ctypes.c_uint32 * (size * size)).from_address(bits.value)
    lo, hi = round(size * 0.22), size - round(size * 0.22)
    for y in range(size):
        for x in range(size):
            inside = lo <= x < hi and lo <= y < hi and not ((x in (lo, hi - 1)) and (y in (lo, hi - 1)))
            pixels[y * size + x] = 0xFFC42B1C if inside else 0          # Windows 11's red, rounded corners
    mask = g.CreateBitmap(size, size, 1, 1, None)
    icon = u.CreateIconIndirect(ctypes.byref(ICONINFO(True, 0, 0, mask, colour)))
    g.DeleteObject(colour)
    g.DeleteObject(mask)
    return icon


def _thumb_apply():
    """Add the Stop button (once per taskbar button) or show / hide it, as `thumb_wanted` says. Windows calls only."""
    import ctypes
    from ctypes import wintypes as W
    from rstools import taskbar
    bar, hwnd = taskbar._taskbar(), _state.get("hwnd")
    if bar is None or not hwnd:
        return

    class THUMBBUTTON(ctypes.Structure):
        _fields_ = [("dwMask", W.DWORD), ("iId", W.UINT), ("iBitmap", W.UINT), ("hIcon", W.HICON),
                    ("szTip", W.WCHAR * 260), ("dwFlags", W.DWORD)]
    u, _s, _g = _win()
    size = max(16, round(16 * (u.GetDpiForWindow(hwnd) or 96) / 96))  # the window's screen now (moved since?)
    icons = _STOP_ICONS
    if size not in icons:
        icons[size] = _stop_icon(size)                                # one per size, made once, kept
    flags = 0x2 if _state.get("thumb_wanted") else 0x8               # THBF_DISMISSONCLICK, or THBF_HIDDEN
    button = THUMBBUTTON(0x2 | 0x4 | 0x8, STOP_ID, 0, icons[size], "Stop the run", flags)
    table = ctypes.cast(ctypes.cast(bar, ctypes.POINTER(ctypes.c_void_p))[0], ctypes.POINTER(ctypes.c_void_p))
    index = 16 if _state.get("thumb_added") else 15                  # ThumbBarUpdateButtons / ThumbBarAddButtons
    call = ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, W.HWND, W.UINT, ctypes.c_void_p)(table[index])
    if call(bar, hwnd, 1, ctypes.byref(button)) == 0:
        _state["thumb_added"] = True


def thumb_stop(running: bool):
    """Show the Stop button in the window's taskbar preview while a run goes, hide it after."""
    if not _state.get("hwnd") or _state.get("thumb_wanted") == running:
        return
    _state["thumb_wanted"] = running
    try:
        _thumb_apply()
    except (OSError, ValueError):
        pass


# ------------------------------------------------------------------ Windows notifications
def _notifyicondata(**kw):
    import ctypes
    from ctypes import wintypes as W

    class GUID(ctypes.Structure):
        _fields_ = [("a", W.DWORD), ("b", W.WORD), ("c", W.WORD), ("d", ctypes.c_ubyte * 8)]

    class NOTIFYICONDATAW(ctypes.Structure):
        _fields_ = [("cbSize", W.DWORD), ("hWnd", W.HWND), ("uID", W.UINT), ("uFlags", W.UINT),
                    ("uCallbackMessage", W.UINT), ("hIcon", W.HICON), ("szTip", W.WCHAR * 128),
                    ("dwState", W.DWORD), ("dwStateMask", W.DWORD), ("szInfo", W.WCHAR * 256),
                    ("uVersion", W.UINT), ("szInfoTitle", W.WCHAR * 64), ("dwInfoFlags", W.DWORD),
                    ("guidItem", GUID), ("hBalloonIcon", W.HICON)]
    data = NOTIFYICONDATAW(cbSize=ctypes.sizeof(NOTIFYICONDATAW), hWnd=_state["hwnd"], uID=1)
    for key, value in kw.items():
        setattr(data, key, value)
    return data


def _app_icon(big: bool):
    """The window's own icon (the app's logo), or Windows' plain application icon."""
    u, _s, _g = _win()
    icon = u.SendMessageW(_state["hwnd"], 0x007F, 1 if big else 0, 0) or u.SendMessageW(_state["hwnd"], 0x007F, 2, 0)
    return icon or u.LoadIconW(None, 32512)                         # WM_GETICON; IDI_APPLICATION


def notify(title: str, text: str, ok: bool = True) -> bool:
    """A Windows notification: the run's result. False where it cannot be shown (the app then uses its own corner
    notice). The notification-area icon it needs is added the first time and stays until the app closes, so a
    notification still in the notification centre brings the app to the front when clicked."""
    if not _state.get("hwnd"):
        return False
    try:
        import ctypes
        _u, s, _g = _win()
        from rstools.branding import APP_NAME
        if not _state.get("tray"):
            icon = _notifyicondata(uFlags=0x1 | 0x2 | 0x4, uCallbackMessage=_TRAY_MSG, hIcon=_app_icon(False),
                                   szTip=APP_NAME)
            if not s.Shell_NotifyIconW(0, ctypes.byref(icon)):          # NIM_ADD
                return False
            s.Shell_NotifyIconW(4, ctypes.byref(_notifyicondata(uVersion=4)))     # NIM_SETVERSION: version 4
            _state["tray"] = True
        # NIIF_USER with the app's large icon (a run done) or NIIF_ERROR; quiet hours and Do not disturb kept to
        flags = (0x4 | 0x20 if ok else 0x3) | 0x80
        info = _notifyicondata(uFlags=0x10, szInfoTitle=title[:63], szInfo=(text or " ")[:255], dwInfoFlags=flags,
                               hBalloonIcon=_app_icon(True) if ok else None)
        if s.Shell_NotifyIconW(1, ctypes.byref(info)):                  # NIM_MODIFY
            return True
        _state["tray"] = False                     # the icon is gone (Explorer restarted unseen): add it next time
        return False
    except (OSError, AttributeError, ValueError, KeyError):
        return False


def remove_tray():
    """Take the notification-area icon away (the app closing)."""
    if not _state.get("tray") or not _state.get("hwnd"):
        return
    try:
        import ctypes
        _u, s, _g = _win()
        s.Shell_NotifyIconW(2, ctypes.byref(_notifyicondata()))          # NIM_DELETE
    except (OSError, AttributeError, ValueError):
        pass
    _state["tray"] = False


# ------------------------------------------------------------------ a window that passes its own messages (Qt)
def attach(hwnd: int) -> bool:
    """Join the app's top-level window without subclassing it: for a window whose toolkit hands this module its
    messages itself (the Qt window's nativeEvent calls handle_message). The Stop button and notifications then work
    as with install(). True when done."""
    if not sys.platform.startswith("win") or _state.get("hwnd"):
        return bool(_state.get("hwnd"))
    try:
        u, _s, _g = _win()
        _state["restarted"] = u.RegisterWindowMessageW("TaskbarCreated")
        _state.update(hwnd=hwnd, created=u.RegisterWindowMessageW("TaskbarButtonCreated"))
        return True
    except (OSError, AttributeError, ValueError):
        return False


def handle_message(msg: int, wp: int, lp: int, events: Callable[[str], None]) -> Optional[int]:
    """One message to the attached window (attach): the result when it is this module's, None to let the toolkit
    handle it. `events` gets 'stop' (the taskbar preview's Stop button)."""
    hwnd = _state.get("hwnd")
    if not hwnd:
        return None
    result = _handle(hwnd, msg, wp, lp, _state.get("created"), events)
    if msg == 0x0082:                                            # WM_NCDESTROY: the window is gone
        detach()
    return result


def detach() -> None:
    """The attached window closed: a new one (the tests make many) can be attached."""
    for key in ("hwnd", "old", "proc", "thumb_added", "thumb_wanted", "tray", "created"):
        _state.pop(key, None)
