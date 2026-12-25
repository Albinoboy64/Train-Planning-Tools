"""The crew prints checked against the timetable (features plan phase 6; `crew-check` on the command line): the trains
of an Attune XML that no driver's turn works, and the trains the turns work that are not in the XML or are timed
differently there.

The rules, so that what is listed is worth looking at:

- Everything is compared date by date, on the dates both the XML and the prints cover. A turn's times run on past
  midnight (24:10), while the XML gives a train that leaves at 00:10 to the day it leaves, so a turn's train is looked
  for on the calendar date of its time. An STP train or turn takes the place of the LTP one that day.
- A turn's train is the XML's train of the same headcode nearest it in time where the crew joins it (or leaves it),
  within NEAR; further away it is another train with the same headcode, and the turn's is not in the XML.
- Only trains the turns work are looked for: one a crew travels on, only prepares, couples, sees away or puts away is
  someone else's, or another operator's.
- A train counts as worked when a driver's turn works any part of it. Conductors' and on-board staff's prints do not
  count, as many trains run without them; their trains are still looked for in the XML.
- Trains of other operators' units (stationbook.train_groups), of an operator whose drivers' prints were not chosen,
  and of MAINT diagrams (moves for maintenance that hold a place in the plan) are left out and counted.
- On a line where drivers' turns work under half the trains, either way (Redhill to Tonbridge, shared with another
  operator's drivers), the rest are most likely other crews' work: those are listed by route on a tab of their own,
  not train by train.
- On the first date compared, trains leaving before 08:00 are not listed as having no turn: the turns of the day before
  may work them, and are not in the prints.
- Empty trains no turn works have their own tab: a depot's own staff or a shunter may move them."""
from __future__ import annotations

import datetime as _dt
import os
import re
from collections import defaultdict
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, FrozenSet, Iterable, List, Optional, Sequence, Set, Tuple

from rstools.clock import DAY_SECONDS as DAY, work_text
from rstools.days import weekdays_text
from rstools.naming import agree, nonzero, plural

Log = Callable[[str], None]
Progress = Callable[[float, str], None]

NEAR = 3600                 # seconds: a turn's train and the XML's further apart than this are not the same train
EARLY = 8 * 3600            # a train leaving before this on the first date may be the turns' of the day before
SHARE = 0.5                 # a line whose trains the turns work less of than this is mostly other crews' work
DRIVERS = "DVR"
MOST_TURNS = 6              # turns named in a cell before 'and 3 more'
NOT_THERE, OTHER_TIME = "Not in the timetable then", "No train of that headcode"


class CrewCheckError(Exception):
    """A plain-words reason the check could not be made."""


@dataclass(frozen=True)
class Run:
    """One stretch of a train a turn works: where and when (seconds from the turn's midnight) it is joined and left."""
    headcode: str
    joins: str                          # as the print writes the place
    joined: Optional[int]
    leaves: str
    left: Optional[int]


@dataclass
class Turn:
    name: str                           # 'BHD 101 (DVR)'
    kind: str                           # the print's operator, SNGX or TLGN
    driver: bool
    dates: Set[_dt.date]
    runs: List[Run]


@dataclass
class Row:
    """One thing listed, on every date it is so."""
    train: str
    dates: Set[_dt.date] = field(default_factory=set)
    turns: Set[str] = field(default_factory=set)
    frm: str = ""
    dep: Optional[int] = None
    to: str = ""
    arr: Optional[int] = None
    where: str = ""                     # where the times differ, or the crew joins
    crew: Optional[int] = None          # the print's time there, and the XML's
    plan: Optional[int] = None
    what: str = ""


@dataclass
class Result:
    no_turn: List[Row] = field(default_factory=list)            # passenger (and other) trains no turn works
    empties: List[Row] = field(default_factory=list)
    others: List[Tuple[str, str, int, Set[_dt.date]]] = field(default_factory=list)      # from, to, trains, dates
    timed: List[Row] = field(default_factory=list)
    missing: List[Row] = field(default_factory=list)
    dates: Tuple[Optional[_dt.date], Optional[_dt.date]] = (None, None)
    trains: int = 0                                             # checked for a turn
    other_trains: int = 0                                       # another operator's, so not checked
    maint: int = 0
    crew_trains: int = 0                                        # headcodes the turns work, looked for
    unplaced: Set[str] = field(default_factory=set)             # print places not linked to the XML
    refused: List[str] = field(default_factory=list)            # prints of another timetable or operator
    kinds: Set[str] = field(default_factory=set)                # operators whose drivers' prints were checked

    @property
    def count(self) -> int:
        return len(self.no_turn) + len(self.empties) + len(self.timed) + len(self.missing)


# ------------------------------------------------------------------------------------------------------ the turns
def _span(start: Optional[_dt.date], end: Optional[_dt.date], days: Iterable[int], first: _dt.date,
          last: _dt.date) -> Set[_dt.date]:
    a, b, on = max(start or first, first), min(end or last, last), set(days)
    return {d for n in range((b - a).days + 1) if (d := a + _dt.timedelta(n)).weekday() in on}


def turns_of(prints: Sequence[Any], first: _dt.date, last: _dt.date) -> List[Turn]:
    """Each turn version of the crew prints (rstools.crew.prints.CrewPrint) with the dates it runs between two dates
    and the trains it works; an STP version takes its turn's LTP dates."""
    from rstools.berthing.splitcrew import _days
    from rstools.crew.reliefs import stretches
    out: List[Tuple[Turn, Tuple, bool]] = []
    short: Dict[Tuple, Set[_dt.date]] = defaultdict(set)
    for p in prints:
        for v in p.versions:
            runs = []
            for i, j in stretches(v):
                on, off = v.steps[i], v.steps[j] if j is not None else None
                if off is not None and off.place == on.place:
                    continue                                    # (the turn is still there: it saw the train away)
                left = off.arr if off is not None and off.arr is not None and not off.arr.info else None
                runs.append(Run(on.train[:4].upper(), on.place, on.dep.secs if on.dep else None,
                                off.place if off is not None else "", left.secs if left else None))
            turn = Turn(f"{v.depot} {v.turn}" + (f" ({v.grade})" if v.grade else ""), p.kind, v.grade == DRIVERS,
                        _span(v.start, v.end, _days(v.days) or range(7), first, last), runs)
            key, stp = (p.kind, v.grade, v.key), not v.plan.upper().startswith("LTP")
            if stp:
                short[key] |= turn.dates
            out.append((turn, key, stp))
    for turn, key, stp in out:
        if not stp:
            turn.dates -= short.get(key, set())
    return [t for t, _k, _s in out if t.dates and t.runs]


# ------------------------------------------------------------------------------------------------------ the check
def _maint_only(plan) -> Set[str]:
    """The trains only MAINT diagrams work."""
    of: Dict[str, Set[bool]] = defaultdict(set)
    for d in plan.diagrams:
        for m in d.moves:
            of[m.train].add(d.fleet.upper() == "MAINT")
    return {t for t, kinds in of.items() if kinds == {True}}


def _times(train, spot: str, joining: bool) -> List[int]:
    """The times (seconds from the train's midnight) it can be joined (or left) at a place."""
    from rstools.livefeed.delays import place
    out = []
    for c in train.calls:
        if place(c.loc) == spot:
            t = (c.dep if c.dep is not None else c.arr) if joining else (c.arr if c.arr is not None else c.dep)
            if t is not None:
                out.append(t)
    return out


def _nearest(times: Sequence[int], at: int) -> Optional[int]:
    return min(times, key=lambda t: (abs(t - at), t), default=None)


def _service(headcode: str, train) -> Any:
    """The train as the report lists it: its first and last timing points with their working times."""
    from rstools.livefeed.delays import Service
    a, b = train.calls[0], train.calls[-1]
    return Service(headcode, a.loc, b.loc, a.dep if a.dep is not None else a.arr,
                   b.arr if b.arr is not None else b.dep)


def _shown(secs: Optional[int]) -> str:
    """A time on the clock of its own day: '00:10', never '24:10' (the turn's date is moved on with it)."""
    return work_text(secs % DAY) if secs is not None else ""


@dataclass
class _Match:
    train: Any
    back: int                           # the train's date, in days before the turn's (minus: after it)
    joined: Optional[int]               # the XML's times where the turn joins and leaves it
    left: Optional[int]


def _match(run: Run, spots: Tuple[str, str], trains: Sequence[Tuple[Any, int]]) -> Optional[_Match]:
    """The XML train a turn's stretch is of: of those of its headcode on the dates about it ((train, days after the
    turn's date)), the nearest in time where the crew joins it, else where it leaves it."""
    best: Optional[Tuple[int, int, _Match]] = None
    for t, ahead in trains:
        off = ahead * DAY
        at = [None if secs is None or not spot else _nearest(_times(t, spot, joining), secs - off)
              for secs, spot, joining in ((run.joined, spots[0], True), (run.left, spots[1], False))]
        gaps = [abs(got - (secs - off)) for got, secs in zip(at, (run.joined, run.left))
                if got is not None and secs is not None]
        if not gaps or min(gaps) > NEAR:
            continue
        key = (min(gaps), max(gaps))
        if best is None or key < best[:2]:
            best = (*key, _Match(t, -ahead, at[0], at[1]))
    return best[2] if best else None


def _legs(train) -> Set[FrozenSet[str]]:
    """The stretches of line between a train's timing points, either way."""
    from rstools.livefeed.delays import place
    return {frozenset((place(a.loc), place(b.loc))) for a, b in zip(train.calls, train.calls[1:])}


def _xml_date(text: str) -> Optional[_dt.date]:
    try:
        return _dt.date.fromisoformat((text or "")[:10])
    except ValueError:
        return None


def check(plan, prints: Sequence[Tuple[str, Any]], calls: Dict[Tuple[str, int], Set[str]],
          stop: Callable[[], bool] = lambda: False) -> Result:
    """An Attune XML's plan (stationbook.read_plan) against crew prints ((file name, CrewPrint)); `calls`: the XML's
    times (crew.reliefs.xml_calls), which link the prints' place names to its locations."""
    from rstools.crew.reliefs import link_prints
    from rstools.livefeed.delays import Version, place, running_on
    from rstools.stationbook import train_groups
    res = Result()
    links = link_prints([(name, p.versions) for name, p in prints], calls)
    res.refused = [name for name, _f, _t in links.refused]
    used = [p for name, p in prints if name not in res.refused]
    if not used:
        raise CrewCheckError("The Attune XML has hardly any of the trains in these crew prints. Choose the XML of the "
                             "timetable and operator the prints are for.")
    spots = {name: place(link.tiploc) for name, link in links.places.items()}
    versions = [Version(_service(tid[:4].upper(), t), (), t)
                for tid, vs in plan.trains.items() for t in vs if t.calls]
    starts = [d for p in used for v in p.versions if (d := v.start)]
    ends = [d for p in used for v in p.versions if (d := v.end)]
    froms = [d for v in versions if (d := _xml_date(v.train.valid_from))]
    untils = [d for v in versions if (d := _xml_date(v.train.valid_until))]
    said = [d for d in (min(starts, default=None), _xml_date(plan.start), min(froms, default=None)) if d]
    until = [d for d in (max(ends, default=None), _xml_date(plan.end), max(untils, default=None)) if d]
    if not said or not until:
        raise CrewCheckError("Neither the crew prints nor the Attune XML say which dates they are for.")
    first, last = max(said), min(until)
    if last < first:
        raise CrewCheckError("The crew prints and the Attune XML are for different dates. Choose the prints of the "
                             "XML's timetable.")
    res.dates = first, last
    turns = turns_of(used, first, last)
    # the XML's trains on each date, and a day either side (a turn's train after midnight, on the last date)
    on: Dict[Tuple[str, _dt.date], List[Any]] = defaultdict(list)
    runs_on: Dict[int, Set[_dt.date]] = defaultdict(set)
    for n in range(-1, (last - first).days + 2):
        d = first + _dt.timedelta(n)
        for v in running_on(versions, d):
            on[(v.service.headcode, d)].append(v.train)
            runs_on[id(v.train)].add(d)
    heads = {v.service.headcode for v in versions}
    worked: Dict[int, Set[_dt.date]] = defaultdict(set)
    timed: Dict[Tuple, Row] = {}
    missing: Dict[Tuple, Row] = {}
    known: Dict[Tuple, Optional[_Match]] = {}
    for turn in turns:
        if stop():
            raise CrewCheckError("Stopped.")
        for run in turn.runs:
            at = spots.get(run.joins, ""), spots.get(run.leaves, "")
            for name, spot in zip((run.joins, run.leaves), at):
                if name and not spot:
                    res.unplaced.add(name)
            if not any(at):
                continue                                        # (nowhere to look for it: its places are said)
            about = ((run.joined if run.joined is not None else run.left) or 0) // DAY
            for date in sorted(turn.dates):
                near = [(t, about + k) for k in (-1, 0, 1)
                        for t in on.get((run.headcode, date + _dt.timedelta(about + k)), ())]
                memo = (run, tuple((id(t), k) for t, k in near))
                if memo not in known:
                    known[memo] = _match(run, at, near)
                m = known[memo]
                shown = date + _dt.timedelta(about)              # the calendar date of the turn's time
                if m is None:
                    if shown > last:
                        continue                                # (past the timetable's last day)
                    row = missing.setdefault((run, turn.driver), Row(
                        run.headcode, where=run.joins, crew=run.joined, to=run.leaves, arr=run.left,
                        what=NOT_THERE if run.headcode in heads else OTHER_TIME))
                    row.dates.add(shown)
                    row.turns.add(turn.name)
                    continue
                if at[0] and at[0] == place(m.train.calls[-1].loc) != place(m.train.calls[0].loc):
                    continue                                    # (joined where the train ends: it only puts it away)
                ran = date - _dt.timedelta(m.back)
                if turn.driver:
                    worked[id(m.train)].add(ran)
                for where, spot, crew, plan_at in ((run.joins, at[0], run.joined, m.joined),
                                                   (run.leaves, at[1], run.left, m.left)):
                    if crew is None or not spot:
                        continue
                    if plan_at is not None and plan_at - m.back * DAY == crew:
                        continue
                    key = (m.train.id, where, crew % DAY, None if plan_at is None else plan_at % DAY)
                    row = timed.setdefault(key, Row(run.headcode, where=where, crew=crew, plan=plan_at))
                    row.dates.add(ran)
                    row.turns.add(turn.name)
    res.timed = _in_order(timed.values())
    res.missing = _in_order(missing.values())
    res.crew_trains = len({r.headcode for t in turns for r in t.runs})
    res.kinds = {t.kind for t in turns if t.driver}
    if res.kinds:
        _coverage(plan, versions, runs_on, worked, train_groups(plan), res)
    return res


def _coverage(plan, versions, runs_on, worked, groups, res: Result) -> None:
    """The trains no driver's turn works on a date they run, into the result's lists (the module's rules)."""
    first, last = res.dates
    maint = _maint_only(plan)
    routes: Dict[Tuple[str, str], Tuple[Set[str], Set[_dt.date]]] = {}
    rows: Dict[Tuple, Row] = {}
    lists: List[Tuple[Any, Set[_dt.date], Set[_dt.date]]] = []      # the trains checked: their dates, and those worked
    share: Dict[FrozenSet[str], List[int]] = defaultdict(lambda: [0, 0])
    for v in versions:
        t = v.train
        dates = {d for d in runs_on.get(id(t), ()) if first <= d <= last}
        if not dates:
            continue
        if t.id in maint:
            res.maint += 1
            continue
        if not groups.get(t.id, set()) & res.kinds:
            res.other_trains += 1
            continue
        res.trains += 1
        done = dates & worked.get(id(t), set())
        lists.append((v, dates, done))
        for leg in _legs(t):
            share[leg][0] += len(done)
            share[leg][1] += len(dates)
    for v, dates, done in lists:
        without = dates - done
        if (v.service.dep or 0) < EARLY:
            without.discard(first)
        if not without:
            continue
        s = v.service
        if not any(share[leg][0] >= SHARE * share[leg][1] for leg in _legs(v.train)):
            trains, on = routes.setdefault((s.origin, s.dest), (set(), set()))
            trains.add(s.headcode)
            on |= without
            continue
        row = rows.setdefault((s.headcode, s.origin, s.dep, s.dest, s.arr), Row(
            s.headcode, frm=s.origin, dep=s.dep, to=s.dest, arr=s.arr))
        row.dates |= without
    listed = sorted(rows.values(), key=lambda r: (r.train, r.dep or 0, r.frm))
    res.no_turn = [r for r in listed if not _empty(r.train)]
    res.empties = [r for r in listed if _empty(r.train)]
    res.others = [(a, b, len(trains), on) for (a, b), (trains, on) in
                  sorted(routes.items(), key=lambda kv: (-len(kv[1][0]), kv[0]))]


def _empty(headcode: str) -> bool:
    return headcode[:1] not in ("1", "2", "9")


def _in_order(rows: Iterable[Row]) -> List[Row]:
    return sorted(rows, key=lambda r: (r.train, r.crew or 0, r.where))


# ------------------------------------------------------------------------------------------------------ the report
TITLE = "Crew prints against the timetable"
NO_TURN_HEAD = ["Train", "Days", "Dates", "From", "Leaves", "To", "Arrives"]
TIMED_HEAD = ["Train", "Days", "Dates", "Location", "Crew print", "Timetable", "Minutes apart", "Turns"]
MISSING_HEAD = ["Train", "Days", "Dates", "Joins at", "Time", "Leaves at", "Time left", "What was found", "Turns"]
OTHER_HEAD = ["From", "To", "Trains", "Days"]


def _turns(names: Set[str]) -> str:
    got = sorted(names, key=lambda n: [int(x) if x.isdecimal() else x for x in re.split(r"(\d+)", n)])
    return ", ".join(got[:MOST_TURNS]) + (f" and {len(got) - MOST_TURNS} more" if len(got) > MOST_TURNS else "")


def dates_text(dates: Set[_dt.date]) -> str:
    """'14/12/2026', or '14/12/2026 to 14/05/2027 (22 dates)'."""
    a, b = min(dates), max(dates)
    return f"{a:%d/%m/%Y}" if a == b else f"{a:%d/%m/%Y} to {b:%d/%m/%Y} ({plural(len(dates), 'date')})"


def _on(dates: Set[_dt.date]) -> List[str]:
    return [weekdays_text(sorted({d.weekday() for d in dates})), dates_text(dates)]


def no_turn_rows(rows: Sequence[Row], name: Callable[[str], str]) -> List[list]:
    return [[r.train, *_on(r.dates), name(r.frm), _shown(r.dep), name(r.to), _shown(r.arr)] for r in rows]


def timed_rows(rows: Sequence[Row]) -> List[list]:
    out = []
    for r in rows:
        apart: Any = "Not at this location"
        if r.plan is not None and r.crew is not None:
            apart = round(((r.crew - r.plan + DAY // 2) % DAY - DAY // 2) / 60, 1)
        out.append([r.train, *_on(r.dates), r.where, _shown(r.crew), _shown(r.plan), apart, _turns(r.turns)])
    return out


def missing_rows(rows: Sequence[Row]) -> List[list]:
    return [[r.train, *_on(r.dates), r.where, _shown(r.crew), r.to, _shown(r.arr), r.what, _turns(r.turns)]
            for r in rows]


def notes(res: Result) -> List[str]:
    """How the check was made and what it left out."""
    first, last = res.dates
    assert first is not None and last is not None
    who = " and ".join(sorted(res.kinds))
    out = [f"Dates compared: {first:%d/%m/%Y} to {last:%d/%m/%Y}, the dates both the prints and the XML cover. A "
           "turn's train after midnight is looked for on the day it runs.",
           f"A turn's train is the XML's of the same headcode within {NEAR // 60} minutes where the crew joins or "
           "leaves it. Trains a crew travels on, only prepares, couples or puts away are not looked for."]
    if res.kinds:
        out.append(f"A train has a turn when a driver's turn works any part of it. Checked for {who} trains only.")
        if res.empties:
            out.append("Empty trains with no turn may be moved by a depot's own staff or a shunter, whose work is not "
                       "in the prints.")
        if res.others:
            out.append("Other crews' lines: trains with no turn on lines where these drivers' turns work under half "
                       "the trains, listed by route.")
    else:
        out.append("Whether each train has a turn was not checked: that needs the drivers' prints, as many trains run "
                   "without a conductor or on-board staff.")
    if res.other_trains:
        out.append(f"{plural(res.other_trains, 'train')} of other operators' units, or of an operator whose drivers' "
                   f"prints were not chosen, {agree(res.other_trains, 'was', 'were')} not checked for a turn.")
    if res.maint:
        out.append(f"{plural(res.maint, 'train')} worked only by MAINT diagrams {agree(res.maint, 'was', 'were')} not "
                   "checked for a turn.")
    if res.refused:
        out.append(f"Not checked, as the XML has hardly any of {agree(len(res.refused), 'its', 'their')} trains: "
                   f"{', '.join(res.refused)}.")
    if res.unplaced:
        n = len(res.unplaced)
        out.append(f"{plural(n, 'place')} in the prints could not be matched to the XML's locations, so times there "
                   f"were not compared: {', '.join(sorted(res.unplaced))}.")
    return out


def summary(res: Result) -> str:
    found = nonzero([
        (len(res.no_turn), lambda n: "train" + "s" * (n != 1) + " with no turn"),
        (len(res.empties), lambda n: "empty train" + "s" * (n != 1) + " with no turn"),
        (len(res.timed), lambda n: "time" + "s" * (n != 1) + " different from the timetable"),
        (len(res.missing), lambda n: "crew print train" + "s" * (n != 1) + " not in the timetable")])
    if found:
        return found + "."
    return ("Every train has a turn, and every train in the crew prints is in the timetable at the same times."
            if res.kinds else "Every train in the crew prints is in the timetable at the same times.")


@dataclass
class Done:
    path: str
    summary: str
    result: Result
    warnings: List[str] = field(default_factory=list)


def default_name(xml: str) -> str:
    from rstools.fsutil import safe_stem
    return safe_stem(f"{TITLE} \u2013 {os.path.splitext(os.path.basename(xml))[0]}")


def run(xml: str, prints: Sequence[str], out_dir: str, name: str = "", log: Log = lambda m: None,
        progress: Progress = lambda f, m: None, stop: Callable[[], bool] = lambda: False) -> Done:
    """Check the crew prints against the Attune XML and save the workbook in `out_dir` (a new file, never over
    another)."""
    from rstools import stationbook, summarysheet
    from rstools.crew.prints import PrintError, read_print
    from rstools.crew.reliefs import xml_calls
    from rstools.fsutil import clean_cell, output_folder, unique_stem
    from rstools.timetable.xlstyle import add_sheet, new_workbook, save
    if not xml:
        raise CrewCheckError("Choose the Attune XML of the timetable.")
    if not prints:
        raise CrewCheckError("Choose the TRENT crew prints of the timetable.")
    progress(0.02, "Reading the timetable...")
    log(f"Reading {os.path.basename(xml)}")
    try:
        plan = stationbook.read_plan(xml)
    except stationbook.StationBookError as exc:
        raise CrewCheckError(str(exc)) from None
    calls = xml_calls([xml])
    read = []
    for k, p in enumerate(prints):
        if stop():
            raise CrewCheckError("Stopped.")
        progress(0.3 + 0.3 * k / len(prints), "Reading the crew prints...")
        log(f"Reading {os.path.basename(p)}")
        try:
            read.append((os.path.basename(p), read_print(p)))
        except PrintError as exc:
            raise CrewCheckError(str(exc)) from None
    progress(0.6, "Checking the crew prints against the timetable...")
    res = check(plan, read, calls, stop)
    said = notes(res)
    warnings = [n for n in said if n.startswith(("Not checked", "Whether each train"))]
    for w in warnings:
        log(f"Warning: {w}")

    def where(tip: str) -> str:
        return plan.locations.get(tip, tip)
    progress(0.9, "Writing the workbook...")
    wb = new_workbook()

    def tab(title: str, head: Sequence[str], rows: Sequence[list], widths: Sequence[float], heading: str, note: str,
            formats: Optional[Dict[int, str]] = None) -> None:
        body = [[clean_cell(c) for c in r] for r in rows] or [["None identified"] + [""] * (len(head) - 1)]
        add_sheet(wb, title, head, body, widths, formats=formats, heading=heading, note=note)
    if res.kinds:
        tab("No Turn", NO_TURN_HEAD, no_turn_rows(res.no_turn, where), [8, 12, 40, 26, 9, 26, 9],
            "Trains no turn works", "Trains of the Attune XML that no driver's turn works any part of on these dates.")
        tab("Empty, No Turn", NO_TURN_HEAD, no_turn_rows(res.empties, where), [8, 12, 40, 26, 9, 26, 9],
            "Empty trains no turn works", "A depot's own staff or a shunter may move them: their work is not in the "
            "crew prints.")
    tab("Timed Differently", TIMED_HEAD, timed_rows(res.timed), [8, 12, 40, 18, 11, 11, 20, 50],
        "Trains timed differently in the crew prints", "Where a turn joins or leaves a train at another time than the "
        "Attune XML gives it. Minutes apart: how much later the crew print is (minus: earlier).", {7: "0.0"})
    tab("Not in Timetable", MISSING_HEAD, missing_rows(res.missing), [8, 12, 40, 18, 9, 18, 9, 28, 50],
        "Trains in the crew prints that are not in the timetable", "No train of the Attune XML with this headcode is "
        f"within {NEAR // 60} minutes of the turn's times there on these dates.")
    if res.others:
        tab("Other Crews' Lines", OTHER_HEAD, [[where(a), where(b), n, weekdays_text(sorted({d.weekday() for d in on}))]
                                              for a, b, n, on in res.others], [30, 30, 10, 14],
            "Lines mostly worked by other crews", "Trains with no turn on lines where these drivers' turns work under "
            "half the trains, so most likely another operator's or depot's crews.")
    add_sheet(wb, "Notes", ["Note"], [[clean_cell(n)] for n in said], [120], heading="Notes")
    text = summary(res)
    summarysheet.add(wb, "What was checked", [
        f"Timetable: {os.path.basename(xml)}.", f"Crew prints: {', '.join(n for n, _p in read)}.",
        said[0],
        (f"Checked for a turn: {plural(res.trains, 'train')}." if res.kinds else ""),
        f"Looked for in the timetable: {plural(res.crew_trains, 'headcode')} the turns work.",
        f"Found: {text[:1].lower()}{text[1:]}" if res.count == 0 else f"Found: {text}"])
    folder = output_folder(out_dir)
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, unique_stem(folder, name or default_name(xml), (".xlsx",)) + ".xlsx")
    save(wb, path, TITLE)
    progress(1.0, "Done")
    return Done(path, text, res, warnings)
