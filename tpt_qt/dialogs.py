"""The main window's smaller windows: About, Shortcuts and drag and drop, the licences, the error log and the user
guide. Each opens once (asked again, the open one comes to the front) and says what the Tk window's says."""
from __future__ import annotations

import os
from typing import Dict, List, Optional, Tuple

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices, QFont, QFontDatabase, QGuiApplication, QKeySequence, QShortcut
from PySide6.QtWidgets import (QCheckBox, QDialog, QDialogButtonBox, QFileDialog, QGridLayout, QHBoxLayout, QLabel,
                               QLineEdit, QListWidget, QListWidgetItem, QMessageBox, QPlainTextEdit, QPushButton,
                               QSplitter, QTextBrowser, QVBoxLayout, QWidget)

from tpt_qt import APP_TITLE, __version__



def project_url() -> str:
    """The project page (rstools.updater's repository, loaded only when asked: start-up loads no web code)."""
    from rstools.updater import REPO
    return f"https://github.com/{REPO}"

SHORTCUT_ROWS: Tuple[Tuple[str, str], ...] = (
    ("F5 or Ctrl+Enter", "run the current tool"), ("Esc", "stop the run"),
    ("Ctrl+1", "Stock Tools"), ("Ctrl+M", "track map"),
    ("Ctrl+Tab, Ctrl+Shift+Tab", "next or previous tool"),
    ("Ctrl++, Ctrl+-, Ctrl+0", "larger, smaller or normal text"),
    ("Ctrl+,", "Settings"),
    ("Alt+S, Alt+A, Alt+R, Alt+H", "the Settings, Saved settings, Recent outputs and Help menus"),
    ("F1", "user guide"))
DROP_TEXT = ("Drop files anywhere on a tool and each goes to the box it belongs in (the older of two CWNs becomes "
             "the original); drop one on a box to replace what it holds. An Attune XML dropped on Stock Tools makes a "
             "station working book; a VPT adds another operator's trains. Dragging files over the window leaves the "
             "keyboard where it was.")


def _one(parent: QWidget, attr: str) -> Optional[QDialog]:
    """The window already open under this name (brought to the front), or None."""
    win = getattr(parent, attr, None)
    if isinstance(win, QDialog) and win.isVisible():
        win.raise_()
        win.activateWindow()
        return win
    return None


def _simple(parent: QWidget, attr: str, title: str, accept_text: str = "Close") -> Tuple[QDialog, QVBoxLayout]:
    win = QDialog(parent)
    win.setWindowTitle(title)
    win.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
    lay = QVBoxLayout(win)
    lay.setContentsMargins(16, 16, 16, 16)
    setattr(parent, attr, win)
    return win, lay


def _close_button(win: QDialog, lay: QVBoxLayout, text: str = "Close") -> QPushButton:
    box = QDialogButtonBox()
    button = box.addButton(text, QDialogButtonBox.ButtonRole.AcceptRole)
    button.setDefault(True)
    box.accepted.connect(win.accept)
    lay.addWidget(box)
    return button


def heading(text: str) -> QLabel:
    label = QLabel(text)
    font = label.font()
    font.setPointSizeF(font.pointSizeF() * 1.25)
    font.setWeight(QFont.Weight.DemiBold)
    label.setFont(font)
    label.setAccessibleName(text)
    return label


def about(parent: QWidget) -> QDialog:
    """The version, what the app is, and its project page as a link; one window only."""
    if (open_ := _one(parent, "about_win")) is not None:
        return open_
    win, lay = _simple(parent, "about_win", f"About {APP_TITLE}")
    lay.addWidget(heading(f"{APP_TITLE} v{__version__}"))
    lay.addWidget(QLabel("A preview of Train Planning Tools' window rebuilt with Qt 6: Stock Tools and the track "
                         "map, for GTR Train Planning."))
    url = project_url()
    link = QLabel(f'<a href="{url}">{url}</a>')
    link.setOpenExternalLinks(True)
    link.setAccessibleName("Project page on GitHub")
    link.setTextInteractionFlags(Qt.TextInteractionFlag.TextBrowserInteraction)
    lay.addWidget(link)
    _close_button(win, lay, "OK")
    win.show()
    return win


def shortcuts(parent: QWidget) -> QDialog:
    if (open_ := _one(parent, "shortcuts_win")) is not None:
        return open_
    win, lay = _simple(parent, "shortcuts_win", f"{APP_TITLE} - Shortcuts and drag and drop")
    lay.addWidget(heading("Keyboard shortcuts"))
    grid = QGridLayout()
    bold = QFont(win.font())
    bold.setWeight(QFont.Weight.DemiBold)
    for r, (keys, what) in enumerate(SHORTCUT_ROWS):
        k = QLabel(keys)
        k.setFont(bold)
        grid.addWidget(k, r, 0)
        grid.addWidget(QLabel(what[:1].upper() + what[1:]), r, 1)
    grid.setHorizontalSpacing(18)
    lay.addLayout(grid)
    lay.addSpacing(10)
    lay.addWidget(heading("Drag and drop"))
    text = QLabel(DROP_TEXT)
    text.setWordWrap(True)
    text.setMaximumWidth(560)
    lay.addWidget(text)
    _close_button(win, lay)
    win.show()
    return win


def assets() -> str:
    """rstools/assets: beside the code from source, in the exe's contents folder when built."""
    import sys
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    return os.path.join(base, "rstools", "assets")


def notices_text() -> str:
    try:
        with open(os.path.join(assets(), "THIRD_PARTY_NOTICES.txt"), encoding="utf-8") as fh:
            return fh.read()
    except OSError:
        return "The third-party notices could not be read."


def mono() -> QFont:
    return QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont)


def licences(parent: QWidget) -> QDialog:
    if (open_ := _one(parent, "licences_win")) is not None:
        return open_
    win, lay = _simple(parent, "licences_win", f"{APP_TITLE} - Third-party software and licences")
    box = QPlainTextEdit(notices_text())
    box.setReadOnly(True)
    box.setFont(mono())
    box.setAccessibleName("Third-party software and licences")
    box.setMinimumSize(760, 480)
    lay.addWidget(box)
    _close_button(win, lay)
    win.show()
    return win


class ErrorLogDialog(QDialog):
    """The log of unexpected errors, to send with a support request: shown with file paths, user and computer names
    and quoted file contents hidden (each can be shown), then copied or exported."""

    def __init__(self, parent: QWidget, raw: str, output_dir: str = "") -> None:
        super().__init__(parent)
        from rstools import errorlog
        self.raw, self.output_dir, self.errorlog = raw, output_dir, errorlog
        self.setWindowTitle(f"{APP_TITLE} - Error log")
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        lay = QVBoxLayout(self)
        row = QHBoxLayout()
        self.hide_ticks: Dict[str, QCheckBox] = {}
        for key, label in (("paths", "Hide file paths"), ("user", "Hide user and computer names"),
                           ("content", "Hide text quoted from files")):
            tick = QCheckBox(label)
            tick.setChecked(True)
            tick.toggled.connect(self.show_text)
            self.hide_ticks[key] = tick
            row.addWidget(tick)
        row.addStretch(1)
        lay.addLayout(row)
        note = QLabel("Only what is shown here is copied or exported. The log never holds the contents of your XML, "
                      "workbook or PDF files.")
        note.setWordWrap(True)
        lay.addWidget(note)
        self.box = QPlainTextEdit()
        self.box.setReadOnly(True)
        self.box.setFont(mono())
        self.box.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        self.box.setAccessibleName("Error log")
        self.box.setMinimumSize(820, 460)
        lay.addWidget(self.box, 1)
        bar = QHBoxLayout()
        for text, slot in (("Export...", self.export), ("Copy", self.copy), ("Open log folder", self.open_folder),
                           ("Clear log", self.clear), ("Close", self.close)):
            b = QPushButton(text)
            b.clicked.connect(slot)
            bar.addWidget(b)
        bar.insertStretch(4, 1)
        lay.addLayout(bar)
        self.show_text()

    def shown(self) -> str:
        return self.errorlog.redact(self.raw, **{k: t.isChecked() for k, t in self.hide_ticks.items()})

    def show_text(self) -> None:
        self.box.setPlainText(self.shown())
        self.box.verticalScrollBar().setValue(self.box.verticalScrollBar().maximum())

    def copy(self) -> None:
        QGuiApplication.clipboard().setText(self.shown())

    def export(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, "Save the error log in", self.output_dir)
        if not folder:
            return
        try:
            saved = self.errorlog.export(self.shown(), folder)
        except OSError as exc:
            QMessageBox.critical(self, APP_TITLE, f"The error log could not be saved:\n{exc}")
            return
        QMessageBox.information(self, APP_TITLE, f"Saved:\n{saved}")

    def open_folder(self) -> None:
        from tpt_qt.winhost import open_path
        open_path(os.path.dirname(self.errorlog.log_path()))

    def clear(self) -> None:
        if QMessageBox.question(self, APP_TITLE, "Delete every entry in the error log?") == \
                QMessageBox.StandardButton.Yes:
            self.errorlog.clear()
            self.close()


def error_log(parent: QWidget, output_dir: str = "") -> Optional[QDialog]:
    from rstools import errorlog
    raw = errorlog.read()
    if not raw.strip():
        QMessageBox.information(parent, APP_TITLE, "No errors have been recorded.\n\nIf one happens, its details are "
                                                   f"saved to:\n{errorlog.log_path()}")
        return None
    win = ErrorLogDialog(parent, raw, output_dir)
    win.show()
    return win


# ---------------------------------------------------------------------------------------------------- the guide
class GuideWindow(QDialog):
    """The user guide (rstools.guide), chapters and sections on the left, the section on the right, with a search
    over every paragraph. Help for parts only the Qt window has is in tpt_qt.guide_extra."""

    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent)
        self.setWindowTitle(f"{APP_TITLE} - User guide")
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        lay = QVBoxLayout(self)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Search the guide")
        self.search.setAccessibleName("Search the guide")
        self.search.textChanged.connect(self._filter)
        lay.addWidget(self.search)
        split = QSplitter()
        self.list = QListWidget()
        self.list.setAccessibleName("Guide sections")
        self.page = QTextBrowser()
        self.page.setAccessibleName("Guide section")
        self.page.setOpenExternalLinks(True)
        split.addWidget(self.list)
        split.addWidget(self.page)
        split.setSizes([260, 640])
        lay.addWidget(split, 1)
        self.resize(980, 640)
        self.entries: List[Tuple[str, Optional[str], List[str]]] = []
        for chapter, sections in guide_chapters():
            self.entries.append((chapter, None, [p for _s, ps in sections for p in ps]))
            for section, paras in sections:
                self.entries.append((chapter, section, paras))
        self._fill(self.entries)
        self.list.currentItemChanged.connect(self._shown)
        find = QShortcut(QKeySequence("Ctrl+F"), self)
        find.activated.connect(self.search.setFocus)

    def _fill(self, entries) -> None:
        self.list.clear()
        for chapter, section, paras in entries:
            item = QListWidgetItem(section if section else chapter)
            if section is None:
                font = item.font()
                font.setWeight(QFont.Weight.DemiBold)
                item.setFont(font)
            else:
                item.setText("    " + section)
            item.setData(Qt.ItemDataRole.UserRole, (chapter, section, paras))
            self.list.addItem(item)

    def _filter(self, text: str) -> None:
        t = text.strip().casefold()
        if not t:
            self._fill(self.entries)
            return
        self._fill([e for e in self.entries if e[1] and (t in e[1].casefold() or any(t in p.casefold()
                                                                                   for p in e[2]))])

    def _shown(self, item: Optional[QListWidgetItem], _old=None) -> None:
        if item is None:
            return
        chapter, section, paras = item.data(Qt.ItemDataRole.UserRole)
        self.page.setHtml(page_html(chapter, section, paras))

    def show_place(self, chapter: Optional[str], section: Optional[str] = None) -> None:
        """Open at a chapter (and section)."""
        for i in range(self.list.count()):
            c, s, _p = self.list.item(i).data(Qt.ItemDataRole.UserRole)
            if c == chapter and (s == section or section is None):
                self.list.setCurrentRow(i)
                return
        if self.list.count():
            self.list.setCurrentRow(0)


def guide_chapters():
    from rstools import guide
    from tpt_qt import guide_extra
    return list(guide.GUIDE) + list(guide_extra.CHAPTERS)


def page_html(chapter: str, section: Optional[str], paras: List[str]) -> str:
    """A guide section as simple HTML: its heading, then each paragraph (a bullet's lead-in in bold)."""
    from html import escape

    from rstools import guide
    out = [f"<h2>{escape(section or chapter)}</h2>"]
    for p in paras:
        lead, rest = guide.lead_in(p)
        text = (f"<b>{escape(lead)}</b>{escape(rest)}" if lead else escape(p))
        out.append(f"<p>{text}</p>")
    return "".join(out)


def guide_window(parent: QWidget, chapter: Optional[str] = None, section: Optional[str] = None) -> GuideWindow:
    win = _one(parent, "guide_win")
    if not isinstance(win, GuideWindow):
        win = GuideWindow(parent)
        parent.guide_win = win          # type: ignore[attr-defined]
        win.show()
    win.show_place(chapter, section)
    return win


def open_url(url: str) -> None:
    QDesktopServices.openUrl(QUrl(url))
