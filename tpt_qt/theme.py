"""The window's look: Windows 11's own controls (Qt's windows11 style) in the font Windows uses, with one stylesheet
built from the app's palettes (rstools.palette) for what the style leaves plain: the cards each page is made of,
the side navigation, the primary button in the accent colour, toggle pills, the page header and the action bar.
Light, dark or Windows' choice; high contrast uses Windows' own high contrast colours. Spacing and sizes are the
tokens below, in device-independent pixels, so the page is laid out the same at every scale."""
from __future__ import annotations

import functools

from typing import Callable, Dict

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QFont, QFontDatabase, QFontMetrics, QGuiApplication, QPalette
from PySide6.QtWidgets import QApplication, QStyleFactory, QWidget

from rstools import palette

STYLE = "windows11"
FAMILIES = ("Segoe UI Variable Text", "Segoe UI")
TEXT_SIZES = {key: scale for key, (_label, scale) in palette.TEXT_SIZES.items()}
SCHEMES = {"light": Qt.ColorScheme.Light, "dark": Qt.ColorScheme.Dark, "system": Qt.ColorScheme.Unknown,
           "contrast": Qt.ColorScheme.Unknown}

# spacing (px): the gap inside a card and between controls, between cards, around the page; a card's own edge
# band (its layout adds the rest of CARD_PAD: widgets.card_layout)
GAP, CARD_PAD, CARD_GAP, PAGE_PAD = 8, 14, 12, 18
CARD_EDGE = 6
RADIUS, CONTROL_RADIUS, PILL_RADIUS = 8, 4, 13
TITLE_MOST_SHORT = 15.75                  # a title's most points on a page short of height (normal text's own size)
MENU_PAD, MENU_LINE = 8, 16                 # the menu bar's padding, and its words' height, at normal text
NAV_WIDTH = 196
TITLE_SCALE, SECTION_SCALE = 1.75, 1.08           # page title and card heading, against the body text
MIN_WINDOW = (880, 530)                           # the main window is never smaller (every page fits it)


@functools.lru_cache(maxsize=1)
def ui_family() -> str:
    """The first of Windows' own UI fonts that is installed ('' when none is: Qt's default is kept), looked up once
    (listing every font takes ~12 ms)."""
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
    """'light', 'dark' or 'contrast' for a theme setting."""
    if theme == "contrast" or (theme == "system" and high_contrast()):
        return "contrast"
    if theme in ("light", "dark"):
        return theme
    return "dark" if QGuiApplication.styleHints().colorScheme() == Qt.ColorScheme.Dark else "light"


def colours(theme: str = "system") -> Dict[str, str]:
    """The palette for the theme (diff shading, warnings, the map), with Windows' accent colour fitted to it when
    following Windows."""
    name = current(theme)
    p = dict(palette.PALETTES[name], name=name)
    if theme == "system" and name != "contrast":
        own = palette.windows_accent()
        if own:
            p.update(palette.accent_for(own, p))
    return p


def apply(app: QApplication, theme: str = "system", text_size: str = "normal") -> None:
    """The style, font, colour scheme, accent and stylesheet for the whole app. The stylesheet is set once, at the
    end: each setStyleSheet polishes every widget again (0.4 s with every page built)."""
    if app.property("tpt_style") != STYLE and STYLE in [k.lower() for k in QStyleFactory.keys()]:
        app.setStyle(STYLE)                     # (once: a new style polishes every widget again too)
        app.setProperty("tpt_style", STYLE)
    font_changed = set_text_size(app, text_size, restyle=False)
    set_scheme(theme)
    palette_changed = set_accent(app, theme, restyle=False)
    _restyle(app, force=font_changed or palette_changed)


def current_setting() -> str:
    """The theme setting the app was last styled with ('system', 'light', 'dark' or 'contrast')."""
    app = QApplication.instance()
    return str(app.property("tpt_theme") or "system") if app is not None else "system"


def base_style() -> str:
    """The Qt style the app is drawn with ('windows11'), under its stylesheet (which hides the style's own name)."""
    app = QApplication.instance()
    if not isinstance(app, QApplication):
        return ""
    return str(app.property("tpt_style") or app.style().name()).lower()


def set_text_size(app: QApplication, text_size: str, restyle: bool = True) -> bool:
    """The app's font for a text size; True when it changed. The stylesheet is set again even though it holds no
    sizes: under a stylesheet a widget keeps the font it was polished with, so a new app font reaches no widget
    until they are polished again (checked: setFont alone left all 1,110 widgets of a built window at the old
    size)."""
    family = ui_family()
    font = QFont(family) if family else QFont(app.font())
    font.setPointSizeF(palette.BASE_PT * TEXT_SIZES.get(text_size, 1.0))
    changed = font != app.font()
    if changed:
        app.setFont(font)
    app.setProperty("tpt_text_size", text_size)
    if restyle:
        _restyle(app, force=changed)
    return changed


def set_scheme(theme: str) -> None:
    """Light, dark or Windows' choice (system and contrast)."""
    QGuiApplication.styleHints().setColorScheme(SCHEMES.get(theme, Qt.ColorScheme.Unknown))


def set_accent(app: QApplication, theme: str, restyle: bool = True) -> bool:
    """The palette and stylesheet for the theme: the accent on buttons, ticks and selections (Windows' own colours in
    high contrast). True when the palette changed."""
    app.setProperty("tpt_theme", theme)
    p = colours(theme)
    if p["name"] == "contrast":
        # Windows' own high contrast: its colours as they are; chosen in the app only: the app's (white on black)
        pal = app.style().standardPalette() if high_contrast() else contrast_palette(p)
    else:
        pal = app.palette()
        accent = QColor(p["accent"])
        for group in (QPalette.ColorGroup.Active, QPalette.ColorGroup.Inactive):
            pal.setColor(group, QPalette.ColorRole.Accent, accent)
            pal.setColor(group, QPalette.ColorRole.Highlight, accent)
            pal.setColor(group, QPalette.ColorRole.HighlightedText, QColor(p["accent_fg"]))
            pal.setColor(group, QPalette.ColorRole.Link, QColor(p.get("link", p["accent"])))
    changed = pal != app.palette()
    if changed:
        app.setPalette(pal)
    if restyle:
        # (high contrast's stylesheet names palette roles, so a new palette is read into it again)
        _restyle(app, force=changed and p["name"] == "contrast")
    return changed


def contrast_palette(c: Dict[str, str]) -> QPalette:
    """High contrast chosen in the app (Windows' own is off): Windows' 'High Contrast Black' colours."""
    pal = QPalette()
    roles = {QPalette.ColorRole.Window: c["bg"], QPalette.ColorRole.WindowText: c["fg"],
             QPalette.ColorRole.Base: c["field"], QPalette.ColorRole.AlternateBase: c["hover"],
             QPalette.ColorRole.Text: c["fg"], QPalette.ColorRole.Button: c["control"],
             QPalette.ColorRole.ButtonText: c["fg"], QPalette.ColorRole.BrightText: c["accent"],
             QPalette.ColorRole.Highlight: c.get("select", c["accent"]),
             QPalette.ColorRole.HighlightedText: c.get("select_fg", c["accent_fg"]),
             QPalette.ColorRole.Link: c["accent"], QPalette.ColorRole.ToolTipBase: c["bg"],
             QPalette.ColorRole.ToolTipText: c["fg"], QPalette.ColorRole.PlaceholderText: c["hint"],
             QPalette.ColorRole.Accent: c["accent"], QPalette.ColorRole.Mid: c["border"],
             QPalette.ColorRole.Dark: c["border"], QPalette.ColorRole.Light: c["border"]}
    for role, colour in roles.items():
        pal.setColor(role, QColor(colour))
    for role in (QPalette.ColorRole.WindowText, QPalette.ColorRole.Text, QPalette.ColorRole.ButtonText):
        pal.setColor(QPalette.ColorGroup.Disabled, role, QColor(c["disabled"]))
    return pal


def _restyle(app: QApplication, force: bool = False) -> None:
    """The stylesheet for the app's theme, set only when it differs from the one in use (or `force`, for a new font
    or high contrast palette): setting it polishes every widget again, the same sheet included."""
    sheet = stylesheet(colours(str(app.property("tpt_theme") or "system")))
    if force or sheet != app.styleSheet():
        global _restyling
        _restyling = True
        try:
            app.setStyleSheet(sheet)
        finally:
            _restyling = False
            waiting = list(_AFTER.values())
            _AFTER.clear()
            for job in waiting:
                job()


_restyling = False
_AFTER: Dict[int, Callable[[], None]] = {}


def once_restyled(owner: object, job: Callable[[], None]) -> None:
    """`job` now, or, while the whole app is being restyled, once at the end for each `owner`: a form's label column
    was measured again for every one of its labels, a quarter of the time a new text size took (5.0.86)."""
    if _restyling:
        _AFTER[id(owner)] = job
    else:
        job()


def font_pt(app_font: QFont, scale: float) -> float:
    return max(1.0, app_font.pointSizeF() * scale)


def title_font(base: QFont) -> QFont:
    """A page's title: larger and semibold (Windows 11's 'subtitle' size against 9 pt body text)."""
    f = QFont(base)
    f.setPointSizeF(font_pt(base, TITLE_SCALE))
    f.setWeight(QFont.Weight.DemiBold)
    return f


def section_font(base: QFont) -> QFont:
    f = QFont(base)
    f.setPointSizeF(font_pt(base, SECTION_SCALE))
    f.setWeight(QFont.Weight.DemiBold)
    return f


def group_font(base: QFont) -> QFont:
    """A small heading over a group in a list."""
    f = QFont(base)
    f.setPointSizeF(font_pt(base, 0.92))
    f.setWeight(QFont.Weight.DemiBold)
    return f


PALETTE_ROLES = {"bg": "palette(window)", "panel": "palette(window)", "card": "palette(window)",
                 "fg": "palette(window-text)", "muted": "palette(window-text)", "border": "palette(window-text)",
                 "card_edge": "palette(window-text)", "accent": "palette(highlight)",
                 "accent_fg": "palette(highlighted-text)", "accent_hover": "palette(highlight)",
                 "accent_press": "palette(highlight)", "hover": "palette(alternate-base)",
                 "control": "palette(button)", "control_edge": "palette(window-text)",
                 "control_hover": "palette(alternate-base)", "control_press": "palette(highlight)",
                 "disabled": "palette(mid)", "select": "palette(highlight)", "select_fg": "palette(highlighted-text)",
                 "warn": "palette(link)", "ok": "palette(window-text)", "error": "palette(link)",
                 "d_added": "palette(window)", "d_changed": "palette(window)", "d_removed": "palette(window)",
                 "link": "palette(link)"}


def stylesheet(c: Dict[str, str]) -> str:
    """The app's stylesheet for a palette. Only what Qt's windows11 style leaves plain is styled, by object name or
    a 'role' property, so every other control keeps Windows' own look and behaviour. In high contrast every colour
    is one of the palette's roles, so it follows Windows' own high contrast colours (or the app's)."""
    contrast = c["name"] == "contrast"
    if contrast:
        c = dict(c, **PALETTE_ROLES)
        app = QApplication.instance()
        if isinstance(app, QApplication):             # (a stylesheet cannot name the disabled colours' group)
            c["disabled"] = app.palette().color(QPalette.ColorGroup.Disabled, QPalette.ColorRole.WindowText).name()
    edge = c["border"] if contrast else c["card_edge"]
    head_pt, band = _card_title()
    title_pt = _page_title()
    app_font = QApplication.font()
    nav_sel = c["accent"] if contrast else c["hover"]
    nav_sel_fg = c["accent_fg"] if contrast else c["fg"]
    pill_on = c.get("select", c["accent"])
    pill_on_fg = c.get("select_fg", c["fg"])
    return f"""
QMainWindow, QDialog {{ background: {c["bg"]}; }}
QWidget#page, QWidget#pageBody, QScrollArea#pageScroll, QScrollArea#pageScroll > QWidget#qt_scrollarea_viewport {{
    background: {c["bg"]}; }}
QMenuBar {{ background: {c["bg"]}; padding: 2px 6px; }}
QMenuBar::item {{
    background: transparent; color: {c["fg"]}; padding: {_menu_pad()}px 13px; border-radius: {CONTROL_RADIUS}px; }}
QMenuBar::item:selected, QMenuBar::item:pressed {{ background: {c["hover"]}; }}
QStatusBar {{ background: {c["bg"]}; color: {c["muted"]}; }}
QStatusBar::item {{ border: none; }}

QGroupBox {{
    font-weight: 600; background: {c["card"]}; border: 1px solid {edge}; border-radius: {RADIUS}px;
    margin-top: 0px; padding: {band}px {CARD_EDGE}px 4px {CARD_EDGE}px; }}
QGroupBox#mapControls {{ padding-top: 6px; }}
QFrame#mapFrame {{ border: 1px solid {edge}; background: {c["card"]}; }}
QGroupBox::title {{
    subcontrol-origin: padding; subcontrol-position: top left; left: {CARD_PAD + 1}px; top: 11px;
    padding: 0; color: {c["fg"]}; font-weight: 600;{head_pt} }}

QWidget#nav {{ background: {c["bg"]}; }}
QToolButton[role="nav"] {{
    text-align: left; border: none; border-radius: 6px; padding: 7px 10px; color: {c["fg"]}; background: transparent; }}
QToolButton[role="nav"]:hover {{ background: {c["hover"]}; }}
QToolButton[role="nav"]:checked {{ background: {nav_sel}; color: {nav_sel_fg}; font-weight: 600;
    border-left: 3px solid {c["accent"]}; padding-left: 7px; }}
QToolButton[role="nav"]:focus {{ border: 2px solid {c["accent"]}; padding: 5px 8px; }}
QFrame#navMark {{ background: {c["accent"]}; border-radius: 2px; }}
QLabel#appName {{ color: {c["fg"]}; font-weight: 600; }}

QLabel[role="title"] {{ color: {c["fg"]}; font-weight: 600;{title_pt} }}
QLabel[role="title"][short="true"] {{ font-size: {min(TITLE_MOST_SHORT, font_pt(app_font, TITLE_SCALE)):.2f}pt; }}
QLabel[role="subtitle"], QLabel[role="note"] {{ color: {c["muted"]}; }}
QLabel[role="warn"] {{ color: {c["warn"]}; }}
QLabel[role="subhead"] {{ color: {c["fg"]}; font-weight: 600; }}

QListWidget#settingsNav {{ background: {c["bg"]}; border: none; outline: none; }}
QListWidget#settingsNav::item {{ border: none; border-radius: 6px; padding: 0px 10px; color: {c["fg"]}; }}
QListWidget#settingsNav::item:disabled {{ color: {c["muted"]}; padding: 4px 10px 0px 10px; }}
QListWidget#settingsNav::item:enabled:hover {{ background: {c["hover"]}; }}
QListWidget#settingsNav::item:selected {{ background: {nav_sel}; color: {nav_sel_fg};
    border-left: 3px solid {c["accent"]}; padding-left: 7px; }}
QScrollArea#settingsScroll, QWidget#settingsBody {{ background: {c["bg"]}; }}

QPushButton:checked {{
    background: {pill_on}; color: {pill_on_fg}; border: 1px solid {c["accent"]}; border-radius: {CONTROL_RADIUS}px;
    padding: 4px 10px; }}
QPushButton[role="primary"] {{
    background: {c["accent"]}; color: {c["accent_fg"]}; border: 1px solid {c["accent"]};
    border-radius: {CONTROL_RADIUS}px; padding: 4px 16px; font-weight: 600; }}
QPushButton[role="primary"]:hover {{ background: {c["accent_hover"]}; border-color: {c["accent_hover"]}; }}
QPushButton[role="primary"]:pressed {{ background: {c["accent_press"]}; border-color: {c["accent_press"]}; }}
QPushButton[role="primary"]:disabled {{ background: {c["control"]}; color: {c["disabled"]};
    border-color: {c["control_edge"]}; }}

QPushButton[role="pill"] {{
    background: {c["control"]}; color: {c["fg"]}; border: 1px solid {c["control_edge"]};
    border-radius: {PILL_RADIUS}px; padding: 4px 12px; }}
QPushButton[role="pill"]:hover {{ background: {c["control_hover"]}; }}
QPushButton[role="pill"]:checked {{ background: {pill_on}; color: {pill_on_fg}; border: 1px solid {c["accent"]}; }}
QPushButton[role="pill"]:disabled {{ color: {c["disabled"]}; border-color: {c["control_edge"]}; }}
QPushButton[role="pill"]:checked:disabled {{ background: {c["control"]}; color: {c["disabled"]};
    border: 1px dashed {c["disabled"]}; }}

QPushButton[role="quiet"] {{
    background: transparent; border: 1px solid transparent; border-radius: {CONTROL_RADIUS}px;
    color: {c.get("link", c["accent"]) if not contrast else c["accent"]}; padding: 3px 8px; }}
QPushButton[role="pill"], QPushButton[role="quiet"], QPushButton:checked {{ outline: none; }}
QPushButton[role="pill"]:focus {{ border: 2px solid {c["accent"]}; padding: 3px 11px; }}
QPushButton[role="quiet"]:focus {{ border: 1px solid {c["accent"]}; }}
QPushButton[role="quiet"]:hover {{ background: {c["hover"]}; }}
QPushButton[role="quiet"]:pressed {{ background: {c["control_press"]}; }}
QPushButton[role="quiet"]:disabled {{ color: {c["disabled"]}; }}

QFrame#actionBar {{ background: {c["panel"]}; border-top: 1px solid {edge}; }}
QFrame#resultBar {{ border-radius: 6px; border: 1px solid {edge}; background: {c["card"]}; }}
QFrame#resultBar[state="ok"] {{ background: {c["d_added"]}; border-color: {c["ok"]}; }}
QFrame#resultBar[state="warn"] {{ background: {c["d_changed"]}; border-color: {c["warn"]}; }}
QFrame#resultBar[state="error"] {{ background: {c["d_removed"]}; border-color: {c["error"]}; }}
QFrame#resultBar QPushButton[role="quiet"] {{ color: {c["fg"]}; }}
QFrame#banner {{ background: {c["d_changed"]}; border: 1px solid {c["warn"]}; border-radius: 6px; }}
""" + (_CONTRAST_EDGES.format(disabled=c["disabled"]) + _spin_arrows(c["disabled"]) if contrast else "")


def _spin_arrows(disabled: str) -> str:
    """A number box's up and down arrows in high contrast, drawn in the text colour. The window's own arrows are
    glyphs it draws in a font a stylesheet's number box lacks (empty squares), and a stylesheet draws an arrow
    only from an image file."""
    from tpt_qt import icons
    app = QApplication.instance()
    if not isinstance(app, QApplication):
        return ""
    fg = app.palette().color(QPalette.ColorRole.WindowText).name()
    rules = ["QAbstractSpinBox::up-button, QAbstractSpinBox::down-button { width: 18px; border: none; }\n"]
    for part in ("up", "down"):
        on, off = icons.image_file(part, fg, 10), icons.image_file(part, disabled, 10)
        if on and off:
            rules.append(f"QAbstractSpinBox::{part}-arrow {{ image: url({on}); width: 10px; height: 10px; }}\n"
                         f"QAbstractSpinBox::{part}-arrow:disabled, QAbstractSpinBox::{part}-arrow:off "
                         f"{{ image: url({off}); }}\n")
    return "".join(rules)


def _page_title() -> str:
    """A page title's size in the stylesheet, from the app's text ('' before there is an app): given to the label
    as a font of its own it kept its old size when the text size changed (5.0.86)."""
    app = QApplication.instance()
    return f" font-size: {title_font(app.font()).pointSizeF():.2f}pt;" if isinstance(app, QApplication) else ""


def text_scale() -> float:
    """How much larger than normal the app's text is (1 at normal text or smaller)."""
    app = QApplication.instance()
    return max(QFontMetrics(app.font()).height() / MENU_LINE, 1.0) if isinstance(app, QApplication) else 1.0


def _menu_pad() -> int:
    """The room above and below the menu bar's words: larger words take it up, so the bar keeps its height and a
    small window its room for the page (5.0.86)."""
    app = QApplication.instance()
    grown = QFontMetrics(app.font()).height() - MENU_LINE if isinstance(app, QApplication) else 0
    return max(MENU_PAD - (max(grown, 0) + 1) // 2, 3)


def _card_title() -> "tuple[str, int]":
    """The cards' titles at SECTION_SCALE of the app's text (its size in the stylesheet, '' before there is an app),
    and the band above a card's first row that holds the title."""
    app = QApplication.instance()
    if not isinstance(app, QApplication):
        return "", 24
    from PySide6.QtGui import QFontMetrics
    font = section_font(app.font())
    return f" font-size: {font.pointSizeF():.1f}pt;", max(24, 11 + QFontMetrics(font).height() + 2)


# high contrast only: every box, button and list gets an edge in the text colour (Qt's own style draws them nearly
# black on black), selected items and hovered buttons the highlight, and disabled ones the disabled colour
_CONTRAST_EDGES = """
QLineEdit, QPlainTextEdit, QTextEdit, QTextBrowser, QAbstractItemView, QAbstractSpinBox {{
    border: 1px solid palette(window-text); }}
QLineEdit:focus, QPlainTextEdit:focus, QTextEdit:focus, QAbstractItemView:focus {{
    border: 2px solid palette(highlight); }}
QComboBox {{
    background: palette(base); color: palette(text); border: 1px solid palette(window-text); border-radius: 4px;
    padding: 2px 6px; }}
QComboBox:focus {{ border: 2px solid palette(highlight); }}
QComboBox:disabled {{ color: {disabled}; border-color: {disabled}; }}
QPushButton:!flat {{
    background: palette(button); color: palette(button-text); border: 1px solid palette(button-text);
    border-radius: 4px; padding: 4px 12px; }}
QGroupBox#mapControls QPushButton:!flat {{ padding: 4px 6px; }}
QPushButton:hover {{ background: palette(highlight); color: palette(highlighted-text); }}
QPushButton:focus {{ border: 2px solid palette(highlight); }}
QPushButton:checked {{ background: palette(highlight); color: palette(highlighted-text); }}
QPushButton:disabled {{ color: {disabled}; border-color: {disabled}; background: palette(button); }}
QPushButton[role="primary"] {{
    background: palette(highlight); color: palette(highlighted-text); border: 2px solid palette(button-text);
    font-weight: 600; }}
QPushButton[role="primary"]:disabled {{ background: palette(button); color: {disabled}; border: 1px solid {disabled}; }}
QPushButton[role="quiet"] {{
    background: transparent; color: palette(link); border: 1px solid transparent; text-decoration: underline;
    padding: 3px 8px; }}
QPushButton[role="quiet"]:hover {{ background: palette(highlight); color: palette(highlighted-text); }}
QPushButton[role="quiet"]:focus {{ border: 2px solid palette(highlight); }}
QPushButton[role="quiet"]:disabled {{ color: {disabled}; text-decoration: none; }}
QPushButton[role="pill"]:checked:disabled {{ background: palette(button); color: {disabled};
    border: 1px dashed {disabled}; }}
QToolButton#openButton {{
    background: palette(button); color: palette(button-text); border: 1px solid palette(button-text);
    border-radius: 4px; padding: 4px 24px 4px 10px; }}
QToolButton#openButton:hover {{ background: palette(highlight); color: palette(highlighted-text); }}
QToolButton#openButton:focus {{ border: 2px solid palette(highlight); }}
QToolButton#openButton::menu-button {{ border-left: 1px solid palette(button-text); width: 18px; }}
QListWidget::item:selected, QTreeView::item:selected, QTableView::item:selected {{
    background: palette(highlight); color: palette(highlighted-text); }}
"""


def apply_title_bar(window: QWidget, theme: str) -> None:
    """Windows 11's title bar in the window's own colours (dark in the dark theme), where Windows supports it."""
    import sys
    if sys.platform != "win32":
        return
    try:
        import ctypes

        from rstools import winapi
        hwnd = int(window.winId())
        dark = ctypes.c_int(1 if current(theme) == "dark" else 0)
        winapi.dll("dwmapi").DwmSetWindowAttribute(hwnd, 20, ctypes.byref(dark), ctypes.sizeof(dark))
    except (OSError, AttributeError, ValueError):
        pass                                    # an older Windows keeps its own title bar


def step(text_size: str, by: int) -> str:
    """The text size one step larger (by 1) or smaller (-1), or back to normal (0)."""
    sizes = list(TEXT_SIZES)
    if by == 0:
        return "normal"
    i = sizes.index(text_size) if text_size in sizes else 1
    return sizes[max(0, min(len(sizes) - 1, i + by))]


def is_dark() -> bool:
    return QGuiApplication.styleHints().colorScheme() == Qt.ColorScheme.Dark
