"""Small icons for buttons, tabs and help captions, drawn in code (no image files, no third-party artwork).

Each icon is a few shapes (outlines, dots, bars) in a unit square, written as SVG in a colour taken from the theme
in use; Tk 9 draws it, anti-aliased, at the display's scaling. The images are kept per window and redrawn in place
when the theme or scaling changes, so every button that shows one changes at once.
"""
from __future__ import annotations

from functools import lru_cache
import tkinter as tk
from typing import Dict, Sequence, Tuple

Point = Tuple[float, float]
BASE = 14                                        # icon size in pixels at 100% scaling and normal text size
W = 0.085                                        # outline width (about 1.4 px at 16 px)


# --------------------------------------------------------------------------- shapes (unit square, y down)
# Each shape is SVG with C for its colour. Outlines and lines have round ends and corners.
def _n(v: float) -> str:
    return f"{v:.3f}".rstrip("0").rstrip(".") or "0"


def _pts(pts: Sequence[Point]) -> str:
    return " ".join(f"{_n(x)},{_n(y)}" for x, y in pts)


def _circle(cx: float, cy: float, r: float) -> str:
    return f'<circle cx="{_n(cx)}" cy="{_n(cy)}" r="{_n(r)}" fill="C"/>'


def _ring(cx: float, cy: float, r: float, width: float = W) -> str:
    return f'<circle cx="{_n(cx)}" cy="{_n(cy)}" r="{_n(r)}" fill="none" stroke="C" stroke-width="{_n(width)}"/>'


def _oval(cx: float, cy: float, a: float, b: float, width: float = W) -> str:
    return (f'<ellipse cx="{_n(cx)}" cy="{_n(cy)}" rx="{_n(a)}" ry="{_n(b)}" fill="none" stroke="C" '
            f'stroke-width="{_n(width)}"/>')


def _box(x0: float, y0: float, x1: float, y1: float, r: float = 0.0, outline: float = 0.0) -> str:
    paint = f'fill="none" stroke="C" stroke-width="{_n(outline)}"' if outline else 'fill="C"'
    return (f'<rect x="{_n(x0)}" y="{_n(y0)}" width="{_n(x1 - x0)}" height="{_n(y1 - y0)}" rx="{_n(r)}" '
            f'{paint}/>')


def _polygon(pts: Sequence[Point], outline: float = 0.0) -> str:
    paint = (f'fill="none" stroke="C" stroke-width="{_n(outline)}" stroke-linejoin="round"' if outline
             else 'fill="C"')
    return f'<polygon points="{_pts(pts)}" {paint}/>'


def _line(pts: Sequence[Point], width: float) -> str:
    return (f'<polyline points="{_pts(pts)}" fill="none" stroke="C" stroke-width="{_n(width)}" '
            'stroke-linecap="round" stroke-linejoin="round"/>')


SHAPES: Dict[str, str] = {
    # help: a ring with an 'i'
    "info": _ring(0.5, 0.5, 0.40) + _circle(0.5, 0.31, 0.065) + _line([(0.5, 0.46), (0.5, 0.72)], 0.11),
    "run": _polygon([(0.30, 0.18), (0.30, 0.82), (0.82, 0.50)]),
    "folder": _polygon([(0.08, 0.24), (0.38, 0.24), (0.47, 0.34), (0.92, 0.34), (0.92, 0.80), (0.08, 0.80)], W),
    "file": (_polygon([(0.20, 0.08), (0.58, 0.08), (0.80, 0.30), (0.80, 0.92), (0.20, 0.92)], W)
             + _line([(0.58, 0.08), (0.58, 0.30), (0.80, 0.30)], W)
             + _line([(0.34, 0.55), (0.66, 0.55)], W) + _line([(0.34, 0.72), (0.66, 0.72)], W)),
    "add": _line([(0.5, 0.18), (0.5, 0.82)], 0.12) + _line([(0.18, 0.5), (0.82, 0.5)], 0.12),
    "stop": _box(0.24, 0.24, 0.76, 0.76, 0.06),
    # a navigation list's chosen page: a short bar at its left, as Windows 11's settings show; and nothing, to keep
    # the other pages' text in line
    "chosen": _box(0.10, 0.22, 0.30, 0.78, 0.10),
    "blank": "",
    "pause": _box(0.26, 0.20, 0.42, 0.80, 0.04) + _box(0.58, 0.20, 0.74, 0.80, 0.04),
    # a step back or forward in time: two arrowheads
    "back": _polygon([(0.50, 0.22), (0.50, 0.78), (0.12, 0.50)]) + _polygon([(0.88, 0.22), (0.88, 0.78), (0.50, 0.50)]),
    "forward": (_polygon([(0.12, 0.22), (0.12, 0.78), (0.50, 0.50)])
                + _polygon([(0.50, 0.22), (0.50, 0.78), (0.88, 0.50)])),
    "clear": _line([(0.24, 0.24), (0.76, 0.76)], 0.11) + _line([(0.76, 0.24), (0.24, 0.76)], 0.11),
    # two arrows, one each way
    "swap": (_line([(0.14, 0.34), (0.80, 0.34)], W) + _line([(0.64, 0.18), (0.82, 0.34), (0.64, 0.50)], W)
             + _line([(0.86, 0.66), (0.20, 0.66)], W) + _line([(0.36, 0.50), (0.18, 0.66), (0.36, 0.82)], W)),
    # an arrow leaving a tray
    "export": (_line([(0.12, 0.56), (0.12, 0.88), (0.88, 0.88), (0.88, 0.56)], W)
               + _line([(0.5, 0.66), (0.5, 0.12)], W) + _line([(0.30, 0.32), (0.5, 0.12), (0.70, 0.32)], W)),
    # a window with an arrow out of its corner
    "popout": (_line([(0.46, 0.14), (0.12, 0.14), (0.12, 0.88), (0.86, 0.88), (0.86, 0.54)], W)
               + _line([(0.44, 0.56), (0.88, 0.12)], W) + _line([(0.60, 0.12), (0.88, 0.12), (0.88, 0.40)], W)),
    # tabs: a unit (carriage), a bar chart, a clock and an eye
    "stock": (_box(0.08, 0.22, 0.92, 0.72, 0.12, W) + _box(0.20, 0.34, 0.40, 0.50, 0.03)
              + _box(0.60, 0.34, 0.80, 0.50, 0.03) + _circle(0.30, 0.84, 0.075) + _circle(0.70, 0.84, 0.075)),
    "stats": (_box(0.12, 0.52, 0.30, 0.88, 0.03) + _box(0.41, 0.30, 0.59, 0.88, 0.03)
              + _box(0.70, 0.12, 0.88, 0.88, 0.03)),
    "timing": _ring(0.5, 0.5, 0.40) + _line([(0.5, 0.26), (0.5, 0.5), (0.68, 0.62)], W),
    "live": _oval(0.5, 0.5, 0.42, 0.26) + _circle(0.5, 0.5, 0.12),
    # a message bar's kind: a ring with '!', a cross or a tick
    "warning": _ring(0.5, 0.5, 0.40) + _line([(0.5, 0.28), (0.5, 0.54)], 0.11) + _circle(0.5, 0.70, 0.065),
    "error": (_ring(0.5, 0.5, 0.40) + _line([(0.36, 0.36), (0.64, 0.64)], 0.1)
              + _line([(0.64, 0.36), (0.36, 0.64)], 0.1)),
    "success": _ring(0.5, 0.5, 0.40) + _line([(0.33, 0.51), (0.45, 0.63), (0.68, 0.38)], 0.1),
}


# --------------------------------------------------------------------------- drawing
@lru_cache(maxsize=512)
def draw(name: str, size: int, colour: str) -> str:
    """The icon `size` pixels square in `colour`, as SVG (theme.IMAGE_FORMAT; transparent background)."""
    from rstools.theme import svg
    return svg(size, size, SHAPES[name].replace('"C"', f'"{colour}"'), view="0 0 1 1")


def _store(root) -> Dict[tuple, tk.PhotoImage]:
    return root.__dict__.setdefault("_drawn_icons", {})


IMAGE_FORMAT = "svg"                            # the same as theme.IMAGE_FORMAT


def image(widget, name: str, role: str = "fg", scale: float = 1.0) -> tk.PhotoImage:
    """The window's icon `name` in the theme colour `role` (a palette key, e.g. 'fg', 'muted', 'accent_fg')."""
    from rstools import theme
    root = widget.nametowidget(".")
    store = _store(root)
    key = (name, role, scale)
    img = store.get(key)
    if img is None:
        img = store[key] = tk.PhotoImage(master=root)
        p = theme.CURRENT or theme.PALETTES["light"]
        img.configure(data=draw(name, _size(root, scale), p.get(role, p["fg"])), format=IMAGE_FORMAT)
    return img


def spec(widget, name: str, role: str = "fg", disabled: str = "disabled"):
    """An image option for a ttk widget: the icon, greyed when the widget is disabled."""
    return (image(widget, name, role), "disabled", image(widget, name, disabled))


def _size(root, scale: float, k: float = 0.0) -> int:
    return max(10, round(BASE * (k or getattr(root, "ui_scale", 1.0)) * scale))


def prewarm(root, k: float, p: dict):
    """Draw the window's icons for another scaling `k` ahead of time (kept in draw()'s cache)."""
    for (name, role, scale) in list(_store(root)):
        draw(name, _size(root, scale, k), p.get(role, p["fg"]))


def refresh(root, p: dict):
    """Redraw every icon of the window for the theme `p` and the window's scaling (only when either changed)."""
    store = _store(root)
    key = (p.get("name"), p.get("accent"), p.get("accent_fg"), round(getattr(root, "ui_scale", 1.0), 3))
    if root.__dict__.get("_drawn_icons_key") == key:
        return
    root._drawn_icons_key = key
    for (name, role, scale), img in store.items():
        try:
            img.configure(data=draw(name, _size(root, scale), p.get(role, p["fg"])), format=IMAGE_FORMAT)
        except tk.TclError:
            pass


# --------------------------------------------------------------------------- buttons
def _for_button(widget) -> Tuple[str, str]:
    """(icon, colour role) a button should show from its text and style ('' for none)."""
    from rstools.theme import base_style
    if base_style(widget) == "Run.TButton":
        return "run", "accent_fg"
    text = str(widget.cget("text")).strip().lower()
    role = "accent_fg" if base_style(widget) == "Accent.TButton" else "fg"
    if text.startswith("browse") or (text.startswith("open") and "folder" in text):
        return "folder", role
    if text.startswith("open") and ("page" in text or "github" in text):
        return "popout", role                       # a web page: the arrow out of a box, as Windows shows a link
    if text.startswith("open"):
        return "file", role
    if text.startswith("add"):
        return "add", "fg"
    icon = {"<<": "back", ">>": "forward", "play": "run", "pause": "pause"}.get(text)
    if icon:                                        # the track map's time controls
        return icon, "fg"
    for start, name in (("stop", "stop"), ("clear", "clear"), ("swap", "swap"), ("export", "export"),
                        ("pop out", "popout")):
        if text.startswith(start):
            return name, "fg"
    return "", ""


ICON_ONLY = ("<<", ">>")


def _decorate(event):
    w = event.widget
    try:
        text = str(w.cget("text"))
        w.tk.call("set", f"::tpt_icon({w})", text)       # its icon is for this text (see watch_buttons)
        if getattr(w, "_icon_text", None) == text:
            return
        w._icon_text = text
        name, role = _for_button(w)
        alone = text.strip() in ICON_ONLY                 # drawn instead of the text (the text is its name)
        w.configure(image=spec(w, name, role) if name else "",
                    compound=("image" if alone else "left") if name else "none")
    except (tk.TclError, AttributeError):
        pass


def refresh_button(button):
    """Pick the icon again after a button's text changed (e.g. 'Browse...' to 'Add...')."""
    _decorate(type("E", (), {"widget": button})())


def decorate_all(root):
    """Give every Run, Browse, Open and Add button already built its icon now, before the window is shown, so
    no button grows (and the layout shifts) the first time its tab is opened."""
    stack = [root]
    while stack:
        w = stack.pop()
        stack.extend(w.winfo_children())
        if w.winfo_class() == "TButton":
            _decorate(type("E", (), {"widget": w})())


def watch_buttons(root):
    """Give Run, Browse, Open and Add buttons their icon: those built already at once, any made later (dialogs)
    the first time each is shown."""
    decorate_all(root)
    # each time a button is shown (every change of tool shows a page of them), Tcl checks the text its icon was
    # picked for and calls Python only when it changed: a Python call with a whole event costs more than the check
    def shown(path: str):
        try:
            button = root.nametowidget(path)
        except KeyError:                                # a button made by Tcl itself (a message box's)
            return
        _decorate(type("E", (), {"widget": button})())
    name = root.register(shown)
    root.tk.eval("proc ::tpt_icon_map {w cmd} {\n"
                 "    if {[info exists ::tpt_icon($w)] && $::tpt_icon($w) eq [$w cget -text]} return\n"
                 "    $cmd $w\n"
                 "}")
    root.tk.call("bind", "TButton", "<Map>", f"+::tpt_icon_map %W {name}")
    root.tk.call("bind", "TButton", "<Destroy>", "+unset -nocomplain ::tpt_icon(%W)")
