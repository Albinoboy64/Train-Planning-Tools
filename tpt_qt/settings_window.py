"""Settings: the pages down the left, the chosen page on the right. General (theme, text size, notices, recent files,
Imported files), Updates, File limits and the settings lists (fleet data, depots, stabling locations, corridors, track
map names), each list in a table that draws only the rows in view. The lists, their checks and files are the
backend's (rstools.list_pages, rstools.table_rows, rstools.limits_edit), as in the Tk window."""
from __future__ import annotations

import os
from typing import Callable, Dict, List, Optional

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QAbstractItemView, QButtonGroup, QCheckBox, QDialog, QFormLayout, QHBoxLayout,
                               QLabel, QLineEdit, QListWidget, QMessageBox, QPushButton, QRadioButton,
                               QStackedWidget, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget)

from tpt_qt import APP_TITLE

TITLE = f"{APP_TITLE} - Settings"
PAGES = ("General", "Updates", "File limits", "Fleet data", "Depots", "Stabling locations", "Corridors",
         "Track map names")


def _note(text: str) -> QLabel:
    label = QLabel(text)
    label.setWordWrap(True)
    label.setMaximumWidth(620)
    return label


class GeneralPage(QWidget):
    def __init__(self, window) -> None:
        super().__init__()
        from rstools.palette import MODES, TEXT_SIZES
        self.window_ = window
        lay = QVBoxLayout(self)
        form = QFormLayout()
        self.theme_group, self.size_group = QButtonGroup(self), QButtonGroup(self)
        for group, items, current, setting in ((self.theme_group, [(k, v) for k, v in MODES.items()],
                                                window.opts.theme, "theme"),
                                               (self.size_group, [(k, v[0]) for k, v in TEXT_SIZES.items()],
                                                window.opts.text_size, "text_size")):
            row = QHBoxLayout()
            for key, label in items:
                b = QRadioButton(label)
                b.setChecked(key == current)
                b.toggled.connect(lambda on, k=key, s=setting: on and window.do(s, k))
                group.addButton(b)
                row.addWidget(b)
            row.addStretch(1)
            form.addRow("Theme:" if setting == "theme" else "Text size:", row)
        lay.addLayout(form)
        self.ticks: Dict[str, QCheckBox] = {}
        for key, text in (("open_when_done", "Open the output when a run finishes"),
                          ("notify_done", "Notify me when a run finishes in the background"),
                          ("recent_full_path", "Show full paths in recent files"),
                          ("keep_imported", "Keep a copy of each file brought in (Imported files), so remembered "
                                            "files still open after the original is moved")):
            tick = QCheckBox(text)
            tick.setChecked(bool(getattr(window.opts, key)))
            tick.toggled.connect(lambda on, k=key: window.set_option(k, bool(on)))
            self.ticks[key] = tick
            lay.addWidget(tick)
        clear = QPushButton("Clear remembered inputs...")
        clear.clicked.connect(lambda: window.do("clear_remembered"))
        lay.addSpacing(10)
        lay.addWidget(clear, 0, Qt.AlignmentFlag.AlignLeft)
        lay.addWidget(_note("Empties the files, folders, names, stations and locations filled in from earlier runs. "
                            "Colours, options and saved settings are kept."))
        lay.addWidget(_note("Start menu and desktop shortcuts are made from Train Planning Tools itself."))
        lay.addStretch(1)


class UpdatesPage(QWidget):
    def __init__(self, window) -> None:
        super().__init__()
        lay = QVBoxLayout(self)
        lay.addWidget(_note("This preview does not update itself: each new preview is a separate download from the "
                            "branch build. Train Planning Tools checks for its own updates as before."))
        lay.addStretch(1)


class LimitsPage(QWidget):
    def __init__(self, window) -> None:
        super().__init__()
        from rstools import limits
        from rstools.limits_edit import COMMON_LIMITS, _is_mb, _limit_label, _show
        self.dirty = False
        lay = QVBoxLayout(self)
        lay.addWidget(_note("The largest files the app reads. A file over a limit is refused with a message saying "
                            "which limit to raise."))
        form = QFormLayout()
        self.boxes: Dict[str, QLineEdit] = {}
        now = limits.current()
        for name in COMMON_LIMITS:
            box = QLineEdit(_show(now[name], _is_mb(name)))
            box.setAccessibleName(_limit_label(name))
            box.setMaximumWidth(120)
            box.textEdited.connect(lambda _t: setattr(self, "dirty", True))
            self.boxes[name] = box
            form.addRow(_limit_label(name) + (" (MB):" if _is_mb(name) else ":"), box)
        lay.addLayout(form)
        bar = QHBoxLayout()
        reset, save = QPushButton("Back to built-in"), QPushButton("Save")
        save.setDefault(True)
        reset.clicked.connect(self.reset)
        save.clicked.connect(self.save)
        bar.addWidget(reset)
        bar.addWidget(save)
        bar.addStretch(1)
        lay.addLayout(bar)
        self.status = QLabel("")
        lay.addWidget(self.status)
        lay.addStretch(1)

    def save(self) -> bool:
        from rstools import limits
        from rstools.limits_edit import _limit_label, parse_limit, save_limits
        values = dict(limits.current())
        for name, box in self.boxes.items():
            got = parse_limit(name, box.text())
            if got is None:
                QMessageBox.warning(self, TITLE, f"{_limit_label(name)}: '{box.text()}' is not a positive number.")
                return False
            values[name] = got
        if not save_limits(values):
            QMessageBox.warning(self, TITLE, "The settings folder could not be written to.")
            return False
        limits.reload()
        self.dirty = False
        self.status.setText("Saved. The new limits are used from the next file read.")
        return True

    def reset(self) -> None:
        from rstools import limits
        from rstools.limits_edit import _is_mb, _show
        for name, box in self.boxes.items():
            box.setText(_show(limits.DEFAULTS[name], _is_mb(name)))
        self.dirty = True
        self.status.setText("Back to the built-in limits - press Save to keep them.")


class ListPage(QWidget):
    """One settings list in a table: Add row, Remove, Back to built-in, Open in Excel and Save (the built-in file is
    never written)."""

    def __init__(self, window, name: str) -> None:
        super().__init__()
        from rstools import list_pages
        self.window_, self.name = window, name
        self.spec = list_pages.page(name)
        self.path = self.spec.user_copy()
        self.columns = list_pages.columns(self.path, self.spec.default, self.spec.numbers, self.spec.widths)
        self.dirty = False
        lay = QVBoxLayout(self)
        lay.addWidget(_note(self.spec.text))
        self.table = QTableWidget(0, len(self.columns))
        self.table.setAccessibleName(name)
        self.table.setHorizontalHeaderLabels([c.name for c in self.columns])
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setAlternatingRowColors(True)
        for i, c in enumerate(self.columns):
            self.table.setColumnWidth(i, c.width)
        self.table.itemChanged.connect(lambda _i: setattr(self, "dirty", True))
        lay.addWidget(self.table, 1)
        bar = QHBoxLayout()
        for text, slot in (("Add row", self.add_row), ("Remove rows", self.remove_rows),
                           ("Back to built-in", self.reset), ("Open in Excel", self.open_file)):
            b = QPushButton(text)
            b.clicked.connect(slot)
            bar.addWidget(b)
        bar.addStretch(1)
        save = QPushButton("Save")
        save.setDefault(True)
        save.clicked.connect(self.save)
        bar.addWidget(save)
        lay.addLayout(bar)
        self.status = QLabel("")
        lay.addWidget(self.status)
        self.load(self._read(self.path))

    @staticmethod
    def _read(path: str) -> List[Dict[str, str]]:
        from rstools.table_rows import read_csv
        try:
            return read_csv(path)
        except OSError:
            return []

    def load(self, rows: List[Dict[str, str]]) -> None:
        self.table.blockSignals(True)
        self.table.setRowCount(len(rows))
        for r, row in enumerate(rows):
            for c, col in enumerate(self.columns):
                self.table.setItem(r, c, QTableWidgetItem(row.get(col.name, "")))
        self.table.blockSignals(False)
        self.dirty = False

    def rows(self) -> List[Dict[str, str]]:
        out = []
        for r in range(self.table.rowCount()):
            row = {}
            for c, col in enumerate(self.columns):
                item = self.table.item(r, c)
                row[col.name] = item.text() if item else ""
            if any(v.strip() for v in row.values()):
                out.append(row)
        return out

    def add_row(self) -> None:
        self.table.insertRow(self.table.rowCount())
        self.table.scrollToBottom()
        self.dirty = True

    def remove_rows(self) -> None:
        for r in sorted({i.row() for i in self.table.selectedIndexes()}, reverse=True):
            self.table.removeRow(r)
            self.dirty = True

    def reset(self) -> None:
        self.load(self._read(self.spec.default))
        self.dirty = True
        self.status.setText("Back to the built-in list - press Save to keep it.")

    def open_file(self) -> None:
        self.window_.open_outputs([self.path], force=True)

    def save(self) -> bool:
        from rstools.table_rows import problems, write_csv
        rows = self.rows()
        found = problems(self.columns, rows)
        if found:
            QMessageBox.warning(self, TITLE, "\n".join(found[:8]))
            return False
        if os.path.abspath(self.path) == os.path.abspath(self.spec.default) or \
                not write_csv(self.path, self.columns, rows):
            QMessageBox.warning(self, TITLE, f"{self.name} could not be saved. Close the file if it is open in Excel "
                                             "and try again.")
            return False
        self.dirty = False
        self.status.setText(f"Saved: {self.path}")
        return True


class SettingsWindow(QDialog):
    def __init__(self, window) -> None:
        super().__init__(window)
        self.window_ = window
        self.setWindowTitle(TITLE)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        lay = QHBoxLayout(self)
        self.nav = QListWidget()
        self.nav.setAccessibleName("Settings pages")
        self.nav.addItems(list(PAGES))
        self.nav.setMaximumWidth(200)
        self.stack = QStackedWidget()
        lay.addWidget(self.nav)
        lay.addWidget(self.stack, 1)
        self.pages: Dict[str, QWidget] = {}
        self.nav.currentTextChanged.connect(self.show_page)
        self.resize(940, 600)

    def _make(self, page: str) -> QWidget:
        maker: Dict[str, Callable[[], QWidget]] = {"General": lambda: GeneralPage(self.window_),
                                                    "Updates": lambda: UpdatesPage(self.window_),
                                                    "File limits": lambda: LimitsPage(self.window_)}
        return maker.get(page, lambda: ListPage(self.window_, page))()

    def show_page(self, page: str) -> None:
        if page not in PAGES:
            page = "General"
        if page not in self.pages:
            self.pages[page] = self._make(page)
            self.stack.addWidget(self.pages[page])
        self.stack.setCurrentWidget(self.pages[page])
        items = self.nav.findItems(page, Qt.MatchFlag.MatchExactly)
        if items and self.nav.currentItem() is not items[0]:
            self.nav.setCurrentItem(items[0])

    def unsaved(self) -> List[str]:
        return [name for name, p in self.pages.items() if getattr(p, "dirty", False)]

    def closeEvent(self, event) -> None:    # noqa: N802
        left = self.unsaved()
        if left:
            answer = QMessageBox.question(self, TITLE, f"Save the changes to {', '.join(left)}?",
                                          QMessageBox.StandardButton.Save | QMessageBox.StandardButton.Discard
                                          | QMessageBox.StandardButton.Cancel)
            if answer == QMessageBox.StandardButton.Cancel:
                event.ignore()
                return
            if answer == QMessageBox.StandardButton.Save:
                for name in left:
                    page = self.pages[name]
                    if not page.save():                          # type: ignore[attr-defined]
                        event.ignore()
                        return
        super().closeEvent(event)


def open_settings(window, page: str = "General") -> SettingsWindow:
    win: Optional[SettingsWindow] = getattr(window, "settings_win", None)
    if not isinstance(win, SettingsWindow) or not win.isVisible():
        win = SettingsWindow(window)
        window.settings_win = win
        win.show()
    win.show_page(page)
    win.raise_()
    win.activateWindow()
    return win
