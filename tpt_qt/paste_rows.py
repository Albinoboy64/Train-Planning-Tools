"""Rows copied in Excel pasted into a Settings list (its five list pages and Berthing locations): Ctrl+V, the Paste
rows button and the table's right-click menu, and Undo paste until something else is changed. What goes where is
rstools.table_rows.paste's; a cell being edited keeps its own Ctrl+V, plain text into the cell."""
from __future__ import annotations

from typing import Any, List, Optional, Tuple

from PySide6.QtCore import QAbstractItemModel, QObject, Qt
from PySide6.QtGui import QGuiApplication, QKeySequence, QShortcut
from PySide6.QtWidgets import QAbstractItemView, QHBoxLayout, QLabel, QMenu, QMessageBox, QPushButton, QSizePolicy

PASTE, UNDO = "Paste rows", "Undo paste"
PASTE_TIP = ("Add rows copied in Excel (Ctrl+V) below the row selected, or at the end of the list. Copy the "
             "headings too and each column goes in its own place; without them the columns go in order from the cell "
             "selected.")
UNDO_TIP = "Take out what was just pasted (Ctrl+Z)."
UNDONE = "The paste was undone."


class PasteRows(QObject):
    """`page` is a list page: its table, status, dirty and search, rows(blank=True), load(rows), headings(), place()
    (the row selected, None for none, and the column) and show_rows(first, count). `model`: the list's own model
    (not a filter over it); `menu`: the page's row buttons, for the right-click menu."""

    def __init__(self, page: Any, title: str, model: QAbstractItemModel) -> None:
        super().__init__(page)
        self.page, self.title = page, title
        self._before: Optional[Tuple[list, bool]] = None         # the rows before the paste, and whether changed then
        self.menu: List[QPushButton] = []
        self.undo_button = QPushButton(UNDO)
        self.undo_button.setToolTip(UNDO_TIP)
        self.undo_button.clicked.connect(self.undo)
        self.undo_button.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        self.undo_button.hide()
        table = page.table
        for key, slot in ((QKeySequence.StandardKey.Paste, self.paste), (QKeySequence.StandardKey.Undo, self.undo)):
            shortcut = QShortcut(QKeySequence(key), table)
            shortcut.setContext(Qt.ShortcutContext.WidgetShortcut)       # (not while a cell is being edited)
            shortcut.activated.connect(slot)
        table.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        table.customContextMenuRequested.connect(self._menu_at)
        for changed in (model.dataChanged, model.rowsInserted, model.rowsRemoved):
            changed.connect(self.forget)

    def status_row(self, status: QLabel) -> QHBoxLayout:
        """The page's status line, with Undo paste before it while there is a paste to undo."""
        row = QHBoxLayout()
        row.addWidget(self.undo_button)
        row.addWidget(status, 1)
        return row

    def forget(self, *_args: Any) -> None:
        """Something else was changed, or the list saved or read again: the paste can no longer be undone."""
        self._before = None
        self.undo_button.hide()

    def paste(self) -> None:
        from rstools import table_rows
        page = self.page
        if page.table.state() == QAbstractItemView.State.EditingState:     # (a cell left half edited is kept first)
            page.table.setFocus()
        before, was_dirty = page.rows(blank=True), page.dirty
        row, column = page.place()
        try:
            done = table_rows.paste(page.headings(), before, QGuiApplication.clipboard().text(), row, column)
        except table_rows.PasteError as exc:
            QMessageBox.warning(page, self.title, f"Nothing was pasted. {exc}")
            return
        page.search.clear()                                                 # (the new rows are never hidden by it)
        page.load(done.rows)
        page.dirty = True
        page.show_rows(done.first, done.count)
        page.table.setFocus()
        page.status.setText(done.said)
        self._before = before, was_dirty
        self.undo_button.show()

    def undo(self) -> None:
        if self._before is None:
            return
        rows, was_dirty = self._before
        self.page.load(rows)
        self.page.dirty = was_dirty
        self.forget()
        self.page.table.setFocus()
        self.page.status.setText(UNDONE)

    def build_menu(self) -> QMenu:
        """The table's right-click menu: the page's row buttons, and Undo paste while there is one to undo."""
        menu = QMenu(self.page)
        for button in self.menu:
            action = menu.addAction(button.text(), button.click)
            action.setEnabled(button.isEnabled())
        if self._before is not None:
            menu.addAction(UNDO, self.undo)
        return menu

    def _menu_at(self, at: Any) -> None:
        menu = self.build_menu()
        menu.exec(self.page.table.viewport().mapToGlobal(at))
        menu.deleteLater()
