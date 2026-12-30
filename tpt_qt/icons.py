"""Icons from the icon font Windows comes with (Segoe Fluent Icons on Windows 11, Segoe MDL2 Assets on Windows 10):
no image files in the app, drawn sharp at the screen's scale and in the theme's text colour. Where neither font is
installed an empty icon is given and the control shows its text alone."""
from __future__ import annotations

import functools

from typing import Dict, List, Tuple

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QFont, QFontDatabase, QGuiApplication, QIcon, QPainter, QPixmap

FONTS = ("Segoe Fluent Icons", "Segoe MDL2 Assets")
# the code points shared by both fonts
GLYPHS: Dict[str, str] = {
    "timetables": chr(0xE787),  # Calendar
    "stock": chr(0xE7C0),       # Train (rolling stock)
    "stats": chr(0xE9F9),       # ReportDocument
    "timing": chr(0xE916),      # Stopwatch
    "live": chr(0xE890),        # View
    "trackmap": chr(0xE826),    # Map
    "editor": chr(0xE70F),      # Edit
    "settings": chr(0xE713),    # Setting
    "help": chr(0xE897),        # Help
    "open": chr(0xE8A7),        # OpenInNewWindow (OpenFile read poorly at 16 px)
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
    "up": chr(0xE70E),          # ChevronUp
    "down": chr(0xE70D),        # ChevronDown
}
_cache: Dict[Tuple[str, str, int, float, int, str], QIcon] = {}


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


def _pixmap(name: str, colour: str, size: int, gap: int) -> QPixmap:
    """The named icon drawn in a colour at the screen's scale (a null pixmap when there is no icon font or name)."""
    glyph, fam = GLYPHS.get(name, ""), family()
    if name in DRAWN:
        fam = fam or "-"                             # (drawn shapes need no icon font)
    if not glyph or not fam:
        return QPixmap()
    screen = QGuiApplication.primaryScreen()
    ratio = screen.devicePixelRatio() if screen is not None else 1.0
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
    return px


def icon(name: str, colour: str, size: int = 16, gap: int = 0, disabled: str = "") -> QIcon:
    """The named icon in a colour, `size` device-independent pixels square with `gap` pixels of space to its right
    (room before a button's text), or an empty icon when there is no icon font or no such name. `disabled` is the
    colour it is drawn in while its button is greyed out (else Qt greys `colour` itself, which leaves a white icon on
    a primary button invisible on the greyed button)."""
    screen = QGuiApplication.primaryScreen()
    key = (name, colour, size, screen.devicePixelRatio() if screen is not None else 1.0, gap, disabled)
    if key in _cache:
        return _cache[key]
    px = _pixmap(name, colour, size, gap)
    if px.isNull():
        return QIcon()
    result = QIcon(px)
    if disabled:
        result.addPixmap(_pixmap(name, disabled, size, gap), QIcon.Mode.Disabled)
    _cache[key] = result
    return result


_files: Dict[Tuple[str, str, int], str] = {}
_folder: List[str] = []                     # this run's folder for them, made when first needed


def image_file(name: str, colour: str, size: int) -> str:
    """The named icon in a colour saved as a PNG, for a stylesheet's `image:` (which takes only a file): kept in a
    folder of this run's own, removed when the app ends. '' when there is no such icon."""
    key = (name, colour, size)
    if key not in _files:
        px = _pixmap(name, colour, size, 0)
        if px.isNull():
            return ""
        import atexit
        import os
        import shutil
        import tempfile
        if not _folder:
            _folder.append(tempfile.mkdtemp(prefix="tpt_icons_"))
            atexit.register(shutil.rmtree, _folder[0], True)
        path = os.path.join(_folder[0], f"{name}-{colour.lstrip('#')}-{size}.png")
        px.save(path, "PNG")
        _files[key] = path.replace("\\", "/")
    return _files[key]


def clear() -> None:
    """Forget the icons drawn (after a change of theme, their colour is another)."""
    _cache.clear()
