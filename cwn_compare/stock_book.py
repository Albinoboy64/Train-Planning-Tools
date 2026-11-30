"""Stock Tools: the station working book task (a mixin of `gui.App`)."""
from __future__ import annotations

import dataclasses
import os
import tkinter as tk
from functools import partial
from tkinter import filedialog, messagebox, ttk
from typing import Any, Dict, List, Optional

from rstools import theme
from rstools.autocomplete import Suggest
from rstools.branding import APP_NAME
from rstools.naming import plural
from rstools.widgets import Tooltip

from . import stock_jobs
from .options import Options
from .stock_specs import BOOK_GROUPS
from .gui_saved import SavedMixin


class StationBookMixin(SavedMixin):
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
        w: Any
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
        self.pump.start(partial(stock_jobs.book_operators, paths, token, self.q))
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
        self.pump.start(partial(stock_jobs.book_xml, path, token, self.q))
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
        self.pump.start(partial(stock_jobs.station_books, o, entries, merge, others, self.q))
        self.pump.kick()
