"""Train Planning Tools window (tkinter). The window is put together from mixins: `gui_shell` (frame, sizes,
menus, status bar, closing), `gui_saved` (Load/Save), `gui_dialogs` (Help, updates) and the Stock Tools tab
(`stock_tab`, `stock_berth`, `stock_book`); the tab's runs are `stock_jobs` and its drops `stock_drop`, neither
using tkinter. The names they define are kept here as well."""
from __future__ import annotations

import os
import queue
import threading
import tkinter as tk
from tkinter import messagebox, ttk

from rstools import branding, errorlog, theme, updater, widgets
from rstools.branding import APP_NAME
from rstools.widgets import QueuePump, ScrollPage

from . import __version__
from .gui_shell import ASSETS, OPENABLE, TAB_NAMES, MenuBar, ShellMixin, _open_path, keep_chosen_files  # noqa: F401 (kept here too)
from .options import Options
from .stock_specs import (APP_WIDE, BERTH_MODES, BOOK_GROUPS, CATEGORY_GROUPS, HAS_OLD, LAYOUT_ROW,  # noqa: F401
                          REPORT_FORMATS, STOCK_GROUPS, STOCK_TASKS)
from .stock_tab import ColourPicker, StockToolsMixin  # noqa: F401


class App(StockToolsMixin):
    """The main window: the four tabs (Stock Tools is this class's own, through its mixins), the menu bar and the
    status bar."""

    def __init__(self):
        super().__init__()
        self.withdraw()                     # shown once, fully built and sized: no resizing or restyling in view
        self.dpi = theme.window_dpi(self)                     # this display's scaling (96 = 100%)
        self.dpi_scale = self.dpi / theme.BASE_DPI
        self.tk.call("tk", "scaling", self.dpi / 72.0)        # fonts are in points: sized for this display
        self.title(f"{APP_NAME} v{__version__}")
        self._set_icon()
        self.opts = Options.load()
        from rstools.cancel import StopQueue
        self.q: "queue.Queue" = StopQueue()
        self.pump = QueuePump(self)          # reads every tab's worker queue (often only while work runs)
        self.running = False
        self._run_task = "Stock Tools"              # the task of the run in progress (its notices name it)
        self.pending_update: str | None = None     # a downloaded update, installed once the window has closed
        self.result = None
        self.prev_info_token = 0
        self._dnd = self._load_dnd()          # before the tabs are built, so both can take drops
        keep_chosen_files()                   # files chosen or dropped are copied into Imported files
        self.open_var = tk.BooleanVar(value=self.opts.open_when_done)
        self.theme_var = tk.StringVar(value=self.opts.theme)
        self.size_var = tk.StringVar(value=self.opts.text_size if self.opts.text_size in theme.TEXT_SIZES
                                     else "normal")
        self._scale = theme.setup_fonts(self, self.size_var.get())
        self.ui_scale = self._scale * self.dpi_scale          # pixel sizes: text size x display scaling
        self.palette = theme.apply(self, self.opts.theme, recolour=False)    # widgets are coloured once built
        forced = os.environ.get("TPT_COMPACT", "")             # '1' / '0' to force it (testing)
        logical_height = self.winfo_screenheight() / self.dpi_scale       # e.g. a 4K laptop at 200%: 1080
        self.compact = forced == "1" or (forced != "0" and logical_height < theme.COMPACT_BELOW)
        self._build()
        from rstools import icons
        icons.watch_buttons(self)                              # every button's icon before the window is sized
        self._size_columns(self.ui_scale)
        self._build_menu()
        self._enable_drag_and_drop(self.outer)
        self._load_into_widgets()
        if self.compact:                                       # a short screen (e.g. a 1366 x 768 laptop)
            theme.set_compact(self, True)
            self._head.configure(padding=(12, 2, 12, 0))
            self._head.__dict__.pop("_base_gaps", None)          # the compact padding is the one to scale
            theme.scale_spacing(self._head, self.ui_scale)
            self.live_tab.notes.configure(height=3)
            self.live_tab.listv.configure(height=4)            # Live View fits a 1366 x 768 laptop (LOW-138)
            self.live_tab.detail.configure(height=4)
        self._set_minsize()
        self._fit_to_screen()
        pages = (None, self.stats_page, self.tt_page, self.live_page)
        if 0 < self.opts.last_tab < len(pages):
            self.notebook.select(pages[self.opts.last_tab])
        for key in ("<F5>", "<Control-Return>"):
            self.bind(key, self._run_current_tab)
        self.bind("<Escape>", self._stop_current_tab)                 # Esc: stop the current tab's run
        for key in ("<Control-Shift-P>", "<Control-Shift-p>"):    # Live View in its own window / back
            self.bind(key, lambda _e: self.live_window.toggle() or "break")
        for i in range(4):                                   # Ctrl+1 / 2 / 3 / 4: switch tab
            self.bind(f"<Control-Key-{i + 1}>", lambda _e, i=i: self.notebook.select(i) or "break")  # type: ignore[misc]
        self.bind("<Control-Tab>", lambda _e: self._next_tab(1))       # anywhere in the window, not only on the tabs
        for key in ("<Control-Shift-Tab>", "<Control-ISO_Left_Tab>"):
            self.bind(key, lambda _e: self._next_tab(-1))
        for keys, step in ((("<Control-plus>", "<Control-equal>", "<Control-KP_Add>"), 1),
                           (("<Control-minus>", "<Control-KP_Subtract>"), -1), (("<Control-Key-0>",), 0)):
            for key in keys:                                 # Ctrl + / - / 0: text size
                self.bind(key, lambda _e, s=step: self.step_text_size(s) or "break")  # type: ignore[misc]
        self.bind("<F1>", lambda _e: self.open_guide() or "break")       # the guide of the tab shown (IMP-27)
        self.protocol("WM_DELETE_WINDOW", self._on_close)
        self.opts.theme = self.opts.theme if self.opts.theme in theme.MODES else "system"
        theme.recolour(self, self.palette)          # the styles were set before the widgets were built
        self.theme_var.set(self.opts.theme)
        self.live_tab.retheme(self.palette)
        self.pump.add(self.q, self._poll, lambda: self.running)
        # Windows' light / dark setting: checked when the window is switched back to, and once a minute
        self._theme_id = self.after(60000, self._follow_windows_theme)
        self.bind("<FocusIn>", lambda e: self._follow_windows_theme(again=False) if e.widget is self else None,
                  add="+")
        self.after(3000, self._startup_update_check)
        stamp = os.path.join(os.path.dirname(Options.settings_path()), "installed.txt")
        self.after(4000, lambda: threading.Thread(              # tidy up (off the window's thread)
            target=self._tidy_at_start, args=(stamp, self._output_folders()), daemon=True).start())
        from rstools.help_text import attach
        attach(self)                                             # help when the mouse rests on a control
        theme.watch_focus_cues(self)                             # focus outlines only for keyboard use
        self._dpi_after = None
        self._rescale_guard = theme.RescaleGuard()
        # a different display: rescale to its scaling. Bound to the main window alone (its own bind tag): a
        # binding on the root would run for every widget's resize too (hundreds per resize or rescale)
        self.bind_class("TPTMain", "<Configure>", self._moved)
        self.bindtags(("TPTMain",) + self.bindtags())
        self.update_idletasks()
        branding.close_splash()                                  # the packaged exe's 'Starting...' picture
        self.deiconify()
        theme.title_bar(self, self.palette["name"] != "light")      # dark title bar before the first paint

    # ------------------------------------------------------------------ UI
    def _build(self):
        head = self._head = ttk.Frame(self, padding=(12, 6, 12, 0))       # logo, name and version
        head.pack(fill="x")
        head.columnconfigure(2, weight=1)
        self._logo_label = ttk.Label(head)
        self._logo_label.grid(row=0, column=0, padx=(0, 8))
        self._show_logo()
        ttk.Label(head, text=APP_NAME, style="Title.TLabel").grid(row=0, column=1, sticky="w")
        ttk.Label(head, text=f"v{__version__}", style="Small.TLabel").grid(row=0, column=2, sticky="sw",
                                                                           padx=(8, 0), pady=(0, 3))
        # which Network Rail rules are in use (click to see or change them in Settings > Rules)
        self.rules_note = ttk.Label(head, text="", style="Small.TLabel", cursor="hand2")
        self.rules_note.grid(row=0, column=3, sticky="se", padx=(0, 12), pady=(0, 3))
        self.rules_note.bind("<Button-1>", lambda _e: self.show_rules())
        self.refresh_rules_note()
        self.update_note = ttk.Label(head, text="", style="Link.TLabel", cursor="hand2")
        self.update_note.grid(row=0, column=4, sticky="e")
        self.update_note.bind("<Button-1>", lambda _e: self.check_for_updates(self._pending_release))
        self._pending_release = None
        self._build_status_bar()
        self.notebook = ttk.Notebook(self)
        self.notebook.pack(fill="both", expand=True)
        cwn_page, stats_page = ScrollPage(self.notebook), ScrollPage(self.notebook)
        outer = self.outer = cwn_page.body
        outer.configure(padding=(12, 8, 12, 10))
        self.notebook.add(cwn_page, text="Stock Tools")
        from rstools.statspack.gui_tab import StatsPackTab
        self.stats_tab = StatsPackTab(stats_page.body, self)
        self.stats_tab.pack(fill="both", expand=True)
        self.stats_page = stats_page
        self.notebook.add(stats_page, text="Stats Pack")
        from rstools.timetable.gui_tab import TimetableTab
        tt_page = self.tt_page = ScrollPage(self.notebook)
        self.tt_tab = TimetableTab(tt_page.body, self)
        self.tt_tab.pack(fill="both", expand=True)
        self.notebook.add(tt_page, text="Timing Tools")
        from rstools.live.gui_tab import LiveTab
        live_page = self.live_page = ScrollPage(self.notebook)
        self.live_tab = LiveTab(live_page.body, self)
        self.live_tab.pack(fill="both", expand=True)
        from rstools.live.popout import LiveWindow
        self.live_window = self.live_tab.window = LiveWindow(self, self.live_tab.out_holder, self.live_tab)
        self.notebook.add(live_page, text="Live View")
        self.notebook.bind("<<NotebookTabChanged>>", lambda _e: widgets.close_popups(), add="+")
        from rstools import icons
        for page, name in ((cwn_page, "stock"), (stats_page, "stats"), (tt_page, "timing"), (live_page, "live")):
            self.notebook.tab(page, image=(icons.image(self, name, "muted"), "selected", icons.image(self, name)),
                              compound="left", text=" " + self.notebook.tab(page, "text").strip() + " ")
        self.after(3000, self._prewarm_displays)
        self._build_stock(outer)


def main():
    theme.enable_dpi_awareness()          # sharp on every display, at each one's own scaling
    app = App()
    app.mainloop()
    finish_update(getattr(app, "pending_update", None))


def finish_update(path):
    """After the window has closed: install a downloaded update and start it (this process then ends at once),
    or say why it could not be installed; the current version is then left as it was."""
    if not path:
        return
    try:
        updater.install_after_close(path)
    except (updater.UpdateError, OSError) as exc:
        errorlog.write(f"Update not installed: {exc}")
        messagebox.showerror(APP_NAME, f"The update could not be installed:\n\n{exc}\n\n"
                             f"Open {APP_NAME} again to carry on with the current version.")
