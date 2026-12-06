"""'Stats Pack' tab of the Train Planning Tools window."""
from __future__ import annotations

import json
import os
import queue
import time
import tkinter as tk
from functools import partial
from typing import Any, Dict, List, cast
from collections import Counter
from tkinter import ttk, filedialog, messagebox

from rstools import errorlog, theme
from rstools.autocomplete import Suggest
from rstools.widgets import FAILED, READY, STOPPED, Pill, Pills, Progress, box_of, TaskBox, Tooltip, day_pills, \
    debounce, drop_cue, Placeholder, duration, folder_ready, local_folder_box, log_box
from rstools.branding import APP_NAME
from rstools.notify import failed_box, finished_box
from rstools.naming import file_label, plural
from rstools.fsutil import write_json

from rstools.days import DAYS, DAY_NAMES
from .engine import (OUTPUTS, StatsPackError, UNIT_REPORTS)
from .model import OPERATORS

TITLE = f"{APP_NAME} - Stats Pack"
# the tab's tasks, boxes, choices and words are the shared rules' (rstools.statspack.choices), used by the Qt window
from .choices import (EXT, FILES, FILETYPES, FLEET_TIP, MILEAGE_PERIODS, MODES, NAME_EXAMPLES,  # noqa: E402,F401
                      OP_LABEL, OPTIONAL, TASK_GROUPS, UNIT_PERIODS, UNIT_POSSIBLE, files_for)
from . import choices  # noqa: E402
from rstools.fsutil import split_paths as _split  # noqa: E402,F401  (several TRENT prints in one box)

_kind = choices.kind_of
_settings_path = choices.settings_path


def _version() -> str:
    try:
        from cwn_compare import __version__
        return __version__
    except Exception:
        return ""


class StatsPackTab(ttk.Frame):
    def __init__(self, master, app):
        for _step in self.init_steps(master, app):
            pass

    def init_steps(self, master, app):
        """Build the tab, pausing (yield) between its parts, as LiveTab.init_steps does (gui.App._make_rest)."""
        super().__init__(master, padding=(12, 8, 12, 10))
        self.app = app
        from rstools.cancel import StopQueue
        self.q: StopQueue = StopQueue()
        self.running = False
        self.outputs = []
        self.fleet_vars = {}
        self.fleet_info = {}            # fleet -> (operator, in the print?)
        self.print_days = None          # days in the TRENT print(s) / XML(s), once read
        self.xml_days = None
        self._tokens: Counter = Counter()
        self._started = 0.0
        self._dnd = ""                  # tkdnd file type, once drag and drop is available
        self._last_dir = ""
        self._saved_fleets = {}
        self._prints = []               # TRENT print(s) read for the chosen files (for the name preview)
        yield from self._build_steps()
        self._load_settings()
        self._mode_changed()
        app.pump.add(self.q, self._poll, lambda: self.running)

    # ------------------------------------------------------------------ UI
    def _build_steps(self):
        # the two columns share the width evenly, whatever they hold: the fleet tick boxes are laid out to the
        # card's width (C17), so the card's own width must not depend on them, or each would widen the other
        self.columnconfigure(0, weight=1, minsize=520, uniform="half")
        self.columnconfigure(1, weight=1, minsize=470, uniform="half")
        self.rowconfigure(2, weight=1)
        left, right = theme.Frame(self), theme.Frame(self)
        left.grid(row=2, column=0, sticky="nsew", padx=(0, 8))
        right.grid(row=2, column=1, sticky="nsew")
        left.columnconfigure(0, weight=1)
        right.columnconfigure(0, weight=1)
        right.rowconfigure(1, weight=1)

        # the task: one drop-down; only what the chosen task needs is shown below it
        self.mode = tk.StringVar(value="create")
        task = theme.Frame(left)
        task.grid(row=0, column=0, sticky="ew", pady=(0, 6))
        task.columnconfigure(1, weight=1)
        ttk.Label(task, text="Task:", font="AppBold").grid(row=0, column=0, padx=(0, 6))
        self.task_box = TaskBox(task, TASK_GROUPS)
        self.task_box.grid(row=0, column=1, sticky="ew")
        self.task_box.bind("<<ComboboxSelected>>", self._task_picked)
        self.mode.trace_add("write", lambda *_a: self._task_shown())
        self._task_shown()                      # the task chosen at the start is shown in the box
        opt = self.opt_frame = ttk.LabelFrame(left, text="2. Options", padding=8)
        opt.grid(row=2, column=0, sticky="ew", pady=(8, 0))
        uf = self.units_frame = theme.Frame(opt)
        uf.grid(row=0, column=0, sticky="w")
        self.unit_vars = {k: tk.BooleanVar(value=True) for k in UNIT_REPORTS}
        for i, (key, text) in enumerate(choices.UNIT_REPORT_CHOICES):
            ttk.Checkbutton(uf, text=text, variable=self.unit_vars[key]).grid(row=i // 3, column=i % 3, sticky="w",
                                                                            padx=(0, 10))
        self.wash_carry = tk.BooleanVar(value=False)
        carry = ttk.Checkbutton(uf, text="Washes: carry over the week", variable=self.wash_carry)
        carry.grid(row=1, column=2, sticky="w")
        Tooltip(carry, choices.WASH_CARRY_TIP)
        self.unit_possible = tk.StringVar(value="every")
        ttk.Label(uf, text="Show where a wash, CET or fuel could be added:").grid(row=2, column=0, columnspan=2,
                                                                                    sticky="w", pady=(4, 0))
        self.possible_box = ttk.Combobox(uf, state="readonly", width=22, values=[t for _v, t in UNIT_POSSIBLE])
        self.possible_box.grid(row=2, column=2, sticky="w", pady=(4, 0))
        self.possible_box.set(dict(UNIT_POSSIBLE)["every"])
        self.possible_box.bind("<<ComboboxSelected>>", lambda _e: self.unit_possible.set(
            next(v for v, t in UNIT_POSSIBLE if t == self.possible_box.get())))
        Tooltip(self.possible_box, choices.POSSIBLE_TIP)
        self.two_plans = tk.BooleanVar(value=False)         # unit / capacity reports: compare two timetables
        self.unit_period = tk.StringVar(value="week")
        for r, (value, text) in enumerate(UNIT_PERIODS, start=3):
            ttk.Radiobutton(uf, text=text, variable=self.unit_period, value=value).grid(
                row=r, column=0, columnspan=3, sticky="w")
        ttk.Checkbutton(uf, text="Compare two timetables (original and updated XML + TRENT print)",
                        variable=self.two_plans, command=self._mode_changed).grid(row=6, column=0, columnspan=3,
                                                                                  sticky="w", pady=(2, 0))
        self._build_seats(opt, 1)
        self._build_mileage(opt, 2)

        yield                                          # (a pause: built in steps after start-up)
        # 1. input
        ff = self.in_frame = ttk.LabelFrame(left, text="1. Input", padding=8)
        opt.lift(ff)                    # the Tab key goes through Input before Options, as they are shown
        ff.grid(row=1, column=0, sticky="ew")
        ff.columnconfigure(1, weight=1)
        self.vars = {k: tk.StringVar() for k in ("xml_a", "trent_a", "xml_b", "trent_b", "pack_a", "pack_b")}
        self.file_rows: Dict[str, tuple] = {}
        for r, key in enumerate(self.vars):
            lab = ttk.Label(ff, text="")
            ent = self.app.file_box(ff, self.vars[key], _kind(key))
            btn = ttk.Button(ff, text="Browse...", command=lambda k=key: self._browse(k))  # type: ignore[misc]
            lab.grid(row=r, column=0, sticky="w", padx=(0, 4), pady=2)
            ent.grid(row=r, column=1, sticky="ew", padx=4, pady=2)
            btn.grid(row=r, column=2, pady=2)
            self.file_rows[key] = (lab, ent, btn)
            if _kind(key) == "trent":                   # a box that can hold several prints can be emptied
                clear = ttk.Button(ff, text="Clear", width=6, command=lambda v=self.vars[key]: v.set(""))  # type: ignore[misc]
                clear.grid(row=r, column=3, padx=(4, 0), pady=2)
                self.file_rows[key] += (clear,)
            self.vars[key].trace_add("write", lambda *_a, k=key: self._file_changed(k))

        # 3. output
        of = self.out_frame = ttk.LabelFrame(left, text="3. Output", padding=8)
        of.grid(row=3, column=0, sticky="ew", pady=(8, 0))
        of.columnconfigure(1, weight=1)
        self.output = tk.StringVar(value="totals_days")
        self.output_radios = []
        for i, (val, text) in enumerate(OUTPUTS.items()):
            rb = ttk.Radiobutton(of, text=text, variable=self.output, value=val)
            rb.grid(row=i, column=0, columnspan=3, sticky="w")
            self.output_radios.append(rb)
        self.one_day_note = theme.collapse_empty(ttk.Label(of, text="", style="Small.TLabel"))
        for rb in self.output_radios:                # (said as a tooltip, not a line of its own)
            Tooltip(rb, choices.ONE_DAY_TIP)
        self.one_day_note.grid(row=3, column=0, columnspan=3, sticky="w")
        self.cmp_frame = cf = theme.Frame(of)
        cf.grid(row=4, column=0, columnspan=3, sticky="w", pady=(6, 0))
        ttk.Label(cf, text="Comparisons:").grid(row=0, column=0, sticky="w", padx=(0, 6))
        self.cmp_vars = {"summary": tk.BooleanVar(value=True), "changed_tabs_only": tk.BooleanVar(value=False),
                         "changed_rows_only": tk.BooleanVar(value=False)}
        for i, (key, text) in enumerate(choices.COMPARE_CHOICES):
            ttk.Checkbutton(cf, text=text, variable=self.cmp_vars[key]).grid(row=0, column=i + 1, padx=(0, 10))
        flag = theme.Frame(cf)
        flag.grid(row=1, column=1, columnspan=3, sticky="w", pady=(3, 0))
        self.flag_var = tk.BooleanVar(value=True)
        self.flag_miles = tk.StringVar(value="10")
        flag_spin = ttk.Spinbox(flag, from_=0.5, to=9999, increment=5, width=6, textvariable=self.flag_miles)
        ttk.Checkbutton(flag, text="Flag mileage increases over", variable=self.flag_var).grid(row=0, column=0)
        flag_spin.grid(row=0, column=1, padx=4)
        flag_spin.lift()                                     # after the tick box for the Tab key
        self.flag_var.trace_add("write", lambda *_a: flag_spin.state(            # greyed when not flagging
            ["!disabled"] if self.flag_var.get() else ["disabled"]))
        ttk.Label(flag, text="miles").grid(row=0, column=2)
        ttk.Label(of, text="Save to folder:").grid(row=5, column=0, sticky="w", pady=(6, 0))
        self.out_dir = tk.StringVar()
        out_box = local_folder_box(ttk.Entry(of, textvariable=self.out_dir), self.out_dir)
        out_box.grid(row=5, column=1, sticky="ew", padx=4, pady=(6, 0))
        Placeholder(out_box, "Downloads")
        ttk.Button(of, text="Browse...", command=self._browse_dir).grid(row=5, column=2, pady=(6, 0))
        ttk.Label(of, text="Output name:").grid(row=6, column=0, sticky="w", pady=(6, 0))
        self.out_name = tk.StringVar()
        name_box = ttk.Entry(of, textvariable=self.out_name)
        name_box.grid(row=6, column=1, sticky="ew", padx=4, pady=(6, 0))
        self.name_hint = Placeholder(name_box)          # the name the output gets if the box is left blank
        ttk.Label(of, text="Save as:").grid(row=8, column=0, sticky="w", pady=(6, 0))
        self.fmt_var = tk.StringVar(value="xlsx")
        Pills(of, [Pill(text, self.fmt_var, key, command=self._fmt_changed)
                   for key, text in (("xlsx", "Excel"), ("pdf", "PDF"), ("docx", "Word"))]).grid(
            row=8, column=1, sticky="w", padx=4, pady=(6, 0))
        self.fmt_hint = theme.collapse_empty(ttk.Label(of, text="", style="Small.TLabel", wraplength=480,
                                                       justify="left"))
        self.fmt_hint.grid(row=9, column=0, columnspan=3, sticky="w")

        yield                                          # (a pause: built in steps after start-up)
        # 4. selection
        sel = self.sel_frame = ttk.LabelFrame(right, text="4. Days, operators and fleets", padding=8)
        sel.grid(row=0, column=0, sticky="nsew")
        sel.columnconfigure(0, weight=1)
        ttk.Label(sel, text="Diagram days:").grid(row=0, column=0, sticky="w")
        self.day_vars = [tk.BooleanVar(value=True) for _code in DAYS]
        days = day_pills(sel, self.day_vars, [DAY_NAMES[i][:3] for i in range(len(DAYS))], self._set_days,
                         command=self._days_changed, picks_below=True)
        days.grid(row=1, column=0, rowspan=2, sticky="w")
        self.day_widgets: List[Pill] = days.days + days.picks
        self.day_note = theme.collapse_empty(ttk.Label(sel, text="", style="Warn.TLabel", wraplength=440,
                                                       justify="left"))
        self.day_note.grid(row=3, column=0, sticky="w", pady=(2, 0))

        ttk.Label(sel, text="Operators and fleets:").grid(row=4, column=0, sticky="w", pady=(8, 0))
        self.op_vars = {op: tk.BooleanVar(value=True) for op in OPERATORS}
        self.fleet_frame = Pills(sel, wrap=True)        # an operator's chip, then its fleets' chips under it
        self.fleet_frame.grid(row=5, column=0, sticky="ew")
        fb = theme.Frame(sel)
        fb.grid(row=6, column=0, sticky="w", pady=(4, 0))
        ttk.Button(fb, text="All fleets", command=lambda: self._set_fleets(True)).grid(row=0, column=0)
        ttk.Button(fb, text="None", command=lambda: self._set_fleets(False)).grid(row=0, column=1, padx=4)
        ttk.Button(fb, text="Fleet data...", command=self.edit_fleet).grid(
            row=0, column=2, padx=(12, 0))
        self.fleet_note = theme.collapse_empty(ttk.Label(sel, text="", style="Small.TLabel", wraplength=440,
                                                         justify="left"))
        self.fleet_note.grid(row=7, column=0, sticky="w", pady=(4, 0))

        # 5. run
        rf = self.run_frame = ttk.LabelFrame(right, text="5. Run", padding=8)
        rf.grid(row=1, column=0, sticky="nsew", pady=(8, 0))
        rf.columnconfigure(0, weight=1)
        rf.rowconfigure(2, weight=1)
        top = theme.Frame(rf)
        top.grid(row=0, column=0, sticky="ew")
        top.columnconfigure(1, weight=1)
        self.run_btn = ttk.Button(top, text="Create stats pack", style="Run.TButton", command=self.run)
        self.run_btn.grid(row=0, column=0)
        self.prog = ttk.Progressbar(top, mode="determinate", maximum=1.0)
        self.prog.grid(row=0, column=1, sticky="ew", padx=8)
        self.stop_btn = ttk.Button(top, text="Stop", command=self.stop_run, state="disabled")
        self.stop_btn.grid(row=0, column=2)
        Tooltip(self.stop_btn, choices.STOP_TIP)
        self.status = ttk.Label(rf, text=READY, style="Small.TLabel")
        self.status.grid(row=1, column=0, sticky="w", pady=(4, 2))
        self.progress = Progress(self.prog, self.status, taskbar=True)
        self.log = log_box(rf, row=2, column=0, sticky="nsew")
        ob = theme.Frame(rf)
        ob.grid(row=3, column=0, sticky="w", pady=(6, 0))
        self.open_btn = ttk.Button(ob, text="Open output", state="disabled", command=self._open_outputs)
        self.open_btn.grid(row=0, column=0)
        self.dir_btn = ttk.Button(ob, text="Open folder", state="disabled",
                                  command=lambda: self.app.open_outputs([os.path.dirname(self.outputs[0])], force=True))
        self.dir_btn.grid(row=0, column=1, padx=6)
        ttk.Checkbutton(ob, text="Open when finished", variable=self.app.open_var).grid(row=0, column=2,
                                                                                      padx=(12, 0))
        self._show_fleets()

    # ---------------------------------------------------- drag and drop
    def enable_drag_and_drop(self, dnd_files: str):
        """Called by the window once tkdnd is loaded: drop files on a box, or anywhere on the tab."""
        self._dnd = dnd_files
        self._add_drop_target(self)

    def _add_drop_target(self, widget):
        if not self._dnd or isinstance(widget, tk.Text):
            return
        box = box_of(widget)
        entry_key = next((k for k, row in self.file_rows.items() if box in row), None)       # a box's whole row
        try:
            widget.drop_target_register(self._dnd)
            widget.dnd_bind("<<Drop>>", lambda e, k=entry_key: self._on_drop(e, k))
        except (tk.TclError, AttributeError):
            return
        drop_cue(widget, self.file_rows.get(entry_key) if entry_key else None)
        for child in widget.winfo_children():
            self._add_drop_target(child)

    def _on_drop(self, event, key=None):
        paths = [os.path.normpath(p) for p in self.tk.splitlist(event.data) if os.path.isfile(p)]
        plan = choices.drop_plan(paths, self.mode.get(), self.two_plans.get(),
                                 {k: v.get() for k, v in self.vars.items()}, key)
        if plan.warning:
            messagebox.showwarning(TITLE, plan.warning, parent=self)
            return event.action
        if plan.mode != self.mode.get():
            self.mode.set(plan.mode)
            self._mode_changed()
        for k, text in plan.files.items():
            self.vars[k].set(text)
        return event.action

    def _build_mileage(self, parent, row):
        """Mileage for a period: the whole timetable, a month of it, or from one date to another."""
        mf = self.mileage_frame = theme.Frame(parent)
        mf.grid(row=row, column=0, columnspan=2, sticky="ew", pady=(4, 0))
        self.mileage_kind = tk.StringVar(value="timetable")
        self.mileage_month = tk.StringVar()
        self.mileage_from, self.mileage_to = tk.StringVar(), tk.StringVar()
        ttk.Label(mf, text="Add up the mileage tabs over:").grid(row=0, column=0, columnspan=4, sticky="w")
        for r, (value, text) in enumerate(MILEAGE_PERIODS, start=1):
            ttk.Radiobutton(mf, text=text, variable=self.mileage_kind, value=value,
                            command=self._update_name_hint).grid(row=r, column=0, sticky="w")
        self.month_box = ttk.Combobox(mf, textvariable=self.mileage_month, width=18, values=[])
        self.month_box.grid(row=2, column=1, columnspan=3, sticky="w", padx=4)
        Tooltip(self.month_box, choices.MONTH_TIP)
        ent_from = ttk.Entry(mf, textvariable=self.mileage_from, width=12)
        ent_from.grid(row=3, column=1, sticky="w", padx=4)
        ttk.Label(mf, text="to").grid(row=3, column=2, sticky="w")
        ent_to = ttk.Entry(mf, textvariable=self.mileage_to, width=12)
        ent_to.grid(row=3, column=3, sticky="w", padx=4)
        for ent in (ent_from, ent_to):
            Tooltip(ent, choices.DATES_TIP)
        for var, kind in ((self.mileage_month, "month"), (self.mileage_from, "custom"), (self.mileage_to, "custom")):
            var.trace_add("write", lambda *_a, k=kind: (self.mileage_kind.set(k), self._update_name_hint()))  # type: ignore[func-returns-value]
        theme.tip(ttk.Label(mf, text=choices.MILEAGE_NOTE, style="Small.TLabel", wraplength=470, justify="left"),
                  "About the period").grid(row=4, column=0, columnspan=4, sticky="w", pady=(4, 0))

    def _fill_months(self):
        self.month_box.configure(values=choices.months_of(self._prints))

    def _build_seats(self, parent, row):
        """Capacity report options: which trains (headcode group, corridor and direction, or station to station),
        day / week, an optional time window, and comparing two timetables."""
        from .seats import DIRECTIONS, JOURNEY
        sf = self.seats_frame = theme.Frame(parent)
        sf.grid(row=row, column=0, columnspan=2, sticky="ew", pady=(4, 0))
        sf.columnconfigure(1, weight=1)
        self.seat_kind = tk.StringVar(value="Service group")
        self.seat_group = {"Service group": tk.StringVar(), "Corridor": tk.StringVar()}
        self.seat_boxes = {}
        labels = {"Service group": "Headcode group:", "Corridor": "Corridor:"}
        for r, kind in enumerate(("Service group", "Corridor")):
            ttk.Radiobutton(sf, text=labels[kind], variable=self.seat_kind, value=kind,
                            command=self._seat_kind_changed).grid(row=2 * r, column=0, sticky="w")
            box = ttk.Combobox(sf, textvariable=self.seat_group[kind], width=30,     # pick or type
                               style="Suggest.TCombobox")
            box.grid(row=2 * r, column=1, sticky="ew", padx=(4, 0), pady=1)
            pick = (lambda _v=None, k=kind: (self.seat_kind.set(k), self._seat_kind_changed()))  # type: ignore[func-returns-value]
            box.bind("<<ComboboxSelected>>", lambda _e, f=pick: f())  # type: ignore[misc]
            box.bind("<Key>", lambda e, f=pick: f() if e.char and e.char.isprintable() else None, add="+")  # type: ignore[call-overload]
            Suggest(box, lambda b=box: b.cget("values"), pick)  # type: ignore[misc, arg-type]
            self.seat_boxes[kind] = box
        self.seat_group_note = theme.collapse_empty(ttk.Label(sf, text="", style="Small.TLabel", wraplength=440,
                                                              justify="left"))
        self.seat_group_note.grid(row=1, column=1, sticky="w", padx=(4, 0))
        self.seat_group_note._tip = True                          # hidden in the compact layout (set_compact)
        from rstools.widgets import Tooltip
        self._group_tip = Tooltip(self.seat_boxes["Service group"], "")
        self.corridor_dir = tk.StringVar(value="both")
        self.corridor_dir_box = cdf = theme.Frame(sf)               # which way along the corridor
        cdf.grid(row=3, column=1, sticky="w", padx=(4, 0), pady=1)
        self.corridor_dir_radios = {}
        for i, k in enumerate(("forward", "reverse", "both")):
            rb = ttk.Radiobutton(cdf, text=k, variable=self.corridor_dir, value=k,
                                 command=lambda: (self.seat_kind.set("Corridor"), self._seat_kind_changed()))  # type: ignore[func-returns-value]
            rb.grid(row=0, column=i, sticky="w", padx=(0, 8))
            self.corridor_dir_radios[k] = rb
        self.seat_group["Corridor"].trace_add("write", lambda *_a: self._fill_corridor_dirs())
        ttk.Radiobutton(sf, text="Station to station:", variable=self.seat_kind, value=JOURNEY,
                        command=self._seat_kind_changed).grid(row=4, column=0, sticky="w")
        jf = theme.Frame(sf)
        jf.grid(row=4, column=1, sticky="ew", padx=(4, 0), pady=1)
        jf.columnconfigure(0, weight=1)
        jf.columnconfigure(2, weight=1)
        self.journey_from, self.journey_to = tk.StringVar(), tk.StringVar()
        self.journey_boxes = []
        for c, var in ((0, self.journey_from), (2, self.journey_to)):
            box = ttk.Combobox(jf, textvariable=var, width=16, style="Suggest.TCombobox")
            box.grid(row=0, column=c, sticky="ew")
            box.bind("<<ComboboxSelected>>", lambda _e: (self.seat_kind.set(JOURNEY), self._seat_kind_changed()))  # type: ignore[func-returns-value]
            journey = (lambda _v=None: (self.seat_kind.set(JOURNEY), self._seat_kind_changed()))  # type: ignore[func-returns-value]
            box.bind("<Key>", lambda e, f=journey: f() if e.char and e.char.isprintable() else None, add="+")  # type: ignore[call-overload]
            Suggest(box, self._station_names, journey)  # type: ignore[arg-type]
            self.journey_boxes.append(box)
        ttk.Label(jf, text="to").grid(row=0, column=1, padx=4)
        self.seat_week = tk.BooleanVar(value=True)
        pf = theme.Frame(sf)
        pf.grid(row=5, column=0, columnspan=2, sticky="w", pady=(4, 0))
        self.seating_var, self.standing_var = tk.BooleanVar(value=True), tk.BooleanVar(value=True)
        cap = theme.Frame(pf)
        cap.grid(row=0, column=0, sticky="w", pady=(0, 2))
        ttk.Label(cap, text="Show:").grid(row=0, column=0, padx=(0, 6))
        ttk.Checkbutton(cap, text="Seating capacity", variable=self.seating_var).grid(row=0, column=1, padx=(0, 10))
        ttk.Checkbutton(cap, text="Standing room", variable=self.standing_var).grid(row=0, column=2)
        ttk.Radiobutton(pf, text="Whole week (days, total, average)", variable=self.seat_week,
                        value=True).grid(row=1, column=0, sticky="w")
        ttk.Radiobutton(pf, text="Each ticked day on its own", variable=self.seat_week, value=False).grid(
            row=1, column=1, sticky="w", padx=(12, 0))
        cap.grid_configure(columnspan=2)
        wf = theme.Frame(sf)
        wf.grid(row=6, column=0, columnspan=2, sticky="w", pady=(4, 0))
        self.seat_window = tk.BooleanVar(value=False)
        ttk.Checkbutton(wf, text="Only trains between", variable=self.seat_window,
                        command=self._seat_window_changed).grid(row=0, column=0)
        self.seat_from, self.seat_to = tk.StringVar(value="07:00"), tk.StringVar(value="10:00")
        self.seat_from_box = ttk.Entry(wf, textvariable=self.seat_from, width=6)
        self.seat_from_box.grid(row=0, column=1, padx=4)
        ttk.Label(wf, text="and").grid(row=0, column=2)
        self.seat_to_box = ttk.Entry(wf, textvariable=self.seat_to, width=6)
        self.seat_to_box.grid(row=0, column=3, padx=4)
        af = self.seat_at_frame = theme.Frame(sf)
        af.grid(row=7, column=0, columnspan=2, sticky="ew", padx=(22, 0), pady=(2, 0))
        af.columnconfigure(1, weight=1)
        self.seat_dir = tk.StringVar(value="arriving")
        self.seat_dir_box = sdf = theme.Frame(af)
        sdf.grid(row=0, column=0, sticky="w")
        for i, k in enumerate(("arriving", "departing", "both")):
            ttk.Radiobutton(sdf, text=DIRECTIONS[k], variable=self.seat_dir, value=k).grid(row=0, column=i,
                                                                                         padx=(0, 6))
        self.seat_station = tk.StringVar(value="London Victoria")
        self.seat_station_box = ttk.Combobox(af, textvariable=self.seat_station, width=22, style="Suggest.TCombobox")
        self.seat_station_box.grid(row=0, column=1, sticky="ew", padx=(4, 0))
        Suggest(self.seat_station_box, self._station_names)
        self.seat_at_note = ttk.Label(sf, text=choices.JOURNEY_NOTE, style="Small.TLabel")
        self.seat_at_note.grid(row=7, column=0, columnspan=2, sticky="w", padx=(22, 0))
        ttk.Checkbutton(sf, text="Compare two timetables (original and updated XML + TRENT print)",
                        variable=self.two_plans, command=self._mode_changed).grid(row=8, column=0, columnspan=2,
                                                                                  sticky="w", pady=(4, 0))
        # beside the corridor's direction (its own row made Seats too tall for a 1366 x 768 laptop: LOW-138)
        ttk.Button(sf, text="Edit corridors...", command=self.edit_groups).grid(
            row=3, column=0, sticky="w", pady=1)
        self._stations: list = []
        self._headcode_groups: list = []
        self._load_groups()
        self._seat_window_changed()
        for v in (self.seat_kind, self.seat_window, self.seat_from, self.seat_to, self.journey_from,
                  self.journey_to, *self.seat_group.values()):
            v.trace_add("write", lambda *_a: self._update_name_hint())

    def _load_groups(self):
        """Fill the lists: headcode groups and stations from the XML, corridors from the editable list."""
        self._groups = choices.corridor_list()
        names = [g.name for g in self._groups]
        self.seat_boxes["Corridor"].configure(values=names)
        if self.seat_group["Corridor"].get() not in names:
            self.seat_group["Corridor"].set(names[0] if names else "")
        heads, built_in = choices.headcode_list(self._headcode_groups)
        self.seat_boxes["Service group"].configure(values=heads)
        self.seat_group["Service group"].set(choices.matching_group(heads, self.seat_group["Service group"].get()))
        self.seat_group_note.configure(text=choices.GROUP_NOTE)
        # compact layout (a short screen): the note is the group box's tooltip instead of a line of its own
        (self.seat_group_note.grid if built_in and not theme.COMPACT["on"] else self.seat_group_note.grid_remove)()
        self._group_tip.text = self.seat_group_note.cget("text") if built_in else ""
        stations = choices.station_list(self._stations, self._groups)
        for box in (self.seat_station_box, *self.journey_boxes):
            box.configure(values=stations)
        self._fill_corridor_dirs()

    def _fill_corridor_dirs(self):
        opts = choices.corridor_directions(getattr(self, "_groups", []), self.seat_group["Corridor"].get())
        if opts is None:
            self.corridor_dir_box.grid_remove()
            return
        for k, v in opts.items():                                        # 'Both directions', station names kept
            self.corridor_dir_radios[k].configure(text=v)
        if self.corridor_dir.get() not in opts:
            self.corridor_dir.set("both")
        self.corridor_dir_box.grid()

    def _corridor_dir_key(self) -> str:
        return self.corridor_dir.get() or "both"

    def _station_names(self):
        """The stations offered as you type: the XML's, else every station on the corridors."""
        return choices.station_list(self._stations, self._groups)

    def _seat_kind_changed(self):
        self.corridor_dir.set(self._corridor_dir_key())
        self._seat_window_changed()
        self._update_name_hint()

    def _seat_window_changed(self):
        from .seats import JOURNEY
        on = self.seat_window.get()
        journey = self.seat_kind.get() == JOURNEY
        for w in (self.seat_from_box, self.seat_to_box):
            w.state(["!disabled"] if on else ["disabled"])
        (self.seat_at_frame.grid_remove if journey else self.seat_at_frame.grid)()
        (self.seat_at_note.grid if journey else self.seat_at_note.grid_remove)()
        self.seat_station_box.state(["!disabled"] if on else ["disabled"])
        for rb in self.seat_dir_box.winfo_children():
            cast(Any, rb).state(["!disabled"] if on else ["disabled"])

    def _seat_direction_key(self) -> str:
        from .seats import DIRECTIONS
        return self.seat_dir.get() if self.seat_dir.get() in DIRECTIONS else "both"

    def edit_groups(self):
        """Settings > Corridors (read again here when they are saved there)."""
        self.app.open_settings("Corridors")

    def _task_picked(self, _event=None):
        mode = self.task_box.picked()
        if mode and mode != self.mode.get():
            self.mode.set(mode)
            self._mode_changed()
        self._task_shown()                      # a group heading chosen: show its first task

    def _task_shown(self):
        self.task_box.show(self.mode.get())

    def _mode_changed(self):
        from rstools.widgets import close_popups
        close_popups()                          # lists and tips of the last task's boxes
        mode = self.mode.get()
        look = choices.layout(mode, self.two_plans.get())
        shown = dict(look.boxes)
        for key, row in self.file_rows.items():
            lab = row[0]
            for w in row:
                (w.grid if key in shown else w.grid_remove)()
            if key in shown:
                lab.configure(text=shown[key])
        self.run_btn.configure(text=look.run_text)
        self._set_state(self.sel_frame, look.selection)
        # two stats packs are compared as they are: no days, operators or fleets to choose, so no card (C8)
        (self.sel_frame.grid if look.selection else self.sel_frame.grid_remove)()
        self.run_frame.grid_configure(pady=(8 if look.selection else 0, 0))   # level with the left cards
        if not look.days and look.selection:   # mileage: every date of the period is counted, not the day ticks
            for w in self.day_widgets:
                w.state(["disabled"])
        (self.fleet_note.grid if look.selection else self.fleet_note.grid_remove)()
        self._update_day_note()
        for w in (*self.output_radios, self.one_day_note):     # the workbook layout only applies to stats packs
            (w.grid if look.pack_outputs else w.grid_remove)()
        (self.cmp_frame.grid if look.compare else self.cmp_frame.grid_remove)()
        self._set_state(self.cmp_frame, look.compare)
        (self.units_frame.grid if look.units else self.units_frame.grid_remove)()
        (self.seats_frame.grid if look.seats else self.seats_frame.grid_remove)()
        (self.mileage_frame.grid if look.mileage else self.mileage_frame.grid_remove)()
        (self.opt_frame.grid if look.options else self.opt_frame.grid_remove)()
        if look.seats:
            self._load_groups()
        self._number_frames(look)
        self._update_name_hint()
        if not self.running:
            self.status.configure(text=READY)
        if mode != "packs":
            self._read_inputs()

    def _number_frames(self, look=None):
        """Number the frames shown, in order, with no gap for one hidden ('Options', or the days card)."""
        look = look or choices.layout(self.mode.get(), self.two_plans.get())
        for frame, key in ((self.in_frame, "input"), (self.opt_frame, "options"), (self.out_frame, "output"),
                           (self.sel_frame, "selection"), (self.run_frame, "run")):
            if key in look.titles:
                frame.configure(text=look.titles[key])

    def _set_state(self, widget, enabled: bool):
        for child in widget.winfo_children():
            if isinstance(child, Pills):
                child.set_enabled(enabled)
            elif isinstance(child, (ttk.Checkbutton, ttk.Button, ttk.Radiobutton)):
                child.state(["!disabled"] if enabled else ["disabled"])
            self._set_state(child, enabled)

    def _file_changed(self, key):
        kind = _kind(key)
        if kind in ("xml", "trent") and self.mode.get() != "packs":      # read once typing in the box pauses
            debounce(self, f"read_{kind}", 400, lambda: self._read_inputs(only=kind))
        self._update_name_hint()

    def _update_name_hint(self):
        """Show the name the output will get if the name box is left blank."""
        self.name_hint.configure(text=choices.name_hint(
            self.mode.get(), self._prints, {k: v.get() for k, v in self.vars.items()},
            [d for d, v in enumerate(self.day_vars) if v.get()], self._mileage_state(), self._seat_state()))

    def _browse(self, key):
        cur = self.vars[key].get().strip() or self.vars.get(key.replace("_b", "_a"), tk.StringVar()).get().strip()
        cur = (_split(cur) or [""])[0]
        start = os.path.dirname(cur) if cur else (self._last_dir or None)
        title = "Choose the " + file_label(self.file_rows[key][0].cget("text"))
        if _kind(key) == "trent":                   # one or more prints (TLGN: one per day type)
            ps = filedialog.askopenfilenames(parent=self, title=title, filetypes=FILETYPES["trent"], initialdir=start)
            if ps:
                self._last_dir = os.path.dirname(ps[0])
                self.vars[key].set(" ; ".join(os.path.normpath(p) for p in ps))
            return
        p = filedialog.askopenfilename(parent=self, title=title, filetypes=FILETYPES[_kind(key)], initialdir=start)
        if p:
            self._last_dir = os.path.dirname(p)
            self.vars[key].set(os.path.normpath(p))

    def _browse_dir(self):
        from rstools.fsutil import output_folder
        p = filedialog.askdirectory(parent=self, title="Choose the output folder",
                                    initialdir=output_folder(self.out_dir.get()))
        if p:
            self.out_dir.set(os.path.normpath(p))

    def edit_fleet(self):
        self.app.open_settings("Fleet data")

    def _fmt_changed(self):
        self.fmt_hint.configure(text=choices.fmt_hint(self.fmt_var.get()))

    def _days_changed(self):
        self._update_day_note()
        self._update_name_hint()

    def _set_days(self, pick):
        for d, v in enumerate(self.day_vars):
            v.set(pick(d))
        self._update_day_note()
        self._update_name_hint()

    def _set_fleets(self, on: bool):
        for f, v in self.fleet_vars.items():
            if self.fleet_info.get(f, ("", True))[1]:
                v.set(on)
        for op in self.op_vars:
            self.op_vars[op].set(on)

    def _set_operator(self, op):
        on = self.op_vars[op].get()
        for f, (fop, present) in self.fleet_info.items():
            if fop == op and present and f.upper() != "MAINT":
                self.fleet_vars[f].set(on)

    # ---------------------------------------------- reading the inputs
    def _paths(self, kind):
        """Files of a kind, one list per box."""
        return choices.box_paths(self.mode.get(), self.two_plans.get(), {k: v.get() for k, v in self.vars.items()},
                                 kind)

    def _read_inputs(self, only=None):
        """Read the TRENT print(s) / XML(s) in the background to list fleets and days."""
        for kind in ("trent", "xml"):
            if only and kind != only:
                continue
            paths = self._paths(kind)
            self._tokens[kind] += 1
            token = self._tokens[kind]
            if not paths:
                self.q.put(("inputs", kind, token, None, None))
                continue
            if kind == "trent":
                self.fleet_note.configure(text="Reading the TRENT print...")
            self.app.pump.start(self._read_worker, kind, token, paths)
            self.app.pump.kick()

    def _read_worker(self, kind, token, paths):
        try:
            result = choices.read_trents(paths) if kind == "trent" else choices.read_xmls(paths)
            self.q.put(("inputs", kind, token, result, None))
        except Exception as exc:
            self.q.put(("inputs", kind, token, None, str(exc)))

    def _inputs_read(self, kind, result, error):
        if kind == "xml":
            self.xml_days = result[0] if result and not error else None
            self._headcode_groups, self._stations = (result[1], result[2]) if result and not error else ([], [])
            self._load_groups()
            for start in (result[3] if result and not error and len(result) > 3 else []):
                self.after(200, lambda st=start: self.app.rules_reminder(st))  # type: ignore[misc]
            if error:
                self._append(f"XML: {error}", "error")
        else:
            self._prints = []
            if error:
                self.print_days = None
                self._show_fleets()
                self.fleet_note.configure(text=error)
                self._append(f"TRENT print: {error}", "error")
            elif result is None:
                self.print_days = None
                self._show_fleets()
            else:
                fleets, days, self._prints = result
                self.print_days = days
                self._show_fleets(fleets)
                self._fill_months()
        self._update_day_note()
        self._update_name_hint()

    def _show_fleets(self, found: "Counter | None" = None):
        """One row per operator: its fleets from the fleet table, plus any others in the print.
        Fleets not in the TRENT print are greyed out (choices.fleet_list)."""
        previous = {f: v.get() for f, v in self.fleet_vars.items()}
        listing = choices.fleet_list(found, previous, self._saved_fleets)
        if listing.key == getattr(self, "_fleet_key", None):
            return                                  # the same tick boxes: nothing is rebuilt (or flickers)
        self._fleet_key = listing.key
        self.fleet_info = listing.info
        new_vars = {}
        chips = []
        for op, label, rows in listing.groups:
            chips.append(Pill(label, self.op_vars[op], command=partial(self._set_operator, op), bold=True,
                              line=True, indent=0))
            for j, row in enumerate(rows):
                v = self.fleet_vars.get(row.fleet) or tk.BooleanVar()
                v.set(row.ticked)
                chips.append(Pill(row.fleet, v, line=not j, indent=18, group="fleet", keep_off=not row.present,
                                  tip=FLEET_TIP))
                new_vars[row.fleet] = v
        self.fleet_frame.set_items(chips)
        self.fleet_vars = new_vars
        self.fleet_note.configure(text=listing.note)        # (no print yet: the fleets list's tooltip says it)
        if self.mode.get() == "packs":
            self._set_state(self.sel_frame, False)

    def _update_day_note(self):
        text, info = choices.day_note(self.mode.get(), [d for d, v in enumerate(self.day_vars) if v.get()],
                                      self.print_days, self.xml_days)
        self.day_note.configure(text=text, style="Small.TLabel" if info else "Warn.TLabel")

    # ------------------------------------------------------------ settings
    def _load_settings(self):
        self._last_dir = ""
        self._saved_fleets = {}
        try:
            with open(_settings_path(), encoding="utf-8") as fh:
                s = json.load(fh)
            if isinstance(s, dict):
                self._apply_settings(s)
        except (OSError, ValueError, TypeError, AttributeError):
            pass                       # missing or damaged settings: start with the defaults

    def _apply_settings(self, s: dict):
        """Settings read back (choices.normalise checks each value; what is missing keeps what the tab shows)."""
        st = choices.normalise(s, self._state())
        self.mode.set(st["mode"])
        self.output.set(st["output"])
        self.out_dir.set(st["output_dir"])
        self._last_dir = st["last_dir"]
        for d, v in enumerate(self.day_vars):
            v.set(d in st["days"])
        for op, on in st["operators"].items():
            if op in self.op_vars:
                self.op_vars[op].set(on)
        self._saved_fleets = dict(st["fleets"])
        for k, on in st["compare"].items():
            self.cmp_vars[k].set(on)
        for k, on in st["unit_reports"].items():
            self.unit_vars[k].set(on)
        self.unit_period.set(st["unit_period"])
        self.unit_possible.set(st["unit_possible"])
        self.wash_carry.set(st["wash_carry"])
        self.possible_box.set(dict(UNIT_POSSIBLE)[self.unit_possible.get()])
        self.two_plans.set(st["two_plans"])
        seats = st["seats"]
        if isinstance(s.get("seats"), dict):
            self.seat_kind.set(seats["kind"])
            for kind, var in self.seat_group.items():
                var.set(seats["groups"][kind])
            self.corridor_dir.set(seats["corridor_dir"])
            self._fill_corridor_dirs()
            self.journey_from.set(seats["journey"][0])
            self.journey_to.set(seats["journey"][1])
            self.seat_week.set(seats["week"])
            self.seating_var.set(seats["seating"])
            self.standing_var.set(seats["standing"])
            self.seat_window.set(seats["window"])
            self.seat_from.set(seats["from"])
            self.seat_to.set(seats["to"])
            self.seat_station.set(seats["station"])
            self.seat_dir.set(seats["direction"])
            self._seat_window_changed()
        if isinstance(s.get("mileage"), dict):
            mileage = st["mileage"]
            for key, var in (("month", self.mileage_month), ("from", self.mileage_from), ("to", self.mileage_to)):
                var.set(mileage[key])
            self.mileage_kind.set(mileage["kind"])          # after the boxes, whose typing picks a kind
        if s.get("fmt") in dict(choices.FORMATS):
            self.fmt_var.set(st["fmt"])
            self._fmt_changed()
        self.flag_var.set(st["flag_on"])
        if st["flag_on"]:
            self.flag_miles.set(f"{float(st['flag_miles']):g}")

    def _state(self) -> dict:
        """The tab's choices as the shared rules take them (rstools.statspack.choices)."""
        return {"mode": self.mode.get(), "files": {k: v.get() for k, v in self.vars.items()},
                "output": self.output.get(), "fmt": self.fmt_var.get(), "output_dir": self.out_dir.get(),
                "output_name": self.out_name.get(), "last_dir": self._last_dir,
                "days": [d for d, v in enumerate(self.day_vars) if v.get()],
                "operators": {op: v.get() for op, v in self.op_vars.items()}, "fleets": dict(self._saved_fleets),
                "compare": {k: v.get() for k, v in self.cmp_vars.items()}, "flag_on": self.flag_var.get(),
                "flag_miles": self.flag_miles.get(), "unit_reports": {k: v.get() for k, v in self.unit_vars.items()},
                "unit_period": self.unit_period.get(), "unit_possible": self.unit_possible.get(),
                "wash_carry": self.wash_carry.get(), "two_plans": self.two_plans.get(),
                "seats": {"kind": self.seat_kind.get(), "groups": {k: v.get() for k, v in self.seat_group.items()},
                          "corridor_dir": self.corridor_dir.get(),
                          "journey": [self.journey_from.get(), self.journey_to.get()], "week": self.seat_week.get(),
                          "window": self.seat_window.get(), "from": self.seat_from.get(), "to": self.seat_to.get(),
                          "station": self.seat_station.get(), "direction": self.seat_dir.get(),
                          "seating": self.seating_var.get(), "standing": self.standing_var.get()},
                "mileage": {"kind": self.mileage_kind.get(), "month": self.mileage_month.get(),
                            "from": self.mileage_from.get(), "to": self.mileage_to.get()}}

    def _fleets_ticked(self):
        return choices.chosen_fleets(self.fleet_info, {f: v.get() for f, v in self.fleet_vars.items()})

    def clear_inputs(self):
        """Settings > Clear remembered inputs: files, folder, name, groups, corridors, stations, times, fleets and
        mileage dates back to empty or their defaults; the task and the options (output, format, tick boxes) kept."""
        st = choices.cleared(self._state())
        for k, var in self.vars.items():
            var.set(st["files"][k])
        self.out_dir.set("")
        self.out_name.set("")
        for kind, var in self.seat_group.items():
            var.set(st["seats"]["groups"][kind])
        self.journey_from.set("")
        self.journey_to.set("")
        for var in (self.mileage_month, self.mileage_from, self.mileage_to):
            var.set("")
        self.seat_station.set(st["seats"]["station"])
        self.seat_from.set(st["seats"]["from"])
        self.seat_to.set(st["seats"]["to"])
        self._last_dir = ""
        self._saved_fleets = {}
        for f, v in self.fleet_vars.items():
            v.set(f.upper() != "MAINT" and self.fleet_info.get(f, ("", True))[1])
        for v in self.day_vars:
            v.set(True)
        self.month_box.configure(values=[])     # the months of the TRENT print that was in the box
        self._save_settings()

    def _save_settings(self):
        shown = {f: v.get() for f, v in self.fleet_vars.items() if self.fleet_info.get(f, ("", True))[1]}
        write_json(_settings_path(), choices.settings_of(self._state(), shown))

    # ------------------------------------------------------------ saved comparisons
    def get_state(self) -> dict:
        return choices.saved_state(self._state())

    def _mileage_state(self) -> dict:
        return choices.mileage_state(self._state())

    def pack_state(self) -> dict:
        """The days, operators, fleets, unit reports and mileage flag chosen here, for Live View to compare what this
        tab's reports would (rstools.live.adapters._pack_options)."""
        return choices.pack_state(self._state(), self._fleets_ticked())

    def _seat_state(self) -> dict:
        return choices.seat_state(self._state())

    def set_state(self, s: dict):
        self._apply_settings(s)
        self._mode_changed()
        for k, v in (s.get("files") or {}).items():
            if k in self.vars and isinstance(v, str):
                self.vars[k].set(v)
        self.out_name.set(s.get("output_name", "") if isinstance(s.get("output_name"), str) else "")

    def files_in_state(self, s: dict) -> list:
        return choices.files_in_state(s)

    # ---------------------------------------------------------------- log
    def _append(self, msg, tag=None):
        self.log.configure(state="normal")
        self.log.insert("end", msg + "\n", (tag,) if tag else ())
        self.log.see("end")
        self.log.configure(state="disabled")

    def _open_outputs(self):
        self.app.open_outputs(self.outputs, force=True)

    # ---------------------------------------------------------------- run
    def _flag_threshold(self):
        """The mileage-increase threshold, or None when flagging is off / the box is not a number."""
        return choices.flag_threshold(self.flag_var.get(), self.flag_miles.get())

    def run(self):
        """Start the selected run (Run button, F5 or Ctrl+Enter)."""
        if self.running:
            return
        state = self._state()
        fleets = self._fleets_ticked()
        problem = choices.check(state, fleets, "before")
        if problem:
            return messagebox.showwarning(TITLE, problem, parent=self)
        if not folder_ready(self, TITLE, state["output_dir"].strip().strip('"')):    # a missing one offered (C16)
            return
        problem = choices.check(state, fleets, "after")
        if problem:
            return messagebox.showwarning(TITLE, problem, parent=self)
        files, opts, extra = choices.run_args(state, fleets)
        mode = state["mode"]
        for kind, path in choices.recent_files(state):
            self.app.add_recent(kind, path)
        self._save_settings()
        self.app.save_app_settings()
        self.running = True
        self.outputs = []
        for button in (self.open_btn, self.dir_btn, self.run_btn):
            button.state(["disabled"])
        self.log.configure(state="normal")
        self.log.delete("1.0", "end")
        self.log.configure(state="disabled")
        self.progress.begin()
        self._started = time.monotonic()
        self.app.set_busy(True)
        self.app.pump.start(self._work, mode, files, opts, extra)
        self.app.pump.kick()

    def _work(self, mode, files, opts, extra):
        """Runs in a helper thread: uses only its arguments (Tk variables are read in run())."""
        def progress(f, m):
            self.q.put(("prog", f, m))

        def log(m, tag=None):
            self.q.put(("log", m, tag))
        try:
            from .engine import run_task
            outs, warnings, summary = run_task(mode, files, opts, extra, _version(), progress, log,
                                               lambda flagged: self.q.put(("missing_days", flagged)))
            for msg in warnings:
                log("WARNING: " + msg, "warn")
            self.q.put(("done", outs, warnings, summary))
        except StatsPackError as exc:
            self.q.put(("error", str(exc)))
        except Exception as exc:
            self.q.put(("error", errorlog.describe(exc)))

    def stop_run(self, _event=None):
        """Stop the running task at its next step (Stop button or Esc)."""
        if getattr(self, "running", False) and not self.q.stopping:
            self.q.stop()
            self.stop_btn.state(["disabled"])
            self.status.configure(text="Stopping...")
        return "break"

    def _finish(self, ok: bool):
        self.running = False
        self.app.set_busy(False)
        self.run_btn.state(["!disabled"])
        self.status.configure(text=("Finished in " + duration(time.monotonic() - self._started) if ok else FAILED))

    def _poll(self):
        try:
            while True:
                item = self.q.get_nowait()
                kind = item[0]
                if kind == "prog":
                    self.progress.set(item[1], item[2])
                elif kind == "log":
                    self._append(item[1], item[2])
                elif kind == "inputs":
                    _k, what, token, result, error = item
                    if token == self._tokens[what]:
                        self._inputs_read(what, result, error)
                elif kind == "missing_days":
                    for m in item[1]:
                        self._append("MISSING DAY: " + m, "warn")
                    messagebox.showwarning(TITLE, choices.missing_days_text(item[1]), parent=self)
                elif kind == "done":
                    _k, outs, warnings, summary = item
                    self._finish(True)
                    self.outputs = outs
                    self.app.open_outputs(outs)
                    self.progress.finish()
                    self._append(summary, "ok")
                    for p in outs:
                        self._append(f"Saved: {p}", "ok")
                    if outs:
                        self.open_btn.state(["!disabled"])
                        self.dir_btn.state(["!disabled"])
                    note = f"\n\n{plural(len(warnings), 'warning')} - see the log." if warnings else ""
                    from rstools.fsutil import excel_warning
                    long_warn = excel_warning(outs)
                    if long_warn:
                        self._append("WARNING: " + long_warn, "warn")
                        note += f"\n\n{long_warn}"
                    self.app.notify_done("Stats Pack finished", summary)
                    finished_box(self.app, TITLE, f"{summary}\n\n" + "\n".join(outs) + note, parent=self,
                                 warn=bool(note))
                elif kind == "stopped":
                    self._finish(False)
                    self.status.configure(text=STOPPED)
                    self._append("Stopped - nothing was saved.", "warn")
                elif kind == "error":
                    self._finish(False)
                    self._append("ERROR: " + item[1], "error")
                    self.app.notify_done("Stats Pack failed", (item[1].splitlines() or ["Failed"])[0], False)
                    failed_box(self.app, TITLE, item[1], parent=self)
        except queue.Empty:
            pass
