"""The Timetable editor page: an Attune VPT's trains in a table and one train's calls under it, changed there or many
at once, with every change listed and undone if wanted, and a copy saved. The engine is rstools.vptedit; this is only
its window."""
from __future__ import annotations

import os
from typing import Callable, Dict, List, Optional, Sequence, Tuple

from PySide6.QtCore import QEvent, QItemSelectionModel, Qt, QTimer, Signal
from PySide6.QtGui import QGuiApplication, QKeyEvent, QKeySequence, QShortcut
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QHBoxLayout, QLabel, QPushButton, QSplitter, QTableView,
                               QTabWidget, QVBoxLayout, QWidget)

from rstools import run_texts
from rstools.filetypes import dialog_filter, exts
from rstools.naming import plural
from rstools.vptedit import fillin, report
from rstools.vptedit.choose import Choice
from rstools.vptedit.model import FIELDS, Batch, EditError, Timetable, Train
from tpt_qt import theme, workers
from tpt_qt.editor.dialogs import BulkDialog, DetailDialog, FillDialog, PlatformDialog, RetimeDialog, table_view
from tpt_qt.editor.models import CallModel, ChangeModel, ProblemModel, TrainModel
from tpt_qt.runpage import RUN_GOING, RunPage
from tpt_qt.ttline import TimetableLine, padded
from tpt_qt.widgets import (ActionBar, FileBox, FlowLayout, Form, LogView, OpenButton, RunBar, StatusLine, SteadyScroll,
                            fit_table, note, open_actions, open_files, page_header, remote, search_box, set_enabled,
                            sure)

ABOUT = ("Open an Attune VPT to look through its trains and change them, one at a time or many at once. The file you "
         "open is never changed: Save a copy makes a new one.")
RUN_TEXT = "Save a copy..."
NO_FILE = "Open a VPT first."
NOTHING = "Nothing has been changed yet."
NO_TRAIN = "Select a train above to see its times."
UNSAVED = "The changes made to {name} have not been saved. Leave them and carry on?"


class TrainsView(QTableView):
    """The trains' table. Ctrl+D fills down, as in Excel, where elsewhere in the app it shows the run's details."""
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


class EditorPage(RunPage, QWidget):
    def __init__(self, window) -> None:
        super().__init__()
        self.window_ = window
        self.setAccessibleName("Timetable editor")
        self.running = False
        self.tt: Optional[Timetable] = None
        self._opening = ""                                 # the file being opened
        self._chose: Optional[Tuple[str, Choice]] = None   # the trains the last copy of this file was made of
        self.q = workers.SignalQueue()
        self.dispatcher = workers.Dispatcher(self.q, {
            "opened": self._opened, "did": self._did, "saved": self._saved, "log": self.log_line,
            "stopped": self._stopped, "error": self._failed}, self)
        self._build()
        self._refresh()

    # ------------------------------------------------------------------------------------------------ layout
    def _build(self) -> None:
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        outer.addWidget(page_header("Timetable editor", ABOUT, None, self))
        self.timetable_line = TimetableLine(self.window_, "editor", lambda: "", lambda: {"vpt": self.file.text()},
                                            lambda texts: self.file.set_text(texts.get("vpt", self.file.text())))
        outer.addWidget(padded(self.timetable_line))
        area = SteadyScroll()                              # (a short window scrolls down to the times)
        area.setObjectName("pageScroll")
        area.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        body = QWidget()
        body.setObjectName("pageBody")
        area.setWidget(body)
        lay = area.inside = QVBoxLayout(body)
        lay.setContentsMargins(theme.PAGE_PAD, 0, theme.PAGE_PAD, theme.GAP)
        lay.setSpacing(theme.GAP)
        self.file = FileBox("Attune VPT", lambda: self.window_.recent_files("editor_vpt", exts("vpt")),
                            open_files("Choose the Attune VPT", dialog_filter("vpt")))
        top = QWidget()
        form = Form(top)
        form.add_row("Attune VPT", self.file)
        self.file.changed.connect(self._chosen)
        self.file.again.connect(self.open_file)
        self.file.submitted.connect(self.open_file)
        self.file.dropped.connect(lambda paths: self.take_files(paths, "vpt"))
        lay.addWidget(top)
        self.tabs = QTabWidget()
        self.tabs.setAccessibleName("Trains and changes")
        self.tabs.addTab(self._trains_tab(), "Trains")
        self.change_model = ChangeModel(self.window_.colours, self)
        self.change_view = table_view("Changes made")
        self.change_view.setModel(self.change_model)
        self.change_view.doubleClicked.connect(lambda at: self.go_to(self.change_model.rows[at.row()][0]))
        self.tabs.addTab(self.change_view, "Changes")
        self.problem_model = ProblemModel(self.window_.colours, self)
        self.problem_view = table_view("To check")
        self.problem_view.setModel(self.problem_model)
        self.problem_view.doubleClicked.connect(lambda at: self.go_to(self.problem_model.rows[at.row()][0]))
        self.tabs.addTab(self.problem_view, "To check")
        lay.addWidget(self.tabs, 1)
        outer.addWidget(area, 1)
        self.run_bar = RunBar(RUN_TEXT)
        self.run_bar.run.clicked.connect(self.run)
        self.run_bar.stop.clicked.connect(self.stop_run)
        self.status = StatusLine(NO_FILE)
        self.status.setAccessibleName("Status")
        self.log = LogView(self.window_.colours())
        self.action_bar = ActionBar(self.run_bar, self.status, self.log, [OpenButton(self.window_)], self)
        self.body = body
        outer.addWidget(self.action_bar)
        self.file_keys()

    def _trains_tab(self) -> QWidget:
        holder = QWidget()
        lay = QVBoxLayout(holder)
        lay.setContentsMargins(theme.GAP, theme.GAP, theme.GAP, theme.GAP)
        lay.setSpacing(theme.GAP)
        tools = QWidget()
        flow = FlowLayout(tools, theme.GAP, tall=True, between=theme.GAP)
        self.search = search_box("Find trains, e.g. 1A Brighton SX", "Find trains")
        self.only = QCheckBox("Changed only")
        self.only.setToolTip("List only the trains changed.")
        flow.addWidget(self.search)
        flow.addWidget(self.only)
        self.tools: List[QPushButton] = []
        for words, tip, do in (
                ("Change a detail...", "Set a detail, or find and replace in it, for the trains selected or listed.",
                 self.change_detail),
                ("Retime...", "Move every time of the trains selected or listed.", self.retime),
                ("Change platforms...", "Change the platform at a location for the trains selected or listed.",
                 self.replatform),
                ("Fill in and check...", "Fill in blank details, and list those that differ from trains like them.",
                 self.fill_in),
                ("Fill in RSIDs...", "Give each GTR passenger train its RSID, by the rules the RSID check uses.",
                 self.fill_rsids)):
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
        self.trains = TrainModel(self.window_.colours, self._edited, self._refused, self)
        self.view = TrainsView()
        self.view.fill.connect(self.fill_down)
        self.view.setMinimumHeight(170)
        self.view.setAccessibleName("Trains")
        self.view.verticalHeader().hide()
        self.view.setAlternatingRowColors(True)
        self.view.setWordWrap(False)
        self.view.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.view.setModel(self.trains)
        self.view.horizontalHeader().setSortIndicator(-1, Qt.SortOrder.AscendingOrder)
        self.view.setSortingEnabled(True)
        self.view.selectionModel().currentChanged.connect(lambda _a, _b: self._show_train())
        self.trains.modelReset.connect(self._show_train)
        split.addWidget(self.view)
        low = QWidget()
        low_lay = QVBoxLayout(low)
        low_lay.setContentsMargins(0, theme.GAP, 0, 0)
        low_lay.setSpacing(theme.GAP)
        row = QHBoxLayout()
        self.train_name = QLabel(NO_TRAIN)
        self.follow = QCheckBox("Later times follow")
        self.follow.setToolTip("When a time is changed, move every later time of the train by as much.")
        row.addWidget(self.train_name, 1)
        row.addWidget(self.follow)
        low_lay.addLayout(row)
        self.calls = CallModel(self.window_.colours, self._edited, self._refused, self.follow.isChecked, self)
        self.call_view = QTableView()
        self.call_view.setMinimumHeight(130)
        self.call_view.setAccessibleName("Times of the train selected")
        self.call_view.verticalHeader().hide()
        self.call_view.setAlternatingRowColors(True)
        self.call_view.setWordWrap(False)
        self.call_view.setModel(self.calls)
        low_lay.addWidget(self.call_view, 1)
        split.addWidget(low)
        split.setStretchFactor(0, 3)
        split.setStretchFactor(1, 2)
        lay.addWidget(split, 1)
        self._look = QTimer(self)
        self._look.setSingleShot(True)
        self._look.setInterval(200)
        self._look.timeout.connect(self._list)
        self.search.textChanged.connect(lambda _t: self._look.start())
        self.only.toggled.connect(lambda _on: self._list())
        for keys, do in (("Ctrl+F", self._to_search), ("Ctrl+Z", self.undo), ("Ctrl+Y", self.redo),
                         ("Ctrl+S", self.run)):
            QShortcut(QKeySequence(keys), self).activated.connect(do)
        for keys, do in (("Ctrl+C", self.copy_cells), ("Ctrl+V", self.paste_cells)):
            shortcut = QShortcut(QKeySequence(keys), self.view)
            shortcut.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
            shortcut.activated.connect(do)
        return holder

    def _to_search(self) -> None:
        self.tabs.setCurrentIndex(0)
        self.search.setFocus(Qt.FocusReason.ShortcutFocusReason)
        self.search.selectAll()

    # ------------------------------------------------------------------------------------------------ opening
    def _chosen(self, text: str) -> None:
        """A path in the box: opened as soon as it names a VPT on this PC (one on a network drive once Browse or
        Enter gives it, as a look at each letter typed could wait on the server)."""
        path = text.strip().strip('"')
        if path.lower().endswith(".vpt") and path != self._opening and (self.tt is None or path != self.tt.path) \
                and not self.running and (os.path.isfile(path) if not remote(path) else not self.file.edit.hasFocus()):
            self.open_file()

    def _take_found(self, found: Sequence[str], _key: Optional[str]) -> None:
        vpts = [p for p in found if p.lower().endswith(".vpt")]
        if vpts:
            self.file.set_text(vpts[0])
        else:
            self.drop_note("The Timetable editor opens Attune VPT files (.vpt).")

    def open_file(self) -> None:
        """Open the VPT in the box (again, when it is the one open)."""
        from rstools.fsutil import no_file
        path = self.file.text().strip().strip('"')
        if self.running:
            return
        if not path or (not remote(path) and not os.path.isfile(path)):
            self.refused(no_file(path) if path else NO_FILE)
            return
        if not self.may_leave():
            self.file.set_text(self.tt.path if self.tt is not None else "")
            return
        self._opening = path
        self._work(f"Opening {os.path.basename(path)}...", lambda: ("opened", Timetable(path)))

    def may_leave(self) -> bool:
        """Whether the changes not saved may be left (asked when there are any)."""
        return self.tt is None or not self.tt.unsaved or sure(self, UNSAVED.format(name=self.tt.name))

    def _lock(self, on: bool) -> None:
        """The whole page greyed while a file is opened, compared or saved."""
        self.body.setEnabled(not on)

    def _work(self, words: str, job: Callable[[], Tuple]) -> None:
        """A job on a helper thread, the page greyed meanwhile; its result goes to its message's handler."""
        self.action_bar.result.hide()
        self.begin_run(words)
        q = self.q

        def work() -> None:
            from rstools import errorlog
            from rstools.errors import own_words
            try:
                q.put(job())
            except Exception as exc:                       # said on the page (and in the error log if unexpected)
                q.put(("error", str(exc) if isinstance(exc, (EditError, *own_words())) else errorlog.describe(exc)))
        self.start_run(work)

    def _opened(self, tt: Timetable) -> None:
        self._opening = ""
        self._finish()
        self.tt = tt
        self.window_.add_recent("editor_vpt", tt.path)
        self._chose = None
        self.search.clear()
        self.only.setChecked(False)
        self.trains.show(tt)
        self.view.sortByColumn(-1, Qt.SortOrder.AscendingOrder)
        fit_table(self.view, numbers=(), stretch_last=False)
        self._refresh()
        self.view.setCurrentIndex(self.trains.index(0, 0))

    # ------------------------------------------------------------------------------------------------ the trains
    def _list(self) -> None:
        self._look.stop()
        at = self.current()
        self.trains.look_for(self.search.text(), self.only.isChecked())
        self._stay_on(at)
        self._counted()

    def _stay_on(self, t: Optional[Train]) -> None:
        """The train shown kept, where it is still listed."""
        if t is not None and self.current() is not t and (row := self.trains.row_of(t.n)) >= 0:
            self.view.setCurrentIndex(self.trains.index(row, 0))
            self.view.scrollTo(self.trains.index(row, 0))

    def _counted(self) -> None:
        if self.tt is None:
            self.count.setText(NO_FILE)
            return
        all_, shown = len(self.tt.trains), len(self.trains.rows)
        self.count.setText(f"{plural(all_, 'train')}. Type in a cell to change it; grey columns cannot be changed here."
                           if shown == all_ else f"{shown:,} of {plural(all_, 'train')} listed.")

    def selected(self) -> List[Train]:
        """The trains with a cell selected, in the table's order."""
        rows = sorted({i.row() for i in self.view.selectionModel().selectedIndexes()})
        return [self.trains.rows[r] for r in rows]

    def current(self) -> Optional[Train]:
        row = self.view.currentIndex().row()
        return self.trains.rows[row] if 0 <= row < len(self.trains.rows) else None

    def _show_train(self) -> None:
        t = self.current()
        if t is not self.calls.train or t is None:
            self.calls.show(self.tt, t)
            fit_table(self.call_view, numbers=())
        if t is None or self.tt is None:
            self.train_name.setText(NO_TRAIN)
            return
        name = (f"{t.id}, {t.shown('dep', self.tt.places)} {t.shown('origin', self.tt.places)} to "
                f"{t.shown('dest', self.tt.places)}, {t.shown('days', self.tt.places)}")
        ways = [f"{n.text(7)} from {self.tt.place(n.text(6))}" for n in t.notes if n.text(4) == "CONTRACT"]
        self.train_name.setText(name + (f". Service code changes to {', '.join(ways)}" if ways else ""))

    def go_to(self, n: int) -> None:
        """Show a train in the table."""
        self.tabs.setCurrentIndex(0)
        if self.trains.row_of(n) < 0:
            self.search.clear()
            self.only.setChecked(False)
            self._list()
        row = self.trains.row_of(n)
        if row >= 0:
            self.view.selectionModel().setCurrentIndex(
                self.trains.index(row, 0), QItemSelectionModel.SelectionFlag.ClearAndSelect)
            self.view.scrollTo(self.trains.index(row, 0), QAbstractItemView.ScrollHint.PositionAtCenter)

    # ------------------------------------------------------------------------------------------------ changing them
    def _edited(self) -> None:
        """After any change: the tables, the counts and the buttons."""
        self.action_bar.result.hide()
        self._refresh()

    def _refused(self, text: str) -> None:
        self.say_problem(text)

    def _refresh(self) -> None:
        tt = self.tt
        at = self.current()
        self.trains.refresh()
        self._stay_on(at)
        self.calls.show(tt, self.current())
        self._show_train()
        self._counted()
        changes = tt.changes() if tt is not None else []
        self.change_model.show(tt, changes)
        self.problem_model.show(tt)
        for view in (self.change_view, self.problem_view):
            fit_table(view, numbers=())
        self.tabs.setTabText(1, f"Changes ({len(changes):,})" if changes else "Changes")
        problems = len(self.problem_model.rows)
        self.tabs.setTabText(2, f"To check ({problems:,})" if problems else "To check")
        self._grey()
        if tt is not None and not self.running:
            self.status.setText((f"{report.summary(tt)}, " + ("not saved." if tt.unsaved else "saved."))
                                if changes else NOTHING)

    def _grey(self) -> None:
        tt = self.tt
        why = RUN_GOING if self.running else NO_FILE if tt is None else ""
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
            self.trains.forget_words()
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
        text = QGuiApplication.clipboard().text().rstrip("\r\n")
        at = self.view.currentIndex()
        if self.tt is None or not at.isValid() or not text:
            return
        block = [line.split("\t") for line in text.replace("\r\n", "\n").split("\n")]
        rows: List[Tuple[Train, str, str]] = []
        cells = self.view.selectionModel().selectedIndexes()
        if len(block) == 1 and len(block[0]) == 1 and len(cells) > 1:
            rows = [(self.trains.rows[i.row()], FIELDS[i.column()].key, text)
                    for i in sorted(cells, key=lambda i: (i.row(), i.column()))]
        else:
            top, left = min(((i.row(), i.column()) for i in cells), default=(at.row(), at.column()))
            for down, line in enumerate(block):
                for along, value in enumerate(line):
                    if top + down < len(self.trains.rows) and left + along < len(FIELDS):
                        rows.append((self.trains.rows[top + down], FIELDS[left + along].key, value))
        self._set_each(rows, "Pasted")

    def fill_down(self) -> None:
        """The top cell of each column selected put in the cells selected under it."""
        cells = self.view.selectionModel().selectedIndexes()
        top: Dict[int, str] = {}
        for i in sorted(cells, key=lambda i: i.row()):
            top.setdefault(i.column(), str(i.data() or ""))
        self._set_each([(self.trains.rows[i.row()], FIELDS[i.column()].key, top[i.column()])
                        for i in sorted(cells, key=lambda i: (i.row(), i.column()))], "Filled down")

    def _set_each(self, rows: Sequence[Tuple[Train, str, str]], label: str) -> None:
        if self.tt is None or not rows or self.running:
            return
        try:
            self.tt.set_each(rows, label)
        except EditError as exc:
            self._refused(str(exc))
            return
        self._edited()

    def _bulk(self, kind) -> Optional[BulkDialog]:
        """A bulk change's window, made for the trains selected (more than one) and those listed."""
        if self.tt is None or self.running:
            return None
        chosen = self.selected()
        dlg: BulkDialog = kind(self, self.tt, chosen, self.trains.rows)
        return dlg

    def _ask(self, dlg: Optional[BulkDialog]) -> None:
        if dlg is None:
            return
        dlg.exec()
        made = dlg.made
        dlg.deleteLater()
        if made is not None:
            self._edited()

    def change_detail(self) -> None:
        dlg = self._bulk(DetailDialog)
        if isinstance(dlg, DetailDialog) and self.view.currentIndex().isValid():
            dlg.choose(FIELDS[self.view.currentIndex().column()].key)
        self._ask(dlg)

    def retime(self) -> None:
        self._ask(self._bulk(RetimeDialog))

    def replatform(self) -> None:
        self._ask(self._bulk(PlatformDialog))

    def fill_in(self) -> None:
        tt = self.tt
        if tt is not None and not self.running:
            self._work("Comparing each train with others like it...", lambda: ("did", self._show_odd, fillin.look(tt)))

    def _did(self, then: Callable, result) -> None:
        self._finish()
        self._grey()
        self._refresh()
        then(result)

    def _show_odd(self, odd: Sequence[fillin.Odd]) -> None:
        if self.tt is None:
            return
        dlg = FillDialog(self, self.tt, odd)
        done = dlg.exec()
        chosen = dlg.chosen
        dlg.deleteLater()
        if done and chosen:
            try:
                fillin.put(self.tt, chosen)
            except EditError as exc:
                self._refused(str(exc))
                return
            self._edited()

    def fill_rsids(self) -> None:
        """The RSIDs filled in, from an earlier timetable's file when one is chosen."""
        tt = self.tt
        if tt is None or self.running:
            return
        from tpt_qt.editor.rsids import RsidDialog
        dlg = RsidDialog(self, self.window_)
        done, earlier = dlg.exec(), dlg.earlier.text().strip().strip('"')
        dlg.deleteLater()
        if done:
            self._work("Working out the RSIDs...",
                       lambda: ("did", self._put_rsids, (*fillin.rsids(tt, earlier), earlier)))

    def _put_rsids(self, found: Tuple[Sequence[Tuple[Train, str, str]], Sequence[Train], str]) -> None:
        rows, none, earlier = found
        before = len(self.tt.changes()) if self.tt is not None else 0
        self._set_each(rows, "RSIDs filled in")
        for t in none:
            self.log_line(f"No RSID: {t.id} {t['origin']} to {t['dest']}")
        if none:
            self.say_problem(fillin.none_words(none, earlier))
        elif self.tt is not None and len(self.tt.changes()) == before:
            self.say_problem("No RSIDs were changed: every train the rules cover has one that fits.")

    # ------------------------------------------------------------------------------------------------ saving
    def run(self) -> None:
        """Save a copy with the changes, and the workbook listing them."""
        tt = self.tt
        if self.running:
            return
        if tt is None:
            self.refused(NO_FILE)
            return
        from tpt_qt.editor.saving import SaveDialog
        dlg = SaveDialog(self, tt, self.selected(), self.trains.rows, self._chose)
        done, chose = dlg.exec(), dlg.state()
        dlg.deleteLater()
        if done:
            self._chose = chose
            folder = self.window_.opts.save_folder()
            self._work("Saving the copy...", lambda: ("saved", *report.save_copy(tt, folder, chose[1])))

    def _saved(self, vpt: str, book: str, only: report.Only) -> None:
        self._finish()
        tt = self.tt
        if tt is None:
            return
        self._refresh()
        self.log_line(f"Saved: {vpt}")
        self.log_line(f"Saved: {book}")
        self.action_bar.open_button.set_files([book], folder=os.path.dirname(vpt))
        self.window_.open_outputs([book], saved=[vpt, book])
        look = [f"{t.id}: {text}" for t, text in tt.problems() if only is None or t.n in only]
        if new := report.as_new(tt, only):
            self.log_line(new)
        if only is not None:
            self.log_line(report.PART)
        saved = report.summary(tt, only) if only is None else f"{len(only):,} of {plural(len(tt.trains), 'train')}"
        self.tell("Copy saved", f"{saved} saved in {os.path.basename(vpt)}, read back and checked.", look,
                  actions=open_actions([book], self.window_))

    def _stopped(self, saved: Sequence[str] = ()) -> None:
        self._opening = ""
        self.stopped_run(saved)
        self._grey()

    def _failed(self, text: str) -> None:
        opening, self._opening = self._opening, ""
        self._finish("failed")
        self._grey()
        self.log_line("Error: " + text, "error")
        if opening and self.tt is not None:
            self.file.set_text(self.tt.path)               # (the one still open)
        title = "The VPT could not be opened" if opening else "The Timetable editor could not finish"
        self.notify_end(title, (text.splitlines() or ["Failed"])[0], False)
        self.action_bar.result.fail(title, text)

    def forget_run(self, status: str = run_texts.READY) -> None:
        super().forget_run(NO_FILE if status == run_texts.READY and self.tt is None else status)

    def refont(self) -> None:
        """After a change of text size: the columns fitted again."""
        fit_table(self.view, numbers=(), stretch_last=False)
        for view in (self.call_view, self.change_view, self.problem_view):
            fit_table(view, numbers=())

    def close_page(self) -> None:
        if self.running:
            self.q.stop()
