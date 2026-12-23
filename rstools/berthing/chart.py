"""Putting the stays on a chart: each unit on its berth's rows, night by night, in the layout of a chosen chart.

Each row is one unit's stay: its arrival in the night's FINISH column and its departure in the next START
column, 'Berth' on any day in between. Units that arrive coupled sit on consecutive rows, front first, in
brackets, with the time on the first row; on each berth the latest arrival is at the top."""
from __future__ import annotations

import copy
import dataclasses
import datetime
from collections import defaultdict
from contextvars import ContextVar
from dataclasses import dataclass
from typing import Dict, List, Optional, Sequence, Set, Tuple, Union, cast

from .layout import NIGHTS, Block, Cell, CellAbout, DepotBlock, DepotSheet, GridSheet, Layout, drop_other, other_boxes
from .mapping import ANY, Berth, Locations
from .stays import Berthing, End, Stay, Visit
from rstools.days import DAY_NAMES
from rstools.naming import agree, plural

GX_387 = "FF0000"               # Gatwick Express 387/2: red text
SN_387 = "00B050"               # Southern 387/3: green text
FLEET_COLOURS = {"387/2": GX_387, "387/3": SN_387}
STP_FILL = "E4DFEC"             # STP trains: bold on lavender (not one of the round colours)
OTHER_COLOUR = "7F7F7F"         # other operators' units: grey text
NIGHT_ORDER = [4, 5, 6, 0, 1, 2, 3]       # the chart starts with Friday night

# spelling slips copied forward in the old charts
TEXT_FIXES = {"ATTATCH": "ATTACH", "Attatch": "Attach", "FUTHER": "FURTHER", "1s a ": "is a "}


def fix_text(text: str) -> str:
    """Chart text with the known slips corrected, and without the control characters an Excel file cannot hold
    (a chart or XML read in may carry them, e.g. '_x0001_')."""
    from rstools.fsutil import clean_cell
    for old, new in TEXT_FIXES.items():
        text = text.replace(old, new)
    return clean_cell(text)


@dataclass
class Fleet:
    """Car count, class and colour of a unit type, from the fleet table."""
    cars: Optional[int]
    cls: str
    colour: str
    suffix: str


class Units:
    def __init__(self, table=None):
        self.table = table
        self.unknown: Set[str] = set()

    def of(self, fleet: str) -> Fleet:
        if fleet.upper() == "MAINT" or not fleet:
            return Fleet(None, "MAINT", "", "")
        info = self.table.get(fleet) if self.table is not None else None
        if info is None or not info.cars:
            self.unknown.add(fleet)
        cls = fleet.split("/")[0]
        return Fleet(info.cars if info is not None else None, cls, FLEET_COLOURS.get(fleet, ""),
                     " TLK" if cls == "700" else "")

    def label(self, fleet: str, bracket: bool) -> str:
        f = self.of(fleet)
        unit = f"{f.cars} {f.cls}" if f.cars else f.cls
        return f"({unit})" if bracket else unit


def clock(sec: int, ecs: bool) -> str:
    """'02+02' for an empty move, '0500' for a passenger train (the CWN convention)."""
    from rstools.clock import clock as _clock
    return _clock(sec, "+" if ecs else "")


def _end_text(end: End) -> str:
    return ("RP" if end.rp else "") + clock(end.time, end.ecs)


@dataclass
class Placed:
    stay: Stay
    block: int                  # index in the sheet's blocks
    row: int


# the nights the chart shows: the standard week's (NIGHTS, Friday twice), or a dated chart's, night i finishing on
# its Calendar's day i (stays.Calendar); set while a chart is filled (place)
_SHOWN: ContextVar[Optional[List[datetime.date]]] = ContextVar("berthing_dated_days", default=None)
# the orders _arrange chose while a chart is filled, by the group's shape (the same group comes back each night)
_ARRANGED: ContextVar[Optional[Dict[Tuple, List[int]]]] = ContextVar("berthing_arranged", default=None)
# (5.0.21) the places' names while a chart is filled (place()), so a siding's numbered road reads 'road 2'
_NAMES: ContextVar[Optional[Dict[str, str]]] = ContextVar("berthing_place_names", default=None)


def night_list() -> List[int]:
    dated = _SHOWN.get()
    return list(NIGHTS) if dated is None else list(range(len(dated) - 1))


def _dated() -> bool:
    return _SHOWN.get() is not None


def _nights(stay: Stay) -> List[int]:
    dated = _SHOWN.get()
    if dated is not None:
        return [n for n in range(stay.first_night, stay.first_night + max(1, stay.nights)) if 0 <= n < len(dated) - 1]
    return [(stay.first_night + i) % 7 for i in range(max(1, stay.nights))]


def day_words(day: int, short: bool = False) -> str:
    """A day as the chart's notes name it: 'Monday' ('Mon'), or a dated chart's 'Monday 07/06' ('Mon 07/06')."""
    dated = _SHOWN.get()
    if dated is not None and 0 <= day < len(dated):
        return f"{dated[day]:%a %d/%m}" if short else f"{dated[day]:%A %d/%m}"
    return DAY_NAMES[day % 7][:3] if short else DAY_NAMES[day % 7]


def _order(night: int) -> int:
    return night if _dated() else NIGHT_ORDER.index(night)


def _pairs(night: int) -> List[int]:
    """The column pairs that show a night (Friday is shown twice: first and last)."""
    return [p for p, n in enumerate(night_list()) if n == night]


def _formations(stays: Sequence[Stay]) -> List[List[Stay]]:
    """Stays grouped into the units that stand coupled: those that arrive on the same train, and those that leave
    on the same train (units that come in apart and go out together stand next to each other, so the chart shows
    no gap between them). Each group is in train order, front first: the order they leave in where they leave
    together, else the order they came in."""
    parent = list(range(len(stays)))

    def root(i: int) -> int:
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i
    first: Dict[Tuple, int] = {}
    for i, s in enumerate(stays):
        keys = []
        if len(s.arrive.coupled) > 1:
            keys.append(("in", s.arrive.group, s.first_night))
        if s.depart is not None and len(s.depart.coupled) > 1:
            keys.append(("out", s.depart.group, s.depart.day))
        for k in keys:
            if k in first:
                parent[root(i)] = root(first[k])
            else:
                first[k] = i
    groups: Dict[int, List[Stay]] = defaultdict(list)
    for i, s in enumerate(stays):
        groups[root(i)].append(s)
    out = []
    for members in groups.values():
        out_groups = {(s.depart.group, s.depart.day) for s in members if s.depart is not None}
        one_out = members[0].depart
        if len(out_groups) == 1 and all(s.depart is not None for s in members) and one_out is not None \
                and len(one_out.coupled) > 1:
            order = one_out.coupled
            members.sort(key=lambda s: order.index(s.depart.unit) if s.depart is not None and
                         s.depart.unit in order else len(order))
        else:
            members.sort(key=lambda s: (-s.arrive.time, s.arrive.coupled.index(s.unit)
                                        if s.unit in s.arrive.coupled else 0))
        out.append((members[0], _arrange(members)))
    out.sort(key=lambda g: (_order(g[0].first_night), -g[0].arrive.time, g[0].unit))   # (where it was before)
    return [g for _first, g in out]


def _trains(members: Sequence[Stay]) -> List[List[int]]:
    """The trains of a group of stays that more than one of them is on, each as the stays' places in `members`, front
    first: the trains they come in on (where the chart shows the arrival) and those they leave on."""
    def front(end: End, unit: str) -> int:
        return end.coupled.index(unit) if unit in end.coupled else len(end.coupled)
    ins: Dict[Tuple, List[int]] = defaultdict(list)
    outs: Dict[Tuple, List[int]] = defaultdict(list)
    for i, s in enumerate(members):
        if s.arrive.train and s.only != "out" and len(s.arrive.coupled) > 1:
            ins[(s.arrive.group, s.first_night)].append(i)
        if s.depart is not None and len(s.depart.coupled) > 1:
            outs[(s.depart.group, s.depart.day)].append(i)
    out = [sorted(v, key=lambda i: front(members[i].arrive, members[i].unit)) for v in ins.values() if len(v) > 1]
    out += [sorted(v, key=lambda i: front(cast(End, members[i].depart), cast(End, members[i].depart).unit))
            for v in outs.values() if len(v) > 1]
    return out


def _fit(rows: Sequence[int], trains: Sequence[Sequence[int]]) -> Tuple[int, int]:
    """How well rows keep the trains together: (trains whose units are on consecutive rows, of those, trains
    whose units are front first, top down)."""
    together = front = 0
    for t in trains:
        got = [rows[i] for i in t]
        if len(set(got)) == len(got) and max(got) - min(got) == len(got) - 1:
            together += 1
            front += got == sorted(got)
    return together, front


def _arrange(members: List[Stay]) -> List[Stay]:
    """A group's stays in the order that keeps each train's units on consecutive rows, front first (18 Dec 2026,
    the owner: units that are attached stay together). Where units come in on one train and leave on others (two
    units in, one leaving with a third that came in apart), the order by arrival alone could put another unit
    between a departing train's units. The order given is kept where it already keeps every train together, front
    first; else the closest order that keeps the most together (groups of up to 7 units are tried every way)."""
    trains = _trains(members)
    if len(members) < 3 or len(trains) < 2:
        return members
    best = _fit(_rows(members, trains), trains)
    if best == (len(trains), len(trains)):
        return members
    memo = _ARRANGED.get()
    shape = _shape(members)
    if memo is not None and shape in memo:
        return [members[i] for i in memo[shape]]
    order = _arrange_big(members, trains, best) if len(members) > 7 else _arrange_all(members, trains, best)
    if memo is not None:
        memo[shape] = order
    return [members[i] for i in order]


def _shape(members: Sequence[Stay]) -> Tuple:
    """What _arrange's choice for a group depends on, the same for the group on each night it comes back."""
    base = members[0].first_night

    def day(n: int) -> int:
        return n - base if _dated() else (n - base) % 7
    return tuple((s.unit, s.only, s.stood, s.joins, s.nights, day(s.first_night), s.arrive.group,
                  tuple(s.arrive.coupled), bool(s.arrive.train), None if s.depart is None else
                  (s.depart.group, s.depart.unit, tuple(s.depart.coupled), day(s.depart.day))) for s in members)


def _arrange_all(members: List[Stay], trains: List[List[int]], fit: Tuple[int, int]) -> List[int]:
    """_arrange for a group of up to 7 units: every order tried, the first that keeps every train together and
    front first taken, else the one closest to the order given of those that keep the most together."""
    import itertools
    perfect = (len(trains), len(trains))
    choice: Tuple[Tuple[int, int, int], Sequence[int]] = ((*fit, 0), range(len(members)))
    for perm in itertools.permutations(range(len(members))):
        rows = _rows([members[i] for i in perm], [[perm.index(i) for i in t] for t in trains])
        at = [0] * len(members)
        for k, i in enumerate(perm):
            at[i] = rows[k]
        got = _fit(at, trains)
        score = (*got, -sum(abs(k - i) for k, i in enumerate(perm)))
        if score > choice[0]:
            choice = (score, perm)
            if got == perfect:
                break
    return list(choice[1])


def place(layout: Layout, berthing: Berthing, locations: Locations, units: Units,
          warnings: List[str], fleets: Optional[Set[str]] = None, names: Optional[Dict[str, str]] = None,
          maint: bool = False) -> Layout:
    """A copy of the layout with every sheet filled from the stays (_place); a dated chart's (berthing.cal) with a
    pair of columns for each of its nights. maint: show MAINT diagrams' units too (left off by default)."""
    token = _SHOWN.set(list(berthing.cal.dates) if berthing.cal is not None else None)
    arranged = _ARRANGED.set({})
    named = _NAMES.set(dict(names or {}))
    try:
        return _place(layout, berthing, locations, units, warnings, fleets, names, maint)
    finally:
        _SHOWN.reset(token)
        _ARRANGED.reset(arranged)
        _NAMES.reset(named)


def _place(layout: Layout, berthing: Berthing, locations: Locations, units: Units,
           warnings: List[str], fleets: Optional[Set[str]] = None, names: Optional[Dict[str, str]] = None,
           maint: bool = False) -> Layout:
    """A copy of the layout with every sheet filled from the stays (any units already on it are replaced).
    `fleets`: only units of these types (a TLGN chart); None for every type. The departures shown with no unit
    linked into them are added to berthing.notes, each place named from `names` (TIPLOC -> name). maint: MAINT
    diagrams' units too (18 Dec 2026, the owner: not shown unless asked for)."""
    out = copy.deepcopy(layout)
    by_loc: Dict[str, List[Stay]] = defaultdict(list)

    def shown_type(s: Stay) -> bool:
        if s.fleet.upper() == "MAINT":
            return maint
        return fleets is None or s.fleet in fleets or bool(s.other)
    charted = [s for s in berthing.stays if shown_type(s)]
    charted = [part for s in charted for part in split_ends(s)]
    charted += [s for s in berthing.alone if shown_type(s)]     # every departure as planned
    for s in charted:
        by_loc[s.loc].append(s)
    portions = _portions(berthing.stays)
    no_location = []
    placed_locs: Set[str] = set()
    for sheet in out.sheets:
        if isinstance(sheet, DepotSheet):
            _fill_depot(sheet, locations, berthing, units, warnings)
            continue
        had, small = other_boxes(sheet), any(b.box for b in sheet.blocks)
        drop_other(sheet)                       # (a chart read back: made again below for the units that need them)
        berths: List[Optional[Berth]] = [locations.berth(sheet.name, b.label) for b in sheet.blocks]
        no_location += [f"{sheet.name}: {b.label}" for b, br in zip(sheet.blocks, berths)
                        if br is None or not br.tiploc]
        for blk in sheet.blocks:
            blk.units = {}
        tiplocs = {br.tiploc for br in berths if br is not None and br.tiploc}
        placed_locs |= tiplocs
        pools: Dict[Tuple[str, Tuple[str, ...]], List[int]] = defaultdict(list)
        for i, br in enumerate(berths):
            if br is not None and br.tiploc:
                pools[(br.tiploc, br.codes)].append(i)
        wanted: Dict[Tuple[str, Tuple[str, ...]], List[Stay]] = defaultdict(list)
        other: Dict[Tuple[str, str], List[Stay]] = defaultdict(list)
        for loc in sorted(tiplocs):
            for s in by_loc.get(loc, []):
                exact = [k for k in pools if k[0] == loc and ANY not in k[1] and s.plat in k[1]]
                wild = [k for k in pools if k[0] == loc and ANY in k[1]]
                roads = [k for k in pools if k[0] == loc]
                if exact or wild:
                    wanted[(exact or wild)[0]].append(s)
                elif not s.plat and roads:              # no road in the XML: the location's berths in turn
                    every = (loc, ("",))
                    pools[every] = sorted({i for k in roads for i in pools[k]})
                    wanted[every].append(s)
                else:
                    other[(loc, s.plat)].append(s)
        for key, stays in wanted.items():
            _assign(sheet, pools[key], stays, units, portions)
        for (loc, plat), stays in sorted(other.items()):
            blk = Block(f"Other – {loc} {'platform/road ' + plat if plat else '(no platform)'}",
                        section=max([b.section for b in sheet.blocks] + [-1]) + 1)   # its own place, at the bottom
            blk.box = had.get(blk.label, 1 if small else 0)     # (as tall as on the chart read back)
            sheet.blocks.append(blk)
            sheet.sections = list(sheet.sections) + [blk.label]
            _assign(sheet, [len(sheet.blocks) - 1], stays, units, portions)
            warnings.append(f"{sheet.name}: {plural(len(stays), 'unit')} {agree(len(stays), 'berths', 'berth')} at "
                            f"{loc} "
                            f"{'platform/road ' + plat if plat else 'with no platform in the XML'}, which is not a "
                            f"berth on this sheet; {agree(len(stays), 'it is', 'they are')} listed at the bottom of "
                            "the sheet. Add the berth to the "
                            "chart or to the berth list.")
    shown = [s for s in charted if s.loc in placed_locs and _nights(s)]    # (a dated chart's morning after: not shown)
    open_ended = sum(1 for s in shown if s.depart is None and not s.only)
    moved = sum(1 for s in shown if s.only == "in")
    alone = sum(1 for s in shown if s.only == "out" and not s.arrive.train and not s.explained)
    if moved:
        warnings.append(f"{plural(moved, 'unit')} on the chart {agree(moved, 'leaves', 'leave')} from another road "
                        f"than the one {agree(moved, 'it', 'they')} berthed on, as Attune's notes plan it: each "
                        "arrival is shown on its own road and each departure on the road it leaves from, both filled "
                        "light orange.")
    if alone:
        lines = sorted((f"{(names or {}).get(s.loc, s.loc)}{', ' + _road(s.loc, s.plat) if s.plat else ''}, "
                        f"{day_words(s.depart.day)}: {s.unit} ({s.fleet}) leaves at "
                        f"{s.depart.time % 86400 // 3600:02d}:{s.depart.time % 3600 // 60:02d} "
                        f"on {s.depart.train}, but no unit is linked into it: no diagram's next-day working in "
                        "Attune's notes leads to it.")
                       for s in shown if s.only == "out" and not s.arrive.train and s.depart is not None
                       and not s.explained)
        berthing.notes.extend(["Departures no unit is linked into:"] + list(dict.fromkeys(lines)))
        warnings.append(f"{plural(alone, 'departure')} on the chart {agree(alone, 'has', 'have')} no unit linked "
                        f"into {agree(alone, 'it', 'them')} in Attune's notes: each is shown on the road it leaves "
                        "from, filled light orange and listed in the Notes.")
    stabled = [(s, s.depart) for s in shown if s.only == "out" and not s.arrive.train and s.depart is not None
               and s.stabled]
    if stabled:
        lines = sorted(f"{(names or {}).get(s.loc, s.loc)}{', ' + _road(s.loc, s.plat) if s.plat else ''}, "
                       f"{day_words(d.day)}: {s.unit} ({s.fleet}) leaves on {d.train}. {stabled_words(s)}"
                       for s, d in stabled if d is not None)
        berthing.notes.extend(["Departures formed by a unit stabled there:"] + list(dict.fromkeys(lines)))
        n = len(stabled)
        warnings.append(f"{plural(n, 'departure')} on the chart {agree(n, 'has', 'have')} no unit linked into "
                        f"{agree(n, 'it', 'them')} in Attune's notes, but a unit of {agree(n, 'its', 'their')} type "
                        "stabled at the same place before it ('Stabld') and can form it: not filled, listed in the "
                        "Notes.")
    if open_ended:
        warnings.append(f"{plural(open_ended, 'unit')} on the chart {agree(open_ended, 'ends', 'end')} a diagram "
                        "without a next-day working in the XML "
                        f"(e.g. 'Stabld'), so only {agree(open_ended, 'its', 'their')} arrival is shown.")
    if no_location:
        n = len(no_location)
        warnings.append(f"{plural(n, 'berth')} {agree(n, 'has', 'have')} no XML location in the berth list, so "
                        f"{agree(n, 'it is', 'they are')} left empty (e.g. {', '.join(no_location[:5])}). Add "
                        f"{agree(n, 'it', 'them')} in Settings > Berthing locations.")
    if units.unknown:
        warnings.append("No car count in the fleet data for " + ", ".join(sorted(units.unknown)) + "; only the class "
                        "is shown. Add it in Settings > Fleet data.")
    return out


def split_ends(s: Stay) -> List[Stay]:
    """A stay as the chart shows it (4.45.1): as it is, or, where Attune's next-day working leaves from another
    road or location than the unit berthed on, its arrival on its own road and its departure on the road it leaves
    from, so each end is where the plan puts it."""
    d = s.depart
    if d is None or s.only or not d.loc or (d.loc == s.loc and (not d.plat or not s.plat or d.plat == s.plat)):
        return [s]
    flag = s.flag or (f"Berthed on {_road(s.loc, s.plat)}, but {d.train} leaves from {_road(d.loc, d.plat)}.")
    stays_in = dataclasses.replace(s, depart=None, noted=d, only="in", flag=flag, marks=(s.marks[0], ""),
                                   marks_change=(s.marks_change[0], False), marks_rule=(s.marks_rule[0], False))
    before = max(d.day - 1, 0) if _dated() else (d.day - 1) % 7
    out = dataclasses.replace(s, loc=d.loc, plat=d.plat, first_night=before, nights=1, only="out", flag=flag,
                              marks=("", s.marks[1]), marks_change=(False, s.marks_change[1]),
                              marks_rule=(False, s.marks_rule[1]))
    return [stays_in, out]


def _road(loc: str, plat: str) -> str:
    from .nextday import road_words
    return road_words(plat, (_NAMES.get() or {}).get(loc, "")) if plat else loc


Portions = Dict[Tuple[Tuple[int, str], int], List[Tuple[str, str]]]


def _portions(stays: Sequence[Stay]) -> Portions:
    """Each departing train's units and where each one's portion goes, front first: (group, day) -> [(unit,
    TIPLOC)], for the hover notes (a train that divides goes to more than one place)."""
    out: Portions = defaultdict(list)
    for s in stays:
        d = s.depart
        if d is not None:
            out[(d.group, d.day)].append((d.unit, d.place))
    for (group, day), got in out.items():
        order = next((s.depart.coupled for s in stays if s.depart is not None and s.depart.group == group
                      and s.depart.day == day and s.depart.coupled), [])
        got.sort(key=lambda u: order.index(u[0]) if u[0] in order else len(order))
    return out


def about(s: Stay, portions: Optional[Portions] = None, leaving: bool = False) -> CellAbout:
    """What a stay's cells can show in their hover notes (4.37.26). leaving: the cell of the train out (18 Dec
    2026, the owner): it names the units on that train and the diagram the unit came in on ('Previous day BI109'),
    not its own diagram as the next day's."""
    a, d = s.arrive, s.depart or s.noted     # (the arrival half of a road change: its departure for the note)
    goes: Tuple[Tuple[str, str, int, str], ...] = ()
    if d is not None:
        ways = (portions or {}).get((d.group, d.day)) or [(d.unit, d.place)]
        goes = tuple((d.train, place, d.time, unit) for unit, place in ways)
    came = (a.train, a.place, a.time) if a.train else None      # (a departure no unit is linked into: none)
    issue = s.flag
    if not issue and d is not None and s.before >= 0:
        issue = (f"Leaves on {d.train}. The XML has no diagrams for {day_words(s.before)}, so the unit that comes "
                 "in is not known.")
    elif not issue and d is not None and s.fed:
        issue = f"Leaves on {d.train}, formed by {s.fed[0]} ({version_dates(s.fed[1])})."
    elif not issue and d is not None and s.stabled:
        issue = f"Leaves on {d.train}. {stabled_words(s)}"
    dates = tuple(f"{key}: {version_dates(r)}" for key, r in s.versions)
    if leaving and d is not None and d.unit:
        prev = ""
        if a.train:                             # (no unit came: no previous day)
            prev = s.unit if d.day - a.day in (1, -6) else f"{s.unit} ({day_words(a.day, True)})"
        return CellAbout(tuple(d.coupled) if len(d.coupled) > 1 else (d.unit,), s.acts, came, goes, prev=prev,
                         issue=issue, dates=dates)
    nxt = ""
    if d is not None and d.unit:
        nxt = f"{d.unit} ({day_words(d.day, True)})" if s.berths_next else d.unit
    return CellAbout(tuple(a.coupled) if len(a.coupled) > 1 else (s.unit,), s.acts, came, goes,
                     next=nxt if a.train else "", berths=s.berths_next, issue=issue,   # (no unit came: no next)
                     dates=dates)


def stabled_words(s: Stay) -> str:
    """Why a departure no unit is linked into is not flagged: the unit stabled there that forms it (Stay.stabled)."""
    if s.stabled is None:
        return ""
    unit, plat, night = s.stabled
    where = f" on {_road(s.loc, plat)}" if plat else ""
    return (f"No unit is linked into it in Attune's notes, but {unit} ({s.fleet}) ends here{where} on "
            f"{day_words(night)} night with no next working ('Stabld'), so it can form it.")


def version_dates(ranges) -> str:
    """A diagram number's dates for a hover note: '18/05/27 to 13/07/27 and 31/08/27 to 07/12/27'."""
    def short(iso: str) -> str:
        return f"{iso[8:10]}/{iso[5:7]}/{iso[2:4]}" if len(iso) >= 10 else ""
    parts = [f"{short(a)} to {short(b)}" if a and b and a != b else short(a) if a and a == b
             else f"from {short(a)}" if a else f"to {short(b)}" if b else "every date" for a, b in ranges]
    return " and ".join(parts) if len(parts) < 3 else ", ".join(parts[:-1]) + " and " + parts[-1]


def _assign(sheet: GridSheet, blocks: List[int], stays: List[Stay], units: Units,
            portions: Optional[Portions] = None):
    """Give each unit a row on one of the berths (a pool shares rows when the XML gives no road)."""
    taken: Dict[Tuple[int, int], Set[int]] = defaultdict(set)      # (block, row) -> nights used
    placed: List[Placed] = []
    # (17 Dec 2026, the owner: no gap) a departure no unit is linked into, standing no days first, goes in the
    # empty START cell of a unit on the same road that night with no next working, not on a row of its own; it
    # keeps its fill and note, so the missing link is still shown
    # one that stands there first (Berth) goes on from the START cell after that unit's arrival, its own cells
    # unbracketed: it is berthed, not part of the train that comes in (the owner)
    stays = _same_berth(stays)
    gaps = [s for s in stays if s.only == "out" and not s.arrive.train and s.depart is not None]
    stays = [s for s in stays if not any(s is g for g in gaps)]
    homes: Dict[int, List[Placed]] = {}         # id(stay) -> the rows of its group
    for members in _formations(stays):
        _put(members, blocks, taken, placed, homes)
    # (18 Dec 2026, the owner: units that are attached stay together) the departures no unit is linked into that
    # leave on one train go together, beside the train's other units where those are on the chart
    trains: Dict[Union[Tuple, int], List[Stay]] = {}
    for g in sorted(gaps, key=lambda g: (_order(g.first_night), g.depart.time if g.depart else 0, g.unit)):
        d = cast(End, g.depart)
        trains.setdefault((d.group, d.day) if len(d.coupled) > 1 else id(g), []).append(g)
    # each group with such departures: all of them beside it, or the group placed again with them
    beside: Dict[int, List[Tuple[Union[Tuple, int], List[Stay]]]] = defaultdict(list)
    forms: Dict[int, List[Placed]] = {}
    alone: List[List[Stay]] = []
    for k, group in trains.items():
        group.sort(key=_front_out)
        partners = _partners(k, placed)
        if partners:
            home = homes[id(partners[0].stay)]
            beside[id(home)].append((k, group))
            forms[id(home)] = home
        else:
            alone.append(group)
    for f, groups in beside.items():
        kept = len(placed)
        if all(_beside(group, _partners(k, placed), taken, placed) for k, group in groups):
            continue
        gone = {id(p) for p in forms[f]}         # (no room beside it: the group again, with them)
        placed[:] = [p for p in placed[:kept] if id(p) not in gone]
        taken.clear()
        for p in placed:
            taken[(p.block, p.row)] |= set(_nights(p.stay))
        for members in _formations([p.stay for p in forms[f]] + [g for _k, group in groups for g in group]):
            _put(members, blocks, taken, placed, homes)
    for group in alone:
        if len(group) > 1:
            if not _gap_run(group, blocks, taken, placed):
                for members in _formations(group):
                    _put(members, blocks, taken, placed, homes)
            continue
        g = group[0]
        night = g.first_night - 1 if g.stood else g.first_night
        night = night % 7 if not _dated() else night
        spot = _gap_for(night, placed, blocks, set(_nights(g)) if g.stood else set()) if night >= 0 else None
        if spot is not None:
            taken[spot] |= set(_nights(g))
            if g.stood:
                g = dataclasses.replace(g, first_night=night, nights=g.nights + 1, joins=True)
            placed.append(Placed(g, *spot))
            continue
        for b in blocks:
            free = next((r for r in range(400) if not taken[(b, r)] & set(_nights(g))), None)
            if free is not None:
                taken[(b, free)] |= set(_nights(g))
                placed.append(Placed(g, b, free))
                break
    for p in placed:
        _write_stay(sheet.blocks[p.block], p, units, placed, portions)


def _put(members: Sequence[Stay], blocks: Sequence[int], taken: Dict[Tuple[int, int], Set[int]],
         placed: List[Placed], homes: Dict[int, List[Placed]]) -> None:
    """A group's rows: the first place on the berths with a row free for each, the group's rows consecutive."""
    offsets = _rows(members)
    rows = max(offsets) + 1
    spans: List[Set[int]] = [set() for _ in range(rows)]         # each of the group's rows: its nights
    for s, o in zip(members, offsets):
        spans[o] |= set(_nights(s))
    for b in blocks:
        for row in range(400):
            if all(not (taken[(b, row + i)] & spans[i]) for i in range(rows)):
                for i in range(rows):
                    taken[(b, row + i)] |= spans[i]
                mine = [Placed(s, b, row + o) for s, o in zip(members, offsets)]
                placed.extend(mine)
                for p in mine:
                    homes[id(p.stay)] = mine
                return


def _front_out(s: Stay) -> int:
    """A unit's place on the train it leaves on, front first."""
    d = s.depart
    return d.coupled.index(d.unit) if d is not None and d.unit in d.coupled else 99


def _partners(k: Union[Tuple, int], placed: Sequence[Placed]) -> List[Placed]:
    """The units already on the chart that leave on train k ((group, day); none for a unit leaving on its own)."""
    if not isinstance(k, tuple):
        return []
    return [p for p in placed if p.stay.depart is not None and (p.stay.depart.group, p.stay.depart.day) == k]


def _room(g: Stay, b: int, r: int, taken: Dict[Tuple[int, int], Set[int]], placed: Sequence[Placed],
          gap_only: bool = False) -> Optional[Stay]:
    """A departure no unit is linked into, as it goes on row r of block b, if it can: the row free on its nights,
    or the empty START cell of a unit there with no next working (_gap_for); None when it cannot."""
    if r < 0:
        return None
    nights = set(_nights(g))
    if not gap_only and not taken[(b, r)] & nights:
        return g
    night = g.first_night - 1 if g.stood else g.first_night
    night = night % 7 if not _dated() else night
    if night < 0:
        return None
    here = [p for p in placed if p.block == b and p.row == r]
    host = [p for p in here if p.stay.depart is None and not p.stay.only and p.stay.arrive.train
            and _nights(p.stay)[-1:] == [night]]
    if not host or any(q.stay is not host[0].stay and night in _nights(q.stay) and (night, 1) in _cells(q.stay)
                       for q in here):
        return None
    if g.stood:
        if any(nights & set(_nights(q.stay)) for q in here):
            return None
        return dataclasses.replace(g, first_night=night, nights=g.nights + 1, joins=True)
    return g


def _beside(group: Sequence[Stay], partners: Sequence[Placed], taken: Dict[Tuple[int, int], Set[int]],
            placed: List[Placed]) -> bool:
    """Departures no unit is linked into put on the rows next to the other units of the train they leave on (above
    those in front of them, below those behind), in an empty START cell or a row free then. False when there is no
    room there (nothing placed)."""
    if not partners or len({p.block for p in partners}) != 1:
        return False
    b = partners[0].block
    rows = sorted({p.row for p in partners})
    if rows[-1] - rows[0] != len(rows) - 1:
        return False
    lead = min(_front_out(p.stay) for p in partners)
    ahead = [g for g in group if _front_out(g) < lead]
    behind = [g for g in group if _front_out(g) >= lead]
    for up, down in ((ahead, behind), ([], list(group)), (list(group), [])):
        spots = [(g, rows[0] - len(up) + i) for i, g in enumerate(up)] + \
                [(g, rows[-1] + 1 + i) for i, g in enumerate(down)]
        fits = [_room(g, b, r, taken, placed) for g, r in spots]
        if all(f is not None for f in fits):
            for (_g, r), f in zip(spots, fits):
                taken[(b, r)] |= set(_nights(cast(Stay, f)))
                placed.append(Placed(cast(Stay, f), b, r))
            return True
    return False


def _arrange_big(members: List[Stay], trains: List[List[int]], fit: Tuple[int, int]) -> List[int]:
    """_arrange for a group of more than 7 units: orders built a unit at a time, the units of a train begun taken
    first, front first, and an order dropped once it parts more trains than the best so far (a bounded search)."""
    n = len(members)
    sets = [set(t) for t in trains]
    rank = {i: t.index(i) for t in trains for i in t}
    best: List[object] = [list(range(n)), (*fit, 0)]
    order: List[int] = []
    count = [0] * len(sets)
    broken = [False] * len(sets)
    budget = [20000]

    def worst() -> int:
        return len(sets) - cast(Tuple[int, int, int], best[1])[0]

    def go() -> None:
        budget[0] -= 1
        if budget[0] < 0 or sum(broken) > worst():
            return
        if len(order) == n:
            rows = _rows([members[i] for i in order], [[order.index(i) for i in t] for t in trains])
            at = [0] * n
            for k, i in enumerate(order):
                at[i] = rows[k]
            score = (*_fit(at, trains), -sum(abs(k - i) for k, i in enumerate(order)))
            if score > cast(Tuple[int, int, int], best[1]):
                best[0], best[1] = list(order), score
            return
        started = [j for j, t in enumerate(sets) if 0 < count[j] < len(t)]
        left = [i for i in range(n) if i not in order]
        left.sort(key=lambda i: (not any(i in sets[j] for j in started), rank.get(i, 0), i))
        for i in left:
            undo = [j for j in started if i not in sets[j] and not broken[j]]
            for j in undo:
                broken[j] = True
            mine = [j for j, t in enumerate(sets) if i in t]
            for j in mine:
                count[j] += 1
            order.append(i)
            go()
            order.pop()
            for j in mine:
                count[j] -= 1
            for j in undo:
                broken[j] = False
    go()
    return cast(List[int], best[0])


def _gap_run(group: Sequence[Stay], blocks: Sequence[int], taken: Dict[Tuple[int, int], Set[int]],
             placed: List[Placed]) -> bool:
    """Departures no unit is linked into that leave on one train, put on consecutive rows, front first, in the
    empty START cells of units with no next working: each in one where it can be, else at least one with the rest
    on rows free then (the first such rows in block order). False when there are none."""
    for gap_only in (True, False):
        for b in blocks:
            for top in sorted({p.row for p in placed if p.block == b}):
                spots = range(top, top + len(group))
                fits = [_room(g, b, r, taken, placed, gap_only) for g, r in zip(group, spots)]
                if any(f is None for f in fits) or not any(taken[(b, r)] & set(_nights(g))
                                                         for g, r in zip(group, spots)):
                    continue
                for r, f in zip(spots, fits):
                    taken[(b, r)] |= set(_nights(cast(Stay, f)))
                    placed.append(Placed(cast(Stay, f), b, r))
                return True
    return False


def _same_berth(stays: Sequence[Stay]) -> List[Stay]:
    """A unit that Attune has leaving from another road than it berthed on, where both roads are this berth's
    (platform 3 and 3F): one row again, as the unit does not move on the chart (17 Dec 2026, no gap); the cell
    keeps its light orange fill and note."""
    def key(s: Stay) -> Tuple:
        return (s.unit, s.arrive.group, s.arrive.day, s.arrive.time)
    halves = {key(s): s for s in stays if s.only == "in" and s.noted is not None}
    joined: Dict[Tuple, Stay] = {}
    for s in stays:
        if s.only == "out" and s.arrive.train and key(s) in halves and key(s) not in joined:
            i = halves[key(s)]
            joined[key(s)] = dataclasses.replace(i, depart=i.noted, noted=None, only="", marks=(i.marks[0], s.marks[1]),
                                                 marks_change=(i.marks_change[0], s.marks_change[1]),
                                                 marks_rule=(i.marks_rule[0], s.marks_rule[1]))
    out: List[Stay] = []
    for s in stays:
        if key(s) in joined and (s.only == "in" and s.noted is not None or s.only == "out" and s.arrive.train):
            if s.only == "in":
                out.append(joined[key(s)])
            continue
        out.append(s)
    return out


def _gap_for(night: int, placed: Sequence[Placed], blocks: Sequence[int], free: Set[int]) -> Optional[Tuple[int, int]]:
    """The (block, row) of a unit whose START cell on `night` is empty: it berths there that night and has no next
    working (nor another departure put in its gap already), and nothing else is on the row on the `free` nights;
    the first in block order."""
    for b in blocks:
        for p in sorted((p for p in placed if p.block == b), key=lambda p: p.row):
            s = p.stay
            if s.depart is not None or s.only or not s.arrive.train or _nights(s)[-1:] != [night]:
                continue
            if any(q.block == b and q.row == p.row and q.stay is not s and night in _nights(q.stay)
                   and (night, 1) in _cells(q.stay) for q in placed):
                continue                        # (the cell is already someone's)
            if not any(q.block == b and q.row == p.row and free & set(_nights(q.stay)) for q in placed):
                return b, p.row
            # the row is another unit's on the nights it stands: where a unit of the same train leaves that
            # morning from a row free then, the two swap rows (the owner: the one leaving above, the berthed one
            # going on below it)
            for q in placed:
                o = q.stay
                if (q.block != b or q is p or o.only or o.depart is None or o.first_night != s.first_night
                        or o.arrive.group != s.arrive.group or _nights(o)[-1:] != [night]
                        or len(o.depart.coupled) > 1):     # (18 Dec 2026: it would part the train it leaves on)
                    continue
                # (the row it leaves must be free that night for the unit leaving; its own on the nights it stands)
                if any(r.block == b and r is not p and r is not q and (
                        (r.row == q.row and ({night} | free) & set(_nights(r.stay)))
                        or (r.row == p.row and night in _nights(r.stay))) for r in placed):
                    continue
                p.row, q.row = q.row, p.row
                return b, p.row
    return None


def _cells(s: Stay) -> Set[Tuple[int, int]]:
    """The cells a stay fills on its row, as _write_stay fills them: (night, 0) its arrival or berth cell, (night,
    1) its departure or berth cell."""
    nights = _nights(s)
    out: Set[Tuple[int, int]] = set()
    for n in nights:
        if not (s.only == "out" and n == s.first_night and (not s.stood or s.joins)):
            out.add((n, 0))
        if n != nights[-1] or s.depart is not None:
            out.add((n, 1))
    return out


def _offsets(members: Sequence[Stay], near: bool = False) -> List[int]:
    """Each unit's row within its group, front first (17 Dec 2026, the owner: no gap between a train's portions):
    a unit shares a row with one before it when their cells do not meet, as when the unit that came in on that row
    leaves from another road and the one that goes out in its place has no arrival here. Units that arrive or leave
    together never share, as they fill the same cells. near: only with the row just above it."""
    used: List[Set[Tuple[int, int]]] = []
    out = []
    for s in members:
        mine = _cells(s)
        row = next((r for r, have in enumerate(used) if not have & mine and (not near or r == len(used) - 1)),
                   len(used))
        if row == len(used):
            used.append(set())
        used[row] |= mine
        out.append(row)
    return out


def _rows(members: Sequence[Stay], trains: Optional[List[List[int]]] = None) -> List[int]:
    """The rows _offsets gives a group, or (18 Dec 2026) where sharing an earlier row would take a unit away from
    the other units of its train, sharing only the row just above it."""
    rows = _offsets(members)
    trains = _trains(members) if trains is None else trains
    if not trains or _fit(rows, trains) == (len(trains), len(trains)):
        return rows
    near = _offsets(members, near=True)
    return near if _fit(near, trains) > _fit(rows, trains) else rows


FLAG_FILL = "FCE4D6"                    # light orange: a next-day working that does not work at the berth


def _write_stay(blk: Block, p: Placed, units: Units, placed: List[Placed], portions: Optional[Portions] = None):
    s = p.stay
    told = about(s, portions)
    told_out = about(s, portions, leaving=True)     # (the train out's cell)
    leaving: Set[int] = set()
    row = blk.units.setdefault(p.row, [None] * (2 * len(night_list())))
    had = list(row)                     # (another unit of its train may share the row: _offsets)
    blk.height = max(blk.height, p.row + 1)
    if s.other:
        colour, suffix = OTHER_COLOUR, ""
    else:
        colour, suffix = units.of(s.fleet).colour, units.of(s.fleet).suffix

    def unit(end: Optional[End], bracket: bool) -> str:
        """The unit type, or for another operator's train with none known, its headcode."""
        if s.by_headcode:
            return ((end or s.arrive).train or s.unit)[:4]
        return units.label(s.fleet, bracket)
    coupled_in = len(s.arrive.coupled) > 1
    # the time goes on the first row of a coupled group (the group's other units show the unit only)
    first_in = not coupled_in or not any(q.stay.arrive.group == s.arrive.group and q.block == p.block
                                         and q.stay.first_night == s.first_night and q.row < p.row for q in placed)
    d = s.depart
    coupled_out = d is not None and len(d.coupled) > 1
    first_out = d is None or not coupled_out or not any(
        q.stay.depart is not None and q.stay.depart.group == d.group and q.stay.depart.day == d.day
        and q.block == p.block and q.row < p.row for q in placed)
    nights = _nights(s)
    for n in nights:
        for pair in _pairs(n):
            fin, sta = 2 * pair, 2 * pair + 1
            if s.only == "out" and n == s.first_night and (not s.stood or s.joins):
                pass                            # (the departure only: its arrival is on another road, or none, or
                #                                  the unit's whose row it goes on)
            elif s.only == "out" and n == s.first_night:
                row[fin] = Cell(unit(d, False) + " Berth", colour)      # (it stands there all that day first)
            elif n == s.first_night:
                tail = f" {clock(s.arrive.time, s.arrive.ecs)}{suffix}"
                row[fin] = Cell(unit(s.arrive, coupled_in) + (tail if first_in else ""), colour, s.arrive.stp,
                                s.marks[0] or (STP_FILL if s.arrive.stp else ""), pad="" if first_in else tail,
                                changed=bool(s.marks[0]) and s.marks_change[0],
                                rule=bool(s.marks[0]) and s.marks_rule[0])
            else:
                row[fin] = Cell(unit(s.arrive, coupled_in) + (" Berth" if first_in else ""), colour,
                                pad="" if first_in else " Berth")
            if n == nights[-1]:
                # Friday night is shown twice (pairs 0 and 7): a stay that began before Saturday and leaves after
                # Friday night is shown leaving once, in the second Friday pair, not also in the week-opening one
                # (a berthed unit put on the row of the one it stood behind leaves in both, as it did on its own)
                if d is not None and not (not _dated() and n == 4 and s.first_night != 4 and pair == 0
                                          and not s.joins):
                    text = unit(d, coupled_out) + (f" {_end_text(d)}{suffix}" if first_out else "")
                    row[sta] = Cell(text, colour, d.stp, s.marks[1] or (STP_FILL if d.stp else ""),
                                    changed=bool(s.marks[1]) and s.marks_change[1],
                                    rule=bool(s.marks[1]) and s.marks_rule[1])
                    leaving.add(sta)
            else:
                row[sta] = Cell(unit(s.arrive, coupled_in) + (" Berth" if first_in else ""), colour)
    for n in nights:
        for pair in _pairs(n):
            for i in (2 * pair, 2 * pair + 1):
                cell = row[i]
                if cell is not None and cell is not had[i]:
                    cell.about = told_out if i in leaving else told
    if s.flag:
        for i, cell in enumerate(row):
            if cell is not None and cell is not had[i] and cell.text and not cell.fill and any(2 * q <= i <= 2 * q + 1
                                                                         for n in nights for q in _pairs(n)):
                row[i] = Cell(cell.text, cell.colour, cell.bold, FLAG_FILL, cell.italic, cell.pad, cell.about)


def _depot_columns() -> List[Tuple[str, int]]:
    """What each of a depot sheet's 16 columns lists: ('finish', Friday), ('start', Saturday)..."""
    cols = []
    for n in night_list():
        cols += [("finish", n), ("start", n + 1 if _dated() else (n + 1) % 7)]
    return cols


def _matches(title: str, fleet: str, units: Units) -> bool:
    """A depot block title ('4 377', '4 387/2') takes units of that car count and class (and subclass)."""
    parts = title.split()
    if len(parts) != 2 or not fleet or fleet.upper() == "MAINT":
        return False
    cars, cls = parts
    f = units.of(fleet)
    if str(f.cars) != cars:
        return False
    return fleet == cls if "/" in cls else f.cls == cls


def _fill_depot(sheet: DepotSheet, locations: Locations, berthing: Berthing, units: Units, warnings: List[str]):
    berths = locations.sheet(sheet.name)
    loc = next((b.tiploc for b in berths.values() if b.tiploc), "")
    if not loc:
        warnings.append(f"{sheet.name}: no XML location in the berth list, so the depot sheet is left empty.")
        for blk in sheet.blocks:
            blk.cells = []
        return
    cols = _depot_columns()
    finishes, starts = berthing.finishes.get(loc, []), berthing.starts.get(loc, [])
    used: Set[int] = set()
    for blk in sheet.blocks:
        lists: List[List[Visit]] = []
        for kind, day in cols:
            src = finishes if kind == "finish" else starts
            lists.append(sorted((v for v in src if v.day == day and _matches(blk.title, v.fleet, units)),
                                key=lambda v: v.time))
        for v in finishes + starts:
            if _matches(blk.title, v.fleet, units):
                used.add(id(v))
        _depot_rows(blk, lists, units)
    rest = [v for v in finishes + starts if id(v) not in used and v.fleet.upper() != "MAINT"]
    if rest:
        kinds = sorted({v.fleet for v in rest})
        warnings.append(f"{sheet.name}: units of {', '.join(kinds)} also use the depot but have no block on the sheet; "
                        "they are listed in an 'Other units' block.")
        blk = DepotBlock("Other units")
        lists = []
        for kind, day in cols:
            src = finishes if kind == "finish" else starts
            lists.append(sorted((v for v in src if v.day == day and id(v) not in used and v.fleet.upper() != "MAINT"),
                                key=lambda v: v.time))
        _depot_rows(blk, lists, units, with_unit=True)
        sheet.blocks.append(blk)


def _depot_rows(blk: DepotBlock, lists: List[List[Visit]], units: Units, with_unit: bool = False):
    height = max([len(lst) for lst in lists] + [0])
    blk.cells = [[None] * len(lists) for _ in range(height)]
    for c, lst in enumerate(lists):
        for r, v in enumerate(lst):
            text = (units.label(v.fleet, False) + " " if with_unit else "") + clock(v.time, v.ecs)
            blk.cells[r][c] = Cell(text, units.of(v.fleet).colour, v.stp, STP_FILL if v.stp else "")
    blk.rows = max(blk.rows, height)
