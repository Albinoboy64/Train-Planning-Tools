"""Check unit diagrams and trains for possible merges: where an Attune XML holds weekday versions (MO, TO, WO, ThO,
FO) of a diagram, train or crew turn that could be one version.

Weekdays only: a Saturday or Sunday version is never merged with a weekday one. LTP is compared with LTP and STP
with STP, and versions only within the same dates (the week they start and the week they end). Day groups are
neighbouring days only (SX, MTWO, TWThO...) or any combination (MWFO...).

What it finds:
- Diagram merges: day versions of a diagram that are identical (every train, time, stop, activity, formation and
  note), that differ only in unit numbers (the coupled units' numbers and the next-day number), or that would be
  identical once their trains are merged.
- Next-day merges: day versions that differ only in the next-day number, where the next-day diagrams match too
  (unit type, formation, first departure time and place, and platform).
- Train merges: versions of a headcode with nothing different but their days, dates and Attune's train key
  (rstools.timetable.daymerge's comparison), weekdays only; given the plan's VPT, its trains in full (lines,
  allowances, timing load and the rest).
- Nearly the same: weekday versions of a train or diagram, on separate days, that differ in one thing only.
- Crew turn merges: versions of a turn in the crew prints read under Settings > Crew rules that are the same
  in everything but their days and dates (work, times, breaks, unit types, reliefs and notes).
- Crew turn splits: every turn printed as more than one version, whether the split changes the crew work, what
  differs in words, the versions that could be one and the notes a version lacks (rstools.crew.turnsplits).
- Suggested numbering: a renumbering of each day's diagrams, within each depot and unit type and using only that
  day's numbers, that lets the most diagrams share a number across the week, changing as few as it can.
- Steps for Attune, in the order to do them; and, given the XML after the merges, a check that every train and
  diagram still runs the same on every date."""
from __future__ import annotations

import dataclasses
import datetime
import os
import re
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, FrozenSet, Hashable, Iterable, List, Optional, Sequence, Set, Tuple

from rstools.days import DAY_LETTERS, DAY_NAMES
from rstools.naming import nonzero, plural

WEEKDAYS = frozenset(range(5))
GROUPINGS = (("neighbours", "Neighbouring days only (SX, MTWO, TWThO...)"),
             ("any", "Any days (MWFO, TThO...)"))
Log = Callable[[str], None]
Progress = Callable[[float, str], None]


class MergeError(Exception):
    pass


# ------------------------------------------------------------------------------------------------- the pieces

def _monday(text: str) -> str:
    """The Monday of the week a 'yyyy-mm-dd' date falls in ('' when not given): day versions of one diagram start
    and end on different days of the same weeks."""
    try:
        d = datetime.date.fromisoformat((text or "")[:10])
    except ValueError:
        return ""
    return (d - datetime.timedelta(days=d.weekday())).isoformat()


def plan_class(plan: str) -> str:
    """'LTP' or 'STP' (a draft counts with STP: it is never merged into LTP)."""
    from .model import plan_rank
    return "LTP" if plan_rank(plan) <= plan_rank("LTP") else "STP"


def period(plan: str, start: str, end: str) -> Tuple[str, str, str]:
    return plan_class(plan), _monday(start), _monday(end)


def days_code(days: Iterable[int]) -> str:
    """'SX' for Monday to Friday, else the day letters: 'MTWO', 'MWFO'."""
    days = set(days)
    return "SX" if days == WEEKDAYS else "".join(DAY_LETTERS[d] for d in sorted(days)) + "O"


def _runs(days: Sequence[int]) -> List[List[int]]:
    out: List[List[int]] = []
    for d in sorted(days):
        if out and out[-1][-1] == d - 1:
            out[-1].append(d)
        else:
            out.append([d])
    return out


@dataclass
class Item:
    """One version: its days (weekdays only) and what it is, for grouping."""
    days: FrozenSet[int]
    fp: Hashable
    ref: object


def groups(items: Sequence[Item], how: str = "neighbours") -> List[List[Item]]:
    """The versions that could be one: those with the same fingerprint, two or more together; with 'neighbours',
    only where their days together make an unbroken run (a version whose days the run splits is left out)."""
    by: Dict[Hashable, List[Item]] = defaultdict(list)
    for it in items:
        by[it.fp].append(it)
    out = []
    for same in by.values():
        if len(same) < 2:
            continue
        if how == "any":
            out.append(sorted(same, key=lambda i: min(i.days)))
            continue
        for run in _runs([d for it in same for d in it.days]):
            inside = [it for it in same if it.days <= set(run)]
            if len(inside) > 1 and set().union(*(it.days for it in inside)) == set(run):
                out.append(sorted(inside, key=lambda i: min(i.days)))
            elif len(inside) > 1:                       # (days the run splits: the unbroken pieces of it)
                for sub in _runs([d for it in inside for d in it.days]):
                    part = [it for it in inside if it.days <= set(sub)]
                    if len(part) > 1:
                        out.append(sorted(part, key=lambda i: min(i.days)))
    return out


def train_fp(t) -> tuple:
    """Everything about a train version but its days, dates and key: every call's place, times (working and
    public), platform and stop type."""
    return tuple(dataclasses.astuple(c) for c in t.calls)


def _first_platform(x, d) -> str:
    if not d.moves:
        return ""
    t = x.trains.get(d.moves[0].key)
    c = t.calls[0] if t is not None and t.calls else None
    return getattr(c, "plat", "") if c is not None else ""


class Week:
    """The weekday versions of one XML's diagrams and trains, for one operator choice."""

    def __init__(self, x, operators: Sequence[str] = ()):
        from rstools.berthing import engine
        self.x = x
        self.diagrams = [d for d in x.diagrams if d.days & WEEKDAYS and not d.days - WEEKDAYS
                         and (not operators or engine.key_operator(d.key) in operators)]
        self.operators = tuple(operators)
        self.used = {m.key for d in self.diagrams for m in d.moves}
        self.weekend_mixed = sum(1 for d in x.diagrams if d.days & WEEKDAYS and d.days - WEEKDAYS)
        self.trains_fp = {k: train_fp(t) for k, t in x.trains.items()}
        # each period's diagrams by (weekday, number), Saturday and Sunday included (a next-day diagram)
        self.best: Dict[tuple, Dict[Tuple[int, str], Any]] = defaultdict(dict)
        for d in x.diagrams:
            for wd in d.days:
                self.best[period(d.plan, d.start, d.end)].setdefault((wd, d.key), d)

    def fleet_of(self, per, wd: int, key: str) -> str:
        d = self.best[per].get((wd, key))
        return d.fleet if d is not None else "?"

    def _moves(self, d, by_content: bool, per, wd: int, units: bool) -> tuple:
        out = []
        for m in d.moves:
            train = (m.train, self.trains_fp.get(m.key)) if by_content else m.key
            coupled = tuple(m.coupled) if units else tuple(self.fleet_of(per, wd, k) for k in m.coupled)
            out.append((train, m.origin, m.dest, m.dep, m.arr, coupled))
        return tuple(out)

    def next_match(self, per, wd: int, d) -> Optional[tuple]:
        """What a next-day diagram must match for the day split before it to go: its unit type, formation, first
        departure time and place, and platform (None: no next-day diagram found)."""
        from rstools.berthing.nextday import attune_next
        best = self.best[per]
        nxt = attune_next(best, wd, d.key) if (wd, d.key) in best else None
        if nxt is None:
            return None
        n = best[nxt]
        if not n.moves:
            return (n.fleet,)
        first = n.moves[0]
        return n.fleet, max(len(first.coupled), 1), first.dep, first.origin, _first_platform(self.x, n)

    def fp(self, d, wd: int, level: str) -> tuple:
        """A diagram version's fingerprint on a weekday. Levels: 'same' (identical, trains by key), 'trains'
        (trains by what they are, so identical once they are merged), 'nextday' (the next-day number masked, its
        diagram matched by next_match), 'units' (coupled units by unit type, the next-day number masked)."""
        from rstools.berthing.stays import _NOTE
        from rstools.timetable.daymerge import code_free
        per = period(d.plan, d.start, d.end)
        by_content = level != "same"
        notes: List[Hashable] = [n if _NOTE.match(str(n)) else code_free(str(n))[0] for n in d.notes]
        if level in ("nextday", "units"):
            masked: List[Hashable] = []
            for n in notes:
                m = _NOTE.match(str(n))
                if m is None:
                    masked.append(n)
                elif level == "nextday":
                    masked.append(("next", m.group(1), m.group(3), m.group(4), m.group(6),
                                   self.next_match(per, wd, d)))
                else:
                    masked.append(("next", m.group(1)))
            notes = masked
        return (d.fleet, self._moves(d, by_content, per, wd, level != "units"), tuple(d.stops),
                tuple(d.stop_secs), tuple(notes), d.static_loc)


# ------------------------------------------------------------------------------------------------- the checks

@dataclass
class DiagramMerge:
    key: str
    period: Tuple[str, str, str]
    days: List[FrozenSet[int]]          # each version's days, in order
    kind: str                           # 'Identical', 'Once its trains are merged', 'Unit numbers only', 'Next-day'
    fleet: str = ""

    @property
    def merged(self) -> Set[int]:
        return set().union(*self.days)


KINDS = (("same", "Identical"), ("trains", "Once its trains are merged"), ("nextday", "Next-day number only"),
         ("units", "Unit numbers only"))


def diagram_merges(w: Week, how: str = "neighbours") -> List[DiagramMerge]:
    """Every group of day versions of a diagram that could be one, at the strictest level it holds: identical,
    once its trains are merged, the next-day number only, then unit numbers only."""
    by: Dict[Tuple[str, tuple], list] = defaultdict(list)
    for d in w.diagrams:
        by[(d.key, period(d.plan, d.start, d.end))].append(d)
    out: List[DiagramMerge] = []
    for (key, per), vs in sorted(by.items(), key=lambda kv: (kv[0][0], kv[0][1])):
        if len(vs) < 2:
            continue
        seen: Set[FrozenSet[FrozenSet[int]]] = set()
        for level, kind in KINDS:
            items = []
            for d in vs:
                prints = {w.fp(d, wd, level) for wd in sorted(d.days)}
                if len(prints) == 1:                       # (a version spanning days that differ: never merged)
                    items.append(Item(frozenset(d.days), prints.pop(), d))
            for g in groups(items, how):
                sig = frozenset(it.days for it in g)
                if any(sig <= s for s in seen):
                    continue
                seen.add(sig)
                out.append(DiagramMerge(key, per, [it.days for it in g], kind, vs[0].fleet))
    return out


@dataclass
class TrainMerge:
    headcode: str
    period: Tuple[str, str, str]
    days: List[FrozenSet[int]]
    keys: List[str]
    origin: str = ""
    dep: Optional[int] = None


def _weekday_versions(w: Week, versions: Sequence[Any]) -> List[Any]:
    """The daymerge versions (trains or diagrams) that run on weekdays only, and with an operator chosen, only
    those its diagrams work."""
    return [v for v in versions if v.days and not v.days - WEEKDAYS
            and not (w.operators and not set(v.keys) & w.used)]


def train_merges(w: Week, how: str = "neighbours", trains: Optional[Sequence[Any]] = None) -> List[TrainMerge]:
    """Versions of a headcode that differ in nothing but their days and Attune's train key (weekdays only),
    compared as rstools.timetable.daymerge compares them: times, platforms, stops, dates by week, formation and
    other details; `trains`: daymerge's versions (the VPT's, when given), else the XML's."""
    from rstools.timetable import daymerge as dm
    if trains is None:
        trains = dm.read_xml(w.x.path)[0]
    by: Dict[Tuple[str, str], List[Item]] = defaultdict(list)
    for v in _weekday_versions(w, trains):
        by[(v.name, plan_class(v.plan))].append(Item(frozenset(v.days), dm.signature(v), v))
    out = []
    for (hc, _plan), items in sorted(by.items(), key=lambda kv: kv[0]):
        for g in groups(items, how):
            keys = [k for it in g for k in getattr(it.ref, "keys", ())]
            t0 = w.x.trains.get(keys[0]) if keys else None
            per = period(t0.plan, t0.start, t0.end) if t0 is not None else (_plan, "", "")
            calls = t0.calls if t0 is not None else []
            out.append(TrainMerge(hc, per, [it.days for it in g], keys, calls[0].loc if calls else "",
                                  calls[0].dep if calls else None))
    return out


@dataclass
class TurnMerge:
    turn: str                           # 'SNGX DVR BHD 101'
    days: List[str]                     # each version's days code, in order
    merged: Set[int]
    trains: List[str]
    trains_merge: bool = False          # a train merge found here touches its trains


def turn_merges(turns: Sequence[dict], how: str = "neighbours", train_heads: Iterable[str] = ()) -> List[TurnMerge]:
    """Versions of a crew turn (the crew turns list kept by Read crew prints..., rstools.crew.reliefs.turn_print)
    the same in everything but their days and dates: weekday versions of one plan, starting and ending in the same
    weeks. `train_heads`: headcodes with a train merge, marked on the turns that work them."""
    from rstools.days import days_of_code
    heads = {h[:4].upper() for h in train_heads}
    by: Dict[tuple, List[Item]] = defaultdict(list)
    for r in turns:
        code = str(r.get("Days", "") or "")
        try:
            days = frozenset(days_of_code(code)) if code else frozenset()
        except (ValueError, KeyError):
            continue
        if not days or days - WEEKDAYS or not r.get("Fingerprint"):
            continue
        by[(r.get("Print"), r.get("Depot"), r.get("Turn"), plan_class(str(r.get("Plan", ""))),
            _week_of(r.get("From")), _week_of(r.get("To")))].append(Item(days, r["Fingerprint"], r))
    out = []
    for (prt, depot, turn, *_rest), items in sorted(by.items(), key=lambda kv: tuple(str(x) for x in kv[0])):
        for g in groups(items, how):
            trains = str(g[0].ref.get("Trains", "")).split()                       # type: ignore[attr-defined]
            out.append(TurnMerge(f"{prt} {depot} {turn}", [str(it.ref.get("Days")) for it in g],   # type: ignore
                                 set().union(*(it.days for it in g)), trains,
                                 any(t[:4].upper() in heads for t in trains)))
    return out


def _week_of(text) -> str:
    """The Monday of a crew print's 'dd/mm/yy' date ('' when not given)."""
    try:
        d = datetime.datetime.strptime(str(text or "").strip(), "%d/%m/%y").date()
    except ValueError:
        return ""
    return (d - datetime.timedelta(days=d.weekday())).isoformat()


# ------------------------------------------------------------------------------------------ suggested numbering

@dataclass
class Renumber:
    day: int
    old: str
    new: str
    depot: str
    fleet: str


def _depot(key: str) -> str:
    m = re.match(r"[A-Z]+", key)
    return m.group(0) if m else ""


def suggest_numbers(w: Week, how: str = "neighbours") -> Tuple[List[Renumber], List[DiagramMerge]]:
    """A renumbering of each weekday's diagrams that lets the most share a number with the same diagram on other
    days (as 'Unit numbers only' merges do), within each depot, unit type and period, using only that day's own
    numbers; then the fewest changes. Returns the changes and the merges they allow that are not found without
    them."""
    cells: Dict[tuple, Dict[Tuple[int, str], tuple]] = defaultdict(dict)   # (period, depot, fleet) -> (wd, key) -> fp
    for d in w.diagrams:
        per = period(d.plan, d.start, d.end)
        for wd in d.days:
            cells[(per, _depot(d.key), d.fleet)][(wd, d.key)] = w.fp(d, wd, "units")
    changes: List[Renumber] = []
    allowed: List[DiagramMerge] = []
    before = {(m.key, m.period, frozenset(m.merged)) for m in diagram_merges(w, how)}
    for (per, depot, fleet), have in sorted(cells.items(), key=lambda kv: tuple(str(x) for x in kv[0])):
        numbers: Dict[int, Set[str]] = defaultdict(set)
        for wd, key in have:
            numbers[wd].add(key)
        by_fp: Dict[tuple, Dict[int, List[str]]] = defaultdict(lambda: defaultdict(list))
        for (wd, key), fp in sorted(have.items()):
            by_fp[fp][wd].append(key)
        new: Dict[Tuple[int, str], str] = {}
        taken: Dict[int, Set[str]] = defaultdict(set)
        swap: Dict[Tuple[int, str], str] = {}
        jobs = []
        for on in by_fp.values():                              # (two alike on one day: one for each)
            for i in range(max(len(v) for v in on.values())):
                days = {wd: keys[i] for wd, keys in on.items() if i < len(keys)}
                if len(days) > 1:
                    jobs.append(days)
        for days in sorted(jobs, key=lambda j: (-len(j), sorted(j.items()))):
            free = {wd: k for wd, k in days.items() if (wd, k) not in new}
            if len(free) < 2:
                continue
            best: Optional[Tuple[int, int, str]] = None
            for n in sorted(set().union(*(numbers[wd] for wd in free))):
                ok = [wd for wd in free if n in numbers[wd] and n not in taken[wd]]
                if how == "neighbours":
                    ok = max(_runs(ok), key=len) if ok else []
                if len(ok) < 2:
                    continue
                kept = sum(1 for wd in ok if free[wd] == n)
                if best is None or (len(ok), kept) > best[:2]:
                    best = (len(ok), kept, n)
            if best is None:
                continue
            n = best[2]
            ok = [wd for wd in free if n in numbers[wd] and n not in taken[wd]]
            if how == "neighbours":
                ok = max(_runs(ok), key=len)
            for wd in ok:
                new[(wd, free[wd])] = n
                taken[wd].add(n)
                if free[wd] != n:
                    swap[(wd, n)] = free[wd]            # (the diagram that had n takes this one's number)
        for (wd, key) in sorted(have):                      # the rest keep their own number where it is free
            if (wd, key) not in new and key not in taken[wd]:
                new[(wd, key)] = key
                taken[wd].add(key)
        for (wd, key) in sorted(have):
            if (wd, key) not in new:
                spare = sorted(numbers[wd] - taken[wd])
                pick = swap.get((wd, key))
                n = pick if pick in spare else spare[0]
                new[(wd, key)] = n
                taken[wd].add(n)
        changes += [Renumber(wd, key, n, depot, fleet) for (wd, key), n in sorted(new.items()) if n != key]
        # the merges the new numbers allow
        by_new: Dict[str, List[Item]] = defaultdict(list)
        for (wd, key), n in new.items():
            by_new[n].append(Item(frozenset({wd}), have[(wd, key)], key))
        for n, items in sorted(by_new.items()):
            for g in groups(items, how):
                merged = frozenset(set().union(*(it.days for it in g)))
                if (n, per, merged) not in before and any(it.ref != n for it in g):
                    allowed.append(DiagramMerge(n, per, [it.days for it in g], "After renumbering", fleet))
    return changes, allowed


# ---------------------------------------------------------------------------------------- check after merges

def _on_dates(x, operators: Sequence[str]):
    """Each date's trains and diagrams, by what they are: {date: Counter}."""
    from rstools.berthing import engine
    tfp = {k: train_fp(t) for k, t in x.trains.items()}
    out: Dict[datetime.date, Counter] = defaultdict(Counter)

    def dates(start: str, end: str, days: Set[int]):
        try:
            a = datetime.date.fromisoformat((start or x.start)[:10])
            b = datetime.date.fromisoformat((end or x.end)[:10])
        except ValueError:
            return
        while a <= b:
            if a.weekday() in days:
                yield a
            a += datetime.timedelta(days=1)
    for d in x.diagrams:
        if operators and engine.key_operator(d.key) not in operators:
            continue
        what = ("diagram", d.key, plan_class(d.plan), d.fleet,
                tuple((m.train, tfp.get(m.key), m.origin, m.dest, m.dep, m.arr, tuple(m.coupled)) for m in d.moves),
                tuple(d.stops), tuple(d.stop_secs), tuple(d.notes), d.static_loc)
        for day in dates(d.start, d.end, d.days):
            out[day][what] += 1
    used = {m.key for d in x.diagrams for m in d.moves
            if not operators or engine.key_operator(d.key) in operators}
    for k, t in x.trains.items():
        if operators and k not in used:
            continue
        seen = ("train", t.id, plan_class(t.plan), tfp[k])
        for day in dates(t.start, t.end, t.days):
            out[day][seen] += 1
    return out


def check_after(before, after, operators: Sequence[str] = ()) -> Tuple[List[list], Dict[str, int]]:
    """Whether every train and diagram runs the same on every date in the XML after the merges as before, only
    held as fewer versions: rows of (from, to, what, which, only before, only after) for the dates that differ,
    and the version counts."""
    a, b = _on_dates(before, operators), _on_dates(after, operators)
    found: Dict[tuple, List[datetime.date]] = defaultdict(list)
    for day in sorted(set(a) | set(b)):
        gone, new = a[day] - b[day], b[day] - a[day]
        for what in set(gone) | set(new):
            found[(what[0], what[1], gone[what], new[what])].append(day)
    rows = []
    for (kind, name, n_gone, n_new), days in sorted(found.items(), key=lambda kv: (kv[1][0], kv[0][:2])):
        by_wd: Dict[int, List[datetime.date]] = defaultdict(list)
        for day in days:
            by_wd[day.weekday()].append(day)
        for wd, some in sorted(by_wd.items()):
            rows.append([some[0], some[-1], DAY_NAMES[wd], len(some), "Diagram" if kind == "diagram" else "Train",
                         name, "Runs differently or not at all" if n_gone else "",
                         "Runs differently or is new" if n_new else ""])
    counts = {"Diagram versions before": len(before.diagrams), "Diagram versions after": len(after.diagrams),
              "Train versions before": len(before.trains), "Train versions after": len(after.trains)}
    return rows, counts


# --------------------------------------------------------------------------------------------- the workbook

def _dates(per: Tuple[str, str, str]) -> str:
    def show(t: str) -> str:
        return f"{t[8:10]}/{t[5:7]}/{t[2:4]}" if t else "?"
    return f"{per[0]}, weeks of {show(per[1])} to {show(per[2])}"


def _hhmm(secs: Optional[int]) -> str:
    return "" if secs is None else f"{secs // 3600 % 24:02d}:{secs % 3600 // 60:02d}"


@dataclass
class Found:
    diagrams: List[DiagramMerge] = field(default_factory=list)
    trains: List[TrainMerge] = field(default_factory=list)
    turns: List[TurnMerge] = field(default_factory=list)
    renumber: List[Renumber] = field(default_factory=list)
    after_renumber: List[DiagramMerge] = field(default_factory=list)
    crew_read: bool = False
    weekend_mixed: int = 0
    near: List[Any] = field(default_factory=list)          # daymerge.Near: weekday versions one thing apart
    splits: Any = None                                     # rstools.crew.turnsplits.Splits


def _iso(text) -> str:
    """A crew print's 'dd/mm/yy' date as 'yyyy-mm-dd' ('' when not given)."""
    try:
        return datetime.datetime.strptime(str(text or "").strip(), "%d/%m/%y").date().isoformat()
    except ValueError:
        return ""


def in_period(turn: dict, start: str, end: str) -> bool:
    """Whether a crew turn version's dates overlap the XML's (a turn or XML without dates: yes)."""
    first, last = _iso(turn.get("From")), _iso(turn.get("To"))
    return not ((last and start and last < start) or (first and end and first > end))


def find(x, how: str = "neighbours", operators: Sequence[str] = (), turns: Optional[Sequence[dict]] = None,
         vpt: str = "") -> Found:
    """Every merge in the XML (its trains from `vpt`, the same plan's VPT, when given); crew turns only those whose
    dates overlap the XML's. Raises MergeError (a VPT that cannot be read)."""
    from rstools.timetable import daymerge as dm
    w = Week(x, operators)
    dm_trains, dm_diagrams, formation, keys, _names = dm.read_xml(x.path)
    if vpt:
        try:
            dm_trains = dm.read_vpt(vpt, formation, keys)
        except dm.DayMergeError as exc:
            raise MergeError(str(exc)) from None
    trains = train_merges(w, how, dm_trains)
    near = (dm.groups_of(_weekday_versions(w, dm_trains), "Train")[1]
            + dm.groups_of(_weekday_versions(w, dm_diagrams), "Diagram", fleet=True)[1])
    read = bool(turns)
    turns = [t for t in (turns or []) if in_period(t, x.start, x.end)]
    changes, allowed = suggest_numbers(w, how)
    diagrams = diagram_merges(w, how)
    together = {("Train", t.headcode, d): i for i, t in enumerate(trains) for d in t.days}
    together.update({("Diagram", m.key, d): i for i, m in enumerate(diagrams + allowed, len(trains)) for d in m.days})
    near = [n for n in near                            # (pairs a merge above already puts together left out)
            if together.get((n.kind, n.a.name, n.a.days), -1)
            != together.get((n.kind, n.b.name, n.b.days), -2)]
    from rstools.crew import turnsplits
    return Found(diagrams, trains, turn_merges(turns, how, [t.headcode for t in trains]),
                 changes, allowed, read, w.weekend_mixed, near, turnsplits.find(turns, how))


def _splits_said(got: Found) -> str:
    """The summary's line for the crew turn splits."""
    from rstools.crew import turnsplits as TS
    if not got.crew_read:
        return "No crew prints read (Settings > Crew rules > Read crew prints...)"
    if got.splits is None or (not got.splits.turns and got.splits.without_work):
        return "Read the crew prints again (Settings > Crew rules > Read crew prints...) to see them"
    c = TS.counts(got.splits)
    return "; ".join([plural(c["turns"], "turn") + " with more than one version"] + [
        f"{plural(n, word)} {rest}" for n, word, rest in (
            (c["no change"], "split", "with no change in the crew work"),
            (c["could merge"], "version", "that could be merged"),
            (c["lack a note"], "version", "lacking a note another version has")) if n])


def _splits_note(got: Found) -> str:
    if not got.crew_read:
        return " No crew prints have been read."
    if got.splits is not None and got.splits.without_work:
        return (f" Left out: {plural(got.splits.without_work, 'version')} read before version 4.57.0; read the "
                "crew prints again to include them.")
    return ""


def _crew_turns() -> List[dict]:
    from rstools.crew import compendium
    return list(compendium.load()["crew_turns"])


def default_name(xml: str) -> str:
    stem = os.path.splitext(os.path.basename(xml))[0]
    return f"Merge check – {stem}"


def run(xml: str, out_dir: str = "", name: str = "", how: str = "neighbours", operators: Sequence[str] = (),
        after: str = "", log: Log = lambda m: None, progress: Progress = lambda f, m: None,
        turns: Optional[Sequence[dict]] = None, vpt: str = "") -> Tuple[str, str]:
    """The merge check of a whole-week Attune XML (`after`: the XML after the merges, checked against it; `vpt`:
    the same plan's VPT, whose trains are compared in full). Returns (path, summary). Raises MergeError."""
    from rstools.berthing.xmlread import BerthingError, read_xml
    from rstools.fsutil import output_folder, unique_stem
    from rstools.timetable.xlstyle import add_sheet, new_workbook, save
    if how not in dict(GROUPINGS):
        raise MergeError(f"Day groups are {' or '.join(dict(GROUPINGS))}.")
    progress(0.05, "Reading the XML...")
    try:
        x = read_xml(xml)
        y = read_xml(after, 1) if after else None
    except BerthingError as exc:
        raise MergeError(str(exc))
    progress(0.3, "Comparing the day versions...")
    got = find(x, how, operators, _crew_turns() if turns is None else turns, vpt)
    name_of = {k: v for k, v in x.locations.items()}
    wb = new_workbook()
    n_diag = [m for m in got.diagrams if m.kind != "Next-day number only"]
    n_next = [m for m in got.diagrams if m.kind == "Next-day number only"]
    about = [["Made from", os.path.basename(xml) + (f" and {os.path.basename(vpt)}" if vpt else "")],
             ["Made", f"{datetime.datetime.now():%d/%m/%Y %H:%M}"],
             ["Day groups", dict(GROUPINGS)[how]],
             ["Operators", ", ".join(operators) + " only" if operators else "Every operator"],
             ["Diagram merges", str(len(n_diag))], ["Next-day merges", str(len(n_next))],
             ["Train merges", str(len(got.trains))],
             ["Crew turn merges", str(len(got.turns)) if got.crew_read else
              "No crew prints read (Settings > Crew rules > Read crew prints...)"],
             ["Crew turn splits", _splits_said(got)],
             ["Diagrams renumbered (suggested)", str(len(got.renumber))],
             ["Merges the renumbering allows", str(len(got.after_renumber))],
             ["Nearly the same", str(len(got.near))]]
    if got.weekend_mixed:
        about.append(["Left out", f"{plural(got.weekend_mixed, 'diagram version')} running on weekdays and at the "
                                  "weekend together"])
    add_sheet(wb, "Summary", ["Item", "Detail"], about, [34, 90], heading="Unit diagram and train merges",
              note="Weekday versions (MO, TO, WO, ThO, FO) that could be one version. Saturday and Sunday are never "
                   "merged into weekdays; LTP is compared with LTP and STP with STP, within the same dates.")

    def merge_rows(ms: Sequence[DiagramMerge]) -> List[list]:
        return [[m.key, m.fleet, _dates(m.period), ", ".join(days_code(d) for d in m.days), days_code(m.merged),
                 m.kind] for m in ms]
    heads = ["Diagram", "Unit type", "Plan and dates", "Versions now", "Could be", "How alike"]
    add_sheet(wb, "Diagram merges", heads, merge_rows(n_diag + got.after_renumber), [10, 10, 36, 30, 12, 26],
              heading="Diagrams that could be one version",
              note="Identical: every train, time, stop, activity, formation and note. Once its trains are merged: "
                   "the same once the Train merges are made. Unit numbers only: the coupled units' and next-day "
                   "numbers differ, the unit types do not. After renumbering: with the Suggested numbering.")
    add_sheet(wb, "Next-day merges", heads, merge_rows(n_next), [10, 10, 36, 30, 12, 26],
              heading="Diagrams that differ only in the next-day number",
              note="The next-day diagrams match too: unit type, formation, first departure time and place, and "
                   "platform, though they may differ later (that day split stays).")
    add_sheet(wb, "Train merges", ["Train", "Plan and dates", "From", "Departs", "Versions now", "Could be"],
              [[t.headcode, _dates(t.period), name_of.get(t.origin, t.origin), _hhmm(t.dep),
                ", ".join(days_code(d) for d in t.days), days_code(set().union(*t.days))] for t in got.trains],
              [10, 36, 30, 9, 30, 12], heading="Trains that could be one version",
              note="Versions of a headcode that differ in nothing but their days, dates and Attune's train key: "
                   "every call's place, working and public times, stop type and platform.")
    near = sorted(got.near, key=lambda n: (n.kind != "Diagram", n.a.name, sorted(n.a.days), sorted(n.b.days)))
    add_sheet(wb, "Nearly the same", ["Kind", "Name", "Plan", "Days", "Other days", "What differs"],
              [[n.kind, n.a.name, n.a.plan, days_code(n.a.days), days_code(n.b.days), "; ".join(n.differs)]
               for n in near], [10, 10, 6, 12, 12, 70], heading="Weekday versions that differ in one thing",
              note="Versions of a train or diagram on separate weekdays that would merge but for the one thing "
                   "listed. " + ("Trains are compared in full from the VPT: lines, allowances, timing load and "
                                 "the rest." if vpt else "With the plan's VPT, trains are compared in full."))
    add_sheet(wb, "Crew turn merges", ["Turn", "Versions now", "Could be", "Trains worked", "A train merge too"],
              [[t.turn, ", ".join(t.days), days_code(t.merged), ", ".join(t.trains[:10])
                + (f" and {len(t.trains) - 10} more" if len(t.trains) > 10 else ""), "Yes" if t.trains_merge else ""]
               for t in got.turns], [26, 30, 12, 70, 14], heading="Crew turns that could be one version",
              note="Versions of a turn in the crew prints read under Settings > Crew rules that are the same in "
                   "everything but their days and dates: every line of work, time, break, unit type, relief and "
                   "note. A train merge too: a train it works has a train merge."
                   + ("" if got.crew_read else " No crew prints have been read."))
    from rstools.crew import turnsplits as TS
    add_sheet(wb, "Crew turn splits", TS.HEADINGS, TS.rows(got.splits) if got.splits else [], TS.WIDTHS,
              heading="Crew turns printed as more than one version",
              note="Each version's crew work compared with the turn's first version. The crew work is the sign on "
                   "and off, every line of work, the breaks, reliefs, route codes, hours and miles; line day codes, "
                   "unit types and unit diagram numbers do not count, and notes are listed, not compared. Versions "
                   "with the same letter have the same crew work. Could be one version: weekday versions of the "
                   "same weeks, or versions of the same days whose dates meet; Saturday and Sunday are never merged "
                   "into weekdays." + _splits_note(got))
    add_sheet(wb, "Suggested numbering", ["Day", "Depot", "Unit type", "Number now", "Suggested number"],
              [[DAY_NAMES[r.day], r.depot, r.fleet, r.old, r.new] for r in got.renumber], [12, 8, 10, 14, 18],
              heading="A renumbering that allows more merges",
              note="Within each depot and unit type, using only that day's own numbers and leaving Saturday and "
                   "Sunday as they are: the most diagrams sharing a number across the week, then the fewest changes. "
                   "Coupled units' and next-day numbers change with it.")
    steps = []
    n = 0
    for t in got.trains:
        n += 1
        steps.append([n, "Merge trains", f"{t.headcode} ({_dates(t.period)}): "
                      f"{', '.join(days_code(d) for d in t.days)} into one {days_code(set().union(*t.days))} version"])
    for r in got.renumber:
        n += 1
        steps.append([n, "Renumber diagrams", f"{DAY_NAMES[r.day]}: {r.old} to {r.new}"])
    for m in n_diag + n_next + got.after_renumber:
        n += 1
        steps.append([n, "Merge diagrams", f"{m.key} ({_dates(m.period)}): {', '.join(days_code(d) for d in m.days)} "
                      f"into one {days_code(m.merged)} version ({m.kind.lower()})"])
    for tm in got.turns:
        n += 1
        steps.append([n, "Merge crew turns", f"{tm.turn}: {', '.join(tm.days)} into one {days_code(tm.merged)} "
                      "version"])
    add_sheet(wb, "Steps", ["Step", "What", "Detail"], steps, [8, 20, 100], heading="Steps for Attune",
              note="In the order to do them: merging the trains first lets diagrams merge that use them, and the "
                   "renumbering lets more diagrams merge.")
    differ = 0
    if y is not None:
        progress(0.7, "Checking the XML after the merges...")
        rows, counts = check_after(x, y, operators)
        differ = len(rows)
        add_sheet(wb, "Check after the merges", ["From", "To", "Day", "Dates", "What", "Which", "Before", "After"],
                  rows, [12, 12, 12, 8, 10, 12, 30, 30], formats={1: "dd/mm/yyyy", 2: "dd/mm/yyyy"},
                  heading="Every train and diagram on every date, before and after the merges",
                  note=f"Made from {os.path.basename(after)}. Nothing listed: every train and diagram runs the same "
                       "on every date, only held as fewer versions. "
                       + "; ".join(f"{k}: {v:,}" for k, v in counts.items()) + ".")
    progress(0.9, "Writing...")
    folder = output_folder(out_dir)
    stem = name or default_name(xml)
    path = os.path.join(folder, unique_stem(folder, stem, (".xlsx",)) + ".xlsx")
    save(wb, path, "Merge check")
    log(f"Saved: {path}")
    progress(1.0, "Done")
    def words(word: str):
        return lambda n: word if n == 1 else word + "s"
    found = nonzero([(len(n_diag) + len(got.after_renumber), words("diagram merge")),
                     (len(n_next), words("next-day merge")), (len(got.trains), words("train merge")),
                     (len(got.turns), words("crew turn merge"))])
    summary = f"{found} found." if found else "No merges found."
    if y is not None:
        summary += (" After the merges: every train and diagram runs the same on every date." if not differ else
                    f" After the merges: {plural(differ, 'difference')} listed.")
    return path, summary
