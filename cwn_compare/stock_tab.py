"""The Stock Tools tab: its layout, task choice, days, drag and drop, runs and results (a mixin of `gui.App`;
the berthing and station book tasks are `stock_berth` and `stock_book`)."""
from __future__ import annotations

import dataclasses
import os
import queue
import tkinter as tk
from functools import partial
from tkinter import colorchooser, filedialog, messagebox, ttk
from typing import Dict

from rstools import theme, widgets
from rstools.branding import APP_NAME
from rstools.notify import finished_box
from rstools.naming import plural
from rstools.widgets import (FAILED, READY, STOPPED, Placeholder, Progress, TaskBox, Tooltip, box_of, day_buttons,
                             debounce, local_folder_box, log_box)

from .compare import CATEGORIES
from .days import DAY_LABELS
from .gui_shell import _open_path
from .loader import FILE_TYPES, SUPPORTED_EXT
from .meta import is_comparison_output
from . import stock_drop, stock_jobs
from .options import PRESET_COLOURS, Options, default_categories, default_name
from .stock_specs import (APP_WIDE, BERTH_MODES, BOOK_GROUPS, CATEGORY_GROUPS, HAS_OLD, REPORT_FORMATS,
                          STOCK_GROUPS)
from .stock_berth import BerthingMixin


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




class StockToolsMixin(BerthingMixin):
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

    def _build_stock(self, outer):
        """The Stock Tools tab, in `outer` (its scrolling page's body)."""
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
        uf.grid(row=2, column=0, sticky="ew", pady=(8, 0))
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
        of.grid(row=4, column=0, sticky="ew", pady=(8, 0))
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
        for col in range(4):                            # the table spreads across the card's full width
            cf.columnconfigure(col, weight=1)
        heads = [("Change type", ""),
                 ("Show in\nCWN", "Highlight this type of change in the output CWN. For cancelled trains: "
                                  "re-insert them struck through; untick to remove them entirely."),
                 ("Show previous\nvalue / note", "Show the old value struck through above the new one, and add "
                                                 "notes (e.g. what a train used to form). Untick for highlight only."),
                 ("Include in\nreport", "Untick to leave this type of change out of the change report.")]
        for i, (h, help_text) in enumerate(heads):
            head = ttk.Label(cf, text=h, font="AppBold", justify="center")
            head.grid(row=0, column=i, padx=4, sticky="w" if i == 0 else "")
            if help_text:
                Tooltip(head, help_text)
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
                name = ttk.Label(cf, text=label)
                name.grid(row=r, column=0, sticky="w", padx=4)
                Tooltip(name, desc)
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
        if mode in BERTH_MODES:                 # the engines' own default names (IMP-22), so the hint cannot drift
            from rstools.berthing.engine import default_name as berth_name
            from rstools.fsutil import split_paths
            files = self._berth_paths(mode)
            issue, op = self.berth_issue.get().strip(), self.berth_operator.get()
            if mode == "berth_make":
                name = berth_name("make", split_paths(files[0]), op, issue, "<timetable>")
            elif mode == "berth_blank":
                when = "<timetable>" if files[0] else self.berth_timetable.get().strip()
                name = berth_name("blank", [], op, issue, when)
            elif mode == "berth_round":
                name = berth_name("round", files[:1], issue=issue)
            elif mode == "work_berth":
                from .workings_berthing import default_stem
                name = default_stem(files[0])
            elif mode == "add_others":
                from .other_trains import default_stem as others_stem
                name = others_stem(files[0])
            else:
                name = berth_name("compare", files[:2])
            self.name_hint.configure(text=name)
            return
        if self.mode.get() == "reorder":
            from .reorder import default_stem as reorder_stem
            name = reorder_stem(self.util.get().strip().strip('"'), self.variant_order.get() == "time",
                                bool(self.merge_var.get()))
            self.name_hint.configure(text=name)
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
        for box in (self.orig_entry, self.upd_entry):        # UI-2: the batch takes folders
            if getattr(box, "drop_hint", None) is not None:
                box.drop_hint.configure(text="Drop a folder here" if batch else "Drop a file here")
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
            target = rows.get(box_of(widget))
            try:
                widget.drop_target_register(self._dnd)
                widget.dnd_bind("<<Drop>>", lambda e, t=target, sec=section: self._on_drop(e, t, sec))
            except (tk.TclError, AttributeError):
                return
            for child in widget.winfo_children():
                register(child, section)
        register(outer)
        self._dnd_on = True
        for tab in self.built_tabs():                 # a tab built later takes drops once built (gui.App._make_tab)
            tab.enable_drag_and_drop(self._dnd)

    def _on_drop(self, event, target, section=None):
        """Files dropped on a box replace what it holds; dropped elsewhere, each goes to an empty box that takes
        it, or else replaces the file in the box it belongs in."""
        from rstools.dropping import Slot, route_drop
        if self.running:                              # the task and its files stay as they are until it ends
            self.bell()
            self._set_status("Files can be dropped once the run has finished.", "Warn.TLabel")
            return event.action
        paths = [os.path.normpath(p) for p in self.tk.splitlist(event.data)]
        drop = stock_drop.route(paths, self.mode.get(), section, target is not None, target is self.util)
        if drop.action == "berth":
            self._drop_berthing(drop.paths, target)
        elif drop.action == "book_merge":
            self._set_mode("station")
            have = [e.strip() for e in self.book_vars["merge"].get().split(";") if e.strip()]
            self.book_vars["merge"].set("; ".join(have + [p for p in drop.paths if p not in have]))
        elif drop.action in ("station", "reorder"):
            self._set_mode(drop.action)
            self.util.set(drop.paths[0])
        elif drop.action == "warn":
            messagebox.showwarning(APP_NAME, drop.message, parent=self)
        elif drop.action == "batch":
            self._set_mode("batch")
            slots = [Slot(self.orig, os.path.isdir), Slot(self.upd, os.path.isdir, prefer=lambda p: True)]
            route_drop(drop.paths, slots, next((s for s in slots if s.var is target), None))
        elif drop.action == "reorder_file":
            self.util.set(drop.paths[0])
        else:
            self._drop_cwns(drop.paths, target)
        return event.action

    def _drop_cwns(self, files, target):
        """CWNs dropped: two (dropped anywhere) are the original and the updated, the older first; one goes to the
        box dropped on, else to the box it belongs in."""
        from rstools.dropping import Slot, route_drop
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
                from rstools.imported import keep
                keep([p])                                # a folder of inputs: its files kept like any other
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
        self.pump.start(partial(stock_jobs.reorder, o, self.q))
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
        self.pump.start(partial(stock_jobs.folder_pairs, a, b, token, self.q))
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
        from .batch import BatchError, check_folders
        try:
            check_folders(o.original, o.updated)
        except BatchError as exc:
            messagebox.showwarning(APP_NAME, str(exc), parent=self)
            return
        if o.output_dir and not os.path.isdir(o.output_dir):
            messagebox.showwarning(APP_NAME, f"The output folder does not exist:\n{o.output_dir}", parent=self)
            return
        self.configure(cursor="watch")          # the folders are listed on a helper thread (a network folder is slow)
        self.pump.start(partial(stock_jobs.batch_pairs, o, self.q))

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
        self.pump.start(partial(stock_jobs.batch, pairs, o, self.q))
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
            self._show_days(set(), "All days are checked; choose the CWNs to pick days.")
            return
        self._show_days(set(), "Reading which days the CWNs cover...")
        self.pump.start(partial(stock_jobs.cwn_days, paths, self.cwn_days, token, self.q))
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
        self.pump.start(partial(stock_jobs.previous_rounds, path, token, self.q))
        self.pump.kick()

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
        self.pump.start(partial(stock_jobs.compare, o, self.q))
        self.pump.kick()

    def _poll(self):
        """Show what the helper threads have put on the queue (see `stock_jobs`), each kind by its handler."""
        handlers = {"prog": self.progress.set, "log": self._append_log, "days": self._days_read,
                    "previnfo": self._prev_info_read, "update": self._update_found, "done": self._compare_done,
                    "bookxml": self._book_xml_read, "pairs": self._pairs_found, "batch_pairs": self._batch_paired,
                    "berth_layout": self._layout_read, "bookops": self._book_ops_listed, "book_done": self._book_done,
                    "berth_done": self._berth_done, "books_done": self._books_done,
                    "reorder_done": self._reorder_done, "batch_one": self._batch_one,
                    "batch_stopped": self._batch_stopped, "batch_done": self._batch_done,
                    "stopped": self._stopped, "error": self._failed}
        try:
            while True:
                item = self.q.get_nowait()
                handler = handlers.get(item[0])
                if handler is not None:
                    handler(*item[1:])
        except queue.Empty:
            pass

    def _prev_info_read(self, token, text: str, colours):
        if token == self.prev_info_token:
            self.prev_info.configure(text=text)
            used = {c.upper()[-6:] for c in colours}
            if used and self.colour.value in used:
                for v in PRESET_COLOURS.values():
                    if v not in used:
                        self.colour.set(v)
                        break

    def _update_found(self, release):
        self._pending_release = release
        self.update_note.configure(text=f"Update available: v{release.version} - click to install")

    def _compare_done(self, r: dict):
        self._finish()
        self.result = r
        self.open_cwn.state(["!disabled"])
        self.open_dir.state(["!disabled"])
        if self.result.get("report"):
            self.open_rep.state(["!disabled"])
        self.notify_done(f"{self._run_task} finished", f"{plural(r['changes'], 'change')} found.")
        self.open_outputs([r["cwn"]])
        from rstools.fsutil import excel_warning
        warn = excel_warning([r["cwn"], r.get("report")])
        if warn:
            self._append_log("WARNING: " + warn)
        finished_box(self, APP_NAME, stock_jobs.comparison_message(r, warn), warn=bool(warn))

    def _book_done(self, path: str, warnings, summary: str):
        self._finish()
        self.result = {"cwn": path}
        self.open_cwn.state(["!disabled"])
        self.open_dir.state(["!disabled"])
        for w in warnings:
            self._append_log("WARNING: " + w)
        self._append_log(summary)
        self.notify_done(f"{self._run_task} finished", summary)
        self.open_outputs([path])
        finished_box(self, APP_NAME, f"{summary}\n\nSaved: {path}" + "".join(f"\n\n{w}" for w in warnings[:4]),
                     warn=bool(warnings))

    def _berth_done(self, res):
        self._finish()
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
        finished_box(self, APP_NAME, stock_jobs.chart_message(res.summary, res.chart, res.report, notes),
                     warn=bool(notes))

    def _books_done(self, results):
        self._finish()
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
        finished_box(self, APP_NAME, text + (f"\n\nSaved in: {os.path.dirname(made[0][1])}" if made else "")
                     + "".join(f"\n\n{st}: {err}" for st, _p, _w, _s, err in failed[:6]), warn=bool(failed))

    def _reorder_done(self, res: dict):
        self._finish()
        n, tabs, path = res["trains"], res["tabs"], res["path"]
        text = stock_jobs.reorder_text(n, tabs, res.get("merged", 0))
        self.notify_done(f"{self._run_task} finished", text)
        notes = list(res["warnings"])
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
        finished_box(self, APP_NAME, text + "".join(f"\n\n{w}" for w in notes[:5]), warn=bool(notes))

    def _batch_one(self, n: int, total: int, a: str, b: str, res, err):
        self.progress.set(n / total)
        self.status.configure(text=f"Compared {n} of {total}")
        if res:
            self._append_log(f"{os.path.basename(b)}: {plural(res['changes'], 'change')} -> {res['cwn']}")
        else:
            self._append_log(f"ERROR {os.path.basename(b)}: {err}")

    def _batch_stopped(self, n: int, total: int):
        self._finish("stopped")
        self.status.configure(text=f"Stopped after {n} of {total}")
        self._append_log(f"Stopped: {plural(n, 'pair')} of {total} compared and saved (listed "
                         "above); the others were not compared.")

    def _batch_done(self, all_results):
        self._finish()
        results = [r for r in all_results if r]
        failed = len(all_results) - len(results)
        self.result = {"cwn": results[0]["cwn"]} if results else None
        if results:
            self.open_dir.state(["!disabled"])
        from rstools.fsutil import excel_warning
        warn = excel_warning([r["cwn"] for r in results])
        summary = stock_jobs.batch_summary(results, failed, warn)
        self._append_log(summary)
        self.notify_done(f"{self._run_task} finished", summary, not failed)
        if results:
            self.open_outputs([os.path.dirname(results[0]["cwn"])])
        finished_box(self, APP_NAME, summary, warn=bool(failed or warn))

    def _stopped(self):
        self._finish("stopped")
        self._append_log("Stopped - nothing was saved.")

    def _failed(self, text: str):
        self._finish("failed")
        self._append_log("ERROR: " + text)
        self.notify_done(f"{self._run_task} failed", (text.splitlines() or ["Failed"])[0], False)
        messagebox.showerror(APP_NAME, text[:1500], parent=self)
