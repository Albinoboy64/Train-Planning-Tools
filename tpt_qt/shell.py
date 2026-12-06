"""The main window: menus, the tools rail on the left, the chosen tool's page beside it and the status bar below.

Stock Tools and the track map are in this preview; the other tools are listed greyed, so the rail reads as it will
once they are ported. A tool's page is built the first time it is shown. Every menu item and shortcut of the Tk
window is here (tpt_qt.menus), with Ctrl+M for the track map; Help > Check for updates says the preview does not
update itself."""
from __future__ import annotations

import os
from typing import Callable, Dict, List, Optional, Sequence, Tuple

from PySide6.QtCore import QRect, Qt, QTimer
from PySide6.QtGui import QAction, QActionGroup, QGuiApplication, QKeySequence, QShortcut
from PySide6.QtWidgets import (QButtonGroup, QFrame, QHBoxLayout, QInputDialog, QLabel, QMainWindow, QMenu,
                               QMessageBox, QPushButton, QSizePolicy, QStackedWidget, QToolButton, QVBoxLayout,
                               QWidget)

from cwn_compare.options import Options
from tpt_qt import APP_TITLE, menus, settings_file, theme

# (key, name, in this preview)
TOOLS: List[Tuple[str, str, bool]] = [
    ("stock", "Stock Tools", True),
    ("stats", "Stats Pack", True),
    ("timing", "Timing Tools", True),
    ("live", "Live View", True),
    ("trackmap", "Track map", True),
]
NOT_YET = menus.NOT_YET
TAB_OF = {"stock": 0, "stats": 1, "timing": 2, "live": 3}      # a tool's place in Saved settings' tabs
READY = "Ready"


class Banner(QFrame):
    """A line across the top of the page for news that needs no answer (e.g. a part not in this preview)."""

    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent)
        self.setObjectName("banner")
        self.setFrameShape(QFrame.Shape.StyledPanel)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(10, 6, 6, 6)
        self.text = QLabel("")
        self.text.setAccessibleName("Message")
        self.text.setWordWrap(True)
        close = QToolButton()
        close.setText("Close")
        close.setAccessibleName("Close the message")
        close.setAutoRaise(True)
        close.clicked.connect(self.hide)
        lay.addWidget(self.text, 1)
        lay.addWidget(close)
        self.hide()

    def say(self, text: str) -> None:
        self.text.setText(text)
        self.setAccessibleName(text)
        self.show()


class MainWindow(QMainWindow):
    def __init__(self, opts: Optional[Options] = None, save_settings: bool = True) -> None:
        super().__init__()
        from tpt_qt.winhost import Host
        self.opts = opts if opts is not None else settings_file.load()
        self.save_settings = save_settings              # (the tests keep their own Options)
        from rstools import imported
        imported.ENABLED = bool(self.opts.keep_imported)
        self.setWindowTitle(APP_TITLE)
        self.setObjectName("main")
        self.host = Host(lambda: int(self.winId()), self.stop_run)
        self._status_paths: List[str] = []
        self.made: Dict[str, QWidget] = {}
        body = QWidget(self)
        row = QHBoxLayout(body)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(0)
        self.rail = QWidget(body)
        self.rail.setObjectName("rail")
        self.rail.setAccessibleName("Tools")
        column = QVBoxLayout(self.rail)
        column.setContentsMargins(6, 8, 6, 8)
        column.setSpacing(2)
        right = QWidget(body)
        right_lay = QVBoxLayout(right)
        right_lay.setContentsMargins(0, 0, 0, 0)
        self.banner = Banner(right)
        right_lay.addWidget(self.banner)
        self.pages = QStackedWidget(right)
        self.pages.setAccessibleName("Tool page")
        right_lay.addWidget(self.pages, 1)
        self.group = QButtonGroup(self)
        self.group.setExclusive(True)
        self.buttons: Dict[str, QToolButton] = {}
        self.page_of: Dict[str, int] = {}
        for key, name, ready in TOOLS:
            button = QToolButton(self.rail)
            button.setText(name)
            button.setAccessibleName(name)
            button.setCheckable(True)
            button.setAutoRaise(True)
            button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextOnly)
            button.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
            if ready:
                holder = QWidget(self.pages)                  # the page itself is built when first shown
                QVBoxLayout(holder).setContentsMargins(0, 0, 0, 0)
                holder.setAccessibleName(name)
                self.page_of[key] = self.pages.addWidget(holder)
                button.clicked.connect(lambda _c=False, k=key: self.show_tool(k))
                self.group.addButton(button)
            else:
                button.setEnabled(False)
                button.setToolTip(NOT_YET)
                button.setAccessibleDescription(NOT_YET)
            self.buttons[key] = button
            column.addWidget(button)
        column.addStretch(1)
        row.addWidget(self.rail)
        row.addWidget(right, 1)
        self.setCentralWidget(body)
        self._build_status()
        self._build_menus()
        self._build_shortcuts()
        self.setAcceptDrops(True)
        self._restore_place()
        QGuiApplication.styleHints().colorSchemeChanged.connect(self._recolour)    # (a method: Qt lets go of it
        #                                                                                   when the window goes)
        self.show_tool("trackmap" if self.opts.last_tab == 9 else "stock")

    # ------------------------------------------------------------------------------------------------ pages
    def _build_page(self, key: str) -> QWidget:
        """A tool's page (the track map arrives in a later preview version)."""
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
            from tpt_qt.live.tab import LiveTab
            return LiveTab(self)
        if key == "trackmap":
            from tpt_qt.trackmap.window import MapPage
            return MapPage(self)
        page = QWidget()
        lay = QVBoxLayout(page)
        name = dict((k, n) for k, n, _r in TOOLS)[key]
        label = QLabel(f"{name} comes to this preview in a later version.")
        label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lay.addWidget(label)
        page.setAccessibleName(name)
        return page

    def page(self, key: str) -> QWidget:
        """The tool's page, built the first time it is asked for."""
        if key not in self.made:
            holder = self.pages.widget(self.page_of[key])
            self.made[key] = self._build_page(key)
            lay = holder.layout() if holder is not None else None
            if lay is not None:
                lay.addWidget(self.made[key])
        return self.made[key]

    def show_tool(self, key: str) -> None:
        """Show a tool's page and mark its rail entry ('stock', 'trackmap'); a greyed tool is left alone."""
        if key not in self.page_of:
            return
        self.page(key)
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
        self._fill(self.menu_settings, self.settings_items())         # (their shortcuts work before first shown)
        self._fill(self.menu_help, menus.help_menu())
        for menu in (self.menu_saved, self.menu_outputs):
            self._fill(menu, [menus.Item("...", enabled=False)])
        more = bar.findChild(QToolButton, "qt_menubar_ext_button")     # Qt's own button for menus that do not fit
        if more is not None:
            more.setAccessibleName("More menus")

    def settings_items(self) -> List[menus.Item]:
        return menus.settings_menu(self.opts.theme, self.opts.text_size)

    def saved_items(self) -> List[menus.Item]:
        tab = TAB_OF.get(self.current_tool(), 0)
        return menus.saved_menu(self.opts.saved, tab, [TAB_OF[k] for k in TAB_OF if self._has_state(k)])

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
                self._fill(menu.addMenu(item.label), item.children)
                continue
            action = QAction(item.label, menu)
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
        for keys, action, data in menus.SHORTCUTS:
            if QKeySequence(keys).toString() in taken:
                continue
            sc = QShortcut(QKeySequence(keys), self)
            sc.activated.connect(lambda a=action, d=data: self.do(a, d))
            self.shortcuts.append(sc)

    # ------------------------------------------------------------------------------------------------ actions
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
            "error_log": lambda: dialogs.error_log(self, self.opts.output_dir),
            "licences": lambda: dialogs.licences(self),
            "about": lambda: dialogs.about(self),
            "open_output": lambda: self.open_outputs([str(data)], force=True, remember=False),
            "open_folder": lambda: self.open_outputs([str(data)], force=True, remember=False),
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

    def set_option(self, key: str, value) -> None:
        setattr(self.opts, key, value)
        if key == "keep_imported":
            from rstools import imported
            imported.ENABLED = bool(value)
        self.save_app_settings()

    def add_recent(self, kind: str, *paths: str) -> None:
        """Files a run used, first in their kind's recent files (eight kept), as in the Tk window."""
        lst = [p for p in self.opts.recent.get(kind, []) if p not in paths]
        self.opts.recent[kind] = ([os.path.normpath(p) for p in paths if p] + lst)[:8]

    def colours(self) -> Dict[str, str]:
        return theme.colours(self.opts.theme)

    def save_app_settings(self) -> None:
        if self.save_settings:
            settings_file.save(self.opts)

    def set_theme(self, mode: str) -> None:
        from rstools.palette import MODES
        self.opts.theme = mode if mode in MODES else "system"
        app = QGuiApplication.instance()
        theme.set_scheme(self.opts.theme)
        theme.set_accent(app, self.opts.theme)          # type: ignore[arg-type]
        self.save_app_settings()

    def _recolour(self, _scheme=None) -> None:
        theme.set_accent(QGuiApplication.instance(), self.opts.theme)       # type: ignore[arg-type]
        page = self.made.get("trackmap")
        if page is not None and hasattr(page, "recolour"):
            page.recolour()

    def set_text_size(self, size: str) -> None:
        if size not in theme.TEXT_SIZES:
            return
        self.opts.text_size = size
        theme.set_text_size(QGuiApplication.instance(), size)            # type: ignore[arg-type]
        self.save_app_settings()

    def open_settings(self, page: str = "General") -> None:
        from tpt_qt.settings_window import PAGES, open_settings
        if page in PAGES:
            open_settings(self, page)
        else:
            self.banner.say(f"{page} is {NOT_YET.lower()}.")

    def open_guide(self) -> None:
        from rstools import guide

        from tpt_qt import dialogs
        tool = self.current_tool()
        page = self.current_page()
        if tool == "trackmap":
            dialogs.guide_window(self, "Qt 6 preview", "The track map in the preview")
            return
        chapter, section = guide.place_for("Stock Tools", getattr(page, "mode", lambda: "")())
        dialogs.guide_window(self, chapter, section)

    def check_for_updates(self) -> None:
        QMessageBox.information(self, APP_TITLE, "This preview does not update itself: each new preview is a separate "
                                                 "download. Train Planning Tools checks for its own updates as before.")

    # ------------------------------------------------------------------------------------------------ runs
    def run_current(self) -> None:
        page = self.current_page()
        if page is not None and hasattr(page, "run"):
            page.run()

    def stop_run(self) -> None:
        page = self.current_page()
        if page is not None and hasattr(page, "stop_run"):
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
    def _build_status(self) -> None:
        bar = self.statusBar()
        self.open_output_button = QPushButton("Open output")
        self.open_folder_button = QPushButton("Open folder")
        for b in (self.open_output_button, self.open_folder_button):
            b.setEnabled(False)
            bar.addPermanentWidget(b)
        self.open_output_button.clicked.connect(lambda: self.open_outputs(self._status_paths, force=True,
                                                                          remember=False))
        self.open_folder_button.clicked.connect(lambda: self.open_outputs(
            [os.path.dirname(self._status_paths[0])], force=True, remember=False) if self._status_paths else None)
        bar.showMessage(READY)

    def open_outputs(self, paths: Sequence[str], force: bool = False, saved: Optional[Sequence[str]] = None,
                     remember: bool = True) -> None:
        """Outputs a run saved: listed in Recent outputs and the jump list (saved, when the paths opened are not the
        files themselves), offered in the status bar, and opened when 'Open the output when a run finishes' is on
        (or force)."""
        from rstools import recent_outputs

        from tpt_qt.winhost import open_path
        paths = [p for p in paths if p]
        if remember:
            files = list(saved) if saved is not None else paths
            self.opts.recent_outputs = recent_outputs.add(files, self.opts.recent_outputs)
            self.host.recent(self.opts.recent_outputs)
            self.save_app_settings()
            self._status_paths = list(paths)
            self.open_output_button.setEnabled(bool(paths))
            self.open_folder_button.setEnabled(bool(paths))
        if force or (remember and self.opts.open_when_done):
            for p in paths[:6]:
                problem = open_path(p)
                if problem:
                    QMessageBox.warning(self, APP_TITLE, problem)
                    break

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
        key = self.current_tool()
        if not self._has_state(key):
            return
        tab, page = TAB_OF[key], self.made[key]
        name = menus.TAB_NAMES[tab]
        if replace:
            label = ss.name_of(self.opts.saved, replace)
            if QMessageBox.question(self, APP_TITLE, f"Replace '{label}' with the {name} tab's current files and "
                                                     "options?") != QMessageBox.StandardButton.Yes:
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
                if QMessageBox.question(self, APP_TITLE, f"Replace the saved {name} settings '{chosen}'?") != \
                        QMessageBox.StandardButton.Yes:
                    return
                self.opts.saved.pop(clash, None)
        ss.store(self.opts.saved, tab, chosen, page.get_state())                  # type: ignore[attr-defined]
        self.save_app_settings()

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
        name = ss.name_of(self.opts.saved, key)
        if QMessageBox.question(self, APP_TITLE, f"Delete the saved settings '{name}'? (The files are not touched.)") \
                == QMessageBox.StandardButton.Yes:
            self.opts.saved.pop(key, None)
            self.save_app_settings()

    def load_saved(self, key: str, run: bool) -> None:
        from rstools import saved_settings as ss
        found = ss.entry(self.opts.saved, key, len(menus.TAB_NAMES))
        if found is None:
            return
        tab, state, name = found
        tool = next((k for k, t in TAB_OF.items() if t == tab), "")
        if not tool or not self._has_state(tool):
            return
        page = self.made[tool]
        if getattr(page, "running", False):
            QMessageBox.warning(self, APP_TITLE, f"{menus.TAB_NAMES[tab]} is still running. Wait for it to finish "
                                                 "(or stop it), then load the settings.")
            return
        self.show_tool(tool)
        try:
            page.set_state(state)                                                     # type: ignore[attr-defined]
        except Exception as exc:                     # noqa: BLE001 - a damaged entry must not break the app
            QMessageBox.critical(self, APP_TITLE, f"The saved settings '{name}' could not be loaded ({exc}).\n\n"
                                                  "Save the settings again, or delete them from Saved settings.")
            return
        missing = [p for p in page.files_in_state(state) if not os.path.exists(p)]       # type: ignore[attr-defined]
        if missing:
            QMessageBox.warning(self, APP_TITLE, f"Some files of '{name}' are no longer there, so the settings were "
                                                 "loaded but not run:\n\n" + "\n".join(missing[:8]))
            return
        if run:
            if hasattr(page, "run_when_ready"):
                page.run_when_ready(state)
            else:
                QTimer.singleShot(300, page.run)                                       # type: ignore[attr-defined]

    def clear_remembered(self, ask: bool = True) -> bool:
        from rstools import remembered
        if self.running():
            QMessageBox.information(self, APP_TITLE, "A run is in progress. Wait for it to finish (or stop it), then "
                                                     "clear the inputs.")
            return False
        if ask and QMessageBox.question(self, APP_TITLE, remembered.question()) != QMessageBox.StandardButton.Yes:
            return False
        remembered.clear_options(self.opts)
        for page in self.made.values():
            if hasattr(page, "clear_inputs"):
                page.clear_inputs()
        self.host.recent([])
        self.save_app_settings()
        self.statusBar().showMessage("Remembered inputs cleared")
        return True

    # ------------------------------------------------------------------------------------------------ drops
    def dragEnterEvent(self, event) -> None:    # noqa: N802
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dragMoveEvent(self, event) -> None:    # noqa: N802
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dropEvent(self, event) -> None:    # noqa: N802
        """Files dropped anywhere on the window go to the page shown (its take_files); the keyboard focus stays
        where it was (Qt moves no focus while dragging)."""
        paths = [os.path.normpath(u.toLocalFile()) for u in event.mimeData().urls() if u.isLocalFile()]
        page = self.current_page()
        if paths and page is not None and hasattr(page, "take_files"):
            page.take_files(paths, None)
            event.acceptProposedAction()

    # ------------------------------------------------------------------------------------------------ the window
    def _restore_place(self) -> None:
        """The window's last size and place ('WxH+X+Y'), kept on a screen; else a size that fits the screen."""
        import re
        m = re.fullmatch(r"(\d+)x(\d+)\+(-?\d+)\+(-?\d+)", self.opts.window or "")
        screen = QGuiApplication.primaryScreen().availableGeometry()
        if m:
            w, h, x, y = (int(v) for v in m.groups())
            rect = QRect(x, y, w, h)
            if any(s.availableGeometry().intersects(rect) for s in QGuiApplication.screens()):
                self.setGeometry(rect)
                return
        self.resize(min(1180, screen.width() - 40), min(780, screen.height() - 40))

    def place(self) -> str:
        g = self.normalGeometry() if self.isMaximized() else self.geometry()
        return f"{g.width()}x{g.height()}+{g.x()}+{g.y()}"

    def showEvent(self, event) -> None:    # noqa: N802
        super().showEvent(event)
        self.host.attach()

    def changeEvent(self, event) -> None:    # noqa: N802
        super().changeEvent(event)
        if event.type() == event.Type.ActivationChange and self.isActiveWindow() and self.host.has_failed():
            self.host.clear()                        # a failure shown on the taskbar button has been seen

    def nativeEvent(self, event_type, message):    # noqa: N802
        result = self.host.native(event_type, message)
        if result is not None:
            return True, result
        return super().nativeEvent(event_type, message)

    def closeEvent(self, event) -> None:    # noqa: N802
        if self.running() and QMessageBox.question(self, APP_TITLE, "A run is still going. Stop it and close?") != \
                QMessageBox.StandardButton.Yes:
            event.ignore()
            return
        for page in self.made.values():
            if getattr(page, "running", False) and hasattr(page, "stop_run"):
                page.stop_run()
            if hasattr(page, "close_page"):
                page.close_page()
        self.opts.window = self.place()
        self.opts.last_tab = 9 if self.current_tool() == "trackmap" else 0
        self.save_app_settings()
        self.host.detach()
        super().closeEvent(event)
