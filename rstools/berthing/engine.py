"""Berthing chart runs: make a chart from Attune XML(s), add a round of changes to a chart (an updated XML
against the original one), or compare two charts."""
from __future__ import annotations

import dataclasses
import datetime
import os
import re
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

from rstools.run_texts import warned
from rstools import cancel, made, naming
from rstools.fsutil import given_twice, no_file, output_folder, same_file, unique_stem

from . import auto, writer
from .chart import STP_FILL, Units, place
from .compare import (carry_colours, carry_vacated, colour_name, diff_all, highlight, not_on_newer, other_days,
                      write_report)
from .layout import (COVER_DATES, DAY_COLUMNS, ORDER_ONLY_LINE, PART_LEFT, RED_TAB, DepotSheet, GridSheet,
                     Layout, changed_words, drop_other, one_sheet_each, other_label, read_chart, red_note)
from .mapping import load as load_locations
from .names import default_name  # (named here too, as before)
from .stays import build
from .xmlread import BerthingError, read_xml
from rstools.naming import plural

Log = Callable[[str], None]


@dataclass
class Result:
    chart: str
    report: str = ""
    summary: str = ""
    warnings: List[str] = field(default_factory=list)
    notes: List[str] = field(default_factory=list)      # those of the warnings that only inform: shown as notes
    look: List[str] = field(default_factory=list)       # what to look at first, said by the run and not in its output
    check: bool = False                                 # the summary itself is of things to check (clashes found)
    activities: str = ""                                # a next-day list's activities missing, in words ('' for none)
    rules: str = ""                                     # ... and its berthing rules broken


LISTED = "each listed below"                          # (below, on the chart's own Notes sheet)


def _in_window(text: str) -> str:
    """A warning as the window and the log say it: the list the chart's Notes sheet has under it is not there."""
    return text.replace(LISTED, "each listed on the chart's Notes sheet")


def log_lines(res) -> List[str]:
    """A run's warnings for its log: 'Note: ...' for those that only inform (Result.notes), else 'Warning: ...'."""
    notes = getattr(res, "notes", ())
    return ([warned(_in_window(w)) for w in getattr(res, "look", ())]
            + [warned(_in_window(w), "Note: " if w in notes else "Warning: ") for w in res.warnings])


def needs_eye(res) -> bool:
    """Whether a run's warnings need the planner's eye (more than notes that only inform)."""
    return bool(getattr(res, "check", False) or to_look_at(res))


def to_look_at(res) -> List[str]:
    """What a run leaves to look at, the most important first: what it says first (Result.look), then its warnings
    that do more than inform."""
    notes = getattr(res, "notes", ())
    return [_in_window(w) for w in (*getattr(res, "look", ()), *(w for w in res.warnings if w not in notes))]


def _table():
    from rstools.statspack.fleet import FleetTable
    return FleetTable.load()


def _front(on: bool, title: str, xmls=(), operator: str = "SNGX", table=None, dates=None):
    """The front page's title and diagram counts for writer.write (None: no front page); `dates`: a dated chart's
    dates (the counts are then the most on any of those dates, and the page has a column group for each)."""
    if not on:
        return None
    from .summary import diagram_counts
    table = table if table is not None else _table()
    counts = diagram_counts(list(xmls), auto.operator_fleets(operator, table), table, dates) if xmls else {}
    return (title, counts) if dates is None else (title, counts, list(dates))


RULES_LEGEND = "Berthing rules broken (each listed in the Notes):"


def mark_legend(activity_colours: Optional[dict], rule_colours: Optional[dict], checker=None) -> List[str]:
    """The legend's lines for the missing activities and the berthing rules broken that a chart marks."""
    from cwn_compare.options import colour_name
    out: List[str] = []
    if activity_colours:
        from . import activities as A
        out.append("Missing activities (each listed in the Notes): " + ", ".join(
            f"{A.KIND_NAMES[k]} {colour_name(c).lower()}" for k, c in activity_colours.items() if c) + " fill.")
    if rule_colours:
        from . import rules as R
        out.append(RULES_LEGEND + " " + ", ".join(
            f"{R.RULE_NAMES[k]} {colour_name(c).lower()}" for k, c in rule_colours.items()
            if c and k not in R.NOTE_KINDS and (checker is None or checker.shown(k))) + " fill.")
        said = [f"{R.RULE_NAMES[k]} {colour_name(c).lower()}" for k, c in rule_colours.items()
                if c and k in R.NOTE_KINDS and checker is not None and checker.shown(k)]
        if said:
            out.append("From the crew compendium (each listed in the Notes): " + ", ".join(said) + " fill.")
    return out


def _check_paths(paths: Sequence[str], what: str):
    if not paths or not all(paths):
        raise BerthingError(f"Choose the {what}.")
    for p in paths:
        if not os.path.isfile(p):
            raise BerthingError(no_file(p))
    twice = given_twice(paths)
    if twice:
        raise BerthingError(f"The same file is given twice ({os.path.basename(twice)}). Choose a different file for "
                            "each, or leave the second out.")


def not_on_chart(leave_out: Sequence[str], layout: Layout, names: dict, berthing) -> List[str]:
    """What to say of the places to leave out that are neither a sheet of the chart nor a location at all: a name
    mistyped, so nothing was left out for it. (Said by the run, not in the chart's notes.)"""
    sheets = {auto.norm(s.name) for s in layout.sheets}
    known = {s.loc for s in berthing.stays}
    wrong = [t for t in leave_out if t.strip() and auto.norm(t) not in sheets and not auto.find_place(t, names, known)]
    return [f"'{t}' is not a sheet or a location, so nothing was left out for it. Check how it is spelt."
            for t in wrong]


NO_UNITS = "No units were placed on the chart: none in the XML berth at its locations."


WITH_REPORT = (".xlsx", " – Change Report.xlsx")       # a chart and its change report: both names must be free


def _out(folder: str, name: str, default: str, tails=(".xlsx",)) -> str:
    folder = output_folder(folder)
    stem = naming.output_stem(name) or naming.clip(default)     # a typed '.xlsx' is dropped, the name made safe
    return os.path.join(folder, unique_stem(folder, stem, tails) + tails[0])


NEXT_DAY = ("attune", "berths")         # where next-day workings come from: Attune's notes, or the berths


def _stays(paths: Sequence[str], log: Log, next_day: str = "", keep=None, xmls=None):
    """The XML(s) and their stays, always paired as Attune's next-day notes pair them, so the chart shows the plan
    as it was made (the owner, 16 Dec 2026). next_day: 'attune' (each checked against the berths), 'berths' (also
    worked out from the berths, rstools.berthing.nextday, where that differs listed in the Notes only) or ''
    (unchecked). keep: only the diagrams of one part of a date split. xmls: already read."""
    if xmls is None:
        xmls = []
        for i, p in enumerate(paths):
            log(f"Reading {os.path.basename(p)}")
            xmls.append(read_xml(p, i))
    worked, by_berths = None, None
    if next_day in NEXT_DAY:
        from . import nextday
        log("Checking Attune's next-day workings against the berths")
        worked = nextday.from_xmls(xmls, "attune", keep)
        if next_day == "berths":
            log("Working out the next-day workings from the berths")
            by_berths = nextday.from_xmls(xmls, "berths", keep)
    berthing = build(xmls, mark_stp=len(xmls) > 1, keep=keep)
    if worked is not None:
        _mark_next(berthing, worked, _names(xmls), by_berths)
        berthing.links = list(worked.links)
    return xmls, berthing


def _mark_activities(xmls, keep, berthing, colours: dict, checker=None, depots_done: bool = False) -> List[str]:
    """Each stay whose arrival or departure diagram is missing an activity (rstools.berthing.activities), or that
    breaks a berthing rule (`checker`: rstools.berthing.rules.Checker), gets that cell filled in the kind's colour
    from `colours` (a kind left out is not marked; a broken rule before a missing activity). Returns the Notes
    lines for those on the chart's stays."""
    from . import activities as A
    from . import rules as R
    from .nextday import chosen
    best, trains = chosen(xmls, keep)
    road = A.road_finder(trains)
    found = []
    where = checker.facilities if checker is not None else None
    cars_of = checker.cars_of if checker is not None else (lambda f: None)
    if any(colours.get(k) for k in A.KINDS):
        found += A.check(best, berthing.links, road, where, cars_of) + \
            A.across_versions([d for x in xmls for d in x.diagrams], road, where, best) + \
            A.wash_timing(best, road, where, cars_of, _names(xmls))
        if depots_done:
            found = A.depots_done(found)
    if checker is not None and any(colours.get(k) for k in R.RULE_KINDS):
        found += checker.check(best, berthing.links or [], road)
    order = list(R.RULE_KINDS) + list(A.KINDS)
    kind_names = {**A.KIND_NAMES, **R.RULE_NAMES}
    first: dict = {}
    for m in sorted(found, key=lambda m: order.index(m.kind)):
        if colours.get(m.kind) and not m.midday:    # (one in the middle of its day is not at its berth's cell)
            for at in m.at:
                first.setdefault((at, m.ends, m.loc), m)
    shown = []
    names = _names(xmls)
    # (17 Dec 2026) a cell is filled only for a problem at its own berth: one elsewhere in the diagram's day (a wash
    # at Eastbourne) is in the Activities sheet, not drawn on the cell where the diagram leaves its berth
    for s in [*berthing.stays, *berthing.alone]:      # (alone: a departure no unit is linked into, 5.0.39)
        came = first.get(((s.first_night, s.unit), True, s.loc)) if s.only != "out" else None
        goes = first.get(((s.depart.day, s.depart.unit), False, s.depart.loc or s.loc)) \
            if s.depart is not None else None
        s.marks = (colours[came.kind] if came else "", colours[goes.kind] if goes else "")
        rule = [m is not None and m.kind in R.RULE_NAMES for m in (came, goes)]
        s.marks_change = s.marks_rule = (rule[0], rule[1])
        shown += [m for m in (came, goes) if m is not None and m not in shown]
    return [f"{names.get(m.loc, m.loc)}{', ' + m.road if m.road else ''}, {m.days}: {m.key} "
            f"({' to '.join(t for t in (m.train_in, m.train_out) if t)}): {kind_names[m.kind]} – {m.why}"
            for m in sorted(shown, key=lambda m: (names.get(m.loc, m.loc), m.key, m.days))]


def _mark_next(berthing, worked, names: dict, by_berths=None) -> None:
    """Each stay whose next-day working (Attune's) does not work at the berth is flagged (orange on the chart),
    with a line for each in the Notes, and a summary in the warnings. by_berths: the workings worked out from the
    berths, whose differences from Attune's notes are listed in the Notes (the chart shows Attune's)."""
    from rstools.days import DAY_NAMES
    from . import nextday
    by = {(lk.day, lk.key): lk for lk in worked.links}
    worked_out = {(lk.day, lk.key): lk for lk in (by_berths.links if by_berths is not None else [])}
    flagged = differ = 0
    detail: List[str] = []
    for s in berthing.stays:
        lk = by.get((s.first_night, s.unit))
        if lk is None:
            continue
        wrong = lk.faults
        place = f"{names.get(lk.loc, lk.loc)}" + (f", {nextday.road_words(lk.road, names.get(lk.loc, ''))}"
                                                  if lk.road else "")
        head = f"{place}, {DAY_NAMES[lk.day]} night: {lk.key} ({lk.fleet}) in on {lk.train_in}"
        if wrong:
            s.flag = " ".join(wrong)
            flagged += 1
            detail.append(f"{head}: {s.flag}")
        wo = worked_out.get((s.first_night, s.unit))
        if wo is not None and wo.agrees is False and wo.attune is not None:
            differ += 1
            s.berths_next = nextday._label(wo.next_day, wo.next_key)
            detail.append(f"{head}: worked out from the berths to {nextday._label(wo.next_day, wo.next_key)}; "
                          f"Attune's notes give {nextday._label(*wo.attune)}, as the chart shows.")
    for f in worked.flags:
        detail.append(f)
    if by_berths is not None:
        line = berths_note(by_berths.counts()["agree"], differ)
    else:
        line = "Attune's next-day workings were checked against the berths."
    n = flagged + len(worked.flags)
    line += (f" {plural(n, 'working')} {naming.agree(n, 'does', 'do')} not work at the berth: units marked in light "
             f"orange, {LISTED}." if n else " Every one works at the berth.")
    berthing.warnings.append(line)
    if detail:
        berthing.notes.extend(["Next-day workings:"] + detail)


def _long_term(d) -> bool:
    """Whether a diagram is an LTP version (or has no plan given): only those make date splits. An STP or draft
    version replaces the LTP one on its own dates (rstools.statspack.model.on_day), which is no date split."""
    from rstools.statspack.model import plan_rank
    return plan_rank(d.plan) <= plan_rank("LTP")


def _items(xmls) -> list:
    """The XML(s)' LTP diagrams (_long_term) as datesplit.Dated, each by what it is (_diagram_what)."""
    from rstools import datesplit as DS
    return [DS.Dated(DS.parse(d.start), DS.parse(d.end), frozenset(d.days), _diagram_what(d))
            for x in xmls for d in x.diagrams if _long_term(d)]


def date_spans(xmls) -> list:
    """Every part of the XML(s)' timetable where the LTP diagrams differ (rstools.datesplit): one Span when none
    do. STP versions (an STP export attached) make none (_long_term). A run shows shown_parts."""
    from rstools import datesplit as DS
    # (an STP export dated past the LTP's end is no part of its own)
    first, last = (DS.parse(t) for t in _span([x for x in xmls if any(map(_long_term, x.diagrams))] or xmls))
    if first is None or last is None:
        return []
    return DS.spans(_items(xmls), first, last)


def shown_parts(xmls, show: bool = False) -> Tuple[list, list]:
    """The parts a run shows, and those it leaves out (datesplit.settle; each with its kind): staggered changes
    and small splits taken into the part beside them, which shows its own diagrams over their dates, and short
    weeks left out; none when `show` (Show short weeks and small splits)."""
    from rstools import datesplit as DS
    shown, short, small = DS.settle(date_spans(xmls), _items(xmls), show)
    return shown, sorted(short + small, key=lambda s: s.start)


def left_out_rows(hidden) -> List[List[str]]:
    """A run's About rows for the parts it left out (shown_parts): short weeks, and staggered changes and small
    splits taken in."""
    rows = []
    for title, kinds in (("Short weeks left out", ("crossover", "short")), ("Staggered changes taken in", ("stagger",)),
                         ("Small splits taken in", ("small",))):
        some = [s for s in hidden if s.kind in kinds]
        if some:
            rows.append([title, ", ".join(s.dates() for s in some)])
    return rows


def next_day_list(xml_paths: Sequence[str], out_dir: str = "", name: str = "", next_day: str = "berths",
                  split_dates: bool = False, split_names: Optional[dict] = None, log: Log = lambda m: None,
                  progress: Callable[[float, str], None] = lambda f, m: None, rule_files: Sequence[str] = (),
                  check_rules: bool = True, short_weeks: bool = False, part: str = "", operators: Sequence[str] = (),
                  cell_notes: Sequence[str] = ()) -> Result:
    """The next-day diagram numbers of an XML (or LTP and STP XMLs) as a workbook: every unit that ends a diagram,
    where it berths, the diagram it works next as worked out from the berths ('berths') or as Attune's notes give
    it, checked against the berths ('attune'), and Attune's own. With split_dates, a sheet for each part of a date
    split; a short week (datesplit.short_weeks) is left out unless `short_weeks`. check_rules: the units that
    break a berthing rule (rstools.berthing.rules: the built-in chart's notes
    and capacities, and each TPR or rule book in `rule_files`), with every rule read. operators: only the units
    whose arriving diagram is one of theirs are listed (check_operators; none: all), worked out with every unit at
    the berths. cell_notes: hover notes on each unit's row (writer.NOTE_KINDS; 4.37.31)."""
    from rstools import datesplit as DS
    from rstools.days import DAY_NAMES
    from . import nextday
    if next_day not in NEXT_DAY:
        raise BerthingError(f"'{next_day}' is not a way to find next-day workings: use attune or berths.")
    _check_paths(list(xml_paths), "Attune XML")
    xmls = []
    for i, p in enumerate(xml_paths):
        log(f"Reading {os.path.basename(p)}")
        xmls.append(read_xml(p, i))
    progress(0.3, "Working out the next-day workings...")
    shown, hidden = shown_parts(xmls, short_weeks)
    whole = _whole_keep(shown, hidden)
    only = _one_part(xmls, part, split_names)
    if only is not None:
        shown, hidden, whole, split_dates = [only[0]], [], only[1], False
    spans = DS.name_all(shown, split_names or {}) if len(shown) > 1 and split_dates else []
    ends = nextday.load_ends()
    ops = check_operators(operators)
    mine = (lambda key: key_operator(key) in ops) if ops else (lambda key: True)
    keeps: List[Tuple[str, Optional[list]]] = [(s.label(), _keep_for(s, spans)) for s in spans] or [("", whole)]
    parts = [(label, nextday.from_xmls(xmls, next_day, keep, ends)) for label, keep in keeps]
    if ops:                     # (worked out with every operator's units at the berths, then listed for these)
        parts = [(label, dataclasses.replace(w, links=[lk for lk in w.links if mine(lk.key)])) for label, w in parts]
    titles: Optional[List[str]] = None
    if spans:
        # (4.37.25, the owner's choice: the main part's sheet first, with every part whose list is the same; parts
        # whose lists are alike share a sheet, which names all their dates)
        listed = {s: repr(nextday.list_rows(w, _names(xmls))) for s, (_l, w) in zip(spans, parts)}
        first = DS.main(spans)
        groups = DS.grouped(first, spans, lambda s: None if listed[s] == listed[first] else listed[s])
        at = [spans.index(g[0]) for g in groups]
        keeps = [(DS.parts_words(g), keeps[i][1]) for g, i in zip(groups, at)]
        parts = [(label, parts[i][1]) for (label, _k), i in zip(keeps, at)]
        titles = [min(g, key=lambda s: s.start).label() for g in groups]     # (each sheet by its first dates)
    from . import activities
    from . import rules, sets
    progress(0.5, "Checking the berthing rules...")       # (they also say where CET and washing can be done)
    checker = rules.prepare(list(rule_files), xmls, sets.base_layout("SNGX"), log, _table())
    missing = [(label, [m for m in got if mine(m.key)])
               for label, got in activities.for_parts(xmls, [(label, keep, w) for (label, keep), (_l, w)
                                                              in zip(keeps, parts)],
                                                      checker.facilities, checker.cars_of)]
    broken = None
    if check_rules:
        broken = [(label, [m for m in got if mine(m.key)])
                  for label, got in checker.for_parts(xmls, [(label, keep, w) for (label, keep), (_l, w)
                                                             in zip(keeps, parts)])]
    progress(0.7, "Writing the list...")
    path = _out(out_dir, *_part_stem(name, default_name("next", xml_paths, timetable=_timetable(xmls)), only))
    about = [["Made from", ", ".join(os.path.basename(p) for p in xml_paths)],
             ["Made", made.text()],
             ["Next-day workings", "Worked out from the berths" if next_day == "berths" else
              "Attune's notes, checked against the berths"]]
    if spans:
        about.append(["Date splits", ", ".join(s.label() for s in spans)])
    if ops:
        about.append(["Operators", ", ".join(ops) + " only"])
    about += left_out_rows(hidden)
    if only is not None:
        about.append(["Date split", only[0].label() + (f" ({only[0].dates()})" if only[0].name else "")])
    if check_rules:
        about.append(["Berthing rules from", ", ".join(["The built-in berthing chart"] +
                                                       [os.path.basename(p) for p in rule_files])])
    notes = None
    mark = _marking(cell_notes, False, xmls)
    if mark is not None:
        from . import writer
        from .layout import Cell

        def note_for(keep):
            best = nextday.chosen(xmls, keep)[0]
            return lambda lk: writer.note_text(Cell("", about=nextday.link_about(lk, best)), mark)
        notes = [note_for(keep) for _label, keep in keeps]
    from . import unitorder
    progress(0.6, "Checking the order of coupled units...")
    order = [(label, unitorder.check(xmls, keep, ends)) for label, keep in keeps]
    if ops:
        order = [(label, dataclasses.replace(got, departures=[d for d in got.departures if mine(d.attune[0])]))
                 for label, got in order]
    _save(lambda: nextday.write_list(parts, _names(xmls), path, about, missing,
                                     checker.placed if check_rules else None, broken, titles, notes,
                                     order), path)
    total = sum(w.counts()["links"] for _l, w in parts)
    differ = sum(w.counts()["differ"] for _l, w in parts)
    check = sum(w.counts()["flagged"] for _l, w in parts)
    warnings = []
    days = {day for x in xmls for d in x.diagrams for day in d.days}
    absent = [DAY_NAMES[i] for i in range(7) if i not in days]
    if absent:
        warnings.append("The XML has no diagrams for " + ", ".join(absent) + ", so no next-day working can be "
                        "worked out into or across those days. Use an export covering the whole week.")
    absent_acts, broke = activities.summary(missing), ""
    if absent_acts:
        warnings.append(absent_acts)
    info = [short_weeks_note(hidden, shown)] if hidden else []
    warnings += info + split_flags(xmls, shown)
    if checker is not None and broken is not None:
        from . import rules
        warnings += checker.warnings
        broke = rules.summary(broken)
        if broke:
            warnings.append(broke)
    wrong = sum(1 for _l, got in order for d in got.departures if d.status in (unitorder.REVERSED, unitorder.OTHER))
    if wrong:
        warnings.append(f"{plural(wrong, 'train')} {naming.agree(wrong, 'leaves', 'leave')} a berth with "
                        f"{naming.agree(wrong, 'its', 'their')} units in another order from Attune's: see the Unit "
                        "order sheet.")
    return Result(path, "", next_day_summary(total, differ, check), warnings, info,
                  [] if total else ["No next-day working was found: no unit in the XML ends a diagram where another "
                                    "starts."], bool(check), absent_acts, broke)


def berths_note(agree: int, differ: int) -> str:
    """The chart's Notes line on next-day workings worked out from the berths: counts of 0 left out, each verb
    agreeing with its count, as the run summary (next_day_summary)."""
    details = naming.nonzero([(agree, lambda n: naming.agree(n, "agrees", "agree") + " with Attune's notes"),
                              (differ, lambda n: naming.agree(n, "differs", "differ") + " from Attune's notes")])
    return ("The chart shows Attune's next-day workings. They were also worked out from the berths (each road's "
            "platform or siding, the order units came in and which end each road is left by)"
            + (f": {details}." if details else "."))


def next_day_summary(total: int, differ: int, check: int) -> str:
    """The run summary of a next-day list: counts of 0 left out, each verb agreeing with its count."""
    details = naming.nonzero([(differ, lambda n: naming.agree(n, "differs", "differ") + " from Attune's notes"),
                              (check, lambda n: naming.agree(n, "needs", "need") + " checking")])
    return f"{plural(total, 'next-day working')} listed" + (f": {details}." if details else ".")


def describe_date_splits(xml_paths: Sequence[str], operator: str = "", short_weeks: bool = False,
                         layout_path: str = "") -> Tuple[list, dict]:
    """The date splits of an XML (or LTP and STP XMLs) and what each changes (split_details), for Name the date
    splits... `operator`: for its berthing chart, only the diagrams the chart shows count (on_chart), with
    `layout_path` the chart chosen as its layout. Short weeks (datesplit.short_weeks) are left out unless
    `short_weeks`, as the runs leave them out."""
    _check_paths(list(xml_paths), "Attune XML")
    xmls = [read_xml(p, i) for i, p in enumerate(xml_paths)]
    if operator:
        from . import sets
        layout = read_layout(layout_path) if layout_path else sets.base_layout(operator.upper())
        xmls = on_chart(xmls, operator.upper(), layout, _table())
    spans = shown_parts(xmls, short_weeks)[0]
    return spans, split_details(xmls, spans, part_kinds(xmls) if short_weeks else None)


def part_kinds(xmls) -> Dict[str, str]:
    """The kind of each part a run leaves out or takes in by default (shown_parts), by its dates: 'crossover',
    'short', 'stagger' or 'small'; for naming the parts when the planner shows them all."""
    return {s.dates(): s.kind for s in shown_parts(xmls)[1]}


# how each kind of part is called (SplitInfo.kind, datesplit.Span.kind)
PART_KINDS = {"main": "Main part", "crossover": "Crossover week", "short": "Short week", "stagger": "Staggered change",
              "small": "Small split", "": "Part"}
KIND_WHY = {"crossover": "A week or less where the export takes in the change to another timetable: left out",
            "short": "A week or less in the middle of the timetable: left out",
            "stagger": "A change that starts or ends on different weekdays: taken into the period it belongs to",
            "small": "Two weeks or less in which 1 diagram in 20 or fewer changes: taken into the part beside it"}


@dataclass(frozen=True)
class SplitInfo:
    """What a part of a date split changes: the diagrams whose version in it differs from the main part's (or that
    have none in it: `missing` of them, shown as the nearest part has them), their operators (by depot: SNGX,
    TLGN or Other) and the service groups of their passenger trains (a headcode's first two characters)."""
    diagrams: int = 0
    missing: int = 0
    operators: Tuple[str, ...] = ()
    groups: Tuple[str, ...] = ()
    main: bool = False
    kind: str = ""           # a part a run leaves out or takes in unless shown: crossover, short, stagger, small
    cause: str = ""          # its likely cause (rstools.splitcause.cause), against the main part
    changes: str = ""        # what changes (splitcause.Change.what)
    area: str = ""           # the routes and places it touches (splitcause.Change.area)
    days: str = ""           # the weekdays it changes (Mon–Fri, Sun...)

    def text(self, most: int = 0) -> str:
        """'75 diagrams – SNGX – 1F, 2H' (the main part: 'Main part'); `most` service groups named (0: all), the
        rest counted."""
        if self.main:
            return "Main part"
        if self.kind:
            plain = dataclasses.replace(self, kind="")
            return f"{PART_KINDS[self.kind]} – " + plain.text(most)
        if not self.diagrams:
            return "No diagram differs"
        return " – ".join([self.count_text()] + ([self.cause] if self.cause else [])
                          + ([self.groups_text(most)] if self.operators or self.groups else []))

    def kind_text(self) -> str:
        """'Main part', 'Part', 'Staggered change'..."""
        return PART_KINDS["main" if self.main else self.kind]

    def count_text(self) -> str:
        """'75 diagrams' ('' for the main part, 'None' when no diagram differs)."""
        return "" if self.main else plural(self.diagrams, "diagram") if self.diagrams else "None"

    def groups_text(self, most: int = 0) -> str:
        """'SNGX – 1A, 1B, 3 more': its operators and `most` service groups (0: all), the rest counted."""
        groups = list(self.groups[:most] if most else self.groups)
        if len(groups) < len(self.groups):
            groups.append(f"{len(self.groups) - len(groups)} more")
        return " – ".join(([", ".join(self.operators)] if self.operators else [])
                          + ([", ".join(groups)] if groups else []))

    def detail(self) -> str:
        """A sentence for a tooltip: the same, with how many have no version of their own in the part."""
        if self.kind:
            plain = dataclasses.replace(self, kind="")
            return (KIND_WHY[self.kind] + " unless Show short weeks and small splits is ticked. "
                    + plain.detail())
        if self.main or not self.diagrams:
            return ("The part most of the timetable runs in: the chart as it is." if self.main else
                    "Its diagrams are the same as the main part's.")
        n = self.diagrams
        out = (f"{plural(n, 'diagram')} {naming.agree(n, 'differs', 'differ')} from the main part"
               + (f" ({', '.join(self.operators)})" if self.operators else "") + ".")
        if self.groups:
            out += " Service groups: " + ", ".join(self.groups) + "."
        if self.missing:
            out += (f" {plural(self.missing, 'diagram')} {naming.agree(self.missing, 'has', 'have')} no version "
                    "in these dates, so the chart shows "
                    f"{naming.agree(self.missing, 'it', 'them')} as the nearest dates have "
                    f"{naming.agree(self.missing, 'it', 'them')}.")
        return out + self.why()

    def why(self) -> str:
        """' Likely cause: ... What changes (Mon–Fri): ... Area: ...' ('' without them)."""
        out = ""
        if self.cause:
            out += f" Likely cause: {self.cause}."
        if self.changes:
            out += f" What changes{f' ({self.days})' if self.days else ''}: {self.changes}."
        if self.area:
            out += f" Area: {self.area}."
        return out


def split_details(xmls, spans, kinds: Optional[Dict[str, str]] = None) -> dict:
    """Each part's SplitInfo, by its dates (Span.dates()): the main part (datesplit.main) is marked as such, and
    each part a run leaves out or takes in by its kind (`kinds` by dates, part_kinds; else the short weeks)."""
    from rstools import datesplit as DS
    if len(spans) < 2:
        return {}
    from rstools import splitcause as SC
    main = DS.main(spans)
    every = versions(main, xmls)
    out = {main.dates(): SplitInfo(main=True)}
    causes = SC.details(SC.from_xml(xmls), spans, SC.names_for(xmls))
    for span in spans:
        if span == main:
            continue
        days = span.shown().weekdays() & main.shown().weekdays()      # (a part of six days lacks the seventh's)
        base, here = _on_days(every, days), _on_days(versions(span, xmls), days)
        keys = sorted(_changed(base, here))
        ops = {key_operator(k) for k in keys}
        order = ("SNGX", "TLGN")
        why = causes.get(span.dates())
        out[span.dates()] = SplitInfo(len(keys), sum(1 for k in keys if k not in here),
                                      tuple(sorted(ops, key=lambda o: (order.index(o) if o in order else 9, o))),
                                      tuple(_groups(keys, here, base)),
                                      cause=why.cause if why else "", changes=why.what() if why else "",
                                      area=why.area() if why else "", days=why.days_text() if why else "")
    if kinds is None:
        kinds = {s.dates(): DS.short_kind(s, spans) for s in DS.short_weeks(spans)}
    for dates, kind in kinds.items():
        if dates in out and not out[dates].main:
            out[dates] = dataclasses.replace(out[dates], kind=kind)
    return out


def versions(span, xmls) -> dict:
    """Each diagram's LTP versions (_long_term) that run in a part of a date split: its key -> its diagrams."""
    runs = _runs_in(span)
    out: dict = {}
    for x in xmls:
        for d in x.diagrams:
            if _long_term(d) and runs(d):
                out.setdefault(d.key, []).append(d)
    return out


def _on_days(vs: dict, days) -> dict:
    """versions() less the diagrams that run on none of `days` (weekdays, 0 = Monday)."""
    out = {k: [d for d in ds if set(d.days) & days] for k, ds in vs.items()}
    return {k: ds for k, ds in out.items() if ds}


def _changed(base: dict, here: dict) -> set:
    """The diagrams (keys) whose versions differ between two parts (versions()), or that run in only one."""
    return {k for k in set(base) | set(here)
            if sorted(_diagram_what(d) for d in here.get(k, [])) != sorted(_diagram_what(d) for d in base.get(k, []))}


def key_operator(key: str) -> str:
    """A diagram's operator by its depot letters (BI102 -> SNGX): rstools.statspack.model.operator_of."""
    from rstools.statspack.model import operator_of
    m = re.match(r"[A-Z]+", (key or "").upper())
    return operator_of(m.group() if m else "")


def check_operators(operators: Sequence[str]) -> List[str]:
    """The operator choice (SNGX, TLGN, Other: rstools.statspack.model.OPERATORS) in its own order, refused when one
    is unknown. The date splits report, merge check, next-day list and delay check share it (4.37.31)."""
    from rstools.statspack.model import OPERATORS
    bad = [o for o in operators if o not in OPERATORS]
    if bad:
        raise BerthingError(f"'{bad[0]}' is not an operator: use " + ", ".join(OPERATORS) + ".")
    return [o for o in OPERATORS if o in operators]


def _groups(keys, *parts) -> List[str]:
    """The service groups (a headcode's first two characters, empty moves left out) of those diagrams' versions in
    the parts (versions())."""
    from rstools.statspack.trent import is_empty_headcode
    return sorted({m.train[:2].upper() for vs in parts for k in keys for d in vs.get(k, []) for m in d.moves
                   if len(m.train) >= 2 and not is_empty_headcode(m.train)})


def split_flags(xmls, spans) -> List[str]:
    """What a run says needs checking in its date splits (`spans`: the parts it shows): timetable periods that
    overlap and temporary changes that go back as they were."""
    return period_overlaps(xmls, spans) + temporary_changes(xmls, spans)


def temporary_changes(xmls, spans) -> List[str]:
    """Parts whose changes go back as they were after them (a holiday week or engineering works, say): a line for
    each."""
    out: List[str] = []
    vs = [versions(s, xmls) for s in spans]
    for i in range(1, len(spans) - 1):
        days = spans[i].shown().weekdays() & spans[i - 1].shown().weekdays()   # (a short part lacks some days)
        after = days & spans[i + 1].shown().weekdays()
        changed = _changed(_on_days(vs[i - 1], days), _on_days(vs[i], days))
        if changed and not _changed(_on_days(vs[i - 1], after), _on_days(vs[i + 1], after)):
            s, n = spans[i], len(changed)
            out.append(f"A temporary change: from {s.start:%d/%m/%y} to {s.end:%d/%m/%y}, {plural(n, 'diagram')} "
                       f"{naming.agree(n, 'changes', 'change')} and then {naming.agree(n, 'goes', 'go')} back as "
                       f"{naming.agree(n, 'it was', 'they were')}. Check it is meant to be part of this timetable "
                       "and is not an STP.")
    return out


def period_overlaps(xmls, spans) -> List[str]:
    """Where two timetable periods overlap (two leaf-fall timetables starting on different dates on different
    sides of the network, say): one change of diagrams, then, while it still runs, another change of other
    diagrams. Looked for between each three parts in a row; a line for each, to flag in the run's notes. A change
    that mostly goes back to an earlier part's diagrams (the end of a summer timetable) starts no period, and only
    diagrams whose trains change and that run on both sides count (compared on the weekdays both parts have): one
    that just ends (or starts), or whose notes alone change, is no new period."""
    from rstools import splitcause as SC
    out: List[str] = []
    if len(spans) < 3:
        return out
    vs = [versions(s, xmls) for s in spans]
    runs = [dataclasses.replace(v, notes=()) for v in SC.from_xml(xmls)]          # (notes are not running)

    memo: dict = {}

    def slots(s, days) -> dict:
        key = (s.start, s.end, frozenset(days))
        if key not in memo:
            memo[key] = SC.slots(runs, s, days)
        return memo[key]

    def changed(a, b) -> set:
        days = a.shown().weekdays() & b.shown().weekdays()
        sa, sb = slots(a, days), slots(b, days)
        return {k for (k, _wd) in set(sa) & set(sb) if sa[(k, _wd)] != sb[(k, _wd)]}

    def goes_back(keys, i: int, j: int) -> bool:
        """Whether most of `keys`, changed into part j, run there as they did in a part before i."""
        days = spans[i].shown().weekdays() & spans[j].shown().weekdays()
        sj = slots(spans[j], days)
        back = {kk for e in range(i) for (kk, wd), w in slots(spans[e], days).items()
                if kk in keys and sj.get((kk, wd)) == w}
        return len(back) * 2 > len(keys)
    for i in range(len(spans) - 2):
        first, then = changed(spans[i], spans[i + 1]), changed(spans[i + 1], spans[i + 2])
        new = then - first
        still = first - then                              # the first change runs on past the second
        if not new or not still or goes_back(first, i, i + 1) or goes_back(then, i + 1, i + 2):
            continue
        a, b = spans[i + 1], spans[i + 2]

        def groups(keys, *parts) -> str:
            found = _groups(keys, *parts)
            return f" ({', '.join(found)})" if found else ""
        out.append(f"Two timetable periods overlap: {plural(len(first), 'diagram')} change from {a.start:%d/%m/%y}"
                   f"{groups(first, vs[i], vs[i + 1])} and, while that change still runs, {len(new)} more change from "
                   f"{b.start:%d/%m/%y}{groups(new, vs[i + 1], vs[i + 2])}, as two leaf-fall timetables on different "
                   "routes would. Check the two are meant to run together.")
    return out


def _diagram_what(d) -> tuple:
    """What a diagram is, for date_spans and split_details (two alike are the same diagram)."""
    return (d.key, d.plan, tuple(sorted(d.days)), d.fleet,
            tuple((m.train, m.origin, m.dest, m.dep, m.arr, tuple(m.coupled)) for m in d.moves), tuple(d.notes))


def _runs_in(span):
    from rstools import datesplit as DS
    return lambda d: DS.runs_in(DS.Dated(DS.parse(d.start), DS.parse(d.end), frozenset(d.days), d.key), span)


def week_of(span):
    """The week a part of a date split is shown for: from its first Friday whose week as the chart runs (that
    Friday night to the next Saturday morning) lies wholly inside it, so the opening Friday night and the closing
    Saturday morning are both that part's. None when the part is too short for one."""
    from rstools import datesplit as DS
    span = span.shown()
    fri = span.start + datetime.timedelta(days=(4 - span.start.weekday()) % 7)
    sat = fri + datetime.timedelta(days=8)
    return DS.Span(fri, sat) if sat <= span.end else None


def week_words(span) -> str:
    """'week of Fri 17/09/27 to Sat 25/09/27' (the week a part is shown for), or for a part too short for one, how
    its other days are shown."""
    week = week_of(span)
    if week is None:
        return "shorter than a week: days it does not have are as the nearest part has them"
    return f"week of Fri {week.start:%d/%m/%y} to Sat {week.end:%d/%m/%y}"


def on_chart(xmls, operator: str, layout, table) -> list:
    """The XML(s) with only the diagrams a berthing chart of `operator` shows, for finding its date splits: the
    operator's own (by depot), and another operator's that berths (ends or starts) at a place on the chart and is
    a unit type the chart shows. With no place on the layout (a chart made from the XML), the places are those
    the operator's own diagrams berth at. A copy: the XML read is shared and never changed."""
    from . import rules
    fleets = auto.operator_fleets(operator, table)

    def own(d) -> bool:
        return key_operator(d.key) == operator

    def ends(d) -> set:
        return {d.moves[-1].dest, d.moves[0].origin} if d.moves else set()
    places = {tip for tip, _codes in rules.berth_ids(layout).values()} if layout is not None else set()
    if not places:
        places = {t for x in xmls for d in x.diagrams if own(d) for t in ends(d)}
    return [dataclasses.replace(x, diagrams=[d for d in x.diagrams if own(d) or (
        (fleets is None or d.fleet in fleets) and ends(d) & places)]) for x in xmls]


def _whole_keep(shown, hidden) -> Optional[list]:
    """The diagrams of the whole timetable as one, less its short weeks (datesplit.short_weeks): the main part's
    (the longest, the one most of the diagrams run in) first, then the other parts shown fill in the diagrams the
    main part has none of (None, every diagram, without a date split). STP and draft versions are taken with the
    main part's whatever their dates, so they replace the LTP version as they always do (on_day)."""
    from rstools import datesplit as DS
    if not shown or (len(shown) < 2 and not hidden):
        return None
    first = DS.main(shown)
    main = _runs_in(first)
    return [lambda d: not _long_term(d) or main(d)] + [_runs_in(s) for s in shown if s != first]


def _one_part(xmls, part: str, names=None):
    """(the part of the date splits whose dates are `part`, named, and its keep) for a file of one part only;
    None without `part`. Every part counts, the short weeks too."""
    if not part:
        return None
    from rstools import datesplit as DS
    every = DS.name_all(date_spans(xmls), names or {})
    span = next((s for s in DS.name_all(shown_parts(xmls)[0], names or {}) + every if s.dates() == part), None)
    if span is None:
        raise BerthingError(f"The XML has no date split {part}: its parts are "
                            + ", ".join(s.dates() for s in every) + ".")
    return span, _keep_for(span, every)


def _part_stem(name: str, default: str, only) -> Tuple[str, str]:
    """(name, default name) for _out: with the part's name or dates added for a file of one part."""
    if only is None:
        return name, default
    tail = f" – {only[0].name or only[0].tab()}"
    return (naming.output_stem(name) or default) + tail, default + tail


def _part_note(span) -> str:
    return (f"This file is one part of the timetable's date splits: {span.label()}"
            + (f" ({span.dates()})" if span.name else "") + ". Each part's file shows the diagrams that run then, "
            "and for a diagram with none then, the nearest part's.")


def part_dates(xml_paths: Sequence[str], operator: str = "", short_weeks: bool = False,
               layout_path: str = "") -> List[str]:
    """The dates (Span.dates()) of the parts of the XML(s)' date splits, for saving each as its own file
    (each_part): short weeks only with `short_weeks`; for a berthing chart (`operator`) only its own diagrams count
    (on_chart, with `layout_path` its layout)."""
    return [s.dates() for s in describe_date_splits(xml_paths, operator, short_weeks, layout_path)[0]]


def each_part(xml_paths: Sequence[str], run: Callable[[str], Result], operator: str = "",
              log: Log = lambda m: None, short_weeks: bool = False, layout_path: str = "") -> Result:
    """`run` once for each part of the date splits (its dates), each saved as its own file: one Result for them
    all (the first file's path; the others are in the same folder and named in the summary). Without a date
    split, `run` once for the whole timetable."""
    parts = part_dates(xml_paths, operator, short_weeks, layout_path)
    if len(parts) < 2:
        res = run("")
        one = "The XML has no date splits, so one file was saved for the whole timetable."
        return Result(res.chart, res.report, res.summary, res.warnings + [one], [*getattr(res, "notes", ()), one],
                      res.look, res.check)
    done = []
    for d in parts:
        log(f"Part {d}:")
        done.append(run(d))
    warnings: List[str] = []
    for res in done:
        warnings += [w for w in res.warnings if w not in warnings]
    return Result(done[0].chart, done[0].report,
                  f"{plural(len(done), 'file')} saved, one for each date split: "
                  + ", ".join(os.path.basename(r.chart) for r in done) + ".", warnings,
                  [n for r in done for n in getattr(r, "notes", ())],
                  list(dict.fromkeys(t for r in done for t in r.look)), any(r.check for r in done))


def timetable_keep(xmls, short_weeks: bool = False) -> Tuple[Optional[list], List[str]]:
    """For a tool that takes the timetable as one (not a part of a date split at a time): the keep that puts the
    main part's diagrams first and leaves out short weeks (_whole_keep), and the notes for its run (the short weeks
    left out, timetable periods that overlap, and which part was used)."""
    from rstools import datesplit as DS
    shown, hidden = shown_parts(xmls, short_weeks)
    notes: List[str] = []
    if len(shown) > 1:
        main = DS.main(shown)
        notes.append(f"The timetable has date splits: the diagrams of the main part ({main.dates()}) are used, and "
                     "another part's only for a diagram the main part does not have.")
    if hidden:
        notes.append(short_weeks_note(hidden, shown))
    return _whole_keep(shown, hidden), notes + split_flags(xmls, shown)


def short_weeks_note(hidden, shown=()) -> str:
    """The run's note on the parts left out (shown_parts, each with its kind): crossover weeks at the start or
    end of the export and short weeks in the middle (left out), staggered changes and small splits (taken in)."""
    from rstools import datesplit as DS
    every = sorted([*shown, *hidden], key=lambda s: s.start)
    for_kind = [s if s.kind else s.__class__(s.start, s.end, s.name, kind=DS.short_kind(s, every) if
                                              (s.end - s.start).days + 1 <= DS.SHORT_DAYS else "small")
                for s in hidden]
    small = [s for s in for_kind if s.kind == "small"]
    stagger = [s for s in for_kind if s.kind == "stagger"]
    hidden = [s for s in for_kind if s.kind in ("crossover", "short")]
    said = []
    for kind, why in (("crossover", "where the export takes in the change to another timetable"),
                      ("short", "in the middle of the timetable, after which the diagrams change again")):
        some = [s for s in hidden if s.kind == kind]
        if some:
            said.append(f"{plural(len(some), kind + ' week')} ({', '.join(s.dates() for s in some)}) "
                        f"{naming.agree(len(some), 'was', 'were')} left out: a week or less {why}.")
    if stagger:
        said.append(f"{plural(len(stagger), 'staggered change')} ({', '.join(s.dates() for s in stagger)}), "
                    "where a change starts or ends on different weekdays, "
                    f"{naming.agree(len(stagger), 'was', 'were')} taken into the period "
                    f"{naming.agree(len(stagger), 'it belongs', 'they belong')} to.")
    if small:
        said.append(f"{plural(len(small), 'small split')} ({', '.join(s.dates() for s in small)}), two weeks or "
                    "less in which 1 diagram in 20 or fewer changes, "
                    f"{naming.agree(len(small), 'was', 'were')} taken into the part beside "
                    f"{naming.agree(len(small), 'it', 'them')}, whose diagrams are shown over those dates.")
    n = len(hidden) + len(small) + len(stagger)
    return " ".join(said) + ((" Only the diagrams of the longer parts are shown." if hidden else "")
                             + " Tick Show short weeks and small splits to show "
                             f"{naming.agree(n, 'it', 'them')}, or save each date split as its own file.")


def _keep_for(span, spans=()) -> list:
    """The diagrams of one part of a date split: those of the week it is shown for (week_of), then the rest of
    the part's, then for each diagram and weekday still without one (one that ends before the part, say), the
    nearest other part's (the earlier of two as near), so every train shows on every part's tabs
    (stays._choose)."""
    def gap(other) -> int:
        return max((other.start - span.end).days, (span.start - other.end).days)
    others = sorted((s for s in spans if s != span), key=lambda s: (gap(s), s.start))
    week = week_of(span)
    return ([_runs_in(week)] if week is not None else []) + [_runs_in(span)] + [_runs_in(s) for s in others]


def _sheet_sig(sheet, fills: frozenset = frozenset()) -> tuple:
    """What a filled sheet shows of its berthing (to tell whether a date split changes it): on each berth (its
    siding, road or platform) each unit's text night by night (the unit type and car count, coupled units in
    brackets, the arrival and departure times) and its colour (387/2 or 387/3). Only those count, as the owner
    chose: not which row a unit is on, nor the STP or next-day check marking, nor anything the chart does not
    show (headcodes, diagram numbers, Attune's notes). `fills`: fills that count as well (a part's colour, where
    the planner asked to mark its diagrams that changed though the chart shows them the same)."""
    if not isinstance(sheet, GridSheet):
        return ()
    return tuple((b.label, tuple(sorted(tuple((c.text, c.colour, c.fill if c.fill in fills else "") if c is not None
                                              else ("", "", "") for c in row)
                                        for row in b.units.values())))
                 for b in sheet.blocks)


def _mark_changes(main, part, colour: str) -> List[Tuple[str, int, str]]:
    """Fill the cells of a part's copy of a sheet that differ from the main part's in `colour`: each of its rows
    not on the main tab is matched with the main row most like it (by its cells), and only the cells that differ
    are filled, each with the words that changed (Cell.words, for marking only those); a row like none is filled
    whole, and a berth the main tab does not have ('Other – ...') is all the part's. A cell the part no longer has
    (on a matched row, or a whole main row the part has no match for) is vacated (4.37.26): filled too, with a note
    of what was there, in the same place where the part leaves it free.
    Returns the vacated cells: (berth, column, note)."""
    from .compare import sheet_room
    vacated: List[Tuple[str, int, str]] = []
    room = sheet_room(part)
    # (5.0.36) by name: each side has its own 'Other – ...' berths, so the two can differ in number and place
    ours: Dict[tuple, list] = defaultdict(list)
    for b in main.blocks:
        ours[(b.label, b.section if not other_label(b.label) else "")].append(b.units)
    for pb in part.blocks:
        same_berth = ours[(pb.label, pb.section if not other_label(pb.label) else "")]
        was_there = same_berth.pop(0) if same_berth else {}

        def shown(row):
            return tuple((c.text, c.colour) if c is not None else ("", "") for c in row)
        left = [(o, shown(r)) for o, r in sorted(was_there.items())]
        rows = sorted(pb.units.items())
        odd = []
        for o, row in rows:
            same = next((k for k, (_mo, sig) in enumerate(left) if sig == shown(row)), None)
            if same is not None:
                left.pop(same)
            else:
                odd.append((o, row))
        for o, row in odd:
            mine = shown(row)
            best = max(left, key=lambda r: sum(a == b and a != ("", "") for a, b in zip(r[1], mine)), default=None)
            if best is not None and any(a == b and a != ("", "") for a, b in zip(best[1], mine)):
                left.remove(best)
            else:
                best = None
            for i, c in enumerate(row):
                if c is not None and c.text and (best is None or best[1][i] != mine[i]):
                    c.fill, c.changed = colour, True
                    if best is not None and best[1][i][0]:
                        c.words = changed_words(best[1][i][0], c.text) or None
            if best is not None:
                was = was_there[best[0]]
                for i, w in enumerate(was):
                    if w is not None and w.text and not (i < len(row) and row[i] is not None and row[i].text):
                        vacated.append(_vacate(pb, o, i, w, colour, room))
        for mo, _sig in left:                       # whole main rows the part has no match for
            for i, w in enumerate(was_there[mo]):
                if w is not None and w.text:
                    vacated.append(_vacate(pb, mo, i, w, colour, room))
    return vacated


def _vacate(blk, off: int, col: int, was, colour: str, room: Optional[int] = None) -> Tuple[str, int, str]:
    """A vacated cell put in a berth's box, nothing on the sheet moved (compare.put_vacated, 4.37.26). Returns
    (berth, column, note)."""
    from .compare import put_vacated
    from .layout import vacated_words
    note = vacated_words(was)
    put_vacated(blk, off, col, note, colour, room)
    return blk.label, col, note


def _split_sheets(main_layout: Layout, main_span, others: list, colours: Optional[dict] = None,
                  marked: bool = False, vacated: Optional[List[str]] = None, tab_colours: Optional[dict] = None,
                  suspect: Optional[List[str]] = None) -> Tuple[Layout, int]:
    """The chart with every sheet that a date split changes given tabs beside it: first the base tab (the main
    part's, under the location's own name), then a tab for each other part that shows it differently, named with
    the part's name or dates. The owner's choice (4.37.25): a part that shows a sheet as the main part does (a
    return to the base timetable after the summer, say, or a part whose diagrams differ only in their dates) has no
    tab of its own but is named on the base tab with the main part's dates; parts that show it alike share one
    tab, which names all their dates. A sheet no part changes keeps its one tab. Returns the chart and how many
    sheets were split. colours: each part's colour by its dates (Span.dates()), its changes filled in it on its
    tabs (none given: not marked). marked: the parts' diagrams that changed though the chart shows them the same
    are already filled in their part's colour, and count as a change. vacated: given a list, a line is added to it
    for each cell a part's tab shows a unit has left ('tab, berth, COLUMN: Vacated: was ...', for the Notes).
    tab_colours: each part's colour by its dates, for its tabs (22 Dec 2026, the owner: a split tab in its part's
    colour, as on the Calendar; the base tab keeps the layout's). suspect: given a list, the name of each part's tab
    that differs from its base tab only in the order of its units or their next-day workings is added to it, and
    the tab says so (ORDER_ONLY_LINE)."""
    import copy
    from rstools import datesplit as DS
    out = copy.deepcopy(main_layout)
    sheets: list = []
    split = 0
    names = [s.name for s in out.sheets]
    for i, sheet in enumerate(out.sheets):
        if not isinstance(sheet, GridSheet):
            sheets.append(sheet)
            continue

        def fills(span) -> frozenset:
            return frozenset([colours[span.dates()]]) if marked and colours and span.dates() in colours else \
                frozenset()
        own = {o[0]: o[1].sheets[i] for o in others if i < len(o[1].sheets)}

        def key(span, own=own, sheet=sheet):
            sig = _sheet_sig(own[span], fills(span))
            return None if sig == _sheet_sig(sheet, fills(span)) else sig
        groups = DS.grouped(main_span, own, key)
        if len(groups) == 1:
            sheets.append(sheet)
            continue
        split += 1
        base = sheet.name
        tabs = [(g, sheet if g[0] == main_span else own[g[0]]) for g in groups]
        for spans, part in tabs:
            first = spans[0]
            part = copy.deepcopy(part)
            left = []
            if colours and first != main_span and first.dates() in colours:
                left = _mark_changes(sheet, part, colours[first.dates()])
            lead = [(runs_words(spans), "")]
            if first == main_span:
                part.name = base                         # (the base tab: the location's own name, kept)
            else:
                part.name = DS.tab_name(base, first, names)
                part.base = base
                names.append(part.name)
                if tab_colours and first.dates() in tab_colours:
                    part.tab = tab_colours[first.dates()]
                if _order_only(sheet, own[first]):
                    lead.append((ORDER_ONLY_LINE.format(base=base), ""))
                    if suspect is not None:
                        suspect.append(part.name)
            if vacated is not None:
                vacated += [f"{part.name}, {berth}, {DAY_COLUMNS[col]}: {note}" for berth, col, note in left]
            part.preface = lead + list(part.preface)
            sheets.append(part)
    out.sheets = sheets
    return out, split


TAB_LEGEND = "Tab colours: each date split's own tabs are in its part's colour, as on the Calendar."
RED_LEGEND = ("A red tab has a unit whose next-day working does not work at the berth or that breaks a berthing "
              "rule. Once the plan is put right, the next chart made from it shows the tab in its usual colour.")


def _berth_view(sheet) -> tuple:
    """What a sheet shows berth by berth and night by night, unit numbers and the order of the units set aside:
    on each berth, for each column, the cells' texts and colours, and apart from them the trains in and out and the
    activities (22 Dec 2026: Victoria's summer tab differed only in the order Attune gave 1L06BS's units)."""
    out = []
    for b in sheet.blocks:
        cols: Dict[int, Tuple[Counter, Counter]] = defaultdict(lambda: (Counter(), Counter()))
        for row in b.units.values():
            for i, c in enumerate(row):
                if c is None or not c.text:
                    continue
                a = c.about
                cols[i][0][(c.text, c.colour)] += 1
                cols[i][1][(a.came, tuple(g[:3] for g in a.goes), a.acts) if a is not None else None] += 1
        out.append((b.label, tuple(sorted((i, tuple(sorted(t.items(), key=repr)), tuple(sorted(w.items(), key=repr)))
                                          for i, (t, w) in cols.items()))))
    return tuple(out)


def _order_only(main, part) -> bool:
    """Whether a part's copy of a sheet differs from the main part's only in the order of its units or their
    next-day workings (and so the split may only be due to an error in the plan)."""
    return isinstance(main, GridSheet) and isinstance(part, GridSheet) and _berth_view(main) == _berth_view(part)


def _faulty(sheet, rule_colours: Optional[dict]) -> bool:
    """Whether a sheet has a unit to check: a cell filled light orange (a next-day working that does not work at
    the berth), or filled for a broken berthing rule (not the kinds that are only notes)."""
    from .chart import FLAG_FILL
    from .rules import NOTE_KINDS
    faults = {c.upper()[-6:] for k, c in (rule_colours or {}).items() if c and k not in NOTE_KINDS}
    rows = ([row for b in sheet.blocks for row in b.cells] if isinstance(sheet, DepotSheet) else
            [row for b in sheet.blocks for row in b.units.values()])
    return any(c is not None and c.fill and (c.fill.upper()[-6:] == FLAG_FILL
                                             or (c.rule and c.fill.upper()[-6:] in faults))
               for row in rows for c in row)


def _rules_marked(chart: Layout) -> dict:
    """The colours of the berthing rules a chart read back marks, by kind, from its cover's legend (mark_legend)."""
    from cwn_compare.options import PRESET_COLOURS

    from .rules import NOTE_KINDS, RULE_NAMES
    presets = {n.lower(): v for n, v in PRESET_COLOURS.items()}
    out: dict = {}
    for text in (t for row in chart.cover for (t, *_x) in row.cells.values() if t.startswith(RULES_LEGEND)):
        said = text[len(RULES_LEGEND):].strip().removesuffix(" fill.")
        for k, name in RULE_NAMES.items():
            got = re.search(rf"(?:^|, ){re.escape(name)} ([^,]+)(?:,|$)", said)
            if got and k not in NOTE_KINDS:
                colour = presets.get(got.group(1), got.group(1).lstrip("#")).upper()[-6:]
                if re.fullmatch("[0-9A-F]{6}", colour):
                    out[k] = colour
    return out


def _round_red(chart: Layout, after: Layout, flagged: Sequence[str]) -> List[str]:
    """The red tabs of a chart after a round of changes (5.0.36): a tab with a next-day working that does not work at
    the berth (`flagged`: found before the round's colours went over those cells), and one that was red and still
    has a cell in a broken rule's colour. The rules themselves are checked only when a chart is made."""
    rules = set(_rules_marked(chart).values())
    was = {sh.name for sh in chart.sheets if sh.was_red}

    def broken(sh) -> bool:
        rows = [row for b in sh.blocks for row in (b.cells if isinstance(sh, DepotSheet) else b.units.values())]
        return any(c is not None and c.text and c.fill.upper()[-6:] in rules for row in rows for c in row)
    out = [sh for sh in after.sheets if sh.name in flagged or (rules and sh.name in was and broken(sh))]
    for sh in out:
        sh.tab = RED_TAB
    return [sh.name for sh in out]


def red_tabs(layout: Layout, rule_colours: Optional[dict] = None) -> List[str]:
    """(22 Dec 2026, the owner) each sheet with a unit to check (_faulty) gets a red tab; the names of those
    sheets, for the Notes (layout.red_note). Worked out each time a chart is made, so a chart of a plan put right
    has none (no line is added above a sheet's header: its rows would move between charts)."""
    out = []
    for sheet in layout.sheets:
        if isinstance(sheet, (GridSheet, DepotSheet)) and _faulty(sheet, rule_colours):
            sheet.tab = RED_TAB
            out.append(sheet.name)
    return out


def runs_words(spans) -> str:
    """A split tab's first line: the parts it shows in date order, each by its name or dates (a named part's
    dates after it), and the week the first given (the tab's own part) is shown for: 'Runs Summer (16/05/27 to
    15/09/27) and 07/10/27 to 11/12/27, week of Fri 21/05/27 to Sat 29/05/27'."""
    from rstools import datesplit as DS
    return f"Runs {DS.parts_words(spans)}, {week_words(spans[0])}"


def _ltp(xmls):
    """LOW-140: the export a chart is named and noted from: of an LTP + STP pair the LTP one (the smallest share of
    STP diagrams, then the earliest start), whatever order the files were given in."""
    def stp_share(x) -> float:
        n = len(x.diagrams)
        return sum(1 for d in x.diagrams if d.plan.upper() == "S") / n if n else 1.0
    return min(xmls, key=lambda x: (stp_share(x), x.start or "9999"))


def _span(xmls):
    """The dates every export together covers: (earliest start, latest end); '' where none gives one."""
    starts = [x.start for x in xmls if x.start]
    ends = [x.end for x in xmls if x.end]
    return (min(starts) if starts else "", max(ends) if ends else "")


def _fill(layout: Layout, paths: Sequence[str], log: Log, fleets=None, read=None, extra=None, maint: bool = False):
    """The layout filled from the XML(s); `extra`: other operators' (stays, warnings, names) added to it. maint:
    MAINT diagrams' units shown too (chart.place)."""
    import dataclasses
    xmls, berthing = read if read is not None else _stays(paths, log)
    warnings = list(berthing.warnings)
    _learn_stabling(berthing, _names(xmls), _operator_of(layout), fleets, paths[0] if paths else "", log)
    if extra is not None and extra[0]:
        berthing = dataclasses.replace(berthing, stays=list(berthing.stays) + list(extra[0]))
    if extra is not None:
        warnings += extra[1]
    locations = load_locations()
    if locations.warning:
        warnings.append(locations.warning)
    filled = place(layout, berthing, auto.with_auto_berths(locations, layout), Units(_table()), warnings, fleets,
                   _names(xmls), maint)
    return xmls, filled, warnings


def _learn_stabling(berthing, names: dict, operator: str, fleets, source: str, log: Log):
    """Places the operator's units berth overnight that are neither depots nor known stabling locations are added
    to Settings > Stabling locations (and said in the log). Never stops the chart."""
    try:
        from rstools.statspack.stabling import learn
        from rstools.statspack.units import Depots
        depots = Depots.load(names)
        found = auto.places(berthing, names, depots, (), fleets)
        learn([(p.tiploc, p.name, operator) for p in found if not p.depot], lambda t: bool(depots.depot_of(t)),
              source, log)
    except Exception as exc:                          # never stops the chart, but is diagnosable
        from rstools import errorlog
        errorlog.note_once("Learning the stabling locations (berthing chart)", exc)


def _shown(layout_path: str) -> str:
    """A layout as the log names it: the built-in one without the name of the chart it was made from."""
    return "the built-in layout" if layout_path.startswith("the built-in") else layout_path


def sets_used(operator: str) -> bool:
    """True when the operator's chart starts from a saved location set (not only from the XML)."""
    from . import sets
    return sets.has_set(operator)


def _legend(stp: bool, operator: str = "SNGX", others: bool = False) -> List[str]:
    lines = writer.LEGEND if operator.upper() == "SNGX" else writer.LEGEND[1:]     # 387/2 and 387/3 colours: SNGX
    return lines + ([writer.STP_LEGEND] if stp else []) + ([writer.OTHERS_LEGEND] if others else [])


def _others(paths: Sequence[str], log: Log):
    """Other operators' stays, or None when no files are given."""
    if not paths:
        return None
    from .others import other_stays
    return other_stays(list(paths), log)


def _names(xmls) -> dict:
    out: dict = {}
    for x in xmls:
        out.update(x.locations)
    return out


def _operator_of(layout: Layout) -> str:
    """TLGN for a chart whose cover names Thameslink, else SNGX."""
    text = " ".join(t for r in layout.cover for (t, *_x) in r.cells.values()).casefold()
    return "TLGN" if "thameslink" in text else "SNGX"


def choose_sheets(layout: Layout, xmls, berthing, operator: str, table, leave_out: Sequence[str] = (),
                  add: Sequence[str] = (), names: Optional[dict] = None, blank: bool = False,
                  from_xml: Optional[bool] = None) -> List[str]:
    """The layout's sheets for the chart: made from the XML (`from_xml`; by default for TLGN when it has no saved
    location set), one for every place the operator's units berth overnight (not depots);
    less the sheets left out (by name or TIPLOC), plus a sheet for each location added (by name or TIPLOC).
    names: the location names to find an added location in (default: the XMLs'). blank: a blank chart (no
    warning that a sheet has no units). Returns warnings."""
    from rstools.statspack.units import Depots
    names = _names(xmls) if names is None else names
    fleets = auto.operator_fleets(operator, table)
    warnings: List[str] = []
    if from_xml is None:
        from . import sets
        from_xml = operator.upper() != "SNGX" and not sets.has_set(operator)
    if from_xml:
        found = auto.places(berthing, names, Depots.load(names), (), fleets)
        layout.sheets = []
        for station, group in auto.station_groups([p for p in found if not p.depot]):
            name = auto.sheet_name(station, group[0].tiploc, [s.name for s in layout.sheets])
            layout.sheets.append(auto.make_group_sheet(name, group, berthing, fleets))
    out = {auto.norm(x) for x in leave_out if x.strip()}
    if out:                         # a sheet by name; a location (TIPLOC) on its own sheet or within a station's
        kept = []
        for s in layout.sheets:
            if auto.norm(s.name) in out:
                continue
            if isinstance(s, GridSheet) and (auto.sheet_tiplocs(s) or any(b.tiploc for b in s.blocks)):
                auto.drop_locations(s, out)
                if not s.blocks:
                    continue
            kept.append(s)
        layout.sheets = kept
    if add:
        locations = auto.with_auto_berths(load_locations(), layout)
        on = auto.charted_tiplocs(layout, locations)
        known = {s.loc for s in berthing.stays}
        for text in (t for t in add if t.strip()):
            tip = auto.find_place(text, names, known)
            if not tip:
                where = "the XML" if xmls else "the app's location list"
                warnings.append(f"'{text}' is not a location in {where}, so it was not added. Use its TIPLOC or "
                                f"its name as {where} gives it.")
            elif tip in on:
                warnings.append(f"{names.get(tip, tip)} ({tip}) is already on the chart, so it was not added again.")
            else:
                name = auto.sheet_name(names.get(tip, tip), tip, [s.name for s in layout.sheets])
                layout.sheets.append(auto.make_sheet(name, tip, berthing, fleets, auto.known_berths(tip)))
                on.add(tip)
                if not blank and not any(s.loc == tip and (fleets is None or s.fleet in fleets)
                                         for s in berthing.stays):
                    warnings.append(f"No units berth overnight at {name} in the XML, so its sheet is empty.")
    return warnings


def find_places(xml_paths: Sequence[str], operator: str = "SNGX", layout_path: str = "",
                log: Log = lambda m: None) -> List[auto.Place]:
    """Where units (of the operator's types) berth overnight in the XML(s), for choosing the chart's locations;
    `on_chart` marks those the chart already has a sheet for."""
    from rstools.statspack.units import Depots
    _check_paths(list(xml_paths), "Attune XML")
    xmls, berthing = _stays(xml_paths, log)
    names = _names(xmls)
    table = _table()
    on: set = set()
    from . import sets
    if operator.upper() == "SNGX" or sets.has_set(operator):
        layout = read_layout(layout_path) if layout_path else sets.base_layout(operator)
        on = auto.charted_tiplocs(layout, auto.with_auto_berths(load_locations(), layout))
    return auto.places(berthing, names, Depots.load(names), on, auto.operator_fleets(operator, table))


def _save(fn, path: str):
    from rstools.fsutil import save_output
    save_output(fn, path, BerthingError)


@dataclass
class _Parts:
    """The date splits a chart is made with (generate): the XML(s) with only the chart's diagrams, the parts
    shown and left out, the whole timetable's keep, the main part (None without a date split), the one part of a
    file of one part, whether tabs are split by date, and each part's colours with their clashes."""
    seen: list
    spans: list
    hidden: list
    whole: Optional[list]
    main_span: Any
    only: Any
    split_dates: bool
    split_colours: Optional[dict]
    tab_colours: Dict[str, str]
    clashes: List[str]


@dataclass
class _Filling:
    """What each part of a chart is filled with (generate): the XML(s), the layout and the planner's choices that
    the main part and every other part share."""
    xml_paths: Sequence[str]
    xmls: list
    next_day: str
    layout: Layout
    fleets: Any
    extra: Any
    maint: bool
    marks: dict
    checker: Any
    depots_done: bool
    holds: Any = None               # (5.0.36) rules.Checker, for the berths over capacity listed without the rules
    full: List[str] = field(default_factory=list)       # ... their Notes lines


def read_layout(path: str) -> Layout:
    """A chart read for the layout of a new one: one sheet for each location (layout.one_sheet_each)."""
    return one_sheet_each(_usual_tabs(read_chart(path, load_locations())))


def _usual_tabs(chart: Layout) -> Layout:
    """The colour each location's red tab had before (5.0.37: a tab put right had none): the one its operator's own
    layout gives it, unless the chart's other tabs show it was not made with that layout's colours."""
    if not any(sh.was_red and not sh.tab for sh in chart.sheets):
        return chart
    from . import sets
    from .layout import place_name
    usual = {auto.norm(sh.name): sh.tab for sh in sets.base_layout(_operator_of(chart)).sheets}
    own = [sh for sh in chart.sheets if not getattr(sh, "base", "")]
    others = [sh.tab == usual.get(auto.norm(place_name(sh)), "") for sh in own if not sh.was_red]
    if 2 * sum(others) >= len(others):
        for sh in own:
            if sh.was_red and not sh.tab:
                sh.tab = usual.get(auto.norm(place_name(sh)), "")
    return chart


def _layout_for(layout_path: str, operator: str, log: Log) -> Layout:
    """A new chart's layout: that of the chart at `layout_path`, else the operator's own (its saved location set or
    the built-in one), said in the log."""
    if layout_path:
        _check_paths([layout_path], "chart to take the layout from")
        log(f"Reading the layout of {os.path.basename(layout_path)}")
        layout = read_layout(layout_path)
    else:
        from . import sets
        layout = sets.base_layout(operator)
        log(f"Using {_shown(layout.path)}" if operator == "SNGX" or sets.has_set(operator)
            else f"Making the {operator} sheets from the XML")
    return layout


def _unread_set(operator: str, layout_path: str) -> List[str]:
    """What a run says when it could not read the operator's saved locations (sets.unread), unless it took its layout
    from a chart."""
    from . import sets
    return [] if layout_path else sets.unread(operator)


def _unread_note(operator: str, layout_path: str) -> List[str]:
    """The chart's Notes line for the same (sets.unread_note)."""
    from . import sets
    return [] if layout_path else sets.unread_note(operator)


def _date_parts(xmls, operator: str, layout: Layout, short_weeks: bool, part: str, split_names: Optional[dict],
                split_dates: bool, split_colours: Optional[dict], activity_colours: Optional[dict],
                rule_colours: Optional[dict]) -> _Parts:
    """The date splits of the XML(s) as a chart of `operator` shows them (generate's choices): the parts, the main
    one, a file of one part, and each part's colour for its changes and its tabs."""
    from rstools import datesplit as DS
    seen = on_chart(xmls, operator, layout, _table())      # (only the chart's diagrams make date splits)
    spans, hidden = shown_parts(seen, short_weeks)
    whole = _whole_keep(spans, hidden)
    main_span = DS.main(spans) if len(spans) > 1 else None
    only = _one_part(seen, part, split_names)
    if only is not None:
        whole, spans, hidden, main_span, split_dates = only[1], [only[0]], [], None, False
    if main_span is not None and split_dates:
        spans = DS.name_all(spans, split_names or {})
        main_span = DS.main(spans)
    clashes: List[str] = []
    # (22 Dec 2026) a part's colour is also its tabs': none of the layout's own tab colours, nor red (a tab to check)
    marked = list((activity_colours or {}).values()) + list((rule_colours or {}).values())
    near = sorted({sh.tab.upper()[-6:] for sh in layout.sheets if getattr(sh, "tab", "")}) + [RED_TAB]
    avoid = marked + near
    tab_colours: Dict[str, str] = {}
    if split_colours is not None:
        split_colours = (DS.colours_for(spans, split_colours, avoid, near) if main_span is not None and split_dates
                         else {})
        tab_colours = dict(split_colours)
        from . import activities as A, rules as R
        clashes = DS.colour_clashes(split_colours, {s.dates(): s.label() for s in spans},
                                    {**{f"Missing activity: {A.KIND_NAMES[k]}": c
                                        for k, c in (activity_colours or {}).items()},
                                     **{f"Berthing rule broken: {R.RULE_NAMES[k]}": c
                                        for k, c in (rule_colours or {}).items()}})
    elif main_span is not None and split_dates:
        tab_colours = DS.colours_for(spans, DS.load_colours(), avoid, near)
    return _Parts(seen, spans, hidden, whole, main_span, only, split_dates, split_colours, tab_colours, clashes)


def _holds(rule_colours: Optional[dict], checker, xmls, layout: Layout, table):
    """What finds the berths over capacity for a chart's Notes when its berthing rules do not mark them (that
    lists each unit there): rules.Checker, or None (5.0.36)."""
    from . import rules
    if (rule_colours or {}).get(rules.OVER):
        return None
    return checker if checker is not None else rules.prepare([], xmls, layout, table=table)


def _pick_sheets(layout: Layout, xmls, berthing, operator: str, table, leave_out: Sequence[str],
                 add: Sequence[str]) -> List[str]:
    """A new chart's sheets chosen on its layout (choose_sheets, with the operator's cover), refused when none is
    left. Returns choose_sheets' warnings."""
    if operator != "SNGX":
        layout.cover = auto.operator_cover(layout.cover, operator, table)
    picked = choose_sheets(layout, xmls, berthing, operator, table, leave_out, add)
    if not layout.sheets:
        raise BerthingError("No locations are left on the chart. Choose at least one location." if leave_out
                            or operator == "SNGX" or sets_used(operator) else
                            f"The XML has no location where {operator} units berth overnight, so the chart would be "
                            f"empty. Check it is {operator}'s XML, or add locations with Locations on this chart...")
    return picked


def _split_parts(p: _Parts, f: _Filling, split_all: bool, filled: Layout, acts: List[str], warnings: List[str],
                 notes_only: List[str], informs: List[str], flagged: bool,
                 progress: Callable[[float, str], None]) -> Tuple[Layout, bool, bool]:
    """Each other part of a date split filled as the main part was, and the chart given their tabs
    (_split_sheets), with their lines added to acts, warnings, notes_only and informs. Returns the chart, whether
    any part has a flagged unit, and whether any sheet was split."""
    spans, main_span, seen, split_colours, tab_colours = p.spans, p.main_span, p.seen, p.split_colours, p.tab_colours
    xml_paths, xmls, next_day, layout, fleets = f.xml_paths, f.xmls, f.next_day, f.layout, f.fleets
    extra, maint, marks, checker, depots_done = f.extra, f.maint, f.marks, f.checker, f.depots_done
    parts = []
    # (5.0.20) a part's note the main part already has is the same thing again: listed once, without dates
    main_notes, main_acts = set(notes_only), set(acts)
    for other in spans:
        if other == main_span:
            continue
        progress(0.4, f"Making the {other.label()} part...")
        read_p = _stays(xml_paths, lambda m: None, next_day, _keep_for(other, spans), xmls)
        if marks:
            acts += [f"{other.label()}: {n}" for n in _mark_activities(xmls, _keep_for(other, spans), read_p[1],
                                                                        marks, checker, depots_done)
                     if n not in main_acts]
        if f.holds is not None:
            f.full += [f"{other.label()}: {t}" for t in f.holds.over_lines(read_p[1].links or []) if t not in f.full]
        colour = (split_colours or {}).get(other.dates(), "")
        if split_all and colour:
            changed = _changed(versions(main_span, seen), versions(other, seen))
            for st in read_p[1].stays:
                went = st.depart is not None and st.depart.unit in changed
                st.marks_change = (st.marks_change[0] if st.marks[0] else st.unit in changed,
                                   st.marks_change[1] if st.marks[1] else went)
                st.marks = (st.marks[0] or (colour if st.unit in changed else ""),
                            st.marks[1] or (colour if went else ""))
        _p, lay, more = _fill(layout, xml_paths, lambda m: None, fleets, read_p, extra, maint)
        parts.append((other, lay))
        warnings += [f"{other.label()}: {w}" for w in more if w not in warnings]
        notes_only += [f"{other.label()}: {n}" for n in read_p[1].notes
                       if not n.endswith(":") and n not in main_notes]
        flagged = flagged or any(s.flag for s in read_p[1].stays + read_p[1].alone)
    left: List[str] = []
    suspect: List[str] = []
    filled, n_split = _split_sheets(filled, main_span, parts, split_colours, split_all, left, tab_colours,
                                    suspect)
    split_tabs = n_split > 0
    if suspect:
        notes_only += [f"{plural(len(suspect), 'date split tab')} may only be due to an error in the plan: "
                       f"{', '.join(suspect)}. Their trains, times and roads are the same as on the base tab; "
                       "only the order of the units or their next-day workings differ."]
    if left:
        notes_only += [PART_LEFT] + left
    info = split_details(seen, spans)
    in_order = [main_span] + [s for s in spans if s != main_span]          # (the base timetable first)
    informs.append("Date splits: " + ", ".join(f"{s.label()} ({info[s.dates()].text()})" for s in in_order)
                   + ". " + (f"{plural(n_split, 'sheet')} {naming.agree(n_split, 'differs', 'differ')} "
                             "between them, so each has its base tab (the main part's, with every part that "
                             "shows it the same) and a tab for each part that shows it differently; parts "
                             "that show it alike share a tab. The other sheets are the same throughout. Each "
                             "part is shown for its first whole week (Friday night to the next Saturday "
                             "morning)." if n_split else "No sheet differs between them, so the chart has "
                             "one tab for each location."))
    return filled, flagged, split_tabs


def _part_informs(p: _Parts, depots_done: bool, marks: dict, informs: List[str], warnings: List[str]) -> None:
    """A new chart's lines that only inform (parts left out, depots taken as done, date splits not split by tab),
    added to informs and, with what its date splits need checking for (split_flags), to the warnings."""
    seen, spans, hidden, main_span, split_dates = p.seen, p.spans, p.hidden, p.main_span, p.split_dates
    if hidden:
        informs.append(short_weeks_note(hidden, spans))
    if depots_done and marks:
        from .activities import DEPOTS_DONE_NOTE
        informs.append(DEPOTS_DONE_NOTE)
    warnings += informs + split_flags(seen, spans)
    if main_span is not None and not split_dates:
        informs.append(f"The XML has date splits ({', '.join(s.dates() for s in spans)}); this chart shows the "
                       f"main part's diagrams ({main_span.dates()}), and another part's only for a diagram the "
                       "main part does not have. Tick Split tabs by date to give each part tabs of its own.")
        warnings.append(informs[-1])


def _legend_lines(p: _Parts, stp: bool, operator: str, others: Sequence[str], flagged: bool,
                  activity_colours: Optional[dict], rule_colours: Optional[dict], checker, split_tabs: bool,
                  red: List[str]) -> List[str]:
    """A new chart's legend: the unit colours, STP, other operators, the flag and the marks, then the tab colours,
    red tabs and each part's colour where the chart has them."""
    spans, main_span, split_dates = p.spans, p.main_span, p.split_dates
    split_colours, tab_colours = p.split_colours, p.tab_colours
    legend = _legend(stp, operator, bool(others)) + ([writer.FLAG_LEGEND] if flagged else []) + \
        mark_legend(activity_colours, rule_colours, checker)
    if tab_colours and split_tabs:
        legend.append(TAB_LEGEND)
    if red:
        legend.append(RED_LEGEND)
    if split_colours and main_span is not None and split_dates:
        from cwn_compare.options import colour_name
        legend.append("Changes in each part of a date split, on its tabs: " + ", ".join(
            f"{s.label()} {colour_name(split_colours[s.dates()]).lower()}" for s in spans
            if s != main_span and split_colours.get(s.dates())) + " fill.")
    return legend


def _key_for(p: _Parts, colour_key: bool, operator: str, activity_colours: Optional[dict],
             rule_colours: Optional[dict]) -> Optional[List[Tuple[str, str, str]]]:
    """A new chart's colour key (chart_key, with each part's colour for its changes); None when not asked for."""
    spans, main_span, split_dates, split_colours = p.spans, p.main_span, p.split_dates, p.split_colours
    key = None
    if colour_key:
        parts = [(split_colours[s.dates()], f"Changed in {s.label()}") for s in spans
                 if split_colours and split_dates and main_span is not None and s != main_span
                 and split_colours.get(s.dates())]
        key = chart_key(operator, activity_colours, rule_colours, parts)
    return key


def generate(xml_paths: Sequence[str], layout_path: str = "", out_dir: str = "", name: str = "", issue: str = "",
             log: Log = lambda m: None, counts: bool = False,
             progress: Callable[[float, str], None] = lambda f, m: None, operator: str = "SNGX",
             leave_out: Sequence[str] = (), add: Sequence[str] = (), others: Sequence[str] = (),
             show_notes: bool = True, summary: bool = False, next_day: str = "attune",
             split_dates: bool = False, split_names: Optional[dict] = None,
             activity_colours: Optional[dict] = None, split_colours: Optional[dict] = None,
             split_all: bool = False, rule_files: Sequence[str] = (),
             rule_colours: Optional[dict] = None, short_weeks: bool = False, part: str = "",
             cell_notes: Sequence[str] = (), only_changed: bool = False, calendar: bool = False,
             colour_key: bool = False, maint: bool = False, rows: str = "full", depots_done: bool = False) -> Result:
    """A new chart from an LTP XML (or an LTP and an STP XML: STP trains in bold on lavender), laid out like
    `layout_path` - or like the app's built-in layout when none is given. No change colours: the chart starts
    clean. `counts` adds the unit counts of each siding location.
    operator: SNGX (the built-in layout) or TLGN (a sheet for every place TLGN units berth overnight, made from
    the XML, and only TLGN units). leave_out / add: sheets left out of the layout, and locations added to it
    (by name or TIPLOC). The cover's title is the timetable the XML is for and its issue line `issue`.
    others: other operators' files (Attune XML, VPT or CIF) whose units are added in grey (rstools.berthing.others).
    show_notes: the location notes, with any edited in the app for the XML's timetable (berthing.notes); False
    leaves every note off. summary: a front page with each location's counts (berthing.summary).
    maint: MAINT diagrams' units shown too (18 Dec 2026, the owner: left off unless asked for). depots_done:
    no CET or wash problem at the major depots (activities.depots_done; 5.0.21, off unless chosen).
    next_day: 'attune' (Attune's next-day notes, checked against the berths) or 'berths' (worked out from the
    berths: rstools.berthing.nextday). split_dates: where the XML has date splits, each sheet a split changes gets
    a tab for each part, named from `split_names` (a part's dates -> its name) or by its dates. activity_colours:
    each unit whose diagram is missing an activity (rstools.berthing.activities: kind -> 'RRGGBB'; None: not
    marked) is filled in its kind's colour, and listed in the Notes. split_colours: with split_dates, what each
    part changes is filled on its tabs in its colour (a part's dates -> 'RRGGBB'; a part without one takes the next
    of datesplit.COLOURS; None: not marked); split_all also marks (and splits for) its diagrams that changed though
    the chart shows them the same. rule_colours: each unit that breaks a berthing rule (rstools.berthing.rules: the
    chart's own notes and capacities, and each TPR or rule book in `rule_files`; kind -> 'RRGGBB'; None: not
    checked) is filled in its kind's colour, and listed in the Notes. A short week (datesplit.short_weeks) is
    left out, its diagrams not shown, unless `short_weeks`. part: one part of the date splits only (its
    Span.dates()), a chart of its own (each_part), its name ending with the part's. cell_notes: the hover notes
    each train's cell gets (writer.NOTE_KINDS: 'units', 'acts', 'trains'); only_changed: a highlight marks only
    the changed words, bold in a darker shade, with no fill (writer.Marking; 4.37.26). calendar: with split_dates
    and more than one part, a Calendar tab after the cover, every date in its part's colour (4.37.31)."""
    operator = (operator or "SNGX").upper()
    if operator not in auto.OPERATORS:
        raise BerthingError(f"'{operator}' is not a chart type: use " + " or ".join(auto.OPERATORS) + ".")
    if next_day not in NEXT_DAY:
        raise BerthingError(f"'{next_day}' is not a way to find next-day workings: use attune or berths.")
    _check_paths(list(xml_paths), "Attune XML")
    if layout_path and operator != "SNGX":
        raise BerthingError(f"A {operator} chart is laid out from the XML, so it cannot take the layout of a chart.")
    layout = _layout_for(layout_path, operator, log)
    unread, unread_note = _unread_set(operator, layout_path), _unread_note(operator, layout_path)
    _clear_units(layout)
    progress(0.1, "Reading the timetable...")
    xmls = []
    for i, p in enumerate(xml_paths):
        log(f"Reading {os.path.basename(p)}")
        xmls.append(read_xml(p, i))
    dp = _date_parts(xmls, operator, layout, short_weeks, part, split_names, split_dates, split_colours,
                     activity_colours, rule_colours)
    spans, whole, main_span, only, clashes = dp.spans, dp.whole, dp.main_span, dp.only, dp.clashes
    split_dates, tab_colours = dp.split_dates, dp.tab_colours
    read = _stays(xml_paths, log, next_day, _keep_for(main_span, spans) if main_span and split_dates else whole,
                  xmls)
    xmls, berthing = read
    table = _table()
    look = not_on_chart(leave_out, layout, _names(xmls), berthing)
    picked = _pick_sheets(layout, xmls, berthing, operator, table, leave_out, add)
    first, span = _ltp(xmls), _span(xmls)
    layout.cover = auto.set_cover(layout.cover, auto.timetable_name(first.start), issue, clear_issue=True)
    extra = _others(others, log)
    fleets = auto.operator_fleets(operator, table)
    main_keep = _keep_for(main_span, spans) if main_span and split_dates else whole
    checker = None
    if rule_colours or activity_colours:             # (the rules also say where CET and washing can be done)
        from . import rules
        progress(0.2, "Checking the berthing rules...")
        checker = rules.prepare(list(rule_files), xmls, layout, log, table)
    marks = {**(activity_colours or {}), **(rule_colours or {})}
    acts = _mark_activities(xmls, main_keep, berthing, marks, checker, depots_done) if marks else []
    holds = _holds(rule_colours, checker, xmls, layout, table)
    full = holds.over_lines(berthing.links or []) if holds is not None else []
    _x, filled, warnings = _fill(layout, xml_paths, log, fleets, read, extra, maint)
    warnings = picked + warnings
    if clashes:
        warnings.append("These date splits share a colour with another mark, so the chart cannot tell them apart: "
                        + "; ".join(clashes) + ". Choose another colour under Name the date splits...")
    informs: List[str] = []                     # of the warnings, those that only inform (Result.notes)
    notes_only = list(berthing.notes)
    flagged = any(s.flag for s in berthing.stays) or any(s.flag for s in berthing.alone)
    split_tabs = False
    if main_span is not None and split_dates:
        filling = _Filling(xml_paths, xmls, next_day, layout, fleets, extra, maint, marks, checker, depots_done,
                           holds, full)
        filled, flagged, split_tabs = _split_parts(dp, filling, split_all, filled, acts, warnings, notes_only,
                                                   informs, flagged, progress)
    _part_informs(dp, depots_done, marks, informs, warnings)
    _location_notes(filled, xmls, show_notes, log, operator)
    red = red_tabs(filled, rule_colours)
    if red:
        notes_only += [red_note(red)]
    progress(0.6, "Writing the chart...")
    stp = len(xml_paths) > 1
    if only is not None:
        informs.append(_part_note(only[0]))
        warnings.append(informs[-1])
    path = _out(out_dir, *_part_stem(name, default_name("make", xml_paths, operator, issue, _timetable(xmls)), only))
    where = layout_path or (layout.path if not layout.path.startswith("the built-in") or operator == "SNGX"
                            else f"the {operator} locations in the XML")
    legend = _legend_lines(dp, stp, operator, others, flagged, activity_colours, rule_colours, checker, split_tabs,
                           red)
    if checker is not None:
        warnings += checker.warnings
    if marks:
        notes_only += ([("Missing activities and berthing rules broken:" if activity_colours and rule_colours else
                         "Berthing rules broken:" if rule_colours else "Missing activities:")] + acts) if acts else []
    key = _key_for(dp, colour_key, operator, activity_colours, rule_colours)
    mark = _marking(cell_notes, only_changed, xmls, key, earlier=False)      # (made from an XML: no earlier round)
    cal = None
    if calendar and split_dates and main_span is not None and len(spans) > 1:
        from . import splitother
        cal = lambda wb, at: splitother.add_calendar(wb, spans, at, tab_colours or None)
    _save(lambda: writer.write(filled, path, writer.cover_rewriter("", *span), legend,
                               _notes(xml_paths, where, unread_note + full + warnings, others) + notes_only,
                               counts, _front(summary, _timetable(xmls), xmls, operator, table), mark, cal,
                               rows), path)
    n = _count(filled)
    return Result(path, "", f"{plural(n, 'unit stay')} placed on {plural(len(filled.sheets), 'sheet')}." +
                  (" STP trains are in bold on lavender." if stp else ""), warnings, informs,
                  ([] if n else [NO_UNITS]) + unread + look)


def blank(operator: str = "SNGX", layout_path: str = "", xml_paths: Sequence[str] = (), out_dir: str = "",
          name: str = "", issue: str = "", timetable: str = "", start: str = "", end: str = "",
          leave_out: Sequence[str] = (), add: Sequence[str] = (), log: Log = lambda m: None,
          progress: Callable[[float, str], None] = lambda f, m: None, show_notes: bool = True,
          summary: bool = False) -> Result:
    """A blank berthing chart: the sheets, berths, capacities and notes with no units, to fill in by hand.
    SNGX: the built-in layout or your saved location set (or the layout of `layout_path`). TLGN: your saved
    location set; with none, a sheet for every place TLGN units berth overnight in the XML(s) given (not depots),
    or with no XML only the locations added. The location notes are shown unless `show_notes` is False.
    leave_out / add as for generate(); an added location is found in the XML(s), else in the app's location
    list, and its berths come from the XML, else from the berth list. The cover's title is the timetable (from
    the XML, else `timetable`) and its dates those of the XML (else start / end, ISO dates, or none)."""
    operator = (operator or "SNGX").upper()
    if operator not in auto.OPERATORS:
        raise BerthingError(f"'{operator}' is not a chart type: use " + " or ".join(auto.OPERATORS) + ".")
    if layout_path and operator != "SNGX":
        raise BerthingError(f"A {operator} chart has no layout of its own, so it cannot take the layout of a chart.")
    if xml_paths:
        _check_paths(list(xml_paths), "Attune XML")
    for iso in (start, end):
        if iso:
            try:
                datetime.date.fromisoformat(iso)
            except ValueError:
                raise BerthingError(f"'{iso}' is not a date: type it as yyyy-mm-dd, e.g. 2027-05-17.")
    if layout_path:
        _check_paths([layout_path], "chart to take the layout from")
        log(f"Reading the layout of {os.path.basename(layout_path)}")
        layout = read_layout(layout_path)
    else:
        from . import sets
        layout = sets.base_layout(operator)
    unread = _unread_set(operator, layout_path)
    _clear_units(layout)
    progress(0.1, "Reading the locations...")
    if xml_paths:
        xmls, berthing = _stays(xml_paths, log)
    else:
        from .stays import Berthing
        xmls, berthing = [], Berthing([], {}, {}, set())
    names = _names(xmls)
    if not xmls:
        from rstools.timetable.base import load_tiplocs
        names = load_tiplocs()
    table = _table()
    if operator != "SNGX":
        layout.cover = auto.operator_cover(layout.cover, operator, table)
    look = not_on_chart(leave_out, layout, names, berthing)
    warnings = choose_sheets(layout, xmls, berthing, operator, table, leave_out, add, names, blank=True)
    if not layout.sheets:
        raise BerthingError("No locations are on the chart." + (
            " A TLGN chart without an XML or a saved location set has only the locations you add: add at least one "
            "(by name or TIPLOC), choose an XML to take TLGN's berthing locations from, or make TLGN's location set in "
            "Settings > Berthing locations." if operator != "SNGX" and not xmls
            else " Choose at least one location."))
    if xmls:
        start, end = _span(xmls)
        timetable = auto.timetable_name(_ltp(xmls).start) or timetable
    layout.cover = auto.set_cover(layout.cover, timetable.strip(), issue, clear_issue=True)
    _location_notes(layout, xmls, show_notes, log, operator, timetable)
    rewrite = writer.cover_rewriter("", start, end)
    dated = bool(start and end)

    def cover(text: str) -> str:
        if not dated and COVER_DATES.fullmatch(text):
            return ""                       # the built-in chart's own dates are not this chart's
        return rewrite(text)
    progress(0.6, "Writing the chart...")
    when = _timetable(xmls) or (timetable.strip() if timetable.strip() else "")
    path = _out(out_dir, name, default_name("blank", [], operator, issue, when))
    where = layout_path or (layout.path if operator == "SNGX" else f"the {operator} locations")
    said = (f"Made {datetime.datetime.now():%d/%m/%Y %H:%M} as a blank chart, in the layout of "
            + (where if where.startswith("the ") else os.path.basename(where))
            + (" (locations from " + ", ".join(map(os.path.basename, xml_paths)) + ")" if xml_paths else "") + ".")
    _save(lambda: writer.write(layout, path, cover, _legend(False, operator),
                               [said] + _unread_note(operator, layout_path) + (warnings or []),
                               summary=_front(summary, when, xmls, operator, table)), path)
    return Result(path, "", f"Blank chart with {plural(len(layout.sheets), 'location sheet')}.", warnings,
                  look=unread + look)


def _read_all(paths: Sequence[str], log: Log) -> list:
    out = []
    for i, p in enumerate(paths):
        log(f"Reading {os.path.basename(p)}")
        out.append(read_xml(p, i))
    return out


def round_layouts(chart_path: str, original: Sequence[str], updated: Sequence[str], others: Sequence[str] = (),
                  log: Log = lambda m: None, progress: Callable[[float, str], None] = lambda f, m: None,
                  next_day: str = "", maint: bool = False):
    """A chart filled from the original XML(s) and again from the updated XML(s), as 'Add changes to a chart'
    compares them (and Side by side shows them): (chart, updated xmls, before, after, warnings). maint: MAINT
    diagrams' units shown too. A chart split by date is filled part by part and a dated one night by night, each tab
    with its own dates (berthing.rounds)."""
    log(f"Reading {os.path.basename(chart_path)}")
    progress(0.03, "Reading the chart...")
    chart = _usual_tabs(read_chart(chart_path, load_locations()))
    operator, table = _operator_of(chart), _table()
    fleets = auto.operator_fleets(operator, table)
    from . import rounds
    kind = rounds.kind_of(chart, os.path.basename(chart_path))
    if kind != rounds.PLAIN:
        fill = rounds.Fill(chart, operator, fleets, others, log, progress, next_day, maint)
        return (chart, *(rounds.dated if kind == rounds.DATED else rounds.split)(fill, original, updated))

    def keep_of(xmls):                      # (the parts the chart itself was made with: only its diagrams split it)
        return timetable_keep(on_chart(xmls, operator, chart, table))
    log("Original timetable:")
    progress(0.15, "Reading the original timetable...")
    extra = _others(others, log)            # the same on both sides: only the chart's own trains are compared
    # (worked out from the berths on both sides, so only real changes show; checked on the updated side only)
    old = _read_all(original, log)
    _x0, before, _w0 = _fill(chart, original, log, fleets, _stays(original, log, "berths" if next_day == "berths"
                                                                  else "", keep_of(old)[0], old), extra=extra,
                     maint=maint)
    log("Updated timetable:")
    progress(0.4, "Reading the updated timetable...")
    new = _read_all(updated, log)
    keep, notes = keep_of(new)
    read = _stays(updated, log, next_day, keep, new)
    xmls, after, warnings = _fill(chart, updated, log, fleets, read, extra=extra, maint=maint)
    warnings = warnings + notes
    if read[1].notes:
        warnings = warnings + [n for n in read[1].notes]
    return chart, xmls, before, after, warnings


def add_round(chart_path: str, original: Sequence[str], updated: Sequence[str], colour: str, out_dir: str = "",
              name: str = "", issue: str = "", log: Log = lambda m: None, counts: bool = False,
              progress: Callable[[float, str], None] = lambda f, m: None, others: Sequence[str] = (),
              show_notes: bool = True, summary: bool = False, next_day: str = "attune",
              cell_notes: Sequence[str] = (), only_changed: bool = False, colour_key: bool = False,
              maint: bool = False) -> Result:
    """The chart remade from the updated XML(s), with every cell that differs from the original XML(s)
    filled in `colour`, each cell a unit has left filled too with a note (4.37.26), and the chart's earlier
    highlights kept where nothing changed. Plus a change report. `show_notes`, `next_day`, `cell_notes` and
    `only_changed` as for generate. colour_key: a colour key beside each sheet (this round's colour, and any earlier
    round's as such)."""
    _check_paths([chart_path], "berthing chart to add the changes to")
    _check_paths(list(original), "original Attune XML")
    _check_paths(list(updated), "updated Attune XML")
    if next_day not in NEXT_DAY:
        raise BerthingError(f"'{next_day}' is not a way to find next-day workings: use attune or berths.")
    chart, xmls, before, after, warnings = round_layouts(chart_path, original, updated, others, log, progress,
                                                         next_day, maint)
    operator = _operator_of(chart)
    progress(0.65, "Finding the changes...")
    changes, marked, words, went = diff_all(before, after)
    flagged = [sh.name for sh in after.sheets if _faulty(sh, None)]
    left = highlight(after, marked, colour.upper(), words, went)
    from .chart import FLAG_FILL
    carry_colours(chart, after, skip=[STP_FILL, FLAG_FILL], over=[FLAG_FILL])
    left_before = carry_vacated(chart, after, [STP_FILL, FLAG_FILL], ROUND_FIRST)
    red = _round_red(chart, after, flagged)
    of_parts = {f"{sh.name}, {line}" for sh in chart.sheets if isinstance(sh, GridSheet) for line in sh.part_left}
    _location_notes(after, xmls, show_notes, log, operator)
    path = _out(out_dir, name, default_name("round", [chart_path], issue=issue), WITH_REPORT)
    report = os.path.splitext(path)[0] + " – Change Report.xlsx"
    shade = colour_name(colour) or f"#{colour.upper()[-6:]}"
    first = _ltp(xmls)
    after.cover = auto.set_cover(after.cover, auto.timetable_name(first.start), issue, clear_issue=False)
    rewrite = writer.cover_rewriter("", *_span(xmls))
    if chart.dates:                                         # (a dated chart's own nights)
        rewrite = writer.cover_rewriter("", chart.dates[0].isoformat(), chart.dates[-2].isoformat())
    cover = lambda t: _updates_line(rewrite(t), shade)
    from . import rounds
    progress(0.75, "Writing the chart...")
    stp = len(updated) > 1 if not chart.dates else any(d.plan.upper() == "S" for x in xmls for d in x.diagrams)
    _save(lambda: writer.write(after, path, cover,
                               _legend(stp, operator, bool(others)) + ([RED_LEGEND] if red else []),
                               _notes(list(updated), chart_path, warnings, others)
                               + ([red_note(red)] if red else [])
                               + _vacated_notes(left, [v for v in left_before if v not in of_parts],
                                                [v for v in left_before if v in of_parts]), counts,
                               _front(summary, _timetable(xmls), xmls, operator, dates=chart.dates or None),
                               _marking(cell_notes, only_changed, xmls,
                                        _round_key(colour_key, operator, colour, issue)),
                               rounds.calendar(chart)), path)
    about = [("Chart", os.path.basename(path)), ("Original XML", ", ".join(map(os.path.basename, original))),
             ("Updated XML", ", ".join(map(os.path.basename, updated))), ("Highlight colour", shade),
             ("Made", made.text())]
    with cancel.finishing():                # (the chart is saved: a Stop now would leave it without its report)
        progress(0.92, "Writing the change report...")
        _save(lambda: write_report(report, changes, "Berthing chart changes", about), report)
    return Result(path, report, f"{plural(len(changes), 'change')} highlighted in {shade}." if changes
                  else "No changes found between the two timetables, so nothing is highlighted.", warnings)


def compare_charts(old_path: str, new_path: str, colour: str, out_dir: str = "", name: str = "",
                   log: Log = lambda m: None, counts: bool = False,
                   progress: Callable[[float, str], None] = lambda f, m: None, summary: bool = False,
                   only_changed: bool = False, colour_key: bool = False) -> Result:
    """The newer chart, tidied, with every cell that differs from the older one filled in `colour` (its own
    earlier highlights kept) and each cell a unit has left filled too with a note (4.37.26), and a change report.
    only_changed, colour_key: as for generate (charts carry no hover notes: those need the XML)."""
    if old_path and new_path and same_file(old_path, new_path):
        raise BerthingError("The two charts selected are the same file.")
    _check_paths([old_path, new_path], "two berthing charts")
    locations = load_locations()
    log(f"Reading {os.path.basename(old_path)}")
    progress(0.05, "Reading the older chart...")
    old = read_chart(old_path, locations)
    log(f"Reading {os.path.basename(new_path)}")
    progress(0.35, "Reading the newer chart...")
    new = read_chart(new_path, locations)
    wrong = other_days(old, new)
    if wrong:
        raise BerthingError(wrong)
    progress(0.65, "Finding the changes...")
    changes, marked, words, went = diff_all(old, new)
    lost = not_on_newer(changes, new)
    red = [sh.name for sh in new.sheets if sh.was_red]      # (5.0.37) the newer chart's own red tabs stay red
    for sh in new.sheets:
        sh.tab = RED_TAB if sh.was_red else sh.tab
    highlight(new, marked, colour.upper(), words, went)    # (its change report lists the cells a unit has left: a
    #                                                          comparison's Notes only name its red tabs)
    path = _out(out_dir, name, default_name("compare", [old_path, new_path]), WITH_REPORT)
    report = os.path.splitext(path)[0] + " – Change Report.xlsx"
    shade = colour_name(colour) or f"#{colour.upper()[-6:]}"
    progress(0.75, "Writing the chart...")
    _save(lambda: writer.write(new, path, lambda t: _updates_line(t, shade), [RED_LEGEND] if red else (),
                               [red_note(red)] if red else (), counts,
                               _front(summary, ""),
                               _marking((), only_changed, (),
                                        colour_key and chart_key(
                                            _operator_of(new), changes=[(colour.upper()[-6:],
                                                                         "Changed from the older chart")]) or None)),
          path)
    about = [("Original chart", os.path.basename(old_path)), ("Updated chart", os.path.basename(new_path)),
             ("Highlight colour", shade), ("Made", made.text())] + [("Not on the newer chart", t) for t in lost]
    with cancel.finishing():                # (as for a round: the chart is saved, so its report is written too)
        progress(0.92, "Writing the change report...")
        _save(lambda: write_report(report, changes, "Berthing chart changes", about), report)
    return Result(path, report, f"{plural(len(changes), 'difference')} between the charts, highlighted in {shade}."
                  if changes else "No differences between the charts, so nothing is highlighted.", [],
                  look=lost if {auto.norm(s.name) for s in old.sheets} & {auto.norm(s.name) for s in new.sheets} else
                  ["Nothing was compared: the two charts have no location sheet in common."])


def _marking(cell_notes: Sequence[str], only_changed: bool, xmls,
             key: Optional[List[Tuple[str, str, str]]] = None, earlier: bool = True) -> Optional[writer.Marking]:
    """The writer's Marking for the planner's choices (None when nothing is chosen: the chart as before). key: the
    colour key's lines (colour_key), or None for no key."""
    bad = [k for k in cell_notes if k not in writer.NOTE_KINDS]
    if bad:
        raise BerthingError(f"'{bad[0]}' is not a note a cell can show: use " + ", ".join(writer.NOTE_KINDS) + ".")
    if not cell_notes and not only_changed and key is None:
        return None
    return writer.Marking([k for k in writer.NOTE_KINDS if k in cell_notes], _names(xmls), only_changed, key,
                          earlier)


def chart_key(operator: str = "SNGX", activity_colours: Optional[dict] = None,
               rule_colours: Optional[dict] = None, changes: Sequence[Tuple[str, str]] = ()
               ) -> List[Tuple[str, str, str]]:
    """Every colour a chart can show and what it means, for the colour key beside each sheet (4.45.1, the owner's
    choice; a sheet lists only the colours its cells show). changes: (colour, what it marks) for each highlight
    (a round's, a comparison's or a date split part's)."""
    from .chart import FLAG_FILL, GX_387, OTHER_COLOUR, SN_387
    out: List[Tuple[str, str, str]] = []
    if operator.upper() == "SNGX":
        out += [("text", GX_387, "387/2 Gatwick Express units"), ("text", SN_387, "387/3 Southern units")]
    out += [("text", OTHER_COLOUR, "Other operators' units"),
            ("fill", STP_FILL, "STP train (in bold)"),
            ("fill", FLAG_FILL, "Not as planned at the berth: the next-day working does not work there, the unit "
                                "leaves from another road, or no unit is linked into the departure (hover over the "
                                "cell, or see the Notes)")]
    for colour, what in changes:
        if colour:
            out.append(("change", colour, what))     # (a highlight: matched only on the cells it marks)
    if activity_colours:
        from . import activities as A
        out += [("fill", c, A.KEY_NAMES[k]) for k, c in activity_colours.items() if c and k in A.KEY_NAMES]
    if rule_colours:
        from . import rules as R
        out += [("fill", c, f"Berthing rule broken: {R.RULE_NAMES[k]}") for k, c in rule_colours.items() if c]
    return out


ROUND_FIRST = "92D050"               # a round's colour on a chart with none: Light green, as before (stage 12)


def unused_colour(chart_path: str) -> str:
    """The colour for a new round on a chart (stage 12 of the plan to 5.0, one default for the window and the
    command line): the first of the preset highlight colours, Light green first, that no cell of the chart is
    filled in yet (an earlier round's), and none the chart's own marks use (STP, a next-day working that does not
    work). Light green when every one is used."""
    from cwn_compare.options import PRESET_COLOURS
    from .chart import FLAG_FILL
    from .compare import cells, vacated_cells
    chart = read_chart(chart_path, load_locations())
    used = {c.fill.upper()[-6:] for found in (cells(chart), vacated_cells(chart)) for items in found.values()
            for _r, c in items if c.fill}
    used |= {STP_FILL.upper()[-6:], FLAG_FILL.upper()[-6:]}
    order = [ROUND_FIRST] + [v for v in PRESET_COLOURS.values() if v.upper() != ROUND_FIRST]
    return next((v for v in order if v.upper() not in used), ROUND_FIRST)


def _round_key(on: bool, operator: str, colour: str, issue: str) -> Optional[List[Tuple[str, str, str]]]:
    """A round's colour key (None when not asked for)."""
    if not on:
        return None
    return chart_key(operator, changes=[(colour.upper()[-6:], f"Changed in {issue}" if issue else
                                          writer.THIS_ROUND)])


def _vacated_notes(lines: Sequence[str], earlier: Sequence[str] = (), parts: Sequence[str] = ()) -> List[str]:
    """The Notes lines for the cells a unit has left (4.37.26), under their heading, then those the parts of a date
    split leave (`parts`, as the chart itself listed them: 5.0.36) and those an earlier round's units left (5.0.32),
    each under theirs."""
    out = (["Cells a unit has left, filled in the round's colour with a note:"] + list(lines)) if lines else []
    out += ([PART_LEFT] + list(parts)) if parts else []
    return out + ((["Cells a unit left in an earlier round, still filled in that round's colour with a note:"]
                   + list(earlier)) if earlier else [])


def _updates_line(text: str, shade: str) -> str:
    import re
    return re.sub(r"(?i)^(updates highlighted in )\w[\w ]*$", lambda m: m.group(1) + shade.lower(), text)


def _clear_units(layout: Layout):
    """A new chart starts without highlights (the layout chart's units are replaced anyway), without the berths made
    for its units ('Other – ...'), and with boxes as tall as its own units need."""
    for sheet in layout.sheets:
        if isinstance(sheet, GridSheet):
            drop_other(sheet)
            sheet.box_rows = 0
        for blk in sheet.blocks:
            if hasattr(blk, "units"):
                blk.units = {}


def _count(layout: Layout) -> int:
    """The unit stays placed: each night's FINISH cell, Friday night once (the chart shows it first and last,
    layout.NIGHTS)."""
    n = 0
    for sheet in layout.sheets:
        for blk in sheet.blocks:
            for row in getattr(blk, "units", {}).values():
                n += sum(1 for c in row[2::2] if c is not None and c.text and "Berth" not in c.text
                         and c.text.split(")")[-1].strip()[:1].isdecimal())
    return n


def _location_notes(layout: Layout, xmls, show: bool, log: Log, operator: str = "SNGX", timetable: str = ""):
    """The notes edited in the app for the XML's timetable (or a blank chart's `timetable`, e.g. 'May 2027') on
    the chart's berths, or every note off."""
    from . import notes
    if not show:
        notes.strip(layout)
        log("Location notes left off the chart.")
        return
    dated = [x for x in xmls if x.start]
    tt = notes.timetable_of_start(_ltp(dated).start) if dated else notes.timetable_of_name(timetable)
    n = notes.apply(layout, tt, operator=operator) if tt else 0
    if n:
        log(f"{plural(n, 'location note')} from the app's {notes.timetable_label(tt)} notes.")


def _timetable(xmls) -> str:
    dated = [x for x in xmls if x.start]
    if not dated:
        return ""
    try:
        d = datetime.date.fromisoformat(_ltp(dated).start[:10])     # a date, even with a time after it
    except ValueError:
        return ""
    return f"{naming.MONTHS[d.month - 1].title()} {d:%y}"


def _notes(xmls: Sequence[str], layout_path: str, warnings: Sequence[str], others: Sequence[str] = ()) -> List[str]:
    where = layout_path if layout_path.startswith("the ") else os.path.basename(layout_path)
    lines = [f"Made {datetime.datetime.now():%d/%m/%Y %H:%M} from " + ", ".join(map(os.path.basename, xmls))
             + f", in the layout of {where}."]
    if others:
        lines.append("Other operators' trains from " + ", ".join(map(os.path.basename, others)) + ".")
    if len(xmls) > 1:
        lines.append("LTP and STP: each day's STP diagrams replace the LTP ones; STP trains are shown in bold on a "
                     "lavender fill.")
    lines += list(warnings) or ["Nothing needs checking."]
    return lines



def make_location_set(xml_paths: Sequence[str], operator: str = "TLGN", leave_out: Sequence[str] = (),
                      add: Sequence[str] = (), log: Log = lambda m: None) -> list:
    """The sheets of a location set made from XML(s): one for every place the operator's units berth overnight
    (not depots), a berth for each platform or road used there with its codes, less `leave_out`, plus `add`.
    Saved with sets.save (Settings > Berthing locations > Make from XML...)."""
    from .layout import GridSheet, load_default
    _check_paths(list(xml_paths), "Attune XML")
    xmls, berthing = _stays(xml_paths, log)
    layout = load_default()
    warnings = choose_sheets(layout, xmls, berthing, operator, _table(), leave_out, add, from_xml=True, blank=True)
    for w in warnings:
        log(warned(w))
    for sheet in layout.sheets:
        if isinstance(sheet, GridSheet):
            for blk in sheet.blocks:
                blk.codes = blk.codes or ";".join(c for c in auto._codes(blk.label) if c)
    if not layout.sheets:
        raise BerthingError(f"No {operator} units berth overnight in the XML (away from depots), so no locations "
                            "were found.")
    return layout.sheets


def layout_sheets(layout_path: str = "", operator: str = "SNGX") -> List[str]:
    """The location sheets of the chart's layout: a chart's, else the operator's location set (the built-in
    layout for SNGX); none for TLGN with no saved set (its sheets come from the XML)."""
    from . import sets
    if not layout_path and operator.upper() != "SNGX" and not sets.has_set(operator):
        return []
    layout = read_layout(layout_path) if layout_path else sets.base_layout(operator)
    return [s.name for s in layout.sheets]
