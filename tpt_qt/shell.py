"""The main window: the menu bar, the side navigation (the tools, then Settings and Help), the tool's page beside
it and the status line below. A tool's page is built the first time it is shown. Every menu item and shortcut is
listed in tpt_qt.menus."""
from __future__ import annotations

import os
from typing import Callable, Dict, List, Optional, Sequence, Tuple

from PySide6.QtCore import QEvent, QObject, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QAction, QActionGroup, QGuiApplication, QKeySequence, QShortcut
from PySide6.QtWidgets import (QButtonGroup, QFrame, QHBoxLayout, QInputDialog, QLabel, QMainWindow, QMenu,
                               QMessageBox, QSizePolicy, QStackedWidget, QToolButton, QVBoxLayout, QWidget)

from cwn_compare.options import Options
from tpt_qt import APP_TITLE, icons, menus, settings_file, theme

# (key, name, ready): every tool is in the window (the third value stays for the saved-settings code that reads it)
TOOLS: List[Tuple[str, str, bool]] = [
    ("timetables", "Timetables", True),
    ("stock", "Stock Tools", True),
    ("stats", "Stats Pack", True),
    ("timing", "Timing Tools", True),
    ("live", "Side by side", True),
    ("trackmap", "Track map", True),
    ("editor", "Timetable editor", True),
]
TAB_OF = {"stock": 0, "stats": 1, "timing": 2, "live": 3}      # a tool's place in Saved settings' tabs
PREBUILD_AFTER = 1500               # ms after the window first shows: the other tool pages are built, one ...
PREBUILD_GAP = 300                  # ... every this many ms (so none holds up what is being done) ...
PREBUILD_QUIET = 700                # ... and never sooner than this after a key, click or scroll (a page takes 80 to
#                                     150 ms to build: typed keys or a click would wait on it)
NAV_ICON_GAP = 10                   # px between a navigation icon and its name
NAV_ROUND = 16 + 18 + NAV_ICON_GAP + 28         # what is round a tool's name: margins, icon, gap and padding
GUIDE_CHAPTERS = {"timetables": "Timetables", "stock": "Stock Tools", "stats": "Stats Pack", "timing": "Timing Tools",
                  "live": "Side by side", "trackmap": "Track map", "editor": "Timetable editor"}


def tool_name(key: str) -> str:
    """A tool's name as the window shows it ('live' -> 'Side by side'); '' for an unknown key."""
    return next((name for k, name, _r in TOOLS if k == key), "")


def guide_chapter(tool: str) -> str:
    """The user guide's chapter for a tool ('live' -> 'Side by side')."""
    return GUIDE_CHAPTERS[tool]


class Banner(QFrame):
    """A line across the top of the page for news that needs no answer."""

    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent)
        self.setObjectName("banner")
        lay = QHBoxLayout(self)
        lay.setContentsMargins(12, 6, 6, 6)
        self.text = QLabel("")
        self.text.setAccessibleName("Message")
        self.text.setWordWrap(True)
        self.action = QToolButton()
        self.action.setAutoRaise(True)
        self.action.hide()
        self._do: Optional[Callable[[], object]] = None
        self.action.clicked.connect(self._act)
        close = QToolButton()
        close.setText("Close")
        close.setAccessibleName("Close the message")
        close.setAutoRaise(True)
        close.clicked.connect(self.hide)
        lay.addWidget(self.text, 1)
        lay.addWidget(self.action)
        lay.addWidget(close)
        self.hide()

    def say(self, text: str, action: str = "", do: Optional[Callable[[], object]] = None) -> None:
        """Show a message, with a button (`action`, which calls `do`) when one is given."""
        self.text.setText(text)
        self.setAccessibleName(text)
        self._do = do
        self.action.setText(action)
        self.action.setAccessibleName(action)
        self.action.setVisible(bool(action and do))
        self.show()

    def _act(self) -> None:
        if self._do is not None:
            self.hide()
            self._do()


class _InputWatch(QObject):
    """While the other pages are built in the background: a key, click or scroll puts the next one back
    (PREBUILD_QUIET), so it is built while the user is not typing or clicking. On the app only while there are
    pages to build."""

    INPUT = (QEvent.Type.KeyPress, QEvent.Type.MouseButtonPress, QEvent.Type.MouseButtonDblClick, QEvent.Type.Wheel)

    def __init__(self, timer: QTimer) -> None:
        super().__init__(timer)
        self.timer = timer

    def eventFilter(self, obj, event) -> bool:
        if event.type() in self.INPUT and self.timer.isActive() and self.timer.remainingTime() < PREBUILD_QUIET:
            self.timer.start(PREBUILD_QUIET)
        return False


class MainWindow(QMainWindow):
    option_changed = Signal(str)        # a setting changed (its key): every control showing it follows

    def __init__(self, opts: Optional[Options] = None, save_settings: bool = True) -> None:
        super().__init__()
        from tpt_qt.winhost import Host
        self.opts = opts if opts is not None else settings_file.load()
        self.save_settings = save_settings              # (the tests keep their own Options)
        self.prebuild_switch = False                    # (pages switched to and back after the prebuild)
        self._prebuild_timer: Optional[QTimer] = None
        self._input_watch: Optional[_InputWatch] = None
        from rstools import imported
        imported.ENABLED = bool(self.opts.keep_imported)
        self.setWindowTitle(APP_TITLE)
        self.setObjectName("main")
        self.host = Host(lambda: int(self.winId()), self.stop_all_runs, self.running)
        from tpt_qt.exchange_ui import ExchangeWatch
        self.exchange_watch = ExchangeWatch(self)     # (the file exchange: looks while the app is open)
        from tpt_qt.backup_ui import BackupWatch
        self.backup_watch = BackupWatch(self)         # (daily backups, once a folder is chosen)
        self.pending_update: Optional[str] = None      # a downloaded update, put in place once the window closes
        self.made: Dict[str, QWidget] = {}
        body = QWidget(self)
        row = QHBoxLayout(body)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(0)
        self.rail = self._build_nav(body)
        right = QWidget(body)
        right.setObjectName("page")
        right_lay = QVBoxLayout(right)
        right_lay.setContentsMargins(0, 0, 0, 0)
        right_lay.setSpacing(0)
        self.banner = Banner(right)
        right_lay.addWidget(self.banner)
        self.pages = QStackedWidget(right)
        self.pages.setAccessibleName("Tool page")
        right_lay.addWidget(self.pages, 1)
        self.page_of: Dict[str, int] = {}
        for key, name, _ready in TOOLS:
            holder = QWidget(self.pages)                  # the page itself is built when first shown
            QVBoxLayout(holder).setContentsMargins(0, 0, 0, 0)
            holder.setAccessibleName(name)
            self.page_of[key] = self.pages.addWidget(holder)
        row.addWidget(self.rail)
        row.addWidget(right, 1)
        self.setCentralWidget(body)
        self.setMinimumSize(*theme.MIN_WINDOW)
        self.statusBar().setSizeGripEnabled(True)
        self._build_menus()
        self._build_shortcuts()
        self.setAcceptDrops(True)
        self._restore_place()
        # the theme the app was styled with (tpt_qt.app styles it before the window is made): recoloured only when
        # the theme or what it shows (light, dark or high contrast) changes
        self._colour_key = (theme.current_setting(), theme.current(theme.current_setting()))
        QGuiApplication.styleHints().colorSchemeChanged.connect(self._recolour)    # (a method: Qt lets go of it
        #                                                                                   when the window goes)
        self._paint_icons()
        self.show_tool(self.first_tool(), remember=False)

    def first_tool(self) -> str:
        """The tool the window opens on: the one shown when the app last closed (opts.last_tool);
        Timetables, with its Start here card, in a new copy (nothing run or remembered yet); else Stock Tools."""
        last = getattr(self.opts, "last_tool", "") or ""
        if last in self.page_of:
            return last
        return "stock" if self.opts.recent or self.opts.recent_outputs or last else "timetables"

    def say_settings_problem(self) -> None:
        """A settings file that could not be read, said across the top of the page once the window is open."""
        from cwn_compare.options import PROBLEM
        text, PROBLEM["text"] = PROBLEM["text"], ""
        if text:
            self.banner.say(text, "Open settings folder", lambda: self.do("settings_folder"))

    # ------------------------------------------------------------------------------------------------ navigation
    def _build_nav(self, parent: QWidget) -> QWidget:
        """The side navigation: the app's name, a button for each tool (icon and name), and Settings and Help at
        the foot. One tool is marked at a time."""
        nav = QWidget(parent)
        nav.setObjectName("nav")
        nav.setAccessibleName("Tools")
        self.nav = nav
        column = QVBoxLayout(nav)
        column.setContentsMargins(8, 12, 8, 10)
        column.setSpacing(2)
        head = QHBoxLayout()
        head.setContentsMargins(6, 0, 0, 12)
        head.setSpacing(theme.GAP + 2)
        self.logo = QLabel(nav)
        self.logo.setAccessibleName("Train Planning Tools logo")
        self.logo.setFixedSize(24, 24)
        self.app_name = QLabel(APP_TITLE, nav)
        self.app_name.setObjectName("appName")
        self.app_name.setWordWrap(True)
        head.addWidget(self.logo)
        head.addWidget(self.app_name, 1)
        column.addLayout(head)
        self.group = QButtonGroup(self)
        self.group.setExclusive(True)
        self.buttons: Dict[str, QToolButton] = {}
        for key, name, _ready in TOOLS:
            button = self._nav_button(nav, name, next(k for k, a, d, _w in menus.SHORTCUTS if a == "tool" and d == key))
            button.setCheckable(True)
            button.clicked.connect(lambda _c=False, k=key: self.show_tool(k))
            self.group.addButton(button)
            self.buttons[key] = button
            column.addWidget(button)
        column.addStretch(1)
        self.settings_button = self._nav_button(nav, "Settings", "Ctrl+,")
        self.settings_button.clicked.connect(lambda: self.open_settings("General"))
        self.help_button = self._nav_button(nav, "User guide", "F1")
        self.help_button.clicked.connect(self.open_guide)
        column.addWidget(self.settings_button)
        column.addWidget(self.help_button)
        self._fit_nav()
        return nav

    def _fit_nav(self) -> None:
        """The navigation as wide as its longest name needs in the text size chosen (in bold, as the tool shown is)."""
        self.app_name.ensurePolished()
        words = self.app_name.fontMetrics()                          # (the app's name is in the same bold)
        longest = max(words.horizontalAdvance(b.text()) for b in self.buttons.values())
        self.nav.setFixedWidth(max(theme.NAV_WIDTH, longest + NAV_ROUND))

    def _nav_button(self, nav: QWidget, name: str, key: str) -> QToolButton:
        button = QToolButton(nav)
        button.setText(name)
        button.setAccessibleName(name)
        button.setToolTip(f"{name} ({key})")
        button.setProperty("role", "nav")
        button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        button.setIconSize(QSize(18 + NAV_ICON_GAP, 18))
        button.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        button.setMinimumHeight(36)
        return button

    def _paint_icons(self) -> None:
        """The navigation's icons in the theme's text colour (drawn again after a change of theme)."""
        icons.clear()
        fg = self.colours()["fg"]
        for key, button in self.buttons.items():
            button.setIcon(icons.icon(key, fg, 18, NAV_ICON_GAP))
        self.settings_button.setIcon(icons.icon("settings", fg, 18, NAV_ICON_GAP))
        self.help_button.setIcon(icons.icon("help", fg, 18, NAV_ICON_GAP))
        from tpt_qt.widgets import ActionBar, JobControls, RunBar
        for page in self.made.values():
            for bar in page.findChildren(ActionBar):
                bar.paint_icons(fg)
            for row in page.findChildren(RunBar) + page.findChildren(JobControls):     # (every Stop: run bars, Data
                row.set_ink(fg)                                                         # updates and the like)
        from tpt_qt.app import icon_path
        from PySide6.QtGui import QIcon
        if os.path.exists(icon_path()):
            self.logo.setPixmap(QIcon(icon_path()).pixmap(24, 24))
        theme.apply_title_bar(self, self.opts.theme)

    # ------------------------------------------------------------------------------------------------ pages
    def _build_page(self, key: str) -> QWidget:
        if key == "stock":
            from tpt_qt.stock.tab import StockTab
            return StockTab(self)
        if key == "stats":
            from tpt_qt.statspack.tab import StatsTab
            return StatsTab(self)
        if key == "timing":
            from tpt_qt.timing.tab import TimingTab
            return TimingTab(self)
        if key == "live":
            from tpt_qt.sidebyside.tab import SideTab
            return SideTab(self)
        if key == "timetables":
            from tpt_qt.timetables import TimetablesPage
            return TimetablesPage(self)
        if key == "editor":
            from tpt_qt.editor.page import EditorPage
            return EditorPage(self)
        from tpt_qt.trackmap.window import MapPage
        return MapPage(self)

    def page(self, key: str) -> QWidget:
        """The tool's page, built the first time it is asked for."""
        if key not in self.made:
            holder = self.pages.widget(self.page_of[key])
            self.made[key] = self._build_page(key)
            lay = holder.layout() if holder is not None else None
            if lay is not None:
                lay.addWidget(self.made[key])
        return self.made[key]

    def show_tool(self, key: str, remember: bool = True) -> None:
        """Show a tool's page ('stock', 'trackmap'...) and mark it in the navigation; an unknown key is left alone.
        The tool is remembered (opts.last_tool), so the app opens on it next time."""
        if key not in self.page_of:
            return
        self.page(key)
        if remember and self.opts.last_tool != key:
            self.opts.last_tool = key
            self.save_app_settings()
        self.buttons[key].setChecked(True)
        self.pages.setCurrentIndex(self.page_of[key])
        # only the page shown sets how small the window can be: a hidden page's size is not asked (the track map's
        # rows kept the window 1,115 px wide even on Stock Tools, whose page lays itself out narrower)
        for i in range(self.pages.count()):
            page = self.pages.widget(i)
            if page is not None:
                shown = i == self.page_of[key]
                policy = QSizePolicy.Policy.Preferred if shown else QSizePolicy.Policy.Ignored
                page.setSizePolicy(policy, policy)
        self.pages.updateGeometry()
        focused = self.focusWidget()
        if focused is None or focused in self.buttons.values():      # (the keyboard's ring goes with the page shown)
            self.buttons[key].setFocus()
        for sc in getattr(self, "shortcuts", []):     # the track map's own Esc (full screen, picking a track)
            if sc.key() == QKeySequence("Esc"):       # would clash with the window's (then neither runs)
                sc.setEnabled(key != "trackmap")

    def open_task(self, tool: str, mode: str, files: Dict[str, str]) -> bool:
        """Show a tool's page with a task chosen and its boxes filled by key (the files another page ran with, as
        rstools.sidebyside.crosslinks names the boxes), without running it: the planner presses F5. The page's other
        choices are kept. Not while that page has a run going (False, said in the status line)."""
        if tool not in self.page_of:
            return False
        page = self.page(tool)
        if getattr(page, "running", False):
            self.show_tool(tool)
            name = tool_name(tool)
            self.statusBar().showMessage(f"A run is in progress in {name}. Wait for it to finish (or stop it), then "
                                         "try again.", 8000)
            return False
        page.set_mode(mode)                                                          # type: ignore[attr-defined]
        page.fill_boxes(files)                                                       # type: ignore[attr-defined]
        self.show_tool(tool)
        return True

    def browse_action(self, tool: str, mode: str, files: Dict[str, str]) -> List[Tuple[str, Callable[[], object]]]:
        """The result bar's 'Browse side by side' after a tool's run of a task Side by side also has (`files`: the
        run's boxes by key); none for any other task."""
        from rstools.sidebyside import crosslinks
        link = crosslinks.for_tool(tool, mode)
        if link is None:
            return []
        shown = crosslinks.live_files(link, files)
        return [(crosslinks.browse_words(link.live), lambda: self.open_task("live", link.live, shown))]

    def edit_diagrams(self, xml: str, vpt: str = "") -> None:
        """The Timetable editor with this XML's unit diagrams, and the VPT ready on its other side."""
        self.show_tool("editor")
        self.page("editor").take_plan(xml, vpt)                                         # type: ignore[attr-defined]

    def report_action(self, live_mode: str, files: Dict[str, str]) -> List[Tuple[str, Callable[[], object]]]:
        """Side by side's 'Make the report in Stock Tools...' (or Stats Pack, Timing Tools) after a run (`files`: its
        boxes by key); none for a task with no report."""
        from rstools.sidebyside import crosslinks
        link = crosslinks.for_live(live_mode)
        if link is None:
            return []
        made = crosslinks.tool_files(link, files)
        return [(crosslinks.report_words(link),
                 lambda: self.open_task(link.tool, link.mode, made))]

    def current_tool(self) -> str:
        index = self.pages.currentIndex()
        return next(k for k, i in self.page_of.items() if i == index)

    def current_page(self) -> Optional[QWidget]:
        return self.made.get(self.current_tool())

    def next_tool(self, by: int) -> None:
        keys = list(self.page_of)
        self.show_tool(keys[(keys.index(self.current_tool()) + by) % len(keys)])

    # ------------------------------------------------------------------------------------------------ menus
    def _build_menus(self) -> None:
        bar = self.menuBar()
        self.menu_settings = bar.addMenu("&Settings")
        self.menu_saved = bar.addMenu("S&aved settings")
        self.menu_outputs = bar.addMenu("&Recent outputs")
        self.menu_help = bar.addMenu("&Help")
        self.menu_settings.aboutToShow.connect(lambda: self._fill(self.menu_settings, self.settings_items()))
        self.menu_saved.aboutToShow.connect(lambda: self._fill(self.menu_saved, self.saved_items()))
        self.menu_outputs.aboutToShow.connect(lambda: self._fill(self.menu_outputs, self.outputs_items()))
        self.menu_help.aboutToShow.connect(lambda: self._fill(self.menu_help, self.help_items()))
        self._fill(self.menu_settings, self.settings_items())         # (their shortcuts work before first shown)
        self._new_data = False
        self._fill(self.menu_help, menus.help_menu())                 # (the log is read only when Help opens)
        for menu in (self.menu_saved, self.menu_outputs):
            self._fill(menu, [menus.Item("...", enabled=False)])
        more = bar.findChild(QToolButton, "qt_menubar_ext_button")     # Qt's own button for menus that do not fit
        if more is not None:
            more.setAccessibleName("More menus")

    def settings_items(self) -> List[menus.Item]:
        return menus.settings_menu(self.opts.theme, self.opts.text_size)

    def saved_items(self) -> List[menus.Item]:
        tab = TAB_OF.get(self.current_tool())          # (None on the track map: it has no saved settings)
        return menus.saved_menu(self.opts.saved, tab, [TAB_OF[k] for k in TAB_OF if self._has_state(k)])

    def help_items(self) -> List[menus.Item]:
        """Help, with how many error log entries are new since the log was last looked at."""
        from rstools import errorlog
        return menus.help_menu(self._new_data, errorlog.new_since(errorlog.read(), self.opts.error_log_seen))

    def open_error_log(self) -> None:
        """Help > Error log: shown, and its entries now counted as seen."""
        from rstools import errorlog
        from tpt_qt import dialogs
        dialogs.error_log(self, self.opts.save_folder())
        self.opts.error_log_seen = errorlog.newest_mark(errorlog.read()) or self.opts.error_log_seen
        self.save_app_settings()

    def outputs_items(self) -> List[menus.Item]:
        return menus.outputs_menu(self.opts.recent_outputs)

    def _fill(self, menu: QMenu, items: Sequence[menus.Item]) -> None:
        menu.clear()
        groups: Dict[str, QActionGroup] = {}
        for item in items:
            if item.separator:
                menu.addSeparator()
                continue
            if item.children:
                self._fill(menu.addMenu(item.label.replace("&", "&&")), item.children)
                continue
            action = QAction(item.label.replace("&", "&&"), menu)    # (a name's & is shown, not a key)
            action.setEnabled(item.enabled)
            if item.tip:
                action.setToolTip(item.tip)
                action.setStatusTip(item.tip)
            if item.key:
                action.setShortcut(QKeySequence(item.key))
                action.setShortcutContext(Qt.ShortcutContext.WindowShortcut)
            if item.checked is not None:
                action.setCheckable(True)
                action.setChecked(item.checked)
                groups.setdefault(item.action, QActionGroup(menu)).addAction(action)
            if item.action:
                action.triggered.connect(lambda _c=False, a=item.action, d=item.data: self.do(a, d))
            menu.addAction(action)
        menu.setToolTipsVisible(True)

    def _build_shortcuts(self) -> None:
        taken = {QKeySequence(i.key).toString() for i in self.settings_items() + menus.help_menu() if i.key}
        taken |= {QKeySequence(c.key).toString() for i in self.settings_items() for c in i.children if c.key}
        self.shortcuts: List[QShortcut] = []
        for keys, action, data, _what in menus.SHORTCUTS:
            if QKeySequence(keys).toString() in taken:
                continue
            sc = QShortcut(QKeySequence(keys), self)
            sc.activated.connect(lambda a=action, d=data: self.do(a, d))
            self.shortcuts.append(sc)

    # ------------------------------------------------------------------------------------------------ actions
    def send_to_other_pc(self) -> None:
        """Recent outputs > Send to my other PC... (the file exchange, tpt_qt/exchange_ui.py)."""
        from tpt_qt.exchange_ui import choose_and_send
        choose_and_send(self)

    def show_status(self, text: str) -> None:
        self.statusBar().showMessage(text)

    def check_pc(self) -> None:
        """Help > Check this PC... (tpt_qt/checkpc.py)."""
        from tpt_qt import checkpc
        checkpc.check_pc(self, self.opts.save_folder())

    def do(self, action: str, data=None) -> None:
        """What a menu item or shortcut does (tpt_qt.menus names them)."""
        from tpt_qt import dialogs
        handlers: Dict[str, Callable[[], object]] = {
            "settings": lambda: self.open_settings(data or "General"),
            "theme": lambda: self.set_theme(str(data)),
            "text_size": lambda: self.set_text_size(str(data)),
            "text_step": lambda: self.set_text_size(theme.step(self.opts.text_size, int(data))),
            "settings_folder": lambda: self.open_outputs([os.path.dirname(settings_file.path())], force=True,
                                                         remember=False),
            "clear_remembered": self.clear_remembered,
            "guide": self.open_guide, "project_page": lambda: dialogs.open_url(dialogs.project_url()),
            "shortcuts": lambda: dialogs.shortcuts(self), "updates": self.check_for_updates,
            "data_updates": self.open_data_updates,
            "error_log": self.open_error_log,
            "licences": lambda: dialogs.licences(self),
            "check_pc": self.check_pc,
            "exchange_send": self.send_to_other_pc,
            "about": lambda: dialogs.about(self),
            "open_output": lambda: self.open_outputs([str(data)], force=True, remember=False),
            "open_folder": lambda: self.open_outputs([str(data)], force=True, remember=False),
            "open_last": self.open_last, "details": self.toggle_details,
            "clear_outputs": self.clear_outputs,
            "saved_save": lambda: self.save_settings_as(), "saved_replace": lambda: self.save_settings_as(str(data)),
            "saved_rename": lambda: self.rename_saved(str(data)), "saved_delete": lambda: self.delete_saved(str(data)),
            "saved_load": lambda: self.load_saved(str(data), run=False),
            "saved_run": lambda: self.load_saved(str(data), run=True),
            "run": self.run_current, "stop": self.stop_run,
            "tool": lambda: self.show_tool(str(data)), "next_tool": lambda: self.next_tool(int(data)),
        }
        handler = handlers.get(action)
        if handler is not None:
            handler()

    def set_option(self, key: str, value) -> bool:
        setattr(self.opts, key, value)
        if key == "keep_imported":
            from rstools import imported
            imported.ENABLED = bool(value)
        saved = self.save_app_settings()
        self.option_changed.emit(key)
        return saved

    def add_recent(self, kind: str, *paths: str) -> None:
        """Files a run used, first in their box's recent files and their file type's (rstools.recent_types: an
        Attune XML used anywhere is offered in every Attune XML box); eight kept in each."""
        from rstools import recent_types
        recent_types.add(self.opts.recent, kind, paths)

    def recent_files(self, kind: str, exts: Sequence[str] = (), ftype: Optional[str] = None) -> List[str]:
        """The recent files box `kind` offers (its file type's, then its own; `exts` limits them to its extensions,
        `ftype` names its file type where its kind does not), those no longer there left out (widgets.recent_present:
        a file on a network drive is looked at on a helper thread)."""
        from rstools import recent_types

        from tpt_qt.widgets import recent_present
        return recent_present(recent_types.files_for(self.opts.recent, kind, exts, ftype),
                              bool(self.opts.recent_full_path))

    def colours(self) -> Dict[str, str]:
        return theme.colours(self.opts.theme)

    def save_app_settings(self) -> bool:
        """The settings saved; False when the settings folder cannot be written."""
        return settings_file.save(self.opts) if self.save_settings else True

    def set_theme(self, mode: str) -> None:
        from rstools.palette import MODES
        self.opts.theme = mode if mode in MODES else "system"
        app = QGuiApplication.instance()
        theme.set_scheme(self.opts.theme)                # (its colorSchemeChanged may recolour at once: then the
        if app is not None:                              # call below finds nothing to do)
            self._recolour()
        self.save_app_settings()
        self.option_changed.emit("theme")

    def _recolour(self, _scheme=None) -> None:
        """The app's colours for the theme, the icons and each page's own colours: only when the theme, or what it
        shows (light, dark or high contrast), changed since the last time (set_theme's colour scheme change and
        set_theme itself both ask; each restyle takes 0.4 s with every page built)."""
        key = (self.opts.theme, theme.current(self.opts.theme))
        if key == self._colour_key:
            return
        self._colour_key = key
        theme.set_accent(QGuiApplication.instance(), self.opts.theme)       # type: ignore[arg-type]
        self._paint_icons()
        for page in self.made.values():
            if hasattr(page, "recolour"):
                page.recolour()

    def set_text_size(self, size: str) -> None:
        if size not in theme.TEXT_SIZES:
            return
        self.opts.text_size = size
        theme.set_text_size(QGuiApplication.instance(), size)            # type: ignore[arg-type]
        self._fit_nav()
        for page in self.made.values():
            if hasattr(page, "refont"):
                page.refont()
        self.save_app_settings()
        self.option_changed.emit("text_size")

    def open_settings(self, page: str = "General") -> None:
        """Settings, at `page` (any page's name: 'Rules', 'Accounts and keys'...; an unknown one opens General). Pages
        reach it with widgets.settings_link or widgets.open_settings_at."""
        from tpt_qt.settings_window import PAGES, open_settings
        open_settings(self, page if page in PAGES else "General")

    def rules_reminder(self, start: str) -> Optional[str]:
        """The first time a timetable (from December 2027) is used: a reminder in the banner to check the latest
        Network Rail rules are loaded, with a button to Settings > Section 4 rules. Once for each timetable
        (rstools.rules
        remembers it); nothing waits on it. The words shown, or None."""
        from rstools import errorlog, rules
        try:
            text = rules.new_timetable_reminder(start)
        except Exception:                                # only a reminder: logged, never in the way
            errorlog.write(errorlog.format_exc())
            return None
        if not text:
            return None
        self.banner.say(text, "Open Settings...", lambda: self.open_settings("Section 4 rules"))
        return text

    def open_guide(self) -> None:
        """The user guide at the section for the tool shown (and its task, where it has tasks)."""
        from rstools import guide

        from tpt_qt import dialogs
        tool = self.current_tool()
        page = self.current_page()
        task = getattr(page, "mode", None)          # (a tool's task; the track map's 'mode' is its time box)
        mode = task() if callable(task) else ""
        view = getattr(page, "guide_view", None)    # (the track map: the place, network or Live trains section)
        if callable(view):
            mode = view()
        chapter, section = guide.place_for(guide_chapter(tool), mode or "")
        dialogs.guide_window(self, chapter, section)

    def check_for_updates(self) -> None:
        from tpt_qt.update_window import check_now
        check_now(self)

    def open_data_updates(self) -> None:
        from tpt_qt.data_window import open_data_updates
        open_data_updates(self)

    def mark_new_data(self, waiting: bool) -> None:
        """Mark Help > Data updates while a newer reference list is waiting to be put in place."""
        self._new_data = waiting
        self._fill(self.menu_help, self.help_items())

    # ------------------------------------------------------------------------------------------------ runs
    def run_current(self) -> None:
        page = self.current_page()
        if page is not None and hasattr(page, "run"):
            page.run()

    def stop_run(self) -> None:
        page = self.current_page()
        if page is not None and hasattr(page, "stop_run"):
            page.stop_run()

    def stop_all_runs(self) -> None:
        """The taskbar preview's Stop: every run going stops, whichever tool is shown (Esc stops the page shown)."""
        for page in list(self.made.values()):
            if getattr(page, "running", False) and hasattr(page, "stop_run"):
                page.stop_run()

    def running(self) -> bool:
        return any(getattr(p, "running", False) for p in self.made.values())

    def notify_done(self, title: str, message: str, ok: bool = True) -> None:
        """A run ended: in the status line, and when the window is not in front, a Windows notification (or a
        flashing taskbar button) and, for a failure, a red button until the window is looked at."""
        self.statusBar().showMessage(f"{title}: {message}" if message else title)
        if self.isActiveWindow():
            return
        if not ok:
            self.host.failed()
        if self.opts.notify_done and not self.host.notify(title, message, ok):
            self.host.flash()

    # ------------------------------------------------------------------------------------------------ outputs
    def open_outputs(self, paths: Sequence[str], force: bool = False, saved: Optional[Sequence[str]] = None,
                     remember: bool = True) -> None:
        """Outputs a run saved: listed in Recent outputs and the jump list (saved, when the paths opened are not the
        files themselves), and opened when 'Open outputs when finished' is on (or force)."""
        from rstools import recent_outputs

        from tpt_qt.winhost import open_path
        paths = [p for p in paths if p]
        if remember:
            files = list(saved) if saved is not None else paths
            self.opts.recent_outputs = recent_outputs.add(files, self.opts.recent_outputs)
            self.host.recent(self.opts.recent_outputs)
            self.save_app_settings()
        if force or (remember and self.opts.open_when_done):
            for p in paths[:6]:
                problem = open_path(p)
                if problem:
                    QMessageBox.warning(self, APP_TITLE, problem)
                    break

    def open_last(self) -> None:
        """Ctrl+O: what the last run on the page shown made (its Open button), else the newest output still there of
        any tool (Recent outputs); said in the status line, as it is when there is none."""
        page = self.current_page()
        button = getattr(getattr(page, "action_bar", None), "open_button", None)
        if button is not None and button.usable():
            button.open_main()
            return
        newest = next((p for p in self.opts.recent_outputs if os.path.exists(p)), "")
        if not newest:
            self.show_status("There is no output to open yet. Run a task first.")
            return
        self.show_status(f"Opening {os.path.basename(newest)}")
        self.open_outputs([newest], force=True, remember=False)

    def toggle_details(self) -> None:
        """Ctrl+D: Details on the page shown (Side by side and the track map have none)."""
        bar = getattr(self.current_page(), "action_bar", None)
        if bar is not None and bar.log is not None:
            bar.details_button.toggle()

    def clear_outputs(self) -> None:
        self.opts.recent_outputs = []
        self.host.recent([])
        self.save_app_settings()

    # ------------------------------------------------------------------------------------------------ saved settings
    def _has_state(self, key: str) -> bool:
        page = self.made.get(key)
        return page is not None and all(hasattr(page, a) for a in ("get_state", "set_state", "files_in_state"))

    def _ask_name(self, title: str, prompt: str, initial: str = "") -> str:
        from rstools import saved_settings
        text, ok = QInputDialog.getText(self, title, prompt, text=initial)
        return saved_settings.clean_name(text) if ok else ""

    def save_settings_as(self, replace: str = "") -> None:
        from rstools import saved_settings as ss
        from tpt_qt.widgets import sure
        key = self.current_tool()
        if not self._has_state(key):
            return
        tab, page = TAB_OF[key], self.made[key]
        name = menus.TAB_NAMES[tab]
        if replace:
            label = ss.name_of(self.opts.saved, replace)
            if not sure(self, f"Replace '{label}' with the current {name} files and options?"):
                return
            self.opts.saved.pop(replace, None)
            chosen = label
        else:
            chosen = self._ask_name(f"Save {name} settings", f"Name for these {name} settings (its files and "
                                                             "options, to load or run again later):")
            if not chosen:
                return
            clash = ss.clash(self.opts.saved, tab, chosen)
            if clash:
                if not sure(self, f"Replace the saved {name} settings '{chosen}'?"):
                    return
                self.opts.saved.pop(clash, None)
        ss.store(self.opts.saved, tab, chosen, page.get_state())                  # type: ignore[attr-defined]
        self.save_app_settings()
        self.statusBar().showMessage(f"Saved the {name} settings '{chosen}'.")

    def rename_saved(self, key: str) -> None:
        from rstools import saved_settings as ss
        entry = self.opts.saved.get(key)
        if not entry:
            return
        tab = entry.get("tab", 0)
        new = self._ask_name("Rename saved settings", "New name:", ss.name_of(self.opts.saved, key))
        if not new or new == ss.name_of(self.opts.saved, key):
            return
        if ss.clash(self.opts.saved, tab, new, leaving_out=key):
            QMessageBox.warning(self, APP_TITLE, f"There are already {menus.TAB_NAMES[tab]} settings called '{new}'.")
            return
        ss.rename(self.opts.saved, key, new)
        self.save_app_settings()

    def delete_saved(self, key: str) -> None:
        from rstools import saved_settings as ss
        from tpt_qt.widgets import sure
        name = ss.name_of(self.opts.saved, key)
        if sure(self, f"Delete the saved settings '{name}'?\n\nThe files are not touched."):
            self.opts.saved.pop(key, None)
            self.save_app_settings()

    def load_saved(self, key: str, run: bool) -> None:
        from rstools import saved_settings as ss
        found = ss.entry(self.opts.saved, key, len(menus.TAB_NAMES))
        if found is None:
            return
        tab, state, name = found
        tool = next((k for k, t in TAB_OF.items() if t == tab), "")
        if not tool:
            return
        from rstools import retired
        to = retired.moved(state.get("mode")) if tool == "live" else None
        if to is not None:                           # (a task Side by side no longer lists: the tool page's own)
            tool = to.tool
            tab = TAB_OF[tool]
        self.show_tool(tool)
        if not self._has_state(tool):
            return
        page = self.made[tool]
        if getattr(page, "running", False):
            QMessageBox.warning(self, APP_TITLE, f"A run is in progress in {menus.TAB_NAMES[tab]}. Wait for it to "
                                                 "finish (or stop it), then load the settings.")
            return
        try:
            if to is not None:
                state = retired.moved_files(to, state.get("files"))
                self.open_task(tool, to.mode, state)
                state = {**page.get_state(), **state}                                 # type: ignore[attr-defined]
            else:
                page.set_state(state)                                                 # type: ignore[attr-defined]
        except Exception:                            # a damaged entry must not break the app
            from rstools import errorlog
            errorlog.write(f"Saved settings '{name}' not loaded: " + errorlog.format_exc())
            QMessageBox.critical(self, APP_TITLE, f"The saved settings '{name}' could not be loaded.\n\n"
                                                  "Save the settings again, or delete them from Saved settings.")
            return
        missing = [p for p in page.files_in_state(state) if not os.path.exists(p)]       # type: ignore[attr-defined]
        if missing:
            said = ", so the settings were loaded but not run" if run else ""     # (Load alone never runs them)
            QMessageBox.warning(self, APP_TITLE, f"Some files of '{name}' could not be found{said}:\n\n"
                                + "\n".join(missing[:8]))
            return
        if run:
            if hasattr(page, "run_when_ready"):
                page.run_when_ready(state)
            else:
                QTimer.singleShot(0, page.run)                                         # type: ignore[attr-defined]

    def clear_remembered(self, ask: bool = True) -> bool:
        from rstools import remembered
        from tpt_qt.widgets import sure
        if self.running():
            QMessageBox.information(self, APP_TITLE, "A run is in progress. Wait for it to finish (or stop it), then "
                                                     "clear the inputs.")
            return False
        if ask and not sure(self, remembered.question()):
            return False
        remembered.clear_options(self.opts)
        for key in ("stats", "timing"):                # (pages not opened yet keep theirs in their own files:
            if key in self.page_of:                    # statspack.json, timetable.json)
                self.page(key)
        for page in self.made.values():
            if hasattr(page, "clear_inputs"):
                page.clear_inputs()
        self.host.recent([])
        self.save_app_settings()
        self.statusBar().showMessage("Remembered inputs cleared.")
        return True

    # ------------------------------------------------------------------------------------------------ drops
    def dragEnterEvent(self, event) -> None:
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dragMoveEvent(self, event) -> None:
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dropEvent(self, event) -> None:
        """Files dropped anywhere on the window go to the page shown (its take_files); the keyboard focus stays
        where it was (Qt moves no focus while dragging)."""
        paths = [os.path.normpath(u.toLocalFile()) for u in event.mimeData().urls() if u.isLocalFile()]
        if paths:
            self.take_dropped(paths)
            event.acceptProposedAction()

    def take_dropped(self, paths: Sequence[str]) -> None:
        """Each file to its home (rstools.filekind, from its content): crew prints and compendiums to Settings >
        Crew rules, a Section 4 PDF to Timing Tools from a page without a box for one, the rest to the page shown."""
        from rstools import filekind
        tool = self.current_tool()
        found = filekind.sort(paths, tool)
        if found.crew_prints or found.compendiums:
            from tpt_qt.settings_window import CrewRulesPage, open_settings
            crew = open_settings(self, "Crew rules").pages.get("Crew rules")
            if isinstance(crew, CrewRulesPage):
                if found.compendiums:
                    crew.read_files(found.compendiums)
                if found.crew_prints:
                    crew.take_prints(found.crew_prints)
        if found.timing:
            self.show_tool("timing")
            page = self.current_page()
            if page is not None and hasattr(page, "take_files"):
                page.take_files(found.timing, None)
            self.statusBar().showMessage("Moved to Timing Tools, which checks Section 4 PDFs.")
        page = self.current_page() if not found.timing else self.made.get(tool)
        if found.page and page is not None and hasattr(page, "take_files"):
            page.take_files(found.page, None)

    # ------------------------------------------------------------------------------------------------ the window
    def _restore_place(self) -> None:
        """The window's last size and place, kept on a screen; else a size that fits the screen."""
        from PySide6.QtCore import QByteArray
        saved = getattr(self.opts, "window_state", "") or ""
        if saved:
            try:
                if self.restoreGeometry(QByteArray.fromBase64(saved.encode("ascii"))):
                    if any(s.availableGeometry().intersects(self.frameGeometry()) for s in QGuiApplication.screens()):
                        return
            except (ValueError, UnicodeEncodeError):
                pass
        screen = QGuiApplication.primaryScreen().availableGeometry()
        self.resize(min(1240, screen.width() - 40), min(800, screen.height() - 40))

    def place(self) -> str:
        return bytes(self.saveGeometry().toBase64().data()).decode("ascii")

    def showEvent(self, event) -> None:
        super().showEvent(event)
        self.host.attach()
        theme.apply_title_bar(self, self.opts.theme)
        if self.save_settings and not getattr(self, "_prebuilding", False):   # (the app, not the tests' windows)
            self._prebuilding = True
            self.start_prebuild()
            self.exchange_watch.start()
            self.backup_watch.start()

    def start_prebuild(self, after: int = PREBUILD_AFTER) -> None:
        """Build the other tool pages in the background, one at a time: the first `after` ms from now, the next
        PREBUILD_GAP after it, and each at least PREBUILD_QUIET after the user's last key, click or scroll."""
        timer = QTimer(self)
        timer.setSingleShot(True)
        timer.timeout.connect(self._prebuild_next)
        self._prebuild_timer = timer
        self._input_watch = _InputWatch(timer)
        app = QGuiApplication.instance()
        if app is not None:
            app.installEventFilter(self._input_watch)
        timer.start(after)

    def _stop_prebuild(self) -> None:
        app = QGuiApplication.instance()
        if self._input_watch is not None and app is not None:
            app.removeEventFilter(self._input_watch)
        self._input_watch = None

    def _prebuild_next(self) -> None:
        """The next tool page not yet built, built and styled while the window waits (one at a time, a moment
        apart), so the first switch to it is as quick as any other: start-up still builds only the page shown."""
        from tpt_qt.widgets import alive
        if not alive(self) or not self.isVisible():
            self._stop_prebuild()
            return
        todo = [key for key, _name, _ready in TOOLS if key not in self.made]
        if todo:
            page = self.page(todo[0])
            page.ensurePolished()
            if self._prebuild_timer is not None:
                self._prebuild_timer.start(PREBUILD_GAP)
            return
        self._stop_prebuild()
        # every page built: one switch away and back with drawing held, so Qt's own first-switch set-up (a fifth
        # of a second, whichever page) is done now and not on the first click
        here = self.pages.currentIndex()
        self.setUpdatesEnabled(False)
        self.prebuild_switch = True            # (a page shown only for this does not start its work: the track map)
        try:
            self.pages.setCurrentIndex((here + 1) % self.pages.count())
            self.pages.setCurrentIndex(here)
        finally:
            self.prebuild_switch = False
            self.setUpdatesEnabled(True)

    def changeEvent(self, event) -> None:
        super().changeEvent(event)
        if event.type() == event.Type.ActivationChange and self.isActiveWindow() and self.host.has_failed():
            self.host.clear()                        # a failure shown on the taskbar button has been seen

    def nativeEvent(self, event_type, message):
        result = self.host.native(event_type, message)
        if result is not None:
            return True, result
        return super().nativeEvent(event_type, message)

    def _close_map_windows(self) -> None:
        """Track maps opened in windows of their own close with the main window: else the app (Live trains
        included) would run on unseen, and a downloaded update would wait until each was closed by hand."""
        import sys
        maps = sys.modules.get("tpt_qt.trackmap.window")       # (none were opened if it was never loaded)
        if maps is None:
            return
        from tpt_qt.widgets import alive
        for win in list(maps._OPEN):
            if alive(win) and getattr(win.page, "window_", None) is self:
                win.close()

    def closeEvent(self, event) -> None:
        from tpt_qt.widgets import sure
        if self.running() and not sure(self, "A run is in progress. Stop it and close?"):
            event.ignore()
            return
        editor = self.made.get("editor")
        if editor is not None and not editor.may_leave():         # type: ignore[attr-defined]
            event.ignore()
            return
        self._close_map_windows()
        self._stop_prebuild()
        self.exchange_watch.stop()
        self.backup_watch.stop()
        for page in self.made.values():
            if getattr(page, "running", False) and hasattr(page, "stop_run"):
                page.stop_run()
            if hasattr(page, "close_page"):
                page.close_page()
        from rstools import pools
        pools.stop_all()                             # (helper processes still reading end with the window)
        self.opts.window_state = self.place()
        self.opts.last_tool = self.current_tool()
        self.save_app_settings()
        self.host.detach()
        super().closeEvent(event)
