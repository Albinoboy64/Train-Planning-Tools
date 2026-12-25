"""The Stock Tools tab's state and layout rules (no window code), used by the window (tpt_qt.stock): what each
task shows, the Options a run is made from, the output name it gets when the box is left blank, and the texts of its
status line and results."""
from __future__ import annotations

import dataclasses
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Sequence, Tuple

from rstools.retired import carried_over

from .options import Options
from .stock_specs import (BERTH_MODES, BOOK_GROUPS, BOX_ROWS, CELL_NOTES as CELL_NOTE_TICKS, DAY_MODES,
                          MERGE_DAYS, OWN_TABS, PERIOD_LAYOUTS, PERIOD_SHEETS, REPORT_FORMATS, STOCK_KEYS, period_rows)

CELL_NOTES = tuple(k for k, _words in CELL_NOTE_TICKS)

BOOK_NOTES = (("units", "Unit numbers"), ("trains", "Next trains"))     # the station book's hover notes (4.37.31)
COMPARE_WORDS = "Compare two CWNs or platform workings"      # the run button of the task of the same name
MODES = ("compare", "cumulative", "batch", "reorder", "station", *BERTH_MODES)
BOOK_KEYS = ("station", "platforms", "list", "timetable", "services", "label", "earlier", "merge")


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
    berth_dates: str = ""
    berth_counts: bool = False
    berth_summary: bool = False
    berth_maint: bool = False
    berth_box_rows: str = "full"
    berth_depots_done: bool = False
    use_others: bool = True
    berth_operator: str = "SNGX"
    berth_leave_out: Dict[str, List[str]] = field(default_factory=dict)
    berth_add: Dict[str, List[str]] = field(default_factory=dict)
    berth_notes: bool = True
    berth_next: str = "attune"
    berth_split: bool = False
    berth_mark_acts: bool = False
    berth_act_colours: Dict[str, str] = field(default_factory=dict)
    berth_mark_splits: bool = False
    berth_split_all: bool = False
    berth_short_weeks: bool = False
    berth_split_files: bool = False
    berth_cell_notes: List[str] = field(default_factory=list)
    berth_only_changed: bool = False
    berth_colour_key: bool = False
    berth_period: str = ""
    berth_period_sheets: str = "whole"
    split_staggers: bool = False
    split_operators: List[str] = field(default_factory=list)
    split_tabs: List[str] = field(default_factory=list)
    split_put_away: bool = False
    merge_days: str = "neighbours"
    places: Dict[str, str] = field(default_factory=dict)
    berth_calendar: bool = False
    next_operators: List[str] = field(default_factory=list)
    cwn_tools: Dict[str, object] = field(default_factory=dict)
    berth_mark_rules: bool = False
    berth_rule_files: List[str] = field(default_factory=list)
    output_type: str = "full"
    colour: str = "FFFF00"
    highlight_tabs: bool = True
    only_changed: bool = False
    make_report: bool = True
    keep_links: bool = False
    report_format: str = "xlsx"
    ignore_spacing: bool = True
    count_diagrams: bool = False
    output_dir: str = ""
    output_name: str = ""
    days: List[int] = field(default_factory=list)           # the chosen days ([] = every day: no filter)
    categories: Dict[str, Dict[str, bool]] = field(default_factory=dict)
    book: Dict[str, str] = field(default_factory=dict)      # BOOK_KEYS -> text
    book_group: str = "TLGN"                                # the operator's key (TLGN, SNGX, GTR)
    book_compare: bool = False                              # changes since an earlier timetable marked
    book_notes: List[str] = field(default_factory=list)     # hover notes: units, trains (4.37.31)
    book_hidden_ops: List[str] = field(default_factory=list)
    book_days: List[str] = field(default_factory=list)
    # the other operators' files, one list for every tool (Options.other_files; None: not given, the boxes' own text
    # is used as it is)
    other_files: Optional[List[str]] = None


def _clean(path: str) -> str:
    return path.strip().strip('"')


def collect(f: Fields, current: Options) -> Options:
    """The Options a run (and the saved settings) are made from: the one-file box is the input of putting variants
    in order and of a station book, days only for the tasks whose days pick trains, and every other setting (the
    app-wide ones, other tools', the window's place) carried over from `current`: a run saves these as the
    settings, so starting from the defaults set every other tool back to its built-in choices."""
    o = dataclasses.replace(current)
    o.mode = f.mode
    o.variant_order = f.variant_order
    o.merge_variants, o.merge_diagrams = bool(f.merge_variants), bool(f.merge_diagrams)
    o.merge_berths, o.merge_berth_diagrams = bool(f.merge_berths), bool(f.merge_berth_diagrams)
    o.berth_files = {m: [_clean(p) for p in f.berth_files.get(m, [])] for m in BERTH_MODES}
    o.berth_issue, o.berth_timetable = f.berth_issue.strip(), f.berth_timetable.strip()
    o.berth_dates = f.berth_dates.strip()
    o.berth_counts, o.berth_summary = bool(f.berth_counts), bool(f.berth_summary)
    o.berth_maint = bool(f.berth_maint)
    o.berth_box_rows = f.berth_box_rows if f.berth_box_rows in dict(BOX_ROWS) else "full"
    o.berth_depots_done = bool(f.berth_depots_done)
    o.use_others, o.berth_operator = bool(f.use_others), f.berth_operator
    o.berth_leave_out = {k: list(v) for k, v in f.berth_leave_out.items()}
    o.berth_add = {k: list(v) for k, v in f.berth_add.items()}
    o.berth_notes = bool(f.berth_notes)
    o.berth_next = f.berth_next if f.berth_next in ("attune", "berths") else "attune"
    o.berth_split = bool(f.berth_split)
    o.berth_mark_acts, o.berth_act_colours = bool(f.berth_mark_acts), dict(f.berth_act_colours)
    o.berth_mark_splits, o.berth_split_all = bool(f.berth_mark_splits), bool(f.berth_split_all)
    o.berth_short_weeks, o.berth_split_files = bool(f.berth_short_weeks), bool(f.berth_split_files)
    o.berth_mark_rules, o.berth_rule_files = bool(f.berth_mark_rules), list(f.berth_rule_files)
    o.berth_cell_notes = [k for k in CELL_NOTES if k in f.berth_cell_notes]
    o.berth_only_changed = bool(f.berth_only_changed)
    o.berth_colour_key = bool(f.berth_colour_key)
    o.berth_period = f.berth_period.strip()
    o.berth_period_sheets = f.berth_period_sheets if f.berth_period_sheets in dict(PERIOD_SHEETS) else "whole"
    o.split_staggers = bool(f.split_staggers)
    o.split_operators = [k for k in SPLIT_OPERATORS if k in f.split_operators]
    o.split_tabs = [k for k in SPLIT_TABS if k in f.split_tabs]
    o.split_put_away = bool(f.split_put_away)
    o.merge_days = f.merge_days if f.merge_days in dict(MERGE_DAYS) else "neighbours"
    o.berth_calendar = bool(f.berth_calendar)
    o.next_operators = [k for k in SPLIT_OPERATORS if k in f.next_operators]
    o.cwn_tools = cwn_tools(f.cwn_tools)
    o.places = place_choices(f.places)
    util = o.mode in ("reorder", "station")
    o.original = _clean(f.util if util else f.original)
    o.updated = "" if util else _clean(f.updated)
    o.output_type = f.output_type
    o.colour = f.colour
    o.highlight_tabs, o.make_report, o.keep_links = f.highlight_tabs, f.make_report, f.keep_links
    o.only_changed = bool(f.only_changed)
    o.report_format = f.report_format if f.report_format in REPORT_FORMATS else "xlsx"
    o.ignore_spacing, o.count_diagrams = f.ignore_spacing, bool(f.count_diagrams)
    o.output_dir = _clean(f.output_dir)
    o.output_name = f.output_name.strip()
    o.days = list(f.days) if o.mode in DAY_MODES else []      # (days left from another task: none)
    o.categories = {k: dict(v) for k, v in f.categories.items()}
    for k in BOOK_KEYS:
        setattr(o, f"book_{k}", f.book.get(k, "").strip())
    o.book_group = f.book_group
    o.book_notes = [k for k, _w in BOOK_NOTES if k in f.book_notes]
    o.book_compare, o.book_earlier = bool(f.book_compare), _clean(f.book.get("earlier", ""))
    o.book_hidden_ops = list(f.book_hidden_ops)
    o.book_days = list(f.book_days)
    if f.other_files is not None:
        share_others(o, f.other_files)
    return o


def others_text(paths: Sequence[str]) -> str:
    """The other operators' files as one box shows them ('; ' between them)."""
    return "; ".join(paths)


def share_others(o: Options, paths: Sequence[str]) -> None:
    """The one list of other operators' files (Options.other_files) put in every box that shows it: each berthing
    task's 'Other operators' box and the station book's, so the engines read them as they always have."""
    from .stock_specs import OTHER_ROW
    o.other_files = list(dict.fromkeys(_clean(p) for p in paths if _clean(p)))
    text = others_text(o.other_files)
    files = {m: list(v) for m, v in o.berth_files.items()} if isinstance(o.berth_files, dict) else {}
    for mode, at in OTHER_ROW.items():
        row = files.setdefault(mode, [])
        row += [""] * (at + 1 - len(row))
        row[at] = text
    o.berth_files = files
    o.book_merge = text


def others_in_state(s: dict) -> Optional[List[str]]:
    """The other operators' files saved settings name for their own task (its 'Other operators' box, or the station
    book's), or None when the task takes none or names none: loading the settings puts them in the shared list."""
    from .stock_specs import OTHER_ROW
    mode = s.get("mode")
    text = ""
    if mode in OTHER_ROW:
        row = (s.get("berth_files") or {}).get(mode) if isinstance(s.get("berth_files"), dict) else None
        if isinstance(row, list) and len(row) > OTHER_ROW[mode] and isinstance(row[OTHER_ROW[mode]], str):
            text = row[OTHER_ROW[mode]]
    elif mode == "station" and isinstance(s.get("book_merge"), str):
        text = s["book_merge"]
    found = entries(text)
    return found or None


def run_options(o: Options) -> Options:
    """The Options a run is made with: its output folder is the page's own, else the one in Settings > General
    (Options.save_folder; blank is Downloads). The page's own folder (blank or not) is what is saved."""
    return dataclasses.replace(o, output_dir=o.save_folder(o.output_dir))


def saved_for_next_time(o: Options, before: Optional[Options] = None) -> Options:
    """What a run, or closing the window, saves as the settings to start with next time: the output name and the days
    are chosen afresh. The app's own sample files, and what was typed for them, are not the planner's: what `before`
    (the settings so far) holds in their place is kept."""
    o = dataclasses.replace(o, output_name="", days=[])
    return o if before is None else _without_samples(o, before)


# what is typed beside a task's files and is about them, so goes back with them after a sample run
_SAMPLE_TEXTS = {"berth_dated": ("berth_period",), "places": ("places",)}


def _without_samples(o: Options, before: Options) -> Options:
    from rstools.samplefill import any_sample
    keep: List[str] = []
    if any_sample([o.original, o.updated]):
        keep += ["original", "updated"]
        if o.mode == "station":
            keep += [f"book_{k}" for k in ("station", "platforms", "list", "timetable", "group")]
    if any_sample([o.book_earlier]):
        keep.append("book_earlier")
    files = {m: list(v) for m, v in o.berth_files.items()}
    was = before.berth_files if isinstance(before.berth_files, dict) else {}
    for mode, paths in files.items():
        if any_sample(paths):
            had = was.get(mode)
            files[mode] = list(had) if isinstance(had, list) else ["" for _p in paths]
            keep += _SAMPLE_TEXTS.get(mode, ())
    out = dataclasses.replace(o, berth_files=files, **{k: getattr(before, k) for k in keep})
    if any_sample(o.other_files or []):
        share_others(out, before.other_files or [])
    return out


def mode_of(o: Options) -> str:
    return o.mode if o.mode in MODES else "compare"


STOP_TIP = "Stop the run (Esc). Files already finished are kept; the one being made is not saved."


@dataclass(frozen=True)
class Layout:
    """What the tab shows for a task."""
    cards: frozenset            # 'compare', 'util', 'berth', 'categories', 'order', 'book', 'compare_options'
    orig_label: str
    upd_label: str
    util_label: str
    run_text: str
    run_card: str               # 'Run'
    out_card: str               # 'Output' (a station book's stations have a card of their own)
    colour: bool                # the highlight colour is shown
    swap: bool                  # 'Swap the two files' is shown
    drop_hint: str              # what the two comparison boxes take when dropped on
    days: bool = True           # 'Days to check' is shown (not for a batch: every day is checked)
    output_name: bool = True    # the output name can be typed (a batch names each pair after its files)
    stop_tip: str = STOP_TIP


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
           else {"batch": "Compare folders", "cumulative": "Add new round"}.get(mode, COMPARE_WORDS))
    return Layout(frozenset(cards),
                  "Earlier comparison CWN:" if mode == "cumulative" else "Original CWN folder:" if batch
                  else "Original CWN:",
                  "Updated CWN folder:" if batch else "Updated CWN:",
                  "Attune XML:" if station else "CWN:",
                  run, "Run", "Output",
                  not single or mode in ("berth_round", "berth_compare"),
                  mode not in ("cumulative", "batch"),
                  "Drop a folder here" if batch else "Drop a file here",
                  days=not single and not batch, output_name=not batch,
                  stop_tip=("Stop the run (Esc). The pairs already compared are kept; the others are not compared."
                            if batch else STOP_TIP))


# ------------------------------------------------------------------------------------------------- the page's columns
# what a BerthCard names that is not in the Options card: the task's file boxes and the tick under them
IN_INPUT_CARD = ("rows", "use_others")


def options_shown(mode: str, operator: str = "SNGX") -> bool:
    """The task has choices of its own (the Options card): a comparison's output, the order of day variants, any
    choice a berthing task has apart from its file boxes (every one BerthCard names, so a choice added there cannot
    be left in a hidden card); platform checks, other operators' trains and the STP macro workbook have none, and a
    station book's choices are in its Stations card."""
    if mode in BERTH_MODES:
        card = berth_card(mode, operator)
        return any(getattr(card, f.name) for f in dataclasses.fields(card) if f.name not in IN_INPUT_CARD)
    return mode != "station"


def columns(mode: str, operator: str = "SNGX"):
    """(left, right): the cards in each column, top to bottom. Every task has its input, then its options, then the
    output on the left, and its lists and tables (a comparison's change types, a station book's stations) on the
    right. A comparison's output is above its change types (one line until they are opened), so the whole task shows
    without scrolling at the default window size (UI-25). A task with no list or table has its options on the right,
    so neither column is left empty; a task with neither shows one column (right empty)."""
    look = layout(mode)
    right = [c for c in ("book", "categories") if c in look.cards]
    options = ["options"] if options_shown(mode, operator) else []
    if "categories" in right:
        return ("input", *options), ("output", *right)
    if right:
        return ("input", *options, "output"), tuple(right)
    return ("input", "output"), tuple(options)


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


# each task's short name, for its result and notification ('<name> finished': tpt_qt.widgets.finish_title)
TASK_NAMES = {"compare": "CWN comparison", "batch": "Folder comparison", "cumulative": "New round",
              "reorder": "Day variants in order", "station": "Station working book",
              "berth_make": "Berthing chart", "berth_dated": "Berthing chart for dates",
              "berth_next": "Next-day diagram numbers",
              "berth_blank": "Blank berthing chart",
              "berth_round": "Round of changes", "berth_compare": "Berthing chart comparison",
              "work_berth": "Berthing arrangements",
              "work_check": "Platform workings check",
              "add_others": "Other operators' trains", "date_check": "Date splits check",
              "cwn_build": "CWN from the XML", "cwn_check": "CWN check",
              "cwn_periods": "Combined CWNs", "stp_macro": "STP macro workbook",
              "merges": "Merge check", "places": "Trains at locations"}


def task_name(mode: str) -> str:
    """The task as a short name for messages, e.g. 'Berthing chart' ('Berthing chart finished')."""
    return TASK_NAMES.get(mode, "Stock Tools")


def berth_status(mode: str) -> str:
    return ("Working on the platform workings..." if mode == "work_berth"
            else "Checking the platform workings..." if mode == "work_check"
            else "Working out the next-day diagram numbers..." if mode == "berth_next"
            else "Making the CWN from the XML..." if mode == "cwn_build"
            else "Combining the periods..." if mode == "cwn_periods"
            else "Checking the CWN against the XML..." if mode == "cwn_check"
            else "Checking the date splits..." if mode == "date_check"
            else "Checking for merges..." if mode == "merges"
            else "Listing the trains..." if mode == "places"
            else "Making the workbook with Excel. This takes up to a minute..." if mode == "stp_macro"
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
            return "[operator] [timetable] Station Working Book – [each station]"
        from rstools.book_operators import BOOK_OPERATORS
        operator = BOOK_OPERATORS[f.book_group][0]
        return (f"{operator + ' ' if operator else ''}{v['timetable'] + ' ' if v['timetable'] else ''}"
                f"Station Working Book – {v['station'] or v['list'] or '[station]'}")
    if mode in BERTH_MODES:
        from rstools.berthing.names import default_name as berth_name
        from rstools.fsutil import split_paths
        files = [_clean(p) for p in f.berth_files.get(mode, [])] + [""] * 4
        issue, op = f.berth_issue.strip(), f.berth_operator
        if mode == "berth_make":
            return berth_name("make", split_paths(files[0]), op, issue, "[timetable]")
        if mode == "berth_next":
            return berth_name("next", [], timetable="[timetable]")
        if mode == "berth_dated":
            try:
                first, last = period_dates(f.berth_period)
            except ValueError:
                first = last = None
            return (f"Berthing Chart {first:%d.%m.%y}-{last:%d.%m.%y}" if first and last
                    else "Berthing Chart [first night]-[last night]") + (f" {issue}" if issue else "")
        if mode == "berth_blank":
            return berth_name("blank", [], op, issue, "[timetable]" if files[0] else f.berth_timetable.strip())
        if mode == "berth_round":
            return berth_name("round", files[:1], issue=issue)
        if mode == "work_berth":
            from .workings_berthing import default_stem
            return default_stem(files[0])
        if mode == "stp_macro":
            from rstools.stpmacro import NAME as MACRO_NAME
            return MACRO_NAME
        if mode == "work_check":
            from .workings_check import default_stem as check_stem
            return check_stem(files[0])
        if mode == "add_others":
            from .other_trains import default_stem as others_stem
            return others_stem(files[0])
        if mode == "cwn_check":
            from .xmlcheck import default_stem as cwn_check_stem
            return cwn_check_stem(files[0] or "[CWN]")
        if mode == "cwn_build":
            from .fromxml import default_stem as build_stem
            return build_stem(files[0], str(cwn_tools(f.cwn_tools)["days"])) if files[0] else \
                "[timetable] – SX CWN"
        if mode == "cwn_periods" and own_tabs(f.cwn_tools):
            from .datesplit import default_stem as split_stem
            return split_stem(files[0])
        if mode == "cwn_periods":
            return "[first period] – with [later periods]"
        if mode == "date_check":
            from rstools.berthing.splitcheck import default_name as check_name
            return check_name("[timetable]")
        if mode == "places":
            from rstools.placelist import default_name as places_name
            from rstools.timetable.choices import places_query
            try:
                return places_name(places_query(places_state(f.places, files)))
            except ValueError:
                return "Trains – [locations] – [dates]"
        if mode == "merges":
            from rstools.statspack.merges import default_name as merges_name
            return merges_name(files[0] or "[XML]")
        if not files[0] and not files[1]:
            return "[today's date] [original] vs [updated]"     # (no charts yet: the parts, not the date alone)
        return berth_name("compare", files[:2])
    if mode == "reorder":
        from .reorder import default_stem as reorder_stem
        return reorder_stem(_clean(f.util), f.variant_order == "time", bool(f.merge_variants))
    if mode == "batch":
        return "[today's date] [original] vs [updated], for each pair"
    if not _clean(f.original) and not _clean(f.updated):
        return "[today's date] [original] vs [updated]"     # (no files yet: the parts, not the date alone)
    from .options import default_name
    return default_name(_clean(f.original), _clean(f.updated))


def pairs_text(found) -> str:
    """The pairs two folders give (listed under them for a batch), or how to choose them (found None), or why they
    cannot be paired (found a message)."""
    import os
    from rstools.naming import plural
    if found is None:
        return ("Choose the two folders. Each updated CWN is paired with the original of the same (or most similar) "
                "name.")
    if isinstance(found, str):                     # the folders cannot be paired (e.g. the same folder)
        return found
    pairs, left, right = found
    text = f"{plural(len(pairs), 'pair')} found"
    if pairs:
        text += ": " + "; ".join(f"{os.path.basename(o)} > {os.path.basename(u)}" for o, u in pairs[:4])
        text += " ..." if len(pairs) > 4 else ""
    if left or right:
        text += f". Not paired: {plural(len(left), 'original')}, {len(right)} updated."
    return text


def _names(paths: Sequence[str]) -> List[str]:
    import os
    return [os.path.basename(p) for p in paths]


def pairing_lines(pairs, left, right) -> List[str]:
    """The log's account of a batch's pairing, written as it starts: every pair, then any file left unpaired (a
    Warning: line, which the log marks)."""
    from rstools.naming import plural
    lines = [f"{plural(len(pairs), 'pair').capitalize()} of CWNs found by file name:"]
    lines += [f"  {a} > {b}" for a, b in zip(_names([p[0] for p in pairs]), _names([p[1] for p in pairs]))]
    if left:
        lines.append(f"Warning: Original CWNs not paired (left out): {', '.join(_names(left))}")
    if right:
        lines.append(f"Warning: Updated CWNs not paired (left out): {', '.join(_names(right))}")
    return lines


PAIRS_SHOWN = 4                # pairs named in the result bar (all of them are in the log)
UNPAIRED_SHOWN = 8


def pairing_note(pairs, left, right) -> str:
    """The pairing said in the result bar after a batch (no question before it): the pairs, then any file left
    unpaired; the log lists every one."""
    from rstools.naming import plural
    shown = [f"{a} > {b}" for a, b in zip(_names([p[0] for p in pairs[:PAIRS_SHOWN]]),
                                           _names([p[1] for p in pairs[:PAIRS_SHOWN]]))]
    text = f"Paired by file name: {'; '.join(shown)}"
    text += f" and {plural(len(pairs) - PAIRS_SHOWN, 'other pair')}." if len(pairs) > PAIRS_SHOWN else "."
    unpaired = _names(list(left) + list(right))
    if unpaired:
        text += (f" Not paired, so not compared: {', '.join(unpaired[:UNPAIRED_SHOWN])}"
                 + (f" and {plural(len(unpaired) - UNPAIRED_SHOWN, 'other file')}" if len(unpaired) > UNPAIRED_SHOWN
                    else "") + ".")
    return text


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
        return set(), ("The CWNs' days could not be read, so every day will be checked." if unread
                       else "Choose the CWNs to pick which days to check."), cache
    from .days import label
    note = f"The CWNs cover {label(days)}" + (" (from the day codes)." if assumed else ".")
    note += " Untick days to check and output only the trains running on the ticked days."
    if unread:
        note += f" Not read: {', '.join(unread)}."
    return days, note, cache


def pick_offered(days, test) -> bool:
    """A quick pick under the days (All, Weekdays, Weekend, None) is offered when the days are known and it would
    tick one of them (None always: it clears them); Weekend on a weekday CWN is not."""
    return bool(days) and (not any(test(d) for d in range(7)) or any(test(d) for d in days))


def chosen_days(available: set, ticked: set) -> List[int]:
    """Ticked days, or [] when every available day is ticked (no filter)."""
    if not available:
        return []
    ticked = set(ticked) & set(available)
    return [] if ticked == set(available) else sorted(ticked)


def categories_summary(values: Dict[str, Dict[str, bool]], highlight_only: bool = False) -> str:
    """The folded 'Changes to include' card's line: 'All changes', or how many change types are shown in the CWN,
    how many in the report when that differs, and how many are shown without their previous values (not counted
    when the output highlights changes only: it shows no previous values at all)."""
    from .stock_specs import HAS_OLD
    keys = list(HAS_OLD)
    total = len(keys)

    def on(key: str, what: str) -> bool:
        return bool(values.get(key, {}).get(what, True))
    shown = sum(on(k, "cwn") for k in keys)
    reported = sum(on(k, "report") for k in keys)
    bare = 0 if highlight_only else sum(on(k, "cwn") and HAS_OLD[k] and not on(k, "show_old") for k in keys)
    if shown == reported == total and not bare:
        return "All changes"
    if not shown and not reported:
        return "No changes: every change type is switched off"
    parts = [f"{shown} of {total} shown"]
    if reported != shown:
        parts.append(f"{reported} in the report")
    if bare:
        parts.append(f"{bare} without previous values")
    return ", ".join(parts)


# ------------------------------------------------------------------------------------------------- berthing card
@dataclass(frozen=True)
class BerthCard:
    """What the berthing card shows for a task: the indexes of its file boxes shown (a TLGN chart is laid out from
    the XML, so its layout box is not), and whether each option is."""
    rows: tuple
    issue: bool
    edit_sets: bool
    counts: bool
    timetable: bool
    use_others: bool
    operator: bool
    notes: bool
    summary: bool
    next_day: bool = False       # where next-day workings come from (and Road ends...)
    split: bool = False          # Split tabs by date
    name_splits: bool = False    # Name the date splits...
    marks: bool = False          # Highlight units missing an activity, Highlight what each date split changes
    rules: bool = False          # Berthing rules... (and, on a chart, Highlight units that break a berthing rule)
    parts: bool = False          # Show short weeks and small splits, Save each date split as its own file
    cell_notes: bool = False     # Notes on each cell (4.37.26): unit numbers, activities, trains in and out
    only_changed: bool = False   # Highlight only what changed (4.37.26)
    split_report: bool = False   # Show staggered changes as their own part, Operators (the date splits report)
    calendar: bool = False       # Add a calendar of the date splits (4.37.31)
    next_ops: bool = False       # the next-day list's Operators (4.37.31)
    colour_key: bool = False     # Add a colour key to each sheet (4.45.1)
    cwn_build: bool = False      # the CWN from the XML's days (4.48.0)
    periods: bool = False        # the CWNs by period's layout and choices (4.48.0)
    dated: bool = False          # a dated chart's nights and sheets (4.60.0)
    merges: bool = False         # the merge check's day groups and Operators (moved from the Stats Pack in 5.0.8)
    places: bool = False         # the trains at locations' choices (moved from Timing Tools in 5.0.8)
    acts: bool = False           # (5.0.0) Highlight units missing an activity / that break a berthing rule, and
                                 # Berthing rules..., without the date splits' highlights (a dated chart)
    maint: bool = False          # Show MAINT units (18 Dec 2026: left off unless asked for)
    box_rows: bool = False       # (5.0.21) Rows for each berth: as built, to its capacity, or to the units shown
    own: bool = False            # the periods on the CWN's own tabs: the highlight colour, not the comparison's choices


SPLIT_OPERATORS = ("SNGX", "TLGN", "Other")         # the date splits report's operator choice (model.operator_of)
# the tabs the date splits report may add (rstools.berthing.splitcheck.TABS), with their names in the window
SPLIT_TABS = {"trains": "Train changes", "crew": "Crew", "stations": "Stations and platforms",
              "stock": "Stock and stabling", "calendar": "Calendar", "groups": "Service groups"}


def own_tabs(tools) -> bool:
    """Whether the periods are laid out on the CWN's own tabs (each date split's diagrams in place)."""
    return cwn_tools(tools)["layout"] == OWN_TABS


def task_key(mode: str, tools) -> str:
    """The task as the Timetable line's lists name it (rstools.ttfill, samplefill): the CWN's own tabs take other
    files than the layouts that compare periods."""
    return f"{mode}:{OWN_TABS}" if mode == "cwn_periods" and own_tabs(tools) else mode


def berth_card(mode: str, operator: str, tools=None) -> BerthCard:
    """`tools`: the CWN tools' choices (cwn_tools), whose layout decides what combining periods shows."""
    from .stock_specs import LAYOUT_ROW
    rows = list(range(len(BERTH_MODES[mode][1]))) if mode in BERTH_MODES else []
    if mode in LAYOUT_ROW and operator != "SNGX":
        rows.remove(LAYOUT_ROW[mode])
    own = mode == "cwn_periods" and own_tabs(tools)
    if mode == "cwn_periods":
        rows = list(period_rows(cwn_tools(tools)["layout"]))
    chart = mode in ("berth_make", "berth_round", "berth_blank", "berth_dated")
    files_only = ("work_berth", "work_check", "add_others", "date_check", "cwn_build", "cwn_check", "cwn_periods",
                  "stp_macro", "merges", "places")
    return BerthCard(tuple(rows), chart, mode not in files_only,
                     mode not in files_only + ("berth_blank", "berth_next"), mode == "berth_blank",
                     mode in ("berth_make", "berth_round", "work_berth", "berth_dated"),
                     mode in ("berth_make", "berth_blank", "berth_dated"), chart,
                     mode in ("berth_make", "berth_round", "berth_blank", "berth_compare", "berth_dated"),
                     mode in ("berth_make", "berth_round", "berth_next"), mode in ("berth_make", "berth_next"),
                     mode in ("berth_make", "berth_next", "date_check") or own, mode == "berth_make",
                     mode in ("berth_make", "berth_next"), mode in ("berth_make", "berth_next") or own,
                     mode in ("berth_make", "berth_round", "berth_next", "work_berth", "berth_dated"),
                     mode in ("berth_make", "berth_round", "berth_compare") or own,
                     mode == "date_check", calendar=mode == "berth_make" or own, next_ops=mode == "berth_next",
                     colour_key=mode in ("berth_make", "berth_round", "berth_compare"),
                     cwn_build=mode == "cwn_build", periods=mode == "cwn_periods", dated=mode == "berth_dated",
                     acts=mode == "berth_dated", merges=mode == "merges", places=mode == "places",
                     maint=mode in ("berth_make", "berth_round", "berth_dated"),
                     box_rows=mode in ("berth_make", "berth_dated"), own=own)


# the CWN tools' choices (4.48.0), kept in one setting: key -> default
CWN_TOOLS = {"days": "SX", "layout": "merged", "only": False, "whole": False, "mark": True, "short": False,
             "diagrams": True, "order": False, "all": False, "names": ""}


def cwn_tools(saved) -> Dict[str, object]:
    """The CWN tools' choices from a setting: each key of CWN_TOOLS, of its type, else its default."""
    got = saved if isinstance(saved, dict) else {}
    out: Dict[str, object] = {}
    for k, default in CWN_TOOLS.items():
        v = got.get(k, default)
        out[k] = v if type(v) is type(default) else default
    if out["days"] not in ("SX", "SO", "SU"):
        out["days"] = "SX"
    if out["layout"] not in dict(PERIOD_LAYOUTS):
        out["layout"] = "merged"
    return out


# the trains at locations' choices (moved from Timing Tools in 5.0.8), kept in one setting: key -> default
PLACES = {"places": "", "d1": "", "d2": "", "cdate": "", "days": "0123456", "show": "calls,stops,passes,ecs",
          "ops": "", "real": "none"}


def place_choices(saved) -> Dict[str, str]:
    """The trains at locations' choices from a setting: each key of PLACES, as text, else its default."""
    from rstools.timetable.choices import PL_REAL, PL_SHOW
    got = saved if isinstance(saved, dict) else {}
    out = {k: (got[k] if isinstance(got.get(k), str) else default) for k, default in PLACES.items()}
    out["days"] = "".join(sorted(set(d for d in out["days"] if d in "0123456")))
    out["show"] = ",".join(k for k, _t in PL_SHOW if k in out["show"].split(","))
    ops = {o.strip().upper() for o in out["ops"].split(",")}      # (as delay_operators, without the Stats Pack)
    out["ops"] = ",".join(o for o in SPLIT_OPERATORS if o.upper() in ops)
    if out["real"] not in dict(PL_REAL):
        out["real"] = "none"
    return out


def earlier_places() -> Tuple[Dict[str, str], List[str]]:
    """The trains at locations' choices and its two boxes as Timing Tools kept them in timetable.json before 5.0.8,
    for a copy that has none on Stock Tools yet (({}, []) when there are none or the file cannot be read)."""
    from rstools.fsutil import read_json
    from rstools.timetable.choices import settings_path
    try:
        got = read_json(settings_path(), "SETTINGS_MAX_BYTES")
    except (OSError, ValueError, TypeError):
        return {}, []
    if not isinstance(got, dict):
        return {}, []
    choices = {k[3:]: v for k, v in got.items() if k.startswith("pl_") and k[3:] in PLACES and isinstance(v, str)}
    files = [v if isinstance(v, str) else "" for v in (got.get("pl_files"), got.get("pl_compare"))]
    return choices, (files if any(files) else [])


def places_state(saved, files: Sequence[str]) -> Dict[str, str]:
    """The choices and the task's two boxes as rstools.timetable.choices.places_query and places_problem read them."""
    got, boxes = place_choices(saved), list(files) + ["", ""]
    return {"pl_files": boxes[0], "pl_compare": boxes[1], **{f"pl_{k}": v for k, v in got.items()}}


def places_text(leave_out: Sequence[str], add: Sequence[str]) -> str:
    """The line under 'Locations on this chart...': what is left out and added."""
    parts = ([f"{len(leave_out)} left out"] if leave_out else []) + ([f"{len(add)} added"] if add else [])
    return "Locations: " + (", ".join(parts) if parts else "the usual set")


# ------------------------------------------------------------------------------------------------- station book
def entries(text: str) -> List[str]:
    """The entries of a ';'-separated list (stations, or files), in order."""
    return [e.strip() for e in text.split(";") if e.strip()]


def add_station(stations: str, station: str, platforms: str) -> str:
    """The list of books to make with a station (and any platforms) added once."""
    station = station.strip()
    if not station:
        return stations
    plats = platforms.strip().replace(";", ",")            # ';' separates the stations
    entry = station + (f" [{plats}]" if plats else "")
    current = entries(stations)
    if entry not in current:
        current.append(entry)
    return "; ".join(current)


NOT_BOOK_XML = ("This is not an XML or VPT file. Choose the Attune XML (.xml) the book is made from, or a VPT "
                "(.vpt: no stock column).")


def book_xml_problem(error: str) -> str:
    """Why the station book's XML could not be read, said once (the reader's own message may already say so)."""
    error = error.strip()
    if error.startswith("The XML") or " could not be " in error:
        return error
    return f"The XML could not be read: {error} Check it is an Attune XML, then choose it again."


def book_note(stations: Sequence[str], days: Sequence[int], vpt: bool = False) -> str:
    """What the XML read for a station book holds: its stations, and the days it has no unit diagrams for."""
    from rstools.days import DAY_NAMES
    from rstools.naming import plural
    missing = [DAY_NAMES[d] for d in range(7) if d not in days]
    if vpt:
        return (f"{plural(len(stations), 'station')} in the VPT. A VPT has no unit diagrams, so the book has no "
                "stock or inward workings: choose the Attune XML for those.")
    return f"{plural(len(stations), 'station')} in the XML. " + (
        "It has unit diagrams for every day." if not missing else
        "It has no unit diagrams for " + ", ".join(missing) + ", so stock and inward workings will be "
        "missing on those days. Export the XML with every day's unit diagrams.")


def services_default(group: str) -> str:
    from rstools.book_operators import BOOK_OPERATORS
    return BOOK_OPERATORS.get(group, ("", ""))[1]


def is_services_default(text: str) -> bool:
    """A services line that is one operator's own: it follows the operator chosen, so it is cleared."""
    from rstools.book_operators import BOOK_OPERATORS
    return text.strip() in {v[1] for v in BOOK_OPERATORS.values() if v[1]}


def ops_text(ops: Sequence[str], hidden: Sequence[str]) -> str:
    """'Operators shown': all, some or none of the operators found in the other operators' files."""
    shown = [op for op in ops if op not in hidden]
    if not ops:
        text = "(none added)"
    elif len(shown) == len(ops):
        text = "All: " + ", ".join(shown)
    else:
        text = ", ".join(shown) if shown else "None"
    return text if len(text) <= 60 else text[:57] + "..."


def shown_operators(ops: Sequence[str], hidden: Sequence[str]) -> Optional[List[str]]:
    """The merged operators to show (None: all of them, including any not read yet)."""
    if not any(op in hidden for op in ops):
        return None
    return [op for op in ops if op not in hidden]


# ------------------------------------------------------------------------------------------------- saved state
def fields_from(o: Options) -> Fields:
    """The boxes as saved settings fill them: a task, output type, format or order that is not one the tab has is
    the default, and a services line that is an operator's own is left blank (it follows the operator)."""
    from .stock_specs import BERTH_MODES as _BM, HAS_OLD
    util = mode_of(o) in ("reorder", "station")
    berth_files = {}
    for mode, spec in _BM.items():
        saved = o.berth_files.get(mode) if isinstance(o.berth_files, dict) else None
        berth_files[mode] = [saved[i] if isinstance(saved, list) and i < len(saved) and isinstance(saved[i], str)
                             else "" for i in range(len(spec[1]))]
    book = {k: getattr(o, f"book_{k}", "") or "" for k in BOOK_KEYS}
    others = [p for p in (o.other_files or []) if isinstance(p, str)]
    from .stock_specs import OTHER_ROW
    for mode, at in OTHER_ROW.items():
        berth_files[mode][at] = others_text(others)
    book["merge"] = others_text(others)
    places = o.places if isinstance(o.places, dict) else {}
    if not places:                     # (none saved here yet: those kept on Timing Tools before the move, once)
        places, earlier_files = earlier_places()
        if earlier_files and not any(berth_files["places"]):
            berth_files["places"] = earlier_files[:len(berth_files["places"])]
    if is_services_default(book["services"]):
        book["services"] = ""
    cats = {k: {w: (o.cat(k, w) if w != "show_old" or HAS_OLD[k] else True) for w in ("cwn", "show_old", "report")}
            for k in HAS_OLD}
    return Fields(mode=mode_of(o), original="" if util else o.original, updated="" if util else o.updated,
                  util=o.original if util else "", variant_order=o.variant_order if o.variant_order in ("day", "time")
                  else "day", merge_variants=bool(o.merge_variants), merge_diagrams=bool(o.merge_diagrams),
                  merge_berths=bool(o.merge_berths), merge_berth_diagrams=bool(o.merge_berth_diagrams),
                  berth_files=berth_files, berth_issue=o.berth_issue, berth_timetable=o.berth_timetable,
                  berth_dates=o.berth_dates,
                  berth_counts=bool(o.berth_counts), berth_summary=bool(o.berth_summary),
                  berth_maint=bool(o.berth_maint),
                  berth_box_rows=o.berth_box_rows if o.berth_box_rows in dict(BOX_ROWS) else "full",
                  berth_depots_done=bool(o.berth_depots_done),
                  use_others=bool(o.use_others), berth_operator=o.berth_operator,
                  berth_leave_out={k: list(v) for k, v in o.berth_leave_out.items()},
                  berth_add={k: list(v) for k, v in o.berth_add.items()}, berth_notes=bool(o.berth_notes),
                  berth_next=o.berth_next if o.berth_next in ("attune", "berths") else "attune",
                  berth_split=bool(o.berth_split), berth_mark_acts=bool(o.berth_mark_acts),
                  berth_act_colours=dict(o.berth_act_colours), berth_mark_splits=bool(o.berth_mark_splits),
                  berth_split_all=bool(o.berth_split_all), berth_mark_rules=bool(o.berth_mark_rules),
                  berth_short_weeks=bool(o.berth_short_weeks), berth_split_files=bool(o.berth_split_files),
                  berth_rule_files=list(o.berth_rule_files),
                  berth_cell_notes=[k for k in CELL_NOTES if k in (o.berth_cell_notes or [])],
                  berth_only_changed=bool(o.berth_only_changed),
                  berth_colour_key=bool(o.berth_colour_key), split_staggers=bool(o.split_staggers),
                  berth_period=o.berth_period or "",
                  berth_period_sheets=(o.berth_period_sheets if o.berth_period_sheets in dict(PERIOD_SHEETS)
                                       else "whole"),
                  split_operators=[k for k in SPLIT_OPERATORS if k in (o.split_operators or [])],
                  split_tabs=[k for k in SPLIT_TABS if k in (o.split_tabs or [])],
                  split_put_away=bool(o.split_put_away),
                  merge_days=o.merge_days if o.merge_days in dict(MERGE_DAYS) else "neighbours",
                  berth_calendar=bool(o.berth_calendar),
                  next_operators=[k for k in SPLIT_OPERATORS if k in (o.next_operators or [])],
                  cwn_tools=cwn_tools(o.cwn_tools), places=place_choices(places),
                  output_type=o.output_type if o.output_type in ("full", "highlight", "acwn") else "full",
                  colour=o.colour, highlight_tabs=o.highlight_tabs, make_report=o.make_report,
                  only_changed=bool(o.only_changed),
                  keep_links=o.keep_links, report_format=o.report_format if o.report_format in REPORT_FORMATS
                  else "xlsx", ignore_spacing=o.ignore_spacing, count_diagrams=bool(o.count_diagrams),
                  output_dir=o.output_dir,
                  output_name=o.output_name, days=list(o.days), categories=cats, book=book,
                  book_group=o.book_group if o.book_group in dict(BOOK_GROUPS) else BOOK_GROUPS[0][0],
                  book_hidden_ops=[x for x in (o.book_hidden_ops or []) if isinstance(x, str)],
                  book_notes=[k for k, _w in BOOK_NOTES if k in (o.book_notes or [])],
                  book_compare=o.book_compare is True,
                  book_days=[x for x in (o.book_days or []) if isinstance(x, str)],
                  other_files=others)


def state_of(o: Options) -> dict:
    """The tab's saved settings (Saved settings): Stock Tools' own options only."""
    return {k: v for k, v in dataclasses.asdict(o).items() if k in STOCK_KEYS}


def options_from_state(s: dict, current: Options) -> Options:
    """Saved settings back as Options: Stock Tools' own options from `s` (a value of the wrong type is left at the
    default), every other setting the current one. Settings saved before 4.35.4 also held other tools' options:
    those are not put back."""
    s = carried_over(s)
    defaults = Options()
    o = dataclasses.replace(current, **{k: getattr(defaults, k) for k in STOCK_KEYS})
    for k, v in s.items():
        if k in STOCK_KEYS and k != "categories" and isinstance(v, type(getattr(defaults, k))):
            setattr(o, k, v)
    o.clean(s.get("categories"))       # checked as settings.json is: a state can be damaged or edited by hand
    named = others_in_state(s)
    if named is not None:              # (the other operators' files it was saved with join the shared list)
        o.other_files = named
    return o


def files_in_state(s: dict) -> List[str]:
    """The files saved settings name (checked before 'Load and run')."""
    s = carried_over(s)
    if s.get("mode") in BERTH_MODES:
        files = (s.get("berth_files") or {}).get(s["mode"]) or []
        if s["mode"] == "cwn_periods":
            used = period_rows(cwn_tools(s.get("cwn_tools"))["layout"])
            files = [f for i, f in enumerate(files) if i in used]
        return [p.strip() for f in files if isinstance(f, str) for p in f.split(";") if p.strip()]
    if s.get("mode") in ("reorder", "station"):
        return [s["original"]] if s.get("original") else []
    return [p for p in (s.get("original", ""), s.get("updated", "")) if p]


def _typed_date(text: str, example: str):
    """A date typed as dd/mm/yyyy (or dd/mm/yy). Raises ValueError with words to show."""
    from rstools.statspack.period import PeriodError, parse_date
    try:
        return parse_date(text)
    except PeriodError:
        raise ValueError(f"'{text}' is not a date: type it as dd/mm/yyyy, e.g. {example}.") from None


def period_dates(text: str):
    """A dated berthing chart's nights, typed as '04/06/2027 to 17/06/2027' (or one date for one night), as
    (first, last) dates. Raises ValueError with words to show."""
    import re as _re
    text = (text or "").strip()
    if not text:
        raise ValueError("Type the nights to show, the first and last, e.g. 04/06/2027 to 17/06/2027.")
    parts = [p.strip() for p in _re.split(r"\s+to\s+|\s*[–-]\s*(?=\d{1,2}/)", text) if p.strip()]
    if len(parts) > 2:
        raise ValueError("Type the nights as the first and last, e.g. 04/06/2027 to 17/06/2027.")
    got = [_typed_date(part, "04/06/2027") for part in parts]
    first, last = got[0], got[-1]
    if last < first:
        from rstools.fsutil import DATES_WRONG_WAY
        raise ValueError(DATES_WRONG_WAY)
    from rstools.berthing.dated import MOST_NIGHTS
    if (last - first).days + 1 > MOST_NIGHTS:
        raise ValueError(f"Choose {MOST_NIGHTS} nights or fewer.")
    return first, last


def cover_dates(text: str) -> Tuple[str, str]:
    """A blank berthing chart's dates on the cover, typed as '17/05/2027 to 11/12/2027' (or with a dash between),
    as ISO dates for rstools.berthing.engine.blank: ('', '') when blank. Raises ValueError with words to show."""
    import re as _re
    text = (text or "").strip()
    if not text:
        return "", ""
    parts = [p.strip() for p in _re.split(r"\s+to\s+|\s*[–-]\s*(?=\d{1,2}/)", text) if p.strip()]
    if len(parts) != 2:
        raise ValueError("Type the dates on the cover as the first and last, e.g. 17/05/2027 to 11/12/2027.")
    got = [_typed_date(part, "17/05/2027") for part in parts]
    if got[1] < got[0]:
        from rstools.fsutil import DATES_WRONG_WAY
        raise ValueError(DATES_WRONG_WAY)
    return got[0].isoformat(), got[1].isoformat()
