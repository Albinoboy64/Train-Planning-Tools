"""Summarise the changes between two timetables: what changed, grouped by what the changes share, written as a
Word document a planner can send round (Timing Tools' *Summarise the changes between two timetables*,
`change-summary` on the command line, stage 4 of the plan to 5.0).

Each timetable is one or more Attune XMLs (an LTP XML and its STP XMLs). Each is read as the date splits report
reads it (rstools.berthing.splitcheck.survey) and its main part compared with the other's main part, weekday by
weekday, train by train, through the one train comparison the app has (rstools.trainchange). The changes are then
grouped rather than listed:

- the same retime from the same place across a service group (headcode group: 1A, 2H...);
- a section's running time changed for several trains;
- stops added or dropped at a place;
- a station's platforms reshuffled;
- trains added or removed in a time band on the same days;
- trains renumbered, rerouted, turned short or running further;
- formations lengthened or shortened, and unit types changed, across a service group.

A one-train retime, section or platform change stays out of the groups (it is listed under *Smaller changes*)
unless its unit's next working changes with it. Each group is followed through to the unit diagrams (the diagrams
that work its trains, those whose trains change, and units whose next working changes), and given its evidence:
the TPRs' and Section 4's changes at its places when both issues are given, real running in the old timetable from
Live's kept records, and loadings from GTR's loading files, or a plain statement that none was found. Each group
has a *Reason* line: the planner fills it in, and the app reads the reasons back from a finished summary
(read_reasons) to suggest them when the same change turns up again (kept in the data folder's
change_reasons.json, never shipped)."""
from __future__ import annotations

import datetime as _dt
import hashlib
import json
import os
import re
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any, Callable, Dict, Iterable, List, Optional, Sequence, Set, Tuple

from rstools.plainerror import because
from rstools import trainchange as TC
from rstools.naming import agree, natural_key, plural
from rstools.clock import clock as _hhmm
from rstools.days import weekdays_text

if TYPE_CHECKING:
    from rstools.changehistory import Reversal

Log = Callable[[str], None]
Progress = Callable[[float, str], None]
Name = Callable[[str], str]

# the kinds of group, in the order a group of the same size is listed
RETIME, SECTION, STOPS_ADDED, STOPS_DROPPED, PLATFORMS = "retime", "section", "stops+", "stops-", "platforms"
ADDED, REMOVED, RENUMBERED, ROUTE = "added", "removed", "renumbered", "route"
FORMATION, UNIT_TYPE = "formation", "unit type"
KIND_ORDER = (ADDED, REMOVED, RETIME, SECTION, STOPS_ADDED, STOPS_DROPPED, ROUTE, FORMATION, UNIT_TYPE, PLATFORMS,
              RENUMBERED)
# a pathing tweak with this many trains or fewer is a smaller change, unless it leads to more (a unit's turnround
# squeezed); two trains with a section's running time changed are as often chance as a pattern
SMALL_MOST = {RETIME: 1, PLATFORMS: 1, SECTION: 2}
SPREAD = "at different times"                     # trains added or removed one at a time, put together
BANDS = ((0, 7 * 3600, "early morning"), (7 * 3600, 10 * 3600, "morning peak"), (10 * 3600, 16 * 3600, "off-peak"),
         (16 * 3600, 19 * 3600, "evening peak"), (19 * 3600, 30 * 3600, "late evening"))
REASONS_FILE = "change_reasons.json"
REASON_LABEL = "Reason:"
REF_PREFIX = "tptcs_"                              # the Word bookmark each group's heading carries (its ref)
NO_EVIDENCE = "No evidence was found in the files given."
REAL_RUNNING_DAYS = 56                             # how far back Live's records are read (the old timetable's days)


class SummaryError(Exception):
    """A change summary that cannot be made, in plain words."""


# what a summary shows (5.0.8, the owner's ask): every change, or passenger trains only, the major changes only,
# chosen service groups only; in full (a section a group) or simple (a line a service group); largest first or by
# service group
MAJOR_SECS = 3 * 60                  # a retime or section change under this, on every train, is not a major change
MINOR_KINDS = (PLATFORMS, RENUMBERED)  # never a major change on their own
FULL, SIMPLE = "full", "simple"
BY_SIZE, BY_GROUP = "size", "group"


@dataclass(frozen=True)
class View:
    passenger_only: bool = False
    major_only: bool = False
    service_groups: Tuple[str, ...] = ()     # headcode starts ('1A', '2'); none: every service group
    layout: str = FULL
    order: str = BY_SIZE

    def keeps(self, it: "Item") -> bool:
        """The train is one this view shows: a passenger train (either side) and in a chosen service group."""
        from rstools.timetable.base import passenger
        heads = [r.headcode for r in (it.change.was, it.change.run) if r is not None] or [it.headcode]
        if self.passenger_only and not any(passenger(h) for h in heads):
            return False
        return not self.service_groups or any(h.upper().startswith(self.service_groups) for h in heads)

    @property
    def narrows(self) -> bool:
        """Some changes are left out (the layout and order leave every change in)."""
        return self.passenger_only or self.major_only or bool(self.service_groups)

    def words(self) -> str:
        """The About line saying what is left out ('' when nothing is)."""
        parts = (["passenger trains only"] if self.passenger_only else []) + (
            ["major changes only (no platform changes, renumbering or smaller changes, and no retimes or running "
             f"time changes under {MAJOR_SECS // 60} minutes)"] if self.major_only else []) + (
            [f"service groups {', '.join(self.service_groups)} only"] if self.service_groups else [])
        return ("Shown: " + "; ".join(parts) + ".") if parts else ""


def view_groups(text: str) -> Tuple[str, ...]:
    """Service groups typed with commas or spaces between them ('1A, 2H'), upper case, each once."""
    return tuple(dict.fromkeys(t.strip().upper() for t in re.split(r"[,;\s]+", text or "") if t.strip()))


@dataclass
class Item:
    """One train's change, on the weekdays it changes the same way."""
    change: TC.Change
    days: Tuple[int, ...]

    @property
    def headcode(self) -> str:
        return self.change.headcode

    @property
    def group(self) -> str:
        """Its service group: the first two characters of the headcode (1A, 2H)."""
        return self.headcode[:2].upper()


@dataclass
class Group:
    """Changes that share something: its kind, what they share (key), its heading and paragraph, and what it
    leads to and rests on."""
    kind: str
    key: Tuple
    heading: str
    text: str
    items: List[Item]
    knock_on: List[str] = field(default_factory=list)
    evidence: List[str] = field(default_factory=list)
    reason: str = ""                     # suggested from an earlier summary (read_reasons)
    leads_on: bool = False               # a unit's next working changes with it
    tight: bool = False                  # a unit's turnround after one of its trains is squeezed (knock_on)
    folded: List[Tuple[str, str, int, int]] = field(default_factory=list)   # sections that explain a retime

    @property
    def ref(self) -> str:
        """A stable reference for the change (its kind and what it shares, never its counts), the same when the same
        change turns up in another pair of timetables."""
        return REF_PREFIX + hashlib.sha1(repr((self.kind, self.key)).encode(), usedforsecurity=False).hexdigest()[:12]

    @property
    def weight(self) -> int:
        """Its size: train-days (each train once on each weekday)."""
        return sum(len(i.days) for i in self.items)


@dataclass
class Summary:
    """What a change summary found."""
    old: List[str]
    new: List[str]
    about: List[str]                     # what was compared, the counts and the date splits
    groups: List[Group]
    smaller: List[Item]                  # one-train retimes, section and platform changes
    figures: List[list]                  # [day, what, before, after]
    names: Name
    crew: object = None                  # rstools.berthing.splitcrew.Crew (None: no crew prints read)
    notes: List[str] = field(default_factory=list)
    undoes: List["Reversal"] = field(default_factory=list)   # earlier summaries' changes this one undoes
    view: View = field(default_factory=View)
    services: Dict[str, str] = field(default_factory=dict)  # service group -> its description (the simple view)
    fleet: object = None                 # rstools.statspack.fleet.FleetTable (seats in the simple view)


# ----------------------------------------------------------------------------------------------- reading
@dataclass
class _Side:
    xmls: list
    main: Any                            # its main part (rstools.datesplit.Span)
    parts: list
    allow: Optional["Allowances"] = None     # its VPT's allowances, leg by leg (None: no VPT given)


def side(paths: Sequence[str], operators: Sequence[str], log: Log, vpts: Sequence[str] = ()) -> _Side:
    from rstools.berthing import engine, splitcheck
    try:
        got = splitcheck.survey(list(paths), log=log, operators=operators)
    except engine.BerthingError as exc:
        raise SummaryError(str(exc)) from None
    if got.main is None:
        raise SummaryError(f"{os.path.basename(paths[0])} has no unit diagrams to compare.")
    return _Side(got.xmls, got.main, got.spans, Allowances(vpts) if vpts else None)


def split_paths(paths: Sequence[str]) -> Tuple[List[str], List[str]]:
    """A timetable's files: (its Attune XMLs, its VPTs)."""
    return ([p for p in paths if not p.lower().endswith(".vpt")], [p for p in paths if p.lower().endswith(".vpt")])


# the allowances a VPT gives each leg (fields 23 to 26, seconds), with their names
ALLOWANCES = (("eng", "engineering allowance"), ("pth", "pathing allowance"), ("prf", "performance allowance"),
              ("adj", "adjustment allowance"))


class Allowances:
    """A timetable's allowances from its VPTs (the Attune XML has none): each train's, leg by leg, found by its
    headcode, origin and departure on a weekday."""

    def __init__(self, paths: Sequence[str]):
        from rstools.timetable import vpt
        from rstools.timetable.prints import PrintError
        self.trains: Dict[Tuple[str, str, int], List[Tuple[str, frozenset, Dict[Tuple[str, str], Tuple[int, ...]]]]] \
            = defaultdict(list)
        for path in paths:
            try:
                _top, heads, legs = vpt._records(path)
                for h in heads:
                    rows = [r for r in sorted(legs.get(h[6], []), key=lambda r: vpt._num(r[2], "leg order"))
                            if r[3].strip() != r[4].strip()]
                    if not rows:
                        continue
                    got: Dict[Tuple[str, str], Tuple[int, ...]] = {}
                    for r in rows:
                        got.setdefault((r[3].strip().upper(), r[4].strip().upper()),
                                       tuple(vpt._num(x or "0", "allowance") for x in r[22:26]))
                    key = (h[1].strip().upper(), rows[0][3].strip().upper(), vpt._num(rows[0][11], "time"))
                    entry = (h[3].strip() or "L", vpt.days_from_bits(vpt._num(h[13], "days field")), got)
                    self.trains[key].append(entry)
                    if key[0][:4] != key[0]:              # (by headcode alone too, when the ID says more)
                        self.trains[(key[0][:4],) + key[1:]].append(entry)
            except PrintError as exc:
                raise SummaryError(str(exc)) from None
        for found in self.trains.values():
            found.sort(key=lambda f: f[0] != "L")          # (the LTP version first: the main parts are compared)

    def of(self, run: TC.Run, weekday: int) -> Optional[Dict[Tuple[str, str], Tuple[int, ...]]]:
        """A train's allowances by leg (from, to), on a weekday; None when the VPT has no such train. A train a
        unit diagram works after midnight runs on the next day."""
        key = (run.headcode.upper(), run.origin.upper(), run.dep or 0)
        found = self.trains.get(key) or self.trains.get((key[0][:4],) + key[1:], [])
        for day in (weekday, (weekday + 1) % 7):
            for _plan, days, got in found:
                if day in days:
                    return got
        return None


# ----------------------------------------------------------------------------------------------- comparing
def _mins(secs: int) -> str:
    """'2 min', '0.5 min', '1 min 30 s' never: Attune times go in half minutes."""
    m = round(abs(secs) / 30) / 2
    return f"{m:g} min"


def items_of(before_of: Callable[[int], List[TC.Run]], after_of: Callable[[int], List[TC.Run]],
             days: Iterable[int]) -> List[Item]:
    """Every train that changes, on the weekdays it changes the same way (TC.changes, weekday by weekday)."""
    key = lambda c: (c.headcode, c.run.origin, c.run.dest, _hhmm(c.run.dep), c.kinds)
    return [Item(c, wds) for _k, c, wds in TC.grouped(before_of, after_of, days, key)]


def _time(c: TC.Stop, leaving: bool) -> Optional[int]:
    return (c.dep if c.dep is not None else c.arr) if leaving else (c.arr if c.arr is not None else c.dep)


def shift_start(a: TC.Run, b: TC.Run) -> Optional[Tuple[str, int]]:
    """Where a retime starts (the first place both call at whose time moved) and by how much (seconds)."""
    fa, fb = TC.first_calls(a), TC.first_calls(b)
    for loc, cb in fb.items():
        ca = fa.get(loc)
        if ca is None:
            continue
        for ta, tb in ((ca.dep, cb.dep), (ca.arr, cb.arr)):
            if ta is not None and tb is not None:
                if ta != tb:
                    return loc, tb - ta
                break
    return None


def sections(a: TC.Run, b: TC.Run) -> List[Tuple[str, str, int]]:
    """Each section (two places called at or passed in turn in both runs) whose running time changed: (from, to,
    change in seconds)."""
    locs_a, locs_b = [c.loc for c in a.calls], [c.loc for c in b.calls]
    fa, fb = TC.first_calls(a), TC.first_calls(b)
    added, dropped = TC.stop_changes(a, b)
    moved = set(added) | set(dropped)                 # (a stop added or dropped changes the times either side)
    out = []
    for x, y in zip(locs_b, locs_b[1:]):
        if x not in fa or y not in fa or x == y or x in moved or y in moved:
            continue
        ia = locs_a.index(x)
        if ia + 1 >= len(locs_a) or locs_a[ia + 1] != y:
            continue
        ta0, ta1, tb0, tb1 = _time(fa[x], True), _time(fa[y], False), _time(fb[x], True), _time(fb[y], False)
        if ta0 is None or ta1 is None or tb0 is None or tb1 is None:
            continue
        change = (tb1 - tb0) - (ta1 - ta0)
        if change:
            out.append((x, y, change))
    return out


def band(secs: Optional[int]) -> str:
    if secs is None:
        return "at times not given"
    s = secs if 0 <= secs < BANDS[-1][1] else secs % 86400     # (past midnight stays late evening, to 06:00)
    for lo, hi, name in BANDS:
        if lo <= s < hi:
            return name
    return BANDS[-1][2]


def _kinds(item: Item) -> Set[str]:
    return {k for k, _d in item.change.kinds}


def section_secs(it: Item, x: str, y: str) -> int:
    """How much longer (seconds; less than 0: shorter) a train's run from x to y now is (0: not changed)."""
    if it.change.was is None:
        return 0
    return next((secs for a, b, secs in sections(it.change.was, it.change.run) if (a, b) == (x, y)), 0)


def retime_secs(it: Item) -> int:
    """How much later (seconds; less than 0: earlier) a train now runs from where its retime starts."""
    start = shift_start(it.change.was, it.change.run) if it.change.was is not None else None
    return start[1] if start else 0


# ----------------------------------------------------------------------------------------------- where time comes from
START, DWELL, SRT, RUNNING = "start", "dwell", "srt", "running"
CAUSE_NAMES = {START: "start time", SRT: "sectional running time", RUNNING: "running time",
               **{k: text for k, text in ALLOWANCES}}
Cause = Tuple[str, str, int]            # (kind, place for a dwell or '', seconds: more than 0 longer or later)


def _signed(secs: int) -> str:
    """'+2 min', '-0.5 min' (Attune times go in half minutes)."""
    return ("+" if secs > 0 else "-") + _mins(secs)


def section_cause(it: Item, x: str, y: str, old: Optional[Allowances], new: Optional[Allowances]) -> List[Cause]:
    """Where a section's change in running time comes from: each allowance's change and the sectional running time
    (the rest), from the two timetables' VPTs; the running time alone when a VPT lacks the train."""
    total = section_secs(it, x, y)
    wd = it.days[0] if it.days else 0
    a = old.of(it.change.was, wd) if old is not None and it.change.was is not None else None
    b = new.of(it.change.run, wd) if new is not None else None
    leg = (x.upper(), y.upper())
    if a is None or b is None or leg not in a or leg not in b:
        return [(RUNNING, "", total)] if total else []
    out = [(kind, "", b[leg][n] - a[leg][n]) for n, (kind, _t) in enumerate(ALLOWANCES)]
    out.append((SRT, "", total - sum(c[2] for c in out)))
    return [c for c in out if c[2]]


def retime_cause(it: Item, old: Optional[Allowances], new: Optional[Allowances]) -> List[Cause]:
    """Where a retime comes from: a later or earlier start, a dwell changed where it starts, or the running time
    into that place (split as section_cause)."""
    a, b = it.change.was, it.change.run
    start = shift_start(a, b) if a is not None else None
    if a is None or start is None:
        return []
    loc, secs = start
    if loc in (a.origin, b.origin):      # (either run starts there: no arrival to split into running and dwell)
        return [(START, "", secs)]
    ca, cb = TC.first_calls(a)[loc], TC.first_calls(b)[loc]
    into = cb.arr - ca.arr if ca.arr is not None and cb.arr is not None else 0
    out: List[Cause] = []
    if into:
        x = next((x for x, y, _c in sections(a, b) if y == loc), None)
        out += section_cause(it, x, loc, old, new) if x is not None else [(RUNNING, "", into)]
    if secs != into:
        out.append((DWELL, loc, secs - into))
    return out


def cause_line(causes: Sequence[Sequence[Cause]], name: Name) -> str:
    """'Where the time comes from: pathing allowance +2 min.' (with how many trains, where they differ)."""
    def said(cs: Sequence[Cause]) -> str:
        return ", ".join((f"dwell at {name(loc)}" if kind == DWELL else CAUSE_NAMES[kind]) + f" {_signed(secs)}"
                         for kind, loc, secs in cs)
    got = Counter(tuple(cs) for cs in causes if cs)
    if not got:
        return ""
    if len(got) == 1:
        return f"Where the time comes from: {said(next(iter(got)))}."
    return ("Where the time comes from: " + "; ".join(f"{said(cs)} ({_trains(n)})" for cs, n in got.most_common(3))
            + (f"; and {plural(len(got) - 3, 'other mix', 'other mixes')}" if len(got) > 3 else "") + ".")


# ----------------------------------------------------------------------------------------------- formations
def formation_of(run: TC.Run) -> Tuple[str, ...]:
    """Each unit's type, front first ('377/4', '387/1'), as best the diagrams tell; a diagram with no unit type
    given adds none."""
    if any(run.formation):
        return tuple(f for f in run.formation if f)
    fleets = tuple(f for f in run.fleets if f)
    return fleets * run.units if len(fleets) == 1 else fleets


def _cars_seats(formation: Sequence[str], fleet) -> Tuple[Optional[int], Optional[int]]:
    """(cars, seats) of a formation from the fleet table (seats: first and standard class); None where a unit type
    is not in it."""
    from rstools.statspack.fleet import diagrammed_as
    if not formation:
        return None, None
    cars, seats = 0, 0
    seats_known = True
    for f in formation:
        info = fleet.get(diagrammed_as(f)) if fleet is not None else None
        if info is None or info.cars is None:
            return None, None
        cars += info.cars
        if info.first is None and info.standard is None:
            seats_known = False
        seats += (info.first or 0) + (info.standard or 0)
    return cars, (seats if seats_known else None)


def formation_text(formation: Sequence[str], fleet) -> str:
    """'377/4 + 387/1 (8 cars, 425 seats)'."""
    cars, seats = _cars_seats(formation, fleet)
    inside = ", ".join(x for x in (plural(cars, "car") if cars else "",
                                   plural(seats, "seat") if seats is not None else "") if x)
    return " + ".join(formation or ("none given",)) + (f" ({inside})" if inside else "")


def seat_change(was: Sequence[str], now: Sequence[str], fleet) -> Optional[int]:
    a, b = _cars_seats(was, fleet)[1], _cars_seats(now, fleet)[1]
    return None if a is None or b is None else b - a


def train_formation(was: TC.Run, now: TC.Run, fleet) -> str:
    """One train's formation change: 'now 377/4 + 377/4 (8 cars, 486 seats), was 377/4 (4 cars, 243 seats): 243
    more seats'."""
    a, b = formation_of(was), formation_of(now)
    more = seat_change(a, b, fleet)
    return (f"now {formation_text(b, fleet)}, was {formation_text(a, fleet)}"
            + (f": {plural(abs(more), 'more seat' if more > 0 else 'fewer seat')}" if more else ""))


def formation_words(items: Sequence[Item], fleet) -> str:
    """Each formation change ('now 377/4 + 377/4 (8 cars, 446 seats), was 377/4 (4 cars, 223 seats): 223 more
    seats') and the seats gained or lost in all, a train once a day."""
    pairs: Counter = Counter()
    for i in items:
        if i.change.was is not None:
            pairs[(formation_of(i.change.was), formation_of(i.change.run))] += 1
    bits, total, known = [], 0, True
    for (was, now), n in pairs.most_common(3):
        more = seat_change(was, now, fleet)
        what = f"now {formation_text(now, fleet)}, was {formation_text(was, fleet)}"
        if more:
            what += f": {plural(abs(more), 'more seat' if more > 0 else 'fewer seat')}"
        bits.append(what + (f" ({_trains(n)})" if n > 1 else ""))
    for (was, now), n in pairs.items():
        more = seat_change(was, now, fleet)
        if more is None:
            known = False
        else:
            total += more * n
    text = "; ".join(bits) + "."
    if known and sum(pairs.values()) > 1 and total:
        text += (f" In all, {plural(abs(total), 'more seat' if total > 0 else 'fewer seat')} on these trains each "
                 "day they run.")
    return text


def spread_out(found: Dict[Tuple, List[Item]]) -> Dict[Tuple, List[Item]]:
    """Trains added (or removed) one to a time band, put together by service group and days: one group 'at
    different times' in place of one group a train (they stay apart where two or more share a band)."""
    out: Dict[Tuple, List[Item]] = {}
    alone: Dict[Tuple, List[Tuple[Tuple, List[Item]]]] = defaultdict(list)
    for key, its in found.items():
        if key[0] in (ADDED, REMOVED) and len({i.headcode for i in its}) == 1:
            alone[(key[0], key[1], key[3])].append((key, its))
        else:
            out[key] = its
    for (kind, code, days), keys in alone.items():
        if len(keys) == 1:
            out[keys[0][0]] = keys[0][1]
        else:
            out[(kind, code, SPREAD, days)] = [i for _k, its in keys for i in its]
    return out


def _range(secs: Sequence[int]) -> str:
    """'2 min' when all are the same, else '1 to 3 min'."""
    lo, hi = min(abs(x) for x in secs), max(abs(x) for x in secs)
    return _mins(lo) if lo == hi else f"{_mins(lo).removesuffix(' min')} to {_mins(hi)}"


def group_items(items: Sequence[Item]) -> Dict[Tuple, List[Item]]:
    """(kind, what the changes share) -> the trains, each train in every group it belongs to."""
    out: Dict[Tuple, List[Item]] = defaultdict(list)
    for it in items:
        c, kinds = it.change, _kinds(it)
        a, b = c.was, c.run
        if TC.ADDED in kinds:
            out[(ADDED, it.group, band(b.dep), it.days)].append(it)
            continue
        if TC.REMOVED in kinds:
            out[(REMOVED, it.group, band(b.dep), it.days)].append(it)
            continue
        if a is None:
            continue
        if TC.RENUMBERED in kinds:
            out[(RENUMBERED, a.headcode[:2].upper(), it.group)].append(it)
        if TC.RETIMED in kinds:
            start = shift_start(a, b)
            if start is not None:
                out[(RETIME, it.group, start[0], 1 if start[1] > 0 else -1)].append(it)
        for x, y, change in sections(a, b):
            out[(SECTION, x, y, 1 if change > 0 else -1)].append(it)
        if TC.STOPS in kinds:
            added, dropped = TC.stop_changes(a, b)
            for loc in added:
                out[(STOPS_ADDED, loc)].append(it)
            for loc in dropped:
                out[(STOPS_DROPPED, loc)].append(it)
        for kind in (TC.SHORT, TC.LONGER, TC.REROUTED):
            if kind in kinds and (kind != TC.REROUTED or (a.origin, a.dest) != (b.origin, b.dest)):
                out[(ROUTE, kind, it.group, b.origin, b.dest)].append(it)
        if TC.PLATFORMS in kinds:
            for loc, _was, _now in TC.platform_changes(a, b):
                out[(PLATFORMS, loc)].append(it)
        if TC.FORMATION in kinds:
            out[(FORMATION, it.group, "longer" if b.units > a.units else "shorter")].append(it)
        if TC.UNIT_TYPE in kinds:
            out[(UNIT_TYPE, it.group, a.fleets, b.fleets)].append(it)
    return out


# ----------------------------------------------------------------------------------------------- the words
def _service(code: str, descriptions: Dict[str, str]) -> str:
    """'service group 1A, London Victoria and Brighton (fast),' (the name between commas: it may hold brackets)."""
    text = descriptions.get(code, "")
    return f"service group {code}, {text}," if text else f"service group {code}"


def _trains(n: int) -> str:
    return plural(n, "train")


def words(kind: str, key: Tuple, items: Sequence[Item], name: Name, descriptions: Dict[str, str],
          fleet=None) -> Tuple[str, str]:
    """A group's heading and its paragraph."""
    n = len({i.headcode for i in items})
    days = sorted({d for i in items for d in i.days})
    on = weekdays_text(days).replace("Every day", "every day")
    if kind in (ADDED, REMOVED):
        _k, code, when, _d = key
        verb = "added" if kind == ADDED else "removed"
        at = when if when == SPREAD else f"in the {when}"
        head = f"{_trains(n)} {verb} {at}: {code}" if when != "at times not given" else \
            f"{_trains(n)} {verb}: {code}"
        ends = Counter(f"{name(i.change.run.origin)} to {name(i.change.run.dest)}" for i in items)
        text = (f"{_trains(n).capitalize()} of {_service(code, descriptions)} "
                f"{'are' if n != 1 else 'is'} {verb} {at} ({on}): "
                + "; ".join(f"{e} ({c})" if c > 1 else e for e, c in ends.most_common(4)) + ".")
        return head, text
    if kind == RETIME:
        _k, code, loc, way = key
        later = "later" if way > 0 else "earlier"
        by = _range([retime_secs(i) for i in items])
        head = f"{code} retimed {by} {later} from {name(loc)}"
        text = (f"{_trains(n).capitalize()} of {_service(code, descriptions)} {agree(n, 'runs', 'run')} "
                f"{by} {later} from {name(loc)} ({on}).")
        return head, text
    if kind == SECTION:
        _k, x, y, way = key
        longer = "longer" if way > 0 else "shorter"
        by = _range([section_secs(i, x, y) for i in items])
        head = f"{name(x)} to {name(y)}: {by} {longer}"
        groups = sorted({i.group for i in items})
        text = (f"The running time from {name(x)} to {name(y)} is {by} {longer} for {_trains(n)} "
                f"({', '.join(groups)}; {on}).")
        return head, text
    if kind in (STOPS_ADDED, STOPS_DROPPED):
        loc = key[1]
        groups = sorted({i.group for i in items})
        if kind == STOPS_ADDED:
            head = f"Calls added at {name(loc)}"
            text = (f"{_trains(n).capitalize()} now {agree(n, 'calls', 'call')} at {name(loc)} "
                    f"({', '.join(groups)}; {on}).")
        else:
            head = f"Calls dropped at {name(loc)}"
            text = (f"{_trains(n).capitalize()} no longer {agree(n, 'calls', 'call')} at {name(loc)} "
                    f"({', '.join(groups)}; {on}).")
        return head, text
    if kind == PLATFORMS:
        loc = key[1]
        moves: Counter = Counter()
        for i in items:
            if i.change.was is not None:
                for where, was, now in TC.platform_changes(i.change.was, i.change.run):
                    if where == loc:
                        moves[(was, now)] += 1
        head = f"Platforms changed at {name(loc)}"
        text = (f"{_trains(n).capitalize()} {agree(n, 'uses', 'use')} other platforms at {name(loc)} ({on}): "
                + "; ".join(f"{was} to {now}" + (f" ({c} trains)" if c > 1 else "")
                            for (was, now), c in moves.most_common(5)) + ".")
        return head, text
    if kind == ROUTE:
        _k, what, code, o, d = key
        verb = {TC.SHORT: "turned short", TC.LONGER: "run further", TC.REROUTED: "rerouted"}[what]
        head = f"{code} {verb}: {name(o)} to {name(d)}"
        before = Counter(f"{name(i.change.was.origin)} to {name(i.change.was.dest)}" for i in items
                         if i.change.was is not None)
        text = (f"{_trains(n).capitalize()} of {_service(code, descriptions)} now {agree(n, 'runs', 'run')} "
                f"{name(o)} to {name(d)} ({on}), {'was' if len(before) == 1 else 'were'} "
                + "; ".join(e for e, _c in before.most_common(3))
                + ".")
        return head, text
    if kind == FORMATION:
        _k, code, how = key
        head = f"{code} formations {'lengthened' if how == 'longer' else 'shortened'}"
        text = (f"{_trains(n).capitalize()} of {_service(code, descriptions)} "
                f"{agree(n, 'is', 'are')} {'lengthened' if how == 'longer' else 'shortened'} ({on}): "
                + formation_words(items, fleet))
        return head, text
    if kind == UNIT_TYPE:
        _k, code, was, now = key
        head = f"{code} unit type: {', '.join(now) or 'none'}"
        text = (f"{_trains(n).capitalize()} of {_service(code, descriptions)} {agree(n, 'changes', 'change')} unit "
                f"type ({on}): " + formation_words(items, fleet))
        return head, text
    if kind == RENUMBERED:
        _k, was, now = key
        head = f"Renumbered from {was} to {now}"
        text = f"{_trains(n).capitalize()} run as before under {now} headcodes, {'was' if n == 1 else 'were'} {was}."
        return head, text
    raise ValueError(kind)


# ----------------------------------------------------------------------------------------------- the diagrams
@dataclass
class _Work:
    """What the unit diagrams of one side do on one weekday: each train's diagrams and the train each works next."""
    of_train: Dict[str, Set[str]]                        # headcode -> diagram keys
    next_of: Dict[Tuple[str, str], Tuple[str, int]]     # (diagram, headcode) -> (next headcode, seconds to it)
    trains_of: Dict[str, Tuple[str, ...]]               # diagram -> its headcodes in order
    busiest: Tuple[int, Optional[int]]                  # most units out at once, and when


def work(xmls, span, weekday: int) -> _Work:
    from rstools.berthing import engine
    of_train: Dict[str, Set[str]] = defaultdict(set)
    next_of: Dict[Tuple[str, str], Tuple[str, int]] = {}
    trains_of: Dict[str, Tuple[str, ...]] = {}
    spans: List[Tuple[int, int]] = []
    for key, diagrams in sorted(engine.versions(span, xmls).items()):
        for d in diagrams:
            if weekday not in d.days or not d.moves:
                continue
            moves = sorted(d.moves, key=lambda m: m.dep)
            trains_of[key] = tuple(m.train for m in moves)
            for m, nxt in zip(moves, moves[1:] + [None]):
                of_train[m.train].add(key)
                if nxt is not None:
                    next_of[(key, m.train)] = (nxt.train, nxt.dep - m.arr)
            spans.append((moves[0].dep, max(m.arr for m in moves)))
            break                                          # (one version of a diagram on a weekday)
    return _Work(dict(of_train), next_of, trains_of, _most_out(spans))


def _most_out(spans: Sequence[Tuple[int, int]]) -> Tuple[int, Optional[int]]:
    edges = sorted([(s, 1) for s, _e in spans] + [(e, -1) for _s, e in spans], key=lambda x: (x[0], x[1]))
    most, at, now = 0, None, 0
    for t, step in edges:
        now += step
        if now > most:
            most, at = now, t
    return most, at


def knock_on(items: Sequence[Item], old: Dict[int, _Work], new: Dict[int, _Work]
             ) -> Tuple[List[str], bool, bool]:
    """What a group's trains lead to in the unit diagrams: the diagrams working them, how many of those change,
    and the units whose next working changes (lines for the document, whether any next working changes, and
    whether a unit's turnround after one of the trains got shorter, under 5 minutes: what a one-train tweak leads
    to itself, where a new next working is more often the diagrams planned afresh)."""
    diagrams: Set[str] = set()
    changed: Set[str] = set()
    nexts: List[str] = []
    tight = False
    for it in items:
        for wd in it.days:
            n, o = new.get(wd), old.get(wd)
            if n is None:
                continue
            # (in order: a set's own changes from run to run, and so did which lines the document had room for)
            for key in sorted(n.of_train.get(it.headcode, set()), key=natural_key):
                diagrams.add(key)
                if o is None or o.trains_of.get(key) != n.trains_of.get(key):
                    changed.add(key)
                now = n.next_of.get((key, it.headcode))
                was = o.next_of.get((key, it.headcode)) if o is not None else None
                if now is not None and was is not None and now[0] != was[0]:
                    nexts.append(f"{key}: after {it.headcode} its unit now works {now[0]} (was {was[0]})")
                elif now is not None and was is not None and now[1] < was[1] and now[1] < 5 * 60:
                    nexts.append(f"{key}: {it.headcode}'s unit now has {_mins(now[1])} before {now[0]} "
                                 f"(was {_mins(was[1])})")
                    tight = True
    out = []
    if len(diagrams) == 1:
        out.append("Worked by 1 unit diagram in the new timetable, " + ("which changed." if changed else
                                                                         "which is the same as before."))
    elif diagrams:
        out.append(f"Worked by {plural(len(diagrams), 'unit diagram')} in the new timetable, "
                   + (f"{len(changed)} of them changed." if changed else "none of them changed."))
    else:
        out.append("No unit diagram works these trains in the new timetable.")
    seen: Set[str] = set()
    for line in nexts:
        if line not in seen:
            seen.add(line)
            out.append(line + ".")
        if len(seen) >= 6:
            more = len(set(nexts)) - len(seen)
            if more > 0:
                out.append(f"And {plural(more, 'more unit')} whose next working changes.")
            break
    return out, bool(nexts), tight


# ----------------------------------------------------------------------------------------------- evidence
def doc_changes(kind: str, old: Sequence[str], new: Sequence[str], log: Log) -> list:
    """The changed items between two issues of the TPRs or Section 4 (rstools.timetable.tprcompare /
    s4compare), or [] when either is not given or cannot be read (said in the log)."""
    if not old or not new:
        return []
    try:
        if kind == "TPR":
            from rstools.timetable.tpr import read_tpr
            from rstools.timetable.tprcompare import compare_tprs
            cmp = compare_tprs(read_tpr(old, log), read_tpr(new, log))
        else:
            from rstools.timetable.s4compare import compare_statements
            from rstools.timetable.section4 import read_statement
            cmp = compare_statements(read_statement(old, log), read_statement(new, log))
    except Exception as exc:                # evidence only helps: the summary carries on without it
        log(f"Warning: the {'TPRs' if kind == 'TPR' else 'Section 4 documents'} could not be compared "
            f"({because(exc)}); the summary carries on without them.")
        return []
    from rstools.timetable.doccompare import SAME
    return [i for i in cmp.items if i.status != SAME]


def _mentions(item, places: Sequence[str]) -> bool:
    text = " ".join([item.label, item.group] + [" ".join(f) for f in item.fields]).lower()
    return any(p and len(p) > 3 and p.lower() in text for p in places)


def doc_evidence(what: str, changed: list, places: Sequence[str]) -> List[str]:
    out = []
    for i in changed:
        if not _mentions(i, places):
            continue
        detail = "; ".join(f"{f}: {a or '(none)'} to {b or '(none)'}" for f, a, b in i.changes[:2])
        out.append(f"{what}: {i.label} ({i.status.lower()}{', ' + detail if detail else ''})"
                   + (f", {i.where}" if i.where else "") + ".")
        if len(out) >= 3:
            break
    return out


def places_of(kind: str, key: Tuple) -> List[str]:
    if kind == RETIME:
        return [key[2]]
    if kind == SECTION:
        return [key[1], key[2]]
    if kind in (STOPS_ADDED, STOPS_DROPPED, PLATFORMS):
        return [key[1]]
    if kind == ROUTE:
        return [key[3], key[4]]
    return []


def _sections_wanted(kind: str, key: Tuple, items: Sequence[Item]) -> List[Tuple[str, str]]:
    """The sections real running is looked at for: a section group's own; for a retime, the section ending
    where it starts (on the trains' old runs)."""
    if kind == SECTION:
        return [(key[1], key[2])]
    if kind == RETIME:
        out = []
        for it in items:
            was = it.change.was
            if was is None:
                continue
            locs = [c.loc for c in was.calls]
            if key[2] in locs and locs.index(key[2]) > 0:
                out.append((locs[locs.index(key[2]) - 1], key[2]))
        return sorted(set(out))
    return []


@dataclass
class Running:
    """Real running in the old timetable, from Live's kept records: each train's runs' points."""
    days: list                         # rstools.livefeed.delays.Day
    dates: Tuple[_dt.date, _dt.date]


def real_running(old_paths: Sequence[str], span, headcodes: Set[str], log: Log,
                 today: Optional[_dt.date] = None, records: Optional[str] = None) -> Optional[Running]:
    """The old timetable's trains' real runs from Live's kept records (and the two-year running record) over its
    main part's last REAL_RUNNING_DAYS days before today; None when there are none (no HSP: it asks nothing of
    the network)."""
    if not headcodes:
        return None
    from rstools.livefeed import delays
    from rstools import stationbook
    today = today or _dt.date.today()
    last = min(span.end, today - _dt.timedelta(days=1))
    first = max(span.start, last - _dt.timedelta(days=REAL_RUNNING_DAYS - 1))
    if last < first:
        return None
    try:
        plan = stationbook.read_plan(old_paths[0])
        picks = ", ".join(sorted({h[:4] for h in headcodes}))
        versions = delays.choose(plan, delays.parse_picks(picks))
        got, _unmatched = delays.live_days(versions, delays.dates_in(first, last, range(7)), records)
    except Exception as exc:                # evidence only helps
        log(f"Note: real running could not be read from Live records ({because(exc)}).")
        return None
    return Running(got, (first, last)) if got else None


def running_evidence(run: Optional[Running], items: Sequence[Item], wanted: Sequence[Tuple[str, str]],
                     name: Name) -> List[str]:
    if run is None or not wanted:
        return []
    from rstools.livefeed import delays
    heads = {i.headcode[:4] for i in items}
    days = [d for d in run.days if d.service.headcode[:4] in heads]
    if not days:
        return []
    lost = delays._sections(days)
    out = []
    for x, y in wanted:
        px, py = delays.place(x), delays.place(y)
        got = [r for (src, a, b), rs in lost.items()
               if delays.place(a) == px and delays.place(b) == py for r in rs]
        if not got:
            continue
        avg = sum(r[2] for r in got) / len(got) / 60
        how = f"lost {avg:.1f} minutes on average" if avg >= 0.05 else (
            f"gained {-avg:.1f} minutes on average" if avg <= -0.05 else "ran to time on average")
        out.append(f"Real running in the earlier timetable (Live records, {plural(len(got), 'run')} between "
                   f"{run.dates[0]:%d/%m/%Y} and {run.dates[1]:%d/%m/%Y}): these trains {how} between {name(x)} "
                   f"and {name(y)}.")
    return out


def crowding_evidence(book, items: Sequence[Item], tip_crs: Dict[str, str]) -> List[str]:
    """The trains' loads in the old timetable from GTR's loading files: the busiest on average."""
    if book is None:
        return []
    from rstools.statspack.loadings import train_load
    best = None
    for it in items:
        run = it.change.was or it.change.run
        calls: List[Tuple[str, int, Optional[int]]] = []
        for c in run.calls:
            t = c.dep if c.dep is not None else c.arr
            if t is not None:
                calls.append((c.loc, t, c.arr))
        for wd in it.days:
            load = train_load(book, it.headcode[:4], wd, calls, tip_crs)
            if load is not None and (best is None or load.average > best[1].average):
                best = (it.headcode, load)
    if best is None:
        return []
    hc, load = best
    return [f"Loadings in the earlier timetable: the busiest of these, {hc[:4]}, carried {load.average:.0f} people on "
            f"average at its busiest point ({load.station}, {plural(load.days, 'day')} counted; at most "
            f"{load.busiest})."]


# ----------------------------------------------------------------------------------------------- reasons
def reasons_path() -> str:
    from rstools.branding import settings_dir
    return os.path.join(settings_dir(), REASONS_FILE)


def load_reasons(path: str = "") -> Dict[str, str]:
    from rstools.fsutil import read_json
    try:
        got = read_json(path or reasons_path(), what="reasons file")      # under a size limit
    except (OSError, ValueError):
        return {}
    return {str(k): str(v) for k, v in got.items() if isinstance(v, str) and v.strip()} if isinstance(got, dict) \
        else {}


def save_reasons(reasons: Dict[str, str], path: str = "") -> None:
    from rstools.fsutil import atomic_path
    path = path or reasons_path()
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with atomic_path(path) as tmp:
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(dict(sorted(reasons.items())), fh, indent=1, ensure_ascii=False)


_BOOKMARK = re.compile(r'<w:bookmarkStart\b[^>]*w:name="(' + REF_PREFIX + r'[0-9a-f]{12})"')
_PARA = re.compile(r"<w:p\b.*?</w:p>", re.S)
_TEXT = re.compile(r"<w:t\b[^>]*>(.*?)</w:t>", re.S)


def read_reasons(path: str) -> Dict[str, str]:
    """The reasons filled in on a finished change summary (a Word file this task made, edited in Word): each
    group's reference (its heading's bookmark) -> the text after 'Reason:' in its Reason paragraph. A file that
    cannot be read raises UnsafeFileError (its own words) or ValueError in plain words (audit 5: its callers show
    the message)."""
    import html
    import zipfile
    import zlib
    from rstools import fsutil
    try:
        fsutil.check_office_file(path)
        with zipfile.ZipFile(path) as z:
            raw = z.read("word/document.xml").decode("utf-8", "replace")
    except fsutil.UnsafeFileError:
        raise
    except OSError as exc:
        raise ValueError(f"it could not be opened: {exc.strerror or 'it could not be read'}") from None
    except (zipfile.BadZipFile, KeyError, zlib.error, EOFError, NotImplementedError, RuntimeError):
        raise ValueError("it is not a Word file, or it is damaged") from None
    out: Dict[str, str] = {}
    ref = ""
    for para in _PARA.findall(raw):
        m = _BOOKMARK.search(para)
        if m:
            ref = m.group(1)
            continue
        text = html.unescape("".join(_TEXT.findall(para))).strip()
        if ref and text.startswith(REASON_LABEL):
            reason = text[len(REASON_LABEL):].strip()
            reason = re.sub(r"\s*\(suggested[^)]*\)\s*$", "", reason).strip()
            if reason:
                out[ref] = reason
            ref = ""
    return out


# ----------------------------------------------------------------------------------------------- the summary
def figures(old: Dict[int, _Work], new: Dict[int, _Work], counts: Dict[int, Tuple[int, int]]) -> List[list]:
    """[day, what, before, after]: trains, unit diagrams and the most units out at once, for Monday, Saturday and
    Sunday (the days each timetable has)."""
    from rstools.days import DAY_LABELS as WD
    rows = []
    for wd in (0, 5, 6):
        if wd not in old or wd not in new:
            continue
        o, n = old[wd], new[wd]
        before, after = counts.get(wd, (0, 0))
        if not before and not after:
            continue
        rows.append([WD[wd], "Trains", before, after])
        rows.append([WD[wd], "Unit diagrams", len(o.trains_of), len(n.trains_of)])
        rows.append([WD[wd], "Most units out at once", f"{o.busiest[0]} at {_hhmm(o.busiest[1])}" if o.busiest[1]
                     is not None else "0", f"{n.busiest[0]} at {_hhmm(n.busiest[1])}" if n.busiest[1] is not None
                     else "0"])
    return rows


def summarise(old_paths: Sequence[str], new_paths: Sequence[str], operators: Sequence[str] = (),
              tprs: Tuple[Sequence[str], Sequence[str]] = ((), ()),
              section4: Tuple[Sequence[str], Sequence[str]] = ((), ()), loadings: Sequence[str] = (),
              reasons_from: Sequence[str] = (), real: bool = True, log: Log = lambda m: None,
              progress: Progress = lambda f, m: None, today: Optional[_dt.date] = None,
              records: Optional[str] = None, reasons_file: str = "", crew_from=None,
              view: Optional[View] = None, put_away: bool = False) -> Summary:
    """Compare two timetables (each one or more Attune XMLs) and group their changes (see the module's notes).
    `reasons_from`: finished change summaries whose Reason lines are read (and kept for later runs); `view`: what
    is shown (View); `put_away`: the crew turns that detach, berth, dispose of or immobilise a train too."""
    from rstools.splitcause import names_for
    from rstools.statspack.seats import default_headcode_groups
    (old_paths, old_vpts), (new_paths, new_vpts) = split_paths(old_paths), split_paths(new_paths)
    if not old_paths or not new_paths:
        raise SummaryError("Give each timetable's Attune XML: a VPT alone has no unit diagrams.")
    from rstools.fsutil import same_file
    if any(same_file(a, b) for a in old_paths for b in new_paths):
        raise SummaryError("The same XML is in both timetables. Choose the earlier timetable's XML and the new one's.")
    if bool(old_vpts) != bool(new_vpts):         # (the page says the same before reading; the command line and
        raise SummaryError("Give the VPT of both timetables, or of neither.")      # Side by side meet it here)
    progress(0.02, "Reading the earlier timetable...")
    old = side(old_paths, operators, log, old_vpts)
    progress(0.15, "Reading the new timetable...")
    new = side(new_paths, operators, log, new_vpts)
    return summarise_sides(old, new, old_paths, new_paths, names_for(list(old.xmls) + list(new.xmls)),
                           dict(default_headcode_groups()), tprs, section4, loadings, reasons_from, real, log,
                           progress, today, records, reasons_file, crew_from, view, put_away)


def summarise_sides(old: _Side, new: _Side, old_paths: Sequence[str], new_paths: Sequence[str], name: Name,
                    descriptions: Dict[str, str], tprs=((), ()), section4=((), ()), loadings: Sequence[str] = (),
                    reasons_from: Sequence[str] = (), real: bool = True, log: Log = lambda m: None,
                    progress: Progress = lambda f, m: None, today: Optional[_dt.date] = None,
                    records: Optional[str] = None, reasons_file: str = "", crew_from=None,
                    view: Optional[View] = None, put_away: bool = False) -> Summary:
    view = view or View()
    days = sorted(old.main.shown().weekdays() & new.main.shown().weekdays())
    if not days:
        raise SummaryError("The two timetables' main parts share no day of the week, so they cannot be compared.")
    progress(0.3, "Comparing the trains...")
    try:
        from rstools.statspack.fleet import FleetTable
        fleet = FleetTable.load()
    except Exception as exc:                # the seats only help
        fleet = None
        log(f"Warning: the fleet data could not be read ({because(exc)}), so seats are not given.")
    runs_old = {wd: TC.runs(old.xmls, old.main, wd) for wd in days}
    runs_new = {wd: TC.runs(new.xmls, new.main, wd) for wd in days}
    items = [i for i in items_of(runs_old.__getitem__, runs_new.__getitem__, days) if view.keeps(i)]
    if view.service_groups:
        heads = {r.headcode.upper() for side_ in (runs_old, runs_new) for rs in side_.values() for r in rs}
        for code in view.service_groups:
            if not any(h.startswith(code) for h in heads):
                log(f"Warning: no train in either timetable is in service group {code}, so nothing was compared for "
                    "it.")
    progress(0.5, "Following the changes through the diagrams...")
    work_old = {wd: work(old.xmls, old.main, wd) for wd in days}
    work_new = {wd: work(new.xmls, new.main, wd) for wd in days}
    found = spread_out(group_items(items))
    groups: List[Group] = []
    smaller_heads: Set[Tuple[str, Tuple[int, ...]]] = set()
    in_group: Set[int] = set()
    for key, its in found.items():
        kind = key[0]
        heading, text = words(kind, key, its, name, descriptions, fleet)
        lines, leads, tight = knock_on(its, work_old, work_new)
        groups.append(Group(kind, key, heading, text, list(its), lines, leads_on=leads, tight=tight))
    kept = []
    for g in _fold_stops(_fold_sections(groups), name):
        if len({i.headcode for i in g.items}) <= SMALL_MOST.get(g.kind, 0) and not g.tight:
            smaller_heads.update((i.headcode, i.days) for i in g.items)
        else:
            kept.append(g)
            in_group.update(id(i) for i in g.items)
    groups = [g for g in kept if not view.major_only or major(g)]
    in_group = {id(i) for g in groups for i in g.items}
    grouped = {id(i) for its in found.values() for i in its}
    # an item no group takes (a reroute between the same ends, now via another place) is a smaller change too:
    # it was counted in the totals and named nowhere (audit 5)
    smaller = [] if view.major_only else [i for i in items if id(i) not in in_group
                                          and ((i.headcode, i.days) in smaller_heads or id(i) not in grouped)]
    progress(0.65, "Looking for evidence...")
    tpr_changed = doc_changes("TPR", tprs[0], tprs[1], log)
    s4_changed = doc_changes("S4", section4[0], section4[1], log)
    book, tip_crs = None, {}
    if loadings:
        from rstools.statspack import loadings as LD
        try:
            book, tip_crs = LD.read(list(loadings)), LD.tiploc_crs()
        except Exception as exc:            # evidence only helps
            log(f"Warning: the loading files could not be read ({because(exc)}); the summary carries on without them.")
    running = None
    if real:
        heads = {i.headcode for g in groups if g.kind in (RETIME, SECTION) for i in g.items}
        running = real_running(old_paths, old.main, heads, log, today, records)
    reasons = load_reasons(reasons_file)
    for p in reasons_from:
        try:
            reasons.update(read_reasons(p))
        except Exception as exc:            # shown in the log; the summary carries on
            log(f"Warning: the reasons in {os.path.basename(p)} could not be read ({because(exc)}).")
    if reasons_from:
        try:
            save_reasons(reasons, reasons_file)
        except OSError as exc:
            log(f"Warning: the reasons read could not be kept for later summaries ({because(exc)}).")
    for g in groups:
        if g.kind == RETIME:
            line = cause_line([retime_cause(i, old.allow, new.allow) for i in g.items], name)
        elif g.kind == SECTION:
            line = cause_line([section_cause(i, g.key[1], g.key[2], old.allow, new.allow) for i in g.items], name)
        else:
            line = ""
        if line:
            g.text += " " + line
        places = [name(p) for p in places_of(g.kind, g.key)] + list(places_of(g.kind, g.key))
        g.evidence += _fold_evidence(g, name)
        g.evidence += doc_evidence("TPRs", tpr_changed, places)
        g.evidence += doc_evidence("Section 4", s4_changed, places)
        g.evidence += running_evidence(running, g.items, _sections_wanted(g.kind, g.key, g.items), name)
        g.evidence += crowding_evidence(book, g.items, tip_crs)
        g.reason = reasons.get(g.ref, "")
    groups.sort(key=lambda g: ((service_group_of(g),) if view.order == BY_GROUP else ()) + (
        -g.weight, KIND_ORDER.index(g.kind), g.heading))
    crew = _crew(crew_from)
    if crew is not None:
        crew.put_away = put_away
    counts = {wd: (len(runs_old[wd]), len(runs_new[wd])) for wd in days}
    about = _about(old, new, old_paths, new_paths, days, items, groups, smaller, running, crew,
                   bool(tprs[0] and tprs[1]), bool(section4[0] and section4[1]), bool(loadings), view)
    progress(0.8, "Writing the summary...")
    return Summary(list(old_paths), list(new_paths), about, groups, smaller, figures(work_old, work_new, counts),
                   name, crew, view=view, services=dict(descriptions), fleet=fleet)


def major(g: Group) -> bool:
    """A change the major changes view keeps: not a platform change or renumbering, and a retime or running time
    change of MAJOR_SECS or more on at least one of its trains (or one that squeezes a unit's turnround)."""
    if g.kind in MINOR_KINDS:
        return False
    if g.kind == RETIME:
        return g.tight or any(abs(retime_secs(i)) >= MAJOR_SECS for i in g.items)
    if g.kind == SECTION:
        return g.tight or any(abs(section_secs(i, g.key[1], g.key[2])) >= MAJOR_SECS for i in g.items)
    return True


def service_group_of(g: Group) -> str:
    """The service group most of a group's trains are in (a section's trains can be in several)."""
    return Counter(i.group for i in g.items).most_common(1)[0][0] if g.items else ""


def _fold_sections(groups: List[Group]) -> List[Group]:
    """A section group whose trains are all in a retime group starting where the section ends, by the same time,
    is that retime's cause: it is folded into it (said in its evidence) rather than listed twice."""
    retimes = [g for g in groups if g.kind == RETIME]
    out = []
    for g in groups:
        if g.kind == SECTION:
            _k, x, y, _way = g.key
            by_secs: Dict[int, Set[str]] = defaultdict(set)
            for i in g.items:
                by_secs[section_secs(i, x, y)].add(i.headcode)
            intos = {secs: next((r for r in retimes if r.key[2] == y and heads <= {
                i.headcode for i in r.items if retime_secs(i) == secs}), None) for secs, heads in by_secs.items()}
            if all(r is not None for r in intos.values()):
                for secs, r in intos.items():
                    if r is not None:
                        r.folded.append((x, y, secs, len(by_secs[secs])))
                continue
        out.append(g)
    return out


def _fold_stops(groups: List[Group], name: Name) -> List[Group]:
    """A retime starting where its trains' stop was added or dropped is that stop's consequence: said in the
    stop's group (they are now so much later from there) rather than listed as a group of its own."""
    stops = [g for g in groups if g.kind in (STOPS_ADDED, STOPS_DROPPED)]
    out = []
    for g in groups:
        if g.kind == RETIME:
            _k, _code, loc, way = g.key
            heads = {i.headcode for i in g.items}
            into = next((st for st in stops if st.key[1] == loc and heads <= {i.headcode for i in st.items}), None)
            if into is not None:
                later = "later" if way > 0 else "earlier"
                by = _range([retime_secs(i) for i in g.items])
                who = "They are" if len(heads) == len({i.headcode for i in into.items}) else \
                    f"{plural(len(heads), 'of them is', 'of them are')}"
                into.text += f" {who} {by} {later} from {name(loc)}."
                into.knock_on += [x for x in g.knock_on if x not in into.knock_on]
                into.leads_on = into.leads_on or g.leads_on
                into.tight = into.tight or g.tight
                continue
        out.append(g)
    return out


def _fold_evidence(g: Group, name: Name) -> List[str]:
    return [f"The running time from {name(x)} to {name(y)} is {_mins(secs)} {'longer' if secs > 0 else 'shorter'} for "
            + ("all of them" if n == len({i.headcode for i in g.items}) else f"{n} of them")
            + " in the new timetable." for x, y, secs, n in g.folded]


def _crew(where):
    try:
        from rstools.berthing.splitcrew import load_crew
        crew = load_crew(where)
    except Exception:                       # crew turns only help
        return None
    return crew if crew.read else None


def _about(old: _Side, new: _Side, old_paths, new_paths, days, items, groups, smaller, running, crew,
           tprs: bool, s4: bool, loadings: bool, view: Optional[View] = None) -> List[str]:
    from rstools.days import weekdays_text
    out = [f"Earlier timetable: {', '.join(os.path.basename(p) for p in old_paths)} (its main part, "
           f"{old.main.dates()}).",
           f"New timetable: {', '.join(os.path.basename(p) for p in new_paths)} (its main part, "
           f"{new.main.dates()}).",
           f"Compared on: {weekdays_text(days)}, as the unit diagrams work the trains."]
    view = view or View()
    if view.narrows:              # (count only the trains shown: the groups' and the smaller changes')
        items = list({id(i): i for i in [i for g in groups for i in g.items] + list(smaller)}.values())
    kinds: Counter = Counter()
    for i in items:
        for k in _kinds(i):
            kinds[k] += 1
    if kinds:
        out.append("Trains that change: " + ", ".join(f"{k.lower()} {n}" for k, n in
                                                       sorted(kinds.items(), key=lambda x: TC.ORDER.index(x[0])))
                   + f" ({plural(len(items), 'train')} in all).")
    elif view.narrows:
        out.append("No train changes of the kind chosen between the two timetables' main parts.")
    else:
        out.append("No train changes between the two timetables' main parts.")
    if view.words():
        out.append(view.words())
    if view.layout == SIMPLE:
        out.append("A line for each service group below, then each group of changes in short.")
    else:
        order = "by service group, largest first in each" if view.order == BY_GROUP else "largest first"
        out.append(f"{plural(len(groups), 'group')} of changes below, {order}"
                   + ("." if view.major_only else
                      f"; {plural(len({(i.headcode, i.days) for i in smaller}), 'smaller change')} (a row a train) "
                      "after them."))
    for got, label in ((old, "old"), (new, "new")):
        if len(got.parts) > 1:
            out.append(f"Date splits in the {label} timetable: {plural(len(got.parts), 'part')} ("
                       + ", ".join(s.label() for s in got.parts) + "); only the main part is compared here. The "
                       "date splits report gives each part's changes.")
    sources = [w for w, on in (("TPRs", tprs), ("Section 4", s4), ("Live records", running is not None),
                               ("loadings", loadings)) if on]
    out.append("Evidence from: " + (", ".join(sources) if sources else "none of the optional files") + ".")
    if old.allow is not None and new.allow is not None:
        out.append("Running time changes are split into the start time, dwells, each allowance and the sectional "
                   "running time, from each timetable's VPT.")
    else:
        out.append("Running time changes are split into the start time, dwells and running time; give each "
                   "timetable's VPT as well to split the running time into allowances and the sectional running "
                   "time.")
    if crew is None:
        out.append("Crew turns are not shown: no crew prints have been read (Settings > Crew rules).")
    return out


# ----------------------------------------------------------------------------------------------- the document
def default_name(old: str, new: str) -> str:
    from rstools.fsutil import safe_stem
    a, b = (os.path.splitext(os.path.basename(p))[0] for p in (old, new))
    return safe_stem(f"Change summary – {a} to {b}")


def _turns(crew, it: Item) -> str:
    if crew is None:
        return ""
    from rstools.berthing.splitcrew import _turn, turns_of
    got = turns_of(crew, it.headcode, it.days, it.change.run)
    return ", ".join(sorted({_turn(r) for r in got}))


def train_rows(items: Sequence[Item], name: Name, crew, fleet=None) -> List[list]:
    """A row a train; its Detail gives each change, a formation change as the whole formation now and before with
    cars and seats, and an added or removed train's formation (the owner's ask after 5.0.8)."""
    rows = []
    for it in sorted(items, key=lambda i: (i.change.run.dep if i.change.run.dep is not None else -1, i.headcode)):
        c = it.change
        kinds = _kinds(it)
        detail = ""
        if c.was is not None and TC.ADDED not in kinds and TC.REMOVED not in kinds:
            bits = [d for k, d in TC.compare(c.was, c.run, name) if k not in (TC.FORMATION, TC.UNIT_TYPE)]
            if TC.FORMATION in kinds or TC.UNIT_TYPE in kinds:
                bits.append(train_formation(c.was, c.run, fleet))
            detail = "; ".join(bits)
        elif TC.ADDED in kinds or TC.REMOVED in kinds:
            if formation_of(c.run):
                detail = f"formation {formation_text(formation_of(c.run), fleet)}"
        if TC.RENUMBERED in _kinds(it) and c.was is not None:
            detail = f"was {c.was.headcode}" + (f"; {detail}" if detail else "")
        row = [it.headcode, weekdays_text(it.days), name(c.run.origin), name(c.run.dest), _hhmm(c.run.dep), c.what(),
               detail]
        if crew is not None:
            row.append(_turns(crew, it))
        rows.append(row)
    return rows


# the simple view's words for each kind of train change, in its order: (one train, several)
SIMPLE_WORDS = ((TC.ADDED, "added"), (TC.REMOVED, "removed"), (TC.RETIMED, "retimed"),
                (TC.STOPS, "with stops added or dropped"), (TC.REROUTED, "rerouted"), (TC.SHORT, "turned short"),
                (TC.LONGER, "running further"), (TC.FORMATION, "with a longer or shorter formation"),
                (TC.UNIT_TYPE, "with another unit type"), (TC.PLATFORMS, "with platforms changed"),
                (TC.RENUMBERED, "renumbered"))


def service_lines(s: Summary) -> List[list]:
    """The simple view: a row for each service group, [group, its name, trains changed, what changed in a line],
    from every train the summary shows (its groups' and the smaller changes)."""
    shown = {(i.headcode, i.days): i for g in s.groups for i in g.items}
    shown.update({(i.headcode, i.days): i for i in s.smaller})
    by: Dict[str, List[Item]] = defaultdict(list)
    for it in shown.values():
        by[it.group].append(it)
    rows = []
    for code in sorted(by):
        its = by[code]
        bits = []
        for kind, verb in SIMPLE_WORDS:
            got = [i for i in its if kind in _kinds(i)]
            heads = {i.headcode for i in got}
            if not heads:
                continue
            text = f"{_trains(len(heads))} {verb}"
            if kind == TC.RETIMED:
                secs = [x for x in (retime_secs(i) for i in got) if x]
                text += f" ({', '.join(_range_signed(secs))})" if secs else ""
            elif kind == TC.FORMATION:
                total = [seat_change(formation_of(i.change.was), formation_of(i.change.run), s.fleet)
                         for i in got if i.change.was is not None]
                if total and None not in total and sum(t for t in total if t is not None):
                    more = sum(t for t in total if t is not None)
                    text += f" ({plural(abs(more), 'more seat' if more > 0 else 'fewer seat')} each day they run)"
            bits.append(text)
        rows.append([code, s.services.get(code, ""), len({i.headcode for i in its}), "; ".join(bits) + "."])
    return rows


def _range_signed(secs: Sequence[int]) -> List[str]:
    """'2 to 4 min later', '1 min earlier': the later and the earlier ones apart."""
    later, earlier = [x for x in secs if x > 0], [x for x in secs if x < 0]
    return ([f"{_range(later).lstrip('+')} later"] if later else []) + (
        [f"{_range(earlier).lstrip('+')} earlier"] if earlier else [])


def doc_sections(s: Summary):
    """The document's sections (rstools.docexport.Section)."""
    from rstools.docexport import Section
    if s.view.layout == SIMPLE:
        return simple_sections(s)
    heads = ["Train", "Days", "From", "To", "Departs", "What changed", "Detail"] + (
        ["Crew turns"] if s.crew is not None else [])
    out = [Section("What was compared", [], [], paras=list(s.about))]
    for g in s.groups:
        paras = [g.text]
        paras += ["What it leads to: " + line for line in g.knock_on]
        paras += ["Evidence: " + line for line in (g.evidence or [NO_EVIDENCE])]
        paras += _undone(s, g.items)
        paras.append(f"{REASON_LABEL} {g.reason} (suggested: the reason this change was given before)" if g.reason
                     else f"{REASON_LABEL} ")
        out.append(Section(g.heading, heads, train_rows(g.items, s.names, s.crew, s.fleet), paras=paras, bookmark=g.ref,
                           key_cols=1))
    out.append(Section("Smaller changes", heads, train_rows(s.smaller, s.names, s.crew, s.fleet) or
                       [["None identified"] + [""] * (len(heads) - 1)], paras=_undone(s, s.smaller),
                       note="A retime or platform change on one train, or a section's running time changed on one or "
                            "two, that does not squeeze its unit's turnaround. One row a train."))
    out.append(Section("Figures before and after", ["Day", "What", "Earlier timetable", "New timetable"],
                       s.figures or [["None identified", "", "", ""]],
                       note="From the unit diagrams of each timetable's main part."))
    return out


def simple_sections(s: Summary):
    """The simple view: what was compared, a line for each service group, each group of changes in one row, and the
    figures before and after."""
    from rstools.docexport import Section
    return [Section("What was compared", [], [], paras=list(s.about)),
            Section("Changes by service group", ["Service group", "Name", "Trains changed", "What changed"],
                    service_lines(s) or [["None identified", "", "", ""]],
                    note="Each train counted once in its service group, on any of the days it changes."),
            Section("The changes in short", ["Change", "Trains", "Days"],
                    [[g.heading, len({i.headcode for i in g.items}),
                      weekdays_text(sorted({d for i in g.items for d in i.days}))] for g in s.groups]
                    or [["None identified", "", ""]],
                    note="Each group of changes in one row. Choose the full layout for what each leads to, its "
                         "evidence and its reason."),
            Section("Figures before and after", ["Day", "What", "Earlier timetable", "New timetable"],
                    s.figures or [["None identified", "", "", ""]],
                    note="From the unit diagrams of each timetable's main part.")]


def write(s: Summary, out_dir: str, name: str = "") -> str:
    from rstools.docexport import write_docx
    from rstools.fsutil import output_folder, unique_stem
    folder = output_folder(out_dir)          # blank or not on this PC: Downloads, as every other output
    stem = unique_stem(folder, name or default_name(s.old[0], s.new[0]), (".docx",))
    path = os.path.join(folder, stem + ".docx")
    write_docx(path, f"Change summary: {os.path.basename(s.old[0])} to {os.path.basename(s.new[0])}",
               doc_sections(s))
    return path


@dataclass
class Result:
    path: str
    summary: str
    groups: int
    warnings: List[str] = field(default_factory=list)


def _undone(s: Summary, items: Sequence[Item]) -> List[str]:
    """The sentences for these trains' changes that undo an earlier summary's (one a train and its days)."""
    mine = {(i.headcode, tuple(i.days)) for i in items}
    return [r.text() for r in s.undoes if (r.train, tuple(r.days)) in mine]


def find_undone(s: Summary, log: Log = lambda m: None) -> None:
    """The summary's train changes that undo a change kept in the change history (rstools.changehistory): put on
    the summary for its Word document, and said in the log."""
    from rstools import changehistory as H
    trains = H.kept_of([i for g in s.groups for i in g.items] + list(s.smaller))
    s.undoes = list(H.reversals(H.load(), s.old, s.new, trains, s.names))
    for r in s.undoes:
        log("Note: " + r.text())


def keep_history(s: Summary, log: Log = lambda m: None) -> None:
    """The summary's train changes kept in the change history, for later summaries."""
    from rstools import changehistory as H
    trains = H.kept_of([i for g in s.groups for i in g.items] + list(s.smaller))
    if not H.save(H.record(H.load(), s.old, s.new, trains)):
        log("Warning: the changes could not be kept in the change history.")


def run(old_paths: Sequence[str], new_paths: Sequence[str], out_dir: str, name: str = "",
        operators: Sequence[str] = (), tprs=((), ()), section4=((), ()), loadings: Sequence[str] = (),
        reasons_from: Sequence[str] = (), real: bool = True, log: Log = lambda m: None,
        progress: Progress = lambda f, m: None, reasons_file: str = "", view: Optional[View] = None,
        put_away: bool = False) -> Result:
    """Make the change summary and save it as Word in `out_dir` (`reasons_file`: the kept reasons, default the
    data folder's)."""
    warnings: List[str] = []

    def note(m: str) -> None:
        if m.startswith("Warning:"):
            warnings.append(m)
        log(m)
    s = summarise(old_paths, new_paths, operators, tprs, section4, loadings, reasons_from, real, note, progress,
                  reasons_file=reasons_file, view=view, put_away=put_away)
    find_undone(s, log)
    path = write(s, out_dir, name)
    if s.view.narrows:      # (a narrowed summary would put fewer trains in the history than changed, and lose verdicts)
        log("Note: the change history is kept only from a summary that shows every change.")
    else:
        from rstools import cancel
        with cancel.finishing():         # (a Stop now would leave the saved summary out of the history)
            keep_history(s, log)
    progress(1.0, "Done")
    n_trains = len({(i.headcode, i.days) for g in s.groups for i in g.items} | {(i.headcode, i.days)
                                                                                for i in s.smaller})
    reasons = sum(1 for g in s.groups if g.reason)
    text = (f"{plural(len(s.groups), 'group')} of changes found ({plural(n_trains, 'train')})"
            + (f", {plural(reasons, 'reason')} suggested from earlier summaries." if reasons else "."))
    return Result(path, text, len(s.groups), warnings)
