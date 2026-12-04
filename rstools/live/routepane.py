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
from typing import Any, Optional

from rstools import theme
from rstools.widgets import HOVER, Tooltip, stripe_tag, table_colours, table_look

COLUMNS = (("loc", "Location", 240), ("arr", "Arr", 64), ("dep", "Dep / pass", 84), ("plat", "Plat", 52),
           ("line", "Line", 60), ("path", "Path", 60), ("note", "", 200))
TRAIN = "#F08C00"
DONE = "#1E6EDC"
AHEAD = "#9AA5B8"                    # the part of the route still to run (DONE: already run)
JUNCTION = "#C0504D"
LIVE_MS = 1000                      # Real time: the slider moved on once a second
LOOKUP_MS = 250                     # a train's route is read once the selection has rested this long
STRIP_HEIGHT = 58                   # the strip's height at 100% scaling and normal text size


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
        self._live_last = 0.0
        self._poll_job = None
        self._lookup_job = None
        self._menu: Optional[tk.Menu] = None    # the table's right-click menu (made once)
        self._busy = False
        self._quiet = False
        self._fg = "#14213D"
        self.op: Optional[str] = None           # the GTR operator of the train shown
        self._build()

    # ------------------------------------------------------------------ layout
    def _build(self):
        opts = self.tab.app.opts
        ttk.Separator(self).pack(fill="x", pady=(0, 6))
        head = theme.Frame(self)
        head.pack(fill="x")
        head.columnconfigure(1, weight=1)
        ttk.Label(head, text="Planned route", font="AppBold").grid(row=0, column=0, sticky="w")
        self.title = ttk.Label(head, text="", wraplength=900, justify="left")
        self.title.grid(row=0, column=1, sticky="w", padx=(8, 0))
        self.op_lbl = tk.Label(head, text="", font="AppBold", padx=6, pady=1)
        self.op_lbl.grid(row=0, column=3, sticky="e", padx=(8, 0))
        self.op_lbl.grid_remove()
        self.version = ttk.Combobox(head, state="readonly", width=48)
        self.version.grid(row=0, column=2, sticky="e", padx=(8, 0))
        self.version.bind("<<ComboboxSelected>>", lambda _e: self._version_picked())
        self.version.grid_remove()
        bar = theme.Frame(self)
        bar.pack(fill="x", pady=(4, 0))
        self.live_var = tk.BooleanVar(value=bool(getattr(opts, "live_route_live", False)))
        live = ttk.Checkbutton(bar, text="Real time", variable=self.live_var, command=self._live_toggled)
        live.pack(side="left")
        Tooltip(live, "Run the train through its journey at real speed (a second each second) from the time shown. "
                      "Move the slider, click the strip or pick a timing point to choose the time; it carries on "
                      "from there.")
        self.time_lbl = ttk.Label(bar, text="--:--", font="AppBold", width=9)      # (room for '01:10 +1')
        self.time_lbl.pack(side="left", padx=(10, 0))
        self.slider = ttk.Scale(bar, from_=0, to=1, orient="horizontal", command=self._slid)
        self.slider.pack(side="left", fill="x", expand=True, padx=6)
        from rstools.widgets import jump_on_click
        jump_on_click(self.slider)                   # a click on the bar goes to that point of the journey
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
        self.strip = tk.Canvas(self, height=STRIP_HEIGHT, highlightthickness=1, background="white", takefocus=1)
        self.strip.pack(fill="x", pady=(4, 2))
        self.strip.bind("<Configure>", lambda _e: self._draw_strip())
        self.strip.bind("<Button-1>", self._strip_click)
        for key, step in (("<Left>", -1), ("<Right>", 1)):       # the previous / next timing point
            self.strip.bind(key, lambda _e, s=step: self._step(s))  # type: ignore[misc]
        self.strip.bind("<Home>", lambda _e: self._at(self.route.start) if self.route is not None else None)
        body = theme.Frame(self)
        body.pack(fill="both", expand=True)
        body.columnconfigure(0, weight=1)
        body.rowconfigure(0, weight=1)
        self.table = ttk.Treeview(body, columns=[c for c, _t, _w in COLUMNS], show="headings", height=6,
                                  selectmode="browse")
        table_look(self.table)
        for col, text, width in COLUMNS:
            self.table.heading(col, text=text)
            self.table.column(col, width=width, minwidth=40, stretch=col == "note", anchor="w")
        self.table.grid(row=0, column=0, sticky="nsew")
        sb = ttk.Scrollbar(body, orient="vertical", command=self.table.yview)
        sb.grid(row=0, column=1, sticky="ns")
        self.table.configure(yscrollcommand=sb.set)
        self.table.bind("<Double-1>", lambda _e: self._row_to_time())
        self.table.bind("<Return>", lambda _e: self._row_to_time())
        self.table.bind("<Button-3>", self._row_menu)
        for key in ("<Shift-F10>", "<App>"):                    # the menu from the keyboard
            try:
                self.table.bind(key, lambda _e: self._row_menu(None))
            except tk.TclError:                                 # (no menu key on this system)
                pass
        self.retheme(getattr(self.tab.app, "palette", {}) or {})
        self.rescale()

    def rescale(self):
        """Widths, the strip and the text sized for the display's scaling and the Live View's A- / A+."""
        from rstools.theme import px
        zoom = self.tab.zoom_factor() if hasattr(self.tab, "zoom_factor") else 1.0
        try:
            for col, _text, width in COLUMNS:
                self.table.column(col, width=int(px(self, width) * zoom))
            from tkinter import font
            if "LiveText" in font.names(self):
                self.table.configure(style="Live.Treeview")
            self.strip.configure(height=int(px(self, STRIP_HEIGHT) * zoom))
        except tk.TclError:
            return
        self._draw_strip()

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
        if p:
            table_colours(self.table, p)
        self._draw_strip()

    # ------------------------------------------------------------------ which XML, which train
    def xml_path(self) -> str:
        """The XML to read the route from: the task's own (updated first), else the one chosen here, else the
        track map view's."""
        tab = self.tab
        own = tab.task_xml_files()
        for key in ("xb", "xa"):
            if own.get(key):
                return own[key]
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
            if self.live_var.get() and self._job is None:       # shown again after being hidden: Real time goes on
                import time
                self._live_last = time.monotonic()
                self._schedule()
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

        def work():
            from rstools.trackmap.route import RouteError, routes_for
            try:
                day: Optional[int] = min(days) if days else None
                found = routes_for(xml, code, day, near)
                pick = found[0] if found else None
                self.q.put((req, xml, code, found, pick, day, ""))
            except RouteError as exc:
                self.q.put((req, xml, code, [], None, None, str(exc)))
            except Exception as exc:                  # shown, and in the error log
                from rstools import errorlog
                self.q.put((req, xml, code, [], None, None, errorlog.describe(exc)))

        def start():
            self._lookup_job = None
            if req != self._req:
                return                                # another train picked since
            self._busy = True
            threading.Thread(target=work, daemon=True).start()
            if self._poll_job is None:
                self._poll()
        if self._lookup_job is not None:              # picked quickly one after another: only the last is read
            try:
                self.after_cancel(self._lookup_job)
            except tk.TclError:
                pass
        self._lookup_job = self.after(LOOKUP_MS, start)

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

    def _got(self, req, xml, code, found, pick, day, error):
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
        self._set_route(pick, None)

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
        if self.op:                                   # (no operator told: no label - Tk has no colour '')
            self.op_lbl.configure(text=self.op, background=colour(self.op, DONE), foreground="white")
            self.op_lbl.grid()
        else:
            self.op_lbl.configure(text="")
            self.op_lbl.grid_remove()
        lo, hi = route.start - 600, route.end + 600
        self.slider.configure(from_=lo, to=hi)
        if t is None:
            t = route.start if not lo <= self.t <= hi else self.t
        self._fill_table()
        self._at(t)
        if self.live_var.get():
            import time
            self._live_last = time.monotonic()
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
                              tags=(("junction",) if p.junction else ()) + stripe_tag(i))

    def _at(self, t: int):
        """Show the train at t: the time, the slider, the strip, the rows passed and the row it is at."""
        self.t = int(t)
        r = self.route
        if r is None:
            return
        from rstools.trackmap.engine import clock_day
        self.time_lbl.configure(text=clock_day(self.t))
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
            hover = [HOVER] if HOVER in self.table.item(str(i), "tags") else []
            self.table.item(str(i), tags=(*tags, *stripe_tag(i), *hover))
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
        r: Any = self.route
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
        c.create_line(x0, y, x1, y, fill=AHEAD, width=3)
        now = max(r.start, min(r.end, self.t))
        from rstools.trackmap.operators import colour
        c.create_line(x0, y, self._x_of(now, x0, x1), y, fill=colour(self.op, DONE), width=4)
        last_end = {-1: -1e9, 1: -1e9}               # labels above (-1) and below (1): where the last one ended
        side = -1
        from tkinter import font as tkfont
        font = "LiveText" if "LiveText" in tkfont.names(self) else "TkDefaultFont"
        char = max(tkfont.nametofont(font, self).measure("0"), 1) * 0.5      # half a character's width
        y = int(c.winfo_height() / 2) if c.winfo_height() > 20 else y
        gap = max(15, int(char * 4))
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
                c.create_line(x, y - 3, x, y + 3, fill=AHEAD)
            if not (p.stops or p.junction):
                continue
            text = p.name if len(p.name) <= 22 else p.name[:21] + "…"
            half = len(text) * char
            anchor, lx = "center", x                 # the first and last names kept inside the strip
            if x - half < 2:
                anchor, lx = "w", 2
            elif x + half > w - 2:
                anchor, lx = "e", w - 2
            left = lx if anchor == "w" else lx - 2 * half if anchor == "e" else lx - half
            for s in (side, -side):                  # where it fits: above or below, else left out
                if left > last_end[s] + 4 or end:
                    c.create_text(lx, y + s * gap, text=text, font=font, anchor=anchor,  # type: ignore[call-overload]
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
        self._at(int(float(value)))

    def _strip_click(self, event):
        r = self.route
        if r is None:
            return
        w = max(self.strip.winfo_width(), 200)
        frac = (event.x - 16) / max(w - 32, 1)
        self._at(int(r.start + frac * (r.end - r.start)))

    def _row_to_time(self):
        sel = self.table.selection()
        if self.route is None or not sel:
            return
        self._at(self.route.points[int(sel[0])].first)

    def _step(self, direction: int):
        """The time moved to the previous / next timing point (the strip, from the keyboard)."""
        r = self.route
        if r is None:
            return
        times = sorted({p.first for p in r.points})
        nxt = [x for x in times if x > self.t][:1] if direction > 0 else [x for x in times if x < self.t][-1:]
        if nxt:
            self._at(nxt[0])

    def _row_menu(self, event):
        """The row's menu: at the mouse, or (event None: Shift+F10 / the menu key) under the row with focus."""
        row = self.table.identify_row(event.y) if event is not None else (self.table.focus()
                                                                        or (self.table.selection() or ("",))[0])
        if not row or self.route is None:
            return
        self.table.selection_set(row)
        p = self.route.points[int(row)]
        if self._menu is None:
            self._menu = tk.Menu(self, tearoff=0)
        menu = self._menu
        menu.delete(0, "end")
        menu.add_command(label=f"Go to {_hhmm(p.first)} (the train at {p.name})", command=self._row_to_time)
        menu.add_command(label=f"Show {p.name} on the track map at {_hhmm(p.first)}",
                         command=lambda: self.to_map(False, p.first))
        if event is not None:
            x, y = event.x_root, event.y_root
        else:
            box = self.table.bbox(row) or (0, 0, 0, 0)
            x, y = self.table.winfo_rootx() + 40, self.table.winfo_rooty() + box[1] + box[3]
        try:
            menu.tk_popup(x, y)
        finally:
            menu.grab_release()

    def _live_toggled(self):
        self.tab.app.opts.live_route_live = self.live_var.get()
        self.tab.app.save_app_settings()            # kept at once (not only when the app closes)
        if self.live_var.get():
            import time
            self._live_last = time.monotonic()
            if self.route is not None:
                self._schedule()
        elif self._job is not None:
            self.after_cancel(self._job)
            self._job = None

    def _schedule(self):
        if self._job is not None:
            self.after_cancel(self._job)
        self._job = self.after(LIVE_MS, self._live_tick)

    def _live_tick(self):
        """Real time: the time moved on by the seconds gone since the last tick (the slider can still be moved)."""
        self._job = None
        if not self.live_var.get() or self.route is None:
            return
        import time
        now = time.monotonic()
        gone = int(now - self._live_last)
        if gone > 0:
            self._live_last += gone
            if self.t < self.route.end + 600:       # run on to just after it arrives, then wait there
                self._at(self.t + gone)
        self._schedule()

    # ------------------------------------------------------------------ track map
    def to_map(self, follow: bool, t: Optional[int] = None):
        r = self.route
        if r is None or not self.xml:
            return
        from rstools.trackmap.window import open_view
        win = open_view(self.tab.app)
        if follow and self.live_var.get():          # Real time here: the map plays in Real time too
            win.play_real_time()
        day = self.day if self.day is not None and r.runs(self.day) else (min(r.days) if r.days else None)
        win.show_train(self.xml, r.train, day, self.t if t is None else t, follow=follow, near=r.start)

    def stop(self):
        for job in (self._job, self._poll_job, self._lookup_job):
            if job is not None:
                try:
                    self.after_cancel(job)
                except tk.TclError:
                    pass
        self._job = self._poll_job = self._lookup_job = None
        self._busy = False
