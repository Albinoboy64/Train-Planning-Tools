"""Settings: the pages down the left in groups (styled as the main window's navigation), under a search that finds
them by the settings on them (rstools.settings_find), the chosen page on the right, its sections in cards. A change
applies at once; only the account and keys, the GitHub token and the lists have a Save, and a line under each page's
name says which.
General (theme, text size, the output folder, notices, recent files, Imported files), Updates, Accounts and keys,
File limits, the settings lists (fleet data, depots, stabling locations, corridors, track map names), each list in a
table that draws only the rows in view, Berthing locations, Berthing notes and Rules. F1 opens
the user guide at the page's section. The lists, their checks, words and files are the backend's (rstools.list_pages,
rstools.table_rows, rstools.limits_edit, rstools.berthing.sets and notes, rstools.rules)."""
from __future__ import annotations

import os
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

from PySide6.QtCore import QEvent, QItemSelection, QItemSelectionModel, QModelIndex, Qt, QTimer
from PySide6.QtGui import QKeySequence, QShortcut, QStandardItem, QStandardItemModel
from PySide6.QtWidgets import (QAbstractItemView, QApplication, QButtonGroup, QCheckBox, QComboBox, QCompleter, QDialog,
                               QFileDialog, QGridLayout, QGroupBox, QHBoxLayout, QInputDialog, QLabel, QLineEdit,
                               QListWidget, QListWidgetItem, QMessageBox, QPlainTextEdit, QPushButton, QRadioButton,
                               QStackedWidget, QTableView, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget)

from rstools.plainerror import sentence
from rstools.filetypes import dialog_filter
from rstools.naming import plural
from rstools.palette import TEXT_SIZES
from rstools.run_texts import SETTINGS_GROUPS, SETTINGS_PAGES, settings_saving
from rstools.table_rows import shown_heading
from tpt_qt import APP_TITLE, theme, workers
from tpt_qt.paste_rows import PASTE, PASTE_TIP, PasteRows
from tpt_qt.widgets import count_suffix
from tpt_qt.widgets import (ACCOUNTS_PAGE, FittedColumns, FlowLayout, Form, JobControls, LabelColumn, Pills,
                            SteadyScroll, WebLink, ask_save, card, sure, note, search_box, set_enabled, set_warn,
                            typing_in)

START_PIN = "right-click TrainPlanningTools.exe in its folder and choose Pin to Start"
TITLE = f"{APP_TITLE} - Settings"
ACCOUNTS = ACCOUNTS_PAGE           # 'Accounts and keys' (was 'Live data' before 4.37)
PAGES = SETTINGS_PAGES             # the pages down the left, in order
CHART_TYPES = ("SNGX", "TLGN")
NOTE_MOST = 640                     # px: a note wraps at this width
EDGE = theme.PAGE_PAD - 2           # px: from every page's cards and tables to the window's own edge (2)
USUAL_SIZE = (1090, 660)            # px: wide enough for every column of Fleet data
LEAST_SIZE = (640, 420)             # px: a remembered size is never smaller
SAVED_PLACEHOLDER = "Saved (type to change it)"
FOLDER_NEXT = "Check the app's folder is not read-only (or move the app to a folder of your own), then save again."


def _owner(name: str) -> str:
    """A product's name as an owner: Incidents' page, Indicator's page."""
    return f"{name}'" if name.endswith("s") else f"{name}'s"


def _note(text: str = "") -> QLabel:
    label = note(text)
    label.setMaximumWidth(NOTE_MOST)
    return label


def _frame(page: QWidget, scroll: bool = True) -> Tuple[QVBoxLayout, QHBoxLayout]:
    """A page's body (its cards, in a scroll area when `scroll`, so a tall page never makes the window taller than
    the screen) and its foot (Save on the right, kept in view)."""
    outer = QVBoxLayout(page)
    outer.setContentsMargins(0, 0, 0, 0)
    outer.setSpacing(theme.CARD_GAP)
    if scroll:
        area = SteadyScroll(page, EDGE)                       # (the scroll bar stands in the margin beside the cards)
        area.setObjectName("settingsScroll")
        inner = QWidget()
        inner.setObjectName("settingsBody")
        body = QVBoxLayout(inner)
        body.setContentsMargins(0, 0, EDGE, 0)
        area.inside = body
        area.setWidget(inner)
        outer.addWidget(area, 1)
    else:
        body = QVBoxLayout()
        body.setContentsMargins(0, 0, EDGE, 0)
        outer.addLayout(body, 1)
    body.setSpacing(theme.CARD_GAP)
    foot = QHBoxLayout()
    foot.setContentsMargins(0, 0, EDGE, 0)
    foot.setSpacing(theme.GAP)
    outer.addLayout(foot)
    return body, foot


def _vcard(title: str) -> Tuple[QGroupBox, QVBoxLayout]:
    """A card with its rows one under another (the look's spacing: widgets.card_layout)."""
    from tpt_qt.widgets import card_layout
    box = card(title)
    lay = QVBoxLayout(box)
    card_layout(lay)
    return box, lay


def _stamp(*paths: str) -> tuple:
    """Each file's time, size and ID: another one later says that something else has written it. The ID is another when
    a file is replaced, as every save here does: two saves in one tick of Windows' clock have the same time (5.0.52)."""
    out = []
    for path in paths:
        try:
            st = os.stat(path)
            out.append((st.st_mtime_ns, st.st_size, st.st_ino))
        except OSError:
            out.append((0, 0, 0))
    return tuple(out)


def _changed_outside(parent: QWidget, name: str) -> str:
    """A list being saved was changed by something else since it was shown (Excel, usually): 'save' the rows on the
    page over it, show the 'file' as it is now, or 'cancel'."""
    box = QMessageBox(QMessageBox.Icon.Warning, TITLE, f"The file behind {name} has changed since it was shown here, "
                      "for example in Excel.\n\nSave this page's rows in place of those changes, or show the changed "
                      "list and lose the changes made here?", parent=parent)
    save = box.addButton("Save this page's rows", QMessageBox.ButtonRole.AcceptRole)
    show = box.addButton("Show the changed list", QMessageBox.ButtonRole.DestructiveRole)
    cancel = box.addButton(QMessageBox.StandardButton.Cancel)
    box.setDefaultButton(cancel)
    box.exec()
    return "save" if box.clickedButton() is save else "file" if box.clickedButton() is show else "cancel"


def _refused(parent: QWidget, found: Sequence[str], most: int = 8) -> None:
    """The rows that stop a list being saved, the first few named."""
    more = f"\n\n{plural(len(found) - most, 'more problem')} not listed." if len(found) > most else ""
    QMessageBox.warning(parent, TITLE, "The list was not saved. Put these right first:\n\n"
                        + "\n".join(found[:most]) + more)


def _wrapping(foot: QHBoxLayout) -> FlowLayout:
    """A list page's row buttons, at the left of its foot: onto a second line in a narrow window with large text."""
    holder = QWidget()
    lay = FlowLayout(holder, theme.GAP, tall=True, between=theme.GAP)
    foot.addWidget(holder, 1)
    return lay


def _save_button(slot) -> QPushButton:
    save = QPushButton("Save")
    save.setProperty("role", "primary")
    save.clicked.connect(slot)
    return save


class GeneralPage(QWidget):
    def __init__(self, window) -> None:
        super().__init__()
        from rstools.palette import MODES, TEXT_SIZES
        self.window_ = window
        body, _foot = _frame(self)
        labels = LabelColumn()
        look = card("Appearance")
        form = Form(look, labels)
        self.theme_group, self.size_group = QButtonGroup(self), QButtonGroup(self)
        for group, items, current, setting in ((self.theme_group, [(k, v) for k, v in MODES.items()],
                                                window.opts.theme, "theme"),
                                               (self.size_group, [(k, v[0]) for k, v in TEXT_SIZES.items()],
                                                window.opts.text_size, "text_size")):
            row = QWidget()
            row_lay = QHBoxLayout(row)
            row_lay.setContentsMargins(0, 0, 0, 0)
            for key, label in items:
                b = QRadioButton(label)
                b.setChecked(key == current)
                b.toggled.connect(lambda on, k=key, s=setting: on and getattr(window.opts, s) != k
                                  and window.do(s, k))
                b.setProperty("key", key)
                group.addButton(b)
                row_lay.addWidget(b)
            row_lay.addStretch(1)
            form.add_row("Theme" if setting == "theme" else "Text size", row,
                         key=setting)
        body.addWidget(look)
        outputs = card("Outputs")
        out_form = Form(outputs, labels)
        from tpt_qt.widgets import FileBox, open_folder
        self._root_asking, self._root_refused = False, "?"        # (the folder said No to; "?": none)
        self._backup_asking, self._backup_refused = False, "?"
        self.output_root = FileBox("Save outputs to", self._recent_folders,
                                   open_folder("Choose the folder to save outputs to"))
        self.output_root.set_text(window.opts.output_root)
        self.output_root.edit.setPlaceholderText("Downloads")
        self.output_root.edit.editingFinished.connect(self._apply_root)
        self.output_root.changed.connect(self._root_typed)
        out_form.add_row("Save outputs to", self.output_root, key="output_root")
        out_form.add_note("Every tool saves its outputs, reports and exports here, unless its own Output card names "
                          "another folder. Left blank, they go to Downloads.").setMaximumWidth(NOTE_MOST)
        self.root_note = out_form.add_note()
        self.root_note.setAccessibleName("Output folder status")
        body.addWidget(outputs)
        self.ticks: Dict[str, QCheckBox] = {}
        runs, runs_lay = _vcard("When a run finishes")
        files, files_lay = _vcard("Files brought in")
        for key, text, holder in (("open_when_done", "Open outputs when finished", runs_lay),
                                  ("notify_done", "Show a notification when a run finishes in the background",
                                   runs_lay),
                                  ("recent_full_path", "Show full paths in the file boxes' lists", files_lay),
                                  ("keep_imported", "Keep a copy of each file brought in (Imported files),\n"
                                                    "so remembered files still open after the original is moved",
                                   files_lay)):
            tick = QCheckBox(text)
            tick.setChecked(bool(getattr(window.opts, key)))
            tick.toggled.connect(lambda on, k=key: window.set_option(k, bool(on)))
            self.ticks[key] = tick
            holder.addWidget(tick)
        changed = getattr(window, "option_changed", None)
        if changed is not None:                          # (the Settings menu, or a tool's tick, changed one)
            changed.connect(self._follow)
        clear = QPushButton("Clear remembered inputs...")
        clear.clicked.connect(lambda: window.do("clear_remembered"))
        files_lay.addSpacing(theme.GAP // 2)
        files_lay.addWidget(clear, 0, Qt.AlignmentFlag.AlignLeft)
        files_lay.addWidget(_note("Empties the files, folders, names, stations and locations filled in from earlier "
                                  "runs. Colours, options and saved settings are kept."))
        body.addWidget(self._backups_card(labels))
        start, start_lay = _vcard("Opening the app")
        self._shortcut_row(start_lay)
        start_lay.addWidget(_note("To open the app from the Start menu, " + START_PIN + "."))
        for c in (runs, files, start):
            body.addWidget(c)
        body.addStretch(1)

    def _shortcut_row(self, lay: QVBoxLayout) -> None:
        """Add a desktop shortcut, with what came of it beside it (rstools.shortcut)."""
        from rstools import shortcut, updater
        self.shortcut_button = QPushButton(shortcut.BUTTON)
        self.shortcut_button.setToolTip(shortcut.TIP)
        self.shortcut_button.clicked.connect(self.add_shortcut)
        set_enabled(self.shortcut_button, bool(updater.running_exe()), shortcut.NO_APP)
        lay.addWidget(self.shortcut_button, 0, Qt.AlignmentFlag.AlignLeft)
        self.shortcut_note = _note("")
        self.shortcut_note.setAccessibleName("Desktop shortcut status")
        self.shortcut_note.hide()
        lay.addWidget(self.shortcut_note)
        self.q = workers.SignalQueue()
        self.dispatcher = workers.Dispatcher(self.q, {"shortcut": self._shortcut_made}, self)

    def add_shortcut(self) -> None:
        """The shortcut made on a helper thread: a desktop kept on a server can be slow to answer."""
        from rstools import shortcut
        self.shortcut_button.setEnabled(False)
        workers.run_job(self.q, "shortcut", lambda log: shortcut.add())

    def _shortcut_made(self, result, error: str) -> None:
        done, said = result or (False, error)
        self.shortcut_button.setEnabled(True)
        set_warn(self.shortcut_note, not done)
        self.shortcut_note.setText(said)
        self.shortcut_note.show()

    def _backups_card(self, labels) -> QWidget:
        """Daily backups (rstools/backup.py): a folder, off while it is blank; Restore from a backup..."""
        from tpt_qt.widgets import FileBox, open_folder
        box = card("Backups")
        form = Form(box, labels)
        self.backup_folder = FileBox("Back up daily to", lambda: [], open_folder("Choose the folder for backups"))
        self.backup_folder.set_text(self.window_.opts.backup_folder)
        self.backup_folder.edit.setPlaceholderText("No backups")
        self.backup_folder.edit.editingFinished.connect(self._apply_backup)
        self.backup_folder.changed.connect(self._backup_typed)
        form.add_row("Back up daily to", self.backup_folder, key="backup_folder")
        form.add_note("Once a day while the app is open, your settings and lists, the signalling Live trains has "
                      "learned and the running record are copied to this folder (for example one in OneDrive), and "
                      "the last 7 copies kept. Passwords and keys are never copied.").setMaximumWidth(NOTE_MOST)
        self.backup_note = form.add_note()
        self.backup_note.setAccessibleName("Backup status")
        self.backup_button = QPushButton("Back up now")
        self.backup_button.setToolTip("Make today's backup now, in place of one made earlier today.")
        self.backup_button.clicked.connect(self.back_up_now)
        restore = QPushButton("Restore from a backup...")
        restore.setToolTip("Bring back all or chosen parts of a backup, from this PC or your other one.")
        restore.clicked.connect(self.restore_backup)
        self.undo_button = QPushButton("Undo the last restore...")
        self.undo_button.setToolTip("Put back the files the last restore replaced. It asks first.")
        self.undo_button.clicked.connect(self.undo_restore)
        row = QWidget()
        buttons = FlowLayout(row, theme.GAP, tall=True, between=theme.GAP)      # (Extra large text at 880 px)
        for b in (self.backup_button, restore, self.undo_button):
            buttons.add(b)
        form.add_full(row, under_label=True)
        watch = getattr(self.window_, "backup_watch", None)
        if watch is not None:
            watch.done.connect(self._backed_up)
        self._show_last_backup()
        return box

    def _show_last_backup(self) -> None:
        """The last backup's day and time, or why today's was not made; the buttons that can be used."""
        from rstools import backup
        from tpt_qt.widgets import set_warn
        folder = (self.window_.opts.backup_folder or "").strip()
        watch = getattr(self.window_, "backup_watch", None)
        problem = watch.problem if watch is not None and folder else ""
        last = backup.last_text(folder)
        set_warn(self.backup_note, bool(problem))
        self.backup_note.setText(f"Today's backup was not made. {problem} {last}".strip() if problem else last)
        self.backup_button.setEnabled(bool(folder))
        self.undo_button.setEnabled(backup.last_restore() is not None)

    def _backed_up(self, _problem: str) -> None:
        from tpt_qt.widgets import alive
        if alive(self):
            self._show_last_backup()

    def back_up_now(self) -> None:
        watch = getattr(self.window_, "backup_watch", None)
        if self._apply_backup() and watch is not None and self.window_.opts.backup_folder:
            self._backing_up(watch, now=True)

    def _backing_up(self, watch: Any, now: bool = False) -> None:
        """Today's backup made (when due, or `now`), its result shown here."""
        from tpt_qt.widgets import set_warn
        watch.check(now=now)
        if watch.busy:
            self.backup_button.setEnabled(False)          # (until it is made: _show_last_backup)
            set_warn(self.backup_note, False)
            self.backup_note.setText("Backing up...")

    def _backup_typed(self, text: str) -> None:
        """A folder chosen with Browse... applies at once, a typed one when the box is left (or Enter)."""
        if text.strip() != self._backup_refused:
            self._backup_refused = "?"
        if not typing_in(self.backup_folder.edit):
            self._apply_backup()

    def _apply_backup(self) -> bool:
        from tpt_qt.widgets import set_warn
        folder = self.backup_folder.text()
        if folder == (self.window_.opts.backup_folder or "").strip():
            self._backup_refused = "?"
            return True
        if self._backup_asking or folder == self._backup_refused:   # (as _apply_root: asked once for each folder)
            return False
        if folder and not os.path.isdir(folder):
            problem = self._make_backup_folder(folder)
            if problem:
                self._backup_refused = folder
                set_warn(self.backup_note, True)
                self.backup_note.setText(problem)
                return False
        self._backup_refused = "?"
        set_warn(self.backup_note, False)
        if not self.window_.set_option("backup_folder", folder):
            set_warn(self.backup_note, True)
            self.backup_note.setText("The folder could not be kept: the settings folder cannot be written. "
                                     + FOLDER_NEXT)
            return False
        watch = getattr(self.window_, "backup_watch", None)
        if watch is not None:
            watch.problem = ""                            # (of the folder used before)
            watch.start()
        self._show_last_backup()
        if watch is not None and folder:
            self._backing_up(watch)                       # (the first is made at once, so it is seen to work)
        return True

    def _make_backup_folder(self, folder: str) -> str:
        """A backup folder that is not there yet is offered to be made, as an output folder is ('' once it is there,
        else what the note says)."""
        from rstools.fsutil import check_output_folder, make_output_folder, no_folder
        blank = "no backups"
        verdict, message = check_output_folder(folder, blank)
        if verdict == "ask":
            self._backup_asking = True
            try:
                if QMessageBox.question(self, TITLE, message) == QMessageBox.StandardButton.Yes:
                    return make_output_folder(folder, blank).replace(f":\n{folder}\n\n", ". ")
            finally:
                self._backup_asking = False
        return no_folder(folder, blank)

    def restore_backup(self) -> None:
        from tpt_qt.backup_ui import restore_dialog
        restore_dialog(self.window_, self)
        self._show_last_backup()

    def undo_restore(self) -> None:
        from tpt_qt.backup_ui import undo_dialog
        undo_dialog(self.window_, self)
        self._show_last_backup()

    def _recent_folders(self) -> List[str]:
        """Folders outputs went to lately (Recent outputs' folders), for the box's list."""
        seen: List[str] = []
        for path in self.window_.opts.recent_outputs or []:
            folder = os.path.dirname(path) if os.path.splitext(path)[1] else path
            if folder and folder not in seen and os.path.isdir(folder):
                seen.append(folder)
        return seen[:8]

    def _root_typed(self, text: str) -> None:
        """A folder chosen with Browse..., or the box emptied with its clear icon, applies at once; typing applies
        when the box is left (or Enter)."""
        if text.strip() != self._root_refused:
            self._root_refused = "?"
        if not typing_in(self.output_root.edit) or not text.strip():
            self._apply_root()

    def _apply_root(self) -> bool:
        """Settings > General's 'Save outputs to': kept when it is blank (Downloads) or a folder on this PC, one that
        is not there yet once the planner says to make it (as a tool page asks); else the note says why and the
        folder in use stays."""
        from rstools.fsutil import check_output_folder, make_output_folder
        from tpt_qt.widgets import set_warn
        folder = self.output_root.text()
        if folder == (self.window_.opts.output_root or "").strip():
            self._root_refused = "?"
            set_warn(self.root_note, False)
            self.root_note.setText("")
            return True
        if self._root_asking or folder == self._root_refused:      # (the question itself takes the box's focus; a
            return False                                           # folder said No to is not asked about again)
        verdict, message = check_output_folder(folder)
        if verdict == "ask":
            self._root_asking = True
            try:
                made = QMessageBox.question(self, TITLE, message) == QMessageBox.StandardButton.Yes
            finally:
                self._root_asking = False
            problem = make_output_folder(folder) if made else ""
            if problem:
                QMessageBox.warning(self, TITLE, problem)
            verdict = "ok" if made and not problem else "refuse"
        if verdict != "ok":
            self._root_refused = folder
            set_warn(self.root_note, True)
            self.root_note.setText("That folder could not be found on this PC. Choose another, or leave the box "
                                   "empty for Downloads.")
            return False
        set_warn(self.root_note, False)
        self.root_note.setText("")
        if not self.window_.set_option("output_root", folder):
            set_warn(self.root_note, True)
            self.root_note.setText("The folder could not be kept: the settings folder cannot be written. "
                                   + FOLDER_NEXT)
            return False
        return True

    def _follow(self, key: str) -> None:
        from tpt_qt.widgets import alive
        if not alive(self):
            return
        if key == "output_root" and self.output_root.text() != self.window_.opts.output_root:
            self.output_root.set_text(self.window_.opts.output_root)
        if key in self.ticks:
            self.ticks[key].setChecked(bool(getattr(self.window_.opts, key)))
        group = {"theme": self.theme_group, "text_size": self.size_group}.get(key)
        for b in (group.buttons() if group is not None else []):
            if b.property("key") == getattr(self.window_.opts, key):
                b.setChecked(True)


class UpdatesPage(QWidget):
    """Checking for updates at start-up, a check now, and the optional GitHub access token (for a private copy of
    the repository), kept encrypted for the Windows login (rstools.updater.protect)."""

    def __init__(self, window) -> None:
        super().__init__()
        from rstools import updater
        self.window_ = window
        body, _foot = _frame(self)
        checks, checks_lay = _vcard("Automatic checks")
        self.at_start = QCheckBox("Check for updates when the app starts")
        self.at_start.setChecked(bool(window.opts.check_updates))
        self.at_start.toggled.connect(lambda on: window.set_option("check_updates", bool(on)))
        checks_lay.addWidget(self.at_start)
        self.data_at_start = QCheckBox("Check for data updates when the app starts (about once a day)")
        self.data_at_start.setToolTip("Network Rail's location codes, berths and train service codes, kept up to "
                                      "date on this PC (Help > Data updates).")
        self.data_at_start.setChecked(bool(window.opts.check_data_updates))
        self.data_at_start.toggled.connect(lambda on: window.set_option("check_data_updates", bool(on)))
        checks_lay.addWidget(self.data_at_start)
        now = QPushButton("Check for updates now...")
        now.clicked.connect(window.check_for_updates)
        data_now = QPushButton("Data updates...")
        data_now.clicked.connect(window.open_data_updates)
        row = QHBoxLayout()
        row.addWidget(now)
        row.addWidget(data_now)
        row.addStretch(1)
        checks_lay.addSpacing(theme.GAP // 2)
        checks_lay.addLayout(row)
        body.addWidget(checks)
        token_card = card("GitHub access token")
        form = Form(token_card)
        self.token = QLineEdit(updater.unprotect(window.opts.github_token))
        self.token.setEchoMode(QLineEdit.EchoMode.Password)
        self.token.setAccessibleName("GitHub access token")
        self.token.setMinimumWidth(320)
        save = QPushButton("Save token")
        save.setProperty("role", "primary")
        save.clicked.connect(self.save)
        form.add_row("Access token", self.token, save, optional=True)
        form.add_note("Not needed for updates from the public project page. Add one only for a private copy of the "
                      "repository: a fine-grained token with read-only 'Contents' access to "
                      f"{updater.REPO}. It is stored encrypted for your Windows login; clear the box and save to "
                      "remove it.").setMaximumWidth(NOTE_MOST)
        self.status = form.add_note()
        self.status.setAccessibleName("Token status")
        body.addWidget(token_card)
        body.addStretch(1)

    def save(self) -> None:
        from rstools import updater
        text = self.token.text().strip()
        if not self.window_.set_option("github_token", updater.protect(text)):
            self.status.setText("The token could not be saved. Check the settings folder can be written to, then "
                                "try again.")
            return
        self.status.setText("Token saved." if text else "Token removed.")


class AccountsPage(QWidget):
    """Settings > Accounts and keys, in a card for each thing that uses them: the planner's own Network Rail open data
    account (Live trains and the reference files Help > Data updates fetches; rstools.livefeed.account: the password
    kept with Windows' protection), with a test of the connection, Live trains' days of real times to keep and its
    signalling tables; the HSP key (Check delays for chosen services); the Knowledgebase keys (data on the network).
    The account and keys are kept with Save; the days and the tables apply at once. The reference files themselves
    are chosen in Help > Data updates."""

    TEST_SECS = 20

    def __init__(self, window) -> None:
        super().__init__()
        from rstools.livefeed import account
        self.window_ = window
        body, foot = _frame(self)
        email, password = account.load()
        labels = LabelColumn()
        acct = card("Network Rail open data account")
        form = Form(acct, labels)
        self.email = QLineEdit(email)
        self.email.setAccessibleName("Account email")
        self.email.setMinimumWidth(320)
        self.password = QLineEdit()
        self.password.setEchoMode(QLineEdit.EchoMode.Password)
        self.password.setAccessibleName("Account password")
        self.password.setPlaceholderText(SAVED_PLACEHOLDER if password else "")
        form.add_row("Email", self.email)
        form.add_row("Password", self.password)
        self.test_button = QPushButton("Test the connection")
        self.test_button.setToolTip("Connect to Network Rail with this account for a moment and say what it answered.")
        self.test_button.clicked.connect(self.test)
        row = QWidget()
        buttons = QHBoxLayout(row)
        buttons.setContentsMargins(0, 0, 0, 0)
        buttons.addWidget(self.test_button)
        buttons.addStretch(1)
        form.add_full(row, under_label=True)
        form.add_note(
            "Used by Live trains, which shows real trains now on the track map's network and track diagrams, and by "
            "Help > Data updates, which fetches Network Rail's reference files (SMART and CORPUS) with it. It is your "
            "own free Network Rail open data account, with the TD, train movements, VSTP and SCHEDULE feeds switched "
            "on for it. The password is kept protected for your Windows login and is only sent to Network Rail. "
            "Network Rail's live feeds connect without encryption, so give this account a password you use nowhere "
            "else.").setMaximumWidth(NOTE_MOST)
        form.add_full(WebLink("Sign up for a Network Rail open data account", account.SIGN_UP), under_label=True)
        from PySide6.QtWidgets import QSpinBox
        self.days = QSpinBox()
        self.days.setRange(1, 3650)
        self.days.setValue(account.keep_days())
        count_suffix(self.days, "day")
        self.days.setAccessibleName("Days of real train times to keep")
        self.days.setMaximumWidth(120)
        self.days.setKeyboardTracking(False)             # (a number typed applies when Enter or Tab ends it)
        self.days.valueChanged.connect(lambda _v: self.keep_days())
        form.add_row("Keep real times for", self.days, key="days")
        from rstools.livefeed import runrecord
        from tpt_qt.widgets import CappedLabel
        self.record = CappedLabel(runrecord.in_words())       # (a plain label's last line was cut off)
        self.record.setWordWrap(True)
        self.record.setAccessibleName("Two-year running record")
        form.add_row("Running record", self.record)      # (across its column: a widest width made it narrow)
        self.tables = QLabel("")
        self.tables.setAccessibleName("Signalling tables added")
        add_tables = QPushButton("Add tables...")
        add_tables.setToolTip("Network Rail's signalling (S-class) tables for train describer areas: an area's "
                              "Open Rail Data wiki page saved from the browser, or text with one line for each bit, "
                              "e.g. XA0D:3 R505A(M).")
        add_tables.clicked.connect(self.add_tables)
        self.remove_tables_button = QPushButton("Remove all tables...")
        self.remove_tables_button.setToolTip("Remove every signalling table added. Live trains goes on learning "
                                             "signals itself.")
        self.remove_tables_button.clicked.connect(self.remove_tables)
        holder = QWidget()
        tables = QHBoxLayout(holder)
        tables.setContentsMargins(0, 0, 0, 0)
        tables.addWidget(self.tables, 1)
        tables.addWidget(add_tables)
        tables.addWidget(self.remove_tables_button)
        form.add_row("Signalling tables", holder, key="tables")
        form.add_note(
            "Real train times are kept on this PC only, one file a day, for the days set here. Signalling tables say "
            "what each bit of an area's signalling data means (Network Rail's S-class definitions, as the Open Rail "
            "Data wiki lists some areas): Live trains shows those signals from the table and learns the rest itself. "
            "Both apply at once.").setMaximumWidth(NOTE_MOST)
        body.addWidget(acct)

        hsp = card("HSP key")
        form = Form(hsp, labels)
        self.hsp_key = QLineEdit()
        self.hsp_key.setEchoMode(QLineEdit.EchoMode.Password)
        self.hsp_key.setAccessibleName("Rail Data Marketplace key for HSP")
        self.hsp_key.setPlaceholderText(SAVED_PLACEHOLDER if account.hsp_key() else
                                        "Consumer key from HSP's API access page")
        form.add_row("HSP key", self.hsp_key, optional=True)
        form.add_note(
            "Used by Timing Tools' delay, change, crowding and robustness checks: your own Rail Data "
            "Marketplace key for Historical Service Performance (HSP). Subscribe to HSP at raildata.org.uk and copy "
            "the Consumer key from its API access page. It is kept protected for your Windows login and is only "
            "sent to the Rail Data Marketplace.").setMaximumWidth(NOTE_MOST)
        form.add_full(WebLink("Rail Data Marketplace", account.MARKETPLACE), under_label=True)
        body.addWidget(hsp)

        keys = card("Knowledgebase keys")
        form = Form(keys, labels)
        from rstools.mapdata.kb import PRODUCTS
        self.kb_boxes: Dict[str, Tuple[QLineEdit, QLineEdit]] = {}
        names = {"incidents": "Incidents", "stations": "Stations", "status": "Service status"}
        for product, name in PRODUCTS.items():
            url_box = QLineEdit(account.kb_url(product))
            url_box.setAccessibleName(f"Address of {name}")
            owner = _owner(name)
            url_box.setPlaceholderText(f"https://... from {owner} specification page")
            key_box = QLineEdit()
            key_box.setEchoMode(QLineEdit.EchoMode.Password)
            key_box.setAccessibleName(f"Rail Data Marketplace key for {name}")
            key_box.setPlaceholderText(SAVED_PLACEHOLDER if account.kb_key(product) else
                                       f"Consumer key from {owner} API access page")
            form.add_row(f"{names[product]} address", url_box, optional=True)
            form.add_row(f"{names[product]} key", key_box, optional=True)
            self.kb_boxes[product] = (url_box, key_box)
        form.add_note(
            "Used by the track map's data on the network: engineering works, station details and operators' service "
            "status, from National Rail's Knowledgebase feeds. Subscribe to each at raildata.org.uk (Knowledgebase "
            "Incidents, Knowledgebase Stations, Knowledgebase National Service Indicator), then copy its address and "
            "Consumer key from the product's pages. The keys are kept the same way as the HSP key."
        ).setMaximumWidth(NOTE_MOST)
        form.add_full(WebLink("Rail Data Marketplace", account.MARKETPLACE), under_label=True)
        body.addWidget(keys)
        body.addWidget(self._exchange_card(labels))
        body.addWidget(self._sharing_card(labels))
        body.addStretch(1)
        self.status = _note("")
        self.status.setAccessibleName("Accounts and keys status")
        forget = QPushButton("Forget the account and keys...")      # (every card's, so beside Save and in none of them)
        forget.setToolTip("Remove the saved Network Rail open data account, HSP and Knowledgebase keys, and the file "
                          "exchange's GitHub keys and passphrase from this PC. The days to keep and the signalling "
                          "tables stay.")
        forget.clicked.connect(self.forget)
        foot.addWidget(forget, 0, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignBottom)
        foot.addWidget(self.status, 1)
        save = _save_button(self.save)
        save.setToolTip("Keep the account, the HSP key and the Knowledgebase addresses and keys typed here.")
        foot.addWidget(save, 0, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignBottom)
        self._test: Optional[object] = None             # rstools.livefeed.stomp.Client while a test runs
        self.dirty = False                              # (the account or a key typed and not saved yet)
        for box in (self.email, self.password, self.hsp_key, *(b for pair in self.kb_boxes.values() for b in pair),
                    self.ex_repo, self.ex_key, self.ex_pass, self.learn_repo, self.learn_key):
            box.textEdited.connect(self._typed)
        self.ex_side.currentIndexChanged.connect(lambda _i: self._typed())
        self.ex_work.toggled.connect(lambda _on: self._typed())
        self.learn_on.toggled.connect(lambda _on: self._typed())
        self._show_tables()
        self._asked_exchange = False                    # (Check now or Delete pressed: its answer is shown here)
        watch = getattr(window, "exchange_watch", None)
        if watch is not None:
            watch.said.connect(self._exchange_said)
        self.q = workers.SignalQueue()
        self.dispatcher = workers.Dispatcher(self.q, {"state": self._tested}, self)

    def _exchange_card(self, labels) -> QWidget:
        """The file exchange with the planner's other PC (rstools/exchange.py), kept with Save."""
        from PySide6.QtWidgets import QCheckBox, QComboBox

        from rstools import exchange
        setup = exchange.load()
        box = card("File exchange with your other PC")
        form = Form(box, labels)
        self.ex_repo = QLineEdit(setup.repo)
        self.ex_repo.setAccessibleName("Exchange repository")
        self.ex_repo.setPlaceholderText("owner/name of your private repository")
        form.add_row("Repository", self.ex_repo, optional=True)
        self.ex_side = QComboBox()
        self.ex_side.addItems(["Not chosen", "Home", "Work"])
        self.ex_side.setCurrentIndex({"home": 1, "work": 2}.get(setup.side, 0))
        self.ex_side.setAccessibleName("This PC is")
        form.add_row("This PC is", self.ex_side, optional=True)
        self.ex_key = QLineEdit()
        self.ex_key.setEchoMode(QLineEdit.EchoMode.Password)
        self.ex_key.setAccessibleName("GitHub key for the file exchange")
        self.ex_key.setPlaceholderText(SAVED_PLACEHOLDER if setup.token else "Fine-grained key, limited to the "
                                       "exchange repository")
        form.add_row("GitHub key", self.ex_key, optional=True)
        self.ex_pass = QLineEdit()
        self.ex_pass.setEchoMode(QLineEdit.EchoMode.Password)
        self.ex_pass.setAccessibleName("Exchange passphrase")
        self.ex_pass.setPlaceholderText(SAVED_PLACEHOLDER if setup.passphrase else "The same on both PCs")
        form.add_row("Passphrase", self.ex_pass, optional=True)
        self.ex_work = QCheckBox("My employer's rules allow work files on the exchange")
        self.ex_work.setChecked(setup.work_files)
        self.ex_work.setToolTip("Until this is ticked, only check reports and error logs can be sent.")
        form.add_full(self.ex_work, under_label=True)
        check = QPushButton("Check now")
        check.setToolTip("Look for files from your other PC now (the app also looks every minute while it is open).")
        check.clicked.connect(self.check_exchange)
        delete = QPushButton("Delete fetched files...")
        delete.setToolTip("Delete from GitHub the files already fetched to this PC. It asks first.")
        delete.clicked.connect(self.delete_fetched)
        row = QWidget()
        buttons = QHBoxLayout(row)
        buttons.setContentsMargins(0, 0, 0, 0)
        buttons.addWidget(check)
        buttons.addWidget(delete)
        buttons.addStretch(1)
        form.add_full(row, under_label=True)
        form.add_note(
            "Sends files between your home and work copies of the app through a private GitHub repository of your "
            "own: Recent outputs > Send to my other PC..., or Send to my other PC on a tool's Open menu. Each file is "
            "encrypted on "
            "this PC with the passphrase, which only your two PCs know, so GitHub holds only scrambled copies, and "
            "each is deleted from GitHub once your other PC has it and you confirm. Files arrive in From my other PC "
            "beside your outputs. The key and passphrase are kept protected for your Windows login; the key is only "
            "sent to GitHub and the passphrase never leaves this PC. The user guide gives the steps to set it up."
        ).setMaximumWidth(NOTE_MOST)
        return box

    def _sharing_card(self, labels) -> QWidget:
        """Share what Live learns (rstools/livefeed/sharing.py), off until ticked."""
        from PySide6.QtWidgets import QCheckBox

        from rstools import exchange
        setup = exchange.load()
        box = card("Share what Live trains learns")
        form = Form(box, labels)
        self.learn_on = QCheckBox("Share what Live trains learns, once a day")
        self.learn_on.setChecked(setup.share_learning)
        form.add_full(self.learn_on, under_label=True)
        self.learn_repo = QLineEdit(setup.learn_repo)
        self.learn_repo.setAccessibleName("Public repository for what Live trains learns")
        self.learn_repo.setPlaceholderText("owner/name of your public data repository")
        form.add_row("Repository", self.learn_repo, optional=True)
        self.learn_key = QLineEdit()
        self.learn_key.setEchoMode(QLineEdit.EchoMode.Password)
        self.learn_key.setAccessibleName("GitHub key for sharing what Live trains learns")
        self.learn_key.setPlaceholderText(SAVED_PLACEHOLDER if setup.learn_token else "Leave blank to use the file "
                                          "exchange's key")
        form.add_row("GitHub key", self.learn_key, optional=True)
        form.add_note(
            "Once a day while the app is open, what Live trains has learned on this PC of the train describer's "
            "signalling (what each signalling bit means, where track sections are, and the signalling tables you "
            "added) goes to a public repository of yours, and the weekly signalling update adds it for every copy of "
            "the app. No train, message or file of yours is sent."
        ).setMaximumWidth(NOTE_MOST)
        return box

    def save_exchange(self) -> str:
        """The exchange's settings kept ('' when fine, else what is wrong); the watcher started again."""
        from rstools import exchange
        setup = exchange.load()
        repo = self.ex_repo.text().strip()
        try:
            setup.repo = exchange.check_repo(repo) if repo else ""
        except exchange.ExchangeError as exc:
            return str(exc)
        learn = self.learn_repo.text().strip()
        try:
            setup.learn_repo = exchange.check_repo(learn) if learn else ""
        except exchange.ExchangeError as exc:
            return str(exc)
        setup.share_learning = self.learn_on.isChecked()
        if self.learn_key.text().strip():
            setup.learn_token = self.learn_key.text().strip()
        setup.side = {1: "home", 2: "work"}.get(self.ex_side.currentIndex(), "")
        setup.work_files = self.ex_work.isChecked()
        if self.ex_key.text().strip():
            setup.token = self.ex_key.text().strip()
        if self.ex_pass.text():
            try:
                setup.passphrase = exchange.check_passphrase(self.ex_pass.text(), setup.passphrase)
            except exchange.ExchangeError as exc:
                return str(exc)
        exchange.save(setup)
        for field, filled in ((self.ex_key, setup.token), (self.ex_pass, setup.passphrase),
                              (self.learn_key, setup.learn_token)):
            field.clear()
            if filled:
                field.setPlaceholderText(SAVED_PLACEHOLDER)
        watch = getattr(self.window_, "exchange_watch", None)
        if watch is not None:
            watch.start()
        return ""

    def check_exchange(self) -> None:
        if self.dirty and not self.save():
            return
        watch = getattr(self.window_, "exchange_watch", None)
        if watch is not None:
            self._ask_exchange("Looking for files from your other PC...", lambda: watch.check(quiet=False))

    def delete_fetched(self) -> None:
        """The files fetched and kept on GitHub for now, deleted there (the small window that offers it may have
        been closed)."""
        from rstools import exchange
        setup = exchange.load()
        watch = getattr(self.window_, "exchange_watch", None)
        if watch is None or not setup.ready() or not setup.fetched:
            self.status.setText("There are no fetched files to delete from GitHub.")
            return
        if sure(self, "Delete the files already fetched from GitHub?\n\nOnly the encrypted copies there are deleted. "
                      f"The files stay in {exchange.FOLDER} on this PC.", TITLE):
            self._ask_exchange("Deleting the fetched files from GitHub...", watch.delete_fetched)

    def _ask_exchange(self, text: str, do: Callable[[], None]) -> None:
        """Something asked of the file exchange, its answer shown here: the main window's status line is behind."""
        self.status.setText(text)
        self._asked_exchange = True
        do()

    def _exchange_said(self, text: str) -> None:
        from tpt_qt.widgets import alive
        if alive(self) and self._asked_exchange:
            self._asked_exchange = False
            self.status.setText(text)

    def _show_tables(self) -> None:
        from rstools.livefeed import sclass
        areas, bits = sclass.tables_summary()
        self.tables.setText(sclass.tables_text(areas, bits))
        self.tables.setToolTip(sclass.areas_tip(areas))
        self.remove_tables_button.setEnabled(bool(areas))

    def add_tables(self, paths: Optional[List[str]] = None) -> None:
        """Signalling tables chosen (text files), kept in Live trains' folder (in the settings folder)."""
        from rstools.livefeed import sclass
        from rstools.naming import plain_file_name
        if paths is None:
            paths, _f = QFileDialog.getOpenFileNames(self, "Add signalling tables", "",
                                                     dialog_filter("signalling"))
        said: List[str] = []
        added: set = set()
        added_bits = 0
        for path in paths or []:
            try:
                areas, bits = sclass.add_table(path)
            except ValueError as exc:                    # (sclass's own words: no table lines in it)
                said.append(f"{plain_file_name(path)} was not added: {exc}")
                continue
            except OSError as exc:
                from rstools import errorlog
                errorlog.note_once("Adding signalling tables", exc)
                said.append(f"{plain_file_name(path)} was not added: it could not be read or kept. Check it is not "
                            "open in another program and that the settings folder can be written to.")
                continue
            added.update(areas)
            added_bits += bits
        if added:                                        # (one line for them all: dozens of areas may come at once)
            said.insert(0, f"Added {sclass.tables_text(sorted(added), added_bits)}.")
        if said:
            self.status.setText(" ".join(said) + " Live trains uses them the next time it is switched on.")
        self._show_tables()

    def remove_tables(self) -> None:
        from rstools.livefeed import sclass
        if not sure(self, "Remove every signalling table you have added?\n\nLive trains goes on learning signals "
                          "itself. To use a table again, add its file again.", TITLE):
            return
        try:
            sclass.remove_tables()
        except OSError as exc:
            from rstools import errorlog
            errorlog.note_once("Removing signalling tables", exc)
            self.status.setText("The tables could not all be removed. Close any program using them, then try again.")
        else:
            self.status.setText("The signalling tables are removed. Live trains goes on learning signals itself.")
        self._show_tables()

    def keep_days(self) -> bool:
        """The days of real train times to keep, applied at once (the saved account is left as it is)."""
        from rstools.livefeed import account
        if self.days.value() == account.keep_days():
            return True
        try:
            account.save(account.load()[0], None, self.days.value())
        except OSError as exc:
            from rstools import errorlog
            errorlog.note_once("Saving the days of real train times to keep", exc)
            self.status.setText("The days to keep could not be kept. Check the settings folder can be written to, "
                                "then try again.")
            return False
        self.status.setText(f"Real train times are now kept for {plural(self.days.value(), 'day')}.")
        return True

    def _typed(self) -> None:
        self.dirty = True

    def save(self) -> bool:
        from rstools.livefeed import account
        from rstools.mapdata.kb import PRODUCTS
        email = self.email.text().strip()
        typed = self.password.text()
        wrong = account.email_problem(email) or next(filter(None, (
            account.address_problem(PRODUCTS[p], url.text()) for p, (url, _key) in self.kb_boxes.items())), "")
        if wrong:
            self.status.setText(f"Nothing was saved. {wrong}")
            return False
        try:
            account.save(email, typed if typed else None, self.days.value())
            key = self.hsp_key.text().strip()
            if key:
                account.save_hsp_key(key)
            for product, (url_box, key_box) in self.kb_boxes.items():
                account.save_kb(product, url_box.text(), key_box.text())
            wrong = self.save_exchange()
            if wrong:
                self.status.setText(wrong)
                return False
        except OSError as exc:
            from rstools import errorlog
            errorlog.note_once("Saving the Network Rail open data account", exc)
            self.status.setText("The account could not be saved. Check the settings folder can be written to and "
                                "the disk is not full, then try again.")
            return False
        self.password.clear()
        if typed:
            self.password.setPlaceholderText(SAVED_PLACEHOLDER)
        for box in (self.hsp_key, *(k for _u, k in self.kb_boxes.values())):
            if box.text().strip():
                box.clear()
                box.setPlaceholderText(SAVED_PLACEHOLDER)
        self.dirty = False
        self.status.setText(account.saved_text(email, self.password.placeholderText() == SAVED_PLACEHOLDER))
        return True

    def forget(self) -> None:
        from rstools import exchange
        from rstools.livefeed import account
        if not sure(self, "Forget the Network Rail open data account, the HSP and Knowledgebase keys, and the file "
                          "exchange's GitHub keys and passphrase on this PC?\n\nLive trains, the delay check and the "
                          "file exchange need them typed again. The days to keep and the signalling tables stay.",
                    TITLE):
            return
        try:
            account.forget()
            setup = exchange.load()
            setup.token = setup.passphrase = setup.learn_token = ""
            exchange.save(setup)
        except OSError:
            self.status.setText("The account could not be forgotten. Check the settings folder can be written to, "
                                "then try again.")
            return
        self.email.clear()
        self.password.clear()
        self.password.setPlaceholderText("")
        self.hsp_key.clear()
        self.hsp_key.setPlaceholderText("Consumer key from HSP's API access page")
        from rstools.mapdata.kb import PRODUCTS
        for product, (_url_box, key_box) in self.kb_boxes.items():
            key_box.clear()
            key_box.setPlaceholderText(f"Consumer key from {_owner(PRODUCTS[product])} API access page")
        for box, hint in ((self.ex_key, "Fine-grained key, limited to the exchange repository"),
                          (self.ex_pass, "The same on both PCs"),
                          (self.learn_key, "Leave blank to use the file exchange's key")):
            box.clear()
            box.setPlaceholderText(hint)
        self.dirty = False
        watch = getattr(self.window_, "exchange_watch", None)
        if watch is not None:
            watch.start()                                   # (stops looking in the inbox: it has no key now)
        self.status.setText("The Network Rail open data account, the file exchange's keys and passphrase, the "
                            "Knowledgebase keys and the HSP key are forgotten. The days to keep and the signalling "
                            "tables stay.")

    def test(self) -> None:
        """Connect with the account typed (or saved) for a moment, and say what the feed answered."""
        from rstools.livefeed import account, stomp
        email = self.email.text().strip()
        password = self.password.text() or account.load()[1]
        if not email or not password:
            self.status.setText("Type the account's email and password first.")
            return
        if self._test is not None:
            return
        self.status.setText("Connecting to Network Rail...")
        self.test_button.setEnabled(False)
        holder: list = []                                # (the client, once made: its answers and timer are its own)
        client = stomp.Client(email, password, [], lambda _t, _b: None,
                              lambda text: self.q.put(("state", text, holder[0] if holder else None)), once=True)
        holder.append(client)
        self._test = client
        client.start()
        from PySide6.QtCore import QTimer
        QTimer.singleShot(self.TEST_SECS * 1000, self, lambda: self._tested("", client))

    def _tested(self, text: str, which: Any = None) -> None:
        """The test's answer (or, with `text` '', its time up); one for an earlier test (`which` another client)
        is left alone."""
        if which is not None and which is not self._test:
            return
        client, self._test = self._test, None
        if client is None:
            return
        client.stop(wait=2.0)                            # type: ignore[attr-defined]
        from rstools.livefeed import account
        self.status.setText(account.tested_text(text))
        self.test_button.setEnabled(True)

    def leave(self) -> None:
        """The Settings window is closing (a page is never closed itself): end a connection test still running."""
        if self._test is not None:
            self._test.stop(wait=2.0)                    # type: ignore[attr-defined]
            self._test = None


class LimitsPage(QWidget):
    """The File limits: each box applies when it is left (or Enter); a value that is no use (rstools.limits_edit)
    goes back to the one in use, saying why. The limits of the files a planner gives the app come first; the rest are
    folded away, with a search of their own, apart from any that is changed. Back to built-in puts every limit back at
    once."""

    def __init__(self, window) -> None:
        super().__init__()
        from rstools import limits
        from rstools.limits_edit import COMMON_LIMITS, _is_mb, _limit_label, _show
        body, foot = _frame(self)
        intro = _note("The largest files the app reads. A file over a limit is refused with a message saying which "
                      "limit to raise. A limit changed here is used from the next file read.")
        body.addWidget(intro)
        self.boxes: Dict[str, QLineEdit] = {}
        now = limits.current()
        self.more = [n for n in limits.DEFAULTS if n not in COMMON_LIMITS]    # (every limit a refusal can name)
        labels = LabelColumn(most=380)
        common = card("Common limits")
        more_card, more_lay = _vcard("More limits")
        self.every = QPushButton("Show every limit")
        self.every.setProperty("role", "quiet")
        self.every.setCheckable(True)
        self.every.setToolTip("Show or hide the limits that rarely need changing.")
        self.search = search_box("Search these limits", "Search the limits")
        find = QHBoxLayout()
        find.addWidget(self.every)
        find.addWidget(self.search)
        find.addStretch(1)
        more_lay.addLayout(find)
        self.more_note = _note("")
        more_lay.addWidget(self.more_note)
        grid = QGridLayout()
        grid.setHorizontalSpacing(theme.GAP + 4)
        grid.setVerticalSpacing(theme.GAP)
        self.more_form = Form(column=labels, grid=grid)
        more_lay.addLayout(grid)
        for form, names in ((Form(common, labels), COMMON_LIMITS), (self.more_form, self.more)):
            for name in names:
                box = QLineEdit(_show(now[name], _is_mb(name)))
                box.setAccessibleName(_limit_label(name))
                box.setMaximumWidth(120)
                box.editingFinished.connect(lambda n=name: self.apply(n))
                self.boxes[name] = box
                form.add_row(_limit_label(name) + (" (MB)" if _is_mb(name) else ""), box, key=name)
        body.addWidget(common)
        body.addWidget(more_card)
        body.addStretch(1)
        self.every.toggled.connect(lambda _on: self.show_more())
        self.search.textChanged.connect(lambda _t: self.show_more())
        self.show_more()
        reset = QPushButton("Back to built-in")
        reset.setToolTip("Put every limit back to the app's own.")
        reset.clicked.connect(self.reset)
        self.status = _note("")
        self.status.setAccessibleName("File limits status")
        foot.addWidget(reset, 0, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignBottom)
        foot.addWidget(self.status, 1)

    def show_more(self) -> None:
        """More limits folded (only the changed ones show) or open (those the search finds)."""
        from rstools import limits
        from rstools.limits_edit import _limit_label, is_changed
        on, now = self.every.isChecked(), limits.current()
        self.every.setText("Show fewer limits" if on else "Show every limit")
        self.search.setVisible(on)
        typed = self.search.text().strip().casefold()
        shown = [n for n in self.more if (typed in _limit_label(n).casefold() if on else is_changed(n, now[n]))]
        for name in self.more:
            self.more_form.set_row_visible(name, name in shown)
        self.more_note.setText(("" if shown else "Nothing found.") if on else
                               "Only the limits changed from the built-in ones are shown." if shown else
                               "These are all as built in.")

    def find_setting(self, text: str) -> None:
        """Settings was searched for a limit: the folded ones opened at it when it is one of them."""
        from rstools.limits_edit import _limit_label
        typed = text.strip().casefold()
        if typed and any(typed in _limit_label(n).casefold() for n in self.more) \
                and not any(typed in _limit_label(n).casefold() for n in self.boxes if n not in self.more):
            self.every.setChecked(True)
            self.search.setText(text.strip())

    def apply(self, name: str) -> bool:
        """One limit, kept as soon as its box is left: one that cannot be used says why, and the box goes back to the
        limit in use."""
        from rstools import limits
        from rstools.limits_edit import _is_mb, _limit_label, _show, parse_limit, refusal
        from tpt_qt.widgets import set_warn
        box = self.boxes[name]
        now = limits.current()
        in_use = _show(now[name], _is_mb(name))
        if box.text().strip() == in_use:                 # (as shown: rounded, it may read as another number)
            return True
        why = refusal(name, box.text(), now[name])
        got = parse_limit(name, box.text())
        if why or got is None:
            set_warn(self.status, True)
            self.status.setText(why)
            box.setText(in_use)
            return False
        if got == now[name]:
            return True
        return self._keep({**now, name: got}, f"{_limit_label(name)} changed. It is used from the next file read.")

    def save(self) -> bool:
        """Every box at once (a test, or a page that asks): False when one of them cannot be used."""
        return all([self.apply(name) for name in self.boxes])

    def _keep(self, values: Dict[str, Any], said: str) -> bool:
        from rstools import limits
        from rstools.limits_edit import save_limits
        from tpt_qt.widgets import set_warn
        if not save_limits(values):
            set_warn(self.status, True)
            self.status.setText("The limits could not be kept: the settings folder cannot be written. " + FOLDER_NEXT)
            return False
        limits.reload()
        set_warn(self.status, False)
        self.status.setText(said)
        return True

    def reset(self) -> None:
        from rstools import limits
        from rstools.limits_edit import _is_mb, _show
        if not sure(self, "Put every file limit back to the built-in one?", TITLE):
            return
        for name, box in self.boxes.items():
            box.setText(_show(limits.DEFAULTS[name], _is_mb(name)))
        self._keep(dict(limits.DEFAULTS), "Back to the built-in limits.")
        self.show_more()


class ListPage(QWidget):
    """One settings list in a table (a model under a filter: only the rows in view are drawn): Search, sorting by a
    column's heading, Add row, Remove, Back to built-in, Open in Excel and Save. The file keeps its own row order
    whatever the sorting shown, and the built-in file is never written."""

    def __init__(self, window, name: str) -> None:
        super().__init__()
        from rstools import list_pages
        self.window_, self.name = window, name
        self.spec = list_pages.page(name)
        self.path = self.spec.user_copy()
        self.columns = list_pages.columns_of(self.spec, self.path)
        self.dirty = False
        lay, foot = _frame(self, scroll=False)
        lay.setSpacing(theme.GAP)
        lay.addWidget(_note(self.spec.text))
        find = QHBoxLayout()
        self.search = search_box("Search this list", f"Search {name}")
        self.search.textChanged.connect(lambda _t: self.filter())
        self.shown = QLabel("")
        self.shown.setProperty("role", "note")
        find.addWidget(self.search)
        find.addWidget(self.shown, 1)
        lay.addLayout(find)
        self.model = QStandardItemModel(0, len(self.columns), self)
        self.model.setHorizontalHeaderLabels([shown_heading(c.name) for c in self.columns])
        self.model.itemChanged.connect(lambda _i: setattr(self, "dirty", True))
        from tpt_qt.widgets import NaturalSortProxy
        self.proxy = NaturalSortProxy(self)
        self.proxy.setSourceModel(self.model)
        self.proxy.setFilterKeyColumn(-1)                      # any column
        self.proxy.setFilterCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        self.proxy.setSortCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        self.table = QTableView()
        self.fitted = FittedColumns(self.table)
        self.table.setModel(self.proxy)
        self.table.setAccessibleName(name)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setAlternatingRowColors(True)
        self.table.setSortingEnabled(True)
        self.table.sortByColumn(-1, Qt.SortOrder.AscendingOrder)   # the file's own order until a heading is clicked
        lay.addWidget(self.table, 1)
        self.status = _note("")
        self.status.setAccessibleName(f"{name} status")
        self.paste = PasteRows(self, TITLE, self.model)
        lay.addLayout(self.paste.status_row(self.status))
        buttons = _wrapping(foot)
        for text, slot, tip in (("Add row", self.add_row, "Add an empty row at the end of the list."),
                                (PASTE, self.paste.paste, PASTE_TIP),
                                ("Remove rows", self.remove_rows, "Remove the rows selected."),
                                ("Back to built-in", self.reset, "Put the app's own list back, in place of yours. "
                                                                 "It asks first."),
                                ("Open in Excel", self.open_file, "Open your copy of the list in Excel.")):
            b = QPushButton(text)
            b.setToolTip(tip)
            b.clicked.connect(slot)
            buttons.add(b)
            if slot in (self.add_row, self.paste.paste, self.remove_rows):
                self.paste.menu.append(b)
        foot.addWidget(_save_button(self.save), 0, Qt.AlignmentFlag.AlignBottom)
        self.show_file()

    def show_file(self) -> None:
        """The file's rows, as it is now (its own columns too: one added in Excel is kept by the next Save)."""
        from rstools import list_pages
        self.stamp = _stamp(self.path)
        columns = list_pages.columns_of(self.spec, self.path)
        if [c.name for c in columns] != [c.name for c in self.columns]:
            self.columns = columns
            self.model.setColumnCount(len(columns))
            self.model.setHorizontalHeaderLabels([shown_heading(c.name) for c in columns])
        self.load(self._read(self.path))
        if self.problem:
            self.status.setText(self.problem)

    def look_again(self) -> None:
        """Settings came to the front: a list changed since (in Excel, or by a run that found a new place) is shown
        as it is now. Rows changed here and not saved stay, and Save then asks."""
        from rstools import csvfile
        if self.dirty or _stamp(self.path) == self.stamp or \
                self.table.state() == QAbstractItemView.State.EditingState:
            return
        try:
            csvfile.read(self.path, what=os.path.basename(self.path))
        except OSError:
            return                                       # (still open or half saved: looked at again next time)
        self.show_file()
        if not self.problem:
            self.status.setText("The list was changed outside this page, so it is shown as it is now.")

    def _read(self, path: str) -> List[Dict[str, str]]:
        """The list's rows; a list that is there but cannot be read is copied aside first (Save would write the
        empty list shown over it), and `problem` says so."""
        from rstools import csvfile
        self.problem = ""
        try:
            if not os.path.isfile(path):
                return []
            headings, rows = csvfile.read(path, what=os.path.basename(path))
            if os.path.getsize(path) and not {h.casefold() for h in headings} & {
                    c.name.casefold() for c in self.columns}:
                raise OSError("it is not a CSV file with this list's columns")
            return rows
        except OSError as exc:
            if os.path.isfile(path):
                from rstools import errorlog
                from rstools.fsutil import keep_damaged_copy
                copy = keep_damaged_copy(path)
                errorlog.write(f"{os.path.basename(path)} could not be read: {exc}")
                self.problem = ("This list could not be read, so it is shown empty. "
                                + (f"The file was kept as {os.path.basename(copy)} in the settings folder. "
                                   if copy else "")
                                + "Back to built-in puts the built-in list back.")
            return []

    def load(self, rows: List[Dict[str, str]]) -> None:
        self.model.blockSignals(True)
        self.model.setRowCount(0)
        for row in rows:
            self.model.appendRow([QStandardItem(row.get(col.name, "")) for col in self.columns])
        self.model.blockSignals(False)
        self.proxy.invalidate()
        self.fitted.fit()
        self.dirty = False
        self.paste.forget()
        self.filter()

    def headings(self) -> List[str]:
        return [c.name for c in self.columns]

    def place(self) -> Tuple[Optional[int], int]:
        """Where a paste goes: the row selected (its place in the file; None for none) and the column."""
        picked = self.table.selectionModel().selectedRows()
        at = self.table.currentIndex()
        if not picked:
            return None, max(0, at.column())
        row = at if at.row() in {i.row() for i in picked} else picked[-1]
        return self.proxy.mapToSource(row).row(), max(0, at.column())

    def show_rows(self, first: int, count: int) -> None:
        """Select these rows of the file, the first of them in view."""
        chosen = QItemSelection()
        for r in range(first, first + count):
            at = self.proxy.mapFromSource(self.model.index(r, 0))
            chosen.select(at, at.siblingAtColumn(len(self.columns) - 1))
        _select(self.table, self.proxy.mapFromSource(self.model.index(first, 0)), chosen)

    def filter(self) -> None:
        """Show only the rows with the searched text in any column (any letter case); every row when it is empty."""
        text = self.search.text().strip()
        self.proxy.setFilterFixedString(text)
        total = self.model.rowCount()
        self.shown.setText(f"Showing {self.proxy.rowCount():,} of {plural(total, 'row')}" if text else "")

    def shown_rows(self) -> List[int]:
        """The rows shown (their place in the file), in the order shown."""
        return [self.proxy.mapToSource(self.proxy.index(r, 0)).row() for r in range(self.proxy.rowCount())]

    def rows(self, blank: bool = False) -> List[Dict[str, str]]:
        """The list's rows, those with nothing in them only with `blank` (row numbers are then as shown)."""
        out = []
        for r in range(self.model.rowCount()):
            row = {}
            for c, col in enumerate(self.columns):
                item = self.model.item(r, c)
                row[col.name] = item.text() if item else ""
            if blank or any(v.strip() for v in row.values()):
                out.append(row)
        return out

    def add_row(self) -> None:
        self.search.clear()                  # (the new row is never hidden by the search)
        self.model.appendRow([QStandardItem("") for _c in self.columns])
        shown = self.proxy.mapFromSource(self.model.index(self.model.rowCount() - 1, 0))
        self.table.scrollTo(shown)
        self.table.setCurrentIndex(shown)
        self.dirty = True

    def remove_rows(self) -> None:
        picked = {self.proxy.mapToSource(i).row() for i in self.table.selectionModel().selectedRows()}
        for r in sorted(picked, reverse=True):
            self.model.removeRow(r)
            self.dirty = True
        self.filter()

    def reset(self) -> None:
        if not sure(self, f"Put {self.name} back to the built-in list?\n\nEvery row you added or changed is lost.",
                    TITLE):
            return
        self._built_in()

    def _built_in(self) -> bool:
        self.load(self._read(self.spec.default))
        self.dirty = True
        ok = self._write(self.rows())
        if ok:
            self.status.setText("Back to the built-in list.")
        return ok

    def open_file(self) -> None:
        """The list in Excel, as saved: changes here are saved or left first, as the one of the two saved last is the
        one kept. Coming back to Settings shows what Excel saved (look_again)."""
        if self.dirty:
            answer = ask_save(self, f"Save the changes to {self.name} first?\n\nExcel opens the list as it was last "
                                    "saved.", TITLE)
            if answer == "cancel" or answer == "save" and not self.save():
                return
            if answer == "discard":
                self.show_file()
        self.window_.open_outputs([self.path], force=True, remember=False)   # (a list, not an output)
        self.status.setText("Save and close the list in Excel before you change it here.")

    def save(self) -> bool:
        from rstools import list_pages
        rows = self.rows()
        found = list_pages.problems(self.spec, self.columns, self.rows(blank=True))
        if found:
            _refused(self, found)
            return False
        if not rows and not self.spec.stays_empty:
            return sure(self, list_pages.empty_question(self.name), TITLE) and self._built_in()
        if _stamp(self.path) != self.stamp:
            answer = _changed_outside(self, self.name)
            if answer == "file":
                self.show_file()
            if answer != "save":
                return False
        return self._write(rows)

    def _write(self, rows: List[Dict[str, str]]) -> bool:
        from rstools.table_rows import write_csv
        if os.path.abspath(self.path) == os.path.abspath(self.spec.default) or \
                not write_csv(self.path, self.columns, rows):
            QMessageBox.warning(self, TITLE, f"{self.name} could not be saved. Close the file if it is open in Excel, "
                                             "check the settings folder can be written to, and try again.")
            return False
        self.dirty = False
        self.paste.forget()
        self.stamp = _stamp(self.path)
        self.status.setText(f"Saved: {self.path}")
        return True


def _select(table: QAbstractItemView, first: QModelIndex, chosen: QItemSelection) -> None:
    """Rows of a table selected, the first one current and in view."""
    table.setCurrentIndex(first)
    table.selectionModel().select(chosen, QItemSelectionModel.SelectionFlag.ClearAndSelect)
    table.scrollTo(first)


def _operator_row(operator: str, changed) -> Tuple[QHBoxLayout, Pills]:
    """'Chart for: [SNGX] [TLGN]' as pills (the same control as Stock Tools' choice), calling changed() when the
    other one is chosen."""
    row = QHBoxLayout()
    label = QLabel("Chart for:")
    row.addWidget(label)
    pills = Pills([(op, op) for op in CHART_TYPES], exclusive=True, label="Chart for")
    pills.set_chosen([operator])
    pills.toggled.connect(changed)
    label.setBuddy(pills.buttons[CHART_TYPES[0]])
    row.addWidget(pills, 1)
    return row, pills


def _chosen(group: Pills) -> str:
    return group.value() or CHART_TYPES[0]


def _choose(group: Pills, op: str) -> None:
    group.set_chosen([op])                     # (no signal: only a click sends one)


class BerthingPage(QWidget):
    """The location set of each operator's berthing chart: its sheets and berths, capacities, TIPLOCs and codes
    (rstools.berthing.sets: read, saved, made from an XML)."""

    def __init__(self, window, operator: str = "SNGX") -> None:
        super().__init__()
        from rstools.berthing import sets
        self.window_ = window
        self.dirty = False
        self._source = ""
        self._shown = operator if operator in CHART_TYPES else "SNGX"
        self.q = workers.SignalQueue()
        self.dispatcher = workers.Dispatcher(self.q, {"made": self._made, "progress": self._step,
                                                      "stopped": self._make_stopped}, self)
        lay, bottom = _frame(self, scroll=False)
        lay.setSpacing(theme.GAP)
        row, self.op = _operator_row(self._shown, self._operator)
        lay.addLayout(row)
        self.info = _note("")
        self.info.setAccessibleName("Locations shown")
        lay.addWidget(self.info)
        bar = QHBoxLayout()
        self.make_button = QPushButton("Make from XML...")
        self.make_button.clicked.connect(self.make)
        self.make_button.setToolTip("Find the locations units berth at overnight in an Attune XML.")
        reset = QPushButton("Back to built-in")
        reset.setToolTip(sets.RESET_TIP)
        reset.clicked.connect(self.reset)
        berth_list = QPushButton("Open in Excel")
        berth_list.setToolTip("Open the list of berths and their codes in Excel.")
        berth_list.clicked.connect(self._berth_list)
        bar.addWidget(self.make_button)
        bar.addWidget(reset)
        bar.addWidget(berth_list)
        self.job = JobControls(self.info, self)
        bar.addWidget(self.job)
        bar.addStretch(1)
        lay.addLayout(bar)
        find = QHBoxLayout()                               # (on the left above the list, as on every list page)
        self.search = search_box("Search this list", "Search berthing locations")
        self.search.textChanged.connect(lambda _t: self.filter())
        self.shown = QLabel("")
        self.shown.setProperty("role", "note")
        find.addWidget(self.search)
        find.addWidget(self.shown, 1)
        lay.addLayout(find)
        self.table = QTableWidget(0, len(sets.FIELDS))
        self.fitted = FittedColumns(self.table)
        self.table.setAccessibleName("Berthing locations")
        self.table.setHorizontalHeaderLabels(list(sets.FIELDS))
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setAlternatingRowColors(True)
        self.table.itemChanged.connect(lambda _i: setattr(self, "dirty", True))
        self.table.itemSelectionChanged.connect(self._buttons)
        lay.addWidget(self.table, 1)
        self.status = _note("")
        self.status.setAccessibleName("Berthing locations status")
        self.paste = PasteRows(self, TITLE, self.table.model())
        lay.addLayout(self.paste.status_row(self.status))
        buttons = _wrapping(bottom)
        self.row_buttons: Dict[str, QPushButton] = {}           # (the rows' order is the chart's)
        for text, slot, tip in (("Add row", self.add_row, "Add an empty row at the end of the list."),
                                ("Insert row", self.insert_row, "Add an empty row above the one selected."),
                                (PASTE, self.paste.paste, PASTE_TIP),
                                ("Remove rows", self.remove_rows, "Remove the rows selected."),
                                ("Move up", lambda: self.move_rows(-1), "Move the rows selected up one: the chart "
                                                                        "shows them in this order."),
                                ("Move down", lambda: self.move_rows(1), "Move the rows selected down one: the "
                                                                         "chart shows them in this order.")):
            b = self.row_buttons[text] = QPushButton(text)
            b.setToolTip(tip)
            b.clicked.connect(slot)
            buttons.add(b)
            self.paste.menu.append(b)
        bottom.addWidget(_save_button(self.save), 0, Qt.AlignmentFlag.AlignBottom)
        self.reload()

    def operator(self) -> str:
        return self._shown

    def set_operator(self, op: str) -> None:
        if op.upper() in CHART_TYPES and op.upper() != self._shown:
            _choose(self.op, op.upper())
            self._operator()

    def load(self, rows) -> None:
        from rstools.berthing import sets
        self.table.blockSignals(True)
        self.table.setRowCount(len(rows))
        for r, row in enumerate(rows):
            for c, name in enumerate(sets.FIELDS):
                value = row.get(name, "")
                self.table.setItem(r, c, QTableWidgetItem("" if value is None else str(value)))
        self.table.blockSignals(False)
        self.fitted.fit()
        self.paste.forget()
        self.filter()

    def headings(self) -> List[str]:
        from rstools.berthing import sets
        return list(sets.FIELDS)

    def place(self) -> Tuple[Optional[int], int]:
        """Where a paste goes: the row selected (None for none) and the column."""
        picked, at = self._picked(), self.table.currentIndex()
        row = None if not picked else at.row() if at.row() in picked else picked[-1]
        return row, max(0, at.column())

    def show_rows(self, first: int, count: int) -> None:
        """Select these rows, the first of them in view."""
        model = self.table.model()
        _select(self.table, model.index(first, 0),
                QItemSelection(model.index(first, 0), model.index(first + count - 1, model.columnCount() - 1)))

    def filter(self) -> None:
        """Only the rows with the searched text in any column (any letter case); every row when it is empty."""
        text = self.search.text().strip().casefold()
        total, hidden = self.table.rowCount(), 0
        for r in range(total):
            cells = (self.table.item(r, c) for c in range(self.table.columnCount()))
            miss = bool(text) and not any(i is not None and text in i.text().casefold() for i in cells)
            self.table.setRowHidden(r, miss)
            hidden += miss
        self.shown.setText(f"Showing {total - hidden:,} of {plural(total, 'row')}" if text else "")
        self._buttons()

    def _picked(self) -> List[int]:
        """The rows selected that are shown, first to last."""
        return sorted({i.row() for i in self.table.selectedIndexes() if not self.table.isRowHidden(i.row())})

    def _buttons(self) -> None:
        picked, searched = bool(self._picked()), bool(self.search.text().strip())
        for name in ("Move up", "Move down"):
            set_enabled(self.row_buttons[name], picked and not searched,
                        "Clear the search first: rows move among all the rows." if searched else "Select a row first.")
        set_enabled(self.row_buttons["Insert row"], picked, "Select a row first.")

    def rows(self, blank: bool = False) -> List[Dict[str, str]]:
        """The table's rows, those with nothing in them only with `blank` (row numbers are then as shown)."""
        from rstools.berthing import sets
        out = []
        for r in range(self.table.rowCount()):
            row = {}
            for c, name in enumerate(sets.FIELDS):
                item = self.table.item(r, c)
                row[name] = item.text() if item else ""
            if blank or any(v.strip() for v in row.values()):
                out.append(row)
        return out

    def reload(self) -> None:
        from rstools.berthing import sets
        self.stamp = self._files()
        self.load(sets.rows(self._shown))
        self.dirty = False
        self.info.setText(sets.describe(self._shown))
        set_warn(self.info, sets.unreadable(self._shown))

    def _files(self) -> tuple:
        """The files the rows come from, as they are now: the operator's set and, for SNGX, the berth list."""
        from rstools.berthing import mapping, sets
        return _stamp(sets.path(self._shown), *([mapping.user_path()] if self._shown == "SNGX" else []))

    def look_again(self) -> None:
        """Settings came to the front: rows whose files have changed since (the berth list, in Excel) are shown as
        they are now, unless some were changed here."""
        if not self.dirty and not self.job.running and self._files() != self.stamp \
                and self.table.state() != QAbstractItemView.State.EditingState:
            self.reload()
            self.status.setText("The berth list was changed outside this page, so the locations are shown as they "
                                "are now.")

    def _keep(self) -> bool:
        """The rows shown saved as their operator's set; False, with what to do said, when they are not."""
        from rstools.berthing import sets
        found = sets.problems(self.rows(blank=True))
        if found:
            _refused(self, found)
            return False
        if self._files() != self.stamp:
            answer = _changed_outside(self, f"the {self._shown} locations")
            if answer == "file":
                self.reload()
            if answer != "save":
                return False
        if not sets.save_rows(self._shown, self.rows(), self._source or sets.EDITED):
            QMessageBox.warning(self, TITLE, f"The {self._shown} locations could not be saved: the settings folder "
                                             "cannot be written. Your changes are still on screen. " + FOLDER_NEXT)
            return False
        self._source = ""
        self._tell_stock()
        return True

    def _operator(self) -> None:
        other, wanted = self._shown, _chosen(self.op)
        if wanted == other:
            return
        if self.dirty:
            answer = ask_save(self, f"Save the changes to the {other} locations first?", TITLE)
            if answer == "cancel":
                _choose(self.op, other)
                return
            if answer == "save":
                if not self._keep():
                    _choose(self.op, other)
                    return
        self._source = ""
        self._shown = wanted
        self.reload()

    def add_row(self) -> None:
        self.search.clear()                  # (the new row is never hidden by the search)
        self.table.insertRow(self.table.rowCount())
        self.table.scrollToBottom()
        self.dirty = True

    def insert_row(self) -> None:
        picked = self._picked()
        if not picked:
            return
        self.search.clear()                  # (the new row is never hidden by the search)
        self.table.insertRow(picked[0])
        self.table.setCurrentCell(picked[0], 0)
        self.dirty = True

    def move_rows(self, by: int) -> None:
        """The rows selected one place up (-1) or down (1), still selected; nothing when one is at the end already."""
        picked = self._picked()
        if not picked or self.search.text().strip() or not 0 <= (picked[0] if by < 0 else picked[-1]) + by \
                < self.table.rowCount():
            return
        for r in picked if by < 0 else reversed(picked):
            for c in range(self.table.columnCount()):
                here, there = self.table.takeItem(r, c), self.table.takeItem(r + by, c)
                self.table.setItem(r, c, there or QTableWidgetItem(""))
                self.table.setItem(r + by, c, here or QTableWidgetItem(""))
        self.dirty = True
        column = max(0, self.table.currentColumn())
        self.table.setCurrentCell((picked[0] if by < 0 else picked[-1]) + by, column)
        chosen, model = QItemSelection(), self.table.model()
        for r in picked:
            chosen.select(model.index(r + by, 0), model.index(r + by, self.table.columnCount() - 1))
        self.table.selectionModel().select(chosen, QItemSelectionModel.SelectionFlag.ClearAndSelect)

    def remove_rows(self) -> None:
        for r in reversed(self._picked()):
            self.table.removeRow(r)
            self.dirty = True
        self.filter()

    def save(self) -> bool:
        if not self._keep():
            return False
        self.reload()
        self.status.setText("Saved.")
        return True

    def reset(self) -> None:
        from rstools.berthing import sets
        if not sure(self, sets.reset_question(self._shown), TITLE):
            return
        try:
            sets.reset(self._shown)
        except OSError as exc:
            from rstools import errorlog
            errorlog.note_once("Putting the built-in berthing locations back", exc)
            self.status.setText(f"The built-in {self._shown} locations could not be put back. Close the locations "
                                "file if it is open in another program, then try again.")
            return
        self.reload()
        self.status.setText("Back to the built-in locations.")
        self._tell_stock()

    def make(self) -> None:
        paths, _f = QFileDialog.getOpenFileNames(self, f"Attune XML for the {self._shown} locations", "",
                                                 dialog_filter("xml"))
        if not paths:
            return
        op, chosen = self._shown, list(paths)
        self.make_button.setEnabled(False)
        self.op.setEnabled(False)             # (the other chart type's locations were shown while these were made)
        self.job.begin(self.q, "Reading the XML...")

        def work(log):
            from rstools.berthing import engine
            return engine.make_location_set(chosen, op, log=log), chosen, op
        workers.run_job(self.q, "made", work)

    def _step(self, text: str) -> None:
        self.job.step(text)

    def _make_stopped(self, saved: Sequence[str] = ()) -> None:
        from rstools.berthing import sets
        self.job.end()
        self.make_button.setEnabled(True)
        self.op.setEnabled(True)
        self.info.setText(("Stopped after the locations were saved. " if saved else
                           "Stopped: the locations were not changed. ") + sets.describe(self._shown))

    def _made(self, value, error: str) -> None:
        from rstools.berthing import sets
        sheets, paths, op = value or (None, [], self._shown)
        self.job.end()
        self.make_button.setEnabled(True)
        self.op.setEnabled(True)
        if op != self._shown:                 # another chart type was chosen meanwhile: not its locations
            self.info.setText(sets.describe(self._shown))
            return
        if error or sheets is None:
            self.info.setText(sets.describe(self._shown))
            QMessageBox.warning(self, TITLE, error)
            return
        self.load(sets.rows_from_sheets(sheets))
        self.dirty = True
        self._source = ", ".join(os.path.basename(p) for p in paths)
        self.info.setText(sets.made_text(len(sheets), self._source))

    def _berth_list(self) -> None:
        """The berth list in Excel, as saved: Save here writes these berths' TIPLOCs and codes into it, so changes
        are saved or left first."""
        from rstools.berthing.mapping import ensure_user_copy
        if self.dirty:
            answer = ask_save(self, f"Save the changes to the {self._shown} locations first?\n\nExcel opens the berth "
                                    "list as it was last saved.", TITLE)
            if answer == "cancel" or answer == "save" and not self.save():
                return
            if answer == "discard":
                self.reload()
        same = self._files() == self.stamp
        path = ensure_user_copy()
        if same:
            self.stamp = self._files()                    # (the list just made from the built-in one: no change)
        self.window_.open_outputs([path], force=True, remember=False)
        self.status.setText("Save and close the berth list in Excel before you change the locations here.")

    def _tell_stock(self) -> None:
        """Stock Tools' 'Locations:' line, if its tab is built."""
        tab = getattr(self.window_, "made", {}).get("stock")
        if tab is not None and hasattr(tab, "_operator_changed"):
            tab._operator_changed()


class NotesPage(QWidget):
    """Change, add or remove the notes of each berthing chart location (SNGX, or TLGN's location set), for the
    current timetable and the next five (kept and applied by rstools.berthing.notes)."""

    def __init__(self, window, operator: str = "SNGX") -> None:
        super().__init__()
        from rstools.berthing import notes
        self.window_ = window
        self.data = notes.load()
        self.timetables = notes.upcoming_timetables()
        self.berths: Dict[str, tuple] = {}
        self.dirty = False
        self._busy = True                          # (the boxes are being filled, or a question is open)
        self._at: Tuple[str, int, str] = ("", 0, "")     # the operator, timetable and location shown
        lay, bar = _frame(self, scroll=False)
        lay.setSpacing(theme.GAP)
        row, self.op = _operator_row(operator if operator in CHART_TYPES else "SNGX", self._changed)
        lay.addLayout(row)
        grid = QGridLayout()
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setHorizontalSpacing(theme.GAP + 4)
        form = Form(grid=grid)
        self.timetable = QComboBox()
        self.timetable.setAccessibleName("Timetable")
        self.timetable.addItems([notes.timetable_label(t) for t in self.timetables])
        self.timetable.activated.connect(lambda _i: self._changed())
        form.add_row("Timetable", self.timetable)
        self.location = QComboBox()
        self.location.setEditable(True)
        self.location.setAccessibleName("Location")
        self.location.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
        self.location.activated.connect(lambda _i: self._changed())
        line = self.location.lineEdit()
        if line is not None:                       # (typed: Enter, or leaving the box)
            line.editingFinished.connect(self._changed)
        form.add_row("Location", self.location)
        self.side = QLineEdit()
        self.side.setAccessibleName("Text beside the name")
        self.side.setToolTip("Shown beside the location's name on the chart, where its capacity would be. Used only "
                             "for a location with no capacity given.")
        self.side.textChanged.connect(lambda _t: self._edited())
        form.add_row("Text beside the name", self.side)
        lay.addLayout(grid)
        lay.addWidget(QLabel("Notes, one per line. For a note in two columns, type "
                             f"'{notes.SPLIT.strip()}' between them:"))
        self.text = QPlainTextEdit()
        self.text.setAccessibleName("Notes")
        self.text.textChanged.connect(self._edited)
        lay.addWidget(self.text, 1)
        self.state = _note("")
        self.state.setAccessibleName("Notes state")
        lay.addWidget(self.state)
        for label, slot, tip in (
                ("Copy from earlier timetable", self.copy, "Put the earlier timetable's notes for this location in "
                                                            "the boxes, to change. Press Save to keep them."),
                ("Remove notes", self.remove, "Show no notes for this location in this timetable."),
                ("Back to built-in", self.reset, "Use the built-in layout's notes for this location again.")):
            b = QPushButton(label)
            b.setToolTip(tip)
            b.clicked.connect(slot)
            bar.addWidget(b)
        bar.addStretch(1)
        bar.addWidget(_save_button(self.save))
        self._operator()

    def _edited(self) -> None:
        if not self._busy and self._berth() is not None:
            self.dirty = True

    def _wanted(self) -> Tuple[str, int, str]:
        return _chosen(self.op), self.timetable.currentIndex(), self.location.currentText().strip()

    def _changed(self) -> None:
        """Another operator, timetable or location chosen: its notes shown, once changed ones are saved or left."""
        wanted = self._wanted()
        if self._busy or wanted == self._at:
            return
        if self.dirty and not self._leave():
            _choose(self.op, self._at[0])
            self.timetable.setCurrentIndex(self._at[1])
            self.location.setCurrentText(self._at[2])
            return
        if wanted[0] != self._at[0]:
            self._operator()
        else:
            self._show()

    def _leave(self) -> bool:
        """Ask about changed notes before others are shown: False to stay on them."""
        name = self._at[2]
        self._busy = True
        try:
            answer = ask_save(self, f"Save the changes to the notes for {name} first?", TITLE)
            if answer == "save":
                return self._keep(self._typed())
            return answer == "discard"
        finally:
            self._busy = False

    def _operator(self) -> None:
        from rstools.berthing import notes
        self._busy = True
        self.berths, problem = notes.choices(_chosen(self.op))
        names = list(self.berths)
        self.location.clear()
        self.location.addItems(names)
        completer = QCompleter(names, self.location)
        completer.setCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        completer.setFilterMode(Qt.MatchFlag.MatchContains)
        self.location.setCompleter(completer)
        self.location.setCurrentText(names[0] if names else "")
        self._show()
        if problem:
            self.state.setText(problem)

    def _tt(self) -> str:
        i = self._at[1]
        return self.timetables[i] if 0 <= i < len(self.timetables) else self.timetables[0]

    def _berth(self) -> Optional[tuple]:
        return self.berths.get(self._at[2])

    def _saved(self, tt: str) -> Dict[str, dict]:
        return self.data.setdefault(tt, {})

    def _show(self) -> None:
        from rstools.berthing import notes
        self._at = self._wanted()
        berth = self._berth()
        self._busy, self.dirty = True, False
        self.text.clear()
        self.side.clear()
        if berth is None:
            self.state.setText(notes.none_text(self._at[0], bool(self.berths)))
        else:
            k, blk = berth
            tt = self._tt()
            e = self._saved(tt).get(notes.saved_key(self._saved(tt), k))
            shown = e if e is not None else notes.entry_of(blk)
            self.side.setText(shown["label_note"])
            self.text.setPlainText("\n".join(shown["notes"]))
            self.state.setText(notes.state_text(e, len(self._saved(tt)), tt))
        self._busy = False

    def _store(self, e: Optional[dict]) -> bool:
        ok = self._keep(e)
        if ok:
            self._show()
        return ok

    def _keep(self, e: Optional[dict]) -> bool:
        """Save `e` as the shown location's notes (None: back to the built-in ones); False when they are not saved,
        with the boxes left as they are."""
        from rstools.berthing import notes
        berth = self._berth()
        if berth is None:
            QMessageBox.warning(self, TITLE, "Choose a location from the list.")
            return False
        saved = self._saved(self._tt())
        key = notes.saved_key(saved, berth[0])
        was = saved.get(key)
        if e is None:
            saved.pop(key, None)
        else:
            saved[key] = e
        ok = notes.save(self.data)
        if not ok:
            saved.pop(key, None)
            if was is not None:
                saved[key] = was
            QMessageBox.warning(self, TITLE, "The notes could not be saved: the settings folder cannot be written. "
                                             "Your changes are still on screen. " + FOLDER_NEXT)
        return ok

    def _typed(self) -> dict:
        from rstools.berthing import notes
        return notes.entry(self.side.text(), [x for x in self.text.toPlainText().splitlines() if x.strip()])

    def save(self) -> bool:
        from rstools.berthing import notes
        problem = notes.too_long([self.side.text(), *self.text.toPlainText().splitlines()])
        if problem:
            QMessageBox.warning(self, TITLE, problem)
            return False
        return self._store(self._typed())

    def remove(self) -> None:
        from rstools.berthing import notes
        self._store(notes.entry(removed=True))

    def reset(self) -> None:
        if sure(self, "Put this location's notes back to the built-in ones for this timetable?", TITLE):
            self._store(None)

    def copy(self) -> None:
        """The previous timetable's notes for this location (changed or built-in) into the boxes, to edit."""
        from rstools.berthing import notes
        berth = self._berth()
        i = self.timetables.index(self._tt())
        if berth is None or i == 0:
            QMessageBox.information(self, TITLE, "There is no earlier timetable in the list to copy from." if berth
                                    else "Choose a location from the list.")
            return
        before = self._saved(self.timetables[i - 1])
        e = before.get(notes.saved_key(before, berth[0])) or notes.entry_of(berth[1])
        self.side.setText(e["label_note"])
        self.text.setPlainText("\n".join(e["notes"]))
        self.state.setText(f"Copied from {notes.timetable_label(self.timetables[i - 1])}. Press Save to keep it.")


class RulesPage(QWidget):
    """The Network Rail rules built into the app, the Section 4 rule sets added (add, remove, choose the one in use)
    and where to download the latest rules (rstools.rules)."""

    def __init__(self, window) -> None:
        super().__init__()
        from datetime import date

        from rstools import rules
        self.window_ = window
        self.q = workers.SignalQueue()
        self.dispatcher = workers.Dispatcher(self.q, {"added": self._added, "progress": self._step,
                                                      "stopped": self._add_stopped}, self)
        lay, _foot = _frame(self)
        lay.addWidget(_note(rules.INTRO))
        built, bl = _vcard("Built into the app")
        for line in rules.built_in_lines(date.today()):
            bl.addWidget(_note(line))
        lay.addWidget(built)
        sets_box, sl = _vcard("Section 4 rule sets")
        self.table = QTableWidget(0, len(rules.SET_COLUMNS))
        self.fitted = FittedColumns(self.table)
        self.table.setAccessibleName("Section 4 rule sets")
        self.table.setHorizontalHeaderLabels([t for _c, t in rules.SET_COLUMNS])
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setAlternatingRowColors(True)
        self.table.verticalHeader().hide()
        self.table.setMinimumHeight(150)
        self.table.itemSelectionChanged.connect(self._buttons)
        sl.addWidget(self.table, 1)
        bar = QHBoxLayout()
        self.add_button = QPushButton("Add Section 4 rule set...")
        self.add_button.setToolTip("Read a set of Section 4 PDFs (one for each route) as a rule set of its own.")
        self.add_button.clicked.connect(self.add)
        self.use_button = QPushButton("Use this set")
        self.use_button.setToolTip("Check Section 4 possessions against the rule set selected.")
        self.use_button.clicked.connect(self.use)
        self.remove_button = QPushButton("Remove...")
        self.remove_button.setToolTip("Remove the rule set selected. The PDFs it was read from are not touched.")
        self.remove_button.clicked.connect(self.remove)
        for b in (self.add_button, self.use_button, self.remove_button):
            bar.addWidget(b)
        self.status = _note("")
        self.status.setAccessibleName("Rule sets status")
        self.job = JobControls(self.status, self)
        bar.addWidget(self.job)
        bar.addStretch(1)
        sl.addLayout(bar)
        sl.addWidget(self.status)
        lay.addWidget(sets_box, 1)
        latest, ll = _vcard("Latest rules")
        ll.addWidget(_note("The latest Timetable Planning Rules and Engineering Access Statement are on Network "
                           "Rail's website."))
        ll.addWidget(WebLink("Network Rail's operational rules page", rules.RULES_URL))
        lay.addWidget(latest)
        lay.addStretch(0)
        self.fill()

    def selected(self) -> str:
        rows = {i.row() for i in self.table.selectedIndexes()}
        if not rows:
            return ""
        item = self.table.item(min(rows), 1)
        return item.text() if item else ""

    def fill(self, select: str = "") -> None:
        from rstools import rules
        found = rules.list_sets()
        self.table.setRowCount(len(found))
        for r, s in enumerate(found):
            for c, value in enumerate(rules.set_row(s)):
                self.table.setItem(r, c, QTableWidgetItem(value))
            if s["name"] == select:
                self.table.selectRow(r)
        self.fitted.fit()
        if not found:
            self.status.setText(rules.NO_SETS)
        self._buttons()

    def _buttons(self) -> None:
        from rstools import rules
        name = self.selected()
        self.use_button.setEnabled(bool(name))
        self.remove_button.setEnabled(bool(name) and name != rules.BUILT_IN_S4)   # built in: cannot be removed

    def add(self) -> None:
        pdfs, _f = QFileDialog.getOpenFileNames(self, "Section 4 PDFs, one for each route", "",
                                                dialog_filter("section4"))
        if not pdfs:
            return
        name, ok = QInputDialog.getText(self, "Rule set name", "Name for this rule set (e.g. EAS 2028 v1):",
                                        text=os.path.splitext(os.path.basename(pdfs[0]))[0][:40])
        if not ok or not name.strip():
            return
        self.add_files(name.strip(), pdfs, ask=True)

    def add_files(self, name: str, pdfs: Sequence[str], ask: bool = False) -> None:
        from rstools import rules
        stored = rules.stored_name(name)          # the name it is kept under ('/' and the like replaced)
        if ask and stored in {s["name"] for s in rules.list_sets()} and not sure(
                self, f"Replace the rule set '{stored}'?", TITLE):
            return
        self.add_button.setEnabled(False)
        self.job.begin(self.q, "Reading the Section 4 PDFs...")
        paths = [os.path.normpath(p) for p in pdfs]
        workers.run_job(self.q, "added", lambda log: rules.add_section4_set(name, paths, log=log))

    def _step(self, text: str) -> None:
        self.job.step(text)

    def _add_stopped(self, saved: Sequence[str] = ()) -> None:
        self.job.end()
        self.add_button.setEnabled(True)
        self.status.setText("Stopped after the rule set was added." if saved else "Stopped: no rule set was added.")

    def _added(self, info, error: str) -> None:
        from rstools import rules
        self.job.end()
        self.add_button.setEnabled(True)
        if error:
            self.status.setText("")
            QMessageBox.critical(self, TITLE, error)
            return
        self.status.setText(rules.added_text(info))
        self.fill(info["name"])
        self._tell_timing()

    def use(self) -> None:
        from rstools import rules
        name = self.selected()
        if name:
            try:
                rules.use_set(name)
            except OSError as exc:
                self.status.setText(sentence(exc))
                return
            self.fill(name)
            self.status.setText(f"'{name}' is now the Section 4 rule set in use.")
            self._tell_timing()

    def remove(self, ask: bool = True) -> None:
        from rstools import rules
        name = self.selected()
        if not name or name == rules.BUILT_IN_S4:            # the built-in set cannot be removed
            return
        if not ask or sure(self, f"Remove the rule set '{name}'?\n\nThe PDFs it was read from are not touched.",
                           TITLE):
            try:
                rules.remove_set(name)
            except OSError as exc:
                self.status.setText(sentence(exc))
                return
            self.fill()
            self._tell_timing()

    def _tell_timing(self) -> None:
        """The Timing Tools tab's note of the rule set in use (if the tab is built)."""
        tab = getattr(self.window_, "made", {}).get("timing")
        if tab is not None and hasattr(tab, "show_rule_set"):
            tab.show_rule_set()


def _cannot_open(path: str) -> str:
    """Why a file chosen cannot be read, in plain words ('' when it opens)."""
    try:
        with open(path, "rb"):
            return ""
    except FileNotFoundError:
        why = "it could not be found. Choose it again."
    except OSError:
        why = "it could not be opened. Close it if it is open in another program, then try again."
    return f"{os.path.basename(path)} was not read: {why}"


class CrewRulesPage(QWidget):
    """The crew diagram compendium's rules, read into editable lists in the data folder (rstools.crew.compendium):
    read again, open a list or the folder."""

    def __init__(self, window) -> None:
        super().__init__()
        from rstools.crew import compendium
        self.window_ = window
        lay, _foot = _frame(self)
        lay.addWidget(_note("Read your crew diagram compendium (Word) into lists the app uses: the berthing chart's "
                            "compendium rules and the Stats Pack's attach, detach and change-ends check. They are "
                            "kept on this PC only. Read the next issue the same way; a list you have edited is kept "
                            "until a compendium that gives it is read again."))
        box, bl = _vcard("Lists")
        self.table = QTableWidget(0, 3)
        self.fitted = FittedColumns(self.table)
        self.table.setAccessibleName("Crew rules lists")
        self.table.setHorizontalHeaderLabels(["List", "Rows", "Read from"])
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.verticalHeader().hide()
        self.table.setMinimumHeight(220)
        self.table.itemSelectionChanged.connect(self._buttons)
        self.table.itemDoubleClicked.connect(lambda _i: self.open_list())
        bl.addWidget(self.table, 1)
        bar = QHBoxLayout()
        self.read_button = QPushButton("Read compendiums...")
        self.read_button.setToolTip("Read one or more compendium parts saved as Word (the compendium, its taxi "
                                    "times, walking times). The lists they give replace the ones kept from the "
                                    "same operator; walking times replace only those read from the same kind of file.")
        self.read_button.clicked.connect(self.read)
        self.open_button = QPushButton("Open in Excel")
        self.open_button.setToolTip("Open the list selected, to check or edit it.")
        self.open_button.clicked.connect(self.open_list)
        folder_button = QPushButton("Open folder")
        folder_button.setToolTip("Open the folder the lists are kept in.")
        folder_button.clicked.connect(lambda: self._open(compendium.folder()))
        self.points_button = QPushButton("Read crew prints...")
        self.points_button.setToolTip("Read TRENT crew prints saved as Word, then the Attune XML whose locations "
                                      "they are linked to: the relief points, and each turn's trains for the date "
                                      "splits report. Rows you add to the relief points yourself are kept.")
        self.points_button.clicked.connect(self.points)
        for b in (self.read_button, self.points_button, self.open_button, folder_button):
            bar.addWidget(b)
        bar.addStretch(1)
        bl.addLayout(bar)
        self.status = _note("")
        self.status.setAccessibleName("Crew rules status")
        bl.addWidget(self.status)
        self.job = JobControls(self.status, self)
        bar.addWidget(self.job)
        lay.addWidget(box, 1)
        self.q = workers.SignalQueue()
        self.dispatcher = workers.Dispatcher(self.q, {"points": self._pointed, "read": self._read,
                                                      "progress": self.job.step, "stopped": self._stopped}, self)
        self._key = ""                                     # the job under way: "points" or "read"
        self._next: List[Callable[[], None]] = []          # (prints dropped with a compendium: read after it)
        self._before = ""                                  # what the job before those said
        self.fill()

    def points(self) -> None:
        prints, _f = QFileDialog.getOpenFileNames(self, "TRENT crew prints (Word)", "",
                                                  dialog_filter("crew_print"))
        if not prints:
            return
        self.take_prints(prints)

    def take_prints(self, prints: Sequence[str]) -> None:
        """Crew prints chosen or dropped: whether to link them to an Attune XML, and which, is asked, then they are
        read. Cancel at either leaves them."""
        B = QMessageBox.StandardButton
        answer = QMessageBox.question(self, TITLE, "Link the relief points to an Attune XML?\n\nYes: choose the XML "
                                      "next. No: read the prints without TIPLOCs.", B.Yes | B.No | B.Cancel, B.Yes)
        xml = ""
        if answer == B.Yes:
            xml, _f = QFileDialog.getOpenFileName(self, "The Attune XML to link the relief points to", "",
                                                  dialog_filter("xml"))
        if answer == B.No or xml:
            self.work_out(prints, [xml] if xml else [])

    def _begin(self, text: str, key: str, job: Callable[[Callable[[str], None]], object]) -> None:
        """One job at a time on a helper thread; another asked for meanwhile follows it."""
        if self.job.running:
            self._next.append(lambda: self._begin(text, key, job))
            return
        self._key = key
        for b in (self.read_button, self.points_button):
            b.setEnabled(False)
        self.job.begin(self.q, text)
        workers.run_job(self.q, key, job)

    def _ended(self, said: str) -> None:
        """A job has ended, with what it says; the next one waiting starts, and says this too when it ends."""
        self.job.end()
        said = f"{self._before} {said}".strip()
        self._before = ""
        self.status.setText(said)
        for b in (self.read_button, self.points_button):
            b.setEnabled(True)
        if self._next:
            self._before = said
            self._next.pop(0)()

    def work_out(self, prints: Sequence[str], xmls: Sequence[str]) -> None:
        from rstools.crew import reliefs

        def job(log):
            rows, work, turns, said = reliefs.read_prints([os.path.normpath(p) for p in prints],
                                                          [os.path.normpath(x) for x in xmls], log)
            reliefs.keep("crew_work", work)
            reliefs.keep("crew_turns", turns)
            return said, len(reliefs.keep("relief_points", rows)), len(reliefs.only_worked(work))
        self._begin("Reading the crew prints...", "points", job)

    def _stopped(self, *_a) -> None:
        self._next.clear()
        self._ended("Stopped: the relief points were not changed." if self._key == "points" else
                    "Stopped: the crew rules were not changed.")

    def _pointed(self, result, error: str) -> None:
        if error:
            self._ended(error)
            return
        said, n, work = result
        self.fill()
        self._ended(f"{said}. The relief points list has {plural(n, 'row')}; "
                    f"the work of its turns ({plural(work, 'train')}) is kept for the date splits report.")

    def fill(self) -> None:
        from rstools.crew import compendium
        lists = compendium.load(warn=self.status.setText)
        self.names = list(compendium.LISTS)
        self.table.setRowCount(len(self.names))
        for r, name in enumerate(self.names):
            rows = lists[name]
            sources = sorted({x.get("Source", "") for x in rows} - {""})
            for c, value in enumerate((compendium.LISTS[name][1], str(len(rows)) if rows else "Not read",
                                       ", ".join(sources))):
                self.table.setItem(r, c, QTableWidgetItem(value))
        self.fitted.fit()
        self._buttons()

    def _buttons(self) -> None:
        self.open_button.setEnabled(bool(self.table.selectedIndexes()))

    def _open(self, path: str) -> None:
        from tpt_qt.winhost import open_path
        if not os.path.splitext(path)[1]:
            os.makedirs(path, exist_ok=True)
        problem = open_path(path)
        if problem:
            self.status.setText(problem)

    def open_list(self) -> None:
        from rstools.crew import compendium
        rows = sorted({i.row() for i in self.table.selectedIndexes()})
        if not rows:
            return
        path = os.path.join(compendium.folder(), self.names[rows[0]] + ".csv")
        if not os.path.exists(path):
            self.status.setText("That list has not been read yet: read a compendium that gives it first.")
            return
        self._open(path)

    def read(self) -> None:
        files, _f = QFileDialog.getOpenFileNames(self, "Crew diagram compendiums (Word, or PDF for walking times)",
                                                 "", dialog_filter("compendium"))
        if files:
            self.read_files(files)

    def read_files(self, files: Sequence[str]) -> None:
        """Compendiums read into the lists on a helper thread (a long one takes seconds). A file that has gone or
        cannot be opened is left out and said in plain words."""
        from rstools.crew import compendium
        paths = [os.path.normpath(p) for p in files]

        def job(log):
            log(f"Reading {plural(len(paths), 'compendium')}...")
            closed = {p: _cannot_open(p) for p in paths}
            kept, errors = compendium.add([p for p in paths if not closed[p]])
            return kept, [text for text in closed.values() if text] + list(errors)
        self._begin("Reading the compendiums...", "read", job)

    def _read(self, result, error: str) -> None:
        from rstools.crew import compendium
        self.fill()
        if error:
            self._ended(error)
            return
        kept, errors = result
        said = [f"{compendium.LISTS[k][1].split(':')[0]} ({n})" for k, n in kept.items() if n]
        self._ended((f"Read {plural(len(said), 'list')}: {', '.join(said)}." if said else "No lists were read.")
                    + (" " + " ".join(errors) if errors else ""))


class SettingsWindow(QDialog):
    def __init__(self, window) -> None:
        super().__init__(window)
        self.window_ = window
        self.setWindowTitle(TITLE)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(theme.GAP, theme.PAGE_PAD - 4, theme.PAGE_PAD - EDGE, theme.PAGE_PAD - 4)
        lay.setSpacing(theme.PAGE_PAD)
        self.search = search_box("Search Settings", "Search Settings")
        self.search.setToolTip("Find a page by its name or by a setting on it. Enter opens the first.")
        self.search.setMinimumWidth(0)
        self.search.textChanged.connect(lambda _t: self._find())
        self.search.returnPressed.connect(self._open_first)
        self.nav = QListWidget()
        self.nav.setObjectName("settingsNav")           # (styled as the main window's navigation: tpt_qt.theme)
        self.nav.setAccessibleName("Settings pages")
        self.nav.setSpacing(1)
        self.nothing = note("")
        self.nothing.setAccessibleName("Search result")
        self.stack = QStackedWidget()
        self.heading = QLabel("")
        self.heading.setProperty("role", "title")
        self.heading.setFont(theme.title_font(self.heading.font()))
        self.heading.setAccessibleName("Settings page")
        self.saving = note("")                           # (how the page saves, in the same place on every page)
        right = QVBoxLayout()
        right.setSpacing(theme.GAP + 2)
        head = QVBoxLayout()
        head.setSpacing(2)
        head.addWidget(self.heading)
        head.addWidget(self.saving)
        right.addLayout(head)
        right.addWidget(self.stack, 1)
        side = QVBoxLayout()
        side.setSpacing(theme.GAP)
        side.addWidget(self.search)
        side.addWidget(self.nothing)
        side.addWidget(self.nav, 1)
        lay.addLayout(side)
        lay.addLayout(right, 1)
        self.pages: Dict[str, QWidget] = {}
        self._fill_nav()
        self._fit_nav()
        self.nav.setFocus()                              # (the arrow keys go through the pages, as before the search)
        self.nav.currentTextChanged.connect(self._chosen)
        changed = getattr(window, "option_changed", None)
        if changed is not None:
            changed.connect(self._follow)
        help_key = QShortcut(QKeySequence("F1"), self)     # (the main window's F1 never reaches this window)
        help_key.activated.connect(self.open_guide)
        self.help_key = help_key
        # one size for every page (a tall page scrolls inside it), within the screen: 150% on a 1080p screen included
        screen = self.screen().availableGeometry() if self.screen() is not None else None
        grown = max(1.0, TEXT_SIZES.get(self.window_.opts.text_size, ("", 1.0))[1])     # (larger text: wider, never
        width, height = round(USUAL_SIZE[0] * grown), USUAL_SIZE[1]              # scrolled sideways)
        kept = str(getattr(window.opts, "settings_size", "") or "")             # (as it was last left)
        if kept:
            width, height = (max(int(n), least) for n, least in zip(kept.split("x"), LEAST_SIZE))
        if screen is not None:
            width, height = min(width, screen.width() - 40), min(height, screen.height() - 60)
        self.resize(width, height)
        self._own_size = self.size()                     # (the size it gave itself: kept only once changed by hand)

    def _chosen(self, page: str) -> None:
        if page:                                         # (none while a search hides the page shown)
            self.show_page(page)

    def _fill_nav(self, found: Optional[Sequence[str]] = None) -> None:
        """The pages under their groups' headings, or the ones a search `found`, best first."""
        self.nav.blockSignals(True)
        self.nav.clear()
        if found is None:
            for title, pages in SETTINGS_GROUPS:
                head = QListWidgetItem(title)
                head.setFlags(Qt.ItemFlag.NoItemFlags)   # (never chosen: the arrow keys pass over it)
                head.setFont(theme.group_font(self.font()))
                self.nav.addItem(head)
                self.nav.addItems(list(pages))
        else:
            self.nav.addItems(list(found))
        shown = self.nav.findItems(self.heading.text(), Qt.MatchFlag.MatchExactly) if self.heading.text() else []
        if shown:
            self.nav.setCurrentItem(shown[0])
        else:
            self.nav.setCurrentRow(-1)
        self.nav.blockSignals(False)

    def _find(self) -> None:
        from rstools.settings_find import find
        text = self.search.text().strip()
        found = find(text) if text else None
        self._fill_nav(found)
        self.nothing.setText("Nothing found." if found == [] else "")

    def _open_first(self) -> None:
        """Enter in the search box: the first page found."""
        first = self.nav.item(0)
        if self.search.text().strip() and first is not None:
            self.show_page(first.text())

    def _fit_nav(self) -> None:
        """The pages' list as wide as its longest name at the text size, the search box over it as wide."""
        wide = max(theme.NAV_WIDTH - 16, self.nav.sizeHintForColumn(0) + self.nav.verticalScrollBar().sizeHint().width()
                   + 2 * theme.GAP)
        self.nav.setFixedWidth(wide)
        self.search.setFixedWidth(wide)
        self.nothing.setFixedWidth(wide)

    def _follow(self, key: str) -> None:
        """The text made larger or smaller while Settings is open: what is sized from it fitted again."""
        from tpt_qt.widgets import alive
        if key != "text_size" or not alive(self):
            return
        self.heading.setFont(theme.title_font(QApplication.font()))
        self._find()
        self._fit_nav()
        QTimer.singleShot(0, self, self._widen)          # (once the page has its new sizes)

    def _widen(self) -> None:
        """Wider, within the screen, when the page shown needs it: its cards never run off the right edge."""
        page = self.stack.currentWidget()
        area = page.findChild(SteadyScroll) if page is not None else None
        inner = area.widget() if area is not None else None
        screen = self.screen()
        if area is None or inner is None or screen is None or not self.isVisible():
            return
        more = inner.minimumSizeHint().width() - area.viewport().width()
        width = min(self.width() + more, screen.availableGeometry().width() - 40)
        if more > 0 and width > self.width():
            by_hand = self.size() != self._own_size
            self.resize(width, self.height())
            if not by_hand:
                self._own_size = self.size()

    def open_guide(self) -> None:
        """F1: the user guide at the section for the page shown."""
        from tpt_qt import dialogs
        from rstools import guide
        chapter, section = guide.SETTINGS_SECTIONS[self.current_page()]
        dialogs.guide_window(self.window_, chapter, section)

    def current_page(self) -> str:
        return self.heading.text() or "General"

    def _make(self, page: str) -> QWidget:
        maker: Dict[str, Callable[[], QWidget]] = {"General": lambda: GeneralPage(self.window_),
                                                    "Updates": lambda: UpdatesPage(self.window_),
                                                    ACCOUNTS: lambda: AccountsPage(self.window_),
                                                    "File limits": lambda: LimitsPage(self.window_),
                                                    "Berthing locations": lambda: BerthingPage(self.window_),
                                                    "Berthing notes": lambda: NotesPage(self.window_),
                                                    "Section 4 rules": lambda: RulesPage(self.window_),
                                                    "Crew rules": lambda: CrewRulesPage(self.window_)}
        return maker.get(page, lambda: ListPage(self.window_, page))()

    def show_page(self, page: str) -> None:
        if page not in PAGES:
            page = "General"
        if page not in self.pages:
            self.pages[page] = self._make(page)
            self.stack.addWidget(self.pages[page])
            for button in self.pages[page].findChildren(QPushButton):     # Enter never presses Save by itself
                button.setAutoDefault(False)
                button.setDefault(False)
        self.stack.setCurrentWidget(self.pages[page])
        self._look_again()
        self.heading.setText(page)
        self.saving.setText(settings_saving(page))
        searched = getattr(self.pages[page], "find_setting", None)
        if callable(searched) and self.search.text().strip():
            searched(self.search.text())
        QTimer.singleShot(0, self, self._widen)
        items = self.nav.findItems(page, Qt.MatchFlag.MatchExactly)
        if items and not (self.nav.currentItem() is items[0] and items[0].isSelected()):
            self.nav.setCurrentItem(items[0])

    def _look_again(self) -> None:
        look = getattr(self.stack.currentWidget(), "look_again", None)
        if callable(look):
            look()

    def changeEvent(self, event) -> None:
        """Back from Excel: the list shown is looked at again."""
        super().changeEvent(event)
        if event.type() == QEvent.Type.ActivationChange and self.isActiveWindow():
            self._look_again()

    def unsaved(self) -> List[str]:
        return [name for name, p in self.pages.items() if getattr(p, "dirty", False)]

    def reject(self) -> None:
        """Esc and the close button both end here (QDialog.closeEvent calls reject): unsaved changes are asked
        about first, and Cancel, or a save that fails, keeps the window open."""
        left = self.unsaved()
        if left:
            answer = ask_save(self, f"Save the changes to {', '.join(left)}?", TITLE)
            if answer == "cancel":
                return
            if answer == "save":
                for name in left:
                    if not self.pages[name].save():              # type: ignore[attr-defined]
                        return
        jobs = [job for job in (getattr(p, "job", None) for p in self.pages.values())
                if isinstance(job, JobControls) and job.running]
        if jobs and not sure(self, "Files are still being read. Stop, and close Settings?\n\nStopping changes "
                                   "nothing.", TITLE):
            return
        for job in jobs:
            if job.running:                              # (it may have ended while the question was open)
                job._stop()
        super().reject()

    def done(self, result: int) -> None:
        for page in self.pages.values():
            leave = getattr(page, "leave", None)
            if callable(leave):
                leave()
        if self.size() != self._own_size:
            self.window_.set_option("settings_size", f"{self.width()}x{self.height()}")
        super().done(result)


def open_settings(window, page: str = "General") -> SettingsWindow:
    from tpt_qt.widgets import alive
    win: Optional[SettingsWindow] = getattr(window, "settings_win", None)
    if not isinstance(win, SettingsWindow) or not alive(win) or not win.isVisible():
        win = SettingsWindow(window)
        window.settings_win = win
        win.show()
    win.search.clear()                               # (a search left in the box may hide the page asked for)
    win.show_page(page)
    win.raise_()
    win.activateWindow()
    return win
