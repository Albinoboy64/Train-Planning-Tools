"""User options for a comparison run (also persisted between sessions)."""
from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass, field, asdict
from typing import Dict, List, Optional

from .compare import CATEGORIES

PRESET_COLOURS = {
    "Yellow": "FFFF00",
    "Light green": "92D050",
    "Light blue": "9BC2E6",
    "Orange": "FFC000",
    "Pink": "FF99CC",
    "Lavender": "CCC0DA",
    "Turquoise": "66FFFF",
    "Light red": "FF7C80",
    # (4.46.1) the date splits' own colours, none of them a berthing rule's or a missing activity's
    "Sky blue": "00B0F0",
    "Sea green": "00CC99",
    "Violet": "CC99FF",
    "Dark orange": "FF6600",
    "Hot pink": "FF3399",
    "Periwinkle": "7F7FFF",
    "Mustard": "C9A100",
    "Dusty rose": "D99594",
    # (17 Dec 2026) the two wash timing marks of the berthing chart, none of the colours above
    "Magenta": "FF00FF",
    "Silver": "BFBFBF",
}


def colour_name(hex_colour: str) -> str:
    """'Yellow' for 'FFFF00' (any case, with or without alpha); '#9ABCDE' for a colour that is not a preset."""
    h = hex_colour.upper()[-6:]
    return next((n for n, v in PRESET_COLOURS.items() if v.upper() == h), "#" + h)


def default_name(original: str = "", updated: str = "") -> str:
    """Output name used when none is given: today's date and 'original vs updated' (shortened)."""
    from rstools.naming import compare_name
    return compare_name(original, updated)


def default_categories() -> Dict[str, Dict[str, bool]]:
    return {k: {"cwn": True, "show_old": has_old, "report": True}
            for k, _lbl, has_old, _d in CATEGORIES}


@dataclass
class Options:
    mode: str = "compare"            # compare | cumulative | batch | reorder | station | berth_* | work_*
    variant_order: str = "day"       # reorder mode: day (MO first ... FO, SO, Su) | time (departure time first)
    merge_variants: bool = False     # reorder mode: merge a train's variants that differ only in their days
    merge_diagrams: bool = False     # ... also when only their diagram numbers differ (each shown with its days)
    merge_berths: bool = False       # ... also when they berth for the same next working (day codes combined)
    merge_berth_diagrams: bool = False   # ... also when that next working's diagram number differs
    book_station: str = ""           # station working book: station, platforms, title parts, day sheets
    book_platforms: str = ""
    book_list: str = ""              # several stations: 'London Kings Cross; London Bridge [10-15]; Cambridge'
    book_group: str = "TLGN"         # station book operator: TLGN | SNGX | GTR (its trains and title)
    book_notes: List[str] = field(default_factory=list)  # station book hover notes: units, trains (4.37.31)
    book_hidden_ops: List[str] = field(default_factory=list)   # merged operators left out (unticked)
    book_timetable: str = ""
    book_services: str = ""          # '' -> the operator's ('Thameslink and Great Northern services only')
    book_label: str = ""
    book_merge: str = ""             # other operators' files merged into the book ('a.xml; b.vpt'; other_files)
    book_days: List[str] = field(default_factory=lambda: ["SX", "SO", "Su"])
    berth_files: Dict[str, List[str]] = field(default_factory=dict)   # berthing chart mode -> its file boxes
    berth_issue: str = ""            # berthing chart: the issue shown on the cover, e.g. 'Proof 2'
    berth_counts: bool = False       # berthing chart: unit counts under each siding location
    berth_summary: bool = False      # berthing chart: a front page with each location's counts (berthing.summary)
    berth_maint: bool = False        # berthing chart: MAINT diagrams' units shown (18 Dec 2026: off unless asked for)
    berth_box_rows: str = "full"     # berthing chart: each berth's rows (rstools.berthing.writer.ROW_MODES, 5.0.21)
    berth_depots_done: bool = False  # berthing chart: units at the major depots taken as washed and CET'd (5.0.21)
    berth_notes: bool = True         # berthing chart: location notes shown (with those edited for the timetable)
    berth_next: str = "attune"       # berthing chart: next-day workings from Attune's notes or worked out from berths
    berth_split: bool = False        # berthing chart: a tab for each part of a date split where the sheet differs
    berth_mark_acts: bool = False    # berthing chart: units missing an activity (berthing.activities) filled
    berth_act_colours: Dict[str, str] = field(default_factory=dict)    # their colour by kind (none: the built-in)
    berth_mark_splits: bool = False  # berthing chart: what each part of a date split changes filled in its colour
    berth_mark_rules: bool = False   # berthing chart: units that break a berthing rule (berthing.rules) filled
    berth_rule_files: List[str] = field(default_factory=list)  # TPRs (.pdf) and rule books (.docx) for those rules
    berth_split_all: bool = False    # ... and its diagrams that changed though the chart shows them the same
    berth_short_weeks: bool = False  # date splits: short weeks (datesplit.short_weeks) shown, not left out
    berth_split_files: bool = False  # date splits: each part saved as its own file (engine.each_part)
    berth_cell_notes: List[str] = field(default_factory=list)  # berthing chart: hover notes (writer.NOTE_KINDS)
    berth_only_changed: bool = False  # berthing chart: a highlight marks only the words that changed
    berth_colour_key: bool = False   # berthing chart: a colour key beside each sheet (4.45.1)
    berth_period: str = ""           # dated berthing chart: its nights, e.g. '04/06/2027 to 17/06/2027'
    berth_period_sheets: str = "whole"  # ... a sheet for each location (whole), week (weekly) or both
    split_staggers: bool = False     # date splits report: a staggered change as a part of its own (4.37.28)
    split_operators: List[str] = field(default_factory=list)  # date splits report: only these operators ([]: all)
    split_tabs: List[str] = field(default_factory=list)  # date splits report: tabs added (splitcheck.TABS)
    split_put_away: bool = False     # ... its crew turns that detach, berth, dispose of or immobilise a train too
    merge_days: str = "neighbours"   # the merge check's day groups (stock_specs.MERGE_DAYS; 5.0.8, from the Stats Pack)
    places: Dict[str, str] = field(default_factory=dict)  # the trains at locations' choices (stock_state.PLACES; 5.0.8)
    berth_calendar: bool = False     # berthing chart and split CWN: a Calendar tab of the date splits (4.37.31)
    next_operators: List[str] = field(default_factory=list)  # next-day list: only these operators ([]: all; 4.37.31)
    cwn_tools: Dict[str, object] = field(default_factory=dict)  # CWN from the XML and by period (stock_state.CWN_TOOLS)
    berth_timetable: str = ""        # blank berthing chart with no XML: the timetable on the cover, e.g. 'May 2027'
    berth_dates: str = ""            # ... and its dates, e.g. '17/05/2027 to 11/12/2027' (stock_state.cover_dates)
    use_others: bool = True          # include the other operators' files given (berthing charts, workings)
    berth_operator: str = "SNGX"     # berthing chart: SNGX (built-in layout) or TLGN (laid out from the XML)
    berth_leave_out: Dict[str, List[str]] = field(default_factory=dict)  # operator -> sheets left off the chart
    berth_add: Dict[str, List[str]] = field(default_factory=dict)        # operator -> locations added to it
    original: str = ""               # original CWN, or previous comparison CWN (cumulative)
    updated: str = ""
    output_type: str = "full"        # full (highlighted and noted) | highlight (highlighted only) | acwn
    colour: str = "FFFF00"           # highlight colour for this round
    only_changed: bool = False       # CWN comparison: changed words bold in a darker shade, no fill (4.37.31)
    highlight_tabs: bool = True
    keep_links: bool = False         # headcode hyperlinks between tabs (slow to open in Excel)
    make_report: bool = True
    report_format: str = "xlsx"      # change report as xlsx | pdf | docx
    output_dir: str = ""             # Stock Tools' own Save to folder ('' -> output_root)
    output_root: str = ""            # the folder every tool saves to unless its page names another (Settings >
    #                                  General; '' -> Downloads)
    output_name: str = ""            # blank -> today's date
    ignore_spacing: bool = True      # ignore spacing / punctuation-only differences in free text
    open_when_done: bool = False     # open the output when a run finishes (both tabs)
    theme: str = "system"            # light | dark | contrast | system (follow Windows)
    text_size: str = "normal"        # small | normal | large | xlarge
    live_details_open: bool = False  # Side by side: Train Header Details rows of train prints shown (unfolded)
    live_check_header: bool = True   # Side by side: header differences (days, IDs, class...) are checked
    live_check_timing: bool = True   # Side by side: timing differences are checked
    live_passenger_only: bool = False    # Side by side: passing / one-sided intermediate times hidden
    live_window: str = ""            # Side by side's own window: its last size and place, 'WxH+X+Y'
    live_window_on_top: bool = False     # Side by side's own window: kept above other windows
    live_window_state: str = ""      # ... its size and place as Qt saves them (live_window: read once, if this is not)
    live_widths: Dict[str, List[int]] = field(default_factory=dict)  # Side by side: detail column widths set by hand
    live_changed_only: bool = False  # Side by side details: only the rows that differ
    live_mode: str = ""              # Side by side: the task last used ('' = the first)
    live_files: Dict[str, str] = field(default_factory=dict)    # ... its files by box (the other operators' are
    #                                  other_files), and as they were left: the list's Show choice and three ticks
    live_show: str = ""
    live_auto: bool = True           # ... Refresh when a file is saved
    live_leave_out: bool = False     # ... Leave out trains only in the first file
    live_check: bool = True          # ... Check for differences
    live_folder: str = ""            # Side by side: the folder files were last chosen from
    live_route: bool = False         # Side by side: the selected train's planned route shown below the details
    live_route_live: bool = False    # ... run through its journey in real time (a second each second)
    live_route_xml: str = ""         # ... the Attune XML read for it when the task compared has none
    live_compare_xa: str = ""        # the two Attune XMLs a train is compared between on the track map, when the
    live_compare_xb: str = ""        # ... Side by side task has none of its own
    trackmap_xml: str = ""           # Track map view: the Attune XML last shown
    trackmap_place: str = ""         # ... the station or siding
    trackmap_show: Dict[str, bool] = field(default_factory=dict)     # ... what is written beside each train
    trackmap_others: List[str] = field(default_factory=list)         # ... its other operators' files before 4.37
    #                                          (read once into other_files by load())
    trackmap_others_national: bool = False   # ... other operators from Network Rail's timetable (kept by Live)
    #                                          when no files are added
    trackmap_vpt: str = ""           # ... a VPT of the same timetable, for its trains' running lines (optional)
    trackmap_vpt_by_hand: bool = False   # ... chosen by hand (else the VPT beside the XML, found by itself)
    trackmap_side: bool = True       # ... its side panel (Trains, List) shown
    trackmap_speed: str = ""         # ... the speed Play runs at (style.SPEED_CHOICES; '' the usual one)
    trackmap_night: bool = False     # ... Overnight berthing, not Through the day
    trackmap_hidden_operators: List[str] = field(default_factory=list)   # ... operators whose trains are hidden
    #                                          (the key's tick boxes; rstools.trackmap.operators keys)
    network_plans: List[str] = field(default_factory=list)   # ... more Attune XMLs of GTR shown on the network
    check_updates: bool = True       # look for a newer release on GitHub when the app starts
    check_data_updates: bool = True  # ... and for newer reference lists (Help > Data updates, about once a day)
    notify_done: bool = True         # flash the taskbar and show a notice when a run ends in the background
    saved: Dict[str, dict] = field(default_factory=dict)     # saved comparisons: name -> {tab, state}
    github_token: str = ""           # read-only token for a private repository (DPAPI-protected)
    backup_folder: str = ""          # daily backups go here (Settings > General; blank: none; rstools/backup.py)
    recent: Dict[str, List[str]] = field(default_factory=dict)   # file box -> recent files
    recent_full_path: bool = False   # recent-file lists show the full path (else the file name only)
    recent_outputs: List[str] = field(default_factory=list)    # outputs saved lately, newest first
    error_log_seen: str = ""         # the error log's newest entry when it was last looked at (Help > Error log
    #                                  counts the entries since; errorlog.newest_mark)
    keep_imported: bool = True       # copy each file brought in into Imported files (rstools.imported, IMP-38)
    days: List[int] = field(default_factory=list)   # CWN days to check and output (empty = every day)
    window_state: str = ""           # the window's last size, place and maximised state (Qt's saveGeometry, base64)
    settings_size: str = ""          # Settings' last size when changed by hand, '1100x700' ('' = its usual one)
    last_tab: int = 0                # tool shown at start: 9 the track map, anything else Stock Tools (before 4.37)
    last_tool: str = ""              # the tool shown when the app last closed, shown again at start ('' = Stock)
    timetable_set: str = ""          # the timetable set chosen on the tool pages' Timetable line ('' none)
    other_files: List[str] = field(default_factory=list)   # other operators' files (XML, VPT, prints), one set for
    #                                  every tool that takes them (berthing, station book, Section 4, track map...)
    categories: Dict[str, Dict[str, bool]] = field(default_factory=default_categories)

    def save_folder(self, own: str = "") -> str:
        """The folder a run saves to: its page's own folder, else the one in Settings > General ('' -> Downloads,
        as rstools.fsutil.output_folder reads a blank)."""
        return (own or "").strip() or (self.output_root or "").strip()

    def cat(self, key: str, what: str) -> bool:
        """Setting `what` (cwn / show_old / report) for change category `key` (default on)."""
        return bool(self.categories.get(key, {}).get(what, True))

    def _kept_copies(self) -> None:
        """A remembered file that has been moved or deleted since is read from its copy in Imported files."""
        from rstools.imported import find, find_text
        for name in ("original", "updated", "live_route_xml", "live_compare_xa", "live_compare_xb", "trackmap_xml",
                     "trackmap_vpt"):
            setattr(self, name, find_text(getattr(self, name)))
        self.other_files = [find(p) for p in self.other_files]
        self.live_files = {k: find_text(v) for k, v in self.live_files.items()}
        self.berth_files = {k: [find_text(p) if isinstance(p, str) else p for p in v] if isinstance(v, list) else v
                            for k, v in self.berth_files.items()}

    # ----- persistence (per-user, no admin rights needed) -----
    @staticmethod
    def settings_path() -> str:
        from rstools.branding import settings_dir
        return os.path.join(settings_dir(), "settings.json")

    def save(self, path: Optional[str] = None) -> bool:
        """Saved to settings.json (or to path); False when the folder cannot be written (the old file is kept)."""
        from rstools.fsutil import write_json
        return write_json(path or self.settings_path(), asdict(self))

    def clean(self, saved_cats=None) -> None:
        """Values of the right type but the wrong shape put right, as settings.json (or a Saved settings state in
        it) can be damaged or edited by hand: lists keep only their strings, choices not offered go back to the
        default, a highlight colour that is not 6 or 8 hex digits is the default, and the change categories are
        the built-in ones with the saved ticks (`saved_cats`, the file's 'categories') laid over them."""
        defaults = type(self)()
        if not isinstance(self.colour, str) or not re.fullmatch(r"#?(?:[0-9A-Fa-f]{2})?[0-9A-Fa-f]{6}", self.colour):
            self.colour = defaults.colour
        if self.book_group not in ("TLGN", "SNGX", "GTR"):
            self.book_group = "TLGN"
        self.recent = {k: [p for p in v if isinstance(p, str)] for k, v in self.recent.items()
                       if isinstance(k, str) and isinstance(v, list)}
        from rstools.recent_outputs import KEEP
        self.recent_outputs = [p for p in self.recent_outputs if isinstance(p, str) and p.strip()][:KEEP]
        for name in ("berth_leave_out", "berth_add"):
            setattr(self, name, {k: [p for p in v if isinstance(p, str)] for k, v in getattr(self, name).items()
                                 if isinstance(k, str) and isinstance(v, list)})
        self.berth_rule_files = [p for p in self.berth_rule_files if isinstance(p, str) and p.strip()] if isinstance(
            self.berth_rule_files, list) else []
        self.berth_act_colours = {k: v.upper()[-6:] for k, v in (self.berth_act_colours.items() if isinstance(
            self.berth_act_colours, dict) else ()) if isinstance(k, str) and isinstance(v, str)
            and re.fullmatch(r"#?[0-9A-Fa-f]{6}", v)}
        if self.berth_operator not in ("SNGX", "TLGN"):
            self.berth_operator = "SNGX"
        if self.theme not in ("light", "dark", "contrast", "system"):
            self.theme = defaults.theme
        self.days = sorted({x for x in self.days if isinstance(x, int) and not isinstance(x, bool) and 0 <= x <= 6})
        self.book_days = [x for x in self.book_days if isinstance(x, str)] or list(defaults.book_days)
        self.other_files = list(dict.fromkeys(p for p in self.other_files if isinstance(p, str) and p.strip()))[:50]
        if not isinstance(self.trackmap_vpt, str):
            self.trackmap_vpt = ""
        if not isinstance(self.trackmap_others_national, bool):
            self.trackmap_others_national = False
        if not isinstance(self.trackmap_vpt_by_hand, bool):
            self.trackmap_vpt_by_hand = False
        if not isinstance(self.trackmap_speed, str):
            self.trackmap_speed = ""
        if not isinstance(self.trackmap_night, bool):
            self.trackmap_night = False
        if not isinstance(self.trackmap_side, bool):
            self.trackmap_side = True
        if not isinstance(self.trackmap_hidden_operators, list):
            self.trackmap_hidden_operators = []
        self.trackmap_hidden_operators = [k for k in self.trackmap_hidden_operators if isinstance(k, str)][:200]
        self.network_plans = [p for p in self.network_plans if isinstance(p, str)][:12] \
            if isinstance(self.network_plans, list) else []
        if not isinstance(self.settings_size, str) or not re.fullmatch(r"\d{3,5}x\d{3,5}", self.settings_size):
            self.settings_size = ""
        if not isinstance(self.live_window_state, str):
            self.live_window_state = ""
        self.live_files = {k: v for k, v in self.live_files.items() if isinstance(k, str) and isinstance(v, str)}
        widths = self.live_widths if isinstance(self.live_widths, dict) else {}
        kept = [(k, v[:40]) for k, v in widths.items()      # pixels; the 50 column sets used last
                if isinstance(k, str) and isinstance(v, list) and all(type(w) is int and 0 <= w <= 4000 for w in v)]
        self.live_widths = dict(kept[-50:])
        self.trackmap_show = {k: v for k, v in self.trackmap_show.items() if isinstance(k, str) and isinstance(v, bool)}
        self.saved = {k: v for k, v in self.saved.items() if isinstance(k, str) and isinstance(v, dict)
                      and isinstance(v.get("tab"), int) and isinstance(v.get("state"), dict)}
        cats = default_categories()
        for k, v in (saved_cats.items() if isinstance(saved_cats, dict) else ()):
            if k in cats and isinstance(v, dict):
                cats[k].update({kk: bool(vv) for kk, vv in v.items() if kk in cats[k]})
        self.categories = cats

    @classmethod
    def load(cls, path: Optional[str] = None) -> "Options":
        """Read from settings.json (or from path); any file that cannot be read gives the defaults."""
        o = cls()
        path = path or cls.settings_path()
        d = _read_settings(path)
        if d is None:
            return o
        try:
            if not isinstance(d, dict):    # 'null', a list...: the defaults
                return o
            defaults = cls()
            for k, v in d.items():         # ignore unknown keys and values of the wrong type
                if k != "categories" and hasattr(o, k) and isinstance(v, type(getattr(defaults, k))):
                    setattr(o, k, v)
            if "book_group" not in d and isinstance(d.get("book_operator"), str):     # settings before 3.38
                from rstools.stationbook import book_operator_of
                o.book_group = book_operator_of(d["book_operator"]) or "TLGN"
            if "output_root" not in d and o.output_dir.strip():      # settings before 4.37: Stock Tools' folder
                o.output_root, o.output_dir = o.output_dir, ""       # was the one the other tools borrowed
            if "other_files" not in d:                               # ... and each tool kept its own other files
                from rstools.fsutil import split_paths
                o.other_files = [p for p in d.get("trackmap_others") or [] if isinstance(p, str)]
                o.other_files += split_paths(o.book_merge) if isinstance(o.book_merge, str) else []
                from cwn_compare.stock_specs import OTHER_ROW            # ... and the berthing tasks' own boxes
                kept = d.get("berth_files")
                kept = kept if isinstance(kept, dict) else {}
                for mode, at in OTHER_ROW.items():
                    row = kept.get(mode)
                    if isinstance(row, list) and len(row) > at and isinstance(row[at], str):
                        o.other_files += split_paths(row[at])
            if "last_tool" not in d and o.last_tab == 9:
                o.last_tool = "trackmap"
            o.clean(d.get("categories"))
            o._kept_copies()
        except (OSError, ValueError, TypeError, AttributeError):
            pass                           # an unreadable or odd file: the window still opens, with defaults
        return o


def _read_settings(path: str):
    """settings.json read as JSON (UTF-8 with or without a byte order mark, or UTF-16 as some editors save it), or
    None when there is none to read. A file that is there but cannot be read (damaged, cut short, far too large) is
    first copied aside as 'settings (damaged).json' and the error log says so: the defaults the window then opens
    with would otherwise be saved over the planner's settings at the next save."""
    from rstools import limits
    try:
        if os.path.getsize(path) > limits.get("SETTINGS_MAX_BYTES"):
            _keep_damaged(path, "it is larger than Settings > File limits allows")
            return None
        with open(path, "rb") as fh:
            raw = fh.read()
    except OSError:
        return None
    try:
        text = raw.decode("utf-16") if raw[:2] in (b"\xff\xfe", b"\xfe\xff") else raw.decode("utf-8-sig")
        return json.loads(text)
    except (ValueError, RecursionError):          # (UnicodeDecodeError is a ValueError)
        if raw.strip():
            _keep_damaged(path, "it is not a readable settings file")
        return None


PROBLEM = {"text": ""}              # what the window says once when settings.json could not be read


def _keep_damaged(path: str, why: str) -> None:
    from rstools import errorlog
    from rstools.fsutil import keep_damaged_copy
    copy = keep_damaged_copy(path)
    kept = f" The file was kept as {os.path.basename(copy)} in the settings folder." if copy else ""
    PROBLEM["text"] = (f"Your settings could not be read ({why}), so the app has opened with the built-in ones.{kept} "
                       "Settings > General > Restore from a backup... brings them back if you keep backups.")
    errorlog.write(f"Settings could not be read ({why}); the app started with the built-in settings.{kept}")
