"""Icons from the icon font Windows comes with (Segoe Fluent Icons on Windows 11, Segoe MDL2 Assets on Windows 10):
no image files in the app, drawn sharp at the screen's scale and in the theme's text colour. Where neither font is
installed an empty icon is given and the control shows its text alone."""
from __future__ import annotations

import functools

from typing import Dict, Tuple

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QFont, QFontDatabase, QGuiApplication, QIcon, QPainter, QPixmap

FONTS = ("Segoe Fluent Icons", "Segoe MDL2 Assets")
# the code points shared by both fonts
GLYPHS: Dict[str, str] = {
    "stock": chr(0xE7C0),       # Train (rolling stock)
    "stats": chr(0xE9F9),       # ReportDocument
    "timing": chr(0xE916),      # Stopwatch
    "live": chr(0xE890),        # View
    "trackmap": chr(0xE826),    # Map
    "settings": chr(0xE713),    # Setting
    "help": chr(0xE897),        # Help
    "open": chr(0xE8A7),        # OpenInNewWindow (OpenFile read poorly at 16 px beside the folder)
    "folder": chr(0xE838),      # FolderOpen
    "play": chr(0xE768),        # Play
    "stop": chr(0xE71A),        # Stop (drawn as a small rounded square instead: icon(); both fonts' squares read
    #                             as a tick box beside the 'Open outputs when finished' one)
    "ok": chr(0xE73E),          # CheckMark
    "warn": chr(0xE7BA),        # Warning
    "error": chr(0xEA39),       # ErrorBadge
    "close": chr(0xE711),       # Cancel
    "menu": chr(0xE700),        # GlobalNavigationButton
    "swap": chr(0xE8AB),        # Switch
    "add": chr(0xE710),         # Add
    "search": chr(0xE721),      # Search
    "zoom_in": chr(0xE8A3),     # ZoomIn
    "zoom_out": chr(0xE71F),    # ZoomOut
    "fit": chr(0xE9A6),         # FitPage
    "full_screen": chr(0xE740),     # FullScreen
    "back_to_window": chr(0xE73F),  # BackToWindow
    "side_panel": chr(0xE8A0),  # OpenPane
    "files": chr(0xE8B7),       # Folder
    "previous": chr(0xE892),    # Previous
    "next": chr(0xE893),        # Next
    "pause": chr(0xE769),       # Pause
    "network": chr(0xE909),     # World
    "live_feed": chr(0xEC05),   # NetworkTower
    "print": chr(0xE749),       # Print
    "save": chr(0xE74E),        # Save
    "follow": chr(0xE707),      # MapPin
    "show": chr(0xE7B3),        # RedEye
}
_cache: Dict[Tuple[str, str, int, float, int], QIcon] = {}


def _stop(painter: QPainter, size: int, colour: QColor) -> None:
    """Stop: a filled square a little over half the icon's size, with rounded corners (a media player's stop, never
    a tick box)."""
    side = round(size * 0.58)
    off = (size - side) / 2
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(colour)
    painter.drawRoundedRect(QRectF(off, off, side, side), 2, 2)


DRAWN = {"stop": _stop}             # icons drawn as shapes rather than taken from the icon font


@functools.lru_cache(maxsize=1)
def family() -> str:
    """The icon font installed ('' when none is), looked up once: listing every font takes ~12 ms."""
    have = set(QFontDatabase.families())
    return next((f for f in FONTS if f in have), "")


def icon(name: str, colour: str, size: int = 16, gap: int = 0) -> QIcon:
    """The named icon in a colour, `size` device-independent pixels square with `gap` pixels of space to its right
    (room before a button's text), or an empty icon when there is no icon font or no such name."""
    glyph, fam = GLYPHS.get(name, ""), family()
    if name in DRAWN:
        fam = fam or "-"                             # (drawn shapes need no icon font)
    if not glyph or not fam:
        return QIcon()
    screen = QGuiApplication.primaryScreen()
    ratio = screen.devicePixelRatio() if screen is not None else 1.0
    key = (name, colour, size, ratio, gap)
    if key in _cache:
        return _cache[key]
    px = QPixmap(round((size + gap) * ratio), round(size * ratio))
    px.setDevicePixelRatio(ratio)
    px.fill(Qt.GlobalColor.transparent)
    painter = QPainter(px)
    painter.setRenderHint(QPainter.RenderHint.TextAntialiasing)
    if name in DRAWN:
        DRAWN[name](painter, size, QColor(colour))
    else:
        font = QFont(fam)
        font.setPixelSize(size)
        painter.setFont(font)
        painter.setPen(QColor(colour))
        painter.drawText(QRectF(0, 0, size, size), Qt.AlignmentFlag.AlignCenter, glyph)
    painter.end()
    result = QIcon(px)
    _cache[key] = result
    return result


def clear() -> None:
    """Forget the icons drawn (after a change of theme, their colour is another)."""
    _cache.clear()
