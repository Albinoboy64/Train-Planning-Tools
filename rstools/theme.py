"""Appearance of the Train Planning Tools window: theme, fonts and text size.

Every mode (light, dark, high contrast) uses ttk's 'clam' theme recoloured from one palette, so every tab,
box and button matches, with the same flat look on Windows and elsewhere.
'Follow Windows' reads the Windows app theme and high-contrast setting (no admin rights needed) and
keeps following them.

Fonts are the ones Windows itself uses: Segoe UI Variable (Windows 11) or Segoe UI for text, and
Cascadia Mono or Consolas for logs. Every widget uses a named font, so changing the text size resizes
the whole window at once.
"""
from __future__ import annotations

import sys
import time
from contextlib import contextmanager
from functools import lru_cache
import tkinter as tk
from typing import Any, Callable, Dict, List, Literal, Optional, Sequence, Tuple
from tkinter import ttk

MODES = {"system": "Follow Windows", "light": "Light", "dark": "Dark", "contrast": "High contrast"}
TEXT_SIZES = {"small": ("Small", 0.9), "normal": ("Normal", 1.0), "large": ("Large", 1.2),
              "xlarge": ("Extra large", 1.45)}
BASE_PT = 9                     # Windows' standard UI text size

PALETTES = {
    "light": {"bg": "#F3F3F3", "panel": "#FDFDFD", "fg": "#1B1B1B", "muted": "#5A5A5A", "field": "#FFFFFF",
              "border": "#C4C4C4", "accent": "#0F6CBD", "accent_fg": "#FFFFFF", "hover": "#E5E5E5",
              "select": "#CCE4F7", "disabled": "#A0A0A0", "warn": "#9C5700", "error": "#C00000",
              "ok": "#0B6A0B", "tip": "#FFFFE1", "trough": "#E1E1E1",
              "d_changed": "#FFF2CC", "d_added": "#E2EFDA", "d_removed": "#F8D7DA", "d_issue": "#FCE4D6",
              "d_muted": "#8A8A8A",
              # Windows 11 controls (drawn by _controls): button face, edge, hover and pressed, a text box's
              # hover and bottom line, the accent button's hover and pressed, scrollbar thumbs, cards, and
              # a table's shaded rows and the row under the pointer
              "control": "#FDFDFD", "control_edge": "#CFCFCF", "control_hover": "#F4F4F4",
              "control_press": "#EBEBEB", "field_hover": "#FAFAFA", "input_line": "#8A8A8A",
              "accent_hover": "#1A75C2", "accent_press": "#3C86C6", "thumb": "#A0A0A0", "thumb_hot": "#6E6E6E",
              "card": "#FBFBFB", "card_edge": "#E2E2E2", "row_alt": "#F7F7F7", "row_hover": "#EDEDED",
              "hint": "#5A5A5A"},           # the grey hint in an empty box (widgets.Placeholder, the log)
    "dark": {"bg": "#202020", "panel": "#2B2B2B", "fg": "#F0F0F0", "muted": "#ABABAB", "field": "#1A1A1A",
             "border": "#4A4A4A", "accent": "#4CC2FF", "accent_fg": "#000000", "hover": "#3A3A3A",
             "select": "#1F4E79", "disabled": "#6E6E6E", "warn": "#FFB454", "error": "#FF7B72",
             "ok": "#7EE787", "tip": "#2D2D30", "trough": "#2E2E2E",
             "d_changed": "#4D4119", "d_added": "#1F3D24", "d_removed": "#4A1F24", "d_issue": "#4D2E17",
             "d_muted": "#7E7E7E",
             "control": "#2D2D2D", "control_edge": "#404040", "control_hover": "#363636",
             "control_press": "#272727", "field_hover": "#212121", "input_line": "#9A9A9A",
             "accent_hover": "#47B1E8", "accent_press": "#42A1D2", "thumb": "#8A8A8A", "thumb_hot": "#C5C5C5",
             "card": "#2B2B2B", "card_edge": "#3A3A3A", "row_alt": "#212121", "row_hover": "#2E2E2E",
             "hint": "#ABABAB"},
    # Windows 'High Contrast Black' colours: white on black, yellow links and focus, cyan selection
    "contrast": {"bg": "#000000", "panel": "#000000", "fg": "#FFFFFF", "muted": "#FFFFFF", "field": "#000000",
                 "border": "#FFFFFF", "accent": "#FFFF00", "accent_fg": "#000000", "hover": "#1A1A1A",
                 "select": "#1AEBFF", "select_fg": "#000000", "disabled": "#3FF23F", "warn": "#FFFF00",
                 "error": "#FF8080", "ok": "#3FF23F", "tip": "#000000", "trough": "#000000",
                 "d_changed": "#4D4100", "d_added": "#003D14", "d_removed": "#5C0011", "d_issue": "#5C2E00",
                 "d_muted": "#C0C0C0",
                 "control": "#000000", "control_edge": "#FFFFFF", "control_hover": "#1A1A1A",
                 "control_press": "#1AEBFF", "field_hover": "#000000", "input_line": "#FFFFFF",
                 "accent_hover": "#FFFF00", "accent_press": "#1AEBFF", "thumb": "#FFFFFF", "thumb_hot": "#FFFF00",
                 "card": "#000000", "card_edge": "#FFFFFF", "row_alt": "#000000", "row_hover": "#1A1A1A",
                 "hint": "#C0C0C0"},        # silver and in italics: set apart from typed (white) text
}
_UI_FAMILIES = ("Segoe UI Variable Text", "Segoe UI", "Helvetica Neue", "Noto Sans", "DejaVu Sans")
_MONO_FAMILIES = ("Cascadia Mono", "Consolas", "Menlo", "Noto Sans Mono", "DejaVu Sans Mono")
FONT = "TkDefaultFont"          # family name, set by setup_fonts()
MONO = ""                       # fixed-width family, set by setup_fonts()


_FAMILIES: Dict[str, str] = {}          # the installed font families (casefolded -> name), listed once


def _first_family(root, wanted) -> str:
    """The first of `wanted` that is installed. Tk lists every installed font, which takes a noticeable moment on
    a PC with many fonts, so the list is made once for the whole session."""
    from tkinter import font
    if not _FAMILIES:
        _FAMILIES.update({f.casefold(): f for f in font.families(root)})
    return next((_FAMILIES[w.casefold()] for w in wanted if w.casefold() in _FAMILIES), "")


def setup_fonts(root: tk.Tk, size: str = "normal"):
    """Point Tk's standard fonts at the Windows UI fonts, at the chosen text size, and create the
    app's named fonts (AppBold, AppHead, AppTitle, AppRun, AppLink, AppSmall). Named fonts update
    every widget that uses them, so this can be called again to change the size."""
    from tkinter import font
    global FONT, MONO
    scale = TEXT_SIZES.get(size, TEXT_SIZES["normal"])[1]
    pt = lambda n: max(7, round(n * scale))
    if FONT == "TkDefaultFont":
        FONT = _first_family(root, _UI_FAMILIES) or font.nametofont("TkDefaultFont", root).actual("family")
    if not MONO:
        MONO = _first_family(root, _MONO_FAMILIES) or font.nametofont("TkFixedFont", root).actual("family")
    mono = MONO
    for name in ("TkDefaultFont", "TkTextFont", "TkMenuFont", "TkHeadingFont", "TkCaptionFont",
                 "TkSmallCaptionFont", "TkIconFont", "TkTooltipFont"):
        try:
            font.nametofont(name, root).configure(family=FONT, size=pt(BASE_PT), weight="normal")
        except tk.TclError:
            pass
    font.nametofont("TkFixedFont", root).configure(family=mono, size=pt(BASE_PT))
    named: Dict[str, Tuple[int, Literal["normal", "bold"], bool]] = {
        "AppBold": (BASE_PT, "bold", False), "AppHead": (14, "bold", False), "AppTitle": (15, "bold", False),
        "AppRun": (11, "bold", False), "AppLink": (BASE_PT, "bold", True), "AppSmall": (BASE_PT, "normal", False),
        "AppNotice": (10, "bold", False), "AppNoticeSmall": (8, "normal", False),
        "AppLarge": (12, "normal", False), "AppHint": (BASE_PT, "normal", False)}
    for name, (size_pt, weight, underline) in named.items():
        slant: Literal["roman", "italic"] = "italic" if name == "AppHint" else "roman"
        if name in font.names(root):
            font.nametofont(name, root).configure(family=FONT, size=pt(size_pt), weight=weight, underline=underline,
                                                  slant=slant)
        else:                       # kept on the window: Tk deletes a named font when its Python object goes
            root.__dict__.setdefault("_app_fonts", []).append(
                font.Font(root, name=name, family=FONT, size=pt(size_pt), weight=weight, underline=underline,
                          slant=slant))
    return scale


def row_height(root) -> int:
    """Table row height that fits the current text size."""
    from tkinter import font
    return font.nametofont("TkDefaultFont", root).metrics("linespace") + 6


# --------------------------------------------------------------------------- display scaling (DPI)
BASE_DPI = 96                  # Windows' 100% scaling


_WIN = None


def win():
    """user32, shcore and dwmapi with their argument and return types declared, as private copies (so other code
    calling the same functions is not affected). Without the types, ctypes passes and returns window and display
    handles as 32-bit numbers, which can cut a 64-bit handle short. Raises OSError / AttributeError off Windows."""
    global _WIN
    if _WIN is None:
        import ctypes
        from ctypes import wintypes
        user32, shcore = ctypes.WinDLL("user32"), ctypes.WinDLL("shcore")
        dwm = ctypes.WinDLL("dwmapi")
        protos: List[Tuple[Any, Any, Any]] = [
            (user32.GetAncestor, [wintypes.HWND, wintypes.UINT], wintypes.HWND),
            (user32.GetParent, [wintypes.HWND], wintypes.HWND),
            (user32.GetDpiForWindow, [wintypes.HWND], wintypes.UINT),
            (user32.MonitorFromWindow, [wintypes.HWND, wintypes.DWORD], wintypes.HMONITOR),
            (user32.MonitorFromPoint, [wintypes.POINT, wintypes.DWORD], wintypes.HMONITOR),
            (user32.GetMonitorInfoW, [wintypes.HMONITOR, ctypes.c_void_p], wintypes.BOOL),
            (user32.SendMessageW, [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM],
             ctypes.c_ssize_t),
            (user32.RedrawWindow, [wintypes.HWND, ctypes.c_void_p, ctypes.c_void_p, wintypes.UINT], wintypes.BOOL),
            (user32.EnumDisplayMonitors, [wintypes.HDC, ctypes.c_void_p, ctypes.c_void_p, wintypes.LPARAM],
             wintypes.BOOL),
            (shcore.GetDpiForMonitor, [wintypes.HMONITOR, ctypes.c_int, ctypes.POINTER(wintypes.UINT),
                                       ctypes.POINTER(wintypes.UINT)], ctypes.c_long),
            (dwm.DwmSetWindowAttribute, [wintypes.HWND, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD],
             ctypes.c_long),
        ]
        for fn, args, res in protos:
            fn.argtypes, fn.restype = args, res
        _WIN = (user32, shcore, dwm)
    return _WIN


def enable_dpi_awareness():
    """Per-monitor DPI awareness (call before the first window): Windows then draws the app sharply at each
    display's own scaling instead of stretching a 100% image (blurry on a 4K laptop next to a 1440p monitor)."""
    if not sys.platform.startswith("win"):
        return
    import ctypes
    try:
        if ctypes.windll.user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4)):   # per monitor, v2
            return
    except (AttributeError, OSError):
        pass
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)                               # per monitor
        return
    except (AttributeError, OSError):
        pass
    try:
        ctypes.windll.user32.SetProcessDPIAware()
    except (AttributeError, OSError):
        pass


def window_dpi(root) -> int:
    """The DPI of the display the window is on (96 at 100% scaling, 192 at 200%)."""
    if sys.platform.startswith("win"):
        try:
            user32 = win()[0]
            hwnd = user32.GetAncestor(root.winfo_id(), 2)                           # GA_ROOT: the frame
            dpi = user32.GetDpiForWindow(hwnd)
            if dpi:
                return int(dpi)
        except (AttributeError, OSError, tk.TclError):
            pass
    try:
        return int(round(root.winfo_fpixels("1i")))
    except tk.TclError:
        return BASE_DPI


@contextmanager
def freeze_redraw(root, frame: bool = True, repaint: Sequence[Any] = ()):
    """On Windows, hold the painting of the window's contents while it is rescaled and repaint the whole window once
    at the end. Painting is held on the Tk client window only, never on the top-level frame: a frame that is held
    while it is moved to another display can stay black or see-through until something repaints it. With `frame`
    False (a change of page) only the contents are repainted: the title and menu bars have not changed, and
    repainting them would make them flash. With `repaint` (a change of page) only those widgets are repainted,
    with no erase: Windows otherwise sends every control in the window an erase and a paint message (about
    0.1 ms each on a planning workstation, 15 ms for Stock Tools), and Tk ignores the erase. The caller draws
    whatever else was waiting first, so nothing outside them is left half-drawn. Does nothing elsewhere, and
    painting is always switched back on (and the window repainted) even when the rescale fails."""
    client = top = 0
    if sys.platform.startswith("win"):
        try:
            user32 = win()[0]
            client = root.winfo_id()
            top = user32.GetAncestor(client, 2) or 0                                 # GA_ROOT: the frame
            if client:
                user32.SendMessageW(client, 0x000B, 0, 0)                          # WM_SETREDRAW off
        except (AttributeError, OSError, tk.TclError):
            client = 0
    try:
        yield
    finally:
        if client:
            try:
                user32 = win()[0]
                user32.SendMessageW(client, 0x000B, 1, 0)                          # WM_SETREDRAW on
                # RDW_INVALIDATE | RDW_ERASE | RDW_ALLCHILDREN | RDW_FRAME | RDW_UPDATENOW
                if repaint:                                                         # RDW_INVALIDATE | ALLCHILDREN
                    for widget in repaint:                                          # | UPDATENOW
                        try:
                            user32.RedrawWindow(widget.winfo_id(), None, None, 0x1 | 0x80 | 0x100)
                        except tk.TclError:                                         # closed meanwhile
                            pass
                elif frame:
                    user32.RedrawWindow(top or client, None, None, 0x1 | 0x4 | 0x80 | 0x400 | 0x100)
                else:                                                               # the same, contents only
                    user32.RedrawWindow(client, None, None, 0x1 | 0x4 | 0x80 | 0x100)
            except (AttributeError, OSError):
                pass


def px(widget, n: float) -> int:
    """n pixels at 100% scaling and normal text size, as pixels on the window's display at the chosen text size
    (the main window keeps the factor as `ui_scale`)."""
    try:
        scale = getattr(widget.nametowidget("."), "ui_scale", 1.0)
    except (tk.TclError, KeyError, AttributeError):
        scale = 1.0
    return int(round(n * scale))


_GAPS = ("padx", "pady", "ipadx", "ipady")


def _pixels(value) -> Tuple[int, ...]:
    """A Tk distance option ('8', '0 8', (0, 8)) as whole pixels."""
    parts = value if isinstance(value, (tuple, list)) else str(value).split()
    return tuple(int(round(float(str(p)))) for p in parts)


def scale_spacing(widget, scale: float):
    """The widget's gaps (grid / pack padx, pady, ipadx, ipady) and a ttk.Frame's padding as written for 100%
    scaling and normal text, grown by `scale` (the display's scaling times the text size). The first call keeps the
    values as written, so calling it again for another scale never compounds. Label frames are left alone: the
    compact layout sets their padding itself."""
    try:
        manager = widget.winfo_manager()
        frame = widget.winfo_class() == "TFrame"
    except tk.TclError:
        return
    if manager not in ("grid", "pack") and not frame:
        return                                   # not placed yet (or hidden for a mode): nothing kept until it is
    base = widget.__dict__.get("_base_gaps")
    if base is None or ("gaps" not in base and manager in ("grid", "pack")):
        base = dict(base or {})
        try:
            if manager in ("grid", "pack"):
                info = widget.grid_info() if manager == "grid" else widget.pack_info()
                base["gaps"] = {k: _pixels(info[k]) for k in _GAPS if k in info and any(_pixels(info[k]))}
            if frame and "padding" not in base:
                pad = str(widget.cget("padding")).strip()
                base["padding"] = _pixels(widget.cget("padding")) if pad else ()
        except (tk.TclError, ValueError):
            return
        widget._base_gaps = base
    grown = {k: tuple(int(round(v * scale)) for v in vals) for k, vals in base.get("gaps", {}).items()}
    try:
        if base.get("padding"):
            widget.configure(padding=tuple(int(round(v * scale)) for v in base["padding"]))
        if grown and manager == "grid":
            widget.grid_configure(**{k: v if len(v) > 1 else v[0] for k, v in grown.items()})
        elif grown and manager == "pack":
            widget.pack_configure(**{k: v if len(v) > 1 else v[0] for k, v in grown.items()})
    except tk.TclError:
        pass


def _monitor_info():
    """Windows' MONITORINFO structure (made once, on first use: ctypes is only loaded on Windows)."""
    global _MONITORINFO
    if _MONITORINFO is None:
        import ctypes
        from ctypes import wintypes

        class MONITORINFO(ctypes.Structure):
            _fields_ = [("cbSize", wintypes.DWORD), ("rcMonitor", wintypes.RECT), ("rcWork", wintypes.RECT),
                        ("dwFlags", wintypes.DWORD)]
        _MONITORINFO = MONITORINFO
    return _MONITORINFO


_MONITORINFO: Any = None


def work_area(root):
    """(left, top, right, bottom) of the work area (no taskbar) of the display the window is on, or None."""
    if not sys.platform.startswith("win"):
        return None
    try:
        import ctypes

        user32 = win()[0]
        hwnd = user32.GetAncestor(root.winfo_id(), 2)
        mon = user32.MonitorFromWindow(hwnd, 2)                                      # nearest display
        info = _monitor_info()()
        info.cbSize = ctypes.sizeof(info)
        if user32.GetMonitorInfoW(mon, ctypes.byref(info)):
            r = info.rcWork
            return r.left, r.top, r.right, r.bottom
    except (AttributeError, OSError, tk.TclError):
        pass
    return None


def screen_area(widget):
    """(left, top, right, bottom) of the display a widget's window is on: its work area on Windows, else the
    screen."""
    try:
        area = work_area(widget.winfo_toplevel())
    except tk.TclError:
        area = None
    if area:
        return area
    return 0, 0, widget.winfo_screenwidth(), widget.winfo_screenheight() - 40


def rescaled_size(width: int, height: int, ratio: float, area=None):
    """A window's size after moving to a display with `ratio` times the scaling (the same physical size),
    kept inside the display's work area when it is known."""
    w, h = int(round(width * ratio)), int(round(height * ratio))
    if area:
        w = min(w, area[2] - area[0])
        h = min(h, area[3] - area[1])
    return max(w, 200), max(h, 150)


def place_window(x: int, y: int, w: int, h: int, need_w: int, need_h: int, area, frame=(0, 0)):
    """Where the window goes after a scaling change: at least as big as its content needs (so nothing is cut
    off), never bigger than the display's work area, and moved back inside it if it now sticks out.
    (x, y) is the window frame's top-left, (w, h) its inside size, `frame` the extra width / height of the
    border and title bar, `area` the work area (left, top, right, bottom). Returns (x, y, w, h)."""
    left, top, right, bottom = area
    fw, fh = frame
    w = max(200, min(max(w, need_w), right - left - fw))
    h = max(150, min(max(h, need_h), bottom - top - fh))
    x = max(left, min(x, right - w - fw))
    y = max(top, min(y, bottom - h - fh))
    return x, y, w, h


Area = Tuple[int, int, int, int]


def over(box: Area, size: Tuple[int, int], area: Area, frame: int = 40) -> Tuple[int, int]:
    """Where a dialog of `size` goes over its main window `box` (x, y, width, height): centred across it, a third
    of the way down, and kept inside the work area `area` (left, top, right, bottom); `frame` leaves room for the
    title bar and border."""
    x0, y0, bw, bh = box
    w, h = size
    left, top, right, bottom = area
    x = x0 + (bw - w) // 2
    y = y0 + max(0, (bh - h) // 3)
    return max(left, min(x, right - w)), max(top, min(y, bottom - h - frame))


def place_over(win, master, size: Optional[Tuple[int, int]] = None):
    """Show a new dialog or window over the main window, on the display the main window is on (audit 2: Windows
    put each one at the top-left of the main display, even with the app on another). `size` when the window was
    given one (else the size its content asks for). Call it once the window is built: it is hidden while it is
    measured, so it never shows at the corner first. A main window not shown (minimised or hidden) is left alone."""
    try:
        top = master.winfo_toplevel()
        if not top.winfo_viewable():
            return
        win.withdraw()
        win.update_idletasks()
        w, h = size or (win.winfo_reqwidth(), win.winfo_reqheight())
        box = (top.winfo_rootx(), top.winfo_rooty(), top.winfo_width(), top.winfo_height())
        x, y = over(box, (w, h), screen_area(top))
        win.geometry(f"+{x}+{y}")
        win.deiconify()
    except tk.TclError:
        pass


def pick_display(point: Tuple[int, int], displays: Sequence[Tuple[Area, int]]) -> Optional[Tuple[Area, int]]:
    """The (work area, dpi) of the display a point is on, else the nearest one (None if there are none). The
    centre of a window decides which display it is on, so a window sticking out over two displays is not
    taken for each in turn."""
    if not displays:
        return None
    x, y = point

    def gap(item) -> int:
        (left, top, right, bottom), _dpi = item
        dx = max(left - x, 0, x - right + 1)
        dy = max(top - y, 0, y - bottom + 1)
        return dx * dx + dy * dy
    return min(displays, key=gap)


def displays() -> List[Tuple[Area, int]]:
    """(work area, dpi) of every display on Windows (empty elsewhere or on error)."""
    if not sys.platform.startswith("win"):
        return []
    try:
        import ctypes
        from ctypes import wintypes

        found: List[Tuple[Area, int]] = []
        user32, shcore, _dwm = win()
        proc = ctypes.WINFUNCTYPE(ctypes.c_int, wintypes.HMONITOR, wintypes.HDC, ctypes.POINTER(wintypes.RECT),
                                  wintypes.LPARAM)

        def each(hmon, _hdc, _rect, _data):
            info = _monitor_info()()
            info.cbSize = ctypes.sizeof(info)
            x, y = ctypes.c_uint(), ctypes.c_uint()
            if (user32.GetMonitorInfoW(hmon, ctypes.byref(info))
                    and shcore.GetDpiForMonitor(hmon, 0, ctypes.byref(x), ctypes.byref(y)) == 0):
                r = info.rcWork
                found.append(((r.left, r.top, r.right, r.bottom), int(x.value)))
            return 1
        user32.EnumDisplayMonitors(None, None, proc(each), 0)
        return found
    except (AttributeError, OSError, ValueError):
        return []


def display_of_window(root) -> Optional[Tuple[Area, int]]:
    """(work area, dpi) of the display the centre of the window is on, or None where that cannot be read."""
    try:
        point = (root.winfo_rootx() + root.winfo_width() // 2, root.winfo_rooty() + root.winfo_height() // 2)
    except tk.TclError:
        return None
    return pick_display(point, displays())


class RescaleGuard:
    """Keeps a window from rescaling over and over while it is moved between displays. After a rescale the
    window is left alone for `quiet` seconds (unless the mouse is pressed again: a new drag), and never rescaled
    more than `most` times in `window` seconds, whatever Windows reports about its scaling."""

    def __init__(self, quiet: float = 1.5, most: int = 2, window: float = 3.0, clock=time.monotonic):
        self.quiet, self.most, self.window, self.clock = quiet, most, window, clock
        self.times: List[float] = []
        self.dragged = True                         # a drag since the last rescale (true until the first one)
        self.refused = 0

    def mouse(self, held: bool):
        if held:
            self.dragged = True

    def allow(self) -> bool:
        now = self.clock()
        self.times = [t for t in self.times if now - t < self.window]
        if self.times and not self.dragged and now - self.times[-1] < self.quiet:
            self.refused += 1
            return False
        if len(self.times) >= self.most:
            self.refused += 1
            return False
        return True

    def done(self):
        self.times.append(self.clock())
        self.dragged = False


def mouse_held() -> bool:
    """True while a mouse button is held down (Windows: the window is still being dragged)."""
    if not sys.platform.startswith("win"):
        return False
    try:
        import ctypes
        state = ctypes.windll.user32.GetAsyncKeyState
        return bool(state(0x01) & 0x8000 or state(0x02) & 0x8000)          # left / right button
    except (AttributeError, OSError):
        return False


def windows_high_contrast() -> bool:
    """True when Windows high-contrast mode is on."""
    if not sys.platform.startswith("win"):
        return False
    try:
        import ctypes

        class HIGHCONTRAST(ctypes.Structure):
            _fields_ = [("cbSize", ctypes.c_uint), ("dwFlags", ctypes.c_uint), ("lpszDefaultScheme", ctypes.c_wchar_p)]
        hc = HIGHCONTRAST()
        hc.cbSize = ctypes.sizeof(HIGHCONTRAST)
        if ctypes.windll.user32.SystemParametersInfoW(0x0042, hc.cbSize, ctypes.byref(hc), 0):   # SPI_GETHIGHCONTRAST
            return bool(hc.dwFlags & 1)                                                         # HCF_HIGHCONTRASTON
    except Exception:
        pass
    return False


def windows_prefers_dark() -> bool:
    """True when Windows is set to dark mode for apps."""
    if not sys.platform.startswith("win"):
        return False
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                            r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize") as key:
            return winreg.QueryValueEx(key, "AppsUseLightTheme")[0] == 0
    except OSError:
        return False


def resolve(mode: str) -> str:
    """'light', 'dark' or 'contrast' for a theme setting."""
    if mode == "system":
        if windows_high_contrast():
            return "contrast"
        return "dark" if windows_prefers_dark() else "light"
    return mode if mode in PALETTES else "light"


def _luminance(colour: str) -> float:
    def lin(c: float) -> float:
        c /= 255
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
    r, g, b = rgb(colour)
    return 0.2126 * lin(r) + 0.7152 * lin(g) + 0.0722 * lin(b)


def contrast_ratio(a: str, b: str) -> float:
    """The WCAG contrast ratio of two colours (1 to 21)."""
    la, lb = sorted((_luminance(a), _luminance(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


def _mix(a: str, b: str, t: float) -> str:
    (ar, ag, ab), (br, bg, bb) = rgb(a), rgb(b)
    return "#%02X%02X%02X" % (round(ar + (br - ar) * t), round(ag + (bg - ag) * t), round(ab + (bb - ab) * t))


def windows_accent() -> str:
    """The accent colour chosen in Windows' settings ('#RRGGBB'), or '' (not Windows, or not set)."""
    if not sys.platform.startswith("win"):
        return ""
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\DWM") as key:
            value, _kind = winreg.QueryValueEx(key, "AccentColor")
        value = int(value)
        return "#%02X%02X%02X" % (value & 0xFF, (value >> 8) & 0xFF, (value >> 16) & 0xFF)     # stored ABGR
    except (OSError, ValueError, TypeError):
        return ""


def accent_for(colour: str, p: dict) -> Dict[str, str]:
    """Windows' accent colour fitted to a palette: darkened (light theme) or lightened (dark) until text and the
    window background stand out against it, with its own hover and pressed shades and a readable text colour."""
    toward = "#000000" if p["name"] == "light" else "#FFFFFF"
    acc = colour
    for step in range(1, 11):
        if contrast_ratio(acc, p["bg"]) >= 3.0:
            break
        acc = _mix(colour, toward, step / 10)
    fg = "#000000" if contrast_ratio(acc, "#000000") >= contrast_ratio(acc, "#FFFFFF") else "#FFFFFF"
    return {"accent": acc, "accent_fg": fg, "accent_hover": _mix(acc, p["bg"], 0.1),
            "accent_press": _mix(acc, p["bg"], 0.2)}


def title_bar(root: tk.Misc, dark: bool):
    """Windows: a dark or light title bar to match the theme."""
    _dark_title_bar(root, dark)


def _dark_title_bar(root: tk.Misc, dark: bool):
    if not sys.platform.startswith("win"):
        return
    try:
        import ctypes
        user32, _shcore, dwm = win()
        hwnd = user32.GetParent(root.winfo_id())
        value = ctypes.c_int(1 if dark else 0)
        for attr in (20, 19):            # DWMWA_USE_IMMERSIVE_DARK_MODE (Windows 11 / older Windows 10)
            if dwm.DwmSetWindowAttribute(hwnd, attr, ctypes.byref(value),
                                                          ctypes.sizeof(value)) == 0:
                break
        bg = CURRENT.get("bg") if CURRENT.get("name") in ("light", "dark") else None
        r, g, b = rgb(bg) if bg else (0, 0, 0)
        caption = ctypes.c_uint(r | g << 8 | b << 16 if bg else 0xFFFFFFFF)   # DWMWA_COLOR_DEFAULT: Windows' own
        dwm.DwmSetWindowAttribute(hwnd, 35, ctypes.byref(caption), ctypes.sizeof(caption))  # DWMWA_CAPTION_COLOR,
    except Exception:                                   # Windows 11 (older Windows ignores it)
        pass


@lru_cache(maxsize=None)
def rounded_popups() -> bool:
    """True on Windows 11, where Windows can round a pop-up's corners and draw its edge (a tooltip, a suggestion
    list, a drop-down list, a corner notice). Windows 10 and older keep square pop-ups with the app's own edge."""
    if not sys.platform.startswith("win"):
        return False
    try:
        return sys.getwindowsversion().build >= 22000
    except AttributeError:
        return False


def round_popup(popup: tk.Misc, edge: Optional[str] = None) -> bool:
    """Windows 11: give a borderless pop-up window small rounded corners and a 1 px edge in the theme's colour,
    drawn by Windows (as its own menus and tooltips are). True when it will be: the pop-up then leaves out its own
    edge, which would show twice. Tk puts a pop-up in its outer window only when it is first shown, so the corners
    are set each time it is shown (in the theme's colour of that moment, or `edge`)."""
    if not rounded_popups():
        return False
    popup.__dict__["_round_edge"] = edge
    if not popup.__dict__.get("_rounding"):
        popup.__dict__["_rounding"] = True
        # (a child's <Map> reaches the pop-up's own binding too: only the pop-up's counts)
        popup.bind("<Map>", lambda e: e.widget is popup and _round_now(popup), add="+")
    if popup.winfo_ismapped():
        _round_now(popup)
    return True


def _round_now(popup: tk.Misc, path: str = ""):
    """Set the corners and edge now; `path` names a pop-up Tk made with no Python widget (a combobox's list)."""
    try:
        import ctypes
        _user32, _shcore, dwm = win()
        hwnd = int(popup.tk.call("wm", "frame", path or popup), 16)
        corner = ctypes.c_int(3)                        # DWMWCP_ROUNDSMALL
        dwm.DwmSetWindowAttribute(hwnd, 33, ctypes.byref(corner), ctypes.sizeof(corner))
        p = CURRENT or PALETTES["light"]
        r, g, b = rgb((not path and popup.__dict__.get("_round_edge")) or p.get("card_edge") or p["border"])
        border = ctypes.c_uint(r | g << 8 | b << 16)
        dwm.DwmSetWindowAttribute(hwnd, 34, ctypes.byref(border), ctypes.sizeof(border))   # DWMWA_BORDER_COLOR
    except (OSError, AttributeError, ValueError, tk.TclError):
        pass


def _round_popdowns(root: tk.Misc):
    """Every combobox's drop-down list (class ComboboxPopdown, made by Tk when first opened) is rounded when
    shown; its own edge is taken off in the style (see apply)."""
    if not rounded_popups():
        return
    try:
        if root.tk.call("info", "exists", "::tpt_popdown_rounded"):
            return
        root.bind_class("ComboboxPopdown", "<Map>", lambda e: _round_now(root, str(e.widget)), add="+")
        root.tk.call("set", "::tpt_popdown_rounded", 1)
    except tk.TclError:
        pass


_MENU_HOOK: list = []           # the hook and its callbacks, kept alive while the app runs
_FRAME_TIMER = 0x7470           # the id of the menu frame's one repaint (WM_TIMER)


def tks_menu(flags: int, owner_class: Optional[str]) -> bool:
    """Whether a menu being shown is one of Tk's, from Windows' GUITHREADINFO: its flags and the class of the window
    that owns the menu. Tk's right-click menus are owned by its 'MenuWindowClass' window and the menu bar's lists by
    the 'TkTopLevel' window; the system menu (Alt+Space) has the same owner as the menu bar but is flagged
    GUI_SYSTEMMENUMODE, and a file dialog's right-click menus are owned by the dialog's own windows (each kind
    opened and looked at on 2026-12-06). Not told (no owner): as before, Tk's."""
    if flags & 0x8:                                                     # GUI_SYSTEMMENUMODE
        return False
    return owner_class is None or owner_class in ("MenuWindowClass", "TkTopLevel")


def _menu_frames():
    """Windows 11: every menu (the menu bar's lists and right-click menus) gets small rounded corners, the theme's
    edge and its frame painted in the menu colour. Tk draws a menu's items itself, so Windows gives the menu its old
    square frame (white in dark mode). A hook on this thread sees each menu window made (class #32768) and paints its
    frame (WM_NCPAINT, and WM_PRINT for the fade-in) until it closes. Only Tk's own menus: the window's system menu
    (Alt+Space) and the right-click menus of the file dialogs (on this thread too) are Windows' own, light in a dark
    theme, and keep their own frame."""
    if _MENU_HOOK or not rounded_popups():
        return
    try:
        import ctypes
        from ctypes import wintypes as W
        u, g, k = ctypes.WinDLL("user32"), ctypes.WinDLL("gdi32"), ctypes.WinDLL("kernel32")
        _user32, _shcore, dwm = win()
        LRESULT = ctypes.c_ssize_t
        WNDPROC = ctypes.WINFUNCTYPE(LRESULT, W.HWND, W.UINT, W.WPARAM, W.LPARAM)
        EVENTPROC = ctypes.WINFUNCTYPE(None, W.HANDLE, W.DWORD, W.HWND, W.LONG, W.LONG, W.DWORD, W.DWORD)
        protos: List[Tuple[Any, Any, Any]] = [
                (u.SetWinEventHook, [W.DWORD, W.DWORD, W.HMODULE, EVENTPROC, W.DWORD, W.DWORD, W.DWORD], W.HANDLE),
                (u.SetWindowLongPtrW, [W.HWND, ctypes.c_int, ctypes.c_void_p], ctypes.c_void_p),
                (u.CallWindowProcW, [ctypes.c_void_p, W.HWND, W.UINT, W.WPARAM, W.LPARAM], LRESULT),
                (u.GetWindowDC, [W.HWND], W.HDC), (u.ReleaseDC, [W.HWND, W.HDC], ctypes.c_int),
                (u.GetWindowRect, [W.HWND, ctypes.POINTER(W.RECT)], W.BOOL),
                (u.GetClientRect, [W.HWND, ctypes.POINTER(W.RECT)], W.BOOL),
                (u.ClientToScreen, [W.HWND, ctypes.POINTER(W.POINT)], W.BOOL),
                (u.GetClassNameW, [W.HWND, W.LPWSTR, ctypes.c_int], ctypes.c_int),
                (u.RedrawWindow, [W.HWND, ctypes.c_void_p, ctypes.c_void_p, W.UINT], W.BOOL),
                (u.FillRect, [W.HDC, ctypes.POINTER(W.RECT), W.HBRUSH], ctypes.c_int),
                (g.CreateSolidBrush, [W.COLORREF], W.HBRUSH), (g.DeleteObject, [W.HGDIOBJ], W.BOOL),
                (g.SaveDC, [W.HDC], ctypes.c_int), (g.RestoreDC, [W.HDC, ctypes.c_int], W.BOOL),
                (g.ExcludeClipRect, [W.HDC, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int], ctypes.c_int),
                (u.GetDC, [W.HWND], W.HDC), (u.ScreenToClient, [W.HWND, ctypes.POINTER(W.POINT)], W.BOOL),
                (u.SendMessageW, [W.HWND, W.UINT, W.WPARAM, W.LPARAM], ctypes.c_void_p),
                (u.GetMenuItemCount, [W.HMENU], ctypes.c_int),
                (u.GetMenuItemInfoW, [W.HMENU, W.UINT, W.BOOL, ctypes.c_void_p], W.BOOL),
                (u.GetMenuItemRect, [W.HWND, W.HMENU, W.UINT, ctypes.POINTER(W.RECT)], W.BOOL),
                (u.SetTimer, [W.HWND, ctypes.c_size_t, W.UINT, ctypes.c_void_p], ctypes.c_size_t),
                (u.GetGUIThreadInfo, [W.DWORD, ctypes.c_void_p], W.BOOL),
                (u.KillTimer, [W.HWND, ctypes.c_size_t], W.BOOL)]
        for fn, args, res in protos:
            fn.argtypes, fn.restype = args, res
        old_procs: Dict[int, int] = {}
        ours: set = set()                  # the menu windows showing one of Tk's menus now (a window is reused)

        class GUITHREADINFO(ctypes.Structure):
            _fields_ = [("cbSize", W.DWORD), ("flags", W.DWORD), ("hwndActive", W.HWND), ("hwndFocus", W.HWND),
                        ("hwndCapture", W.HWND), ("hwndMenuOwner", W.HWND), ("hwndMoveSize", W.HWND),
                        ("hwndCaret", W.HWND), ("rcCaret", W.RECT)]

        def tk_menu() -> bool:
            """True when the menu now shown is Tk's: owned by Tk's menu window (a right-click menu) or a Tk
            top-level (the menu bar's lists), and not the system menu (checked 2026-12-06 on each kind)."""
            info = GUITHREADINFO(cbSize=ctypes.sizeof(GUITHREADINFO))
            if not u.GetGUIThreadInfo(k.GetCurrentThreadId(), ctypes.byref(info)):
                return True
            name = ctypes.create_unicode_buffer(32)
            if info.hwndMenuOwner:
                u.GetClassNameW(info.hwndMenuOwner, name, 32)
            return tks_menu(info.flags, name.value if info.hwndMenuOwner else None)

        def colour(name: str) -> int:
            p = CURRENT or PALETTES["light"]
            r, gr, b = rgb(p.get(name) or p["border"])
            return r | gr << 8 | b << 16

        def paint_frame(hwnd, dc):
            outer, inner, at = W.RECT(), W.RECT(), W.POINT(0, 0)
            u.GetWindowRect(hwnd, ctypes.byref(outer))
            u.GetClientRect(hwnd, ctypes.byref(inner))
            u.ClientToScreen(hwnd, ctypes.byref(at))
            x, y = at.x - outer.left, at.y - outer.top
            saved = g.SaveDC(dc)
            g.ExcludeClipRect(dc, x, y, x + inner.right, y + inner.bottom)      # the items are Tk's
            brush = g.CreateSolidBrush(colour("panel"))
            u.FillRect(dc, ctypes.byref(W.RECT(0, 0, outer.right - outer.left, outer.bottom - outer.top)), brush)
            g.DeleteObject(brush)
            g.RestoreDC(dc, saved)

        class MENUITEMINFO(ctypes.Structure):
            _fields_ = [("cbSize", W.UINT), ("fMask", W.UINT), ("fType", W.UINT), ("fState", W.UINT),
                        ("wID", W.UINT), ("hSubMenu", W.HMENU), ("hbmpChecked", W.HBITMAP),
                        ("hbmpUnchecked", W.HBITMAP), ("dwItemData", ctypes.c_size_t), ("dwTypeData", W.LPWSTR),
                        ("cch", W.UINT), ("hbmpItem", W.HBITMAP)]

        def paint_dividers(hwnd, dc):
            """Tk draws a menu's divider as two lines, a dark and a light one worked out from the menu colour (a
            bright #959595 line in dark mode). Each divider (an item Windows marks as a separator) is drawn again
            as one line in the menu edge's colour, set in from the sides as Windows 11 draws its own."""
            menu = u.SendMessageW(hwnd, 0x1E1, 0, 0)                              # MN_GETHMENU
            if not menu:
                return
            brush_bg = brush_line = None
            for i in range(max(0, u.GetMenuItemCount(menu))):
                item = MENUITEMINFO(cbSize=ctypes.sizeof(MENUITEMINFO), fMask=0x100)    # MIIM_FTYPE
                if not u.GetMenuItemInfoW(menu, i, True, ctypes.byref(item)) or not item.fType & 0x800:
                    continue                                                       # (not MFT_SEPARATOR)
                box = W.RECT()
                if not u.GetMenuItemRect(None, menu, i, ctypes.byref(box)):
                    continue
                corner = W.POINT(box.left, box.top)
                u.ScreenToClient(hwnd, ctypes.byref(corner))
                w, h = box.right - box.left, box.bottom - box.top
                if brush_bg is None:
                    brush_bg, brush_line = g.CreateSolidBrush(colour("panel")), g.CreateSolidBrush(colour("card_edge"))
                x, y, inset = corner.x, corner.y, max(1, h // 2)
                u.FillRect(dc, ctypes.byref(W.RECT(x, y, x + w, y + h)), brush_bg)
                u.FillRect(dc, ctypes.byref(W.RECT(x + inset, y + h // 2, x + w - inset, y + h // 2 + 1)), brush_line)
            if brush_bg is not None:
                g.DeleteObject(brush_bg)
                g.DeleteObject(brush_line)

        @WNDPROC
        def proc(hwnd, msg, wp, lp):
            old = old_procs.get(hwnd or 0)
            if not old:
                return 0
            if msg != 0x82 and (hwnd or 0) not in ours:                      # Windows' own menu: as it draws it
                if msg == 0x113 and wp == _FRAME_TIMER:                      # (our timer, set while it was Tk's)
                    u.KillTimer(hwnd, _FRAME_TIMER)
                    return 0
                return u.CallWindowProcW(old, hwnd, msg, wp, lp)
            try:
                if msg == 0x85 and CURRENT.get("name") != "contrast":        # WM_NCPAINT
                    dc = u.GetWindowDC(hwnd)
                    paint_frame(hwnd, dc)
                    u.ReleaseDC(hwnd, dc)
                    return 0
                if msg == 0x317 and lp & 0x2 and CURRENT.get("name") != "contrast":  # WM_PRINT, PRF_NONCLIENT
                    done = u.CallWindowProcW(old, hwnd, msg, wp, lp)
                    paint_frame(hwnd, W.HDC(wp))
                    return done
                if msg in (0xF, 0x93, 0x1E1) and CURRENT.get("name") != "contrast":
                    # WM_PAINT and two messages a menu gets as it is set up (WM_UAHINITMENU, MN_GETHMENU): Windows
                    # can draw its frame again around them without a WM_NCPAINT (a light strip at the top in about
                    # 5 menus in 6), so it is painted after each
                    done = u.CallWindowProcW(old, hwnd, msg, wp, lp)
                    dc = u.GetWindowDC(hwnd)
                    paint_frame(hwnd, dc)
                    u.ReleaseDC(hwnd, dc)
                    if msg == 0xF:                                            # (Tk has drawn the items)
                        dc = u.GetDC(hwnd)
                        paint_dividers(hwnd, dc)
                        u.ReleaseDC(hwnd, dc)
                    return done
                if msg == 0x113 and wp == _FRAME_TIMER:                       # WM_TIMER: our own, once
                    u.KillTimer(hwnd, _FRAME_TIMER)
                    dc = u.GetWindowDC(hwnd)
                    paint_frame(hwnd, dc)
                    u.ReleaseDC(hwnd, dc)
                    return 0
                if msg == 0x82:                                               # WM_NCDESTROY
                    u.SetWindowLongPtrW(hwnd, -4, old)
                    old_procs.pop(hwnd or 0, None)
                    ours.discard(hwnd or 0)
            except Exception:
                pass
            return u.CallWindowProcW(old, hwnd, msg, wp, lp)

        @EVENTPROC
        def seen(_hook, _event, hwnd, _obj, _child, _thread, _time):
            try:
                if not hwnd:
                    return
                name = ctypes.create_unicode_buffer(16)
                u.GetClassNameW(hwnd, name, 16)
                if name.value != "#32768" or CURRENT.get("name") == "contrast":    # (high contrast: Windows')
                    return
                mine = tk_menu()
                if not mine:
                    if hwnd in ours:             # a window that showed one of Tk's menus, now Windows' own
                        ours.discard(hwnd)
                        for attr, value in ((33, 0), (34, 0xFFFFFFFF)):            # its own corners and edge
                            v = ctypes.c_uint(value)
                            dwm.DwmSetWindowAttribute(hwnd, attr, ctypes.byref(v), ctypes.sizeof(v))
                    return
                ours.add(hwnd)
                if hwnd not in old_procs:        # (a menu window Windows keeps and shows again is hooked already)
                    old_procs[hwnd] = u.SetWindowLongPtrW(hwnd, -4, ctypes.cast(proc, ctypes.c_void_p))
                corner = ctypes.c_int(3)                                           # DWMWCP_ROUNDSMALL
                dwm.DwmSetWindowAttribute(hwnd, 33, ctypes.byref(corner), ctypes.sizeof(corner))
                edge = ctypes.c_uint(colour("card_edge"))
                dwm.DwmSetWindowAttribute(hwnd, 34, ctypes.byref(edge), ctypes.sizeof(edge))
                u.RedrawWindow(hwnd, None, None, 0x1 | 0x100 | 0x400)    # RDW_INVALIDATE | UPDATENOW | FRAME
                u.SetTimer(hwnd, _FRAME_TIMER, 15, None)     # and once more after Windows has finished showing it
            except Exception:
                pass

        # EVENT_SYSTEM_MENUPOPUPSTART only (a menu window shown), this thread only, called from its own message
        # loop: no call for any other window (an earlier hook on every window made, shown and closed was called
        # during Tk's own work closing a window, where a worker of the tests crashed)
        hook = u.SetWinEventHook(0x0006, 0x0006, None, seen, k.GetCurrentProcessId(), k.GetCurrentThreadId(), 0)
        if hook:
            _MENU_HOOK.extend((hook, seen, proc, old_procs, ours))
    except (OSError, AttributeError, ValueError):
        pass


CURRENT: dict = {}             # the palette in use (for widgets made later, e.g. suggestion lists)


def apply(root: tk.Tk, mode: str, recolour: bool = True) -> dict:
    """Style the whole window for a theme setting; returns the palette in use. `recolour=False` (only the
    display's scaling changed): the ttk styles, sizes included, are set again, but plain tk widgets are not
    recoloured one by one, as their colours are the same."""
    name = resolve(mode)
    p = dict(PALETTES[name], name=name)
    p.setdefault("select_fg", p["fg"])
    p["link"] = p["accent"]                     # links keep the theme's own blue: a red accent reads as an error (B9)
    if mode == "system" and name != "contrast" and (own := windows_accent()):
        p.update(accent_for(own, p))            # following Windows: its accent colour too
    # the bar beside the chosen Settings page: the accent, but black on high contrast's cyan selection
    p["nav_mark"] = p["select_fg"] if name == "contrast" else p["accent"]
    p.update(rail_colours(p))
    CURRENT.clear()
    CURRENT.update(p)
    hc = name == "contrast"
    style = ttk.Style(root)
    if style.theme_use() != "clam":             # switching to the same theme again would restyle every widget
        style.theme_use("clam")

    style.configure(".", background=p["bg"], foreground=p["fg"], fieldbackground=p["field"],
                    bordercolor=p["border"], lightcolor=p["bg"], darkcolor=p["bg"], troughcolor=p["trough"],
                    selectbackground=p["select"], selectforeground=p["select_fg"], insertcolor=p["fg"],
                    focuscolor=p["accent"], font="TkDefaultFont")
    style.map(".", foreground=[("disabled", p["disabled"])])
    style.configure("TFrame", background=p["bg"])
    style.configure("TLabelframe", background=p["bg"], bordercolor=p["border"], relief="groove")
    style.configure("TLabelframe.Label", background=p["bg"], foreground=p["fg"], font="AppBold")
    style.configure("TButton", background=p["panel"], foreground=p["fg"], bordercolor=p["border"],
                    lightcolor=p["panel"], darkcolor=p["panel"], padding=(8, 2), relief="solid",
                    borderwidth=2 if hc else 1)
    style.map("TButton", background=[("disabled", p["bg"]), ("pressed", p["select"]), ("active", p["hover"])],
              foreground=[("disabled", p["disabled"]), ("pressed", p["select_fg"])],
              bordercolor=[("focus", p["accent"]), ("active", p["accent"] if hc else p["border"])])
    for cls in ("TCheckbutton", "TRadiobutton"):
        style.configure(cls, background=p["bg"], foreground=p["fg"], indicatorbackground=p["field"],
                        indicatorforeground=p["accent"], upperbordercolor=p["border"],
                        lowerbordercolor=p["border"])
        style.map(cls, background=[("active", p["bg"])], foreground=[("disabled", p["disabled"])],
                  indicatorbackground=[("disabled", p["bg"]), ("selected", p["accent"]),
                                       ("pressed", p["select"])],
                  indicatorforeground=[("selected", p["accent_fg"])])
    style.configure("TEntry", fieldbackground=p["field"], foreground=p["fg"], bordercolor=p["border"],
                    padding=2)
    style.map("TEntry", bordercolor=[("focus", p["accent"])], fieldbackground=[("disabled", p["bg"])])
    style.configure("TCombobox", fieldbackground=p["field"], foreground=p["fg"], background=p["field"],
                    arrowcolor=p["muted"], bordercolor=p["field"], lightcolor=p["field"], darkcolor=p["field"],
                    padding=2)
    style.map("TCombobox", fieldbackground=[("readonly", p["field"]), ("disabled", p["bg"])],
              foreground=[("readonly", p["fg"]), ("disabled", p["disabled"])],
              selectbackground=[("readonly", p["field"])], selectforeground=[("readonly", p["fg"])],
              background=[("disabled", p["bg"]), ("hover", p["field_hover"])],
              arrowcolor=[("disabled", p["disabled"])])
    layouts = root.__dict__.setdefault("_layouts", set())
    # the tools list down the left of the main window (a slim rail, as Windows 11 apps show their sections): each
    # tool a toggle with its icon over its name, the one shown shaded with the accent bar beside it
    style.configure("Rail.TRadiobutton", background=p["bg"], foreground=p["fg"], font="AppSmall", anchor="center",
                    justify="center", borderwidth=0, relief="flat")
    style.map("Rail.TRadiobutton", background=[("selected", p["rail_sel"]), ("active", p["rail_hover"])],
              foreground=[("selected", p["rail_sel_fg"])])
    style.configure("RailPill.TFrame", background=p["nav_mark"])
    if "Rail.TRadiobutton" not in layouts:
        style.layout("Rail.TRadiobutton", [("Rail.border", {"sticky": "nswe", "children": [
            ("Radiobutton.padding", {"sticky": "nswe", "children": [
                ("Radiobutton.focus", {"sticky": "nswe", "children": [
                    ("Radiobutton.label", {"sticky": "nswe"})]})]})]})])
        layouts.add("Rail.TRadiobutton")
    if "Suggest.TCombobox" not in layouts:
        # a box with suggestions as you type (or a recent-files list): no drop-down arrow
        def no_arrow(layout):
            return [(el, dict(opts, children=no_arrow(opts["children"])) if "children" in opts else opts)
                    for el, opts in layout if not el.endswith("downarrow")]
        style.layout("Suggest.TCombobox", no_arrow(style.layout("TCombobox")))
        layouts.add("Suggest.TCombobox")
    # no box round the tabs' pages (the chosen tab's accent bar and the section cards set them apart), except in
    # high contrast; dividers in the card edge's quieter colour
    edge = p["border"] if hc else p["bg"]
    style.configure("TNotebook", background=p["bg"], bordercolor=edge, lightcolor=edge, darkcolor=edge,
                    tabmargins=(4, 4, 4, 0))
    style.configure("TSeparator", background=p["border"] if hc else p["card_edge"])
    style.configure("TNotebook.Tab", background=p["panel"], foreground=p["muted"], padding=(14, 5),
                    bordercolor=p["border"])
    # the main window's pages: the tools list down the left chooses them, so they have no tabs of their own
    style.configure("Pages.TNotebook", tabmargins=0, borderwidth=0)
    if "Pages.TNotebook.Tab" not in layouts:
        style.layout("Pages.TNotebook.Tab", [])
        layouts.add("Pages.TNotebook.Tab")
    style.map("TNotebook.Tab", background=[("selected", p["select"] if hc else p["bg"])],
              foreground=[("selected", p["select_fg"] if hc else p["fg"])], expand=[])
    # sliders (the track map's and the route pane's time): an accent grip on an edged trough, so it can be seen
    # and grabbed in every mode (before, the grip was the window colour: #202020 on #2E2E2E in dark mode)
    style.configure("TScale", background=p["accent"], lightcolor=p["accent"], darkcolor=p["accent"],
                    bordercolor=p["border"], troughcolor=p["trough"], gripcount=0)
    style.map("TScale", background=[("disabled", p["disabled"]), ("pressed", p["select"]),
                                    ("active", p["fg"] if hc else p["accent"])],
              lightcolor=[("disabled", p["disabled"])], darkcolor=[("disabled", p["disabled"])],
              bordercolor=[("focus", p["accent"]), ("active", p["fg"])])
    style.configure("Horizontal.TProgressbar", background=p["accent"], troughcolor=p["trough"],
                    bordercolor=p["border"], lightcolor=p["accent"], darkcolor=p["accent"])
    style.configure("Vertical.TScrollbar", background=p["panel"], troughcolor=p["bg"], arrowcolor=p["fg"],
                    bordercolor=p["bg"])
    style.map("Vertical.TScrollbar", background=[("active", p["hover"])])

    # tables (Live View)
    style.configure("Treeview", background=p["field"], fieldbackground=p["field"], foreground=p["fg"],
                    bordercolor=p["border"], rowheight=row_height(root), font="TkDefaultFont")
    style.map("Treeview", background=[("selected", p["select"])], foreground=[("selected", p["select_fg"])])
    style.configure("Treeview.Heading", background=p["panel"], foreground=p["fg"], bordercolor=p["border"],
                    relief="flat", font="AppBold")
    style.map("Treeview.Heading", background=[("active", p["hover"])])
    # a navigation list (Settings' pages): on the window colour, no edge, the chosen page shaded
    style.configure("Nav.Treeview", background=p["bg"], fieldbackground=p["bg"], foreground=p["fg"], borderwidth=0,
                    indent=0)
    style.map("Nav.Treeview", background=[("selected", p["select"] if hc else p["hover"])],
              foreground=[("selected", p["select_fg"] if hc else p["fg"])])
    style.layout("Nav.Treeview", [("Treeview.treearea", {"sticky": "nswe"})])
    style.configure("Bar.TFrame", background=p["panel"])
    style.configure("Bar.TLabel", background=p["panel"], foreground=p["fg"], padding=(8, 3))
    style.configure("BarHot.TLabel", background=p["hover"] if name == "dark" else p["select"],
                    foreground=p["select_fg"] if hc else p["fg"], padding=(8, 3))
    style.configure("Head.TLabel", font="AppHead")
    style.configure("HeadHint.TLabel", font="AppHead", foreground=p["muted"])   # a heading that only says what to do
    # a message bar over the tools (a run that ended with warnings or failed, as Windows 11's InfoBar): tinted with
    # its kind's colour, with an edge in it
    for kind, key in (("Warn", "warn"), ("Error", "error"), ("Ok", "ok")):
        tint = p["bg"] if hc else _mix(p["bg"], p[key], 0.12)
        edge_c = p[key] if hc else _mix(p["bg"], p[key], 0.35)
        style.configure(f"Banner{kind}.TFrame", background=tint, bordercolor=edge_c, lightcolor=edge_c,
                        darkcolor=edge_c, relief="solid", borderwidth=1)
        style.configure(f"Banner{kind}.TLabel", background=tint, foreground=p["fg"])
        style.configure(f"Banner{kind}Title.TLabel", background=tint, foreground=p["fg"], font="AppBold")
        style.configure(f"Banner{kind}Link.TLabel", background=tint, foreground=p["link"], font="AppLink")
        style.map(f"Banner{kind}Link.TLabel", foreground=[("focus", p["accent"])])
    style.configure("Empty.TFrame", background=p["field"])                      # an empty table's own message
    style.configure("Empty.TLabel", background=p["field"], foreground=p["muted"])
    style.configure("Title.TLabel", font="AppTitle")
    style.configure("Link.TLabel", foreground=p.get("link", p["accent"]), font="AppLink")
    style.configure("Small.TLabel", foreground=p["muted"], font="AppSmall")
    style.configure("Caption.TLabel", foreground=p["muted"], font="AppSmall")
    style.map("Caption.TLabel", foreground=[("focus", p["accent"])])      # a caption reached with Tab
    style.configure("Warn.TLabel", foreground=p["warn"])
    style.configure("Bold.TCheckbutton", font="AppBold")
    style.configure("Run.TButton", font="AppRun", padding=(14, 7))
    for accent in ("Run.TButton", "Accent.TButton"):     # Accent: a dialog's main button (Save, Install)
        style.configure(accent, background=p["accent"], foreground=p["accent_fg"])
        style.map(accent, background=[("disabled", p["panel"]), ("pressed", p["select"]), ("active", p["accent"])],
                  foreground=[("disabled", p["disabled"]), ("active", p["accent_fg"])])
    _sizes(root, style, p)

    # a section of a tab that is not the one chosen (e.g. Utilities while comparing CWNs): its title greyed

    # plain tk widgets: drop-down lists, logs, tooltips
    root.option_add("*TCombobox*Listbox.background", p["field"])
    root.option_add("*TCombobox*Listbox.foreground", p["fg"])
    root.option_add("*TCombobox*Listbox.selectBackground", p["select"])
    root.option_add("*TCombobox*Listbox.selectForeground", p["select_fg"])
    if rounded_popups():                # Windows draws the drop-down list's edge (round_popup), not ttk
        style.configure("ComboboxPopdownFrame", borderwidth=0, relief="flat")
        _round_popdowns(root)
        _menu_frames()
    root.configure(background=p["bg"])
    if recolour:
        _recolour(root, p)
        _dark_title_bar(root, name != "light")
    _title_bars_follow(root)
    return p


def _title_bars_follow(root: tk.Tk):
    """Every other window (Settings, the user guide, the track map...) gets the theme's title bar when it is shown;
    the windows already open are changed with the theme in _recolour."""
    if root.__dict__.get("_title_bars_bound"):
        return
    root.__dict__["_title_bars_bound"] = True

    def shown(event):
        if isinstance(event.widget, tk.Toplevel) and CURRENT:
            _dark_title_bar(event.widget, CURRENT.get("name") != "light")
    root.bind_class("Toplevel", "<Map>", shown, add="+")


def own_window(frame: tk.Misc, shown_as_window: bool):
    """A frame made a window of its own (`wm manage`, e.g. Live View's window) gets the theme's title bar when
    shown and when the theme changes, as a Toplevel does; False when it goes back into its tab."""
    frame.__dict__["_own_window"] = shown_as_window
    if not shown_as_window or frame.__dict__.get("_own_window_bound"):
        return
    frame.__dict__["_own_window_bound"] = True

    def shown(event):
        if event.widget is frame and frame.__dict__.get("_own_window") and CURRENT:
            _dark_title_bar(frame, CURRENT.get("name") != "light")
    frame.bind("<Map>", shown, add="+")


def recolour(root: tk.Tk, p: dict):
    """Colour the plain tk widgets (and the title bar) for the palette the ttk styles were just set for."""
    _recolour(root, p)
    _dark_title_bar(root, p.get("name") != "light")


def recolour_part(widget, p: dict):
    """Colour the plain tk widgets in one part of the window (a tab built after the theme was applied)."""
    _recolour(widget, p)


def apply_sizes(root: tk.Tk):
    """Only what depends on the display's scaling and the text size (a move to a display with other scaling):
    tick boxes, radio buttons, drop-down arrows, scrollbars and icons. Colours are left as they are."""
    _sizes(root, ttk.Style(root), CURRENT or dict(PALETTES["light"], name="light", select_fg=PALETTES["light"]["fg"]))


def _sizes(root, style: ttk.Style, p: dict):
    k = getattr(root, "ui_scale", 1.0)
    style.configure("Treeview", rowheight=row_height(root))
    style.configure("Nav.Treeview", rowheight=row_height(root) + round(10 * k))
    style.configure("Rail.TRadiobutton", padding=(round(10 * k), round(8 * k), round(10 * k), round(7 * k)))
    style.configure("TCheckbutton", indicatorsize=round(10 * k), indicatormargin=(0, 0, round(4 * k), 0))
    style.configure("TRadiobutton", indicatorsize=round(10 * k), indicatormargin=(0, 0, round(4 * k), 0))
    style.configure("TButton", space=max(4, round(5 * k)))     # icon to text: Tk's 4 pixels would crowd at 200%
    # (before the controls: a button's and a box's drawn image is made its height, see _exact_buttons and
    # _exact_boxes)
    # the room round the text in boxes and buttons grows with a larger text size, so Extra large text does not
    # sit against the edges (the display's scaling is already in the drawn edges)
    text = max(1.0, k / max(getattr(root, "dpi_scale", 1.0), 0.01))
    style.configure("TButton", padding=(round(8 * text), round(2 * text)))
    style.configure("Run.TButton", padding=(round(14 * text), round(7 * text)))
    style.configure("TEntry", padding=round(2 * text))
    style.configure("TCombobox", padding=round(2 * text), arrowsize=round(14 * k))
    try:
        _indicators(root, style, p, k)
        _controls(root, style, p, k)
    except tk.TclError:             # an old Tk without PNG images: the theme's own (fixed-width) marks
        pass
    if root.__dict__.get("_focus_watched"):
        focus_cues(root)            # the outlines left blank, and the keyboard styles, from the new layouts
    style.configure("TScrollbar", arrowsize=round(14 * k), width=round(14 * k))
    style.configure("Vertical.TScrollbar", arrowsize=round(14 * k), width=round(14 * k))
    style.configure("Horizontal.TScrollbar", arrowsize=round(14 * k), width=round(14 * k))
    style.configure("TScale", arrowsize=round(18 * k), sliderlength=round(16 * k))     # a grip easy to take hold of
    from rstools import icons
    icons.refresh(root, p)
    for redo in list(root.__dict__.get("_restyle", {}).values()):
        redo(p)


def on_restyle(widget, redo: Callable[[dict], object]):
    """Call `redo(palette)` after each change of theme, text size or scaling (once the tick boxes and other drawn
    parts are redrawn), for as long as `widget` lives: for a control the app draws itself (widgets.CheckGrid)."""
    root = widget.nametowidget(".")
    hooks = root.__dict__.setdefault("_restyle", {})
    name = str(widget)
    hooks[name] = redo

    def gone(event):
        if str(event.widget) == name:
            hooks.pop(name, None)
    widget.bind("<Destroy>", gone, add="+")


# --------------------------------------------------------------------------- #
# tick boxes and radio buttons drawn for the display's scaling
# --------------------------------------------------------------------------- #
_SWAP = (("TCheckbutton", "Checkbutton.indicator", "TPT.Checkbutton.indicator"),
         ("TRadiobutton", "Radiobutton.indicator", "TPT.Radiobutton.indicator"))


def rgb(colour: str) -> Tuple[int, int, int]:
    """'#1F6FB2' / '1F6FB2' as (red, green, blue) 0-255."""
    c = colour.lstrip("#")
    return int(c[0:2], 16), int(c[2:4], 16), int(c[4:6], 16)


# --------------------------------------------------------------------------- drawn images (SVG)
# Every drawn image (tick boxes, controls, icons) is an SVG drawing that Tk 9 turns into pixels itself (its own
# nanosvg, in C): about ten times faster than working the pixels out in Python, so start-up, a theme change and a
# move to a display with other scaling do not wait for it. The shapes are the same as before: rounded rectangles,
# circles and lines, anti-aliased.
IMAGE_FORMAT = "svg"


def _num(v: float) -> str:
    return f"{v:.3f}".rstrip("0").rstrip(".") or "0"


def svg(w: float, h: float, body: str, view: str = "") -> str:
    """An SVG drawing w x h pixels of `body` (its units are pixels, or `view`'s)."""
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{_num(w)}" height="{_num(h)}" '
            f'viewBox="{view or f"0 0 {_num(w)} {_num(h)}"}">{body}</svg>')


def _rounded_points(x0: float, y0: float, x1: float, y1: float, r: float,
                    top_only: bool = False) -> List[Tuple[float, float]]:
    """The outline of a rectangle with rounded corners (only the top two with top_only), as points clockwise."""
    import math
    r = max(0.0, min(r, (x1 - x0) / 2, (y1 - y0) / 2))
    steps = max(3, math.ceil(r * 1.5))
    pts: List[Tuple[float, float]] = []
    for cx, cy, start, rad in ((x0 + r, y0 + r, math.pi, r), (x1 - r, y0 + r, 1.5 * math.pi, r),
                               (x1 - r, y1 - r, 0.0, 0.0 if top_only else r),
                               (x0 + r, y1 - r, 0.5 * math.pi, 0.0 if top_only else r)):
        if rad <= 0:                                    # a square corner
            pts.append((cx + (r if start == 0.0 else -r), cy + r))
            continue
        for i in range(steps + 1):
            t = start + 0.5 * math.pi * i / steps
            pts.append((cx + rad * math.cos(t), cy + rad * math.sin(t)))
    return pts


def _below(pts: List[Tuple[float, float]], top: float) -> List[Tuple[float, float]]:
    """The part of a convex outline at or below the line y = top."""
    out: List[Tuple[float, float]] = []
    for (ax, ay), (bx, by) in zip(pts, pts[1:] + pts[:1]):
        if ay >= top:
            out.append((ax, ay))
        if (ay >= top) != (by >= top):
            t = (top - ay) / (by - ay)
            out.append((ax + t * (bx - ax), top))
    return out


def _polygon(pts: List[Tuple[float, float]], fill: str) -> str:
    return (f'<polygon points="{" ".join(f"{_num(x)},{_num(y)}" for x, y in pts)}" fill="{fill}"/>'
            if len(pts) >= 3 else "")


@lru_cache(maxsize=256)
def indicator_image(kind: str, on: bool, size: int, gap: int, box: str, edge: str, mark: str,
                    behind: str = "", spare: int = 0) -> str:
    """A tick box ('check') or radio button ('radio') `size` pixels square, anti-aliased, with `gap`
    transparent pixels to its right (the space before the text): the theme's own marks have fixed-width
    lines, which look thin and faint on a high-scaling display. Off: `box` filled, `edge` outline; on:
    `box` filled with a `mark` tick or dot. Returned as SVG (IMAGE_FORMAT).

    `behind`: the colour the mark sits on (a tick box's own background), painted under it so the image is
    solid: Tk on Windows draws an image with see-through edges by reading back what is under it and blending
    it pixel by pixel, and there are over a hundred tick boxes and radio buttons on the pages.

    `spare`: rows of `behind` below the mark, never drawn (see _indicators)."""
    s = float(size)
    c = s / 2
    half = s / 2 - 0.5
    bw = max(1.0, s / 13)                                   # outline width (1 px at 100%)
    rad = max(1.5, s * 0.16)                                # tick box corner rounding
    if kind == "radio":
        body = (f'<circle cx="{_num(c)}" cy="{_num(c)}" r="{_num(half)}" fill="{edge}"/>'
                f'<circle cx="{_num(c)}" cy="{_num(c)}" r="{_num(half - bw)}" fill="{box}"/>')
    else:
        body = (_polygon(_rounded_points(c - half, c - half, c + half, c + half, rad), edge)
                + _polygon(_rounded_points(c - half + bw, c - half + bw, c + half - bw, c + half - bw,
                                           max(0.5, rad - bw)), box))
    if on and kind == "check":
        pts = " ".join(f"{_num(x * s)},{_num(y * s)}" for x, y in ((0.25, 0.53), (0.43, 0.71), (0.76, 0.32)))
        body += (f'<polyline points="{pts}" fill="none" stroke="{mark}" stroke-width="{_num(max(1.6, s * 0.14))}" '
                 'stroke-linecap="round" stroke-linejoin="round"/>')
    elif on:
        body += f'<circle cx="{_num(c)}" cy="{_num(c)}" r="{_num(max(1.5, s * 0.2))}" fill="{mark}"/>'
    under = f'<rect width="{size + gap}" height="{size + spare}" fill="{behind}"/>' if behind else ""
    return svg(size + gap, size + spare, under + body)


def _swap_element(layout, old: str, new: str):
    out = []
    for name, opts in layout or []:
        opts = dict(opts)
        if "children" in opts:
            opts["children"] = _swap_element(opts["children"], old, new)
        out.append((new if name == old else name, opts))
    return out


def _indicator_size(k: float) -> Tuple[int, int]:
    return max(11, round(13 * k)), max(3, round(4 * k))


def _indicator_specs(p: dict):
    """(image name, kind, ticked, box colour, outline colour, mark colour) for each tick box / radio state."""
    on_box, edge = p["accent"], p["border"]
    return (("check", "check", False, p["field"], edge, ""),
            ("check_on", "check", True, on_box, on_box, p["accent_fg"]),
            ("check_off_dis", "check", False, p["bg"], p["disabled"], ""),
            ("check_on_dis", "check", True, p["disabled"], p["disabled"], p["bg"]),
            ("radio", "radio", False, p["field"], edge, ""),
            ("radio_on", "radio", True, on_box, on_box, p["accent_fg"]),
            ("radio_off_dis", "radio", False, p["bg"], p["disabled"], ""),
            ("radio_on_dis", "radio", True, p["disabled"], p["disabled"], p["bg"]))


def monitor_dpis() -> List[int]:
    """The scaling (DPI) of every display connected to this PC, on Windows (empty elsewhere or on error)."""
    if not sys.platform.startswith("win"):
        return []
    try:
        import ctypes
        from ctypes import wintypes
        found: List[int] = []
        user32, shcore, _dwm = win()
        proc = ctypes.WINFUNCTYPE(ctypes.c_int, wintypes.HMONITOR, wintypes.HDC, ctypes.POINTER(wintypes.RECT),
                                  wintypes.LPARAM)

        def each(hmon, _hdc, _rect, _data):
            x, y = ctypes.c_uint(), ctypes.c_uint()
            if shcore.GetDpiForMonitor(hmon, 0, ctypes.byref(x), ctypes.byref(y)) == 0:   # effective
                found.append(int(x.value))
            return 1
        user32.EnumDisplayMonitors(None, None, proc(each), 0)
        return sorted(set(found))
    except (AttributeError, OSError, ValueError):
        return []


def prewarm(root, dpis: Sequence[int]):
    """Draw, ahead of time, the tick boxes, radio buttons and icons for displays with other scaling (e.g. a
    4K laptop next to a 1440p monitor), so moving the window there does not have to draw them."""
    from rstools import icons
    p = CURRENT or PALETTES["light"]
    text = getattr(root, "ui_scale", 1.0) / max(getattr(root, "dpi_scale", 1.0), 0.01)     # the text size factor
    for dpi in dpis:
        k = text * dpi / BASE_DPI
        size, gap = _indicator_size(k)
        for _name, kind, on, box, line, mark in _indicator_specs(p):
            indicator_image(kind, on, size, gap, box, line, mark or box, p["bg"], spare=1)
            if kind == "check":                     # and widgets.CheckGrid's, on the window and a highlighted row
                indicator_image(kind, on, size, gap, box, line, mark or box, p["bg"])
                indicator_image(kind, on, size, gap, box, line, mark or box, p["hover"])
        prewarm_controls(dict(p, name=p.get("name", "light")), k)
        icons.prewarm(root, k, p)


def _indicators(root, style: ttk.Style, p: dict, k: float):
    """Tick boxes and radio buttons drawn at the display's scaling (a tick and a dot in proportion), in the
    theme's colours. The images are redrawn in place, so every tick box changes at once.

    Each image is one row taller than the mark and the element asks for the mark's height only: ttk draws an
    image in a place exactly its own height with one empty call more (Tk 9.0's Ttk_Fill), about 0.05 ms on
    Windows, while one cut to its place's height (the spare row left out) is one call. The element is made for
    each size, as the height it asks for is fixed when it is made."""
    size, gap = _indicator_size(k)
    images = root.__dict__.setdefault("_indicator_images", {})
    # (the accent too: "Use Windows setting" keeps the name light or dark with the Windows accent colour)
    key = (p["name"], p.get("accent"), p.get("accent_fg"), size, gap)
    if root.__dict__.get("_indicator_key") != key:
        for name, kind, on, box, line, mark in _indicator_specs(p):
            img = images.get(name) or images.setdefault(name, tk.PhotoImage(master=root))
            img.configure(data=indicator_image(kind, on, size, gap, box, line, mark or box, p["bg"], spare=1),
                          format=IMAGE_FORMAT)
        root._indicator_key = key
    root._indicator_size = (size, gap)       # the mark's size (widgets.CheckGrid draws the same marks)
    have = style.element_names()
    names = {}
    for cls, old, new in _SWAP:
        names[cls] = sized = new.replace("TPT.", f"TPT{size}_{gap}.", 1)
        if sized not in have:
            kind = "check" if cls == "TCheckbutton" else "radio"
            style.element_create(sized, "image", images[kind],
                                 ("disabled", "selected", images[f"{kind}_on_dis"]),
                                 ("disabled", images[f"{kind}_off_dis"]), ("selected", images[f"{kind}_on"]),
                                 sticky="", height=size)
        style.layout(cls, _swap_prefix(style.layout(cls), old, sized))
    saved = root.__dict__.get("_focus_layouts", {}).get(style.theme_use())
    if saved:                                   # the focus-outline switch restores these layouts
        for cls, old, _new in _SWAP:
            if cls in saved:
                saved[cls] = _swap_prefix(saved[cls], old, names[cls])


# --------------------------------------------------------------------------- #
# Windows 11 controls: buttons, text boxes, tabs, scrollbars, sliders and progress bars drawn as images for the
# display's scaling and text size, in the theme's colours (the clam theme's own are square and fixed-width)
# --------------------------------------------------------------------------- #
@lru_cache(maxsize=1024)
def rounded_image(w: int, h: int, radius: float, fill: str, edge: str = "", edge_w: float = 0.0, line: str = "",
                  line_w: float = 0.0, inset_x: float = 0.0, inset_y: float = 0.0, top_only: bool = False,
                  dot: str = "", dot_r: float = 0.0, behind: str = "", spare: int = 0,
                  rows: Tuple[int, int] = (0, 0)) -> str:
    """A w x h rounded rectangle, anti-aliased, transparent outside it: `fill` inside an `edge` outline edge_w
    wide, an optional `line` along its bottom line_w high (a Windows 11 text box's focus line, the chosen tab's
    bar) and an optional `dot` in the middle (a slider's grip). inset_x / inset_y leave transparent margins (a
    thin scrollbar thumb in a wider bar); top_only rounds the top corners only (a tab). SVG (IMAGE_FORMAT).

    `behind`: the colour the image sits on, painted under it, so the image is solid: Tk draws an image with
    see-through pixels several times slower, and every control is redrawn often.

    `spare`: rows of `behind` below the shape (a button's image one row taller than the button: see
    _exact_buttons).

    `rows` (first row, number of rows): only that band of the drawing, `behind` below the shape (a section card's
    top, middle and bottom: see _card_rows)."""
    x0, y0, x1, y1 = inset_x, inset_y, w - inset_x, h - inset_y
    outline = _rounded_points(x0, y0, x1, y1, radius, top_only)
    top, count = rows
    body = f'<rect width="{w}" height="{max(h + spare, top + count)}" fill="{behind}"/>' if behind else ""
    if edge and edge_w:
        body += _polygon(outline, edge)
        body += _polygon(_rounded_points(x0 + edge_w, y0 + edge_w, x1 - edge_w, y1 - edge_w,
                                         max(0.0, radius - edge_w), top_only), fill)
    else:
        body += _polygon(outline, fill)
    if line and line_w:
        body += _polygon(_below(outline, y1 - line_w), line)
    if dot and dot_r:
        body += f'<circle cx="{_num(w / 2)}" cy="{_num(h / 2)}" r="{_num(dot_r)}" fill="{dot}"/>'
    if count:
        return svg(w, count, body, view=f"0 {top} {w} {count}")
    return svg(w, h + spare, body)


# the plain middle of each drawn image, in pixels: ttk stretches an image element by tiling its middle, so a wide
# middle keeps that to a few copies (a 2-pixel middle made every text box hundreds of tiles, redrawn on each change,
# and the window's redraws many times slower)
_MID = 48
# the middle of a wide control's image (a box, a button, a card), filled by repeating it: Tk draws each repeat
# separately (on Windows a call to the system each), and a box 900 pixels wide took 19 of them for each strip of
# its 9-slice image, a card about 300. A middle this wide fills most controls in one
_WIDE = 512
# a section card's middle: wider still, as cards are (a page's Run card spans the page: about 1,270 pixels in a
# maximised window on a 2560-pixel screen), so its three bands are drawn in one piece each (see _card_rows)
_CARD_WIDE = 2048


def _top_cut(b: int) -> Tuple[int, int, int, int]:
    """The 9-slice border of a button's, box's or tab's image, cut in 8 pieces, not 9: no top strip, so its top
    corners are drawn with its middle (the image is taller than the control, see _control_sizes, so its middle
    is drawn once, from the top). ttk draws each strip of an image element with one call more than it needs (an
    empty one: Tk 9.0's Ttk_Fill), and on Windows every call, even an empty one, costs about as much as a small
    picture: 9 calls for a box instead of 15."""
    return b, 0, b, b


def _control_sizes(k: float, hc: bool) -> Dict[str, Any]:
    """The drawn controls' measures (pixels) at scaling k: corner radius, outline, the 9-slice image side and
    border, and the bar, thumb and grip sizes."""
    r = 0.0 if hc else 4 * k
    edge = 2.0 if hc else max(1.0, round(k))
    border = int(r) + int(edge) + 2
    # the image is taller than any button or box at this scaling (about 32 pixels at 100%): see _TOP_CUT
    return {"r": r, "edge": edge, "side": 2 * border + max(_MID, round(_MID * k)), "border": border,
            "line": max(1.0, round(k)), "focus_line": max(2.0, round(2 * k)),
            "bar": max(8, round(12 * k)), "thumb": max(4.0, round(6 * k)), "thumb_hot": max(6.0, round(8 * k)),
            "track": max(4, round(4 * k)), "grip": max(14, round(18 * k)), "pbar": max(4, round(6 * k)),
            "card_r": 0.0 if hc else 6 * k, "card_border": int(0.0 if hc else 6 * k) + int(edge) + 2}


def rail_colours(p: dict) -> Dict[str, str]:
    """The tools list down the left of the main window: a pointed-at tool, the one shown and its text."""
    hc = p.get("name") == "contrast"
    return {"rail_hover": _mix(p["bg"], p["hover"], 0.55), "rail_sel": p["select"] if hc else p["hover"],
            "rail_sel_fg": (p.get("select_fg") or p["fg"]) if hc else p["fg"]}


def _control_specs(p: dict, z: Dict[str, Any]) -> Dict[str, Tuple]:
    """Each drawn control image: name -> rounded_image arguments."""
    s, r, e = z["side"], z["r"], z["edge"]
    w = 2 * z["border"] + _WIDE                 # wide, as boxes and buttons are: see _WIDE
    hc = p["name"] == "contrast"
    c, ce = p["control"], p["control_edge"]
    rail = rail_colours(p)
    out: Dict[str, Tuple] = {
        "btn": (w, s, r, c, ce, e),
        "btn_hover": (w, s, r, p["control_hover"], ce, e),
        "btn_press": (w, s, r, p["control_press"], ce, e),
        "btn_focus": (w, s, r, c, p["accent"], max(e, 2.0 if hc else e)),
        # high contrast draws a control that is not available in its green, edge and text, as Windows does, so a
        # greyed Stop or Open output is not taken for one that works
        "btn_dis": (w, s, r, p["bg"], p["disabled"] if hc else ce, e),
        "run": (w, s, r, p["accent"], p["accent"], e),
        "run_hover": (w, s, r, p["accent_hover"], p["accent_hover"], e),
        "run_press": (w, s, r, p["select"] if hc else p["accent_press"], p["accent"], e),
        "run_dis": (w, s, r, p["control"], p["disabled"] if hc else ce, e),
        "field": (w, s, r, p["field"], ce, e, p["input_line"], z["line"]),
        "field_hover": (w, s, r, p["field_hover"], ce, e, p["input_line"], z["line"]),
        "field_focus": (w, s, r, p["field"], ce if not hc else p["accent"], e, p["accent"], z["focus_line"]),
        "field_dis": (w, s, r, p["bg"], p["disabled"] if hc else ce, e),
        "tab": (w, s, r, p["bg"], p["bg"], e, "", 0.0, 0.0, 0.0, True),
        "tab_hover": (w, s, r, p["control_hover"], p["control_hover"], e, "", 0.0, 0.0, 0.0, True),
        "tab_sel": (w, s, r, p["select"] if hc else p["bg"], p["border"] if hc else p["bg"], e,
                    p["accent"], z["focus_line"] + 1, 0.0, 0.0, True),
        "rail": (w, s, r, p["bg"]),
        "rail_hover": (w, s, r, rail["rail_hover"], p["border"] if hc else "", e if hc else 0.0),
        "rail_sel": (w, s, r, rail["rail_sel"]),
    }
    bar, grip = z["bar"], z["grip"]
    for way in ("v", "h"):
        for state, width, colour in (("", z["thumb"], p["thumb"]), ("_hot", z["thumb_hot"], p["thumb_hot"])):
            across = (bar - width) / 2
            long = 2 * (bar // 2) + _MID
            w, h = (bar, long) if way == "v" else (long, bar)
            out[f"{way}thumb{state}"] = (w, h, width / 2, colour, "", 0.0, "", 0.0,
                                         across if way == "v" else 1.0, 1.0 if way == "v" else across)
    t = z["track"]
    out["track"] = (2 * (t // 2 + 1) + _MID, t, t / 2, p["trough"], p["border"] if hc else "", e if hc else 0.0)
    out["grip"] = (grip, grip, grip / 2, p["control"], ce, e, "", 0.0, 0.0, 0.0, False, p["accent"], grip * 0.22)
    out["grip_hot"] = (grip, grip, grip / 2, p["control"], ce, e, "", 0.0, 0.0, 0.0, False, p["accent"], grip * 0.3)
    out["grip_dis"] = (grip, grip, grip / 2, p["bg"], ce, e, "", 0.0, 0.0, 0.0, False, p["disabled"], grip * 0.22)
    pb = z["pbar"]
    out["ptrough"] = (2 * (pb // 2 + 1) + _WIDE, pb, pb / 2, p["trough"], p["border"] if hc else "", e if hc else 0.0)
    out["pbar"] = (2 * (pb // 2 + 1) + _WIDE, pb, pb / 2, p["accent"])
    cs = 2 * z["card_border"] + _CARD_WIDE     # a section (ttk.Labelframe): an outlined card in the window colour,
    for piece in _card_rows(z):                 # so what is in it keeps its colours; drawn in three bands
        out[piece] = (cs, 2 * z["card_border"] + _WIDE, z["card_r"], p["bg"], p["card_edge"], e)
    return out


def _card_rows(z: Dict[str, Any]) -> Dict[str, Tuple[int, int]]:
    """A section card's three images, as bands of one drawing (first row, number of rows): its top edge and
    corners, its middle (the side edges, repeated down a tall card) and its bottom edge and corners.

    A 9-slice image drew each card in about 20 calls, 8 of them empty: ttk draws a strip with one empty call more
    when its picture is exactly as tall as its place (Tk 9.0's Ttk_Fill), and a card's top and bottom strips
    always are, while cards differ in height. Each cap here is one row taller than its place (that row is never
    drawn) and the middle is taller than most cards, so each band is drawn in 3 calls: 9 for a card."""
    b = z["card_border"]
    return {"card_top": (0, b + 1), "card_body": (b, _WIDE), "card_bottom": (b + _WIDE, b + 1)}


# images drawn one row taller than the place they fill, the element asking for one row less (the progress bar,
# which is its image's height, and a slider's grip, placed at the size it asks for): ttk draws an image in a
# place exactly its height with one empty call more (Tk 9.0's Ttk_Fill), so each piece is one call, not two
_SPARE_ROW = ("ptrough", "pbar", "grip", "grip_hot", "grip_dis")


def _drawn(name: str, args: Tuple, p: dict, cards: Dict[str, Tuple[int, int]]) -> str:
    """The SVG of the drawn control image `name` (see _control_specs)."""
    return rounded_image(*args, behind=_behind(name, p), rows=cards.get(name, (0, 0)),
                         spare=1 if name in _SPARE_ROW else 0)


# each drawn element's kind -> the end of its name, as clam names that part (ttk finds a slider's grip, a scrollbar's
# thumb and a progress bar's bar by these endings, so the drawn ones keep them)
_PARTS = {"button": "Button.border", "run": "Run.border", "field": "Entry.field", "combo": "Combobox.field",
          "tab": "Notebook.tab", "vthumb": "Vertical.Scrollbar.thumb", "hthumb": "Horizontal.Scrollbar.thumb",
          "track": "Horizontal.Scale.trough", "grip": "Horizontal.Scale.slider",
          "ptrough": "Horizontal.Progressbar.trough", "pbar": "Horizontal.Progressbar.pbar",
          "card": "Labelframe.border", "card_top": "Labelframe.top", "card_bottom": "Labelframe.bottom",
          "rail": "Rail.border"}
# (layout to change, the drawn element's kind): it replaces clam's part of that name (or a drawn one of another size)
_CONTROL_SWAPS = (("TButton", "button"), ("TEntry", "field"), ("TCombobox", "combo"), ("Suggest.TCombobox", "combo"),
                  ("TNotebook.Tab", "tab"), ("Rail.TRadiobutton", "rail"))


def _control_elements(style: ttk.Style, images: Dict[str, tk.PhotoImage], z: Dict[str, Any]) -> Dict[str, str]:
    """The drawn elements for scaling z (made once per size: an element's 9-slice border is fixed when it is
    made), by kind. The images are the same for every size: they are redrawn in place."""
    b, pad = z["border"], int(z["edge"])
    tag = f"TPT{z['side']}_{z['bar']}_{z['grip']}_{z['pbar']}_{z['track']}_{z['card_border']}_{int(z['edge'])}"
    have = set(style.element_names())
    names = {kind: f"{tag}.{part}" for kind, part in _PARTS.items()}

    def make(kind, *args, **kw):
        # an image element asks for its image's whole size: ask only for the rounded ends (the wide middle
        # is for drawing, see _MID), so no control grows
        if kind in ("vthumb", "hthumb"):
            kw.setdefault("width", z["bar"] if kind == "vthumb" else 2 * half)
            kw.setdefault("height", 2 * half if kind == "vthumb" else z["bar"])
        elif kind in ("track", "ptrough", "pbar"):
            kw.setdefault("width", 2 * (z["track" if kind == "track" else "pbar"] // 2 + 1))
            if kind != "track":
                kw.setdefault("height", z["pbar"])          # one row less than its image (see _SPARE_ROW)
        elif kind == "card":
            kw.setdefault("width", 2 * z["card_border"])
            kw.setdefault("height", 2 * z["card_border"])
        elif kind == "grip":
            kw.setdefault("width", z["grip"])
            kw.setdefault("height", z["grip"])              # (see _SPARE_ROW)
        else:
            kw.setdefault("width", 2 * b)
            kw.setdefault("height", 2 * b)
        if names[kind] not in have:
            style.element_create(names[kind], "image", *args, **kw)
    i = images
    half = z["bar"] // 2
    cut = _top_cut(b)
    make("button", i["btn"], ("disabled", i["btn_dis"]), ("pressed", i["btn_press"]), ("active", i["btn_hover"]),
         ("focus", i["btn_focus"]), border=cut, padding=pad, sticky="nsew")
    make("run", i["run"], ("disabled", i["run_dis"]), ("pressed", i["run_press"]), ("active", i["run_hover"]),
         border=cut, padding=pad, sticky="nsew")
    for kind in ("field", "combo"):
        make(kind, i["field"], ("disabled", i["field_dis"]), ("focus", i["field_focus"]),
             ("hover", i["field_hover"]), border=cut, padding=pad, sticky="nsew")
    make("tab", i["tab"], ("selected", i["tab_sel"]), ("active", i["tab_hover"]), border=cut, padding=pad,
         sticky="nsew")
    make("vthumb", i["vthumb"], ("pressed", i["vthumb_hot"]), ("active", i["vthumb_hot"]),
         border=(0, half, 0, half), padding=0, sticky="nsew")
    make("hthumb", i["hthumb"], ("pressed", i["hthumb_hot"]), ("active", i["hthumb_hot"]),
         border=(half, 0, half, 0), padding=0, sticky="nsew")
    t, pb = z["track"] // 2 + 1, z["pbar"] // 2 + 1
    make("track", i["track"], border=(t, 0, t, 0), padding=0, sticky="ew")
    make("grip", i["grip"], ("disabled", i["grip_dis"]), ("pressed", i["grip_hot"]), ("active", i["grip_hot"]),
         padding=0, sticky="")
    make("ptrough", i["ptrough"], border=(pb, 0, pb, 0), padding=0, sticky="nsew")
    make("pbar", i["pbar"], border=(pb, 0, pb, 0), padding=0, sticky="nsew")
    cb = z["card_border"]
    make("card", i["card_body"], border=(cb, 0, cb, 0), padding=int(z["edge"]), sticky="nsew", height=1)
    for cap in ("card_top", "card_bottom"):
        make(cap, i[cap], border=(cb, 0, cb, 0), padding=0, sticky="ew", width=2 * cb, height=cb)
    make("rail", i["rail"], ("selected", i["rail_sel"]), ("active", i["rail_hover"]), border=cut, padding=0,
         sticky="nsew")
    return names


def _swap_prefix(layout, part: str, new: str):
    """A layout with clam's part `part`, or a drawn one of the same part made for another scaling, as `new`."""
    out = []
    for name, opts in layout or []:
        opts = dict(opts)
        if "children" in opts:
            opts["children"] = _swap_prefix(opts["children"], part, new)
        drawn = name.startswith("TPT") and name.endswith("." + part)
        if name == part or drawn:
            opts.pop("border", None)        # clam's border flag hides a drawn element's children (the text)
            name = new
        out.append((name, opts))
    return out


def _arrow_inside(layout):
    """A drop-down box's layout with its arrow inside the drawn field (clam puts it beside the field)."""
    arrows = [(n, o) for n, o in layout if n.endswith("downarrow")]
    out = []
    for name, opts in layout:
        if name.endswith("downarrow"):
            continue
        if arrows and name.startswith("TPT") and name.endswith(".Combobox.field"):
            opts = dict(opts, children=arrows + [c for c in opts.get("children", [])
                                                  if not c[0].endswith("downarrow")])
        out.append((name, opts))
    return out


def _controls(root, style: ttk.Style, p: dict, k: float):
    """Buttons, text boxes, drop-down boxes, tabs, scrollbars, sliders and progress bars drawn at the display's
    scaling in the theme's colours. Each layout keeps its own parts (focus outline, padding, text), so every
    widget works as before; only how its frame is drawn changes."""
    hc = p["name"] == "contrast"
    z = _control_sizes(k, hc)
    images = root.__dict__.setdefault("_control_images", {})
    specs = _control_specs(p, z)
    cards = _card_rows(z)
    key = (p["name"], p["accent"], tuple(sorted(z.items())))
    if root.__dict__.get("_control_key") != key:
        for name, args in specs.items():
            img = images.get(name) or images.setdefault(name, tk.PhotoImage(master=root))
            img.configure(data=_drawn(name, args, p, cards), format=IMAGE_FORMAT)
        root._control_key = key
    names = _control_elements(style, images, z)
    saved = root.__dict__.get("_focus_layouts", {}).get(style.theme_use(), {})
    for cls, kind in _CONTROL_SWAPS:
        if cls == "Suggest.TCombobox" and cls not in root.__dict__.get("_layouts", set()):
            continue
        def swap(layout, kind=kind):
            new = _swap_prefix(layout, _PARTS[kind], names[kind])
            return _arrow_inside(new) if kind == "combo" else new
        style.layout(cls, swap(style.layout(cls)))
        if cls in saved:                    # the focus-outline switch restores these layouts
            saved[cls] = swap(saved[cls])
    run = [(names["run"] if n == names["button"] else n, o)
           for n, o in _swap_prefix(saved.get("TButton") or style.layout("TButton"), _PARTS["button"],
                                    names["button"])]
    for accent in ("Run.TButton", "Accent.TButton"):
        style.layout(accent, mouse_layout(root, style, run))
        if accent in saved:
            saved[accent] = run
    # a section: its top and bottom edges as caps the height of their images, the middle between them
    style.layout("TLabelframe", [(names["card_top"], {"side": "top", "sticky": "ew"}),
                                 (names["card_bottom"], {"side": "bottom", "sticky": "ew"}),
                                 (names["card"], {"sticky": "nswe"})])
    _exact_buttons(root, style, p, z, specs, names, saved)
    _exact_boxes(root, style, p, z, specs, names)
    _exact_rail(root, style, p, z, specs, names, saved)
    layouts: Dict[str, Any] = {
        f"{way}.TScrollbar": [(f"{way}.Scrollbar.trough", {"sticky": "nswe", "children": [
            (names[thumb], {"expand": "1", "sticky": "nswe"})]})]          # a thin thumb, no arrows
        for way, thumb in (("Vertical", "vthumb"), ("Horizontal", "hthumb"))}
    layouts["Horizontal.TScale"] = [("Horizontal.Scale.focus", {"sticky": "nswe", "children": [
        (names["track"], {"sticky": "nswe", "children": [(names["grip"], {"side": "left", "sticky": ""})]})]})]
    layouts["Horizontal.TProgressbar"] = [(names["ptrough"], {"sticky": "nswe", "children": [
        (names["pbar"], {"side": "left", "sticky": "ns"})]})]
    for cls, layout in layouts.items():
        style.layout(cls, layout)
    # sections: the title above the card, as Windows 11's settings pages show a group's name
    style.configure("TLabelframe", labeloutside=True, labelmargins=(0, 0, 0, max(2, round(4 * k))))
    style.configure("Horizontal.TProgressbar", thickness=z["pbar"], background=p["bg"])   # seen at round ends
    # the drawn grip carries the accent; behind it the slider shows the window colour (TScale's accent background
    # stays for clam's own look, used when the drawn controls cannot be made)
    style.configure("Horizontal.TScale", background=p["bg"], sliderlength=z["grip"])
    style.map("Horizontal.TScale", background=[("disabled", p["bg"]), ("!disabled", p["bg"])])
    for way in ("Vertical", "Horizontal"):
        style.configure(f"{way}.TScrollbar", troughcolor=p["bg"], bordercolor=p["bg"], lightcolor=p["bg"],
                        darkcolor=p["bg"])


# the buttons' images drawn the buttons' own height (see _exact_buttons): style -> (its images, the element's part)
_EXACT = {"TButton": ("btn", "Button.border"), "Run.TButton": ("run", "Run.border"),
          "Accent.TButton": ("run", "Accent.border")}
_EXACT_STATES = {"btn": ("", "_dis", "_press", "_hover", "_focus"), "run": ("", "_dis", "_press", "_hover")}


def button_heights(root, style: ttk.Style) -> Dict[str, int]:
    """How tall a button of each style is (with an icon: icons are a little taller than the text), from a
    button made and measured without being shown."""
    from rstools import icons
    side = icons._size(root, 1.0)
    probe_img = tk.PhotoImage(master=root, width=side, height=side)
    out = {}
    try:
        for name in _EXACT:
            probe = ttk.Button(root, text="Xg", image=probe_img, compound="left", style=name)
            try:
                out[name] = max(int(probe.winfo_reqheight()), 1)
            finally:
                probe.destroy()
    finally:
        probe_img.configure(width=1, height=1)
        del probe_img
    return out


def _exact_buttons(root, style: ttk.Style, p: dict, z: Dict[str, Any], specs: Dict[str, Tuple],
                   names: Dict[str, str], saved: Dict[str, Any]):
    """Draw every button from an image its own height plus one spare row, cut at the sides only.

    A 9-slice image cut at its bottom too took 9 drawing calls for each button on every redraw: ttk draws each
    strip with one empty call more when the strip's picture is exactly as tall as the place it fills (Tk 9.0's
    Ttk_Fill), and on Windows every call costs about 0.05 ms, even an empty one. Cut only at the sides, from an
    image one row taller than the button, it is 3 calls: the left edge, the middle, the right edge. Every button
    of a style is made the same height (the element asks for it), so the one image fits them all; the heights
    are measured again whenever the sizes change (a text size, scaling or theme)."""
    heights = button_heights(root, style)
    b, pad = z["border"], int(z["edge"])
    images = root.__dict__.setdefault("_control_images", {})
    key = (p["name"], p["accent"], tuple(sorted(z.items())), tuple(sorted(heights.items())))
    remake = root.__dict__.get("_exact_key") != key
    have = set(style.element_names())
    tag = f"TPT{z['side']}_{z['bar']}_{z['grip']}_{z['pbar']}_{z['track']}_{z['card_border']}_{int(z['edge'])}"
    layouts = {}
    for name, (kind, part) in _EXACT.items():
        h = heights[name]
        imgs = []
        for state in _EXACT_STATES[kind]:
            spec = list(specs[kind + state])
            spec[1] = h
            img_name = f"exact_{name}{state}"
            img = images.get(img_name) or images.setdefault(img_name, tk.PhotoImage(master=root))
            if remake:
                img.configure(data=rounded_image(*spec, behind=p["bg"], spare=1), format=IMAGE_FORMAT)
            imgs.append(img)
        element = f"{tag}h{h}.{part}"
        if element not in have:
            state_imgs = [imgs[0]] + [(s, im) for s, im in zip(("disabled", "pressed", "active", "focus"), imgs[1:])]
            style.element_create(element, "image", *state_imgs, border=(b, 0, b, 0), padding=pad,
                                 sticky="nsew", width=2 * b, height=h)
        base = saved.get("TButton") or style.layout("TButton")
        layouts[name] = [(element if n == names["button"] else n, o)
                         for n, o in _swap_prefix(base, _PARTS["button"], names["button"])]
    root._exact_key = key
    for name, layout in layouts.items():
        style.layout(name, mouse_layout(root, style, layout))
        if name in saved:
            saved[name] = layout


# the boxes' images drawn the boxes' own height, as the buttons' (see _exact_boxes): style -> (its kind, its part)
_EXACT_BOXES = {"TEntry": ("field", "Entry.field"), "TCombobox": ("combo", "Combobox.field"),
                "Suggest.TCombobox": ("combo", "Combobox.field")}
_BOX_STATES = (("", ""), ("_dis", "disabled"), ("_focus", "focus"), ("_hover", "hover"))


def box_heights(root, style: ttk.Style) -> Dict[str, int]:
    """How tall a text box or drop-down box of each style is, from one made and measured without being shown."""
    out = {}
    for name in _EXACT_BOXES:
        if name == "Suggest.TCombobox" and name not in root.__dict__.get("_layouts", set()):
            continue
        probe = (ttk.Entry if name == "TEntry" else ttk.Combobox)(root, style=name)
        try:
            out[name] = max(int(probe.winfo_reqheight()), 1)
        finally:
            probe.destroy()
    return out


def _exact_boxes(root, style: ttk.Style, p: dict, z: Dict[str, Any], specs: Dict[str, Tuple],
                 names: Dict[str, str]):
    """Draw every text box and drop-down box from an image its own height plus one spare row, cut at the sides
    only, as the buttons are (_exact_buttons): 3 drawing calls on each redraw instead of 9, 3 of them empty. Every
    box of a style is the same height (the element asks for it); boxes of the same height share their images, so
    there is usually one set. The heights are measured again whenever the sizes change."""
    heights = box_heights(root, style)
    b, pad = z["border"], int(z["edge"])
    images = root.__dict__.setdefault("_control_images", {})
    key = (p["name"], p["accent"], tuple(sorted(z.items())), tuple(sorted(heights.items())))
    remake = root.__dict__.get("_exact_box_key") != key
    have = set(style.element_names())
    tag = f"TPT{z['side']}_{z['bar']}_{z['grip']}_{z['pbar']}_{z['track']}_{z['card_border']}_{int(z['edge'])}"
    slots: Dict[int, list] = {}                 # height -> its images, one per state
    for h in sorted(set(heights.values())):
        n = len(slots)
        imgs = slots[h] = []
        for state, _flag in _BOX_STATES:
            spec = list(specs["field" + state])
            spec[1] = h
            img_name = f"exact_box{n}{state}"
            img = images.get(img_name) or images.setdefault(img_name, tk.PhotoImage(master=root))
            if remake:
                img.configure(data=rounded_image(*spec, behind=p["bg"], spare=1), format=IMAGE_FORMAT)
            imgs.append(img)
    root._exact_box_key = key
    root._exact_box_heights = heights
    for name, (kind, part) in _EXACT_BOXES.items():
        if name not in heights:
            continue
        h = heights[name]
        imgs = slots[h]
        element = f"{tag}h{h}.{part}"
        if element not in have:
            state_imgs = [imgs[0]] + [(flag, im) for (_s, flag), im in zip(_BOX_STATES[1:], imgs[1:])]
            style.element_create(element, "image", *state_imgs, border=(b, 0, b, 0), padding=pad,
                                 sticky="nsew", width=2 * b, height=h)
            have.add(element)
        style.layout(name, [(element if n == names[kind] else n, o)
                            for n, o in _swap_prefix(style.layout(name), part, names[kind])])


RAIL_ICON = 1.3                    # the tools list's icons, this many times the size of the others


def rail_height(root, style: ttk.Style) -> int:
    """How tall an item of the tools list is (its icon over its name), from one made and measured unshown."""
    from rstools import icons
    side = icons._size(root, RAIL_ICON)
    probe_img = tk.PhotoImage(master=root, width=side, height=side)
    try:
        probe = ttk.Radiobutton(root, text="Xg", image=probe_img, compound="top", style="Rail.TRadiobutton")
        try:
            return max(int(probe.winfo_reqheight()), 1)
        finally:
            probe.destroy()
    finally:
        probe_img.configure(width=1, height=1)
        del probe_img


def _exact_rail(root, style: ttk.Style, p: dict, z: Dict[str, Any], specs: Dict[str, Tuple],
                names: Dict[str, str], saved: Dict[str, Any]):
    """Draw the tools list's items from an image their own height plus one spare row, cut at the sides only, as
    the buttons are (_exact_buttons): 3 drawing calls for each item instead of 9, and the list is repainted on
    every change of tool. Every item is the same height (the element asks for it), measured again whenever the
    sizes change."""
    if "Rail.TRadiobutton" not in root.__dict__.get("_layouts", set()):
        return
    h = rail_height(root, style)
    b = z["border"]
    images = root.__dict__.setdefault("_control_images", {})
    key = (p["name"], p["accent"], tuple(sorted(z.items())), h)
    remake = root.__dict__.get("_exact_rail_key") != key
    imgs = []
    for state in ("rail", "rail_sel", "rail_hover"):
        spec = list(specs[state])
        spec[1] = h
        img = images.get("exact_" + state) or images.setdefault("exact_" + state, tk.PhotoImage(master=root))
        if remake:
            img.configure(data=rounded_image(*spec, behind=p["bg"], spare=1), format=IMAGE_FORMAT)
        imgs.append(img)
    root._exact_rail_key = key
    root._exact_rail_height = h
    tag = f"TPT{z['side']}_{z['bar']}_{z['grip']}_{z['pbar']}_{z['track']}_{z['card_border']}_{int(z['edge'])}"
    element = f"{tag}h{h}.{_PARTS['rail']}"
    if element not in style.element_names():
        style.element_create(element, "image", imgs[0], ("selected", imgs[1]), ("active", imgs[2]),
                             border=(b, 0, b, 0), padding=0, sticky="nsew", width=2 * b, height=h)
    name = "Rail.TRadiobutton"
    base = saved.get(name) or style.layout(name)
    layout = [(element if n == names["rail"] else n, o) for n, o in _swap_prefix(base, _PARTS["rail"], names["rail"])]
    style.layout(name, mouse_layout(root, style, layout))
    if name in saved:
        saved[name] = layout


def prewarm_controls(p: dict, k: float):
    """Draw the controls' images for scaling k ahead of time (they are cached)."""
    z = _control_sizes(k, p["name"] == "contrast")
    cards = _card_rows(z)
    for name, args in _control_specs(p, z).items():
        _drawn(name, args, p, cards)


def _behind(name: str, p: dict) -> str:
    """The colour behind a drawn control image: the window's for most, the trough's for a progress bar's bar; a
    slider's grip sits over its track, so it keeps see-through corners (it is small)."""
    return "" if name.startswith("grip") else p["trough"] if name == "pbar" else p["bg"]


def style_text(widget: tk.Text, p: dict):
    widget.configure(background=p["field"], foreground=p["fg"], insertbackground=p["fg"],
                     selectbackground=p["select"], selectforeground=p.get("select_fg", p["fg"]),
                     highlightthickness=2 if p.get("name") == "contrast" else 1,
                     highlightbackground=p.get("card_edge", p["border"]), highlightcolor=p["accent"], relief="flat",
                     borderwidth=0)                 # a log or notes box: the soft edge of a card
    widget.tag_configure("warn", foreground=p["warn"])
    widget.tag_configure("error", foreground=p["error"])
    widget.tag_configure("ok", foreground=p["ok"])
    widget.tag_configure("hint", foreground=p.get("hint", p["muted"]),
                         font="AppHint" if p.get("name") == "contrast" else "")


def table_colours(tree, p: dict) -> None:
    """The hover and shaded-row colours of a table (widgets.table_look). Tk 9 shows the colour of the tag made
    first, so the first call comes after the table's own row colours (a changed or added row keeps its colour)."""
    tree.tag_configure("hover", background=p.get("row_hover", p["hover"]))
    tree.tag_configure("stripe", background=p.get("row_alt", p["field"]))


def apply_menu(menu, p: dict):
    """Colour a menu (and its sub-menus) built after the theme was applied."""
    _recolour(menu, p)


class Frame(tk.Frame):
    """A frame that only holds other controls (no padding, no style of its own): a plain Tk frame in the window
    colour, recoloured with the theme. It fills its background in one call on Windows, where a ttk.Frame draws it
    into a picture of its whole size and copies that in, and it is made in a hundredth of the time."""

    def __init__(self, master=None, **kw):
        kw.setdefault("background", (CURRENT or PALETTES["light"])["bg"])
        kw.setdefault("borderwidth", 0)
        kw.setdefault("highlightthickness", 0)
        super().__init__(master, **kw)


def _recolour(widget, p: dict):
    if isinstance(widget, Frame):
        widget.configure(background=p["bg"])
    elif isinstance(widget, tk.Text):
        style_text(widget, p)
        if callable(after := getattr(widget, "_after_theme", None)):    # a box's own tags (the track map's Trains)
            after(p)
    elif getattr(widget, "_table_look", False):      # a table's shaded rows (its own row colours are its own)
        table_colours(widget, p)
    elif isinstance(widget, tk.Canvas):
        widget.configure(background=p["bg"])
    elif isinstance(widget, tk.Toplevel):          # dialogs and windows opened before the theme changed
        widget.configure(background=p["bg"])
        _dark_title_bar(widget, p.get("name") != "light")
    elif isinstance(widget, tk.Listbox):            # e.g. the Settings page list
        edged = getattr(widget, "_edged", False)     # a list in a form (an edge like a box's) or a page list
        widget.configure(background=p.get("field", p["panel"]), foreground=p["fg"], selectbackground=p["select"],
                         selectforeground=p.get("select_fg", p["fg"]),
                         highlightbackground=p["border"] if edged else p["bg"],
                         highlightcolor=p["accent"] if edged else p["bg"], disabledforeground=p["disabled"])
    elif getattr(widget, "_placeholder", None) is not None:    # a grey hint inside a box (widgets.Placeholder)
        widget._placeholder._update()
    elif isinstance(widget, tk.Menu):
        widget.configure(background=p["panel"], foreground=p["fg"], activebackground=p["select"],
                         activeforeground=p.get("select_fg", p["fg"]), selectcolor=p["fg"],
                         disabledforeground=p["disabled"], relief="flat", borderwidth=1)
    if widget.__dict__.get("_own_window"):           # a frame shown as a window (see own_window)
        _dark_title_bar(widget, p.get("name") != "light")
    for child in widget.winfo_children():
        _recolour(child, p)


# --------------------------------------------------------------------------- #
# keyboard focus cues, as Windows draws them
# --------------------------------------------------------------------------- #
_FOCUS_CLASSES = ("TNotebook.Tab", "TCheckbutton", "TRadiobutton", "TButton", "Run.TButton", "Accent.TButton",
                  "Rail.TRadiobutton")


KEYBOARD = "Kbd."                  # the prefix of a control's style while the keyboard has brought it focus
_GAP = "TPT.gap."                  # a focus outline's room, left blank (see _gap_focus)
# the styles given a keyboard version up front (one made later restyles every control once, see keyboard_focus)
_KEYBOARD_STYLES = _FOCUS_CLASSES + ("Bold.TCheckbutton",)


def _rename_focus(layout, rename):
    out = []
    for name, opts in layout or []:
        opts = dict(opts)
        if opts.get("children"):
            opts["children"] = _rename_focus(opts["children"], rename)
        out.append((rename(name), opts))
    return out


def _gap_focus(root, style: ttk.Style, layout):
    """The layout with each focus outline replaced by a blank element of the same size: the control is the same
    size with or without its outline, so showing one never moves the controls round it."""
    blank = root.__dict__.get("_focus_blank")
    if blank is None:
        blank = root.__dict__["_focus_blank"] = tk.PhotoImage(master=root)    # empty: nothing to draw
    have = set(style.element_names())

    def rename(name):
        if not name.endswith(".focus") or name.startswith(_GAP):
            return name
        if _GAP + name not in have:
            thickness = int(float(style.lookup(".", "focusthickness") or 1))      # the outline's own room
            # sized by its padding alone: an image with no pixels and no border is never drawn (a 1-pixel one with
            # a border was drawn in 8 calls on every redraw of every button, tick box and radio button)
            style.element_create(_GAP + name, "image", blank, border=0, padding=thickness, sticky="")
            have.add(_GAP + name)
        return _GAP + name
    return _rename_focus(layout, rename)


def _show_focus(layout):
    return _rename_focus(layout, lambda name: name[len(_GAP):] if name.startswith(_GAP) else name)


def mouse_layout(root, style: ttk.Style, layout):
    """The layout a control has while it is not reached with the keyboard: with the outline's room left blank
    where the focus outlines follow the keyboard (watch_focus_cues), else as it is."""
    return _gap_focus(root, style, layout) if root.__dict__.get("_focus_watched") else layout


def focus_cues(root):
    """Windows only draws the focus outline on tabs, tick boxes and buttons when the keyboard (Tab) brought
    focus there, never after a mouse click. ttk always draws it, so every control's outline is left blank
    and only the control reached with Tab is switched to a keyboard style that draws it (keyboard_focus).
    Done when the theme's layouts change (a theme, colours or scaling), when every control is restyled
    anyway: a change of layout makes Tk restyle every control in the window, so switching all of them
    between keyboard and mouse use took about 0.1 s each time, and moved them by the outline's 2 pixels."""
    style = ttk.Style(root)
    theme_now = style.theme_use()
    saved = root.__dict__.setdefault("_focus_layouts", {})
    if theme_now not in saved:                      # the theme's own layouts, kept to restore
        saved[theme_now] = {cls: style.layout(cls) for cls in _FOCUS_CLASSES}
    keyboard_focus(root, None)                      # (its keyboard style is about to be made again)
    for cls, layout in saved[theme_now].items():
        style.layout(cls, _gap_focus(root, style, layout))
    made: set = set()
    root.__dict__["_keyboard_styles"] = made
    for name in _KEYBOARD_STYLES:
        _keyboard_style(root, style, name, made)


def _keyboard_style(root, style: ttk.Style, name: str, made: set) -> str:
    """Make the keyboard version of the style `name` (its layout with the outline drawn); '' if it has none."""
    kbd = KEYBOARD + name
    if kbd in made:
        return kbd
    try:
        layout = style.layout(name)                 # its own, or the one it falls back to
    except tk.TclError:
        return ""
    shown = _show_focus(layout)
    if shown == layout:                             # no outline in it: nothing to show
        return ""
    style.layout(kbd, shown)
    made.add(kbd)
    return kbd


def keyboard_focus(root, widget):
    """Give `widget` (reached with the keyboard) its focus outline, and take it away from the control that had
    it; None takes it away only. Only these controls are restyled, not the whole window."""
    had = root.__dict__.pop("_keyboard_widget", None)
    if had is not None and had[0]() is not None:
        try:
            had[0]().configure(style=had[1])
        except tk.TclError:                         # closed since
            pass
    if widget is None:
        return
    try:
        own = str(widget.cget("style"))
        name = own or widget.winfo_class()
    except (tk.TclError, AttributeError):          # not a ttk control (a text box, a list)
        return
    if name.startswith(KEYBOARD):
        return
    style = ttk.Style(root)
    made = root.__dict__.setdefault("_keyboard_styles", set())
    # a notebook draws the outline on its tabs (its 'Name.Tab' style); a style not made up front is made now
    tab = name.endswith("TNotebook")
    if not _keyboard_style(root, style, name + ".Tab" if tab else name, made):
        return
    widget.configure(style=KEYBOARD + name)
    # held weakly: a dialog closed with Esc or Enter after Tab is not kept in memory by its last control
    import weakref
    root._keyboard_widget = (weakref.ref(widget), own)


def watch_focus_cues(root):
    """Show the focus outline on a control reached with the keyboard (Tk sends <<TraverseIn>> when Tab or
    Shift+Tab moves to a control), and take it away on a mouse click. Tab itself is left alone, so keyboard
    navigation works exactly as before."""
    def show(event):
        try:
            widget = event.widget if not isinstance(event.widget, str) else root.nametowidget(event.widget)
        except (KeyError, tk.TclError):
            return
        keyboard_focus(root, widget)

    def hide(_e=None):
        if "_keyboard_widget" in root.__dict__:
            keyboard_focus(root, None)
    root.bind_all("<<TraverseIn>>", show, add="+")
    root.bind_all("<ButtonPress>", hide, add="+")
    root._focus_watched = True
    focus_cues(root)


def base_style(widget) -> str:
    """A control's style as made, without the keyboard prefix it has while the keyboard brought it focus."""
    name = str(widget.cget("style"))
    return name[len(KEYBOARD):] if name.startswith(KEYBOARD) else name


# --------------------------------------------------------------------------- compact layout (short screens)
COMPACT = {"on": False}
COMPACT_BELOW = 900          # screen height (logical pixels) below which the layout is compact


def tip(widget, caption: str = ""):
    """Mark a description or tip label: it is hidden in the compact layout (its text stays in the hover
    help), and stays hidden even when a tab shows it again after a mode change.

    With a `caption` the label shows only an info icon and the caption (e.g. 'Tips'); its full text appears
    when the mouse rests on it (or on a click), so long notes don't crowd the controls. Setting the label's
    text later (as each mode does) updates the hover text; an empty text hides the caption too."""
    widget._tip = True
    widget.bind("<Map>", _hide_if_compact, add="+")
    if caption:
        _caption(widget, caption)
    return collapse_empty(widget)


def collapse_empty(widget):
    """A note label that takes no room while it has nothing to show (an empty label is as tall as a line of
    text) and comes back when text is set. Hiding and showing it for a mode works as before."""
    if getattr(widget, "_collapses", False):
        return widget
    widget._collapses = True
    real = widget.configure

    def configure(cnf=None, **kw):
        if isinstance(cnf, dict):
            kw, cnf = {**cnf, **kw}, None
        out = real(cnf, **kw) if (cnf is not None or kw) else real()
        if "text" in kw or "image" in kw:
            _fit(widget)
        return out
    widget.configure = widget.config = configure        # this label only
    hide = widget.grid_remove

    def grid_remove():
        hide()
        widget._collapsed = False                        # hidden for a mode: text set later must not show it
    widget.grid_remove = grid_remove
    widget.bind("<Map>", lambda _e: _fit(widget), add="+")
    return widget


def _fit(widget):
    try:
        empty = not str(widget.cget("text")) and not str(widget.cget("image"))
        if empty and widget.winfo_manager() == "grid":
            widget.grid_remove()
            widget._collapsed = True
        elif not empty and getattr(widget, "_collapsed", False):
            widget._collapsed = False
            if not (COMPACT["on"] and getattr(widget, "_tip", False)):
                widget.grid()
    except tk.TclError:
        pass


def _caption(widget, caption: str):
    from rstools import icons
    from rstools.widgets import Tooltip
    hover = Tooltip(widget, "", delay=150)
    real = widget.configure

    def configure(cnf=None, **kw):
        if isinstance(cnf, dict):
            kw, cnf = {**cnf, **kw}, None
        if "text" in kw:
            hover.text = str(kw.pop("text") or "")
            kw["text"] = caption if hover.text else ""
            # grey, as the caption: in the accent (red for some Windows accents) it read as a warning (B8)
            kw["image"] = icons.image(widget, "info", "muted", 0.9) if hover.text else ""
        return real(cnf, **kw) if (cnf is not None or kw) else real()
    full = str(widget.cget("text"))
    widget.configure = widget.config = configure        # this label only
    # reachable with Tab (IMP-15): focus shows the full text as the mouse does, Enter or Space shows it at once
    widget.configure(text=full, compound="left", cursor="question_arrow", style="Caption.TLabel",
                     takefocus=lambda *_w: 1 if hover.text else 0)   # Tk itself skips one not shown
    # "break": the tips' shared bind tag (after this one) would otherwise hide the tip again at once
    widget.bind("<Button-1>", lambda _e: (hover.show(), "break")[1], add="+")
    for key in ("<Return>", "<KP_Enter>", "<space>"):
        widget.bind(key, lambda _e: (hover.show(), "break")[1], add="+")
    widget.bind("<Escape>", hover.hide, add="+")
    widget.full_text = lambda: hover.text


def _hide_if_compact(event):
    if COMPACT["on"]:
        try:
            event.widget.after_idle(event.widget.grid_remove)
        except Exception:
            pass


def set_compact(root, on: bool):
    """Compact layout: description and tip labels hidden, tighter section frames. Set once at start-up."""
    COMPACT["on"] = bool(on)
    if not on:
        return
    stack = [root]
    while stack:
        w = stack.pop()
        stack.extend(w.winfo_children())
        try:
            if getattr(w, "_tip", False):
                w.grid_remove()
            elif w.winfo_class() == "TLabelframe":
                w.configure(padding=(6, 3, 6, 4))
        except Exception:
            pass
