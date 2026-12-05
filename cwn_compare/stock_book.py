"""Stock Tools: the station working book task (a mixin of `gui.App`)."""
from __future__ import annotations

import dataclasses
import os
import tkinter as tk
from functools import partial
from tkinter import filedialog, messagebox, ttk
from typing import Dict, List, Optional

from rstools import theme
from rstools.autocomplete import Suggest
from rstools.branding import APP_NAME
from rstools.naming import plural
from rstools.widgets import Pill, Pills, Placeholder, Tooltip, folder_ready

from . import stock_jobs
from .options import Options
from .stock_specs import BOOK_GROUPS
from .gui_saved import SavedMixin


class StationBookMixin(SavedMixin):
    def _build_station_book(self, of):
        """Station Working Book options (shown instead of the comparison options)."""
        sb = self.book_frame = theme.Frame(of)
        sb.grid(row=0, column=0, rowspan=5, columnspan=3, sticky="new")
        sb.lower()                              # at the top of the frame: first for the Tab key too
        sb.columnconfigure(1, weight=1)
        self.book_vars = {k: tk.StringVar() for k in ("station", "platforms", "list", "timetable",
                                                      "services", "label", "merge")}
        self.book_group = tk.StringVar(value=BOOK_GROUPS[0][1])
        self.book_hidden_ops: List[str] = []          # merged operators left out of the book (unticked)
        self._book_ops: List[str] = []
        # UI audit C9: one list of the stations to make (Add / Remove / Clear) and one group for the other
        # operators (their files, Add / Remove, and which operators are shown). The settings behind the boxes are
        # the same as before (a ';' list of stations, a ';' list of files), so saved settings, the command line and
        # the books made are unchanged.
        def label(r: int, text: str):
            ttk.Label(sb, text=text).grid(row=r, column=0, sticky="nw" if r in (2, 7) else "w", pady=1)
        label(0, "Station:")
        self.book_station_box = ttk.Combobox(sb, textvariable=self.book_vars["station"], style="Suggest.TCombobox")
        Suggest(self.book_station_box, lambda: self._book_stations)
        self.book_station_box.grid(row=0, column=1, sticky="ew", padx=(4, 0), pady=1)
        add = ttk.Button(sb, text="Add to list", command=self._add_book_station)
        add.grid(row=0, column=2, sticky="ew", padx=(4, 0), pady=1)
        label(1, "Platforms (optional):")
        ttk.Entry(sb, textvariable=self.book_vars["platforms"]).grid(row=1, column=1, sticky="ew", padx=(4, 0),
                                                                    pady=1)
        label(2, "Stations to make:")
        self.book_list_box = self._book_listbox(sb, 2, self.book_vars["list"], short=False)
        lb = theme.Frame(sb)
        lb.grid(row=2, column=2, sticky="new", padx=(4, 0), pady=1)
        lb.columnconfigure(0, weight=1)
        ttk.Button(lb, text="Remove", command=lambda: self._book_remove(self.book_list_box, "list")).grid(
            row=0, column=0, sticky="ew")
        ttk.Button(lb, text="Clear", command=lambda: self.book_vars["list"].set("")).grid(row=1, column=0,
                                                                                       sticky="ew", pady=(2, 0))
        label(3, "Operator:")
        w = ttk.Combobox(sb, textvariable=self.book_group, state="readonly",
                         values=[lab for _k, lab in BOOK_GROUPS])
        w.bind("<<ComboboxSelected>>", lambda _e: self._book_group_changed())
        w.grid(row=3, column=1, sticky="ew", padx=(4, 0), pady=1)
        label(4, "Timetable:")
        ttk.Entry(sb, textvariable=self.book_vars["timetable"]).grid(row=4, column=1, sticky="ew", padx=(4, 0),
                                                                    pady=1)
        label(5, "Services line:")
        services = ttk.Entry(sb, textvariable=self.book_vars["services"])
        services.grid(row=5, column=1, sticky="ew", padx=(4, 0), pady=1)
        self.book_services_hint = Placeholder(services)        # the operator's own line, used when left blank
        self.book_group.trace_add("write", lambda *_a: self._show_services_default())
        self._show_services_default()
        label(6, "Sheet name:")
        ttk.Entry(sb, textvariable=self.book_vars["label"]).grid(row=6, column=1, sticky="ew", padx=(4, 0), pady=1)
        label(7, "Other operators (optional):")
        self.book_merge_box = self._book_listbox(sb, 7, self.book_vars["merge"], short=True)
        mb = theme.Frame(sb)
        mb.grid(row=7, column=2, sticky="new", padx=(4, 0), pady=1)
        mb.columnconfigure(0, weight=1)
        ttk.Button(mb, text="Add...", command=self._add_book_merge).grid(row=0, column=0, sticky="ew")
        ttk.Button(mb, text="Remove", command=lambda: self._book_remove(self.book_merge_box, "merge")).grid(
            row=1, column=0, sticky="ew", pady=(2, 0))
        Tooltip(self.book_merge_box, "Other operators' files: their trains at the station are merged into the book, "
                                     "marked with the operator. Attune XML is preferred (it has the unit diagrams, "
                                     "so it gives the stock); a VPT export or an Attune Single Train Report (F3) "
                                     "print, PDF or Word, also works but the stock is blank. Add... or drop files.")
        label(8, "Operators shown:")
        # a button like the others (drawn by the theme), whose list of operators opens under it
        self.book_ops_button = ttk.Button(sb, text="(none added)", command=self._book_ops_post)
        self.book_ops_menu = tk.Menu(self.book_ops_button, tearoff=False)
        self.book_ops_vars: Dict[str, tk.BooleanVar] = {}
        Tooltip(self.book_ops_button, "Tick the other operators whose trains are shown in the book. The list comes "
                                      "from the operators found in the other operators' files.")
        self.book_ops_button.grid(row=8, column=1, sticky="w", padx=(4, 0), pady=1)
        rows = range(9)
        label(len(rows), "Sheets:")
        self.book_day_vars = {dt: tk.BooleanVar(value=True) for dt in ("SX", "SO", "Su")}
        Pills(sb, [Pill(dt, v, group="day") for dt, v in self.book_day_vars.items()]).grid(
            row=len(rows), column=1, sticky="w", padx=(4, 0), pady=(4, 1))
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
        sb.bind("<Configure>", lambda _e: self._book_columns())
        sb.grid_remove()

    def _book_columns(self):
        """The output card's boxes below the book's own rows start where the book's boxes do."""
        sb = self.book_frame
        width = (sb.grid_bbox(0, 0) or (0, 0, 0, 0))[2] if sb.winfo_manager() else 0
        if int(self.out_frame.columnconfigure(0)["minsize"]) != width:
            self.out_frame.columnconfigure(0, minsize=width)

    def _book_ops_post(self):
        b = self.book_ops_button
        self.book_ops_menu.tk_popup(b.winfo_rootx(), b.winfo_rooty() + b.winfo_height())

    def _book_listbox(self, parent, row: int, var: tk.StringVar, short: bool) -> tk.Listbox:
        """A list of the ';'-separated entries of `var` (file names only when `short`), kept in step with it."""
        frame = theme.Frame(parent)
        frame.grid(row=row, column=1, sticky="ew", padx=(4, 0), pady=1)
        frame.columnconfigure(0, weight=1)
        p = getattr(self, "palette", None) or theme.PALETTES["light"]
        box = tk.Listbox(frame, height=3, selectmode="extended", activestyle="none", exportselection=False,
                         relief="flat", borderwidth=1, highlightthickness=1, background=p["field"],
                         foreground=p["fg"], selectbackground=p["select"],
                         selectforeground=p.get("select_fg", p["fg"]), highlightbackground=p["border"],
                         highlightcolor=p["accent"])
        # (_edged: the theme keeps its edge when the colours change)
        box._edged = True      # type: ignore[attr-defined]
        box.grid(row=0, column=0, sticky="ew")
        sb = ttk.Scrollbar(frame, orient="vertical", command=box.yview)
        sb.grid(row=0, column=1, sticky="ns")
        box.configure(yscrollcommand=sb.set)

        def fill(*_a):
            box.delete(0, "end")
            for entry in _entries(var.get()):
                box.insert("end", os.path.basename(entry.strip('"')) if short else entry)
        var.trace_add("write", fill)
        fill()
        key = "merge" if short else "list"
        box.bind("<Delete>", lambda _e: self._book_remove(box, key))
        return box

    def _book_remove(self, box: tk.Listbox, key: str):
        """Take the entries picked in a list out of it (the setting behind it changes with them)."""
        picked = set(box.curselection())
        if not picked:
            return
        kept = [e for i, e in enumerate(_entries(self.book_vars[key].get())) if i not in picked]
        self.book_vars[key].set("; ".join(kept))

    def _book_group_key(self) -> str:
        """'TLGN' / 'SNGX' / 'GTR' for the operator chosen."""
        label = self.book_group.get()
        return next((k for k, lab in BOOK_GROUPS if lab == label), "TLGN")

    def _book_group_changed(self):
        """A services text that is one operator's default is cleared, so the book uses the new operator's."""
        from rstools.stationbook import BOOK_OPERATORS
        if self.book_vars["services"].get().strip() in {v[1] for v in BOOK_OPERATORS.values() if v[1]}:
            self.book_vars["services"].set("")
        self._show_services_default()
        self._update_name_hint()

    def _show_services_default(self):
        """The operator's own services line, greyed in the empty box: what the book uses when it is left blank."""
        from rstools.stationbook import BOOK_OPERATORS
        default = BOOK_OPERATORS.get(self._book_group_key(), ("", ""))[1]
        self.book_services_hint.configure(text=default or "(none)")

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
                                ("Network Rail CIF", ".cif", ".mca"), ("Attune F3 print", ".pdf", ".docx", ".docm")),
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
        plats = self.book_vars["platforms"].get().strip().replace(";", ",")   # ';' separates the stations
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
            self._forget_book_xml()                  # no XML now: the last one's stations and note go
            return
        self.book_note.configure(text="Reading the XML...")
        self.pump.start(partial(stock_jobs.book_xml, path, token, self.q))
        self.pump.kick()

    def _forget_book_xml(self):
        self._book_stations = []
        self.book_station_box.configure(values=[])
        self.book_note.configure(text="")

    def _book_xml_read(self, token, stations, timetable, days, error, start=""):
        if token != self._book_token:
            return
        if start:
            self.after(200, lambda: self.rules_reminder(start))
        if error:
            self._forget_book_xml()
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
        from rstools.stationbook import StationBookError, parse_platforms
        for station, plats in entries or [(o.book_station, o.book_platforms)]:
            try:
                parse_platforms(plats)               # before the XML is read, as on the command line
            except StationBookError as exc:
                messagebox.showwarning(APP_NAME, f"{station}: {exc}", parent=self)
                return
        if not o.book_days:
            messagebox.showwarning(APP_NAME, "Tick at least one sheet (SX, SO or Su).", parent=self)
            return
        if not folder_ready(self, APP_NAME, o.output_dir):   # a missing one offered (C16)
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


def _entries(text: str) -> List[str]:
    """The entries of a ';'-separated list (stations, or files), in order."""
    return [e.strip() for e in text.split(";") if e.strip()]
