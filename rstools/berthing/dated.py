"""A berthing chart over chosen dates (17 Dec 2026, the owner): each night of a period, or of the whole timetable,
with its dates over the FINISH and START columns, in place of the standard week. Each date's diagrams are those
valid on it (stays.Calendar): an STP version replaces the LTP one on its own dates, so several STP files can be
given together, and the files of two timetables give a chart across the change, the old timetable's working
(its STP or LTP) on the last night before it tied to the new one's (STP or LTP) on the first morning after it.

Each location is one sheet across every night, a sheet for each week (Friday night to the next Saturday morning,
as the standard chart), or both. When the period runs past the dates the files cover, the chart is refused with
the dates missing, so the planner can add the timetable that covers them (the window asks for it)."""
from __future__ import annotations

import copy
import datetime as _dt
import os
from typing import Callable, Dict, List, Optional, Sequence, Tuple

from typing import TYPE_CHECKING

from rstools.naming import plural

from .layout import red_note

if TYPE_CHECKING:
    from .layout import Layout

SHEETS = ("whole", "weekly", "both")
MOST_NIGHTS = 400                       # a timetable and a bit
FRIDAY = 4


class DatedError(Exception):
    """A dated chart that cannot be made, in plain words."""


class NeedsFiles(DatedError):
    """The period runs past the dates the files cover: `missing` lists the (first, last) dates no file covers."""

    def __init__(self, text: str, missing: List[Tuple[_dt.date, _dt.date]]):
        super().__init__(text)
        self.missing = missing


def days_of(first: _dt.date, last: _dt.date) -> List[_dt.date]:
    """The chart's days: each night's date from the first to the last, then the morning after the last."""
    return [first + _dt.timedelta(days=i) for i in range((last - first).days + 2)]


def covered(xmls, dates: Sequence[_dt.date]) -> List[Tuple[_dt.date, _dt.date]]:
    """The runs of dates no diagram of the files is valid on and runs on that weekday (first, last), in order. STP
    files hold only the diagrams that change, so they cover a night only when no other file is given (generate then
    says so)."""
    from .stays import _valid_on
    diagrams = _covering(xmls)
    gaps: List[Tuple[_dt.date, _dt.date]] = []
    for day in dates:
        if any(day.weekday() in d.days and _valid_on(d, day) for d in diagrams):
            continue
        if gaps and gaps[-1][1] + _dt.timedelta(days=1) == day:
            gaps[-1] = (gaps[-1][0], day)
        else:
            gaps.append((day, day))
    return gaps


def _covering(xmls) -> list:
    """The diagrams that say which dates the files cover: all but STP ones, or every one when there are no others."""
    every = [d for x in xmls for d in x.diagrams]
    return [d for d in every if not _stp(d)] or every


def _stp(d) -> bool:
    from rstools.statspack.model import plan_rank
    return plan_rank(d.plan) == plan_rank("STP")


def needs_words(gaps: Sequence[Tuple[_dt.date, _dt.date]], xmls) -> str:
    """The message for dates the files do not cover: which, what the files cover, and what to add."""
    diagrams = _covering(xmls)
    starts = sorted(d.start[:10] for d in diagrams if d.start)
    ends = sorted(d.end[:10] for d in diagrams if d.end)
    span = (f" The files cover {_dmy(starts[0])} to {_dmy(ends[-1])}." if starts and ends else "")
    if len(diagrams) < sum(len(x.diagrams) for x in xmls):
        span += " An STP file holds only the diagrams that change, so it does not cover dates on its own."
    said = ", ".join(f"{a:%d/%m/%Y}" + (f" to {b:%d/%m/%Y}" if b != a else "") for a, b in gaps)
    return (f"No timetable file covers {said}.{span} Add the Attune XML (and any STP XMLs) of the timetable that "
            "runs then, or choose dates the files cover.")


def grid_heads(dates: Sequence[_dt.date]) -> List[str]:
    """A grid sheet's night columns: 'FRI 04/06 FINISH', 'SAT 05/06 START'... (the standard chart's words)."""
    out = []
    for a, b in zip(dates, dates[1:]):
        out += [f"{_day(a)} {a:%d/%m} FINISH", f"{_day(b)} {b:%d/%m} START"]
    return out


def depot_heads(dates: Sequence[_dt.date]) -> List[str]:
    return [f"{_day(d)} {d:%d/%m}" for d in dates]


def _day(d: _dt.date) -> str:
    return ("MON", "TUE", "WED", "THUR", "FRI", "SAT", "SUN")[d.weekday()]


def weeks(dates: Sequence[_dt.date]) -> List[Tuple[int, int]]:
    """The weekly sheets' nights (first, after the last): from each Friday night to the next (both shown, as on the
    standard chart), the first from the period's start and the last to its end."""
    nights = len(dates) - 1
    # (a last night on a Friday closes the week before it, as on the standard chart: no sheet of its own)
    starts = [0] + [i for i in range(1, nights - 1) if dates[i].weekday() == FRIDAY]
    return [(a, min(b + 1, nights)) for a, b in zip(starts, starts[1:] + [nights])
            if min(b + 1, nights) > a]


def heads_on(layout: Layout, dates: Sequence[_dt.date]) -> None:
    """Every sheet of a filled dated chart given its dated columns."""
    from .layout import DepotSheet
    for sheet in layout.sheets:
        sheet.heads = depot_heads(dates) if isinstance(sheet, DepotSheet) else grid_heads(dates)


def weekly(layout: Layout, dates: Sequence[_dt.date]) -> List:
    """Each sheet of a filled dated chart cut into its weeks (weeks), named with the week's first date. A note typed
    in a day's column is on the week (or, a Friday night's, the weeks) with that column; a long one typed in the
    first column, which goes across the whole box, is on every week (5.0.36)."""
    from .layout import DepotSheet, GridSheet
    from .writer import LONG_DATA_NOTE
    out: List = []
    for a, b in weeks(dates):
        part = dates[a:b + 1]
        for sheet in layout.sheets:
            cut = copy.deepcopy(sheet)
            cut.name = f"{sheet.name} {dates[a]:%d.%m}"
            if isinstance(cut, GridSheet):
                cut.first_col, cut.week_of = 2 * a, sheet.name
            if isinstance(cut, DepotSheet):
                for dblk in cut.blocks:
                    dblk.cells = [row[2 * a:2 * b] for row in dblk.cells]
                cut.heads = depot_heads(part)
            elif isinstance(cut, GridSheet):
                for gblk in cut.blocks:
                    gblk.units = {off: row[2 * a:2 * b] for off, row in gblk.units.items()}
                    gblk.data_notes = {(off, 0 if i == 0 else i - 2 * a): t for (off, i), t in gblk.data_notes.items()
                                       if 2 * a <= i < 2 * b or (i == 0 and len(t) > LONG_DATA_NOTE)}
                cut.heads = grid_heads(part)
            out.append(cut)
    return out


def about_words(dates: Sequence[_dt.date], xmls) -> str:
    """A dated chart's Notes line on the nights it shows (read back from a chart: layout._DATED_NOTE)."""
    from . import auto
    tts = list(dict.fromkeys(auto.timetable_name(t) for t in sorted(x.start for x in xmls if x.start)))
    return (f"A dated chart of {plural(len(dates) - 1, 'night')}, {dates[0]:%a %d/%m/%Y} to {dates[-2]:%a %d/%m/%Y}: "
            "each date's diagrams are those valid on it, an STP version in place of the LTP one on its own "
            "dates" + (f", across the change from {tts[0]} to {tts[-1]}" if len(tts) > 1 else "") + ".")


def read_period(xml_paths: Sequence[str], dates: Sequence[_dt.date], log: Callable[[str], None]):
    """The XMLs for a dated chart's days (days_of), with their calendar and stays: (xmls, cal, berthing). NeedsFiles
    when they do not cover every night."""
    from .stays import Calendar, build
    from .xmlread import read_xml
    xmls = []
    for i, p in enumerate(xml_paths):
        log(f"Reading {os.path.basename(p)}")
        xmls.append(_dated_diagrams(read_xml(p, i)))
    gaps = covered(xmls, dates[:-1])        # the nights; the morning after needs no file (a unit leaving then is open)
    if gaps:
        raise NeedsFiles(needs_words(gaps, xmls), gaps)
    cal = Calendar(dates)
    return xmls, cal, build(xmls, mark_stp=any(d.plan.upper() == "S" for x in xmls for d in x.diagrams), cal=cal)


def generate(xml_paths: Sequence[str], first: _dt.date, last: _dt.date, layout_path: str = "", out_dir: str = "",
             name: str = "", issue: str = "", log: Callable[[str], None] = lambda m: None, counts: bool = False,
             progress: Callable[[float, str], None] = lambda f, m: None, operator: str = "SNGX",
             leave_out: Sequence[str] = (), add: Sequence[str] = (), show_notes: bool = True,
             sheets: str = "whole", cell_notes: Sequence[str] = (), only_changed: bool = False,
             others: Sequence[str] = (), activity_colours: Optional[dict] = None,
             rule_files: Sequence[str] = (), rule_colours: Optional[dict] = None, summary: bool = False,
             maint: bool = False, rows: str = "full", depots_done: bool = False):
    """A dated chart of the nights from `first` to `last` (both included), from every file of the timetables that
    run then (LTP and STP XMLs, of one timetable or of both sides of a change). sheets: 'whole' (a sheet a
    location across every night), 'weekly' (a sheet a location a week) or 'both'. NeedsFiles when the files
    do not cover every date; DatedError for anything else in plain words. others, activity_colours, rule_files,
    rule_colours and summary as for engine.generate (the owner, 17 Dec 2026: a dated chart has them too): other
    operators' units on every date of their weekdays, and each night's activities and rules checked with the
    diagrams of the nights around it (marks). maint as for engine.generate. Returns engine.Result."""
    from . import auto, engine as E, sets, writer
    from .xmlread import BerthingError
    if last < first:
        from rstools.fsutil import DATES_WRONG_WAY
        raise DatedError(DATES_WRONG_WAY)
    if (last - first).days + 1 > MOST_NIGHTS:
        raise DatedError(f"Choose {MOST_NIGHTS} nights or fewer.")
    if sheets not in SHEETS:
        raise DatedError("Choose a sheet for each location across the whole period, a sheet for each week, or both.")
    operator = (operator or "SNGX").upper()
    E._check_paths(list(xml_paths), "Attune XML")
    if layout_path and operator != "SNGX":
        raise BerthingError(f"A {operator} chart is laid out from the XML, so it cannot take the layout of a chart.")
    layout = E.read_layout(layout_path) if layout_path else sets.base_layout(operator)
    unread, unread_note = (sets.unread(operator), sets.unread_note(operator)) if not layout_path else ([], [])
    E._clear_units(layout)
    progress(0.1, "Reading the timetables...")
    dates = days_of(first, last)
    xmls, cal, berthing = read_period(xml_paths, dates, log)
    table = E._table()
    if operator != "SNGX":
        layout.cover = auto.operator_cover(layout.cover, operator, table)
    look = E.not_on_chart(leave_out, layout, E._names(xmls), berthing)
    picked = E.choose_sheets(layout, xmls, berthing, operator, table, leave_out, add)
    if not layout.sheets:
        raise BerthingError("No locations are left on the chart. Choose at least one location.")
    layout.cover = auto.set_cover(layout.cover, auto.timetable_name(E._ltp(xmls).start), issue, clear_issue=True)
    fleets = auto.operator_fleets(operator, table)
    extra = E._others(others, log)
    if extra is not None:
        extra = (on_dates(extra[0], cal), *extra[1:])
    marks_on = {**(activity_colours or {}), **(rule_colours or {})}
    checker = None
    if rule_colours or activity_colours:             # (the rules also say where CET and washing can be done)
        from . import rules
        progress(0.2, "Checking the berthing rules...")
        checker = rules.prepare(list(rule_files), xmls, layout, log, table)
    acts = marks(xmls, cal, berthing, marks_on, checker, depots_done) if any(marks_on.values()) else []
    holds = E._holds(rule_colours, checker, xmls, layout, table)
    full = over_lines(xmls, cal, holds) if holds is not None else []
    progress(0.4, "Placing the units...")
    _x, filled, warnings = E._fill(layout, xml_paths, log, fleets, (xmls, berthing), extra, maint)
    warnings = picked + warnings
    if all(_stp(d) for x in xmls for d in x.diagrams):
        warnings.append("Only STP files were given, and they hold only the diagrams that change: units whose diagrams "
                        "do not change are missing from the chart. Add the LTP Attune XML to show every unit.")
    if checker is not None:
        warnings += checker.warnings
    E._location_notes(filled, xmls, show_notes, log, operator)
    heads_on(filled, dates)
    cut = weekly(filled, dates) if sheets != "whole" else []
    filled.sheets = (list(filled.sheets) if sheets != "weekly" else []) + cut
    stp = any(d.plan.upper() == "S" for x in xmls for d in x.diagrams)
    informs = [about_words(dates, xmls)]
    if depots_done and any(marks_on.values()):
        from .activities import DEPOTS_DONE_NOTE
        informs.append(DEPOTS_DONE_NOTE)
    warnings += informs
    default = f"Berthing Chart {first:%d.%m.%y}-{last:%d.%m.%y}" + (f" {issue}" if issue else "")
    path = E._out(out_dir, name, default)
    where = layout_path or layout.path
    legend = E._legend(stp, operator, bool(others)) + [writer.FLAG_LEGEND] + E.mark_legend(activity_colours,
                                                                                         rule_colours, checker)
    red = E.red_tabs(filled, rule_colours)             # (22 Dec 2026: a tab with a unit to check is red)
    if red:
        legend.append(E.RED_LEGEND)
    notes_only = list(berthing.notes)
    if red:
        notes_only.append(red_note(red))
    if acts:
        notes_only += [("Missing activities and berthing rules broken:" if activity_colours and rule_colours else
                        "Berthing rules broken:" if rule_colours else "Missing activities:")] + acts
    mark = E._marking(cell_notes, only_changed, xmls, None, earlier=False)
    progress(0.7, "Writing the chart...")
    E._save(lambda: writer.write(filled, path, writer.cover_rewriter("", first.isoformat(), last.isoformat()),
                                 legend, E._notes(xml_paths, where, unread_note + full + warnings, others) + notes_only,
                                 counts,
                                 E._front(summary, auto.timetable_name(E._ltp(xmls).start), xmls, operator, table,
                                          dates), mark, rows=rows), path)
    on_chart = sum(1 for s in berthing.stays if s.first_night < len(dates) - 1)
    return E.Result(path, "", f"{plural(on_chart, 'unit stay')} placed over "
                    f"{plural(len(dates) - 1, 'night')} on {plural(len(filled.sheets), 'sheet')}."
                    + (" STP trains are in bold on lavender." if stp else ""), warnings, informs,
                    ([] if E._count(filled) else [E.NO_UNITS]) + unread + look)


def on_dates(stays, cal) -> list:
    """Other operators' stays of the standard week (rstools.berthing.others: their weekdays) on every date of the
    chart that falls on that weekday, each ending by the chart's last date."""
    import dataclasses
    out = []
    last = cal.n - 1
    for s in stays:
        for i in range(last):
            if cal.weekday(i) != s.first_night:
                continue
            nights = min(s.nights, last - i)
            dep = s.depart
            if dep is not None:
                dep = dataclasses.replace(dep, day=i + nights) if s.nights <= last - i else None
            out.append(dataclasses.replace(s, first_night=i, nights=nights, depart=dep,
                                           arrive=dataclasses.replace(s.arrive, day=i)))
    return out


def date_runs(dates: Sequence[_dt.date]) -> str:
    """Dates in order as the Notes write them, each run of days in a row as one: 'Wednesday 06/01 to Friday
    08/01, Monday 11/01'."""
    runs: List[List[_dt.date]] = []
    for d in dates:
        if runs and (d - runs[-1][-1]).days == 1:
            runs[-1].append(d)
        else:
            runs.append([d])
    return ", ".join(f"{r[0]:%A %d/%m}" + (f" to {r[-1]:%A %d/%m}" if len(r) > 1 else "") for r in runs)


def marks(xmls, cal, berthing, colours: dict, checker=None, depots_done: bool = False) -> List[str]:
    """engine._mark_activities for a dated chart: the activity and rule checks work on a week of weekdays, so each
    night is checked with the diagrams of the real dates around it (the night before and the five after, a week
    of distinct weekdays, moved inside the period at its ends), and only its own arrivals and that morning's
    departures are marked from it; nights whose week holds the same diagrams are checked once. Returns the Notes
    lines, each with its dates."""
    from . import activities as A
    from . import nextday
    from . import rules as R
    from .stays import _choose
    from .xmlread import platform
    best = _choose(xmls, None, cal)
    _b, trains = nextday.chosen(xmls)
    road = A.road_finder(trains)
    where = checker.facilities if checker is not None else None
    cars_of = checker.cars_of if checker is not None else (lambda f: None)
    names: dict = {}
    for x in xmls:
        names.update(x.locations)
    ends = nextday.load_ends()
    places = nextday.Places()
    nextday.add_signals(places, xmls)
    order = list(R.RULE_KINDS) + list(A.KINDS)
    kind_names = {**A.KIND_NAMES, **R.RULE_NAMES}
    found_for: Dict[tuple, list] = {}
    on_night: Dict[int, Dict] = {}
    for i, sig, week in _around(best, cal):
        if sig not in found_for:
            found: list = []
            links = nextday.work_out(week, trains, platform, ends, "attune", places).links if week else []
            if any(colours.get(k) for k in A.KINDS):
                found += A.check(week, links, road, where, cars_of) + \
                    A.across_versions(list({id(d): d for d in week.values()}.values()), road, where) + \
                    A.wash_timing(week, road, where, cars_of, names)
                if depots_done:
                    found = A.depots_done(found)
            if checker is not None and any(colours.get(k) for k in R.RULE_KINDS):
                found += checker.check(week, links, road)
            found_for[sig] = sorted((m for m in found if colours.get(m.kind)), key=lambda m: order.index(m.kind))
        first: Dict = {}
        for m in found_for[sig]:
            for at in m.at:
                if at[0] == cal.weekday(i):
                    first.setdefault(((i, at[1]), m.ends, m.loc), m)
        on_night[i] = first
    shown: Dict[tuple, List[int]] = {}
    for s in [*berthing.stays, *berthing.alone]:      # (alone: a departure no unit is linked into, 5.0.39)
        came = (on_night.get(s.first_night, {}).get(((s.first_night, s.unit), True, s.loc))
                if s.first_night < cal.n - 1 and s.only != "out" else None)        # (the last date is only a morning)
        goes = (on_night.get(s.depart.day, {}).get(((s.depart.day, s.depart.unit), False, s.depart.loc or s.loc))
                if s.depart is not None else None)
        s.marks = (colours[came.kind] if came else "", colours[goes.kind] if goes else "")
        rule = [m is not None and m.kind in R.RULE_NAMES for m in (came, goes)]
        s.marks_change = s.marks_rule = (rule[0], rule[1])
        for m, day in ((came, s.first_night), (goes, s.depart.day if s.depart is not None else 0)):
            if m is not None:
                sig = (m.kind, m.key, m.loc, m.road, m.train_in, m.train_out, m.why)
                if day not in shown.setdefault(sig, []):
                    shown[sig].append(day)
    lines = []
    for (kind, key, loc, rd, tin, tout, why), days in shown.items():
        when = date_runs([cal.dates[d] for d in sorted(days)])
        lines.append((names.get(loc, loc), key, min(days),
                      f"{names.get(loc, loc)}{', ' + rd if rd else ''}, {when}: {key} "
                      f"({' to '.join(t for t in (tin, tout) if t)}): {kind_names[kind]} – {why}"))
    return [text for *_k, text in sorted(lines)]


def _around(best: Dict, cal):
    """Each day of the chart with a week of the diagrams around it: (day, what tells the week from others, {(weekday,
    diagram): its version})."""
    by_day: Dict[int, Dict] = {}
    for (day, key), d in best.items():
        by_day.setdefault(day, {})[key] = d
    for i in range(cal.n):
        start = max(0, min(i - 1, cal.n - 7))           # (a whole week, kept inside the period at its ends,
        window = [j for j in range(start, start + 7) if j < cal.n]     # so plain weeks are checked once)
        week = {(cal.weekday(j), k): d for j in window for k, d in by_day.get(j, {}).items()}
        yield i, tuple(sorted((w, k, id(d)) for (w, k), d in week.items())), week


def over_lines(xmls, cal, holds) -> List[str]:
    """rules.Checker.over_lines for a dated chart: each berth over capacity, with its dates."""
    from . import nextday
    from .rules import over_line
    from .stays import _choose
    from .xmlread import platform
    _b, trains = nextday.chosen(xmls)
    ends, places = nextday.load_ends(), nextday.Places()
    nextday.add_signals(places, xmls)
    known: Dict[tuple, Dict] = {}
    shown: Dict = {}
    for i, sig, week in _around(_choose(xmls, None, cal), cal):
        if i == cal.n - 1:                              # (the last date is only a morning)
            break
        if sig not in known:
            known[sig] = holds.over(nextday.work_out(week, trains, platform, ends, "attune", places).links if week
                                    else [])
        for rule, nights in known[sig].items():
            if cal.weekday(i) in nights:
                shown.setdefault(rule, {})[i] = nights[cal.weekday(i)]
    return [over_line(rule, cars.values(), f"the night{'s' if len(cars) > 1 else ''} of "
                      + date_runs([cal.dates[i] for i in cars])) for rule, cars in shown.items()]


def _dated_diagrams(x):
    """An XML with each diagram given its file's dates where it has none of its own (startdate / enddate), so a
    file's diagrams run only on the dates it covers."""
    import dataclasses
    if any(not d.start or not d.end for d in x.diagrams):
        x.diagrams = [d if d.start and d.end else dataclasses.replace(d, start=d.start or x.start[:10],
                                                                       end=d.end or x.end[:10])
                      for d in x.diagrams]
    return x


def _dmy(iso: str) -> str:
    return f"{iso[8:10]}/{iso[5:7]}/{iso[:4]}"
