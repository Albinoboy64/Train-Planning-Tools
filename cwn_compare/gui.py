"""Train Planning Tools window (tkinter) and its Stock Tools tab."""
from __future__ import annotations

import dataclasses
import os
import queue
import subprocess
import sys
import threading
import time
import traceback
import tkinter as tk
import webbrowser
from functools import partial
from typing import Callable, Dict, List, Optional
from tkinter import ttk, filedialog, messagebox, colorchooser, simpledialog

from rstools import branding, errorlog, theme, updater, widgets
from rstools.naming import plural
from rstools.autocomplete import Suggest
from rstools.branding import APP_NAME
from rstools.update_dialog import UpdateDialog
from rstools.widgets import (FAILED, READY, STOPPED, Placeholder, Progress, QueuePump, ScrollPage, TaskBox, Tooltip,
                             day_buttons, debounce, local_folder_box, log_box)

from . import __version__
from .compare import CATEGORIES
from .days import DAY_LABELS
from .loader import FILE_TYPES, SUPPORTED_EXT, LoadError
from .meta import is_comparison_output, read_meta_file
from .options import Options, PRESET_COLOURS, default_categories, default_name

APP_WIDE = ("last_tab", "theme", "text_size", "recent", "recent_full_path", "check_updates", "github_token",
            "notify_done", "saved",
            "live_details_open", "live_passenger_only", "live_check_header", "live_check_timing",
            "live_window", "live_window_on_top", "live_layout", "live_changed_only", "live_zoom", "live_list_hidden",
            "live_mode", "live_folder")
TAB_NAMES = ("Stock Tools", "Stats Pack", "Timing Tools", "Live View")
REPORT_FORMATS = {"xlsx": "Excel", "pdf": "PDF", "docx": "Word"}
ASSETS = os.path.join(getattr(sys, "_MEIPASS", os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
                      "rstools", "assets")
HAS_OLD = {k: has_old for k, _label, has_old, _desc in CATEGORIES}
# berthing charts: mode -> (radio button, [(file box label, kind)], run button, intro)
BOOK_GROUPS = (("TLGN", "TLGN"), ("SNGX", "SNGX"), ("GTR", "All GTR"))     # station book operator: (key, shown)
BERTH_MODES = {
    "berth_make": ("Create a berthing chart from an Attune XML",
                   [("Attune XML (LTP):", "xml"), ("STP XML (optional):", "xml"),
                    ("Layout from chart (optional):", "xlsx"), ("Other operators (optional):", "other")],
                   "Create berthing chart", "Creates a berthing chart from an Attune XML: SNGX in the app's built-in "
                   "layout (or laid out like a chart you choose), TLGN with a sheet for every place its units berth. "
                   "Choose locations to leave some out or add others. Attach the STP XML too for an STP chart."),
    "berth_blank": ("Create a blank berthing chart",
                    [("Attune XML for locations (optional):", "xml"), ("Layout from chart (optional):", "xlsx")],
                    "Create blank chart", "Creates a blank berthing chart to fill in by hand: the sheets, berths, "
                    "capacities and cover notes with no units. SNGX has the built-in locations (or those of a chart "
                    "you choose); TLGN has a sheet for every place its units berth in the XML, or only the locations "
                    "you add. Choose locations to leave some out or add any others."),
    "berth_round": ("Add a round of changes to a berthing chart",
                    [("Berthing chart:", "xlsx"), ("Original XML:", "xml"), ("Updated XML:", "xml"),
                     ("Other operators (optional):", "other")],
                    "Add changes to chart", "Remakes a berthing chart from an updated Attune XML and highlights "
                    "what changed since the original XML."),
    "work_berth": ("Add berthing arrangements to platform workings",
                   [("Platform workings:", "xlsx"), ("Attune XML for siding roads (optional):", "xml"),
                    ("Other operators (optional):", "other")],
                   "Add berthing arrangements", "Saves a copy of platform workings (Victoria, London Bridge or "
                   "Brighton) with each day's berthing arrangements made from the trains: what stands at each "
                   "platform and siding at the end of the day, and the train it works next."),
    "add_others": ("Add other operators' trains to a CWN or platform workings",
                   [("CWN or platform workings:", "xlsx"), ("Other operators' files:", "other")],
                   "Add other operators' trains", "Saves a copy of a CWN or platform workings with other operators' "
                   "trains (from their Attune XML, a VPT or a Network Rail CIF) added in time order, in grey italics, "
                   "with the operator code as the stock. The existing rows are not changed."),
    "berth_compare": ("Compare two berthing charts", [("Original chart:", "xlsx"), ("Updated chart:", "xlsx")],
                      "Compare charts", "Compares two berthing charts and highlights the differences in the updated "
                      "one."),
}

LAYOUT_ROW = {"berth_make": 2, "berth_blank": 1}    # the 'Layout from chart' box of the tasks that take one (SNGX)

# every task of the Stock Tools tab, grouped, each group in the order the work goes: (mode, wording)
STOCK_GROUPS = [
    ("CWNs and platform workings", [("compare", "Compare two CWNs or platform workings"),
                                    ("batch", "Compare two folders of CWNs or workings (batch)"),
                                    ("cumulative", "Add a new round to an earlier comparison"),
                                    ("work_berth", BERTH_MODES["work_berth"][0]),
                                    ("add_others", BERTH_MODES["add_others"][0]),
                                    ("reorder", "Put each train's day variants in order (one CWN)")]),
    ("Berthing charts", [(mode, BERTH_MODES[mode][0]) for mode in ("berth_make", "berth_blank", "berth_round",
                                                                     "berth_compare")]),
    ("Station books", [("station", "Create a station working book from an Attune XML (TRACS-RS layout)")]),
]
CATEGORY_GROUPS = [["CANCELLED", "NEW"],                                  # whole trains
                   ["DAYS", "LOCATION", "PLATFORM", "TIME"],             # timing and route
                   ["BERTHING", "FORMATION", "STOCK"],                   # stock and workings
                   ["NOTES"]]
assert sorted(k for g in CATEGORY_GROUPS for k in g) == sorted(c[0] for c in CATEGORIES)
STOCK_TASKS = [task for _group, tasks in STOCK_GROUPS for task in tasks]

OPENABLE = (".xlsx", ".xlsm", ".xls", ".pdf", ".docx", ".csv", ".txt", ".log")


def _open_path(path: str, parent=None):
    """Open an output (or a folder) as if double-clicked. Only folders and document files: never a program
    or script, whatever a path ends up holding. `parent`: the window any message belongs to."""
    if not (os.path.isdir(path) or os.path.splitext(path)[1].lower() in OPENABLE):
        messagebox.showerror(APP_NAME, "This kind of file is not opened from the app (only folders, workbooks, "
                                       f"PDF, Word and text files):\n{path}", parent=parent)
        return
    try:
        if sys.platform.startswith("win"):
            os.startfile(path)  # type: ignore[attr-defined]
        elif sys.platform == "darwin":
            subprocess.Popen(["open", path])
        else:
            subprocess.Popen(["xdg-open", path])
    except Exception as exc:
        messagebox.showerror(APP_NAME, f"Could not open {path}\n{exc}", parent=parent)


class ColourPicker(ttk.Frame):
    def __init__(self, master, initial: str, **kw):
        super().__init__(master, **kw)
        self.value = initial.upper()[-6:]
        names = list(PRESET_COLOURS) + ["Custom..."]
        self.combo = ttk.Combobox(self, values=names, state="readonly", width=14)
        self.combo.grid(row=0, column=0, padx=(0, 6))
        self.swatch = tk.Label(self, width=4, relief="solid", bd=1)
        self.swatch.grid(row=0, column=1)
        self.combo.bind("<<ComboboxSelected>>", self._chosen)
        self.set(self.value)

    def set(self, hexcol: str):
        self.value = hexcol.upper()[-6:]
        name = next((n for n, v in PRESET_COLOURS.items() if v == self.value), None)
        self.combo.set(name or f"Custom #{self.value}")
        self.swatch.configure(bg="#" + self.value)

    def _chosen(self, _e=None):
        name = self.combo.get()
        if name in PRESET_COLOURS:
            self.set(PRESET_COLOURS[name])
            return
        res = colorchooser.askcolor(color="#" + self.value, title="Choose highlight colour", parent=self)
        if res and res[1]:
            self.set(res[1].lstrip("#"))
        else:
            self.set(self.value)


class MenuBar(ttk.Frame):
    """A menu bar of themed labels that open drop-down menus (Alt+S / Alt+L / Alt+H, or a click)."""

    def __init__(self, master):
        super().__init__(master, style="Bar.TFrame", padding=(2, 1))
        self._items = []

    def add(self, label: str, menu: tk.Menu):
        item = ttk.Label(self, text=label, style="Bar.TLabel", underline=0, takefocus=False)
        item.pack(side="left")
        item.bind("<Button-1>", lambda _e: self.open(item, menu))
        item.bind("<Enter>", lambda _e: item.configure(style="BarHot.TLabel"))
        item.bind("<Leave>", lambda _e: item.configure(style="Bar.TLabel"))
        self.winfo_toplevel().bind(f"<Alt-{label[0].lower()}>", lambda _e: self.open(item, menu) or "break")
        self._items.append((item, menu))

    @staticmethod
    def open(item, menu: tk.Menu):
        try:
            menu.tk_popup(item.winfo_rootx(), item.winfo_rooty() + item.winfo_height())
        finally:
            menu.grab_release()


class App(tk.Tk):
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
            self.bind(f"<Control-Key-{i + 1}>", lambda _e, i=i: self.notebook.select(i) or "break")
        self.bind("<Control-Tab>", lambda _e: self._next_tab(1))       # anywhere in the window, not only on the tabs
        for key in ("<Control-Shift-Tab>", "<Control-ISO_Left_Tab>"):
            self.bind(key, lambda _e: self._next_tab(-1))
        for keys, step in ((("<Control-plus>", "<Control-equal>", "<Control-KP_Add>"), 1),
                           (("<Control-minus>", "<Control-KP_Subtract>"), -1), (("<Control-Key-0>",), 0)):
            for key in keys:                                 # Ctrl + / - / 0: text size
                self.bind(key, lambda _e, s=step: self.step_text_size(s) or "break")
        self.bind("<F1>", lambda _e: webbrowser.open(f"https://github.com/{updater.REPO}#readme"))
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

    def _needed_size(self):
        """The window size that shows a whole tab without scrolling (after the layout is up to date)."""
        bodies = [self.outer, self.stats_tab, self.tt_tab]
        width = max(b.winfo_reqwidth() for b in bodies) + 40
        chrome = self.winfo_reqheight() - self.notebook.winfo_reqheight() + 40     # header, tabs, status bar
        height = max(b.winfo_reqheight() for b in bodies) + chrome
        return width, height

    def _fit_to_screen(self, grow_only: bool = False):
        """Open big enough to show a whole tab without scrolling, but never larger than the screen. grow_only:
        keep the window's size unless the content no longer fits."""
        self.update_idletasks()
        width, height = self._needed_size()
        if grow_only:
            if width <= self.winfo_width() and height <= self.winfo_height():
                return
            width, height = max(width, self.winfo_width()), max(height, self.winfo_height())
        area = theme.work_area(self)
        screen_w, screen_h = ((area[2] - area[0], area[3] - area[1]) if area else
                              (self.winfo_screenwidth() - 40, self.winfo_screenheight() - 80))
        width = min(max(width, theme.px(self, 1080)), screen_w)
        height = min(max(height, theme.px(self, 720)), screen_h)
        if not grow_only and self._restore_place(area, width, height):
            return
        self.geometry(f"{width}x{height}")

    def _restore_place(self, area, need_w: int, need_h: int) -> bool:
        """Open where the window was last time, if that is still fully on screen (a display may have gone)."""
        import re
        m = re.fullmatch(r"(\d+)x(\d+)\+(-?\d+)\+(-?\d+)", self.opts.window or "")
        if not m or not area:
            return False
        w, h, x, y = map(int, m.groups())
        found = theme.pick_display((x + w // 2, y + h // 2), theme.displays())   # the display it was on last
        if found is not None:                                                     # time, if still there
            area = found[0]
        left, top, right, bottom = area
        if w < 200 or h < 200 or x < left - 8 or y < top - 8 or x + w > right + 8 or y + h > bottom + 8:
            return False
        # at least the size the layout needs now (the text size or scaling may have grown since), kept on screen
        w, h = max(w, min(need_w, right - left)), max(h, min(need_h, bottom - top))
        x, y = max(left, min(x, right - w)), max(top, min(y, bottom - h))
        self.geometry(f"{w}x{h}+{x}+{y}")
        return True

    def _set_minsize(self):
        """The smallest window that keeps the layout usable, but never larger than the display it is on (a big
        minimum on a small, high-scaling screen would push the window off it)."""
        left, top, right, bottom = theme.screen_area(self)
        self.minsize(min(theme.px(self, 1080), right - left - 20),
                     min(theme.px(self, 560 if self.compact else 720), bottom - top - 60))

    # ------------------------------------------------------------ moving between displays
    def _moved(self, event):
        """The window moved or resized: if it is now on a display with other scaling, rescale as soon as it
        settles (a moment later). Moving within a display only reads its scaling - one quick system call."""
        if event.widget is not self:
            return
        widgets.close_popups()                  # a suggestion list or tip would stay where the window was
        if self._dpi_after:
            self.after_cancel(self._dpi_after)
            self._dpi_after = None
        self._rescale_guard.mouse(theme.mouse_held())
        if self._display_dpi() != self.dpi:
            self._dpi_after = self.after(80, self._check_dpi)

    def _display_dpi(self) -> int:
        """The scaling of the display the centre of the window is on (so a window sticking out over two displays is
        not taken for each of them in turn); the window's own scaling where the displays cannot be read."""
        found = theme.display_of_window(self)
        return found[1] if found else theme.window_dpi(self)

    def _check_dpi(self):
        self._dpi_after = None
        dpi = self._display_dpi()
        if dpi == self.dpi:
            return
        if theme.mouse_held():              # still being dragged: rescale once it is let go, in one step
            self._rescale_guard.mouse(True)
            self._dpi_after = self.after(60, self._check_dpi)
            return
        if not self._rescale_guard.allow():  # just rescaled: Windows still settling the window onto its display
            if self._rescale_guard.refused == 1:
                errorlog.write("The window kept changing display scaling while it was moved; it was left as it is.")
            self._dpi_after = self.after(700, self._check_dpi)
            return
        self.dpi_changed(dpi)

    def _prewarm_displays(self):
        """Once the window is up and idle: draw icons and tick boxes for the other displays' scaling now, so a
        move between displays only has to lay the window out again."""
        try:
            others = [d for d in theme.monitor_dpis() if d != self.dpi]
            if others:
                theme.prewarm(self, others)
        except Exception:                   # a nicety only: never in the way of using the app
            pass

    def dpi_changed(self, dpi: int):
        """Redraw for a display with other scaling: text, spacing and the logo sized for it, and the window kept
        the same physical size and wholly on the display. Any failure is logged and the window left usable (never
        half rescaled, never with painting held)."""
        self._rescale_guard.done()
        before = (self.dpi, self.dpi_scale)
        ratio = dpi / self.dpi
        try:
            self.dpi, self.dpi_scale = dpi, dpi / theme.BASE_DPI
            with theme.freeze_redraw(self):             # Windows: one repaint at the end, not piece by piece
                self.tk.call("tk", "scaling", dpi / 72.0)
                width, height = self.winfo_width(), self.winfo_height()
                self.set_text_size(self.size_var.get(), fit=False, save=False, rescale_only=True)
                self._set_minsize()
                self.update_idletasks()                 # the content's new size, worked out while painting is held
                if self.state() != "zoomed":
                    # the same physical size, grown if the content needs more room, and wholly on the display the
                    # window's centre is on
                    found = theme.display_of_window(self)
                    area = found[0] if found else theme.screen_area(self)
                    w, h = theme.rescaled_size(width, height, ratio, area)
                    frame = (max(0, 2 * (self.winfo_rootx() - self.winfo_x())),
                             max(0, self.winfo_rooty() - self.winfo_y() + (self.winfo_rootx() - self.winfo_x())))
                    need_w, need_h = self._needed_size()
                    x, y, w, h = theme.place_window(self.winfo_x(), self.winfo_y(), w, h, need_w, need_h, area,
                                                    frame)
                    self.geometry(f"{w}x{h}+{x}+{y}")
                    self.update_idletasks()             # lay the window out at its new size while painting is held
            self.live_tab.display_changed()             # the Live View's text follows the scaling
        except Exception:
            errorlog.write(traceback.format_exc())
            self.dpi, self.dpi_scale = before
            try:
                self.tk.call("tk", "scaling", before[0] / 72.0)
            except tk.TclError:
                pass
        if self.state() != "zoomed":
            self.after_idle(self._keep_on_screen)   # check again once painting is back on (Windows can delay
                                                    # or adjust a move made while it was held)

    def _keep_on_screen(self):
        """Move the window back fully onto its display if any part of it is off the edge."""
        try:
            found = theme.display_of_window(self)
            area = found[0] if found else theme.screen_area(self)
            frame = (max(0, 2 * (self.winfo_rootx() - self.winfo_x())),
                     max(0, self.winfo_rooty() - self.winfo_y() + (self.winfo_rootx() - self.winfo_x())))
            w, h = self.winfo_width(), self.winfo_height()
            x, y, w2, h2 = theme.place_window(self.winfo_x(), self.winfo_y(), w, h, 0, 0, area, frame)
            if (w2, h2) != (w, h):
                self.geometry(f"{w2}x{h2}+{x}+{y}")
            elif (x, y) != (self.winfo_x(), self.winfo_y()):
                self.geometry(f"+{x}+{y}")
        except tk.TclError:
            pass

    # ------------------------------------------------------------ settings shared by both tabs
    def apply_theme(self, mode: str):
        self.opts.theme = mode if mode in theme.MODES else "system"
        self.palette = theme.apply(self, self.opts.theme)
        self.theme_var.set(self.opts.theme)
        live = getattr(self, "live_tab", None)
        if live is not None:
            live.retheme(self.palette)

    def set_text_size(self, size: str, fit: bool = True, save: bool = True, rescale_only: bool = False):
        """Resize all text in the window (and table rows) to one of theme.TEXT_SIZES. Only sizes are re-applied
        (the colours are the same). `rescale_only`: a move to a display with other scaling, which already holds
        the window's painting."""
        size = size if size in theme.TEXT_SIZES else "normal"
        self.size_var.set(size)
        self.opts.text_size = size
        import contextlib                   # (a display change already holds the painting)
        with contextlib.nullcontext() if rescale_only else theme.freeze_redraw(self):   # one repaint at the end
            scale = theme.setup_fonts(self, size)
            self.ui_scale = scale * self.dpi_scale
            theme.apply_sizes(self)         # the colours are unchanged: only tick boxes, arrows, icons and rows
            self._show_logo()
            self._size_columns(self.ui_scale)
            live = getattr(self, "live_tab", None)
            if live is not None and hasattr(live, "rescale"):
                live.rescale()
            if fit and self.state() != "zoomed":
                self._fit_to_screen(grow_only=True)
        if save:
            self.save_app_settings()

    def _size_columns(self, scale: float):
        """Two-column tabs keep room for their text at the chosen text size."""
        for frame, widths in ((self.outer, (510, 475)), (self.stats_tab, (510, 475)), (self.tt_tab, (510, 475))):
            for col, width in enumerate(widths):
                frame.columnconfigure(col, minsize=round(width * scale))
        stack: List[tk.Misc] = [self]
        while stack:                                         # wrapped text keeps the same number of words a line
            w = stack.pop()
            stack.extend(w.winfo_children())
            if isinstance(w, ttk.Label):
                base = getattr(w, "_base_wrap", None)
                if base is None:
                    try:
                        base = int(str(w.cget("wraplength")) or 0)
                    except (tk.TclError, ValueError):
                        base = 0
                    setattr(w, "_base_wrap", base)       # the label's own wrap at 100%, kept for rescaling
                if base:
                    w.configure(wraplength=round(base * scale))

    def step_text_size(self, step: int):
        sizes = list(theme.TEXT_SIZES)
        i = sizes.index(self.size_var.get()) if self.size_var.get() in sizes else 1
        self.set_text_size("normal" if step == 0 else sizes[max(0, min(len(sizes) - 1, i + step))])

    def _theme_chosen(self):
        self.apply_theme(self.theme_var.get())
        self.save_app_settings()

    # ------------------------------------------------------------ menu bar
    def _build_menu(self):
        """Settings / Load/Save / Help bar, drawn with themed widgets (a native Windows menu bar ignores the theme)."""
        bar = MenuBar(self)
        opt = tk.Menu(bar, tearoff=False)
        opt.add_command(label="Settings...", accelerator="Ctrl+,", command=lambda: self.open_settings())
        opt.add_separator()
        themes = tk.Menu(opt, tearoff=False)
        for key, label in theme.MODES.items():
            themes.add_radiobutton(label=label, value=key, variable=self.theme_var, command=self._theme_chosen)
        opt.add_cascade(label="Theme", menu=themes)
        sizes = tk.Menu(opt, tearoff=False)
        for key, (label, _scale) in theme.TEXT_SIZES.items():
            sizes.add_radiobutton(label=label, value=key, variable=self.size_var,
                                  command=lambda: self.set_text_size(self.size_var.get()))
        sizes.add_separator()
        sizes.add_command(label="Larger", accelerator="Ctrl++", command=lambda: self.step_text_size(1))
        sizes.add_command(label="Smaller", accelerator="Ctrl+-", command=lambda: self.step_text_size(-1))
        sizes.add_command(label="Back to normal", accelerator="Ctrl+0", command=lambda: self.step_text_size(0))
        opt.add_cascade(label="Text size", menu=sizes)
        opt.add_separator()
        for label, page in (("Fleet data...", "Fleet data"), ("Depots...", "Depots"),
                            ("Stabling locations...", "Stabling locations"), ("Corridors...", "Corridors"),
                            ("Berthing locations...", "Berthing locations"), ("Berthing notes...", "Berthing notes"),
                            ("Track map names...", "Track map names"), ("Rules...", "Rules")):
            opt.add_command(label=label, command=lambda p=page: self.open_settings(p))
        opt.add_separator()
        opt.add_command(label="Open settings folder", command=lambda: _open_path(
            os.path.dirname(Options.settings_path())))
        opt.add_command(label="Clear remembered inputs...", command=self.clear_remembered)
        self.notify_var = tk.BooleanVar(value=self.opts.notify_done)
        self.full_path_var = tk.BooleanVar(value=self.opts.recent_full_path)
        self.auto_update_var = tk.BooleanVar(value=self.opts.check_updates)
        bar.add("Settings", opt)
        self.bind("<Control-comma>", lambda _e: self.open_settings() or "break")
        self.saved_menu = tk.Menu(bar, tearoff=False, postcommand=self._fill_saved_menu)
        self._fill_saved_menu()
        bar.add("Load/Save", self.saved_menu)
        help_menu = tk.Menu(bar, tearoff=False)
        help_menu.add_command(label="User guide (README on GitHub)", accelerator="F1",
                              command=lambda: webbrowser.open(f"https://github.com/{updater.REPO}#readme"))
        help_menu.add_command(label="Shortcuts and drag and drop", command=self._shortcuts)
        help_menu.add_separator()
        help_menu.add_command(label="Check for updates...", command=self.check_for_updates)
        help_menu.add_separator()
        help_menu.add_command(label="Error log...", command=self._open_error_log)
        help_menu.add_command(label="Third-party software and licences", command=self._licences)
        help_menu.add_command(label=f"About {APP_NAME}", command=self._about)
        bar.add("Help", help_menu)
        bar.pack(fill="x", before=self._head)

    def _next_tab(self, step: int):
        self.notebook.select((self.notebook.index("current") + step) % len(self.notebook.tabs()))
        return "break"

    def _shortcuts(self):
        keys = (("F5 or Ctrl+Enter", "run the current tab"), ("Esc", "stop the run"),
                ("Ctrl+1, 2, 3, 4", "Stock Tools, Stats Pack, Timing Tools, Live View"),
                ("Ctrl+Tab, Ctrl+Shift+Tab", "next or previous tab"),
                ("Ctrl+F", "Live View: find a train"), ("Space", "Live View: confirm or unconfirm the train"),
                ("F3, Shift+F3", "Live View: next or previous difference"),
                ("Ctrl+Shift+P", "Live View in its own window, and back"), ("F11", "Live View window: full screen"),
                ("Ctrl++, Ctrl+-, Ctrl+0", "larger, smaller or normal text"),
                ("Ctrl+,", "Settings"), ("Alt+S, Alt+L, Alt+H", "the Settings, Load/Save and Help menus"),
                ("F1", "user guide"))
        messagebox.showinfo(f"{APP_NAME} - Shortcuts and drag and drop",
                            "\n".join(f"{k}:  {what}" for k, what in keys)
                            + "\n\nDrag and drop: drop files anywhere on a tab and each goes to the box it belongs "
                              "in (the older of two CWNs becomes the original); drop one on a box to replace what it "
                              "holds. An Attune XML dropped on Stock Tools makes a station working book; a VPT adds "
                              "another operator's trains.", parent=self)

    def notify_done(self, title: str, message: str, ok: bool = True):
        """Flash the taskbar and show a corner notice when a run ends while the app is in the background."""
        at = time.monotonic()
        self.after_idle(lambda: self._status_done(title, message, ok, at))      # after its outputs are known
        if self.opts.notify_done:
            from rstools.notify import notify
            notify(self, title, message, ok)

    def _notify_changed(self):
        self.opts.notify_done = self.notify_var.get()
        self.save_app_settings()

    def open_settings(self, page: str = "General", **kw):
        """The Settings window, on `page`."""
        from rstools.settings_dialog import open_settings
        return open_settings(self, page, **kw)

    def edit_berth_notes(self):
        """Settings > Berthing notes, for the chart type chosen."""
        self.open_settings("Berthing notes", operator=self.berth_operator.get())

    def _full_path_changed(self):
        self.opts.recent_full_path = bool(self.full_path_var.get())
        self.save_app_settings()

    # ------------------------------------------------------------ saved comparisons
    def _tabs(self):
        return (self, self.stats_tab, self.tt_tab, self.live_tab)

    # Saved settings are stored as {key: {"tab": index, "name": name, "state": {...}}}. The key is
    # "<tab>:<name>", so each tab has its own names; (older entries keyed by name alone are not kept).
    def _saved(self, tab: int) -> list:
        """(key, name) of the settings saved for a tab, by name."""
        out = []
        for key, entry in self.opts.saved.items():
            if isinstance(entry, dict) and entry.get("tab", 0) == tab and isinstance(entry.get("state"), dict):
                out.append((key, entry.get("name") or key))
        return sorted(out, key=lambda kn: kn[1].casefold())

    def _fill_saved_menu(self):
        m = self.saved_menu
        m.delete(0, "end")
        for sub in m.winfo_children():           # the submenus made last time (delete() leaves them behind)
            sub.destroy()
        idx = self.notebook.index("current")
        m.add_command(label=f"Save {TAB_NAMES[idx]} settings as...", command=self._save_settings_as)
        here = self._saved(idx)                  # this tab's settings in the menu itself, the other tabs' below
        if here:
            m.add_separator()
            for key, name in here:
                m.add_cascade(label=name, menu=self._saved_item_menu(m, key))
        m.add_separator()
        for tab, tab_name in enumerate(TAB_NAMES):
            if tab == idx:
                continue
            items = self._saved(tab)
            sub = tk.Menu(m, tearoff=False)
            for key, name in items:
                sub.add_cascade(label=name, menu=self._saved_item_menu(sub, key))
            if not items:
                sub.add_command(label="(none saved yet)", state="disabled")
            m.add_cascade(label=f"{tab_name} ({len(items)})", menu=sub)
        theme.apply_menu(m, self.palette)

    def _saved_item_menu(self, parent, key) -> tk.Menu:
        one = tk.Menu(parent, tearoff=False)
        one.add_command(label="Load", command=lambda: self._load_saved(key, run=False))
        one.add_command(label="Load and run", command=lambda: self._load_saved(key, run=True))
        one.add_command(label="Replace with the current settings", command=lambda: self._save_settings_as(replace=key))
        one.add_command(label="Rename...", command=lambda: self._rename_saved(key))
        one.add_separator()
        one.add_command(label="Delete", command=lambda: self._delete_saved(key))
        return one

    def _ask_name(self, title: str, prompt: str, initial: str = "") -> str:
        name = simpledialog.askstring(title, prompt, initialvalue=initial, parent=self)
        return " ".join((name or "").split())[:60]

    def _save_settings_as(self, replace: str = ""):
        idx = self.notebook.index("current")
        tab = self._tabs()[idx]
        if replace:
            entry = self.opts.saved.get(replace) or {}
            idx, name = entry.get("tab", idx), entry.get("name") or replace
            tab = self._tabs()[idx]
            if not messagebox.askyesno(APP_NAME, f"Replace '{name}' with the {TAB_NAMES[idx]} tab's current files "
                                                  "and options?", parent=self):
                return
            self.opts.saved.pop(replace, None)
        else:
            name = self._ask_name(f"Save {TAB_NAMES[idx]} settings", f"Name for these {TAB_NAMES[idx]} settings "
                                  "(its files and options, to load or run again later):")
            if not name:
                return
            clash = next((k for k, n in self._saved(idx) if n.casefold() == name.casefold()), None)
            if clash:
                if not messagebox.askyesno(APP_NAME, f"Replace the saved {TAB_NAMES[idx]} settings '{name}'?",
                                           parent=self):
                    return
                self.opts.saved.pop(clash, None)
        self.opts.saved[f"{idx}:{name}"] = {"tab": idx, "name": name, "state": tab.get_state()}
        self.save_app_settings()

    def _rename_saved(self, key: str):
        entry = self.opts.saved.get(key)
        if not entry:
            return
        idx = entry.get("tab", 0)
        new = self._ask_name("Rename saved settings", "New name:", entry.get("name") or key)
        if not new or new == (entry.get("name") or key):
            return
        if any(n.casefold() == new.casefold() for k, n in self._saved(idx) if k != key):
            messagebox.showwarning(APP_NAME, f"There are already {TAB_NAMES[idx]} settings called '{new}'.",
                                   parent=self)
            return
        self.opts.saved.pop(key)
        self.opts.saved[f"{idx}:{new}"] = dict(entry, name=new)
        self.save_app_settings()

    def _load_saved(self, key: str, run: bool):
        widgets.close_popups()
        entry = self.opts.saved.get(key)
        if not isinstance(entry, dict) or not isinstance(entry.get("state"), dict):
            return
        idx, state, name = entry.get("tab", 0), entry["state"], entry.get("name") or key
        if not isinstance(idx, int) or not 0 <= idx < len(TAB_NAMES):
            return
        tab = self._tabs()[idx]
        if getattr(tab, "running", False):
            messagebox.showwarning(APP_NAME, f"The {TAB_NAMES[idx]} tab is busy - wait for its run to finish.",
                                   parent=self)
            return
        self.notebook.select(idx)
        try:
            tab.set_state(state)
        except Exception as exc:                     # a damaged entry must not break the app
            messagebox.showerror(APP_NAME, f"The saved settings '{name}' could not be loaded ({exc}).\n\n"
                                           "Save the settings again, or delete them from Load/Save.", parent=self)
            return
        missing = [p for p in tab.files_in_state(state) if not os.path.exists(p)]
        if missing:
            messagebox.showwarning(APP_NAME, f"Some files of '{name}' are no longer there, so the settings were "
                                              "loaded but not run:\n\n" + "\n".join(missing[:8]), parent=self)
            return
        if run:
            if idx == 0 and state.get("days") and state.get("mode") not in ("batch", "reorder"):
                self._run_when_days_known = True          # runs once the CWNs' days have been read
            else:
                self.after(300, tab.run)

    def _delete_saved(self, key: str):
        name = (self.opts.saved.get(key) or {}).get("name") or key
        if messagebox.askyesno(APP_NAME, f"Delete the saved settings '{name}'? (The files are not touched.)",
                               parent=self):
            self.opts.saved.pop(key, None)
            self.save_app_settings()

    def _auto_update_changed(self):
        self.opts.check_updates = self.auto_update_var.get()
        self.save_app_settings()

    def _token(self) -> str:
        return updater.unprotect(self.opts.github_token)

    def check_for_updates(self, release=None):
        """One update window at a time: asking again brings the open one to the front."""
        win = getattr(self, "_update_win", None)
        try:
            if win is not None and win.winfo_exists():
                win.deiconify()
                win.lift()
                win.focus_force()
                return
        except tk.TclError:
            pass
        self._update_win = UpdateDialog(self, __version__, self._token(), release)

    def _startup_update_check(self):
        if not self.opts.check_updates:
            return

        def work():
            try:
                rel = updater.latest_release(self._token())
            except Exception:
                return                              # offline / no access: stay quiet at start-up
            if updater.is_newer(rel.version, __version__):
                self.q.put(("update", rel))
        self.pump.start(work)
        self.pump.kick()

    def refresh_rules_note(self):
        """The header's line saying which TPRs and Section 4 rule set are in use (marked when one needs a look)."""
        from rstools import rules
        try:
            text, stale = rules.in_use()
        except Exception:                    # the rule list could not be read: say nothing rather than fail
            text, stale = "", False
        self.rules_note.configure(text=text, style="Warn.TLabel" if stale else "Small.TLabel")

    def show_rules(self):
        self.open_settings("Rules")

    def rules_reminder(self, start: str):
        """The first time a timetable (from Dec 27) is used: remind to check the latest rules are loaded."""
        from rstools import rules
        try:
            text = rules.new_timetable_reminder(start)
        except Exception:                  # only a reminder: never interrupt the run, but keep the details
            errorlog.write(traceback.format_exc())
            return
        if text and messagebox.askyesno(f"{APP_NAME} - New timetable", text + "\n\nOpen Settings > Rules now?",
                                        parent=self):
            self.show_rules()

    def _about(self):
        messagebox.showinfo(f"About {APP_NAME}",
                            f"{APP_NAME} v{__version__}\n\nStock Tools, Stats Pack, Timing Tools and Live View for GTR "
                            f"Train Planning.\n\nhttps://github.com/{updater.REPO}", parent=self)

    def _open_error_log(self):
        """The log of unexpected errors, to send with a support request: previewed with file paths, user and
        computer names and quoted file contents hidden (each can be shown), then copied or exported."""
        path = errorlog.log_path()
        raw = errorlog.read()
        if not raw.strip():
            messagebox.showinfo(APP_NAME, "No errors have been recorded.\n\nIf one happens, its details are "
                                           f"saved to:\n{path}", parent=self)
            return
        win = tk.Toplevel(self, background=self.palette["bg"])     # no light strips in dark mode
        win.title("Error log")
        win.transient(self)
        hide = {k: tk.BooleanVar(value=True) for k in ("paths", "user", "content")}
        ticks = ttk.Frame(win, padding=(10, 8, 10, 0))
        ticks.grid(row=0, column=0, columnspan=2, sticky="ew")
        for i, (key, label) in enumerate((("paths", "Hide file paths"), ("user", "Hide user and computer names"),
                                          ("content", "Hide text quoted from files"))):
            ttk.Checkbutton(ticks, text=label, variable=hide[key], command=lambda: show()).grid(
                row=0, column=i, sticky="w", padx=(0, 14))
        ttk.Label(ticks, text="Only what is shown here is copied or exported. The log never holds the contents of "
                              "your XML, workbook or PDF files.", style="Small.TLabel").grid(
            row=1, column=0, columnspan=3, sticky="w", pady=(4, 0))
        box = tk.Text(win, wrap="none", width=110, height=30, relief="flat", padx=10, pady=8, font="TkFixedFont",
                      background=self.palette["field"], foreground=self.palette["fg"])
        sb = ttk.Scrollbar(win, orient="vertical", command=box.yview)
        box.configure(yscrollcommand=sb.set)
        box.grid(row=1, column=0, sticky="nsew", padx=(10, 0), pady=6)
        sb.grid(row=1, column=1, sticky="ns", pady=6)

        def shown() -> str:
            return errorlog.redact(raw, **{k: v.get() for k, v in hide.items()})

        def show():
            box.configure(state="normal")
            box.delete("1.0", "end")
            box.insert("1.0", shown())
            box.configure(state="disabled")
            box.see("end")

        def copy():
            self.clipboard_clear()
            self.clipboard_append(shown())

        def export():
            folder = filedialog.askdirectory(parent=win, title="Save the error log in",
                                             initialdir=self.opts.output_dir or None) or ""
            if not folder:
                return
            try:
                saved = errorlog.export(shown(), folder)
            except OSError as exc:
                messagebox.showerror(APP_NAME, f"The error log could not be saved:\n{exc}", parent=win)
                return
            messagebox.showinfo(APP_NAME, f"Saved:\n{saved}", parent=win)

        def clear():
            if messagebox.askyesno(APP_NAME, "Delete every entry in the error log?", parent=win):
                errorlog.clear()
                win.destroy()

        bar = ttk.Frame(win, padding=(10, 0, 10, 10))
        bar.grid(row=2, column=0, columnspan=2, sticky="ew")
        ttk.Button(bar, text="Export...", command=export).grid(row=0, column=0)
        ttk.Button(bar, text="Copy", command=copy).grid(row=0, column=1, padx=6)
        ttk.Button(bar, text="Open log folder", command=lambda: _open_path(os.path.dirname(path))).grid(row=0,
                                                                                                     column=2)
        ttk.Button(bar, text="Clear log", command=clear).grid(row=0, column=3, padx=6)
        ttk.Button(bar, text="Close", command=win.destroy).grid(row=0, column=4)
        win.columnconfigure(0, weight=1)
        win.rowconfigure(1, weight=1)
        win.bind("<Escape>", lambda _e: win.destroy())
        show()
        self._error_log_win = win

    def _licences(self):
        """The open-source software the app is built with, and its licences (shipped with the app)."""
        try:
            with open(os.path.join(ASSETS, "THIRD_PARTY_NOTICES.txt"), encoding="utf-8") as fh:
                text = fh.read()
        except OSError:
            text = "The licence notices could not be found. See the project page on GitHub."
        win = tk.Toplevel(self, background=self.palette["bg"])     # no light strips in dark mode
        win.title("Third-party software and licences")
        win.transient(self)
        box = tk.Text(win, wrap="word", width=100, height=34, relief="flat", padx=10, pady=8,
                      background=self.palette["field"], foreground=self.palette["fg"])
        sb = ttk.Scrollbar(win, orient="vertical", command=box.yview)
        box.configure(yscrollcommand=sb.set)
        box.insert("1.0", text)
        box.configure(state="disabled")
        box.grid(row=0, column=0, sticky="nsew")
        sb.grid(row=0, column=1, sticky="ns")
        ttk.Button(win, text="Close", command=win.destroy).grid(row=1, column=0, columnspan=2, pady=6)
        win.columnconfigure(0, weight=1)
        win.rowconfigure(0, weight=1)
        win.bind("<Escape>", lambda _e: win.destroy())

    def _follow_windows_theme(self, again: bool = True):
        if self.opts.theme == "system" and theme.resolve("system") != self.palette["name"]:
            self.apply_theme("system")
        if again:
            self._theme_id = self.after(60000, self._follow_windows_theme)

    def recent(self, kind: str, exts: tuple = ()) -> list:
        """The recently used files of this kind (of these types, if given), as suggestions: by file name (or full path,
        as chosen in Settings), with files no longer there marked. Whether a file exists is remembered for half a
        minute, so typing in a box never waits on a slow or offline drive."""
        from rstools.autocomplete import recent_choices
        now = time.monotonic()
        seen = self.__dict__.setdefault("_exists", {})
        stale = [p for p in self.opts.recent.get(kind, []) if p not in seen or now - seen[p][1] > 30]
        if stale:                       # looked up by a helper thread: an offline drive never holds up typing
            def look(paths=tuple(stale)):
                for p in paths:
                    try:
                        seen[p] = (os.path.exists(p), time.monotonic())
                    except Exception:
                        seen[p] = (True, time.monotonic())
            threading.Thread(target=look, daemon=True).start()

        def exists(p: str) -> bool:
            hit = seen.get(p)
            return True if hit is None else hit[0]     # not known yet: shown as there (marked once known)

        paths = [p for p in self.opts.recent.get(kind, []) if not exts or p.lower().endswith(exts)]
        return list(recent_choices(paths, bool(self.opts.recent_full_path), exists))

    def add_recent(self, kind: str, *paths: str):
        lst = [p for p in self.opts.recent.get(kind, []) if p not in paths]
        self.opts.recent[kind] = ([os.path.normpath(p) for p in paths if p] + lst)[:8]

    def clear_remembered(self, ask: bool = True) -> bool:
        """Settings > Clear remembered inputs: every tab's boxes filled from earlier runs are emptied (files, folders,
        names, stations, locations, recent files); colours, options, operator choices and saved settings are kept
        (see rstools.remembered). False if a run is going on or the question is answered No."""
        from rstools import remembered
        if self.running or self.stats_tab.running or self.tt_tab.running or self.live_tab.running:
            messagebox.showinfo(APP_NAME, "Wait for the run to finish (or stop it) before clearing.", parent=self)
            return False
        if ask and not messagebox.askyesno(APP_NAME, remembered.question(), parent=self):
            return False
        widgets.close_popups()
        remembered.clear_options(self.opts)
        for tab in (self, self.stats_tab, self.tt_tab, self.live_tab):
            try:
                tab.clear_inputs()
            except Exception:                   # one tab's failure must not stop the others being cleared
                errorlog.write(traceback.format_exc())
        self.__dict__.pop("_exists", None)          # the recent files no longer listed
        self.save_app_settings()
        self._set_status("Remembered inputs cleared")
        return True

    def clear_inputs(self):
        """Stock Tools' boxes back to empty (and the station book's day sheets to all three), options kept."""
        for var in (self.orig, self.upd, self.util, self.out_name, self.out_dir, self.berth_issue,
                    self.berth_timetable, *self.book_vars.values()):
            var.set("")
        for vars_ in self.berth_vars.values():
            for var in vars_:
                var.set("")
        self.berth_leave_out, self.berth_add = {}, {}
        self.book_hidden_ops = []
        for v in self.book_day_vars.values():
            v.set(True)
        self._pending_days = None
        self._run_when_days_known = False
        # the text that described what was in those boxes goes too
        self._book_stations = []
        self.book_note.configure(text="")
        self.prev_info_token += 1               # a read still going for the old file is not shown
        self.prev_info.configure(text="")
        self._berth_operator_changed()          # 'Locations: n left out' no longer applies

    def save_app_settings(self):
        self.opts.open_when_done = self.open_var.get()
        try:
            if self.state() == "normal" and self.winfo_ismapped():
                self.opts.window = f"{self.winfo_width()}x{self.winfo_height()}+{self.winfo_x()}+{self.winfo_y()}"
        except tk.TclError:
            pass
        try:
            self.opts.last_tab = self.notebook.index("current")
        except tk.TclError:
            pass
        self.opts.save()

    def open_outputs(self, paths, force: bool = False):
        """'Open when finished' (or an Open button, with force): open the output, or its folder for many files."""
        if not force and paths:
            self._outputs_at = (time.monotonic(), list(paths))       # a run just finished: for the status bar
        if not (force or self.open_var.get()) or not paths:
            return
        for p in (paths if len(paths) <= 3 else [os.path.dirname(paths[0])]):
            _open_path(p)

    def file_box(self, master, var: tk.StringVar, kind: str, exts=None) -> ttk.Combobox:
        """A file box that lists the recently used files of this kind (by name, or with their whole paths when
        chosen in Settings) when its drop-down arrow is clicked, when it is clicked while empty, or as a path is
        typed. `exts()`, if given, gives the file types the box takes now."""
        from rstools.autocomplete import Suggest
        box = ttk.Combobox(master, textvariable=var)
        Suggest(box, lambda: self.recent(kind, tuple(exts()) if exts else ()), paths=True)
        return box

    # ------------------------------------------------------------ window
    def _stop_current_tab(self, _event=None):
        tab = self._tabs()[self.notebook.index("current")]
        if getattr(tab, "running", False):
            return tab.stop_run()
        return None

    def _run_current_tab(self, _event=None):
        self._tabs()[self.notebook.index("current")].run()
        return "break"

    def set_busy(self, busy: bool):
        """Busy cursor while either tab is working; each tab's Stop button is on only while that tab runs."""
        for tab in self._tabs():
            running = bool(getattr(tab, "running", False))
            if running and not getattr(tab, "_was_running", False):
                tab.q.reset()                          # a new run: an earlier Stop no longer applies
            tab._was_running = running
            btn = getattr(tab, "stop_btn", None)
            if btn is not None:
                try:
                    btn.state(["!disabled"] if running and not tab.q.stopping else ["disabled"])
                except tk.TclError:
                    pass
        busy = busy or self.running or self.stats_tab.running or self.tt_tab.running or self.live_tab.running
        try:
            self.configure(cursor="watch" if busy else "")
            if busy:
                self._set_status("Working...", "")
            elif str(self.status_text.cget("text")) == "Working...":
                self.after_idle(self._status_ready)
        except tk.TclError:
            pass

    # ------------------------------------------------------------ status bar (the last result, whichever tab)
    def _build_status_bar(self):
        bar = self.status_bar = ttk.Frame(self, padding=(12, 3, 12, 4))
        bar.pack(side="bottom", fill="x")
        ttk.Separator(self, orient="horizontal").pack(side="bottom", fill="x")
        bar.columnconfigure(0, weight=1)
        self.status_text = ttk.Label(bar, text="Ready", style="Small.TLabel", anchor="w")
        self.status_text.grid(row=0, column=0, sticky="ew")
        self.status_open = ttk.Label(bar, text="Open output", style="Link.TLabel", cursor="hand2")
        self.status_dir = ttk.Label(bar, text="Open folder", style="Link.TLabel", cursor="hand2")
        self.status_open.bind("<Button-1>", lambda _e: self.open_outputs(self._status_paths, force=True))
        self.status_dir.bind("<Button-1>", lambda _e: self.open_outputs(
            [os.path.dirname(self._status_paths[0])], force=True))
        self._status_paths: list = []
        self._outputs_at = (0.0, [])

    def _set_status(self, text: str, style: str = "", paths=()):
        self.status_text.configure(text=text, style=style or "Small.TLabel")
        self._status_paths = [p for p in paths if p]
        for col, link in enumerate((self.status_open, self.status_dir), start=1):
            if self._status_paths:
                link.grid(row=0, column=col, padx=(12, 0))
            else:
                link.grid_remove()

    def _status_ready(self):
        if str(self.status_text.cget("text")) == "Working...":       # a run stopped without a result
            self._set_status("Ready")

    def _status_done(self, title: str, message: str, ok: bool, at: float):
        when, paths = self._outputs_at
        paths = paths if ok and abs(when - at) < 5 else []         # the outputs of this run, not an earlier one
        line = f"{time.strftime('%H:%M')} {title}" + (f" - {message}" if message else "")
        self._set_status(line, "" if ok else "Warn.TLabel", paths)

    def _output_folders(self) -> list:
        """Downloads and the output folders chosen on the tabs (to tidy at start-up)."""
        from rstools.fsutil import downloads_dir
        folders = [downloads_dir()]
        for tab in (self, self.stats_tab, self.tt_tab):
            var = getattr(tab, "out_dir", None)
            if var is not None:
                folders.append(var.get().strip().strip('"'))
        return folders

    @staticmethod
    def _tidy_at_start(stamp: str, folders: list):
        """Remove the temporary files of a save stopped by closing the app, and what an update left behind (and
        refresh the icons after an update)."""
        from rstools.fsutil import remove_stale_temps
        try:
            remove_stale_temps(*folders)
        except Exception:
            errorlog.write(traceback.format_exc())
        updater.after_start(stamp)

    def _on_close(self, ask: bool = True):
        """Close the app: asks first about a run in progress and unsaved Settings tables (unless `ask` is False,
        e.g. when an update is installed), stops every run and its helper processes, saves the settings."""
        busy = self.running or self.stats_tab.running or self.tt_tab.running or self.live_tab.running
        if ask and busy and not messagebox.askyesno(
                APP_NAME, "A run is still in progress and its output will not be saved.\n\nClose anyway?", parent=self):
            return
        from rstools import settings_dialog
        win = settings_dialog._OPEN.get("win")
        if ask and win is not None:
            try:
                win.close()                     # asks to save edited tables; Cancel keeps the app open
            except tk.TclError:
                pass
            if settings_dialog._OPEN.get("win") is not None:
                return
        for tab in (self, self.stats_tab, self.tt_tab, self.live_tab):     # stop every run at its next step
            stop = getattr(getattr(tab, "q", None), "stop", None)
            if stop:
                stop()
        from rstools.pools import stop_all
        stop_all()                              # helper processes end now, not after their queued jobs
        self.pump.wait(3.0)                     # a save being stopped removes its temporary file
        for save in (self.live_window._save_place, self.save_app_settings):   # one failing never skips the other
            try:
                save()
            except Exception:
                errorlog.write(traceback.format_exc())
        self.pump.stop()
        self.live_tab.stop()                    # saves its confirmations
        self._cancel_jobs()
        self.destroy()

    def _cancel_jobs(self):
        """Cancel every `after` job still waiting (the start-up update check and tidy-up, the theme and display
        checks, the tabs' and windows' own timers): Tcl's event loop outlives the window, so one left would run
        against destroyed widgets later."""
        try:
            jobs = self.tk.splitlist(self.tk.call("after", "info"))
        except tk.TclError:
            return
        for job in jobs:                        # (the job's command is deleted with the widget that made it)
            try:
                self.tk.call("after", "cancel", job)
            except tk.TclError:
                pass

    def report_callback_exception(self, exc, val, tb):
        messagebox.showerror(APP_NAME, errorlog.describe(val, "".join(traceback.format_exception(exc, val, tb))),
                             parent=self)

    def _set_icon(self):
        """The window / taskbar / Alt+Tab icon. The .ico (several sizes) is used on Windows; the PNGs are
        always set as well, so the logo still shows if the .ico cannot be loaded (never Tk's feather)."""
        base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        ico = os.path.join(base, "packaging", "TrainPlanningTools.ico")
        try:
            self._icons = [tk.PhotoImage(file=os.path.join(ASSETS, n))
                           for n in ("logo.png", "logo_48.png", "logo_32.png", "logo_16.png")]
            self.iconphoto(True, *self._icons)
        except tk.TclError:
            pass
        if sys.platform.startswith("win") and os.path.exists(ico):
            try:
                self.iconbitmap(default=ico)
            except tk.TclError:
                pass

    def _show_logo(self):
        """The header logo, drawn at a size that suits the text size (never shrunk by dropping pixels)."""
        want = 48 * getattr(self, "ui_scale", 1.0) * (0.7 if getattr(self, "compact", False) else 1.0)
        size = min((32, 48, 64), key=lambda s: abs(s - want))     # the nearest drawn size (never enlarged)
        name = {32: "logo_32.png", 48: "logo_48.png", 64: "logo.png"}[size]
        try:
            self._logo = tk.PhotoImage(file=os.path.join(ASSETS, name))
            self._logo_label.configure(image=self._logo)
        except tk.TclError:
            pass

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
        outer.columnconfigure(0, weight=1)
        outer.columnconfigure(1, weight=1)
        outer.rowconfigure(2, weight=1)


        left = ttk.Frame(outer)
        left.grid(row=2, column=0, sticky="nsew", padx=(0, 8))
        left.columnconfigure(0, weight=1)
        right = ttk.Frame(outer)
        right.grid(row=2, column=1, sticky="nsew")
        right.columnconfigure(0, weight=1)
        right.rowconfigure(1, weight=1)

        # --- the task: one drop-down instead of a stack of radio buttons; only the chosen task's box is shown
        self.mode = tk.StringVar(value="compare")
        task = ttk.Frame(left)
        task.grid(row=0, column=0, sticky="ew", pady=(0, 6))
        task.columnconfigure(1, weight=1)
        ttk.Label(task, text="Task:", font="AppBold").grid(row=0, column=0, padx=(0, 6))
        self.task_box = TaskBox(task, STOCK_GROUPS)
        self.task_box.grid(row=0, column=1, sticky="ew")
        self.task_box.bind("<<ComboboxSelected>>", self._task_picked)
        self.mode.trace_add("write", lambda *_a: self._task_shown())
        self._task_shown()

        # --- CWN comparison: its two files
        mf = self.cmp_frame = ttk.LabelFrame(left, text="1. Input", padding=8)
        mf.grid(row=1, column=0, sticky="ew")
        mf.columnconfigure(1, weight=1)
        self.orig_lbl = ttk.Label(mf, text="Original CWN:")
        self.orig_lbl.grid(row=1, column=0, sticky="w", pady=(6, 0))
        self.orig = tk.StringVar()
        self.orig_entry = self.file_box(mf, self.orig, "cwn")
        self.orig_entry.grid(row=1, column=1, sticky="ew", padx=4, pady=(6, 0))
        ttk.Button(mf, text="Browse...", command=lambda: self._browse(self.orig, True)).grid(row=1, column=2,
                                                                                          pady=(6, 0))
        self.upd_lbl = ttk.Label(mf, text="Updated CWN:")
        self.upd_lbl.grid(row=2, column=0, sticky="w", pady=(6, 0))
        self.upd = tk.StringVar()
        self.upd_entry = self.file_box(mf, self.upd, "cwn")
        self.upd_entry.grid(row=2, column=1, sticky="ew", padx=4, pady=(6, 0))
        self.upd_browse = ttk.Button(mf, text="Browse...", command=lambda: self._browse(self.upd, False))
        self.upd_browse.grid(row=2, column=2, pady=(6, 0))
        self.swap_btn = ttk.Button(mf, text="Swap original and updated", command=self._swap)
        self.swap_btn.grid(row=3, column=1, sticky="w", padx=4, pady=(6, 0))
        self.prev_info = theme.collapse_empty(ttk.Label(mf, text="", style="Small.TLabel", wraplength=430,
                                                        justify="left"))
        self.prev_info.grid(row=5, column=0, columnspan=3, sticky="w", pady=(4, 0))
        for w in (self.orig_entry, self.upd_entry):           # typing in a box picks its section
            w.bind("<FocusIn>", lambda _e: self._pick_section("compare"), add="+")

        # --- utilities: day variants in order (a CWN) and station working books (an Attune XML)
        uf = self.util_frame = ttk.LabelFrame(left, text="1. Input", padding=8)
        uf.grid(row=2, column=0, sticky="ew", pady=(6, 0))
        uf.columnconfigure(1, weight=1)
        self.util_lbl = ttk.Label(uf, text="CWN:")
        self.util_lbl.grid(row=1, column=0, sticky="w", pady=(6, 0))
        self.util = tk.StringVar()
        self.util_entry = self.file_box(uf, self.util, "util")
        self.util_entry.grid(row=1, column=1, sticky="ew", padx=4, pady=(6, 0))
        ttk.Button(uf, text="Browse...", command=lambda: self._browse(self.util, True)).grid(row=1, column=2,
                                                                                          pady=(6, 0))
        self.util_entry.bind("<FocusIn>", lambda _e: self._pick_section("util"), add="+")

        # --- berthing charts: made from Attune XMLs, a round of changes added, two charts compared
        self._build_berthing(left)

        # --- output
        of = self.out_frame = ttk.LabelFrame(left, text="2. Output", padding=8)
        of.grid(row=4, column=0, sticky="ew", pady=(6, 0))
        of.columnconfigure(1, weight=1)
        self.out_type = tk.StringVar(value="full")
        type_lbl = ttk.Label(of, text="Output type:")
        type_lbl.grid(row=0, column=0, sticky="nw")
        tf = ttk.Frame(of)
        tf.grid(row=0, column=1, columnspan=2, sticky="w")
        full_rb = ttk.Radiobutton(tf, text="Full CWN with changes highlighted and noted",
                                  variable=self.out_type, value="full")
        full_rb.grid(row=0, column=0, sticky="w")
        Tooltip(full_rb, "Changes are highlighted, with the previous values struck through and change notes "
                         "beside them (as set under '3. Changes to include'); cancelled trains are put back, "
                         "struck through.")
        hl_rb = ttk.Radiobutton(tf, text="Full CWN with new or changed items highlighted only",
                                variable=self.out_type, value="highlight")
        hl_rb.grid(row=1, column=0, sticky="w")
        Tooltip(hl_rb, "The updated CWN as it is, with anything new or changed highlighted. The original "
                       "versions are not shown: no previous values, no change notes and no cancelled trains "
                       "(they are still listed in the change report).")
        ttk.Radiobutton(tf, text="ACWN (amended trains only)",
                        variable=self.out_type, value="acwn").grid(row=2, column=0, sticky="w")

        self.colour_lbl = ttk.Label(of, text="Highlight colour:")
        self.colour_lbl.grid(row=1, column=0, sticky="w", pady=(6, 0), padx=(0, 6))
        self.colour = ColourPicker(of, self.opts.colour)
        self.colour.grid(row=1, column=1, sticky="w", pady=(6, 0))

        self.tabs_var = tk.BooleanVar(value=True)
        tabs_cb = ttk.Checkbutton(of, text="Highlight tabs that contain changes", variable=self.tabs_var)
        tabs_cb.grid(row=2, column=0, columnspan=3, sticky="w", pady=(4, 0))
        self.report_var = tk.BooleanVar(value=True)
        rep = ttk.Frame(of)
        rep.grid(row=3, column=0, columnspan=3, sticky="w")
        ttk.Checkbutton(rep, text="Create change report as", variable=self.report_var).grid(row=0, column=0)
        self.report_fmt = tk.StringVar(value="xlsx")
        for i, (key, label) in enumerate(REPORT_FORMATS.items(), start=1):
            ttk.Radiobutton(rep, text=label, variable=self.report_fmt, value=key).grid(row=0, column=i,
                                                                                     padx=(6 if i == 1 else 4, 0))
        self.links_var = tk.BooleanVar(value=False)
        links_cb = ttk.Checkbutton(of, text="Keep links between tabs (makes the CWN much slower to open)",
                                   variable=self.links_var)
        links_cb.grid(row=4, column=0, columnspan=3, sticky="w")
        Tooltip(links_cb, "CWNs contain tens of thousands of clickable headcode links between tabs. "
                           "Excel opens the output far faster without them; the text is kept.")

        ttk.Label(of, text="Save to folder:").grid(row=5, column=0, sticky="w", pady=(6, 0))
        self.out_dir = tk.StringVar()
        out_box = local_folder_box(ttk.Entry(of, textvariable=self.out_dir), self.out_dir)
        out_box.grid(row=5, column=1, sticky="ew", padx=4, pady=(6, 0))
        Placeholder(out_box, "Downloads")
        ttk.Button(of, text="Browse...", command=self._browse_dir).grid(row=5, column=2, pady=(6, 0))
        ttk.Label(of, text="Output name:").grid(row=6, column=0, sticky="w", pady=(6, 0))
        self.out_name = tk.StringVar()
        self.name_box = ttk.Entry(of, textvariable=self.out_name)
        self.name_box.grid(row=6, column=1, sticky="ew", padx=4, pady=(6, 0))
        self.name_hint = Placeholder(self.name_box)      # the name the output gets if the box is left blank
        dayf = ttk.Frame(of)
        dayf.grid(row=8, column=0, columnspan=3, sticky="w", pady=(8, 0))
        ttk.Label(dayf, text="Days to check:").grid(row=0, column=0, padx=(0, 6))
        self.day_vars = [tk.BooleanVar(value=True) for _d in DAY_LABELS]
        self.day_cbs = []
        for i, lab in enumerate(DAY_LABELS):
            cb = ttk.Checkbutton(dayf, text=lab, variable=self.day_vars[i], state="disabled")
            cb.grid(row=0, column=i + 1, padx=(0, 4))
            self.day_cbs.append(cb)
        self.day_btns = day_buttons(dayf, self._pick_days, row=1, column=1, columnspan=len(DAY_LABELS) + 1,
                                    sticky="w", pady=(2, 0))
        for b in self.day_btns:
            b.state(["disabled"])
        self.day_note = theme.collapse_empty(ttk.Label(of, text="", style="Small.TLabel", wraplength=440,
                                                       justify="left"))
        self.day_note.grid(row=9, column=0, columnspan=3, sticky="w")
        # reorder mode: how the variants of each train are ordered (shown instead of the comparison options)
        self.order_frame = orf = ttk.Frame(of)
        orf.grid(row=0, column=0, rowspan=5, columnspan=3, sticky="nw")
        ttk.Label(orf, text="Order of each train's day variants:").grid(row=0, column=0, sticky="w")
        self.variant_order = tk.StringVar(value="day")
        ttk.Radiobutton(orf, text="By first day run - MO first, then TO, WO, ThO, FO (then SO, Su)",
                        variable=self.variant_order, value="day").grid(row=1, column=0, sticky="w", padx=(12, 0))
        ttk.Radiobutton(orf, text="By departure time - earliest first, then by day",
                        variable=self.variant_order, value="time").grid(row=2, column=0, sticky="w", padx=(12, 0))
        self.merge_var = tk.BooleanVar(value=False)
        merge_cb = ttk.Checkbutton(orf, text="Merge variants that are the same apart from their days",
                                   variable=self.merge_var)
        merge_cb.grid(row=3, column=0, sticky="w", pady=(4, 0))
        Tooltip(merge_cb, "Variants of a train with the same times, units, workings and notes on a tab become "
                          "one with both days (MO and FO become MFO). Different AM / PM berths still merge: the "
                          "cell shows the most common with a \u25be; click it for each day's. The log says why any "
                          "variants were kept apart.")
        self.merge_diag_var = tk.BooleanVar(value=False)
        self.merge_berth_var = tk.BooleanVar(value=False)
        self.merge_bdiag_var = tk.BooleanVar(value=False)
        self.merge_subs = []
        for r, (var, text, tip) in enumerate((
                (self.merge_diag_var, "Also when only the diagram numbers differ",
                 "The DIAG cell shows the diagram for most days with a \u25be; click the cell to see each day's "
                 "diagram (e.g. WSX 549, WO 549A)."),
                (self.merge_berth_var, "Also when they berth for the same next working",
                 "Variants that berth for the same train next day (e.g. 'Berth HE317 05.17TO' on MO, '...05.17WO' "
                 "on TO) merge, and the berth line's day code covers them all ('Berth HE317 05.17TWThFO'). A berth "
                 "for a different next working (another time or train) is kept separate."),
                (self.merge_bdiag_var, "Also when that next working's diagram number differs",
                 "Berthing for the same next working but on a different diagram (HE317 one day, HE318 another): "
                 "the berth line shows the diagram for most days with a \u25be; click it for each day's.")), start=4):
            cb = ttk.Checkbutton(orf, text=text, variable=var)
            cb.grid(row=r, column=0, sticky="w", padx=(24 if r < 6 else 44, 0))
            Tooltip(cb, tip)
            self.merge_subs.append(cb)
        ttk.Label(orf, text="Only each train's own variants move (or merge); nothing else in the CWN changes.",
                  style="Small.TLabel", wraplength=440, justify="left").grid(row=7, column=0, sticky="w",
                                                                              pady=(4, 0))
        self.order_frame.grid_remove()
        self.order_frame.lower()                # shown at the top of 2. Output: first for the Tab key too
        self.variant_order.trace_add("write", lambda *_a: self._update_name_hint())
        self.merge_var.trace_add("write", lambda *_a: self._update_name_hint())
        for var in (self.merge_var, self.merge_berth_var):
            var.trace_add("write", lambda *_a: self._merge_options())
        self._merge_options()
        self._build_station_book(of)
        self._compare_only = [type_lbl, tf, self.colour_lbl, self.colour, tabs_cb, rep, links_cb, dayf,
                              self.day_note]
        self.cwn_days: Dict[str, tuple] = {}            # path -> (mtime, days, assumed)
        self._pending_days = None                        # days to tick once known (a saved comparison)
        self._run_when_days_known = False
        self._last_mode = "compare"
        self._last_compare, self._last_util, self._last_berth = "compare", "reorder", "berth_make"
        self.available_days: set = set()
        self._days_token = 0
        self._days_after = None
        self.util.trace_add("write", lambda *_a: self._read_book_xml())
        self.util.trace_add("write", lambda *_a: self._update_name_hint())
        for var in (self.orig, self.upd):
            var.trace_add("write", lambda *_a: self._update_name_hint())
            var.trace_add("write", lambda *_a: self._schedule_days())
            var.trace_add("write", lambda *_a: debounce(self, "pairs", 400, self._show_pairs))
        self._update_name_hint()
        self._schedule_days()

        # --- categories
        cf = self.cats_frame = ttk.LabelFrame(right, text="3. Changes to include", padding=8)
        cf.grid(row=0, column=0, sticky="nsew")
        heads = [("Change type", ""),
                 ("Show in\nCWN", "Highlight this type of change in the output CWN. For cancelled trains: "
                                  "re-insert them struck through; untick to remove them entirely."),
                 ("Show previous\nvalue / note", "Show the old value struck through above the new one, and add "
                                                 "notes (e.g. what a train used to form). Untick for highlight only."),
                 ("Include in\nreport", "Untick to leave this type of change out of the change report.")]
        for i, (h, help_text) in enumerate(heads):
            lab = ttk.Label(cf, text=h, font="AppBold", justify="center")
            lab.grid(row=0, column=i, padx=4, sticky="w" if i == 0 else "")
            if help_text:
                Tooltip(lab, help_text)
        self.cat_vars = {}
        self.show_old_cbs = []                          # greyed out when the output is 'highlighted only'
        by_key = {c[0]: c for c in CATEGORIES}
        r = 0
        for g, keys in enumerate(CATEGORY_GROUPS):          # grouped, each group A-Z, a thin line between groups
            if g:
                r += 1
                ttk.Separator(cf, orient="horizontal").grid(row=r, column=0, columnspan=4, sticky="ew", pady=2)
            for key in keys:
                _key, label, has_old, desc = by_key[key]
                r += 1
                lab = ttk.Label(cf, text=label)
                lab.grid(row=r, column=0, sticky="w", padx=4)
                Tooltip(lab, desc)
                vs = {}
                for ci, what in enumerate(("cwn", "show_old", "report"), start=1):
                    v = tk.BooleanVar(value=True)
                    cb = ttk.Checkbutton(cf, variable=v)
                    cb.grid(row=r, column=ci)
                    if what == "show_old" and not has_old:
                        cb.state(["disabled"])
                        v.set(False)
                    elif what == "show_old":
                        self.show_old_cbs.append(cb)
                    vs[what] = v
                self.cat_vars[key] = vs
        cat_rows = r
        self.out_type.trace_add("write", lambda *_a: self._out_type_changed())
        self.loose_var = tk.BooleanVar(value=True)
        loose = ttk.Checkbutton(cf, text="Ignore differences only in spacing or punctuation",
                                variable=self.loose_var)
        loose.grid(row=cat_rows + 1, column=0, columnspan=4, sticky="w", pady=(3, 0))
        Tooltip(loose, "Destinations, routing and notes that differ only in spaces or punctuation (e.g. "
                        "'(via  Redhill.)' and '(via Redhill)') are not reported.")
        bf = ttk.Frame(cf)
        bf.grid(row=cat_rows + 2, column=0, columnspan=4, sticky="w", pady=(4, 0))
        ttk.Button(bf, text="Reset to defaults", command=self._reset_cats).grid(row=0, column=0)
        ttk.Button(bf, text="Highlight only (no previous values)", command=self._highlight_only).grid(
            row=0, column=1, padx=6)

        # --- run + log
        rf = self.run_frame = ttk.LabelFrame(right, text="4. Run", padding=8)
        rf.grid(row=1, column=0, sticky="nsew", pady=(8, 0))
        rf.columnconfigure(0, weight=1)
        rf.rowconfigure(2, weight=1, minsize=60)        # the log stays visible at the smallest size
        top = ttk.Frame(rf)
        top.grid(row=0, column=0, sticky="ew")
        top.columnconfigure(1, weight=1)
        self.run_btn = ttk.Button(top, text="Compare", style="Run.TButton", command=self._run)
        self.run_btn.grid(row=0, column=0)
        self.prog = ttk.Progressbar(top, mode="determinate", maximum=1.0)
        self.prog.grid(row=0, column=1, sticky="ew", padx=8)
        self.stop_btn = ttk.Button(top, text="Stop", command=self.stop_run, state="disabled")
        self.stop_btn.grid(row=0, column=2)
        Tooltip(self.stop_btn, "Stop the run (Esc). Nothing is saved from a stopped run.")
        self.status = ttk.Label(rf, text=READY, style="Small.TLabel")
        self.status.grid(row=1, column=0, sticky="w", pady=(4, 2))
        self.progress = Progress(self.prog, self.status)
        self.log = log_box(rf, row=2, column=0, sticky="nsew")
        ob = ttk.Frame(rf)
        ob.grid(row=3, column=0, sticky="w", pady=(6, 0))
        self.open_cwn = ttk.Button(ob, text="Open output", state="disabled",
                                   command=lambda: _open_path(self.result["cwn"]))
        self.open_cwn.grid(row=0, column=0)
        self.open_rep = ttk.Button(ob, text="Open report", state="disabled",
                                   command=lambda: _open_path(self.result["report"]))
        self.open_rep.grid(row=0, column=1, padx=6)
        self.open_dir = ttk.Button(ob, text="Open folder", state="disabled",
                                   command=lambda: _open_path(os.path.dirname(self.result["cwn"])))
        self.open_dir.grid(row=0, column=2)
        ttk.Checkbutton(ob, text="Open when finished", variable=self.open_var).grid(row=0, column=3, padx=(12, 0))

    # ------------------------------------------------------------ berthing charts
    def _build_berthing(self, left):
        bf = self.berth_frame = ttk.LabelFrame(left, text="1. Input", padding=8)
        bf.grid(row=3, column=0, sticky="ew", pady=(6, 0))
        bf.columnconfigure(1, weight=1)
        self.berth_vars = {m: [tk.StringVar() for _r in spec[1]] for m, spec in BERTH_MODES.items()}
        self.berth_rows: Dict[str, list] = {}
        for mode, (_t, rows, _r, _i) in BERTH_MODES.items():
            widgets = []
            for i, (label, kind) in enumerate(rows):
                lab = ttk.Label(bf, text=label)
                lab.grid(row=i + 1, column=0, sticky="w", pady=(6, 0))
                box = self.file_box(bf, self.berth_vars[mode][i], f"berth_{kind}")
                box.grid(row=i + 1, column=1, sticky="ew", padx=4, pady=(6, 0))
                box.bind("<FocusIn>", lambda _e: self._pick_section("berth"), add="+")
                btn = ttk.Button(bf, text="Browse...", command=partial(self._browse_berth, mode, i))
                btn.grid(row=i + 1, column=2, pady=(6, 0))
                widgets.append((lab, box, btn))
            self.berth_rows[mode] = widgets
        self.use_others = tk.BooleanVar(value=True)
        self.use_others_cb = ttk.Checkbutton(bf, text="Include other operators' trains", variable=self.use_others)
        self.use_others_cb.grid(row=5, column=1, columnspan=2, sticky="w", padx=4, pady=(2, 0))
        Tooltip(self.use_others_cb, "Untick to leave the other operators' files out of this run (they stay in the box "
                                    "for next time). Their units are shown in grey; where a file has no unit types "
                                    "the headcode (berthing chart) or operator code (workings) stands in for it.")
        from rstools.berthing.auto import ISSUES
        self.berth_issue = tk.StringVar()
        self.berth_issue_lbl = ttk.Label(bf, text="Issue on cover:")
        self.berth_issue_lbl.grid(row=6, column=0, sticky="w", pady=(6, 0))
        self.berth_issue_entry = ttk.Combobox(bf, textvariable=self.berth_issue, width=18, values=["", *ISSUES])
        self.berth_issue_entry.grid(row=6, column=1, sticky="w", padx=4, pady=(6, 0))
        Tooltip(self.berth_issue_entry, "The line under the title on the cover: pick a proof or Final, or type your "
                                        "own. Leave it blank for none. The title is the timetable the XML is for "
                                        "(e.g. December 2026 Berthing Chart).")
        self.berth_issue_entry.bind("<FocusIn>", lambda _e: self._pick_section("berth"), add="+")
        self.berth_edit_btn = ttk.Button(bf, text="Berthing locations...", command=self._edit_berths)
        self.berth_edit_btn.grid(row=6, column=2, pady=(6, 0))
        self.berth_operator = tk.StringVar(value="SNGX")
        self.berth_leave_out: Dict[str, List[str]] = {}
        self.berth_add: Dict[str, List[str]] = {}
        self.berth_op_lbl = ttk.Label(bf, text="Chart for:")
        self.berth_op_lbl.grid(row=7, column=0, sticky="w", pady=(6, 0))
        ops = self.berth_op_frame = ttk.Frame(bf)
        ops.grid(row=7, column=1, sticky="w", padx=4, pady=(6, 0))
        for i, (op, tip) in enumerate((("SNGX", "Southern / Gatwick Express: the app's built-in layout, or the layout "
                                                "of a chart you choose."),
                                       ("TLGN", "Thameslink / Great Northern: a sheet for every place TLGN units berth "
                                                "overnight in the XML (not depots), showing TLGN units only."))):
            rb = ttk.Radiobutton(ops, text=op, value=op, variable=self.berth_operator,
                                 command=self._berth_operator_changed)
            rb.grid(row=0, column=i, sticky="w", padx=(0, 12))
            Tooltip(rb, tip)
        self.berth_places_btn = ttk.Button(bf, text="Choose locations...", command=self._choose_locations)
        self.berth_places_btn.grid(row=7, column=2, pady=(6, 0))
        self.berth_places_lbl = ttk.Label(bf, text="", style="Small.TLabel")
        self.berth_places_lbl.grid(row=8, column=1, columnspan=2, sticky="w", padx=4)
        self.berth_counts = tk.BooleanVar(value=False)
        counts_cb = self.berth_counts_cb = ttk.Checkbutton(
            bf, text="Show unit counts for each siding location", variable=self.berth_counts)
        counts_cb.grid(row=9, column=0, columnspan=3, sticky="w", pady=(4, 0))
        Tooltip(counts_cb, "Under each siding location (e.g. Brighton platforms, Brighton Wall Siding): how many "
                           "units of each type there are at each night's FINISH and START, and how many cars, in red "
                           "where that is more than the location holds.")
        self.berth_timetable = tk.StringVar()
        self.berth_tt_lbl = ttk.Label(bf, text="Timetable on cover:")
        self.berth_tt_lbl.grid(row=9, column=0, sticky="w", pady=(6, 0))
        self.berth_tt_entry = ttk.Entry(bf, textvariable=self.berth_timetable, width=20)
        self.berth_tt_entry.grid(row=9, column=1, sticky="w", padx=4, pady=(6, 0))
        Tooltip(self.berth_tt_entry, "For a blank chart without an XML: the timetable in the cover's title, e.g. "
                                     "May 2027 (May 2027 Berthing Chart). With an XML the title and dates come "
                                     "from it.")
        self.berth_notes = tk.BooleanVar(value=True)
        notes_cb = self.berth_notes_cb = ttk.Checkbutton(
            bf, text="Show location notes on the chart", variable=self.berth_notes)
        notes_cb.grid(row=10, column=0, columnspan=2, sticky="w", pady=(2, 0))
        self.berth_notes_btn = ttk.Button(bf, text="Edit notes...", command=self.edit_berth_notes)
        self.berth_notes_btn.grid(row=10, column=2, pady=(2, 0))
        Tooltip(notes_cb, "The notes about each location (e.g. 'Max 12 CET'), with any changed for the timetable "
                          "in Settings > Berthing notes. Untick to leave every note off the chart.")
        for var in [v for vs in self.berth_vars.values() for v in vs] + [self.berth_issue, self.berth_operator,
                                                                         self.berth_timetable]:
            var.trace_add("write", lambda *_a: self._update_name_hint())

    def _show_berth_rows(self, mode: str):
        for m, mode_rows in self.berth_rows.items():
            for w in (x for row in mode_rows for x in row):
                (w.grid if m == mode else w.grid_remove)()
        on = mode in ("berth_make", "berth_round", "berth_blank")
        for w in (self.berth_issue_lbl, self.berth_issue_entry):
            (w.grid if on else w.grid_remove)()
        (self.berth_edit_btn.grid_remove if mode in ("work_berth", "add_others") else self.berth_edit_btn.grid)()
        (self.berth_counts_cb.grid_remove if mode in ("work_berth", "add_others", "berth_blank")
         else self.berth_counts_cb.grid)()                             # chart-only options
        for w in (self.berth_tt_lbl, self.berth_tt_entry):
            (w.grid if mode == "berth_blank" else w.grid_remove)()
        (self.use_others_cb.grid if mode in ("berth_make", "berth_round", "work_berth")
         else self.use_others_cb.grid_remove)()
        for w in (self.berth_op_lbl, self.berth_op_frame, self.berth_places_btn, self.berth_places_lbl):
            (w.grid if mode in ("berth_make", "berth_blank") else w.grid_remove)()
        for w in (self.berth_notes_cb, self.berth_notes_btn):          # charts made from XML
            (w.grid if mode in ("berth_make", "berth_round", "berth_blank") else w.grid_remove)()
        self._berth_operator_changed()

    def _berth_operator_changed(self):
        """TLGN charts are laid out from the XML, so the layout-chart box is not used; the line under Choose
        locations says what is left out and added."""
        op = self.berth_operator.get()
        mode = self.mode.get()
        at = LAYOUT_ROW.get(mode)
        rows = self.berth_rows.get(mode, [])
        if at is not None and len(rows) > at:
            for w in rows[at]:
                (w.grid_remove if op != "SNGX" else w.grid)()
        out, add = self.berth_leave_out.get(op, []), self.berth_add.get(op, [])
        parts = ([f"{len(out)} left out"] if out else []) + ([f"{len(add)} added"] if add else [])
        self.berth_places_lbl.configure(text="Locations: " + (", ".join(parts) if parts else "the default"))

    def _choose_locations(self):
        from rstools.berthing import engine
        from rstools.berthing.xmlread import BerthingError
        op = self.berth_operator.get()
        mode = self.mode.get() if self.mode.get() in LAYOUT_ROW else "berth_make"
        files = self._berth_paths(mode)
        at = LAYOUT_ROW[mode]
        xmls = [p for p in files[:at] if p and os.path.isfile(p)]
        layout = files[at] if op == "SNGX" and files[at] and os.path.isfile(files[at]) else ""
        self.configure(cursor="watch")          # a chart chosen as the layout is read first, on a helper thread
        self.berth_places_btn.state(["disabled"])

        def work():
            try:
                self.q.put(("berth_layout", op, xmls, layout, engine.layout_sheets(layout, op), ""))
            except BerthingError as exc:
                self.q.put(("berth_layout", op, xmls, layout, None, str(exc)))
            except Exception as exc:              # noqa: BLE001 - shown, and the button is usable again
                from rstools import errorlog
                self.q.put(("berth_layout", op, xmls, layout, None, errorlog.describe(exc)))
        self.pump.start(work)

    def _layout_read(self, op: str, xmls, layout: str, sheets, error: str):
        """The chosen chart's layout has been read (_choose_locations): open the locations dialog."""
        from rstools.berthing import auto, engine
        from rstools.berthing.locations_dialog import LocationsDialog
        self.configure(cursor="")
        self.berth_places_btn.state(["!disabled"])
        if sheets is None:
            messagebox.showwarning(APP_NAME, error, parent=self)
            return
        rows = auto.initial_choices(op, sheets, self.berth_leave_out.get(op, []), self.berth_add.get(op, []))
        find = (lambda: engine.find_places(xmls, op, layout)) if xmls else None
        dlg = LocationsDialog(self, op, rows, find)
        self.wait_window(dlg)
        if dlg.result is not None:
            self.berth_leave_out[op], self.berth_add[op] = dlg.result
            self._berth_operator_changed()

    def _browse_berth(self, mode: str, i: int):
        label, kind = BERTH_MODES[mode][1][i]
        var = self.berth_vars[mode][i]
        init = os.path.dirname(var.get().split(";")[0].strip()) if var.get() else None
        title = "Choose the " + label.rstrip(":").replace(" (optional)", "")
        if kind == "other":                       # several files: each one chosen is added to the box
            got = filedialog.askopenfilenames(title="Choose other operators' files", initialdir=init, filetypes=[
                ("Attune XML, VPT or CIF", "*.xml *.vpt *.cif *.mca *.txt"), ("All files", "*.*")], parent=self)
            have = [p.strip() for p in var.get().split(";") if p.strip()]
            for p in got:
                p = os.path.normpath(p)
                if p not in have:
                    have.append(p)
            var.set("; ".join(have))
            return
        if kind == "xml":
            p = filedialog.askopenfilename(title=title, initialdir=init,
                                           filetypes=[("Attune diagram XML", "*.xml"), ("All files", "*.*")],
                                           parent=self)
        else:
            p = filedialog.askopenfilename(title=title, initialdir=init,
                                           filetypes=[("Excel workbook", "*.xlsx *.xlsm"), ("All files", "*.*")],
                                           parent=self)
        if p:
            var.set(os.path.normpath(p))

    def _edit_berths(self):
        """Settings > Berthing locations, for the chart type chosen."""
        self.open_settings("Berthing locations", operator=self.berth_operator.get())

    def _berth_paths(self, mode: str) -> List[str]:
        return [v.get().strip().strip('"') for v in self.berth_vars[mode]]

    def _drop_berthing(self, paths: List[str], target=None):
        """XMLs and charts dropped on the berthing box go to the boxes that take them (a box dropped on is
        replaced; otherwise an empty box of that type, else the last one)."""
        from rstools.dropping import Slot, route_drop
        xmls = [p for p in paths if p.lower().endswith((".xml", ".vpt", ".cif", ".mca", ".txt"))]
        charts = [p for p in paths if p.lower().endswith((".xlsx", ".xlsm"))]
        if not xmls and not charts:
            messagebox.showwarning(APP_NAME, "Drop Attune XMLs (.xml), other operators' VPT or CIF files, berthing "
                                             "charts or platform workings (.xlsx).", parent=self)
            return
        mode = self.mode.get()
        if mode not in BERTH_MODES:
            mode = ("berth_round" if charts and len(xmls) >= 2 else "berth_make" if xmls else "berth_compare")
            self._set_mode(mode)
        exts = {"xml": (".xml",), "xlsx": (".xlsx", ".xlsm"), "other": (".xml", ".vpt", ".cif", ".mca", ".txt")}

        def takes(e: tuple) -> Callable[[str], bool]:
            return lambda p: p.lower().endswith(e)
        slots = [Slot(var, takes(exts[kind])) for var, (_l, kind) in zip(self.berth_vars[mode], BERTH_MODES[mode][1])]
        _placed, left = route_drop(xmls + charts, slots, next((s for s in slots if s.var is target), None))
        if left:
            self._set_status(f"{plural(len(left), 'file')} did not fit a box here and "
                             + ("was" if len(left) == 1 else "were") + " left out.", "Warn.TLabel")

    def _run_berthing(self, o: Options):
        mode = o.mode
        files = self._berth_paths(mode)
        if mode in LAYOUT_ROW and o.berth_operator != "SNGX":
            files[LAYOUT_ROW[mode]] = ""        # a TLGN chart is laid out from the XML: the layout box is not used
        labels = [lab.rstrip(":") for lab, _k in BERTH_MODES[mode][1]]
        for path, label in zip(files, labels):
            if not path and not label.endswith("(optional)"):
                messagebox.showwarning(APP_NAME, f"Choose the {label[0].lower() + label[1:]}.", parent=self)
                return
            for one in (p.strip() for p in path.split(";") if p.strip()):
                if not os.path.isfile(one):
                    messagebox.showwarning(APP_NAME, f"This file could not be found:\n{one}", parent=self)
                    return
        if o.output_dir and not os.path.isdir(o.output_dir):
            messagebox.showwarning(APP_NAME, f"The output folder does not exist:\n{o.output_dir}", parent=self)
            return
        for path, (_l, kind) in zip(files, BERTH_MODES[mode][1]):
            for one in (p.strip() for p in path.split(";") if p.strip()):
                self.add_recent(f"berth_{kind}", one)
        saved = dataclasses.replace(o, output_name="", days=[])
        saved.save()
        self.opts = saved
        self._start()
        self.status.configure(text="Working on the platform workings..." if mode == "work_berth"
                              else "Adding other operators' trains..." if mode == "add_others"
                              else "Working on the berthing chart...")
        split = lambda text: [p.strip() for p in text.split(";") if p.strip()]
        log = lambda m: self.q.put(("log", m))
        prog = lambda f, m: self.q.put(("prog", f, m))

        def work():
            from rstools.berthing import engine
            from rstools.berthing.xmlread import BerthingError
            from .other_trains import OtherTrainsError
            from .workings_berthing import WorkingsError
            try:
                mine = (lambda i: split(files[i]) if o.use_others and i < len(files) else [])
                if mode == "work_berth":
                    from .workings_berthing import add_berthing
                    res = add_berthing(files[0], [p for p in files[1:2] if p], o.output_dir, o.output_name, log,
                                       others=mine(2))
                elif mode == "add_others":
                    from .other_trains import add_other_trains
                    res = add_other_trains(files[0], split(files[1]), o.output_dir, o.output_name, log)
                elif mode == "berth_make":
                    op = o.berth_operator
                    res = engine.generate([p for p in files[:2] if p], files[2] if op == "SNGX" else "",
                                          o.output_dir, o.output_name, o.berth_issue, log, counts=o.berth_counts,
                                          progress=prog, operator=op, leave_out=o.berth_leave_out.get(op, []),
                                          add=o.berth_add.get(op, []), others=mine(3),
                                          show_notes=o.berth_notes)
                elif mode == "berth_blank":
                    op = o.berth_operator
                    res = engine.blank(op, files[1] if op == "SNGX" else "", [p for p in files[:1] if p],
                                       o.output_dir, o.output_name, o.berth_issue, o.berth_timetable,
                                       leave_out=o.berth_leave_out.get(op, []), add=o.berth_add.get(op, []),
                                       log=log, progress=prog, show_notes=o.berth_notes)
                elif mode == "berth_round":
                    res = engine.add_round(files[0], split(files[1]), split(files[2]), o.colour, o.output_dir,
                                           o.output_name, o.berth_issue, log, counts=o.berth_counts,
                                           progress=prog, others=mine(3), show_notes=o.berth_notes)
                else:
                    res = engine.compare_charts(files[0], files[1], o.colour, o.output_dir, o.output_name, log,
                                                counts=o.berth_counts, progress=prog)
                self.q.put(("berth_done", res))
            except (BerthingError, WorkingsError, OtherTrainsError) as exc:
                self.q.put(("error", str(exc)))
            except Exception as exc:
                self.q.put(("error", errorlog.describe(exc)))
        self.pump.start(work)
        self.pump.kick()

    # ------------------------------------------------------------ helpers
    def _load_into_widgets(self):
        o = self.opts
        self.mode.set(o.mode if o.mode in ("compare", "cumulative", "batch", "reorder", "station", *BERTH_MODES)
                      else "compare")
        for mode, vars_ in self.berth_vars.items():
            saved_files = o.berth_files.get(mode) if isinstance(o.berth_files, dict) else None
            for i, var in enumerate(vars_):
                var.set(saved_files[i] if isinstance(saved_files, list) and i < len(saved_files)
                        and isinstance(saved_files[i], str) else "")
        self.berth_issue.set(o.berth_issue)
        self.berth_timetable.set(o.berth_timetable)
        self.berth_counts.set(bool(o.berth_counts))
        self.use_others.set(bool(o.use_others))
        self.berth_operator.set(o.berth_operator)
        self.berth_leave_out = {k: list(v) for k, v in o.berth_leave_out.items()}
        self.berth_add = {k: list(v) for k, v in o.berth_add.items()}
        self.berth_notes.set(bool(o.berth_notes))
        for k, var in self.book_vars.items():
            var.set(getattr(o, f"book_{k}", "") or "")
        from rstools.stationbook import BOOK_OPERATORS
        if self.book_vars["services"].get().strip() in {v[1] for v in BOOK_OPERATORS.values() if v[1]}:
            self.book_vars["services"].set("")         # an operator's default: follows the operator chosen
        self.book_group.set(dict(BOOK_GROUPS).get(o.book_group, BOOK_GROUPS[0][1]))
        self.book_hidden_ops = [x for x in (o.book_hidden_ops or []) if isinstance(x, str)]
        for dt, v in self.book_day_vars.items():
            v.set(dt in (o.book_days or []))
        self.variant_order.set(o.variant_order if o.variant_order in ("day", "time") else "day")
        self.merge_var.set(bool(o.merge_variants))
        self.merge_diag_var.set(bool(o.merge_diagrams))
        self.merge_berth_var.set(bool(o.merge_berths))
        self.merge_bdiag_var.set(bool(o.merge_berth_diagrams))
        self.out_type.set(o.output_type if o.output_type in ("full", "highlight", "acwn") else "full")
        self.colour.set(o.colour)
        self.tabs_var.set(o.highlight_tabs)
        self.report_var.set(o.make_report)
        self.links_var.set(o.keep_links)
        self.report_fmt.set(o.report_format if o.report_format in REPORT_FORMATS else "xlsx")
        self.loose_var.set(o.ignore_spacing)
        self.out_dir.set(o.output_dir)
        for k, vs in self.cat_vars.items():
            for what, v in vs.items():
                if what != "show_old" or HAS_OLD[k]:
                    v.set(o.cat(k, what))
        self._mode_changed()

    def _collect(self) -> Options:
        o = Options()
        o.mode = self.mode.get()
        o.variant_order = self.variant_order.get()
        o.merge_variants = bool(self.merge_var.get())
        o.merge_diagrams = bool(self.merge_diag_var.get())
        o.merge_berths = bool(self.merge_berth_var.get())
        o.merge_berth_diagrams = bool(self.merge_bdiag_var.get())
        o.berth_files = {m: self._berth_paths(m) for m in BERTH_MODES}
        o.berth_issue = self.berth_issue.get().strip()
        o.berth_timetable = self.berth_timetable.get().strip()
        o.berth_counts = bool(self.berth_counts.get())
        o.use_others = bool(self.use_others.get())
        o.berth_operator = self.berth_operator.get()
        o.berth_leave_out = {k: list(v) for k, v in self.berth_leave_out.items()}
        o.berth_add = {k: list(v) for k, v in self.berth_add.items()}
        o.berth_notes = bool(self.berth_notes.get())
        util = o.mode in ("reorder", "station")
        o.original = (self.util if util else self.orig).get().strip().strip('"')
        o.updated = "" if util else self.upd.get().strip().strip('"')
        o.output_type = self.out_type.get()
        o.colour = self.colour.value
        o.highlight_tabs = self.tabs_var.get()
        o.make_report = self.report_var.get()
        o.keep_links = self.links_var.get()
        o.report_format = self.report_fmt.get() if self.report_fmt.get() in REPORT_FORMATS else "xlsx"
        o.ignore_spacing = self.loose_var.get()
        o.output_dir = self.out_dir.get().strip().strip('"')
        o.output_name = self.out_name.get().strip()
        o.days = self.chosen_days()
        o.categories = {k: {w: bool(v.get()) for w, v in vs.items()} for k, vs in self.cat_vars.items()}
        for k in APP_WIDE:                                      # app-wide settings carried over
            setattr(o, k, getattr(self.opts, k))
        for k, var in self.book_vars.items():
            setattr(o, f"book_{k}", var.get().strip())
        o.book_group = self._book_group_key()
        o.book_hidden_ops = list(self.book_hidden_ops)
        o.book_days = [dt for dt, v in self.book_day_vars.items() if v.get()]
        o.open_when_done = self.open_var.get()
        return o

    def _build_station_book(self, of):
        """Station Working Book options (shown instead of the comparison options)."""
        sb = self.book_frame = ttk.Frame(of)
        sb.grid(row=0, column=0, rowspan=5, columnspan=3, sticky="new")
        sb.lower()                              # at the top of the frame: first for the Tab key too
        sb.columnconfigure(1, weight=1)
        self.book_vars = {k: tk.StringVar() for k in ("station", "platforms", "list", "timetable",
                                                      "services", "label", "merge")}
        self.book_group = tk.StringVar(value=BOOK_GROUPS[0][1])
        self.book_hidden_ops: List[str] = []          # merged operators left out of the book (unticked)
        self._book_ops: List[str] = []
        rows = (("station", "Station:"), ("platforms", "Platforms (optional):"), ("list", "Several stations:"),
                ("group", "Operator:"), ("timetable", "Timetable:"), ("services", "Services (blank: the operator's):"),
                ("label", "Sheet name:"), ("merge", "Other operators (optional):"),
                ("ops", "Other operators shown:"))
        for r, (key, text) in enumerate(rows):
            ttk.Label(sb, text=text).grid(row=r, column=0, sticky="w", pady=1)
            if key == "station":
                self.book_station_box = w = ttk.Combobox(sb, textvariable=self.book_vars[key],
                                                         style="Suggest.TCombobox")
                Suggest(w, lambda: self._book_stations)
                ttk.Button(sb, text="Add to list", command=self._add_book_station).grid(row=r, column=2,
                                                                                        padx=(4, 0), pady=1)
            elif key == "group":
                w = ttk.Combobox(sb, textvariable=self.book_group, state="readonly",
                                 values=[label for _k, label in BOOK_GROUPS])
                w.bind("<<ComboboxSelected>>", lambda _e: self._book_group_changed())
            elif key == "ops":
                self.book_ops_button = w = ttk.Menubutton(sb, text="(none added)")
                self.book_ops_menu = tk.Menu(w, tearoff=False)
                w.configure(menu=self.book_ops_menu)
                self.book_ops_vars: Dict[str, tk.BooleanVar] = {}
                Tooltip(w, "Tick the other operators whose trains are shown in the book. The list comes from the "
                           "operators found in the other operators' files.")
            else:
                w = ttk.Entry(sb, textvariable=self.book_vars[key])
                if key == "list":
                    ttk.Button(sb, text="Clear", command=lambda: self.book_vars["list"].set("")).grid(
                        row=r, column=2, sticky="ew", padx=(4, 0), pady=1)
                elif key == "merge":
                    ttk.Button(sb, text="Add...", command=self._add_book_merge).grid(
                        row=r, column=2, sticky="ew", padx=(4, 0), pady=1)
                    Tooltip(w, "Other operators' files: their trains at the station are merged into the book, "
                               "marked with the operator. Attune XML is preferred (it has the unit diagrams, so it "
                               "gives the stock); a VPT export or an Attune Single Train Report (F3) print, PDF or "
                               "Word, also works but the stock is blank. Separate several with ';'.")
            w.grid(row=r, column=1, sticky="ew", padx=(4, 0), pady=1)
        df = ttk.Frame(sb)
        df.grid(row=len(rows), column=0, columnspan=3, sticky="w", pady=(4, 0))
        ttk.Label(df, text="Sheets:").grid(row=0, column=0, padx=(0, 6))
        self.book_day_vars = {}
        for i, dt in enumerate(("SX", "SO", "Su")):
            v = self.book_day_vars[dt] = tk.BooleanVar(value=True)
            ttk.Checkbutton(df, text=dt, variable=v).grid(row=0, column=i + 1, padx=(0, 8))
        self.book_note = theme.collapse_empty(ttk.Label(sb, text="", style="Small.TLabel", wraplength=440,
                                                        justify="left"))
        self.book_note.grid(row=len(rows) + 1, column=0, columnspan=3, sticky="w", pady=(4, 0))
        self._book_stations: list = []
        self._book_token = 0
        for v in self.book_vars.values():
            v.trace_add("write", lambda *_a: self._update_name_hint())
        self._book_ops_after: Optional[str] = None
        self._book_ops_token = 0
        self.book_vars["merge"].trace_add("write", lambda *_a: self._book_merge_changed())
        sb.grid_remove()

    def _book_group_key(self) -> str:
        """'TLGN' / 'SNGX' / 'GTR' for the operator chosen."""
        label = self.book_group.get()
        return next((k for k, lab in BOOK_GROUPS if lab == label), "TLGN")

    def _book_group_changed(self):
        """A services text that is one operator's default is cleared, so the book uses the new operator's."""
        from rstools.stationbook import BOOK_OPERATORS
        if self.book_vars["services"].get().strip() in {v[1] for v in BOOK_OPERATORS.values() if v[1]}:
            self.book_vars["services"].set("")
        self._update_name_hint()

    def _book_merge_changed(self):
        """Read the operators of the other operators' files (in the background, once typing stops)."""
        if self._book_ops_after:
            self.after_cancel(self._book_ops_after)
        self._book_ops_after = self.after(400, self._read_book_ops)

    def _read_book_ops(self):
        self._book_ops_after = None
        paths = [p.strip().strip('"') for p in self.book_vars["merge"].get().split(";") if p.strip()]
        paths = [p for p in paths if os.path.isfile(p)]
        self._book_ops_token += 1
        token = self._book_ops_token
        if not paths:
            self._book_ops_listed(token, [])
            return
        self.book_ops_button.configure(text="Reading the files...")

        def work():
            try:
                from rstools.stationbook import list_operators
                self.q.put(("bookops", token, list_operators(paths)))
            except Exception:
                self.q.put(("bookops", token, []))
        self.pump.start(work)
        self.pump.kick()

    def _book_ops_listed(self, token: int, ops: List[str]):
        if token != self._book_ops_token:
            return
        self._book_ops = list(ops)
        self.book_ops_menu.delete(0, "end")
        self.book_ops_vars = {}
        for op in ops:
            v = self.book_ops_vars[op] = tk.BooleanVar(value=op not in self.book_hidden_ops)
            self.book_ops_menu.add_checkbutton(label=op, variable=v, command=self._book_ops_ticked)
        if ops:
            self.book_ops_menu.add_separator()
            self.book_ops_menu.add_command(label="Show all", command=lambda: self._book_ops_all(True))
            self.book_ops_menu.add_command(label="Show none", command=lambda: self._book_ops_all(False))
        self._book_ops_ticked()

    def _book_ops_all(self, on: bool):
        for v in self.book_ops_vars.values():
            v.set(on)
        self._book_ops_ticked()

    def _book_ops_ticked(self):
        """Remember the unticked operators (so ones found later are shown) and say which are shown."""
        for op, v in self.book_ops_vars.items():
            if v.get() and op in self.book_hidden_ops:
                self.book_hidden_ops.remove(op)
            elif not v.get() and op not in self.book_hidden_ops:
                self.book_hidden_ops.append(op)
        shown = [op for op, v in self.book_ops_vars.items() if v.get()]
        if not self.book_ops_vars:
            text = "(none added)"
        elif len(shown) == len(self.book_ops_vars):
            text = "All: " + ", ".join(shown)
        else:
            text = ", ".join(shown) if shown else "None"
        self.book_ops_button.configure(text=text if len(text) <= 60 else text[:57] + "...")

    def book_other_operators(self) -> Optional[List[str]]:
        """The merged operators to show (None: all of them, including any not read yet)."""
        if not any(op in self.book_hidden_ops for op in self._book_ops):
            return None
        return [op for op in self._book_ops if op not in self.book_hidden_ops]

    def _add_book_merge(self):
        """Add other operators' files (Attune XML, VPT, CIF or F3 print) to merge into the station book."""
        from rstools.dropping import filetypes
        paths = filedialog.askopenfilenames(
            title="Other operators' files (Attune XML preferred; VPT, CIF or F3 print)",
            filetypes=filetypes(("Attune XML", ".xml"), ("Attune VPT export", ".vpt"),
                                ("Network Rail CIF", ".cif", ".mca"), ("Attune F3 print", ".pdf", ".docx")),
            parent=self)
        if not paths:
            return
        current = [os.path.normpath(e.strip()) for e in self.book_vars["merge"].get().split(";") if e.strip()]
        current += [p for p in (os.path.normpath(x) for x in paths) if p not in current]     # each file once
        self.book_vars["merge"].set("; ".join(current))

    def _add_book_station(self):
        """Add the chosen station (and any platforms) to the list of books to make in one run."""
        station = self.book_vars["station"].get().strip()
        if not station:
            return
        plats = self.book_vars["platforms"].get().strip()
        entry = station + (f" [{plats}]" if plats else "")
        current = [e.strip() for e in self.book_vars["list"].get().split(";") if e.strip()]
        if entry not in current:
            current.append(entry)
        self.book_vars["list"].set("; ".join(current))
        self.book_vars["station"].set("")
        self.book_vars["platforms"].set("")


    def _read_book_xml(self):
        """List the XML's stations (and its timetable name) in the background, for the station box."""
        path = self.util.get().strip().strip('"')
        self._book_token += 1
        token = self._book_token
        if self.mode.get() != "station" or not path.lower().endswith(".xml") or not os.path.isfile(path):
            return
        self.book_note.configure(text="Reading the XML...")

        def work():
            try:
                from rstools.stationbook import xml_summary
                stations, timetable, days, start = xml_summary(path)
                self.q.put(("bookxml", token, stations, timetable, days, "", start))
            except Exception as exc:
                self.q.put(("bookxml", token, [], "", [], str(exc), ""))
        self.pump.start(work)
        self.pump.kick()

    def _book_xml_read(self, token, stations, timetable, days, error, start=""):
        if token != self._book_token:
            return
        if start:
            self.after(200, lambda: self.rules_reminder(start))
        if error:
            self.book_note.configure(text=f"The XML could not be read: {error}")
            return
        self._book_stations = stations
        self.book_station_box.configure(values=stations)
        if timetable and not self.book_vars["timetable"].get().strip():
            self.book_vars["timetable"].set(timetable)
        from rstools.stationbook import DAY_NAMES
        missing = [DAY_NAMES[d] for d in range(7) if d not in days]
        self.book_note.configure(text=f"{plural(len(stations), 'station')} in the XML. " + (
            "It has unit diagrams for every day." if not missing else
            "It has no unit diagrams for " + ", ".join(missing) + ", so stock and inward workings will be "
            "missing on those days - export the XML with every day's unit diagrams."))

    def _update_name_hint(self):
        if self.mode.get() == "station":
            v = {k: x.get().strip() for k, x in self.book_vars.items()}
            if ";" in v["list"] or (v["list"] and v["station"]):
                self.name_hint.configure(text="several stations: each book is named after its station")
                return
            from rstools.stationbook import BOOK_OPERATORS
            v["operator"] = BOOK_OPERATORS[self._book_group_key()][0]
            name = (f"{v['operator'] + ' ' if v['operator'] else ''}{v['timetable'] + ' ' if v['timetable'] else ''}"
                    f"Station Working Book - {v['station'] or v['list'] or 'station'}")
            self.name_hint.configure(text=name)
            return
        mode = self.mode.get()
        if mode in BERTH_MODES:
            files = self._berth_paths(mode)
            issue = self.berth_issue.get().strip()
            if mode == "berth_make":
                op = self.berth_operator.get()
                name = ("" if op == "SNGX" else op + " ") + "Berthing Chart <timetable>" + (f" {issue}" if issue
                                                                                            else "")
            elif mode == "berth_blank":
                op = self.berth_operator.get()
                when = "<timetable>" if files[0] else self.berth_timetable.get().strip()
                name = (("" if op == "SNGX" else op + " ") + "Blank Berthing Chart" + (f" {when}" if when else "")
                        + (f" {issue}" if issue else ""))
            elif mode == "berth_round":
                stem = os.path.splitext(os.path.basename(files[0]))[0] if files[0] else "chart name"
                name = f"{stem} - {issue}" if issue else f"{stem} updated"
            elif mode == "work_berth":
                stem = os.path.splitext(os.path.basename(files[0]))[0] if files[0] else "workings name"
                name = f"{stem} (berthing added)"
            elif mode == "add_others":
                stem = os.path.splitext(os.path.basename(files[0]))[0] if files[0] else "CWN name"
                name = f"{stem} (other operators added)"
            else:
                name = default_name(files[0], files[1])
            self.name_hint.configure(text=name)
            return
        if self.mode.get() == "reorder":
            p = self.util.get().strip().strip('"')
            stem = os.path.splitext(os.path.basename(p))[0] if p else "CWN name"
            from .reorder import variants_suffix
            what = variants_suffix(self.variant_order.get() == "time", bool(self.merge_var.get()))
            self.name_hint.configure(text=f"{stem}{what}")
            return
        if self.mode.get() == "batch":
            self.name_hint.configure(text="each pair is named after its two CWNs")
            return
        name = default_name(self.orig.get().strip().strip('"'), self.upd.get().strip().strip('"'))
        self.name_hint.configure(text=name)

    def _reset_cats(self):
        d = default_categories()
        for k, vs in self.cat_vars.items():
            for w, v in vs.items():
                v.set(d[k][w])

    def _merge_options(self):
        """The 'also when ...' merge options apply only when merging (the last only when merging berths)."""
        on = bool(self.merge_var.get())
        for i, cb in enumerate(self.merge_subs):
            ok = on and (i < 2 or bool(self.merge_berth_var.get()))
            cb.state(["!disabled"] if ok else ["disabled"])

    def _out_type_changed(self):
        """'Highlighted only' shows no previous values or notes, so that column does not apply."""
        off = self.out_type.get() == "highlight"
        for cb in self.show_old_cbs:
            cb.state(["disabled"] if off else ["!disabled"])

    def _highlight_only(self):
        for vs in self.cat_vars.values():
            vs["show_old"].set(False)

    def _task_picked(self, _event=None):
        """A task chosen in the drop-down: the same as picking its radio button used to be."""
        mode = self.task_box.picked()
        if mode and mode != self.mode.get():
            self.mode.set(mode)
            self._mode_changed()
        self._task_shown()                      # a group heading chosen: show its first task

    def _task_shown(self):
        """The drop-down shows the current mode (it is set from saved settings, drops and presets as well)."""
        self.task_box.show(self.mode.get())

    def _pick_section(self, section: str):
        """Typing in (or dropping on) a section's box picks that section, keeping its last mode."""
        mode = self.mode.get()
        current = "util" if mode in ("reorder", "station") else "berth" if mode in BERTH_MODES else "compare"
        if section != current:
            self.mode.set({"util": self._last_util, "berth": self._last_berth,
                           "compare": self._last_compare}.get(section, self._last_compare))
            self._mode_changed()

    def _mode_changed(self):
        widgets.close_popups()                  # lists and tips of the last task's boxes
        mode = self.mode.get()
        batch = mode == "batch"
        if (mode != self._last_mode) and (batch or self._last_mode == "batch"):
            self.orig.set("")                       # files and folders do not mix
            self.upd.set("")
        if mode != self._last_mode and {mode, self._last_mode} == {"reorder", "station"}:
            self.util.set("")                       # a CWN and an XML do not mix
        if mode != self._last_mode:                 # a reading started for the last task no longer applies
            self.prev_info_token += 1
            self._book_token = getattr(self, "_book_token", 0) + 1
            self._run_when_days_known = False
        self._last_mode = mode
        station = mode == "station"
        reorder = mode == "reorder"
        berth = mode in BERTH_MODES
        single = reorder or station or berth         # no CWN comparison options
        if berth:
            self._last_berth = mode
        elif single:
            self._last_util = mode
        else:
            self._last_compare = mode
        self._show_berth_rows(mode)
        self.orig_lbl.configure(text="Earlier comparison CWN:" if mode == "cumulative" else
                                "Original CWN folder:" if batch else "Original CWN:")
        self.util_lbl.configure(text="Attune XML:" if station else "CWN:")
        for frame, on in ((self.cmp_frame, not single), (self.util_frame, reorder or station),
                          (self.berth_frame, berth)):
            (frame.grid if on else frame.grid_remove)()              # only the chosen task's box is shown
        for w in self._compare_only:
            (w.grid_remove if single else w.grid)()
        if mode in ("berth_round", "berth_compare"):         # a round of changes is highlighted in a colour
            self.colour_lbl.grid()
            self.colour.grid()
        (self.order_frame.grid if reorder else self.order_frame.grid_remove)()
        (self.book_frame.grid if station else self.book_frame.grid_remove)()
        (self.cats_frame.grid_remove if single else self.cats_frame.grid)()
        self.run_btn.configure(text=BERTH_MODES[mode][2] if berth else "Put variants in order" if reorder
                               else "Create station working book" if station else
                               {"batch": "Compare folders", "cumulative": "Add round"}.get(mode, "Compare"))
        self.open_cwn.configure(text="Open output")
        (self.open_rep.grid if not single or mode in ("berth_round", "berth_compare") else self.open_rep.grid_remove)()
        self.run_frame.configure(text="3. Run" if single else "4. Run")
        self.out_frame.configure(text="2. Stations and output" if station else "2. Output")
        if not self.running:
            self.status.configure(text=READY)
        if station:
            self._read_book_xml()
        self.upd_lbl.configure(text="Updated CWN folder:" if batch else "Updated CWN:")
        self.colour_lbl.configure(text="Colour for new amendments:" if mode in ("cumulative", "berth_round")
                                  else "Highlight colour:")
        if mode == "cumulative":
            self.swap_btn.grid_remove()
            self._read_prev_info()
        else:
            self.swap_btn.grid()
            self.prev_info.configure(text="")
        if batch:
            self._show_pairs()
        self._update_name_hint()
        self._schedule_days()

    # ------------------------------------------------------- drag & drop
    def _load_dnd(self) -> str:
        """Load tkdnd (no admin rights needed); '' if drag and drop is unavailable."""
        try:
            from tkinterdnd2 import TkinterDnD, DND_FILES
            TkinterDnD._require(self)
            return DND_FILES
        except Exception:   # drag and drop unavailable - the Browse buttons still work
            return ""

    def _row_of(self, box) -> list:
        """A file box with its label and Browse button (the widgets on its grid row): one place to drop on."""
        try:
            row = int(box.grid_info()["row"])
        except (KeyError, ValueError, tk.TclError):
            return [box]
        return [w for w in box.master.grid_slaves(row=row) if int(w.grid_info().get("columnspan", 1)) == 1]

    def _enable_drag_and_drop(self, outer):
        """Drop files onto a file box (or its label or Browse button), or anywhere on the Stock Tools tab."""
        if not self._dnd:
            return
        rows = {}                                      # widget -> the box variable it stands for
        for box, var in ((self.orig_entry, self.orig), (self.upd_entry, self.upd), (self.util_entry, self.util)):
            for w in self._row_of(box):
                rows[w] = var
        for mode, mode_rows in self.berth_rows.items():
            for i, row in enumerate(mode_rows):
                for w in row:
                    rows[w] = self.berth_vars[mode][i]

        def register(widget, section=None):
            if isinstance(widget, tk.Text):
                return
            if widget is self.cmp_frame:
                section = "compare"
            elif widget is self.util_frame:
                section = "util"
            elif widget is self.berth_frame:
                section = "berth"
            target = rows.get(widget)
            try:
                widget.drop_target_register(self._dnd)
                widget.dnd_bind("<<Drop>>", lambda e, t=target, sec=section: self._on_drop(e, t, sec))
            except (tk.TclError, AttributeError):
                return
            for child in widget.winfo_children():
                register(child, section)
        register(outer)
        self._dnd_on = True
        self.stats_tab.enable_drag_and_drop(self._dnd)
        self.tt_tab.enable_drag_and_drop(self._dnd)
        self.live_tab.enable_drag_and_drop(self._dnd)

    def _on_drop(self, event, target, section=None):
        """Files dropped on a box replace what it holds; dropped elsewhere, each goes to an empty box that takes
        it, or else replaces the file in the box it belongs in."""
        from rstools.dropping import Slot, route_drop
        if self.running:                              # the task and its files stay as they are until it ends
            self.bell()
            self._set_status("Files can be dropped once the run has finished.", "Warn.TLabel")
            return event.action
        paths = [os.path.normpath(p) for p in self.tk.splitlist(event.data)]
        berth_types = (".xml", ".xlsx", ".xlsm", ".vpt", ".cif", ".mca", ".txt")    # XML, chart, other operators
        if section == "berth" or (section is None and self.mode.get() in BERTH_MODES
                                  and all(p.lower().endswith(berth_types) for p in paths)):
            self._drop_berthing([p for p in paths if os.path.isfile(p)], target)
            return event.action
        vpts = [p for p in paths if os.path.isfile(p) and (p.lower().endswith(".vpt") or (
            self.mode.get() == "station" and p.lower().endswith((".pdf", ".docx"))))]
        if vpts:                                      # VPTs (and F3 prints): other operators' trains for the book
            self._set_mode("station")
            have = [e.strip() for e in self.book_vars["merge"].get().split(";") if e.strip()]
            self.book_vars["merge"].set("; ".join(have + [p for p in vpts if p not in have]))
            return event.action
        folders = [p for p in paths if os.path.isdir(p)]
        xmls = [p for p in paths if os.path.isfile(p) and p.lower().endswith(".xml")]
        files = [p for p in paths if os.path.isfile(p) and os.path.splitext(p)[1].lower() in SUPPORTED_EXT]
        if section == "util" or target is self.util or (section is None and xmls and not files and not folders):
            if xmls:                                  # an Attune XML: the station working book
                self._set_mode("station")
                self.util.set(xmls[0])
            elif files:                               # a CWN (or a comparison CWN): its day variants in order
                self._set_mode("reorder")
                self.util.set(files[0])
            else:
                messagebox.showwarning(APP_NAME, "Drop a CWN (.xlsx, .xlsm, .xls, .xlsb, .xltx, .xltm) or an "
                                       "Attune XML (.xml).", parent=self)
            return event.action
        if folders:                                   # folders: compare two folders of CWNs
            self._set_mode("batch")
            slots = [Slot(self.orig, os.path.isdir), Slot(self.upd, os.path.isdir, prefer=lambda p: True)]
            route_drop(folders, slots, next((s for s in slots if s.var is target), None))
            return event.action
        if not files:
            messagebox.showwarning(APP_NAME, "Drop Excel CWN files (.xlsx, .xlsm, .xls, .xlsb, .xltx, .xltm)"
                                   + (" or an Attune XML (.xml)." if section is None else "."), parent=self)
            return event.action
        if section is None and target is None and self.mode.get() == "reorder" and len(files) == 1:
            self.util.set(files[0])                   # dropped anywhere while putting variants in order
            return event.action
        if self.mode.get() not in ("compare", "cumulative"):
            self._set_mode(self._last_compare if self._last_compare != "batch" else "compare")
        if len(files) >= 2 and target is None:
            first, second = self._order_dropped(files[:2])
            self.orig.set(first)
            self.upd.set(second)
            if len(files) > 2:
                self._set_status(f"{plural(len(files) - 2, 'more file', 'more files')} dropped than there are boxes "
                                 "- left out.",
                                 "Warn.TLabel")
        else:
            cumulative = self.mode.get() == "cumulative"
            ok = (lambda p: os.path.splitext(p)[1].lower() in SUPPORTED_EXT)
            slots = [Slot(self.orig, ok, prefer=lambda p: cumulative and is_comparison_output(p, quiet=True)),
                     Slot(self.upd, ok, prefer=lambda p: not (cumulative and is_comparison_output(p, quiet=True)))]
            route_drop(files[:1] if target is None else files, slots,
                       next((s for s in slots if s.var is target), None))
        if self.mode.get() == "cumulative":
            self._read_prev_info()
        return event.action

    def _set_mode(self, mode: str):
        if self.mode.get() != mode:
            self.mode.set(mode)
            self._mode_changed()

    def _order_dropped(self, files):
        """Two files dropped together: the previous comparison (cumulative mode) or the
        older file (compare mode) becomes the first file."""
        if self.mode.get() == "cumulative":
            gen = [f for f in files if is_comparison_output(f, quiet=True)]
            if len(gen) == 1:
                return gen[0], next(f for f in files if f != gen[0])
        from rstools.dropping import _mtime
        return tuple(sorted(files, key=_mtime))          # a file gone since the drop sorts first, not a crash

    def _browse(self, var, first):
        init = os.path.dirname(var.get()) if var.get() else (os.path.dirname(self.opts.updated) or None)
        if self.mode.get() == "batch":
            p = filedialog.askdirectory(title="Choose the folder of original CWNs" if first else
                                        "Choose the folder of updated CWNs", initialdir=var.get() or init, parent=self)
            if p:
                var.set(os.path.normpath(p))
            return
        if self.mode.get() == "station":
            p = filedialog.askopenfilename(title="Choose the Attune XML", initialdir=init,
                                           filetypes=[("Attune diagram XML", "*.xml"), ("All files", "*.*")],
                                           parent=self)
            if p:
                var.set(os.path.normpath(p))
            return
        title = ("Choose an earlier comparison CWN made by this app" if first and self.mode.get() == "cumulative"
                 else "Choose the multi-day CWN" if self.mode.get() == "reorder"
                 else "Choose the original CWN" if first else "Choose the updated CWN")
        p = filedialog.askopenfilename(title=title, filetypes=FILE_TYPES, initialdir=init, parent=self)
        if p:
            var.set(os.path.normpath(p))
            if first and self.mode.get() == "cumulative":
                self._read_prev_info()

    def _browse_dir(self):
        from rstools.fsutil import output_folder
        p = filedialog.askdirectory(parent=self, title="Choose the output folder",
                                    initialdir=output_folder(self.out_dir.get()))
        if p:
            self.out_dir.set(os.path.normpath(p))

    def _swap(self):
        a, b = self.orig.get(), self.upd.get()
        self.orig.set(b)
        self.upd.set(a)

    def run(self):
        """Run the Stock Tools tab (the same call as the other tabs' run)."""
        self._run()

    # ------------------------------------------------------------ day variants in order (one CWN)
    def stop_run(self, _event=None):
        """Stop the running task at its next step (Stop button or Esc)."""
        if getattr(self, "running", False) and not self.q.stopping:
            self.q.stop()
            self.stop_btn.state(["disabled"])
            self.status.configure(text="Stopping...")
        return "break"

    def _start(self):
        """Common start of a run: buttons, log and progress reset."""
        self.running = True
        self._run_task = self._task_name()          # named in its notices, even if the task is changed meanwhile
        self.result = None
        for b in (self.open_cwn, self.open_rep, self.open_dir):
            b.state(["disabled"])
        self.run_btn.state(["disabled"])
        self.set_busy(True)
        self.log.configure(state="normal")
        self.log.delete("1.0", "end")
        self.log.configure(state="disabled")
        self.progress.begin()

    def _run_station_book(self, o: Options):
        if not o.original.lower().endswith(".xml") or not os.path.isfile(o.original):
            messagebox.showwarning(APP_NAME, "Choose the Attune XML (.xml).", parent=self)
            return
        from rstools.stationbook import parse_station_list
        entries = parse_station_list(o.book_list)
        if o.book_station and (o.book_station, o.book_platforms) not in entries and entries:
            entries.append((o.book_station, o.book_platforms))      # chosen but not yet added to the list
        if not entries and not o.book_station:
            messagebox.showwarning(APP_NAME, "Choose the station (or add several to the list).", parent=self)
            return
        if not o.book_days:
            messagebox.showwarning(APP_NAME, "Tick at least one sheet (SX, SO or Su).", parent=self)
            return
        if o.output_dir and not os.path.isdir(o.output_dir):
            messagebox.showwarning(APP_NAME, f"The output folder does not exist:\n{o.output_dir}", parent=self)
            return
        merge = [p.strip().strip('"') for p in o.book_merge.split(";") if p.strip()]
        others = self.book_other_operators() if merge else None
        self.add_recent("util", o.original)
        saved = dataclasses.replace(o, output_name="", days=[])
        saved.save()
        self.opts = saved
        self._start()
        self.status.configure(text="Making the station working book...")

        def work():
            from rstools.stationbook import StationBookError, make_book, make_books
            try:
                if len(entries) > 1:
                    results = make_books(o.original, entries, o.output_dir, "", o.book_timetable,
                                         o.book_services, o.book_days, log=lambda m: self.q.put(("log", m)),
                                         progress=lambda f, m: self.q.put(("prog", f, m)), merge_xml=merge,
                                         book_operator=o.book_group, other_operators=others)
                    self.q.put(("books_done", results))
                    return
                if entries:
                    o.book_station, o.book_platforms = entries[0]
                path, warnings, summary = make_book(
                    o.original, o.book_station, o.output_dir, o.output_name, "", o.book_timetable,
                    o.book_services, o.book_label, o.book_platforms, o.book_days,
                    log=lambda m: self.q.put(("log", m)), progress=lambda f, m: self.q.put(("prog", f, m)),
                    merge_xml=merge, book_operator=o.book_group, other_operators=others)
                self.q.put(("book_done", path, warnings, summary))
            except StationBookError as exc:
                self.q.put(("error", str(exc)))
            except Exception as exc:
                self.q.put(("error", errorlog.describe(exc)))
        self.pump.start(work)
        self.pump.kick()

    def _run_reorder(self, o: Options):
        if not o.original:
            messagebox.showwarning(APP_NAME, "Choose the CWN first.", parent=self)
            return
        if not os.path.isfile(o.original):
            messagebox.showwarning(APP_NAME, f"This file could not be found:\n{o.original}", parent=self)
            return
        if o.output_dir and not os.path.isdir(o.output_dir):
            messagebox.showwarning(APP_NAME, f"The output folder does not exist:\n{o.output_dir}", parent=self)
            return
        self.add_recent("util", o.original)
        saved = dataclasses.replace(o, output_name="", days=[])
        saved.save()
        self.opts = saved
        self._start()
        self.status.configure(text="Putting day variants in order...")

        def work():
            from .reorder import MergeRules, ReorderError, reorder_cwn
            try:
                res = reorder_cwn(o.original, o.output_dir, o.output_name, o.variant_order == "time",
                                  log=lambda m: self.q.put(("log", m)), merge=o.merge_variants,
                                  rules=MergeRules(o.merge_diagrams, o.merge_berths,
                                                   o.merge_berths and o.merge_berth_diagrams),
                                  progress=lambda f, m: self.q.put(("prog", f, m)))
                self.q.put(("reorder_done", res))
            except (ReorderError, LoadError) as exc:
                self.q.put(("error", str(exc)))
            except Exception as exc:
                self.q.put(("error", errorlog.describe(exc)))
        self.pump.start(work)
        self.pump.kick()

    # ------------------------------------------------------------ batch (two folders)
    def _show_pairs(self):
        """The pairs the two folders give, listed under them. The folders are read by a helper thread (a network
        folder can be slow), and only the latest answer is shown."""
        if self.mode.get() != "batch":
            return
        self._pairs_token = getattr(self, "_pairs_token", 0) + 1
        token = self._pairs_token
        a, b = self.orig.get().strip().strip('"'), self.upd.get().strip().strip('"')

        def work():
            from .batch import pair_files
            try:
                found = pair_files(a, b) if os.path.isdir(a) and os.path.isdir(b) else None
            except OSError:
                found = None
            self.q.put(("pairs", token, found))
        self.pump.start(work)
        self.pump.kick()

    def _pairs_found(self, token, found):
        if token != getattr(self, "_pairs_token", 0) or self.mode.get() != "batch":
            return
        if found is None:
            self.prev_info.configure(text="Choose the two folders. Each updated CWN is paired with the original "
                                          "of the same (or most similar) name.")
            return
        pairs, left, right = found
        text = f"{plural(len(pairs), 'pair')} found"
        if pairs:
            text += ": " + "; ".join(f"{os.path.basename(o)} > {os.path.basename(u)}" for o, u in pairs[:4])
            text += " ..." if len(pairs) > 4 else ""
        if left or right:
            text += f". Not paired: {plural(len(left), 'original')}, {len(right)} updated."
        self.prev_info.configure(text=text)

    def _run_batch(self, o: Options):
        from .batch import pair_files
        if not (os.path.isdir(o.original) and os.path.isdir(o.updated)):
            messagebox.showwarning(APP_NAME, "Choose the folder of original CWNs and the folder of "
                                              "updated CWNs.", parent=self)
            return
        if os.path.normcase(os.path.abspath(o.original)) == os.path.normcase(os.path.abspath(o.updated)):
            messagebox.showwarning(APP_NAME, "The same folder is chosen for the originals and the updated CWNs. "
                                             "Choose two different folders.", parent=self)
            return
        if o.output_dir and not os.path.isdir(o.output_dir):
            messagebox.showwarning(APP_NAME, f"The output folder does not exist:\n{o.output_dir}", parent=self)
            return
        self.configure(cursor="watch")          # the folders are listed on a helper thread (a network folder is slow)

        def work():
            try:
                self.q.put(("batch_pairs", o, pair_files(o.original, o.updated), ""))
            except OSError as exc:
                from rstools import errorlog
                self.q.put(("batch_pairs", o, None, errorlog.file_problem(exc)))
        self.pump.start(work)

    def _batch_paired(self, o: Options, found, error: str):
        """The two folders are paired (_run_batch): confirm, then compare."""
        from .batch import workers_for
        self.configure(cursor="")
        if found is None:
            messagebox.showwarning(APP_NAME, error, parent=self)
            return
        if self.running:
            return
        pairs, left, right = found
        if not pairs:
            messagebox.showwarning(APP_NAME, "No CWNs could be paired between the two folders. Pairs need the "
                                              "same or a very similar file name.", parent=self)
            return
        lines = [f"{os.path.basename(a)}  >  {os.path.basename(b)}" for a, b in pairs[:20]]
        more = f"\n... and {len(pairs) - 20} more" if len(pairs) > 20 else ""
        skipped = (f"\n\nNot paired (left out): {', '.join(os.path.basename(x) for x in (left + right)[:8])}"
                   + (" ..." if len(left) + len(right) > 8 else "")) if left or right else ""
        if not messagebox.askyesno(APP_NAME, f"Compare these {plural(len(pairs), 'pair')}?\n\n"
                                   + "\n".join(lines) + more
                                   + skipped + f"\n\n{workers_for(pairs)} will be compared at a time.", parent=self):
            return
        saved = dataclasses.replace(o, output_name="", days=[])
        saved.save()
        self.opts = saved
        self._start()
        self._append_log(f"Comparing {plural(len(pairs), 'pair')}, {workers_for(pairs)} at a time")

        def one_done(n, total, a, b, res, err):
            self.q.put(("batch_one", n, total, a, b, res, err))
            if self.q.stopping and n < total:   # Stop: the pairs already compared are kept, the rest not started
                self.q.put(("batch_stopped", n, total))
                from rstools.cancel import Cancelled
                raise Cancelled()

        def work():
            from .batch import run_batch
            try:
                results = run_batch(pairs, o, one_done)
                self.q.put(("batch_done", results))
            except Exception as exc:
                self.q.put(("error", errorlog.describe(exc)))
        self.pump.start(work)
        self.pump.kick()

    # ------------------------------------------------------------ saved comparisons (this tab)
    def get_state(self) -> dict:
        o = self._collect()
        state = {k: v for k, v in dataclasses.asdict(o).items() if k not in APP_WIDE and k != "open_when_done"}
        state["days"] = self.chosen_days()
        return state

    def set_state(self, s: dict):
        defaults = Options()
        o = Options()
        for k, v in s.items():
            if k not in APP_WIDE and hasattr(o, k) and isinstance(v, type(getattr(defaults, k))):
                setattr(o, k, v)
        keep = self.opts
        self.opts = dataclasses.replace(o, **{k: getattr(keep, k) for k in APP_WIDE})
        self._load_into_widgets()
        if o.mode in ("reorder", "station"):
            self.util.set(o.original)
        else:
            self.orig.set(o.original)
            self.upd.set(o.updated)
        self.out_name.set(o.output_name)
        self._pending_days = set(o.days) if o.days else None
        self.opts = keep

    @staticmethod
    def files_in_state(s: dict) -> list:
        if s.get("mode") in BERTH_MODES:
            files = (s.get("berth_files") or {}).get(s["mode"]) or []
            return [p.strip() for f in files if isinstance(f, str) for p in f.split(";") if p.strip()]
        if s.get("mode") in ("reorder", "station"):
            return [s["original"]] if s.get("original") else []
        return [p for p in (s.get("original", ""), s.get("updated", "")) if p]

    # ------------------------------------------------------------ days of the week
    def _schedule_days(self):
        if self._days_after:
            self.after_cancel(self._days_after)
        self._days_after = self.after(500, self._read_days)

    def _read_days(self):
        """Find which days the chosen CWNs cover (in a helper process, so the window stays responsive)."""
        self._days_after = None
        paths = [v.get().strip().strip('"') for v in (self.orig, self.upd)]
        paths = [p for p in paths if p and os.path.isfile(p)]
        self._days_token += 1
        token = self._days_token
        if self.mode.get() == "batch":
            self._show_days(set(), "Every day is checked when comparing folders of CWNs.")
            return
        if self.mode.get() in ("reorder", "station"):
            return
        if not paths:
            self._show_days(set(), "Choose the CWNs to pick which days to check (all days by default).")
            return
        self._show_days(set(), "Reading which days the CWNs cover...")

        def work():
            from .days import read_days_cached
            try:
                found = read_days_cached(paths, self.cwn_days)
            except Exception:
                found = {p: None for p in paths}
            self.q.put(("days", token, found))
        self.pump.start(work)
        self.pump.kick()

    def _days_read(self, token, found):
        if token != self._days_token:
            return
        days, assumed, unread = set(), False, []
        for path, hit in found.items():
            if hit is None:
                unread.append(os.path.basename(path))
                continue
            self.cwn_days[path] = hit
            days |= set(hit[1])
            assumed = assumed or hit[2]
        if not days:
            self._show_days(set(), "The CWNs' days could not be read - every day will be checked."
                            if unread else "Choose the CWNs to pick which days to check.")
            return
        from .days import label
        note = f"The CWNs cover {label(days)}"
        note += (" (from the day codes)." if assumed else ".")
        note += " Untick days to check and output only the trains running on the ticked days."
        if unread:
            note += f" Not read: {', '.join(unread)}."
        self._show_days(days, note)

    def _show_days(self, days: set, note: str):
        self.available_days = set(days)
        pending = self._pending_days if days else None
        for i, (cb, var) in enumerate(zip(self.day_cbs, self.day_vars)):
            cb.state(["!disabled"] if i in days else ["disabled"])
            var.set((i in pending) if pending else (i in days or not days))
        for b in self.day_btns:
            b.state(["!disabled"] if days else ["disabled"])
        self.day_note.configure(text=note)
        if not days:                                # the days could not be read: a loaded setting is not run later
            self._run_when_days_known = False
        if days:
            self._pending_days = None
            if self._run_when_days_known:
                self._run_when_days_known = False
                self.after(100, self._run)

    def _pick_days(self, test):
        for i, var in enumerate(self.day_vars):
            var.set(i in self.available_days and test(i))

    def chosen_days(self) -> list:
        """Ticked days, or [] when every available day is ticked (no filter)."""
        if not self.available_days:
            return []
        ticked = {i for i, v in enumerate(self.day_vars) if v.get()} & self.available_days
        return [] if ticked == self.available_days else sorted(ticked)

    def _read_prev_info(self):
        path = self.orig.get().strip().strip('"')
        if not path or not os.path.exists(path):
            self.prev_info.configure(text="Choose a comparison CWN made earlier by this app.")
            return
        self.prev_info_token += 1
        token = self.prev_info_token
        self.prev_info.configure(text="Reading previous comparison...")

        def work():
            try:
                meta = read_meta_file(path)
                if not meta:
                    msg = ("This file was not made by this app's Stock Tools tab - choose a previous "
                           "comparison output.")
                    cols = []
                else:
                    rs = meta.get("rounds", [])
                    cols = [r["colour"] for r in rs]
                    msg = "Previous rounds: " + "; ".join(
                        f"Round {r['round']} ({self._colour_name(r['colour'])}, {r.get('updated', '')})" for r in rs)
                self.q.put(("previnfo", token, msg, cols))
            except Exception as exc:
                self.q.put(("previnfo", token, f"This file could not be read: {exc}", []))
        self.pump.start(work)
        self.pump.kick()

    @staticmethod
    def _colour_name(c):
        c = c.upper()[-6:]
        return next((n for n, v in PRESET_COLOURS.items() if v == c), "#" + c)

    def _finish(self, how: str = "done"):
        """Common end of a run: buttons back, the progress bar and status line show how it ended."""
        self.running = False
        self.set_busy(False)
        self.run_btn.state(["!disabled"])
        self.progress.finish(how == "done")
        self.status.configure(text={"done": self.progress.took(), "stopped": STOPPED, "failed": FAILED}[how])

    def _task_name(self) -> str:
        """The chosen task as a short name for messages, e.g. 'Berthing chart'."""
        return {"compare": "CWN comparison", "batch": "Batch comparison", "cumulative": "New round",
                "reorder": "Putting variants in order", "station": "Station working book",
                "berth_make": "Berthing chart", "berth_blank": "Blank berthing chart",
                "berth_round": "Berthing chart round",
                "berth_compare": "Berthing chart comparison",
                "work_berth": "Berthing arrangements",
                "add_others": "Adding other operators' trains"}.get(self.mode.get(), "Stock Tools")

    def _append_log(self, msg, tag=None):
        if tag is None:
            head = msg.lstrip()
            tag = "warn" if head.startswith("WARNING") else "error" if head.startswith("ERROR") else None
        self.log.configure(state="normal")
        self.log.insert("end", msg + "\n", tag or ())
        self.log.see("end")
        self.log.configure(state="disabled")

    # ---------------------------------------------------------------- run
    def _run(self):
        if self.running:
            return
        o = self._collect()
        if o.mode == "batch":
            return self._run_batch(o)
        if o.mode == "reorder":
            return self._run_reorder(o)
        if o.mode == "station":
            return self._run_station_book(o)
        if o.mode in BERTH_MODES:
            return self._run_berthing(o)
        if not o.original or not o.updated:
            messagebox.showwarning(APP_NAME, ("Choose the earlier comparison CWN and the updated CWN."
                                             if o.mode == "cumulative" else "Choose the original and the updated "
                                             "CWN."), parent=self)
            return
        for p in (o.original, o.updated):
            if not os.path.exists(p):
                messagebox.showwarning(APP_NAME, f"This file could not be found:\n{p}", parent=self)
                return
        if o.output_dir and not os.path.isdir(o.output_dir):
            messagebox.showwarning(APP_NAME, f"The output folder does not exist:\n{o.output_dir}", parent=self)
            return
        if self.available_days and not any(v.get() for i, v in enumerate(self.day_vars) if i in self.available_days):
            messagebox.showwarning(APP_NAME, "Tick at least one day to check.", parent=self)
            return
        if not any(o.cat(k, "cwn") or o.cat(k, "report") for k, *_ in CATEGORIES):
            messagebox.showwarning(APP_NAME, "Every change type is switched off. Tick some under 3. Changes to "
                                             "include.", parent=self)
            return
        self.add_recent("cwn", o.original, o.updated)
        saved = dataclasses.replace(o, output_name="", days=[])      # days are chosen afresh each time
        saved.save()
        self.opts = saved
        self._start()

        def work():
            from .engine import RunError, run         # loaded on first use: the window opens faster
            try:
                res = run(o, progress=lambda f, m: self.q.put(("prog", f, m)),
                          log=lambda m: self.q.put(("log", m)))
                self.q.put(("done", res))
            except (RunError, LoadError) as exc:
                self.q.put(("error", str(exc)))
            except Exception as exc:
                self.q.put(("error", errorlog.describe(exc)))
        self.pump.start(work)
        self.pump.kick()


    def _poll(self):
        try:
            while True:
                item = self.q.get_nowait()
                kind = item[0]
                if kind == "prog":
                    self.progress.set(item[1], item[2])
                elif kind == "log":
                    self._append_log(item[1])
                elif kind == "days":
                    self._days_read(item[1], item[2])
                elif kind == "previnfo":
                    if item[1] == self.prev_info_token:
                        self.prev_info.configure(text=item[2])
                        used = {c.upper()[-6:] for c in item[3]}
                        if used and self.colour.value in used:
                            for v in PRESET_COLOURS.values():
                                if v not in used:
                                    self.colour.set(v)
                                    break
                elif kind == "update":
                    self._pending_release = item[1]
                    self.update_note.configure(text=f"Update available: v{item[1].version} - click to install")
                elif kind == "done":
                    self._finish()
                    self.result = item[1]
                    self.open_cwn.state(["!disabled"])
                    self.open_dir.state(["!disabled"])
                    if self.result.get("report"):
                        self.open_rep.state(["!disabled"])
                    r = self.result
                    self.notify_done(f"{self._run_task} finished", f"{plural(r['changes'], 'change')} found.")
                    self.open_outputs([r["cwn"]])
                    from rstools.fsutil import excel_warning
                    warn = excel_warning([r["cwn"], r.get("report")])
                    if warn:
                        self._append_log("WARNING: " + warn)
                    (messagebox.showwarning if warn else messagebox.showinfo)(
                        APP_NAME, f"Comparison complete.\n\n{plural(r['changes'], 'change')} found"
                        + (f", {plural(r['carried'], 'earlier change', 'earlier changes')} carried forward"
                           if r.get('carried') else "")
                        + f".\n\nCWN: {r['cwn']}" + (f"\nReport: {r['report']}" if r.get("report") else "")
                        + (f"\n\n{warn}" if warn else ""), parent=self)
                elif kind == "bookxml":
                    self._book_xml_read(*item[1:])
                elif kind == "pairs":
                    self._pairs_found(*item[1:])
                elif kind == "batch_pairs":
                    self._batch_paired(*item[1:])
                elif kind == "berth_layout":
                    self._layout_read(*item[1:])
                elif kind == "bookops":
                    self._book_ops_listed(*item[1:])
                elif kind == "book_done":
                    self._finish()
                    _k, path, warnings, summary = item
                    self.result = {"cwn": path}
                    self.open_cwn.state(["!disabled"])
                    self.open_dir.state(["!disabled"])
                    for w in warnings:
                        self._append_log("WARNING: " + w)
                    self._append_log(summary)
                    self.notify_done(f"{self._run_task} finished", summary)
                    self.open_outputs([path])
                    (messagebox.showwarning if warnings else messagebox.showinfo)(
                        APP_NAME, f"{summary}\n\nSaved: {path}" + "".join(f"\n\n{w}" for w in warnings[:4]),
                        parent=self)
                elif kind == "berth_done":
                    self._finish()
                    res = item[1]
                    self.result = {"cwn": res.chart, "report": res.report}
                    self.open_cwn.state(["!disabled"])
                    self.open_dir.state(["!disabled"])
                    if res.report:
                        self.open_rep.state(["!disabled"])
                    for w in res.warnings:
                        self._append_log("WARNING: " + w)
                    self._append_log(res.summary)
                    self.notify_done(f"{self._run_task} finished", res.summary)
                    self.open_outputs([res.chart])
                    from rstools.fsutil import excel_warning
                    warn = excel_warning([res.chart, res.report])
                    notes = list(res.warnings) + ([warn] if warn else [])
                    (messagebox.showwarning if notes else messagebox.showinfo)(
                        APP_NAME, f"{res.summary}\n\nSaved: {res.chart}" + (f"\nReport: {res.report}" if res.report
                                                                            else "")
                        + "".join(f"\n\n{w}" for w in notes[:4])
                        + ("\n\n(More in the run log and on the chart's Notes sheet.)" if len(notes) > 4 else ""),
                        parent=self)
                elif kind == "books_done":
                    self._finish()
                    results = item[1]
                    made = [r for r in results if r[1]]
                    failed = [r for r in results if r[4]]
                    if made:
                        self.result = {"cwn": made[0][1]}
                        self.open_cwn.state(["!disabled"])
                        self.open_dir.state(["!disabled"])
                    for station, _p, warns, summary, err in results:
                        self._append_log(f"{station}: {summary or 'ERROR ' + err}")
                        for w in warns:
                            self._append_log(f"  WARNING: {w}")
                    text = f"{plural(len(made), 'station working book')} made."
                    self.notify_done(f"{self._run_task} finished", text)
                    self.open_outputs([r[1] for r in made])
                    (messagebox.showwarning if failed else messagebox.showinfo)(
                        APP_NAME, text + (f"\n\nSaved in: {os.path.dirname(made[0][1])}" if made else "")
                        + "".join(f"\n\n{st}: {err}" for st, _p, _w, _s, err in failed[:6]), parent=self)
                elif kind == "reorder_done":
                    self._finish()
                    n, tabs, path = item[1]["trains"], item[1]["tabs"], item[1]["path"]
                    merged = item[1].get("merged", 0)
                    text = (f"{plural(n, 'train')} on {plural(tabs, 'tab')} had their day variants put in order"
                            + (f"; {plural(merged, 'variant')} {'was' if merged == 1 else 'were'} merged into "
                               "another that differs only in its days."
                               if merged else ".") if n else
                            "Every train's day variants are already in order, so no copy was saved.")
                    self.notify_done(f"{self._run_task} finished", text)
                    notes = list(item[1]["warnings"])
                    if path:
                        self.result = {"cwn": path}
                        self.open_cwn.state(["!disabled"])
                        self.open_dir.state(["!disabled"])
                        self._append_log(text)
                        self.open_outputs([path])
                        from rstools.fsutil import excel_warning
                        warn = excel_warning([path])
                        notes += [warn] if warn else []
                        text += f"\n\nSaved: {path}"
                    (messagebox.showwarning if notes else messagebox.showinfo)(
                        APP_NAME, text + "".join(f"\n\n{w}" for w in notes[:5]), parent=self)
                elif kind == "batch_one":
                    _k, n, total, a, b, res, err = item
                    self.progress.set(n / total)
                    self.status.configure(text=f"Compared {n} of {total}")
                    if res:
                        self._append_log(f"{os.path.basename(b)}: {plural(res['changes'], 'change')} -> {res['cwn']}")
                    else:
                        self._append_log(f"ERROR {os.path.basename(b)}: {err}")
                elif kind == "batch_stopped":
                    self._finish("stopped")
                    self.status.configure(text=f"Stopped after {item[1]} of {item[2]}")
                    self._append_log(f"Stopped: {plural(item[1], 'pair')} of {item[2]} compared and saved (listed "
                                     "above); the others were not compared.")
                elif kind == "batch_done":
                    self._finish()
                    results = [r for r in item[1] if r]
                    failed = len(item[1]) - len(results)
                    self.result = {"cwn": results[0]["cwn"]} if results else None
                    if results:
                        self.open_dir.state(["!disabled"])
                    from rstools.fsutil import excel_warning
                    warn = excel_warning([r["cwn"] for r in results])
                    summary = (f"{plural(len(results), 'comparison')} made, "
                               f"{plural(sum(r['changes'] for r in results), 'change')} in all."
                               + (f" {failed} could not be compared - see the log." if failed else "")
                               + (f"\n\n{warn}" if warn else ""))
                    self._append_log(summary)
                    self.notify_done(f"{self._run_task} finished", summary, not failed)
                    if results:
                        self.open_outputs([os.path.dirname(results[0]["cwn"])])
                    (messagebox.showwarning if failed or warn else messagebox.showinfo)(APP_NAME, summary, parent=self)
                elif kind == "stopped":
                    self._finish("stopped")
                    self._append_log("Stopped - nothing was saved.")
                elif kind == "error":
                    self._finish("failed")
                    self._append_log("ERROR: " + item[1])
                    self.notify_done(f"{self._run_task} failed", (item[1].splitlines() or ["Failed"])[0], False)
                    messagebox.showerror(APP_NAME, item[1][:1500], parent=self)
        except queue.Empty:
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
    except (updater.UpdateError, OSError) as exc:
        errorlog.write(f"Update not installed: {exc}")
        messagebox.showerror(APP_NAME, f"The update could not be installed:\n\n{exc}\n\n"
                             f"Open {APP_NAME} again to carry on with the current version.")
