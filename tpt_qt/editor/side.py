"""One side of the Timetable editor: a file, its trains or unit diagrams in a table, one of them in full under it, and
the changes made and what to check on tabs of their own. The trains are tpt_qt.editor.trains, the unit diagrams
tpt_qt.editor.diagrams; the page (tpt_qt.editor.page) has the run bar both use."""
from __future__ import annotations

import os
from typing import TYPE_CHECKING, Any, Callable, Dict, List, Optional, Sequence, Tuple

from PySide6.QtCore import QEvent, QItemSelectionModel, Qt, QTimer, Signal
from PySide6.QtGui import QGuiApplication, QKeyEvent, QKeySequence, QShortcut
from PySide6.QtWidgets import (QAbstractItemDelegate, QAbstractItemView, QCheckBox, QHBoxLayout, QLabel, QPushButton,
                               QSplitter, QTableView, QTabWidget, QVBoxLayout, QWidget)

from rstools.filetypes import dialog_filter, exts
from rstools.naming import plural
from rstools.vptedit import report
from rstools.vptedit.choose import Choice
from rstools.vptedit.doc import Batch, Document, EditError, Field
from tpt_qt import theme
from tpt_qt.editor.dialogs import BulkDialog, DetailDialog, table_view
from tpt_qt.editor.models import ChangeModel, ProblemModel, RowModel
from tpt_qt.runpage import RUN_GOING
from tpt_qt.widgets import (FileBox, FlowLayout, Form, fit_table, note, open_actions, open_files, remote,
                            search_box, set_enabled, sure)

if TYPE_CHECKING:
    from tpt_qt.editor.page import EditorPage

NOTHING = "Nothing has been changed yet."
UNSAVED = "The changes made to {name} have not been saved. Carry on without saving them?"
Tool = Tuple[str, str, Callable[[], None]]


class EditView(QTableView):
    """A table typed in."""

    def finish(self) -> None:
        """What is still being typed in a cell put in, as Enter does: a key such as Ctrl+S leaves the cell open."""
        cell = self.currentIndex()
        editor = self.indexWidget(cell) if cell.isValid() else None
        if editor is not None:
            self.commitData(editor)
            self.closeEditor(editor, QAbstractItemDelegate.EndEditHint.NoHint)


class RowsView(EditView):
    """The table of trains or diagrams. Ctrl+D fills down, as in Excel, where elsewhere in the app it shows the
    run's details."""
    fill = Signal()

    def event(self, e: QEvent) -> bool:
        if e.type() == QEvent.Type.ShortcutOverride and isinstance(e, QKeyEvent) and _is_fill(e):
            e.accept()                                     # (a key for the table, not the window's shortcut)
            return True
        return super().event(e)

    def keyPressEvent(self, e: QKeyEvent) -> None:
        if _is_fill(e):
            self.fill.emit()
        else:
            super().keyPressEvent(e)


def _is_fill(e: QKeyEvent) -> bool:
    return e.key() == Qt.Key.Key_D and e.modifiers() == Qt.KeyboardModifier.ControlModifier


class Side(QWidget):
    NOUN = ""                           # train, diagram
    KIND = ""                           # the file's kind (filetypes) and its box: vpt, xml
    LABEL = ""                          # the file's box
    FIELDS: Tuple[Field, ...] = ()
    FIND = ""
    NO_ROW = ""                         # said over the lower table with none selected

    def __init__(self, page: EditorPage) -> None:
        super().__init__()
        self.page = page
        self.window_ = page.window_
        self.tt: Any = None                                # the file open (Document)
        self._opening = ""                                 # the file being opened
        self._chose: Optional[Tuple[str, Choice]] = None   # what the last copy of this file was made of
        self._no = ""                                      # why the last change was refused
        self._build()

    # what each side has of its own
    def open_doc(self, path: str) -> Document:
        """The file read (on a helper thread)."""
        raise NotImplementedError

    def tool_list(self) -> List[Tool]:
        """The buttons over the table: words, tooltip, what each does."""
        raise NotImplementedError

    def lower_part(self, lay: QVBoxLayout) -> None:
        """What is under the table, for the row selected."""
        raise NotImplementedError

    def _show_row(self) -> None:
        raise NotImplementedError

    # ------------------------------------------------------------------------------------------------ layout
    @property
    def no_file(self) -> str:
        return f"Open {'an' if self.KIND == 'xml' else 'a'} {self.KIND.upper()} first."

    @property
    def running(self) -> bool:
        return self.page.running

    def _build(self) -> None:
        many = f"{self.NOUN}s"
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(theme.GAP)
        recent = f"editor_{self.KIND}"
        self.file = FileBox(self.LABEL, lambda: self.window_.recent_files(recent, exts(self.KIND)),
                            open_files(f"Choose the {self.LABEL}", dialog_filter(self.KIND)))
        top = QWidget()
        form = Form(top)
        form.add_row(self.LABEL, self.file)
        self.file.changed.connect(self._chosen)
        self.file.again.connect(self.open_file)
        self.file.submitted.connect(self.open_file)
        listed = self.file.edit.completer()
        if listed is not None:                              # (a recent file on a network drive, picked with the mouse)
            listed.activated.connect(lambda *_a: QTimer.singleShot(0, self._picked))
        self.file.dropped.connect(lambda paths: self.page.take_files(paths, self.KIND))
        lay.addWidget(top)
        self.tabs = QTabWidget()
        self.tabs.setAccessibleName(f"{many.capitalize()} and changes")
        self.tabs.addTab(self._rows_tab(), many.capitalize())
        self.change_model = ChangeModel(self.window_.colours, self, self.NOUN)
        self.change_view = table_view("Changes made")
        self.change_view.setModel(self.change_model)
        self.change_view.doubleClicked.connect(lambda at: self.go_to(self.change_model.rows[at.row()][0]))
        self.tabs.addTab(self.change_view, "Changes")
        self.problem_model = ProblemModel(self.window_.colours, self, self.NOUN)
        self.problem_view = table_view("To check")
        self.problem_view.setModel(self.problem_model)
        self.problem_view.doubleClicked.connect(lambda at: self.go_to(self.problem_model.rows[at.row()][0]))
        self.tabs.addTab(self.check_tab(), "To check")
        lay.addWidget(self.tabs, 1)

    def check_tab(self) -> QWidget:
        return self.problem_view

    def _rows_tab(self) -> QWidget:
        holder = QWidget()
        lay = QVBoxLayout(holder)
        lay.setContentsMargins(theme.GAP, theme.GAP, theme.GAP, theme.GAP)
        lay.setSpacing(theme.GAP)
        tools = QWidget()
        flow = FlowLayout(tools, theme.GAP, tall=True, between=theme.GAP)
        self.search = search_box(self.FIND, f"Find {self.NOUN}s")
        self.only = QCheckBox("Changed only")
        self.only.setToolTip(f"List only the {self.NOUN}s changed.")
        flow.addWidget(self.search)
        flow.addWidget(self.only)
        self.tools: List[QPushButton] = []
        for words, tip, do in self.tool_list():
            b = QPushButton(words)
            b.setToolTip(tip)
            b.clicked.connect(lambda _c=False, d=do: d())
            self.tools.append(b)
            flow.addWidget(b)
        self.undo_button, self.redo_button = QPushButton("Undo"), QPushButton("Redo")
        self.undo_button.clicked.connect(self.undo)
        self.redo_button.clicked.connect(self.redo)
        lay.addWidget(tools)
        under = QHBoxLayout()
        self.count = note("")
        under.addWidget(self.count, 1)
        under.addWidget(self.undo_button)
        under.addWidget(self.redo_button)
        lay.addLayout(under)
        split = QSplitter(Qt.Orientation.Vertical)
        split.setChildrenCollapsible(False)
        self.table = RowModel(self.FIELDS, self.window_.colours, self._edited, self._refused, self)
        self.view = RowsView()
        self.view.fill.connect(self.fill_down)
        self.view.setMinimumHeight(170)
        self.view.setAccessibleName(f"{self.NOUN.capitalize()}s")
        self.view.verticalHeader().hide()
        self.view.setAlternatingRowColors(True)
        self.view.setWordWrap(False)
        self.view.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.view.setModel(self.table)
        self.view.horizontalHeader().setSortIndicator(-1, Qt.SortOrder.AscendingOrder)
        self.view.horizontalHeader().setSortIndicatorClearable(True)        # (a third click: the file's order again)
        self.view.setSortingEnabled(True)
        split.addWidget(self.view)
        low = QWidget()
        low_lay = QVBoxLayout(low)
        low_lay.setContentsMargins(0, theme.GAP, 0, 0)
        low_lay.setSpacing(theme.GAP)
        self.row_name = QLabel(self.NO_ROW)
        self.lower_part(low_lay)
        split.addWidget(low)
        split.setStretchFactor(0, 3)
        split.setStretchFactor(1, 2)
        self.view.selectionModel().currentChanged.connect(lambda _a, _b: self._show_row())
        self.table.modelReset.connect(self._show_row)
        lay.addWidget(split, 1)
        self._look = QTimer(self)
        self._look.setSingleShot(True)
        self._look.setInterval(200)
        self._look.timeout.connect(self._list)
        self.search.textChanged.connect(lambda _t: self._look.start())
        self.only.toggled.connect(lambda _on: self._list())
        for keys, do in (("Ctrl+C", self.copy_cells), ("Ctrl+V", self.paste_cells)):
            shortcut = QShortcut(QKeySequence(keys), self.view)
            shortcut.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
            shortcut.activated.connect(do)
        return holder

    def lower_view(self, model, name: str) -> QTableView:
        """The table under the main one."""
        view = self.under = EditView()
        view.setMinimumHeight(130)
        view.setAccessibleName(name)
        view.verticalHeader().hide()
        view.setAlternatingRowColors(True)
        view.setWordWrap(False)
        view.setModel(model)
        return view

    def to_search(self) -> None:
        self.tabs.setCurrentIndex(0)
        self.search.setFocus(Qt.FocusReason.ShortcutFocusReason)
        self.search.selectAll()

    # ------------------------------------------------------------------------------------------------ opening
    def _path(self) -> str:
        return self.file.text().strip().strip('"')

    def _chosen(self, _text: str = "") -> None:
        """A path in the box: opened as soon as it names a file of its kind on this PC (one on a network drive once
        Browse or Enter gives it, as a look at each letter typed could wait on the server). On the side not shown it
        waits until that is chosen."""
        path = self._path()
        if self.page.side is self and path.lower().endswith(tuple(exts(self.KIND))) and path != self._opening \
                and (self.tt is None or path != self.tt.path) and not self.running \
                and (os.path.isfile(path) if not remote(path) else not self.file.edit.hasFocus()):
            self.open_file()

    def _picked(self) -> None:
        if remote(self._path()):
            self.open_file()

    def take(self, path: str) -> None:
        """A file dropped on the page: opened, again when it is the one open (it may have changed since)."""
        if self.page.side is self and self.tt is not None and path == self.tt.path and path == self._path():
            self.open_file()
        else:
            self.file.set_text(path)

    def shown(self) -> None:
        """This side chosen on the page."""
        self._chosen()
        self._refresh()

    def open_file(self) -> None:
        """Open the file in the box (again, when it is the one open)."""
        from rstools.fsutil import no_file
        path = self._path()
        if self.running:
            return
        if not path or (not remote(path) and not os.path.isfile(path)):
            self.page.refused(no_file(path) if path else self.no_file)
            return
        if not self.may_leave():
            self.file.set_text(self.tt.path if self.tt is not None else "")
            return
        self._opening = path
        self.page.work(f"Opening {os.path.basename(path)}...", lambda: ("did", self._opened, self.open_doc(path)))

    def finish_typing(self) -> bool:
        """A cell still being typed in put in; False when what was typed cannot be (the page says why)."""
        self._no = ""
        for view in (self.view, self.under):
            view.finish()
        return not self._no

    def may_leave(self) -> bool:
        """Whether the changes not saved may be left (asked when there are any)."""
        if not self.finish_typing():
            return False
        return self.tt is None or not self.tt.unsaved or sure(self, UNSAVED.format(name=self.tt.name))

    def _opened(self, tt: Document) -> None:
        self._opening = ""
        self.tt = tt
        self.window_.add_recent(f"editor_{self.KIND}", tt.path)
        self._chose = None
        self.search.clear()
        self.only.setChecked(False)
        self._look.stop()
        self.table.show(tt)
        self.view.sortByColumn(-1, Qt.SortOrder.AscendingOrder)
        fit_table(self.view, numbers=(), stretch_last=False)
        self._refresh()
        self.view.setCurrentIndex(self.table.index(0, 0))

    def not_opened(self) -> bool:
        """After a job that failed: whether it was opening a file; the box names the one still open."""
        opening, self._opening = self._opening, ""
        if opening and self.tt is not None:
            self.file.set_text(self.tt.path)
        return bool(opening)

    # ------------------------------------------------------------------------------------------------ the rows
    def _list(self) -> None:
        self._look.stop()
        at = self._place()
        self.table.look_for(self.search.text(), self.only.isChecked())
        self._stay_on(at)
        self._counted()

    def _place(self) -> Tuple[Any, int]:
        """The cell the planner is in: its row and its column."""
        return self.current(), max(0, self.view.currentIndex().column())

    def _stay_on(self, at: Tuple[Any, int]) -> None:
        """The cell the planner was in kept, where its row is still listed."""
        (t, column), now = at, self.current()
        if t is not None and (now is None or now.n != t.n) and (row := self.table.row_of(t.n)) >= 0:
            self.view.setCurrentIndex(self.table.index(row, column))
            self.view.scrollTo(self.table.index(row, column))

    def _counted(self) -> None:
        if self.tt is None:
            self.count.setText(self.no_file)
            return
        all_, shown = len(self.tt.rows), len(self.table.rows)
        self.count.setText(f"{plural(all_, self.NOUN)}. Type in a cell to change it; grey columns cannot be changed "
                           "here." if shown == all_ else f"{shown:,} of {plural(all_, self.NOUN)} listed.")

    def selected(self) -> List[Any]:
        """Those with a cell selected, in the table's order."""
        rows = sorted({i.row() for i in self.view.selectionModel().selectedIndexes()})
        return [self.table.rows[r] for r in rows]

    def current(self) -> Any:
        row = self.view.currentIndex().row()
        return self.table.rows[row] if 0 <= row < len(self.table.rows) else None

    def go_to(self, n: int) -> None:
        """Show a train or diagram in the table."""
        self.tabs.setCurrentIndex(0)
        if self.table.row_of(n) < 0:
            self.search.clear()
            self.only.setChecked(False)
            self._list()
        row = self.table.row_of(n)
        if row >= 0:
            self.view.selectionModel().setCurrentIndex(
                self.table.index(row, 0), QItemSelectionModel.SelectionFlag.ClearAndSelect)
            self.view.scrollTo(self.table.index(row, 0), QAbstractItemView.ScrollHint.PositionAtCenter)

    # ------------------------------------------------------------------------------------------------ changing them
    def _edited(self) -> None:
        """After any change: the tables, the counts and the buttons."""
        self.page.action_bar.result.hide()
        self._refresh()

    def _refused(self, text: str) -> None:
        self._no = text
        self.page.say_problem(text)

    def problems(self) -> List[Tuple[Any, str]]:
        return self.tt.problems() if self.tt is not None else []

    def _refresh(self) -> None:
        tt = self.tt
        changes = tt.changes() if tt is not None else []
        at = self._place()
        self.table.refresh(changes)
        self._stay_on(at)
        self._show_row()
        self._counted()
        self.change_model.show(tt, changes)
        fit_table(self.change_view, numbers=())
        self.tabs.setTabText(1, f"Changes ({len(changes):,})" if changes else "Changes")
        self._check()
        self.grey()
        if self.page.side is self and not self.running:
            self.page.status.setText(self.no_file if tt is None else NOTHING if not changes else
                                     f"{report.summary(tt)}, " + ("not saved." if tt.unsaved else "saved."))

    def _check(self) -> None:
        self.problem_model.show(self.tt, self.problems())
        fit_table(self.problem_view, numbers=())
        problems = len(self.problem_model.rows)
        self.tabs.setTabText(2, f"To check ({problems:,})" if problems else "To check")

    def grey(self) -> None:
        tt = self.tt
        why = RUN_GOING if self.running else self.no_file if tt is None else ""
        for b in self.tools:
            set_enabled(b, not why, why)
        for b, batches, words in ((self.undo_button, tt.done if tt else [], "undo"),
                                  (self.redo_button, tt.undone if tt else [], "redo")):
            set_enabled(b, not why and bool(batches), why or f"There is nothing to {words}.")
            if batches and not why:
                b.setToolTip(f"{words.capitalize()}: {batches[-1].label} (Ctrl+{'Z' if words == 'undo' else 'Y'}).")

    def undo(self) -> None:
        self._turn(self.tt.undo() if self.tt is not None and not self.running else None, "Undone")

    def redo(self) -> None:
        self._turn(self.tt.redo() if self.tt is not None and not self.running else None, "Done again")

    def _turn(self, batch: Optional[Batch], words: str) -> None:
        if batch is not None:
            self.table.forget_words()
            self._edited()
            self.window_.show_status(f"{words}: {batch.label}")

    def copy_cells(self) -> None:
        """The cells selected, as Excel takes them."""
        cells = self.view.selectionModel().selectedIndexes()
        if not cells:
            return
        rows, cols = sorted({i.row() for i in cells}), sorted({i.column() for i in cells})
        have = {(i.row(), i.column()): str(i.data() or "") for i in cells}
        QGuiApplication.clipboard().setText("\n".join("\t".join(have.get((r, c), "") for c in cols) for r in rows))

    def paste_cells(self) -> None:
        """Rows copied in Excel put in from the cell selected; one value goes in every cell selected."""
        text = QGuiApplication.clipboard().text().replace("\r\n", "\n")
        at = self.view.currentIndex()
        if self.tt is None or not at.isValid() or not text:
            return
        text = text.removesuffix("\n")                    # (Excel ends each row, so blank cells at the end are kept)
        block = [line.split("\t") for line in text.split("\n")]
        rows: List[Tuple[Any, str, str]] = []
        cells = self.view.selectionModel().selectedIndexes()
        if len(block) == 1 and len(block[0]) == 1 and len(cells) > 1:
            rows = [(self.table.rows[i.row()], self.FIELDS[i.column()].key, text)
                    for i in sorted(cells, key=lambda i: (i.row(), i.column()))]
        else:
            top, left = min(((i.row(), i.column()) for i in cells), default=(at.row(), at.column()))
            for down, line in enumerate(block):
                for along, value in enumerate(line):
                    if top + down < len(self.table.rows) and left + along < len(self.FIELDS):
                        rows.append((self.table.rows[top + down], self.FIELDS[left + along].key, value))
        self._set_each(rows, "Pasted")

    def fill_down(self) -> None:
        """The top cell of each column selected put in the cells selected under it."""
        cells = self.view.selectionModel().selectedIndexes()
        top: Dict[int, str] = {}
        for i in sorted(cells, key=lambda i: i.row()):
            top.setdefault(i.column(), str(i.data() or ""))
        self._set_each([(self.table.rows[i.row()], self.FIELDS[i.column()].key, top[i.column()])
                        for i in sorted(cells, key=lambda i: (i.row(), i.column()))], "Filled down")

    def _set_each(self, rows: Sequence[Tuple[Any, str, str]], label: str) -> bool:
        """Those cells set as one action; False when it was refused (the page says why)."""
        if self.tt is None or self.running:
            return True
        # a cell that says that already is left: a whole row copied and put back has the grey columns in it too
        rows = [(t, key, text) for t, key, text in rows if text.strip() != t.shown(key, self.tt.places)]
        return not rows or self.do(lambda: self.tt.set_each(rows, label))

    def do(self, action: Callable[[], Any]) -> bool:
        """An action done, or why it cannot be said."""
        try:
            action()
        except EditError as exc:
            self._refused(str(exc))
            return False
        self._edited()
        return True

    def bulk(self, kind) -> Any:
        """A bulk change's window, made for those selected and those listed."""
        if self.tt is None or self.running:
            return None
        return kind(self, self.tt, self.selected(), self.table.rows)

    def ask(self, dlg: Optional[BulkDialog]) -> None:
        if dlg is None:
            return
        dlg.exec()
        made = dlg.made
        dlg.deleteLater()
        if made is not None:
            self._edited()

    def change_detail(self) -> None:
        dlg = self.bulk(DetailDialog)
        if isinstance(dlg, DetailDialog) and self.view.currentIndex().isValid():
            dlg.choose(self.FIELDS[self.view.currentIndex().column()].key)
        self.ask(dlg)

    # ------------------------------------------------------------------------------------------------ saving
    def save(self) -> None:
        """Save a copy with the changes, and the workbook listing them."""
        tt = self.tt
        if self.running:
            return
        if tt is None:
            self.page.refused(self.no_file)
            return
        if not self.finish_typing():
            return
        from tpt_qt.editor.saving import SaveDialog
        dlg = SaveDialog(self, tt, self.selected(), self.table.rows, self._chose)
        done, chose = dlg.exec(), dlg.state()
        dlg.deleteLater()
        if done:
            self._chose = chose
            folder = self.window_.opts.save_folder()
            self.page.work("Saving the copy...",
                           lambda: ("did", self._saved, report.save_copy(tt, folder, chose[1])), keeps=True)

    def _saved(self, saved: Tuple[str, str, report.Only]) -> None:
        copy, book, only = saved
        tt, page = self.tt, self.page
        if tt is None:
            return
        self._refresh()
        page.log_line(f"Saved: {copy}")
        page.log_line(f"Saved: {book}")
        page.action_bar.open_button.set_files([book], folder=os.path.dirname(copy))
        self.window_.open_outputs([book], saved=[copy, book])
        look = [f"{tt.row_name(t.n)}: {text}" for t, text in tt.problems() if only is None or t.n in only]
        if new := report.as_new(tt, only):
            page.log_line(new)
        if only is not None:
            page.log_line(tt.book.part)
        words = report.summary(tt, only) if only is None else f"{len(only):,} of {plural(len(tt.rows), tt.noun)}"
        page.tell("Copy saved", f"{words} saved in {os.path.basename(copy)}, read back and checked.", look,
                  actions=open_actions([book], self.window_))

    def refont(self) -> None:
        """After a change of text size: the columns fitted again."""
        fit_table(self.view, numbers=(), stretch_last=False)
        for view in (self.change_view, self.problem_view):
            fit_table(view, numbers=())
