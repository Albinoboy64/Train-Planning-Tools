"""Train Planning Tools window (tkinter). The window is put together from mixins: `gui_shell` (frame, sizes,
menus, status bar, closing), `gui_saved` (Saved settings), `gui_dialogs` (Help, updates) and the Stock Tools tab
(`stock_tab`, `stock_berth`, `stock_book`); the tab's runs are `stock_jobs` and its drops `stock_drop`, neither
using tkinter. The names they define are kept here as well."""
from __future__ import annotations

import os
import queue
import threading
import tkinter as tk
from typing import Any, List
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
        self.title(APP_NAME)                                  # the version is shown in the header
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
        from rstools import imported
        imported.ENABLED = bool(self.opts.keep_imported)    # ... unless Settings > General says not to (IMP-38)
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
        # a saved place: the window opens at its old size, so only the tab shown is needed now (the others are
        # built just after the window shows); the first time, every tab is measured for the window's size
        shown = self._TAB_ORDER[self.opts.last_tab - 1] if 0 < self.opts.last_tab <= len(self._TAB_ORDER) else ""
        for name in self._TAB_ORDER:
            if name == shown or not self.opts.window:
                self._make_tab(name)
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
            self._compact_live(self._made.get("live"))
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
            self.bind(f"<Control-Key-{i + 1}>", lambda _e, i=i: self.show_page(i) or "break")  # type: ignore[misc]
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
        if "live" in self._made:
            self._made["live"].retheme(self.palette)
        self.pump.add(self.q, self._poll, lambda: self.running)
        # Windows' light / dark setting: checked when the window is switched back to, and once a minute
        self._theme_id = self.after(60000, self._follow_windows_theme)
        self.bind("<FocusIn>", lambda e: self._follow_windows_theme(again=False) if e.widget is self else None,
                  add="+")
        self.after(3000, self._startup_update_check)
        self.after(1000, self._join_shell)          # the taskbar's Stop button and Windows' notifications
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
        self._ready = True                                       # a tab built from now on is set up by _make_tab
        self.deiconify()
        theme.title_bar(self, self.palette["name"] != "light")      # dark title bar before the first paint
        self._rest_id = self.after(150, self._make_rest)

    # ------------------------------------------------------------------ UI
    def _build(self):
        head = self._head = ttk.Frame(self, padding=(12, 8, 12, 0))       # logo, name and version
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
        main = theme.Frame(self)
        main.pack(fill="both", expand=True)
        # the tools down the left, as Windows 11 apps list their sections; the pages beside them (a notebook
        # whose own tabs are hidden: Ctrl+Tab, Ctrl+1 to 4 and the saved last tab work as before)
        self.rail = ttk.Frame(main, padding=(8, 6, 4, 8))
        self.rail.pack(side="left", fill="y")
        self.notebook = ttk.Notebook(main, style="Pages.TNotebook", takefocus=False)
        self.notebook.pack(side="left", fill="both", expand=True)
        self.banner = widgets.Banner(self, before=main)      # how a run ended, when there is more to say
        cwn_page, stats_page = ScrollPage(self.notebook, body_padding=(12, 8, 12, 12)), ScrollPage(self.notebook)
        outer = self.outer = cwn_page.body
        self.notebook.add(cwn_page, text="Stock Tools")
        # the other tabs' pages now, their content when first needed (_make_tab): at start-up only the tab shown
        self.stats_page = stats_page
        self.notebook.add(stats_page, text="Stats Pack")
        tt_page = self.tt_page = ScrollPage(self.notebook)
        self.notebook.add(tt_page, text="Timing Tools")
        live_page = self.live_page = ScrollPage(self.notebook)
        self.notebook.add(live_page, text="Live View")
        self._pages = {"stats": stats_page, "timing": tt_page, "live": live_page}
        self._made = {}
        self._building: Any = None                   # (name, steps) of the tab being built a part at a time
        self.notebook.bind("<<NotebookTabChanged>>", lambda _e: widgets.close_popups(), add="+")
        self.notebook.bind("<<NotebookTabChanged>>", lambda _e: self._make_shown_tab(), add="+")
        self.notebook.bind("<<NotebookTabChanged>>", lambda _e: self._rail_follow(), add="+")
        from rstools import icons
        self._page_var = tk.IntVar(master=self, value=0)
        self.rail_items: List[ttk.Radiobutton] = []
        for i, (page, name) in enumerate(((cwn_page, "stock"), (stats_page, "stats"), (tt_page, "timing"),
                                          (live_page, "live"))):
            label = self.notebook.tab(page, "text").strip()
            self.notebook.tab(page, image=(icons.image(self, name, "muted"), "selected", icons.image(self, name)),
                              compound="left", text=" " + label + " ")
            look: Any = (icons.image(self, name, "fg", theme.RAIL_ICON), "selected",
                         icons.image(self, name, "rail_sel_fg", theme.RAIL_ICON))
            item = ttk.Radiobutton(self.rail, text=label, variable=self._page_var, value=i, style="Rail.TRadiobutton",
                                   image=look, compound="top",
                                   command=lambda i=i: self.show_page(i))  # type: ignore[misc]
            item.pack(fill="x", pady=(0, 4))
            self.rail_items.append(item)
        # the bar beside the tool shown (Windows 11's mark of the chosen section)
        self._rail_pill = ttk.Frame(self.rail, style="RailPill.TFrame")
        self._rail_follow()
        self.after(3000, self._prewarm_displays)
        self._build_stock(outer)


    def show_page(self, index: int):
        """Show the tool `index` (0 Stock Tools to 3 Live View). On Windows the window is painted once, when the
        page is in place, not widget by widget (about 40% quicker, and no half-drawn page). Every change of tool
        comes here (the list, Ctrl+1 to 4, Ctrl+Tab, Saved settings, Live View brought back)."""
        try:
            if self.notebook.index("current") == index:
                self._rail_follow()
                return
            widgets.close_popups()
            self.update_idletasks()                     # anything waiting to be drawn is drawn while it shows
            # only the pages and the tools list change: they alone are repainted (see freeze_redraw)
            with theme.freeze_redraw(self, frame=False, repaint=(self.notebook, self.rail)):
                self.notebook.select(index)
                # now, not when the tab-changed event comes round: Tk queues that event, so it would run after the
                # repaint, and a tool not built yet would be painted empty and then filled in piece by piece
                self._make_shown_tab()
                self._rail_follow()
                self.update_idletasks()
        except tk.TclError:
            pass

    def _rail_follow(self):
        """The tools list shows the page shown, however it was chosen (a click, a key, the last session's)."""
        try:
            i = self.notebook.index("current")
        except tk.TclError:
            return
        self._page_var.set(i)
        if 0 <= i < len(self.rail_items):
            self._rail_pill.place(in_=self.rail_items[i], x=0, rely=0.5, anchor="w", width=theme.px(self, 3),
                                  height=theme.px(self, 18))
            self._rail_pill.lift()

    def _make_tab(self, name: str):
        """Build a tab's content (Stats Pack, Timing Tools or Live View) the first time it is needed, all at once (or
        the rest of it, if it was being built in steps just after start-up)."""
        made = self.__dict__.setdefault("_made", {})
        if name not in made:
            building = self.__dict__.get("_building")
            if building and building[0] == name:
                self._building = None
                for _step in building[1]:
                    pass
            if name not in made:                    # not started, or a build in steps that failed part-way (BUG-1)
                self._discard_half_built(name)
                try:
                    for _step in self._tab_steps(name):
                        pass
                except Exception:
                    self._discard_half_built(name)  # tried again next time, and the real error is reported
                    raise
            self.__dict__.get("_build_failed", set()).discard(name)
            if self.__dict__.get("_ready"):
                # a timer, not an idle call: show_page's update_idletasks (while painting is held) would run it,
                # and the window's newly shown edges were then left unpainted (BUG-5)
                self.after(1, self._grow_for_tabs)
        return made[name]

    def _discard_half_built(self, name: str):
        """What a tab's build left behind when it stopped part-way: removed, so it can be built again cleanly."""
        try:
            for child in self._pages[name].body.winfo_children():
                child.destroy()
        except tk.TclError:
            pass

    def _tab_steps(self, name: str):
        """Build a tab's content, pausing (yield) between its parts: loading its code, its controls (Live View's in
        parts of their own, LiveTab.init_steps), setting it up and laying it out. One built after start-up is set up
        as start-up sets up the others: column widths and wrapping for the text size, drag and drop, the compact
        layout, the theme's colours and the help shown over its controls."""
        made = self.__dict__.setdefault("_made", {})
        page = self._pages[name]
        # each imported by name, never through importlib: the exe holds only the modules PyInstaller sees imported
        cls: Any
        if name == "stats":
            from rstools.statspack.gui_tab import StatsPackTab as cls
        elif name == "timing":
            from rstools.timetable.gui_tab import TimetableTab as cls
        else:
            from rstools.live.gui_tab import LiveTab as cls
        yield
        tab: Any = cls.__new__(cls)
        if hasattr(tab, "init_steps"):
            yield from tab.init_steps(page.body, self)
        else:
            tab.__init__(page.body, self)
        yield                                       # (marked made only once it is set up: _make_tab)
        tab.pack(fill="both", expand=True)
        made[name] = tab
        if name == "live":
            from rstools.live.popout import LiveWindow
            tab.window = LiveWindow(self, tab.out_holder, tab)
        if self.__dict__.get("_ready"):
            self._size_columns(self.ui_scale, page)
            if getattr(self, "_dnd_on", False):
                tab.enable_drag_and_drop(self._dnd)
            if self.compact:
                theme.set_compact(page, True)
                self._compact_live(tab if name == "live" else None)
            theme.recolour_part(page, self.palette)
            if name == "live":
                tab.retheme(self.palette)
            from rstools.help_text import attach
            attach(page)                              # its help when the mouse rests on a control
        # (then the window grows if the tab needs more room: once a tab is chosen, or once the last is built in
        # steps, _make_tab / _make_rest; each check lays the whole window out, about 70 ms)

    def _compact_live(self, live):
        if live is not None:
            live.notes.configure(height=3)
            live.listv.configure(height=4)            # Live View fits a 1366 x 768 laptop (LOW-138)
            live.detail.configure(height=4)

    def _make_shown_tab(self):
        try:
            i = self.notebook.index("current")
        except tk.TclError:
            return
        if 0 < i <= len(self._TAB_ORDER):
            self._make_tab(self._TAB_ORDER[i - 1])

    def _make_rest(self):
        """Just after the window shows: build the tabs not built yet, a part at a time (about 50 ms or less each),
        with the window's own events (a click, a key, a redraw) handled between the parts, so it answers at once.
        A tab chosen while it is being built is finished there and then (_make_tab)."""
        made = self.__dict__.setdefault("_made", {})
        failed = self.__dict__.setdefault("_build_failed", set())
        building = self.__dict__.get("_building")
        if building is None or building[0] in made:
            name = next((n for n in self._TAB_ORDER if n not in made and n not in failed), None)
            if name is None:
                self._building = None
                self._rest_id = ""
                self._grow_for_tabs()
                return
            building = self._building = (name, self._tab_steps(name))
        try:
            next(building[1])
        except StopIteration:
            self._building = None
        except Exception as exc:                    # noqa: BLE001 - BUG-1: logged, and built again when chosen
            from rstools import errorlog
            errorlog.note_once(f"Building {building[0]} just after start-up", exc)
            failed.add(building[0])
            self._building = None
            self._discard_half_built(building[0])
        # the next part once Tk has laid out this one (its layout waits for idle time, which a stream of timers
        # would hold back: the three tabs' layouts then came in one 0.6 s lump at the end)
        self._rest_id = self.after_idle(self._make_rest_soon)

    def _make_rest_soon(self):
        self._rest_id = self.after(1, self._make_rest)

    def _grow_for_tabs(self):
        """A tab built after start-up that needs more room than the window has (a larger text size since last
        time): the window grows to show it, as it would have at start-up."""
        try:
            if self.state() == "normal":
                self._fit_to_screen(grow_only=True)
        except tk.TclError:
            pass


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
    except updater.UpdateInPlace as exc:                 # installed, but the new version did not start
        errorlog.write(f"Update installed, not started: {exc}")
        messagebox.showerror(APP_NAME, str(exc))
    except (updater.UpdateError, OSError) as exc:
        errorlog.write(f"Update not installed: {exc}")
        messagebox.showerror(APP_NAME, f"The update could not be installed:\n\n{exc}\n\n"
                             f"Open {APP_NAME} again to carry on with the current version.")
