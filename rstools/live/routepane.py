"""The Live View's route pane (shown with 'Train route' ticked): the selected train's whole planned journey from an
Attune XML - a strip of its timing points with the train where the plan has it, and a table of every point with its
times, platform, line and path, junctions marked - at a time picked on the slider or in real time. The reading and
the working out are in rstools.trackmap.route; this only draws."""
from __future__ import annotations

import os
import queue
import threading
import tkinter as tk
from tkinter import filedialog, ttk
from typing import Optional

from rstools.widgets import Tooltip

COLUMNS = (("loc", "Location", 240), ("arr", "Arr", 64), ("dep", "Dep / pass", 84), ("plat", "Plat", 52),
           ("line", "Line", 60), ("path", "Path", 60), ("note", "", 200))
TRAIN = "#F08C00"
DONE = "#1E6EDC"
TODO = "#9AA5B8"
JUNCTION = "#C0504D"
LIVE_MS = 5000


def _hhmm(t: Optional[int]) -> str:
    from rstools.trackmap.route import clock
    return "" if t is None else clock(t)


class RoutePane(ttk.Frame):
    def __init__(self, master, tab):
        super().__init__(master, padding=(0, 6, 0, 0))
        self.tab = tab                          # the LiveTab (its files, the app's options, the track map)
        self.q: "queue.Queue" = queue.Queue()
        self.routes: list = []                  # the versions of the train shown (route.Route)
        self.route = None
        self.day: Optional[int] = None
        self.xml = ""
        self.t = 0
        self._req = 0
        self._want = ("", "", "")               # (xml, label, key) shown or asked for
        self._job = None
        self._poll_job = None
        self._busy = False
        self._quiet = False
        self._fg = "#14213D"
        self.op: Optional[str] = None           # the GTR operator of the train shown
        self._build()

    # ------------------------------------------------------------------ layout
    def _build(self):
        opts = self.tab.app.opts
        ttk.Separator(self).pack(fill="x", pady=(0, 6))
        head = ttk.Frame(self)
        head.pack(fill="x")
        head.columnconfigure(1, weight=1)
        ttk.Label(head, text="Planned route", font="AppBold").grid(row=0, column=0, sticky="w")
        self.title = ttk.Label(head, text="", wraplength=900, justify="left")
        self.title.grid(row=0, column=1, sticky="w", padx=(8, 0))
        self.op_lbl = tk.Label(head, text="", font=("Segoe UI", 8, "bold"), padx=6, pady=1)
        self.op_lbl.grid(row=0, column=3, sticky="e", padx=(8, 0))
        self.op_lbl.grid_remove()
        self.version = ttk.Combobox(head, state="readonly", width=48)
        self.version.grid(row=0, column=2, sticky="e", padx=(8, 0))
        self.version.bind("<<ComboboxSelected>>", lambda _e: self._version_picked())
        self.version.grid_remove()
        bar = ttk.Frame(self)
        bar.pack(fill="x", pady=(4, 0))
        self.live_var = tk.BooleanVar(value=bool(getattr(opts, "live_route_live", False)))
        live = ttk.Checkbutton(bar, text="Real time", variable=self.live_var, command=self._live_toggled)
        live.pack(side="left")
        Tooltip(live, "Show where the train is now by the plan (the computer's clock and today's day). Untick to move "
                      "through its journey with the slider.")
        self.time_lbl = ttk.Label(bar, text="--:--", font="AppBold", width=7)
        self.time_lbl.pack(side="left", padx=(10, 0))
        self.slider = ttk.Scale(bar, from_=0, to=1, orient="horizontal", command=self._slid)
        self.slider.pack(side="left", fill="x", expand=True, padx=6)
        self.map_btn = ttk.Button(bar, text="Show on track map", command=lambda: self.to_map(False))
        self.map_btn.pack(side="left")
        self.follow_btn = ttk.Button(bar, text="Follow on track map", command=lambda: self.to_map(True))
        self.follow_btn.pack(side="left", padx=(4, 0))
        Tooltip(self.follow_btn, "Open the track map view at the place the train is, and move the map with it from "
                                 "place to place as the time moves (Play, or Real time there).")
        self.xml_btn = ttk.Button(bar, text="Plan XML...", command=self._choose_xml)
        self.xml_btn.pack(side="left", padx=(8, 0))
        Tooltip(self.xml_btn, "The Attune XML the route is read from: the comparison's own XML when the task has one, "
                              "else the one chosen here, else the track map view's.")
        self.status = ttk.Label(self, text="", wraplength=1000, justify="left")
        self.status.pack(fill="x", pady=(4, 0))
        self.status.bind("<Configure>", lambda e: self.status.configure(wraplength=max(e.width - 8, 200)))
        self.strip = tk.Canvas(self, height=58, highlightthickness=0, background="white")
        self.strip.pack(fill="x", pady=(4, 2))
        self.strip.bind("<Configure>", lambda _e: self._draw_strip())
        self.strip.bind("<Button-1>", self._strip_click)
        body = ttk.Frame(self)
        body.pack(fill="both", expand=True)
        body.columnconfigure(0, weight=1)
        body.rowconfigure(0, weight=1)
        self.table = ttk.Treeview(body, columns=[c for c, _t, _w in COLUMNS], show="headings", height=6,
                                  selectmode="browse")
        for col, text, width in COLUMNS:
            self.table.heading(col, text=text)
            self.table.column(col, width=width, minwidth=40, stretch=col == "note", anchor="w")
        self.table.grid(row=0, column=0, sticky="nsew")
        sb = ttk.Scrollbar(body, orient="vertical", command=self.table.yview)
        sb.grid(row=0, column=1, sticky="ns")
        self.table.configure(yscrollcommand=sb.set)
        self.table.bind("<Double-1>", lambda _e: self._row_to_time())
        self.table.bind("<Button-3>", self._row_menu)
        self.retheme(getattr(self.tab.app, "palette", {}) or {})

    def retheme(self, p: dict):
        bg = p.get("field") or "white"
        try:
            self.strip.configure(background=bg)
        except tk.TclError:
            pass
        self._fg = p.get("fg") or "#14213D"
        self.table.tag_configure("past", foreground=p.get("muted") or "#8A8A8A")
        self.table.tag_configure("now", background=p.get("d_changed") or "#FFE8C2")
        self.table.tag_configure("junction", foreground=JUNCTION)
        self._draw_strip()

    # ------------------------------------------------------------------ which XML, which train
    def xml_path(self) -> str:
        """The XML to read the route from: the task's own (updated first), else the one chosen here, else the
        track map view's."""
        from .gui_tab import FILES, _split
        tab = self.tab
        for key in ("xb", "xa"):
            if any(sp[0] == key for sp in FILES[tab.mode()]):
                paths = [p for p in _split(tab.vars[key].get()) if p.lower().endswith(".xml") and os.path.isfile(p)]
                if paths:
                    return paths[0]
        opts = tab.app.opts
        for path in (getattr(opts, "live_route_xml", ""), getattr(opts, "trackmap_xml", "")):
            if path and os.path.isfile(path):
                return path
        return ""

    def _choose_xml(self):
        opts = self.tab.app.opts
        start = os.path.dirname(getattr(opts, "live_route_xml", "") or "") or None
        path = filedialog.askopenfilename(parent=self, title="Choose the Attune XML to read train routes from",
                                          initialdir=start,
                                          filetypes=[("Attune diagram XML", "*.xml"), ("All files", "*.*")])
        if path:
            opts.live_route_xml = os.path.normpath(path)
            self.tab.app.save_app_settings()
            self._want = ("", "", "")
            self.show_item(self.tab.selected_item())

    def show_item(self, item):
        """Show the route of a Live View item's train (looked up in the background)."""
        if item is None:
            self._clear("Pick a train in the list to see its planned route.")
            return
        from rstools.trackmap.route import item_hint
        xml = self.xml_path()
        want = (xml, item.label, item.key)
        if want == self._want and self.route is not None:
            return
        self._want = want
        code, days, near = item_hint(item.label, item.key)
        if not code:
            self._clear(f"'{item.label}' is not a train (no headcode), so it has no route.")
            return
        if not xml:
            self._clear("No Attune XML to read the route from: use Plan XML... (or open one in the track map view).")
            return
        self.status.configure(text=f"Reading {code}'s route from {os.path.basename(xml)}...")
        self._req += 1
        req = self._req
        live = self.live_var.get()

        def work():
            from rstools.trackmap.route import RouteError, now_on_plan, routes_for, running_now
            try:
                day: Optional[int] = None
                t = None
                if live:
                    day, t = now_on_plan()
                elif days:
                    day = min(days)
                found = routes_for(xml, code, day, near)
                pick = found[0] if found else None
                if live and found:
                    pick, t = running_now(found, day if day is not None else 0, t or 0)
                self.q.put((req, xml, code, found, pick, day, t, ""))
            except RouteError as exc:
                self.q.put((req, xml, code, [], None, None, None, str(exc)))
            except Exception as exc:                  # shown, and in the error log
                from rstools import errorlog
                self.q.put((req, xml, code, [], None, None, None, errorlog.describe(exc)))
        self._busy = True
        threading.Thread(target=work, daemon=True).start()
        if self._poll_job is None:
            self._poll()

    def _poll(self):
        self._poll_job = None
        try:
            while True:
                self._got(*self.q.get_nowait())
        except queue.Empty:
            pass
        try:
            if self._busy and self.winfo_exists():
                self._poll_job = self.after(100, self._poll)
        except tk.TclError:
            pass

    def _got(self, req, xml, code, found, pick, day, t, error):
        if req != self._req:
            return
        self._busy = False
        if error:
            self._clear(error.splitlines()[0])
            return
        if not found or pick is None:
            self._clear(f"{code} is not a train in {os.path.basename(xml)}.")
            return
        self.xml, self.routes, self.day = xml, found, day
        several = len(found) > 1
        if several:
            self.version.configure(values=[r.label() for r in found])
            self.version.set(pick.label())
            self.version.grid()
        else:
            self.version.grid_remove()
        self._set_route(pick, t)

    def _version_picked(self):
        label = self.version.get()
        r = next((r for r in self.routes if r.label() == label), None)
        if r is not None:
            self._set_route(r, None)

    def _set_route(self, route, t: Optional[int]):
        from rstools.trackmap.operators import colour, route_operator
        self.route = route
        units = " + ".join(route.units)
        fleets = ", ".join(route.fleets)
        self.op = route_operator(route.fleets, route.units, route.headcode)
        self.title.configure(text=route.label() + (f"   Units: {units}" if units else "")
                             + (f" ({fleets})" if fleets else ""))
        self.op_lbl.configure(text=self.op or "", background=colour(self.op, ""), foreground="white")
        if self.op:
            self.op_lbl.grid()
        else:
            self.op_lbl.grid_remove()
        lo, hi = route.start - 600, route.end + 600
        self.slider.configure(from_=lo, to=hi)
        if t is None:
            t = route.start if not lo <= self.t <= hi else self.t
        self._fill_table()
        self._at(t)
        if self.live_var.get():
            self._schedule()

    def _clear(self, text: str):
        self.route, self.routes = None, []
        self.title.configure(text="")
        self.op_lbl.grid_remove()
        self.version.grid_remove()
        self.table.delete(*self.table.get_children())
        self.strip.delete("all")
        self.time_lbl.configure(text="--:--")
        self.status.configure(text=text)

    # ------------------------------------------------------------------ drawing
    def _fill_table(self):
        self.table.delete(*self.table.get_children())
        r = self.route
        if r is None:
            return
        last = len(r.points) - 1
        for i, p in enumerate(r.points):
            note = []
            if i == 0:
                note.append("Starts")
            elif i == last:
                note.append("Terminates")
            elif not p.stops:
                note.append("Junction (pass)" if p.junction else "Pass")
            elif not p.passenger:
                note.append("Operational stop")
            if p.junction and p.stops:
                note.append("Junction")
            if p.gap:
                note.append("no leg in the XML from the point before")
            if p.estimated:
                note.append("time estimated (not in the XML)")
            dep = p.dep if i < last else None
            arr = p.arr if i > 0 and p.stops else None
            mark = "~" if p.estimated else ""
            self.table.insert("", "end", iid=str(i), values=(p.name, mark + _hhmm(arr) if arr is not None else "",
                                                             mark + _hhmm(dep) if dep is not None else "",
                                                             p.plat, p.line, p.path, ", ".join(note)),
                              tags=("junction",) if p.junction else ())

    def _at(self, t: int):
        """Show the train at t: the time, the slider, the strip, the rows passed and the row it is at."""
        self.t = int(t)
        r = self.route
        if r is None:
            return
        from rstools.trackmap.route import clock
        self.time_lbl.configure(text=clock(self.t))
        self._quiet = True
        try:
            self.slider.set(self.t)
        finally:
            self._quiet = False
        w = r.where(self.t)
        for i, p in enumerate(r.points):
            tags = ["junction"] if p.junction else []
            if i == w.index and w.state in ("at", "moving") or (w.state == "before" and i == 0):
                tags.append("now")
            elif i < w.index or w.state == "after" or (w.state == "moving" and i <= w.index):
                tags.append("past")
            self.table.item(str(i), tags=tuple(tags))
        if self.live_var.get() or w.state in ("at", "moving"):
            self.table.see(str(min(w.next, len(r.points) - 1)))
        jn = r.junctions()
        via = ""
        if jn:
            via = "  Junctions: " + ", ".join(p.name + (f" ({p.line})" if p.line else "") for p in jn[:8])
            via += f" and {len(jn) - 8} more" if len(jn) > 8 else ""
        runs = ""
        if self.live_var.get() and self.day is not None and not r.runs(self.day) and not (
                r.end > 86400 and r.runs((self.day - 1) % 7)):
            from rstools.days import DAY_NAMES
            runs = f"Does not run on {DAY_NAMES[self.day]} (runs {r.days_text()}). "
        notes = ("  Note: " + "; ".join(r.notes) + ".") if r.notes else ""
        self.status.configure(text=runs + r.describe(self.t) + via + notes)
        self._draw_strip()

    def _x_of(self, t: float, x0: float, x1: float) -> float:
        r = self.route
        span = max(r.end - r.start, 1)
        return x0 + (x1 - x0) * (t - r.start) / span

    def _draw_strip(self):
        c = self.strip
        c.delete("all")
        r = self.route
        if r is None or not r.points:
            return
        w = max(c.winfo_width(), 200)
        x0, x1, y = 16, w - 16, 30
        fg = self._fg
        c.create_line(x0, y, x1, y, fill=TODO, width=3)
        now = max(r.start, min(r.end, self.t))
        from rstools.trackmap.operators import colour
        c.create_line(x0, y, self._x_of(now, x0, x1), y, fill=colour(self.op, DONE), width=4)
        last_end = {-1: -1e9, 1: -1e9}               # labels above (-1) and below (1): where the last one ended
        side = -1
        font = ("Segoe UI", 8)
        for i, p in enumerate(r.points):
            x = self._x_of(p.first if p.stops else p.time, x0, x1)
            end = i in (0, len(r.points) - 1)
            if p.junction and not p.stops:
                c.create_polygon(x, y - 5, x + 5, y, x, y + 5, x - 5, y, fill=JUNCTION, outline="")
            elif p.stops:
                rad = 5 if end else 4
                c.create_oval(x - rad, y - rad, x + rad, y + rad, fill="white" if not end else fg, outline=fg,
                              width=2)
            else:
                c.create_line(x, y - 3, x, y + 3, fill=TODO)
            if not (p.stops or p.junction):
                continue
            text = p.name if len(p.name) <= 22 else p.name[:21] + "…"
            half = len(text) * 3.1
            anchor, lx = "center", x                 # the first and last names kept inside the strip
            if x - half < 2:
                anchor, lx = "w", 2
            elif x + half > w - 2:
                anchor, lx = "e", w - 2
            left = lx if anchor == "w" else lx - 2 * half if anchor == "e" else lx - half
            for s in (side, -side):                  # where it fits: above or below, else left out
                if left > last_end[s] + 4 or end:
                    c.create_text(lx, y + s * 15, text=text, font=font, anchor=anchor,
                                  fill=JUNCTION if p.junction and not p.stops else fg)
                    last_end[s] = left + 2 * half
                    side = -s
                    break
        w_ = r.where(self.t)
        if w_.state in ("at", "moving") or w_.state == "before" and self.t >= r.start - 600:
            tx = self._x_of(now, x0, x1)
            c.create_polygon(tx - 7, y - 7, tx + 9, y, tx - 7, y + 7, fill=TRAIN, outline="#9C5A00")

    # ------------------------------------------------------------------ time
    def _slid(self, value):
        if self._quiet or self.route is None:
            return
        if self.live_var.get():
            self.live_var.set(False)
            self._live_toggled()
        self._at(int(float(value)))

    def _strip_click(self, event):
        r = self.route
        if r is None:
            return
        w = max(self.strip.winfo_width(), 200)
        frac = (event.x - 16) / max(w - 32, 1)
        if self.live_var.get():
            self.live_var.set(False)
            self._live_toggled()
        self._at(int(r.start + frac * (r.end - r.start)))

    def _row_to_time(self):
        sel = self.table.selection()
        if self.route is None or not sel:
            return
        if self.live_var.get():
            self.live_var.set(False)
            self._live_toggled()
        self._at(self.route.points[int(sel[0])].first)

    def _row_menu(self, event):
        row = self.table.identify_row(event.y)
        if not row or self.route is None:
            return
        self.table.selection_set(row)
        p = self.route.points[int(row)]
        menu = tk.Menu(self, tearoff=0)
        menu.add_command(label=f"Go to {_hhmm(p.first)} (the train at {p.name})", command=self._row_to_time)
        menu.add_command(label=f"Show {p.name} on the track map at {_hhmm(p.first)}",
                         command=lambda: self.to_map(False, p.first))
        menu.tk_popup(event.x_root, event.y_root)

    def _live_toggled(self):
        self.tab.app.opts.live_route_live = self.live_var.get()
        if self.live_var.get():
            self._want = ("", "", "")                # the version running now may be another one
            self.show_item(self.tab.selected_item())
        elif self._job is not None:
            self.after_cancel(self._job)
            self._job = None

    def _schedule(self):
        if self._job is not None:
            self.after_cancel(self._job)
        self._job = self.after(LIVE_MS, self._live_tick)

    def _live_tick(self):
        self._job = None
        if not self.live_var.get() or self.route is None or not self.winfo_ismapped():
            if self.live_var.get() and self.route is not None:
                self._schedule()                     # hidden for now: looked at again later
            return
        from rstools.trackmap.route import now_on_plan
        day, t = now_on_plan()
        if self.day is not None and day != self.day:
            self._want = ("", "", "")
            self.show_item(self.tab.selected_item())
            return
        if self.route.end > 86400 and t < 86400 and self.route.start > t + 3 * 3600:
            t += 86400                               # the train runs on past midnight
        self._at(t)
        self._schedule()

    # ------------------------------------------------------------------ track map
    def to_map(self, follow: bool, t: Optional[int] = None):
        r = self.route
        if r is None or not self.xml:
            return
        from rstools.trackmap.window import open_view
        win = open_view(self.tab.app)
        if follow and self.live_var.get():
            win.live_var.set(True)
            win._live_toggled()
        day = self.day if self.day is not None and r.runs(self.day) else (min(r.days) if r.days else None)
        win.show_train(self.xml, r.train, day, self.t if t is None else t, follow=follow, near=r.start)

    def stop(self):
        for job in (self._job, self._poll_job):
            if job is not None:
                try:
                    self.after_cancel(job)
                except tk.TclError:
                    pass
        self._job = self._poll_job = None
