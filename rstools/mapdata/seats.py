"""Seats on the map: each train's seats and standing room from its units (the Attune XML's unit diagrams, each unit's
fleet) and the fleet list (Settings > Fleet data, rstools.statspack.fleet), and, for a stretch picked on the map
(two places), the trains, seats and standing room each way in each hour between two times.

A train's seats are those of the units working it from its start (as the track map's routes carry them): a train that
splits or joins on the way is counted with its whole formation. The Stats Pack's seating reports follow each part of
a train; this is the quick look."""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from typing import Dict, List, Mapping, Optional, Sequence, Tuple
from rstools.clock import DAY_SECONDS as DAY
from rstools.days import DAY_NAMES

NOT_KNOWN = "fleet not known"       # (in a train's unknown fleets: a unit whose fleet the plan does not give)


@dataclass
class TrainSeats:
    seats: int = 0                      # first and standard class
    standing: int = 0
    units: int = 0
    unknown: List[str] = field(default_factory=list)     # fleets the fleet list has no seats for


def train_seats(route, fleet) -> TrainSeats:
    """A train's seats and standing room from its units' fleets (rstools.trackmap.route.unit_fleets; a train with
    no units listed, from its unit_fleets, else each of its fleets); a unit of no known fleet counts as a fleet not
    known."""
    from rstools.trackmap.route import unit_fleets
    out = TrainSeats()
    if getattr(route, "units", None):
        each = unit_fleets(route)
    else:
        each = list(getattr(route, "unit_fleets", None) or [c for c in getattr(route, "fleets", None) or () if c])
    for cls in each:
        if not cls:
            if NOT_KNOWN not in out.unknown:
                out.unknown.append(NOT_KNOWN)
            continue
        info = fleet.get(cls) if fleet is not None else None
        if info is None or (info.first is None and info.standard is None):
            if cls not in out.unknown:
                out.unknown.append(cls)
            continue
        out.units += 1
        out.seats += (info.first or 0) + (info.standard or 0)
        out.standing += info.standing or 0
    return out


@dataclass
class Hour:
    way: str                            # 'Brighton to Haywards Heath'
    hour: int                           # 0-23 (the hour the train passes the first of the two)
    trains: int = 0
    seats: int = 0
    standing: int = 0
    unknown: int = 0                    # trains with a fleet of no known seats


@dataclass
class Passing:
    way: str
    train: str                          # its ID
    at: int                             # seconds: when it passes the first of the two places
    to: int                             # ... and the second
    seats: int
    standing: int
    unknown: List[str]


def _at(route, tip: str) -> List[int]:
    return [i for i, p in enumerate(route.points) if p.loc == tip]


def passing(routes: Sequence, a: str, b: str, names: Dict[str, str], fleet, start: int = 0, end: int = DAY,
            day: Optional[int] = None) -> List[Passing]:
    """Each train running from a to b or from b to a (in that order along its way, the first of each) that passes
    the first of the two between `start` and `end` (seconds; a train past midnight counts at its own time), on
    `day` when given, with its seats. A train of the day before still running after midnight is left out: the network
    holds it beside the day's own trains, and it is counted on its own day."""
    from rstools.network.model import from_the_day_before
    out: List[Passing] = []
    for r in routes:
        if day is not None and hasattr(r, "runs") and not r.runs(day) or from_the_day_before(r):
            continue
        ia, ib = _at(r, a), _at(r, b)
        if not ia or not ib:
            continue
        i, j = ia[0], ib[0]
        first, second = (i, j) if i < j else (j, i)
        way = f"{names.get(a, a)} to {names.get(b, b)}" if i < j else f"{names.get(b, b)} to {names.get(a, a)}"
        t = r.points[first].time
        if not start <= t % DAY < end and not start <= t < end:
            continue
        s = train_seats(r, fleet)
        out.append(Passing(way, r.train, t, r.points[second].first, s.seats, s.standing, s.unknown))
    return sorted(out, key=lambda p: (p.way, p.at, p.train))


def by_hour(rows: Sequence[Passing]) -> List[Hour]:
    """The trains, seats and standing room each way in each hour."""
    got: Dict[Tuple[str, int], Hour] = {}
    for p in rows:
        h = got.setdefault((p.way, p.at // 3600 % 24), Hour(p.way, p.at // 3600 % 24))
        h.trains += 1
        h.seats += p.seats
        h.standing += p.standing
        h.unknown += bool(p.unknown)
    return [got[k] for k in sorted(got)]


def line_seats(routes: Sequence, places: Mapping[str, object], fleet, start: int = 0, end: int = DAY
               ) -> Dict[Tuple[str, str], int]:
    """Each line of the network (a pair of TIPLOCs next to each other on a train's way, both in `places`), the seats
    of the trains running along it, both ways, between `start` and `end` (the day before's still running left out, as in
    `passing`)."""
    from rstools.network.model import from_the_day_before
    out: Dict[Tuple[str, str], int] = {}
    for r in routes:
        if from_the_day_before(r):
            continue
        seats = None
        placed = [p for p in r.points if p.loc in places]
        for p, q in zip(placed, placed[1:]):
            if p.loc == q.loc or not start <= p.time % DAY < end:
                continue
            if seats is None:
                seats = train_seats(r, fleet).seats
            key = (p.loc, q.loc) if p.loc < q.loc else (q.loc, p.loc)
            out[key] = out.get(key, 0) + seats
    return out


SEAT_STEPS = (5000, 15000, 30000)   # seats a day along a line: its colour changes past each (network, Show)


def seat_band(seats: int) -> int:
    """Which of the SEAT_STEPS bands a line's seats are in: 0 (up to 5,000 a day) to 3 (more than 30,000)."""
    return sum(1 for s in SEAT_STEPS if seats > s)


def sections(a_name: str, b_name: str, start: int, end: int, rows: Sequence[Passing], clock) -> list:
    """The stretch's seats as report sections (rstools.docexport.Section): each hour each way, then each train."""
    from rstools.docexport import Section
    hours = by_hour(rows)
    span = f"{clock(start)} to {clock(end)}"
    note = ("Seats are those of the units working each train from its start (a train that splits or joins on the "
            "way is counted with its whole formation).")
    head = Section(f"Seats between {a_name} and {b_name}, {span}",
                   ["Direction", "Hour", "Trains", "Seats", "Standing", "Seats and standing", "Fleets not known"],
                   [[h.way, f"{h.hour:02d}:00", h.trains, h.seats, h.standing,
                     h.seats + h.standing, h.unknown if h.unknown else ""] for h in hours], note=note)
    each = Section("Each train", ["Direction", "Train", "Passes", "Arrives", "Seats", "Standing", "Fleets not known"],
                   [[p.way, p.train, clock(p.at), clock(p.to), p.seats, p.standing, ", ".join(p.unknown)]
                    for p in rows])
    return [head, each]


def write(path: str, a_name: str, b_name: str, start: int, end: int, rows: Sequence[Passing], clock) -> str:
    """The stretch's seats as Excel, PDF or Word (by the path's ending), written safely; the path."""
    from rstools.fsutil import clean_cell
    from rstools.timetable.xlstyle import add_sheet, new_workbook, save
    secs = sections(a_name, b_name, start, end, rows, clock)
    wb = new_workbook()
    for sec, title in zip(secs, ("By hour", "Each train")):
        add_sheet(wb, title, sec.headers, [[clean_cell(c) for c in r] for r in sec.rows],
                  [22] + [12] * (len(sec.headers) - 1), heading=sec.title, note=sec.note)
    save(wb, path, secs[0].title, secs)
    return path


def save(folder: str, a_name: str, b_name: str, start: int, end: int, rows: Sequence[Passing], ext: str = ".xlsx",
         name: str = "") -> str:
    """The stretch's seats saved in the output folder as a new file (the map's window and the stretch-seats command
    alike); its path."""
    from rstools.fsutil import output_folder, unique_stem
    from rstools.trackmap.engine import clock
    folder = output_folder(folder)
    os.makedirs(folder, exist_ok=True)
    stem = unique_stem(folder, name or f"Seats {a_name} – {b_name}", (ext,))
    return write(os.path.join(folder, stem + ext), a_name, b_name, start, end, rows, clock)


class StretchError(Exception):
    """A plain-words reason the seats could not be listed."""


@dataclass
class Stretch:
    a: str                              # the two places' TIPLOCs and names
    b: str
    a_name: str
    b_name: str
    rows: List[Passing]


def on_stretch(xmls: Sequence[str], a: str, b: str, day: int, start: int, end: int) -> Stretch:
    """The trains of Attune XMLs between two typed locations (names, TIPLOCs or CRS codes) on a day, as the track map
    lists them. A name with several TIPLOCs (London Victoria's two sides) is the pair the most trains run between."""
    from rstools.network.model import merged
    from rstools.placelist import PlaceListError, places_of
    from rstools.statspack.fleet import FleetTable
    from rstools.trackmap.route import trains_on
    routes = merged(*(trains_on(p, day) for p in xmls))
    names: Dict[str, str] = {}
    for r in routes:
        for p in r.points:
            names.setdefault(p.loc, p.name or p.loc)
    if not routes:
        raise StretchError(f"No trains run on {DAY_NAMES[day]} in the timetable given.")
    try:
        (_l, firsts), (_m, seconds) = places_of((a, b), names)
    except PlaceListError as exc:
        raise StretchError(str(exc)) from None
    if firsts & seconds:
        raise StretchError("The two locations are the same: give two different ones.")
    fleet = FleetTable.load()
    tried = [(x, y, passing(routes, x, y, names, fleet, start, end, day)) for x in sorted(firsts)
             for y in sorted(seconds)]
    x, y, rows = max(tried, key=lambda t: len(t[2]))
    if not rows:
        raise StretchError("No train runs between these two locations in this time.")
    return Stretch(x, y, names.get(x, x), names.get(y, y), rows)
