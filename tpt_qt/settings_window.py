"""Settings: the pages down the left (styled as the main window's navigation), the chosen page on the right, its
sections in cards. A change applies at once; only the account and keys, the GitHub token and the lists have a Save.
General (theme, text size, the output folder, notices, recent files, Imported files), Updates, Accounts and keys,
File limits, the settings lists (fleet data, depots, stabling locations, corridors, track map names), each list in a
table that draws only the rows in view, Berthing locations, Berthing notes and Rules. F1 opens
the user guide at the page's section. The lists, their checks, words and files are the backend's (rstools.list_pages,
rstools.table_rows, rstools.limits_edit, rstools.berthing.sets and notes, rstools.rules)."""
from __future__ import annotations

import os
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

from PySide6.QtCore import Qt
from PySide6.QtGui import QKeySequence, QShortcut, QStandardItem, QStandardItemModel
from PySide6.QtWidgets import (QAbstractItemView, QButtonGroup, QCheckBox, QComboBox, QCompleter, QDialog,
                               QFileDialog, QGridLayout, QGroupBox, QHBoxLayout, QInputDialog, QLabel, QLineEdit,
                               QListWidget, QMessageBox, QPlainTextEdit, QPushButton, QRadioButton, QScrollArea,
                               QStackedWidget, QTableView, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget)

from rstools.filetypes import dialog_filter
from rstools.naming import plural
from rstools.palette import TEXT_SIZES
from rstools.run_texts import SETTINGS_PAGES
from tpt_qt import APP_TITLE, theme, workers
from tpt_qt.widgets import (ACCOUNTS_PAGE, Form, JobControls, LabelColumn, Pills, card, fit_table,
                            note, search_box, typing_in)

START_PIN = ("right-click TrainPlanningTools.exe in its folder and choose Pin to Start, or Show more options > "
             "Send to > Desktop (create shortcut)")
TITLE = f"{APP_TITLE} - Settings"
ACCOUNTS = ACCOUNTS_PAGE           # 'Accounts and keys' (was 'Live data' before 4.37)
PAGES = SETTINGS_PAGES             # the pages down the left, in order
CHART_TYPES = ("SNGX", "TLGN")
NOTE_MOST = 640                     # px: a note wraps at this width
SAVED_PLACEHOLDER = "Saved (type to change it)"
# the user guide's place for each page, F1 in Settings: (chapter, start of the section's name; None: the chapter)
GUIDE = {"General": ("Saved settings, notifications and help", "Appearance"),
         "Updates": ("Saved settings, notifications and help", None),
         ACCOUNTS: ("Track map", "Live trains"),
         "File limits": ("Saved settings, notifications and help", None),
         "Fleet data": ("Stats Pack", "Fleet data"), "Depots": ("Stats Pack", "Unit reports"),
         "Stabling locations": ("Stats Pack", "Unit reports"), "Corridors": ("Stats Pack", "Capacity report"),
         "Berthing locations": ("Stock Tools", "Berthing charts"), "Berthing notes": ("Stock Tools", "Berthing charts"),
         "Track map names": ("Track map", "Track map names"),
         "Section 4 rules": ("Timing Tools", "Check an Attune XML against Section 4"),
         "Crew rules": ("Stock Tools", "Crew rules from a compendium")}


FOLDER_NEXT = "Check the app's folder is not read-only (or move the app to a folder of your own), then save again."


def guide_place(page: str) -> Tuple[Optional[str], Optional[str]]:
    """(chapter, section) of the user guide for a Settings page: the first section whose name starts as GUIDE says
    (the guide's own words, looked up when asked), else its chapter."""
    chapter, start = GUIDE.get(page, ("Saved settings, notifications and help", None))
    if start:
        from rstools import guide
        for name, sections in guide.GUIDE:
            if name == chapter:
                found = next((s for s, _p in sections if s.startswith(start)), None)
                return chapter, found
    return chapter, None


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
        area = QScrollArea(page)
        area.setObjectName("settingsScroll")
        area.setWidgetResizable(True)
        area.setFrameShape(QScrollArea.Shape.NoFrame)
        inner = QWidget()
        inner.setObjectName("settingsBody")
        body = QVBoxLayout(inner)
        body.setContentsMargins(0, 0, theme.GAP, 0)          # (room for the scroll bar beside the cards)
        area.setWidget(inner)
        outer.addWidget(area, 1)
    else:
        body = QVBoxLayout()
        outer.addLayout(body, 1)
    body.setSpacing(theme.CARD_GAP)
    foot = QHBoxLayout()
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
                                  ("keep_imported", "Keep a copy of each file brought in (Imported files), so "
                                                    "remembered files still open after the original is moved",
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
        start_lay.addWidget(_note("To open the app from the Start menu or the desktop, " + START_PIN + "."))
        for c in (runs, files, start):
            body.addWidget(c)
        body.addStretch(1)

    def _backups_card(self, labels) -> QWidget:
        """Daily backups (rstools/backup.py): a folder, off while it is blank; Restore from a backup..."""
        from tpt_qt.widgets import FileBox, open_folder
        box = card("Backups")
        form = Form(box, labels)
        self.backup_folder = FileBox("Back up daily to", lambda: [], open_folder("Choose the folder for backups"))
        self.backup_folder.set_text(self.window_.opts.backup_folder)
        self.backup_folder.edit.setPlaceholderText("No backups")
        self.backup_folder.edit.editingFinished.connect(self._apply_backup)
        self.backup_folder.changed.connect(lambda _t: None if typing_in(self.backup_folder.edit)
                                           else self._apply_backup())
        form.add_row("Back up daily to", self.backup_folder, key="backup_folder")
        form.add_note("Once a day while the app is open, your settings and lists, the signalling Live trains has "
                      "learned and the running record are copied to this folder (for example one in OneDrive), and "
                      "the last 7 copies kept. Passwords and keys are never copied.").setMaximumWidth(NOTE_MOST)
        self.backup_note = form.add_note()
        self.backup_note.setAccessibleName("Backup status")
        restore = QPushButton("Restore from a backup...")
        restore.setToolTip("Bring back all or chosen parts of a backup, from this PC or your other one.")
        restore.clicked.connect(self.restore_backup)
        form.add_full(restore, under_label=True)
        self._show_last_backup()
        return box

    def _show_last_backup(self) -> None:
        from rstools import backup
        got = backup.backups(self.window_.opts.backup_folder)
        self.backup_note.setText(f"Last backup: {got[0][0]}." if got else "")

    def _apply_backup(self) -> bool:
        from tpt_qt.widgets import set_warn
        folder = self.backup_folder.text()
        if folder == (self.window_.opts.backup_folder or "").strip():
            return True
        if folder and not os.path.isdir(folder):
            set_warn(self.backup_note, True)
            self.backup_note.setText("That folder is not there. Choose a folder that exists, or leave the box empty "
                                     "for no backups.")
            return False
        set_warn(self.backup_note, False)
        if not self.window_.set_option("backup_folder", folder):
            set_warn(self.backup_note, True)
            self.backup_note.setText("The folder could not be kept: the settings folder cannot be written. "
                                     + FOLDER_NEXT)
            return False
        watch = getattr(self.window_, "backup_watch", None)
        if watch is not None:
            watch.start()
        self._show_last_backup()
        return True

    def restore_backup(self) -> None:
        from tpt_qt.backup_ui import restore_dialog
        restore_dialog(self.window_, self)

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
        if not typing_in(self.output_root.edit) or not text.strip():
            self._apply_root()

    def _apply_root(self) -> bool:
        """Settings > General's 'Save outputs to': kept when it is blank (Downloads) or a folder on this PC that is
        there; else the note says why and the folder in use stays."""
        from rstools.fsutil import check_output_folder
        from tpt_qt.widgets import set_warn
        folder = self.output_root.text()
        if folder == (self.window_.opts.output_root or "").strip():
            return True
        verdict, _message = check_output_folder(folder)
        if verdict != "ok":
            set_warn(self.root_note, True)
            self.root_note.setText("That folder is not there, or is not on this PC. Choose a folder that exists on "
                                   "this PC, or leave the box empty for Downloads.")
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
    signalling tables; the HSP key (Check running against the plan); the Knowledgebase keys (data on the network).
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
        forget = QPushButton("Forget the account and keys")
        forget.setToolTip("Remove the saved Network Rail open data account, HSP and Knowledgebase keys, and the file "
                          "exchange's GitHub keys and passphrase from this PC. The days to keep and the signalling "
                          "tables stay.")
        forget.clicked.connect(self.forget)
        row = QWidget()
        buttons = QHBoxLayout(row)
        buttons.setContentsMargins(0, 0, 0, 0)
        buttons.addWidget(self.test_button)
        buttons.addWidget(forget)
        buttons.addStretch(1)
        form.add_full(row, under_label=True)
        form.add_note(
            "Used by Live trains, which shows real trains now on the track map's network and track diagrams, and by "
            "Help > Data updates, which fetches Network Rail's reference files (SMART and CORPUS) with it. It is your "
            f"own free Network Rail open data account ({account.SIGN_UP}), with the TD, train movements, VSTP and "
            "SCHEDULE feeds switched on for it. The password is kept protected for your Windows login and is only sent "
            "to Network Rail. Network Rail's live feeds connect without encryption, so give this account a password "
            "you use nowhere else.").setMaximumWidth(NOTE_MOST)
        from PySide6.QtWidgets import QSpinBox
        self.days = QSpinBox()
        self.days.setRange(1, 3650)
        self.days.setValue(account.keep_days())
        self.days.setSuffix(" days")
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
        self.remove_tables_button = QPushButton("Remove all tables")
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
            "Used by Timing Tools' Check running against the plan: your own Rail Data Marketplace key for Historical "
            "Service Performance (HSP). Subscribe to HSP at raildata.org.uk and copy the Consumer key from its API "
            "access page. It is kept protected for your Windows login and is only sent to the Rail Data "
            "Marketplace.").setMaximumWidth(NOTE_MOST)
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
        body.addWidget(keys)
        body.addWidget(self._exchange_card(labels))
        body.addWidget(self._sharing_card(labels))
        body.addStretch(1)
        self.status = _note("")
        self.status.setAccessibleName("Accounts and keys status")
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
        form.add_full(check, under_label=True)
        form.add_note(
            "Sends files between your home and work copies of the app through a private GitHub repository of your "
            "own: Recent outputs > Send to my other PC..., or Send on a tool's Open menu. Each file is encrypted on "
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
        box = card("Share what Live learns")
        form = Form(box, labels)
        self.learn_on = QCheckBox("Share what Live learns, once a day")
        self.learn_on.setChecked(setup.share_learning)
        form.add_full(self.learn_on, under_label=True)
        self.learn_repo = QLineEdit(setup.learn_repo)
        self.learn_repo.setAccessibleName("Public repository for what Live learns")
        self.learn_repo.setPlaceholderText("owner/name of your public data repository")
        form.add_row("Repository", self.learn_repo, optional=True)
        self.learn_key = QLineEdit()
        self.learn_key.setEchoMode(QLineEdit.EchoMode.Password)
        self.learn_key.setAccessibleName("GitHub key for sharing what Live learns")
        self.learn_key.setPlaceholderText(SAVED_PLACEHOLDER if setup.learn_token else "Leave blank to use the file "
                                          "exchange's key")
        form.add_row("GitHub key", self.learn_key, optional=True)
        form.add_note(
            "Once a day while the app is open, what Live has learned on this PC of the train describer's signalling "
            "(what each signalling bit means, where track sections are, and the signalling tables you added) goes "
            "to a public repository of yours, and the weekly signalling update adds it for every copy of the app. "
            "No train, message or file of yours is sent."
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
            watch.check(quiet=False)
            self.status.setText("Looking for files from your other PC: the window's status line says what was found.")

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
        from tpt_qt.widgets import sure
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
        email = self.email.text().strip()
        typed = self.password.text()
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
        self.status.setText("Saved." if email else "Saved. Add your account's email to use Live trains.")
        return True

    def forget(self) -> None:
        from rstools import exchange
        from rstools.livefeed import account
        if QMessageBox.question(
                self, TITLE, "Forget the Network Rail open data account, the HSP and Knowledgebase keys, and the file "
                "exchange's GitHub keys and passphrase on this PC?\n\nLive trains, the delay check and the file "
                "exchange need them typed again. The days to keep and the signalling tables stay.",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No) != QMessageBox.StandardButton.Yes:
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
    """The File limits: each box applies when it is left (or Enter), when it holds a positive number; Back to
    built-in puts every limit back at once."""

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
        more = [n for n in limits.DEFAULTS if n not in COMMON_LIMITS]     # (every limit a refusal can name is here)
        labels = LabelColumn(most=380)
        for title, names in (("Common limits", COMMON_LIMITS), ("More limits", more)):
            if not names:
                continue
            box_card = card(title)
            form = Form(box_card, labels)
            for name in names:
                box = QLineEdit(_show(now[name], _is_mb(name)))
                box.setAccessibleName(_limit_label(name))
                box.setMaximumWidth(120)
                box.editingFinished.connect(lambda n=name: self.apply(n))
                self.boxes[name] = box
                form.add_row(_limit_label(name) + (" (MB)" if _is_mb(name) else ""), box, key=name)
            body.addWidget(box_card)
        body.addStretch(1)
        reset = QPushButton("Back to built-in")
        reset.setToolTip("Put every limit back to the app's own.")
        reset.clicked.connect(self.reset)
        self.status = _note("")
        self.status.setAccessibleName("File limits status")
        foot.addWidget(reset, 0, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignBottom)
        foot.addWidget(self.status, 1)

    def apply(self, name: str) -> bool:
        """One limit, kept as soon as its box is left: a box that is not a positive number says so and the limit in
        use stays."""
        from rstools import limits
        from rstools.limits_edit import _is_mb, _limit_label, _show, parse_limit
        from tpt_qt.widgets import set_warn
        box = self.boxes[name]
        got = parse_limit(name, box.text())
        now = limits.current()
        if got is None:
            set_warn(self.status, True)
            self.status.setText(f"{_limit_label(name)}: '{box.text()}' is not a positive number, so the limit stays "
                                f"{_show(now[name], _is_mb(name))}.")
            return False
        if got == now[name]:
            return True
        return self._keep({**now, name: got}, f"{_limit_label(name)} changed. It is used from the next file read.")

    def save(self) -> bool:
        """Every box at once (a test, or a page that asks): False with the first that is not a positive number."""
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
        from tpt_qt.widgets import sure
        if not sure(self, "Put every file limit back to the built-in one?", TITLE):
            return
        for name, box in self.boxes.items():
            box.setText(_show(limits.DEFAULTS[name], _is_mb(name)))
        self._keep(dict(limits.DEFAULTS), "Back to the built-in limits.")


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
        self.columns = list_pages.columns(self.path, self.spec.default, self.spec.numbers, self.spec.widths)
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
        self.model.setHorizontalHeaderLabels([c.name for c in self.columns])
        self.model.itemChanged.connect(lambda _i: setattr(self, "dirty", True))
        from tpt_qt.widgets import NaturalSortProxy
        self.proxy = NaturalSortProxy(self)
        self.proxy.setSourceModel(self.model)
        self.proxy.setFilterKeyColumn(-1)                      # any column
        self.proxy.setFilterCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        self.proxy.setSortCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        self.table = QTableView()
        self.table.setModel(self.proxy)
        self.table.setAccessibleName(name)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setAlternatingRowColors(True)
        self.table.setSortingEnabled(True)
        self.table.sortByColumn(-1, Qt.SortOrder.AscendingOrder)   # the file's own order until a heading is clicked
        for i, c in enumerate(self.columns):
            self.table.setColumnWidth(i, c.width)
        self.table.horizontalHeader().setStretchLastSection(True)
        lay.addWidget(self.table, 1)
        self.status = _note("")
        self.status.setAccessibleName(f"{name} status")
        lay.addWidget(self.status)
        for text, slot, tip in (("Add row", self.add_row, "Add an empty row at the end of the list."),
                                ("Remove rows", self.remove_rows, "Remove the rows selected."),
                                ("Back to built-in", self.reset, "Put the app's own list back, in place of yours. "
                                                                 "It asks first."),
                                ("Open in Excel", self.open_file, "Open your copy of the list in Excel.")):
            b = QPushButton(text)
            b.setToolTip(tip)
            b.clicked.connect(slot)
            foot.addWidget(b)
        foot.addStretch(1)
        foot.addWidget(_save_button(self.save))
        self.load(self._read(self.path))
        if self.problem:
            self.status.setText(self.problem)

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
        fit_table(self.table, least=[c.width for c in self.columns])
        self.dirty = False
        self.filter()

    def filter(self) -> None:
        """Show only the rows with the searched text in any column (any letter case); every row when it is empty."""
        text = self.search.text().strip()
        self.proxy.setFilterFixedString(text)
        total = self.model.rowCount()
        self.shown.setText(f"Showing {self.proxy.rowCount():,} of {plural(total, 'row')}" if text else "")

    def shown_rows(self) -> List[int]:
        """The rows shown (their place in the file), in the order shown."""
        return [self.proxy.mapToSource(self.proxy.index(r, 0)).row() for r in range(self.proxy.rowCount())]

    def rows(self) -> List[Dict[str, str]]:
        out = []
        for r in range(self.model.rowCount()):
            row = {}
            for c, col in enumerate(self.columns):
                item = self.model.item(r, c)
                row[col.name] = item.text() if item else ""
            if any(v.strip() for v in row.values()):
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
        from tpt_qt.widgets import sure
        if not sure(self, f"Put {self.name} back to the built-in list?\n\nEvery row you added or changed is lost.",
                    TITLE):
            return
        self.load(self._read(self.spec.default))
        self.dirty = True
        if self.save():
            self.status.setText("Back to the built-in list.")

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
            QMessageBox.warning(self, TITLE, f"{self.name} could not be saved. Close the file if it is open in Excel, "
                                             "check the settings folder can be written to, and try again.")
            return False
        self.dirty = False
        self.status.setText(f"Saved: {self.path}")
        return True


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
        berth_list = QPushButton("Open berth list in Excel")
        berth_list.setToolTip("Open the list of berths and their codes in Excel.")
        berth_list.clicked.connect(self._berth_list)
        bar.addWidget(self.make_button)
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
        self.table.setAccessibleName("Berthing locations")
        self.table.setHorizontalHeaderLabels(list(sets.FIELDS))
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setAlternatingRowColors(True)
        for i, w in enumerate((170, 190, 160, 80, 90, 100)):
            self.table.setColumnWidth(i, w)
        self.table.itemChanged.connect(lambda _i: setattr(self, "dirty", True))
        lay.addWidget(self.table, 1)
        self.status = _note("")
        self.status.setAccessibleName("Berthing locations status")
        lay.addWidget(self.status)
        for text, slot, tip in (("Add row", self.add_row, "Add an empty row at the end of the list."),
                                ("Remove rows", self.remove_rows, "Remove the rows selected.")):
            b = QPushButton(text)
            b.setToolTip(tip)
            b.clicked.connect(slot)
            bottom.addWidget(b)
        bottom.addWidget(reset)
        bottom.addWidget(berth_list)
        bottom.addStretch(1)
        bottom.addWidget(_save_button(self.save))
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
        fit_table(self.table, least=(120, 120, 100, 70, 80, 90))
        self.filter()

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

    def rows(self) -> List[Dict[str, str]]:
        from rstools.berthing import sets
        out = []
        for r in range(self.table.rowCount()):
            row = {}
            for c, name in enumerate(sets.FIELDS):
                item = self.table.item(r, c)
                row[name] = item.text() if item else ""
            if any(v.strip() for v in row.values()):
                out.append(row)
        return out

    def reload(self) -> None:
        from rstools.berthing import sets
        self.load(sets.rows(self._shown))
        self.dirty = False
        self.info.setText(sets.describe(self._shown))

    def _operator(self) -> None:
        from rstools.berthing import sets
        other, wanted = self._shown, _chosen(self.op)
        if wanted == other:
            return
        if self.dirty:
            answer = QMessageBox.question(self, TITLE, f"Save the changes to the {other} locations first?\n\nYes "
                                                       f"saves them, No leaves them out, Cancel stays on {other}.",
                                          QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
                                          | QMessageBox.StandardButton.Cancel)
            if answer == QMessageBox.StandardButton.Cancel:
                _choose(self.op, other)
                return
            if answer == QMessageBox.StandardButton.Yes:
                if not sets.save_rows(other, self.rows(), "edited in Settings"):
                    QMessageBox.critical(self, TITLE, f"The {other} locations could not be saved: the settings "
                                                      "folder cannot be written. Your changes are still on screen. "
                                                      + FOLDER_NEXT)
                    _choose(self.op, other)
                    return
                self._tell_stock()
        self._shown = wanted
        self.reload()

    def add_row(self) -> None:
        self.search.clear()                  # (the new row is never hidden by the search)
        self.table.insertRow(self.table.rowCount())
        self.table.scrollToBottom()
        self.dirty = True

    def remove_rows(self) -> None:
        for r in sorted({i.row() for i in self.table.selectedIndexes() if not self.table.isRowHidden(i.row())},
                        reverse=True):
            self.table.removeRow(r)
            self.dirty = True
        self.filter()

    def save(self) -> bool:
        from rstools.berthing import sets
        ok = sets.save_rows(self._shown, self.rows(), self._source or "edited in Settings")
        self._source = ""
        if not ok:
            QMessageBox.warning(self, TITLE, f"The {self._shown} locations could not be saved: the settings folder "
                                             "cannot be written. " + FOLDER_NEXT)
            return False
        self.reload()
        self.status.setText("Saved.")
        self._tell_stock()
        return True

    def reset(self) -> None:
        from rstools.berthing import sets
        from tpt_qt.widgets import sure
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
        self.info.setText(("Stopped after the locations were saved. " if saved else
                           "Stopped: the locations were not changed. ") + sets.describe(self._shown))

    def _made(self, value, error: str) -> None:
        from rstools.berthing import sets
        sheets, paths, op = value or (None, [], self._shown)
        self.job.end()
        self.make_button.setEnabled(True)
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
        from rstools.berthing.mapping import ensure_user_copy
        self.window_.open_outputs([ensure_user_copy()], force=True)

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
        self.side.setAccessibleName("Beside the name (if no capacity)")
        self.side.textChanged.connect(lambda _t: self._edited())
        form.add_row("Beside the name (if no capacity)", self.side)
        lay.addLayout(grid)
        lay.addWidget(QLabel(f"Notes, one per line ('A{notes.SPLIT}B' for the two columns; a long note goes across "
                             "the day columns):"))
        self.text = QPlainTextEdit()
        self.text.setAccessibleName("Notes")
        self.text.textChanged.connect(self._edited)
        lay.addWidget(self.text, 1)
        self.state = _note("")
        self.state.setAccessibleName("Notes state")
        lay.addWidget(self.state)
        for label, slot, tip in (
                ("Copy from previous timetable", self.copy, "Put the previous timetable's notes for this location in "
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
            answer = QMessageBox.question(self, TITLE, f"Save the changes to the notes for {name} first?\n\nYes saves "
                                                       f"them, No leaves them out, Cancel stays on {name}.",
                                          QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
                                          | QMessageBox.StandardButton.Cancel)
            if answer == QMessageBox.StandardButton.Yes:
                return self._keep(self._typed())
            return answer == QMessageBox.StandardButton.No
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
            e = self._saved(tt).get(k)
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
        was = saved.get(berth[0])
        if e is None:
            saved.pop(berth[0], None)
        else:
            saved[berth[0]] = e
        ok = notes.save(self.data)
        if not ok:
            saved.pop(berth[0], None)
            if was is not None:
                saved[berth[0]] = was
            QMessageBox.warning(self, TITLE, "The notes could not be saved: the settings folder cannot be written. "
                                             "Your changes are still on screen. " + FOLDER_NEXT)
        return ok

    def _typed(self) -> dict:
        from rstools.berthing import notes
        return notes.entry(self.side.text(), [x for x in self.text.toPlainText().splitlines() if x.strip()])

    def save(self) -> bool:
        return self._store(self._typed())

    def remove(self) -> None:
        from rstools.berthing import notes
        self._store(notes.entry(removed=True))

    def reset(self) -> None:
        from tpt_qt.widgets import sure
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
        e = self._saved(self.timetables[i - 1]).get(berth[0]) or notes.entry_of(berth[1])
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
        self.table.setAccessibleName("Section 4 rule sets")
        self.table.setHorizontalHeaderLabels([t for _c, t, _w in rules.SET_COLUMNS])
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setAlternatingRowColors(True)
        self.table.verticalHeader().hide()
        for i, (_c, _t, w) in enumerate(rules.SET_COLUMNS):
            self.table.setColumnWidth(i, w)
        self.table.horizontalHeader().setStretchLastSection(True)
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
        link = QLabel(f'<a href="{rules.RULES_URL}">Network Rail\'s operational rules page</a>')
        link.setToolTip(rules.RULES_URL)
        link.setAccessibleName("Network Rail's operational rules page")
        link.setOpenExternalLinks(True)
        link.setTextInteractionFlags(Qt.TextInteractionFlag.TextBrowserInteraction)
        ll.addWidget(link)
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
        fit_table(self.table, least=[w for _c, _t, w in rules.SET_COLUMNS])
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
        if ask and stored in {s["name"] for s in rules.list_sets()} and QMessageBox.question(
                self, TITLE, f"Replace the rule set '{stored}'?") != QMessageBox.StandardButton.Yes:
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
            rules.use_set(name)
            self.fill(name)
            self.status.setText(f"'{name}' is now the Section 4 rule set in use.")
            self._tell_timing()

    def remove(self, ask: bool = True) -> None:
        from rstools import rules
        name = self.selected()
        if not name or name == rules.BUILT_IN_S4:            # the built-in set cannot be removed
            return
        if not ask or QMessageBox.question(self, TITLE, f"Remove the rule set '{name}'? The PDFs it was read from "
                                                        "are not touched.") == QMessageBox.StandardButton.Yes:
            rules.remove_set(name)
            self.fill()
            self._tell_timing()

    def _tell_timing(self) -> None:
        """The Timing Tools tab's note of the rule set in use (if the tab is built)."""
        tab = getattr(self.window_, "made", {}).get("timing")
        if tab is not None and hasattr(tab, "show_rule_set"):
            tab.show_rule_set()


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
        self.table.setAccessibleName("Crew rules lists")
        self.table.setHorizontalHeaderLabels(["List", "Rows", "Read from"])
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.verticalHeader().hide()
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.setMinimumHeight(220)
        self.table.itemSelectionChanged.connect(self._buttons)
        self.table.itemDoubleClicked.connect(lambda _i: self.open_list())
        bl.addWidget(self.table, 1)
        bar = QHBoxLayout()
        self.read_button = QPushButton("Read compendiums...")
        self.read_button.setToolTip("Read one or more compendium parts saved as Word (the compendium, its taxi "
                                    "times, walking times). The lists they give replace the ones kept.")
        self.read_button.clicked.connect(self.read)
        self.open_button = QPushButton("Open list in Excel")
        self.open_button.setToolTip("Open the list selected, to check or edit it.")
        self.open_button.clicked.connect(self.open_list)
        folder_button = QPushButton("Open folder")
        folder_button.setToolTip("Open the folder the lists are kept in.")
        folder_button.clicked.connect(lambda: self._open(compendium.folder()))
        self.points_button = QPushButton("Read crew prints...")
        self.points_button.setToolTip("Read TRENT crew diagram prints saved as Word, then the Attune XML whose places "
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
        self.dispatcher = workers.Dispatcher(self.q, {"points": self._pointed, "progress": self.job.step,
                                                      "stopped": self._points_stopped}, self)
        self.fill()

    def points(self) -> None:
        prints, _f = QFileDialog.getOpenFileNames(self, "TRENT crew diagram prints (Word)", "",
                                                  dialog_filter("crew_print"))
        if not prints:
            return
        self.take_prints(prints)

    def take_prints(self, prints: Sequence[str]) -> None:
        """Crew prints chosen or dropped: the Attune XML to link them to is asked for, then they are read."""
        xml, _f = QFileDialog.getOpenFileName(self, "The Attune XML to link them to (Cancel: no TIPLOCs)", "",
                                              dialog_filter("xml"))
        self.work_out(prints, [xml] if xml else [])

    def work_out(self, prints: Sequence[str], xmls: Sequence[str]) -> None:
        from rstools.crew import reliefs

        def job(log):
            rows, work, turns, said = reliefs.read_prints([os.path.normpath(p) for p in prints],
                                                          [os.path.normpath(x) for x in xmls], log)
            reliefs.keep("crew_work", work)
            reliefs.keep("crew_turns", turns)
            return said, len(reliefs.keep("relief_points", rows)), len(work)
        self.points_button.setEnabled(False)
        self.job.begin(self.q, "Reading the crew prints...")
        workers.run_job(self.q, "points", job)

    def _points_stopped(self, *_a) -> None:
        self.job.end()
        self.points_button.setEnabled(True)
        self.status.setText("Stopped: the relief points were not changed.")

    def _pointed(self, result, error: str) -> None:
        self.job.end()
        self.points_button.setEnabled(True)
        if error:
            self.status.setText(error)
            return
        said, n, work = result
        self.fill()
        self.status.setText(f"{said}. The relief points list has {plural(n, 'row')}; "
                            f"{plural(work, 'train')} worked kept for the date splits report.")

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
        fit_table(self.table, least=(420, 70, 160))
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
        from rstools.crew import compendium
        kept, errors = compendium.add([os.path.normpath(p) for p in files])
        self.fill()
        said = [f"{compendium.LISTS[k][1].split(':')[0]} ({n})" for k, n in kept.items() if n]
        self.status.setText((f"Read {plural(len(said), 'list')}: {', '.join(said)}." if said else
                             "No lists were read.") + (" " + " ".join(errors) if errors else ""))


class SettingsWindow(QDialog):
    def __init__(self, window) -> None:
        super().__init__(window)
        self.window_ = window
        self.setWindowTitle(TITLE)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(theme.GAP, theme.PAGE_PAD - 4, theme.PAGE_PAD, theme.PAGE_PAD - 4)
        lay.setSpacing(theme.PAGE_PAD)
        self.nav = QListWidget()
        self.nav.setObjectName("settingsNav")           # (styled as the main window's navigation: tpt_qt.theme)
        self.nav.setAccessibleName("Settings pages")
        self.nav.addItems(list(PAGES))
        self.nav.setFixedWidth(theme.NAV_WIDTH - 16)
        self.nav.setSpacing(1)
        self.stack = QStackedWidget()
        self.heading = QLabel("")
        self.heading.setProperty("role", "title")
        self.heading.setFont(theme.title_font(self.heading.font()))
        self.heading.setAccessibleName("Settings page")
        right = QVBoxLayout()
        right.setSpacing(theme.GAP + 2)
        right.addWidget(self.heading)
        right.addWidget(self.stack, 1)
        lay.addWidget(self.nav)
        lay.addLayout(right, 1)
        self.pages: Dict[str, QWidget] = {}
        self.nav.currentTextChanged.connect(self.show_page)
        help_key = QShortcut(QKeySequence("F1"), self)     # (the main window's F1 never reaches this window)
        help_key.activated.connect(self.open_guide)
        self.help_key = help_key
        # one size for every page (a tall page scrolls inside it), within the screen: 150% on a 1080p screen included
        screen = self.screen().availableGeometry() if self.screen() is not None else None
        grown = max(1.0, TEXT_SIZES.get(self.window_.opts.text_size, ("", 1.0))[1])     # (larger text: wider, never
        width, height = round(980 * grown), 660                                  # scrolled sideways)
        if screen is not None:
            width, height = min(width, screen.width() - 40), min(height, screen.height() - 60)
        self.resize(width, height)

    def open_guide(self) -> None:
        """F1: the user guide at the section for the page shown."""
        from tpt_qt import dialogs
        chapter, section = guide_place(self.current_page())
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
        self.heading.setText(page)
        items = self.nav.findItems(page, Qt.MatchFlag.MatchExactly)
        if items and self.nav.currentItem() is not items[0]:
            self.nav.setCurrentItem(items[0])

    def unsaved(self) -> List[str]:
        return [name for name, p in self.pages.items() if getattr(p, "dirty", False)]

    def reject(self) -> None:
        """Esc and the close button both end here (QDialog.closeEvent calls reject): unsaved changes are asked
        about first, and Cancel, or a save that fails, keeps the window open."""
        left = self.unsaved()
        if left:
            answer = QMessageBox.question(self, TITLE, f"Save the changes to {', '.join(left)}?",
                                          QMessageBox.StandardButton.Save | QMessageBox.StandardButton.Discard
                                          | QMessageBox.StandardButton.Cancel)
            if answer == QMessageBox.StandardButton.Cancel:
                return
            if answer == QMessageBox.StandardButton.Save:
                for name in left:
                    if not self.pages[name].save():              # type: ignore[attr-defined]
                        return
        from tpt_qt.widgets import sure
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
        super().done(result)


def open_settings(window, page: str = "General") -> SettingsWindow:
    from tpt_qt.widgets import alive
    win: Optional[SettingsWindow] = getattr(window, "settings_win", None)
    if not isinstance(win, SettingsWindow) or not alive(win) or not win.isVisible():
        win = SettingsWindow(window)
        window.settings_win = win
        win.show()
    win.show_page(page)
    win.raise_()
    win.activateWindow()
    return win
