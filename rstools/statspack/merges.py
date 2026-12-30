"""Check unit diagrams and trains for possible merges: where an Attune XML holds weekday versions (MO, TO, WO, ThO,
FO) of a diagram, train or crew turn that could be one version.

Weekdays only: a Saturday or Sunday version is never merged with a weekday one. LTP is compared with LTP and STP
with STP, and versions only within the same dates (the week they start and the week they end). Day groups are
neighbouring days only (SX, MTWO, TWThO...) or any combination (MWFO...).

What it finds:
- Diagram merges: day versions of a diagram that are identical (every train, time, stop, activity, formation and
  note), that would be identical once their trains are merged, or that differ only in an attached unit's number or
  the next-day number. Attune cannot merge versions whose next-day number differs until it is the same (the owner,
  5.0.88), so those say so, come last in the steps and are on Nearly the same too, with whether the next-day diagrams
  start alike (the same train, unit type, formation and platform). Where the next day's train is another one, the days
  need a diagram each whatever their numbers (the owner, 5.0.94; xmledit.nexttrain): such versions are never a step, and
  with one number they are on Nearly the same only. Those that go from depot to
  depot with no next-day number are marked: the quickest to merge.
- Train merges: versions of a headcode with nothing different but their days, dates and Attune's train key
  (rstools.timetable.daymerge's comparison), weekdays only; given the plan's VPT, its trains in full (lines,
  allowances, timing load and the rest).
- Nearly the same: weekday versions of a train or diagram, on separate days, that differ in one thing only.
- The timetable period each runs in, by name (Periods): Pre-summer, Summer, Leaf fall..., or the planner's own names.
- Crew turn merges: versions of a turn in the crew prints read under Settings > Crew rules that are the same
  in everything but their days and dates (work, times, breaks, unit types, reliefs and notes).
- Suggested numbering: the numbers that Renumber and merge in the Timetable editor gives (rstools.xmledit.fewest),
  which leave the fewest diagrams it finds, and the merges they allow.
- Steps for Attune, in the order to do them; and, given the XML after the merges, a check that every train and
  diagram still runs the same on every date."""
from __future__ import annotations

import dataclasses
import datetime
import os
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, FrozenSet, Hashable, Iterable, List, Optional, Sequence, Set, Tuple

from rstools import made
from rstools.days import DAY_NAMES, only_code
from rstools.naming import agree, nonzero, plural
from rstools.clock import clock as _hhmm

WEEKDAYS = frozenset(range(5))
WHOLE = "Whole timetable"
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
    """'SX' for Monday to Friday, else the day letters (days.only_code): 'MTWO', 'MWFO'; '' for none."""
    days = set(days)
    return "SX" if days == WEEKDAYS else only_code(days)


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


def _notes(notes: Iterable[object]) -> List[Hashable]:
    """A diagram's notes without their day codes: the same next-day number on each day reads 'BI6 05+10TO' on Monday
    and 'BI6 05+10WO' on Tuesday (5.0.88: that once counted as a next-day number that differs)."""
    from rstools.berthing.stays import _NOTE
    from rstools.timetable.daymerge import code_free
    out: List[Hashable] = []
    for n in map(str, notes):
        m = _NOTE.match(n)
        out.append(code_free(n)[0] if m is None else n[:m.start(5)] + n[m.end(5):])
    return out


class Periods:
    """The timetable periods of an XML (its date split parts, as a run shows them) and their names: the planner's
    (Name the date splits...), else Summer, Leaf fall and the periods either side (splitcause.period_names), else
    their dates."""

    def __init__(self, x, operators: Sequence[str] = ()):
        from rstools import datesplit as DS, splitcause as SC
        from rstools.berthing import engine
        from rstools.berthing.splitcheck import only_operators
        own = [only_operators(x, operators)]
        self.spans = engine.shown_parts(own)[0]
        if len(self.spans) > 1:
            read = SC.from_xml(own)
            causes = {k: c.cause for k, c in SC.details(read, self.spans).items()}
            self.spans = DS.name_all(self.spans, {
                **SC.period_names(self.spans, {**causes, **SC.main_cause(read, self.spans)}),
                **DS.carried(self.spans, DS.load_names())})

    def of(self, versions: Iterable[Any]) -> str:
        """The periods these versions (days, start and end) run in: 'Pre-summer', 'Summer, Leaf fall', or 'Whole
        timetable'; '' where none is known (a week of its own, or an STP in a timetable with no date splits)."""
        from rstools import datesplit as DS
        vs = list(versions)
        dated = [DS.Dated(DS.parse(v.start), DS.parse(v.end), frozenset(v.days), "") for v in vs]
        on = [s for s in self.spans if any(DS.runs_in(d, s) for d in dated)]
        if on and len(on) == len(self.spans):
            stp = any(plan_class(getattr(v, "plan", "")) == "STP" for v in vs)
            return "" if stp and len(on) == 1 else WHOLE
        return ", ".join(s.label() for s in on)

    def text(self) -> str:
        """'Pre-leaf fall (17/05/26 to 20/09/26), Leaf fall (21/09/26 to 12/12/26)'; 'No date splits'."""
        if len(self.spans) < 2:
            return "No date splits: one timetable throughout"
        return ", ".join(f"{s.name} ({s.dates()})" if s.name and s.dates() not in s.name
                         else s.label() for s in self.spans)


def units_on(m) -> Tuple[str, ...]:
    """The units on a move, each once: Attune names one for each version of it that shares the move."""
    return tuple(dict.fromkeys(m.coupled))


class Week:
    """The weekday versions of one XML's diagrams and trains, for one operator choice."""

    def __init__(self, x, operators: Sequence[str] = (), periods: Optional[Periods] = None):
        from rstools.berthing import engine
        from rstools.xmledit.nexttrain import NextTrains
        self.x = x
        self.diagrams = [d for d in x.diagrams if d.days & WEEKDAYS and not d.days - WEEKDAYS
                         and (not operators or engine.key_operator(d.key) in operators)]
        self.operators = tuple(operators)
        self.used = {m.key for d in self.diagrams for m in d.moves}
        self.periods = periods or Periods(x, operators)
        self.weekend_mixed = sum(1 for d in x.diagrams if d.days & WEEKDAYS and d.days - WEEKDAYS)
        self.trains_fp = {k: train_fp(t) for k, t in x.trains.items()}
        # {a train version: the first of those a train merge makes one with it}, where a VPT says which those are
        self.trains_as: Optional[Dict[str, str]] = None
        # each period's diagrams by (weekday, number), Saturday and Sunday included (a next-day diagram)
        self.nexts = NextTrains(x.diagrams, x.start, x.end)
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
            train = m.key if not by_content else (
                m.train, self.trains_fp.get(m.key), "" if self.trains_as is None else self.trains_as.get(m.key, m.key))
            on = units_on(m)
            coupled: tuple = on
            if not units:                                      # (their types, and which of them it is)
                coupled = tuple(self.fleet_of(per, wd, k) for k in on), on.index(d.key) if d.key in on else 0
            out.append((train, m.origin, m.dest, m.dep, m.arr, coupled))
        return tuple(out)

    def next_match(self, per, wd: int, d) -> Optional[tuple]:
        """What a next-day diagram must match for the day split before it to go: its unit type, formation, first
        departure time and place, and platform, and the train as well (`nexts`; None: no next-day diagram found)."""
        from rstools.berthing.nextday import attune_next
        best = self.best[per]
        nxt = attune_next(best, wd, d.key) if (wd, d.key) in best else None
        if nxt is None:
            return None
        n = best[nxt]
        if not n.moves:
            return (n.fleet,)
        first = n.moves[0]
        return n.fleet, max(len(units_on(first)), 1), first.dep, first.origin, _first_platform(self.x, n)

    def fp(self, d, wd: int, level: str) -> tuple:
        """A diagram version's fingerprint on a weekday. Levels: 'same' (identical, trains by key), 'trains'
        (trains by what they are, so identical once they are merged), 'attached' (coupled units by unit type),
        'nextday' (the next-day number masked, its diagram matched by next_match), 'next' (coupled units by unit
        type, the next-day number masked)."""
        from rstools.berthing.stays import _NOTE
        per = period(d.plan, d.start, d.end)
        by_content = level != "same"
        notes: List[Hashable] = _notes(d.notes)
        if level in ("nextday", "next"):
            masked: List[Hashable] = []
            for n in d.notes:
                m = _NOTE.match(str(n))
                if m is None:
                    masked += _notes([n])
                elif level == "nextday":
                    masked.append(("next", m.group(1), m.group(3), m.group(4), m.group(6), str(n)[m.end():].strip(),
                                   self.next_match(per, wd, d)))
                else:
                    masked.append(("next", str(n)[m.end():].strip()))
            notes = masked
        units = level not in ("attached", "next")
        return (d.fleet, self._moves(d, by_content, per, wd, units), tuple(d.stops), tuple(d.stop_secs),
                tuple(notes), d.static_loc)


# ------------------------------------------------------------------------------------------------- the checks

SAME, TRAINS = "Identical", "Identical once its trains are merged"
ATTACHED = "Attached unit's number only"
RENUMBERED = "Identical after renumbering"
NEXT = "Next-day number only"
NEXT_TIME = "Next-day time only"                    # (the same number, leaving at another time or in another place)
NEXT_TRAIN = "Next-day train only"                  # (the same number, but that diagram works another train)
NEXT_BOTH = "Next-day number and train only"
ALIKE = "; the next-day diagrams start alike"


Version = Tuple[str, Tuple[str, str, str], FrozenSet[int]]      # a diagram version: its number, plan and weeks, days


@dataclass
class DiagramMerge:
    key: str
    period: Tuple[str, str, str]
    days: List[FrozenSet[int]]          # each version's days, in order
    kind: str                           # how alike they are: SAME, TRAINS, ATTACHED...; or NEXT and the like
    fleet: str = ""
    numbers: str = ""                   # the unit numbers that differ, with their days
    depot: bool = False                 # from depot to depot with no next-day number: the quickest to merge
    held: bool = False                  # the next-day number differs, so it cannot be merged until it is the same
    split: bool = False                 # the next day's train differs, so it cannot be merged at all (held too)
    when: str = ""                      # its timetable period's name: 'Leaf fall' (Periods)
    versions: List[Any] = field(default_factory=list, repr=False)       # the diagrams themselves
    was: FrozenSet[Version] = frozenset()                   # ... and as they are now, before any renumbering
    apart: str = ""                     # its versions in words, where they are of different weeks

    @property
    def merged(self) -> Set[int]:
        return set().union(*self.days)

    @property
    def possible(self) -> bool:
        """Whether it belongs with the merges: not where one next-day number leads to two trains."""
        return not self.split or len({tuple(n for n, _rest in next_notes(d.notes)) for d in self.versions}) > 1

    @property
    def now(self) -> str:
        """Its versions: 'MO, TO', with their dates where those differ."""
        return self.apart or ", ".join(days_code(d) for d in self.days)


KINDS = (("same", SAME), ("trains", TRAINS), ("attached", ATTACHED), ("nextday", NEXT), ("next", NEXT))


def next_notes(notes: Iterable[object]) -> Tuple[Tuple[str, str], ...]:
    """A diagram's next-day workings without their day codes: (the number, 'BI6'; its time and position, '05+10
    (F)')."""
    from rstools.berthing.stays import _NOTE
    found = [m for m in (_NOTE.match(str(n)) for n in notes) if m is not None]
    return tuple((m.group(1) + m.group(2), " ".join(m.string[:m.start(5)][m.end(2):].split())
                  + (f" ({m.group(6)})" if m.group(6) else "")) for m in found)


def depot_to_depot(origin: str, dest: str, notes: Iterable[object]) -> bool:
    """Whether a diagram starts and ends at a major depot (units.DEPOT_ROADS) and has no next-day number."""
    from .units import depot_road
    return depot_road(origin) and depot_road(dest) and not next_notes(notes)


def after_renumbering(kind: str) -> str:
    """How alike versions are once renumbered: 'After renumbering, attached unit's number only'."""
    return RENUMBERED if kind == SAME else f"After renumbering, {kind[:1].lower()}{kind[1:]}"


def _by_days(values: Sequence[Tuple[FrozenSet[int], str]]) -> str:
    """'BI6 (MO), BI7 (TWO)': each number with the days it is on, in the order they come."""
    on: Dict[str, Set[int]] = {}
    for days, value in values:
        on.setdefault(value or "none", set()).update(days)
    return ", ".join(f"{value} ({days_code(days)})" for value, days in on.items())


def numbers_apart(days: Sequence[FrozenSet[int]], coupled: Sequence[Sequence[Sequence[str]]],
                  nexts: Sequence[Sequence[Tuple[str, str]]]) -> Tuple[str, bool, str]:
    """Which unit numbers differ between versions of a diagram: (what differs in the next-day working: NEXT,
    NEXT_TIME or '', whether an attached unit's number does, the numbers in words). `coupled`: each version's units
    on each move; `nexts`: each version's next_notes."""
    words = []
    what = ""
    numbers = [" and ".join(n for n, _rest in some) for some in nexts]
    rests = [" and ".join(f"{n} {rest}" for n, rest in some) for some in nexts]
    if len(set(numbers)) > 1:
        what = NEXT
        words.append("Next day: " + _by_days(list(zip(days, numbers))))
    elif len(set(rests)) > 1:
        what = NEXT_TIME
        words.append("Next day: " + _by_days(list(zip(days, rests))))
    seen: List[str] = []
    if len({len(moves) for moves in coupled}) == 1:
        for units in zip(*coupled):                            # (one move in every version)
            if len({len(u) for u in units}) != 1:
                continue
            for some in zip(*units):
                if len(set(some)) > 1:
                    said = _by_days(list(zip(days, some)))
                    if said not in seen:
                        seen.append(said)
    if seen:
        words.append("Attached: " + "; ".join(seen))
    return what, bool(seen), ". ".join(words)


def diagram_merges(w: Week, how: str = "neighbours") -> List[DiagramMerge]:
    """Every group of day versions of a diagram that could be one, at the strictest level it holds: identical, once
    its trains are merged, an attached unit's number only; then those held apart by the next-day number (`held`)."""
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
                # (all but the last level: the next day's train the same, on the dates it runs)
                nexts = () if level == "next" else w.nexts.of(d)
                prints = {(w.fp(d, wd, level), nexts) for wd in sorted(d.days)}
                if len(prints) == 1:                       # (a version spanning days that differ: never merged)
                    items.append(Item(frozenset(d.days), prints.pop(), d))
            for g in [some for alike in groups(items, how) for some in _can_be_one(w, alike, how, level == "next")]:
                sig = frozenset(it.days for it in g)
                if any(sig <= s for s in seen):
                    continue
                seen.add(sig)
                out.append(_diagram_merge(w, key, per, g, kind))
    return out


def _one_number(note: str) -> str:
    """A next-day note as it would be with every number the same."""
    from rstools.berthing.stays import _NOTE
    m = _NOTE.match(note)
    return note if m is None else "BI1" + note[m.end(2):]


def _can_be_one(w: Week, g: Sequence[Item], how: str, held: bool) -> List[Sequence[Item]]:
    """A group's versions as those that can be made one, two or more each: on no date that none of them runs, and each
    day's next day still the one it was (`held`: whatever its number)."""
    from rstools.xmledit.model import read_note
    from rstools.xmledit.nexttrain import followed
    from rstools.xmledit.versions import leads_the_same

    def ok(some: Sequence[Item]) -> bool:
        ds: List[Any] = [it.ref for it in some]
        days: Set[int] = set().union(*(it.days for it in some))
        if how != "any" and len(_runs(sorted(days))) > 1:
            return False
        on = 0
        for d in ds:
            on |= w.nexts.runs(d.days, d.start, d.end)
        if on != w.nexts.runs(days, min(d.start or w.x.start for d in ds), max(d.end or w.x.end for d in ds)):
            return False
        said = [[note for text in d.notes if (note := read_note(_one_number(str(text)) if held else str(text)))]
                for d in ds]
        return leads_the_same([followed(d.days, notes) for d, notes in zip(ds, said)])
    if ok(g):
        return [g]
    out: List[List[Item]] = [[]]
    for it in g:
        if out[-1] and not ok([*out[-1], it]):
            out.append([])
        out[-1].append(it)
    return [some for some in out if len(some) > 1]


def _alike(w: Week, per: Tuple[str, str, str], on: Iterable[Tuple[int, Any]]) -> str:
    """ALIKE where the next-day diagrams of these versions (weekday, diagram) all start alike, else ''."""
    match = {w.next_match(per, wd, d) for wd, d in on}
    return ALIKE if len(match) == 1 and None not in match else ""


def _diagram_merge(w: Week, key: str, per: Tuple[str, str, str], g: Sequence[Item], kind: str) -> DiagramMerge:
    vs: List[Any] = [it.ref for it in g]
    days = [it.days for it in g]
    what, attached, numbers = numbers_apart(days, [[units_on(m) for m in d.moves] for d in vs],
                                            [next_notes(d.notes) for d in vs])
    held, split = kind == NEXT, False
    if held:
        split = other_train(w, vs, what)
        if split:
            numbers = ". ".join(filter(None, [
                "Next day: " + _by_days([(d.days, next_words(w, d)) for d in vs]), *_attached_words(numbers)]))
            kind = NEXT_BOTH if what == NEXT else NEXT_TRAIN
        else:
            kind = what or NEXT
        if attached:
            kind = kind.removesuffix(" only") + (", and" if kind == NEXT_BOTH else " and") + \
                " an attached unit's number only"
        kind += "" if split else _alike(w, per, [(wd, d) for d in vs for wd in d.days])
    return DiagramMerge(key, per, days, kind, vs[0].fleet, numbers, _depots(vs), held, split, w.periods.of(vs), vs,
                        frozenset((key, per, d) for d in days))


def other_train(w: Week, vs: Sequence[Any], what: str) -> bool:
    """Whether these versions of a diagram work another train the next day. `what`: how their next-day notes differ
    (numbers_apart); with other numbers, only where both trains are known."""
    trains = {w.nexts.of(d) for d in vs}
    return len({t for t in trains if () not in t} if what == NEXT else trains) > 1


def next_words(w: Week, d) -> str:
    """A diagram's next day in words: 'BI6 5A02 05:00 Hove Yard to Brighton 05:30'."""
    from rstools.xmledit.nexttrain import words
    return " and ".join(f"{key} {words([some], w.x.locations)}"
                        for (key, _rest), some in zip(next_notes(d.notes), w.nexts.of(d)))


def _attached_words(numbers: str) -> List[str]:
    """The attached units' part of numbers_apart's words."""
    at = numbers.find("Attached: ")
    return [numbers[at:]] if at >= 0 else []


def _depots(vs: Sequence[Any]) -> bool:
    """Whether every one of these diagrams goes from depot to depot with no next-day number."""
    return all(d.moves and depot_to_depot(d.moves[0].origin, d.moves[-1].dest, d.notes) for d in vs)


@dataclass
class TrainMerge:
    headcode: str
    period: Tuple[str, str, str]
    days: List[FrozenSet[int]]
    keys: List[str]
    origin: str = ""
    dep: Optional[int] = None
    when: str = ""                      # its timetable period's name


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
            v0: Any = g[0].ref
            per = period(v0.plan, v0.start, v0.end)
            calls = t0.calls if t0 is not None else []
            out.append(TrainMerge(hc, per, [it.days for it in g], keys, calls[0].loc if calls else "",
                                  calls[0].dep if calls else None,
                                  w.periods.of(it.ref for it in g)))
    return out


@dataclass(frozen=True)
class _Turn:
    """A crew turn version's days and dates, for Periods.of."""
    days: FrozenSet[int]
    start: str
    end: str
    plan: str


@dataclass
class TurnMerge:
    turn: str                           # 'SNGX DVR BHD 101'
    days: List[str]                     # each version's days code, in order
    merged: Set[int]
    trains: List[str]                   # those it works, then those it only prepares ('5H10 (prep)')
    trains_merge: bool = False          # a train merge found here touches its trains
    when: str = ""                      # its timetable period's name


def turn_merges(turns: Sequence[dict], how: str = "neighbours", train_heads: Iterable[str] = (),
                periods: Optional[Periods] = None) -> List[TurnMerge]:
    """Versions of a crew turn (the crew turns list kept by Read crew prints..., rstools.crew.reliefs.turn_print)
    the same in everything but their days and dates: weekday versions of one plan, starting and ending in the same
    weeks. `train_heads`: headcodes with a train merge, marked on the turns that work or prepare them."""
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
            trains += [f"{t} (prep)" for t in str(g[0].ref.get("Prepares", "")).split()]  # type: ignore[attr-defined]
            out.append(TurnMerge(f"{prt} {depot} {turn}", [str(it.ref.get("Days")) for it in g],  # type: ignore[attr-defined]
                                 set().union(*(it.days for it in g)), trains,
                                 any(t[:4].upper() in heads for t in trains),
                                 periods.of(_Turn(it.days, _iso(it.ref.get("From")),    # type: ignore[attr-defined]
                                                  _iso(it.ref.get("To")),               # type: ignore[attr-defined]
                                                  str(it.ref.get("Plan", "")))          # type: ignore[attr-defined]
                                            for it in g) if periods is not None else ""))
    return out


def _week_of(text) -> str:
    """The Monday of a crew print's 'dd/mm/yy' date ('' when not given)."""
    from rstools.crew.reliefs import date_of
    d = date_of(text)
    return (d - datetime.timedelta(days=d.weekday())).isoformat() if d else ""


# ------------------------------------------------------------------------------------------ suggested numbering

@dataclass
class Renumber:
    """A diagram version and the number suggested for it."""
    old: str
    new: str
    days: FrozenSet[int]
    first: Optional[datetime.date]
    last: Optional[datetime.date]
    depot: str
    fleet: str
    when: str = ""                      # its timetable period's name

    @property
    def words(self) -> str:
        """'MO 17/05/2027 to 12/07/2027'."""
        from rstools.rsid import days_words
        return " to ".join([f"{days_words(self.days)} {self.first:%d/%m/%Y}" if self.first else days_words(self.days),
                            *([f"{self.last:%d/%m/%Y}"] if self.last else [])])


@dataclass
class Suggested:
    """A numbering, and the diagram merges once it is made."""
    changes: List[Renumber] = field(default_factory=list)
    allowed: List[DiagramMerge] = field(default_factory=list)       # those that cannot be made without it
    after: List[DiagramMerge] = field(default_factory=list)         # every one there is then, `allowed` among them
    before: int = 0                     # how many diagram versions there are, and would be with every date joined
    fewest: int = 0
    why_not: str = ""                   # why no numbering could be worked out


def suggest_numbers(w: Week, how: str = "neighbours", now: Sequence[DiagramMerge] = (), vpt: str = "",
                    tick: Callable[[int, int], None] = lambda n, of: None) -> Suggested:
    """The numbering that Renumber and merge in the Timetable editor gives (rstools.xmledit.fewest, 5.0.92), so the
    two agree: the fewest diagrams it finds, then the fewest renumbered. `now`: the merges there are without it;
    `vpt`: the same plan's VPT, across whose train splits nothing is joined."""
    from rstools.berthing import engine
    from rstools.vptedit.doc import EditError
    from rstools.vptedit.model import Timetable
    from rstools.xmledit import fewest
    from rstools.xmledit.model import Diagrams, replaced
    from rstools.xmledit.versions import renumber
    try:
        doc = Diagrams(w.x.path)
        trains = Timetable(vpt) if vpt else None
    except EditError as exc:
        return Suggested(after=[m for m in now if not m.split], why_not=str(exc))
    rows = [d for d in doc.rows if not w.operators or engine.key_operator(d.key) in w.operators]
    was: Dict[int, Version] = {d.n: (d.key, _period_of(d.unit), d.days) for d in rows}
    plan = fewest.work_out(doc, rows, trains, tick, how == "any")
    changes = [Renumber(d.key, new, d.days, *d.dates, d.raw.depot, d.raw.fleet, w.periods.of([d.unit]))
               for d, new in plan.changes]
    renumber(doc, plan.changes)
    then = {id(d.unit): was[d.n] for d in doc.rows if d.n in was}
    again = Week(replaced(doc.xml, doc.rows), w.operators, w.periods)
    again.trains_as = w.trains_as
    after = [m for m in diagram_merges(again, how) if not m.split]
    for m in after:
        m.was = frozenset(then[id(d)] for d in m.versions)
    # versions of other weeks as well, which the numbering lets be one
    wide = [_joined_dates(w, m, plan.number(m), [doc.row(d.n).unit for d in m.rows],
                          frozenset(was[d.n] for d in m.rows))
            for m in plan.merges if m.kind == RENUMBERED and len({was[d.n][1] for d in m.rows}) > 1]
    after = [m for m in after if m.held or not any(m.was <= one.was for one in wide)]
    allowed = [m for m in after if not any(m.was <= one.was for one in now if m.held or not one.held)]
    for m in allowed:
        m.kind = after_renumbering(m.kind)
    return Suggested(changes, allowed + wide, after + wide, plan.before, plan.after)


def _period_of(d) -> Tuple[str, str, str]:
    return period(d.plan, d.start, d.end)


def _joined_dates(w: Week, m, number: str, vs: Sequence[Any], was: FrozenSet[Version]) -> DiagramMerge:
    """A merge of versions that run in different weeks (an xmledit.versions.Merge of `vs`, renumbered)."""
    pers = [_period_of(d) for d in vs]
    return DiagramMerge(number, (pers[0][0], min(p[1] for p in pers), max(p[2] for p in pers)),
                        [frozenset(d.days) for d in vs], RENUMBERED, vs[0].fleet, "", _depots(vs), False,
                        False, w.periods.of(vs), list(vs), was, ", ".join(d.dates_words() for d in m.rows))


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
                tuple((m.train, tfp.get(m.key), m.origin, m.dest, m.dep, m.arr, units_on(m)) for m in d.moves),
                tuple(d.stops), tuple(d.stop_secs), tuple(_notes(d.notes)), d.static_loc)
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
    for (kind, name, n_gone, n_new), days in sorted(found.items(), key=lambda kv: (kv[1][0], kv[0])):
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


@dataclass
class Found:
    diagrams: List[DiagramMerge] = field(default_factory=list)
    trains: List[TrainMerge] = field(default_factory=list)
    turns: List[TurnMerge] = field(default_factory=list)
    renumber: List[Renumber] = field(default_factory=list)
    after_renumber: List[DiagramMerge] = field(default_factory=list)       # those the renumbering allows
    steps: List[DiagramMerge] = field(default_factory=list)                # every one there is once it is made
    before: int = 0                                        # diagram versions now, and once all is merged (Suggested)
    fewest: int = 0
    why_not: str = ""                                      # why there is no suggested numbering
    crew_read: bool = False
    weekend_mixed: int = 0
    near: List["Nearly"] = field(default_factory=list)
    periods: str = ""                                      # the timetable periods in words (Periods.text)
    split: int = 0                                         # versions kept apart by the next day's train


@dataclass
class Nearly:
    """Weekday versions that would merge but for one thing: pairs (daymerge.Near), and the diagrams kept apart by the
    next-day number or train."""
    kind: str                           # 'Train' or 'Diagram'
    name: str
    plan: str                           # the plan and dates
    days: List[FrozenSet[int]]
    what: str                           # 'Platforms only', 'Next-day number only'...
    numbers: str = ""
    depot: bool = False
    when: str = ""


def _nearly(w: Week, n) -> Nearly:
    """A daymerge.Near pair in the report's words."""
    a, b = n.a, n.b
    what = {"units coupled": "attached units"}.get(n.differs[0], n.differs[0])
    said = f"{what[:1].upper()}{what[1:]} only"
    numbers = ""
    if n.kind == "Diagram" and n.differs[0] in ("notes", "units coupled"):
        next_what, _attached, numbers = numbers_apart(
            [a.days, b.days], [v.parts["units coupled"] for v in (a, b)], [next_notes(v.notes) for v in (a, b)])
        others = [[x for x in _notes(v.notes) if not next_notes([x])] for v in (a, b)]
        if next_what and others[0] == others[1]:
            said = next_what
    return Nearly(n.kind, a.name, _dates(period(a.plan, a.start, a.end)), [a.days, b.days], said, numbers,
                  n.kind == "Diagram" and all(v.moves and depot_to_depot(v.origin, v.dest, v.notes) for v in (a, b)),
                  w.periods.of([a, b]))


def _iso(text) -> str:
    """A crew print's 'dd/mm/yy' date as 'yyyy-mm-dd' ('' when not given)."""
    from rstools.crew.reliefs import date_of
    d = date_of(text)
    return d.isoformat() if d else ""


def in_period(turn: dict, start: str, end: str) -> bool:
    """Whether a crew turn version's dates overlap the XML's (a turn or XML without dates: yes)."""
    first, last = _iso(turn.get("From")), _iso(turn.get("To"))
    return not ((last and start and last < start) or (first and end and first > end))


def find(x, how: str = "neighbours", operators: Sequence[str] = (), turns: Optional[Sequence[dict]] = None,
         vpt: str = "", tick: Callable[[int, int], None] = lambda n, of: None) -> Found:
    """Every merge in the XML (its trains from `vpt`, the same plan's VPT, when given); crew turns only those whose
    dates overlap the XML's. `tick`: told how far the search for a numbering is. Raises MergeError (a VPT that cannot
    be read)."""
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
    if vpt:                                                 # (a train the VPT splits keeps its diagrams apart)
        w.trains_as = {key: t.keys[0] for t in trains for key in t.keys}
    diagrams = diagram_merges(w, how)
    numbers = suggest_numbers(w, how, diagrams, vpt, tick)
    allowed = numbers.allowed
    together: Dict[tuple, Set[int]] = defaultdict(set)          # {a version: the merges it is in}
    for i, t in enumerate(trains):
        for d in t.days:
            together["Train", t.headcode, t.period, d].add(i)
    for i, m in enumerate(diagrams + allowed):
        for v in m.was:
            together[("Diagram", *v)].add(i)

    def apart(n) -> bool:
        """A pair of the same dates that no merge above puts together (5.0.88: a version before leaf fall and one in
        it were once paired, which can never be one)."""
        pers = [period(v.plan, v.start, v.end) for v in (n.a, n.b)]
        a, b = (together.get((n.kind, v.name, per, v.days), set()) for v, per in zip((n.a, n.b), pers))
        return pers[0] == pers[1] and not a & b
    near = [n for n in near if apart(n)]
    nearly = [_nearly(w, n) for n in near]
    nearly += [Nearly("Diagram", m.key, _dates(m.period), m.days, m.kind, m.numbers, m.depot, m.when)
               for m in diagrams + allowed if m.held]
    nearly.sort(key=lambda n: (n.kind != "Diagram", n.name, [sorted(d) for d in n.days], n.what))
    return Found([m for m in diagrams if m.possible], trains,
                 turn_merges(turns, how, [t.headcode for t in trains], w.periods),
                 numbers.changes, allowed, numbers.after, numbers.before, numbers.fewest, numbers.why_not, read,
                 w.weekend_mixed, nearly, w.periods.text(), sum(m.split for m in diagrams))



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
    from rstools.rsid import days_words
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
    got = find(x, how, operators, _crew_turns() if turns is None else turns, vpt,
               lambda n, of: progress(0.35 + 0.35 * n / max(of, 1),
                                      f"Looking for the fewest diagrams: {100 * n // max(of, 1)}%..."))
    name_of = {k: v for k, v in x.locations.items()}
    wb = new_workbook()
    ready = [m for m in got.steps if not m.held]
    held = [m for m in got.steps if m.held]
    about = [["Made from", os.path.basename(xml) + (f" and {os.path.basename(vpt)}" if vpt else "")],
             ["Made", made.text()],
             ["Day groups", dict(GROUPINGS)[how]],
             ["Operators", ", ".join(operators) + " only" if operators else "Every operator"],
             ["Timetable periods", got.periods],
             ["Diagram merges that can be made now", str(len(ready))],
             ["Of these, depot to depot", f"{sum(1 for m in ready if m.depot)} (no next-day number needed, so the "
                                          "quickest to merge)"],
             ["Diagram merges held by the next-day number", str(len(held))],
             ["Kept apart by the next-day train", f"{got.split} (alike, but the next day's train differs, so they need "
                                                  "a diagram each whatever the numbers)"],
             ["Train merges", str(len(got.trains))],
             ["Crew turn merges", str(len(got.turns)) if got.crew_read else
              "No crew prints read (Settings > Crew rules > Read crew prints...)"],
             ["Diagrams renumbered (suggested)", got.why_not or str(len(got.renumber))],
             ["Merges the renumbering allows", str(len(got.after_renumber))],
             ["Nearly the same", str(len(got.near))]]
    if got.before and how == "neighbours":
        about.insert(-1, ["Renumber and merge in the Timetable editor", f"Leaves {got.fewest:,} of "
                          f"{plural(got.before, 'diagram version')}, with the numbers suggested here. It also joins "
                          "identical versions of different dates"])
    if got.weekend_mixed:
        about.append(["Left out", f"{plural(got.weekend_mixed, 'diagram version')} running on weekdays and at the "
                                  "weekend together"])
    add_sheet(wb, "Summary", ["Item", "Detail"], about, [42, 90], heading="Unit diagram and train merges",
              note="Weekday versions (MO, TO, WO, ThO, FO) that could be one version. Saturday and Sunday are never "
                   "merged into weekdays; LTP is compared with LTP and STP with STP, within the same dates.")

    def yes(on: bool) -> str:
        return "Yes" if on else ""
    add_sheet(wb, "Diagram merges", ["Diagram", "Unit type", "Timetable period", "Plan and dates", "Versions now",
                                     "Could be", "Depot to depot", "How alike", "Numbers that differ"],
              [[m.key, m.fleet, m.when, _dates(m.period), m.now,
                days_code(m.merged), yes(m.depot), m.kind, m.numbers] for m in got.diagrams + got.after_renumber],
              [10, 10, 20, 36, 26, 12, 11, 46, 60], heading="Diagrams that could be one version",
              note="Depot to depot: the diagram starts and ends at a depot and has no next-day number, so it is the "
                   "quickest to merge. How alike – Identical: every train, time, stop, activity, formation and note, "
                   "with the same next-day number. Once its trains are merged: make the Train merges first. Attached "
                   "unit's number only: nothing else differs. Next-day number (or time) only: nothing else differs, "
                   "but the versions cannot be merged until it is the same, so they are on Nearly the same too. The "
                   "next-day diagrams start alike: with the same train, unit type, formation and platform. Next-day "
                   "number and train: the next day's train differs as well, so these need a diagram each whatever the "
                   "numbers, and are not in the Steps. After renumbering: with the Suggested numbering.")
    add_sheet(wb, "Train merges", ["Train", "Timetable period", "Plan and dates", "From", "Departs", "Versions now",
                                   "Could be"],
              [[t.headcode, t.when, _dates(t.period), name_of.get(t.origin, t.origin), _hhmm(t.dep),
                ", ".join(days_code(d) for d in t.days), days_code(set().union(*t.days))] for t in got.trains],
              [10, 20, 36, 30, 9, 30, 12], heading="Trains that could be one version",
              note="Versions of a headcode that differ in nothing but their days, dates and Attune's train key: "
                   "every call's place, working and public times, stop type and platform.")
    add_sheet(wb, "Nearly the same", ["Kind", "Name", "Timetable period", "Plan and dates", "Versions now",
                                      "Would be", "Depot to depot", "What differs", "Numbers that differ"],
              [[n.kind, n.name, n.when, n.plan, ", ".join(days_code(d) for d in n.days),
                days_code(set().union(*n.days)), yes(n.depot), n.what, n.numbers] for n in got.near],
              [10, 10, 20, 36, 26, 12, 11, 46, 60], heading="Weekday versions that differ in one thing",
              note="Versions of a train or diagram on separate weekdays that would merge but for what is listed. A "
                   "next-day number that differs stops a merge until it is the same, so the Diagram merges held by "
                   "one are here too (some have an attached unit's number to change as well). Next-day train: the "
                   "unit works another train the next day, even where the next-day number is the same, so the versions "
                   "have to stay apart. "
                   + ("Trains are compared in full from the VPT: lines, allowances, timing load and the rest." if vpt
                      else "With the plan's VPT, trains are compared in full."))
    add_sheet(wb, "Crew turn merges", ["Turn", "Timetable period", "Versions now", "Could be", "Trains worked",
                                       "A train merge too"],
              [[t.turn, t.when, ", ".join(t.days), days_code(t.merged), ", ".join(t.trains[:10])
                + (f" and {len(t.trains) - 10} more" if len(t.trains) > 10 else ""), "Yes" if t.trains_merge else ""]
               for t in got.turns], [26, 20, 30, 12, 70, 14], heading="Crew turns that could be one version",
              note="Versions of a turn in the crew prints read under Settings > Crew rules that are the same in "
                   "everything but their days and dates: every line of work, time, break, unit type, relief and "
                   "note. A train merge too: a train it works has a train merge. Prep: the turn only prepares it."
                   + ("" if got.crew_read else " No crew prints have been read."))
    add_sheet(wb, "Suggested numbering", ["Days", "From", "To", "Timetable period", "Depot", "Unit type", "Number now",
                                          "Suggested number"],
              [[days_words(r.days), r.first, r.last, r.when, r.depot, r.fleet, r.old, r.new] for r in got.renumber],
              [12, 12, 12, 20, 8, 10, 14, 18], formats={2: "dd/mm/yyyy", 3: "dd/mm/yyyy"},
              heading="A renumbering that allows more merges",
              note=(f"No numbering was worked out. {got.why_not}" if got.why_not else
                    "The numbers that leave the fewest diagrams once they are merged, then the fewest renumbered"
                    + (": the same as Renumber and merge in the Timetable editor gives for the same files, which makes "
                       "the changes in a copy of the XML. " if how == "neighbours" else
                       ". Renumber and merge in the Timetable editor joins neighbouring days only, so its numbers can "
                       "differ from these. ")
                    + "Within each depot and unit type, using numbers already there. A number with an STP version "
                    "stays as it is. Coupled units' and next-day numbers change with it, and each diagram still works "
                    "the same next day. No days are joined where the next day's train differs. Some weekend versions "
                    "change too, where that leaves fewer changes in all."
                    + (" No days are joined across a train split in the VPT." if vpt else "")))
    steps: List[Tuple[str, str, str]] = []
    for t in got.trains:
        steps.append(("Merge trains", t.when, f"{t.headcode} ({_dates(t.period)}): "
                      f"{', '.join(days_code(d) for d in t.days)} into one {days_code(set().union(*t.days))} version"))
    for r in got.renumber:
        steps.append(("Renumber diagrams", r.when, f"{r.words}: {r.old} to {r.new}"))
    for m in sorted(ready, key=lambda m: not m.depot) + held:
        steps.append(("Merge diagrams, depot to depot" if m.depot else
                      "Merge diagrams, next-day number first" if m.held else "Merge diagrams", m.when,
                      f"{m.key} ({_dates(m.period)}): {m.now} into one "
                      f"{days_code(m.merged)} version ({m.kind[:1].lower()}{m.kind[1:]})"))
    for tm in got.turns:
        steps.append(("Merge crew turns", tm.when, f"{tm.turn}: {', '.join(tm.days)} into one "
                      f"{days_code(tm.merged)} version"))
    add_sheet(wb, "Steps", ["Step", "What", "Timetable period", "Detail"],
              [[i, *step] for i, step in enumerate(steps, 1)], [8, 36, 20, 110], heading="Steps for Attune",
              note="In the order to do them: merging the trains first lets diagrams merge that use them, and the "
                   "renumbering lets more diagrams merge. Then the depot to depot diagrams, the quickest, the other "
                   "diagrams, and those whose next-day number has to be made the same first.")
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
    found = nonzero([(len(ready), words("diagram merge")), (len(got.trains), words("train merge")),
                     (len(got.turns), words("crew turn merge"))])
    summary = f"{found} found." if found else "No merges found."
    if held:
        summary += (f" {len(held):,} more diagram {agree(len(held), 'merge needs its', 'merges need their')} next-day "
                    "number made the same first.")
    if y is not None:
        summary += (" After the merges: every train and diagram runs the same on every date." if not differ else
                    f" After the merges: {plural(differ, 'difference')} listed.")
    return path, summary
