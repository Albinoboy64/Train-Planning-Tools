"""Where each unit berths overnight: from the end of one day's diagram (the arrival, a 'finish' on the chart)
to the start of the diagram it works next (the departure, a 'start'), following Attune's next-day working
notes. A unit that does not work for a day or more shows 'Berth' on those days."""
from __future__ import annotations

import datetime as _dt
import re
from collections import defaultdict
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional, Sequence, Set, Tuple, Union, cast

from rstools import coupling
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
    # units on the same train share it: (0, 'headcode|TIPLOC|seconds') (18 Dec 2026: it was (XML, trainKey), so a unit
    # of an LTP diagram and one of an STP diagram on the same train were not seen as coupled); another operator's
    # train keeps (XML, its number)
    group: Tuple[int, str]
    coupled: List[str]          # the units on that train, front first ([] for a unit on its own)
    rp: bool = False            # leaves as the rear portion of a unit that moved in that day
    unit: str = ""              # the diagram (departure: the one the unit works next)
    place: str = ""             # (4.37.26) arrival: the train's origin; departure: where this unit's portion goes
    loc: str = ""               # (4.45.1) departure: the TIPLOC it leaves from (Attune's plan; '' for an arrival)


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
    berths_next: str = ""       # (4.45.1) the next working worked out from the berths, where it differs from Attune's
    noted: Optional[End] = None  # (4.45.1) the arrival half of a road change: its departure, for the hover note only
    marks: Tuple[str, str] = ("", "")   # fills for an activity its arrival / departure diagram is missing
    # (4.37.26) whether each mark is a broken rule or a date split's change (Highlight only what changed turns it
    # into marked words), not a missing activity (which stays a fill)
    marks_change: Tuple[bool, bool] = (False, False)
    marks_rule: Tuple[bool, bool] = (False, False)  # (4.46.1) the mark is a broken rule's: words, but no change
    acts: Tuple[Tuple[str, Optional[int]], ...] = ()    # (4.37.26) activities where it stands: (id, seconds)
    # (4.45.1) which end the chart shows: '' both, 'in' the arrival only (it leaves from another road, shown there),
    # 'out' the departure only (from another road, or with no unit linked into it in Attune's notes)
    only: str = ""
    stood: int = 0              # (4.45.1) a departure only: the days it stands berthed first (no arrival linked)
    # (17 Dec 2026) the diagram numbers that make this same stay on other dates of a date split, joined into it on a
    # chart of the standard week (join_stays): (number, its dates ((first, last), ...)), in date order
    versions: Tuple[Tuple[str, Tuple[Tuple[str, str], ...]], ...] = ()
    # (17 Dec 2026) a departure only, put on the row of the unit that berthed there with no next working: its first
    # night's FINISH is that unit's, and it shows from that night's START (chart._gap_for)
    joins: bool = False
    # (18 Dec 2026) a departure only, after a day the XML has no diagrams for (that day, else -1): no unit can be
    # linked into it, so it is shown without the light orange fill and left out of the Notes' list
    before: int = -1
    # (18 Dec 2026, the owner: split diagrams form ones that are not, and the other way round) a departure only, on
    # a chart of the standard week: another date version of a diagram forms it, though the version shown forms
    # another (its number and dates), so it is not flagged
    fed: Optional[Tuple[str, Tuple[Tuple[str, str], ...]]] = None
    # (18 Dec 2026, the owner: no false errors) a departure only: a unit of its type ended a diagram at the same
    # place with no next working (Attune's 'Stabld') and still stands there, so the plan has a unit for it: that
    # unit's diagram, road and night. Shown without the light orange fill, and listed apart in the Notes
    stabled: Optional[Tuple[str, str, int]] = None

    @property
    def explained(self) -> bool:
        """A departure no unit is linked into for a known reason (`before`, `fed` or `stabled`): not flagged."""
        return self.before >= 0 or self.fed is not None or self.stabled is not None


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
    # (4.45.1) departures no stay leads to (no diagram's next-day working in Attune's notes names them), each as a
    # Stay with only='out', so the chart shows every departure as planned
    alone: List[Stay] = field(default_factory=list)
    cal: Optional["Calendar"] = None        # a dated chart's days (None: the standard week)


Keep = Union[Callable[[UnitDiagram], bool], Sequence[Callable[[UnitDiagram], bool]]]


class Calendar:
    """The days a chart shows. The standard week (no dates): days 0 to 6 are the weekdays, Monday first, and a
    unit's next day wraps round the week. A dated chart (17 Dec 2026, the owner: a berthing chart for a chosen
    period, across a timetable change): day i is dates[i], each date's diagrams are those valid on it (STP over LTP
    on its own dates, an old timetable's before a change and a new one's after it), and nothing wraps."""

    def __init__(self, dates: Sequence[_dt.date] = ()):
        self.dates = list(dates)
        self.n = len(self.dates) or 7

    @property
    def dated(self) -> bool:
        return bool(self.dates)

    def weekday(self, i: int) -> int:
        return self.dates[i].weekday() if self.dates else i

    def next_day(self, i: int, code: str) -> Optional[int]:
        """The day a unit next works after day i, on a day its next-day note's code allows (the next day when it
        gives none); None past a dated chart's last date."""
        if not self.dates:
            return _next_day(i, code)
        allowed = days_of_code(code) if code else set()
        allowed = allowed or {(self.weekday(i) + 1) % 7}
        return next((j for j in range(i + 1, min(i + 8, self.n)) if self.weekday(j) in allowed), None)

    def back(self, i: int, k: int) -> Optional[int]:
        """The day k days before day i (None before a dated chart's first)."""
        if not self.dates:
            return (i - k) % 7
        return i - k if i - k >= 0 else None

    def gap(self, a: int, b: int) -> int:
        """Nights from day a to the later day b."""
        return (b - a) if self.dates else ((b - a) % 7 or 7)


WEEK = Calendar()


def _choose(xmls: Sequence[BerthXML], keep: Optional[Keep] = None,
            cal: Calendar = WEEK) -> Dict[Tuple[int, str], UnitDiagram]:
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
        for day in range(cal.n):
            here = [d for d in items if _valid_on(d, cal.dates[day])] if cal.dated else items
            for d in on_day(here, cal.weekday(day))[0]:
                best.setdefault((day, d.key), cast(UnitDiagram, d))
    if cal.dated:
        return best
    pool = [d for x in xmls for d in x.diagrams if any(t is None or t(d) for t in tests)]
    return one_date(best, pool)


Ranges = coupling.Ranges
_disjoint, _span, day_ranges = coupling.disjoint, coupling.span, coupling.day_ranges


def one_date(best: Dict[Tuple[int, str], UnitDiagram], pool: Sequence[UnitDiagram]
             ) -> Dict[Tuple[int, str], UnitDiagram]:
    """A standard week's chosen diagrams with each coupled move listing only the units that run on it together
    on one date (17 Dec 2026, the owner: date splits are not extra units). Attune lists every version's units on
    a coupled move (BI138 with BI125, BI214 and itself twice, where BI125 and BI214 run on different dates): each
    unit is listed once, and of the diagrams that never run on the same date, only the one that runs on the most
    dates keeps a place, where the first of them stands."""
    import dataclasses
    ranges = day_ranges(pool)
    out: Dict[Tuple[int, str], UnitDiagram] = {}
    for (day, key), d in best.items():
        moves = [m if len(m.coupled) < 2 else
                 dataclasses.replace(m, coupled=coupling.together(m.coupled, day, key, m.train, ranges))
                 for m in d.moves]
        changed = any(a.coupled != b.coupled for a, b in zip(moves, d.moves))
        out[(day, key)] = dataclasses.replace(d, moves=moves) if changed else d
    return out


def join_stays(stays: Sequence["Stay"], ranges: Dict[Tuple[int, str, str], "Ranges"]) -> List["Stay"]:
    """A standard week's stays with a date split's alternates joined (17 Dec 2026, the owner: not extra units in
    the sidings): stays of different diagram numbers that the chart would show the same (the same place, road,
    nights, unit type and trains in and out at the same times) and that never run on the same date are one stay,
    kept as the number that runs on the most dates, with every number and its dates (Stay.versions)."""
    import dataclasses

    def dates(s: Stay) -> Ranges:
        if s.only == "out" and s.depart is not None:
            return ranges.get((s.depart.day, s.unit, s.depart.train), (("", ""),))
        return ranges.get((s.first_night, s.unit, s.arrive.train), (("", ""),))

    def shown(s: Stay) -> Tuple:
        d = s.depart
        return (s.loc, s.plat, s.first_night, s.nights, s.fleet, s.only, s.other, s.arrive.train, s.arrive.time,
                (d.train, d.time, d.day, d.loc, d.plat) if d is not None else None)
    groups: Dict[Tuple, List[List[Stay]]] = defaultdict(list)
    order: List[List[Stay]] = []
    for s in stays:
        slot = next((g for g in groups[shown(s)] if all(o.unit != s.unit and _disjoint(dates(o), dates(s))
                                                         for o in g)), None)
        if slot is None:
            slot = [s]
            groups[shown(s)].append(slot)
            order.append(slot)
        else:
            slot.append(s)
    out: List[Stay] = []
    for g in order:
        if len(g) == 1:
            out.append(g[0])
            continue
        rep = max(g, key=lambda s: (sum(_span(r) for r in dates(s)), -g.index(s)))
        out.append(dataclasses.replace(rep, versions=tuple((s.unit, dates(s)) for s in
                                                           sorted(g, key=lambda s: (min(dates(s)), s.unit)))))
    return out


def _valid_on(d: UnitDiagram, date: _dt.date) -> bool:
    iso = date.isoformat()
    return (not d.start or d.start[:10] <= iso) and (not d.end or iso <= d.end[:10])


def _next_day(day: int, code: str) -> int:
    allowed = days_of_code(code) if code else set()
    allowed = allowed or {(day + 1) % 7}
    return next((day + k) % 7 for k in range(1, 8) if (day + k) % 7 in allowed)


def next_note(notes: Sequence[str], at: int, cal: "Calendar", runs: Optional[Callable[[int, str], bool]] = None,
              here: Optional[Callable[[int, str], bool]] = None) -> Tuple[Optional[re.Match], Optional[int]]:
    """The next-day note a diagram of day `at` follows, and the day it names (None past a dated chart's last date).
    A diagram can carry one note per day code ('HE321 06:45MSX', 'HE321 05:45SO'): the one that comes soonest
    after `at` is the one for that day (18 Dec 2026: only the first was read, so Monday to Friday's was missed).
    Of two for the same day, one with a day code that names it comes before one with none. runs(day, diagram):
    (18 Dec 2026) whether a diagram runs on a day; given, a note whose diagram does not run on the day it names
    gives way to the next that does (its other day's note), so the unit is not shown with no next working.
    here(day, diagram): (18 Dec 2026) whether a diagram starts where the unit berths; given, of notes for the same
    day one whose diagram starts there comes first (a diagram with a note for each date split, 'BI190 07+17MO' and
    'BI209 06+31MO', where only one of them leaves from that siding on the dates shown)."""
    found: List[Tuple[int, int, int, int, re.Match, Optional[int]]] = []
    lines = [part for n in notes for part in n.splitlines()]
    for i, n in enumerate(lines):
        m = _NOTE.match(n)
        if m is None:
            continue
        day = cal.next_day(at, m.group(5))
        rank = cal.gap(at, day) if day is not None else 99
        away = 0 if here is None or day is None or here(day, m.group(1) + m.group(2)) else 1
        found.append((rank, away, 0 if m.group(5) else 1, i, m, day))
    found.sort(key=lambda f: f[:4])
    if runs is not None:
        shown = [f for f in found if f[5] is not None and runs(f[5], f[4].group(1) + f[4].group(2))]
        found = shown or found
    return (found[0][4], found[0][5]) if found else (None, None)


def starts_at(best: Dict[Tuple[int, str], UnitDiagram], loc: str) -> Callable[[int, str], bool]:
    """next_note's `here`: whether a diagram starts at loc (or, with no moves, stands there)."""
    def here(day: int, key: str) -> bool:
        d = best.get((day, key))
        if d is None:
            return False
        return d.moves[0].origin == loc if d.moves else d.static_loc == loc
    return here


def same_train(m: Move, loc: str, when: int) -> Tuple[int, str]:
    """The train a unit comes in or goes out on, the same for every unit on it whichever XML its diagram came from
    (an LTP and an STP export each number their trains their own way): its headcode, where and when."""
    return (0, f"{m.train or m.key}|{loc}|{when}")


def came_from(train: Optional[TrainVersion], d: UnitDiagram, i: int) -> str:
    """Where the train that brings a unit in on its move i starts: its first call, else where the unit's run on
    that train begins (a train's moves can be split at a timing point such as a signal)."""
    if train is not None and train.calls:
        return train.calls[0].loc
    j = i
    while j > 0 and d.moves[j - 1].key == d.moves[i].key:
        j -= 1
    return d.moves[j].origin


def goes_to(d: UnitDiagram, i: int) -> str:
    """Where a unit's run on the train of its move i ends (18 Dec 2026: not the move's own end, which can be a
    signal on the way, as Bognor Regis Signal BR55): a train that divides takes each portion to its own place."""
    j = i
    while j + 1 < len(d.moves) and d.moves[j + 1].key == d.moves[i].key:
        j += 1
    return d.moves[j].dest


class _Build:
    """What build()'s steps share: the diagrams chosen, the stays found so far, what each End came from and the
    counts for its warnings."""

    def __init__(self, xmls: Sequence[BerthXML], mark_stp: bool, keep: Optional[Keep], cal: Calendar):
        self.mark_stp, self.cal = mark_stp, cal
        self.best = _choose(xmls, keep, cal)
        self.trains: Dict[Tuple[int, str], TrainVersion] = {(x.diagrams[0].source if x.diagrams else 0, k): t
                                                            for x in xmls for k, t in x.trains.items()}
        self.stays: List[Stay] = []
        self.finishes: Dict[str, List[Visit]] = defaultdict(list)
        self.starts: Dict[str, List[Visit]] = defaultdict(list)
        self.days = {day for day, _k in self.best}
        self.claimed: Dict[Tuple[int, str], Stay] = {}
        self.pool = [d for x in xmls for d in x.diagrams                 # every version the chart may show
                     if keep is None or any(t is None or t(d) for t in ([keep] if callable(keep) else keep))]
        self.on_weekday: Dict[int, List[UnitDiagram]] = defaultdict(list)
        self.week_dates: Dict[Tuple[int, str], Set[Tuple[str, str]]] = defaultdict(set)
        if not cal.dated:                           # each version by weekday (a dated chart is one date a day)
            for dg in self.pool:
                for wd in dg.days:
                    self.on_weekday[wd].append(dg)
                    self.week_dates[(wd, dg.key)] |= set(_dates_of(dg))
        self.starts_on = {d.source: (x.start or "")[:10] for x in xmls for d in x.diagrams[:1]}
        self.unlinked = self.clashes = self.elsewhere = 0
        self.ended: List[Stay] = []                 # units whose diagram ends with no next working ('Stabld')
        self.source: Dict[int, int] = {}            # id(End) -> the XML its diagram came from
        self.alone: List[Stay] = []

    def train_of(self, d: UnitDiagram, m: Move) -> Optional[TrainVersion]:
        return self.trains.get((d.source, m.key))

    def is_stp(self, d: UnitDiagram) -> bool:
        return self.mark_stp and d.plan.upper() == "S"

    def shown_on(self, day: int, key: str) -> bool:
        return (day, key) in self.best

    def runs(self, day: int, key: str) -> Ranges:
        return tuple(sorted(self.week_dates.get((day, key)) or {("", "")}))

    def before_its_xml(self, d: UnitDiagram, day: int, feeds: int) -> bool:
        """(18 Dec 2026) a departure on the first morning of a new timetable (a dated chart's night `feeds` is
        before its XML's first date) that its own timetable's diagrams form on other weeks: they do not run yet,
        and the old timetable's notes name its own workings, so the unit that comes in is not known."""
        cal, starts_on, pool = self.cal, self.starts_on, self.pool
        if not cal.dated or not starts_on.get(d.source) or cal.dates[feeds].isoformat() >= starts_on[d.source]:
            return False
        wd, nwd = cal.weekday(feeds), cal.weekday(day)
        for o in pool:
            if o.source == d.source and wd in o.days and o.moves:
                m, nday = next_note(o.notes, wd, WEEK, lambda day, k: any(day in x.days and x.key == k for x in pool))
                if m is not None and nday == nwd and m.group(1) + m.group(2) == d.key:
                    return True
        return False

    def link_stays(self) -> None:
        """Each diagram's arrival as a stay, paired with the departure its next-day notes lead to (self.stays, in
        the order of the arrivals), with the diagrams ending and starting at each place (finishes, starts)."""
        best, stays = self.best, self.stays
        train_of, is_stp = self.train_of, self.is_stp
        for (day, key), d in sorted(best.items(), key=lambda kv: (kv[0][0], kv[1].moves[-1].arr if kv[1].moves else 0,
                                                                kv[0][1])):
            if not d.moves:
                continue                            # a diagram that only stands somewhere: part of a stay below
            first, last = d.moves[0], d.moves[-1]
            self.starts[first.origin].append(Visit(day, first.dep, first.train, d.fleet,
                                                   is_empty_headcode(first.train), is_stp(d)))
            self.finishes[last.dest].append(Visit(day, last.arr, last.train, d.fleet, is_empty_headcode(last.train),
                                                  is_stp(d)))
            loc = last.dest
            arrive = End(day, last.arr, last.train, platform(train_of(d, last), loc, True),
                         is_empty_headcode(last.train), is_stp(d), same_train(last, loc, last.arr), list(last.coupled),
                         place=came_from(train_of(d, last), d, len(d.moves) - 1))
            self.source[id(arrive)] = d.source
            nights, stood, past, depart, nxt = self._follow(d, day, loc)
            if past:
                stays.append(Stay(key, d.fleet, loc, arrive.plat, day, max(nights, 1), arrive, None,
                                  acts=_acts_at(d, None, loc)))
                continue
            if depart is None or nxt is None:
                self.unlinked += 1
                # LOW-139: a stay that went on through a standing-only diagram keeps those nights: up to the day the
                # missing diagram is named for, or (no note to follow) at least the night after the standing day
                held = 1 if not stood else min(max(nights if nxt is None else stood + 1, 1), 7)
                stays.append(Stay(key, d.fleet, loc, arrive.plat, day, held, arrive, None,
                                  acts=_acts_at(d, None, loc)))
                self.ended.append(stays[-1])
                continue
            stay = Stay(key, d.fleet, loc, arrive.plat, day, min(max(nights, 1), 7), arrive, depart,
                        acts=_acts_at(d, nxt, loc))
            self._claim(stay, depart, d, nxt, day, key)
            stays.append(stay)

    def _follow(self, d: UnitDiagram, day: int, loc: str
                ) -> Tuple[int, int, bool, Optional[End], Optional[UnitDiagram]]:
        """Where the next-day notes of a diagram ending at loc on `day` lead: (nights berthed, the nights of them
        through standing-only diagrams, whether its next working is past a dated chart's last date, the departure,
        its diagram)."""
        best, cal = self.best, self.cal
        train_of, is_stp, shown_on = self.train_of, self.is_stp, self.shown_on
        # follow the next-day working, through any diagrams in which the unit only stands (still berthed)
        here = starts_at(best, loc)
        nights, at, notes, depart, nxt = 0, day, d.notes, None, None
        stood = 0                               # nights through diagrams in which the unit only stands
        past = False                            # its next working is after a dated chart's last date
        for _hop in range(7):
            m, found = next_note(notes, at, cal, shown_on, here)
            if m is None:
                break
            if found is None:                   # (past a dated chart's last date: left as it stands)
                nxt, past = None, True
                nights = max(nights, cal.n - 1 - day)
                break
            nday = found
            nights += cal.gap(at, nday)
            nxt = best.get((nday, m.group(1) + m.group(2)))
            if nxt is None:
                break
            if nxt.moves:
                fm = nxt.moves[0]
                depart = End(nday, fm.dep, fm.train, platform(train_of(nxt, fm), fm.origin, False),
                             is_empty_headcode(fm.train), is_stp(nxt), same_train(fm, fm.origin, fm.dep),
                             list(fm.coupled))
                if fm.origin != loc:
                    self.elsewhere += 1
                depart.rp = _moved_in_front(best, nday, nxt.key, fm)
                depart.unit = nxt.key
                depart.place = goes_to(nxt, 0)
                depart.loc = fm.origin
                self.source[id(depart)] = nxt.source
                break
            at, notes, stood = nday, nxt.notes, nights
            if nights >= 7:
                break
        return nights, stood, past, depart, nxt

    def _claim(self, stay: Stay, depart: End, d: UnitDiagram, nxt: UnitDiagram, day: int, key: str) -> None:
        """A stay takes the diagram its unit works next, unless another unit already forms it (it then shows only
        its arrival)."""
        best, cal, claimed, runs = self.best, self.cal, self.claimed, self.runs
        # two units cannot form the same diagram: the first keeps it. (18 Dec 2026, the owner: split diagrams can
        # form one that runs the whole timetable) a second whose dates never meet the first's forms it on its own
        target = (depart.day, nxt.key)
        held_by = claimed.get(target)
        if held_by is None:
            claimed[target] = stay
        elif cal.dated and d.source == nxt.source != best[(held_by.first_night, held_by.unit)].source:
            # (18 Dec 2026) across a timetable change the old timetable's note can name a working the new one
            # plans afresh ('BI108 05+33MO' from its last Saturday, where the new Sunday's own diagram forms
            # that Monday's BI108): the new timetable's link keeps it, and the old unit shows its last night
            held_by.depart, held_by.nights = None, 1
            claimed[target] = stay
        elif cal.dated or not _disjoint(runs(held_by.first_night, held_by.unit), runs(day, key)):
            self.clashes += 1
            stay.depart, stay.nights = None, 1

    def other_version(self, day: int, key: str, feeds: int) -> Optional[Tuple[str, Ranges]]:
        """A date version running on `feeds` but not shown whose note forms (day, key), with its dates (a chart of
        the standard week shows one version of each diagram)."""
        best, cal, shown_on = self.best, self.cal, self.shown_on
        for o in self.on_weekday.get(feeds, ()):
            shown = best.get((feeds, o.key))
            # (a version on the same dates is one the shown version replaces, an STP's LTP: not another split)
            if o.moves and shown is not o and (shown is None or _disjoint(_dates_of(shown), _dates_of(o))):
                m, nday = next_note(o.notes, feeds, cal, shown_on, starts_at(best, o.moves[-1].dest))
                if m is not None and nday == day and m.group(1) + m.group(2) == key:
                    return o.key, _dates_of(o)
        return None

    def lone_departures(self) -> None:
        """Each departure no stay leads to as a Stay with only='out' (self.alone), with why no unit is linked into
        it."""
        best, cal, days = self.best, self.cal, self.days
        train_of, is_stp = self.train_of, self.is_stp
        for (day, key), d in sorted(best.items()):
            if not d.moves or (day, key) in self.claimed:
                continue
            fm = d.moves[0]
            out = End(day, fm.dep, fm.train, platform(train_of(d, fm), fm.origin, False), is_empty_headcode(fm.train),
                      is_stp(d), same_train(fm, fm.origin, fm.dep), list(fm.coupled), unit=key, place=goes_to(d, 0),
                      loc=fm.origin)
            out.rp = _moved_in_front(best, day, key, fm)
            self.source[id(out)] = d.source
            stood = _standing_before(best, day, key, cal)
            back = cal.back(day, 1 + max(stood - 1, 0))
            if back is None:                        # (a dated chart's first day: it stood there before the chart)
                continue
            night = back
            feeds = cal.back(day, stood + 1)        # the day a diagram would bring the unit in (before any standing)
            why: Dict[str, Any] = {}
            if feeds is None or feeds not in days or self.before_its_xml(d, day, feeds):
                # the XML or chart has no diagrams then: who comes in is not known
                why["before"] = night if feeds is None else feeds
            elif not stood and not cal.dated and (fed := self.other_version(day, key, feeds)) is not None:
                why["fed"] = fed
            else:
                why["flag"] = (f"Leaves on {fm.train}, but no unit is linked into it: no diagram's next-day working "
                               "in Attune's notes leads to it.")
            self.alone.append(Stay(key, d.fleet, fm.origin, out.plat, night, max(stood, 1),
                                   End(night, 0, "", out.plat, False, False, (d.source, ""), []), out, only="out",
                                   stood=stood, **why))

    def warnings(self) -> List[str]:
        """The run's warnings: days the XML has no diagrams for, workings two units name, and units that start
        their next diagram away from their berth."""
        cal, days, clashes, elsewhere = self.cal, self.days, self.clashes, self.elsewhere
        warnings = []
        missing = [] if cal.dated else [DAY_NAMES[i] for i in range(7) if i not in days]
        if missing:
            warnings.append("The XML has no diagrams for " + ", ".join(missing) + ", so those days are empty. "
                            "Use an export covering the whole week.")
        if clashes:
            warnings.append(f"{plural(clashes, 'next-day working')} {agree(clashes, 'names', 'name')} a diagram "
                            "another unit already forms; the first was "
                            "kept and the other shows only its arrival. Check the plan.")
        if elsewhere:
            warnings.append(f"{plural(elsewhere, 'unit')} {agree(elsewhere, 'starts its', 'start their')} next "
                            f"diagram away from where {agree(elsewhere, 'it', 'they')} berthed (a move the diagrams "
                            "do not show).")
        return warnings


def build(xmls: Sequence[BerthXML], mark_stp: bool = False, keep: Optional[Keep] = None,
          cal: Calendar = WEEK) -> Berthing:
    """Every overnight stay in the XML(s), each unit paired with its next-day working as Attune's notes give it
    (the chart shows the plan as made; 4.45.1 dropped pairing worked out from the berths). With several XMLs (an
    LTP and an STP export), each day's STP diagrams replace the LTP ones; `mark_stp` flags the arrivals and
    departures that come from STP. keep: only the diagrams of one part of a date split. cal: the days shown (a
    dated chart's dates; Calendar)."""
    b = _Build(xmls, mark_stp, keep, cal)
    b.link_stays()
    b.lone_departures()
    stays, alone = b.stays, b.alone
    _from_stabled(alone, b.ended, cal)
    one_platform(stays + alone, b.source)
    if not cal.dated:
        ranges = day_ranges(b.pool)
        stays, alone = join_stays(stays, ranges), join_stays(alone, ranges)
    return Berthing(stays, dict(b.finishes), dict(b.starts), b.days, b.warnings(), b.unlinked, alone=alone,
                    cal=cal if cal.dated else None)


STABLED_NIGHTS = 3                              # the most nights a stabled unit is looked for before a departure


def _from_stabled(alone: Sequence[Stay], ended: Sequence[Stay], cal: Calendar = WEEK) -> None:
    """(18 Dec 2026, the owner: no false errors) a departure no unit is linked into, where a unit of its type ended
    a diagram at the same place with no next working ('Stabld') on the night before it (before any days it stands),
    or up to STABLED_NIGHTS nights before: Attune balances stock by place, so that unit forms it. Each stabled unit
    forms one departure, the nearest night first, then one from the same road. Sets Stay.stabled and drops the
    flag; the chart still shows the two apart, as the plan has them."""
    free = list(ended)
    for a in sorted((s for s in alone if s.flag), key=lambda s: (s.first_night, s.depart.time if s.depart else 0)):
        if a.depart is None or not a.fleet or a.fleet.upper() == "MAINT":
            continue
        feeds = cal.back(a.depart.day, a.stood + 1)
        if feeds is None:
            continue
        best: Optional[Tuple[Tuple[int, bool, int], Stay]] = None
        for e in free:
            if e.loc != a.loc or e.fleet != a.fleet:
                continue
            k = 0 if e.first_night == feeds else cal.gap(e.first_night, feeds)
            if not 0 <= k <= STABLED_NIGHTS:
                continue
            rank = (k, e.plat != a.plat, -e.arrive.time)
            if best is None or rank < best[0]:
                best = (rank, e)
        if best is None:
            continue
        e = best[1]
        free.remove(e)
        a.stabled = (e.unit, e.plat, e.first_night)
        a.flag = ""


def one_platform(stays: Sequence[Stay], source: Dict[int, int]) -> None:
    """(18 Dec 2026, the owner: units that are attached stay together) units on one train take one platform or road:
    an LTP and an STP export each have their own copy of a train, so a unit of an LTP diagram and one of an STP
    diagram coupled on it could be given different platforms and be put on different berths. The later XML's (as
    _choose prefers it), else any given. source: id(End) -> the XML its diagram came from."""
    trains: Dict[Tuple, List[Tuple[Stay, End]]] = defaultdict(list)
    for s in stays:
        if s.arrive.train and len(s.arrive.coupled) > 1:
            trains[("in", s.arrive.group, s.arrive.day)].append((s, s.arrive))
        if s.depart is not None and len(s.depart.coupled) > 1:
            trains[("out", s.depart.group, s.depart.day)].append((s, s.depart))
    for members in trains.values():
        if len({e.plat for _s, e in members}) < 2:
            continue
        plat = max((e for _s, e in members), key=lambda e: (bool(e.plat), source.get(id(e), 0))).plat
        for s, e in members:
            e.plat = plat
            if e is s.arrive or (s.only == "out" and e is s.depart):
                s.plat = plat


def _dates_of(d: UnitDiagram) -> Ranges:
    """A version's dates, ((first, last),) as 'yyyy-mm-dd' ('' open)."""
    return (((d.start or "")[:10], (d.end or "")[:10]),)


def _standing_before(best: Dict[Tuple[int, str], UnitDiagram], day: int, key: str, cal: Calendar = WEEK) -> int:
    """The days a departure no unit is linked into stands berthed first: the diagrams with no moves (the unit only
    standing) whose notes lead to it, one a day before it."""
    days = 0
    named = {key}                               # (18 Dec 2026) a standing diagram can name the departure itself
    for _hop in range(6):                       # on a later day ('BI17 04+53MO' from Friday): each one counts
        prev = cal.back(day, 1 + days)
        if prev is None:
            break
        found = None
        for (d0, k0), d in best.items():
            if d0 == prev and not d.moves:
                m, _found = next_note(d.notes, prev, cal, lambda day, k: (day, k) in best,
                                      starts_at(best, d.static_loc))
                if m is not None and m.group(1) + m.group(2) in named:
                    found = k0
                    break
        if found is None:
            break
        days = days + 1
        named.add(found)
    return days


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
