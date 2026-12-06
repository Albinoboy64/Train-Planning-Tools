"""'Timing Tools' tab of the Train Planning Tools window."""
from __future__ import annotations

import json
import os
import queue
import time
import tkinter as tk
from typing import Any, Dict
from tkinter import ttk, filedialog, messagebox

from rstools import theme, icons
from rstools.widgets import (FAILED, READY, STOPPED, Pill, Pills, Placeholder, box_of, Progress, TaskBox, Tooltip,
                             debounce, drop_cue, folder_ready, duration, local_folder_box, log_box)
from rstools.branding import APP_NAME
from rstools.notify import failed_box, finished_box
from rstools.naming import file_label, output_stem, plural
from rstools.fsutil import output_folder, write_json

from .engine import run

TITLE = f"{APP_NAME} - Timing Tools"
# the tab's tasks, boxes and words are the shared rules' (rstools.timetable.choices), used by the Qt window too
from .choices import (ASSOC, ASSOC_BOXES, EXTS, MODE_TEXT, MULTI, S4, SEP, SIDES, SPECIAL,  # noqa: E402,F401
                      TASK_GROUPS)
from .choices import FILETYPES as _FT, LI as _LI, PR as _PR, PV as _PV, XL as _XL  # noqa: E402,F401
from . import choices  # noqa: E402
from rstools.fsutil import split_paths  # noqa: E402  (the files in one box)

_settings_path = choices.settings_path


class TimetableTab(ttk.Frame):
    def __init__(self, master, app):
        super().__init__(master, padding=(12, 8, 12, 10))
        self.app = app
        from rstools.cancel import StopQueue
        self.q: StopQueue = StopQueue()
        self.running = False
        self.outputs = []
        self._started = 0.0
        self._dnd = ""
        self._last_dir = ""
        self._build()
        self._load_settings()
        self._mode_changed()
        app.pump.add(self.q, self._poll, lambda: self.running)

    # ------------------------------------------------------------------ UI
    def _build(self):
        self.columnconfigure(0, weight=1, minsize=520)
        self.columnconfigure(1, weight=1, minsize=470)
        self.rowconfigure(2, weight=1)
        left, right = theme.Frame(self), theme.Frame(self)
        left.grid(row=2, column=0, sticky="nsew", padx=(0, 8))
        right.grid(row=2, column=1, sticky="nsew")
        left.columnconfigure(0, weight=1)
        right.columnconfigure(0, weight=1)
        right.rowconfigure(0, weight=1)

        self.mode = tk.StringVar(value="timetables")
        task = theme.Frame(left)                           # the task: one drop-down; only its inputs are shown below
        task.grid(row=0, column=0, sticky="ew", pady=(0, 6))
        task.columnconfigure(1, weight=1)
        ttk.Label(task, text="Task:", font="AppBold").grid(row=0, column=0, padx=(0, 6))
        self.task_box = TaskBox(task, TASK_GROUPS)
        self.task_box.grid(row=0, column=1, sticky="ew")
        self.task_box.bind("<<ComboboxSelected>>", self._task_picked)
        self.mode.trace_add("write", lambda *_a: self._task_shown())
        mf = self.cmp_frame = ttk.LabelFrame(left, text="1. Input", padding=8)
        mf.grid(row=1, column=0, sticky="ew")
        mf.columnconfigure(1, weight=1)
        self.vars = {"a": tk.StringVar(), "b": tk.StringVar()}
        self.rows, self.clear_btns = {}, {}
        for r, key in enumerate(self.vars, start=1):
            side = r - 1
            lab = ttk.Label(mf, text="")
            box = self.app.file_box(mf, self.vars[key], f"tt_{key}",          # this task's file types only
                                    exts=lambda side=side: EXTS[self._cmp_mode()][side])
            box.bind("<FocusIn>", lambda _e: self._pick_section("compare"), add="+")
            btn = ttk.Button(mf, text="Browse...", command=lambda k=key: self._browse(k))  # type: ignore[misc]
            pad = 2
            lab.grid(row=r, column=0, sticky="w", padx=(0, 4), pady=pad)
            box.grid(row=r, column=1, sticky="ew", padx=4, pady=pad)
            btn.grid(row=r, column=2, pady=pad)
            self.rows[key] = (lab, box, btn)
            clear = ttk.Button(mf, text="Clear", width=6, command=lambda k=key: self.vars[k].set(""))  # type: ignore[misc]
            clear.grid(row=r, column=3, padx=(4, 0), pady=pad)
            self.clear_btns[key] = clear
            self.vars[key].trace_add("write", lambda *_a: self._update_name_hint())
        self.swap_btn = ttk.Button(mf, text="Swap the two files", command=self._swap)     # (as Stock Tools)
        self.swap_btn.grid(row=3, column=1, sticky="w", padx=4, pady=(2, 0))
        self.pax_var = tk.BooleanVar(value=False)
        self.pax_cb = ttk.Checkbutton(mf, text=choices.PAX_TEXT, variable=self.pax_var)
        self.pax_cb.grid(row=6, column=0, columnspan=4, sticky="w", pady=(4, 0))
        self.hl_var = tk.BooleanVar(value=False)
        self.hl_cb = ttk.Checkbutton(mf, text=choices.HL_TEXT, variable=self.hl_var)
        self.hl_cb.grid(row=7, column=0, columnspan=4, sticky="w", pady=(4, 0))
        Tooltip(self.hl_cb, choices.HL_TIP)
        Tooltip(self.pax_cb, choices.PAX_TIP)

        self._cmp_widgets = [w for w in mf.grid_slaves() if int(w.grid_info()["row"]) >= 1]

        # --- utilities: the Section 4 possession check (Attune XML + Network Rail's Section 4 PDFs)
        uf = self.util_frame = ttk.LabelFrame(left, text="1. Input", padding=8)
        uf.grid(row=1, column=0, sticky="ew")
        uf.columnconfigure(1, weight=1)
        self.s4_vars = {"xml": tk.StringVar(), "pdf": tk.StringVar(), "vpt": tk.StringVar(),
                        "others": tk.StringVar()}
        self.s4_boxes = {}
        for r, (key, text, btn_text) in enumerate(choices.S4_BOXES, start=1):
            pad = 2
            ttk.Label(uf, text=text).grid(row=r, column=0, sticky="w", pady=pad)
            box = self.app.file_box(uf, self.s4_vars[key], f"s4_{key}")
            box.grid(row=r, column=1, sticky="ew", padx=4, pady=pad)
            box.bind("<FocusIn>", lambda _e: self._pick_section("util"), add="+")
            self.s4_boxes[key] = box
            ttk.Button(uf, text=btn_text, command=lambda k=key: self._browse_s4(k)).grid(row=r, column=2, pady=pad)  # type: ignore[misc]
            if key in choices.S4_CLEARABLE:
                ttk.Button(uf, text="Clear", width=6, command=lambda k=key: self.s4_vars[k].set("")).grid(  # type: ignore[misc]
                    row=r, column=3, padx=(4, 0), pady=2)
            self.s4_vars[key].trace_add("write", lambda *_a: self._update_name_hint())
        self.s4_set = theme.collapse_empty(ttk.Label(uf, text="", style="Small.TLabel", wraplength=480,
                                                     justify="left"))
        self.s4_set.grid(row=5, column=0, columnspan=4, sticky="w", pady=(4, 0))
        self.s4_vars["pdf"].trace_add("write", lambda *_a: debounce(self, "rules", 400, self.show_rule_set))
        self.show_rule_set()
        self._last_cmp = "timetables"

        # --- the associations check: the tracker (base), the new timetable's Attune XML and VPT
        af = self.assoc_frame = ttk.LabelFrame(left, text="1. Input", padding=8)
        af.grid(row=1, column=0, sticky="ew")
        af.columnconfigure(1, weight=1)
        self.as_vars = {key: tk.StringVar() for key, *_r in ASSOC_BOXES}
        for r, (key, text, exts, _ft) in enumerate(ASSOC_BOXES, start=1):
            ttk.Label(af, text=text).grid(row=r, column=0, sticky="w", pady=2)
            box = self.app.file_box(af, self.as_vars[key], f"as_{key}", exts=lambda e=exts: e)
            box.grid(row=r, column=1, sticky="ew", padx=4, pady=2)
            ttk.Button(af, text="Browse...", command=lambda k=key: self._browse_assoc(k)).grid(row=r, column=2,  # type: ignore[misc]
                                                                                              pady=2)
            self.as_vars[key].trace_add("write", lambda *_a: self._update_name_hint())
        ttk.Label(af, text=choices.ASSOC_NOTE, style="Small.TLabel",
                  wraplength=480, justify="left").grid(row=4, column=0, columnspan=3, sticky="w", pady=(4, 0))

        of = ttk.LabelFrame(left, text="2. Output", padding=8)
        of.grid(row=2, column=0, sticky="ew", pady=(8, 0))
        of.columnconfigure(1, weight=1)
        ttk.Label(of, text="Save to folder:").grid(row=0, column=0, sticky="w")
        self.out_dir = tk.StringVar()
        out_box = local_folder_box(ttk.Entry(of, textvariable=self.out_dir), self.out_dir)
        out_box.grid(row=0, column=1, sticky="ew", padx=4)
        Placeholder(out_box, "Downloads")
        ttk.Button(of, text="Browse...", command=self._browse_dir).grid(row=0, column=2)
        ttk.Label(of, text="Output name:").grid(row=1, column=0, sticky="w", pady=(6, 0))
        self.out_name = tk.StringVar()
        name_box = ttk.Entry(of, textvariable=self.out_name)
        name_box.grid(row=1, column=1, sticky="ew", padx=4, pady=(6, 0))
        self.name_hint = Placeholder(name_box)          # the name the output gets if the box is left blank
        fmt_lbl = ttk.Label(of, text="Save as:")         # the formats line up with the boxes above
        fmt_lbl.grid(row=3, column=0, sticky="w", pady=(6, 0))
        self.fmt_var = tk.StringVar(value="xlsx")
        fmts = Pills(of, [Pill(text, self.fmt_var, key)
                          for key, text in (("xlsx", "Excel"), ("pdf", "PDF"), ("docx", "Word"))])
        fmts.grid(row=3, column=1, sticky="w", padx=4, pady=(6, 0))
        self.fmt_row = (fmt_lbl, fmts)

        rf = ttk.LabelFrame(right, text="3. Run", padding=8)
        rf.grid(row=0, column=0, sticky="nsew")
        rf.columnconfigure(0, weight=1)
        rf.rowconfigure(2, weight=1)
        top = theme.Frame(rf)
        top.grid(row=0, column=0, sticky="ew")
        top.columnconfigure(1, weight=1)
        self.run_btn = ttk.Button(top, text="Compare timetables", style="Run.TButton", command=self.run)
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
        self.open_btn = ttk.Button(ob, text="Open output", state="disabled",
                                   command=lambda: self.app.open_outputs(self.outputs, force=True))
        self.open_btn.grid(row=0, column=0)
        self.dir_btn = ttk.Button(ob, text="Open folder", state="disabled",
                                  command=lambda: self.app.open_outputs([os.path.dirname(self.outputs[0])],
                                                                        force=True))
        self.dir_btn.grid(row=0, column=1, padx=6)
        ttk.Checkbutton(ob, text="Open when finished", variable=self.app.open_var).grid(row=0, column=2,
                                                                                      padx=(12, 0))

    # ---------------------------------------------------- drag and drop
    def enable_drag_and_drop(self, dnd_files: str):
        self._dnd = dnd_files
        self._add_drop_target(self)

    def _add_drop_target(self, widget, util=False):
        if not self._dnd or isinstance(widget, tk.Text):
            return
        util = util or widget is self.util_frame
        box = box_of(widget)
        key = next((k for k, row in self.rows.items() if box in row), None)          # a box's whole row
        try:
            widget.drop_target_register(self._dnd)
            widget.dnd_bind("<<Drop>>", lambda e, k=key, u=util: self._on_drop(e, k, u))
        except (tk.TclError, AttributeError):
            return
        drop_cue(widget, self.rows.get(key) if key else None)
        for child in widget.winfo_children():
            self._add_drop_target(child, util)

    def _on_drop(self, event, key=None, util=False):
        from rstools.dropping import expand_folders
        paths = [os.path.normpath(p) for p in expand_folders(self.tk.splitlist(event.data))]    # a folder: its files
        route = choices.drop_route(paths, self.mode.get(), util)
        if route == "assoc":
            self.place_associations(paths)
        elif route == "s4":
            self.place_section4(paths)
        elif route == "pdfs":
            def sniff():                           # opening PDFs takes a moment: not on the window's thread
                self.q.put(("dropped", paths, key, choices.all_section4(paths)))
            self.app.pump.start(sniff)
            self.app.pump.kick()
        else:
            self.place_files(paths, key)
        return event.action

    def place_section4(self, paths):
        """The Attune XML and Section 4 PDFs into the Section 4 check's boxes."""
        placed = choices.place_section4(paths, {k: v.get() for k, v in self.s4_vars.items()})
        if placed.warning:
            messagebox.showwarning(TITLE, placed.warning, parent=self)
            return
        self._set_mode(S4)
        for k, text in placed.files.items():
            self.s4_vars[k].set(text)

    def place_associations(self, paths):
        """The tracker, the Attune XML and the VPT into the associations check's boxes."""
        placed = choices.place_associations(paths)
        if placed.warning:
            messagebox.showwarning(TITLE, placed.warning, parent=self)
            return
        for k, text in placed.files.items():
            self.as_vars[k].set(text)
        self._set_mode(ASSOC)

    def place_files(self, paths, key=None):
        """Put dropped files in the right boxes, switching the comparison type when the files say so."""
        if not any(p.lower().endswith(_PR + _LI + (".vpt",)) for p in paths):
            messagebox.showwarning(TITLE, choices.FILES_DROP, parent=self)
            return
        self._pick_section("compare")
        placed = choices.place_files(paths, self.mode.get(), {k: v.get() for k, v in self.vars.items()}, key)
        if placed.warning:
            messagebox.showwarning(TITLE, placed.warning, parent=self)
            return
        self._set_mode(placed.mode)
        for k, text in placed.files.items():
            self.vars[k].set(text)
        if placed.status:
            self.status.configure(text=placed.status)

    def _split_older_newer(self, paths):
        """Dropped files of two versions (choices.place_files: the older half the originals)."""
        for k, text in choices._older_newer(paths, {k: v.get() for k, v in self.vars.items()}).items():
            self.vars[k].set(text)

    @staticmethod
    def _join(existing: str, new) -> str:
        return choices.join(existing, list(new))

    # ------------------------------------------------------------ helpers
    def _set_mode(self, mode):
        if mode != self.mode.get():
            self.mode.set(mode)
            self._mode_changed()

    def show_rule_set(self):
        """Say which Section 4 rules the check will use: the PDFs chosen, else the rule set in use."""
        self.s4_set.configure(text=choices.rule_set_text(self.s4_vars["pdf"].get()))

    def _cmp_mode(self) -> str:
        """The comparison chosen in the Timetable comparison section (kept while the Section 4 check is on)."""
        mode = self.mode.get()
        return mode if mode in MODE_TEXT else self._last_cmp

    def _pick_section(self, section: str):
        if section == "util" and self.mode.get() != S4:
            self._set_mode(S4)
        elif section == "compare" and self.mode.get() in SPECIAL:
            self._set_mode(self._last_cmp)

    def _mode_changed(self):
        from rstools.widgets import close_popups
        close_popups()                          # lists and tips of the last task's boxes
        mode = self.mode.get()
        look = choices.layout(mode, self._last_cmp)
        (self.util_frame.grid if look.section == "s4" else self.util_frame.grid_remove)()
        (self.assoc_frame.grid if look.section == "assoc" else self.assoc_frame.grid_remove)()
        for fmt in self.fmt_row:
            (fmt.grid if look.formats else fmt.grid_remove)()      # a tracker: Excel only
        for w in self._cmp_widgets:
            (w.grid if look.section == "compare" else w.grid_remove)()
        self._task_shown()
        if mode not in SPECIAL:
            self._last_cmp = mode
        cmp = look.cmp                               # the comparison section keeps its own choice
        for side, key in enumerate(("a", "b")):
            self.rows[key][0].configure(text=look.labels[side])
            many = look.multi[side]
            self.rows[key][2].configure(text="Add..." if many else "Browse...")   # several prints: each adds
            icons.refresh_button(self.rows[key][2])
            (self.clear_btns[key].grid if many else self.clear_btns[key].grid_remove)()
            current = self.vars[key].get()
            if current and not choices.fits(cmp, side, current):
                self.vars[key].set("")
        (self.pax_cb.grid if look.pax else self.pax_cb.grid_remove)()
        if look.section == "compare" and not look.swap:     # different kinds of file: no swapping (B3)
            self.swap_btn.grid_remove()
        (self.hl_cb.grid if look.highlight else self.hl_cb.grid_remove)()
        self.run_btn.configure(text=look.run_text)
        if not self.running:
            self.status.configure(text=READY)
        self._update_name_hint()

    def _task_picked(self, _event=None):
        mode = self.task_box.picked()
        if mode:
            self._set_mode(mode)
        self._task_shown()                      # a group heading chosen: show its first task

    def _task_shown(self):
        self.task_box.show(self.mode.get())

    def _update_name_hint(self):
        self.name_hint.configure(text=choices.name_hint(self.mode.get(), self.vars["a"].get(), self.vars["b"].get(),
                                                        self.s4_vars["xml"].get(), self.as_vars["xml"].get()))

    def _browse(self, key):
        self._pick_section("compare")
        mode = self.mode.get()
        start = os.path.dirname(split_paths(self.vars[key].get())[0]) if self.vars[key].get().strip() else \
            self._last_dir
        side = 0 if key == "a" else 1
        chosen: Any
        kw: Dict[str, Any] = dict(parent=self, title="Choose the " + file_label(SIDES[mode][side]),
                                  filetypes=_FT[EXTS[mode][side]], initialdir=start or None)
        if MULTI.get(mode, (False, False))[side]:          # added to the prints already in the box
            chosen = filedialog.askopenfilenames(**kw)
            if chosen:
                self.vars[key].set(self._join(self.vars[key].get(), (os.path.normpath(p) for p in chosen)))
                self._last_dir = os.path.dirname(chosen[0])
        else:
            chosen = filedialog.askopenfilename(**kw)
            if chosen:
                self.vars[key].set(os.path.normpath(chosen))
                self._last_dir = os.path.dirname(chosen)

    def _browse_s4(self, key):
        chosen: Any
        start = self._last_dir or None
        if key == "xml":
            chosen = filedialog.askopenfilename(parent=self, title="Choose the Attune XML", initialdir=start,
                                                filetypes=[("Attune diagram XML", "*.xml"), ("All files", "*.*")])
            if chosen:
                self.s4_vars["xml"].set(os.path.normpath(chosen))
                self._last_dir = os.path.dirname(chosen)
        elif key in ("vpt", "others"):
            many = key == "others"
            ask = filedialog.askopenfilenames if many else filedialog.askopenfilename
            from rstools.dropping import filetypes
            kinds = (("Attune VPT export", ".vpt"),) + ((("Attune F3 print", ".pdf", ".docx", ".docm"),) if many
                                                        else ())
            chosen = ask(parent=self, title="Choose other operators' VPTs (preferred) or F3 prints" if many
                         else "Choose the GTR VPT", initialdir=start, filetypes=filetypes(*kinds))
            if chosen:
                paths = [os.path.normpath(p) for p in (chosen if many else [chosen])]
                self.s4_vars[key].set(self._join(self.s4_vars[key].get(), paths) if many else paths[0])
                self._last_dir = os.path.dirname(paths[0])
        else:
            chosen = filedialog.askopenfilenames(parent=self, title="Choose the Section 4 PDFs", initialdir=start,
                                                 filetypes=[("PDF", "*.pdf"), ("All files", "*.*")])
            if chosen:
                self.s4_vars["pdf"].set(self._join(self.s4_vars["pdf"].get(), (os.path.normpath(p) for p in chosen)))
                self._last_dir = os.path.dirname(chosen[0])
        self._set_mode(S4)

    def _browse_assoc(self, key):
        _k, text, _exts, ft = next(b for b in ASSOC_BOXES if b[0] == key)
        chosen = filedialog.askopenfilename(parent=self, title="Choose the " + file_label(text),
                                            initialdir=self._last_dir or None, filetypes=ft)
        if chosen:
            self.as_vars[key].set(os.path.normpath(chosen))
            self._last_dir = os.path.dirname(chosen)
        self._set_mode(ASSOC)

    def _browse_dir(self):
        d = filedialog.askdirectory(parent=self, title="Choose the output folder",
                                    initialdir=output_folder(self.out_dir.get()))
        if d:
            self.out_dir.set(os.path.normpath(d))

    def _swap(self):
        a, b = self.vars["a"].get(), self.vars["b"].get()
        self.vars["a"].set(b)
        self.vars["b"].set(a)

    # ------------------------------------------------------------ settings
    def _load_settings(self):
        try:
            with open(_settings_path(), encoding="utf-8") as fh:
                s = json.load(fh)
        except (OSError, ValueError):
            return
        st = choices.from_settings(s, self._state())
        self.mode.set(st["mode"])
        self.fmt_var.set(st["fmt"])
        self.out_dir.set(st["output_dir"])
        self._last_dir = st["last_dir"]
        self.pax_var.set(st["passenger_only"])
        self.hl_var.set(st["highlight_pdfs"])

    def _state(self) -> dict:
        """The tab's boxes and choices as the shared rules take them (rstools.timetable.choices)."""
        return {"mode": self.mode.get(), "a": self.vars["a"].get(), "b": self.vars["b"].get(),
                **{f"s4_{k}": v.get() for k, v in self.s4_vars.items()},
                **{f"as_{k}": v.get() for k, v in self.as_vars.items()},
                "fmt": self.fmt_var.get(), "output_dir": self.out_dir.get(), "output_name": self.out_name.get(),
                "last_dir": self._last_dir, "passenger_only": self.pax_var.get(), "highlight_pdfs": self.hl_var.get()}

    def clear_inputs(self):
        """Settings > Clear remembered inputs (choices.cleared): every file box, the folder and the name emptied;
        options kept."""
        st = choices.cleared(self._state())
        for key, var in (*self.vars.items(), *((f"s4_{k}", v) for k, v in self.s4_vars.items()),
                         *((f"as_{k}", v) for k, v in self.as_vars.items())):
            var.set(st[key])
        self.out_dir.set(st["output_dir"])
        self.out_name.set(st["output_name"])
        self._last_dir = ""
        self._save_settings()

    def _save_settings(self):
        write_json(_settings_path(), choices.settings_of(self._state()))

    # ------------------------------------------------------------ saved comparisons
    def get_state(self) -> dict:
        return choices.saved_state(self._state())

    def set_state(self, s: dict):
        st = choices.from_saved(s, self._state())
        if isinstance(s, dict) and (s.get("mode") in MODE_TEXT or s.get("mode") in SPECIAL):
            self._set_mode(st["mode"])
        for key in ("a", "b"):
            self.vars[key].set(st[key])
        for key, var in self.s4_vars.items():
            var.set(st[f"s4_{key}"])
        for key, var in self.as_vars.items():
            var.set(st[f"as_{key}"])
        self.fmt_var.set(st["fmt"])
        self.out_dir.set(st["output_dir"])
        self.out_name.set(st["output_name"])
        self.pax_var.set(st["passenger_only"])
        self.hl_var.set(st["highlight_pdfs"])

    @staticmethod
    def files_in_state(s: dict) -> list:
        return choices.files_in_state(s)

    # ---------------------------------------------------------------- run
    def _append(self, msg, tag=None):
        self.log.configure(state="normal")
        self.log.insert("end", msg + "\n", (tag,) if tag else ())
        self.log.see("end")
        self.log.configure(state="disabled")

    def run(self):
        if self.running:
            return
        mode = self.mode.get()
        if mode == S4:
            return self._run_section4()
        if mode == ASSOC:
            return self._run_associations()
        sides = {k: split_paths(v.get()) for k, v in self.vars.items()}
        problem = choices.check_compare(mode, self.vars["a"].get(), self.vars["b"].get())
        if problem:
            return messagebox.showwarning(TITLE, problem, parent=self)
        typed = self.out_dir.get().strip().strip('"')
        if not folder_ready(self, TITLE, typed):     # never quietly saved elsewhere; offered (C16)
            return
        out_dir = output_folder(self.out_dir.get())
        name = output_stem(self.out_name.get())
        for key in ("a", "b"):
            self.app.add_recent(f"tt_{key}", *sides[key][:1])
        self._save_settings()
        self.app.save_app_settings()
        self.running = True
        self.outputs = []
        for b in (self.open_btn, self.dir_btn, self.run_btn):
            b.state(["disabled"])
        self.log.configure(state="normal")
        self.log.delete("1.0", "end")
        self.log.configure(state="disabled")
        self.progress.begin()
        self._started = time.monotonic()
        self.app.set_busy(True)
        self.app.pump.start(self._work, mode, sides["a"], sides["b"], out_dir, name, self.fmt_var.get(),  # tracked:
                            mode == "prints" and self.pax_var.get(),         # closing waits briefly for its save
                            mode in ("s4docs", "tprs") and self.hl_var.get())

    def _run_section4(self):
        xml, pdfs, vpt, others = choices.section4_inputs(self._state())
        problem = choices.check_section4(xml, pdfs, vpt, others)
        if problem:
            return messagebox.showwarning(TITLE, problem, parent=self)
        typed = self.out_dir.get().strip().strip('"')
        if not folder_ready(self, TITLE, typed):     # never quietly saved elsewhere; offered (C16)
            return
        out_dir = output_folder(self.out_dir.get())
        name = output_stem(self.out_name.get())
        self.app.add_recent("s4_xml", xml)
        if pdfs:
            self.app.add_recent("s4_pdf", pdfs[0])
        self._save_settings()
        self.app.save_app_settings()
        self._begin()
        self.app.pump.start(self._work_section4, xml, pdfs, out_dir, name, self.fmt_var.get(), vpt, others)

    def _run_associations(self):
        files = choices.associations_inputs(self._state())
        problem = choices.check_associations(files)
        if problem:
            return messagebox.showwarning(TITLE, problem, parent=self)
        typed = self.out_dir.get().strip().strip('"')
        if not folder_ready(self, TITLE, typed):     # never quietly saved elsewhere; offered (C16)
            return
        for key, p in files.items():
            self.app.add_recent(f"as_{key}", p)
        self._save_settings()
        self.app.save_app_settings()
        self._begin()
        self.app.pump.start(self._work_associations, files["base"], files["xml"], files["vpt"],
                            output_folder(self.out_dir.get()), output_stem(self.out_name.get()))

    def _work_associations(self, base, xml, vpt, out_dir, name):
        from rstools.associations.engine import run as run_assoc
        try:
            res = run_assoc(base, xml, vpt, out_dir, name, log=lambda m: self.q.put(("log", m, None)))
            self.q.put(("asdone", res.path, res.summary, choices.associations_issues(res)))
        except Exception as exc:                    # the readers' errors carry a readable message
            self.q.put(("error", choices.readable_error(exc)))

    def _begin(self):
        self.running = True
        self.outputs = []
        for b in (self.open_btn, self.dir_btn, self.run_btn):
            b.state(["disabled"])
        self.log.configure(state="normal")
        self.log.delete("1.0", "end")
        self.log.configure(state="disabled")
        self.progress.begin()
        self._started = time.monotonic()
        self.app.set_busy(True)

    def _work_section4(self, xml, pdfs, out_dir, name, fmt, vpt="", others=()):
        from .section4 import run_check
        try:
            path, res, st, start = run_check(xml, pdfs, out_dir, name, fmt, vpt=vpt, others=others,
                                             progress=lambda f, m: self.q.put(("prog", f, m)),
                                             log=lambda m: self.q.put(("log", m, None)))
            lines, summary, nwarn = choices.section4_summary(res, st)
            self.q.put(("s4done", path, lines, summary, nwarn, start))
        except Exception as exc:
            self.q.put(("error", choices.readable_error(exc, readers=False)))

    def _work(self, mode, first, second, out_dir, name, fmt, passenger_only=False, highlight=False):
        try:
            res = run(mode, first, second, out_dir, name, fmt, progress=lambda f, m: self.q.put(("prog", f, m)),
                      log=lambda m: self.q.put(("log", m, "warn" if m.startswith("WARNING") else None)),
                      passenger_only=passenger_only, highlight_pdfs=highlight)
            self.q.put(("done", res))
        except Exception as exc:                    # the readers' errors carry a readable message
            self.q.put(("error", choices.readable_error(exc)))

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
                if item[0] == "prog":
                    self.progress.set(item[1], item[2])
                elif item[0] == "log":
                    self._append(item[1], item[2])
                elif item[0] == "dropped":
                    _k, paths, key, s4 = item
                    (self.place_section4(paths) if s4 and self.mode.get() != "s4docs"
                     else self.place_files(paths, key))
                elif item[0] == "done":
                    res = item[1]
                    self._finish(True)
                    self.progress.finish()
                    self.outputs = [res.path] + list(res.extra)
                    for line in res.lines:
                        self._append(line)
                    summary = choices.compare_summary(res.differences)
                    self._append(summary, "ok")
                    self._append(f"Saved: {res.path}", "ok")
                    self.open_btn.state(["!disabled"])
                    self.dir_btn.state(["!disabled"])
                    self.app.open_outputs(self.outputs)
                    note = f"\n\n{plural(len(res.warnings), 'warning')} - see the log." if res.warnings else ""
                    from rstools.fsutil import excel_warning
                    long_warn = excel_warning([res.path])
                    if long_warn:
                        self._append("WARNING: " + long_warn, "warn")
                        note += f"\n\n{long_warn}"
                    self.app.notify_done("Timing Tools finished", summary)
                    finished_box(self.app, TITLE, f"{summary}\n\n{res.path}{note}", parent=self, warn=bool(note))
                elif item[0] == "s4done":
                    _k, path, lines, summary, nwarn, start = item
                    self._finish(True)
                    self.progress.finish()
                    self.outputs = [path]
                    for line in lines:
                        self._append(line, "warn" if line.startswith("WARNING") else None)
                    self._append(summary, "ok")
                    self._append(f"Saved: {path}", "ok")
                    self.open_btn.state(["!disabled"])
                    self.dir_btn.state(["!disabled"])
                    self.app.open_outputs(self.outputs)
                    self.app.notify_done("Section 4 check finished", summary)
                    finished_box(self.app, TITLE, f"{summary}\n\n{path}"
                                 + (f"\n\n{plural(nwarn, 'warning')} - see the log." if nwarn else ""),
                                 parent=self, warn=bool(nwarn))
                    self.app.rules_reminder(start)
                elif item[0] == "asdone":
                    _k, path, summary, issues = item
                    self._finish(True)
                    self.progress.finish()
                    self.outputs = [path]
                    self._append(summary, "ok")           # (the check's own log already said where it saved: UI-3)
                    self.open_btn.state(["!disabled"])
                    self.dir_btn.state(["!disabled"])
                    self.app.open_outputs(self.outputs)
                    self.app.notify_done("Associations check finished", summary)
                    finished_box(self.app, TITLE, f"{summary}\n\n{path}", parent=self)
                elif item[0] == "stopped":
                    self._finish(False)
                    self.status.configure(text=STOPPED)
                    self._append("Stopped - nothing was saved.", "warn")
                elif item[0] == "error":
                    self._finish(False)
                    self._append("ERROR: " + item[1], "error")
                    self.app.notify_done("Timing Tools failed", (item[1].splitlines() or ["Failed"])[0], False)
                    failed_box(self.app, TITLE, item[1], parent=self)
        except queue.Empty:
            pass
