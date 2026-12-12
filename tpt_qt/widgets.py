"""The window's own controls: a file box (recent files, drops, Browse), a row of pills, a grid of ticks, the
highlight colour, the task list, the run log, the page header, and the action bar at the foot of each tool (the run
button, Stop, progress, the status line, the open buttons and the run's details). Files chosen with Browse or dropped
on a box are kept in Imported files (rstools.imported)."""
from __future__ import annotations

import os
import time
from typing import TYPE_CHECKING, Callable, Dict, List, Optional, Sequence, Tuple

from PySide6.QtCore import QEvent, QSortFilterProxyModel, QStringListModel, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QPainter, QPalette, QStandardItem, QStandardItemModel, QTextCharFormat
from PySide6.QtWidgets import (QAbstractItemView, QBoxLayout, QCheckBox, QColorDialog, QComboBox, QCompleter,
                               QFileDialog, QFrame, QGroupBox, QHBoxLayout, QHeaderView, QLabel, QLineEdit, QMessageBox,
                               QPlainTextEdit, QProgressBar, QPushButton, QScrollArea, QSizePolicy, QTableWidget,
                               QTableWidgetItem, QVBoxLayout, QWidget)

from rstools.naming import first_lower  # noqa: F401 - a label inside a sentence (other pages import it from here)
from tpt_qt import theme

if TYPE_CHECKING:
    from tpt_qt.workers import SignalQueue


def alive(widget) -> bool:
    """The window (or widget) is still there: one closed with WA_DeleteOnClose is gone though Python still holds it,
    and asking it anything then raises RuntimeError."""
    from shiboken6 import isValid
    return widget is not None and isValid(widget)


def keep(paths: Sequence[str]) -> None:
    """Files brought in are copied into Imported files in the background (rstools.imported)."""
    try:
        from rstools.imported import keep as keep_files
        keep_files([p for p in paths if p])
    except Exception:                        # noqa: BLE001 - never stops the file being used
        pass


# ------------------------------------------------------------------------------------- files on network drives
def remote(path: str) -> bool:
    """A path on a network or shared drive (\\\\server\\share, \\\\?\\UNC\\..., or a drive letter mapped to one), told
    from its text and the drive's type alone: nothing is asked of the server, so it never waits on one. Looking at
    a file on a server that does not answer holds the window up for 1.3 s or more, so the window's own thread never
    does (rstools.fsutil.is_network_path follows links as well, which can itself wait)."""
    p = (path or "").strip().strip('"')
    if p.startswith(("\\\\", "//")):
        if not p.startswith(("\\\\?\\", "\\\\.\\")):
            return True
        p = p[4:]
        if p.upper().startswith("UNC\\"):
            return True
    return len(p) >= 2 and p[1] == ":" and p[0].isalpha() and _drive_is_remote(p[0])


def _drive_is_remote(letter: str) -> bool:
    if os.name != "nt":
        return False
    try:
        import ctypes
        return bool(ctypes.windll.kernel32.GetDriveTypeW(f"{letter}:\\") == 4)   # DRIVE_REMOTE (no server asked)
    except (OSError, AttributeError):
        return False


GONE_FOR = 60.0                    # s: a network file a helper found missing is left out of the lists this long
_GONE: Dict[str, float] = {}       # path -> when


def present_now(path: str) -> bool:
    """A recent file is there, as far as the window can tell at once: one on this PC is looked at (no wait); one on
    a network drive counts as there, unless a helper thread found it missing in the last minute (FileBox asks one
    to look)."""
    if remote(path):
        gone = _GONE.get(path)
        return gone is None or time.monotonic() - gone > GONE_FOR
    return os.path.exists(path)


def seems_file(path: str) -> bool:
    """A file to read, as far as the window can tell at once: os.path.isfile on this PC, and True on a network drive
    (the helper thread reading it says if it cannot)."""
    return bool(path) and (remote(path) or os.path.isfile(path))


def recent_present(paths: Sequence[str], full: bool) -> List[str]:
    """A file box's recent files (rstools.recent_choices), those no longer there left out (present_now)."""
    from rstools.recent_choices import recent_choices
    return [str(c) for c in recent_choices(paths, full, present_now) if not c.missing]


FILE_BOX_MIN = 200                  # px: a file box is never squeezed narrower (the path must stay readable)


class FileBox(QWidget):
    """A file box: a text box that offers the recent files of its kind as one types (by name, or by full path), or
    all of them on a click in the empty box or the Down key; a Browse... button that starts in the folder of the
    file shown; and files dropped on it replace what it holds (dropped elsewhere, the page routes them). A path
    pasted with quotes round it (Windows' Copy as path) loses them. `choose()` returns the path(s) Browse picks
    ('' or [] when cancelled)."""

    changed = Signal(str)
    dropped = Signal(list)

    def __init__(self, label: str, recent: Callable[[], List[str]], choose: Callable[[QWidget], object],
                 parent: Optional[QWidget] = None, multi: bool = False) -> None:
        super().__init__(parent)
        self.recent, self.choose, self.multi = recent, choose, multi
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self.edit = QLineEdit(self)
        self.edit.setPlaceholderText("Drop files here" if multi else "Drop a file here")
        self.edit.setMinimumWidth(FILE_BOX_MIN)         # (a narrow page puts its cards one under the other)
        self.edit.textChanged.connect(self.changed)
        self.browse = QPushButton("Browse...", self)
        self.set_label(label)
        self.browse.clicked.connect(self._browse)
        lay.addWidget(self.edit, 1)
        lay.addWidget(self.browse)
        self.model = QStringListModel(self)
        completer = QCompleter(self.model, self)
        completer.setCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        completer.setFilterMode(Qt.MatchFlag.MatchContains)
        self.edit.setCompleter(completer)
        self.edit.installEventFilter(self)
        self.edit.editingFinished.connect(self._unquote)
        self.setAcceptDrops(True)
        self._checking = False            # a helper thread is looking at the network files listed
        self._q: Optional["SignalQueue"] = None     # its queue (made the first time one is needed)

    def set_label(self, label: str) -> None:
        """The box's name for a screen reader, and its Browse button's (Browse for original CWN): changed with the
        label shown beside it when a task changes."""
        self.edit.setAccessibleName(label.rstrip(":"))
        self.browse.setAccessibleName(f"Browse for {first_lower(label.rstrip(':'))}")

    def eventFilter(self, obj, event) -> bool:    # noqa: N802
        if obj is self.edit:
            kind = event.type()
            if kind == event.Type.FocusIn:
                self._offer(self.recent())
            clicked_empty = kind == event.Type.MouseButtonRelease and not self.edit.text()
            down = kind == event.Type.KeyPress and event.key() == Qt.Key.Key_Down \
                and not self.edit.completer().popup().isVisible()
            if kind != event.Type.FocusIn and (clicked_empty or down):
                self.show_recent()
                return kind == event.Type.KeyPress
        return False

    def show_recent(self) -> None:
        """The recent files of this box's kind in a list under it (nothing when there are none)."""
        self._offer(self.recent())
        completer = self.edit.completer()
        if self.model.rowCount():
            completer.setCompletionPrefix("" if not self.edit.text() else self.edit.text())
            completer.complete()

    def _offer(self, paths: List[str]) -> None:
        """The files offered as one types. Files on a network drive are listed as there (present_now) and looked at
        on a helper thread, which takes out any that are not."""
        self.model.setStringList(paths)
        far = [p for p in paths if remote(p)]
        if far and not self._checking:
            from tpt_qt import workers
            if self._q is None:
                self._q = workers.SignalQueue()
                self._dispatch = workers.Dispatcher(self._q, {"far": self._far_checked}, self)
            self._checking = True
            q = self._q
            workers.start(lambda: q.put(("far", far, [p for p in far if not os.path.exists(p)])),
                          "tpt-file-box-check")

    def _far_checked(self, far: List[str], gone: List[str]) -> None:
        self._checking = False
        now = time.monotonic()
        for p in far:
            if p in gone:
                _GONE[p] = now
            else:
                _GONE.pop(p, None)
        shown = self.model.stringList()
        keep = [p for p in shown if p not in gone]
        if keep == shown:
            return
        popup = self.edit.completer().popup()
        was_open = popup is not None and popup.isVisible()
        self.model.setStringList(keep)
        if was_open and keep:
            self.edit.completer().complete()
        elif was_open and popup is not None:
            popup.hide()

    def _unquote(self) -> None:
        clean = self.text()
        if clean != self.edit.text():
            self.edit.setText(clean)

    def text(self) -> str:
        """What the box holds, without quotes (a Windows path never holds one) or spaces at its ends."""
        return self.edit.text().replace('"', "").strip()

    def set_text(self, text: str) -> None:
        if text != self.edit.text():
            self.edit.setText(text)

    def _browse(self) -> None:
        got = self.choose(self)
        paths = [got] if isinstance(got, str) else [p for p in (got if isinstance(got, (list, tuple)) else [])]
        paths = [os.path.normpath(p) for p in paths if p]
        if not paths:
            return
        keep(paths)
        if self.multi:
            have = [p.strip() for p in self.text().split(";") if p.strip()]
            self.set_text("; ".join(have + [p for p in paths if p not in have]))
        else:
            self.set_text(paths[0])

    def dragEnterEvent(self, event) -> None:    # noqa: N802
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dragMoveEvent(self, event) -> None:    # noqa: N802
        self.dragEnterEvent(event)                     # (each move is answered too: a real drag asks again)

    def dropEvent(self, event) -> None:    # noqa: N802
        paths = [os.path.normpath(u.toLocalFile()) for u in event.mimeData().urls() if u.isLocalFile()]
        if paths:
            keep(paths)
            self.dropped.emit(paths)
            event.acceptProposedAction()


_LAST_FOLDER = {"path": ""}               # where Browse last found a file (any box), for a box with nothing in it


def start_folder(parent: Optional[QWidget], start: str = "") -> str:
    """Where Browse opens: the folder of the file (or the folder) the box shows, else of its newest recent file,
    else `start`, else where Browse last found a file."""
    if isinstance(parent, FileBox):
        shown = [p.strip() for p in parent.text().split(";") if p.strip()] + list(parent.recent())
        for p in shown:
            if remote(p):                    # (never looked at here: a server that does not answer holds the window)
                if present_now(p):
                    return p if not os.path.splitext(p)[1] else os.path.dirname(p)
                continue
            folder = p if os.path.isdir(p) else os.path.dirname(p)
            if folder and os.path.isdir(folder):
                return folder
    return start or _LAST_FOLDER["path"]


def _remember(path: str) -> str:
    if path:
        _LAST_FOLDER["path"] = path if os.path.isdir(path) else os.path.dirname(path)
    return path


def open_files(title: str, filters: str, start: str = "") -> Callable[[QWidget], str]:
    return lambda parent: _remember(QFileDialog.getOpenFileName(parent, title, start_folder(parent, start),
                                                                filters)[0])


def open_many(title: str, filters: str, start: str = "") -> Callable[[QWidget], List[str]]:
    def pick(parent: QWidget) -> List[str]:
        got = QFileDialog.getOpenFileNames(parent, title, start_folder(parent, start), filters)[0]
        if got:
            _remember(got[0])
        return got
    return pick


def open_folder(title: str, start: str = "") -> Callable[[QWidget], str]:
    return lambda parent: _remember(QFileDialog.getExistingDirectory(parent, title, start_folder(parent, start)))


class Pills(QWidget):
    """A row of toggle buttons (days, formats). exclusive: one at a time (a choice), else each on or off."""

    toggled = Signal()

    def __init__(self, items: Sequence[Tuple[str, str]], exclusive: bool = False, label: str = "",
                 parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.exclusive = exclusive
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(4)
        self.buttons: Dict[str, QPushButton] = {}
        for key, text in items:
            b = QPushButton(text, self)
            b.setCheckable(True)
            b.setProperty("role", "pill")
            b.setAccessibleName(f"{label} {text}".strip())
            b.clicked.connect(lambda _c=False, k=key: self._clicked(k))
            # as narrow as its text when room is short (windows11 gives every button about 80 px, which made a row of
            # days the widest thing on the Stock page and pushed its second column off the default-size window)
            b.setMinimumWidth(b.fontMetrics().horizontalAdvance(text) + 24)
            self.buttons[key] = b
            lay.addWidget(b)
        lay.addStretch(1)

    def _clicked(self, key: str) -> None:
        if self.exclusive:
            for k, b in self.buttons.items():
                b.setChecked(k == key)
        self.toggled.emit()

    def chosen(self) -> List[str]:
        return [k for k, b in self.buttons.items() if b.isChecked()]

    def set_chosen(self, keys) -> None:
        for k, b in self.buttons.items():
            b.setChecked(k in keys)

    def value(self) -> str:
        got = self.chosen()
        return got[0] if got else ""

    def set_enabled_keys(self, keys) -> None:
        for k, b in self.buttons.items():
            b.setEnabled(k in keys)


class CheckGrid(QTableWidget):
    """A table of ticks: a row for each item, a column for each choice. A click on a row's name ticks or clears the
    whole row, on a heading the whole column. Cells listed in fixed_off are greyed."""

    def __init__(self, columns: Sequence[Tuple[str, str, str]], groups: Sequence[Sequence[Tuple[str, str, str]]],
                 values: Dict[str, Dict[str, bool]], fixed_off=frozenset(), parent: Optional[QWidget] = None) -> None:
        rows = [r for g in groups for r in g]
        super().__init__(len(rows), len(columns), parent)
        self.cols = [c[0] for c in columns]
        self.keys = [r[0] for r in rows]
        self.fixed_off = set(fixed_off)
        self.setAccessibleName("Changes to include")
        self.setHorizontalHeaderLabels([c[1] for c in columns])        # (two lines where the heading has two)
        for i, column in enumerate(columns):
            head = self.horizontalHeaderItem(i)
            if head is not None:
                head.setToolTip(column[2])
        self.verticalHeader().hide()
        corner = self.findChild(QWidget, "qt_tableview_cornerbutton")     # Qt's own (unused: no row headings)
        if corner is not None:
            corner.setAccessibleName("Table corner")
        self.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        self.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        # tall enough for every row: the card grows with it rather than scrolling inside it
        self.setSizeAdjustPolicy(QAbstractItemView.SizeAdjustPolicy.AdjustToContents)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        for r, (key, label, tip) in enumerate(rows):
            name = QTableWidgetItem(label)
            name.setToolTip(tip)
            name.setFlags(Qt.ItemFlag.ItemIsEnabled)
            self.setItem(r, 0, name)
            for c, what in enumerate(self.cols[1:], 1):
                item = QTableWidgetItem("")
                if (key, what) in self.fixed_off:
                    item.setFlags(Qt.ItemFlag.NoItemFlags)
                else:
                    item.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsUserCheckable)
                item.setCheckState(Qt.CheckState.Checked if values.get(key, {}).get(what, True)
                                   else Qt.CheckState.Unchecked)
                self.setItem(r, c, item)
        self.cellClicked.connect(self._clicked)
        self.horizontalHeader().sectionClicked.connect(self._column)
        self.resizeColumnsToContents()
        # every column as wide as its heading and names need, never cut short: the table asks the page for that
        # width (the page puts its columns one above the other when it is not there), and the names take any more
        heads = self.horizontalHeader()
        self.setMinimumWidth(sum(heads.sectionSize(i) for i in range(self.columnCount())) + 2 * self.frameWidth()
                             + self.verticalScrollBar().sizeHint().width())
        heads.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)

    def _cell(self, key: str, what: str) -> QTableWidgetItem:
        item = self.item(self.keys.index(key), self.cols.index(what))
        assert item is not None
        return item

    def _usable(self, item: QTableWidgetItem) -> bool:
        return bool(item.flags() & Qt.ItemFlag.ItemIsUserCheckable)

    def _clicked(self, row: int, col: int) -> None:
        if col == 0:
            cells = [self.item(row, c) for c in range(1, self.columnCount())]
            usable = [c for c in cells if c is not None and self._usable(c)]
            on = not all(c.checkState() == Qt.CheckState.Checked for c in usable)
            for c in usable:
                c.setCheckState(Qt.CheckState.Checked if on else Qt.CheckState.Unchecked)

    def _column(self, col: int) -> None:
        if col == 0:
            return
        cells = [self.item(r, col) for r in range(self.rowCount())]
        usable = [c for c in cells if c is not None and self._usable(c)]
        on = not all(c.checkState() == Qt.CheckState.Checked for c in usable)
        for c in usable:
            c.setCheckState(Qt.CheckState.Checked if on else Qt.CheckState.Unchecked)

    def values(self) -> Dict[str, Dict[str, bool]]:
        return {k: {w: self._cell(k, w).checkState() == Qt.CheckState.Checked for w in self.cols[1:]}
                for k in self.keys}

    def set_value(self, key: str, what: str, on: bool) -> None:
        cell = self._cell(key, what)
        if (key, what) not in self.fixed_off:
            cell.setCheckState(Qt.CheckState.Checked if on else Qt.CheckState.Unchecked)

    def set_column_enabled(self, what: str, on: bool) -> None:
        c = self.cols.index(what)
        for r, key in enumerate(self.keys):
            item = self.item(r, c)
            if item is not None and (key, what) not in self.fixed_off:
                item.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsUserCheckable if on
                              else Qt.ItemFlag.NoItemFlags)


class ColourPicker(QWidget):
    """The highlight colour: a drop-down of the app's colours (or Custom...) and a swatch."""

    def __init__(self, initial: str, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        from cwn_compare.options import PRESET_COLOURS
        self.presets = PRESET_COLOURS
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self.combo = QComboBox(self)
        self.combo.setAccessibleName("Highlight colour")
        self.combo.addItems(list(PRESET_COLOURS) + ["Custom..."])
        self.swatch = QLabel(self)
        self.swatch.setFixedSize(36, 20)
        self.swatch.setAccessibleName("Highlight colour swatch")
        lay.addWidget(self.combo)
        lay.addWidget(self.swatch)
        lay.addStretch(1)
        self.value = ""
        self.set(initial)
        self.combo.activated.connect(self._chosen)

    def set(self, hexcol: str) -> None:
        self.value = hexcol.upper()[-6:]
        name = next((n for n, v in self.presets.items() if v == self.value), None)
        self.combo.blockSignals(True)
        if name:
            self.combo.setCurrentText(name)
            self.combo.setItemText(self.combo.count() - 1, "Custom...")
        else:
            self.combo.setItemText(self.combo.count() - 1, f"Custom #{self.value}")
            self.combo.setCurrentIndex(self.combo.count() - 1)
        self.combo.blockSignals(False)
        self.swatch.setStyleSheet(f"background: #{self.value}; border: 1px solid palette(mid);")

    def _chosen(self, index: int) -> None:
        name = self.combo.itemText(index)
        if name in self.presets:
            self.set(self.presets[name])
            return
        got = QColorDialog.getColor(QColor("#" + self.value), self, "Choose highlight colour")
        self.set(got.name().lstrip("#") if got.isValid() else self.value)


class TaskBox(QComboBox):
    """The task list, its tasks in groups (a group's heading cannot be chosen)."""

    def __init__(self, groups, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setAccessibleName("Task")
        model = QStandardItemModel(self)
        for group, tasks in groups:
            head = QStandardItem(group)
            head.setFlags(Qt.ItemFlag.NoItemFlags)
            font = head.font()
            font.setBold(True)
            head.setFont(font)
            model.appendRow(head)
            for mode, label in tasks:
                item = QStandardItem("    " + label)
                item.setData(mode, Qt.ItemDataRole.UserRole)
                model.appendRow(item)
        self.setModel(model)

    def mode(self) -> str:
        return self.currentData(Qt.ItemDataRole.UserRole) or ""

    def show_mode(self, mode: str) -> None:
        i = self.findData(mode, Qt.ItemDataRole.UserRole)
        if i >= 0 and i != self.currentIndex():
            self.blockSignals(True)
            self.setCurrentIndex(i)
            self.blockSignals(False)


class LogView(QPlainTextEdit):
    """The run's log: warnings in the theme's warning colour, errors in its error colour (`flagged` says one came)."""

    flagged = Signal()

    def __init__(self, colours: Dict[str, str], parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.colours = colours
        self.setReadOnly(True)
        self.setAccessibleName("Run log")
        self.setPlaceholderText("What each run does is listed here.")
        self.setMaximumBlockCount(5000)

    def add(self, msg: str, tag: Optional[str] = None) -> None:
        if tag is None:
            head = msg.lstrip()
            tag = "warn" if head.startswith("WARNING") else "error" if head.startswith("ERROR") else None
        fmt = QTextCharFormat()
        if tag:
            fmt.setForeground(QColor(self.colours.get(tag, self.colours.get("fg", "#000000"))))
            if tag in ("warn", "error"):
                self.flagged.emit()
        cursor = self.textCursor()
        cursor.movePosition(cursor.MoveOperation.End)
        cursor.insertText(msg + "\n", fmt)
        self.setTextCursor(cursor)
        self.ensureCursorVisible()


class RunBar(QWidget):
    """The action bar's row: the run button (the page's one primary button), Stop, the progress bar (shown only while
    a run goes: it follows Stop being usable), then whatever the page adds (its status line, open buttons).
    `started` is sent as a run starts, however it was started (Stop becoming usable)."""

    started = Signal()

    def __init__(self, run_text: str, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.row = QHBoxLayout(self)
        self.row.setContentsMargins(0, 0, 0, 0)
        self.row.setSpacing(theme.GAP)
        self.run = QPushButton(run_text, self)
        self.run.setDefault(True)
        self.run.setProperty("role", "primary")
        self.run.setAccessibleName(run_text)
        self.run.setToolTip(f"{run_text} (F5)")
        self.bar = QProgressBar(self)
        self.bar.setRange(0, 1000)
        self.bar.setTextVisible(False)
        self.bar.setAccessibleName("Progress")
        self.bar.setFixedWidth(180)
        self.bar.hide()
        self.stop = QPushButton("Stop", self)
        self.stop.setToolTip("Stop the run (Esc). Files already finished are kept; the one being made is not saved.")
        self.stop.setEnabled(False)
        self.stop.installEventFilter(self)
        self.row.addWidget(self.run)
        self.row.addWidget(self.stop)
        self.row.addWidget(self.bar)
        self._fit()
        self.set_ink(self.palette().color(QPalette.ColorRole.ButtonText).name())

    def set_ink(self, ink: str) -> None:
        """Stop's icon in the theme's text colour (again after a change of theme: MainWindow._paint_icons)."""
        from tpt_qt import icons
        self.stop.setIcon(icons.icon("stop", ink, 14, 4))

    def eventFilter(self, obj, event) -> bool:    # noqa: N802 (Qt's name)
        if obj is self.stop and event.type() == QEvent.Type.EnabledChange:
            self.bar.setVisible(self.stop.isEnabled())
            if self.stop.isEnabled():
                self.started.emit()
        return False

    def add(self, widget: QWidget, stretch: int = 0) -> None:
        self.row.addWidget(widget, stretch)

    def set_run_text(self, text: str) -> None:
        self.run.setText(text)
        self.run.setAccessibleName(text)
        self.run.setToolTip(f"{text} (F5)")
        self._fit()

    def _fit(self) -> None:
        """The run button as wide as its words need (it never shrinks below them for a long status line)."""
        self.run.setMinimumWidth(self.run.fontMetrics().horizontalAdvance(self.run.text()) + 40)
        self.run.updateGeometry()


class JobControls(QWidget):
    """A moving bar and Stop for a task started from a dialog or a Settings page (Make from XML, Add Section 4 rule
    set, Find berthing locations), shown only while it runs (workers.run_job). `status` shows each step it logs.
    `fraction` fills the bar for a job that knows how far it has gone; `stop_tip` says what Stop does."""

    def __init__(self, status: QLabel, parent: Optional[QWidget] = None,
                 stop_tip: str = "Stop after the file being read. Nothing is changed.") -> None:
        super().__init__(parent)
        self.status, self.q = status, None
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(theme.GAP)
        self.bar = QProgressBar(self)
        self.bar.setRange(0, 0)                   # moving: these tasks do not know their length
        self.bar.setTextVisible(False)
        self.bar.setFixedWidth(120)
        self.bar.setAccessibleName("Progress")
        self.stop = QPushButton("Stop", self)
        self.stop.setToolTip(stop_tip)
        self.stop.clicked.connect(self._stop)
        row.addWidget(self.bar)
        row.addWidget(self.stop)
        self.set_ink(self.palette().color(QPalette.ColorRole.ButtonText).name())
        self.hide()

    def set_ink(self, ink: str) -> None:
        """Stop's icon, as on a run bar (RunBar.set_ink)."""
        from tpt_qt import icons
        self.stop.setIcon(icons.icon("stop", ink, 14, 4))

    def begin(self, q, text: str) -> None:
        self.q = q
        self.bar.setRange(0, 0)
        self.status.setText(text)
        self.stop.setEnabled(True)
        self.show()

    def step(self, text: str) -> None:
        if self.q is not None and self.stop.isEnabled():
            self.status.setText(text.strip())

    def fraction(self, done: float) -> None:
        self.bar.setRange(0, 1000)
        self.bar.setValue(round(min(max(done, 0.0), 1.0) * 1000))

    def end(self) -> None:
        self.q = None
        self.hide()

    @property
    def running(self) -> bool:
        return self.q is not None

    def _stop(self) -> None:
        if self.q is not None:
            self.q.stop()
            self.stop.setEnabled(False)
            self.status.setText("Stopping...")


class LoadingBar(QWidget):
    """What a page is still getting ready (a file read, a map made) and how far it has got: a bar, filled as far
    as the work is done (or moving, while that is not known), and the step in words. Shown only while something is
    loading."""

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(theme.GAP)
        self.bar = QProgressBar(self)
        self.bar.setTextVisible(False)
        self.bar.setFixedWidth(120)
        self.bar.setAccessibleName("Loading progress")
        self.words = QLabel(self)
        self.words.setProperty("role", "note")
        self.words.setAccessibleName("Loading")
        row.addWidget(self.bar)
        row.addWidget(self.words)
        self.hide()

    def show_step(self, words: str, done: Optional[float] = None) -> None:
        """`words`: what is being done; `done`: how much of it (0 to 1), or None while that is not known."""
        if done is None:
            self.bar.setRange(0, 0)
        else:
            self.bar.setRange(0, 1000)
            self.bar.setValue(round(min(max(done, 0.0), 1.0) * 1000))
        self.words.setText(words)
        self.bar.setAccessibleDescription(words)
        self.show()

    def end(self) -> None:
        self.hide()


class ResultBar(QFrame):
    """What a run made, said on the page (in place of a message box): green when it finished, amber with warnings.
    Closed with its button, or by the next run."""

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setObjectName("resultBar")
        self.setAccessibleName("Result")
        lay = QHBoxLayout(self)
        lay.setContentsMargins(12, 8, 6, 8)
        lay.setSpacing(10)
        self.mark = QLabel(self)
        self.mark.setFixedSize(18, 18)
        self.mark.setAccessibleName("Result mark")
        self.text = QLabel(self)
        self.text.setWordWrap(True)
        self.text.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.text.setAccessibleName("Result")
        close = QPushButton("Close", self)
        close.setProperty("role", "quiet")
        close.setAccessibleName("Close the result")
        close.clicked.connect(self.hide)
        lay.addWidget(self.mark, 0, Qt.AlignmentFlag.AlignTop)
        lay.addWidget(self.text, 1)
        lay.addWidget(close, 0, Qt.AlignmentFlag.AlignTop)
        self.hide()

    def say(self, summary: str, details: str = "", warn: bool = False) -> None:
        from html import escape

        from tpt_qt import icons
        self.setProperty("state", "warn" if warn else "ok")
        self.style().unpolish(self)
        self.style().polish(self)
        colours = theme.colours(theme.current_setting())
        self.mark.setPixmap(icons.icon("warn" if warn else "ok", colours["warn" if warn else "ok"], 18).pixmap(18, 18))
        body = escape(details).replace("\n", "<br>")
        self.text.setText(f"<b>{escape(summary)}</b>" + (f"<br>{body}" if body else ""))
        self.setAccessibleDescription(f"{summary} {details}")
        self.show()


class StatusLine(QLabel):
    """An action bar's status: one line that never makes the window wider. A line too long for the bar is cut short
    with '...', and then the whole line is its tooltip."""

    def __init__(self, text: str = "", parent: Optional[QWidget] = None) -> None:
        super().__init__(text, parent)
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.setMinimumWidth(0)
        self._tip()

    def setText(self, text: str) -> None:    # noqa: N802 (Qt's name)
        super().setText(text)
        self._tip()

    def full(self) -> str:
        return " ".join(self.text().split())

    def shown(self) -> str:
        """The words drawn: the line, cut short to the label's width."""
        return self.fontMetrics().elidedText(self.full(), Qt.TextElideMode.ElideRight,
                                             max(0, self.contentsRect().width()))

    def _tip(self) -> None:
        self.setToolTip(self.full() if self.shown() != self.full() else "")

    def resizeEvent(self, event) -> None:    # noqa: N802 (Qt's name)
        super().resizeEvent(event)
        self._tip()

    def paintEvent(self, _event) -> None:    # noqa: N802 (Qt's name)
        painter = QPainter(self)
        align = Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter
        self.style().drawItemText(painter, self.contentsRect(), int(align.value), self.palette(), self.isEnabled(),
                                  self.shown(), self.foregroundRole())
        painter.end()


class ActionBar(QFrame):
    """The foot of a tool's page: the run bar (with the page's status line and open buttons on it), above it what the
    last run made (the result bar) and the run's details (the log), shown with Details or by itself when a warning or
    error is logged."""

    def __init__(self, run_bar: RunBar, status: QLabel, log: Optional["LogView"] = None,
                 buttons: Sequence[QWidget] = (), parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setObjectName("actionBar")
        self.run_bar, self.status, self.log = run_bar, status, log
        lay = QVBoxLayout(self)
        lay.setContentsMargins(theme.PAGE_PAD, theme.GAP + 2, theme.PAGE_PAD, theme.GAP + 2)
        lay.setSpacing(theme.GAP)
        self.details = QWidget(self)
        dl = QVBoxLayout(self.details)
        dl.setContentsMargins(0, 0, 0, 0)
        if log is not None:
            log.setMinimumHeight(110)
            log.setMaximumHeight(220)
            dl.addWidget(log)
            log.flagged.connect(lambda: self.show_details(True))
        self.details.hide()
        self.result = ResultBar(self)
        lay.addWidget(self.result)
        lay.addWidget(self.details)
        run_bar.run.clicked.connect(self.result.hide)
        run_bar.started.connect(self.result.hide)          # (F5, Load and run: not only the button)
        status.setProperty("role", "note")
        status.setWordWrap(False)
        # its width is the bar's to give, never the line's to ask: a long status made the window 150 px wider, and it
        # stayed so (StatusLine also cuts the line short with '...')
        status.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        status.setMinimumWidth(0)
        run_bar.add(status, 1)
        for b in buttons:
            run_bar.add(b)
        self.details_button = QPushButton("Details", self)
        self.details_button.setCheckable(True)
        self.details_button.setAccessibleName("Show the run's details")
        self.details_button.setToolTip("Show or hide what each run did")
        self.details_button.toggled.connect(self.details.setVisible)
        if log is not None:
            run_bar.add(self.details_button)
        else:
            self.details_button.hide()
        lay.addWidget(run_bar)
        self.buttons = list(buttons)
        self.paint_icons(self.palette().color(QPalette.ColorRole.ButtonText).name())

    def paint_icons(self, ink: str) -> None:
        """Icons on Stop and the open buttons, in the theme's text colour (again after a change of theme)."""
        from tpt_qt import icons
        self.run_bar.set_ink(ink)
        for b in self.buttons:
            if isinstance(b, QPushButton) and b.text().startswith("Open"):
                b.setIcon(icons.icon("folder" if "folder" in b.text() else "open", ink, 16, 4))

    def show_details(self, on: bool) -> None:
        self.details_button.setChecked(on)


def page_header(title: str, subtitle: str, task: Optional[QWidget] = None, parent: Optional[QWidget] = None
                ) -> QWidget:
    """A tool page's header: its name, one line on what it is for, and its task list (when it has tasks)."""
    head = QWidget(parent)
    head.setObjectName("pageHeader")
    lay = QVBoxLayout(head)
    lay.setContentsMargins(theme.PAGE_PAD, theme.PAGE_PAD - 4, theme.PAGE_PAD, theme.GAP)
    lay.setSpacing(2)
    name = QLabel(title, head)
    name.setProperty("role", "title")
    name.setFont(theme.title_font(name.font()))
    name.setAccessibleName(title)
    lay.addWidget(name)
    about = QLabel(subtitle, head)
    about.setProperty("role", "subtitle")
    about.setWordWrap(True)
    about.setAccessibleName(subtitle)
    lay.addWidget(about)
    if task is not None:
        row = QHBoxLayout()
        row.setContentsMargins(0, theme.GAP, 0, 0)
        label = QLabel("Task", head)
        label.setBuddy(task)
        row.addWidget(label)
        row.addWidget(task, 1)
        row.addStretch(0)
        task.setMaximumWidth(520)
        lay.addLayout(row)
    return head


def card(title: str) -> QGroupBox:
    """One of a page's cards (styled by tpt_qt.theme), named for screen readers by its title."""
    box = QGroupBox(title)
    box.setAccessibleName(title)
    return box


class Note(QLabel):
    """A note whose name for screen readers is always its text (changed as its text is)."""

    def setText(self, text: str) -> None:    # noqa: N802 (Qt's name)
        super().setText(text)
        self.setAccessibleName(text or "Note")


def note(text: str = "", warn: bool = False) -> QLabel:
    """A short note under a control, in the theme's muted colour (its warning colour with warn)."""
    label = Note(text)
    label.setWordWrap(True)
    label.setAccessibleName(text or "Note")
    set_warn(label, warn)
    return label


def set_warn(label: QLabel, warn: bool) -> None:
    """A note shown as a warning, or back to a plain note (its colour follows the theme)."""
    label.setProperty("role", "warn" if warn else "note")
    label.style().unpolish(label)
    label.style().polish(label)


def open_when_done_tick(window) -> QCheckBox:
    """'Open outputs when finished' for a page's action bar, the same setting as Settings' tick (open_when_done)."""
    tick = QCheckBox("Open outputs when finished")
    tick.setToolTip("Open the output as soon as a run finishes")
    tick.setChecked(bool(window.opts.open_when_done))
    tick.toggled.connect(lambda on: window.set_option("open_when_done", bool(on)))
    changed = getattr(window, "option_changed", None)
    if changed is not None:                          # (every tool's tick, and Settings', show the one setting)
        def follow(key: str) -> None:
            if key == "open_when_done" and alive(tick):
                tick.setChecked(bool(window.opts.open_when_done))
        changed.connect(follow)
    return tick


class TwoColumns(QScrollArea):
    """A tool page's cards in two columns: side by side when both fit its width, else the right one under the left
    (the page then scrolls down, never sideways). Looked at again on a resize and whenever a column's contents change
    size (the task, the theme, the text size). `left` and `right` are the columns' layouts."""

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setObjectName("pageScroll")
        self.setWidgetResizable(True)
        self.setFrameShape(QScrollArea.Shape.NoFrame)
        body = QWidget()
        body.setObjectName("pageBody")
        self.setWidget(body)
        self.cols = QBoxLayout(QBoxLayout.Direction.LeftToRight, body)
        self.cols.setContentsMargins(theme.PAGE_PAD, theme.GAP, theme.PAGE_PAD, theme.PAGE_PAD)
        self.cols.setSpacing(theme.CARD_GAP)
        self.left_col, self.right_col = QWidget(), QWidget()
        self.left, self.right = QVBoxLayout(self.left_col), QVBoxLayout(self.right_col)
        for col in (self.left, self.right):
            col.setContentsMargins(0, 0, 0, 0)
            col.setSpacing(theme.CARD_GAP)
        self.cols.addWidget(self.left_col, 1)
        self.cols.addWidget(self.right_col, 1)
        for side in (self.left_col, self.right_col):
            side.installEventFilter(self)

    def resizeEvent(self, event) -> None:    # noqa: N802
        super().resizeEvent(event)
        self.reflow()

    def eventFilter(self, obj, event) -> bool:    # noqa: N802 (Qt's name)
        if event.type() == QEvent.Type.LayoutRequest and (obj is self.left_col or obj is self.right_col):
            QTimer.singleShot(0, self, self.reflow)      # (tied to the page: dropped if it closes first)
        return False

    def reflow(self) -> None:
        need = (self.left_col.minimumSizeHint().width() + self.right_col.minimumSizeHint().width()
                + self.cols.spacing() + self.cols.contentsMargins().left() + self.cols.contentsMargins().right())
        side = self.viewport().width() >= need
        want = QBoxLayout.Direction.LeftToRight if side else QBoxLayout.Direction.TopToBottom
        if self.cols.direction() != want:
            self.cols.setDirection(want)

    def side_by_side(self) -> bool:
        return self.cols.direction() == QBoxLayout.Direction.LeftToRight


def folder_ready(parent: QWidget, title: str, folder: str) -> bool:
    """The output folder can be written to (rstools.fsutil.check_output_folder): a network folder is refused, a
    missing one offered to be made."""
    from rstools.fsutil import check_output_folder, make_output_folder
    kind, message = check_output_folder(folder)
    if kind == "ok":
        return True
    if kind == "refuse":
        QMessageBox.warning(parent, title, message)
        return False
    if QMessageBox.question(parent, title, message) != QMessageBox.StandardButton.Yes:
        return False
    problem = make_output_folder(folder)
    if problem:
        QMessageBox.warning(parent, title, problem)
        return False
    return True


class NaturalSortProxy(QSortFilterProxyModel):
    """A table's rows sorted as a planner reads them: numbers as numbers (4, 8, 12, 100; Plat 2 before Plat 10)."""

    def lessThan(self, left, right) -> bool:  # noqa: N802 - Qt's name
        from rstools.naming import natural_key
        a, b = str(left.data() or ""), str(right.data() or "")
        return natural_key(a) < natural_key(b) if natural_key(a) != natural_key(b) else a.lower() < b.lower()


class NaturalItem(QTableWidgetItem):
    """A table cell sorted as NaturalSortProxy sorts (numbers as numbers)."""

    def __lt__(self, other) -> bool:
        from rstools.naming import natural_key
        return natural_key(self.text()) < natural_key(other.text())
