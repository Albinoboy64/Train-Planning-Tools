"""The Stock Tools tab's state and layout rules (no window code), shared by the Tk and the Qt windows: what each
task shows, the Options a run is made from, the output name it gets when the box is left blank, and the texts of its
status line and results."""
from __future__ import annotations

import dataclasses
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Sequence

from .options import Options
from .stock_specs import APP_WIDE, BERTH_MODES, BOOK_GROUPS, DAY_MODES, REPORT_FORMATS

MODES = ("compare", "cumulative", "batch", "reorder", "station", *BERTH_MODES)
BOOK_KEYS = ("station", "platforms", "list", "timetable", "services", "label", "merge")


@dataclass
class Fields:
    """What the tab's boxes hold, as plain values (the window reads them from its controls)."""
    mode: str = "compare"
    original: str = ""
    updated: str = ""
    util: str = ""
    variant_order: str = "day"
    merge_variants: bool = False
    merge_diagrams: bool = False
    merge_berths: bool = False
    merge_berth_diagrams: bool = False
    berth_files: Dict[str, List[str]] = field(default_factory=dict)
    berth_issue: str = ""
    berth_timetable: str = ""
    berth_counts: bool = False
    berth_summary: bool = False
    use_others: bool = True
    berth_operator: str = "SNGX"
    berth_leave_out: Dict[str, List[str]] = field(default_factory=dict)
    berth_add: Dict[str, List[str]] = field(default_factory=dict)
    berth_notes: bool = True
    output_type: str = "full"
    colour: str = "FFFF00"
    highlight_tabs: bool = True
    make_report: bool = True
    keep_links: bool = False
    report_format: str = "xlsx"
    ignore_spacing: bool = True
    output_dir: str = ""
    output_name: str = ""
    days: List[int] = field(default_factory=list)           # the chosen days ([] = every day: no filter)
    categories: Dict[str, Dict[str, bool]] = field(default_factory=dict)
    book: Dict[str, str] = field(default_factory=dict)      # BOOK_KEYS -> text
    book_group: str = "TLGN"                                # the operator's key (TLGN, SNGX, GTR)
    book_hidden_ops: List[str] = field(default_factory=list)
    book_days: List[str] = field(default_factory=list)
    open_when_done: bool = False


def _clean(path: str) -> str:
    return path.strip().strip('"')


def collect(f: Fields, current: Options) -> Options:
    """The Options a run (and the saved settings) are made from: the one-file box is the input of putting variants
    in order and of a station book, days only for the tasks whose days pick trains, and the app-wide settings
    carried over from `current`."""
    o = Options()
    o.mode = f.mode
    o.variant_order = f.variant_order
    o.merge_variants, o.merge_diagrams = bool(f.merge_variants), bool(f.merge_diagrams)
    o.merge_berths, o.merge_berth_diagrams = bool(f.merge_berths), bool(f.merge_berth_diagrams)
    o.berth_files = {m: [_clean(p) for p in f.berth_files.get(m, [])] for m in BERTH_MODES}
    o.berth_issue, o.berth_timetable = f.berth_issue.strip(), f.berth_timetable.strip()
    o.berth_counts, o.berth_summary = bool(f.berth_counts), bool(f.berth_summary)
    o.use_others, o.berth_operator = bool(f.use_others), f.berth_operator
    o.berth_leave_out = {k: list(v) for k, v in f.berth_leave_out.items()}
    o.berth_add = {k: list(v) for k, v in f.berth_add.items()}
    o.berth_notes = bool(f.berth_notes)
    util = o.mode in ("reorder", "station")
    o.original = _clean(f.util if util else f.original)
    o.updated = "" if util else _clean(f.updated)
    o.output_type = f.output_type
    o.colour = f.colour
    o.highlight_tabs, o.make_report, o.keep_links = f.highlight_tabs, f.make_report, f.keep_links
    o.report_format = f.report_format if f.report_format in REPORT_FORMATS else "xlsx"
    o.ignore_spacing = f.ignore_spacing
    o.output_dir = _clean(f.output_dir)
    o.output_name = f.output_name.strip()
    o.days = list(f.days) if o.mode in DAY_MODES else []      # (days left from another task: none)
    o.categories = {k: dict(v) for k, v in f.categories.items()}
    for k in APP_WIDE:
        setattr(o, k, getattr(current, k))
    for k in BOOK_KEYS:
        setattr(o, f"book_{k}", f.book.get(k, "").strip())
    o.book_group = f.book_group
    o.book_hidden_ops = list(f.book_hidden_ops)
    o.book_days = list(f.book_days)
    o.open_when_done = f.open_when_done
    return o


def saved_for_next_time(o: Options) -> Options:
    """What a run saves as the settings to start with next time: the output name and the days are chosen afresh."""
    return dataclasses.replace(o, output_name="", days=[])


def mode_of(o: Options) -> str:
    return o.mode if o.mode in MODES else "compare"


@dataclass(frozen=True)
class Layout:
    """What the tab shows for a task."""
    cards: frozenset            # 'compare', 'util', 'berth', 'categories', 'order', 'book', 'compare_options'
    orig_label: str
    upd_label: str
    util_label: str
    run_text: str
    run_card: str               # '3. Run' or '4. Run'
    out_card: str               # '2. Output' or '2. Stations and output'
    colour: bool                # the highlight colour is shown
    report_button: bool         # 'Open report' is shown
    swap: bool                  # 'Swap the two files' is shown
    drop_hint: str              # what the two comparison boxes take when dropped on


def layout(mode: str) -> Layout:
    batch, station, reorder, berth = mode == "batch", mode == "station", mode == "reorder", mode in BERTH_MODES
    single = reorder or station or berth
    cards = set()
    if not single:
        cards |= {"compare", "categories", "compare_options"}
    if reorder or station:
        cards.add("util")
    if berth:
        cards.add("berth")
    if reorder:
        cards.add("order")
    if station:
        cards.add("book")
    run = (BERTH_MODES[mode][2] if berth else "Put variants in order" if reorder
           else "Create station working book" if station
           else {"batch": "Compare folders", "cumulative": "Add round"}.get(mode, "Compare"))
    return Layout(frozenset(cards),
                  "Earlier comparison CWN:" if mode == "cumulative" else "Original CWN folder:" if batch
                  else "Original CWN:",
                  "Updated CWN folder:" if batch else "Updated CWN:",
                  "Attune XML:" if station else "CWN:",
                  run, "3. Run" if single else "4. Run", "2. Stations and output" if station else "2. Output",
                  not single or mode in ("berth_round", "berth_compare"),
                  not single or mode in ("berth_round", "berth_compare"),
                  mode != "cumulative",
                  "Drop a folder here" if batch else "Drop a file here")


def clears(old: str, new: str) -> Sequence[str]:
    """The boxes emptied when the task changes from old to new: files and folders do not mix (the batch takes
    folders), nor a CWN and an XML (putting variants in order and a station book share one box)."""
    out: List[str] = []
    if new != old and "batch" in (new, old):
        out += ["original", "updated"]
    if new != old and {new, old} == {"reorder", "station"}:
        out.append("util")
    return out


def section_of(mode: str) -> str:
    """Which input card a task uses: 'util', 'berth' or 'compare'."""
    return "util" if mode in ("reorder", "station") else "berth" if mode in BERTH_MODES else "compare"


TASK_NAMES = {"compare": "CWN comparison", "batch": "Batch comparison", "cumulative": "New round",
              "reorder": "Putting variants in order", "station": "Station working book",
              "berth_make": "Berthing chart", "berth_blank": "Blank berthing chart",
              "berth_round": "Berthing chart round", "berth_compare": "Berthing chart comparison",
              "work_berth": "Berthing arrangements", "add_others": "Adding other operators' trains"}


def task_name(mode: str) -> str:
    """The task as a short name for messages, e.g. 'Berthing chart'."""
    return TASK_NAMES.get(mode, "Stock Tools")


def berth_status(mode: str) -> str:
    return ("Working on the platform workings..." if mode == "work_berth"
            else "Adding other operators' trains..." if mode == "add_others" else "Working on the berthing chart...")


def book_group_key(shown: str) -> str:
    """The station book operator's key for the name shown ('All GTR' -> 'GTR')."""
    return next((k for k, s in BOOK_GROUPS if s == shown), BOOK_GROUPS[0][0])


def book_group_shown(key: str) -> str:
    return dict(BOOK_GROUPS).get(key, BOOK_GROUPS[0][1])


def default_output_name(f: Fields) -> str:
    """The name the output gets when the name box is left blank (shown greyed in it): each engine's own default
    name (IMP-22), so the hint cannot drift from what is saved."""
    mode = f.mode
    if mode == "station":
        v = {k: f.book.get(k, "").strip() for k in BOOK_KEYS}
        if ";" in v["list"] or (v["list"] and v["station"]):
            return "[operator] [timetable] Station Working Book - [each station]"
        from rstools.book_operators import BOOK_OPERATORS
        operator = BOOK_OPERATORS[f.book_group][0]
        return (f"{operator + ' ' if operator else ''}{v['timetable'] + ' ' if v['timetable'] else ''}"
                f"Station Working Book - {v['station'] or v['list'] or '[station]'}")
    if mode in BERTH_MODES:
        from rstools.berthing.engine import default_name as berth_name
        from rstools.fsutil import split_paths
        files = [_clean(p) for p in f.berth_files.get(mode, [])] + [""] * 4
        issue, op = f.berth_issue.strip(), f.berth_operator
        if mode == "berth_make":
            return berth_name("make", split_paths(files[0]), op, issue, "[timetable]")
        if mode == "berth_blank":
            return berth_name("blank", [], op, issue, "[timetable]" if files[0] else f.berth_timetable.strip())
        if mode == "berth_round":
            return berth_name("round", files[:1], issue=issue)
        if mode == "work_berth":
            from .workings_berthing import default_stem
            return default_stem(files[0])
        if mode == "add_others":
            from .other_trains import default_stem as others_stem
            return others_stem(files[0])
        return berth_name("compare", files[:2])
    if mode == "reorder":
        from .reorder import default_stem as reorder_stem
        return reorder_stem(_clean(f.util), f.variant_order == "time", bool(f.merge_variants))
    if mode == "batch":
        return "[today's date] [original] vs [updated], for each pair"
    from .options import default_name
    return default_name(_clean(f.original), _clean(f.updated))


def pairs_text(found) -> str:
    """The pairs two folders give (listed under them for a batch), or how to choose them (found None)."""
    import os
    from rstools.naming import plural
    if found is None:
        return ("Choose the two folders. Each updated CWN is paired with the original of the same (or most similar) "
                "name.")
    pairs, left, right = found
    text = f"{plural(len(pairs), 'pair')} found"
    if pairs:
        text += ": " + "; ".join(f"{os.path.basename(o)} > {os.path.basename(u)}" for o, u in pairs[:4])
        text += " ..." if len(pairs) > 4 else ""
    if left or right:
        text += f". Not paired: {plural(len(left), 'original')}, {len(right)} updated."
    return text


def batch_question(pairs, left, right, workers: int) -> str:
    """The question before a batch: which pairs will be compared, what is left out, and how many at a time."""
    import os
    from rstools.naming import plural
    lines = [f"{os.path.basename(a)}  >  {os.path.basename(b)}" for a, b in pairs[:20]]
    more = f"\n... and {len(pairs) - 20} more" if len(pairs) > 20 else ""
    skipped = (f"\n\nNot paired (left out): {', '.join(os.path.basename(x) for x in (left + right)[:8])}"
               + (" ..." if len(left) + len(right) > 8 else "")) if left or right else ""
    return (f"Compare these {plural(len(pairs), 'pair')}?\n\n" + "\n".join(lines) + more + skipped
            + f"\n\n{workers} will be compared at a time.")


NO_PAIRS = "No CWNs could be paired between the two folders. Pairs need the same or a very similar file name."


def days_found(found: Dict[str, Optional[tuple]]):
    """(days, note, cache) from the days each CWN covers ({path: (mtime, days, assumed) or None when unread}): the
    days to offer, the note shown under them, and the readings worth keeping."""
    import os
    days: set = set()
    assumed, unread, cache = False, [], {}
    for path, hit in found.items():
        if hit is None:
            unread.append(os.path.basename(path))
            continue
        cache[path] = hit
        days |= set(hit[1])
        assumed = assumed or hit[2]
    if not days:
        return set(), ("The CWNs' days could not be read - every day will be checked." if unread
                       else "Choose the CWNs to pick which days to check."), cache
    from .days import label
    note = f"The CWNs cover {label(days)}" + (" (from the day codes)." if assumed else ".")
    note += " Untick days to check and output only the trains running on the ticked days."
    if unread:
        note += f" Not read: {', '.join(unread)}."
    return days, note, cache


def chosen_days(available: set, ticked: set) -> List[int]:
    """Ticked days, or [] when every available day is ticked (no filter)."""
    if not available:
        return []
    ticked = set(ticked) & set(available)
    return [] if ticked == set(available) else sorted(ticked)
