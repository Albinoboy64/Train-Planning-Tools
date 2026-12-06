"""Stock Tools: the berthing chart tasks, platform workings' berthing and other operators' trains (a mixin of
`gui.App`)."""
from __future__ import annotations

import dataclasses
import os
import tkinter as tk
from functools import partial
from tkinter import filedialog, messagebox, ttk
from typing import Callable, Dict, List

from rstools import theme
from rstools.branding import APP_NAME
from rstools.naming import plural
from rstools.widgets import Placeholder, Tooltip, folder_ready

from . import stock_jobs
from .options import Options
from .stock_specs import BERTH_MODES, LAYOUT_ROW
from .stock_book import StationBookMixin


class BerthingMixin(StationBookMixin):
    def edit_berth_notes(self):
        """Settings > Berthing notes, for the chart type chosen."""
        self.open_settings("Berthing notes", operator=self.berth_operator.get())

    # ------------------------------------------------------------ berthing charts
    def _build_berthing(self, left):
        bf = self.berth_frame = ttk.LabelFrame(left, text="1. Input", padding=8)
        bf.grid(row=3, column=0, sticky="ew")   # shown instead of the other input cards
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
                btn.grid(row=i + 1, column=2, sticky="e", pady=(6, 0))   # lined up with Output's Browse (C10)
                widgets.append((lab, box, btn))
            self.berth_rows[mode] = widgets
        self.use_others = tk.BooleanVar(value=True)
        self.use_others_cb = ttk.Checkbutton(bf, text="Include other operators' trains", variable=self.use_others)
        self.use_others_cb.grid(row=5, column=1, columnspan=2, sticky="w", padx=4, pady=(2, 0))
        Tooltip(self.use_others_cb, "Untick to leave the other operators' files out of this run (they stay in the box "
                                    "for next time). Their units are shown in grey; where a file has no unit types "
                                    "the headcode (berthing chart) or operator code (workings) stands in for it.")
        from rstools.berthing.issues import ISSUES
        self.berth_issue = tk.StringVar()
        self.berth_issue_lbl = ttk.Label(bf, text="Issue on cover:")
        self.berth_issue_lbl.grid(row=6, column=0, sticky="w", pady=(6, 0))
        self.berth_issue_entry = ttk.Combobox(bf, textvariable=self.berth_issue, width=18, values=["", *ISSUES])
        self.berth_issue_entry.grid(row=6, column=1, sticky="w", padx=4, pady=(6, 0))
        Placeholder(self.berth_issue_entry, "none, or pick a proof", fill=False)      # (C10)
        Tooltip(self.berth_issue_entry, "The line under the title on the cover: pick a proof or Final, or type your "
                                        "own. Leave it blank for none. The title is the timetable the XML is for "
                                        "(e.g. December 2026 Berthing Chart).")
        self.berth_issue_entry.bind("<FocusIn>", lambda _e: self._pick_section("berth"), add="+")
        # the location sets every chart starts from (Settings), and the choice for this one chart: named apart (C10)
        self.berth_edit_btn = ttk.Button(bf, text="Edit location sets...", command=self._edit_berths)
        self.berth_edit_btn.grid(row=6, column=2, sticky="ew", pady=(6, 0))
        self.berth_operator = tk.StringVar(value="SNGX")
        self.berth_leave_out: Dict[str, List[str]] = {}
        self.berth_add: Dict[str, List[str]] = {}
        self.berth_op_lbl = ttk.Label(bf, text="Chart for:")
        self.berth_op_lbl.grid(row=7, column=0, sticky="w", pady=(6, 0))
        ops = self.berth_op_frame = theme.Frame(bf)
        ops.grid(row=7, column=1, sticky="w", padx=4, pady=(6, 0))
        for i, (op, tip) in enumerate((("SNGX", "Southern / Gatwick Express: the app's built-in layout, or the layout "
                                                "of a chart you choose."),
                                       ("TLGN", "Thameslink / Great Northern: a sheet for every place TLGN units berth "
                                                "overnight in the XML (not depots), showing TLGN units only."))):
            rb = ttk.Radiobutton(ops, text=op, value=op, variable=self.berth_operator,
                                 command=self._berth_operator_changed)
            rb.grid(row=0, column=i, sticky="w", padx=(0, 12))
            Tooltip(rb, tip)
        self.berth_places_btn = ttk.Button(bf, text="Locations on this chart...", command=self._choose_locations)
        self.berth_places_btn.grid(row=7, column=2, sticky="ew", pady=(6, 0))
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
        self.berth_summary = tk.BooleanVar(value=False)
        summary_cb = self.berth_summary_cb = ttk.Checkbutton(
            bf, text="Add a front page with each location's counts", variable=self.berth_summary)
        summary_cb.grid(row=11, column=0, columnspan=3, sticky="w", pady=(2, 0))
        Tooltip(summary_cb, "A Summary sheet after the cover: units leaving, arriving and stabled at each "
                            "siding location every day, sidings over capacity, and units of each type against the "
                            "diagrams. It updates as you change the chart in Excel.")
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
        (self.berth_summary_cb.grid if mode in ("berth_make", "berth_round", "berth_blank", "berth_compare")
         else self.berth_summary_cb.grid_remove)()                     # every chart the app saves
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
        op = self.berth_operator.get()
        mode = self.mode.get() if self.mode.get() in LAYOUT_ROW else "berth_make"
        files = self._berth_paths(mode)
        at = LAYOUT_ROW[mode]
        xmls = [p for p in files[:at] if p and os.path.isfile(p)]
        layout = files[at] if op == "SNGX" and files[at] and os.path.isfile(files[at]) else ""
        self.configure(cursor="watch")          # a chart chosen as the layout is read first, on a helper thread
        self.berth_places_btn.state(["disabled"])
        self.pump.start(partial(stock_jobs.chart_layout, op, xmls, layout, self.q))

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
        if not folder_ready(self, APP_NAME, o.output_dir):   # a missing one offered (C16)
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
        self.pump.start(partial(stock_jobs.berthing, mode, files, o, self.q))
        self.pump.kick()
