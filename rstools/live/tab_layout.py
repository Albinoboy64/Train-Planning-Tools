"""The Live View tab's layout: its rows of boxes and options, the list and details panes, text size and zoom, the side-
by-side or stacked panes and colours (a mixin of `gui_tab.LiveTab`)."""
from __future__ import annotations

import tkinter as tk
from typing import Any, cast
from tkinter import ttk

from rstools import icons, theme
from rstools.widgets import Progress, TaskBox, Tooltip, autohide, day_buttons, table_colours, table_look

from .tab_base import LiveBase
from .model import ADDED, CHANGED, ISSUE, REMOVED
from .specs import (EMPTY_HINT, EMPTY_HINT_OUT, FILES, FILTERS, LAYOUTS, READY, TICK, ZOOM_MAX, ZOOM_MIN,
                    _orient, _pick)


class _Twin:
    """The status line said in two places: the tab's own and the pop-out window's strip (configure / cget)."""

    def __init__(self, main, other):
        self.main, self.other = main, other

    def configure(self, **kw):
        self.main.configure(**kw)
        self.other.configure(**{k: v for k, v in kw.items() if k == "text"})

    config = configure

    def cget(self, key):
        return self.main.cget(key)

    def __getattr__(self, name):                  # everything else (grid_info, master...) is the tab's own label
        return getattr(self.main, name)



class LayoutMixin(LiveBase):
    # ------------------------------------------------------------------ UI
    def _build(self):
        from .adapters import MODE_GROUPS
        self.columnconfigure(0, weight=1)
        self.rowconfigure(3, weight=1)

        top = theme.Frame(self)
        top.grid(row=2, column=0, sticky="ew")
        top.columnconfigure(1, weight=1)
        ttk.Label(top, text="Task:", font="AppBold").grid(row=0, column=0, sticky="w")
        self.mode_box = TaskBox(top, MODE_GROUPS, width=52)
        from rstools.help_text import LIVE_TASK_TIPS
        self.mode_box.tips = LIVE_TASK_TIPS                         # type: ignore[attr-defined]
        self.mode_names = {m: lab for m, lab in self.mode_box.tasks}
        last = getattr(self.app.opts, "live_mode", "") or "cwn"
        self.mode_box.show(last if last in FILES else "cwn")        # the task used last time
        self.mode_box.grid(row=0, column=1, sticky="w", padx=4, pady=2)
        self.mode_box.bind("<<ComboboxSelected>>", lambda _e: self._task_picked())
        self.files_frame = theme.Frame(top)
        self.files_frame.grid(row=1, column=0, columnspan=2, sticky="ew")
        self.files_frame.columnconfigure(1, weight=1)
        self.vars, self.rows = {}, {}
        self.clear_btns = {}
        for key in ("a", "b", "xa", "ta", "xb", "tb"):
            var = self.vars[key] = tk.StringVar()
            lab = ttk.Label(self.files_frame, text="")
            box = self.app.file_box(self.files_frame, var, f"live_{key}",       # this task's file types only
                                    exts=lambda k=key: next((sp[2] for sp in FILES[self.mode()] if sp[0] == k), ()))
            btn = ttk.Button(self.files_frame, text="Browse...", command=lambda k=key: self._browse(k))  # type: ignore[misc]
            self.rows[key] = (lab, box, btn)
            self.clear_btns[key] = ttk.Button(self.files_frame, text="Clear", width=6,
                                              command=lambda v=var: v.set(""))  # type: ignore[misc]
        for var in self.vars.values():               # new files: days and watched files start afresh
            var.trace_add("write", lambda *_a: self._files_changed())
        self.days_frame = theme.Frame(top)
        self.days_frame.grid(row=2, column=0, columnspan=2, sticky="w", pady=(2, 0))
        ttk.Label(self.days_frame, text="Days:").grid(row=0, column=0, padx=(0, 6))
        from cwn_compare.days import DAY_LABELS
        self.day_vars = [tk.BooleanVar(value=True) for _d in DAY_LABELS]
        self.day_cbs = []
        for i, day_label in enumerate(DAY_LABELS):
            cb = ttk.Checkbutton(self.days_frame, text=day_label, variable=self.day_vars[i], state="disabled",
                                 command=self._days_changed)
            cb.grid(row=0, column=i + 1, padx=(0, 4))
            self.day_cbs.append(cb)
        self.day_btns = day_buttons(self.days_frame, self._pick_days, row=0, column=len(DAY_LABELS) + 1,
                                    padx=(6, 0))
        for b in self.day_btns:                      # greyed with the day ticks until a comparison names the days
            b.state(["disabled"])
        self.days_note = ttk.Label(self.days_frame, text="Days can be picked after Compare.", style="Small.TLabel")
        self.days_note.grid(row=0, column=len(DAY_LABELS) + 2, padx=(6, 0))
        ctl = theme.Frame(top)
        ctl.grid(row=3, column=0, columnspan=2, sticky="ew", pady=(6, 4))
        ctl.columnconfigure(2, weight=1)
        # the same run row as the other tabs: Run | (option) | progress, stretching | Stop; the status below
        self.run_btn = ttk.Button(ctl, text="Compare", style="Run.TButton", command=self.run)
        self.run_btn.grid(row=0, column=0)
        self.auto_var = tk.BooleanVar(value=True)
        self.auto_var.trace_add("write", lambda *_a: self._keep_watching())
        ttk.Checkbutton(ctl, text="Refresh when a file is saved", variable=self.auto_var).grid(row=0, column=1,
                                                                                            padx=(12, 0))
        self.opts_frame = opts = theme.Frame(top)
        opts.grid(row=4, column=0, columnspan=2, sticky="w", pady=(0, 4))
        self.ignore_var = tk.BooleanVar(value=False)
        self.check_var = tk.BooleanVar(value=True)
        self.ignore_cb = ttk.Checkbutton(opts, text="Leave out trains only in the first file (the original or "
                                                    "reference)", variable=self.ignore_var,
                                         command=self._view_changed)
        self.ignore_cb.grid(row=0, column=0, sticky="w")
        self.check_cb = ttk.Checkbutton(opts, text="Check for differences (untick to pair trains for checking by "
                                                   "eye)", variable=self.check_var, command=self._view_changed)
        self.check_cb.grid(row=0, column=1, sticky="w", padx=(16, 0))
        self.pax_var = tk.BooleanVar(value=bool(getattr(self.app.opts, "live_passenger_only", False)))
        checks = theme.Frame(opts)                     # second row: what is compared (shown by task)
        checks.grid(row=1, column=0, columnspan=2, sticky="w", pady=(2, 0))
        self.pax_cb = ttk.Checkbutton(checks, text="Passenger times only", variable=self.pax_var,
                                      command=self._pax_changed)
        self.pax_cb.grid(row=0, column=0, sticky="w", padx=(0, 16))
        self.hdr_var = tk.BooleanVar(value=bool(getattr(self.app.opts, "live_check_header", True)))
        self.hdr_cb = ttk.Checkbutton(checks, text="Check header differences", variable=self.hdr_var,
                                      command=self._checks_changed)
        self.hdr_cb.grid(row=0, column=1, sticky="w", padx=(0, 16))
        self.tim_var = tk.BooleanVar(value=bool(getattr(self.app.opts, "live_check_timing", True)))
        self.tim_cb = ttk.Checkbutton(checks, text="Check timing differences", variable=self.tim_var,
                                      command=self._checks_changed)
        self.tim_cb.grid(row=0, column=2, sticky="w")
        Tooltip(self.hdr_cb, "Train header details (days run, train ID, UID, class...). Untick to ignore them: "
                             "differences in them are greyed and do not make a train 'changed'.")
        Tooltip(self.tim_cb, "Arrival, departure and passing times. Untick to compare only the header and the "
                             "calling points: time differences are greyed and do not make a train 'changed'.")
        Tooltip(self.pax_cb, "Hide passing times and times shown in one file only (intermediate timing points), "
                             "for comparing timetables where one file does not show them.")
        self.prog = ttk.Progressbar(ctl, mode="determinate", maximum=1.0, length=120)
        self.prog.grid(row=0, column=2, sticky="ew", padx=(12, 0))   # always in place: nothing moves when it runs
        self.stop_btn = ttk.Button(ctl, text="Stop", command=self.stop_run, state="disabled")
        self.stop_btn.grid(row=0, column=3, padx=(8, 0))
        Tooltip(self.stop_btn, "Stop the run (Esc).")
        self.status = ttk.Label(ctl, text=READY, style="Small.TLabel", wraplength=1000, justify="left")
        self.status.grid(row=1, column=0, columnspan=4, sticky="w", pady=(4, 0))
        self.window = None                  # popout.LiveWindow, set by the app: the output in its own window
        self.progress = Progress(self.prog)

        # the output (train list and details) is a frame of its own: it is what pops out into a window
        self.out_holder = tk.Frame(self)
        self.out_holder.grid(row=3, column=0, sticky="nsew")
        tool = self.toolbar = ttk.Frame(self.out_holder, padding=(0, 0, 0, 4))
        tool.pack(fill="x")
        # popped out, the window has its own status, progress and Stop (the tab's are in the main window)
        strip = self.pop_strip = ttk.Frame(self.out_holder, padding=(0, 4, 0, 0))
        strip.columnconfigure(0, weight=1)
        self.pop_status = ttk.Label(strip, text=READY, style="Small.TLabel")
        self.pop_status.grid(row=0, column=0, sticky="w")
        self.pop_prog = ttk.Progressbar(strip, mode="determinate", maximum=1.0, length=120)
        self.pop_prog.grid(row=0, column=1, padx=(8, 0))
        self.pop_stop = ttk.Button(strip, text="Stop", command=self.stop_run, state="disabled")
        self.pop_stop.grid(row=0, column=2, padx=(8, 0))
        Tooltip(self.pop_stop, "Stop the run (Esc).")
        self.status = _Twin(self.status, self.pop_status)        # type: ignore[assignment]
        self.progress.mirrors.append(self.pop_prog)
        self.layout_var = tk.StringVar(value=_pick(getattr(self.app.opts, "live_layout", "side"), LAYOUTS, "side"))
        self.changed_only = tk.BooleanVar(value=bool(getattr(self.app.opts, "live_changed_only", False)))
        self.list_hidden = tk.BooleanVar(value=bool(getattr(self.app.opts, "live_list_hidden", False)))
        self.zoom = max(ZOOM_MIN, min(ZOOM_MAX, int(getattr(self.app.opts, "live_zoom", 0) or 0)))
        self.display_ratio = 1.0              # the window's display scaling against the main window's (pop-out)
        ttk.Label(tool, text="Layout:").grid(row=0, column=0, padx=(0, 4))
        self.layout_box = ttk.Combobox(tool, state="readonly", width=13, values=list(LAYOUTS.values()))
        self.layout_box.set(LAYOUTS[self.layout_var.get()])
        self.layout_box.grid(row=0, column=1)
        self.layout_box.bind("<<ComboboxSelected>>", lambda _e: self._layout_picked())
        ttk.Checkbutton(tool, text="Changed rows only", variable=self.changed_only,
                        command=self._display_changed).grid(row=0, column=2, padx=(10, 0))
        ttk.Checkbutton(tool, text="Hide train list", variable=self.list_hidden,
                        command=self._list_visibility).grid(row=0, column=3, padx=(10, 0))
        self.smaller_btn = ttk.Button(tool, text="A-", width=3, command=lambda: self.set_zoom(self.zoom - 1))
        self.bigger_btn = ttk.Button(tool, text="A+", width=3, command=lambda: self.set_zoom(self.zoom + 1))
        ttk.Label(tool, text="Text:").grid(row=0, column=4, padx=(10, 4))
        self.smaller_btn.grid(row=0, column=5)
        self.bigger_btn.grid(row=0, column=6, padx=(2, 0))
        ttk.Button(tool, text="< Previous", command=lambda: self.step(-1)).grid(row=0, column=7, padx=(12, 0))
        ttk.Button(tool, text="Next >", command=lambda: self.step(1)).grid(row=0, column=8, padx=(2, 0))
        win = theme.Frame(tool)
        win.grid(row=0, column=9, sticky="e", padx=(12, 0))
        tool.columnconfigure(9, weight=1)
        self.pop_btn = ttk.Button(win, text="Pop out", command=self.toggle_window)
        self.pop_btn.grid(row=0, column=0)
        self.full_btn = ttk.Button(win, text="Full screen (F11)", command=lambda: self.window and
                                   self.window.toggle_fullscreen())
        self.full_btn.grid(row=0, column=1, padx=(4, 0))
        self.top_cb = ttk.Checkbutton(win, text="Always on top", command=lambda: self.window and
                                      self.window.set_on_top())
        self.top_cb.grid(row=0, column=2, padx=(4, 0))
        self.route_var = tk.BooleanVar(value=bool(getattr(self.app.opts, "live_route", False)))
        self.route_cb = ttk.Checkbutton(win, text="Train route", variable=self.route_var, command=self._route_toggled)
        self.route_cb.grid(row=0, column=3, padx=(8, 0))
        Tooltip(self.route_cb, "Show the selected train's whole planned journey from the Attune XML below the "
                               "details: every timing point with its times, platform, line and path, the junctions "
                               "it takes, and where the train is by the plan - at a time you pick, or in real time. "
                               "Right-click a train in the list for more.")
        self.map_btn = ttk.Button(win, text="Track map view...", command=self._track_map)
        self.map_btn.grid(row=0, column=4, padx=(8, 0))
        Tooltip(self.map_btn, "The units at a station or siding drawn on a track diagram, through the day or berthed "
                              "overnight with their next day's workings. Drop the track diagram and TPR PDFs and the "
                              "Attune XML on its window, then pick the station.")
        self.full_btn.grid_remove()
        self.top_cb.grid_remove()
        Tooltip(self.pop_btn, "Show only the results (train list and details) in a window of their own "
                              "(Ctrl+Shift+P), to put them on another monitor or full screen. The task, files and "
                              "options stay here: Compare (F5) updates the window.")
        Tooltip(self.layout_box, "Side by side: the train list beside the details (wide screens). Stacked: the list "
                                 "above the details (tall or narrow windows).")
        # the two panes are children of the output frame (not of the paned window), so the paned window can be
        # rebuilt the other way round without losing them
        self.left = left = ttk.Frame(self.out_holder, padding=(0, 0, 6, 0))
        self.right = right = ttk.Frame(self.out_holder, padding=(6, 0, 0, 0))
        self.pane = ttk.Panedwindow(self.out_holder)         # replaced at once by the layout's own
        self._arrange_panes()
        from .routepane import RoutePane
        self.route_pane = RoutePane(self.out_holder, self)     # below the list and details, when ticked

        left.columnconfigure(0, weight=1)
        left.rowconfigure(1, weight=1)
        lf = theme.Frame(left)
        lf.grid(row=0, column=0, columnspan=2, sticky="ew", pady=(0, 4))
        lf.columnconfigure(3, weight=1)
        ttk.Label(lf, text="Show:").grid(row=0, column=0)
        self.filter_box = ttk.Combobox(lf, values=list(FILTERS), state="readonly", width=24)
        self.filter_box.set("Differences only")
        self.filter_box.grid(row=0, column=1, padx=4)
        self.filter_box.bind("<<ComboboxSelected>>", lambda _e: self._fill_list())
        ttk.Label(lf, text="Find:").grid(row=0, column=2, padx=(8, 0))
        self.search = tk.StringVar()
        ent = ttk.Entry(lf, textvariable=self.search)
        ent.grid(row=0, column=3, sticky="ew", padx=4)
        self.find_entry = ent
        self._search_after = None
        self.search.trace_add("write", lambda *_a: self._search_soon())
        # the first (tree) column holds only a block in the item's change colour: plain rows read better than a
        # list that is one block of colour when every item differs (UI audit C4)
        self.listv = ttk.Treeview(left, columns=("ok", "group", "train", "status"), show=("tree", "headings"),
                                  selectmode="browse", height=6)
        self.listv.heading("#0", text="")
        self._marks: dict = {}                       # change state -> its coloured block (made by retheme)
        table_look(self.listv)
        for col, text in (("ok", TICK), ("group", "Section / tab"), ("train", "Train"), ("status", "Status")):
            self.listv.heading(col, text=text)
            self.listv.column(col, anchor="center" if col == "ok" else "w", stretch=col == "status")
        self.listv.bind("<ButtonRelease-1>", self._list_click, add="+")
        self.listv.bind("<space>", lambda _e: self.toggle_confirmed() or "break")
        self.listv.bind("<Button-3>", self._list_menu)
        for key in ("<Shift-F10>", "<App>", "<Menu>"):      # the keyboard's own way to the menu
            try:                                             # (the menu key's name differs: App on Windows)
                self.listv.bind(key, lambda _e: self._list_menu(None) or "break")
            except tk.TclError:
                pass
        self.rescale()
        self.listv.grid(row=1, column=0, sticky="nsew")
        sb = ttk.Scrollbar(left, orient="vertical", command=self.listv.yview)
        sb.grid(row=1, column=1, sticky="ns")
        self.listv.configure(yscrollcommand=sb.set)
        self.listv.bind("<<TreeviewSelect>>", lambda _e: (self._show_selected(), self._confirm_label()))
        nav = theme.Frame(left)
        nav.grid(row=2, column=0, columnspan=2, sticky="ew", pady=(4, 0))
        self.export_btn = ttk.Button(nav, text="Export...", command=self.export, state="disabled")
        self.export_btn.grid(row=0, column=0)                 # Previous / Next are in the toolbar above
        self.count_lbl = ttk.Label(nav, text="", style="Small.TLabel")
        self.count_lbl.grid(row=0, column=1, padx=(8, 0))
        prog = theme.Frame(left)
        prog.grid(row=3, column=0, columnspan=2, sticky="ew", pady=(4, 0))
        self.confirm_btn = ttk.Button(prog, text=f"{TICK} Confirm (Space)", command=self.toggle_confirmed)
        self.confirm_btn.grid(row=0, column=0)
        self.confirm_btn.state(["disabled"])                 # until a train is picked (_confirm_label)
        ttk.Button(prog, text="Save progress...", command=self.save_progress).grid(row=0, column=1, padx=4)
        ttk.Button(prog, text="Load progress...", command=self.load_progress).grid(row=0, column=2)
        self.progress_lbl = ttk.Label(prog, text="", style="Small.TLabel")
        self.progress_lbl.grid(row=0, column=3, padx=(8, 0))
        Tooltip(self.confirm_btn, "Mark the selected train as confirmed (checked), or take the mark off. Marks are "
                                  "saved automatically for these files; a train that changes after it was confirmed "
                                  "loses its mark and is listed under 'Changed since confirmed'.")

        right.columnconfigure(0, weight=1)
        right.rowconfigure(1, weight=1)
        self.head = ttk.Label(right, text="", style="HeadHint.TLabel", wraplength=640, justify="left")
        self.head.grid(row=0, column=0, columnspan=2, sticky="w", pady=(0, 4))
        # the heading wraps at the pane's own width, so it never runs past its edge (UI-8)
        right.bind("<Configure>", lambda e: (self.head.configure(wraplength=max(e.width - 16, 200))
                                             if self.head.cget("text") not in ("", EMPTY_HINT) else None), add="+")

        def level(_e=None):
            """The Show / Find row and the details' heading row kept the same height: the tables start level."""
            tall = max(lf.winfo_reqheight(), self.head.winfo_reqheight()) + 4
            left.rowconfigure(0, minsize=tall)
            right.rowconfigure(0, minsize=tall)
        for widget in (lf, self.head):
            widget.bind("<Configure>", level, add="+")
        self.detail = table_look(ttk.Treeview(right, show="headings", selectmode="browse", height=6))
        self.detail.grid(row=1, column=0, sticky="nsew")
        self.detail.bind("<<TreeviewSelect>>", lambda _e: self._row_picked())
        self.detail.bind("<ButtonRelease-1>", self._detail_click, add="+")
        for key in ("<Return>", "<space>"):
            self.detail.bind(key, lambda _e: (self._toggle_details() if self._details_iid and
                                              self.detail.focus() == self._details_iid else None))
        self._rows: dict = {}                       # detail row id -> LiveRow
        self._details_iid = ""
        dsb = ttk.Scrollbar(right, orient="vertical", command=self.detail.yview)
        dsb.grid(row=1, column=1, sticky="ns")
        hsb = ttk.Scrollbar(right, orient="horizontal", command=self.detail.xview)
        hsb.grid(row=2, column=0, sticky="ew")
        self.detail.configure(yscrollcommand=dsb.set, xscrollcommand=autohide(hsb))     # shown only when needed
        # the details before a comparison (or when nothing is left to show): an icon and what to do, in the middle
        # of the empty table, not a line of grey text over an empty grid
        self.empty = ttk.Frame(self.detail, style="Empty.TFrame", padding=12)
        ttk.Label(self.empty, image=icons.image(self, "live", "muted", 3.0), style="Empty.TLabel").grid(row=0,
                                                                                                         column=0)
        self.empty_text = ttk.Label(self.empty, text=EMPTY_HINT, style="Empty.TLabel", justify="center",
                                    wraplength=theme.px(self, 320))
        self.empty_text.grid(row=1, column=0, pady=(8, 0))
        self.show_empty(EMPTY_HINT)
        self.notes = tk.Text(right, height=4, wrap="word", font="TkFixedFont", state="disabled", relief="flat",
                             borderwidth=1, highlightthickness=1)
        self.notes.grid(row=3, column=0, columnspan=2, sticky="ew", pady=(6, 0))
        # the key: a swatch in each difference colour of the theme in use (redrawn by retheme), then the marks
        self.legend = theme.Frame(right)
        self.legend.grid(row=4, column=0, columnspan=2, sticky="w", pady=(4, 0))
        keys = theme.Frame(self.legend)                         # the swatches on their own line, close together
        keys.grid(row=0, column=0, sticky="w")
        self._swatches = {}
        at = 0
        for state, text in ((CHANGED, "~ changed"), (ADDED, "+ added"), (REMOVED, "- removed or missing"),
                            (ISSUE, "? issue")):
            sw = self._swatches[state] = tk.Label(keys, text="", width=2, borderwidth=1, relief="solid")
            sw.grid(row=0, column=at, padx=(0 if at == 0 else 10, 3))
            ttk.Label(keys, text=text, style="Small.TLabel").grid(row=0, column=at + 1)
            at += 2
        Tooltip(keys, "Grey: not compared. * or bold: updated by the last refresh. !: changed since confirmed.")
        for widget in (self.listv, self.detail):
            widget.bind("<F3>", lambda _e: self.step(1) or "break")
            widget.bind("<Shift-F3>", lambda _e: self.step(-1) or "break")
        self.bind_all("<Control-f>", lambda _e: self._find_key(), add="+")      # Ctrl+F: the Find box
        self.bind_all("<F3>", lambda _e: self._f3(1), add="+")
        self.bind_all("<Shift-F3>", lambda _e: self._f3(-1), add="+")
        self._apply_zoom()
        self.retheme(self.app.palette)
        self._route_toggled(save=False)

    def _char_width(self) -> int:
        """The width of a digit in the list and details' own text (it follows A- / A+ and the display)."""
        from tkinter import font
        name = "LiveText" if "LiveText" in font.names(self) else "TkDefaultFont"
        return font.nametofont(name, self).measure("0")

    def _size_detail(self):
        """The detail columns sized to what they hold (in characters), for the text size shown now."""
        cw = self._char_width()
        chars = getattr(self, "_detail_chars", [])
        if chars:
            self.detail.column("mark", width=3 * cw, minwidth=2 * cw, anchor="center", stretch=False)
        for i, n in enumerate(chars):
            self.detail.column(f"c{i}", width=max(6 * cw, min(52 * cw, cw * n + 2 * cw)), anchor="w",
                               stretch=i == len(chars) - 1)   # columns keep their widths (scroll sideways if
                                                              # wider than the pane); the last takes any spare

    LIST_WIDTHS = {"ok": 28, "group": 120, "train": 130, "status": 220}       # at 100% scaling, normal text

    def rescale(self):
        """Column widths for the display's scaling and the text size (called again when either changes)."""
        from rstools.theme import px
        self._apply_zoom()
        for col, width in self.LIST_WIDTHS.items():
            self.listv.column(col, width=int(px(self, width) * self.zoom_factor()))
        side = self._mark_side()
        self.listv.column("#0", width=side + px(self, 12), minwidth=side + px(self, 8), stretch=False)
        if self._marks and self._marks_side != side and getattr(self, "_palette", None):
            self._make_marks(self._palette)
        if hasattr(self, "detail"):
            self._size_detail()
        if hasattr(self, "route_pane"):
            self.route_pane.rescale()

    def zoom_factor(self) -> float:
        return (1.12 ** self.zoom) * self.display_ratio

    def _apply_zoom(self):
        """The list and details have a text size of their own: the main text size, zoomed with A- / A+, and
        sized for the display the window is on (a popped-out window can be on a display with other scaling)."""
        from tkinter import font
        from rstools.theme import row_height
        base = font.nametofont("TkDefaultFont", self)
        if "LiveText" not in font.names(self):
            self._live_font = font.Font(self, name="LiveText", exists=False)
        live = font.nametofont("LiveText", self)
        size = int(base.cget("size"))
        scaled = max(6, round(abs(size) * self.zoom_factor()))
        live.configure(family=base.cget("family"), size=scaled if size > 0 else -scaled)
        style = ttk.Style(self)
        style.configure("Live.Treeview", font="LiveText",
                        rowheight=max(row_height(self), live.metrics("linespace") + 6))
        for name in ("listv", "detail"):                  # (the details are built after the first call)
            tv = getattr(self, name, None)
            if tv is not None:
                tv.configure(style="Live.Treeview")
        if hasattr(self, "smaller_btn"):
            self.smaller_btn.state(["!disabled" if self.zoom > ZOOM_MIN else "disabled"])
            self.bigger_btn.state(["!disabled" if self.zoom < ZOOM_MAX else "disabled"])

    def set_zoom(self, zoom: int):
        self.zoom = max(ZOOM_MIN, min(ZOOM_MAX, zoom))
        self.app.opts.live_zoom = self.zoom
        self.app.save_app_settings()
        self.rescale()

    def set_display_ratio(self, ratio: float):
        """The popped-out window moved to a display whose scaling is `ratio` times the main window's."""
        ratio = round(ratio, 3)
        if ratio != self.display_ratio:
            self.display_ratio = ratio
            self.rescale()

    def _layout_picked(self):
        layout = next(k for k, v in LAYOUTS.items() if v == self.layout_box.get())
        self.layout_var.set(layout)
        self.app.opts.live_layout = layout
        self.app.save_app_settings()
        self._arrange_panes()

    def _arrange_panes(self):
        """(Re)build the paned window for the chosen layout, with the train list unless it is hidden."""
        old = self.pane
        for pane in list(old.panes()):
            old.forget(pane)
        old.destroy()
        self.pane = ttk.Panedwindow(self.out_holder, orient=cast(Any, _orient(self.layout_var.get())))
        self.pane.pack(fill="both", expand=True)
        if not self.list_hidden.get():
            self.pane.add(self.left, weight=2)
        self.pane.add(self.right, weight=3)
        for pane in (self.left, self.right):             # panes that are not its children must be above it
            pane.lift(self.pane)

    def _list_visibility(self):
        """Hide the train list (details only, Previous / Next in the toolbar) or show it again."""
        self.app.opts.live_list_hidden = self.list_hidden.get()
        self.app.save_app_settings()
        self._arrange_panes()

    def _display_changed(self):
        """Changed rows only was ticked or unticked: show the selected train again."""
        self.app.opts.live_changed_only = self.changed_only.get()
        self.app.save_app_settings()
        self._show_selected()

    def _mark_side(self) -> int:
        """The size of a change block: a little under the list's line height."""
        from tkinter import font
        name = "LiveText" if "LiveText" in font.names(self) else "TkDefaultFont"
        return max(8, int(font.nametofont(name, self).metrics("linespace") * 0.7))

    def _make_marks(self, p: dict):
        """A block in each change colour, for the list's first column (C4); its rows are given them again."""
        side = self._mark_side()
        hc = p.get("name") == "contrast"
        for state, key in ((CHANGED, "d_changed"), (ADDED, "d_added"), (REMOVED, "d_removed"), (ISSUE, "d_issue")):
            img = self._marks.get(state) or tk.PhotoImage(master=self)
            img.blank()
            img.configure(width=side, height=side)
            img.put(p["fg"] if hc else p["border"], to=(0, 0, side, side))      # a thin edge, so pale colours show
            img.put(p[key], to=(1, 1, side - 1, side - 1))
            self._marks[state] = img
        self._marks_side = side

    def mark_for(self, state: str):
        """The list's change block for an item's state ('' when it has none: the same, or not compared)."""
        return self._marks.get(state, "")

    def show_empty(self, text: str):
        """The details' empty state saying `text` in the middle of the table (the heading above left blank), or
        hidden ('')."""
        if text:
            window = getattr(self, "window", None)
            if text == EMPTY_HINT and window is not None and window.out:
                text = EMPTY_HINT_OUT                    # the files are not above it there
            self.head.configure(text="", style="HeadHint.TLabel")
            self.empty_text.configure(text=text)
            self.empty.place(relx=0.5, rely=0.45, anchor="center")
        else:
            self.empty.place_forget()

    def retheme(self, p: dict):
        """Colours of the difference rows and the notes box for the current theme."""
        self.out_holder.configure(background=p["bg"])     # the plain frame that pops out into a window
        self._palette = p
        self._make_marks(p)                              # the list: a coloured block, not a coloured row (C4)
        self.detail.tag_configure(CHANGED, background=p["d_changed"])
        self.detail.tag_configure(ADDED, background=p["d_added"])
        self.detail.tag_configure(REMOVED, background=p["d_removed"])
        self.detail.tag_configure(ISSUE, background=p["d_issue"])
        for tv in (self.listv, self.detail):
            tv.tag_configure("muted", foreground=p["d_muted"])
            table_colours(tv, p)                         # after the difference colours, which show over them
        self.listv.tag_configure("fresh", font="AppBold")
        self.detail.tag_configure("dhead", font="AppBold")
        # the clicked row, right across; configured last so it shows over the difference colours
        self.detail.tag_configure("picked", background=p["select"], foreground=p["select_fg"])
        self.notes.configure(background=p["field"], foreground=p["fg"], highlightbackground=p["card_edge"],
                             highlightcolor=p["accent"], insertbackground=p["fg"])
        for state, key in ((CHANGED, "d_changed"), (ADDED, "d_added"), (REMOVED, "d_removed"), (ISSUE, "d_issue")):
            hc = p.get("name") == "contrast"         # high contrast: a white edge, as the dark colours are dim
            self._swatches[state].configure(background=p[key], highlightbackground=p["fg"] if hc else p["border"],
                                            highlightthickness=1 if hc else 0)
        if hasattr(self, "route_pane"):
            self.route_pane.retheme(p)
