"""The main window's smaller windows: About, Shortcuts and drag and drop, the licences, the error log and the user
guide. Each opens once: asked again, the open one comes to the front."""
from __future__ import annotations

import os
from typing import Callable, Dict, List, Optional, Tuple

from PySide6.QtCore import Qt, QTimer, QUrl
from PySide6.QtGui import (QDesktopServices, QFont, QFontDatabase, QFontInfo, QGuiApplication, QIcon, QKeySequence,
                           QShortcut, QTextDocument)
from PySide6.QtWidgets import (QCheckBox, QDialog, QDialogButtonBox, QFileDialog, QGridLayout, QHBoxLayout, QLabel,
                               QLineEdit, QMessageBox, QPlainTextEdit, QPushButton, QSplitter, QTextBrowser,
                               QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget)

from tpt_qt import APP_TITLE, __version__, menus, theme


def project_url() -> str:
    """The project page (rstools.updater's repository, loaded only when asked: start-up loads no web code)."""
    from rstools.updater import REPO
    return f"https://github.com/{REPO}"


MENU_KEYS = ("Alt+S, Alt+A, Alt+R, Alt+H", "The Settings, Saved settings, Recent outputs and Help menus")
DROP_TEXT = ("Drop files anywhere on a tool and each goes to the box it belongs in (the older of two CWNs becomes "
             "the original); drop one on a box to replace what it holds. An Attune XML dropped on Stock Tools makes a "
             "station working book; a VPT adds another operator's trains.")


def _one(parent: QWidget, attr: str) -> Optional[QDialog]:
    """The window already open under this name (brought to the front), or None."""
    from tpt_qt.widgets import alive
    win = getattr(parent, attr, None)
    if isinstance(win, QDialog) and alive(win) and win.isVisible():
        win.raise_()
        win.activateWindow()
        return win
    return None


def _simple(parent: QWidget, attr: str, title: str) -> Tuple[QDialog, QVBoxLayout]:
    win = QDialog(parent)
    win.setWindowTitle(title)
    win.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
    lay = QVBoxLayout(win)
    lay.setContentsMargins(theme.PAGE_PAD, theme.PAGE_PAD, theme.PAGE_PAD, theme.PAGE_PAD)
    lay.setSpacing(theme.GAP)
    setattr(parent, attr, win)
    return win, lay


def _close_button(win: QDialog, lay: QVBoxLayout, text: str = "Close") -> QPushButton:
    """The window's Close at its foot on the right, pressed by Enter and Esc (nothing else to do there)."""
    box = QDialogButtonBox()
    button = box.addButton(text, QDialogButtonBox.ButtonRole.AcceptRole)
    button.setDefault(True)
    box.accepted.connect(win.accept)
    lay.addSpacing(theme.GAP // 2)
    lay.addWidget(box)
    return button


def heading(text: str) -> QLabel:
    label = QLabel(text)
    label.setFont(theme.section_font(label.font()))
    label.setAccessibleName(text)
    return label


def place_details(parent: QWidget, name: str, rows, page: Optional[Callable[[], None]] = None) -> QDialog:
    """A place's details from the network (rstools.network.model.place_details): a heading and text per row, with
    Copy for the whole list and, where the place was found in a Sectional Appendix (`page`), Show Table A page; one
    window, its rows replaced when another place is chosen."""
    from PySide6.QtWidgets import QAbstractItemView, QHeaderView, QTableWidget, QTableWidgetItem
    win = _one(parent, "place_win")
    if win is None:
        win, lay = _simple(parent, "place_win", f"{APP_TITLE} - Location details")
        win.title_label = heading(name)                                                 # type: ignore[attr-defined]
        lay.addWidget(win.title_label)                                                  # type: ignore[attr-defined]
        table = QTableWidget(0, 2)
        table.setAccessibleName("Location details")
        table.horizontalHeader().setVisible(False)
        table.verticalHeader().setVisible(False)
        table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        table.setWordWrap(True)
        table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        table.horizontalHeader().setStretchLastSection(True)
        table.setMinimumSize(560, 360)
        lay.addWidget(table, 1)
        win.table = table                                                               # type: ignore[attr-defined]
        row = QHBoxLayout()
        copy = QPushButton("Copy")
        copy.setToolTip("Copy these details as text.")
        copy.clicked.connect(lambda: QGuiApplication.clipboard().setText(
            "\n".join(f"{a}: {b}" for a, b in getattr(win, "rows", []))))
        row.addWidget(copy)
        show = QPushButton("Show Table A page...")
        show.setToolTip("Show the Sectional Appendix page these line speeds and signalling were read from.")
        show.clicked.connect(lambda: (getattr(win, "page", None) or (lambda: None))())
        row.addWidget(show)
        win.page_button = show                                                          # type: ignore[attr-defined]
        row.addStretch(1)
        lay.addLayout(row)
        _close_button(win, lay)
    win.page = page                                                                     # type: ignore[attr-defined]
    win.page_button.setVisible(page is not None)                                        # type: ignore[attr-defined]
    win.rows = list(rows)                                                               # type: ignore[attr-defined]
    win.title_label.setText(name)                                                       # type: ignore[attr-defined]
    table = win.table                                                                   # type: ignore[attr-defined]
    table.setRowCount(len(win.rows))                                                    # type: ignore[attr-defined]
    for r, (head, text) in enumerate(win.rows):                                         # type: ignore[attr-defined]
        a, b = QTableWidgetItem(head), QTableWidgetItem(text)
        font = a.font()
        font.setBold(True)
        a.setFont(font)
        table.setItem(r, 0, a)
        table.setItem(r, 1, b)
    table.resizeRowsToContents()
    win.show()
    return win


def table_a_page(parent: QWidget, title: str, pixels: bytes, width: int, height: int,
                 window_title: str = "Table A page") -> QDialog:
    """A PDF page (a picture, packed rows: greyscale, or red green blue when there are three bytes a pixel): a
    Sectional Appendix page to check what was read from it against, or a track diagram page as Network Rail drew it;
    one window, its page replaced when another is shown. Fitted to the window's width; the buttons zoom."""
    from PySide6.QtGui import QImage, QPixmap
    from PySide6.QtWidgets import QScrollArea
    win = _one(parent, "table_a_win")
    if win is None:
        win, lay = _simple(parent, "table_a_win", f"{APP_TITLE} - {window_title}")
        win.title_label = heading(title)                                                # type: ignore[attr-defined]
        lay.addWidget(win.title_label)                                                  # type: ignore[attr-defined]
        area = QScrollArea()
        win.area = area                                                                 # type: ignore[attr-defined]
        area.setAlignment(Qt.AlignmentFlag.AlignCenter)
        picture = QLabel()
        area.setWidget(picture)
        lay.addWidget(area, 1)
        win.picture, win.area, win.zoom = picture, area, 1.0                           # type: ignore[attr-defined]

        def show_at(zoom: float) -> None:
            win.zoom = max(0.25, min(3.0, zoom))                                        # type: ignore[attr-defined]
            full = win.full                                                             # type: ignore[attr-defined]
            fit = max(200, area.viewport().width() - 4)
            w = int(fit * win.zoom)                                                     # type: ignore[attr-defined]
            picture.setPixmap(full.scaledToWidth(w, Qt.TransformationMode.SmoothTransformation))
            picture.resize(picture.sizeHint())
        win.show_at = show_at                                                           # type: ignore[attr-defined]
        row = QHBoxLayout()
        for text, tip, factor in (("Zoom in", "Make the page larger.", 1.25), ("Zoom out", "Make the page smaller.",
                                                                              0.8)):
            button = QPushButton(text)
            button.setToolTip(tip)
            button.clicked.connect(lambda _c=False, f=factor: show_at(win.zoom * f))   # type: ignore[attr-defined]
            row.addWidget(button)
        fit_button = QPushButton("Fit to width")
        fit_button.setToolTip("Show the page as wide as the window.")
        fit_button.clicked.connect(lambda: show_at(1.0))
        row.addWidget(fit_button)
        row.addStretch(1)
        lay.addLayout(row)
        _close_button(win, lay)
        win.resize(1100, 800)
    colour = len(pixels) >= width * height * 3
    image = QImage(pixels, width, height, width * (3 if colour else 1),
                   QImage.Format.Format_RGB888 if colour else QImage.Format.Format_Grayscale8).copy()
    win.setWindowTitle(f"{APP_TITLE} - {window_title}")
    area = win.area                                   # (a Table A page or a track diagram)  # type: ignore[attr-defined]
    area.setAccessibleName(window_title)
    area.widget().setAccessibleName(f"{window_title} picture")
    win.full = QPixmap.fromImage(image)                                                 # type: ignore[attr-defined]
    win.title_label.setText(title)                                                      # type: ignore[attr-defined]
    win.show()
    win.show_at(1.0)                                                                    # type: ignore[attr-defined]
    return win


def about(parent: QWidget) -> QDialog:
    """The app's name and version, what it is for, its project page and how new its map data is; one window only."""
    if (open_ := _one(parent, "about_win")) is not None:
        return open_
    win, lay = _simple(parent, "about_win", f"About {APP_TITLE}")
    top = QHBoxLayout()
    top.setSpacing(14)
    from tpt_qt.app import icon_path
    from tpt_qt.widgets import WebLink
    logo = QLabel()
    logo.setAccessibleName("Train Planning Tools logo")
    if os.path.exists(icon_path()):
        logo.setPixmap(QIcon(icon_path()).pixmap(48, 48))
    name = QVBoxLayout()
    title = QLabel(APP_TITLE)
    title.setFont(theme.title_font(title.font()))
    title.setAccessibleName(APP_TITLE)
    version = QLabel(f"Version {__version__}")
    version.setProperty("role", "subtitle")
    name.addWidget(title)
    name.addWidget(version)
    top.addWidget(logo, 0, Qt.AlignmentFlag.AlignTop)
    top.addLayout(name, 1)
    lay.addLayout(top)
    text = QLabel("Timetables, Stock Tools, Stats Pack, Timing Tools, Side by side and Track map, for GTR Train "
                  "Planning. It runs from its own folder with no installation, and keeps its settings beside it.")
    text.setWordWrap(True)
    text.setMaximumWidth(460)
    lay.addWidget(text)
    url = project_url()
    link = WebLink(url, url)
    link.setAccessibleName("Project page on GitHub")
    lay.addWidget(link)
    lay.addSpacing(theme.GAP)
    lay.addWidget(heading("Map data"))
    from rstools.network import datadates
    grid = QGridLayout()
    grid.setHorizontalSpacing(18)
    grid.setVerticalSpacing(4)
    for r, (what, source, when) in enumerate(datadates.rows()):
        label = QLabel(f"{what} ({source})")
        label.setWordWrap(True)
        label.setMaximumWidth(360)
        grid.addWidget(label, r, 0)
        grid.addWidget(QLabel(when), r, 1, Qt.AlignmentFlag.AlignTop)
    lay.addLayout(grid)
    _close_button(win, lay)
    win.show()
    return win


def shortcuts(parent: QWidget) -> QDialog:
    """Every keyboard shortcut (from tpt_qt.menus, as the window sets them up) and how drag and drop works."""
    if (open_ := _one(parent, "shortcuts_win")) is not None:
        return open_
    from tpt_qt.widgets import fit_window, scrolled
    win, foot = _simple(parent, "shortcuts_win", f"{APP_TITLE} - Shortcuts and drag and drop")
    lay = scrolled(foot)
    lay.addWidget(heading("Keyboard shortcuts"))
    grid = QGridLayout()
    grid.setHorizontalSpacing(18)
    grid.setVerticalSpacing(4)
    bold = QFont(win.font())
    bold.setWeight(QFont.Weight.DemiBold)
    from PySide6.QtGui import QFontMetrics
    keys_wide = QFontMetrics(bold)                    # every section's keys in one column width, so they line up
    key_column = max(keys_wide.horizontalAdvance(_keys_text(k))
                     for k, _w in menus.shortcut_rows() + [MENU_KEYS] +
                     [row for _t, rows in menus.PAGE_SHORTCUTS for row in rows]) + 8
    grid.setColumnMinimumWidth(0, key_column)
    grid.setColumnStretch(1, 1)                       # (the keys' column stays its width in every section)
    for r, (keys, what) in enumerate(menus.shortcut_rows() + [MENU_KEYS]):
        k = QLabel(_keys_text(keys))
        k.setFont(bold)
        grid.addWidget(k, r, 0)
        grid.addWidget(QLabel(what), r, 1)
    lay.addLayout(grid)
    for tool, rows in menus.PAGE_SHORTCUTS:
        lay.addSpacing(theme.GAP)
        lay.addWidget(heading(tool))
        page_grid = QGridLayout()
        page_grid.setHorizontalSpacing(18)
        page_grid.setVerticalSpacing(4)
        for r, (keys, what) in enumerate(rows):
            k = QLabel(keys)
            k.setFont(bold)
            page_grid.addWidget(k, r, 0)
            page_grid.addWidget(QLabel(what), r, 1)
        page_grid.setColumnMinimumWidth(0, key_column)
        page_grid.setColumnStretch(1, 1)
        lay.addLayout(page_grid)
    lay.addSpacing(theme.GAP)
    lay.addWidget(heading("Drag and drop"))
    text = QLabel(DROP_TEXT)
    text.setWordWrap(True)
    text.setMaximumWidth(560)
    lay.addWidget(text)
    lay.addStretch(1)
    _close_button(win, foot)
    fit_window(win)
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
    """Windows' own fixed-width font (Consolas), else the system's (which can be Courier New)."""
    font = QFont("Consolas")
    font.setStyleHint(QFont.StyleHint.Monospace)
    if not QFontInfo(font).fixedPitch():
        font = QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont)
    return font


def licences(parent: QWidget) -> QDialog:
    if (open_ := _one(parent, "licences_win")) is not None:
        return open_
    win, lay = _simple(parent, "licences_win", f"{APP_TITLE} - Third-party software and licences")
    lay.addWidget(heading("Third-party software and licences"))
    about = QLabel(f"{APP_TITLE} is built with the software below. Each part's licence and notices follow its name.")
    about.setProperty("role", "note")
    about.setWordWrap(True)
    lay.addWidget(about)
    box = QPlainTextEdit(notices_text())
    box.setReadOnly(True)
    box.setFont(mono())
    box.setAccessibleName("Third-party software and licences")
    box.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)       # (its lines are broken already: wrapping them
    from PySide6.QtGui import QFontMetrics                        #  again left single words on lines of their own)
    longest = min(max((len(line) for line in box.toPlainText().splitlines()), default=80), 120)
    box.setMinimumSize(400, 120)
    lay.addWidget(box, 1)
    _close_button(win, lay)
    from tpt_qt.widgets import fit_window
    fit_window(win, QFontMetrics(box.font()).horizontalAdvance("M" * longest) + 40 + 2 * theme.PAGE_PAD, 640)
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
        lay.setContentsMargins(theme.PAGE_PAD, theme.PAGE_PAD, theme.PAGE_PAD, theme.PAGE_PAD)
        lay.setSpacing(theme.GAP)
        lay.addWidget(heading("Error log"))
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
        note.setProperty("role", "note")
        note.setWordWrap(True)
        lay.addWidget(note)
        # the log in summary: each kind of error once, most recent first, with what it means (errorlog.summary)
        self.kinds = errorlog.summary(raw)
        self.summary = QTreeWidget()
        self.summary.setHeaderLabels(["What happened", "Times", "Last seen", "Version"])
        self.summary.setRootIsDecorated(False)
        self.summary.setAccessibleName("Errors by kind")
        self.summary.setToolTip("Each kind of error once, the most recent first. Choose one to see what it means and "
                                "its latest entry in the log below.")
        self.summary.currentItemChanged.connect(self.show_kind)
        lay.addWidget(self.summary)
        self.advice = QLabel()
        self.advice.setWordWrap(True)
        self.advice.setProperty("role", "note")
        self.advice.setAccessibleName("What this error means")
        lay.addWidget(self.advice)
        self.box = QPlainTextEdit()
        self.box.setReadOnly(True)
        self.box.setFont(mono())
        self.box.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        self.box.setAccessibleName("Error log")
        self.box.setMinimumSize(400, 90)
        lay.addWidget(self.box, 1)
        bar = QHBoxLayout()
        self.buttons: Dict[str, QPushButton] = {}
        for text, slot, tip in (("Copy", self.copy, "Copy the log as shown, to paste into a support request."),
                                ("Export...", self.export, "Save the log as shown to a text file."),
                                ("Open log folder", self.open_folder, "Open the folder the error log is kept in."),
                                ("Clear log...", self.clear, "Delete every entry in the error log."),
                                ("Close", self.close, "")):
            b = QPushButton(text)
            b.clicked.connect(slot)
            b.setToolTip(tip)
            b.setAutoDefault(False)
            bar.addWidget(b)
            self.buttons[text] = b
        self.buttons["Copy"].setProperty("role", "primary")        # (the main action: never Export's focus ring)
        self.buttons["Copy"].setDefault(True)
        bar.insertStretch(3, 1)
        lay.addLayout(bar)
        self.show_text()
        from tpt_qt.widgets import fit_window
        fit_window(self, 860, 740)

    def showEvent(self, event) -> None:
        super().showEvent(event)
        QTimer.singleShot(0, self, self.fit_summary)          # (its rows' height is known once they are drawn)

    def shown(self) -> str:
        return self.errorlog.redact(self.raw, **{k: t.isChecked() for k, t in self.hide_ticks.items()})

    def show_text(self) -> None:
        self.box.setPlainText(self.shown())
        self.box.verticalScrollBar().setValue(self.box.verticalScrollBar().maximum())
        self.fill_summary()

    def fill_summary(self) -> None:
        """The kinds list, its words hidden as the ticks say (a kind's words can name a file)."""
        hide = {k: t.isChecked() for k, t in self.hide_ticks.items()}
        current = self.summary.currentItem()
        row = max(0, self.summary.indexOfTopLevelItem(current)) if current is not None else 0
        self.summary.blockSignals(True)
        self.summary.clear()
        for kind in self.kinds:
            what = self.errorlog.redact(self.errorlog.plain_what(kind), **hide)
            item = QTreeWidgetItem([what, str(kind.times), kind.last, kind.last_version])
            item.setToolTip(0, self.errorlog.redact(kind.what, **hide))
            item.setTextAlignment(1, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            self.summary.addTopLevelItem(item)
        from PySide6.QtWidgets import QHeaderView
        head = self.summary.header()                     # (what happened takes the room the other three leave, at
        head.setStretchLastSection(False)                # any width: set once from the list's width before it was
        head.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)     # shown, it left a gap and a scroll bar)
        for column in (1, 2, 3):
            self.summary.resizeColumnToContents(column)
            self.summary.setColumnWidth(column, self.summary.columnWidth(column) + theme.GAP * 2)
        self.fit_summary()
        self.summary.blockSignals(False)
        chosen = self.summary.topLevelItem(min(row, len(self.kinds) - 1)) if self.kinds else None
        if chosen is not None:
            self.summary.setCurrentItem(chosen)

    def fit_summary(self) -> None:
        """The kinds list as tall as its rows, up to six (it scrolls past that)."""
        first = self.summary.topLevelItem(0)
        row = max(self.summary.visualItemRect(first).height() if first is not None else 0,
                  self.summary.sizeHintForRow(0))
        lines = max(2, min(len(self.kinds), 6))
        round_ = self.summary.header().sizeHint().height() + 2 * self.summary.frameWidth()
        if self.summary.isVisible():                     # (what the heading, edges and scroll bar take, as drawn)
            round_ = max(round_, self.summary.height() - self.summary.viewport().height())
        self.summary.setFixedHeight(round_ + lines * row + 6)

    def show_kind(self, item: Optional[QTreeWidgetItem]) -> None:
        """A kind chosen: what it means, and its latest entry shown at the top of the log."""
        if item is None:
            return
        kind = self.kinds[self.summary.indexOfTopLevelItem(item)]
        self.advice.setText(kind.advice)
        from PySide6.QtGui import QTextCursor
        cursor = self.box.document().find(f"===== {kind.last}:", self.box.document().characterCount(),
                                          QTextDocument.FindFlag.FindBackward)
        if not cursor.isNull():
            bar = self.box.verticalScrollBar()
            bar.setValue(bar.maximum())                   # (so the entry ends at the top, not the bottom)
            cursor.movePosition(QTextCursor.MoveOperation.StartOfLine)
            self.box.setTextCursor(cursor)
            self.box.ensureCursorVisible()

    def copy(self) -> None:
        QGuiApplication.clipboard().setText(self.shown())
        button = self.buttons["Copy"]
        button.setText("Copied")
        QTimer.singleShot(2000, button, lambda: button.setText("Copy"))

    def export(self) -> None:
        from rstools.fsutil import output_folder
        folder = QFileDialog.getExistingDirectory(self, "Save the error log in", output_folder(self.output_dir))
        if not folder:
            return
        try:
            saved = self.errorlog.export(self.shown(), folder)
        except OSError as exc:
            QMessageBox.critical(self, APP_TITLE, self.errorlog.file_problem(exc) or
                                 "The error log could not be saved there. Choose another folder and try again.")
            return
        QMessageBox.information(self, APP_TITLE, f"Saved to {saved}")

    def open_folder(self) -> None:
        from tpt_qt.winhost import open_path
        open_path(os.path.dirname(self.errorlog.log_path()))

    def clear(self) -> None:
        from tpt_qt.widgets import sure
        if sure(self, "Delete every entry in the error log?"):
            self.errorlog.clear()
            self.close()


def error_log(parent: QWidget, output_dir: str = "") -> Optional[QDialog]:
    """Help > Error log...: one window only (an open one is brought to the front)."""
    if (open_ := _one(parent, "error_log_win")) is not None:
        return open_
    from rstools import errorlog
    raw = errorlog.read()
    if not raw.strip():
        QMessageBox.information(parent, APP_TITLE, "No errors have been recorded.\n\nIf one happens, its details are "
                                                   f"saved to:\n{errorlog.log_path()}")
        return None
    win = ErrorLogDialog(parent, raw, output_dir)
    parent.error_log_win = win                     # type: ignore[attr-defined]
    win.show()
    return win


# ---------------------------------------------------------------------------------------------------- the guide
SEARCH_WAIT_MS = 150                # the guide is searched once typing pauses this long (each search rebuilds the list)


FOUND = Qt.ItemDataRole.UserRole + 1            # (on a search result: the paragraphs found)


class GuideWindow(QDialog):
    """The user guide (rstools.guide): chapters with their sections on the left, the section on the right, and a
    search (rstools.guidesearch) that lists the sections found, the best first, and opens each at the words found."""

    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent)
        self.setWindowTitle(f"{APP_TITLE} - User guide")
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(theme.PAGE_PAD, theme.PAGE_PAD, theme.PAGE_PAD, theme.PAGE_PAD)
        lay.setSpacing(theme.GAP)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Search the guide (Enter goes to the next match)")
        self.search.setAccessibleName("Search the guide")
        self.search.setClearButtonEnabled(True)
        from tpt_qt import icons                         # (the search icon, as every other search box has)
        self.search.addAction(icons.icon("search", theme.colours(theme.current_setting()).get("muted", "#606060"), 14),
                              QLineEdit.ActionPosition.LeadingPosition)
        self._search_wait = QTimer(self)
        self._search_wait.setSingleShot(True)
        self._search_wait.setInterval(SEARCH_WAIT_MS)
        self._search_wait.timeout.connect(self._search_now)
        self.search.textChanged.connect(lambda _t: self._search_wait.start())
        lay.addWidget(self.search)
        split = QSplitter()
        self._found: Tuple[int, ...] = ()           # the paragraphs of the section shown that the search found
        self._at = 0                                # the one of them last gone to
        self.list = QTreeWidget()
        self.list.setHeaderHidden(True)
        self.list.setAccessibleName("Guide sections")
        self.page = QTextBrowser()
        self.page.setAccessibleName("Guide section")
        self.page.setOpenExternalLinks(True)
        split.addWidget(self.list)
        split.addWidget(self.page)
        split.setSizes([360, 700])                 # (wide enough for the sections' names)
        lay.addWidget(split, 1)
        self.resize(1100, 700)
        self.entries: List[Tuple[str, Optional[str], List[str]]] = []
        for chapter, sections in guide_chapters():
            self.entries.append((chapter, None, [p for _s, ps in sections for p in ps]))
            for section, paras in sections:
                self.entries.append((chapter, section, paras))
        self._fill(self.entries)
        # the sections' list as wide as its longest name (indents included), within reason, the rest for the text
        self.list.resizeColumnToContents(0)
        bar = self.list.verticalScrollBar().sizeHint().width()
        wide = min(max(self.list.sizeHintForColumn(0) + bar + 40, 300), 560)
        split.setSizes([wide, 1100 - wide])
        self.list.currentItemChanged.connect(self._shown)
        self.search.returnPressed.connect(self._next_match)
        find = QShortcut(QKeySequence("Ctrl+F"), self)
        find.activated.connect(self.search.setFocus)

    def _fill(self, entries) -> None:
        self.list.clear()
        heads: Dict[str, QTreeWidgetItem] = {}
        for chapter, section, paras in entries:
            if section is None:
                head = QTreeWidgetItem([chapter])
                font = head.font(0)
                font.setWeight(QFont.Weight.DemiBold)
                head.setFont(0, font)
                head.setData(0, Qt.ItemDataRole.UserRole, (chapter, None, paras))
                self.list.addTopLevelItem(head)
                heads[chapter] = head
                continue
            parent = heads.get(chapter)
            if parent is None:                          # a search result whose chapter is left out
                parent = QTreeWidgetItem([chapter])
                parent.setData(0, Qt.ItemDataRole.UserRole, (chapter, None, []))
                self.list.addTopLevelItem(parent)
                heads[chapter] = parent
            item = QTreeWidgetItem([section])
            item.setToolTip(0, section)                 # (the whole title, where the list is narrower)
            item.setData(0, Qt.ItemDataRole.UserRole, (chapter, section, paras))
            parent.addChild(item)
        self.list.expandAll()

    def _search_now(self) -> None:
        """The search box's words searched now (not waiting for typing to pause)."""
        self._search_wait.stop()
        self._filter(self.search.text())

    def _filter(self, text: str) -> None:
        self._found = ()
        if not text.strip():
            self._fill(self.entries)
            return
        from rstools import guidesearch
        paras = {(chapter, section): ps for chapter, section, ps in self.entries}
        self.list.clear()
        for hit in guidesearch.search(text):
            item = QTreeWidgetItem([f"{hit.section}  ({hit.chapter})"])
            item.setToolTip(0, f"{hit.section}, in {hit.chapter}")
            item.setData(0, Qt.ItemDataRole.UserRole, (hit.chapter, hit.section, paras[hit.chapter, hit.section]))
            item.setData(0, FOUND, hit.paragraphs)
            self.list.addTopLevelItem(item)
        first = self.list.topLevelItem(0)
        if first is not None:
            self.list.setCurrentItem(first)
        else:
            self.page.setHtml(nothing_html(text.strip(), guidesearch.suggestions(text)))

    def _next_match(self) -> None:
        """Enter in the search box: the next match in the section shown, else the next section found (after the last,
        the first again)."""
        if self._search_wait.isActive():
            self._search_now()
            return
        if self._at + 1 < len(self._found):
            self._go_to(self._at + 1)
            return
        rows = self.list.topLevelItemCount()
        item = self.list.currentItem()
        if self._found and item is not None:
            following = self.list.topLevelItem((self.list.indexOfTopLevelItem(item) + 1) % rows)
            if following is item:
                self._go_to(0)
            elif following is not None:
                self.list.setCurrentItem(following)

    def _go_to(self, at: int) -> None:
        self._at = at
        self.page.scrollToAnchor(f"p{self._found[at]}")

    def _shown(self, item: Optional[QTreeWidgetItem], _old=None) -> None:
        if item is None:
            return
        chapter, section, paras = item.data(0, Qt.ItemDataRole.UserRole)
        self._found = tuple(item.data(0, FOUND) or ())
        self.page.setHtml(page_html(chapter, section, paras, self.search.text() if self._found else ""))
        if self._found:
            self._go_to(0)

    def items(self) -> List[QTreeWidgetItem]:
        if self._search_wait.isActive():             # (the list as the search box's words give it)
            self._search_now()
        out = []
        for i in range(self.list.topLevelItemCount()):
            head = self.list.topLevelItem(i)
            if head is None:
                continue
            out.append(head)
            out.extend(c for c in (head.child(j) for j in range(head.childCount())) if c is not None)
        return out

    def show_place(self, chapter: Optional[str], section: Optional[str] = None) -> None:
        """Open at a chapter (and section); a search left in the box is cleared first, as it may hide that section."""
        if chapter and self.search.text():
            self.search.clear()
        for item in self.items():
            c, s, _p = item.data(0, Qt.ItemDataRole.UserRole)
            if c == chapter and (s == section or section is None):
                self.list.setCurrentItem(item)
                return
        first = self.list.topLevelItem(0)
        if first is not None:
            self.list.setCurrentItem(first)


def guide_chapters():
    from rstools import guide
    return list(guide.GUIDE)


def nothing_html(looked_for: str, near: List[str]) -> str:
    """What the guide's page says when a search finds nothing."""
    from html import escape
    meant = (f"<p>Did you mean {' or '.join(f'<b>{escape(w)}</b>' for w in near)}?</p>" if near else "")
    return (f"<h2>Nothing found for \u201c{escape(looked_for)}\u201d</h2>{meant}"
            "<p>Try fewer words, or another word for the same thing. The Glossary explains the railway terms used. "
            "Clear the search box to see every chapter.</p>")


def page_html(chapter: str, section: Optional[str], paras: List[str], looked_for: str = "") -> str:
    """A guide section as simple HTML: its heading, then each paragraph (a bullet's lead-in in bold), with the words
    looked for highlighted."""
    from html import escape as plain

    from rstools import guide
    show: Callable[[str], str] = plain
    if looked_for:
        from PySide6.QtWidgets import QApplication

        from rstools import guidesearch
        colours = QApplication.palette()
        style = (f"background-color:{colours.highlight().color().name()};"
                 f"color:{colours.highlightedText().color().name()}")

        def marked(text: str) -> str:
            out, done = "", 0
            for a, b in guidesearch.marks(text, looked_for):
                out += f'{plain(text[done:a])}<span style="{style}">{plain(text[a:b])}</span>'
                done = b
            return out + plain(text[done:])
        show = marked
    out = [f"<h2>{show(section or chapter)}</h2>"]
    heads: Dict[int, str] = {}                      # a whole chapter: each section's name over its first paragraph
    if section is None:
        at = 0
        for name, own in guide.sections(chapter):
            heads[at] = name
            at += len(own)
    for n, p in enumerate(paras):
        if n in heads:
            out.append(f"<h3>{show(heads[n])}</h3>")
        lead, rest = guide.lead_in(p)
        if not lead:
            lead, rest = guide.dash_lead(p)
        text = f"<b>{show(lead)}</b>{show(rest)}" if lead else show(p)
        out.append(f'<p><a name="p{n}"></a>{text}</p>')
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


def _keys_text(keys: str) -> str:
    """Keys as the keyboard names them ('Ctrl+Return' -> 'Ctrl+Enter', 'Escape' -> 'Esc'), each once (Ctrl+Return
    and the number pad's Ctrl+Enter read the same)."""
    parts = (k.replace("Return", "Enter").replace("Escape", "Esc") for k in keys.split(" or "))
    return " or ".join(dict.fromkeys(parts))
