"""Crew turns with less time to prepare or dispose a train than the crew diagram compendium allows (5.0.53, the Prep and
Dispose tab of the unit reports). The turns are those read from the crew prints under Settings > Crew rules; the
compendium's Prep, Disposal and Change Ends Allowances give the minutes by traction and cars, and the Attune XML the
cars of the train.

A print gives a prep line only the time the train leaves, so what is checked is the time from the crew's last work
before it (the last arrival, the end of a break, or signing on) to that departure. The walk to the train is in that
time as well, so a turn listed is short whatever the walk. A train prepared for another crew has its departure in
brackets, with nothing to say when the work is done: counted, not checked."""
from __future__ import annotations

import datetime
import re
from collections import defaultdict
from dataclasses import dataclass
from typing import Any, Callable, Dict, Iterable, List, Optional, Sequence, Set, Tuple

from .allowances import _int

PREPS = ("PP", "PB")            # the compendium's columns: the two preps
DISPOSE = "B"                   # ... and the disposal (berthing)
NEAR = 60                       # seconds a print's time and the XML's can differ (the print rounds half minutes)

Made = Tuple[int, str]          # (cars, traction)


@dataclass
class Short:
    days: Tuple[int, ...]
    depot: str
    turn: str
    grade: str
    what: str                   # 'Prep' or 'Dispose'
    train: str
    place: str
    cars: int
    traction: str
    after: str                  # what the time is counted from, or to: 'Signs on', 'Break ends', a headcode
    start: int
    until: int
    allowed: int

    @property
    def secs(self) -> int:
        return self.until - self.start


@dataclass
class Checked:
    short: List[Short]
    preps: int = 0              # checked, counted once a turn version
    disposals: int = 0
    others: int = 0             # prepared for another crew: no time to check
    unknown: int = 0            # the train, its cars or its allowance not known
    turns: int = 0              # turn versions in the timetable's dates, with their work kept


def allowed(lists: Dict[str, List[Dict[str, str]]]) -> Dict[Tuple[str, str], List[Tuple[int, int]]]:
    """{(activity, traction): [(cars, minutes)]}, fewest cars first."""
    out: Dict[Tuple[str, str], List[Tuple[int, int]]] = defaultdict(list)
    for r in lists.get("prep", []):
        cars, traction = _int(r.get("Cars", "")), r.get("Traction", "").strip()
        for act in (*PREPS, DISPOSE):
            n = _int(r.get(act, ""))
            if cars and traction and n is not None:
                out[(act, traction)].append((cars, n))
    return {k: sorted(v) for k, v in out.items()}


def known(lists: Dict[str, List[Dict[str, str]]]) -> bool:
    """Whether a compendium's prep times and the crew turns have both been read on this PC."""
    return bool(allowed(lists)) and any(r.get("Work") for r in lists.get("crew_turns", []))


def _activity(code: str) -> str:
    """The prep or disposal in a print's activity: PP, and PPTC or PPDTCRP that start with one; B on its own."""
    if code == DISPOSE:
        return code
    return next((p for p in PREPS if code.startswith(p)), "")


class _Trains:
    """The units each train of the XML has, by headcode and weekday."""

    def __init__(self, diagrams: Sequence[Any], cars_of: Callable[[str], Optional[int]],
                 wanted: Callable[[str, str], bool]) -> None:
        from rstools import coupling
        ranges = coupling.day_ranges(diagrams)
        fleet = {d.key: d.fleet for d in diagrams}
        self.at: Dict[Tuple[str, int], List[Tuple[int, int, Made]]] = defaultdict(list)
        for d in diagrams:
            if not wanted(d.key, d.fleet):
                continue
            for m in d.moves:
                if m.dep is None or m.arr is None:
                    continue
                for day in d.days:
                    keys = coupling.together(m.coupled, day, d.key, m.train, ranges) or [d.key]
                    each = [cars_of(fleet.get(k, d.fleet)) or 0 for k in keys]
                    if all(each):
                        self.at[(m.train[:4], day)].append((m.dep % 86400, m.arr % 86400,
                                                            (sum(each), d.fleet.split("/")[0].strip())))

    def made(self, head: str, day: int, secs: int, arrives: bool) -> Optional[Made]:
        """The train's cars and traction (the fewest cars where the XML gives more than one, so a turn listed is
        short however it is formed)."""
        got = [made for dep, arr, made in self.at.get((head, day), [])
               if abs((arr if arrives else dep) - secs % 86400) <= NEAR]
        return min(got) if got else None


def _minutes(allow: Dict[Tuple[str, str], List[Tuple[int, int]]], act: str, made: Made) -> Optional[int]:
    return next((n for cars, n in allow.get((act, made[1]), []) if cars >= made[0]), None)


def _checks(v) -> Iterable[Tuple[str, str, str, str, int, int]]:
    """(activity, its train, its place, counted from or to, start, end) for each prep a version takes out itself and
    each disposal with work after it; a prep for another crew with start and end 0. A disposal names no train: it
    is the one the crew brought in."""
    last, what = v.on, "Signs on"
    ends = sorted(b.end for b in v.breaks if b.end is not None)
    waiting: Optional[Tuple[str, str, int]] = None           # a disposal, until the crew's next work
    on = ""                                                  # the train the crew is on
    for s in v.steps:
        act = _activity(s.code)
        dep = s.dep.secs if s.dep is not None and not s.dep.info else None
        arr = s.arr.secs if s.arr is not None and not s.arr.info else None
        if act in PREPS and s.arr is None and s.dep is not None and s.dep.info:
            yield act, s.train, s.place, "", 0, 0
        first = dep if arr is None else arr
        if waiting is not None and dep is not None and arr is None:
            train, place, since = waiting
            if dep >= since:
                yield DISPOSE, train, place, s.train or s.code, since, dep
            waiting = None
        if act in PREPS and arr is None and dep is not None and last is not None:
            start, after = last, what
            for end in ends:
                if start < end <= dep:
                    start, after = end, "Break ends"
            if dep >= start:                                 # (a line out of its order says nothing)
                yield act, s.train, s.place, after, start, dep
        if act == DISPOSE and arr is not None:
            waiting = (s.train or on, s.place, arr)
        if dep is not None:
            on = s.train
        if first is not None and (last is None or first >= last):
            last, what = max(x for x in (arr, dep) if x is not None), s.train or on or "The line before"


def check(plan: Any, lists: Dict[str, List[Dict[str, str]]], days: Sequence[int],
          cars_of: Callable[[str], Optional[int]], wanted: Callable[[str, str], bool] = lambda key, fleet: True,
          ) -> Checked:
    """The crew turns kept against the compendium's prep and disposal minutes, on `days` and in the dates of `plan`
    (rstools.stationbook.read_plan). `cars_of(fleet)`: a unit's cars; `wanted(diagram key, fleet)`: whose trains."""
    from rstools.crew.turnsplits import version_of
    from rstools.days import days_of_code
    allow, out = allowed(lists), Checked([])
    trains = _Trains(plan.diagrams, cars_of, wanted)
    first, last = _date(plan.start), _date(plan.end)
    found: Dict[tuple, Set[int]] = defaultdict(set)
    for row in lists.get("crew_turns", []):
        v = version_of(row)
        if v is None or (last and v.start and v.start > last) or (first and v.end and v.end < first):
            continue
        out.turns += 1
        runs = set(days_of_code(v.days)) if v.days else set(range(7))
        for act, train, place, after, start, until in _checks(v):
            if not after:
                out.others += 1
                continue
            at = start if act == DISPOSE else until
            seen = done = False
            for day in sorted(runs or range(7)):
                on = (day + at // 86400) % 7
                if on not in days:
                    continue
                seen = True
                made = trains.made(train, on, at, act == DISPOSE)
                need = _minutes(allow, act, made) if made else None
                if made is None or need is None:
                    continue
                done = True
                if until - start < need * 60:
                    what = "Dispose" if act == DISPOSE else "Prep"
                    found[(v.depot, v.turn, v.grade, what, train, place, made[0], made[1], after, start, until,
                           need)].add(on)
            if done and act == DISPOSE:
                out.disposals += 1
            elif done:
                out.preps += 1
            elif seen:
                out.unknown += 1
    out.short = sorted((Short(tuple(sorted(d)), *k) for k, d in found.items()),
                       key=lambda s: (s.days, s.depot, s.turn, s.start))
    return out


def _date(text: str) -> Optional[datetime.date]:
    m = re.match(r"\d{4}-\d\d-\d\d", str(text or ""))
    try:
        return datetime.date.fromisoformat(m.group()) if m else None
    except ValueError:
        return None
