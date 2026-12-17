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
from typing import Callable, List, Sequence, Tuple

from typing import TYPE_CHECKING

from rstools.naming import plural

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
    """The runs of dates no diagram of the files is valid on and runs on that weekday (first, last), in order."""
    from .stays import _valid_on
    diagrams = [d for x in xmls for d in x.diagrams]
    gaps: List[Tuple[_dt.date, _dt.date]] = []
    for day in dates:
        if any(day.weekday() in d.days and _valid_on(d, day) for d in diagrams):
            continue
        if gaps and gaps[-1][1] + _dt.timedelta(days=1) == day:
            gaps[-1] = (gaps[-1][0], day)
        else:
            gaps.append((day, day))
    return gaps


def needs_words(gaps: Sequence[Tuple[_dt.date, _dt.date]], xmls) -> str:
    """The message for dates the files do not cover: which, what the files cover, and what to add."""
    starts = sorted(d.start[:10] for x in xmls for d in x.diagrams if d.start)
    ends = sorted(d.end[:10] for x in xmls for d in x.diagrams if d.end)
    span = (f" The files cover {_dmy(starts[0])} to {_dmy(ends[-1])}." if starts and ends else "")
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
    """Each sheet of a filled dated chart cut into its weeks (weeks), named with the week's first date."""
    from .layout import DepotSheet, GridSheet
    out: List = []
    for a, b in weeks(dates):
        part = dates[a:b + 1]
        for sheet in layout.sheets:
            cut = copy.deepcopy(sheet)
            cut.name = f"{sheet.name} {dates[a]:%d.%m}"
            if isinstance(cut, DepotSheet):
                for dblk in cut.blocks:
                    dblk.cells = [row[2 * a:2 * b] for row in dblk.cells]
                cut.heads = depot_heads(part)
            elif isinstance(cut, GridSheet):
                for gblk in cut.blocks:
                    gblk.units = {off: row[2 * a:2 * b] for off, row in gblk.units.items()}
                    gblk.data_notes = {}
                cut.heads = grid_heads(part)
            out.append(cut)
    return out


def generate(xml_paths: Sequence[str], first: _dt.date, last: _dt.date, layout_path: str = "", out_dir: str = "",
             name: str = "", issue: str = "", log: Callable[[str], None] = lambda m: None, counts: bool = False,
             progress: Callable[[float, str], None] = lambda f, m: None, operator: str = "SNGX",
             leave_out: Sequence[str] = (), add: Sequence[str] = (), show_notes: bool = True,
             sheets: str = "whole", cell_notes: Sequence[str] = (), only_changed: bool = False):
    """A dated chart of the nights from `first` to `last` (both included), from every file of the timetables that
    run then (LTP and STP XMLs, of one timetable or of both sides of a change). sheets: 'whole' (a sheet a
    location across every night), 'weekly' (a sheet a location a week) or 'both'. NeedsFiles when the files
    do not cover every date; DatedError for anything else in plain words. Returns engine.Result."""
    from . import auto, engine as E, sets, writer
    from .xmlread import BerthingError
    from .stays import Calendar, build
    from .xmlread import read_xml
    from .layout import read_chart
    from .mapping import load as load_locations
    if last < first:
        raise DatedError("The last night is before the first.")
    if (last - first).days + 1 > MOST_NIGHTS:
        raise DatedError(f"Choose {MOST_NIGHTS} nights or fewer.")
    if sheets not in SHEETS:
        raise DatedError("Choose a sheet for each location across the whole period, a sheet for each week, or both.")
    operator = (operator or "SNGX").upper()
    E._check_paths(list(xml_paths), "Attune XML")
    if layout_path and operator != "SNGX":
        raise BerthingError(f"A {operator} chart is laid out from the XML, so it cannot take the layout of a chart.")
    layout = read_chart(layout_path, load_locations()) if layout_path else sets.base_layout(operator)
    E._clear_units(layout)
    progress(0.1, "Reading the timetables...")
    xmls = []
    for i, p in enumerate(xml_paths):
        log(f"Reading {os.path.basename(p)}")
        xmls.append(_dated_diagrams(read_xml(p, i)))
    dates = days_of(first, last)
    gaps = covered(xmls, dates[:-1])        # the nights; the morning after needs no file (a unit leaving then is open)
    if gaps:
        raise NeedsFiles(needs_words(gaps, xmls), gaps)
    cal = Calendar(dates)
    berthing = build(xmls, mark_stp=any(d.plan.upper() == "S" for x in xmls for d in x.diagrams), cal=cal)
    table = E._table()
    if operator != "SNGX":
        layout.cover = auto.operator_cover(layout.cover, operator, table)
    picked = E.choose_sheets(layout, xmls, berthing, operator, table, leave_out, add)
    if not layout.sheets:
        raise BerthingError("No locations are left on the chart. Choose at least one location.")
    layout.cover = auto.set_cover(layout.cover, auto.timetable_name(E._ltp(xmls).start), issue, clear_issue=True)
    fleets = auto.operator_fleets(operator, table)
    progress(0.4, "Placing the units...")
    _x, filled, warnings = E._fill(layout, xml_paths, log, fleets, (xmls, berthing), None)
    warnings = picked + warnings
    E._location_notes(filled, xmls, show_notes, log, operator)
    heads_on(filled, dates)
    cut = weekly(filled, dates) if sheets != "whole" else []
    filled.sheets = (list(filled.sheets) if sheets != "weekly" else []) + cut
    stp = any(d.plan.upper() == "S" for x in xmls for d in x.diagrams)
    tts = sorted({auto.timetable_name(x.start) for x in xmls if getattr(x, "start", "")})
    informs = [f"A dated chart of {plural(len(dates) - 1, 'night')}, {first:%a %d/%m/%Y} to {last:%a %d/%m/%Y}: "
               "each date's diagrams are those valid on it, an STP version in place of the LTP one on its own "
               "dates" + (f", across the change from {tts[0]} to {tts[-1]}" if len(tts) > 1 else "") + "."]
    informs.append("Missing activities, berthing rules, other operators' trains and the front page are not shown on "
                   "a dated chart; make the standard week's chart for them.")
    warnings += informs
    default = f"Berthing Chart {first:%d.%m.%y}-{last:%d.%m.%y}" + (f" {issue}" if issue else "")
    path = E._out(out_dir, name, default)
    where = layout_path or layout.path
    legend = E._legend(stp, operator) + [writer.FLAG_LEGEND]
    mark = E._marking(cell_notes, only_changed, xmls, None, earlier=False)
    progress(0.7, "Writing the chart...")
    E._save(lambda: writer.write(filled, path, writer.cover_rewriter("", first.isoformat(), last.isoformat()),
                                 legend, E._notes(xml_paths, where, warnings) + list(berthing.notes), counts,
                                 None, mark), path)
    on_chart = sum(1 for s in berthing.stays if s.first_night < len(dates) - 1)
    return E.Result(path, "", f"{plural(on_chart, 'unit stay')} placed over "
                    f"{plural(len(dates) - 1, 'night')} on {plural(len(filled.sheets), 'sheet')}."
                    + (" STP trains are in bold on lavender." if stp else ""), warnings, informs)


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
