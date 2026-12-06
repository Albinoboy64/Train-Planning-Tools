"""The Qt window's own controls, each one Qt widget where the Tk window drew several: a file box (recent files,
drops, Browse), a row of pills, a grid of ticks, the highlight colour, the task list, the run log and the run bar.
Files chosen with Browse or dropped on a box are kept in Imported files (rstools.imported), as in the Tk window."""
from __future__ import annotations

import os
from typing import Callable, Dict, List, Optional, Sequence, Tuple

from PySide6.QtCore import QEvent, QStringListModel, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QStandardItem, QStandardItemModel, QTextCharFormat
from PySide6.QtWidgets import (QAbstractItemView, QBoxLayout, QColorDialog, QComboBox, QCompleter, QFileDialog,
                               QHBoxLayout, QHeaderView, QLabel, QLineEdit, QMessageBox, QPlainTextEdit, QProgressBar,
                               QPushButton, QScrollArea, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget)


def keep(paths: Sequence[str]) -> None:
    """Files brought in are copied into Imported files in the background (rstools.imported), as the Tk window does."""
    try:
        from rstools.imported import keep as keep_files
        keep_files([p for p in paths if p])
    except Exception:                        # noqa: BLE001 - never stops the file being used
        pass


class FileBox(QWidget):
    """A file box: a text box that offers the recent files of its kind as one types (by name, or by full path), a
    Browse... button, and files dropped on it replace what it holds (dropped elsewhere, the page routes them).
    `choose()` returns the path(s) Browse picks ('' or [] when cancelled)."""

    changed = Signal(str)
    dropped = Signal(list)

    def __init__(self, label: str, recent: Callable[[], List[str]], choose: Callable[[QWidget], object],
                 parent: Optional[QWidget] = None, multi: bool = False) -> None:
        super().__init__(parent)
        self.recent, self.choose, self.multi = recent, choose, multi
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self.edit = QLineEdit(self)
        self.edit.setAccessibleName(label.rstrip(":"))
        self.edit.setPlaceholderText("Drop a file here")
        self.edit.textChanged.connect(self.changed)
        self.browse = QPushButton("Browse...", self)
        self.browse.setAccessibleName(f"Browse for {label.rstrip(':').lower()}")
        self.browse.clicked.connect(self._browse)
        lay.addWidget(self.edit, 1)
        lay.addWidget(self.browse)
        self.model = QStringListModel(self)
        completer = QCompleter(self.model, self)
        completer.setCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        completer.setFilterMode(Qt.MatchFlag.MatchContains)
        self.edit.setCompleter(completer)
        self.edit.installEventFilter(self)
        self.setAcceptDrops(True)

    def eventFilter(self, obj, event) -> bool:    # noqa: N802
        if obj is self.edit and event.type() == event.Type.FocusIn:
            self.model.setStringList(self.recent())
        return False

    def text(self) -> str:
        return self.edit.text()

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


def open_files(title: str, filters: str, start: str = "") -> Callable[[QWidget], str]:
    return lambda parent: QFileDialog.getOpenFileName(parent, title, start, filters)[0]


def open_many(title: str, filters: str, start: str = "") -> Callable[[QWidget], List[str]]:
    return lambda parent: QFileDialog.getOpenFileNames(parent, title, start, filters)[0]


def open_folder(title: str, start: str = "") -> Callable[[QWidget], str]:
    return lambda parent: QFileDialog.getExistingDirectory(parent, title, start)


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
    whole row, on a heading the whole column (as the Tk window's CheckGrid). Cells listed in fixed_off are greyed."""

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
    """The run's log: warnings in the theme's warning colour, errors in its error colour."""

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
        cursor = self.textCursor()
        cursor.movePosition(cursor.MoveOperation.End)
        cursor.insertText(msg + "\n", fmt)
        self.setTextCursor(cursor)
        self.ensureCursorVisible()


class RunBar(QWidget):
    """The run button, the progress bar and Stop on one row; the status line is the page's own label."""

    def __init__(self, run_text: str, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self.run = QPushButton(run_text, self)
        self.run.setDefault(True)
        self.run.setAccessibleName(run_text)
        self.bar = QProgressBar(self)
        self.bar.setRange(0, 1000)
        self.bar.setTextVisible(False)
        self.bar.setAccessibleName("Progress")
        self.stop = QPushButton("Stop", self)
        self.stop.setToolTip("Stop the run (Esc). Nothing is saved from a stopped run.")
        self.stop.setEnabled(False)
        lay.addWidget(self.run)
        lay.addWidget(self.bar, 1)
        lay.addWidget(self.stop)

    def set_run_text(self, text: str) -> None:
        self.run.setText(text)
        self.run.setAccessibleName(text)


class TwoColumns(QScrollArea):
    """A tool page's two columns: side by side when both fit its width, else the right one under the left (the page
    then scrolls down, never sideways). Looked at again on a resize and whenever a column's contents change size (the
    task, the theme, the text size). `left` and `right` are the columns' layouts."""

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setWidgetResizable(True)
        self.setFrameShape(QScrollArea.Shape.NoFrame)
        body = QWidget()
        self.setWidget(body)
        self.cols = QBoxLayout(QBoxLayout.Direction.LeftToRight, body)
        self.left_col, self.right_col = QWidget(), QWidget()
        self.left, self.right = QVBoxLayout(self.left_col), QVBoxLayout(self.right_col)
        for col in (self.left, self.right):
            col.setContentsMargins(0, 0, 0, 0)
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
