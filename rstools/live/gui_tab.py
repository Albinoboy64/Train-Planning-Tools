"""'Live View' tab: any comparison in the app, browsed train by train inside the window.

Pick a comparison and its files, press Compare (F5): every train (or stats row) is listed on the left
and the selected one is shown side by side on the right, differences coloured and described. With
'Refresh when a file is saved' ticked, the files are watched: saving either one (e.g. after fixing a
time in Excel) re-runs the comparison within a couple of seconds, keeps the train selected, and
marks the trains that changed since the last refresh.
"""
from __future__ import annotations

import os
import queue
import time
import tkinter as tk
from typing import Dict, List, Optional, Tuple
from tkinter import ttk, filedialog, messagebox

from rstools import errorlog, icons
from rstools.widgets import FAILED, Progress, TaskBox, Tooltip, day_buttons
from rstools.branding import APP_NAME
from rstools.naming import file_label, plural

from .model import ADDED, CHANGED, DIFF_STATES, ISSUE, PAIRED, REMOVED, SAME, view

TITLE = f"{APP_NAME} - Live View"
READY = "Ready - press F5 to compare"
_XL, _PR, _LI = (".xlsx", ".xlsm"), (".pdf", ".docx", ".docm"), (".xlsx", ".xlsm", ".csv")
_PV = _PR + (".vpt",)                                   # train prints, or Attune VPT exports
_CWN = (".xlsx", ".xlsm", ".xls", ".xlsb", ".xltx", ".xltm")
_TYPE_NAMES = {".xlsx": "Excel", ".xlsm": "Excel", ".xls": "Excel", ".xlsb": "Excel", ".xltx": "Excel",
               ".xltm": "Excel", ".csv": "CSV", ".pdf": "PDF", ".docx": "Word", ".docm": "Word", ".xml": "Attune XML",
               ".vpt": "Attune VPT export"}
STATS_MODES = ("sp_plans", "sp_packs", "units", "capacity")   # tasks that use the Stats Pack tab's choices
FILES: Dict[str, List[Tuple[str, str, Tuple[str, ...], bool]]] = {   # box key, label, file types, several?
    "cwn": [("a", "Original CWN:", _CWN, False), ("b", "Updated CWN:", _CWN, False)],
    "cwn_round": [("a", "Previous comparison CWN:", _CWN, False), ("b", "Newest updated CWN:", _CWN, False)],
    "berth_round": [("a", "Berthing chart:", _XL, False), ("xa", "Original Attune XML(s):", (".xml",), True),
                    ("xb", "Updated Attune XML(s):", (".xml",), True),
                    ("tb", "Other operators (optional):", (".xml", ".vpt", ".cif", ".mca", ".txt"), True)],
    "capacity": [("xa", "Original Attune XML:", (".xml",), False),
                 ("ta", "Original TRENT VL29 print(s):", (".docx",), True),
                 ("xb", "Updated Attune XML:", (".xml",), False),
                 ("tb", "Updated TRENT VL29 print(s):", (".docx",), True)],
    "sp_plans": [("xa", "Original Attune XML:", (".xml",), False),
                 ("ta", "Original TRENT VL29 print(s):", (".docx",), True),
                 ("xb", "Updated Attune XML:", (".xml",), False),
                 ("tb", "Updated TRENT VL29 print(s):", (".docx",), True)],
    "sp_packs": [("a", "Original stats pack:", _XL, False), ("b", "Updated stats pack:", _XL, False)],
    "timetables": [("a", "GTR timetable:", _XL, False), ("b", "Network Rail timetable:", _XL, False)],
    "print_tt": [("a", "Train print(s) - reference:", _PR, True), ("b", "Timetable to check:", _XL, False)],
    "list_tt": [("a", "Attune train list - reference:", _LI, False), ("b", "Timetable to check:", _XL, False)],
    "prints": [("a", "Original train print(s) or VPT:", _PV, True), ("b", "Updated train print(s) or VPT:", _PV, True)],
    "lists": [("a", "Original Attune train list:", _LI, False), ("b", "Updated Attune train list:", _LI, False)],
    "s4docs": [("a", "Original Section 4 PDF(s):", (".pdf",), True),
               ("b", "Updated Section 4 PDF(s):", (".pdf",), True)],
    "tprs": [("a", "Original TPR PDF(s):", (".pdf",), True), ("b", "Updated TPR PDF(s):", (".pdf",), True)],
    "s4check": [("xa", "Attune XML:", (".xml",), False),
                ("a", "Section 4 PDF(s) (optional):", (".pdf",), True),
                ("xb", "GTR VPT (optional):", (".vpt",), False),
                ("tb", "Other operators (optional):", (".vpt",) + _PR, True)],
    "berthing": [("a", "Original berthing chart:", _XL, False), ("b", "Updated berthing chart:", _XL, False)],
    "units": [("xa", "Original Attune XML (optional):", (".xml",), False),
              ("ta", "Original TRENT VL29 print(s):", (".docx",), True),
              ("xb", "Updated Attune XML (optional):", (".xml",), False),
              ("tb", "Updated TRENT VL29 print(s):", (".docx",), True)],
}
PREFERRED = {("s4check", "tb")}           # boxes taking several kinds, the first preferred (marked in the dialog)
DROP_EXTS = {("s4check", "tb"): (".vpt",)}   # ...where a dropped PDF belongs in another box (the Section 4 PDFs)
OPTIONAL = {("s4check", "a"), ("s4check", "xb"), ("s4check", "tb"),          # boxes that may be left blank
            ("units", "xa"), ("units", "xb"), ("berth_round", "tb")}
PASSENGER_MODES = ("cwn", "cwn_round", "timetables", "print_tt", "list_tt", "prints")  # "passenger times only"
CHECK_MODES = ("timetables", "print_tt", "list_tt", "prints")      # where header / timing differences can be switched
FILTERS = {"Differences only": DIFF_STATES, "All": None,                      # then by result, then by progress, A-Z
           "Added": (ADDED,), "Changed": (CHANGED,), "Issues": (ISSUE,), "Paired (check by eye)": (PAIRED,),
           "Removed / missing": (REMOVED,), "Unchanged": (SAME,),
           "Changed since confirmed": "reopened", "Confirmed": "confirmed", "Not yet confirmed": "unconfirmed",
           "Updated by the last refresh": "fresh"}
DIFF_FILTERS = ("Differences only", "All", "Added", "Changed", "Issues", "Removed / missing")   # Next: differences
TICK = "\u2714"
MAX_LIST = 20000                    # rows put in the list (search or filter to narrow a bigger result)
LIST_BATCH = 500                    # rows put in the list between events
SEP = " ; "
POLL_MS = 1500


LAYOUTS = {"side": "Side by side", "stacked": "Stacked"}
ZOOM_MIN, ZOOM_MAX = -2, 5                       # steps of text size in the list and details


def _pick(value, allowed, default):
    return value if value in allowed else default


def _orient(layout: str) -> str:
    return "vertical" if layout == "stacked" else "horizontal"


def _split(text: str):
    return [p.strip().strip('"') for p in text.split(SEP.strip()) if p.strip().strip('"')]


def _join(existing: str, new) -> str:
    """The files already in a box plus new ones, each once, in the order added."""
    return SEP.join(dict.fromkeys(_split(existing) + list(new)))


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


class LiveTab(ttk.Frame):
    def __init__(self, master, app):
        super().__init__(master, padding=(12, 8, 12, 10))
        self.app = app
        from rstools.cancel import StopQueue
        self.q: "queue.Queue" = StopQueue()
        self.running = False
        self.result = None
        self.raw = None                 # the comparison as computed; self.result is it as shown (toggles)
        self.items = {}                 # key -> LiveItem
        self.fresh = set()              # keys changed by the last refresh
        self.watch = {}                 # path -> (mtime, size) when last compared
        self._pending_change = None     # (path, mtime, size) seen changing, waiting to settle
        self._started = 0.0
        self._dnd = ""
        self._days_known = set()
        self.confirmed: Dict[str, str] = {}      # key -> fingerprint when ticked as confirmed (see progress.py)
        self.reopened: set = set()               # confirmed, then changed by a refresh: the tick was taken off
        self._progress_for = ""                  # the comparison the confirmations belong to
        self._ticks_for: Tuple[str, Dict[str, List[str]]] = ("", {})   # (task, files) the ticks are saved under
        self._save_loaded = False                # ticks loaded from a file: saved once their comparison is shown
        self._autosave_after = None
        from .progress import Saver
        self._saver = Saver()                    # every save written in order, one at a time
        self._mode_now = ""
        self._again = False                      # an option changed during a refresh: refresh once more after it
        self._build()
        self._mode_changed()
        app.pump.add(self.q, self._poll, lambda: self.running)
        self._watch_id = None                # the saved-file check runs only while there is something to watch

    # ------------------------------------------------------------------ UI
    def _build(self):
        from .adapters import MODE_GROUPS
        self.columnconfigure(0, weight=1)
        self.rowconfigure(3, weight=1)

        top = ttk.Frame(self)
        top.grid(row=2, column=0, sticky="ew")
        top.columnconfigure(1, weight=1)
        ttk.Label(top, text="Task:", font="AppBold").grid(row=0, column=0, sticky="w")
        self.mode_box = TaskBox(top, MODE_GROUPS, width=52)
        self.mode_names = {m: lab for m, lab in self.mode_box.tasks}
        last = getattr(self.app.opts, "live_mode", "") or "cwn"
        self.mode_box.show(last if last in FILES else "cwn")        # the task used last time
        self.mode_box.grid(row=0, column=1, sticky="w", padx=4, pady=2)
        self.mode_box.bind("<<ComboboxSelected>>", lambda _e: self._task_picked())
        self.files_frame = ttk.Frame(top)
        self.files_frame.grid(row=1, column=0, columnspan=2, sticky="ew")
        self.files_frame.columnconfigure(1, weight=1)
        self.vars, self.rows = {}, {}
        self.clear_btns = {}
        for key in ("a", "b", "xa", "ta", "xb", "tb"):
            var = self.vars[key] = tk.StringVar()
            lab = ttk.Label(self.files_frame, text="")
            box = self.app.file_box(self.files_frame, var, f"live_{key}",       # this task's file types only
                                    exts=lambda k=key: next((sp[2] for sp in FILES[self.mode()] if sp[0] == k), ()))
            btn = ttk.Button(self.files_frame, text="Browse...", command=lambda k=key: self._browse(k))
            self.rows[key] = (lab, box, btn)
            self.clear_btns[key] = ttk.Button(self.files_frame, text="Clear", width=6,
                                              command=lambda v=var: v.set(""))
        for var in self.vars.values():               # new files: days and watched files start afresh
            var.trace_add("write", lambda *_a: self._files_changed())
        self.days_frame = ttk.Frame(top)
        self.days_frame.grid(row=2, column=0, columnspan=2, sticky="w", pady=(2, 0))
        ttk.Label(self.days_frame, text="Days:").grid(row=0, column=0, padx=(0, 6))
        from cwn_compare.days import DAY_LABELS
        self.day_vars = [tk.BooleanVar(value=True) for _d in DAY_LABELS]
        self.day_cbs = []
        for i, lab in enumerate(DAY_LABELS):
            cb = ttk.Checkbutton(self.days_frame, text=lab, variable=self.day_vars[i], state="disabled",
                                 command=self._days_changed)
            cb.grid(row=0, column=i + 1, padx=(0, 4))
            self.day_cbs.append(cb)
        self.day_btns = day_buttons(self.days_frame, self._pick_days, row=0, column=len(DAY_LABELS) + 1,
                                    padx=(6, 0))
        self.days_note = ttk.Label(self.days_frame, text="(available after Compare)", style="Small.TLabel")
        self.days_note.grid(row=0, column=len(DAY_LABELS) + 2, padx=(6, 0))
        ctl = ttk.Frame(top)
        ctl.grid(row=3, column=0, columnspan=2, sticky="ew", pady=(6, 4))
        ctl.columnconfigure(2, weight=1)
        # the same run row as the other tabs: Run | (option) | progress, stretching | Stop; the status below
        self.run_btn = ttk.Button(ctl, text="Compare", style="Run.TButton", command=self.run)
        self.run_btn.grid(row=0, column=0)
        self.auto_var = tk.BooleanVar(value=True)
        self.auto_var.trace_add("write", lambda *_a: self._keep_watching())
        ttk.Checkbutton(ctl, text="Refresh when a file is saved", variable=self.auto_var).grid(row=0, column=1,
                                                                                            padx=(12, 0))
        opts = ttk.Frame(top)
        opts.grid(row=4, column=0, columnspan=2, sticky="w", pady=(0, 4))
        self.ignore_var = tk.BooleanVar(value=False)
        self.check_var = tk.BooleanVar(value=True)
        self.ignore_cb = ttk.Checkbutton(opts, text="Leave out trains only in the first file (the original or "
                                                    "reference)", variable=self.ignore_var,
                                         command=self._view_changed)
        self.ignore_cb.grid(row=0, column=0, sticky="w")
        ttk.Checkbutton(opts, text="Check for differences (untick to pair trains for checking by eye)",
                        variable=self.check_var, command=self._view_changed).grid(row=0, column=1, sticky="w",
                                                                                 padx=(16, 0))
        self.pax_var = tk.BooleanVar(value=bool(getattr(self.app.opts, "live_passenger_only", False)))
        checks = ttk.Frame(opts)                     # second row: what is compared (shown by task)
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
        win = ttk.Frame(tool)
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
        lf = ttk.Frame(left)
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
        self.listv = ttk.Treeview(left, columns=("ok", "group", "train", "status"), show="headings",
                                  selectmode="browse", height=6)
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
        nav = ttk.Frame(left)
        nav.grid(row=2, column=0, columnspan=2, sticky="ew", pady=(4, 0))
        self.export_btn = ttk.Button(nav, text="Export...", command=self.export, state="disabled")
        self.export_btn.grid(row=0, column=0)                 # Previous / Next are in the toolbar above
        self.count_lbl = ttk.Label(nav, text="", style="Small.TLabel")
        self.count_lbl.grid(row=0, column=1, padx=(8, 0))
        prog = ttk.Frame(left)
        prog.grid(row=3, column=0, columnspan=2, sticky="ew", pady=(4, 0))
        self.confirm_btn = ttk.Button(prog, text=f"{TICK} Confirm (Space)", command=self.toggle_confirmed)
        self.confirm_btn.grid(row=0, column=0)
        ttk.Button(prog, text="Save progress...", command=self.save_progress).grid(row=0, column=1, padx=4)
        ttk.Button(prog, text="Load progress...", command=self.load_progress).grid(row=0, column=2)
        self.progress_lbl = ttk.Label(prog, text="", style="Small.TLabel")
        self.progress_lbl.grid(row=0, column=3, padx=(8, 0))
        Tooltip(self.confirm_btn, "Mark the selected train as confirmed (checked), or take the mark off. Marks are "
                                  "saved automatically for these files; a train that changes after it was confirmed "
                                  "loses its mark and is listed under 'Changed since confirmed'.")

        right.columnconfigure(0, weight=1)
        right.rowconfigure(1, weight=1)
        self.head = ttk.Label(right, text="", style="Head.TLabel", wraplength=640, justify="left")
        self.head.grid(row=0, column=0, columnspan=2, sticky="w", pady=(0, 4))
        self.detail = ttk.Treeview(right, show="headings", selectmode="browse", height=6)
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
        self.detail.configure(yscrollcommand=dsb.set, xscrollcommand=hsb.set)
        self.notes = tk.Text(right, height=4, wrap="word", font="TkFixedFont", state="disabled", relief="flat",
                             borderwidth=1, highlightthickness=1)
        self.notes.grid(row=3, column=0, columnspan=2, sticky="ew", pady=(6, 0))
        # the key: a swatch in each difference colour of the theme in use (redrawn by retheme), then the marks
        self.legend = ttk.Frame(right)
        self.legend.grid(row=4, column=0, columnspan=2, sticky="w", pady=(4, 0))
        keys = ttk.Frame(self.legend)                         # the swatches on their own line, close together
        keys.grid(row=0, column=0, sticky="w")
        self._swatches = {}
        col = 0
        for state, text in ((CHANGED, "changed"), (ADDED, "added"), (REMOVED, "removed or missing"),
                            (ISSUE, "issue")):
            sw = self._swatches[state] = tk.Label(keys, text="", width=2, borderwidth=1, relief="solid")
            sw.grid(row=0, column=col, padx=(0 if col == 0 else 10, 3))
            ttk.Label(keys, text=text, style="Small.TLabel").grid(row=0, column=col + 1)
            col += 2
        ttk.Label(self.legend, text="Grey: not compared.   * or bold: updated by the last refresh.   "
                                    "!: changed since confirmed.",
                  style="Small.TLabel").grid(row=1, column=0, sticky="w", pady=(2, 0))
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
        self.pane = ttk.Panedwindow(self.out_holder, orient=_orient(self.layout_var.get()))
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

    def retheme(self, p: dict):
        """Colours of the difference rows and the notes box for the current theme."""
        self.out_holder.configure(background=p["bg"])     # the plain frame that pops out into a window
        for tv in (self.listv, self.detail):
            tv.tag_configure(CHANGED, background=p["d_changed"])
            tv.tag_configure(ADDED, background=p["d_added"])
            tv.tag_configure(REMOVED, background=p["d_removed"])
            tv.tag_configure(ISSUE, background=p["d_issue"])
            tv.tag_configure("muted", foreground=p["d_muted"])
        self.listv.tag_configure("fresh", font="AppBold")
        self.detail.tag_configure("dhead", font="AppBold")
        # the clicked row, right across; configured last so it shows over the difference colours
        self.detail.tag_configure("picked", background=p["select"], foreground=p["select_fg"])
        self.notes.configure(background=p["field"], foreground=p["fg"], highlightbackground=p["border"],
                             highlightcolor=p["accent"], insertbackground=p["fg"])
        for state, key in ((CHANGED, "d_changed"), (ADDED, "d_added"), (REMOVED, "d_removed"), (ISSUE, "d_issue")):
            self._swatches[state].configure(background=p[key], highlightbackground=p["border"])
        if hasattr(self, "route_pane"):
            self.route_pane.retheme(p)

    # ------------------------------------------------------------------ mode and files
    def mode(self) -> str:
        return self.mode_box.picked() or "cwn"          # a group heading counts as its first task

    def _task_picked(self):
        """A task chosen in the list: only a different task clears what is shown (a heading picks its group's
        first task)."""
        mode = self.mode()
        self.mode_box.show(mode)
        if mode != self._mode_now:
            self._mode_changed()

    def _mode_changed(self):
        from rstools.widgets import close_popups
        close_popups()                          # lists and tips of the last task's boxes
        mode = self._mode_now = self.mode()
        try:
            self.app.opts.live_mode = mode
        except AttributeError:
            pass
        spec = FILES[mode]
        shown = {k for k, *_ in spec}
        for key, (lab, box, btn) in self.rows.items():
            if key in shown:
                r = next(i for i, s in enumerate(spec) if s[0] == key)
                lab.configure(text=spec[r][1])
                lab.grid(row=r, column=0, sticky="w", pady=1)
                box.grid(row=r, column=1, sticky="ew", padx=4, pady=1)
                btn.grid(row=r, column=2, pady=1)
                many = spec[r][3]
                btn.configure(text="Add..." if many else "Browse...")       # several prints: each adds to the list
                icons.refresh_button(btn)
                if many:
                    self.clear_btns[key].grid(row=r, column=3, padx=(4, 0), pady=1)
                else:
                    self.clear_btns[key].grid_remove()
                exts = spec[r][2]
                if self.vars[key].get() and not all(p.lower().endswith(exts) for p in _split(self.vars[key].get())):
                    self.vars[key].set("")
            else:
                lab.grid_remove()
                box.grid_remove()
                btn.grid_remove()
                self.clear_btns[key].grid_remove()
        for key, *_s in spec:                       # the Tab key follows the rows in the order shown
            for w in (*self.rows[key], self.clear_btns[key]):
                w.lift()
        if mode == "cwn":
            self.days_frame.grid()
        else:
            self.days_frame.grid_remove()
        (self.pax_cb.grid if mode in PASSENGER_MODES else self.pax_cb.grid_remove)()
        for cb in (self.hdr_cb, self.tim_cb):
            (cb.grid if mode in CHECK_MODES else cb.grid_remove)()
        self._clear()

    def _files_changed(self):
        self._days_known = set()
        self.watch = {}
        for cb in self.day_cbs:
            cb.state(["disabled"])

    def _browse(self, key):
        mode = self.mode()
        _k, label, exts, many = next(s for s in FILES[mode] if s[0] == key)
        if (mode, key) in PREFERRED:
            from rstools.dropping import filetypes
            by_name: Dict[str, List[str]] = {}
            for e in exts:
                by_name.setdefault(_TYPE_NAMES.get(e, e), []).append(e)
            types = filetypes(*[(name, *es) for name, es in by_name.items()])
        else:
            kinds = " or ".join(dict.fromkeys(_TYPE_NAMES.get(e, e) for e in exts))
            types = [(kinds + " files", " ".join("*" + e for e in exts)), ("All files", "*.*")]
        kw = dict(parent=self, title="Choose the " + file_label(label), filetypes=types)
        start = os.path.dirname(self.vars[key].get().split(";")[0].strip().strip('"')) or self._last_folder()
        if start and os.path.isdir(start):
            kw["initialdir"] = start
        if many:                                      # added to the files already in the box
            chosen = filedialog.askopenfilenames(**kw)
            if chosen:
                self.vars[key].set(_join(self.vars[key].get(), (os.path.normpath(p) for p in chosen)))
                self._remember_folder(chosen[0])
        else:
            chosen = filedialog.askopenfilename(**kw)
            if chosen:
                self.vars[key].set(os.path.normpath(chosen))
                self._remember_folder(chosen)

    def _last_folder(self) -> str:
        return getattr(self.app.opts, "live_folder", "") or ""

    def _remember_folder(self, path: str):
        try:
            self.app.opts.live_folder = os.path.dirname(os.path.normpath(path))
        except AttributeError:
            pass

    def enable_drag_and_drop(self, dnd_files: str):
        self._dnd = dnd_files
        self._add_drop_target(self)

    def _add_drop_target(self, widget):
        if not self._dnd or isinstance(widget, (tk.Text, ttk.Treeview)):
            return
        key = next((k for k, row in self.rows.items() if widget in row), None)       # a box's whole row
        try:
            widget.drop_target_register(self._dnd)
            widget.dnd_bind("<<Drop>>", lambda e, k=key: self._on_drop(e, k))
        except (tk.TclError, AttributeError):
            return
        for child in widget.winfo_children():
            self._add_drop_target(child)

    def _on_drop(self, event, key=None):
        paths = [os.path.normpath(p) for p in self.tk.splitlist(event.data) if os.path.isfile(p)]
        self.place_files(paths, key)
        return event.action

    def place_files(self, paths, key=None):
        """Dropped on a box: the files go in that box (a box taking several train prints adds them all).
        Dropped anywhere else: they fill this comparison's boxes in order, each by its file type."""
        spec = FILES[self.mode()]
        target = next((s for s in spec if s[0] == key), None)
        if target is not None:
            _k, label, exts, many = target
            fits = [p for p in paths if p.lower().endswith(exts)]
            if fits:
                self.vars[key].set(_join(self.vars[key].get(), fits) if many else fits[0])
                if not many and len(fits) > 1:
                    self.status.configure(text=f"{label.rstrip(':')} takes one file - the first was used.")
                return
            messagebox.showwarning(TITLE, f"The {file_label(label)} box takes {' / '.join(exts)} files.",
                                   parent=self)
            return
        from rstools.dropping import Slot, route_drop
        mode = self.mode()
        slots = [Slot(self.vars[k], lambda p, e=DROP_EXTS.get((mode, k), exts): p.lower().endswith(e),  # noqa: B008
                      multi=many) for k, _l, exts, many in spec]
        _placed, left = route_drop(paths, slots, join=lambda fs: _join("", fs))
        if left:
            self.status.configure(text=f"{plural(len(left), 'file')} did not fit a box for this task and "
                                       + ("was" if len(left) == 1 else "were") + " left out.")

    def _files(self):
        out = {}
        mode = self.mode()
        for key, label, exts, many in FILES[mode]:
            paths = _split(self.vars[key].get())
            what = file_label(label)
            if not paths and (mode, key) in OPTIONAL:
                continue
            if not paths:
                raise ValueError(f"Choose the {what}.")
            if not many and len(paths) > 1:
                raise ValueError(f"Choose one file for the {what}.")
            for p in paths:
                if not os.path.isfile(p):
                    raise ValueError(f"This file could not be found:\n{p}")
                if not p.lower().endswith(exts):
                    raise ValueError(f"The {what} should be a {' / '.join(exts)} file:\n{p}")
            out[key] = paths
        return out

    # ------------------------------------------------------------------ saved comparisons
    def get_state(self) -> dict:
        keys = [k for k, *_r in FILES[self.mode()]]
        return {"mode": self.mode(), "files": {k: self.vars[k].get() for k in keys}, "auto": self.auto_var.get(),
                "ignore_source_only": self.ignore_var.get(), "check": self.check_var.get(),
                "passenger_only": self.pax_var.get(), "check_header": self.hdr_var.get(),
                "check_timing": self.tim_var.get()}

    def set_state(self, s: dict):
        if s.get("mode") in self.mode_names:
            self.mode_box.show(s["mode"])
            self._mode_changed()
        for k, v in (s.get("files") or {}).items():
            if k in self.vars and isinstance(v, str):
                self.vars[k].set(v)
        self.auto_var.set(bool(s.get("auto", True)))
        self.ignore_var.set(bool(s.get("ignore_source_only", False)))
        self.check_var.set(bool(s.get("check", True)))
        if isinstance(s.get("passenger_only"), bool):
            self.pax_var.set(s["passenger_only"])
        self.hdr_var.set(s.get("check_header") is not False)
        self.tim_var.set(s.get("check_timing") is not False)
        self._view_changed()

    @staticmethod
    def files_in_state(s: dict) -> list:
        return [p for v in (s.get("files") or {}).values() for p in _split(v)]

    # ------------------------------------------------------------------ days (CWN)
    def _days(self):
        if self.mode() != "cwn" or not self._days_known:
            return None
        ticked = {i for i, v in enumerate(self.day_vars) if v.get()} & self._days_known
        return None if ticked == self._days_known else sorted(ticked)

    def _pick_days(self, test):
        if not self._days_known:
            return
        for i, var in enumerate(self.day_vars):
            var.set(i in self._days_known and test(i))
        self._days_changed()

    def _days_changed(self):
        if self._days_known and not any(v.get() for i, v in enumerate(self.day_vars) if i in self._days_known):
            return
        if self.result is not None:
            self.run(refresh=True)

    def _learn_days(self, files):
        """Days the CWNs cover (for the day tickboxes), once per pair of files."""
        from cwn_compare.days import days_of_files
        return days_of_files(files[key][0] for key in ("a", "b"))

    # ------------------------------------------------------------------ train route and right-click menu
    def selected_item(self):
        sel = self.listv.selection()
        return self.items.get(sel[0]) if sel else None

    def _route_toggled(self, save: bool = True):
        """'Train route' ticked: the selected train's planned journey below the list and details."""
        on = self.route_var.get()
        if save:
            self.app.opts.live_route = on
            self.app.save_app_settings()
        if on:
            self.route_pane.pack(side="bottom", fill="both", before=self.pane)
            self.route_pane.show_item(self.selected_item())
        else:
            self.route_pane.stop()
            self.route_pane.pack_forget()

    def _list_menu(self, event):
        """Right-click on a train: its route, the track map, confirming and copying."""
        from rstools.trackmap.route import item_hint
        row = self.listv.identify_row(event.y) if event is not None else (self.listv.selection() or ("",))[0]
        if not row:
            return
        if self.listv.selection() != (row,):
            self.listv.selection_set(row)
        self.listv.focus(row)
        it = self.items.get(row)
        if it is None:
            return
        code = item_hint(it.label, it.key)[0]
        xml = self.route_pane.xml_path()
        if getattr(self, "_list_menu_w", None) is None:
            self._list_menu_w = tk.Menu(self, tearoff=0)      # made once, filled for the row each time
        menu = self._list_menu_w
        menu.delete(0, "end")
        train = "normal" if code else "disabled"
        mapped = "normal" if code and xml else "disabled"
        name = code or "this row"
        menu.add_command(label=f"Show {name}'s planned route", state=train, command=self._show_route)
        menu.add_command(label=f"Show {name} on the track map", state=mapped,
                         command=lambda: self._item_to_map(it, False))
        menu.add_command(label=f"Follow {name} on the track map", state=mapped,
                         command=lambda: self._item_to_map(it, True))
        menu.add_command(label=f"Compare {name}'s two versions on the track map",
                         state="normal" if code or any(it.versions) else "disabled",
                         command=lambda: self._compare_on_map(it))
        if code and not self.task_xmls() and not any(it.versions):
            menu.add_command(label="Choose the two XMLs to compare...", command=lambda: self._compare_on_map(it, True))
        menu.add_separator()
        menu.add_command(label="Take off the confirmed mark" if row in self.confirmed else f"{TICK} Mark as confirmed",
                         command=lambda: self.toggle_confirmed(row))
        menu.add_command(label="Copy the train's name", command=lambda: self._copy(it.label))
        menu.add_command(label="Copy the differences",
                         command=lambda: self._copy("\n".join([f"{it.label} - {it.status} ({it.group})"]
                                                               + list(it.notes))))
        menu.add_separator()
        menu.add_command(label="Next difference (F3)", command=lambda: self.step(1))
        menu.add_command(label="Previous difference (Shift+F3)", command=lambda: self.step(-1))
        if event is not None:
            x, y = event.x_root, event.y_root
        else:
            box = self.listv.bbox(row) or (0, 0, 0, 0)
            x, y = self.listv.winfo_rootx() + 40, self.listv.winfo_rooty() + box[1] + box[3]
        try:
            menu.tk_popup(x, y)
        finally:
            menu.grab_release()

    def _show_route(self):
        if not self.route_var.get():
            self.route_var.set(True)
            self._route_toggled()
        else:
            self.route_pane.show_item(self.selected_item())

    def _item_to_map(self, it, follow: bool):
        """Open the track map view at the place the train is: at the time the route pane shows when it shows this
        train, else just before it leaves its first station."""
        from rstools.trackmap.route import item_hint
        pane = self.route_pane
        if self.route_var.get() and pane.route is not None and pane._want[1:] == (it.label, it.key):
            pane.to_map(follow)
            return
        code, days, near = item_hint(it.label, it.key)
        xml = pane.xml_path()
        if not code or not xml:
            return
        from rstools.trackmap.window import open_view
        win = open_view(self.app)
        day = min(days) if days else None
        if follow and pane.live_var.get():          # Real time in the route pane: the map plays at real speed too
            win.live_var.set(True)
            win._live_toggled()
        win.show_train(xml, code, day, None, follow=follow, near=near)

    def task_xml_files(self) -> Dict[str, str]:
        """The task's own Attune XMLs that are there: {'xa': the original's first, 'xb': the updated's first}."""
        got: Dict[str, str] = {}
        for key in ("xa", "xb"):
            if any(sp[0] == key for sp in FILES[self.mode()]):
                paths = [p for p in _split(self.vars[key].get()) if p.lower().endswith(".xml") and os.path.isfile(p)]
                if paths:
                    got[key] = paths[0]
        return got

    def task_xmls(self) -> Optional[Tuple[str, str]]:
        """The task's own original and updated Attune XMLs (the first of each), else None."""
        got = self.task_xml_files()
        return (got["xa"], got["xb"]) if "xa" in got and "xb" in got else None

    def _compare_xmls(self, choose: bool = False):
        """The two XMLs to compare a train between: the task's own, else the two chosen before (asked for once,
        or again with `choose`). None when the user cancels."""
        own = self.task_xmls()
        if own and not choose:
            return own
        opts = self.app.opts
        pair = [getattr(opts, "live_compare_xa", ""), getattr(opts, "live_compare_xb", "")]
        if choose or not all(p and os.path.isfile(p) for p in pair):
            from tkinter import filedialog
            for i, which in enumerate(("ORIGINAL", "UPDATED")):
                start = os.path.dirname(pair[i] or pair[0] or "") or None
                path = filedialog.askopenfilename(parent=self, title=f"Choose the {which} Attune XML to compare",
                                                  initialdir=start,
                                                  filetypes=[("Attune diagram XML", "*.xml"), ("All files", "*.*")])
                if not path:
                    return None
                pair[i] = os.path.normpath(path)
            opts.live_compare_xa, opts.live_compare_xb = pair
            self.app.save_app_settings()
        return pair[0], pair[1]

    def _compare_on_map(self, it, choose: bool = False):
        """Show the train's original and updated versions together on the track map (the original as a ghost),
        played from just before it starts, with what changed beside the map."""
        from rstools.trackmap.route import item_hint
        code, days, near = item_hint(it.label, it.key)
        if not code and not any(it.versions):
            return
        day = min(days) if days else None
        notes = [it.status] + list(it.notes) if it.status else list(it.notes)
        if not choose and not self.task_xmls() and any(it.versions):     # both trains are in the Live View:
            from rstools.trackmap.window import open_view                    # no XML needed
            names = tuple(it.names) if len(it.names) == 2 else ("Original", "Updated")
            open_view(self.app).compare_versions(it.versions[0], it.versions[1], day, names, notes)
            return
        pair = self._compare_xmls(choose)
        if pair is None:
            return
        from rstools.trackmap.window import open_view
        win = open_view(self.app)
        win.compare_train(pair[0], pair[1], code, day, near, ("Original", "Updated"), notes)

    def _copy(self, text: str):
        from rstools.fsutil import clean_cell
        self.clipboard_clear()
        self.clipboard_append(clean_cell(text))

    # ------------------------------------------------------------------ comparing
    # ------------------------------------------------------------------ own window
    def _track_map(self):
        from rstools.trackmap.window import open_view
        open_view(self.app)

    def toggle_window(self):
        if self.window is not None:
            self.window.toggle()

    def window_changed(self, out: bool):
        """The Live View was moved into its own window (out) or back into its tab: show the window's controls."""
        self.pop_btn.configure(text="Bring back" if out else "Pop out")
        icons.refresh_button(self.pop_btn)          # 'Bring back' has no pop-out arrow
        if out:
            self.pop_strip.pack(side="bottom", fill="x", before=self.toolbar)
        else:
            self.pop_strip.pack_forget()
        if out and self.window is not None:
            self.top_cb.configure(variable=self.window.on_top)
            self.full_btn.configure(text="Leave full screen (Esc)" if self.window.fullscreen else "Full screen (F11)")
            self.full_btn.grid()
            self.top_cb.grid()
        else:
            self.full_btn.grid_remove()
            self.top_cb.grid_remove()

    def display_changed(self):
        """The main window is on a display with other scaling: the list and details follow it."""
        self.rescale()
        if self.window is not None and self.window.out:       # the popped-out window's display, against the new one
            self.window._rescale_for_display()

    def output_place(self, back: bool):
        """The output goes out into its window (the tab keeps a note in its place) or comes back."""
        if back:
            self.out_holder.grid(row=3, column=0, sticky="nsew")
        else:
            self.out_holder.grid_remove()

    def stop(self):
        if self._autosave_after:                      # closing: save the confirmations now
            try:
                self.after_cancel(self._autosave_after)
            except tk.TclError:
                pass
            self._autosave()
        self._saver.close()                           # the saves still being written finish first
        if hasattr(self, "route_pane"):
            self.route_pane.stop()
        for job in (self._watch_id, getattr(self, "_search_after", None)):
            if not job:
                continue
            try:
                self.after_cancel(job)
            except tk.TclError:
                pass

    def run(self, refresh: bool = False):
        if self.running:
            if refresh:
                self._again = True               # compared again with the new option once this run ends
            return
        try:
            files = self._files()
        except ValueError as exc:
            if not refresh:
                messagebox.showwarning(TITLE, str(exc), parent=self)
            return
        mode = self.mode()
        if not refresh:
            for key, paths in files.items():
                self.app.add_recent(f"live_{key}", *paths[:1])
        self.running = True
        self.run_btn.state(["disabled"])
        self.pop_stop.state(["!disabled"])
        self.progress.begin()
        self.progress.set(0.05)
        self._started = time.monotonic()
        self.status.configure(text="Refreshing..." if refresh else "Comparing...")
        self.app.set_busy(True)
        days = self._days()
        stamps = {p: self._stamp(p) for ps in files.values() for p in ps}
        extra = dict(passenger_only=mode in PASSENGER_MODES and self.pax_var.get(),
                     header=self.hdr_var.get() or mode not in CHECK_MODES,
                     timing=self.tim_var.get() or mode not in CHECK_MODES,
                     loose=self._ignore_spacing())
        tab = getattr(self.app, "stats_tab", None)
        if mode == "capacity":                       # the group / corridor / window chosen on the Stats Pack tab
            extra["seats"] = tab._seat_state() if tab is not None and hasattr(tab, "_seat_state") else {}
        if mode in STATS_MODES and tab is not None and hasattr(tab, "pack_state"):
            extra["pack"] = tab.pack_state()          # its days, operators, fleets, reports and mileage flag
        self.app.pump.start(self._work, mode, files, days, refresh, stamps, extra)
        self.app.pump.kick()

    @staticmethod
    def _stamp(path):
        try:
            st = os.stat(path)
            return (st.st_mtime, st.st_size)
        except OSError:
            return None

    def _work(self, mode, files, days, refresh, stamps, extra=None):
        from .adapters import compute
        try:
            res = compute(mode, files, days, log=lambda m: self.q.put(("step", m)), **(extra or {}))
            known = self._learn_days(files) if mode == "cwn" and not self._days_known else None
            self.q.put(("done", mode, res, refresh, stamps, known, files))
        except Exception as exc:                  # readable messages from the readers; anything else logged
            from rstools.errors import user_errors
            msg = str(exc) if isinstance(exc, user_errors()) else errorlog.describe(exc)
            self.q.put(("error", msg, refresh, stamps))

    def _ignore_spacing(self) -> bool:
        """Stock Tools' 'Ignore spacing' tick box as it is shown now (not only as last saved by a run)."""
        var = getattr(self.app, "loose_var", None)
        try:
            return bool(var.get()) if var is not None else bool(getattr(self.app.opts, "ignore_spacing", True))
        except Exception:                          # the window is closing
            return bool(getattr(self.app.opts, "ignore_spacing", True))

    def stop_run(self, _event=None):
        """Stop the running task at its next step (Stop button or Esc)."""
        if getattr(self, "running", False) and not self.q.stopping:
            self.q.stop()
            self.stop_btn.state(["disabled"])
            self.pop_stop.state(["disabled"])
            self.status.configure(text="Stopping...")
        return "break"

    def _finished(self):
        self.running = False
        self.run_btn.state(["!disabled"])
        self.pop_stop.state(["disabled"])
        self.app.set_busy(False)
        if self._again:
            self._again = False
            self.after(50, lambda: self.run(refresh=True))

    def _loaded(self, mode, res, refresh, stamps, known, files=None):
        self._finished()
        if mode != self.mode():                     # the task was changed while it ran: not shown
            self.status.configure(text=READY)
            return
        if files and files != self._files_now():   # the files were changed while it ran: not these files' result
            self._clear()
            self.status.configure(text="The files were changed - press Compare.")
            return
        old = {k: it.signature() for k, it in self.items.items()} if refresh else {}
        self._result_files = dict(files or {})       # confirmations are saved against the files compared
        self.raw = res
        self.result = res = view(res, self.ignore_var.get(), self.check_var.get())
        self.items = {it.key: it for it in res.items}
        self._restore_progress(mode, files or {})
        self.fresh = {k for k, it in self.items.items() if refresh and old.get(k) != it.signature()}
        self.watch = dict(stamps)
        self._keep_watching()
        if known is not None:
            self._days_known = known
            for i, (cb, var) in enumerate(zip(self.day_cbs, self.day_vars)):
                cb.state(["!disabled"] if i in known else ["disabled"])
                var.set(i in known)
            from cwn_compare.days import label
            self.days_note.configure(text=f"The CWNs cover {label(known)}. Untick days to show only trains "
                                          "running on the ticked days.")
        diffs = sum(1 for it in res.items if it.state in DIFF_STATES)
        stamp = time.strftime("%H:%M:%S")
        took = time.monotonic() - self._started
        if refresh:
            self.status.configure(text=f"Refreshed {stamp} ({took:.1f} s): {plural(len(self.fresh), 'item')} "
                                       f"changed since the last refresh; {plural(diffs, 'difference')} in all.")
        else:
            self.status.configure(text=f"Compared {stamp} ({took:.1f} s): {plural(len(res.items), 'item')}, "
                                       f"{diffs:,} with differences."
                                       + (f" {plural(len(res.warnings), 'note')}." if res.warnings else "")
                                       + (f" {len(self.confirmed)} confirmed earlier (restored)." if self.confirmed
                                          else ""))
        cols = list(res.columns)
        widths = [len(c) for c in cols]                 # columns sized to what they hold
        step = max(1, len(res.items) // 400)           # a spread of up to ~400 items is enough to size by
        for it in res.items[::step]:
            for row in it.rows:
                cap = 24 if row.state == "muted" else 200      # long train details (operator name...) may be
                for i, cell in enumerate(row.cells[:len(cols)]):   # cut short rather than widen every column
                    widths[i] = max(widths[i], min(cap, len(str(cell))))
        self.detail.configure(columns=[f"c{i}" for i in range(len(cols))])
        for i, name in enumerate(cols):
            self.detail.heading(f"c{i}", text=name)
        self._detail_chars = widths
        self._size_detail()
        self._fill_list()
        self.export_btn.state(["!disabled"] if res.items else ["disabled"])
        self.filter_box.state(["!disabled", "readonly"])
        self.find_entry.state(["!disabled"])
        if not refresh:
            self.app.notify_done("Live View comparison finished",
                                 f"{plural(len(res.items), 'item')}, {diffs:,} with differences.")

    # ------------------------------------------------------------------ export
    def export(self):
        """Save the trains listed (filter and search applied) and their differences."""
        if not self.items or self.result is None:
            return
        path = filedialog.asksaveasfilename(
            parent=self, title="Export the Live View", defaultextension=".xlsx",
            initialfile=f"Live View {time.strftime('%d-%m-%Y %H%M')}", initialdir=self._export_folder(),
            filetypes=[("Excel workbook", "*.xlsx"), ("PDF", "*.pdf"), ("Word document", "*.docx")],
            confirmoverwrite=False)                     # an existing file is never written over (export_path)
        if not path:
            return
        from rstools.fsutil import NETWORK_REFUSED, is_network_path
        from .export import export_path
        if is_network_path(path):                       # outputs are only ever saved on this PC
            messagebox.showwarning(TITLE, NETWORK_REFUSED, parent=self)
            return
        path = export_path(path)
        items = list(self._visible())
        res, filt, find = self.result, self.filter_box.get(), self.search.get().strip()
        confirmed = set(self.confirmed) & set(self.items)
        self.status.configure(text="Exporting...")

        def work():
            try:
                from .export import export
                export(path, res, items, filt, find, confirmed)
                self.q.put(("exported", path, ""))
            except Exception as exc:
                self.q.put(("exported", path, errorlog.file_problem(exc) or f"The export failed: {exc}"))
        self.app.pump.start(work)
        self.app.pump.kick()

    def _export_folder(self) -> str:
        """The app's output folder (the 'Save to folder' chosen, else Downloads)."""
        from rstools.fsutil import output_folder
        try:
            return output_folder(getattr(self.app.opts, "output_dir", "") or "")
        except Exception:
            return ""

    def clear_inputs(self):
        """Settings > Clear remembered inputs: every file box emptied and the comparison shown cleared; the task and
        the view options kept."""
        for var in self.vars.values():
            var.set("")
        self._clear()

    def _clear(self):
        if getattr(self, "_autosave_after", None):          # ticks made just before: saved, not lost
            self.after_cancel(self._autosave_after)
            self._autosave(background=True)
        self._fill_gen = getattr(self, "_fill_gen", 0) + 1   # a list still being filled stops
        self.result, self.raw, self.items, self.fresh, self.watch = None, None, {}, set(), {}
        self.confirmed, self.reopened, self._progress_for = {}, set(), ""
        self._result_files = {}
        self._ticks_for, self._save_loaded = ("", {}), False
        if hasattr(self, "days_note"):
            self.days_note.configure(text="(available after Compare)")
        if hasattr(self, "progress_lbl"):
            self.progress_lbl.configure(text="")
        self._days_known = set()
        for cb in self.day_cbs:
            cb.state(["disabled"])
        self.export_btn.state(["disabled"])
        for w in (self.filter_box, self.find_entry):         # nothing to filter or find until a comparison
            w.state(["disabled"])
        self.listv.delete(*self.listv.get_children())
        self.detail.delete(*self.detail.get_children())
        self.head.configure(text="")
        self._set_notes([])
        self.count_lbl.configure(text="")
        if hasattr(self, "route_pane"):
            self.route_pane.show_item(None)
        if not self.running:
            self.status.configure(text=READY)

    # ------------------------------------------------------------------ list and detail
    def _search_soon(self):
        if self._search_after:
            self.after_cancel(self._search_after)
        self._search_after = self.after(250, self._fill_list)

    def _view_changed(self):
        """A toggle changed: show the same comparison again with it (no need to read the files again)."""
        if not self.check_var.get() and self.filter_box.get() == "Differences only":
            self.filter_box.set("All")                 # paired trains are what is checked by eye
        elif self.check_var.get() and self.filter_box.get() == "Paired (check by eye)":
            self.filter_box.set("Differences only")
        if self.raw is None:
            return
        self.result = view(self.raw, self.ignore_var.get(), self.check_var.get())
        self.items = {it.key: it for it in self.result.items}
        self.fresh &= set(self.items)
        self._fill_list()

    def _visible(self):
        want = FILTERS[self.filter_box.get()]
        text = self.search.get().strip().casefold()
        for it in self.items.values():
            if want == "fresh":
                if it.key not in self.fresh:
                    continue
            elif want == "unconfirmed":
                if it.key in self.confirmed:
                    continue
            elif want == "confirmed":
                if it.key not in self.confirmed:
                    continue
            elif want == "reopened":
                if it.key not in self.reopened:
                    continue
            elif want is not None and it.state not in want:
                continue
            if text and text not in f"{it.group} {it.label} {it.status}".casefold():
                continue
            yield it

    def _fill_list(self):
        """List the trains for the filter and search. The first rows go in at once; a long list goes on in
        batches between events, so the window keeps responding (a newer fill replaces one still going)."""
        self._search_after = None
        keep = self.listv.selection()
        self._fill_gen = getattr(self, "_fill_gen", 0) + 1
        self.listv.delete(*self.listv.get_children())
        rows, total = [], 0
        for it in self._visible():
            total += 1
            if len(rows) < MAX_LIST:
                rows.append(it)
        extra = f" (first {MAX_LIST:,} shown - search to narrow)" if total > len(rows) else ""
        self.count_lbl.configure(text=f"{total:,} shown of {len(self.items):,}{extra}")
        self._progress_text()
        want = keep[0] if keep and any(it.key == keep[0] for it in rows) else None
        self._insert_rows(rows, 0, self._fill_gen, want)

    def _insert_rows(self, rows, start: int, gen: int, want):
        if gen != self._fill_gen or not self.winfo_exists():
            return                                       # a newer fill has started
        end = min(start + LIST_BATCH, len(rows))
        for it in rows[start:end]:
            tags = (it.state,) + (("fresh",) if it.key in self.fresh else ())
            self.listv.insert("", "end", iid=it.key, values=(self._tick(it.key), it.group,
                                                             ("* " if it.key in self.fresh else "") + it.label,
                                                             it.status), tags=tags)
        last = end >= len(rows)
        if start == 0 or last:
            target = want if want and self.listv.exists(want) else None
            if start == 0 and target is None and want is None:
                kids = self.listv.get_children()
                target = kids[0] if kids else None
            if target and not (start > 0 and self.listv.selection()):
                self.listv.selection_set(target)
                self.listv.see(target)
            elif start == 0 and not rows:
                self.detail.delete(*self.detail.get_children())
                self.head.configure(text="Nothing to show" if self.items else "")
                self._set_notes([])
        if not last:
            self.after(1, lambda: self._insert_rows(rows, end, gen, want))

    # ------------------------------------------------------------------ confirmations (manual checking)
    def _tick(self, key: str) -> str:
        return TICK if key in self.confirmed else ("!" if key in self.reopened else "")

    def _progress_text(self):
        if not self.items:
            self.progress_lbl.configure(text="")
            return
        done = len(set(self.confirmed) & set(self.items))
        text = f"{done:,} of {len(self.items):,} confirmed"
        if self.reopened:
            text += f"; {len(self.reopened)} changed since confirmed (!)"
        self.progress_lbl.configure(text=text)

    def _list_click(self, event):
        if self.listv.identify_column(event.x) == "#1" and self.listv.identify_region(event.x, event.y) == "cell":
            row = self.listv.identify_row(event.y)
            if row:
                self.toggle_confirmed(row)

    def toggle_confirmed(self, key: str = ""):
        """Tick (or untick) a train as confirmed: the selected one, or `key`."""
        from .progress import fingerprint
        if not key:
            sel = self.listv.selection()
            key = sel[0] if sel else ""
        it = self.items.get(key)
        if it is None:
            return
        if key in self.confirmed:
            del self.confirmed[key]
        else:
            self.confirmed[key] = fingerprint(it)
            self.reopened.discard(key)
        if self.listv.exists(key):
            self.listv.set(key, "ok", self._tick(key))
        self._progress_text()
        self._confirm_label()
        self._autosave_soon()

    def _confirm_label(self):
        """'Confirm' for a train not yet confirmed, 'Unconfirm' for one that is."""
        sel = self.listv.selection()
        done = bool(sel) and sel[0] in self.confirmed
        self.confirm_btn.configure(text="Unconfirm (Space)" if done else f"{TICK} Confirm (Space)")

    def _files_now(self) -> Dict[str, List[str]]:
        return {k: _split(self.vars[k].get()) for k, *_r in FILES[self.mode()] if _split(self.vars[k].get())}

    def _restore_progress(self, mode: str, files: Dict[str, List[str]]):
        """After a comparison: the confirmations for these files (restored from the automatic save the first time),
        checked against what is shown now."""
        from .progress import comparison_id, load_auto, reconcile
        ident = comparison_id(mode, files) if files else ""
        self._ticks_for = (mode, dict(files))
        if self._save_loaded and ident == self._progress_for:     # progress loaded from a file: kept for these
            self._save_loaded = False
            self._autosave_soon()
        if ident != self._progress_for:
            self._progress_for = ident
            saved = load_auto(mode, files) if files else None
            self.confirmed = dict(saved["confirmed"]) if saved else {}
            self.reopened = set(saved["changed"]) if saved else set()
        kept, changed = reconcile(self.confirmed, self.items.values())
        if changed:
            self.confirmed = kept
            self.reopened |= changed
            self._autosave_soon()

    def _autosave_soon(self):
        if self._autosave_after:
            self.after_cancel(self._autosave_after)
        self._autosave_after = self.after(800, lambda: self._autosave(background=True))

    def _autosave(self, background: bool = False):
        """Save the confirmations for these files. On the timer the file is written by a helper thread, so a
        slow drive never holds up the window."""
        from .progress import autosave_path
        self._autosave_after = None
        mode, files = self._ticks_for           # the comparison the ticks belong to, not the task now chosen
        if files and self.items:
            args = (autosave_path(mode, files), mode, files, dict(self.confirmed), self.get_state(),
                    set(self.reopened))
            self._saver.save(*args, wait=not background)

    def save_progress(self):
        """Save the files, options and confirmations to a file (to carry on later or pass to a colleague)."""
        from .progress import save
        if not self.items:
            messagebox.showinfo(TITLE, "Compare first, then save your progress.", parent=self)
            return
        path = filedialog.asksaveasfilename(parent=self, title="Save Live View progress", defaultextension=".json",
                                            initialfile=f"Live View progress {time.strftime('%d-%m-%Y %H%M')}",
                                            filetypes=[("Live View progress", "*.json")])
        if not path:
            return
        from rstools.fsutil import is_network_path, NETWORK_REFUSED
        if is_network_path(path):
            messagebox.showwarning(TITLE, NETWORK_REFUSED, parent=self)
            return
        if save(path, self.mode(), self._files_now(), self.confirmed, self.get_state(), self.reopened):
            self.status.configure(text=f"Progress saved: {path}")
        else:
            messagebox.showerror(TITLE, f"The progress could not be saved to:\n{path}\n\n"
                                        "Check the folder exists and you can save there, "
                                        "or choose another folder.", parent=self)

    def load_progress(self):
        """Load saved progress: the same files and options, compared again, with the confirmations restored."""
        from .progress import comparison_id, load
        if self.running:
            messagebox.showinfo(TITLE, "Wait for the comparison to finish (or stop it), then load the progress.",
                                parent=self)
            return
        path = filedialog.askopenfilename(parent=self, title="Load Live View progress",
                                          filetypes=[("Live View progress", "*.json"), ("All files", "*.*")])
        if not path:
            return
        try:
            data = load(path)
        except ValueError as exc:
            messagebox.showerror(TITLE, str(exc), parent=self)
            return
        self._clear()                           # the ticks shown now are saved for their own comparison first
        state = dict(data["state"])
        state.setdefault("mode", data["mode"])
        state["files"] = {k: SEP.join(v) for k, v in data["files"].items()}
        self.set_state(state)
        self.confirmed, self.reopened = dict(data["confirmed"]), set(data["changed"])
        self._progress_for = comparison_id(self.mode(), self._files_now())
        self._save_loaded = True                # saved once their comparison is shown (never under another's id)
        self.status.configure(text=f"Progress loaded ({len(self.confirmed)} confirmed, saved {data['saved']}).")
        self.run()

    def _checks_changed(self):
        self.app.opts.live_check_header = self.hdr_var.get()
        self.app.opts.live_check_timing = self.tim_var.get()
        self.app.save_app_settings()
        if self.result is not None:
            self.run(refresh=True)

    def _pax_changed(self):
        self.app.opts.live_passenger_only = self.pax_var.get()
        self.app.save_app_settings()
        if self.result is not None:
            self.run(refresh=True)

    def _show_selected(self):
        sel = self.listv.selection()
        it = self.items.get(sel[0]) if sel else None
        self.detail.delete(*self.detail.get_children())
        if it is None:
            return
        self.head.configure(text=f"{it.label} - {it.status} ({it.group})")
        self._rows, self._details_iid = {}, ""
        only = self.changed_only.get()
        shown = [r for r in it.rows if not only or r.state not in (SAME, "muted")]
        details = [r for r in it.rows if r.group == "details"]
        if details and (not only or any(r in shown for r in details)):
            # train prints: the train's details under one heading
            self._details_iid = self.detail.insert("", "end", values=self._details_label(details),
                                                   open=self._details_open(), tags=self._details_tags(details))
        for row in shown:
            parent = self._details_iid if row.group == "details" else ""
            iid = self.detail.insert(parent, "end", values=row.cells, tags=(row.state,) if row.state != SAME else ())
            self._rows[iid] = row
        if only and it.rows and not shown:
            self.detail.insert("", "end", values=["(every row is the same on both sides)"]
                               + [""] * (len(self.result.columns) - 1 if self.result else 0), tags=("muted",))
        self._item_notes = it.notes or ([it.status] if it.state != SAME else ["No differences."])
        self._set_notes(self._item_notes)
        if self.route_var.get():
            self.route_pane.show_item(it)

    # ------------------------------------------------------------------ train details (fold) and picked rows
    def _details_open(self) -> bool:
        return bool(getattr(self.app.opts, "live_details_open", False))

    def _fit(self, options, column: str) -> str:
        """The first of `options` that fits the column (the last, shortest one if none does)."""
        from tkinter import font
        f = font.nametofont("AppBold" if "AppBold" in font.names(self) else "TkDefaultFont", self)
        room = int(self.detail.column(column, "width")) - 2 * self._char_width()
        return next((t for t in options if f.measure(t) <= room), options[-1])

    def _details_label(self, details):
        differ = sum(1 for r in details if r.state not in (SAME, "muted"))
        arrow = "▼ " if self._details_open() else "▶ "
        title = self._fit([arrow + "Train Header Details", arrow + "Header Details", arrow + "Header"], "c0")
        info = (plural(len(details), "item")
                + (f" - {differ} {'differs' if differ == 1 else 'differ'}" if differ else "")
                + ("" if self._details_open() else "   (click to show)"))
        cells = [title] + [""] * (len(self.result.columns) - 1 if self.result else 0)
        if len(cells) > 2:
            cells[2] = info                        # in a wide column: nothing is clipped by the next one
        else:
            cells[0] = title + f" ({len(details)})"
        return cells

    def _details_tags(self, details):
        return ("dhead",) + ((CHANGED,) if any(r.state not in (SAME, "muted") for r in details) else ())

    def _toggle_details(self):
        self.app.opts.live_details_open = not self._details_open()
        self.app.save_app_settings()
        iid = self._details_iid
        details = [self._rows[k] for k in self.detail.get_children(iid)]
        self.detail.item(iid, open=self._details_open(), values=self._details_label(details))

    def _detail_click(self, event):
        if self._details_iid and self.detail.identify_row(event.y) == self._details_iid:
            self.detail.selection_remove(self._details_iid)
            self._toggle_details()

    def _row_picked(self):
        """A row clicked: highlighted right across (original and updated side by side), with its full values in
        the notes below; the train-details heading folds or unfolds instead."""
        sel = self.detail.selection()
        if not sel:
            return
        if sel[0] == self._details_iid:
            self._set_notes(["Train Header Details: click the heading (or press Enter) to show or hide them.", ""]
                            + list(getattr(self, "_item_notes", [])))
            return
        row = self._rows.get(sel[0])
        if row is None or self.result is None:
            return
        for iid in self.detail.tag_has("picked"):
            self.detail.item(iid, tags=tuple(t for t in self.detail.item(iid, "tags") if t != "picked"))
        self.detail.item(sel[0], tags=tuple(self.detail.item(sel[0], "tags")) + ("picked",))
        cols = self.result.columns
        shown = [f"{c}: {v}" for c, v in zip(cols, row.cells) if str(v).strip()]
        self._set_notes(["Selected row - " + "   |   ".join(shown), ""] + list(getattr(self, "_item_notes", [])))

    def _set_notes(self, lines):
        self.notes.configure(state="normal")
        self.notes.delete("1.0", "end")
        self.notes.insert("end", "\n".join(lines))
        self.notes.configure(state="disabled")

    def _find_key(self):
        if self.winfo_ismapped() or self.out_holder.winfo_ismapped():
            self.find_entry.focus_set()
            self.find_entry.select_range(0, "end")
            return "break"
        return None

    def _f3(self, direction):
        if (self.winfo_ismapped() or self.out_holder.winfo_ismapped()) and self.items:    # the pop-out too
            self.step(direction)
        return None

    def step(self, direction: int):
        """Select the next (or previous) train with differences in the list; every train listed when differences
        are not being checked (check by eye) or the filter shows trains without differences."""
        from .model import step_target
        kids = list(self.listv.get_children())
        sel = self.listv.selection()
        every = not self.check_var.get() or self.filter_box.get() not in DIFF_FILTERS
        k = step_target(kids, {k: self.items[k].state for k in kids if k in self.items}, sel[0] if sel else "",
                        direction, every)
        if k is not None:
            self.listv.selection_set(k)
            self.listv.see(k)
            self.listv.focus(k)

    # ------------------------------------------------------------------ watching the files
    def _watch_files(self):
        """Re-run the comparison when a compared file has been saved (and has stopped changing)."""
        self._watch_id = None
        if not (self.auto_var.get() and self.result is not None and not self.running and self.watch):
            return self._keep_watching()
        paths = list(self.watch)

        def look():                                      # the file times are read by a helper thread
            stamps = {}
            for p in paths:
                try:
                    stamps[p] = self._stamp(p)
                except Exception:
                    stamps[p] = None
            self.q.put(("stamps", stamps))
        self._watch_id = "looking"                      # no second timer while this look is going
        self.app.pump.start(look)
        self.app.pump.kick()

    def _stamps_read(self, stamps):
        """The file times read by _watch_files: compare again once a changed file has stopped changing."""
        self._watch_id = None
        try:
            if self.auto_var.get() and self.result is not None and not self.running and self.watch:
                changed = [p for p, st in self.watch.items() if p in stamps and stamps[p] != st]
                if changed:
                    now = tuple((p, stamps[p]) for p in changed)
                    if now == self._pending_change and all(s is not None for _p, s in now):
                        self._pending_change = None
                        self.run(refresh=True)          # unchanged since the last check: the save is complete
                    else:
                        self._pending_change = now
        finally:
            self._keep_watching()

    def _keep_watching(self):
        """Look for saved files every POLL_MS while a comparison is shown with 'Refresh when a file is saved'
        ticked; otherwise no timer runs."""
        if self._watch_id is None and self.auto_var.get() and self.result is not None and self.watch:
            self._watch_id = self.after(POLL_MS, self._watch_files)

    def _poll(self):
        try:
            while True:
                item = self.q.get_nowait()
                if item[0] == "stamps":                  # file times read for 'Refresh when a file is saved'
                    self._stamps_read(item[1])
                elif item[0] == "step":                  # each step read or compared moves the bar on
                    self.progress.set(self.progress.value + (0.9 - self.progress.value) * 0.3)
                elif item[0] == "done":
                    self.progress.finish()
                    self._loaded(*item[1:])
                elif item[0] == "exported":
                    _k, path, err = item
                    if err:
                        self.status.configure(text=err)
                        messagebox.showerror(TITLE, err, parent=self)
                    else:
                        from rstools.fsutil import excel_warning
                        warn = excel_warning([path])
                        self.status.configure(text=f"Exported to {path}")
                        if warn:
                            messagebox.showwarning(TITLE, warn, parent=self)
                        self.app.open_outputs([path])
                elif item[0] == "stopped":
                    self._again = False
                    self._finished()
                    self.progress.finish(False)
                    self.status.configure(text="Stopped")
                elif item[0] == "error":
                    _k, msg, refresh, stamps = item
                    self._finished()
                    if refresh:                          # e.g. a file saved while half-written: try later
                        self.watch.update(stamps)
                        self._keep_watching()
                        first = (msg.splitlines() or ["Failed"])[0]
                        self.status.configure(text=f"Refresh failed at {time.strftime('%H:%M:%S')}: {first} - "
                                                   "will try again when the file is saved.")
                    else:
                        self.status.configure(text=FAILED)
                        self.app.notify_done("Live View failed", (msg.splitlines() or ["Failed"])[0], False)
                        messagebox.showerror(TITLE, msg[:1500], parent=self)
        except queue.Empty:
            pass
