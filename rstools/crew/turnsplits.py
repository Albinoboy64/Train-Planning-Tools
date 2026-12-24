"""Crew turn splits (stage 13b of the plan to 5.0; the date splits report's Crew turn splits tab): for each crew
turn printed as more than one version (split by days, by dates or both), whether the split is a real change in the
crew work, what differs in words, which versions could be one (with the days and dates the merged version would
show) and the notes one version has and another lacks.

The crew work is everything a version's crew does: its sign on and off, every line of work (place, activity,
times, train, route and the print's other columns), its breaks, reliefs, route codes signed, hours, miles, link,
grade and notes. Three things do not count (the owner, 17 Dec 2026): a line's own day code, the unit type and the
unit diagram numbers.

Versions are kept in the crew turns list (`crew_turns`, Settings > Crew rules > Read crew prints...) with their work
as `work_of` writes it (the `Work` column); a list read before 4.57.0 has no work and is read again to be used."""
from __future__ import annotations

import datetime
import json
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Sequence, Tuple

from .prints import Break, Relief, Step, Time, Version

MOST = 6                            # items named in one part of a difference before 'and 3 more'


def _t(time: Optional[Time]) -> Optional[List[Any]]:
    return None if time is None else [time.secs, 1 if time.ecs else 0] + ([1] if time.info else [])


def work_of(v: Version) -> str:
    """A version's work as the crew turns list keeps it (compact JSON; its days, dates, depot and turn are kept in
    their own columns)."""
    return json.dumps({
        "grade": v.grade, "link": v.link, "on": v.on, "off": v.off, "hours": v.hours, "miles": v.miles,
        "steps": [[s.place, s.act, s.unit, _t(s.arr), _t(s.dep), s.train, s.route, s.diagram, s.refs, s.days,
                   [list(e) for e in s.extra]] for s in v.steps],
        "breaks": [[b.kind, b.start, b.end] + ([b.days] if b.days else []) for b in v.breaks],
        "reliefs": [[r.kind, r.depot, r.turn, r.at] for r in v.reliefs],
        "routes": list(v.routes), "notes": list(v.notes)}, separators=(",", ":"), ensure_ascii=False)


def _time(x) -> Optional[Time]:
    if not x:
        return None
    if not (isinstance(x, list) and len(x) in (2, 3) and _int(x[0], blank=False)):   # audit 5: [1e999, 0], ['9', 0]
        raise ValueError("not a time")
    return Time(x[0], bool(x[1]), len(x) == 3 and bool(x[2]))       # (no third value: not bracketed, or read before
                                                                    # 5.0.32)


def version_of(row: dict) -> Optional[Version]:
    """The crew turns list row's version, rebuilt from its Work column (None: a row read before 4.57.0, or one the
    planner added, has none)."""
    try:
        w = json.loads(str(row.get("Work") or ""))
        steps = [Step(s[0], s[1], s[2], _time(s[3]), _time(s[4]), s[5], s[6], s[7], s[8], s[9],
                      tuple((int(o), str(t)) for o, t in s[10])) for s in w["steps"]]
        v = Version(str(row.get("Plan", "")), str(row.get("Depot", "")), str(row.get("Turn", "")), w["link"],
                    w["grade"], str(row.get("Days", "")), _date(row.get("From")), _date(row.get("To")),
                    w["on"], w["off"], w["hours"], w["miles"], steps,
                    [Break(*b) for b in w["breaks"]], [Relief(*r) for r in w["reliefs"]], list(w["routes"]),
                    list(w["notes"]))
    except (ValueError, KeyError, TypeError, IndexError, OverflowError, RecursionError):
        return None
    return v if _typed(v, w) else None


def _int(x, blank: bool = True) -> bool:
    return (x is None and blank) or (isinstance(x, int) and not isinstance(x, bool))


def _strs(xs) -> bool:
    return isinstance(xs, list) and all(isinstance(x, str) for x in xs)


def _typed(v: Version, w: dict) -> bool:
    """Audit 5: whether every value of a rebuilt version has the type `work_of` writes (a Work column edited by
    hand or damaged gives text for a number, a list for text...; such a row is counted as one without work, never
    compared). `w` is the Work JSON, checked for lists where the version's own copy would hide a text."""
    return (all(isinstance(x, str) for x in (v.link, v.grade))
            and all(_int(x) for x in (v.on, v.off, v.hours))
            and (v.miles is None or isinstance(v.miles, (int, float)) and not isinstance(v.miles, bool))
            and _strs(w["routes"]) and _strs(w["notes"])
            and all(all(isinstance(x, str) for x in (s.place, s.act, s.unit, s.train, s.route, s.diagram, s.refs,
                                                      s.days))
                    for s in v.steps)
            and all(isinstance(b.kind, str) and isinstance(b.days, str) and _int(b.start) and _int(b.end)
                    for b in v.breaks)
            and all(isinstance(r.kind, str) and isinstance(r.depot, str) and isinstance(r.turn, str) and _int(r.at)
                    for r in v.reliefs))


def _date(text) -> Optional[datetime.date]:
    from .reliefs import date_of
    return date_of(text)


def crew_work(v: Version) -> tuple:
    """What counts as the crew work: the version less its days, dates, line day codes, unit types and unit diagram
    numbers."""
    steps = tuple((s.place, s.act, s.arr, s.dep, s.train, s.route, s.refs, s.extra) for s in v.steps)
    return (v.grade, v.link, v.on, v.off, v.hours, v.miles, repr(steps), repr(v.breaks), repr(v.reliefs),
            tuple(v.routes), tuple(v.notes))


def not_counted(v: Version, other: Version) -> List[str]:
    """The things that do not count as crew work in which two versions with the same crew work differ."""
    out = []
    for what, of in (("line day codes", lambda s: s.days), ("unit types", lambda s: s.unit),
                     ("unit diagram numbers", lambda s: s.diagram)):
        if [of(s) for s in v.steps] != [of(s) for s in other.steps]:
            out.append(what)
    return out


# ------------------------------------------------------------------------------------------------ in words

def hhmm(secs: Optional[int]) -> str:
    """A turn's time as the crew lists write it: '25:10' past midnight, not '01:10' (5.0.1)."""
    from rstools.clock import work_text
    return work_text(secs)


def _apart(mine: Optional[int], theirs: Optional[int]) -> Tuple[str, str]:
    """Two times that differ, in words that differ: '06:00½' and '06:00' when only the half minute is apart (CRW-11:
    '06:00, not 06:00')."""
    said = hhmm(mine), hhmm(theirs)
    if mine is not None and theirs is not None and mine != theirs and said[0] == said[1]:
        from rstools.clock import HALF
        return said[0] + (HALF if mine > theirs else ""), said[1] + (HALF if theirs > mine else "")
    return said


def _spots(place: str, at: Optional[int], was: str, was_at: Optional[int]) -> str:
    """'at BRIGHTON 06:00, not HOVE 06:05'; a place or time the print does not give is left out."""
    mine, theirs = _apart(at, was_at)
    here, there = f"{place} {mine}".strip(), f"{was} {theirs}".strip()
    if not there:
        return f"at {here} (not given in the other version)"
    return f"at {here or 'a place not given'}, not {there}"


def _listed(items: Sequence[str]) -> str:
    items = list(items)
    if len(items) > MOST:
        return ", ".join(items[:MOST]) + f" and {len(items) - MOST} more"
    return " and ".join(items) if len(items) < 3 else ", ".join(items[:-1]) + " and " + items[-1]


def _gained_lost(what: str, mine: Sequence[str], theirs: Sequence[str]) -> str:
    """'Trains: also 1A23; not 2B45' (Counter-wise, so a train worked twice counts twice)."""
    a, b = Counter(mine), Counter(theirs)
    more, less = list((a - b).elements()), list((b - a).elements())
    parts = ([f"also {_listed(more)}"] if more else []) + ([f"not {_listed(less)}"] if less else [])
    return f"{what}: {'; '.join(parts)}" if parts else ""


def _break_text(b: Break) -> str:
    span = f" {hhmm(b.start)} to {hhmm(b.end)}" if b.start is not None and b.end is not None else ""
    return f"{b.kind}{span}"


def _relief_text(r: Relief) -> str:
    at = f" at {hhmm(r.at)}" if r.at is not None else ""
    return f"{'relieved by' if r.kind == 'relieved' else 'relieves'} {r.depot} {r.turn}{at}".strip()


def _worked(v: Version) -> List[Tuple[str, str, int, str, Optional[int]]]:
    from .reliefs import worked
    return worked(v)


def _pairs(mine: Sequence[tuple], theirs: Sequence[tuple]) -> Dict[int, int]:
    """Which of `theirs` (trains worked) each of `mine` is, by position. A headcode can be worked twice in a turn
    (out and back, a shuttle): one worked just the same is that one, the rest go to the nearest in time (CRW-6: each
    was compared with the last of its headcode, so one that had not changed was said to have moved)."""
    found = sorted((a != b, abs(a[2] - b[2]), i, j) for i, a in enumerate(mine) for j, b in enumerate(theirs)
                   if a[0] == b[0])
    out: Dict[int, int] = {}
    for _moved, _apart, i, j in found:
        if i not in out and j not in out.values():
            out[i] = j
    return out


SAID = "said"                       # in place of a value `differences` has already said


def _unsaid(v: Version, said: Dict[int, Tuple[bool, bool]]) -> Counter:
    """A version's lines of work less what `differences` says of its trains, to compare with another version's.
    `said`: the trains worked that are said, by position: whether where and when each is joined is said, and left;
    (False, False) for a train the other version does not work, which is said whole. What is said of a train covers
    its calls between too, never an activity, refs or other columns."""
    from .reliefs import stretches
    lines: List[Optional[List[Any]]] = [[s.place, s.act, s.arr, s.dep, s.train, s.route, s.refs, s.extra]
                                        for s in v.steps]
    found = stretches(v)
    left_on = {j for _i, j in found}
    for k, (i, j) in enumerate(found):
        if k not in said:
            continue
        joins, leaves = said[k]
        whole = not (joins or leaves)
        end = j if j is not None else next((n for n in range(i + 1, len(v.steps))
                                            if v.steps[n].train != v.steps[i].train), len(v.steps))
        for n in range(i + 1, end):                         # its calls between
            s = v.steps[n]
            lines[n] = None if whole or not (s.act or s.refs or s.extra) else [
                SAID, s.act, SAID, SAID, s.train, s.route, s.refs, s.extra]
        first, last = lines[i], lines[j] if j is not None else None
        if first is not None and whole:                     # (its line may be the arrival of the train before)
            lines[i] = [first[0], "", first[2], None, "", "", "", ()] if i in left_on and first[2] else None
        elif first is not None and joins:
            first[0] = first[3] = SAID
            if i not in left_on:                            # (else the arrival is this train's own)
                first[2] = SAID
        if last is not None and j is not None and whole:    # (and its last line the departure of the train after)
            last[2] = None
            lines[j] = last if last[3] is not None else None
        elif last is not None and leaves:
            last[0] = last[2] = SAID
    return Counter(repr(x) for x in lines if x is not None)


def differences(v: Version, ref: Version) -> List[str]:
    """What in `v`'s crew work differs from `ref`'s, in words, part by part (empty: the same crew work)."""
    out = []
    for what, mine, theirs in (("Signs on", v.on, ref.on), ("Signs off", v.off, ref.off)):
        if mine != theirs:
            a_time, b_time = _apart(mine, theirs)
            out.append(f"{what} {a_time or 'not given'}, not {b_time or 'not given'}")
    mine_w, ref_w = _worked(v), _worked(ref)
    trains = _gained_lost("Trains", [w[0] for w in mine_w], [w[0] for w in ref_w])
    if trains:
        out.append(trains)
    pairs = _pairs(mine_w, ref_w)
    moved = []
    said_v = {i: (False, False) for i in range(len(mine_w)) if i not in pairs}
    said_ref = {j: (False, False) for j in range(len(ref_w)) if j not in pairs.values()}
    for i, (train, joins, at, leaves, off) in enumerate(mine_w):
        if i not in pairs:
            continue
        was = ref_w[pairs[i]]
        bits = []
        if (joins, at) != (was[1], was[2]):
            bits.append(f"joined {_spots(joins, at, was[1], was[2])}")
        if (leaves, off) != (was[3], was[4]):
            bits.append(f"left {_spots(leaves, off, was[3], was[4])}")
        if bits:
            said_v[i] = said_ref[pairs[i]] = ((joins, at) != (was[1], was[2]), (leaves, off) != (was[3], was[4]))
            moved.append(f"{train} {' and '.join(bits)}")
    if moved:
        out.append("Times and places: " + "; ".join(moved[:MOST])
                   + (f"; and {len(moved) - MOST} more" if len(moved) > MOST else ""))
    for what, mine_l, theirs_l in (("Breaks", [_break_text(b) for b in v.breaks], [_break_text(b) for b in ref.breaks]),
                                   ("Reliefs", [_relief_text(r) for r in v.reliefs],
                                    [_relief_text(r) for r in ref.reliefs]),
                                   ("Route codes", v.routes, ref.routes), ("Notes", v.notes, ref.notes)):
        said = _gained_lost(what, mine_l, theirs_l)
        if said:
            out.append(said)
    if v.hours != ref.hours:
        out.append(f"Hours {_hours(v.hours)}, not {_hours(ref.hours)}")
    if v.miles != ref.miles:
        out.append(f"Miles {_miles(v.miles)}, not {_miles(ref.miles)}")
    for what, mine_s, theirs_s in (("Link", v.link, ref.link), ("Grade", v.grade, ref.grade)):
        if mine_s != theirs_s:
            out.append(f"{what} {mine_s or 'none'}, not {theirs_s or 'none'}")
    # CRW-8: the lines of work nothing above has said (a passenger trip, a taxi, an activity) were counted only when
    # nothing else differed, so a new sign-on time hid them
    a, b = _unsaid(v, said_v), _unsaid(ref, said_ref)
    n = sum((a - b).values()) or sum((b - a).values())
    if n:
        from rstools.naming import agree, plural
        out.append(f"Other lines of work: {plural(n, 'line')} {agree(n, 'differs', 'differ')}")
    elif not out and crew_work(v) != crew_work(ref):
        out.append("Other lines of work: the same lines in another order")
    return out


def _hours(minutes: Optional[int]) -> str:
    return "not given" if minutes is None else f"{minutes // 60}:{minutes % 60:02d}"


def _miles(miles: Optional[float]) -> str:
    return "not given" if miles is None else f"{miles:g}"


# ------------------------------------------------------------------------------------------------ the splits

@dataclass
class Ver:
    row: dict
    v: Version
    days: frozenset
    letter: str = ""                # versions with the same crew work share a letter (A for the first)
    differs: List[str] = field(default_factory=list)
    merge: str = ""                 # the one version it could be part of ('MTWThO, 13/12/26 to 16/05/27')
    merged_with: List[str] = field(default_factory=list)
    lacks: List[str] = field(default_factory=list)      # notes another version of the turn has


@dataclass
class TurnSplit:
    turn: str                       # 'SNGX DVR BHD 101'
    plan: str
    by: str                         # 'days', 'dates' or 'days and dates'
    versions: List[Ver]

    @property
    def real(self) -> str:
        n = len({x.letter for x in self.versions})
        if n == 1:
            return "No change in the crew work"
        if n == len(self.versions):
            return "Each version's crew work differs"
        return "Some versions have the same crew work"


@dataclass
class Splits:
    turns: List[TurnSplit] = field(default_factory=list)
    without_work: int = 0           # versions in the list with no Work (read before 4.57.0): read the prints again


def _dates_text(start: Optional[datetime.date], end: Optional[datetime.date]) -> str:
    if start is None and end is None:
        return ""
    return f"{start:%d/%m/%y} to {end:%d/%m/%y}" if start and end else f"{start or end:%d/%m/%y}"


def dates_of(x: Ver) -> str:
    return _dates_text(x.v.start, x.v.end)


def lettered(n: int) -> str:
    """A, B... Z, AA, AB...: each its own (CRW-14: every one after the 26th was Z, as if they were the same)."""
    out = ""
    while n >= 0:
        n, i = n // 26 - 1, n % 26
        out = chr(ord("A") + i) + out
    return out


def _week(d: Optional[datetime.date]) -> Optional[datetime.date]:
    return None if d is None else d - datetime.timedelta(days=d.weekday())


def find(turns: Sequence[dict], how: str = "neighbours") -> Splits:
    """Every crew turn with more than one version in the crew turns list (by print, depot, turn and plan: LTP with
    LTP, STP with STP), each version's crew work compared with the first's. Versions with the same crew work could
    be one: weekday versions of the same weeks by their days (`how`: neighbouring days only, or any, as the merge
    check groups them; Saturday and Sunday are never merged into weekdays), and versions of the same days by their
    dates where those meet or overlap."""
    from rstools.days import days_of_code
    from rstools.statspack.merges import WEEKDAYS, Item, days_code, groups, plan_class
    out = Splits()
    by: Dict[tuple, List[Ver]] = defaultdict(list)
    for r in turns:
        v = version_of(r)
        if v is None:
            out.without_work += 1
            continue
        try:
            days = frozenset(days_of_code(v.days)) if v.days else frozenset()
        except (ValueError, KeyError):
            days = frozenset()
        by[(str(r.get("Print", "")), v.depot, v.turn, plan_class(v.plan))].append(Ver(r, v, days))
    for (prt, depot, turn, plan), vers in sorted(by.items(), key=lambda kv: kv[0]):
        if len(vers) < 2:
            continue
        vers.sort(key=lambda x: (x.v.start or datetime.date.min, min(x.days, default=7), x.v.days))
        letters: Dict[tuple, str] = {}
        for x in vers:
            letters.setdefault(crew_work(x.v), lettered(len(letters)))
            x.letter = letters[crew_work(x.v)]
        ref = vers[0]
        for x in vers[1:]:
            x.differs = differences(x.v, ref.v)
            if not x.differs:
                minor = not_counted(x.v, ref.v)
                x.differs = ["The same crew work" + (f"; {_listed(minor)} differ" if minor else "")]
        notes = [n for x in vers for n in x.v.notes]
        for x in vers:
            x.lacks = [n for n in dict.fromkeys(notes) if n not in x.v.notes]
        # weekday versions of the same weeks with the same crew work: by their days
        weeks: Dict[tuple, List[Item]] = defaultdict(list)
        for x in vers:
            if x.days and not x.days - WEEKDAYS:
                weeks[(_week(x.v.start), _week(x.v.end))].append(Item(x.days, crew_work(x.v), x))
        for items in weeks.values():
            for g in groups(items, how):
                together: List[Ver] = [it.ref for it in g]               # type: ignore[misc]
                merged = days_code(set().union(*(x.days for x in together)))
                starts = [x.v.start for x in together if x.v.start]
                ends = [x.v.end for x in together if x.v.end]
                span = _dates_text(min(starts, default=None), max(ends, default=None))
                for x in together:
                    x.merge = ", ".join(p for p in (merged, span) if p)
                    x.merged_with = [y.v.days for y in together if y is not x]
        # versions of the same days with the same crew work, their dates meeting or overlapping
        same_days: Dict[tuple, List[Ver]] = defaultdict(list)
        for x in vers:
            if not x.merge and x.v.start and x.v.end:
                same_days[(x.days, crew_work(x.v))].append(x)
        for run in same_days.values():
            run.sort(key=lambda x: x.v.start or datetime.date.min)
            pieces: List[List[Ver]] = []
            for x in run:
                last = pieces[-1][-1] if pieces else None
                if last is not None and last.v.end and x.v.start and x.v.start <= last.v.end + datetime.timedelta(1):
                    pieces[-1].append(x)
                else:
                    pieces.append([x])
            for piece in pieces:
                if len(piece) < 2:
                    continue
                start = min(x.v.start for x in piece if x.v.start)
                end = max(x.v.end for x in piece if x.v.end)
                for x in piece:
                    x.merge = f"{x.v.days}, {_dates_text(start, end)}"
                    x.merged_with = [f"{y.v.days} {dates_of(y)}" for y in piece if y is not x]
        by_days = len({x.days for x in vers}) > 1
        by_dates = len({(_week(x.v.start), _week(x.v.end)) for x in vers}) > 1     # (day versions start in one week)
        split = "days and dates" if by_days and by_dates else "dates" if by_dates else "days"
        out.turns.append(TurnSplit(f"{prt} {depot} {turn}".strip(), plan, split, vers))
    return out


def counts(s: Splits) -> Dict[str, int]:
    """The summary's counts: turns split, splits with no change in the crew work, versions that could be merged and
    versions lacking a note another version has."""
    return {"turns": len(s.turns),
            "no change": sum(1 for t in s.turns if len({x.letter for x in t.versions}) == 1),
            "could merge": sum(1 for t in s.turns for x in t.versions if x.merge),
            "lack a note": sum(1 for t in s.turns for x in t.versions if x.lacks)}


def rows(s: Splits) -> List[list]:
    """The Crew turn splits tab's rows, one a version, each turn's versions together."""
    out = []
    for t in s.turns:
        for i, x in enumerate(t.versions):
            out.append([t.turn, t.plan, t.by, t.real, x.v.days, dates_of(x), x.letter,
                        "First version" if i == 0 else "; ".join(x.differs),
                        x.merge, ", ".join(x.merged_with), "; ".join(x.lacks)])
    return out


HEADINGS = ["Turn", "Plan", "Split by", "The split", "Days", "Dates", "Crew work", "What differs from the first",
            "Could be one version", "With", "Notes not on this version"]
WIDTHS = [24, 6, 14, 30, 8, 20, 8, 70, 26, 20, 50]
