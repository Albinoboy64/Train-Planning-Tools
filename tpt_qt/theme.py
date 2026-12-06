"""The Qt window's look: Windows 11's own controls (Qt's windows11 style), light or dark as chosen or as Windows is
set, in the font Windows itself uses, with the app's accent colour (rstools.palette, the Tk window's palettes).
Nothing is drawn from images, so a change of theme is a change of palette. High contrast keeps Windows' own colours.
"""
from __future__ import annotations

from typing import Dict

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QFont, QFontDatabase, QGuiApplication, QPalette
from PySide6.QtWidgets import QApplication, QStyleFactory

from rstools import palette

STYLE = "windows11"
FAMILIES = ("Segoe UI Variable Text", "Segoe UI")
TEXT_SIZES = {key: scale for key, (_label, scale) in palette.TEXT_SIZES.items()}
SCHEMES = {"light": Qt.ColorScheme.Light, "dark": Qt.ColorScheme.Dark, "system": Qt.ColorScheme.Unknown,
           "contrast": Qt.ColorScheme.Unknown}


def ui_family() -> str:
    """The first of Windows' own UI fonts that is installed ('' when none is: Qt's default is kept)."""
    have = set(QFontDatabase.families())
    return next((f for f in FAMILIES if f in have), "")


def high_contrast() -> bool:
    """Windows' high contrast is on (Qt 6.10's accessibility hints; False where Qt cannot tell)."""
    hints = QGuiApplication.styleHints()
    try:
        return hints.accessibility().contrastPreference() == Qt.ContrastPreference.HighContrast
    except AttributeError:
        return False


def current(theme: str) -> str:
    """'light', 'dark' or 'contrast' for a theme setting, as rstools.theme.resolve does for the Tk window."""
    if theme == "contrast" or (theme == "system" and high_contrast()):
        return "contrast"
    if theme in ("light", "dark"):
        return theme
    return "dark" if QGuiApplication.styleHints().colorScheme() == Qt.ColorScheme.Dark else "light"


def colours(theme: str = "system") -> Dict[str, str]:
    """The palette for the theme (the Tk window's colours: diff shading, warnings, the map), with Windows' accent
    colour fitted to it when following Windows."""
    name = current(theme)
    p = dict(palette.PALETTES[name], name=name)
    if theme == "system" and name != "contrast":
        own = palette.windows_accent()
        if own:
            p.update(palette.accent_for(own, p))
    return p


def apply(app: QApplication, theme: str = "system", text_size: str = "normal") -> None:
    """The style, font, colour scheme and accent for the whole app."""
    if STYLE in [k.lower() for k in QStyleFactory.keys()]:
        app.setStyle(STYLE)
    set_text_size(app, text_size)
    set_scheme(theme)
    set_accent(app, theme)


def set_text_size(app: QApplication, text_size: str) -> None:
    family = ui_family()
    font = QFont(family) if family else QFont(app.font())
    font.setPointSizeF(palette.BASE_PT * TEXT_SIZES.get(text_size, 1.0))
    app.setFont(font)


def set_scheme(theme: str) -> None:
    """Light, dark or Windows' choice (system and contrast)."""
    QGuiApplication.styleHints().setColorScheme(SCHEMES.get(theme, Qt.ColorScheme.Unknown))


def set_accent(app: QApplication, theme: str) -> None:
    """The app's accent on buttons, ticks and selections (left as Windows has it in high contrast)."""
    p = colours(theme)
    if p["name"] == "contrast":
        app.setPalette(app.style().standardPalette())
        return
    pal = app.palette()
    accent = QColor(p["accent"])
    for group in (QPalette.ColorGroup.Active, QPalette.ColorGroup.Inactive):
        pal.setColor(group, QPalette.ColorRole.Accent, accent)
        pal.setColor(group, QPalette.ColorRole.Highlight, accent)
        pal.setColor(group, QPalette.ColorRole.HighlightedText, QColor(p["accent_fg"]))
        pal.setColor(group, QPalette.ColorRole.Link, QColor(p.get("link", p["accent"])))
    app.setPalette(pal)


def step(text_size: str, by: int) -> str:
    """The text size one step larger (by 1) or smaller (-1), or back to normal (0)."""
    sizes = list(TEXT_SIZES)
    if by == 0:
        return "normal"
    i = sizes.index(text_size) if text_size in sizes else 1
    return sizes[max(0, min(len(sizes) - 1, i + by))]


def is_dark() -> bool:
    return QGuiApplication.styleHints().colorScheme() == Qt.ColorScheme.Dark
