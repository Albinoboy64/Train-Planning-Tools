"""The app's colours and text sizes (no window code): the light, dark and high-contrast palettes, Windows' accent
colour fitted to them, and the colour arithmetic they use. The window's stylesheet
(tpt_qt.theme) is built from them."""
from __future__ import annotations

import sys
from typing import Dict, Tuple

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


def rgb(colour: str) -> Tuple[int, int, int]:
    """'#1F6FB2' / '1F6FB2' as (red, green, blue) 0-255."""
    c = colour.lstrip("#")
    return int(c[0:2], 16), int(c[2:4], 16), int(c[4:6], 16)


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
    link = acc                           # (words in the accent colour need more than an edge or a tick does)
    for step in range(1, 11):
        if min(contrast_ratio(link, p[ground]) for ground in ("bg", "panel", "card", "hover")) >= 4.5:
            break
        link = _mix(acc, toward, step / 10)
    fg = "#000000" if contrast_ratio(acc, "#000000") >= contrast_ratio(acc, "#FFFFFF") else "#FFFFFF"
    return {"accent": acc, "link": link, "accent_fg": fg, "accent_hover": _mix(acc, p["bg"], 0.1),
            "accent_press": _mix(acc, p["bg"], 0.2)}
