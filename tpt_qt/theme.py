"""The Qt window's look: Windows 11's own controls (Qt's windows11 style), light or dark as Windows is set, in the
font Windows itself uses. Nothing is drawn from images, so a change of theme is a change of palette."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QFont, QFontDatabase, QGuiApplication
from PySide6.QtWidgets import QApplication, QStyleFactory

STYLE = "windows11"
FAMILIES = ("Segoe UI Variable Text", "Segoe UI")
POINT_SIZE = 9.0
TEXT_SIZES = {"small": 0.9, "normal": 1.0, "large": 1.2, "xlarge": 1.4}
SCHEMES = {"light": Qt.ColorScheme.Light, "dark": Qt.ColorScheme.Dark, "system": Qt.ColorScheme.Unknown}


def ui_family() -> str:
    """The first of Windows' own UI fonts that is installed ('' when none is: Qt's default is kept)."""
    have = set(QFontDatabase.families())
    return next((f for f in FAMILIES if f in have), "")


def apply(app: QApplication, theme: str = "system", text_size: str = "normal") -> None:
    """The style, font and colour scheme for the whole app. theme: light | dark | system | contrast (contrast
    follows Windows, whose high contrast Qt takes from the system)."""
    if STYLE in [k.lower() for k in QStyleFactory.keys()]:
        app.setStyle(STYLE)
    family = ui_family()
    font = QFont(family) if family else QFont(app.font())
    font.setPointSizeF(POINT_SIZE * TEXT_SIZES.get(text_size, 1.0))
    app.setFont(font)
    set_scheme(theme)


def set_scheme(theme: str) -> None:
    """Light, dark or Windows' choice (system and contrast)."""
    QGuiApplication.styleHints().setColorScheme(SCHEMES.get(theme, Qt.ColorScheme.Unknown))


def is_dark() -> bool:
    return QGuiApplication.styleHints().colorScheme() == Qt.ColorScheme.Dark
