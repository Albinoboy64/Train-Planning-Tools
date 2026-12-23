"""Diagrams run: which unit actually worked each unit diagram, from the PTAC archive (rstools.statspack.consists).

Each allocation in the archive names the unit diagram its unit was working (DiagramNo, e.g. 'BI117'), the same key
as the TRENT print's (depot and number). For each day of the archive whose day of the week was chosen, every diagram
of the plan for that day is looked for: the units that worked it in the order they worked it, their fleets and the
trains. A diagram worked by one unit of the planned fleet all day ran as planned; a change of unit during the day
is a swap; a diagram the archive never names is listed, as is a diagram of one of the plan's depots that the plan
does not have that day. Diagram numbers are the plan's own, so the archive's days should be from the timetable of
the plan (the engine warns when they are outside its dates).
"""
from __future__ import annotations

import datetime as _dt
import itertools
import re
from collections import defaultdict
from typing import Dict, List, Optional, Sequence, Tuple

from rstools.days import DAY_NAMES
from rstools.raildate import label_of

from .consists import Consists, Unit
from .units_model import DayDiagram
from .units_report import Report

LATE_MIN = 30           # minutes a train ending a diagram after midnight may run late and still be its work
PARTIAL = 0.25          # a date with fewer trains than this share of the fullest date's is a few late messages only


def _hhmm(secs: int) -> str:
    secs %= 86400
    return f"{secs // 3600:02d}:{secs % 3600 // 60:02d}"


def _depot(key: str) -> str:
    m = re.match(r"[A-Za-z]+", key)
    return m.group(0).upper() if m else ""


def _night_before(per_day: Dict[int, List[DayDiagram]], date: _dt.date, key: str, start: int) -> bool:
    """Whether work at `start` (seconds from the date's midnight) is the end of the night before's diagram of the
    same number, which the plan runs on past 24:00 (Wednesday's BI1 at 24:46 is a train dated Thursday 00:46): it
    is before that number's start on the date, and within the night before's diagram's end."""
    mins = start // 60
    if mins >= 24 * 60:
        return False
    before = {x.key.upper(): x for x in per_day.get((date.weekday() - 1) % 7, [])}.get(key)
    if before is None or before.end_min <= 24 * 60 or mins + 24 * 60 > before.end_min + LATE_MIN:
        return False
    today = {x.key.upper(): x for x in per_day.get(date.weekday(), [])}.get(key)
    return today is None or mins < today.start_min


def worked(book: Consists, per_day: Optional[Dict[int, List[DayDiagram]]] = None
           ) -> Dict[_dt.date, Dict[str, List[Tuple[int, str, Unit]]]]:
    """date -> diagram -> [(time the unit joins the train, headcode, unit)], in time order. With the plan's
    diagrams (`per_day`), a train after midnight that ends the night before's diagram is that date's, at its time
    past 24:00."""
    out: Dict[_dt.date, Dict[str, List[Tuple[int, str, Unit]]]] = defaultdict(lambda: defaultdict(list))
    for (code, _day), runs in book.trains.items():
        for ran in runs:
            for u in ran.units:
                if u.diagram:
                    key, date, start = u.diagram.upper(), ran.date, u.start
                    if per_day and _night_before(per_day, date, key, start):
                        date, start = date - _dt.timedelta(days=1), start + 86400
                    out[date][key].append((start, code, u))
    for diagrams in out.values():
        for rows in diagrams.values():
            rows.sort(key=lambda r: (r[0], r[1], r[2].number))
    return out


def full_dates(book: Consists, days: Sequence[int]) -> Tuple[List[_dt.date], List[_dt.date]]:
    """(dates to report, dates left out): the archive's dates on the chosen days of the week, less those with only
    a few trains (the late messages a file holds for the day before or after)."""
    count: Dict[_dt.date, int] = defaultdict(int)
    for runs in book.trains.values():
        for ran in runs:
            count[ran.date] += 1
    most = max(count.values(), default=0)
    keep = sorted(d for d, n in count.items() if d.weekday() in days and n >= PARTIAL * most)
    return keep, sorted(d for d in count if d.weekday() in days and d not in keep)


def _sequence(rows: List[Tuple[int, str, Unit]]) -> List[Tuple[Unit, int, str]]:
    """The units in the order they worked the diagram: (unit, when it took over, the train it took over with)."""
    out: List[Tuple[Unit, int, str]] = []
    for start, code, unit in rows:
        if not out or out[-1][0].number != unit.number:
            if any(u.number == unit.number for u, _s, _c in out):
                continue                                  # back to a unit already listed: not a new swap
            out.append((unit, start, code))
    return out


def result(planned: str, seq: List[Tuple[Unit, int, str]]) -> str:
    if not seq:
        return "Not in the archive"
    fleets_ok = all(u.fleet == planned for u, _s, _c in seq)
    if len(seq) == 1:
        return "As planned" if fleets_ok else "Other fleet"
    return "Unit swapped" if fleets_ok else "Unit swapped, other fleet"


def diagrams_run(per_day: Dict[int, List[DayDiagram]], book: Consists,
                 plan_dates: Optional[Tuple[_dt.date, _dt.date]] = None,
                 nights: Optional[Dict[int, List[DayDiagram]]] = None) -> Tuple[List[Report], List[str]]:
    """The Diagrams Run, Unit Swaps and Diagrams Run Summary tabs, and notes for the Notes tab. nights: the plan's
    diagrams for the days not chosen, whose work after midnight falls on a chosen day."""
    days = sorted(per_day)
    dates, partial = full_dates(book, days)
    by_date = worked(book, {**(nights or {}), **per_day})
    rows: List[list] = []
    swaps: List[list] = []
    summary: List[list] = []
    for date in dates:
        planned = {x.key.upper(): x for x in per_day.get(date.weekday(), [])}
        rail = label_of(date)
        depots = {_depot(k) for k in planned}
        ran = by_date.get(date, {})
        counts = dict.fromkeys(("As planned", "Unit swapped", "Other fleet", "Not in the archive"), 0)
        for key in sorted(planned):
            x = planned[key]
            seq = _sequence(ran.get(key, []))
            res = result(x.fleet, seq)
            counts["Unit swapped" if res.startswith("Unit swapped") else res] += 1
            if res == "Unit swapped, other fleet":
                counts["Other fleet"] += 1
            units = ", ".join(u.number if i == 0 else f"{u.number} from {code} {_hhmm(when)}"
                              for i, (u, when, code) in enumerate(seq))
            fleets = ", ".join(dict.fromkeys(u.fleet for u, _w, _c in seq))
            trains = len({code for _s, code, _u in ran.get(key, [])})
            rows.append([f"{date:%d/%m/%Y}", DAY_NAMES[date.weekday()], rail, key, x.fleet, units, fleets, trains,
                         res])
            for (off, _w0, _c0), (on, when, code) in itertools.pairwise(seq):
                swaps.append([f"{date:%d/%m/%Y}", DAY_NAMES[date.weekday()], rail, key, x.fleet, off.number,
                              on.number, code, _hhmm(when)])
        extra = sorted(k for k in ran if k not in planned and _depot(k) in depots)
        for key in extra:
            seq = _sequence(ran[key])
            rows.append([f"{date:%d/%m/%Y}", DAY_NAMES[date.weekday()], rail, key, "",
                         ", ".join(u.number for u, _w, _c in seq),
                         ", ".join(dict.fromkeys(u.fleet for u, _w, _c in seq)),
                         len({code for _s, code, _u in ran[key]}), "Not in the plan"])
        found = sum(1 for k in planned if k in ran)
        summary.append([f"{date:%d/%m/%Y}", DAY_NAMES[date.weekday()], rail, len(planned), found,
                        counts["As planned"], counts["Unit swapped"], counts["Other fleet"],
                        counts["Not in the archive"], len(extra)])
    head = ["Date", "Day", "Rail period", "Diagram", "Planned fleet", "Units that worked it", "Fleet run", "Trains",
            "Result"]
    reports = [
        Report("Diagrams Run", "Every diagram of the plan on each day of the PTAC archive", head, rows,
               ["body"] * len(rows), "Units in the order they worked the diagram; a later one with the train and "
               "time it took over."),
        Report("Unit Swaps", "Every change of unit on a diagram during the day",
               ["Date", "Day", "Rail period", "Diagram", "Planned fleet", "Unit off", "Unit on", "Train", "Time"],
               swaps, ["body"] * len(swaps)),
        Report("Diagrams Run Summary", "Diagrams on each day of the PTAC archive",
               ["Date", "Day", "Rail period", "Diagrams planned", "Found in the archive", "As planned", "Unit swapped",
                "Other fleet", "Not in the archive", "Not in the plan"], summary, ["body"] * len(summary),
               "Other fleet counts a diagram worked by a fleet other than the planned one, swapped or not."),
    ]
    notes = [f"Diagrams run: the PTAC archive's days {', '.join(f'{d:%d/%m/%Y}' for d in dates) or 'none'}, on the "
             f"chosen days of the week. A diagram is matched by its number (e.g. BI117) as the TRENT print has it."]
    if partial:
        notes.append(f"Left out: {', '.join(f'{d:%d/%m/%Y}' for d in partial)}. The files chosen hold only a few "
                     "trains for these days (late messages about the day before or after).")
    if plan_dates is not None and dates and (dates[0] < plan_dates[0] or dates[-1] > plan_dates[1]):
        notes.append(f"The archive's days are outside this plan's dates ({plan_dates[0]:%d/%m/%Y} to "
                     f"{plan_dates[1]:%d/%m/%Y}), so its diagram numbers may stand for other work. Choose days from "
                     "the timetable this plan is for.")
    return reports, notes
