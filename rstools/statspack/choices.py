"""The Stats Pack tab's rules, used by the window (tpt_qt.statspack): its tasks and the boxes each one needs, which
cards and choices it shows, the output name hint, where dropped files go, reading the XML and TRENT prints for their
fleets and days, the fleet list, the notes, the settings (statspack.json and saved settings), the checks before a run
and the run's options for engine.run_task.

No window code: every function takes and returns plain values (a state dict, as get_state gives)."""
from __future__ import annotations

import os
from collections import Counter
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Sequence, Tuple

from rstools.run_texts import to_heed
from rstools.days import DAYS, DAY_NAMES
from rstools.fsutil import DATES_WRONG_WAY, no_file, same_file, split_paths
from rstools.naming import file_label

from .labels import OUTPUTS, UNIT_REPORTS
from .model import MAINT, OPERATOR_DEPOTS, OPERATORS, OTHER
from rstools.filetypes import KINDS

# the name each task's output gets when the name box is left blank, before its files are chosen, with [the parts
# the files fill in]
NAME_EXAMPLES = {"create": "Stats pack for [timetable]", "mileage": "[timetable] Mileage [period]",
                 "plans": "[first plan] vs [second plan]", "packs": "[first pack] vs [second pack]",
                 "units": "Unit report for [timetable]", "seats": "Capacity [service group or journey] [timetable]",
                 "units_compare": "Unit report [first plan] vs [second plan]",
                 "seats_compare": "Capacity [service group or journey] [timetable] compared",
                 "summary": "Timetable summary – [XML]", "summaries": "Timetable summary – [first XML] vs [second XML]"}
EXT = {"xml": (".xml",), "trent": (".docx",), "pack": (".xlsx", ".xlsm"),    # (a pack saved with macros too)
       "loadings": (".xlsx", ".xlsm"), "consists": (".log.gz", ".log", ".gz")}
EXTRAS = ("loadings", "consists")        # the optional files of the capacity report (PTAC: the unit reports too)
EXTRA_LABELS = {"loadings": "GTR loadings", "consists": "PTAC archive"}
MODES = {"create": ("Create a stats pack", "Create stats pack"),
         "plans": ("Compare the stats packs of two plans", "Compare plans"),
         "packs": ("Compare two stats pack files you already have", "Compare stats packs"),
         "mileage": ("Create mileage for a period", "Create mileage"),
         "units": ("Create unit reports", "Create unit reports"),
         "seats": ("Create a capacity report", "Create capacity report"),
         "units_compare": ("Compare the unit reports of two plans", "Compare unit reports"),
         "seats_compare": ("Compare the capacity reports of two plans", "Compare capacity reports"),
         "summary": ("Create a timetable summary", "Create timetable summary"),
         "summaries": ("Compare two timetable summaries", "Compare timetable summaries")}
# (18 Dec 2026) what a task's short name leaves out, shown when the pointer rests on it in the task list
TASK_TIPS = {"mileage": "The whole timetable, a month, a rail period or any dates.",
             "units": "Washes and CETs, depot returns and swaps, captive units, fuel and diagrams run.",
             "seats": "By service group, corridor or station to station.",
             "summary": "Service groups, trains per hour, diagrams and stock.",
             "summaries": "What changed in the passenger timetable.",
             "plans": "Makes both stats packs (an Attune XML and TRENT unit prints each) and compares them.",
             "packs": "Two stats packs already made, by this app or by TRACS-RS."}

TASK_GROUPS = [("Stats packs", [(m, MODES[m][0]) for m in ("create", "mileage", "plans", "packs")]),
               ("Reports", [(m, MODES[m][0]) for m in ("units", "seats", "units_compare", "seats_compare")]),
               ("Timetable summaries", [(m, MODES[m][0]) for m in ("summary", "summaries")])]
FILES = {"create": [("xml_a", "Attune XML:"), ("trent_a", "TRENT unit prints:")],
         "plans": [("xml_a", "Original Attune XML:"), ("trent_a", "Original TRENT unit prints:"),
                   ("xml_b", "Updated Attune XML:"), ("trent_b", "Updated TRENT unit prints:")],
         "packs": [("pack_a", "Original stats pack:"), ("pack_b", "Updated stats pack:")],
         "mileage": [("xml_a", "Attune XML:"), ("trent_a", "TRENT unit prints:")],
         "units": [("xml_a", "Attune XML (optional):"), ("trent_a", "TRENT unit prints:")],
         "seats": [("xml_a", "Attune XML:"), ("trent_a", "TRENT unit prints:")],
         "units_compare": [("xml_a", "Original Attune XML:"), ("trent_a", "Original TRENT unit prints:"),
                           ("xml_b", "Updated Attune XML:"), ("trent_b", "Updated TRENT unit prints:")],
         "seats_compare": [("xml_a", "Original Attune XML:"), ("trent_a", "Original TRENT unit prints:"),
                           ("xml_b", "Updated Attune XML:"), ("trent_b", "Updated TRENT unit prints:")],
         "summary": [("xml_a", "Attune XML:")],
         "summaries": [("xml_a", "Original Attune XML:"), ("xml_b", "Updated Attune XML:")]}
# (the merge check, with its VPT box, moved to Stock Tools in 5.0.8)
BOXES = ("xml_a", "trent_a", "xml_b", "trent_b", "pack_a", "pack_b")
# the tasks that compare a report of two plans, and the report each one makes for both (before 4.37 a tick on the
# report's own task, 'two_plans'; the command line still runs them as the report with --old-xml / --old-trent)
REPORT_OF = {"units_compare": "units", "seats_compare": "seats"}
MILEAGE_PERIODS = (("timetable", "Whole timetable"), ("month", "One month"), ("rail_period", "One rail period"),
                   ("custom", "From"))
UNIT_POSSIBLE = (("every", "Every unit"), ("over", "Only units overdue for it"), ("off", "Off"))
UNIT_PERIODS = (("week", "Whole week (follows each unit with the next-day workings)"),
                ("days", "Each day separately"),
                ("timetable", "Whole timetable (totals by fleet only)"))
UNIT_REPORT_CHOICES = tuple((k, UNIT_REPORTS[k]) for k in ("washes", "cets", "fuel", "depots", "captive"))
ALLOWANCES_TIP = ("Attach, detach and change-ends times in the Attune XML's unit diagrams shorter than the crew "
                  "diagram compendium's allowances.")
NO_ALLOWANCES = "Read a crew diagram compendium first, under Settings > Crew rules."
COMPARE_CHOICES = (("summary", "Summary of key figures"), ("changed_tabs_only", "Changed tabs only"),
                   ("changed_rows_only", "Changed rows only"),
                   ("only_changed", "Highlight only what changed (Excel)"))     # (4.37.31)
FORMATS = (("xlsx", "Excel"), ("pdf", "PDF"), ("docx", "Word"))
SEAT_KINDS = ("Service group", "Corridor", "Station to station")
SEAT_KIND_LABELS = {"Service group": "Service group", "Corridor": "Corridor",
                    "Station to station": "Station to station"}
CORRIDOR_DIRS = ("forward", "reverse", "both")
OPTIONAL = {("units", "xml_a")}         # boxes that may be left blank
OP_LABEL = {op: f"{op} ({', '.join(deps)})" for op, deps in OPERATOR_DEPOTS.items()}
OP_LABEL[OTHER] = "Other depots"
DEFAULT_STATION, DEFAULT_FROM, DEFAULT_TO = "London Victoria", "07:00", "10:00"

FLEET_TIP = "The fleets in the TRENT unit print chosen; those not in it are greyed out."
ONE_DAY_TIP = "With one day ticked, a single-day stats pack is made."
STOP_TIP = "Stop the run (Esc). Files already finished are kept; the one being made is not saved."
WASH_CARRY_TIP = ("Take the week as repeating, so the days without a wash at its end run on into the next week. "
                  "Whole-week reports only.")
POSSIBLE_TIP = ("Adds a note to each unit, and a tab, of stops long enough for a wash, CET or fuel where the TRENT "
                "unit print does them. Whole-week reports only.")
MONTH_TIP = ("A month of the timetable (from the TRENT unit print), or type one, e.g. January 2027. A month the "
             "timetable starts or ends in is cut to the timetable's dates.")
RAIL_TIP = ("A rail period of the timetable (13 a year, from 1 April), or type one, e.g. 2026-27 P09. A period "
            "the timetable starts or ends in is cut to the timetable's dates.")
DATES_TIP = "Dates as DD/MM/YYYY, e.g. 01/02/2027 to 28/02/2027."
MILEAGE_NOTE = ("Each date counts the diagrams that run on it (from the TRENT unit print's dates), with STP and draft "
                "diagrams only on the dates they are valid for; the ticked days are not used. The workbook has "
                "Mileage by Date and each mileage tab added up.")
GROUP_NOTE = "Built-in GTR groups. Choose the Attune XML for this timetable's own list, or type any group."
DOC_HINT = ("A whole stats pack runs to hundreds of pages as a document. For a shorter one, choose the totals only, "
            "fewer days, or Changed rows only for a comparison.")
DROP_WARNING = "Drop an Attune XML (.xml), a TRENT unit print (.docx) or stats packs (.xlsx)."
DROP_EXTRAS = {"loadings": "GTR loading files are used by the capacity report: choose Create a capacity report first.",
               "consists": ("PTAC archive days are used by the capacity report and the unit reports' Diagrams run: "
                            "choose one of those tasks first.")}
FINISHED = {"create": "Stats pack", "plans": "Plan comparison", "packs": "Stats pack comparison",
            "mileage": "Mileage", "units": "Unit reports", "seats": "Capacity report",
            "units_compare": "Unit report comparison", "seats_compare": "Capacity report comparison",
            "summary": "Timetable summary", "summaries": "Timetable summary comparison"}   # (finish titles)
WASH_CARRY = "Carry wash gaps over into the next week"
DEPOT_ACTS = "Assume units at the major depots get a wash, CET and fuel"
DEPOT_ACTS_TIP = ("A unit ending its day at Lovers Walk, Selhurst, Stewarts Lane, Hornsey, Three Bridges or "
                  "Bedford Cauldwell depot is taken as washed, CET'd and fuelled there, though the TRENT unit print "
                  "does not show it.")
DAYS_OFF = {"packs": "Two stats packs are compared as they were made: days are not chosen.",
            "mileage": "Mileage counts every date in the period: days are not chosen."}
JOURNEY_NOTE = "(departing the first station)"


def settings_path() -> str:
    from .fleet import user_fleet_path
    return os.path.join(os.path.dirname(user_fleet_path()), "statspack.json")


def report_of(mode: str) -> str:
    """The report a task makes ('units' for Compare the unit reports of two plans), or the task itself."""
    return REPORT_OF.get(mode, mode)


def compare_mode(mode: str, two_plans: bool) -> str:
    """The task to show for a report with the old 'Compare two plans' tick (saved settings, Side by side)."""
    return f"{mode}_compare" if two_plans and mode in REPORT_OF.values() else mode


def files_for(mode: str) -> List[Tuple[str, str]]:
    """The file boxes a task needs."""
    return FILES[mode]


def kind_of(key: str) -> str:
    return key.split("_")[0]


def box_label(key: str) -> str:
    """A file box's label in the first task that shows it ('Original stats pack:'), for its name before any task
    shows it (each task then names it as it labels it)."""
    return next(label for boxes in FILES.values() for k, label in boxes if k == key)


# ------------------------------------------------------------------------------------------------------ the cards
@dataclass
class Look:
    """What a task shows: its file boxes, the run button's words and which cards and choices are shown."""
    boxes: List[Tuple[str, str]]
    run_text: str
    options: bool                    # the Options card (units, seats or mileage)
    units: bool
    seats: bool
    mileage: bool
    pack_outputs: bool               # the workbook layout choices (stats packs only)
    compare: bool                    # the comparison choices
    selection: bool                  # the days, operators and fleets card
    days: bool                       # the day pills can be used
    titles: Dict[str, str] = field(default_factory=dict)    # card -> its title (the cards shown only)


def layout(mode: str) -> Look:
    report = report_of(mode)
    options = report in ("units", "seats", "mileage")
    selection = mode != "packs"
    cards = [("input", "Input"), ("options", "Options"), ("output", "Output"),
             ("selection", "Days, operators and fleets"), ("run", "Run")]
    titles = {key: title for key, title in cards
              if not ((key == "options" and not options) or (key == "selection" and not selection))}
    return Look(files_for(mode), MODES[mode][1], options, report == "units", report == "seats",
                mode == "mileage", mode in ("create", "plans"), mode in ("plans", "packs"), selection,
                mode not in ("packs", "mileage"), titles)


# ------------------------------------------------------------------------------------------------------ notes
def name_hint(mode: str, prints: Sequence[Any], files: Dict[str, str], ticked: Sequence[int],
              mileage: Dict[str, str], seats: Dict[str, Any]) -> str:
    """The name the output gets if the name box is left blank (an example until the files are read)."""
    from .engine import pack_name, packs_name, plans_name, seats_name, timetable
    get = {k: (v or "").strip().strip('"') for k, v in files.items()}
    name = None
    try:
        if mode == "packs" and get.get("pack_a") and get.get("pack_b"):
            name = packs_name(get["pack_a"], get["pack_b"])
        elif mode == "create" and prints:
            name = pack_name(prints[0], list(ticked))
        elif mode == "mileage" and prints:
            from .engine import period_name
            from .period import resolve
            name = period_name(prints[0], resolve(prints[0], mileage["kind"], mileage["month"], mileage["from"],
                                                  mileage["to"], mileage["rail"]))
        elif mode == "units" and prints:
            tt = timetable(prints[0])
            name = f"Unit report for {tt}" + (f" {DAYS[ticked[0]]}" if len(ticked) == 1 else "") if tt else None
        elif mode == "units_compare" and len(prints) == 2:
            day = f" {DAYS[ticked[0]]}" if len(ticked) == 1 else ""
            name = f"Unit report {timetable(prints[0]) or 'original'} vs {timetable(prints[1]) or 'updated'}{day}"
        elif report_of(mode) == "seats" and prints:
            win = f"{seats['from']}-{seats['to']}" if seats.get("window") else ""
            what = (f"{seats['journey'][0]} to {seats['journey'][1]}" if seats["kind"] == "Station to station" else
                    seats["groups"][seats["kind"]].split("   ")[0])
            what = what.strip() if what.strip() not in ("", "to") else "[service group or journey]"
            name = seats_name(prints[-1], what, list(ticked), win) + (" compared" if mode == "seats_compare" else "")
        elif mode == "plans" and len(prints) == 2:
            name = plans_name(prints[0], prints[1], get.get("xml_a", ""), get.get("xml_b", ""), list(ticked))
        elif mode == "summary" and get.get("xml_a"):
            from .engine import summary_name
            name = summary_name(get["xml_a"])
        elif mode == "summaries" and get.get("xml_a") and get.get("xml_b"):
            from .engine import summaries_name
            name = summaries_name(get["xml_a"], get["xml_b"])
    except Exception:                                # an example is shown instead
        name = None
    return name or NAME_EXAMPLES.get(mode, NAME_EXAMPLES["create"])


def day_note(mode: str, ticked: Sequence[int], print_days, xml_days, train_days=None) -> Tuple[str, bool]:
    """(the note under the day pills, whether it is only information rather than a warning). A timetable summary
    reads the XML's trains, not its unit diagrams: its days are the days trains run (`train_days`)."""
    days = [] if mode in ("packs", "mileage") else list(ticked)
    if mode in ("summary", "summaries"):
        print_days, xml_days = None, train_days
    info = mode == "mileage"
    parts = ["Days are not chosen for mileage: every date in the period is counted."] if info else []
    for label, have in (("TRENT unit print", print_days), ("XML", xml_days)):
        if have is not None:
            missing = [DAY_NAMES[d][:3] for d in days if d not in have]
            if missing:
                parts.append(f"Not in the {label}: {', '.join(missing)}")
    return " · ".join(parts), info


def fmt_hint(fmt: str) -> str:
    return DOC_HINT if fmt != "xlsx" else ""


def missing_days_text(flagged: Sequence[str]) -> str:
    """What the result bar says after a run when ticked days are not in its files (the run goes on without them)."""
    return ("Some ticked days are not in the files:\n" + "\n".join(flagged) + "\nDays missing from the TRENT unit "
            "print are left out. For days missing from the XML, calling points and times come from the TRENT unit "
            "print only (no passes, seconds or public times).")


def flag_threshold(on: bool, text: str) -> Optional[float]:
    """The mileage-increase threshold, or None when flagging is off; 10 when the box is not a number."""
    if not on:
        return None
    try:
        value = float(text)
    except ValueError:
        return 10.0
    return value if value > 0 else None


# ------------------------------------------------------------------------------------------------------ drops
@dataclass
class DropPlan:
    warning: str = ""                                  # nothing usable was dropped
    mode: str = ""                                     # the task to show (the one given if it stays)
    files: Dict[str, str] = field(default_factory=dict)    # box -> its new text


def is_pack(path: str) -> bool:
    """An Excel file is a stats pack when one of its tabs is named as a stats pack's are (only the workbook's list of
    tabs is read: a GTR loading file runs to 120 MB). One that cannot be read counts as a pack, so that the pack
    reader says what is wrong with it."""
    import zipfile

    from rstools import safexml
    from rstools.fsutil import check_zip
    try:
        with zipfile.ZipFile(path) as z:
            check_zip(z, "xl/workbook.xml")
            book = safexml.fromstring(z.read("xl/workbook.xml"), "xl/workbook.xml")
    except Exception:                                 # not readable here: the pack reader says why
        return True
    from .compare import NS, _base_name
    names = [sh.get("name") or "" for sh in book.iter(NS + "sheet")]
    return not names or any(_base_name(n) not in (None, "Glossary") for n in names)


def extras_for(mode: str) -> Tuple[str, ...]:
    """The optional files a task takes besides its boxes: GTR loadings and the PTAC archive for the capacity report,
    the PTAC archive for the unit reports (their Diagrams run); the same when two plans' reports are compared."""
    report = report_of(mode)
    return EXTRAS if report == "seats" else ("consists",) if report == "units" else ()


def _added(held: str, found: Sequence[str]) -> str:
    """Files dropped on a box that adds them: those it holds, then the new ones (none twice)."""
    out: List[str] = []
    seen = set()
    for p in [*split_paths(held), *found]:
        key = os.path.normcase(os.path.normpath(p))
        if key not in seen:
            seen.add(key)
            out.append(p)
    return "; ".join(out)


def drop_plan(paths: Sequence[str], mode: str, boxes: Dict[str, str], key: Optional[str] = None) -> DropPlan:
    """Where dropped files go: on a box of their kind, there (TRENT prints: all of them, in place of the set it
    held; GTR loadings and PTAC days: added to those it holds, `boxes` giving their text too); anywhere else, the
    task they suit (stats packs: Compare two stats pack files you already have; two XMLs: Compare two plans, or the
    compare task of a
    timetable summary, unit report or capacity report) and its empty boxes. On the
    capacity report, an Excel file that is not a stats pack goes to GTR loadings, and PTAC archive days (.log.gz) go
    to the PTAC archive there and on the unit reports."""
    if key in EXTRAS:
        found = [p for p in paths if p.lower().endswith(EXT[key])]
        if found:
            return DropPlan(mode=mode, files={key: _added(boxes.get(key, ""), found)})
        return DropPlan(warning=f"Drop {KINDS[key][0]} files ({', '.join(EXT[key])}) on this box.", mode=mode)
    if key and paths and all(p.lower().endswith(EXT[kind_of(key)]) for p in paths):
        if len(paths) == 1 or kind_of(key) == "trent":
            return DropPlan(mode=mode, files={key: " ; ".join(paths)})
    excel = [p for p in paths if p.lower().endswith(EXT["pack"])]
    packs = [p for p in excel if is_pack(p)]
    extra = {"loadings": [p for p in excel if p not in packs],
             "consists": [p for p in paths if p.lower().endswith(EXT["consists"])]}
    by_kind = {"xml": [p for p in paths if p.lower().endswith(EXT["xml"])],
               "trent": [p for p in paths if p.lower().endswith(EXT["trent"])], "pack": packs}
    if not any(by_kind.values()) and not any(extra.values()):
        return DropPlan(warning=DROP_WARNING, mode=mode)
    if by_kind["pack"] and not by_kind["xml"] and not by_kind["trent"]:
        mode = "packs"
    elif len(by_kind["xml"]) > 1:
        mode = ("summaries" if mode in ("summary", "summaries") and not by_kind["trent"] else
                compare_mode(report_of(mode), True) if report_of(mode) in REPORT_OF.values() else "plans")
    elif mode == "packs" and (by_kind["xml"] or by_kind["trent"]):
        mode = "create"                                # plan files dropped while comparing packs
    taken = extras_for(mode)
    unused = [k for k in EXTRAS if extra[k] and k not in taken]
    if unused and not any(by_kind.values()) and not any(extra[k] for k in taken):
        return DropPlan(warning=DROP_EXTRAS[unused[0]], mode=mode)
    from rstools.dropping import Slot, route_drop
    held = {k: Slot(boxes.get(k, ""), lambda p: False, key=k) for k in BOXES}
    for kind, found in by_kind.items():
        keys = [k for k, _l in files_for(mode) if kind_of(k) == kind]
        if not found or not keys:
            continue
        if kind == "trent" and (len(keys) == 1 or len(by_kind["xml"]) < 2) and len(found) > 1:
            held[keys[0]].set(" ; ".join(found))      # several prints read as one (TLGN SX/SO/SU)
            continue
        slots = [held[k] for k in keys]
        for sl in slots:
            sl.accepts = lambda p, e=EXT[kind]: p.lower().endswith(e)                       # type: ignore[misc]
        route_drop(found, slots)
    files = {k: sl.text for k, sl in held.items() if sl.touched}
    files.update({k: "; ".join(extra[k]) for k in taken if extra[k]})
    return DropPlan(mode=mode, files=files)


# ------------------------------------------------------------------------------------------------------ reading
def box_paths(mode: str, files: Dict[str, str], kind: str) -> List[List[str]]:
    """The files of a kind that exist, one list per box (boxes with none left out)."""
    keys = [k for k, _l in files_for(mode) if kind_of(k) == kind]
    boxes = [[p for p in split_paths(files.get(k, "")) if os.path.isfile(p) and p.lower().endswith(EXT[kind])]
             for k in keys]
    return [b for b in boxes if b]


def read_trents(paths: Sequence[Sequence[str]]) -> Tuple[Counter, Any, list]:
    """The TRENT print(s) of each box: (fleets counted as {(fleet, operator): diagrams}, the days all of them have,
    the prints read)."""
    from .engine import _read_trents
    from .fleet import FleetTable
    from .model import operator_of
    table = FleetTable.load()
    fleets: Counter = Counter()
    days = None
    prints = []
    for box in paths:
        data = _read_trents(list(box), lambda m: None)
        prints.append(data)
        for d in data.diagrams:
            fleets[(d.fleet, operator_of(d.depot, table.operator(d.fleet)))] += 1
        days = data.days() if days is None else days & data.days()
    return fleets, days, prints


def read_xmls(paths: Sequence[Sequence[str]]) -> Tuple[Any, list, list, list, Any, list]:
    """The XML of each box: (the days all of them have unit diagrams for, headcode groups [(code, description)],
    stations, start dates, the days all of them run trains on, each XML's places as seats.Stations finds them)."""
    from .attune import parse_attune_xml
    from .engine import cached
    from .seats import Stations, headcode_groups, network_stations
    days, groups, stations, starts = None, {}, set(), []      # type: ignore[var-annotated]
    places = []
    train_days = None
    for p in (box[0] for box in paths):
        data = cached(parse_attune_xml, p)
        starts.append(data.start)
        days = data.days() if days is None else days & data.days()
        train_days = data.train_days() if train_days is None else train_days & data.train_days()
        for code, desc in headcode_groups(data):
            groups.setdefault(code, desc)
        stations |= set(network_stations(data))
        places.append(Stations(data.locations))
    return days, sorted(groups.items()), sorted(stations, key=str.casefold), starts, train_days, places


def rail_periods_of(prints: Sequence[Any]) -> List[str]:
    from .period import rail_periods
    return rail_periods(prints[0]) if prints else []


def months_of(prints: Sequence[Any]) -> List[str]:
    from .period import months
    return months(prints[0]) if prints else []


# ------------------------------------------------------------------------------------------------------ fleets
@dataclass
class FleetRow:
    fleet: str
    present: bool                # in the TRENT print (else greyed and left unticked)
    ticked: bool


@dataclass
class FleetList:
    groups: List[Tuple[str, str, List[FleetRow]]]   # (operator, its label, its fleets)
    info: Dict[str, Tuple[str, bool]]               # fleet -> (operator, in the print?)
    note: str
    key: tuple                                      # the same key: the same list (nothing to rebuild)


def _fleet_table():
    """The fleet table the page lists: the user's copy, or the built-in table while there is none yet. The copy is
    the built-in table when first made, and it is made where it is first needed (a run, Settings > Fleet data), not
    as the page is built: making it wrote the file and flushed it to the disk on the window's thread."""
    from .fleet import DEFAULT_CSV, FleetTable, user_fleet_path
    return FleetTable.load(None if os.path.exists(user_fleet_path()) else DEFAULT_CSV)


def own_ticks(info: Dict[str, Tuple[str, bool]], ticked: Dict[str, bool]) -> Dict[str, bool]:
    """The ticks that are the planner's own: those of the fleets in the print (every fleet when none is read). A
    greyed fleet is shown unticked because the print lacks it, which is nobody's choice."""
    return {f: bool(on) for f, on in ticked.items() if info.get(f, ("", True))[1]}


def fleet_list(found: Optional[Counter], previous: Dict[str, bool], saved: Dict[str, bool]) -> FleetList:
    """One group per operator: its fleets from the fleet table, plus any others in the print (each fleet under the
    operator most of its diagrams are with). Fleets not in the print are greyed; MAINT starts unticked. `previous`
    and `saved` are the planner's own ticks (own_ticks): a fleet in neither is new to the planner, so ticked."""
    table = _fleet_table()
    groups: Dict[str, List[str]] = {op: [] for op in OPERATORS}
    in_print: Dict[str, str] = {}
    if found:
        best: Dict[str, Tuple[str, int]] = {}
        for (fleet, op), n in found.items():
            if fleet not in best or n > best[fleet][1]:
                best[fleet] = (op, n)
        in_print = {fleet: op for fleet, (op, _n) in best.items()}
    for r in table.rows:
        if r.operator in OPERATOR_DEPOTS and r.cls not in in_print and (r.available or 0) > 0:
            groups[r.operator].append(r.cls)
    for fleet, op in in_print.items():
        groups[op].append(fleet)
    key = (tuple((op, tuple(sorted(f))) for op, f in groups.items()), tuple(sorted(in_print.items())),
           tuple((r.cls, r.operator, r.available) for r in table.rows))
    out: List[Tuple[str, str, List[FleetRow]]] = []
    info: Dict[str, Tuple[str, bool]] = {}
    for op in OPERATORS:
        fleets = sorted(groups[op], key=lambda f: (f.upper() == MAINT, f))
        if op == OTHER and not fleets:
            continue
        rows = []
        for f in fleets:
            present = found is None or f in in_print
            default = f.upper() != MAINT and present
            rows.append(FleetRow(f, present, bool(previous.get(f, saved.get(f, default))) and present))
            info[f] = (op, present)
        out.append((op, OP_LABEL[op], rows))
    absent = sorted(f for f, (_o, p) in info.items() if not p)
    note = ("Greyed out, not in this TRENT unit print: " + ", ".join(absent)) if found is not None and absent else ""
    return FleetList(out, info, note, key)


def chosen_fleets(info: Dict[str, Tuple[str, bool]], ticked: Dict[str, bool]) -> Optional[set]:
    """The fleets to report on, or None when no print has been read (every fleet)."""
    if not info or not any(p for _o, p in info.values()):
        return None
    return {f for f, on in ticked.items() if on and info.get(f, ("", False))[1]}


# ------------------------------------------------------------------------------------------------------ capacity
def corridor_list() -> list:
    """The corridors (Settings > Corridors); none, with the reason in the error log, when the list cannot be read.
    While the user has no copy of the list yet, the built-in one (which the copy starts as): the copy is made where
    it is first needed (a run, Settings > Corridors), not as the page is built (it was written and flushed to the
    disk on the window's thread)."""
    from .seats import DEFAULT_GROUPS, load_groups, user_groups_path
    try:
        return [g for g in load_groups(None if os.path.exists(user_groups_path()) else DEFAULT_GROUPS)
                if g.kind == "Corridor"]
    except Exception as exc:                          # an empty list; the reason goes to error.log
        from rstools import errorlog
        errorlog.note_once("Reading the corridor list", exc)
        return []


def headcode_list(from_xml: Sequence[Tuple[str, str]]) -> Tuple[List[str], bool]:
    """(the headcode groups offered, 'CODE   description', whether they are the built-in GTR ones)."""
    from .seats import default_headcode_groups
    built_in = not from_xml
    return [f"{code}   {desc}" for code, desc in (list(from_xml) or default_headcode_groups())], built_in


def matching_group(heads: Sequence[str], current: str) -> str:
    """The group to show after the list changes: the same code if listed, else the first when none was chosen."""
    cur = (current or "").split(" ")[0]
    match = next((h for h in heads if h.split(" ")[0] == cur), None)
    if match:
        return match
    return heads[0] if heads and not cur else current


def station_list(from_xml: Sequence[str], corridors: Sequence[Any]) -> List[str]:
    """The stations offered as you type: the XML's, else every station on the corridors."""
    from .seats import shown
    return list(from_xml) or sorted({shown(s) for g in corridors for s in g.route}, key=str.casefold)


def corridor_name(corridors: Sequence[Any], name: str) -> str:
    """The name as the list has it now, for one saved or typed with the hyphens of earlier versions; `name` itself
    when no corridor has it."""
    from .seats import named
    g = named(corridors, name)
    return g.name if g is not None else name


def corridor_directions(corridors: Sequence[Any], name: str) -> Optional[Dict[str, str]]:
    """{'forward' / 'reverse' / 'both': its words} for the corridor named, or None (unknown, or one station)."""
    from .seats import named
    g = named(corridors, name)
    if g is None or len(g.route) < 2:
        return None
    out = {}
    for k in CORRIDOR_DIRS:
        v = g.with_direction(k).direction_text
        out[k] = v[:1].upper() + v[1:]
    return out


# ------------------------------------------------------------------------------------------------------ settings
LOADINGS_NOTE = ("Adds the loads GTR counted (average and busiest) to Capacity by Train, and a Busiest Trains tab. "
                 "A period's file takes about a minute and a quarter to read.")
RAN_TIP = ("Which unit worked each diagram on the days of the PTAC archive, and where units were swapped. The "
           "archive's days should be from this timetable.")
CONSISTS_NOTE = ("Adds the formations each train ran (days short-formed, fewest cars) to Capacity by Train, and a "
                 "Short-formed Trains tab. Choose a day's file of the PTAC archive for each day to look at.")


def default_seats() -> Dict[str, Any]:
    return {"kind": "Service group", "groups": {"Service group": "", "Corridor": ""}, "corridor_dir": "both",
            "journey": ["", ""], "week": True, "window": False, "from": DEFAULT_FROM, "to": DEFAULT_TO,
            "station": DEFAULT_STATION, "direction": "arriving", "seating": True, "standing": True, "loadings": [],
            "consists": []}


def defaults() -> Dict[str, Any]:
    """Every choice of the tab at its start."""
    return {"mode": "create", "files": {k: "" for k in BOXES}, "output": "totals_days", "fmt": "xlsx",
            "output_dir": "", "output_name": "", "last_dir": "", "days": list(range(len(DAYS))),
            "operators": {op: True for op in OPERATORS}, "fleets": {},
            "compare": {k: k == "summary" for k, _t in COMPARE_CHOICES}, "flag_on": True, "flag_miles": 10.0,
            "unit_reports": {k: k not in ("ran", "allowances") for k in UNIT_REPORTS}, "unit_period": "week",
            "unit_possible": "every",
            "wash_carry": False, "depot_acts": False, "seats": default_seats(),
            "mileage": {"kind": "timetable", "month": "", "rail": "", "from": "", "to": ""}}


def normalise(s: Any, base: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """Settings read back (statspack.json or a saved setting), each value checked: what is missing or not valid
    keeps the value in `base` (else the default)."""
    from .seats import DIRECTIONS
    out = defaults() if base is None else {**base, "seats": dict(base["seats"]), "mileage": dict(base["mileage"])}
    if not isinstance(s, dict):
        return out
    mode = compare_mode(str(s.get("mode") or ""), s.get("two_plans") is True)     # (the tick before 4.37: a task)
    if mode in MODES:
        out["mode"] = mode
    if s.get("output") in OUTPUTS:
        out["output"] = s["output"]
    for key in ("output_dir", "last_dir"):          # (not given: none, as they have always been read)
        out[key] = s[key] if isinstance(s.get(key), str) else ""
    if "output_name" in s:
        out["output_name"] = s["output_name"] if isinstance(s["output_name"], str) else ""
    if isinstance(s.get("files"), dict):
        out["files"] = {k: (s["files"].get(k) if isinstance(s["files"].get(k), str) else out["files"].get(k, ""))
                        for k in BOXES}
    if isinstance(s.get("days"), list):
        out["days"] = [d for d in range(len(DAYS)) if d in s["days"]]
    for name, keys in (("operators", OPERATORS), ("compare", [k for k, _t in COMPARE_CHOICES]),
                       ("unit_reports", UNIT_REPORTS)):
        given = s.get(name) or {}
        if isinstance(given, dict):
            out[name] = {**out[name], **{k: bool(v) for k, v in given.items() if k in keys}}
    given_fleets = s.get("fleets") or {}
    out["fleets"] = {str(f): bool(on) for f, on in given_fleets.items()} if isinstance(given_fleets, dict) else {}
    period = s.get("unit_period")
    out["unit_period"] = period if period in dict(UNIT_PERIODS) else ("week" if s.get("unit_week", True) else "days")
    possible = s.get("unit_possible")
    out["unit_possible"] = possible if possible in dict(UNIT_POSSIBLE) else "every"
    out["wash_carry"] = s.get("wash_carry") is True
    out["depot_acts"] = s.get("depot_acts") is True
    seats = s.get("seats")
    if isinstance(seats, dict):
        st = out["seats"]
        if seats.get("kind") in SEAT_KINDS:
            st["kind"] = seats["kind"]
        st["groups"] = dict(st["groups"])
        for kind in ("Service group", "Corridor"):
            if isinstance((seats.get("groups") or {}).get(kind), str):
                st["groups"][kind] = seats["groups"][kind]
        if seats.get("corridor_dir") in CORRIDOR_DIRS:
            st["corridor_dir"] = seats["corridor_dir"]
        journey = seats.get("journey")
        if isinstance(journey, list) and len(journey) == 2 and all(isinstance(x, str) for x in journey):
            st["journey"] = list(journey)
        for key in ("week", "seating", "standing"):
            st[key] = bool(seats.get(key, True))
        st["window"] = bool(seats.get("window", False))
        for key in ("from", "to", "station"):
            if isinstance(seats.get(key), str):
                st[key] = seats[key]
        if seats.get("direction") in DIRECTIONS:
            st["direction"] = seats["direction"]
        for key in ("loadings", "consists"):
            given = seats.get(key)
            if isinstance(given, list):
                st[key] = [p for p in given if isinstance(p, str) and p.strip()]
    mileage = s.get("mileage")
    if isinstance(mileage, dict):
        for key in ("month", "rail", "from", "to"):
            if isinstance(mileage.get(key), str):
                out["mileage"][key] = mileage[key]
        if mileage.get("kind") in dict(MILEAGE_PERIODS):
            out["mileage"]["kind"] = mileage["kind"]
    if s.get("fmt") in dict(FORMATS):
        out["fmt"] = s["fmt"]
    flag = s.get("flag_miles", 10)                      # (not given: flagging over 10 miles, as at the start)
    out["flag_on"] = flag is not None
    if flag is not None:
        try:
            out["flag_miles"] = float(flag)
        except (TypeError, ValueError):
            out["flag_miles"] = 10.0
    return out


def settings_of(state: Dict[str, Any], fleets_shown: Dict[str, bool]) -> Dict[str, Any]:
    """What statspack.json keeps (fleets: those in the print, as ticked)."""
    return {"mode": state["mode"], "output": state["output"], "output_dir": state["output_dir"].strip(),
            "last_dir": state["last_dir"], "days": list(state["days"]), "operators": dict(state["operators"]),
            "fleets": dict(fleets_shown), "compare": dict(state["compare"]), "flag_miles": state_flag(state),
            "unit_reports": dict(state["unit_reports"]), "unit_period": state["unit_period"],
            "unit_possible": state["unit_possible"], "wash_carry": state["wash_carry"],
            "depot_acts": state["depot_acts"],
            "seats": {**seat_state(state), "loadings": [], "consists": []}, "fmt": state["fmt"],
            "mileage": mileage_state(state)}


def saved_state(state: Dict[str, Any]) -> Dict[str, Any]:
    """A saved setting (Saved settings > Save): the files and name too, not the fleets."""
    return {"mode": state["mode"], "files": dict(state["files"]), "output": state["output"], "fmt": state["fmt"],
            "output_dir": state["output_dir"], "output_name": state["output_name"], "days": list(state["days"]),
            "operators": dict(state["operators"]), "compare": dict(state["compare"]), "flag_miles": state_flag(state),
            "unit_reports": dict(state["unit_reports"]), "unit_period": state["unit_period"],
            "unit_possible": state["unit_possible"], "wash_carry": state["wash_carry"],
            "depot_acts": state["depot_acts"], "seats": seat_state(state),
            "mileage": mileage_state(state)}


def state_flag(state: Dict[str, Any]) -> Optional[float]:
    return flag_threshold(bool(state["flag_on"]), f"{state['flag_miles']}")


def seat_state(state: Dict[str, Any]) -> Dict[str, Any]:
    from .seats import DIRECTIONS
    st = dict(state["seats"])
    st["groups"] = dict(st["groups"])
    st["journey"] = [x.strip() for x in st["journey"]]
    st["corridor_dir"] = st.get("corridor_dir") or "both"
    st["direction"] = st["direction"] if st.get("direction") in DIRECTIONS else "both"
    for key in ("loadings", "consists"):
        st[key] = [p.strip().strip('"') for p in st.get(key) or [] if p.strip().strip('"')]
    return st


def mileage_state(state: Dict[str, Any]) -> Dict[str, str]:
    m = state["mileage"]
    return {"kind": m["kind"], "month": m["month"].strip(), "rail": m.get("rail", "").strip(),
            "from": m["from"].strip(), "to": m["to"].strip()}


def files_in_state(s: Dict[str, Any]) -> List[str]:
    mode = compare_mode(str(s.get("mode") or ""), bool(s.get("two_plans")))     # (the tick before 4.37: a task)
    keys = [k for k, _l in (files_for(mode) if mode in FILES else [])]
    return [v for k, v in (s.get("files") or {}).items() if k in keys and v]


def cleared(state: Dict[str, Any]) -> Dict[str, Any]:
    """Settings > Clear remembered inputs: files, folder, name, groups, corridors, stations, times, fleets and mileage
    dates back to empty or their defaults; the task and the options kept; every day ticked."""
    out = {**state, "seats": dict(state["seats"]), "mileage": dict(state["mileage"])}    # the options kept
    out["files"] = {k: "" for k in BOXES}
    out["output_dir"] = out["output_name"] = out["last_dir"] = ""
    seats = dict(out["seats"])
    seats.update(groups={"Service group": "", "Corridor": ""}, journey=["", ""], station=DEFAULT_STATION, loadings=[],
                 consists=[], **{"from": DEFAULT_FROM, "to": DEFAULT_TO})
    out["seats"] = seats
    out["mileage"] = {"kind": out["mileage"]["kind"], "month": "", "rail": "", "from": "", "to": ""}
    out["fleets"] = {}
    out["days"] = list(range(len(DAYS)))
    return out


# ------------------------------------------------------------------------------------------------------ the run
def same_both_sides(files: Dict[str, str]) -> str:
    """What is wrong when the original and updated files are the same ('' when they are not): both files of a plan the
    same, or both stats packs. (One shared file is all right: the same XML with a revised TRENT print.)"""
    def same(key: str) -> bool:
        a, b = (split_paths(files.get(f"{key}_{side}") or "") for side in "ab")
        return bool(a) and len(a) == len(b) and all(same_file(x, y) for x, y in zip(a, b))
    if same("pack"):
        return "The original and updated stats packs are the same file, so there is nothing to compare."
    kinds = [k for k in ("xml", "trent") if files.get(f"{k}_a") or files.get(f"{k}_b")]
    if kinds and all(same(k) for k in kinds):
        return "The original and updated files are the same, so there is nothing to compare."
    return ""


def shown_files(state: Dict[str, Any]) -> Dict[str, str]:
    """Each file box's text, '' for a box the task does not show: it keeps another task's file, which is not this
    task's to check or read."""
    shown = {k for k, _label in files_for(state["mode"])}
    return {k: (v or "").strip().strip('"') if k in shown else "" for k, v in state["files"].items()}


def check(state: Dict[str, Any], fleets: Optional[set], part: str = "all", places: Sequence[Any] = ()) -> str:
    """What stops a run, as the message shown ('' when it can run). part 'before': the files, the mileage period,
    days, operators and fleets; 'after': the mileage flag, the unit reports and the capacity report's choices. The
    window checks the output folder (offering to make it) between the two. `places`: the XMLs' places (read_xmls),
    for the stations typed; none while they are not read."""
    if part == "all":
        return check(state, fleets, "before") or check(state, fleets, "after", places)
    mode = state["mode"]
    if part == "after":
        return _check_options(state) or _check_names(state, places)[0]
    files = shown_files(state)
    for key, label in files_for(mode):
        if not files.get(key):
            if (mode, key) in OPTIONAL:
                continue
            return f"Choose the {file_label(label)}."
        parts = split_paths(files[key]) if kind_of(key) == "trent" else [files[key]]
        for p in parts:
            if not os.path.isfile(p):
                return no_file(p)
            if not p.lower().endswith(EXT[kind_of(key)]):
                return f"The {file_label(label)} should be a {' or '.join(EXT[kind_of(key)])} file:\n{p}"
    twice = same_both_sides(files)
    if twice:
        return twice
    if mode == "mileage":
        st = mileage_state(state)
        if st["kind"] == "month" and not st["month"]:
            return "Choose or type the month, e.g. January 2027."
        if st["kind"] == "month":
            from .period import PeriodError, parse_month
            try:
                parse_month(st["month"])
            except PeriodError as exc:
                return str(exc)
        if st["kind"] == "rail_period":
            from rstools.raildate import RailDateError, parse_period
            if not st["rail"]:
                return "Choose or type the rail period, e.g. 2026-27 P09."
            try:
                parse_period(st["rail"])
            except RailDateError as exc:
                return str(exc)
        if st["kind"] == "custom":
            from .period import PeriodError, parse_date
            try:
                a, b = parse_date(st["from"], "first date"), parse_date(st["to"], "last date")
            except PeriodError as exc:
                return str(exc)
            if b < a:
                return DATES_WRONG_WAY
    if mode != "packs":
        if not state["days"] and mode != "mileage":
            return "Tick at least one diagram day."
        if not any(state["operators"].values()):
            return "Tick at least one operator."
        if fleets is not None and not fleets:
            return "Tick at least one fleet."
    return ""


def to_look_at(warnings: Sequence[str], missing_days: Sequence[str] = ()) -> List[str]:
    """What needs looking at after a run: that nothing was measured first, then the ticked days a plan does not have,
    then how many warnings are under Details."""
    from rstools.naming import plural
    from .engine import NOTHING
    nothing = [w for w in warnings if w.startswith(NOTHING)]
    rest = len(to_heed(warnings)) - len(nothing)
    return [*nothing, *([missing_days_text(missing_days)] if missing_days else []),
            *([f"{plural(rest, 'warning')}, listed under Details."] if rest else [])]


def problem_box(state: Dict[str, Any], part: str, places: Sequence[Any] = ()) -> str:
    """The box a check's message is about (check, `part` 'before' or 'after'), for the window to put the cursor in:
    a file box's key, 'loadings' or 'consists', a typed box ('month', 'rail', 'Service group', 'Corridor',
    'journey_0', 'journey_1', 'station'); '' when the message is not about a box."""
    mode = report_of(state["mode"])
    if part == "before":
        files = shown_files(state)
        for key, _label in files_for(state["mode"]):
            if not files.get(key):
                if (state["mode"], key) in OPTIONAL:
                    continue
                return key
            parts = split_paths(files[key]) if kind_of(key) == "trent" else [files[key]]
            if any(not os.path.isfile(p) or not p.lower().endswith(EXT[kind_of(key)]) for p in parts):
                return key
        if state["mode"] == "mileage":
            return {"month": "month", "rail_period": "rail"}.get(mileage_state(state)["kind"], "")
        return ""
    seat = seat_state(state)
    ran = mode == "units" and state["unit_reports"].get("ran")
    if ran and (not seat["consists"] or any(not os.path.isfile(p) for p in seat["consists"])):
        return "consists"
    if mode == "seats":
        return (next((k for k in EXTRAS if any(not os.path.isfile(p) for p in seat[k])), "")
                or ("" if _check_options(state) else _check_names(state, places)[1]))
    return ""


def _check_names(state: Dict[str, Any], places: Sequence[Any]) -> Tuple[str, str]:
    """(what is wrong, the box) with a service group, corridor or station typed for the capacity report: one the run
    would not find ('' when it would, or when the XMLs are not read yet)."""
    if report_of(state["mode"]) != "seats":
        return "", ""
    from .engine import StatsPackError, seats_group
    seat = seat_state(state)
    kind = seat["kind"]
    typed = []
    if kind == "Station to station":
        typed = [(f"journey_{i}", name) for i, name in enumerate(seat["journey"])]
    else:
        try:
            seats_group(kind, seat["groups"][kind])
        except StatsPackError as exc:
            return str(exc), kind
        if seat["window"]:
            typed = [("station", seat["station"])]
    for box, name in typed:
        if places and not any(p.find(name) for p in places):
            return f"'{name}' is not a station in the XML. Choose one from the list.", box
    return "", ""


def _check_options(state: Dict[str, Any]) -> str:
    mode = report_of(state["mode"])
    if mode in ("plans", "packs") and state["flag_on"]:
        try:
            miles = float(f"{state['flag_miles']}")
        except ValueError:
            return ("Type the mileage increase to flag as a number of miles, e.g. 10, or untick 'Flag mileage "
                    "increases over'.")
        if miles < 0:                    # (as the command line's --flag-miles)
            return "The mileage increase to flag must be 0 or more, or untick 'Flag mileage increases over'."
    if mode == "units" and not any(state["unit_reports"].values()):
        return "Tick at least one unit report."
    if mode == "units" and state["unit_reports"].get("ran"):
        days = seat_state(state)["consists"]
        if not days:
            return "Choose the PTAC archive days for Diagrams run, or untick it."
        for path in days:
            if not os.path.isfile(path):
                return no_file(path).replace("This file", "This PTAC archive file")
    if mode == "seats":
        seat = seat_state(state)
        if not seat["seating"] and not seat["standing"]:
            return "Tick seating capacity, standing room or both."
        if seat["kind"] == "Station to station":
            if not all(seat["journey"]):
                return "Choose the two stations."
            if seat["journey"][0].casefold() == seat["journey"][1].casefold():
                return "Choose two different stations."
        elif not seat["groups"][seat["kind"]]:
            return ("Choose or type a service group (e.g. 1F)." if seat["kind"] == "Service group" else
                    "Choose or type a corridor.")
        if seat["window"]:
            from .seats import SeatsError, parse_time
            try:
                start, end = parse_time(seat["from"]), parse_time(seat["to"])
            except SeatsError as exc:
                return str(exc)
            if start == end:             # (as the command line's --between)
                return "The time window's two times are the same, so no train can be in it."
            if not seat["station"].strip() and seat["kind"] != "Station to station":
                return "Choose the station for the time window."
        for path in seat["loadings"]:
            if not os.path.isfile(path):
                return no_file(path).replace("This file", "This GTR loading file")
        for path in seat["consists"]:
            if not os.path.isfile(path):
                return no_file(path).replace("This file", "This PTAC archive file")
    return ""


def run_args(state: Dict[str, Any], fleets: Optional[set]) -> Tuple[Dict[str, str], Any, Dict[str, Any]]:
    """(files, PackOptions, extra) for engine.run_task, from the tab's choices."""
    from .compare import CompareOptions
    from .engine import PackOptions
    mode = state["mode"]
    files = shown_files(state)
    opts = PackOptions(days=list(state["days"]), operators={op for op, on in state["operators"].items() if on},
                       fleets=fleets, output=state["output"], output_dir=state["output_dir"].strip().strip('"'),
                       output_name=state["output_name"].strip(),
                       compare=CompareOptions(**dict(state["compare"]), flag_miles=state_flag(state)),
                       fmt=state["fmt"], possible=state["unit_possible"], wash_carry=state["wash_carry"],
                       depot_acts=state["depot_acts"])
    extra = {"two_plans": mode in REPORT_OF, "seats": seat_state(state),
             "which": [k for k, on in state["unit_reports"].items() if on], "unit_period": state["unit_period"],
             "mileage": mileage_state(state)}
    return files, opts, extra


def recent_files(state: Dict[str, Any]) -> List[Tuple[str, str]]:
    """(kind, path) of each file used, for the recent files lists."""
    out = []
    for key, _label in files_for(state["mode"]):
        text = (state["files"].get(key) or "").strip().strip('"')
        for p in (split_paths(text) if kind_of(key) == "trent" else [text] if text else []):
            out.append((kind_of(key), p))
    if report_of(state["mode"]) == "seats":
        out += [(key, p) for key in ("loadings", "consists") for p in seat_state(state)[key]]
    elif report_of(state["mode"]) == "units" and state["unit_reports"].get("ran"):
        out += [("consists", p) for p in seat_state(state)["consists"]]
    return out


def pack_state(state: Dict[str, Any], fleets: Optional[set]) -> Dict[str, Any]:
    """The days, operators, fleets, unit reports and mileage flag chosen, for Side by side to compare what the tab's
    reports would (rstools.sidebyside.adapters._pack_options)."""
    return {"days": list(state["days"]), "operators": sorted(op for op, on in state["operators"].items() if on),
            "fleets": sorted(fleets) if fleets is not None else None,
            "which": [k for k, on in state["unit_reports"].items() if on and k != "ran"],
            "possible": state["unit_possible"],
            "flag_miles": state_flag(state)}

