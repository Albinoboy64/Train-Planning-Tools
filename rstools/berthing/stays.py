"""Where each unit berths overnight: from the end of one day's diagram (the arrival, a 'finish' on the chart)
to the start of the diagram it works next (the departure, a 'start'), following Attune's next-day working
notes. A unit that does not work for a day or more shows 'Berth' on those days."""
from __future__ import annotations

import re
from collections import defaultdict
from dataclasses import dataclass, field
from typing import Callable, Dict, List, Optional, Sequence, Set, Tuple, Union, cast

from rstools.days import DAY_NAMES, days_of_code
from rstools.statspack.model import on_day
from rstools.statspack.trent import is_empty_headcode

from .xmlread import BerthXML, Move, TrainVersion, UnitDiagram, platform
from rstools.naming import agree, plural

# 'BI8 05+03TO (R)': next diagram, its departure time, the day it runs and the unit's position (front/rear)
_NOTE = re.compile(r"^\s*([A-Z]{1,4})\s*(\d+[A-Z]?)\s+(\d{1,2})[:+.](\d{2})\s*([A-Za-z]*)\s*(?:\(([FMR])\))?")


@dataclass
class End:
    """One end of a stay: the train that brings the unit in (arrival) or takes it out (departure)."""
    day: int                    # weekday of the diagram, 0 = Monday
    time: int                   # seconds from that day's midnight (past 24:00 just after midnight)
    train: str                  # headcode
    plat: str                   # platform / siding road at the location ('' if the XML gives none)
    ecs: bool                   # an empty (class 5/3/0) move
    stp: bool                   # from an STP diagram (marked only when an STP input is attached)
    group: Tuple[int, str]      # (XML, trainKey): units on the same train share it
    coupled: List[str]          # the units on that train, front first ([] for a unit on its own)
    rp: bool = False            # leaves as the rear portion of a unit that moved in that day
    unit: str = ""              # the diagram (departure: the one the unit works next)
    place: str = ""             # (4.37.26) arrival: the train's origin; departure: where this unit's portion goes


@dataclass
class Stay:
    unit: str                   # the diagram the unit works on its arrival day, e.g. 'BI19'
    fleet: str                  # '387/3'
    loc: str                    # TIPLOC it berths at
    plat: str                   # platform / road it berths on
    first_night: int            # weekday of the first night (the arrival day)
    nights: int                 # 1 = leaves the next day; 3 = berthed for two whole days as well
    arrive: End
    depart: Optional[End]       # None when the XML does not say what the unit works next
    other: str = ""             # another operator's unit: its operator code ('' for the chart's own)
    by_headcode: bool = False   # no unit type known: the headcodes are shown in its place
    flag: str = ""              # why its next-day working does not work at the berth ('' when it does)
    marks: Tuple[str, str] = ("", "")   # fills for an activity its arrival / departure diagram is missing
    # (4.37.26) whether each mark is a broken rule or a date split's change (Highlight only what changed turns it
    # into marked words), not a missing activity (which stays a fill)
    marks_change: Tuple[bool, bool] = (False, False)
    acts: Tuple[Tuple[str, Optional[int]], ...] = ()    # (4.37.26) activities where it stands: (id, seconds)


@dataclass
class Visit:
    """A diagram ending or starting at a location (depot sheets list these without linking them)."""
    day: int
    time: int
    train: str
    fleet: str
    ecs: bool
    stp: bool


@dataclass
class Berthing:
    stays: List[Stay]
    finishes: Dict[str, List[Visit]]        # TIPLOC -> diagrams ending there
    starts: Dict[str, List[Visit]]          # TIPLOC -> diagrams starting there
    days: Set[int]                          # weekdays the XML(s) have diagrams for
    warnings: List[str] = field(default_factory=list)
    unlinked: int = 0                       # stays whose next working is not in the XML
    links: list = field(default_factory=list)   # the units' nights as rstools.berthing.nextday found them
    notes: List[str] = field(default_factory=list)      # lines for the chart's Notes only (each next-day flag)


Keep = Union[Callable[[UnitDiagram], bool], Sequence[Callable[[UnitDiagram], bool]]]


def _choose(xmls: Sequence[BerthXML], keep: Optional[Keep] = None) -> Dict[Tuple[int, str], UnitDiagram]:
    """The diagram that runs for each (weekday, diagram), by the one rule every reader uses
    (rstools.statspack.model.on_day): STP over LTP, the first of equals in a file, and the later XML (an STP export
    attached after the LTP one) over the earlier. `keep` leaves out the diagrams it refuses (those of another part
    of a date split). A list of tests: the first is the part's own; each after it fills only the (weekday,
    diagram)s those before it left without one (a diagram with no version in the part, as one that ends before
    it, is shown as the nearest part has it, so every train is on every part's tabs)."""
    tests = [keep] if keep is None or callable(keep) else list(keep)
    best: Dict[Tuple[int, str], UnitDiagram] = {}
    for test in tests:
        items = sorted((d for x in xmls for d in x.diagrams if test is None or test(d)), key=lambda d: -d.source)
        for day in range(7):
            for d in on_day(items, day)[0]:
                best.setdefault((day, d.key), cast(UnitDiagram, d))
    return best


def _next_day(day: int, code: str) -> int:
    allowed = days_of_code(code) if code else set()
    allowed = allowed or {(day + 1) % 7}
    return next((day + k) % 7 for k in range(1, 8) if (day + k) % 7 in allowed)


def build(xmls: Sequence[BerthXML], mark_stp: bool = False,
          links: Optional[Dict[Tuple[int, str], Tuple[int, str]]] = None,
          keep: Optional[Keep] = None) -> Berthing:
    """Every overnight stay in the XML(s). With several XMLs (an LTP and an STP export), each day's STP
    diagrams replace the LTP ones; `mark_stp` flags the arrivals and departures that come from STP.
    links: each unit's next-day working as worked out from the berths (rstools.berthing.nextday: (arrival weekday,
    diagram) -> (next weekday, diagram)), used in place of Attune's notes. keep: only the diagrams of one part of a
    date split."""
    best = _choose(xmls, keep)
    trains: Dict[Tuple[int, str], TrainVersion] = {(x.diagrams[0].source if x.diagrams else 0, k): t
                                                   for x in xmls for k, t in x.trains.items()}

    def train_of(d: UnitDiagram, m: Move) -> Optional[TrainVersion]:
        return trains.get((d.source, m.key))

    def is_stp(d: UnitDiagram) -> bool:
        return mark_stp and d.plan.upper() == "S"

    stays: List[Stay] = []
    finishes: Dict[str, List[Visit]] = defaultdict(list)
    starts: Dict[str, List[Visit]] = defaultdict(list)
    days = {day for day, _k in best}
    claimed: Dict[Tuple[int, str], Stay] = {}
    unlinked = clashes = elsewhere = 0
    for (day, key), d in sorted(best.items(), key=lambda kv: (kv[0][0], kv[1].moves[-1].arr if kv[1].moves else 0,
                                                            kv[0][1])):
        if not d.moves:
            continue                            # a diagram that only stands somewhere: part of a stay below
        first, last = d.moves[0], d.moves[-1]
        starts[first.origin].append(Visit(day, first.dep, first.train, d.fleet, is_empty_headcode(first.train),
                                          is_stp(d)))
        finishes[last.dest].append(Visit(day, last.arr, last.train, d.fleet, is_empty_headcode(last.train),
                                         is_stp(d)))
        loc = last.dest
        arrive = End(day, last.arr, last.train, platform(train_of(d, last), loc, True),
                     is_empty_headcode(last.train), is_stp(d), (d.source, last.key), list(last.coupled),
                     place=_origin(train_of(d, last), last))
        # follow the next-day working, through any diagrams in which the unit only stands (still berthed)
        nights, at, notes, depart, nxt = 0, day, d.notes, None, None
        stood = 0                               # nights through diagrams in which the unit only stands
        for _hop in range(7):
            if links is not None:
                target = links.get((day, key))
                if target is None:
                    break
                nday, nights = target[0], (target[0] - day) % 7 or 7
                nxt = best.get(target)
            else:
                m = next((m for m in (_NOTE.match(n) for n in notes) if m), None)
                if m is None:
                    break
                nday = _next_day(at, m.group(5))
                nights += (nday - at) % 7 or 7
                nxt = best.get((nday, m.group(1) + m.group(2)))
            if nxt is None:
                break
            if nxt.moves:
                fm = nxt.moves[0]
                depart = End(nday, fm.dep, fm.train, platform(train_of(nxt, fm), fm.origin, False),
                             is_empty_headcode(fm.train), is_stp(nxt), (nxt.source, fm.key), list(fm.coupled))
                if fm.origin != loc:
                    elsewhere += 1
                depart.rp = _moved_in_front(best, nday, nxt.key, fm)
                depart.unit = nxt.key
                depart.place = fm.dest
                break
            if links is not None:
                break                           # (worked out from the berths: the departure is always a move)
            at, notes, stood = nday, nxt.notes, nights
            if nights >= 7:
                break
        if depart is None or nxt is None:
            unlinked += 1
            # LOW-139: a stay that went on through a standing-only diagram keeps those nights: up to the day the
            # missing diagram is named for, or (no note to follow) at least the night after the standing day
            held = 1 if not stood else min(max(nights if nxt is None else stood + 1, 1), 7)
            stays.append(Stay(key, d.fleet, loc, arrive.plat, day, held, arrive, None, acts=_acts_at(d, None, loc)))
            continue
        stay = Stay(key, d.fleet, loc, arrive.plat, day, min(max(nights, 1), 7), arrive, depart,
                    acts=_acts_at(d, nxt, loc))
        target = (depart.day, nxt.key)
        if target in claimed:                   # two units cannot form the same diagram: keep the first
            clashes += 1
            stay.depart, stay.nights = None, 1
        else:
            claimed[target] = stay
        stays.append(stay)
    warnings = []
    missing = [DAY_NAMES[i] for i in range(7) if i not in days]
    if missing:
        warnings.append("The XML has no diagrams for " + ", ".join(missing) + ", so those days are empty. "
                        "Use an export covering the whole week.")
    if clashes:
        warnings.append(f"{plural(clashes, 'next-day working')} {agree(clashes, 'names', 'name')} a diagram another "
                        "unit already forms; the first was "
                        "kept and the other shows only its arrival. Check the plan.")
    if elsewhere:
        warnings.append(f"{plural(elsewhere, 'unit')} {agree(elsewhere, 'starts its', 'start their')} next diagram "
                        f"away from where {agree(elsewhere, 'it', 'they')} berthed (a move the diagrams do not show).")
    return Berthing(stays, dict(finishes), dict(starts), days, warnings, unlinked)


def _origin(train: Optional[TrainVersion], move: Move) -> str:
    """Where the train that brings a unit in starts (its first call), else where the unit joined it."""
    return train.calls[0].loc if train is not None and train.calls else move.origin


def _acts_at(came: UnitDiagram, goes: Optional[UnitDiagram], loc: str) -> Tuple[Tuple[str, Optional[int]], ...]:
    """The activities a unit has where it stands overnight (4.37.26, a cell's hover note): those of its arrival
    diagram after its last move and of its next diagram before its first, at `loc`, in that order, each with its
    time where the XML gives one. STABLD is left out: nearly every overnight stay has it."""
    out: List[Tuple[str, Optional[int]]] = []
    for d, after_all in ((came, True), (goes, False)):
        if d is None:
            continue
        for (after, at, ids), secs in zip(d.stops, d.stop_secs or [None] * len(d.stops)):
            if at == loc and (after == len(d.moves) if after_all else after == 0):
                out += [(i, secs) for i in ids if i.upper() != "STABLD" and (i, secs) not in out]
    return tuple(out)


def _moved_in_front(best: Dict[Tuple[int, str], UnitDiagram], day: int, key: str, fm: Move) -> bool:
    """RP: the berthed unit leaves as the rear portion, attached to by a unit in front of it that moved in that
    day (its previous move that day arrived at the berth)."""
    if len(fm.coupled) < 2 or key not in fm.coupled:
        return False
    for other in fm.coupled[:fm.coupled.index(key)]:
        d = best.get((day, other))
        if d is None:
            continue
        idx = next((i for i, m in enumerate(d.moves) if m.key == fm.key and m.origin == fm.origin), None)
        if idx and d.moves[idx - 1].dest == fm.origin:
            return True
    return False
