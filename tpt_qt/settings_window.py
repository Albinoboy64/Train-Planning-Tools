"""Settings: the pages down the left, the chosen page on the right. General (theme, text size, notices, recent files,
Imported files), Updates, File limits, the settings lists (fleet data, depots, stabling locations, corridors, track
map names), each list in a table that draws only the rows in view, Berthing locations, Berthing notes and Rules. The
lists, their checks, words and files are the backend's (rstools.list_pages, rstools.table_rows, rstools.limits_edit,
rstools.berthing.sets and notes, rstools.rules)."""
from __future__ import annotations

import os
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

from PySide6.QtCore import Qt
from PySide6.QtGui import QStandardItem, QStandardItemModel
from PySide6.QtWidgets import (QAbstractItemView, QButtonGroup, QCheckBox, QComboBox, QCompleter, QDialog,
                               QFileDialog, QFormLayout, QGroupBox, QHBoxLayout, QInputDialog, QLabel, QLineEdit,
                               QListWidget, QMessageBox, QPlainTextEdit, QPushButton, QRadioButton, QScrollArea,
                               QStackedWidget, QTableView, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget)

from rstools.naming import plural
from tpt_qt import APP_TITLE, workers
from tpt_qt.widgets import JobControls

START_PIN = ("right-click TrainPlanningTools.exe in its folder and choose Pin to Start, or Show more options > "
             "Send to > Desktop (create shortcut)")
TITLE = f"{APP_TITLE} - Settings"
PAGES = ("General", "Updates", "Live data", "File limits", "Fleet data", "Depots", "Stabling locations", "Corridors",
         "Berthing locations", "Berthing notes", "Track map names", "Rules")
CHART_TYPES = ("SNGX", "TLGN")


FOLDER_NEXT = "Check the app's folder is not read-only (or move the app to a folder of your own), then save again."


def _fit_columns(table, least: Sequence[int], most: int = 320) -> None:
    """Each column as wide as its widest text (never narrower than `least` gives it, nor wider than `most`); the
    last one takes the space left."""
    table.resizeColumnsToContents()
    for i in range(table.model().columnCount()):
        table.setColumnWidth(i, min(max(table.columnWidth(i) + 12, least[i] if i < len(least) else 60), most))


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
                b.toggled.connect(lambda on, k=key, s=setting: on and getattr(window.opts, s) != k
                                  and window.do(s, k))
                b.setProperty("key", key)
                group.addButton(b)
                row.addWidget(b)
            row.addStretch(1)
            form.addRow("Theme:" if setting == "theme" else "Text size:", row)
        lay.addLayout(form)
        self.ticks: Dict[str, QCheckBox] = {}
        for key, text in (("open_when_done", "Open outputs when finished"),
                          ("notify_done", "Show a notification when a run finishes in the background"),
                          ("recent_full_path", "Show full paths in the file boxes' lists"),
                          ("keep_imported", "Keep a copy of each file brought in (Imported files), so remembered "
                                            "files still open after the original is moved")):
            tick = QCheckBox(text)
            tick.setChecked(bool(getattr(window.opts, key)))
            tick.toggled.connect(lambda on, k=key: window.set_option(k, bool(on)))
            self.ticks[key] = tick
            lay.addWidget(tick)
        changed = getattr(window, "option_changed", None)
        if changed is not None:                          # (the Settings menu, or a tool's tick, changed one)
            changed.connect(self._follow)
        clear = QPushButton("Clear remembered inputs...")
        clear.clicked.connect(lambda: window.do("clear_remembered"))
        lay.addSpacing(10)
        lay.addWidget(clear, 0, Qt.AlignmentFlag.AlignLeft)
        lay.addWidget(_note("Empties the files, folders, names, stations and locations filled in from earlier runs. "
                            "Colours, options and saved settings are kept."))
        lay.addWidget(_note("To open the app from the Start menu or the desktop, " + START_PIN + "."))
        lay.addStretch(1)


    def _follow(self, key: str) -> None:
        from tpt_qt.widgets import alive
        if not alive(self):
            return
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
        lay = QVBoxLayout(self)
        self.at_start = QCheckBox("Check for updates when the app starts")
        self.at_start.setChecked(bool(window.opts.check_updates))
        self.at_start.toggled.connect(lambda on: window.set_option("check_updates", bool(on)))
        lay.addWidget(self.at_start)
        self.data_at_start = QCheckBox("Check for data updates when the app starts (about once a day)")
        self.data_at_start.setToolTip("Network Rail's location codes, berths and train service codes, kept up to "
                                      "date on this PC (Help > Data updates).")
        self.data_at_start.setChecked(bool(window.opts.check_data_updates))
        self.data_at_start.toggled.connect(lambda on: window.set_option("check_data_updates", bool(on)))
        lay.addWidget(self.data_at_start)
        now = QPushButton("Check for updates now...")
        now.clicked.connect(window.check_for_updates)
        data_now = QPushButton("Data updates...")
        data_now.clicked.connect(window.open_data_updates)
        row = QHBoxLayout()
        row.addWidget(now)
        row.addWidget(data_now)
        row.addStretch(1)
        lay.addLayout(row)
        lay.addSpacing(12)
        tokens = QHBoxLayout()
        tokens.addWidget(QLabel("GitHub access token (optional):"))
        self.token = QLineEdit(updater.unprotect(window.opts.github_token))
        self.token.setEchoMode(QLineEdit.EchoMode.Password)
        self.token.setAccessibleName("GitHub access token")
        self.token.setMinimumWidth(320)
        save = QPushButton("Save token")
        save.setProperty("role", "primary")
        save.clicked.connect(self.save)
        tokens.addWidget(self.token, 1)
        tokens.addWidget(save)
        lay.addLayout(tokens)
        lay.addWidget(_note("Not needed for updates from the public project page. Add one only for a private copy of "
                            "the repository: a fine-grained token with read-only 'Contents' access to "
                            f"{updater.REPO}. It is stored encrypted for your Windows login; clear the box and save "
                            "to remove it."))
        self.status = _note("")
        lay.addWidget(self.status)
        lay.addStretch(1)

    def save(self) -> None:
        from rstools import updater
        text = self.token.text().strip()
        if not self.window_.set_option("github_token", updater.protect(text)):
            self.status.setText("The token could not be saved. Check the settings folder can be written to, then "
                                "try again.")
            return
        self.status.setText("Token saved." if text else "Token removed.")


class LiveDataPage(QWidget):
    """The planner's own Network Rail open data account for Live (rstools.livefeed.account: the password kept with
    Windows' protection), the SMART and CORPUS reference files, the days of real train times to keep, and a test
    of the connection."""

    TEST_SECS = 20

    def __init__(self, window) -> None:
        super().__init__()
        from rstools.livefeed import account
        self.window_ = window
        lay = QVBoxLayout(self)
        email, password = account.load()
        smart, corpus = account.files()
        form = QFormLayout()
        self.email = QLineEdit(email)
        self.email.setAccessibleName("Account email")
        self.email.setMinimumWidth(320)
        self.password = QLineEdit()
        self.password.setEchoMode(QLineEdit.EchoMode.Password)
        self.password.setAccessibleName("Account password")
        self.password.setPlaceholderText("Saved (type to change it)" if password else "")
        form.addRow("Email:", self.email)
        form.addRow("Password:", self.password)
        self.smart, self.corpus = QLineEdit(smart), QLineEdit(corpus)
        self.service_codes = QLineEdit(account.service_codes_file())
        self.service_codes.setPlaceholderText("Built-in list")
        self.service_codes.setToolTip("Network Rail's train service codes (TSCyyyymmdd.xml.gz from CORPUS Train "
                                      "Service Codes): choose a newer copy than the app's own.")
        for box, name in ((self.smart, "SMART file"), (self.corpus, "CORPUS file"),
                          (self.service_codes, "Service codes file")):
            box.setAccessibleName(name)
            row = QHBoxLayout()
            row.addWidget(box, 1)
            browse = QPushButton("Browse...")
            browse.setAccessibleName(f"Choose the {name}")
            browse.clicked.connect(lambda _c=False, b=box, n=name: self._browse(b, n))
            row.addWidget(browse)
            form.addRow(f"{name}:", row)
        from PySide6.QtWidgets import QSpinBox
        self.days = QSpinBox()
        self.days.setRange(1, 3650)
        self.days.setValue(account.keep_days())
        self.days.setSuffix(" days")
        self.days.setAccessibleName("Days of real train times to keep")
        self.days.setMaximumWidth(120)
        form.addRow("Keep real times for:", self.days)
        tables = QHBoxLayout()
        self.tables = QLabel("")
        self.tables.setAccessibleName("Signalling tables added")
        tables.addWidget(self.tables, 1)
        add_tables = QPushButton("Add tables...")
        add_tables.setToolTip("Network Rail's signalling (S-class) tables for train describer areas: an area's "
                              "Open Rail Data wiki page saved from the browser, or text with one line for each bit, "
                              "e.g. XA0D:3 R505A(M).")
        add_tables.clicked.connect(self.add_tables)
        tables.addWidget(add_tables)
        self.remove_tables_button = QPushButton("Remove all tables")
        self.remove_tables_button.clicked.connect(self.remove_tables)
        tables.addWidget(self.remove_tables_button)
        form.addRow("Signalling tables:", tables)
        self.hsp_key = QLineEdit()
        self.hsp_key.setEchoMode(QLineEdit.EchoMode.Password)
        self.hsp_key.setAccessibleName("Rail Data Marketplace key for HSP")
        self.hsp_key.setPlaceholderText("Saved (type to change it)" if account.hsp_key() else
                                        "Consumer key from HSP's API access page")
        form.addRow("HSP key:", self.hsp_key)
        from rstools.mapdata.kb import PRODUCTS
        self.kb_boxes: Dict[str, Tuple[QLineEdit, QLineEdit]] = {}
        labels = {"incidents": "Incidents", "stations": "Stations", "status": "Service status"}
        for product, name in PRODUCTS.items():
            url_box = QLineEdit(account.kb_url(product))
            url_box.setAccessibleName(f"Address of {name}")
            owner = f"{name}'" if name.endswith("s") else f"{name}'s"    # (Incidents' page; Indicator's page)
            url_box.setPlaceholderText(f"https://... from {owner} specification page")
            key_box = QLineEdit()
            key_box.setEchoMode(QLineEdit.EchoMode.Password)
            key_box.setAccessibleName(f"Rail Data Marketplace key for {name}")
            key_box.setPlaceholderText("Saved (type to change it)" if account.kb_key(product) else
                                       f"Consumer key from {owner} API access page")
            form.addRow(f"{labels[product]} address:", url_box)
            form.addRow(f"{labels[product]} key:", key_box)
            self.kb_boxes[product] = (url_box, key_box)
        lay.addLayout(form)
        buttons = QHBoxLayout()
        save = QPushButton("Save")
        save.setProperty("role", "primary")
        save.clicked.connect(self.save)
        self.test_button = QPushButton("Test the connection")
        self.test_button.clicked.connect(self.test)
        forget = QPushButton("Forget the account")
        forget.setToolTip("Removes the saved Network Rail account, HSP key and Knowledgebase keys from this PC")
        forget.clicked.connect(self.forget)
        for b in (save, self.test_button, forget):
            buttons.addWidget(b)
        buttons.addStretch(1)
        lay.addLayout(buttons)
        lay.addWidget(_note(
            "Live trains shows real trains now on the track map's network and track diagrams. It needs your own free "
            f"account on Network Rail's open data platform ({account.SIGN_UP}), with the TD, train movements, VSTP "
            "and SCHEDULE feeds switched on for it. The password is kept protected for your Windows login and is "
            "only sent to Network Rail. Network Rail's live feeds connect without encryption, so give this account a "
            "password you use nowhere else."))
        lay.addWidget(_note(
            "SMART and CORPUS are Network Rail's reference files (where each signal berth and each TIPLOC is): "
            "Live trains fetches them with your account each week, so choose files here only to use your own copies. "
            "Trains are named by their service from Network Rail's train service codes: the app has a list of its "
            "own, and a newer copy (from CORPUS Train Service Codes on the Rail Data Marketplace) can be chosen. "
            "Real train times are kept on this PC only, one file a day, for the days set here."))
        lay.addWidget(_note(
            "Signalling tables say what each bit of an area's signalling data means (Network Rail's S-class "
            "definitions, as the Open Rail Data wiki lists some areas). Live trains shows those signals from the table "
            "and learns the rest itself."))
        lay.addWidget(_note(
            "HSP key: for Timing Tools' Check running against the plan, your own Rail Data Marketplace key for "
            "Historical Service Performance (HSP): subscribe to HSP at raildata.org.uk and copy the Consumer key from "
            "its API access page. It is kept protected for your Windows login and is only sent to the Rail Data "
            "Marketplace."))
        lay.addWidget(_note(
            "Incidents, stations and service status: National Rail's Knowledgebase feeds, for the track map's "
            "engineering works, station details and operators' service status (Maps menu). Subscribe to each at "
            "raildata.org.uk (Knowledgebase Incidents, Knowledgebase Stations, Knowledgebase National Service "
            "Indicator), then copy its address and Consumer key from the product's pages. The keys are kept the same "
            "way as the HSP key."))
        self.status = _note("")
        self.status.setAccessibleName("Live data status")
        lay.addWidget(self.status)
        lay.addStretch(1)
        self._test: Optional[object] = None             # rstools.livefeed.stomp.Client while a test runs
        self._show_tables()
        self.q = workers.SignalQueue()
        self.dispatcher = workers.Dispatcher(self.q, {"state": self._tested}, self)

    def _show_tables(self) -> None:
        from rstools.livefeed import sclass
        areas, bits = sclass.tables_summary()
        self.tables.setText(sclass.tables_text(areas, bits))
        self.tables.setToolTip(sclass.areas_tip(areas))
        self.remove_tables_button.setEnabled(bool(areas))

    def add_tables(self, paths: Optional[List[str]] = None) -> None:
        """Signalling tables chosen (text files), kept in the Live data folder."""
        from rstools.livefeed import sclass
        from rstools.naming import plain_file_name
        if paths is None:
            paths, _f = QFileDialog.getOpenFileNames(self, "Add signalling tables", "",
                                                     "Signalling tables (*.html *.htm *.txt *.csv);;All files (*)")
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
                            "open in another program and that the Live data folder can be written to.")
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
        try:
            sclass.remove_tables()
        except OSError as exc:
            from rstools import errorlog
            errorlog.note_once("Removing signalling tables", exc)
            self.status.setText("The tables could not all be removed. Close any program using them, then try again.")
        else:
            self.status.setText("The signalling tables are removed. Live trains goes on learning signals itself.")
        self._show_tables()

    def _browse(self, box: QLineEdit, name: str) -> None:
        path, _f = QFileDialog.getOpenFileName(self, f"Choose the {name}", box.text(),
                                               "Network Rail reference files (*.json *.gz);;All files (*)")
        if path:
            box.setText(os.path.normpath(path))

    def save(self) -> bool:
        from rstools.livefeed import account
        email = self.email.text().strip()
        typed = self.password.text()
        try:
            account.save(email, typed if typed else None, self.days.value())
            account.set_files(self.smart.text(), self.corpus.text())
            account.set_service_codes_file(self.service_codes.text())
            key = self.hsp_key.text().strip()
            if key:
                account.save_hsp_key(key)
            for product, (url_box, key_box) in self.kb_boxes.items():
                account.save_kb(product, url_box.text(), key_box.text())
        except OSError as exc:
            from rstools import errorlog
            errorlog.note_once("Saving the Live account", exc)
            self.status.setText("The account could not be saved. Check the settings folder can be written to and "
                                "the disk is not full, then try again.")
            return False
        self.password.clear()
        if typed:
            self.password.setPlaceholderText("Saved (type to change it)")
        for box in (self.hsp_key, *(k for _u, k in self.kb_boxes.values())):
            if box.text().strip():
                box.clear()
                box.setPlaceholderText("Saved (type to change it)")
        from rstools.livefeed import servicecodes
        servicecodes.forget()
        said = "Saved." if email else "Saved. Add your account's email to use Live trains."
        chosen = self.service_codes.text().strip()
        if chosen:
            try:
                from rstools.naming import plural
                said += f" The service codes file has {plural(len(servicecodes.read(chosen)), 'code')}."
            except OSError as exc:
                said += f" {exc} The built-in list is used until it can be."
        self.status.setText(said)
        return True

    def forget(self) -> None:
        from rstools.livefeed import account
        try:
            account.forget()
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
            key_box.setPlaceholderText(f"Consumer key from {PRODUCTS[product]}' API access page")
        self.status.setText("The account and the HSP key are forgotten. The days to keep and the reference files "
                            "stay.")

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
        if not text:
            text = "Network Rail did not answer. Check the internet connection and try again."
        elif text.startswith("Account refused"):
            text = "Network Rail refused the account. Check the email and password above."
        elif text == "Connected":
            text = "Connected: the account works."
        self.status.setText(text)
        self.test_button.setEnabled(True)

    def leave(self) -> None:
        """The Settings window is closing (a page is never closed itself): end a connection test still running."""
        if self._test is not None:
            self._test.stop(wait=2.0)                    # type: ignore[attr-defined]
            self._test = None


class LimitsPage(QWidget):
    def __init__(self, window) -> None:
        super().__init__()
        from rstools import limits
        from rstools.limits_edit import COMMON_LIMITS, _is_mb, _limit_label, _show
        self.dirty = False
        lay = QVBoxLayout(self)
        lay.addWidget(_note("The largest files the app reads. A file over a limit is refused with a message saying "
                            "which limit to raise."))
        inner = QWidget()
        form = QFormLayout(inner)
        self.boxes: Dict[str, QLineEdit] = {}
        now = limits.current()
        more = [n for n in limits.DEFAULTS if n not in COMMON_LIMITS]     # (every limit a refusal can name is here)
        for name in (*COMMON_LIMITS, *more):
            if name == (more[0] if more else None):
                heading = QLabel("More limits")
                heading.setProperty("role", "subtitle")
                form.addRow(heading)
            box = QLineEdit(_show(now[name], _is_mb(name)))
            box.setAccessibleName(_limit_label(name))
            box.setMaximumWidth(120)
            box.textEdited.connect(lambda _t: setattr(self, "dirty", True))
            self.boxes[name] = box
            form.addRow(_limit_label(name) + (" (MB):" if _is_mb(name) else ":"), box)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        scroll.setWidget(inner)
        lay.addWidget(scroll, 1)
        bar = QHBoxLayout()
        reset, save = QPushButton("Back to built-in"), QPushButton("Save")
        save.setProperty("role", "primary")
        reset.clicked.connect(self.reset)
        save.clicked.connect(self.save)
        bar.addWidget(reset)
        bar.addStretch(1)
        bar.addWidget(save)
        lay.addLayout(bar)
        self.status = QLabel("")
        lay.addWidget(self.status)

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
        lay = QVBoxLayout(self)
        lay.addWidget(_note(self.spec.text))
        find = QHBoxLayout()
        self.search = QLineEdit()
        self.search.setPlaceholderText("Search this list")
        self.search.setAccessibleName(f"Search {name}")
        self.search.setClearButtonEnabled(True)
        self.search.setMaximumWidth(320)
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
        bar = QHBoxLayout()
        for text, slot in (("Add row", self.add_row), ("Remove rows", self.remove_rows),
                           ("Back to built-in", self.reset), ("Open in Excel", self.open_file)):
            b = QPushButton(text)
            b.clicked.connect(slot)
            bar.addWidget(b)
        bar.addStretch(1)
        save = QPushButton("Save")
        save.setProperty("role", "primary")
        save.clicked.connect(self.save)
        bar.addWidget(save)
        lay.addLayout(bar)
        self.status = QLabel("")
        lay.addWidget(self.status)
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
        _fit_columns(self.table, [c.width for c in self.columns])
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
            QMessageBox.warning(self, TITLE, f"{self.name} could not be saved. Close the file if it is open in Excel, "
                                             "check the settings folder can be written to, and try again.")
            return False
        self.dirty = False
        self.status.setText(f"Saved: {self.path}")
        return True


def _operator_row(page: QWidget, operator: str, changed) -> Tuple[QHBoxLayout, QButtonGroup]:
    """'Chart for: (o) SNGX ( ) TLGN', calling changed() when the other one is chosen."""
    row = QHBoxLayout()
    row.addWidget(QLabel("Chart for:"))
    group = QButtonGroup(page)
    for op in CHART_TYPES:
        b = QRadioButton(op)
        b.setChecked(op == operator)
        b.toggled.connect(lambda on: on and changed())
        group.addButton(b)
        row.addWidget(b)
    row.addStretch(1)
    return row, group


def _chosen(group: QButtonGroup) -> str:
    b = group.checkedButton()
    return b.text() if b is not None else CHART_TYPES[0]


def _choose(group: QButtonGroup, op: str) -> None:
    for b in group.buttons():
        if b.text() == op:
            b.blockSignals(True)
            b.setChecked(True)
            b.blockSignals(False)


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
        lay = QVBoxLayout(self)
        row, self.op = _operator_row(self, self._shown, self._operator)
        lay.addLayout(row)
        self.info = _note("")
        self.info.setAccessibleName("Locations shown")
        lay.addWidget(self.info)
        bar = QHBoxLayout()
        self.make_button = QPushButton("Make from XML...")
        self.make_button.clicked.connect(self.make)
        reset = QPushButton("Back to built-in")
        reset.setToolTip(sets.RESET_TIP)
        reset.clicked.connect(self.reset)
        berth_list = QPushButton("Open berth list in Excel")
        berth_list.clicked.connect(self._berth_list)
        bar.addWidget(self.make_button)
        self.job = JobControls(self.info, self)
        bar.addWidget(self.job)
        bar.addStretch(1)
        lay.addLayout(bar)
        find = QHBoxLayout()                               # (on the left above the list, as on every list page)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Search this list")
        self.search.setAccessibleName("Search berthing locations")
        self.search.setClearButtonEnabled(True)
        self.search.setMaximumWidth(320)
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
        bottom = QHBoxLayout()
        for text, slot in (("Add row", self.add_row), ("Remove rows", self.remove_rows)):
            b = QPushButton(text)
            b.clicked.connect(slot)
            bottom.addWidget(b)
        bottom.addWidget(reset)
        bottom.addWidget(berth_list)
        bottom.addStretch(1)
        save = QPushButton("Save")
        save.setProperty("role", "primary")
        save.clicked.connect(self.save)
        bottom.addWidget(save)
        lay.addLayout(bottom)
        self.status = QLabel("")
        lay.addWidget(self.status)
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
        _fit_columns(self.table, (120, 120, 100, 70, 80, 90))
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
        if QMessageBox.question(self, TITLE, sets.reset_question(self._shown)) != QMessageBox.StandardButton.Yes:
            return
        sets.reset(self._shown)
        self.reload()
        self.status.setText("")
        self._tell_stock()

    def make(self) -> None:
        paths, _f = QFileDialog.getOpenFileNames(self, f"Attune XML for the {self._shown} locations", "",
                                                 "Attune XML (*.xml);;All files (*.*)")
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
        lay = QVBoxLayout(self)
        row, self.op = _operator_row(self, operator if operator in CHART_TYPES else "SNGX", self._operator)
        lay.addLayout(row)
        form = QFormLayout()
        self.timetable = QComboBox()
        self.timetable.setAccessibleName("Timetable")
        self.timetable.addItems([notes.timetable_label(t) for t in self.timetables])
        self.timetable.activated.connect(lambda _i: self._show())
        form.addRow("Timetable:", self.timetable)
        self.location = QComboBox()
        self.location.setEditable(True)
        self.location.setAccessibleName("Location")
        self.location.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
        self.location.activated.connect(lambda _i: self._show())
        line = self.location.lineEdit()
        if line is not None:
            line.returnPressed.connect(self._show)
        form.addRow("Location:", self.location)
        self.side = QLineEdit()
        self.side.setAccessibleName("Beside the name (if no capacity)")
        form.addRow("Beside the name (if no capacity):", self.side)
        lay.addLayout(form)
        lay.addWidget(QLabel(f"Notes - one per line ('A{notes.SPLIT}B' for the two columns; a long note goes across "
                             "the day columns):"))
        self.text = QPlainTextEdit()
        self.text.setAccessibleName("Notes")
        lay.addWidget(self.text, 1)
        self.state = _note("")
        self.state.setAccessibleName("Notes state")
        lay.addWidget(self.state)
        bar = QHBoxLayout()
        for label, slot in (("Copy from previous timetable", self.copy), ("Remove notes", self.remove),
                            ("Back to built-in", self.reset)):
            b = QPushButton(label)
            b.clicked.connect(slot)
            bar.addWidget(b)
        bar.addStretch(1)
        save = QPushButton("Save")
        save.setProperty("role", "primary")
        save.clicked.connect(self.save)
        bar.addWidget(save)
        lay.addLayout(bar)
        self._operator()

    def _operator(self) -> None:
        from rstools.berthing import notes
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
        i = self.timetable.currentIndex()
        return self.timetables[i] if 0 <= i < len(self.timetables) else self.timetables[0]

    def _berth(self) -> Optional[tuple]:
        return self.berths.get(self.location.currentText().strip())

    def _saved(self, tt: str) -> Dict[str, dict]:
        return self.data.setdefault(tt, {})

    def _show(self) -> None:
        from rstools.berthing import notes
        berth = self._berth()
        self.text.clear()
        self.side.clear()
        if berth is None:
            self.state.setText(notes.none_text(_chosen(self.op), bool(self.berths)))
            return
        k, blk = berth
        tt = self._tt()
        e = self._saved(tt).get(k)
        shown = e if e is not None else notes.entry_of(blk)
        self.side.setText(shown["label_note"])
        self.text.setPlainText("\n".join(shown["notes"]))
        self.state.setText(notes.state_text(e, len(self._saved(tt)), tt))

    def _store(self, e: Optional[dict]) -> bool:
        from rstools.berthing import notes
        berth = self._berth()
        if berth is None:
            QMessageBox.warning(self, TITLE, "Choose a location from the list.")
            return False
        saved = self._saved(self._tt())
        if e is None:
            saved.pop(berth[0], None)
        else:
            saved[berth[0]] = e
        ok = notes.save(self.data)
        if not ok:
            QMessageBox.warning(self, TITLE, "The notes could not be saved: the settings folder cannot be written. "
                                             + FOLDER_NEXT)
        self._show()
        return ok

    def save(self) -> bool:
        from rstools.berthing import notes
        lines = [x for x in self.text.toPlainText().splitlines() if x.strip()]
        return self._store(notes.entry(self.side.text(), lines))

    def remove(self) -> None:
        from rstools.berthing import notes
        self._store(notes.entry(removed=True))

    def reset(self) -> None:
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
        self.state.setText(f"Copied from {notes.timetable_label(self.timetables[i - 1])} - press Save to keep it.")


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
        lay = QVBoxLayout(self)
        lay.addWidget(_note(rules.INTRO))
        built = QGroupBox("Built into the app")
        bl = QVBoxLayout(built)
        for line in rules.built_in_lines(date.today()):
            bl.addWidget(_note(line))
        lay.addWidget(built)
        sets_box = QGroupBox("Section 4 rule sets")
        sl = QVBoxLayout(sets_box)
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
        self.table.itemSelectionChanged.connect(self._buttons)
        sl.addWidget(self.table, 1)
        bar = QHBoxLayout()
        self.add_button = QPushButton("Add Section 4 rule set...")
        self.add_button.clicked.connect(self.add)
        self.use_button = QPushButton("Use this set")
        self.use_button.clicked.connect(self.use)
        self.remove_button = QPushButton("Remove")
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
        lay.addWidget(QLabel("Latest rules (Timetable Planning Rules, Engineering Access Statement):"))
        link = QLabel(f'<a href="{rules.RULES_URL}">Network Rail\'s operational rules page</a>')
        link.setToolTip(rules.RULES_URL)
        link.setOpenExternalLinks(True)
        link.setTextInteractionFlags(Qt.TextInteractionFlag.TextBrowserInteraction)
        lay.addWidget(link)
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
        if not found:
            self.status.setText(rules.NO_SETS)
        self._buttons()

    def _buttons(self) -> None:
        from rstools import rules
        name = self.selected()
        self.use_button.setEnabled(bool(name))
        self.remove_button.setEnabled(bool(name) and name != rules.BUILT_IN_S4)   # built in: cannot be removed

    def add(self) -> None:
        pdfs, _f = QFileDialog.getOpenFileNames(self, "Section 4 PDFs - one per route", "",
                                                "PDF (*.pdf);;All files (*.*)")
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
        self.heading = QLabel("")
        self.heading.setProperty("role", "title")
        from tpt_qt import theme
        self.heading.setFont(theme.section_font(self.heading.font()))
        self.heading.setAccessibleName("Settings page")
        from PySide6.QtWidgets import QStyle
        inset = self.style().pixelMetric(QStyle.PixelMetric.PM_LayoutLeftMargin)
        self.heading.setContentsMargins(inset, 4, 0, 0)    # (in line with the page below, which keeps that margin)
        right = QVBoxLayout()
        right.addWidget(self.heading)
        right.addWidget(self.stack, 1)
        lay.addWidget(self.nav)
        lay.addLayout(right, 1)
        self.pages: Dict[str, QWidget] = {}
        self.nav.currentTextChanged.connect(self.show_page)
        self.resize(940, 600)

    def _make(self, page: str) -> QWidget:
        maker: Dict[str, Callable[[], QWidget]] = {"General": lambda: GeneralPage(self.window_),
                                                    "Updates": lambda: UpdatesPage(self.window_),
                                                    "Live data": lambda: LiveDataPage(self.window_),
                                                    "File limits": lambda: LimitsPage(self.window_),
                                                    "Berthing locations": lambda: BerthingPage(self.window_),
                                                    "Berthing notes": lambda: NotesPage(self.window_),
                                                    "Rules": lambda: RulesPage(self.window_)}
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
