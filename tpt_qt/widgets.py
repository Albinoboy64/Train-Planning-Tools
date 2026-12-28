"""The window's own controls: a file box (recent files, drops, Browse), a row of pills, a grid of ticks, the
highlight colour, the task list, the run log, the page header, and the action bar at the foot of each tool (the run
button, Stop, progress, the status line, the Open button and the run's details). Files chosen with Browse or dropped
on a box are kept in Imported files (rstools.imported)."""
from __future__ import annotations

import os
import time
from typing import TYPE_CHECKING, Callable, Dict, Iterable, List, Optional, Sequence, Tuple

from PySide6.QtCore import (QEvent, QObject, QPoint, QRect, QSize, QSortFilterProxyModel, QStringListModel, Qt, QTimer,
                            Signal)
from PySide6.QtGui import QColor, QFont, QPainter, QPalette, QStandardItem, QStandardItemModel, QTextCharFormat
from PySide6.QtWidgets import (QAbstractButton, QAbstractItemView, QBoxLayout, QColorDialog, QComboBox,
                               QCompleter, QDialog, QDialogButtonBox, QFileDialog, QFrame, QGridLayout, QGroupBox,
                               QHBoxLayout, QHeaderView, QLabel, QLayout, QLayoutItem, QLineEdit, QMessageBox,
                               QPlainTextEdit, QProgressBar, QPushButton, QScrollArea, QSizePolicy, QStyle,
                               QStyledItemDelegate, QStyleOptionComboBox, QStylePainter, QTableView, QTableWidget,
                               QTableWidgetItem, QToolButton, QToolTip, QVBoxLayout, QWidget, QWidgetItem)

from rstools import run_texts
from rstools.naming import first_lower  # a label inside a sentence (other pages import it from here)
from tpt_qt import theme

if TYPE_CHECKING:
    from tpt_qt.workers import SignalQueue


def alive(widget) -> bool:
    """The window (or widget) is still there: one closed with WA_DeleteOnClose is gone though Python still holds it,
    and asking it anything then raises RuntimeError."""
    from shiboken6 import isValid
    return widget is not None and isValid(widget)


def typing_in(edit) -> bool:
    """The planner is typing in this box: it has its window's focus. Not hasFocus(), which is true only while the
    window is active, so text typed then left while another window was in front was taken as finished."""
    return edit.window().focusWidget() is edit


def keep(paths: Sequence[str]) -> None:
    """Files brought in are copied into Imported files in the background (rstools.imported)."""
    try:
        from rstools.imported import keep as keep_files
        keep_files([p for p in paths if p])
    except Exception:                        # never stops the file being used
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
        from rstools import winapi
        return bool(winapi.dll("kernel32").GetDriveTypeW(f"{letter}:\\") == 4)   # DRIVE_REMOTE (no server asked)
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
    all of them on a click in the empty box or the Down key; a Browse... button (Add... where it holds several files)
    that starts in the folder of the file shown; the field's own clear button; and files dropped on it replace what
    it holds (dropped elsewhere, the page routes them). A path pasted with quotes round it (Windows' Copy as path)
    loses them. `choose()` returns the path(s) Browse picks ('' or [] when cancelled). Enter in the box sends
    `submitted` (a page runs its task with it: enter_runs)."""

    changed = Signal(str)
    again = Signal()                   # Browse picked the file the box holds already (so `changed` says nothing)
    dropped = Signal(list)
    submitted = Signal()

    def __init__(self, label: str, recent: Callable[[], List[str]], choose: Callable[[QWidget], object],
                 parent: Optional[QWidget] = None, multi: bool = False, clearable: bool = True) -> None:
        super().__init__(parent)
        self.recent, self.choose, self.multi = recent, choose, multi
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self.edit = QLineEdit(self)
        self.edit.setMinimumWidth(FILE_BOX_MIN)         # (a narrow page puts its cards one under the other)
        self.edit.textChanged.connect(self.changed)
        self.edit.setClearButtonEnabled(clearable)      # (one way to empty a box, on every page)
        self.edit.returnPressed.connect(self.submitted)
        self.browse = QPushButton("Browse...", self)
        self.set_multi(multi)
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

    def set_label(self, label: str, multi: Optional[bool] = None) -> None:
        """The box's name for a screen reader, and its Browse button's (Browse for original CWN): changed with the
        label shown beside it when a task changes (and whether it holds several files, when `multi` is given)."""
        if multi is not None:
            self.set_multi(multi)
        name = plain_label(label)
        self.edit.setAccessibleName(name)
        self.browse.setAccessibleName(f"Browse for {first_lower(name)}")
        for b in self.edit.findChildren(QToolButton):   # (the field's clear button)
            b.setAccessibleName(f"Clear {first_lower(name)}")

    def set_multi(self, multi: bool) -> None:
        """A box for several files says so ('Drop files here', Add...); a box for one, 'Drop a file here', Browse...
        (a plural label over a singular box read as a mistake)."""
        self.multi = multi
        self.edit.setPlaceholderText("Drop files here" if multi else "Drop a file here")
        self.browse.setText("Add..." if multi else "Browse...")

    def eventFilter(self, obj, event) -> bool:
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
        elif paths[0] == self.edit.text():
            self.again.emit()
        else:
            self.set_text(paths[0])

    def dragEnterEvent(self, event) -> None:
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dragMoveEvent(self, event) -> None:
        self.dragEnterEvent(event)                     # (each move is answered too: a real drag asks again)

    def dropEvent(self, event) -> None:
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


class FlowLayout(QLayout):
    """Widgets left to right, onto the next line when the line is full (Qt has no such layout of its own). `tall`: the
    widget holding it is as high as its lines need at the width it is given, for a row on a page that scrolls (in a
    window that sizes itself, a height that follows the width made Qt resize it back and forth); then the widgets of
    a line are centred on it, and one wider than the line is held to it."""

    def __init__(self, parent: Optional[QWidget] = None, gap: int = 4, tall: bool = False,
                 between: Optional[int] = None) -> None:
        super().__init__(parent)
        self._items: List[QLayoutItem] = []
        self._gap, self._tall = gap, tall
        self._between = gap * 3 if between is None else between
        self.setContentsMargins(0, 0, 0, 0)

    def addItem(self, item: QLayoutItem) -> None:
        self._items.append(item)

    def add(self, w: QWidget) -> None:
        self.addChildWidget(w)
        self.addItem(QWidgetItem(w))

    def count(self) -> int:
        return len(self._items)

    def itemAt(self, i: int) -> Optional[QLayoutItem]:
        return self._items[i] if 0 <= i < len(self._items) else None

    def takeAt(self, i: int) -> Optional[QLayoutItem]:
        return self._items.pop(i) if 0 <= i < len(self._items) else None

    def expandingDirections(self) -> Qt.Orientation:
        return Qt.Orientation(0)

    def hasHeightForWidth(self) -> bool:
        return self._tall

    def heightForWidth(self, width: int) -> int:
        return self._lay_out(QRect(0, 0, width, 0), False)

    def setGeometry(self, rect: QRect) -> None:
        super().setGeometry(rect)
        self._lay_out(rect, True)

    def sizeHint(self) -> QSize:
        """`tall`: every widget on one line (so a row inside a row takes a line of its own before it wraps)."""
        shown = [item.sizeHint() for item in self._items if (w := item.widget()) is None or not w.isHidden()]
        if not self._tall or not shown:
            return self.minimumSize()
        return QSize(sum(s.width() for s in shown) + self._between * (len(shown) - 1), max(s.height() for s in shown))

    def minimumSize(self) -> QSize:
        size = QSize()
        for item in self._items:
            w = item.widget()
            if w is None or not w.isHidden():
                size = size.expandedTo(item.minimumSize())
        return size

    def _lay_out(self, rect: QRect, place: bool) -> int:
        x, y, line = rect.x(), rect.y(), 0
        row: List[Tuple[QLayoutItem, QRect]] = []

        def put() -> None:
            for item, at in row if place else ():
                item.setGeometry(at.translated(0, (line - at.height()) // 2) if self._tall else at)
            row.clear()
        for item in self._items:
            w = item.widget()
            if w is not None and w.isHidden():
                continue
            hint = item.sizeHint()
            if self._tall:
                wide = min(max(hint.width(), item.minimumSize().width()), max(rect.width(), item.minimumSize().width()))
                hint = QSize(wide, item.heightForWidth(wide) if item.hasHeightForWidth() else hint.height())
            if x > rect.x() and x + hint.width() > rect.right() + 1:
                put()
                x, y, line = rect.x(), y + line + self._gap, 0
            row.append((item, QRect(QPoint(x, y), hint)))
            x += hint.width() + self._between
            line = max(line, hint.height())
        put()
        return y + line - rect.y()


class Pills(QWidget):
    """A row of toggle buttons (days, formats). exclusive: one at a time (a choice), else each on or off. wraps: onto
    a second line where the page is too narrow for one."""

    toggled = Signal()

    def __init__(self, items: Sequence[Tuple[str, str]], exclusive: bool = False, label: str = "",
                 parent: Optional[QWidget] = None, wraps: bool = False) -> None:
        super().__init__(parent)
        self.exclusive = exclusive
        lay = FlowLayout(self, tall=True, between=4) if wraps else QHBoxLayout(self)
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
            self._fit_pill(b)
            b.installEventFilter(self)
            self.buttons[key] = b
            lay.addWidget(b)
        if isinstance(lay, QHBoxLayout):
            lay.addStretch(1)

    @staticmethod
    def _fit_pill(b: QPushButton) -> None:
        b.setMinimumWidth(b.fontMetrics().horizontalAdvance(b.text()) + 24)

    def eventFilter(self, obj, event) -> bool:
        """Left and Right move to the pill beside, Home and End to the first and last (the pills that can be
        chosen only); in a row of one choice the pill moved to is chosen, as radio buttons are."""
        if event.type() == QEvent.Type.FontChange and obj in self.buttons.values():      # (the text size changed)
            QTimer.singleShot(0, obj, lambda: self._fit_pill(obj))
        if event.type() == QEvent.Type.KeyPress and obj in self.buttons.values():
            keys = {Qt.Key.Key_Left: -1, Qt.Key.Key_Right: 1, Qt.Key.Key_Home: "first", Qt.Key.Key_End: "last"}
            step = keys.get(Qt.Key(event.key()))
            if step is not None and not event.modifiers() & ~Qt.KeyboardModifier.KeypadModifier:
                self.move_focus(obj, step)
                return True
        return super().eventFilter(obj, event)

    def move_focus(self, current, step) -> None:
        live = [(k, b) for k, b in self.buttons.items() if b.isEnabled() and b.isVisible()]
        if not live:
            return
        if step == "first":
            k, b = live[0]
        elif step == "last":
            k, b = live[-1]
        else:
            at = next((i for i, (_k, x) in enumerate(live) if x is current), 0)
            k, b = live[max(0, min(len(live) - 1, at + step))]
        b.setFocus(Qt.FocusReason.TabFocusReason)
        if self.exclusive and not b.isChecked():
            b.setChecked(True)
            self._clicked(k)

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


class GroupHeading(QLabel):
    """A small heading over a group of a card's ticks (Q-023, stage 12), shown while any of them is: each task
    shows only some of a card's ticks, and a heading over none would mislead. The page calls follow() after setting
    which rows show (no event filter on the rows: one ran while they were being destroyed, stage 13)."""

    def __init__(self, text: str, members: Sequence[QWidget], parent: Optional[QWidget] = None) -> None:
        super().__init__(text, parent)
        self.setProperty("role", "subhead")
        self.members = list(members)
        self.follow()

    def follow(self) -> None:
        self.setVisible(any(not m.isHidden() for m in self.members))


class MoreOptions(QWidget):
    """The choices a card's tasks rarely change, folded under one quiet button (UI-26 of the audit of 5.0.24). It
    opens by itself when one of them is not as built in, so nothing that changes an output is hidden; while folded it
    then says so. The page adds its rows to `lay`, and calls follow() after setting which rows show."""

    def __init__(self, changed: Callable[[], bool], parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.changed = changed
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(theme.GAP)
        self.button = QPushButton("More options")
        self.button.setCheckable(True)
        self.button.setAutoDefault(False)
        self.button.setProperty("role", "quiet")
        self.button.setToolTip("Show or hide the choices that are rarely changed.")
        outer.addWidget(self.button, 0, Qt.AlignmentFlag.AlignLeft)
        self.body = QWidget()
        self.lay = QVBoxLayout(self.body)
        self.lay.setContentsMargins(0, 0, 0, 0)
        self.lay.setSpacing(theme.GAP)
        self.body.hide()
        outer.addWidget(self.body)
        self.members: List[QWidget] = []
        self.button.toggled.connect(self._folded)

    def _folded(self, on: bool) -> None:
        self.body.setVisible(on)
        self._words()

    def _words(self) -> None:
        self.button.setText("Fewer options" if self.button.isChecked() else
                            "More options (some changed)" if self.changed() else "More options")

    def follow(self) -> None:
        """Shown while the task has any of its rows, and opened if one of them is not as built in."""
        self.setVisible(any(not m.isHidden() for m in self.members))
        if not self.isHidden() and self.changed():
            self.button.setChecked(True)
        self._words()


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
                if i == 0:                                              # (over the left-aligned names)
                    head.setTextAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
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
        got = QColorDialog.getColor(QColor("#" + self.value), self, "Choose the highlight colour")
        self.set(got.name().lstrip("#") if got.isValid() else self.value)


class TaskBox(QComboBox):
    """The task list, its tasks in groups (a group's heading cannot be chosen). A task is indented under its heading
    in the list only: the closed box shows it from its left edge. `tips` (mode -> words) are shown when the pointer
    rests on a task in the list."""

    def __init__(self, groups, parent: Optional[QWidget] = None, tips: Optional[dict] = None) -> None:
        super().__init__(parent)
        self.setAccessibleName("Task")
        model = QStandardItemModel(self)
        for group, tasks in groups:
            head = QStandardItem(group)
            head.setFlags(Qt.ItemFlag.NoItemFlags)
            model.appendRow(head)
            for mode, label in tasks:
                item = QStandardItem("    " + label)
                item.setData(mode, Qt.ItemDataRole.UserRole)
                if tips and mode in tips:
                    item.setToolTip(tips[mode])
                model.appendRow(item)
        self.setModel(model)
        self._bold_headings()

    def _bold_headings(self) -> None:
        """The groups' headings in bold at the box's own text size."""
        font = QFont(self.font())
        font.setBold(True)
        model = self.model()
        for row in range(model.rowCount()):
            if not model.flags(model.index(row, 0)) & Qt.ItemFlag.ItemIsEnabled:
                model.setData(model.index(row, 0), font, Qt.ItemDataRole.FontRole)

    def changeEvent(self, event) -> None:
        super().changeEvent(event)
        if event.type() == QEvent.Type.FontChange:
            self._bold_headings()

    def mode(self) -> str:
        return self.currentData(Qt.ItemDataRole.UserRole) or ""

    def shown_text(self) -> str:
        """The words the closed box shows (the task, without its indent in the list)."""
        return self.currentText().strip()

    def paintEvent(self, _event) -> None:
        painter = QStylePainter(self)
        opt = QStyleOptionComboBox()
        self.initStyleOption(opt)
        opt.currentText = self.shown_text()
        painter.drawComplexControl(QStyle.ComplexControl.CC_ComboBox, opt)
        painter.drawControl(QStyle.ControlElement.CE_ComboBoxLabel, opt)
        painter.end()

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
        self.setAccessibleName("Details")
        self.setPlaceholderText("What each run does is listed here.")
        self.setMaximumBlockCount(5000)

    def add(self, msg: str, tag: Optional[str] = None) -> None:
        if tag is None:
            head = msg.lstrip()
            tag = ("warn" if head.startswith(("Warning:", "WARNING")) else      # (older lines in capitals)
                   "error" if head.startswith(("Error:", "ERROR")) else None)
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

    def has(self, line: str) -> bool:
        """Whether the log already holds this line."""
        return line in self.toPlainText()


class RunBar(QWidget):
    """The action bar's row: the run button (the page's one primary button), Stop, the progress bar (shown only while
    a run goes: it follows Stop being usable), then whatever the page adds (its status line, the Open button).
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

    def eventFilter(self, obj, event) -> bool:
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
        set_tip(self.run, f"{text} (F5)")
        self._fit()

    def _fit(self) -> None:
        """The run button as wide as its words need (it never shrinks below them for a long status line)."""
        self.run.setMinimumWidth(self.run.fontMetrics().horizontalAdvance(self.run.text()) + 40)
        self.run.updateGeometry()

    def changeEvent(self, event) -> None:
        super().changeEvent(event)
        if event.type() in (QEvent.Type.FontChange, QEvent.Type.StyleChange) and hasattr(self, "stop"):
            self._fit()                              # (another text size: the words' width has changed)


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
        self.words.setAccessibleName("Loading")     # (its words, once it has some: set_progress)
        row.addWidget(self.bar)
        row.addWidget(self.words)
        self.hide()

    def set_brief(self, brief: bool) -> None:
        """The bar alone, its words in its tooltip (a small window has no room for them beside the status line)."""
        self.words.setHidden(brief)

    def show_step(self, words: str, done: Optional[float] = None) -> None:
        """`words`: what is being done; `done`: how much of it (0 to 1), or None while that is not known."""
        if done is None:
            self.bar.setRange(0, 0)
        else:
            self.bar.setRange(0, 1000)
            self.bar.setValue(round(min(max(done, 0.0), 1.0) * 1000))
        self.words.setText(words)
        self.words.setAccessibleName(words or "Loading")     # (5.0.75: a fixed name hid its words)
        self.bar.setToolTip(words)
        self.bar.setAccessibleDescription(words)
        self.show()

    def end(self) -> None:
        self.hide()


Action = Tuple[str, Callable[[], object]]         # a next-step button: its words and what it does
RESULT_STATES = ("ok", "warn", "error")


def finish_title(task: str) -> str:
    """The title of a run's result and its notification: '<task name> finished' (the same on every page)."""
    return f"{task.strip()} finished"


def open_actions(paths: Sequence[str], window=None) -> List[Action]:
    """Open and Open folder for a run's outputs (the first one's folder), for ResultBar.say's `actions`. Opened as
    Recent outputs opens them (the main window's open_outputs when `window` is given, else Windows' own)."""
    paths = [p for p in paths if p]
    if not paths:
        return []

    def go(targets: List[str]) -> None:
        if window is not None and hasattr(window, "open_outputs"):
            window.open_outputs(targets, force=True, remember=False)
            return
        from tpt_qt.winhost import open_path
        for t in targets[:6]:
            open_path(t)
    folder = os.path.dirname(paths[0]) if os.path.splitext(paths[0])[1] else paths[0]
    acts: List[Action] = [("Open", lambda: go(paths))] if os.path.splitext(paths[0])[1] else []
    return acts + [("Open folder", lambda: go([folder]))]


class ResultBar(QFrame):
    """What a run made, said on the page (in place of a message box): green when it finished, amber with warnings,
    red when it failed. Next-step buttons (Open, Open folder, Browse side by side...) go under the
    words. Closed with its button, or by the next run."""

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
        body = QVBoxLayout()
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(theme.GAP)
        self.text = QLabel(self)
        self.text.setWordWrap(True)
        self.text.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.text.setAccessibleName("Result")       # (its words, once it has some)
        self.actions_row = QWidget(self)
        self._actions = QHBoxLayout(self.actions_row)
        self._actions.setContentsMargins(0, 0, 0, 0)
        self._actions.setSpacing(theme.GAP)
        self._actions.addStretch(1)
        self.actions_row.hide()
        self.buttons: List[QPushButton] = []
        body.addWidget(self.text)
        body.addWidget(self.actions_row)
        close = QPushButton("Close", self)
        close.setProperty("role", "quiet")
        close.setAccessibleName("Close the result")
        close.clicked.connect(self.hide)
        lay.addWidget(self.mark, 0, Qt.AlignmentFlag.AlignTop)
        lay.addLayout(body, 1)
        lay.addWidget(close, 0, Qt.AlignmentFlag.AlignTop)
        self.state = ""
        self._said = ("", "")
        self.hide()

    def say(self, summary: str, details: str = "", warn: bool = False, *, state: str = "",
            actions: Sequence[Action] = ()) -> None:
        """Show what a run made: `state` 'ok', 'warn' or 'error' (else 'warn' with `warn`, 'ok' without), and the
        next-step buttons `actions` ((words, what it does) each)."""
        from tpt_qt import icons
        state = state if state in RESULT_STATES else ("warn" if warn else "ok")
        self.state = state
        self.setProperty("state", state)
        self.style().unpolish(self)
        self.style().polish(self)
        colours = theme.colours(theme.current_setting())
        self.mark.setPixmap(icons.icon(state, colours[state], 18).pixmap(18, 18))
        self.mark.setAccessibleName({"ok": "Finished", "warn": "Warning", "error": "Failed"}[state])
        self._said = (summary, details)
        self._show_words()
        self.setAccessibleDescription(f"{summary} {details}".strip())
        self.set_actions([*actions, *self._named_places(f"{summary}\n{details}", [words for words, _do in actions])])
        self.show()
        QTimer.singleShot(0, self, self._show_words)          # (at the width it is shown at)

    def _named_places(self, said: str, have: Sequence[str]) -> List[Action]:
        """A button for each place the words name: the Settings page ('... in Settings > Accounts and keys') and the
        error log ('The details are in the error log.')."""
        from rstools.run_texts import settings_page_in
        out: List[Action] = []
        page = settings_page_in(said)
        settings = _window_action(self, "open_settings") if page and "Open Settings..." not in have else None
        if settings is not None:
            out.append(("Open Settings...", lambda: settings(page)))
        log = _window_action(self, "open_error_log") if "error log" in said else None
        if log is not None:
            out.append(("Open error log...", log))
        return out

    def _show_words(self) -> None:
        """The words said, a word wider than the bar (a long path with no spaces, which cannot wrap) cut short in
        its middle with '…'; the tooltip then has it whole."""
        from html import escape
        summary, details = self._said
        room = max(self.text.width(), 200) - 8
        metrics = self.text.fontMetrics()

        def fitted(text: str) -> str:
            lines = [" ".join(metrics.elidedText(w, Qt.TextElideMode.ElideMiddle, room) for w in line.split(" "))
                     for line in text.split("\n")]
            return "\n".join(lines)
        head, body = fitted(summary), fitted(details)
        shown = f"<b>{escape(head)}</b>" + ("<br>" + escape(body).replace("\n", "<br>") if body else "")
        if self.text.text() != shown:
            self.text.setText(shown)
            self.text.setAccessibleName(" ".join(x for x in (summary, details) if x) or "Result")
        cut = (head, body) != (summary, details)
        self.text.setToolTip(f"<span>{escape(summary)}<br>{escape(details)}</span>" if cut else "")

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        if self._said[0]:
            QTimer.singleShot(0, self, self._show_words)      # (once the label has its new width)

    def fail(self, summary: str, details: str = "", actions: Sequence[Action] = ()) -> None:
        """A run that failed, said on the page in red (in place of a message box)."""
        self.say(summary, details, state="error", actions=actions)

    def set_actions(self, actions: Sequence[Action]) -> None:
        for b in self.buttons:
            self._actions.removeWidget(b)
            b.hide()                                  # (gone at once, not when Qt frees it)
            b.deleteLater()
        self.buttons = []
        for i, (text, do) in enumerate(actions):
            b = QPushButton(text, self.actions_row)
            b.setAccessibleName(text)
            b.setAutoDefault(False)
            b.clicked.connect(lambda _c=False, d=do: d())
            self._actions.insertWidget(i, b)
            self.buttons.append(b)
        self.actions_row.setVisible(bool(self.buttons))


class StatusLine(QLabel):
    """An action bar's status: one line that never makes the window wider. A line too long for the bar is cut short
    with '...', and then the whole line is its tooltip."""

    def __init__(self, text: str = "", parent: Optional[QWidget] = None) -> None:
        super().__init__(text, parent)
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.setMinimumWidth(0)
        self._tip()

    def setText(self, text: str) -> None:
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

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._tip()

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        align = Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter
        self.style().drawItemText(painter, self.contentsRect(), int(align.value), self.palette(), self.isEnabled(),
                                  self.shown(), self.foregroundRole())
        painter.end()


NOTHING_MADE = "Nothing has been made yet. Run the task first."
WHEN_DONE = "Open outputs when finished"


class OpenButton(QToolButton):
    """Open, one split button on every tool's action bar. A click opens what the last run made (its output, else its
    folder); the arrow's menu has Open output, Open report (where the page makes one), Open folder and the tick
    'Open outputs when finished' (opts.open_when_done, the one setting Settings > General also shows). The button
    stays usable before a run, so the tick can be reached; its items are greyed until something is made.
    A page tells it what the run made with set_files()."""

    def __init__(self, window, parent: Optional[QWidget] = None, report: bool = False) -> None:
        super().__init__(parent)
        from PySide6.QtGui import QAction
        from PySide6.QtWidgets import QMenu
        self.window_ = window
        self.has_report = report
        self.outputs: List[str] = []
        self.report = ""
        self.folder = ""
        self.setObjectName("openButton")                # (high contrast gives it an edge: tpt_qt.theme)
        self.setText("Open")
        self.setAccessibleName("Open the last run's files")
        self.setPopupMode(QToolButton.ToolButtonPopupMode.MenuButtonPopup)
        self.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.setAutoRaise(False)
        self.menu_ = QMenu(self)
        self.menu_.setToolTipsVisible(True)
        self.setMenu(self.menu_)
        self.when_done = QAction(WHEN_DONE, self)
        self.when_done.setCheckable(True)
        self.when_done.setToolTip("Open the output as soon as a run finishes (also in Settings > General).")
        self.when_done.setChecked(bool(getattr(window.opts, "open_when_done", False)))
        self.when_done.triggered.connect(lambda on: window.set_option("open_when_done", bool(on)))
        changed = getattr(window, "option_changed", None)
        if changed is not None:                          # (every page's item, and Settings' tick, show the one setting)
            changed.connect(self._follow)
        self.menu_.aboutToShow.connect(self.fill)
        self.clicked.connect(self.open_main)
        self.fill()

    # ---------------------------------------------------------------------------------------------- what it opens
    def set_files(self, outputs: Sequence[str] = (), report: str = "", folder: str = "") -> None:
        """What the last run made: its output files (the first opens on a click), its report, and the folder they
        are in (the first output's folder when not given). Nothing given: the items are greyed."""
        self.outputs = [p for p in (outputs if not isinstance(outputs, str) else [outputs]) if p]
        self.report = report or ""
        first = self.outputs[0] if self.outputs else self.report
        self.folder = folder or (os.path.dirname(first) if first and os.path.splitext(first)[1] else first)
        self.fill()

    def clear_files(self) -> None:
        self.set_files()

    def entries(self) -> List[Tuple[str, bool, Callable[[], object]]]:
        """(words, usable, what it does) for each item above the tick, in the menu's order."""
        rows: List[Tuple[str, bool, Callable[[], object]]] = []
        many = len(self.outputs) > 1
        rows.append(("Open outputs" if many else "Open output", bool(self.outputs), lambda: self._open(self.outputs)))
        if self.has_report or self.report:
            rows.append(("Open report", bool(self.report), lambda: self._open([self.report])))
        rows.append(("Open folder", bool(self.folder), lambda: self._open([self.folder])))
        watch = getattr(self.window_, "exchange_watch", None)
        if watch is not None and watch.ready():          # (the file exchange, once set up: rstools/exchange.py)
            rows.append(("Send to my other PC", bool(self.outputs or self.report),     # (a run with a report only)
                         lambda: watch.send(self.outputs + ([self.report] if self.report else []))))
        return rows

    def fill(self) -> None:
        """The menu, made again each time it opens (so it shows what the last run made)."""
        self.menu_.clear()
        for words, usable, do in self.entries():
            act = self.menu_.addAction(words)
            act.setEnabled(usable)
            act.triggered.connect(lambda _c=False, d=do: d())
        self.menu_.addSeparator()
        self.menu_.addAction(self.when_done)
        self._tip()

    def usable(self) -> bool:
        return any(usable for _w, usable, _d in self.entries())

    def open_main(self) -> None:
        """A click on the button itself: the first item that can be used (the output, else the folder)."""
        for _words, usable, do in self.entries():
            if usable:
                do()
                return

    def _open(self, targets: Sequence[str]) -> None:
        targets = [t for t in targets if t]
        if not targets:
            return
        if hasattr(self.window_, "open_outputs"):
            self.window_.open_outputs(list(targets), force=True, remember=False)
            return
        from tpt_qt.winhost import open_path
        for t in targets[:6]:
            open_path(t)

    def _tip(self) -> None:
        if self.usable():
            first = next(w for w, usable, _d in self.entries() if usable)
            tip = f"{first} (Ctrl+O). The arrow has more choices."
        else:
            tip = NOTHING_MADE
        self.setToolTip(tip)
        self.setAccessibleDescription(tip)

    def _follow(self, key: str) -> None:
        if key == "open_when_done" and alive(self):
            self.when_done.setChecked(bool(self.window_.opts.open_when_done))


class ActionBar(QFrame):
    """The foot of a tool's page: the run bar (with the page's status line and the Open button on it), above it what
    the last run made (the result bar) and the run's details (the log), shown with Details or by itself when a warning
    or error is logged. `open_button` is the page's OpenButton, when one is passed in `buttons`."""

    def __init__(self, run_bar: RunBar, status: QLabel, log: Optional["LogView"] = None,
                 buttons: Sequence[QWidget] = (), parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setObjectName("actionBar")
        self.run_bar, self.status, self.log = run_bar, status, log
        self.open_button: Optional[OpenButton] = next((b for b in buttons if isinstance(b, OpenButton)), None)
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
        self.details_button.setToolTip("Show or hide what each run did (Ctrl+D).")
        self.details_button.toggled.connect(self.details.setVisible)
        if log is not None:
            run_bar.add(self.details_button)
        else:
            self.details_button.hide()
        lay.addWidget(run_bar)
        run_bar.row.addStretch(0)                    # (takes the row's spare width while the status is under it)
        self.buttons = list(buttons)
        self.more = QWidget(self)          # where the status and the page's buttons go when the run bar is too narrow
        more = QHBoxLayout(self.more)
        more.setContentsMargins(0, 0, 0, 0)
        more.setSpacing(theme.GAP)
        self.more.hide()
        lay.addWidget(self.more)
        self.paint_icons(self.palette().color(QPalette.ColorRole.ButtonText).name())

    def paint_icons(self, ink: str) -> None:
        """Icons on Stop and the Open button, in the theme's text colour (again after a change of theme)."""
        from tpt_qt import icons
        self.run_bar.set_ink(ink)
        if self.open_button is not None:
            self.open_button.setIcon(icons.icon("open", ink, 16, 4))

    def event(self, event) -> bool:
        done = super().event(event)
        if event.type() in (QEvent.Type.Resize, QEvent.Type.LayoutRequest) and hasattr(self, "more"):
            self._arrange()
        return done

    def _arrange(self) -> None:
        """The status line and the page's own buttons on the run bar, or in a row under it where the bar has not the
        width for them and the progress bar: a small window cut the status to its first word or two (UXW-22), and with
        Extra large text the run button's words. Counted with the progress bar and the ready words whatever is shown,
        so nothing moves when a run starts or its status changes."""
        row, more = self.run_bar.row, self.more.layout()
        assert isinstance(more, QHBoxLayout)
        shown = [w for w in (self.run_bar.run, self.run_bar.stop, *self.buttons, self.details_button)
                 if not w.isHidden()]
        need = sum(max(w.sizeHint().width(), w.minimumWidth()) + row.spacing() for w in shown)
        need += self.run_bar.bar.minimumWidth() + row.spacing()
        need += self.status.fontMetrics().horizontalAdvance(run_texts.READY)
        under = need > self.width() - 2 * theme.PAGE_PAD
        if under == (not self.more.isHidden()):
            return
        at = row.count() - 1                                   # (before the row's own stretch)
        for i, w in enumerate((self.status, *self.buttons, self.details_button)):
            hidden = w.isHidden()
            if under:
                row.removeWidget(w)
                more.addWidget(w, 1 if w is self.status else 0)
            else:
                more.removeWidget(w)
                row.insertWidget(at + i, w, 1 if w is self.status else 0)
            w.setHidden(hidden)
        self.more.setHidden(not under)

    def show_details(self, on: bool) -> None:
        self.details_button.setChecked(on)


SUBTITLE_MOST = 760                 # px: a page's subtitle wraps at this width, never across the whole page
TASK_MOST = 520                     # px: the task list's widest


def page_header(title: str, subtitle: str, task: Optional[QWidget] = None, parent: Optional[QWidget] = None
                ) -> QWidget:
    """A tool page's header: its name, one line on what it is for, and its task list (when it has tasks; Alt+T
    goes to it)."""
    head = QWidget(parent)
    head.setObjectName("pageHeader")
    lay = QVBoxLayout(head)
    lay.setContentsMargins(theme.PAGE_PAD, theme.PAGE_PAD - 4, theme.PAGE_PAD, theme.GAP)
    lay.setSpacing(2)
    name = QLabel(title, head)
    name.setProperty("role", "title")
    name.setAccessibleName(title)
    lay.addWidget(name)
    about = CappedLabel(subtitle, head)
    about.setProperty("role", "subtitle")
    about.setWordWrap(True)
    about.setMaximumWidth(SUBTITLE_MOST)
    about.setAccessibleName(subtitle)
    lay.addWidget(about)
    if task is not None:
        row = QHBoxLayout()
        row.setContentsMargins(0, theme.GAP, 0, 0)
        label = QLabel(form_label_text("&Task"), head)
        label.setAccessibleName("Task")
        label.setBuddy(task)
        row.addWidget(label)
        row.addWidget(task, 1)
        row.addStretch(0)
        task.setMaximumWidth(TASK_MOST)
        lay.addLayout(row)
    return head


def card_layout(layout: QLayout) -> QLayout:
    """A card's layout with the look's spacing: CARD_PAD in from the card's edges (the card's own edge band is
    tpt_qt.theme.CARD_EDGE of it) and GAP between rows."""
    side = theme.CARD_PAD - theme.CARD_EDGE
    layout.setContentsMargins(side, theme.GAP - 2, side, side)
    layout.setSpacing(theme.GAP)
    if isinstance(layout, QGridLayout):
        layout.setHorizontalSpacing(theme.GAP + 4)
    return layout


def card(title: str, layout: str = "") -> QGroupBox:
    """One of a page's cards (styled by tpt_qt.theme), named for screen readers by its title. `layout` 'v', 'h' or
    'grid' gives it that layout with the look's spacing (card_layout), kept as `card.lay`; '' leaves it to the page."""
    box = QGroupBox(title)
    box.setAccessibleName(title)
    makers = {"v": QVBoxLayout, "h": QHBoxLayout, "grid": QGridLayout}
    if layout in makers:
        box.lay = card_layout(makers[layout](box))                                    # type: ignore[attr-defined]
    return box


def ask_save(parent: Optional[QWidget], text: str, title: str = "Train Planning Tools") -> str:
    """What to do with unsaved changes: 'save', 'discard' or 'cancel', on the same three buttons everywhere."""
    B = QMessageBox.StandardButton
    got = QMessageBox.question(parent, title, text, B.Save | B.Discard | B.Cancel, B.Save)
    return "save" if got == B.Save else "discard" if got == B.Discard else "cancel"


def sure(parent: Optional[QWidget], text: str, title: str = "Train Planning Tools") -> bool:
    """A yes or no question before something is deleted, replaced, put back or forgotten: Enter means No."""
    yes, no = QMessageBox.StandardButton.Yes, QMessageBox.StandardButton.No
    return QMessageBox.question(parent, title, text, yes | no, no) == yes


class CappedLabel(QLabel):
    """A word-wrapped label with a maximum width that is tall enough for its lines: its layout asks its height for
    the whole row, wider than it is drawn, and the last line was cut off."""

    def heightForWidth(self, width: int) -> int:
        return super().heightForWidth(min(width, self.maximumWidth()))


class Note(CappedLabel):
    """A note whose name for screen readers is always its text (changed as its text is). An empty note takes no
    room: it is hidden until it has something to say (a note the page hides or shows itself stays as the page set
    it)."""

    _auto_hidden = False
    _own = False
    _page_set = False                        # the page showed or hid it itself: left as the page set it

    def setText(self, text: str) -> None:
        super().setText(text)
        self.setAccessibleName(text or "Note")
        if self._page_set:
            return
        if not text and not self.isHidden():
            self._auto_hide(True)
        elif text and self._auto_hidden:
            self._auto_hide(False)

    def _auto_hide(self, on: bool) -> None:
        self._own = True
        try:
            self.setVisible(not on)
        finally:
            self._own = False
        self._auto_hidden = on

    def setVisible(self, visible: bool) -> None:
        if not self._own:
            self._auto_hidden = False
            if visible != bool(self.text()):         # (hidden with words, or shown empty: the page's own choice from
                self._page_set = True                # now on; a layout showing a note with words is not one)
        super().setVisible(visible)


def note(text: str = "", warn: bool = False) -> QLabel:
    """A short note under a control, in the theme's muted colour (its warning colour with warn); hidden while it
    is empty (Note)."""
    label = Note(text)
    label.setWordWrap(True)
    label.setAccessibleName(text or "Note")
    set_warn(label, warn)
    if not text:
        label._auto_hide(True)
    return label


def subheading(text: str) -> QLabel:
    """A heading inside a card ('Order of each train's day variants'): semibold, no colon (role 'subhead')."""
    label = QLabel(text.rstrip(": "))
    label.setProperty("role", "subhead")
    label.setAccessibleName(label.text())
    return label


# ------------------------------------------------------------------------------------------------ form labels
# The rule (UI overhaul): a label beside a box or choice ends with a colon ('Attune XML:'); headings, card titles,
# sub-headings, buttons and tick boxes never do. An optional box says so in its label ('VPT (optional):'), never in
# its placeholder, which says what to do ('Drop a file here'). Alt letters: S, A, R and H are the menus' and T the
# task list's, so a page never uses them (RESERVED_LETTERS; mnemonic_clashes finds any clash).
OPTIONAL = " (optional)"
LABEL_MOST = 260                    # px: a form's label column is never wider; a longer label wraps
RESERVED_LETTERS = {"S": "the Settings menu", "A": "the Saved settings menu", "R": "the Recent outputs menu",
                    "H": "the Help menu", "T": "the task list"}


def plain_label(text: str) -> str:
    """A label as a screen reader names its box: no Alt-letter '&' and no colon ('&Original CWN:' -> 'Original
    CWN')."""
    return text.replace("&&", "\0").replace("&", "").replace("\0", "&").strip().rstrip(":").strip()


def form_label_text(text: str, optional: bool = False) -> str:
    """A form label as shown: one colon at its end, and '(optional)' before it for an optional box."""
    words = text.strip().rstrip(":").rstrip()
    if optional and not words.lower().endswith(OPTIONAL.strip()):
        words += OPTIONAL
    return words + ":"


class FormLabel(QLabel):
    """A form's label: its text kept to the label rule (form_label_text), and its form's label column made as wide
    as the widest label on the page whenever its words or font change."""

    def __init__(self, text: str, column: Optional["LabelColumn"] = None, optional: bool = False,
                 parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.column, self.optional = column, optional
        self.setText(text)

    def setText(self, text: str) -> None:
        super().setText(form_label_text(text, self.optional) if text else "")
        if self.column is not None:
            self.column.refit()

    def changeEvent(self, event) -> None:
        super().changeEvent(event)
        if event.type() == QEvent.Type.FontChange and self.column is not None:
            theme.once_restyled(self.column, self.column.refit)


QWIDGETSIZE_MAX = (1 << 24) - 1    # Qt's 'no maximum' width


LABEL_LEAST = 130            # px: a form's label column never narrower than this in a small window (its labels wrap)


class LabelColumn:
    """The label column every form on a page shares: as wide as the widest label any of its forms holds (whichever
    task shows it, so switching task never moves a box), never wider than `most` (a longer label wraps, and is tall
    enough for its lines). With `shown_on`, a page, only the labels it shows count."""

    def __init__(self, most: int = LABEL_MOST, shown_on: Optional[QWidget] = None) -> None:
        self.most, self.shown_on = most, shown_on
        self.grids: List[QGridLayout] = []
        self.labels: List[QLabel] = []
        self.width = 0

    def add(self, grid: QGridLayout, label: Optional[QLabel] = None) -> None:
        if grid not in self.grids:
            self.grids.append(grid)
        if label is not None and label not in self.labels:
            self.labels.append(label)
        self.refit()

    def refit(self) -> None:
        live = [lab for lab in self.labels if alive(lab)]
        self.labels = live
        wide = 0
        for lab in live:
            need = lab.fontMetrics().horizontalAdvance(plain_label(lab.text()) + ":") + 2
            lab.setWordWrap(need > self.most)
            # (held to the column: a wrapped label asks for more than it, and the card's boxes then started further in)
            lab.setMaximumWidth(self.most if need > self.most else QWIDGETSIZE_MAX)
            lab.setMinimumHeight(lab.heightForWidth(self.most) if need > self.most else 0)
            if self.shown_on is None or lab.isVisibleTo(self.shown_on):
                wide = max(wide, min(need, self.most))
        self.width = wide
        for grid in self.grids:
            grid.setColumnMinimumWidth(0, wide)

    def fit(self, most: int, room: int, boxes: int) -> None:
        """The column as wide as `most` where the page has `room` for it beside `boxes` px of boxes, else narrower
        with its longer labels wrapped (a small window with large text)."""
        wide = max((min(lab.fontMetrics().horizontalAdvance(plain_label(lab.text()) + ":") + 2, most)
                    for lab in self.labels if alive(lab)), default=0)
        now = most if wide + boxes <= room else max(LABEL_LEAST, room - boxes)
        if now != self.most:
            self.most = now
            self.refit()


def wrap_ticks(ticks: Iterable[QAbstractButton], room: int) -> None:
    """Tick boxes and choices with more words than fit in `room` px over two lines or more, the others on one (Qt
    wraps no tick box itself)."""
    for tick in ticks:
        text = tick.text()
        whole = text.replace("\n", " ")
        fm = tick.fontMetrics()
        beside = tick.sizeHint().width() - max(fm.horizontalAdvance(line) for line in text.split("\n"))
        lines = [""]
        for word in whole.split(" "):
            longer = f"{lines[-1]} {word}".strip()
            if lines[-1] and fm.horizontalAdvance(longer) + beside > room:
                lines.append(word)
            else:
                lines[-1] = longer
        if "\n".join(lines) != text:
            tick.setText("\n".join(lines))
            tick.setAccessibleName(whole)


class Form:
    """A card's rows, label beside box: one grid (label, box, a trailing button), its label column shared with the
    page's other forms (LabelColumn), so every box on the page starts on one line. Made on a card (QGroupBox or any
    widget without a layout yet) or on a grid the page has (`grid`)."""

    def __init__(self, holder: Optional[QWidget] = None, column: Optional[LabelColumn] = None,
                 grid: Optional[QGridLayout] = None) -> None:
        if grid is None:
            grid = QGridLayout(holder) if holder is not None else QGridLayout()
            card_layout(grid)
        self.grid = grid
        self.column = column if column is not None else LabelColumn()
        grid.setColumnStretch(1, 1)
        self.column.add(grid)
        self.rows: Dict[str, Tuple[QLabel, QWidget, Optional[QWidget]]] = {}
        self._next = grid.rowCount() if grid.count() else 0

    def _row(self) -> int:
        r = self._next
        self._next += 1
        return r

    def add_row(self, label: str, field: QWidget, trailing: Optional[QWidget] = None, optional: bool = False,
                key: str = "", tip: str = "") -> FormLabel:
        """A row: the label (the colon and '(optional)' added), the box, and a button after it (kept at its own
        width, on the left of its column). The box gets the label's name for screen readers when it has none;
        Alt and the label's '&' letter go to the box. `key` names the row (else the label without its colon)."""
        lab = FormLabel(label, self.column, optional)
        name = plain_label(label)
        if isinstance(field, FileBox):
            lab.setBuddy(field.edit)
            field.set_label(name)
        else:
            lab.setBuddy(field)
            if not field.accessibleName():
                field.setAccessibleName(name)
        if tip:
            lab.setToolTip(tip)
            field.setToolTip(field.toolTip() or tip)
        r = self._row()
        # (as wide as its column: held to its own idea of a width, a wrapped label lost its last line)
        self.grid.addWidget(lab, r, 0, Qt.AlignmentFlag.AlignVCenter)
        if field.maximumWidth() < QWIDGETSIZE_MAX:          # (a narrow box sits at the start of its column)
            self.grid.addWidget(field, r, 1, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        else:
            self.grid.addWidget(field, r, 1)
        if trailing is not None:
            trailing.setSizePolicy(QSizePolicy.Policy.Fixed, trailing.sizePolicy().verticalPolicy())
            self.grid.addWidget(trailing, r, 2, Qt.AlignmentFlag.AlignLeft)
        self.rows[key or name] = (lab, field, trailing)
        self.column.add(self.grid, lab)
        return lab

    def add_full(self, widget: QWidget, under_label: bool = False) -> QWidget:
        """A widget across the form (or, `under_label` False and a note, under the boxes only: add_note)."""
        r = self._row()
        self.grid.addWidget(widget, r, 0 if not under_label else 1, 1, 3 if not under_label else 2)
        return widget

    def add_note(self, text: str = "", warn: bool = False) -> QLabel:
        """A note under the boxes (in line with them, not the labels); hidden while empty."""
        label = note(text, warn)
        r = self._row()
        self.grid.addWidget(label, r, 1, 1, 2)
        return label

    def set_row_visible(self, key: str, on: bool) -> None:
        for w in self.rows[key]:
            if w is not None:
                w.setVisible(on)

    def label(self, key: str) -> QLabel:
        return self.rows[key][0]


# ------------------------------------------------------------------------------------------------ small helpers
ACCOUNTS_PAGE = "Accounts and keys"     # Settings' page for the Network Rail account and the Marketplace keys


def share_other_files(window, paths: Sequence[str]) -> None:
    """The list of other operators' files every tool shares (opts.other_files) made `paths`, unless it is already:
    through the window's set_option, so it is saved and every page showing it follows (option_changed). Blanks
    and a file named twice (the same path, any capitals) are left out, on every page alike. The app's sample files
    are never shared: they are in one task's box to try it, and the planner's own list stays."""
    import os
    from rstools.samplefill import any_sample
    if any_sample(list(paths)):
        return
    kept: Dict[str, str] = {}
    for path in (p.strip() for p in paths):
        if path:
            kept.setdefault(os.path.normcase(path), path)
    paths = list(kept.values())
    if paths == list(window.opts.other_files or []):
        return
    setter = getattr(window, "set_option", None)
    if callable(setter):
        setter("other_files", paths)
    else:
        window.opts.other_files = paths


def _window_action(widget: QWidget, name: str) -> Optional[Callable]:
    """The main window's method `name` (open_settings, open_error_log), from anywhere in it; None outside it."""
    up: Optional[QWidget] = widget
    while up is not None:
        for owner in (up, getattr(up, "window_", None)):
            found = getattr(owner, name, None)
            if callable(found) and not isinstance(owner, QDialog):
                return found
        up = up.parentWidget()
    return None


def open_settings_at(widget: QWidget, page: str) -> bool:
    """Settings opened at `page` from anywhere in the window (the main window's open_settings); False when the
    widget is not in it."""
    opener = _window_action(widget, "open_settings")
    if opener is None:
        return False
    opener(page)
    return True


def settings_link(text: str, page: str, window=None, parent: Optional[QWidget] = None) -> QPushButton:
    """A quiet button for words that name a Settings page ('Rule sets...', 'Add key...'): it opens Settings at
    `page` (`window`: the main window, else the one the button is in)."""
    button = QPushButton(text, parent)
    button.setProperty("role", "quiet")
    button.setAccessibleName(plain_label(text))
    button.setToolTip(f"Open Settings > {page}.")
    button.setAutoDefault(False)

    def go() -> None:
        if window is not None and hasattr(window, "open_settings"):
            window.open_settings(page)
        else:
            open_settings_at(button, page)
    button.clicked.connect(go)
    return button


class WebLink(QLabel):
    """A web address as a link, its address in the tooltip. Every link in the window follows one rule: in the link
    colour, underlined only while it is pointed to; in high contrast always underlined, as the quiet buttons are."""

    def __init__(self, text: str, url: str, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.words, self.url = text, url
        self.setToolTip(url)
        self.setAccessibleName(text)
        self.setOpenExternalLinks(True)
        self.setTextInteractionFlags(Qt.TextInteractionFlag.TextBrowserInteraction)
        self._underline(False)

    def _underline(self, on: bool) -> None:
        on = on or theme.current(theme.current_setting()) == "contrast"
        look = "underline" if on else "none"
        self.setText(f'<a href="{self.url}" style="text-decoration: {look}">{self.words}</a>')

    def enterEvent(self, event) -> None:
        super().enterEvent(event)
        self._underline(True)

    def leaveEvent(self, event) -> None:
        super().leaveEvent(event)
        self._underline(False)

    def changeEvent(self, event) -> None:
        super().changeEvent(event)
        if event.type() == QEvent.Type.StyleChange and hasattr(self, "url"):      # (another theme)
            self._underline(self.underMouse())


def set_enabled(widget: QWidget, on: bool, why: str = "") -> None:
    """Grey a control, saying why in its tooltip (and to a screen reader); usable again, its own tooltip is back."""
    if widget.property("tpt_tip") is None:
        widget.setProperty("tpt_tip", widget.toolTip())
    widget.setEnabled(on)
    own = str(widget.property("tpt_tip") or "")
    widget.setToolTip(own if on or not why else why)
    widget.setAccessibleDescription("" if on else why)


def set_tip(widget: QWidget, text: str) -> None:
    """A control's own tooltip changed, also while it is greyed: the words saying why stay until it can be used, and
    then these are its tooltip (never the one it had before it was first greyed)."""
    greyed = widget.property("tpt_tip") is not None and not widget.isEnabled() \
        and widget.toolTip() != widget.property("tpt_tip")
    if widget.property("tpt_tip") is not None:
        widget.setProperty("tpt_tip", text)
    if not greyed:
        widget.setToolTip(text)


def search_box(placeholder: str, name: str, parent: Optional[QWidget] = None) -> QLineEdit:
    """A search box: the search icon at its start, its clear button at the end, wide enough to read."""
    from tpt_qt import icons
    box = QLineEdit(parent)
    box.setPlaceholderText(placeholder)
    box.setAccessibleName(name)
    box.setClearButtonEnabled(True)
    box.setMinimumWidth(260)
    box.setMaximumWidth(400)
    ink = theme.colours(theme.current_setting()).get("muted", "#606060")
    box.addAction(icons.icon("search", ink, 14), QLineEdit.ActionPosition.LeadingPosition)
    for b in box.findChildren(QToolButton):          # (the icon and the clear button are buttons inside the box)
        act = b.defaultAction()
        clear = act is not None and act.objectName() == "_q_qlineeditclearaction"
        b.setAccessibleName("Clear the search" if clear else name)
    return box


def scrolled(lay: QVBoxLayout, spacing: int = theme.GAP) -> QVBoxLayout:
    """A part of a small window that scrolls when the window is shorter than it: its layout, in a scroll area with
    no edge added to `lay` (fit_window then gives the window its size)."""
    area = QScrollArea()
    area.setObjectName("settingsScroll")
    area.setWidgetResizable(True)
    area.setFrameShape(QScrollArea.Shape.NoFrame)
    area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
    inner = QWidget()
    inner.setObjectName("settingsBody")
    body = QVBoxLayout(inner)
    body.setContentsMargins(0, 0, theme.GAP, 0)          # (room for the scroll bar)
    body.setSpacing(spacing)
    area.setWidget(inner)
    lay.addWidget(area, 1)
    return body


def fit_window(dialog: QDialog, width: int = 0, height: int = 0) -> None:
    """A small window at the size its contents want (or `width` and `height`), a scrolled part shown whole, but
    never larger than the screen: a tall one put its buttons off the foot of a laptop's."""
    dialog.ensurePolished()
    want = dialog.sizeHint()
    w, h = width or want.width(), height or want.height()
    for area in dialog.findChildren(QScrollArea, "settingsScroll"):
        inner = area.widget()
        if inner is not None:
            inner.ensurePolished()
            least = inner.minimumSizeHint().width() + 24          # (never scrolled sideways)
            area.setMinimumWidth(least)
            w = max(w, least + 2 * theme.PAGE_PAD)
            if not height:
                h += max(0, inner.sizeHint().height() - area.sizeHint().height())
    screen = dialog.screen()
    if screen is not None:
        room = screen.availableGeometry()
        w, h = min(w, room.width() - 40), min(h, room.height() - 60)
    dialog.resize(w, h)


def dialog_layout(dialog: QDialog) -> QVBoxLayout:
    """A dialog's layout with the look's margins (PAGE_PAD) and spacing (GAP)."""
    lay = QVBoxLayout(dialog)
    lay.setContentsMargins(theme.PAGE_PAD, theme.PAGE_PAD, theme.PAGE_PAD, theme.PAGE_PAD)
    lay.setSpacing(theme.GAP)
    return lay


def dialog_buttons(dialog: QDialog, ok: str = "OK", cancel: str = "Cancel",
                   on_ok: Optional[Callable[[], object]] = None) -> QDialogButtonBox:
    """A dialog's buttons as Windows orders them: the main one (`ok`, the dialog's one primary button, pressed by
    Enter) then Cancel ('' leaves it out). `on_ok` in place of accept()."""
    # in the dialog before its button is made the default: else that default is not the dialog's, and Enter pressed
    # whichever button the dialog was given first
    box = QDialogButtonBox(dialog)
    main = box.addButton(ok, QDialogButtonBox.ButtonRole.AcceptRole)
    main.setProperty("role", "primary")
    main.setDefault(True)
    main.clicked.connect(on_ok if on_ok is not None else dialog.accept)
    if cancel:
        other = box.addButton(cancel, QDialogButtonBox.ButtonRole.RejectRole)
        other.clicked.connect(dialog.reject)
    box.main = main                                                                    # type: ignore[attr-defined]
    return box


def enter_runs(run: Callable[[], object], *boxes: QWidget) -> None:
    """Enter in these boxes (file boxes, name boxes, an editable list's text) runs the page's task, as F5 does;
    Enter that picks a recent file from a box's list only picks it."""
    for box in boxes:
        if isinstance(box, FileBox):
            box.submitted.connect(lambda: run())
            continue
        edit = box.lineEdit() if isinstance(box, QComboBox) else box
        if isinstance(edit, QLineEdit):
            edit.returnPressed.connect(lambda: run())


def mnemonics(root: QWidget) -> Dict[str, List[str]]:
    """The Alt letters set on the labels and buttons inside `root` (letter -> their words), for finding clashes."""
    import re
    found: Dict[str, List[str]] = {}
    for w in root.findChildren(QWidget):
        if isinstance(w, (QLabel, QAbstractButton)):
            m = re.search(r"&([^&\s])", w.text().replace("&&", ""))
            if m:
                found.setdefault(m.group(1).upper(), []).append(plain_label(w.text()))
    return found


def mnemonic_clashes(root: QWidget, reserved: Optional[Dict[str, str]] = None) -> List[str]:
    """Alt letters used twice inside `root`, or used for a reserved one (the menus' and the task list's)."""
    out = []
    for letter, words in mnemonics(root).items():
        taken = [w for w in words if w != "Task"]
        if len(words) > 1:
            out.append(f"Alt+{letter}: {', '.join(words)}")
        elif taken and letter in (RESERVED_LETTERS if reserved is None else reserved):
            out.append(f"Alt+{letter}: {taken[0]} (kept for {(reserved or RESERVED_LETTERS)[letter]})")
    return out


# ------------------------------------------------------------------------------------------------ tables
NUMBER_LIKE = r"^\s*[-+]?[\d,]*\.?\d+\s*$"


class _RightAligned(QStyledItemDelegate):
    """A number column's cells on the right, so the digits line up."""

    def initStyleOption(self, option, index) -> None:
        super().initStyleOption(option, index)
        option.displayAlignment = Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter


def number_columns(view: QTableView, rows: int = 200) -> List[int]:
    """The columns whose filled cells (of the first `rows`) are all numbers."""
    import re
    model = view.model()
    if model is None:
        return []
    out = []
    for c in range(model.columnCount()):
        seen = [str(model.index(r, c).data() or "") for r in range(min(rows, model.rowCount()))]
        filled = [v for v in seen if v.strip()]
        if filled and all(re.match(NUMBER_LIKE, v) for v in filled):
            out.append(c)
    return out


def _numbers_right(view: QTableView, columns: Sequence[int]) -> None:
    """These columns' cells and headings on the right."""
    for i in columns:
        if not isinstance(view.itemDelegateForColumn(i), _RightAligned):
            view.setItemDelegateForColumn(i, _RightAligned(view))
        view.model().setHeaderData(i, Qt.Orientation.Horizontal,
                                   Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
                                   Qt.ItemDataRole.TextAlignmentRole)


class WrappedHeader(QHeaderView):
    """A table's headings over as many lines as wrap() was last given, each split where it comes out narrowest (Qt
    keeps a heading on one line)."""
    ROUND = 14                          # px: beside a heading's words, both sides together

    def __init__(self, view: QTableView) -> None:
        super().__init__(Qt.Orientation.Horizontal, view)
        self.setSectionsClickable(True)
        self.setHighlightSections(True)
        self.setDefaultAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        self.texts: Dict[int, str] = {}

    def _heading(self, i: int) -> str:
        return str(self.model().headerData(i, Qt.Orientation.Horizontal) or "")

    def wrap(self, lines: int) -> List[int]:
        """The headings over at most `lines` lines; the width each then needs."""
        self.texts = {i: self._split(i, lines) for i in range(self.count())}
        return [self.sectionSizeFromContents(i).width() for i in range(self.count())]

    def _split(self, i: int, lines: int) -> str:
        fm = self.fontMetrics()
        parts = [self._heading(i)]
        while len(parts) < lines:
            longest = max(range(len(parts)), key=lambda k: fm.horizontalAdvance(parts[k]))
            words = parts[longest].split(" ")
            if len(words) == 1:
                break
            cut = min(range(1, len(words)), key=lambda k: max(fm.horizontalAdvance(" ".join(words[:k])),
                                                              fm.horizontalAdvance(" ".join(words[k:]))))
            parts[longest:longest + 1] = [" ".join(words[:cut]), " ".join(words[cut:])]
        return "\n".join(parts)

    def settle(self, widths: Sequence[int]) -> None:
        """Each heading on as few lines as its column's own width allows."""
        across = self.fontMetrics().horizontalAdvance
        for i, width in enumerate(widths):
            for lines in range(1, self.texts[i].count("\n") + 1):
                shorter = self._split(i, lines)
                if max(across(part) for part in shorter.split("\n")) + self.ROUND <= width:
                    self.texts[i] = shorter
                    break

    def sectionSizeFromContents(self, logicalIndex: int) -> QSize:
        """The heading's lines and a little room round them (Windows' style adds 40 px, for a sort arrow it draws over
        the words, not beside them)."""
        fm = self.fontMetrics()
        lines = self.texts.get(logicalIndex, self._heading(logicalIndex)).split("\n")
        return QSize(max(fm.horizontalAdvance(line) for line in lines) + self.ROUND,
                     super().sectionSizeFromContents(logicalIndex).height() + (len(lines) - 1) * fm.lineSpacing())

    def initStyleOptionForIndex(self, option, logicalIndex: int) -> None:
        super().initStyleOptionForIndex(option, logicalIndex)
        if "\n" in self.texts.get(logicalIndex, ""):
            option.text = self.texts[logicalIndex]


class _WholeText(QStyledItemDelegate):
    """A cell cut short shows its whole text in a tooltip."""

    def helpEvent(self, event, view, option, index) -> bool:
        text = str(index.data() or "")
        if event.type() == QEvent.Type.ToolTip and text \
                and self.sizeHint(option, index).width() > view.visualRect(index).width():
            QToolTip.showText(event.globalPos(), text, view)
            return True
        return super().helpEvent(event, view, option, index)


class FittedColumns(QObject):
    """A list's columns fitted to its page, so all of them show where they can: each as wide as what it holds, its
    heading over two or three lines when that is what it takes; when the page is still too narrow, the columns of
    long text share the room left and show the rest in a tooltip. Fitted again as the page changes size, until a
    column is dragged by hand."""
    SHORT = 100                         # px: a column of longer text than this may be cut to it

    def __init__(self, view: QTableView) -> None:
        super().__init__(view)
        self.view, self.header = view, WrappedHeader(view)
        view.setHorizontalHeader(self.header)
        view.setItemDelegate(_WholeText(view))
        view.setWordWrap(False)
        self.by_hand, self._fitting = False, False
        self.header.sectionResized.connect(self._dragged)
        view.viewport().installEventFilter(self)

    def _dragged(self, _i: int, _old: int, _new: int) -> None:
        if not self._fitting:
            self.by_hand = True

    def eventFilter(self, obj, event) -> bool:
        if event.type() == QEvent.Type.Resize and not self._fitting \
                and event.size().width() != event.oldSize().width():
            self.fit()
        return False

    def fit(self, numbers: Optional[Sequence[int]] = None) -> None:
        model = self.view.model()
        if model is None or not model.columnCount():
            return
        self._fitting = True
        try:
            _numbers_right(self.view, number_columns(self.view) if numbers is None else numbers)
            if not self.by_hand:
                self._fit(model.columnCount())
        finally:
            self._fitting = False

    def _fit(self, count: int) -> None:
        room = self.view.viewport().width()
        holds = [self.view.sizeHintForColumn(i) + 12 for i in range(count)]
        short = [min(w, self.SHORT) for w in holds]
        wide: List[int] = []
        for cells, lines in ((holds, 1), (holds, 2), (holds, 3), (short, 2), (short, 3)):
            wide = [max(*pair, 50) for pair in zip(self.header.wrap(lines), cells)]
            if sum(wide) <= room:
                break
        full = [max(pair) for pair in zip(wide, holds)]
        spare = room - sum(wide)
        while spare > 0 and any(w < f for w, f in zip(wide, full)):       # (the narrowest cut column first)
            i = min((i for i in range(count) if wide[i] < full[i]), key=lambda i: wide[i])
            wide[i] += 1
            spare -= 1
        wide[-1] += max(0, spare)
        self.header.settle(wide)
        for i, w in enumerate(wide):
            self.header.resizeSection(i, w)
        self.header.updateGeometry()
        self.view.updateGeometries()


def fit_table(view: QTableView, numbers: Optional[Sequence[int]] = None, least: Sequence[int] = (),
              most: int = 320, stretch_last: bool = True) -> None:
    """A table's columns fitted to what they hold: headings on the left like the cells under them, never cut short;
    each column as wide as its widest text and 12 px (Qt measures a little short), within `least` (per column) and
    `most`; number columns (`numbers`, else those whose cells are all numbers) on the right. The last column takes
    the space left (`stretch_last`)."""
    header = view.horizontalHeader()
    header.setDefaultAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
    model = view.model()
    if model is None:
        return
    nums = list(number_columns(view) if numbers is None else numbers)
    view.resizeColumnsToContents()
    _numbers_right(view, nums)
    full: Dict[int, int] = {}                            # each column's whole width
    for i in range(model.columnCount()):
        head = header.sectionSizeFromContents(i).width() + 12
        low = least[i] if i < len(least) else 60
        full[i] = max(view.columnWidth(i) + 12, head, low)
        view.setColumnWidth(i, min(full[i], max(most, head)))
    header.setStretchLastSection(stretch_last)
    if not stretch_last or not full:
        return

    def widen() -> None:
        """The columns cut short take the room the last one has no use for."""
        last = model.columnCount() - 1
        if last not in full:                             # (another set of columns since: fitted on its own)
            return
        spare = view.viewport().width() - sum(view.columnWidth(c) for c in range(last)) - full[last]
        for c in range(last):
            more = min(full[c] - view.columnWidth(c), spare)
            if more > 0:
                view.setColumnWidth(c, view.columnWidth(c) + more)
                spare -= more
    if view.isVisible():
        widen()
    else:
        QTimer.singleShot(0, view, widen)                # (its width is known once it is shown)


# ------------------------------------------------------------------------------------------------ output and days
def default_folder_name(root: str) -> str:
    """The default output folder's name as a page's folder box shows it: 'Downloads' while Settings > General's
    'Save outputs to' is blank, else that folder's own name."""
    root = (root or "").strip().strip('"').rstrip("\\/")
    return os.path.basename(root) or root or "Downloads"


def default_folder_tip(root: str) -> str:
    root = (root or "").strip().strip('"')
    where = root or "Downloads"
    return (f"Left blank, outputs are saved in {where} (the output folder in Settings > General). Choose a folder "
            "here to save this tool's outputs somewhere else.")


class OutputCard(QGroupBox):
    """The Output card every tool shows the same way: Save to folder (a file box with the recent folders), the
    output's name (its hint, the name made when it is left blank, in the box) and, when the task offers more than
    one, Save as. `folder`, `name` and `formats` are the boxes; `note` a note under them."""

    def __init__(self, title: str = "Output", recent: Callable[[], List[str]] = lambda: [],
                 formats: Sequence[Tuple[str, str]] = (), column: Optional[LabelColumn] = None,
                 folder_hint: str = "Downloads", parent: Optional[QWidget] = None, window=None) -> None:
        super().__init__(title, parent)
        self.setAccessibleName(title)
        self.form = Form(self, column)
        self.folder = FileBox("Save to folder", recent, open_folder("Choose the output folder"))
        self.folder.edit.setPlaceholderText(folder_hint)
        self.form.add_row("Save to folder", self.folder, key="folder")
        self.default_folder = ""
        self.name = QLineEdit()
        self.name.setAccessibleName("Output name")
        self.form.add_row("Output name", self.name, optional=True, key="name")
        self.name_note = self.form.add_note()        # (the name used when the one typed cannot be: UXS-19)
        self.name_note.setMinimumWidth(1)            # (a long name of one word must not widen the page)
        self.name.textChanged.connect(self._say_name)
        self.formats: Optional[Pills] = None
        if formats:
            self.formats = Pills(formats, exclusive=True, label="Save as")
            self.form.add_row("Save as", self.formats, key="formats")
        self.note = self.form.add_note()
        if window is not None:
            self.follow_default(window)

    def set_default_folder(self, root: str) -> None:
        """The folder used when this card's own is left blank (Settings > General's 'Save outputs to', `root`; blank
        is Downloads): its name is the box's placeholder, and the tooltip says where it is."""
        self.default_folder = (root or "").strip()
        self.folder.edit.setPlaceholderText(default_folder_name(self.default_folder))
        self.folder.edit.setToolTip(default_folder_tip(self.default_folder))

    def follow_default(self, window) -> None:
        """Show the default folder now, and again whenever Settings > General changes it."""
        self.set_default_folder(getattr(window.opts, "output_root", ""))
        changed = getattr(window, "option_changed", None)
        if changed is not None:
            def follow(key: str) -> None:
                if key == "output_root" and alive(self):
                    self.set_default_folder(window.opts.output_root)
            changed.connect(follow)

    def save_folder(self) -> str:
        """Where the run saves: this card's folder, else the default ('' for Downloads, as fsutil.output_folder
        reads it)."""
        return self.folder_text() or self.default_folder

    def _say_name(self, text: str) -> None:
        from rstools.naming import name_change
        changed = name_change(text)
        self.name_note.setText(f"Will be saved as {changed}" if changed else "")

    def name_used(self) -> None:
        """A run saved with the typed name: the box is emptied so the name lasts one run (the hint shows again)."""
        self.name.clear()

    def set_hint(self, hint: str) -> None:
        """The name made when the box is left blank, with its parts in square brackets."""
        self.name.setPlaceholderText(hint)
        self.name.setToolTip(f"Left blank, the output is named {hint}." if hint else "")

    def folder_text(self) -> str:
        return self.folder.text()


class DayPicker(QWidget):
    """The days of the week as pills, with All, Weekdays, Weekend and None to pick them quickly, and a note under
    them (hidden while empty). Days are '0' (Monday) to '6'. `toggled` is sent whenever the days chosen change."""

    toggled = Signal()

    def __init__(self, label: str = "Day", quick: bool = True, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        from rstools.days import DAY_LABELS
        from rstools.run_texts import DAY_PICKS
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(4)
        self.days = Pills([(str(i), d) for i, d in enumerate(DAY_LABELS)], label=label)
        self.days.toggled.connect(self.toggled)
        lay.addWidget(self.days)
        self.picks: List[QPushButton] = []
        if quick:
            row = QHBoxLayout()
            row.setContentsMargins(0, 0, 0, 0)
            row.setSpacing(2)
            for text, test in DAY_PICKS:
                pick = QPushButton(text, self)
                pick.setProperty("role", "quiet")
                pick.setAccessibleName(f"Days: {text}")
                pick.setAutoDefault(False)
                pick.clicked.connect(lambda _c=False, t=test: self.pick(t))
                self.picks.append(pick)
                row.addWidget(pick)
            row.addStretch(1)
            lay.addLayout(row)
        self.note = note()
        lay.addWidget(self.note)

    def pick(self, test: Callable[[int], bool]) -> None:
        """Choose the usable days `test` passes (All, Weekdays...)."""
        for k, b in self.days.buttons.items():
            if b.isEnabled():
                b.setChecked(test(int(k)))
        self.toggled.emit()

    def offer_picks(self, on: bool) -> None:
        """All, Weekdays, Weekend and None shown only while there are days to pick: greyed under greyed days they took
        a line the note needs, and made a page a little too tall for its window (5.0.86)."""
        for pick in self.picks:
            pick.setVisible(on)

    def chosen(self) -> List[str]:
        return self.days.chosen()

    def set_chosen(self, keys) -> None:
        self.days.set_chosen([str(k) for k in keys])

    def set_enabled_keys(self, keys) -> None:
        self.days.set_enabled_keys([str(k) for k in keys])


def set_warn(label: QLabel, warn: bool) -> None:
    """A note shown as a warning, or back to a plain note (its colour follows the theme)."""
    label.setProperty("role", "warn" if warn else "note")
    label.style().unpolish(label)
    label.style().polish(label)


class SteadyScroll(QScrollArea):
    """A page that scrolls down, its cards' right edge in one place whether or not the scroll bar shows: the bar
    stands in the page's own right margin (`edge` px; `inside`: the contents' layout). Each page's cards ended where
    its bar left them, up to 24 px apart."""

    def __init__(self, parent: Optional[QWidget] = None, edge: int = theme.PAGE_PAD) -> None:
        super().__init__(parent)
        self.edge = edge
        self.inside: Optional[QLayout] = None
        self.setWidgetResizable(True)
        self.setFrameShape(QScrollArea.Shape.NoFrame)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        if self.inside is not None:
            now = self.inside.contentsMargins()
            right = max(0, self.edge - (self.width() - self.viewport().width()))
            if now.right() != right:
                self.inside.setContentsMargins(now.left(), now.top(), right, now.bottom())


class TwoColumns(SteadyScroll):
    """A tool page's cards in two columns: side by side when both fit its width, else the right one under the left
    (the page then scrolls down, never sideways). Looked at again on a resize and whenever a column's contents change
    size (the task, the theme, the text size). `left` and `right` are the columns' layouts. `turned` says the
    columns now stand the other way; a page that then moves a card to the other column names it in `moves`, so its
    width counts on the left whichever column it is in (else the move itself could turn them back)."""
    turned = Signal()

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.moves: Optional[QWidget] = None
        self.setObjectName("pageScroll")
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)          # (Tab goes to the first box, not to the page round it)
        self.body = body = QWidget()
        body.setObjectName("pageBody")
        self.setWidget(body)
        self.cols = self.inside = QBoxLayout(QBoxLayout.Direction.LeftToRight, body)
        self.cols.setContentsMargins(theme.PAGE_PAD, theme.GAP, theme.PAGE_PAD, theme.CARD_GAP)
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

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self.reflow()

    def eventFilter(self, obj, event) -> bool:
        if event.type() in (QEvent.Type.LayoutRequest, QEvent.Type.Resize) and obj in (self.left_col, self.right_col):
            QTimer.singleShot(0, self, self.reflow)      # (tied to the page: dropped if it closes first)
        return False

    def reflow(self) -> None:
        left = self.left_col.minimumSizeHint().width()
        if self.moves is not None:
            left = max(left, self.moves.minimumSizeHint().width())
        need = (left + self.right_col.minimumSizeHint().width()
                + self.cols.spacing() + self.cols.contentsMargins().left() + self.cols.contentsMargins().right())
        side = self.viewport().width() >= need
        want = QBoxLayout.Direction.LeftToRight if side else QBoxLayout.Direction.TopToBottom
        if self.cols.direction() != want:
            self.cols.setDirection(want)
            self.turned.emit()
        # (the height the wrapped notes and rows need at each column's own width: Qt counts them as if they were wider,
        # and in a low window squeezed the boxes and cut the notes rather than scroll)
        high = [max(col.minimumSizeHint().height(), col.heightForWidth(col.width()))
                for col in (self.left_col, self.right_col) if not col.isHidden()]
        margins = self.cols.contentsMargins()
        self.body.setMinimumHeight(margins.top() + margins.bottom() + (
            max(high, default=0) if side else sum(high) + self.cols.spacing() * max(0, len(high) - 1)))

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

    def lessThan(self, left, right) -> bool:
        from rstools.naming import natural_key
        a, b = str(left.data() or ""), str(right.data() or "")
        return natural_key(a) < natural_key(b) if natural_key(a) != natural_key(b) else a.lower() < b.lower()


class NaturalItem(QTableWidgetItem):
    """A table cell sorted as NaturalSortProxy sorts (numbers as numbers)."""

    def __lt__(self, other) -> bool:
        from rstools.naming import natural_key
        return natural_key(self.text()) < natural_key(other.text())


def count_suffix(spin, unit: str) -> None:
    """A spin box's unit after its number, in the singular at 1 (*1 day*, *2 days*)."""
    def show(value: int) -> None:
        spin.setSuffix(f" {unit}" if value == 1 else f" {unit}s")
    spin.valueChanged.connect(show)
    show(spin.value())
