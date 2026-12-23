"""Help > Data updates: Network Rail's reference lists kept up to date on this PC (rstools.dataupdates). The window
shows each list in use, checks for newer ones when asked, puts them in place and says what changed. At start-up
(about once a day, when Settings > Updates allows) a check runs in the background; a newer list is only mentioned in
the banner and marked on the Help menu, never put in place without the planner's say."""
from __future__ import annotations

import os
import threading
from typing import Callable, Dict, List, Optional

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QDialog, QHBoxLayout, QLabel, QPushButton, QTableWidget, QTableWidgetItem,
                               QTextBrowser, QVBoxLayout, QWidget)

from rstools import dataupdates
from tpt_qt import APP_TITLE, theme, workers

TITLE = f"{APP_TITLE} - Data updates"
_BUSY = threading.Event()        # a check or an update is running (one at a time, from any window)
ORDER = (dataupdates.CORPUS, dataupdates.SMART, dataupdates.SERVICE_CODES)


class DataWindow(QDialog):
    def __init__(self, window, found: Optional[List[dataupdates.Found]] = None) -> None:
        super().__init__(window)
        self.window_ = window
        self.found: List[dataupdates.Found] = list(found) if found is not None else dataupdates.waiting()
        self.problems: List[str] = []
        self.setWindowTitle(TITLE)
        self.setMinimumSize(680, 600)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(theme.PAGE_PAD, theme.PAGE_PAD, theme.PAGE_PAD, theme.PAGE_PAD)
        lay.setSpacing(theme.GAP)
        self.head = QLabel("")
        self.head.setFont(theme.section_font(self.font()))
        self.head.setAccessibleName("Data updates status")
        self.sub = QLabel("")
        self.sub.setProperty("role", "subtitle")
        self.sub.setWordWrap(True)
        self.sub.setAccessibleName("Data updates details")
        self.table = QTableWidget(len(ORDER), 3)
        self.table.setHorizontalHeaderLabels(["List", "In use", "Newer"])
        self.table.setAccessibleName("Reference lists")
        self.table.verticalHeader().hide()
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.setSelectionMode(QTableWidget.SelectionMode.NoSelection)
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        from tpt_qt.widgets import Form, FileBox, open_files, subheading
        own_head = subheading("Your own copies")
        own_head.setAccessibleName("Your own copies heading")
        own_note = QLabel("Optional: choose a file here to use your own copy of a list in place of the kept one. "
                          "A change applies at once; clear the box to go back.")
        own_note.setProperty("role", "note")
        own_note.setWordWrap(True)
        own = QWidget()
        form = Form(own)
        form.grid.setContentsMargins(0, 0, 0, 0)
        self.own: Dict[str, FileBox] = {}
        for key in ORDER:
            box = FileBox(dataupdates.NAMES[key], lambda: [],
                          open_files(f"Choose your own {dataupdates.NAMES[key]} file", dataupdates.OWN_FILTER[key]))
            box.set_text(dataupdates.own_file(key))
            box.edit.setPlaceholderText(dataupdates.OWN_HINT[key])
            box.edit.editingFinished.connect(lambda k=key: self.choose_own(k))
            box.changed.connect(lambda text, k=key: self._own_typed(k, text))
            form.add_row(dataupdates.NAMES[key], box, optional=True, key=key)
            self.own[key] = box
        self.changes_head = subheading("What changed")
        self.changes_head.setAccessibleName("What changed heading")
        self.changes = QTextBrowser()
        self.changes.setAccessibleName("What changed")
        from tpt_qt.widgets import JobControls
        self.job = JobControls(self.sub, self, "Stop the check after the file being fetched. Nothing is changed.")
        buttons = QHBoxLayout()
        self.check_button = QPushButton("Check now")
        self.update_button = QPushButton("Update")
        self.update_button.setProperty("role", "primary")
        self.page_button = QPushButton("Train service codes on the Marketplace")
        self.page_button.setToolTip("Open the Rail Data Marketplace page with Network Rail's weekly files. Download "
                                    "the newest to your Downloads folder, then press Check now.")
        self.check_button.setToolTip("Look for newer lists now. Nothing is changed until you press Update.")
        self.update_button.setToolTip("Put the newer lists in place. Each is read and checked first.")
        close = QPushButton("Close")
        for b in (self.page_button, self.check_button, self.update_button, close):
            b.setAutoDefault(False)              # (the first button held the focus ring and read as the main one)
        buttons.addWidget(self.page_button)
        buttons.addStretch(1)
        for b in (self.check_button, self.update_button, close):
            buttons.addWidget(b)
        for w in (self.head, self.sub, self.table, own_head, own_note, own, self.changes_head):
            lay.addWidget(w)
        lay.addWidget(self.changes, 1)
        lay.addWidget(self.job)
        lay.addLayout(buttons)
        self.check_button.clicked.connect(self.check)
        self.update_button.clicked.connect(self.apply)
        self.page_button.clicked.connect(self.open_page)
        close.clicked.connect(self.close)
        self.q = workers.SignalQueue()
        self.dispatcher = workers.Dispatcher(self.q, {"checked": self._then_free(self.checked),
                                                      "applied": self._then_free(self.applied),
                                                      "state": self.sub.setText}, self)
        self.running = self.closed_ = False      # (this window's own check or update)
        self.finished.connect(self._closed)
        self.show_state()
        when, last = dataupdates.last_changes()
        self.show_changes(last, f"Last updated {when}." if when else "")
        (self.update_button if self.update_button.isEnabled() else self.check_button).setFocus()

    def _closed(self) -> None:
        """Closed: the window is freed (Help > Data updates... makes a new one), unless its check or update is still
        going: a check is stopped (a download half done is left), an update finishes; either way the window still
        gets the result (the Help menu is marked), and is freed once that has been dealt with."""
        self.closed_ = True
        if self.running:
            self.q.stop()
        else:
            self.deleteLater()

    def _then_free(self, handler: Callable[..., None]) -> Callable[..., None]:
        def run(*args) -> None:
            self.running = False
            handler(*args)
            if self.closed_:
                self.deleteLater()
        return run

    # ------------------------------------------------------------------------------------------------ showing
    def show_state(self) -> None:
        newer = {f.key: f for f in self.found}
        for row, key in enumerate(ORDER):
            f = newer.get(key)
            new = ("" if f is None else f"From {dataupdates.day_text(f.dated)}" if f.dated else "Ready to update")
            for col, text in enumerate((dataupdates.NAMES[key], dataupdates.in_use_text(key), new)):
                item = QTableWidgetItem(text)
                item.setToolTip(f"Used for {dataupdates.USES[key]}." if col == 0 else text)
                self.table.setItem(row, col, item)
        from tpt_qt.widgets import fit_table
        fit_table(self.table, numbers=(), most=420)        # (whole names and dates: never cut short)
        wide = sum(self.table.columnWidth(c) for c in range(3)) + 2 * self.table.frameWidth() + 4
        self.table.setMinimumWidth(wide)
        self.table.setFixedHeight(self.table.horizontalHeader().height() + 2 * self.table.frameWidth()
                                  + sum(self.table.rowHeight(r) for r in range(self.table.rowCount())))
        busy = _BUSY.is_set()
        self.update_button.setEnabled(bool(self.found) and not busy)
        self.check_button.setEnabled(not busy)
        if self.found:
            self.head.setText(dataupdates.first_line(self.found))
            self.sub.setText("Press Update to put them in place. Each is read and checked first; a list that cannot "
                             "be read is left as it was.")
        else:
            self.head.setText("Data updates")
            self.sub.setText("Network Rail's reference lists, kept up to date on this PC. Location codes and berths "
                             "come with your Network Rail open data account; train service codes from a file you "
                             "download from the Rail Data Marketplace.")

    def _own_typed(self, key: str, text: str) -> None:
        """A file chosen with Browse..., or the box emptied with its clear icon, applies at once; a path typed
        applies when the box is left (or Enter)."""
        from tpt_qt.widgets import typing_in
        if not typing_in(self.own[key].edit) or not text.strip():
            self.choose_own(key)

    def choose_own(self, key: str) -> bool:
        """Use the planner's own copy of a list (or, with the box empty, the kept one again), and show it in use."""
        chosen = self.own[key].text()
        if chosen == dataupdates.own_file(key):
            return True
        if chosen and not os.path.isfile(chosen):
            self.sub.setText(f"{dataupdates.NAMES[key]}: that file is not there. Choose the file again, or clear the "
                             "box to use the kept list.")
            return False
        try:
            said = dataupdates.set_own_file(key, chosen)
        except dataupdates.NotThatList as exc:
            self.own[key].set_text(dataupdates.own_file(key))
            self.sub.setText(str(exc))
            return False
        except OSError as exc:
            from rstools import errorlog
            errorlog.note_once("Choosing your own reference file", exc)
            self.sub.setText("The choice could not be kept: the settings folder cannot be written. Check it is not "
                             "read-only, then try again.")
            return False
        self.show_state()
        self.sub.setText(said)
        return True

    def show_changes(self, changes: List[dataupdates.Change], heading: str = "") -> None:
        text = dataupdates.summary_text(changes)
        if heading:
            text = heading + ("\n\n" + text if text else "")
        self.changes.setPlainText(text or "No updates have been put in place on this PC yet.")

    def _busy(self, on: bool, text: str = "", stoppable: bool = False) -> None:
        if on:
            self.q.reset()
            self.job.begin(self.q, text)
            self.job.stop.setVisible(stoppable)          # (an update reads and moves files here: it is not stopped)
        else:
            self.job.end()
        self.check_button.setEnabled(not on)
        self.update_button.setEnabled(not on and bool(self.found))

    # ------------------------------------------------------------------------------------------------ actions
    def check(self) -> None:
        if _BUSY.is_set():
            return
        from rstools.livefeed import account
        _BUSY.set()
        self.running = True
        self._busy(True, "Checking for newer lists...", stoppable=True)
        q = self.q
        email, password = account.load()

        def work() -> None:
            try:
                found, problems = dataupdates.check(email, password, stop=lambda: q.stopping,
                                                    progress=lambda t: q.put(("state", t)))
            except Exception as exc:                     # shown (own words), else in the error log
                found, problems = [], [workers.problem(exc)]
            finally:
                _BUSY.clear()
            q.put(("checked", found, problems))
        workers.start(work, "tpt-data-check")

    def checked(self, found: List[dataupdates.Found], problems: List[str]) -> None:
        stopped = self.q.stopping
        self._busy(False)
        if stopped:                                      # (nothing recorded: the last check's finds still wait)
            self.found = dataupdates.waiting()
            self.show_state()
            mark(self.window_, bool(self.found))
            self.head.setText("Check stopped")
            self.sub.setText("Nothing was changed. Press Check now to look again.")
            return
        self.found = list(found)
        self.show_state()
        mark(self.window_, bool(found))
        if not found:
            self.head.setText("Some lists could not be checked" if problems else "Every list is up to date")
            self.sub.setText("Nothing newer was found." + ("" if problems else " For train service codes, download "
                             "the newest file from the Marketplace to your Downloads folder, then check again."))
        if problems:
            self.sub.setText(" ".join(problems))

    def apply(self) -> None:
        if _BUSY.is_set() or not self.found:
            return
        _BUSY.set()
        self.running = True
        self._busy(True, "Putting the newer lists in place...")
        q, found = self.q, list(self.found)

        def work() -> None:
            try:
                changes, problems = dataupdates.apply(found, progress=lambda t: q.put(("state", t)))
            except Exception as exc:                     # shown (own words), else in the error log
                changes, problems = [], [workers.problem(exc)]
            finally:
                _BUSY.clear()
            q.put(("applied", changes, problems))
        workers.start(work, "tpt-data-apply")

    def applied(self, changes: List[dataupdates.Change], problems: List[str]) -> None:
        self._busy(False)
        self.found = dataupdates.waiting()
        self.show_state()
        mark(self.window_, bool(self.found))
        if changes:
            self.head.setText(dataupdates.updated_line(changes))
            self.sub.setText("The new lists are used from now on. Live trains uses them the next time it is "
                             "switched on.")
            self.show_changes(changes)
        if problems:
            self.sub.setText(" ".join(problems))

    def open_page(self) -> None:
        from tpt_qt.dialogs import open_url
        open_url(dataupdates.MARKETPLACE_PAGE)


def mark(window, waiting: bool) -> None:
    """Mark (or unmark) Help > Data updates on the main window."""
    marker = getattr(window, "mark_new_data", None)
    if callable(marker):
        marker(waiting)


def open_data_updates(window, found: Optional[List[dataupdates.Found]] = None) -> DataWindow:
    """Help > Data updates (or the banner's Update...): the window, one at a time."""
    from tpt_qt.widgets import alive
    win = getattr(window, "data_win", None)
    if isinstance(win, DataWindow) and alive(win) and win.isVisible():
        if found is not None:
            win.found = list(found)
            win.show_state()
        win.raise_()
        win.activateWindow()
        return win
    win = DataWindow(window, found)
    window.data_win = win
    win.show()
    return win


def startup_check(window) -> None:
    """At start-up, when Settings > Updates allows: newer lists from the last check, or from a check made now when
    the last was about a day ago, are mentioned in the banner and marked on the Help menu. Offline, quiet."""
    if not getattr(window.opts, "check_data_updates", True) or _BUSY.is_set():
        return
    q = workers.SignalQueue()

    def found(got: List[dataupdates.Found]) -> None:
        mark(window, bool(got))
        if got and not window.banner.isVisible():       # (a newer version of the app is said first)
            window.banner.say(dataupdates.first_line(got), "Update...", lambda: open_data_updates(window, got))

    def checked() -> None:
        """The start-up check has ended (found or not): a Data updates window opened meanwhile, which greyed Check
        now and Update while it ran, is shown as it is now."""
        from tpt_qt.widgets import alive
        win = getattr(window, "data_win", None)
        if isinstance(win, DataWindow) and alive(win) and win.isVisible():
            win.show_state()
    window.data_dispatcher = workers.Dispatcher(q, {"found": found, "checked": checked}, window)

    def work() -> None:
        try:
            got = dataupdates.waiting()
            if not got and dataupdates.due():
                from rstools.livefeed import account
                email, password = account.load()
                _BUSY.set()
                try:
                    got, _problems = dataupdates.check(email, password, stop=lambda: q.stopping)
                finally:
                    _BUSY.clear()
            q.put(("found", got))
        except Exception:                                # offline / no access: quiet at start-up
            from rstools import errorlog
            errorlog.write("Data updates check at start-up: " + errorlog.format_exc())
        finally:
            q.put(("checked",))
    from PySide6.QtWidgets import QApplication
    app = QApplication.instance()
    if app is not None:                                 # (closing the app ends the check, never waits for it)
        app.aboutToQuit.connect(q.stop)
    workers.start(work, "tpt-data-startup")
