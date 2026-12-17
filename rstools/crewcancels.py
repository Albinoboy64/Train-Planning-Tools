"""Crew cancellations by turn (stage 9 of the plan to 5.0): GTR's trains TRUST cancelled for a crew reason, traced
to the turns and depots that work them in the crew prints, with the patterns by day and hour
(`crew-cancellations` on the command line).

The cancellations are those of the two-year running record (rstools.livefeed.runrecord: TRUST's cancellations
heard while Live was on, with their reason code), between the dates chosen. A crew reason is one of the passenger
operator's crew codes in the Delay Attribution Guide (CREW_CODES): driver, conductor or train manager, crew
rostering, and crew or unit diagram issues (TA, which can be the unit's diagram too, so it is counted on its own).
A cancellation made before the train ran (at its origin or on call) is the pre-cancellation used when no crew is
available. TRUST's reports of a train's running carry no reason, so crew delays are not counted here: the delay
reports show HSP's reasons for chosen trains.

A cancelled train is traced to the turns that work it in the crew prints read under Settings > Crew rules: the same
headcode on that weekday, joined within the train's run when its booked start is known (TRUST's planned times for
the places it reached), otherwise by headcode and day only, which the row says."""
from __future__ import annotations

import datetime as _dt
import os
from collections import defaultdict
from dataclasses import dataclass, field
from typing import Callable, Dict, List, Optional, Sequence, Tuple

from rstools.clock import plain_secs
from rstools.naming import plural

Log = Callable[[str], None]
Progress = Callable[[float, str], None]

CREW_CODES = {"TG": "Driver", "TH": "Senior conductor or train manager", "TI": "Train crew rostering problem",
              "TA": "Crew or unit diagram issue"}
CODE_ORDER = ("TG", "TH", "TI", "TA")
HOW = {"AT ORIGIN": "At its origin, before it ran", "ON CALL": "On call, before it ran", "EN ROUTE": "On its way",
       "OUT OF PLAN": "Off its booked route"}
BEFORE = ("AT ORIGIN", "ON CALL")
RUN_LONGEST = 4 * 3600          # a turn joining the train this long after its booked start is not working it
WEEKDAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")


class CrewCancelsError(Exception):
    """A plain-words reason the report could not be made."""


@dataclass
class Found:
    date: _dt.date
    train_id: str
    headcode: str
    how: str
    code: str
    tiploc: str
    start: Optional[int]                    # booked start, seconds from midnight (None: not known)
    turns: List[str] = field(default_factory=list)
    depots: List[str] = field(default_factory=list)
    matched: str = ""


def trace(found: Found, work: Sequence[dict]) -> None:
    """The turns and depots that work a cancelled train (see the module's notes)."""
    from rstools.berthing.splitcrew import _days, _turn
    wd = found.date.weekday()
    rows = [r for r in work if str(r.get("Train", "")).upper()[:4] == found.headcode[:4].upper()
            and wd in _days(r.get("Days", ""))]
    if found.start is not None:
        timed = []
        for r in rows:
            at = plain_secs(r.get("Joins at", ""))
            if at is not None and -60 <= (at - found.start) % 86400 <= RUN_LONGEST:
                timed.append(r)
        if timed or not rows:
            rows, found.matched = timed, "Headcode, day and time"
        else:
            found.matched = "Headcode and day only (no turn joins it near its booked start)"
    else:
        found.matched = "Headcode and day only (its booked start is not known)" if rows else ""
    found.turns = sorted({_turn(r) for r in rows})
    found.depots = sorted({str(r.get("Depot", "")) for r in rows} - {""})
    if not rows:
        found.matched = "No turn found"


def read(dates: Tuple[_dt.date, _dt.date], weekdays: Sequence[int], work: Sequence[dict],
         where: str = "") -> List[Found]:
    """The crew cancellations kept between the dates, on the weekdays chosen, each traced to its turns. The record
    keeps times from UTC midnight: a train's date and booked start are Great Britain's (BST in summer), and a
    train with no booked start is dated by its TRUST ID (record files from before audit 5 filed a cancellation
    under the day it was made)."""
    from rstools.livefeed import runrecord
    from rstools.livefeed.delays import clock
    d1, d2 = dates
    days = [(d1 + _dt.timedelta(n)).isoformat() for n in range(-1, (d2 - d1).days + 2)]
    got: Dict[Tuple[str, _dt.date], Found] = {}
    for day, train_id, hc, how, code, tip, start in runrecord.cancellations(days, where):
        if code.upper() not in CREW_CODES:
            continue
        if start is None:
            date, secs = runrecord.train_day(train_id, _dt.date.fromisoformat(day)), None
        else:
            moment = runrecord._midnight(day) + start
            date = runrecord._gb_date(moment)
            secs = clock(date, moment)
        if d1 <= date <= d2 and date.weekday() in weekdays:
            got[(train_id, date)] = Found(date, train_id, hc, how.upper(), code.upper(), tip, secs)
    for f in got.values():
        trace(f, work)
    return list(got.values())


def _clock(secs: Optional[int]) -> str:
    if secs is None:
        return ""
    secs %= 86400
    return f"{secs // 3600:02d}:{secs % 3600 // 60:02d}"


EVERY_HEAD = ["Date", "Day", "Train", "Booked start", "Where cancelled", "When cancelled", "Code", "Reason",
              "Turns that work it", "Depots", "Matched by", "TRUST train ID"]
TURN_HEAD = ["Depot", "Turn", "Cancellations"] + [f"{CREW_CODES[c]} ({c})" for c in CODE_ORDER] + [
    "Before it ran", "Trains", "Dates"]
DEPOT_HEAD = ["Depot", "Cancellations", "Turns"] + [f"{CREW_CODES[c]} ({c})" for c in CODE_ORDER] + [
    "Before it ran"]
HOUR_HEAD = ["Day", "Hour of booked start", "Cancellations", "Before it ran", "On its way"]


def every_row(f: Found, name: Callable[[str], str]) -> list:
    return [f.date.strftime("%d/%m/%Y"), WEEKDAYS[f.date.weekday()], f.headcode, _clock(f.start), name(f.tiploc),
            HOW.get(f.how, f.how.capitalize()), f.code, CREW_CODES[f.code], ", ".join(f.turns), ", ".join(f.depots),
            f.matched, f.train_id]


def turn_rows(found: Sequence[Found]) -> List[list]:
    got: Dict[Tuple[str, str], List[Found]] = defaultdict(list)
    for f in found:
        for t in f.turns:
            got[(t.split(" ")[0], t)].append(f)
    out = []
    for (depot, turn), fs in sorted(got.items(), key=lambda kv: (-len(kv[1]), kv[0])):
        codes = [sum(1 for f in fs if f.code == c) or None for c in CODE_ORDER]
        out.append([depot, turn, len(fs)] + codes + [sum(1 for f in fs if f.how in BEFORE) or None,
                                                     ", ".join(sorted({f.headcode for f in fs})),
                                                     ", ".join(sorted({f.date.strftime("%d/%m") for f in fs}))])
    return out


def depot_rows(found: Sequence[Found]) -> List[list]:
    got: Dict[str, List[Found]] = defaultdict(list)
    for f in found:
        for d in f.depots or ["(no turn found)"]:
            got[d].append(f)
    out = []
    for depot, fs in sorted(got.items(), key=lambda kv: (-len(kv[1]), kv[0])):
        turns = {t for f in fs for t in f.turns if t.split(" ")[0] == depot}
        out.append([depot, len(fs), len(turns) or None] + [sum(1 for f in fs if f.code == c) or None
                                                           for c in CODE_ORDER]
                   + [sum(1 for f in fs if f.how in BEFORE) or None])
    return out


def hour_rows(found: Sequence[Found]) -> List[list]:
    got: Dict[Tuple[int, str], List[Found]] = defaultdict(list)
    for f in found:
        hour = "Not known" if f.start is None else f"{f.start % 86400 // 3600:02d}:00"
        got[(f.date.weekday(), hour)].append(f)
    return [[WEEKDAYS[wd], hour, len(fs), sum(1 for f in fs if f.how in BEFORE) or None,
             sum(1 for f in fs if f.how == "EN ROUTE") or None] for (wd, hour), fs in sorted(got.items())]


@dataclass
class Done:
    path: str
    summary: str
    found: List[Found] = field(default_factory=list)


def default_name(dates: Tuple[_dt.date, _dt.date]) -> str:
    from rstools.fsutil import safe_stem
    return safe_stem(f"Crew cancellations – {dates[0]:%d-%m-%Y} to {dates[1]:%d-%m-%Y}")


def run(dates: Tuple[_dt.date, _dt.date], out_dir: str, name: str = "", weekdays: Sequence[int] = range(7),
        log: Log = lambda m: None, progress: Progress = lambda f, m: None, where: Optional[str] = None,
        record: str = "") -> Done:
    """Find the crew cancellations between the dates and save the workbook in `out_dir` (a new file, never over
    another). `where`: the crew rules folder (default: the data folder's); `record`: the running record's folder
    (default: the settings folder's)."""
    from rstools.crew import compendium
    from rstools.fsutil import clean_cell, output_folder, unique_stem
    from rstools.timetable.xlstyle import add_sheet, new_workbook, save
    if dates[0] > dates[1]:
        raise CrewCancelsError("The dates are the wrong way round: put the earlier date first.")
    if not weekdays:
        raise CrewCancelsError("Choose at least one day.")
    work = compendium.load(where)["crew_work"]
    progress(0.1, "Reading the cancellations kept...")
    found = read(dates, list(weekdays), work, record)
    from rstools.network import stations as ST
    places = ST.load()

    def name_of(tip: str) -> str:
        got = places.get(tip)
        return got[0] if got else tip
    progress(0.8, "Writing the workbook...")
    wb = new_workbook()
    title = f"Crew cancellations: {dates[0]:%d/%m/%Y} to {dates[1]:%d/%m/%Y}"
    add_sheet(wb, "By Turn", TURN_HEAD, turn_rows(found), [8, 24, 12, 10, 14, 12, 12, 12, 40, 40], heading=title,
              note="Each turn that works a train TRUST cancelled for a crew reason, the most first, from the crew "
                   "prints read under Settings > Crew rules.")
    add_sheet(wb, "By Depot", DEPOT_HEAD, depot_rows(found), [16, 12, 8, 10, 14, 12, 12, 12],
              heading="By depot", note="Each depot whose turns work the trains cancelled for a crew reason.")
    add_sheet(wb, "By Day and Hour", HOUR_HEAD, hour_rows(found), [12, 12, 12, 12, 12], heading="By day and hour",
              note="The cancellations by weekday and the hour of the train's booked start.")
    add_sheet(wb, "Every Cancellation", EVERY_HEAD, [[clean_cell(c) for c in every_row(f, name_of)]
                                                     for f in sorted(found, key=lambda f: (f.date, f.start or 0))],
              [11, 10, 7, 8, 20, 22, 6, 28, 40, 12, 30, 14], heading="Every crew cancellation")
    notes = [f"Crew reasons: {', '.join(f'{c} ({w.lower()})' for c, w in CREW_CODES.items())}, the passenger "
             "operator's crew codes in the Delay Attribution Guide. TA can be a unit's diagram too.",
             "The cancellations are TRUST's, kept on this PC while Live was on (the two-year running record): days "
             "Live was off are missing. Crew delays are not counted: TRUST's running reports carry no reason.",
             "Before it ran: cancelled at its origin or on call, the pre-cancellation used when no crew is "
             "available."]
    if not work:
        notes.append("No crew prints have been read (Settings > Crew rules), so no turns are given.")
    add_sheet(wb, "Notes", ["Note"], [[n] for n in notes], [120], heading="Notes")
    from rstools import summarysheet
    from rstools.splitcause import weekdays_text
    summarysheet.add(wb, "What was checked", [
        f"Dates: {dates[0]:%d/%m/%Y} to {dates[1]:%d/%m/%Y}.",
        f"Days: {weekdays_text(sorted(weekdays))}.",
        "Cancellations: TRUST's, from the running record kept on this PC while Live was on.",
        ("Crew turns: from the crew prints read under Settings > Crew rules." if work else
         "Crew turns: none, as no crew prints have been read (Settings > Crew rules)."),
        (f"Found: {plural(len(found), 'train')} cancelled for a crew reason"
         + (f", worked by {plural(len(depots), 'depot')}." if (depots := {d for f in found for d in f.depots})
            else ".") if found else "Found: no train cancelled for a crew reason.")])
    folder = output_folder(out_dir)
    stem = unique_stem(folder, name or default_name(dates), (".xlsx",))
    path = os.path.join(folder, stem + ".xlsx")
    save(wb, path, "By Turn")
    progress(1.0, "Done")
    if not found:
        text = "No train was cancelled for a crew reason in the record on those dates."
    else:
        turns = {t for f in found for t in f.turns}
        text = (f"{plural(len(found), 'crew cancellation')}, {sum(1 for f in found if f.how in BEFORE):,} before "
                f"the train ran; {plural(len(turns), 'turn')} traced.")
    return Done(path, text, found)
