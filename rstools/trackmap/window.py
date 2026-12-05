"""The track map view window: a track diagram page with the units standing at a station or siding drawn on it, through
the day (drag the time slider, step train by train or play the day) or berthed overnight with their next day's
workings. Reading and matching are in rstools.trackmap.engine and placing the labels in rstools.trackmap.scene; this
only draws.

How it is used: drop the route's track diagram PDFs (and its Timetable Planning Rules, for platform and siding lengths)
and the Attune XML anywhere on the window, then pick a station or siding: the page showing most of it is found and
drawn by itself."""
from __future__ import annotations

import os
import queue
import re
import threading
import time
import tkinter as tk
import tkinter.font as tkfont
from tkinter import filedialog, messagebox, ttk
from typing import Any, Callable, Dict, List, Literal, Optional, Sequence, Tuple, cast

from rstools import theme
from rstools.branding import APP_NAME
from rstools.widgets import Placeholder, debounce, touchpad_deltas, watch
from rstools.days import DAY_NAMES

TITLE = f"{APP_NAME} - Track map view"
COLOURS = {"running": "#6E6E80", "siding": "#5DAA45", "points": "#C0504D", "platform": "#A6469A"}
SMOOTH_WAIT_MS = 250                 # the view still this long (not playing or dragged): the bars drawn smoothly
UNIT = ("#1E6EDC", "#5B9BF0")                    # units of one train, alternately
OVER = "#D83A3A"
PICKED = "#F08C00"
TEXT = "#14213D"
MAP_TEXT = "#8A8A8A"
TRACK_TEXT = "#5E6A80"                           # signal and points numbers beside a train
SPEEDS = {"1 min / s": 60, "5 min / s": 300, "15 min / s": 900}
REAL_TIME = "Real time"             # a speed too: a second of the day each second, from the time shown
SPEED_CHOICES = [REAL_TIME] + list(SPEEDS)
POLL_MS = (100, 1000)                # the helpers' answers read: often while one is working, else once a second
LIVE_STEP_MS = 33                   # Real time: a picture about 30 times a second while trains move on the page
                                    # (placed to the part second, so they glide); with none moving, once a second
PLAY_MS = (16, 100)                 # played fast: a picture every 16 ms (60 a second), or as long as one takes to
                                    # draw where that is longer (never more than half the time spent drawing), at most
                                    # 100 ms; the day moved on by the time that passed, so a slow picture never slows it
SHOW = (("headcodes", "Headcodes", True), ("diagrams", "Diagrams", True), ("types", "Unit types", True),
        ("times", "Times", False), ("length", "Cars, not units", False), ("alltext", "All map text", False),
        ("operators", "Operator colours", True), ("moving", "Trains between stations", True),
        ("otherops", "Other operators", True))
GHOST = "#B4BCCB"                                # the original version of a train compared (drawn under, pale)
GHOST_LINE = "#5E6A80"
DAY_MODE, NIGHT_MODE = "Through the day", "Overnight berthing"
_OPEN: dict = {}


class MenuEntry:
    """A menu entry's on or off, read and set as a button's is (state / instate), so work that greyed its button
    while it ran greys its entry in the Maps menu instead."""

    def __init__(self):
        self.off = False

    def state(self, spec):
        for s in spec:
            if s in ("disabled", "!disabled"):
                self.off = s == "disabled"

    def instate(self, spec) -> bool:
        return all(self.off == (s == "disabled") for s in spec)

    def menu_state(self) -> Literal["normal", "disabled"]:
        return "disabled" if self.off else "normal"


VPT_HINT = ("Optional: keeps moving trains on their booked running lines (fast, slow...). A VPT beside the XML is "
            "used by itself.")   # the VPT box's tooltip


def open_view(app, xml: str = "") -> "TrackMapWindow":
    """The track map window (one only), brought to the front; `xml` (the file just compared in the Live View) is
    shown in place of the one it showed last."""
    win = _OPEN.get("win")
    if win is not None:
        try:
            win.deiconify()
            win.lift()
        except tk.TclError:
            win = None
    if win is None:
        win = TrackMapWindow(app)
        _OPEN["win"] = win
    if xml and os.path.normcase(os.path.normpath(xml)) != os.path.normcase(os.path.normpath(
            win.xml_var.get().strip() or ".")):
        win.xml_var.set(os.path.normpath(xml))         # (its places are read by the trace)
    return win


def _trains_of(group, cars: Dict[str, int]):
    """Units not on the page as trains, for listing (no position)."""
    from .scene import TrainDraw, _trains
    return [TrainDraw(("", ""), t, (0.0, 0.0), (0.0, 0.0), 0.0, sum(cars.get(s.fleet) or 4 for s in t))
            for t in _trains(group)]


WINDOW_SIZE = (1320, 860)


def fit_size(want, area) -> str:
    """'WxH+X+Y': `want` (width, height) cut to the work area (left, top, right, bottom) less a margin for the
    window's frame, centred on it."""
    left, top, right, bottom = area
    w, h = min(want[0], right - left - 40), min(want[1], bottom - top - 80)
    return f"{w}x{h}+{left + max(0, (right - left - w) // 2)}+{top + max(0, (bottom - top - h) // 3)}"


def fix_notes(most: int = 3) -> List[str]:
    """The line shown under the map list when rows of the user's map_fixes.csv were skipped (IMP-39)."""
    from .fixes import problems, user_path
    bad = problems()
    if not bad:
        return []
    more = f"; and {len(bad) - most} more" if len(bad) > most else ""
    return [f"{len(bad)} row{'s' if len(bad) != 1 else ''} of your track map fixes ({user_path()}) "
            f"{'were' if len(bad) != 1 else 'was'} left out: " + "; ".join(bad[:most]) + more]


def initial_geometry(win) -> str:
    from rstools.theme import px, screen_area
    # the main window's display (the new window has no place of its own yet: Windows' main display)
    main = getattr(win, "master", None) or win
    return fit_size((px(win, WINDOW_SIZE[0]), px(win, WINDOW_SIZE[1])), screen_area(main))


def _opts(app):
    return getattr(app, "opts", None)



def _short_book(book: str) -> str:
    """A book's name as the Page box gives it: 'Kent' for 'Kent Track Diagrams November 2024 VIC4 Update', so the
    page's own name and how many platforms it shows are not cut off."""
    short = re.split(r"(?i)\s+track\s+diagrams?(?![a-z])", book, maxsplit=1)[0].strip(" -")
    return short or book


class TrackMapWindow(tk.Toplevel):
    def __init__(self, app):
        self._jobs: set = set()                      # the window's after() jobs still to run (cancelled on close)
        self._workers: List[threading.Thread] = []   # helper threads that may still send answers
        self._poll_job: Optional[str] = None
        self._tick_job = None                        # the next picture while playing
        self._tick_last: Optional[float] = None      # (when the last one was drawn; seconds of the day not yet
        self._tick_carry = 0.0                       # shown)
        self._slide_job = None                       # the slider dragged: drawn once the events so far are handled
        self._ends: Dict[int, Tuple[Any, Dict]] = {}  # each train's stand ends at its stops here (running.stand_ends)
        super().__init__(app)
        self.app = app
        self.title(TITLE)
        self.geometry(initial_geometry(self))        # fits the screen it opens on (a 1366 x 768 laptop too)
        self.configure(background=(theme.CURRENT or theme.PALETTES["light"])["bg"])   # (its edges round the map)
        from rstools.theme import px
        self.minsize(min(px(self, 900), self.winfo_screenwidth() - 40), min(px(self, 600),
                                                                           self.winfo_screenheight() - 80))
        self.q: "queue.Queue" = queue.Queue()
        self.view = None
        self.t = 8 * 3600
        self.playing = False
        self.k = 1.0                                 # screen pixels per page point
        self.ox = self.oy = 0.0                      # page point at the canvas's top left
        self._req = 0                                # the latest show request (older answers are dropped)
        self._places_req = 0                         # the latest read of the XML's places (likewise)
        self._places: List[str] = []
        self._pages: List[Tuple[Tuple[str, int], str]] = []
        self._choices: list = []                    # the pages that may show the place (engine.PageChoice), best first
        self._picked: Optional[int] = None           # the train clicked (its place in the picture shown) ...
        self._pick_key: Optional[Tuple[str, int]] = None     # ... and which it is (its first unit, when it came)
        self._scene = None
        self._xml_job = None
        self._drag = None
        self._quiet = False
        self._fitted = False
        self._alltext = None
        self._labels: tuple = (None, [], [])        # (page, all text), names shown, signal / points numbers
        self._outdated: List[str] = []              # kept maps an older version read (drop their PDFs again)
        self._follow = None                         # the train followed through its journey (route.Route) ...
        self._follow_place = ""                     # ... and the place last shown for it
        self._want: Optional[str] = None            # once the next picture is in: the train to pick there
        self._routes: list = []                     # the day's trains, for the follow box (route.Route)
        self._other_paths: List[str] = []           # other operators' files (XML, VPT, CIF, F3 print) ...
        self._other_routes: list = []               # ... their trains on the day shown (route.Route, operator set)
        self._other_colours: Dict[str, str] = {}    # ... and each operator's colour
        self._others_req = 0
        self._all_routes: list = []                 # the day's trains and the other operators' (a new list on change)
        self._page_routes: Optional[tuple] = None    # (view, the day's trains, those running over its page)
        self._run_seen: Dict[int, Any] = {}          # trains whose stations the page's places know
        self._live_job = None                       # Real time playing: the next picture
        self._live_last = 0.0
        self._t_part = 0.0                           # the part second after self.t, while playing: where the trains
        #                                              on their way are drawn (self.t stays whole seconds)
        self._compare = None                        # two versions of a train compared (route.Comparison) ...
        self._ghost = None                          # ... the original plan's view of the same page and place
        self._play_when_shown = False
        self._ops: Dict[tuple, Optional[str]] = {}  # (fleet, unit, train) -> its GTR operator
        self._graphs: dict = {}                     # id(page) -> (page, its track network: running.TrackGraph)
        self._run_places = None                     # (view, running.Places): where timing points are on its page
        self._picking: Optional[Tuple[str, str, str]] = None     # a road whose track is being picked by hand ...
        self._picking_page: Optional[Tuple[str, int]] = None     # ... on this page
        self._hand_keys: List[Tuple[str, str, str]] = []         # (TIPLOC, road, name) of the 'pick' links
        self.font = tkfont.Font(family="Segoe UI", size=8)
        self.bold = tkfont.Font(family="Segoe UI", size=8, weight="bold")
        self._fonts: Dict[int, tkfont.Font] = {}
        self._strokes: tuple = (None, [])           # (page, its track worth drawing: raster.Stroke)
        self._widths: Dict[Tuple[str, str], int] = {}  # (texts' widths, remembered: _width)
        self._smooth_job: Optional[str] = None       # (the trains' bars drawn smoothly once the view is still)
        self._bars_img: Optional[tk.PhotoImage] = None
        self._track_img: Optional[tk.PhotoImage] = None    # the track as drawn smoothly (kept while shown)
        self._zoom_job: Optional[str] = None        # the picture drawn after a burst of wheel notches
        self._busy = False                          # a place being found (the pointer shows it over the map)
        self._build()
        self._fill_maps()
        self.protocol("WM_DELETE_WINDOW", self._close)
        self.bind("<Escape>", self._escape)          # Esc: cancels a pick, else closes the map (IMP-15)
        self._enable_drops()
        opts = _opts(app)
        self._other_paths = [p for p in (getattr(opts, "trackmap_others", []) if opts else []) if os.path.isfile(p)]
        self._others_note()
        vpt = getattr(opts, "trackmap_vpt", "") if opts else ""
        self._vpt_path = vpt if isinstance(vpt, str) and os.path.isfile(vpt) else ""
        self._vpt_by_hand = bool(getattr(opts, "trackmap_vpt_by_hand", False)) if opts else False
        self._vpt_matched: Optional[int] = None
        self._vpt_job: Optional[str] = None
        self._vpt_typing = True
        self._show_vpt_path(self._vpt_path)
        watch(self.vpt_var, self, self._vpt_typed)
        self._vpt_note()
        xml = getattr(opts, "trackmap_xml", "") if opts else ""
        if xml and os.path.isfile(xml):
            self.place_var.set(getattr(opts, "trackmap_place", ""))
            self.xml_var.set(xml)                    # (its places are read by the trace, then the place shown)
        self.after(50, self._hint)
        self.after(100, self._poll)
        self.after(200, self._check_outdated)
        self._warm_stop = threading.Event()          # the kept maps read in the background while the window opens
        self.after(300, self._warm_up)

    def _warm_up(self):
        from .engine import warm_up
        threading.Thread(target=lambda: warm_up(self._warm_stop), daemon=True).start()

    # ------------------------------------------------------------------ jobs (cancelled when the window closes)
    def after(self, ms, func=None, *args):          # type: ignore[override]
        if func is None:
            return super().after(ms)  # type: ignore[call-arg]
        box: List[str] = []

        def run(*a):
            self._jobs.discard(box[0] if box else "")
            return func(*a)
        job = super().after(ms, run, *args)
        box.append(job)
        self._jobs.add(job)
        return job

    def after_idle(self, func, *args):              # type: ignore[override]
        return self.after("idle", func, *args)

    def after_cancel(self, id):                      # type: ignore[override]
        self._jobs.discard(id)
        super().after_cancel(id)

    # ------------------------------------------------------------------ layout
    def _build(self):
        top = ttk.Frame(self, padding=(12, 8, 12, 4))
        top.pack(fill="x")
        ttk.Label(top, text="Attune XML:").grid(row=0, column=0, sticky="w")
        self.xml_var = tk.StringVar()
        xml_box = ttk.Entry(top, textvariable=self.xml_var, width=62)
        xml_box.grid(row=0, column=1, columnspan=3, sticky="we", padx=4)
        if getattr(self.app, "_dnd", ""):               # the same hint as the tabs' boxes, where drops work
            Placeholder(xml_box, "Drop a file here", fill=False)
        ttk.Button(top, text="Browse...", command=self._browse_xml).grid(row=0, column=4, sticky="w")
        ttk.Label(top, text="Day:").grid(row=0, column=5, sticky="e", padx=(12, 2))
        import datetime
        self.day_var = tk.StringVar(value=DAY_NAMES[datetime.date.today().weekday()])     # today, to start with
        self._day_chosen = False                    # picked by the user (or a train followed): kept as it is
        day_box = ttk.Combobox(top, textvariable=self.day_var, values=list(DAY_NAMES), state="readonly", width=11)
        day_box.grid(row=0, column=6, sticky="w")
        day_box.bind("<<ComboboxSelected>>", lambda _e: self._day_picked())
        self.mode_var = tk.StringVar(value=DAY_MODE)
        modes = theme.Frame(top)
        modes.grid(row=0, column=7, sticky="w", padx=(12, 0))
        for text in (DAY_MODE, NIGHT_MODE):
            ttk.Radiobutton(modes, text=text, value=text, variable=self.mode_var,
                            command=self._mode_changed).pack(side="left", padx=(0, 8))

        ttk.Label(top, text="VPT (optional):").grid(row=1, column=0, sticky="w", pady=(4, 0))
        self.vpt_var = tk.StringVar()
        vpt_box = ttk.Entry(top, textvariable=self.vpt_var, width=62)
        vpt_box.grid(row=1, column=1, columnspan=3, sticky="we", padx=4, pady=(4, 0))
        if getattr(self.app, "_dnd", ""):
            Placeholder(vpt_box, "Drop a file here", fill=False)
        from rstools.widgets import Tooltip as _VptTip
        _VptTip(vpt_box, VPT_HINT)                       # what it is for (the line beside it says what it did)
        ttk.Button(top, text="Browse...", command=self._choose_vpt).grid(row=1, column=4, sticky="w", pady=(4, 0))
        self.vpt_info = ttk.Label(top, text="", style="Small.TLabel")
        self.vpt_info.grid(row=1, column=5, columnspan=3, sticky="w", padx=(12, 0), pady=(4, 0))
        ttk.Label(top, text="Station or siding:").grid(row=2, column=0, sticky="w", pady=(6, 0))
        self.place_var = tk.StringVar()
        self.place_box = ttk.Combobox(top, textvariable=self.place_var, width=30)
        self.place_box.grid(row=2, column=1, sticky="w", padx=4, pady=(6, 0))
        self.place_box.bind("<<ComboboxSelected>>", lambda _e: self._manual_show())
        self.place_box.bind("<Return>", lambda _e: self._manual_show(), add="+")
        from rstools.autocomplete import Suggest
        Suggest(self.place_box, lambda: self._places, on_pick=lambda _n: self._manual_show())
        ttk.Label(top, text="Page:").grid(row=2, column=2, sticky="e", pady=(6, 0))
        self.page_var = tk.StringVar()
        self.page_box = ttk.Combobox(top, textvariable=self.page_var, state="readonly", width=44)
        self.page_box.grid(row=2, column=3, columnspan=2, sticky="we", padx=4, pady=(6, 0))   # (long titles)
        self.page_box.bind("<<ComboboxSelected>>", lambda _e: self._show(page=self._page_index()))
        btns = theme.Frame(top)
        btns.grid(row=2, column=5, columnspan=3, sticky="w", padx=(12, 0), pady=(6, 0))
        ttk.Button(btns, text="Add PDFs...", command=self._add_pdfs).pack(side="left")
        # the kept maps' upkeep, in one menu: each entry is greyed while its work runs (as its button was)
        self.cover_btn, self.regen_btn, self.trim_btn = MenuEntry(), MenuEntry(), MenuEntry()
        self.maps_btn = ttk.Button(btns, text="Maps ▾", command=self._maps_menu)
        self.maps_btn.pack(side="left", padx=(6, 0))
        from rstools.widgets import Progress, Tooltip as _Tip
        _Tip(self.maps_btn, "Coverage report: every place units stand at between trains on the day, with the page "
                            "that shows it (saved as a workbook).\nRegenerate maps: read every kept track map again "
                            "from its PDF (after an update of the app, or when a map looks wrong), with the XMLs "
                            "read afresh too. It can take a few minutes.\nTrim maps: keep only the pages the XML's "
                            "trains (and the VPT's) use - the places they call at, the pages each place is found "
                            "on, and the next page each way - and one copy of pages two books draw the same. Saves "
                            "space and time; Include all pages brings every page back from the PDFs.")
        self.regen_bar = ttk.Progressbar(btns, mode="determinate", maximum=1.0, length=160)
        self.regen = Progress(self.regen_bar)          # (its text goes in the status line, made below)
        self.others_btn = ttk.Button(btns, text="Other operators' files...", command=self._others_menu)
        self.others_btn.pack(side="left", padx=(6, 0))
        _Tip(self.others_btn, "Draw other operators' trains on the map too, from their Attune XML, VPT, Network Rail "
                              "CIF or Attune F3 print: shown while they run over the page and while they stand at "
                              "a stop (their files have no unit diagrams), in a colour each with Operator colours "
                              "ticked. Show > Other operators hides or shows them.")
        self.lib = ttk.Label(btns, text="", style="Small.TLabel")
        self.lib.pack(side="left", padx=(8, 0))
        top.columnconfigure(3, weight=1)
        self.status = theme.collapse_empty(ttk.Label(top, text="", style="Small.TLabel", wraplength=1200,
                                                     justify="left"))
        self.status.grid(row=3, column=0, columnspan=8, sticky="w", pady=(6, 0))
        self.regen.label = self.status
        self.old_note = ttk.Label(top, text="", foreground=OVER, wraplength=1200, justify="left")
        self.old_note.grid(row=4, column=0, columnspan=8, sticky="w", pady=(2, 0))
        self.old_note.grid_remove()

        self.bar = ttk.Frame(self, padding=(12, 0, 12, 4))
        self.bar.pack(fill="x")
        self.time_lbl = ttk.Label(self.bar, text="08:00", font="AppHead", width=8)     # (room for '01:10 +1')
        self.time_lbl.grid(row=0, column=0)
        back = ttk.Button(self.bar, text="<<", width=3, command=lambda: self._step(-1))
        back.grid(row=0, column=1)
        self.play_btn = ttk.Button(self.bar, text="Play", width=6, command=self._toggle_play)
        self.play_btn.grid(row=0, column=2, padx=2)
        fwd = ttk.Button(self.bar, text=">>", width=3, command=lambda: self._step(1))
        fwd.grid(row=0, column=3)
        self.step_btns = [back, fwd, self.play_btn]
        from rstools.widgets import Tooltip
        Tooltip(back, "Step back (Left arrow)")
        Tooltip(fwd, "Step forward (Right arrow)")
        self.speed_var = tk.StringVar(value="5 min / s")
        speed = ttk.Combobox(self.bar, textvariable=self.speed_var, values=SPEED_CHOICES, state="readonly",
                             width=10)
        speed.grid(row=0, column=4, padx=6)
        speed.bind("<<ComboboxSelected>>", lambda _e: self._speed_changed())
        from rstools.widgets import Tooltip
        Tooltip(speed, "How fast Play moves the time. Real time plays at real speed (a second of the day each "
                       "second) from the time shown; the slider, << and >> still choose the time of day, and it "
                       "carries on from there.")
        self.slider = ttk.Scale(self.bar, from_=0, to=30 * 3600, orient="horizontal", command=self._slid)
        self.slider.grid(row=0, column=5, sticky="we", padx=6)
        self.slider.set(self.t)
        from rstools.widgets import jump_on_click
        jump_on_click(self.slider)                   # a click on the bar goes to that time of day
        self.bar.columnconfigure(5, weight=1)
        fit = ttk.Button(self.bar, text="Fit to place", command=self._fit)
        fit.grid(row=0, column=6, padx=(6, 4))
        Tooltip(fit, "Zoom to the place's platforms and roads (Home). Zoom with the mouse wheel or + and -, drag to "
                     "move the map.")
        whole = ttk.Button(self.bar, text="Whole page", command=lambda: self._fit(whole=True))
        whole.grid(row=0, column=7)
        Tooltip(whole, "Show the whole page of the track map.")

        fol = ttk.Frame(self, padding=(12, 0, 12, 4))
        fol.pack(fill="x")
        follow_lbl = ttk.Label(fol, text="Follow a train:")
        follow_lbl.pack(side="left")
        self.follow_var = tk.StringVar()
        self.follow_box = ttk.Combobox(fol, textvariable=self.follow_var, width=46)
        self.follow_box.pack(side="left", padx=4)
        self.follow_box.bind("<<ComboboxSelected>>", lambda _e: self._follow_picked())
        self.follow_box.bind("<Return>", lambda _e: self._follow_picked(), add="+")
        self.follow_btn = ttk.Button(fol, text="Follow", command=self._follow_picked)
        self.follow_btn.pack(side="left")
        watch(self.follow_var, self, self._follow_ready)
        self._follow_ready()
        self.stop_btn = ttk.Button(fol, text="Stop following", command=self.stop_following)
        self.stop_btn.pack(side="left", padx=4)
        self.stop_btn.state(["disabled"])
        self.follow_lbl = ttk.Label(fol, text="", style="Small.TLabel")        # the train followed, as it goes
        from rstools.widgets import Tooltip as _FollowTip
        _FollowTip(self.follow_box, "Type a headcode or pick a train: the map follows it from place to place as the "
                                    "time moves.")
        self.follow_lbl.pack(side="left", padx=(6, 0))

        opts = _opts(self.app)
        saved = dict(getattr(opts, "trackmap_show", {}) or {}) if opts else {}
        row = ttk.Frame(self, padding=(12, 0, 12, 4))
        row.pack(fill="x")
        show_lbl = ttk.Label(row, text="Show:")
        show_lbl.pack(side="left")
        self.show_vars: Dict[str, tk.BooleanVar] = {}
        for key, text, default in SHOW:
            var = tk.BooleanVar(value=bool(saved.get(key, default)))
            self.show_vars[key] = var
            ttk.Checkbutton(row, text=text, variable=var, command=self._shown_changed).pack(side="left", padx=4)
        from .operators import COLOURS, ORDER
        from rstools.theme import px
        # the operators' colours, while they are shown: at the right of the Follow row, which has the room
        self.legend = theme.Frame(fol)
        for op in ORDER:
            tk.Frame(self.legend, background=COLOURS[op], width=px(self, 12),
                     height=px(self, 12)).pack(side="left", padx=(px(self, 12), px(self, 4)))
            ttk.Label(self.legend, text=op, style="Small.TLabel").pack(side="left")
        self.other_legend = theme.Frame(self.legend)  # the other operators loaded, while shown
        if self.show_vars["operators"].get():
            self.legend.pack(side="right")

        def line_up(_e=None):          # the Follow and Show rows start where the boxes above them do
            try:
                width = (top.grid_bbox(0, 0) or (0, 0, 0, 0))[2]
                for lbl in (follow_lbl, show_lbl):
                    natural = lbl.winfo_reqwidth() - getattr(lbl, "_extra", 0)
                    extra = max(0, width - natural)
                    if extra != getattr(lbl, "_extra", 0):
                        lbl._extra = extra                                       # type: ignore[attr-defined]
                        lbl.configure(padding=(0, 0, extra, 0))
            except tk.TclError:
                pass
        top.bind("<Configure>", line_up)

        body = ttk.Panedwindow(self, orient="horizontal")
        body.pack(fill="both", expand=True, padx=10, pady=(0, 10))
        self.canvas = tk.Canvas(body, background="white", highlightthickness=0)
        body.add(self.canvas, weight=4)
        side = ttk.Frame(body, padding=(8, 0, 0, 0))
        body.add(side, weight=1)
        self.side_head = ttk.Label(side, text="Trains", style="Bold.TLabel")
        self.side_head.pack(anchor="w")
        self.info = tk.Text(side, height=30, width=44, wrap="word", relief="flat", padx=6, pady=4, cursor="arrow",
                            font="TkDefaultFont", spacing1=1, spacing3=1)    # (follows the text size)
        self.info.pack(fill="both", expand=True)
        self.info.tag_configure("head", font="AppBold")
        self.info.tag_configure("ghostline", foreground=GHOST_LINE)
        self.info._after_theme = self._colour_info           # type: ignore[attr-defined]  # (theme._recolour)
        theme.style_text(self.info, theme.CURRENT or theme.PALETTES["light"])
        self._colour_info(theme.CURRENT or theme.PALETTES["light"])
        self.canvas.bind("<Configure>", lambda _e: debounce(self, "fit", 50, lambda: self._fit(keep=True)))  # once
                                                                     # a resize has stopped, not for every step of it
        self.canvas.bind("<MouseWheel>", self._wheel)
        self.canvas.bind("<TouchpadScroll>", self._touch_zoom)     # two fingers on a laptop's touchpad
        self.canvas.bind("<Button-4>", lambda e: self._zoom_at(e.x, e.y, 1.15))
        self.canvas.bind("<Button-5>", lambda e: self._zoom_at(e.x, e.y, 1 / 1.15))
        self.canvas.bind("<ButtonPress-1>", self._press)
        self.canvas.bind("<B1-Motion>", self._move)
        self.canvas.bind("<ButtonRelease-1>", self._release)
        self.canvas.bind("<Button-3>", self._menu)
        self.canvas.bind("<Motion>", self._hover)
        for key, step in (("<Left>", -1), ("<Right>", 1)):
            self.bind(key, lambda e, s=step: None if self._typing(e) else self._step(s))  # type: ignore[misc]
        self.bind("<space>", lambda e: None if self._typing(e) else self._toggle_play())
        for key, factor in (("<plus>", 1.25), ("<equal>", 1.25), ("<minus>", 0.8)):
            self.bind(key, lambda e, f=factor: None if self._typing(e) else self._zoom_at(  # type: ignore[misc]
                self.canvas.winfo_width() / 2, self.canvas.winfo_height() / 2, f))
        self.bind("<Home>", lambda e: None if self._typing(e) else self._fit())
        watch(self.xml_var, self, self._xml_changed)

    @staticmethod
    def _typing(event) -> bool:
        """The key is for the widget with focus (typing, or a button, box or slider acting on Space or an arrow), not
        for the map."""
        return isinstance(event.widget, (ttk.Entry, ttk.Combobox, tk.Entry, ttk.Button, tk.Button, ttk.Checkbutton,
                                         tk.Checkbutton, ttk.Radiobutton, ttk.Scale, tk.Scale, ttk.Spinbox))

    # ------------------------------------------------------------------ inputs
    def _hint(self):
        """What to do next, while something is missing."""
        from .pdfmap import stored_maps
        if not stored_maps():
            text = ("Drop the route's track diagram PDFs here (and its Timetable Planning Rules PDFs, for platform and "
                    "siding lengths), or use Add PDFs...")
        elif not os.path.isfile(self.xml_var.get().strip()):
            text = "Drop the Attune XML here, or Browse... for it."
        elif not self.place_var.get().strip():
            text = "Type or pick a station or siding: the page showing it is found and drawn."
        else:
            return
        self.status.configure(text="")             # (said once, on the map)
        self._draw_empty(text)

    def _fill_maps(self):
        from rstools.naming import plural
        from .lengths import stored
        from .pdfmap import stored_maps
        maps, tpr = len(stored_maps()), len(stored())
        lengths = f"TPR lengths for {plural(tpr, 'station')}" if tpr else "no TPR lengths"
        self.lib.configure(text=f"{plural(maps, 'track map') if maps else 'No track maps'}, {lengths}")
        notes = []
        if self._outdated:
            notes.append("Read by an older version, so some track may be missing - drop these PDFs again: "
                         + ", ".join(self._outdated))
        notes += fix_notes()
        if notes:
            self.old_note.configure(text="\n".join(notes))
            self.old_note.grid()
        else:
            self.old_note.grid_remove()

    def _check_outdated(self):
        """Kept maps read by an older version (which missed track on some pages): the user is asked whether to read
        them again from their PDF where it still is (it can take a while), else to drop it again."""
        def work():
            from .engine import can_refresh
            from .pdfmap import outdated_maps
            try:
                self.q.put(("outdated_ask", ([n for n, _s in can_refresh()], [n for n, _s in outdated_maps()]), ""))
            except Exception as exc:                 # never stops the window; in the error log
                from rstools import errorlog
                errorlog.describe(exc)
        self._spawn(work)

    def _refresh_outdated(self, names: List[str]):
        def work():
            from .engine import refresh_outdated
            try:
                self.q.put(("outdated", refresh_outdated(names, progress=self._regen_progress), ""))
            except Exception as exc:                 # never stops the window; in the error log
                from rstools import errorlog
                errorlog.describe(exc)
                self.q.put(("outdated", ([], self._outdated), ""))
        self._regen_start("Reading the older track maps again from their PDFs...")
        self._spawn(work)

    # ------------------------------------------------------------------ regenerating the maps
    def _ask_regenerate(self):
        from .pdfmap import stored_maps
        maps = stored_maps()
        if not maps:
            messagebox.showinfo(TITLE, "There are no track maps to read again yet: drop track diagram PDFs on the "
                                       "window, or use Add PDFs...", parent=self)
            return
        from rstools.naming import plural
        if messagebox.askyesno(TITLE, f"Read {plural(len(maps), 'track map')} again from their PDFs, and the XMLs "
                                      "afresh? It can take a few minutes; the window can be used meanwhile.\n\n"
                                      "A map whose PDF has moved is kept as it is (drop the PDF again to read it).",
                               parent=self):
            self._regenerate()

    def _regenerate(self):
        def work():
            from .engine import regenerate_maps
            try:
                self.q.put(("regenerated", regenerate_maps(self._regen_progress), ""))
            except Exception as exc:                 # shown, and in the error log
                from rstools import errorlog
                self.q.put(("regenerated", None, errorlog.describe(exc)))
        self._regen_start("Reading the track maps again...")
        self._spawn(work)

    def _maps_menu(self):
        """The kept maps' upkeep: the coverage report, reading them again, and trimming them (or bringing every
        page back). An entry whose work is running is greyed."""
        from .trim import trimmed_maps
        menu = tk.Menu(self, tearoff=False)
        trim = tk.Menu(menu, tearoff=False)
        trim.add_command(label="Trim to the pages this XML's trains use...", command=self._ask_trim)
        if trimmed_maps():
            trim.add_command(label="Include all pages again", command=self._untrim)
        menu.add_command(label="Coverage report", command=self._coverage, state=self.cover_btn.menu_state())
        menu.add_command(label="Regenerate maps...", command=self._ask_regenerate,
                         state=self.regen_btn.menu_state())
        menu.add_cascade(label="Trim maps", menu=trim, state=self.trim_btn.menu_state())
        theme.apply_menu(menu, theme.CURRENT or theme.PALETTES["light"])
        x, y = self.maps_btn.winfo_rootx(), self.maps_btn.winfo_rooty() + self.maps_btn.winfo_height()
        try:
            menu.tk_popup(x, y)
        finally:
            menu.grab_release()

    def _ask_trim(self):
        xml = self.xml_var.get().strip()
        if not os.path.isfile(xml):
            messagebox.showinfo(TITLE, "Choose the Attune XML first: the maps are trimmed to the pages its trains "
                                       "use.", parent=self)
            return
        vpt = [self._vpt_path] if self._vpt_path else []

        def work():
            from .trim import plan_trim
            try:
                self.q.put(("trim_plan", plan_trim(xml, vpt, self._regen_progress), ""))
            except Exception as exc:                 # shown, and in the error log
                from rstools import errorlog
                self.q.put(("trim_plan", None, errorlog.describe(exc)))
        self._regen_start("Finding the pages the trains use...")
        self._spawn(work)

    def _trim(self, plan):
        def work():
            from .trim import apply_trim
            try:
                self.q.put(("trimmed", apply_trim(plan), ""))
            except Exception as exc:                 # shown, and in the error log
                from rstools import errorlog
                self.q.put(("trimmed", None, errorlog.describe(exc)))
        self._regen_start("Trimming the track maps...")
        self._spawn(work)

    def _untrim(self):
        if not messagebox.askyesno(TITLE, "Bring back every page of the trimmed track maps, reading their PDFs "
                                          "again? It can take a few minutes.", parent=self):
            return

        def work():
            from .trim import untrim_all
            try:
                self.q.put(("untrimmed", untrim_all(self._regen_progress), ""))
            except Exception as exc:                 # shown, and in the error log
                from rstools import errorlog
                self.q.put(("untrimmed", None, errorlog.describe(exc)))
        self._regen_start("Reading the trimmed track maps again...")
        self._spawn(work)

    def _regen_start(self, msg: str):
        self.regen_btn.state(["disabled"])
        self.trim_btn.state(["disabled"])
        self.regen_bar.pack(side="left", padx=6, before=self.lib)
        self.regen.begin(msg)

    def _regen_progress(self, fraction: float, msg: str):
        """From the reading thread: passed to the window's thread through the queue."""
        self.q.put(("regen_progress", (fraction, msg), ""))

    def _regen_end(self):
        self.regen.finish()
        self.regen_bar.pack_forget()
        self.regen_btn.state(["!disabled"])
        self.trim_btn.state(["!disabled"])

    def _enable_drops(self):
        """Files dropped anywhere on the window: PDFs are added (track maps, or TPRs for lengths), an XML is used."""
        dnd = getattr(self.app, "_dnd", "")
        if not dnd:
            return

        def register(w):
            if isinstance(w, tk.Text):
                return
            try:
                w.drop_target_register(dnd)
                w.dnd_bind("<<Drop>>", self._dropped)
            except (tk.TclError, AttributeError):
                return
            for child in w.winfo_children():
                register(child)
        register(self)

    def _dropped(self, event):
        paths = [os.path.normpath(p) for p in self.tk.splitlist(event.data) if os.path.isfile(p)]
        self.take_files(paths)
        return event.action

    def take_files(self, paths: Sequence[str]):
        """Files given to the window: an Attune XML is shown, a VPT gives the running lines (as if chosen), PDFs
        are added; anything else is refused."""
        xmls = [p for p in paths if p.lower().endswith(".xml")]
        vpts = [p for p in paths if p.lower().endswith(".vpt")]
        pdfs = [p for p in paths if p.lower().endswith(".pdf")]
        other = [os.path.basename(p) for p in paths if p not in xmls and p not in vpts and p not in pdfs]
        if xmls:
            self.xml_var.set(xmls[-1])
        if vpts:
            self.vpt_var.set(vpts[-1])
        if pdfs:
            self._import(pdfs)
        if other:
            messagebox.showinfo(TITLE, "Only track diagram or Timetable Planning Rules PDFs, the Attune XML and its "
                                       "VPT can be used here, not: " + ", ".join(other), parent=self)

    def _add_pdfs(self):
        paths = filedialog.askopenfilenames(parent=self, title="Choose track diagram or Timetable Planning Rules PDFs",
                                            filetypes=[("PDF", "*.pdf"), ("All files", "*.*")])
        if paths:
            self._import([os.path.normpath(p) for p in paths])

    def _import(self, pdfs: Sequence[str]):
        self.status.configure(text=f"Reading {', '.join(os.path.basename(p) for p in pdfs)} (once; only the track "
                                   "layout or the lengths are kept)...")

        def work():
            from .engine import add_pdf
            from .pdfmap import TrackMapError
            done, errors = [], []
            for p in pdfs:
                try:
                    done.append(add_pdf(p))
                except TrackMapError as exc:
                    errors.append(str(exc))
                except Exception as exc:             # shown, and in the error log
                    from rstools import errorlog
                    errors.append(errorlog.describe(exc))
            from .pdfmap import outdated_maps
            self.q.put(("added", (done, errors, [n for n, _src in outdated_maps()]), ""))
        self._spawn(work)

    def _browse_xml(self):
        path = filedialog.askopenfilename(parent=self, title="Choose the Attune XML",
                                          filetypes=[("Attune diagram XML", "*.xml"), ("All files", "*.*")])
        if path:
            self.xml_var.set(os.path.normpath(path))

    def _xml_changed(self):
        if not self._vpt_by_hand:                    # the VPT beside the XML (the same timetable), when one is
            from .otherops import vpt_beside         # there and none was chosen by hand
            xml = self.xml_var.get().strip()
            found = vpt_beside(xml) if os.path.isfile(xml) else ""
            if found != self._vpt_path:
                self._set_vpt(found, by_hand=False, read=False)
        if self._xml_job is not None:
            try:
                self.after_cancel(self._xml_job)
            except tk.TclError:
                pass
        self._xml_job = self.after(400, self._read_places)

    @staticmethod
    def _day(xml: str, day: str, chosen: bool = True) -> int:
        """The day chosen (read on the window's thread: `day`). One the user has not picked (today, at the start)
        moves on to the next day the XML has unit diagrams for, if it has none that day (read off the thread)."""
        from .engine import day_to_show
        wanted = DAY_NAMES.index(day) if day in DAY_NAMES else 0
        return wanted if chosen else day_to_show(xml, wanted)

    def _read_places(self, then_show: bool = True):
        """The places units stand at in the XML, for the station box (busiest first)."""
        self._xml_job = None
        xml = self.xml_var.get().strip()
        if not os.path.isfile(xml):
            self._hint()
            return
        self.status.configure(text="Reading the XML...")
        day = self.day_var.get()
        chosen = self._day_chosen
        self._places_req += 1
        req = self._places_req
        vpt = self._vpt_path

        def work():
            from .engine import places_in
            from .pdfmap import TrackMapError
            from .route import RouteError, trains_on
            try:
                d = self._day(xml, day, chosen)
                found = places_in(xml, d)
                try:
                    trains = trains_on(xml, d)
                except RouteError:
                    trains = []
                from .otherops import with_vpt_lines
                matched, note = with_vpt_lines(trains, vpt, d)
                if matched is not None:
                    trains = matched[0]
                self.q.put(("places", (req, found, then_show, trains, d, matched[1] if matched else None, note), ""))
            except TrackMapError as exc:
                self.q.put(("places", (req,), str(exc)))
            except Exception as exc:                 # shown, and in the error log
                from rstools import errorlog
                self.q.put(("places", (req,), errorlog.describe(exc)))
        self._spawn(work)

    def _page_index(self) -> Optional[Tuple[str, int]]:
        text = self.page_var.get()
        return next((i for i, label in self._pages if label == text), None)

    def _day_picked(self):
        self._day_chosen = True
        self._day_changed()

    def _day_changed(self):
        self._read_places(then_show=False)
        self._show()

    def _mode_changed(self):
        night = self.mode_var.get() == NIGHT_MODE
        for b in self.step_btns:
            b.state(["disabled"] if night else ["!disabled"])
        self.slider.state(["disabled"] if night else ["!disabled"])
        if night and self.playing:
            self._toggle_play()
        if night:
            self._live_off()
        self._show()

    def _show(self, page: Optional[Tuple[str, int]] = None):
        """Draw the place: on the page given, else the page showing most of its platforms and roads."""
        self._cancel_pick()                          # a pick is for the page it was asked on
        xml, place = self.xml_var.get().strip(), self.place_var.get().strip()
        from .pdfmap import stored_maps
        only = self._route_only()                    # two trains from the Live View compared, with no XML
        if only:
            xml = ""
        if not ((only or os.path.isfile(xml)) and place and stored_maps()):
            self._hint()
            return
        extra, extra_keys = self._extra()
        night = self.mode_var.get() == NIGHT_MODE
        day_name = self.day_var.get()
        self._req += 1
        req = self._req
        self.status.configure(text=f"Finding {place} on the track maps...")
        self._busy = True
        self._cursor("watch")
        opts = _opts(self.app)
        if opts is not None:
            opts.trackmap_xml, opts.trackmap_place = xml, place
        cmp = self._compare
        ghost_xml = cmp.xml_a if cmp is not None and cmp.a is not None and cmp.xml_a != xml else ""

        def work():
            from .engine import ALL_MAPS, best_pages, build
            from .pdfmap import TrackMapError
            try:
                day = self._day(xml, day_name) if xml else (DAY_NAMES.index(day_name) if day_name in DAY_NAMES else 0)
                pages = None
                target = page
                if target is None:
                    pages = best_pages(ALL_MAPS, place, xml, day, night, extra if only else None, extra_keys)
                    if not pages:
                        raise TrackMapError(f"No page of the track maps kept names {place}. Add the route's track "
                                            "diagram PDF (drop it on this window).")
                    target = (pages[0].map_name, pages[0].page.index)
                if req != self._req:
                    return                           # asked again since (another place, day or page): not drawn
                view = build(target[0], target[1], xml, place, day, night, extra if only else None, extra_keys)
                from .running import graph_of
                graph_of(view.page, self._graphs)    # the page's track network made here, not on the window's thread
                ghost = None
                if ghost_xml and os.path.isfile(ghost_xml):  # the original plan's units at the same place and page
                    try:
                        ghost = build(target[0], target[1], ghost_xml, place, day, night)
                    except TrackMapError:
                        ghost = None
                self.q.put(("view", (req, view, pages, ghost), ""))
            except TrackMapError as exc:
                self.q.put(("view", (req, None, None), str(exc)))
            except Exception as exc:                 # shown, and in the error log
                from rstools import errorlog
                self.q.put(("view", (req, None, None), errorlog.describe(exc)))
        self._spawn(work)

    def _coverage(self):
        """Which of the XML's stabling and turnround places the kept maps show, as a workbook."""
        xml = self.xml_var.get().strip()
        if not os.path.isfile(xml):
            messagebox.showinfo(TITLE, "Choose the Attune XML first.", parent=self)
            return
        self.cover_btn.state(["disabled"])
        self.status.configure(text="Checking every place units stand at against the track maps...")
        day_name = self.day_var.get()
        opts = _opts(self.app)
        folder = (getattr(opts, "output_dir", "") or "") if opts is not None else ""

        def work():
            from .engine import ALL_MAPS, coverage, save_coverage
            from .pdfmap import TrackMapError
            try:
                d = self._day(xml, day_name)
                rows = coverage(xml, d, ALL_MAPS)
                self.q.put(("coverage", (save_coverage(rows, folder, d), rows), ""))
            except TrackMapError as exc:
                self.q.put(("coverage", None, str(exc)))
            except Exception as exc:                 # shown, and in the error log
                from rstools import errorlog
                self.q.put(("coverage", None, errorlog.describe(exc)))
        self._spawn(work)

    def _spawn(self, work: Callable[[], None]) -> None:
        """Run `work` on a helper thread; its answers (on self.q) are read often until it has finished."""
        t = threading.Thread(target=work, daemon=True)
        self._workers = [w for w in self._workers if w.is_alive()] + [t]
        t.start()
        if self._poll_job is not None:               # reading once a second: read soon instead
            self.after_cancel(self._poll_job)
            self._poll_job = self.after(POLL_MS[0], self._poll)

    def _poll(self):
        """Read the helpers' answers: every POLL_MS[0] while a helper is working or answers are coming, otherwise
        once a second, so an open window with nothing going on costs next to nothing."""
        self._poll_job = None
        working = any(w.is_alive() for w in self._workers)    # (before reading: what a finished helper sent is
        got = False                                            # on the queue by now)
        try:
            while True:
                kind, value, error = self.q.get_nowait()
                got = True
                self._handle(kind, value, error)
        except queue.Empty:
            pass
        try:
            if self.winfo_exists() and self._poll_job is None:
                self._poll_job = self.after(POLL_MS[0] if working or got else POLL_MS[1], self._poll)
        except tk.TclError:
            pass

    def _handle(self, kind: str, value, error: str):
        if kind == "view" and value[0] != self._req:
            return                                   # an older request
        if kind == "view":
            self._busy = False
            self._cursor("")
        if kind == "places" and value[0] != self._places_req:
            return                                   # the places of an XML or day since changed
        if error:
            if kind == "coverage":
                self.cover_btn.state(["!disabled"])
            first = (error.splitlines() or ["Failed"])[0]
            self.status.configure(text=first)
            if kind == "view" and self._follow is not None and self.view is not None:
                self.status.configure(text=f"{first} The map stays where it was while the train is followed.")
                return                               # (followed on to a place no page shows: not a blank map)
            if kind == "view":
                self.view = self._ghost = None
                self._draw_empty(first)
                self._text([])
            if kind in ("trim_plan", "trimmed", "untrimmed"):
                self._regen_end()
            if kind in ("coverage", "places", "train", "trim_plan", "trimmed", "untrimmed"):
                messagebox.showwarning(TITLE, error, parent=self)
            return
        if kind == "others":
            self._others_in(value, error)
            return
        if kind == "train":
            route, t, xml, keep, on, asked = value
            if t is not None and self.playing and self._real_time():
                t += int(time.monotonic() - asked)   # (in step with the route pane, which played on meanwhile)
            self._end_compare()
            self.follow(route, t, xml, keep, day=on)
            return
        if kind == "compare":
            self.start_compare(*value)
            return
        if kind == "outdated_ask":
            again, self._outdated = value
            self._fill_maps()
            if again and messagebox.askyesno(
                    TITLE, "Read again from its PDF each track map an older version of the app read (it may miss "
                           "some track)? It can take a few minutes.\n\n" + "\n".join(again), parent=self):
                self._refresh_outdated(again)
            return
        if kind == "regen_progress":
            self.regen.set(*value)
            return
        if kind == "trim_plan":
            self._regen_end()
            if error:
                return                               # (shown above)
            plan = value
            drop = plan.pages - plan.kept
            if drop <= 0:
                self.status.configure(text="Every page of the track maps is in use: nothing to trim.")
                return
            from rstools.naming import plural
            if messagebox.askyesno(
                    TITLE, f"Keep {plural(plan.kept, 'page')} of {plan.pages} - those the XML's trains use, and "
                           f"the next page each way - and drop {drop} from the kept track maps"
                           + (f" (including {plural(plan.copies, 'copy', 'copies')} of pages another book also "
                              "draws)" if plan.copies else "")
                           + "?\n\nA place another timetable uses may then not be found: Trim maps > Include all "
                             "pages again brings every page back from the PDFs.", parent=self):
                self._trim(plan)
            return
        if kind in ("trimmed", "untrimmed"):
            self._regen_end()
            if error:
                return                               # (shown above)
            if kind == "trimmed":
                self.status.configure(text=("Trimmed: " + "; ".join(value)) if value else "Nothing was trimmed.")
            else:
                done, problems = value
                from rstools.naming import plural
                self.status.configure(text=f"{plural(len(done), 'track map')} read again with all their pages.")
                if problems:
                    messagebox.showwarning(TITLE, "\n\n".join(problems), parent=self)
            self._fill_maps()
            if self.view is not None:
                self._show()
            return
        if kind == "regenerated":
            self._regen_end()
            if error:
                return                               # (shown above)
            done, missing, failed = value
            from .pdfmap import outdated_maps
            self._outdated = [n for n, _s in outdated_maps()]
            self._fill_maps()
            from rstools.naming import plural
            self.status.configure(text=f"{plural(len(done), 'track map')} read again. " + self.regen.took() + ".")
            if missing or failed:
                messagebox.showwarning(
                    TITLE, (("Kept as they were, as their PDF is no longer where it was (drop it again to read it): "
                             + ", ".join(missing)) if missing else "")
                    + ("\n\n" if missing and failed else "")
                    + (("These could not be read again (see the error log): " + ", ".join(failed)) if failed else ""),
                    parent=self)
            if done and self.view is not None:     # a place shown: drawn again from the maps just read
                self._show()
            return
        if kind == "outdated":
            self._regen_end()
            done, self._outdated = value
            self._fill_maps()
            if done:
                self._show()
            return
        if kind == "added":
            done, errors, self._outdated = value
            self._fill_maps()
            self.status.configure(text="Added: " + "; ".join(done) if done else "Nothing was added.")
            if errors:
                messagebox.showwarning(TITLE, "\n\n".join(errors), parent=self)
            if done:
                self._show()
        elif kind == "places":
            _r, places, then_show, self._routes, day, self._vpt_matched, vpt_note = value
            self._vpt_note()
            if vpt_note:
                messagebox.showwarning(TITLE, vpt_note, parent=self)
            if self.day_var.get() != DAY_NAMES[day]:   # today has no diagrams in this XML: the next day that has
                self.day_var.set(DAY_NAMES[day])
            self.follow_box.configure(values=[r.label() for r in self._routes])
            self._all_routes = self._routes + self._other_routes
            self._read_others()
            self._places = sorted((p for p, _n in places), key=lambda p: (p.casefold(), p))     # alphabetical
            self.place_box.configure(values=self._places)
            if then_show and self.place_var.get().strip():
                self._show()
            elif not self.place_var.get().strip():
                from rstools.naming import plural
                busy = sum(1 for _p, n in places if n)
                self._hint()
                self.status.configure(text=f"{plural(busy, 'place')} where units stand between trains: type or pick "
                                           "one (busiest first).")
        elif kind == "coverage":
            self.cover_btn.state(["!disabled"])
            from .follow import coverage_summary
            path, rows = value
            text, lines = coverage_summary(rows, path)
            self.status.configure(text=text)
            self._text(lines)
        elif kind == "view":
            _req, view, pages, self._ghost = value
            if pages is not None:
                self._choices = pages
                several = len({c.book for c in pages}) > 1
                self._pages = [((c.map_name, c.page.index),
                                f"{c.name}: {len(c.found)} of {c.total} here" + (f" ({_short_book(c.book)})"
                                                                                 if several else ""))
                               for c in pages]
                self.page_box.configure(values=[label for _i, label in self._pages])
            shown = (view.map_name, view.page.index)
            label = next((text for i, text in self._pages if i == shown), "")
            if label:
                self.page_box.set(label)
            self.view = view
            self._picked = self._pick_key = None
            self._fit()
            self._report()
            if self._want is not None:               # a train asked for (followed, or from the Live View)
                train = self._want
                self._want = None
                self._set(self.t)
                i = self._index_of(train)
                if i is not None and self._follow is None:
                    self._pick(i)
            if self._play_when_shown:               # a comparison: played at the speed chosen
                self._play_when_shown = False
                if not self.playing and not view.night:
                    self._toggle_play()

    def _report(self):
        from .follow import report_text
        if self.view is not None:
            self.status.configure(text=report_text(self.view, self._compare, self._route_only()))

    # ------------------------------------------------------------------ view (pan and zoom)
    def _xy(self, p) -> Tuple[float, float]:
        return (p[0] - self.ox) * self.k, (p[1] - self.oy) * self.k

    def _fit(self, whole: bool = False, keep: bool = False):
        if self.view is None:
            return
        if keep and self._fitted:
            self._draw()
            return
        w, h = max(self.canvas.winfo_width(), 200), max(self.canvas.winfo_height(), 200)
        page = self.view.page
        box = None if whole else self.view.focus()
        x0, y0, x1, y1 = box or (0.0, 0.0, page.width, page.height)
        self.k = min(w / max(x1 - x0, 1), h / max(y1 - y0, 1))
        self.ox = (x0 + x1) / 2 - w / 2 / self.k
        self.oy = (y0 + y1) / 2 - h / 2 / self.k
        self._fitted = True
        self._draw()

    def _wheel(self, event):
        self._zoom_at(event.x, event.y, 1.15 if event.delta > 0 else 1 / 1.15)

    def _touch_zoom(self, event):
        """A touchpad's two-finger scroll zooms smoothly, as the wheel does notch by notch (a pinch, which Windows
        sends the same way with Ctrl, too)."""
        dy = touchpad_deltas(self, event)[1]
        if dy:
            self._zoom_at(event.x, event.y, 1.15 ** (dy / 40))      # about one notch for a wheel step's travel

    def _zoom_at(self, x: float, y: float, factor: float):
        if self.view is None:
            return
        px, py = self.ox + x / self.k, self.oy + y / self.k
        self.k = max(0.2, min(40.0, self.k * factor))
        self.ox, self.oy = px - x / self.k, py - y / self.k
        if self._zoom_job is None:                   # notches of a quick spin drawn together, not one by one
            self._zoom_job = self.after(12, self._zoomed)

    def _zoomed(self):
        self._zoom_job = None
        self._draw()

    def _press(self, event):
        self._drag = (event.x, event.y, self.ox, self.oy, False)

    def _train_at(self, x: float, y: float) -> Optional[int]:
        """The train drawn under (x, y) on the canvas (its place in the picture), if any."""
        for item in reversed(self.canvas.find_overlapping(x - 3, y - 3, x + 3, y + 3)):
            for tag in self.canvas.gettags(item):
                if tag.startswith("train") and tag[5:].isdecimal():
                    return int(tag[5:])
        return None

    def _cursor(self, name: str) -> None:
        if self.canvas.cget("cursor") != name:
            self.canvas.configure(cursor=name)

    def _hover(self, event):
        """The pointer shows what a click does: a hand over a train (picked by a click), a cross while picking a
        road's track, else the usual arrow."""
        if self._drag is not None or self._busy:
            return
        if self._picking is not None:
            self._cursor("crosshair")
        else:
            self._cursor("hand2" if self._train_at(event.x, event.y) is not None else "")

    def _move(self, event):
        if self._drag is None:
            return
        x, y, ox, oy, _moved = self._drag
        if abs(event.x - x) + abs(event.y - y) > 3:
            if not _moved:
                self._cursor("fleur")
            self._drag = (x, y, ox, oy, True)
            nx, ny = ox - (event.x - x) / self.k, oy - (event.y - y) / self.k
            self.canvas.move("all", (self.ox - nx) * self.k, (self.oy - ny) * self.k)   # moved, not redrawn
            self.ox, self.oy = nx, ny

    def _release(self, event):
        drag, self._drag = self._drag, None
        if not self._busy:
            self._cursor("")
        if drag is not None and drag[4]:
            self._draw_track()                       # the track drawn again for what is now in sight ...
            self._draw_units()                       # ... and the train labels placed again
            return
        if self._picking is not None:
            self._picked_track(event.x, event.y)
            return
        train = self._train_at(event.x, event.y)
        if train is not None:
            self._pick(train)
            return
        if self._picked is not None:
            self._picked = self._pick_key = None
            self._draw_units()

    def _colour_info(self, p: dict):
        """The Trains panel's own colours in the theme: a length over the limit red, the picked train shaded."""
        self.info.tag_configure("warn", foreground=OVER if p.get("name") == "light" else p["error"])
        self.info.tag_configure("picked", background=p["select"], foreground=p.get("select_fg", p["fg"]))
        self.info.tag_configure("note", foreground=p["muted"])

    # ------------------------------------------------------------------ drawing
    def _draw_empty(self, text: str):
        c = self.canvas
        c.delete("all")
        if self.view is None:
            w, h = max(c.winfo_width(), 300), max(c.winfo_height(), 200)
            from rstools.theme import px
            c.create_text(w / 2, h / 2, text=text, width=min(px(self, 560), w - 40), fill="#666666",
                          font="AppLarge", justify="center")             # (follows the text size)

    def _draw(self):
        c = self.canvas
        c.delete("all")
        if self.view is None:
            return
        from .pdfmap import map_text
        page = self.view.page
        self._draw_track()
        every = self.show_vars["alltext"].get()
        key = (id(page), every)
        if self._labels[0] != key:                   # sorted once per page: names always, numbers by the trains
            from .pdfmap import apart, shown_names, track_label
            names = [((lb.x, lb.y), lb.text if every else map_text(lb.text), lb.size)
                     for lb in (page.labels if every else shown_names(page))]
            if not every:
                names = apart(names)                 # (not two names written over each other)
            track = [] if every else [((lb.x, lb.y), map_text(lb.text), lb.size) for lb in page.labels
                                      if track_label(lb.text, page.title)]
            self._labels = (key, names, track)
        for where, text, size in self._shown_labels():
            x, y = self._xy(where)
            c.create_text(x, y, text=text, fill=MAP_TEXT, font=self._map_font(size))
        self._draw_units()

    def _shown_labels(self) -> list:
        """The page's names worth writing as now zoomed (pdfmap.legible: zoomed well out, only its large names),
        or every one when All text is ticked."""
        from .pdfmap import legible
        if self.show_vars["alltext"].get():
            return self._labels[1]
        return [n for n in self._labels[1] if legible(n[2], self.k)]

    def _draw_track(self):
        """The page's track as it is now zoomed and moved, under everything else: drawn smoothly as one picture
        (raster.py), or as canvas lines when the picture cannot be made."""
        from . import raster
        c = self.canvas
        c.delete("track")
        if self.view is None:
            return
        page = self.view.page
        if self._strokes[0] is not page:             # the lines worth drawing, sorted once per page
            self._strokes = (page, raster.strokes(page.tracks))
        lines = self._strokes[1]
        w, h = max(c.winfo_width(), 1), max(c.winfo_height(), 1)
        try:
            data = raster.render(lines, self.k, self.ox, self.oy, w, h, COLOURS)
            self._track_img = tk.PhotoImage(master=self, data=data, format="PPM")
        except (ImportError, MemoryError, ValueError, tk.TclError):
            self._track_img = None                   # (Pillow missing or the picture too large: plain lines)
        if self._track_img is not None:
            c.create_image(0, 0, image=self._track_img, anchor="nw", tags=("track",))
        else:
            for s in lines:
                line = [v for p in s.pts for v in self._xy(p)]
                c.create_line(*line, fill=raster.PLATFORM_EDGE if s.kind == "platform" else
                              COLOURS.get(s.kind, "#777777"), width=raster.line_width(s.kind, self.k),
                              capstyle="butt" if s.kind == "platform" else "round", tags=("track",),
                              dash=raster.DASH if s.dashed and s.kind != "platform" else "")
        c.tag_lower("track")

    def _width(self, font: tkfont.Font, text: str) -> int:
        """A text's width in pixels in that font, remembered (a busy page's labels are measured every picture)."""
        key = (str(font), text)
        got = self._widths.get(key)
        if got is None:
            if len(self._widths) > 20000:
                self._widths.clear()
            got = self._widths[key] = font.measure(text)
        return got

    def _map_font(self, size: float) -> tkfont.Font:
        """The map's own text at its size on the page as now zoomed (names do not run into each other when the
        whole page is shown), never too small to read nor larger than the trains' labels."""
        px = -max(7, min(13, round((size or 4.5) * self.k * 1.1)))     # negative: pixels
        if px not in self._fonts:
            self._fonts[px] = tkfont.Font(family="Segoe UI", size=px)
        return self._fonts[px]

    def _show_flags(self) -> Dict[str, bool]:
        return {k: v.get() for k, v in self.show_vars.items()}

    def _draw_units(self):
        """The trains and units at the time shown, the Map names list read once for the picture (mapnames.holding:
        a busy page's trains ask for it thousands of times)."""
        from .mapnames import holding
        holding(self._draw_units_held)()

    def _draw_units_held(self):
        from . import raster
        c = self.canvas
        c.delete("unit")
        if self._smooth_job is not None:             # (drawn smoothly once the view is still again)
            self.after_cancel(self._smooth_job)
            self._smooth_job = None
        if self.view is None:
            return
        smooth: List[raster.Bar] = []                # the bars as drawn, to draw smoothly when the view is still
        from .engine import clock, clock_day
        from .scene import place_labels, train_text
        sc = self.view.at(self.t)
        self._scene = sc
        key = self._pick_key                         # the train clicked stays picked while the time moves
        self._picked = next((i for i, tr in enumerate(sc.trains)
                             if key is not None and (tr.stands[0].unit, tr.stands[0].start) == key), None)
        if self._follow is not None:                 # a followed train is the one picked wherever it is
            self._picked = self._index_of(self._follow.train)
            self.follow_lbl.configure(text=self._follow_text())
        self.time_lbl.configure(text="Night" if self.view.night else clock_day(self.t))
        show = self._show_flags()
        width = max(5, min(10, int(3 * self.k)))
        bars: List[Tuple[float, float, float, float]] = []

        def bar(path, colour, i, over=False):
            pts = [self._xy(p) for p in path]
            flat = [v for p in pts for v in p]
            edge = over and colour != OVER
            if edge:                                 # longer than its road, in an operator's colour: a red edge
                c.create_line(*flat, fill=OVER, width=width + 4, capstyle="butt", joinstyle="round",
                              tags=("unit", f"train{i}", "bar"))
            c.create_line(*flat, fill=colour, width=width, capstyle="butt",
                          joinstyle="round", tags=("unit", f"train{i}", "bar"))
            smooth.append(raster.Bar(tuple(pts), colour, width, edge=OVER if edge else "", edge_width=width + 4))
            for p, q in zip(pts, pts[1:]):
                bars.append((min(p[0], q[0]) - 2, min(p[1], q[1]) - 2, max(p[0], q[0]) + 2, max(p[1], q[1]) + 2))
        ops = show.get("operators", False)
        ghosts = self._ghost_trains() if not self.view.night else []
        for path, _a, _b, _lines, _same in ghosts:          # the original version compared: pale, under everything
            pts = [v for p in path for v in self._xy(p)]
            c.create_line(*pts, fill=GHOST, width=width + 8, capstyle="round", joinstyle="round",
                          tags=("unit", "ghost"))
            c.create_line(*pts, fill=GHOST_LINE, width=1, dash=(4, 3), tags=("unit", "ghost"))
            xy = [self._xy(p) for p in path]
            for p, q in zip(xy, xy[1:]):             # labels kept off it too
                bars.append((min(p[0], q[0]) - 6, min(p[1], q[1]) - 6, max(p[0], q[0]) + 6, max(p[1], q[1]) + 6))
        runs = self._runs(bool(ghosts))
        if runs and self._keep_in_sight(runs):
            self.after_idle(self._draw)              # moved to keep the train in sight: drawn again there
        for run, style, _lines, col in runs:         # trains on their way between stations
            xy = [self._xy(p) for p in run.body]
            flat = [v for p in xy for v in p]
            tags = ("unit", "ghost") if style == "ghost" else ("unit", "running")
            if style == "ghost":
                c.create_line(*flat, fill=GHOST, width=width + 8, capstyle="round", joinstyle="round", tags=tags)
                c.create_line(*flat, fill=GHOST_LINE, width=1, dash=(4, 3), tags=tags)
            else:
                c.create_line(*flat, fill=col, width=width + 2, capstyle="round", joinstyle="round",
                              tags=tags + ("bar",))
            fx, fy = self._xy(run.front)
            rr = width / 2 + 3
            c.create_oval(fx - rr, fy - rr, fx + rr, fy + rr, fill=GHOST_LINE if style == "ghost" else col,
                          outline="white", width=2, tags=tags if style == "ghost" else tags + ("bar",))
            if style != "ghost":
                smooth.append(raster.Bar(tuple(xy), col, width + 2, round_ends=True, dot=(fx, fy, rr, col, "#FFFFFF")))
            for p, q in zip(xy, xy[1:] or xy):
                bars.append((min(p[0], q[0]) - 6, min(p[1], q[1]) - 6, max(p[0], q[0]) + 6, max(p[1], q[1]) + 6))
        if show["length"]:
            for i, tr in enumerate(sc.trains):
                s0 = tr.stands[0]
                base = self._unit_colours(s0)[0] if ops else UNIT[0]
                bar(tr.path or [tr.a, tr.b], PICKED if i == self._picked else (base if ops else
                                                                               (OVER if tr.over else UNIT[0])),
                    i, ops and tr.over)
        else:
            index = {id(s): (i, j) for i, tr in enumerate(sc.trains) for j, s in enumerate(tr.stands)}
            for u in sc.units:
                i, j = index.get(id(u.stand), (-1, 0))
                own = self._unit_colours(u.stand)[j % 2] if ops else (OVER if u.beyond else UNIT[j % 2])
                bar(u.path or [u.a, u.b], PICKED if i == self._picked else own, i, ops and u.beyond)
        tagged = set()                               # a counted road number (not on the map) at each train's road
        for tr in sc.trains:
            road = self.view.roads.get(tr.key)
            if road is None or not road.counted or id(road) in tagged:
                continue
            tagged.add(id(road))
            (x0, y0), (x1, y1) = self._xy(road.pts[0]), self._xy(road.pts[min(1, len(road.pts) - 1)])
            d = max(((x1 - x0) ** 2 + (y1 - y0) ** 2) ** 0.5, 1.0)
            x, y = x0 - (x1 - x0) / d * 12, y0 - (y1 - y0) / d * 12         # just past its stop end
            text = f"Rd {road.number}"
            half, tall = self._width(self.font, text) / 2 + 3, self.font.metrics("linespace") / 2 + 1
            c.create_rectangle(x - half, y - tall, x + half, y + tall, fill="#EEF3E9", outline="#5DAA45",
                               tags=("unit",))
            c.create_text(x, y, text=text, fill="#2F6B1F", font=self.font, tags=("unit",))
            bars.append((x - half, y - tall, x + half, y + tall))
        track = self._labels[2]
        if track and sc.units:                       # signal and points numbers only on the trains' way
            from .scene import near_paths
            paths = [u.path or [u.a, u.b] for u in sc.units]
            for i in near_paths([w for w, _t, _s in track], paths):
                (x, y), text = self._xy(track[i][0]), track[i][1]
                font = self._map_font(track[i][2])
                c.create_text(x, y, text=text, fill=TRACK_TEXT, font=font, tags=("unit",))
                half, tall = self._width(font, text) / 2 + 1, font.metrics("linespace") / 2
                bars.append((x - half, y - tall, x + half, y + tall))     # train labels kept off them
        names = []                                   # the map's names: train labels kept off them too (if they can)
        cw, ch = self.canvas.winfo_width(), self.canvas.winfo_height()
        for where, text, size in self._shown_labels():
            x, y = self._xy(where)
            if -50 <= x <= cw + 50 and -20 <= y <= ch + 20:
                font = self._map_font(size)
                half, tall = self._width(font, text) / 2, font.metrics("linespace") / 2
                names.append((x - half, y - tall, x + half, y + tall))
        texts = [train_text(tr, show, clock, self.view.night) for tr in sc.trains]
        n = len(texts)
        cmp = self._compare
        if cmp is not None and cmp.b is not None:   # the updated version named on its label
            same = any(g[4] for g in ghosts)
            for i, tr in enumerate(sc.trains):          # (named once, on its first part)
                if any(cmp.b.train in (st.leaves_as, st.arrived_as) for st in tr.stands):
                    tag = f"{cmp.names[1]} & {cmp.names[0]} (same place)" if same else cmp.names[1]
                    texts[i] = [tag] + texts[i]
                    break
        line_h = self.font.metrics("linespace")
        ghost_items = [(a, b, lines) for _p, a, b, lines, _s in ghosts if lines]
        styles = ["ghost"] * len(ghost_items)
        for run, style, lines, col in runs:
            ghost_items.append((run.body[0], run.front, lines))
            styles.append(style if style == "ghost" else col)
        texts += [lines for _a, _b, lines in ghost_items]
        items = [(self._xy(tr.a), self._xy(tr.b), max((self._width(self.font, t) for t in lines), default=0) + 8,
                  line_h * len(lines) + 2) for tr, lines in zip(sc.trains, texts)]
        items += [(self._xy(a), self._xy(b), max((self._width(self.font, t) for t in lines), default=0) + 8,
                   line_h * len(lines) + 2) for a, b, lines in ghost_items]
        spots = place_labels(items, bars, (0, 0, cw, ch), names)
        for i, ((cx, cy), far) in enumerate(spots):
            lines = texts[i]
            if not lines:
                continue
            (ax, ay), (bx, by), w, h = items[i]
            kind = styles[i - n] if i >= n else ""
            ghost = kind == "ghost"
            if kind and not ghost:                   # a train on its way: its label in its colour
                if far:
                    c.create_line((ax + bx) / 2, (ay + by) / 2, cx, cy, fill="#9AA5B8", tags=("unit", "running"))
                c.create_rectangle(cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2, fill="white", outline=kind,
                                   width=2, tags=("unit", "running"))
                for j, text in enumerate(lines):
                    c.create_text(cx, cy - h / 2 + 1 + line_h * (j + 0.5), text=text, font=self.bold if j == 0 else
                                  self.font, fill=kind if j == 0 else TEXT, tags=("unit", "running"))
                continue
            tags = ("unit", "ghost") if ghost else ("unit", f"train{i}")
            if far:
                c.create_line((ax + bx) / 2, (ay + by) / 2, cx, cy, fill="#9AA5B8", dash=(3, 2) if ghost else None,  # type: ignore[arg-type]
                              tags=tags)
            outline = GHOST_LINE if ghost else PICKED if i == self._picked else "#C8CFDA"
            c.create_rectangle(cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2, fill="#F2F4F8" if ghost else "white",
                               outline=outline, dash=(3, 2) if ghost else None, tags=tags)  # type: ignore[arg-type]
            head = 1 if cmp is not None and not ghost and lines and lines[0].startswith(cmp.names[1]) else 0
            for j, text in enumerate(lines):
                if ghost:
                    fill = GHOST_LINE
                elif not ghost and sc.trains[i].over and j == len(lines) - 1:
                    fill = OVER
                elif j == head and show["headcodes"] and show.get("operators"):
                    from .operators import colour
                    fill = colour(self._op_of(sc.trains[i].stands[0]), TEXT)
                elif j < head:
                    fill = PICKED
                else:
                    fill = TEXT
                c.create_text(cx, cy - h / 2 + 1 + line_h * (j + 0.5), text=text,
                              font=self.bold if (j == head and show["headcodes"]) or j < head else self.font,
                              fill=fill, tags=tags)
        r = 10
        written = {where: (text, size) for where, text, size in self._labels[1]}
        for name, where, n in sc.counts:             # depots: only how many units are there
            x, y = self._xy(where)
            if where in written:                     # at the map's own name for it: the count just before it
                x -= self._width(self._map_font(written[where][1]), written[where][0]) / 2 + r + 3
            c.create_oval(x - r, y - r, x + r, y + r, fill="#1B3A8A", outline="", tags=("unit",))
            c.create_text(x, y, text=str(n), fill="white", font=self.bold, tags=("unit",))
            if where not in written:
                c.create_text(x + r + 4, y, text=name, anchor="w", fill="#1B3A8A", font=self.bold, tags=("unit",))
        self._list(sc)
        if smooth and self.playing and self._real_time() and not c.find_withtag("running"):
            self._smooth_bars(smooth)                # (Real time, nothing on its way: drawn again only each second,
        elif smooth:                                 # so smooth at once, not plain then smooth: no flicker)
            self._smooth_job = self.after(SMOOTH_WAIT_MS, lambda: self._smooth_bars(smooth))

    def _smooth_bars(self, bars: List) -> None:
        """The bars drawn smoothly as one see-through picture over the track (raster.render_bars), once the view
        has been still for SMOOTH_WAIT_MS (playing or dragging, the canvas lines are quicker); the canvas lines are
        kept, unseen, as what a click finds."""
        import base64

        from . import raster
        self._smooth_job = None
        c = self.canvas
        try:
            got = raster.render_bars(bars, max(c.winfo_width(), 1), max(c.winfo_height(), 1))
            if got is None:
                return
            x0, y0, png = got
            self._bars_img = tk.PhotoImage(master=self, data=base64.b64encode(png), format="png")
        except (ImportError, MemoryError, ValueError, tk.TclError):
            return                                   # (the canvas lines stay as they are)
        c.create_image(x0, y0, image=self._bars_img, anchor="nw", tags=("unit", "smoothbars"))
        for item in c.find_withtag("bar"):
            c.itemconfigure(item, fill="", outline="") if c.type(item) == "oval" else c.itemconfigure(item, fill="")
        c.tag_raise("smoothbars", "track") if c.find_withtag("track") else c.tag_lower("smoothbars")

    def _list(self, sc):
        """The trains at the place now, and those not on this page, beside the map."""
        self._hand_keys = []
        from .engine import clock, clock_day
        from .pdfmap import map_text
        from .scene import _base_plat, road_order, train_text
        v: Any = self.view
        names = v.locations
        self.side_head.configure(text="Berthed overnight" if v.night else f"At {v.place} at {clock_day(self.t)}")
        show = dict(self._show_flags(), headcodes=True, diagrams=True, types=True, times=True)
        rows: List[Tuple[str, str]] = []
        for i, tr in sorted(enumerate(sc.trains), key=lambda it: road_order(it[1].key)):
            road = v.roads.get(tr.key) or v.roads.get((tr.key[0], _base_plat(tr.key[1])))
            where = map_text(road.name) if road else (names.get(tr.key[0], tr.key[0]) + " " + tr.key[1])
            if road is not None and road.key != tr.key:
                where += f" ({tr.key[1]})"           # the front or rear part of the platform (7F)
            room = ""
            if road is not None and road.capacity and not (road.cars and "car" in where.lower()):
                room = f" ({road.metres:.0f} m)" if road.metres else f" ({road.cars} cars)"
            rows.append((f"{where}{room}: " + "  ".join(train_text(tr, show, clock, v.night)) + "\n", f"train{i}"))
        for name, _where, n in sc.counts:
            rows.append((f"{name}: {n} units\n", ""))
        if sc.unplaced:
            rows.append(("\nNot drawn on this page\n", "head"))
            for (loc, plat), group in sorted(sc.unplaced.items(), key=lambda it: road_order(it[0])):
                where = names.get(loc, loc) + (f" {plat}" if plat else "")
                j = self._elsewhere((loc, plat))
                for tr in _trains_of(group, v.cars):
                    rows.append((f"{where}: " + "  ".join(train_text(tr, show, clock, v.night)), ""))
                    if j is not None:
                        rows.append(("  on " + self._choices[j].name, f"goto{j}"))
                    else:
                        rows.append(("  (not found on the kept maps)", "note"))
                    self._hand_keys.append((loc, plat, where))
                    rows.append(("  pick its track here", f"hand{len(self._hand_keys) - 1}"))
                    rows.append(("\n", ""))
        if sc.warnings:
            rows.append(("\n", ""))
            rows += [(w + "\n", "warn") for w in sc.warnings]
        if not rows and not self._route_only():
            rows = [("No unit is berthed here." if v.night else "No unit is at this place now.", "")]
        rows = self._compare_rows() + rows
        if self._picked is not None:
            from .engine import describe
            rows.append(("\nSelected\n", "head"))
            for s in sc.trains[self._picked].stands:
                extra = f"; then works {s.next_unit} as {s.next_train}" if s.next_train else ""
                rows.append((describe(s, names) + extra + "\n", ""))
            if self._follow is None and not v.night:
                for train in self._trains_at(self._picked):
                    rows.append((f"Follow {train[:4]} through its journey\n", f"follow{train}"))
        if (tuple(rows), self._picked) == getattr(self, "_shown_rows", None):
            return                                   # the same list as shown: not written again on every tick (IMP-17)
        self._text(rows)

    def _elsewhere(self, key: Tuple[str, str]) -> Optional[int]:
        """The best other page showing a platform or road not on the page shown (index in self._choices)."""
        from .follow import elsewhere
        v = self.view
        return elsewhere(self._choices, (v.map_name, v.page.index) if v is not None else None, key)

    def _text(self, rows: Sequence[Tuple[str, str]]):
        self._shown_rows = (tuple(rows), self._picked)
        t = self.info
        t.configure(state="normal")
        t.delete("1.0", "end")
        t.tag_configure("link", foreground="#1E5FB4", underline=True)
        for text, tag in rows:
            if tag.startswith("train"):
                i = int(tag[5:])
                t.insert("end", text, (tag, "picked") if i == self._picked else (tag,))
                t.tag_bind(tag, "<Button-1>", lambda _e, n=i: self._pick(n))  # type: ignore[misc]
            elif tag.startswith("follow"):
                train = tag[6:]
                t.insert("end", text, (tag, "link"))
                t.tag_bind(tag, "<Button-1>", lambda _e, n=train: self.follow_train(n))  # type: ignore[misc]
            elif tag.startswith("hand"):
                j = int(tag[4:])
                t.insert("end", text, (tag, "link"))
                t.tag_bind(tag, "<Button-1>", lambda _e, n=j: self.pick_track(*self._hand_keys[n]))  # type: ignore[misc]
            elif tag.startswith("goto"):
                j = int(tag[4:])
                t.insert("end", text, (tag, "link"))
                t.tag_bind(tag, "<Button-1>", lambda _e, n=j: self._goto(n))  # type: ignore[misc]
            else:
                t.insert("end", text, (tag,) if tag else ())
        t.configure(state="disabled")

    def _goto(self, j: int):
        """Show the page a platform or road not on this page is on."""
        if 0 <= j < len(self._choices):
            c = self._choices[j]
            self._show(page=(c.map_name, c.page.index))

    def _pick(self, i: int):
        """A train clicked (on the map or in the list): highlighted, its units in full below the list, and kept
        picked as the time moves while it is still there."""
        sc = self._scene
        if sc is None or not 0 <= i < len(sc.trains) or self._picked == i:
            self._pick_key = None
        else:
            first = sc.trains[i].stands[0]
            self._pick_key = (first.unit, first.start)
        self._draw_units()
        if self._picked is not None:
            self.info.see("end")

    def _shown_changed(self):
        opts = _opts(self.app)
        if opts is not None:
            opts.trackmap_show = self._show_flags()
        if self.show_vars["operators"].get():
            self.legend.pack(side="right")
        else:
            self.legend.pack_forget()
        if self.show_vars["alltext"].get() != self._alltext:
            self._alltext = self.show_vars["alltext"].get()
            self._draw()
        else:
            self._draw_units()

    # ------------------------------------------------------------------ following a train
    def _manual_show(self):
        """A place picked by hand: a train followed is no longer followed."""
        if self._follow is not None:
            self.stop_following()
        self._show()

    def _index_of(self, train: str) -> Optional[int]:
        """The train drawn (its place in the picture shown) that comes in as or leaves as `train` (the XML's id)."""
        sc = self._scene
        if sc is None or not train:
            return None
        return next((i for i, tr in enumerate(sc.trains) for s in tr.stands if train in (s.leaves_as, s.arrived_as)),
                    None)

    def _trains_at(self, i: int) -> List[str]:
        """The trains a picked train's units leave as and came in as (to follow one)."""
        sc = self._scene
        if sc is None or not 0 <= i < len(sc.trains):
            return []
        return list(dict.fromkeys(t for s in sc.trains[i].stands for t in (s.leaves_as, s.arrived_as) if t))[:2]

    def _menu(self, event):
        """Right-click on a train: follow the train it leaves as (or came in as)."""
        i = next((int(tag[5:]) for item in reversed(self.canvas.find_overlapping(event.x - 3, event.y - 3,
                                                                                  event.x + 3, event.y + 3))
                  for tag in self.canvas.gettags(item) if tag.startswith("train") and tag[5:].isdecimal()), None)
        menu = tk.Menu(self, tearoff=0)
        if i is not None:
            for train in self._trains_at(i):
                menu.add_command(label=f"Follow {train[:4]} through its journey",
                                 command=lambda n=train: self.follow_train(n))  # type: ignore[misc]
            sc, v = self._scene, self.view
            if sc is not None and v is not None and 0 <= i < len(sc.trains):
                key = sc.trains[i].key
                where = v.locations.get(key[0], key[0]) + (f" {key[1]}" if key[1] else "")
                road = v.roads.get(key)
                if road is not None and not road.depot:
                    menu.add_separator()
                    menu.add_command(label=f"Wrong track? Pick the track for {where}...",
                                     command=lambda: self.pick_track(key[0], key[1], where))
                    if road.hand:
                        menu.add_command(label=f"Forget the track picked for {where}",
                                         command=lambda: self._forget_track(key[0], key[1]))
        if self._follow is not None:
            menu.add_command(label=f"Stop following {self._follow.headcode}", command=self.stop_following)
        if menu.index("end") is not None:
            menu.tk_popup(event.x_root, event.y_root)

    # ------------------------------------------------------------------ matching a road by hand
    def pick_track(self, loc: str, road: str, name: str):
        """Pick on the map the track a platform or road of the XML is (where its name differs from the map's, or
        it was put on the wrong track): the next click on a track is kept for it on this page."""
        if self.view is None:
            return
        self._picking = (loc, road, name)
        self._picking_page = (self.view.map_name, self.view.page.index)
        self.canvas.configure(cursor="crosshair")
        self.status.configure(text=f"Click the track {name} is on (Esc to cancel). It is kept for this page of "
                                   "the map; right-click a train on it to change or forget it.")

    def _escape(self, _e=None):
        """Esc: a track being picked by hand is cancelled; otherwise the map window closes."""
        if self._picking is not None:
            self._cancel_pick()
        else:
            self._close()
        return "break"

    def _cancel_pick(self, quiet: bool = False):
        if self._picking is None:
            return
        self._picking = self._picking_page = None
        try:
            self.canvas.configure(cursor="")
        except tk.TclError:
            return
        if not quiet:
            self._report()

    def _picked_track(self, x: float, y: float):
        from . import mapnames
        from .scene import NEAR, _nearest
        loc, road, name = cast(Tuple[str, str, str], self._picking)
        v = self.view
        if v is None or (v.map_name, v.page.index) != self._picking_page:
            self._cancel_pick()                      # another page is shown now: not the page it was asked for
            return
        at = (self.ox + x / self.k, self.oy + y / self.k)
        tracks = [t for t in v.page.tracks if t.kind in ("running", "siding") and t.length >= 20]
        best = min(((_nearest(t.pts, at)[0], t) for t in tracks), key=lambda d: d[0], default=None)
        if best is None or best[0] > max(NEAR, 12 / self.k):
            self.status.configure(text=f"No track there: click on the line {name} is on (Esc to cancel).")
            return
        self._cancel_pick()
        if not mapnames.set_hand(v.map_name, v.page.index, loc, road, at, name):
            messagebox.showwarning(TITLE, "The track picked could not be saved in the settings folder.", parent=self)
            return
        self.status.configure(text=f"{name} is kept on the track picked (on this page of the map).")
        self._show(page=(v.map_name, v.page.index))

    def _forget_track(self, loc: str, road: str):
        from . import mapnames
        v = self.view
        if v is None:
            return
        mapnames.forget_hand(v.map_name, v.page.index, loc, road)
        self._show(page=(v.map_name, v.page.index))

    def _end_compare(self):
        if self._compare is not None:
            self._compare = self._ghost = None
            self.stop_btn.configure(text="Stop following")

    def follow_train(self, train: str):
        """Follow a train of the XML shown (its id or headcode): the version running nearest the time shown."""
        day = self.view.day if self.view is not None else None
        self.show_train(self.xml_var.get().strip(), train, day, self.t, follow=True)

    def _follow_ready(self):
        """Follow is offered once a train is picked or a headcode typed."""
        self.follow_btn.state(["!disabled"] if self.follow_var.get().strip() else ["disabled"])

    def _follow_picked(self):
        text = self.follow_var.get().strip()
        if not text:
            return
        route = next((r for r in self._routes if r.label() == text), None)
        if route is not None:
            self._end_compare()
            self.follow(route)
            return
        from .route import headcode_in
        code = headcode_in(text)
        if not code:
            self.follow_lbl.configure(text="Type a headcode (such as 1A23), or pick a train from the list.")
            return
        self.follow_train(code)

    def show_train(self, xml: str, train: str, day: Optional[int] = None, t: Optional[int] = None,
                   follow: bool = False, near: Optional[int] = None):
        """Show a train on the map (from the Live View, or followed): the place it is at, at t (by default just
        before it leaves its first station), with its units picked; and, with `follow`, the map then moves with it
        from place to place as the time moves. The train is looked up in the XML in the background."""
        try:
            self.deiconify()
            self.lift()
        except tk.TclError:
            return
        if not os.path.isfile(xml):
            messagebox.showinfo(TITLE, "Choose the Attune XML first (Browse..., or drop it on this window).",
                                parent=self)
            return
        day_name = self.day_var.get()
        asked = time.monotonic()                     # (Real time: the seconds the look-up takes are played too)

        def work():
            from .pdfmap import TrackMapError
            from .route import RouteError, routes_for, running_now
            try:
                d = day if day is not None else self._day(xml, day_name)
                found = routes_for(xml, train, d, near)
                if not found:
                    raise RouteError(f"{train[:4]} is not a train in {os.path.basename(xml)}.")
                pick, when, on = found[0], t, None
                if t is not None and near is None:
                    running, on, when = running_now(found, d, t)
                    pick = running or pick
                exact = [r for r in found if r.train == train]          # the very train asked for (its full id)
                if exact and pick.train != train:
                    pick, on = exact[0], None
                self.q.put(("train", (pick, when, xml, follow, on, asked), ""))
            except (RouteError, TrackMapError) as exc:
                self.q.put(("train", None, str(exc)))
            except Exception as exc:                 # shown, and in the error log
                from rstools import errorlog
                self.q.put(("train", None, errorlog.describe(exc)))
        self._spawn(work)

    def follow(self, route, t: Optional[int] = None, xml: Optional[str] = None, keep: bool = True,
               day: Optional[int] = None):
        """Show `route`'s train at t (by default the time shown, when it is running then; else just before it
        starts) at the place it is at, picked; with `keep`, followed from then on. day: the day it started (the
        night before, for a train past midnight), when known."""
        from .route import RouteError, follow_target, follow_when
        if xml and xml != self.xml_var.get().strip():
            self.xml_var.set(xml)
            if self._xml_job is not None:
                try:
                    self.after_cancel(self._xml_job)
                except tk.TclError:
                    pass
            self._read_places(then_show=False)
        xml = "" if self._route_only() else self.xml_var.get().strip()
        name = self.day_var.get()
        shown = DAY_NAMES.index(name) if name in DAY_NAMES else (self.view.day if self.view is not None else None)
        day, t = follow_when(route, shown, self.t, t, day)
        self._day_chosen = True                     # the train's day: kept
        if self.day_var.get() != DAY_NAMES[day]:
            self.day_var.set(DAY_NAMES[day])
            self._read_places(then_show=False)
        if self.mode_var.get() == NIGHT_MODE:
            self.mode_var.set(DAY_MODE)
            for b in self.step_btns:
                b.state(["!disabled"])
            self.slider.state(["!disabled"])
        try:
            place = follow_target(xml, route, t)[0]
        except RouteError as exc:
            self.status.configure(text=str(exc))
            return
        self._follow = route if keep else None
        self.stop_btn.state(["!disabled"] if keep else ["disabled"])
        if keep:
            self.follow_var.set(route.label())
            self.follow_lbl.configure(text=f"Following {route.label()}: {route.describe(t)}")
        self.t = max(0, min(30 * 3600, t))
        self._follow_place = place
        v = self.view
        if v is not None and not v.night and v.day == day and place == self.place_var.get().strip():
            self._set(self.t)                        # already shown here
            i = self._index_of(route.train)
            if i is not None and not keep:
                self._pick(i)
            return
        self._want = route.train
        self.place_var.set(place)
        self._show()

    def _follow_check(self):
        """While a train is followed: the place it is at (or heading for) shown as the time moves (compared: the
        updated version while it runs, else the original)."""
        r = self._follow
        if r is None or self.mode_var.get() == NIGHT_MODE:
            return
        from .follow import lead
        from .route import RouteError, follow_target
        xml = "" if self._route_only() else self.xml_var.get().strip()
        r, xml = lead(self._compare, r, xml, self.t)
        self._follow = r
        try:
            place = follow_target(xml, r, self.t)[0]
        except RouteError:
            return
        self.follow_lbl.configure(text=self._follow_text())
        if place != self._follow_place and self.show_vars["moving"].get() and self.view is not None and \
                not self.view.night and self._locate(r) is not None:
            return                                   # still on this page on its way there: the map stays
        if place != self._follow_place:
            self._follow_place = place
            self._want = r.train
            self.place_var.set(place)
            self._show()

    def stop_following(self):
        self._follow = None
        self._follow_place = ""
        self._compare = self._ghost = None
        self._play_when_shown = False
        self.stop_btn.configure(text="Stop following")
        self.stop_btn.state(["disabled"])
        self.follow_lbl.configure(text="")
        if self.view is not None:
            self._draw_units()

    def _follow_text(self) -> str:
        from .follow import follow_text
        return follow_text(self._follow, self._compare, self.t)

    # ------------------------------------------------------------------ operators' colours
    def _op_of(self, s) -> Optional[str]:
        from .operators import operator_of
        key = (s.fleet, s.unit, (s.leaves_as or s.arrived_as)[:4])
        if key not in self._ops:
            self._ops[key] = operator_of(*key)
        return self._ops[key]

    def _unit_colours(self, s) -> Tuple[str, str]:
        from .operators import shades
        return shades(self._op_of(s), UNIT)

    # ------------------------------------------------------------------ running lines from a VPT
    def _vpt_note(self):
        """What the VPT is for, and what it did: optional; moving trains keep to their booked running lines."""
        if not self._vpt_path:
            text = ""                                   # (what it is for: the box's tooltip, VPT_HINT)
        else:
            how = "chosen" if self._vpt_by_hand else "found beside the XML"
            got = f", {self._vpt_matched:,} trains matched" if self._vpt_matched is not None else ""
            text = f"Running lines from this VPT ({how}{got}). Clear the box to stop using it."
        self.vpt_info.configure(text=text)

    def _show_vpt_path(self, path: str):
        """Put the path in the VPT box without taking it as typed."""
        self._vpt_typing = False
        try:
            self.vpt_var.set(path)
        finally:
            self._vpt_typing = True

    def _vpt_typed(self):
        if not self._vpt_typing:
            return
        if self._vpt_job is not None:
            try:
                self.after_cancel(self._vpt_job)
            except tk.TclError:
                pass
        self._vpt_job = self.after(600, self._vpt_typed_now)

    def _vpt_typed_now(self):
        self._vpt_job = None
        path = self.vpt_var.get().strip().strip('"')
        if not path:
            self._set_vpt("", by_hand=True)          # cleared: none, until another XML is chosen
        elif os.path.isfile(path) and os.path.normpath(path) != self._vpt_path:
            self._set_vpt(os.path.normpath(path), by_hand=True)

    def _choose_vpt(self):
        path = filedialog.askopenfilename(parent=self, title="Choose the VPT of the same timetable as the XML "
                                                             "(optional)",
                                          filetypes=[("Attune VPT export", "*.vpt"), ("All files", "*.*")])
        if path:
            self._set_vpt(os.path.normpath(path), by_hand=True)

    def _set_vpt(self, path: str, by_hand: bool = True, read: bool = True):
        self._vpt_path = path
        self._vpt_by_hand = by_hand and bool(path)
        self._vpt_matched = None
        opts = _opts(self.app)
        if opts is not None:
            opts.trackmap_vpt = path
            opts.trackmap_vpt_by_hand = self._vpt_by_hand
        if self.vpt_var.get().strip() != path:
            self._show_vpt_path(path)
        self._vpt_note()
        if read and os.path.isfile(self.xml_var.get().strip()):
            self._read_places(then_show=True)

    # ------------------------------------------------------------------ other operators' trains
    def _others_note(self):
        n = len(self._other_paths)
        self.others_btn.configure(text=f"Other operators' files ({n})..." if n else "Other operators' files...")

    def _others_menu(self):
        """Add other operators' files, or clear those chosen."""
        menu = tk.Menu(self, tearoff=False)
        menu.add_command(label="Add files...", command=self._add_others)
        if self._other_paths:
            menu.add_separator()
            for p in self._other_paths:
                menu.add_command(label=f"Remove {os.path.basename(p)}",
                                 command=lambda p=p: self._remove_other(p))  # type: ignore[misc]
            menu.add_command(label="Remove all", command=lambda: self._set_others([]))
        x, y = self.others_btn.winfo_rootx(), self.others_btn.winfo_rooty() + self.others_btn.winfo_height()
        try:
            menu.tk_popup(x, y)
        finally:
            menu.grab_release()

    def _remove_other(self, path: str):
        self._set_others([q for q in self._other_paths if q != path])

    def _add_others(self):
        paths = filedialog.askopenfilenames(
            parent=self, title="Choose other operators' files",
            filetypes=[("Attune XML, VPT, CIF or F3 print", "*.xml *.vpt *.cif *.mca *.txt *.pdf *.docx *.docm"),
                       ("All files", "*.*")])
        if paths:
            self._set_others(list(dict.fromkeys(self._other_paths + [os.path.normpath(p) for p in paths])))

    def _set_others(self, paths: List[str]):
        self._other_paths = paths
        opts = _opts(self.app)
        if opts is not None:
            opts.trackmap_others = list(paths)
        self._others_note()
        self._read_others()

    def _read_others(self):
        """The other operators' trains on the day shown, read off the window's thread (each file read once while it
        is unchanged, rstools.filecache)."""
        self._others_req += 1
        req, paths = self._others_req, list(self._other_paths)
        day = DAY_NAMES.index(self.day_var.get()) if self.day_var.get() in DAY_NAMES else 0
        if not paths:
            self._handle("others", (req, []), "")
            return

        def work():
            from rstools.others import OthersError
            from .otherops import routes_on
            try:
                self.q.put(("others", (req, routes_on(paths, day)), ""))
            except OthersError as exc:
                self.q.put(("others", (req, []), str(exc)))
            except Exception as exc:                 # shown, and in the error log
                from rstools import errorlog
                self.q.put(("others", (req, []), errorlog.describe(exc)))
        self._spawn(work)

    def _others_in(self, value, error: str):
        req, routes = value
        if req != self._others_req:
            return                                   # the files or the day since changed
        from .operators import other_colours
        from .otherops import operators_in
        self._other_routes = routes
        self._other_colours = other_colours(operators_in(routes))
        self._all_routes = self._routes + self._other_routes
        for w in self.other_legend.winfo_children():
            w.destroy()
        from rstools.theme import px
        for op, col in self._other_colours.items():
            tk.Frame(self.other_legend, background=col, width=px(self, 12),
                     height=px(self, 12)).pack(side="left", padx=(px(self, 12), px(self, 4)))
            ttk.Label(self.other_legend, text=op, style="Small.TLabel").pack(side="left")
        if self._other_colours:
            self.other_legend.pack(side="left")
        else:
            self.other_legend.pack_forget()
        if error:
            first = (error.splitlines() or ["Failed"])[0]
            self.status.configure(text="Other operators' files: " + first)
            messagebox.showwarning(TITLE, error, parent=self)
        elif routes and self.view is None:
            from rstools.naming import plural
            self.status.configure(text=f"{plural(len(routes), 'other operator train')} read for "
                                       f"{self.day_var.get()}.")
        if self.view is not None:
            self._draw_units()

    # ------------------------------------------------------------------ trains between stations
    def _route_only(self) -> bool:
        """Two versions of a train compared from the Live View's own files (prints, VPTs, timetables): no XML."""
        from .follow import route_only
        return route_only(self._compare)

    def _shown_routes(self) -> list:
        from .follow import shown_routes
        return shown_routes(self._follow, self._compare)

    def _extra(self) -> Tuple[Dict[str, str], List[Tuple[str, str]]]:
        """The timing points of the trains followed or compared: TIPLOC -> name, and their (TIPLOC, platform)s (to be
        found on the page as well as the units' own)."""
        from .follow import extra
        return extra(self._shown_routes())

    def _locate(self, r, linger: int = 0):
        """Where a followed or compared train is on the page shown at the time shown (running.Running), else None."""
        v = self.view
        if v is None or v.night or r is None:
            return None
        from .running import locate, places_of
        places = self._view_places()
        if id(r) not in self._run_seen:              # its stations named once a page, not every picture
            self._run_seen[id(r)] = r                # (kept, so the id is never another train's)
            for loc, place in places_of(r.points).items():
                cast(Dict[str, Any], places.places).setdefault(loc, place)
        kept = self._ends.get(id(r))
        if kept is None or kept[0] is not r:         # where its units stand at its stops here: worked out once
            from .running import stand_ends
            kept = self._ends[id(r)] = (r, stand_ends(v, places, r))
        try:
            return locate(r, self.t + self._t_part, places, linger=linger, ends=kept[1])
        except (ValueError, IndexError) as exc:      # an odd page: the train is just not drawn between stations
            from rstools import errorlog
            errorlog.note_once("Track map: a train could not be placed between stations", exc)
            return None

    def _view_places(self):
        """Where timing points are on the page shown (running.Places), made once a page."""
        from .running import Places, graph_of
        v = self.view
        if v is None:
            return None
        if self._run_places is None or self._run_places[0] is not v:
            from .running import book_of
            self._run_places = (v, Places(v.page, graph_of(v.page, self._graphs), v.roads, {}, book_of(v.map_name)))
            self._run_seen = {}
            self._ends = {}
        return self._run_places[1]

    def _runs(self, ghosts_drawn: bool) -> List[tuple]:
        """The trains drawn on their way (or, with no XML, wherever they are): [(Running, style, label lines,
        colour)]; style 'ghost' for the original version compared, else 'run' (follow.runs)."""
        v = self.view
        if v is None or v.night:
            return []
        from .follow import runs
        moving = self.show_vars["moving"].get()
        theirs = self.show_vars["otherops"].get()
        others = [r for r in self._page_trains() if (theirs if r.operator else moving)] if moving or theirs else []
        return runs(self._compare, self._follow, self._route_only(), ghosts_drawn, moving,
                    self.show_vars["operators"].get(), self._locate,
                    lambda train: self._index_of(train) is not None, UNIT[0], PICKED,
                    others=others, op_colours=self._other_colours)

    def _page_trains(self) -> list:
        """The day's trains running over the page shown at the time shown: those with two or more timing points
        the page shows (worked out once a page), then only those on their way at this time, so a picture moves
        only the few trains that can be on it."""
        v = self.view
        if v is None or v.night or not self._all_routes:
            return []
        if (self._page_routes is None or self._page_routes[0] is not v
                or self._page_routes[1] is not self._all_routes):
            places = self._view_places()
            mine: list = []
            if places is not None:
                mine = [r for r in self._all_routes if places.touches(r)]   # a timing point drawn here, or
                #                                                             passing over the page
            self._page_routes = (v, self._all_routes, mine)
        from .follow import OTHER_LINGER
        out = []
        for r in self._page_routes[2]:
            pad = OTHER_LINGER if r.operator else 0
            if r.start - pad <= self.t <= r.end + pad:
                out.append(r)
        return out

    def _keep_in_sight(self, runs: List[tuple]) -> bool:
        """While following: the map moved so the train stays in sight as it runs along the page. True when moved."""
        lead = next((x[0] for x in runs if x[1] == "run"), next((x[0] for x in runs if x[1] == "ghost"), None))
        if lead is None or self._follow is None:
            return False
        cw, ch = self.canvas.winfo_width(), self.canvas.winfo_height()
        if cw < 50 or ch < 50:
            return False
        x, y = self._xy(lead.front)
        m = min(80, cw / 5, ch / 5)
        if m <= x <= cw - m and m <= y <= ch - m:
            return False
        self.ox = lead.front[0] - cw / (2 * self.k)
        self.oy = lead.front[1] - ch / (2 * self.k)
        return True

    def compare_versions(self, a, b, day: Optional[int] = None, names: Tuple[str, str] = ("Original", "Updated"),
                         notes: Sequence[str] = ()):
        """Compare a train's two versions on the map from the Live View's own trains (prints, VPTs, timetables):
        no Attune XML is needed. Both are drawn moving along the line (the original as a pale ghost), the map
        following them from place to place while the day plays, and what changed listed beside the map."""
        try:
            self.deiconify()
            self.lift()
        except tk.TclError:
            return
        from .route import RouteError, compare_trains
        try:
            cmp = compare_trains(a, b, names, notes)
        except RouteError as exc:
            messagebox.showinfo(TITLE, str(exc), parent=self)
            return
        lead = cmp.b or cmp.a
        if lead is not None and day is not None and not lead.runs(day):
            day = None
        self.start_compare(cmp, day if day is not None else (min(lead.days) if lead is not None and lead.days
                                                              else None))

    # ------------------------------------------------------------------ two versions of a train compared
    def _ghost_trains(self) -> List[tuple]:
        """The original version of the train compared, where it stands on this page at the time shown:
        [(path, a, b, label lines, same)] (follow.ghost_trains)."""
        from .follow import ghost_trains
        if self._compare is None:
            return []
        return ghost_trains(self._compare, self._ghost, self.view, self._scene, self.t, self._show_flags())

    def compare_train(self, xml_a: str, xml_b: str, train: str, day: Optional[int] = None,
                      near: Optional[int] = None, names: Tuple[str, str] = ("Original", "Updated"),
                      notes: Sequence[str] = ()):
        """Compare a train's two versions on the map (from the Live View): the updated version drawn as usual and
        the original as a pale ghost on the same map, each labelled, the map following the train from place to
        place while the day plays at the speed chosen, and what changed listed beside the map."""
        try:
            self.deiconify()
            self.lift()
        except tk.TclError:
            return
        missing = [p for p in (xml_a, xml_b) if not os.path.isfile(p)]
        if missing:
            messagebox.showinfo(TITLE, "Both Attune XMLs are needed to compare a train on the map. This file could "
                                       f"not be found:\n{missing[0]}", parent=self)
            return
        self.status.configure(text=f"Reading {train[:4]} from both plans...")
        day_name = self.day_var.get()

        def work():
            from .pdfmap import TrackMapError
            from .route import RouteError, compare_for, headcode_in
            try:
                d = day if day is not None else self._day(xml_b, day_name)
                code = headcode_in(train) or train[:4]
                cmp = compare_for(xml_a, xml_b, code, d, near, train if len(train) > 4 else "", names, notes)
                self.q.put(("compare", (cmp, d), ""))
            except (RouteError, TrackMapError) as exc:
                self.q.put(("train", None, str(exc)))
            except Exception as exc:                 # shown, and in the error log
                from rstools import errorlog
                self.q.put(("train", None, errorlog.describe(exc)))
        self._spawn(work)

    def start_compare(self, cmp, day: Optional[int] = None):
        """Show a comparison (route.Comparison) from just before the first version starts, and play it."""
        if self.playing:
            self._toggle_play()
        if self._real_time():                        # a comparison is played through quickly, not in real time
            self.speed_var.set("5 min / s")
        lead_route = cmp.b or cmp.a
        if day is not None and day in lead_route.days and self.day_var.get() != DAY_NAMES[day]:
            self.day_var.set(DAY_NAMES[day])
            self._day_chosen = True                 # the train's day: kept
        self._compare, self._ghost = cmp, None
        t = max(0, cmp.start - 120)
        lead, _xml = cmp.lead(t)
        self._play_when_shown = True
        self._follow_place = ""
        self.follow(lead or lead_route, t, cmp.xml_b, keep=True)
        if self._compare is not cmp:                 # it could not be shown
            return
        self.stop_btn.configure(text="Stop comparing")
        self.follow_lbl.configure(text=self._follow_text())
        if self.view is not None and self._want is None:  # already on the right place: the ghost read afresh
            self._show()

    def _compare_rows(self) -> List[Tuple[str, str]]:
        from .follow import compare_rows
        cmp = self._compare
        if cmp is None:
            return []
        missing = cmp.a is not None and self._ghost is None and cmp.xml_a != self.xml_var.get().strip()
        return compare_rows(cmp, self.t, self._route_only(), missing)

    # ------------------------------------------------------------------ real time
    def _real_time(self) -> bool:
        """Real time chosen as the speed: Play moves the map a second of the day each second."""
        return self.speed_var.get() == REAL_TIME

    def play_real_time(self):
        """Play in Real time from the time shown (the route pane's Real time carried over to the map). It plays
        even before a place is shown: the time moves on, and the map is drawn once it is."""
        self.speed_var.set(REAL_TIME)
        if self.mode_var.get() == NIGHT_MODE:
            self.mode_var.set(DAY_MODE)
            self._mode_changed()
        self.playing = True
        self.play_btn.configure(text="Pause")
        self._restart_play()

    def _speed_changed(self):
        """Another speed while playing: it goes on playing at that speed, from the time shown."""
        if self.playing:
            self._restart_play()

    def _restart_play(self):
        """Stop whichever play loop runs and start the one the speed asks for."""
        self._stop_tick()
        self._live_off()
        if self._real_time():
            import time
            self._live_last = time.monotonic()
            self._live_job = self.after(LIVE_STEP_MS, self._live_tick)
        else:
            self._tick()

    def _stop_tick(self):
        if self._tick_job is not None:               # (Pause then Play quickly: never two play loops)
            try:
                self.after_cancel(self._tick_job)
            except tk.TclError:
                pass
            self._tick_job = None
        self._tick_last, self._tick_carry = None, 0.0

    def _live_off(self):
        if self._live_job is not None:
            try:
                self.after_cancel(self._live_job)
            except tk.TclError:
                pass
            self._live_job = None

    def _live_tick(self):
        """Real time: the time moved on by the whole seconds gone since the last move (the rest carried over), and
        the trains on their way drawn at the part second between, so they glide rather than jump each second."""
        self._live_job = None
        try:
            if not (self.playing and self._real_time()) or not self.winfo_exists():
                return
        except tk.TclError:
            return
        import time
        now = time.monotonic()
        gone = int(now - self._live_last)           # whole seconds (the rest carried to the next tick)
        if gone > 0:
            self._live_last += gone
        part = min(max(now - self._live_last, 0.0), 0.999)
        if self.t + gone > 30 * 3600:
            self._toggle_play()                     # the end of the day: stopped, as Play stops
            return
        if self.view is None and gone > 0:          # no place shown yet: the time still moves on, so the map
            self.t += gone                          # shown once it is read is at the time it is then
            self._quiet = True
            try:
                self.slider.set(self.t)
            finally:
                self._quiet = False
        elif self.view is not None and not self.view.night:
            if gone > 0:
                self._set(self.t + gone, part)
            elif self.canvas.find_withtag("running"):   # (trains on their way: moved on to the part second)
                self._t_part = part
                self._draw_units()
        took = (time.monotonic() - now) * 1000      # (the next picture LIVE_STEP_MS after this one began)
        self._live_job = self.after(int(max(1, took, LIVE_STEP_MS - took)), self._live_tick)

    # ------------------------------------------------------------------ time
    def _slid(self, value):
        if self._quiet:
            return                                   # moved by _set, which draws once itself
        self.t = int(float(value))                   # (in real time, it carries on from here)
        self._t_part = 0.0
        if self._slide_job is None:                  # dragged fast: one picture for the events waiting, not one each
            self._slide_job = self.after_idle(self._slid_draw)

    def _slid_draw(self):
        self._slide_job = None
        if self.view is not None and not self.view.night:
            self._draw_units()
        self._follow_check()

    def _set(self, t: int, part: float = 0.0):
        """Show the time t (whole seconds); `part`: the part second after it the trains on their way are drawn at
        (while playing)."""
        self.t = max(0, min(30 * 3600, t))
        self._t_part = part if 0 <= self.t < 30 * 3600 else 0.0
        self._quiet = True                           # (setting the slider calls _slid: drawn once, not twice)
        try:
            self.slider.set(self.t)
        finally:
            self._quiet = False
        self._draw_units()
        self._follow_check()

    def _step(self, direction: int):
        if self.view is None or self.view.night:
            return
        times = self.view.events()
        nxt = ([x for x in times if x > self.t][:1] if direction > 0 else [x for x in times if x < self.t][-1:])
        if nxt:
            self._set(nxt[0])

    def _toggle_play(self):
        if not self.playing and (self.view is None or self.view.night):
            return
        self.playing = not self.playing
        self.play_btn.configure(text="Pause" if self.playing else "Play")
        from rstools import icons
        icons.refresh_button(self.play_btn)
        if self.playing:
            self._restart_play()                     # at the speed chosen: Real time or minutes a second
        else:
            self._stop_tick()
            self._live_off()

    def _tick(self):
        self._tick_job = None
        if not self.playing:
            return
        try:
            if not self.winfo_exists():
                return
        except tk.TclError:
            return
        now = time.monotonic()
        passed = 0.1 if self._tick_last is None else min(0.25, now - self._tick_last)   # (a stall: not a leap)
        self._tick_last = now
        self._tick_carry += SPEEDS.get(self.speed_var.get(), 300) * passed
        step = int(self._tick_carry)
        self._tick_carry -= step
        if self.t + step > 30 * 3600:
            self._toggle_play()
            return
        self._set(self.t + step, self._tick_carry)  # (the part second left over: the trains drawn exactly there)
        took = (time.monotonic() - now) * 1000      # the next picture PLAY_MS[0] after this one began, or after as
        self._tick_job = self.after(int(min(PLAY_MS[1], max(1, took, PLAY_MS[0] - took))), self._tick)  # long again

    def _close(self):
        self._warm_stop.set()
        self.playing = False
        self._live_off()
        self._cancel_pick(quiet=True)
        for job in list(self._jobs):                 # nothing runs on the window once it is gone
            try:
                super().after_cancel(job)
            except tk.TclError:
                pass
        self._jobs.clear()
        _OPEN.pop("win", None)
        opts = _opts(self.app)
        if opts is not None:
            try:
                opts.save()
            except OSError:
                pass
        self.destroy()
