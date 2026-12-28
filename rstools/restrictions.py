"""Temporary speed restrictions set against a timetable (A17 of the features plan, 5.0.56): for each restriction Live
trains holds (rstools.livefeed.tsr), the trains of an Attune XML planned to pass it. The track map's Reports menu and
the speed-restrictions command save it.

What this report uses of a restriction is two location names, a line, a direction, speeds, dates, a reason and, since
5.0.75 (28 Dec 2026, the owner), the feed's two mileages where they are held and can be put on one route (by_mileage):
the trains are then those whose way covers the restriction itself, not the stretch between the two locations. The
time a train loses is still not worked out (it depends on the speed it would otherwise run at there), and the report
says so in place of an estimate.

How a train is matched. A restriction between two locations is passed by a train that runs from the first to the second
(the feed names them in the direction of travel; a restriction both ways, either way). Two tests, either enough:
the train is timed at both ends in that order; or its way covers the restriction by mileage: each leg between two timing
points both on a route (ELR) covers the mileage between them, and legs that follow on, the same way, are one run.
The second finds the trains not timed at an end, and those that run over part of it. It is used only where the
restriction's ends are on one route alone: where routes run side by side, a mileage cannot tell which one a train
is on. A restriction at one location is matched only where a single route runs there and its direction is known: at
a junction the location does not say which way or line it is on, so it is listed as not matched, with how many trains
run through."""
from __future__ import annotations

import datetime as _dt
import os
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Callable, Dict, List, Optional, Sequence, Set, Tuple

from rstools.livefeed.tsr import Restriction, Restrictions, coverage_note
from rstools.naming import plural
from rstools.timetable.tprcheck import _calls, _through

if TYPE_CHECKING:
    from rstools.trackmap.route import Route

TABS = ("Speed Restrictions", "Trains", "By Train", "No Trains Listed", "Notes")
NONE_HELD = ("No speed restrictions are held on this PC yet. Switch Live trains on: it fetches the week's "
             "restrictions, then run this again.")
END_REACH = 300.0               # metres: a restriction's end this near a route's line is on it (a station's middle)
SLACK = 0.1                     # miles: how far short of an end a run may stop and still cover it
ONE_KIND = {"Fast": "Slow", "Slow": "Fast"}


ALL, PART, ENDS = "All of it", "Part of it", "Starts or ends there"
NOT_KNOWN = "Not known"


class RestrictionsError(Exception):
    """A plain-words reason the report could not be made."""


@dataclass
class Passing:
    route: Route
    days: Set[int]              # the days of the week it runs while the restriction is in force
    at: int                     # which of its points it comes onto the restriction from (the last at or before it)
    cover: str                  # ALL, PART or ENDS
    line: str = ""              # 'Fast (likely)', 'Not known'; '' where the restriction names neither Fast nor Slow


@dataclass
class Matched:
    restriction: Restriction
    trains: List[Passing] = field(default_factory=list)
    other_line: int = 0         # trains left out as likely to be on the other line
    why: str = ""               # why no trains are matched ('' when they are)
    elr: str = ""               # the route its mileages were matched on ('' where matched by its location names)
    line_mph: int = 0           # the line speed there (TPS), 0 where it is not held or it is not matched by mileage
    lost: Optional[float] = None    # seconds a train running at the line speed would lose there, at most (time_lost)

    def a_day(self, days: Sequence[int]) -> int:
        """The most trains on any one of `days`."""
        return max((sum(1 for t in self.trains if d in t.days) for d in days), default=0)


@dataclass
class Report:
    xml: str
    first: Optional[_dt.date]
    last: Optional[_dt.date]
    matched: List[Matched]
    unmatched: List[Matched]
    outside: int                # restrictions not in force on any date of the timetable
    elsewhere: List[str]        # route groups none of whose locations a train is timed at
    trains: int                 # trains looked at
    coverage: str               # which route groups are held, and how old


# ------------------------------------------------------------------------------------------- where things are
class Where:
    """Timing points on Network Rail's routes: {ELR: miles} for a TIPLOC, each worked out once."""

    def __init__(self) -> None:
        from rstools.network import mileage, places, stations, tps
        self.model = tps.load_model()
        self.grid = tps.grid_places(self.model)
        self.places, self.stations = places.load(), stations.load()
        self.miles = mileage.Mileages(mileage.load())
        self.found: Dict[Tuple[str, float], Dict[str, float]] = {}

    def spot(self, tip: str) -> Optional[Tuple[float, float]]:
        """Where a timing point is (easting, northing)."""
        if tip in self.grid:
            return self.grid[tip]
        if tip in self.places:
            return self.places[tip].east, self.places[tip].north
        return self.stations[tip][1:3] if tip in self.stations else None

    def on(self, tip: str, reach: float = 150.0) -> Dict[str, float]:
        key = (tip, reach)
        if key not in self.found:
            at = self.spot(tip)
            self.found[key] = {e: m for e, m, _d in self.miles.at(at[0], at[1], reach)} if at else {}
        return self.found[key]

    def up_falls(self, elr: str) -> Optional[bool]:
        return self.model.up.get(elr)

    def line_speed(self, elr: str, lo: float, hi: float) -> int:
        """The line speed (mph, TPS's for most passenger trains) over a stretch of a route: the lowest of its two
        ends' and its middle's, 0 where none is held."""
        from rstools.network import linespeed
        from rstools.network.model import UNIT
        north = 1300000.0                               # (any grid origin: only this lookup uses it)
        found = []
        for m in (lo, (lo + hi) / 2, hi):
            at = self.miles.place(elr, m)
            v = linespeed.line_speed_at(at[0] / UNIT, (north - at[1]) / UNIT, north) if at else 0
            if v > 0:
                found.append(v)
        return min(found) if found else 0

    def reaches(self, elr: str, lo: float, hi: float) -> bool:
        """Whether a route has both of two mileages (routes that meet at a place often count from the same
        mileage there, and only one runs on to the restriction's)."""
        return self.miles.place(elr, lo) is not None and self.miles.place(elr, hi) is not None


Run = Tuple[float, float, int]          # (miles where it starts, where it ends, the point it starts at)


def runs_of(route: Route, where) -> Dict[str, List[Run]]:
    """A train's runs along each route (ELR): legs that follow on, the same way, joined. Legs that do not follow
    on stay apart: joined, they would cover what is between them."""
    out: Dict[str, List[Run]] = {}
    ends: Dict[str, int] = {}                       # where each route's last run stops (a point's place in the train)
    for i, (p, q) in enumerate(zip(route.points, route.points[1:])):
        if q.gap:
            continue
        a, b = where.on(p.loc), where.on(q.loc)
        for elr in a.keys() & b.keys():
            if a[elr] == b[elr]:
                continue
            runs = out.setdefault(elr, [])
            last = runs[-1] if runs else None
            if last is not None and ends[elr] == i and (last[1] > last[0]) == (b[elr] > a[elr]):
                runs[-1] = (last[0], b[elr], last[2])
            else:
                runs.append((a[elr], b[elr], i))
            ends[elr] = i + 1
    return out


def _covers(runs: Sequence[Run], start: float, end: float) -> Optional[Tuple[bool, int]]:
    """Whether a run from `start` to `end` (miles, in the direction of travel) is covered: (all of it, the run's first
    point), or None where none of it is."""
    best = None
    sign = 1 if end > start else -1
    lo, hi = min(start, end), max(start, end)
    for x, y, i in runs:
        if (y - x) * sign <= 0:
            continue
        a, b = min(x, y), max(x, y)
        if a <= lo + SLACK and b >= hi - SLACK:
            return True, i
        if min(b, hi) - max(a, lo) > SLACK and best is None:
            best = (False, i)
    return best


# ---------------------------------------------------------------------------------------- restriction by restriction
def _over(runs: Sequence[Run], miles: float) -> List[Run]:
    """The runs that pass a mileage on their route."""
    return [run for run in runs if min(run[0], run[1]) < miles - SLACK and max(run[0], run[1]) > miles + SLACK]


def _past(tip: str, on: Dict[str, float], calls: Dict[str, List[int]], runs: Dict[str, List[Run]]) -> bool:
    """Whether a train is timed at a location, or runs past it between the points it is timed at."""
    return tip in calls or any(_over(runs.get(elr, ()), miles) for elr, miles in on.items())


def _kinds(text: str) -> str:
    """'Fast' or 'Slow' where a restriction's line says one of them, else ''."""
    words = text.lower().replace("/", " ").split()
    got = [k for k in ONE_KIND if k.lower() in words]
    return got[0] if len(got) == 1 else ""


def _line_of(route: Route, i: int) -> str:
    """The line a train is likely to be on as it leaves one of its points: 'Fast', 'Slow', or '' (not known)."""
    from rstools.network.bplan import _kind
    line = route.points[min(i, len(route.points) - 1)].line
    got = _kind(line)[1] if line else ""
    return got if got in ONE_KIND else ""


def _rising(route: Route, i: int, here: float, elr: str, where) -> Optional[bool]:
    """Whether a train's mileage rises as it runs through one of its points (None: not known)."""
    for k, sign in ((i - 1, 1), (i + 1, -1)):
        if 0 <= k < len(route.points):
            miles = where.on(route.points[k].loc).get(elr)
            if miles is not None and miles != here:
                return (here - miles) * sign > 0
    return None


def _point_by_mile(route: Route, where, elr: str, run_from: int, start: float, sign: int) -> int:
    """The last of a run's points at or before the restriction's start (where the train comes onto it)."""
    best = run_from
    for k in range(run_from, len(route.points)):
        miles = where.on(route.points[k].loc).get(elr)
        if miles is None or (miles - start) * sign > SLACK:
            break
        best = k
    return best


def dates_in_force(r: Restriction, first: _dt.date, last: _dt.date) -> Set[int]:
    """The days of the week a restriction is in force on, within a timetable's dates."""
    a = max(first, _dt.date.fromtimestamp(r.valid_from)) if r.valid_from is not None else first
    b = min(last, _dt.date.fromtimestamp(r.valid_to)) if r.valid_to is not None else last
    return {(a + _dt.timedelta(k)).weekday() for k in range(min((b - a).days + 1, 7))} if a <= b else set()


def ups(rows: Sequence[Tuple[Restriction, Set[int]]], find: Callable[[str], Optional[str]], where) -> Dict[str, bool]:
    """Which way is Up on each route the restrictions between two locations are on: {ELR: whether its mileage falls},
    from their own direction and the order of their ends (the track model gives it for some routes only). A route
    they do not agree on is left out."""
    said: Dict[str, Set[bool]] = {}
    for r, _days in rows:
        a, b = find(r.start), find(r.end or r.start)
        if a is None or b is None or r.direction.lower() not in ("up", "down"):
            continue
        on_a, on_b = where.on(a, END_REACH), where.on(b, END_REACH)
        for elr in on_a.keys() & on_b.keys():
            if abs(on_a[elr] - on_b[elr]) > SLACK:
                said.setdefault(elr, set()).add((on_b[elr] < on_a[elr]) == (r.direction.lower() == "up"))
    return {elr: got.pop() for elr, got in said.items() if len(got) == 1}


ELR_REACH = 1500.0              # metres: a route this near a named location may be the restriction's (as tsr's)
MILES_NEAR = 6.0                # miles: its mileages on that route are its place when the location's own is this near
LONGEST = 30.0                  # miles: two mileages further apart are not one restriction's
POINT = 0.01                    # miles: mileages this near each other are one place


def by_mileage(r: Restriction, a: str, b: str, where, learned: Dict[str, bool]
               ) -> Optional[Tuple[str, float, float, Tuple[int, ...]]]:
    """A restriction's own mileages on a route: (ELR, the lower mileage, the higher, the ways along it a train
    passing it runs: 1 with the mileage rising, -1 falling), or None where they are not held, no route by its
    named locations has them near, or the way cannot be told. The route is chosen as the map chooses it
    (tsr._at_mileages): the one whose mileage at a named location is nearest, one both locations are by first,
    then one a location is on over one that only passes near it (a junction's other route, counted from the same
    mileage).
    The way is from the restriction's direction and which way is Up on the route, else from the order of its two
    locations along it."""
    from rstools.livefeed.tsr import mileages
    first, second, routes, source = mileages(r)         # (the feed's, else its comment's two: 5.0.76)
    if not source or (first is None and second is None):
        return None
    m1 = first if first is not None else second
    m2 = second if second is not None else m1
    assert m1 is not None and m2 is not None
    if abs(m1 - m2) > LONGEST:
        return None
    on_a, on_b = where.on(a, ELR_REACH), where.on(b, ELR_REACH)
    at_a, at_b = where.on(a, END_REACH), where.on(b, END_REACH)      # (the routes the locations themselves are on)
    best: Optional[Tuple[Tuple[int, int, int, float, str], str]] = None
    for elr in sorted(on_a.keys() | on_b.keys()):
        theirs = [on[elr] for on in ((on_a,) if a == b else (on_a, on_b)) if elr in on]
        gap = min(min(abs(m - m1), abs(m - m2)) for m in theirs)
        if gap <= MILES_NEAR and where.reaches(elr, min(m1, m2), max(m1, m2)):
            score = (0 if elr in routes else 1, 0 if len(theirs) > 1 or a == b else 1,
                     0 if elr in at_a or elr in at_b else 1, gap, elr)
            if best is None or score < best[0]:
                best = (score, elr)
    if best is None:
        return None
    elr = best[1]
    lo, hi = min(m1, m2), max(m1, m2)
    way = r.direction.lower()
    if way not in ("up", "down"):
        return elr, lo, hi, (1, -1)
    falls = where.up_falls(elr)
    falls = learned.get(elr) if falls is None else falls
    if falls is not None:
        return elr, lo, hi, ((-1,) if falls == (way == "up") else (1,))
    if elr in on_a and elr in on_b and abs(on_a[elr] - on_b[elr]) > SLACK:    # (named in the direction of travel)
        return elr, lo, hi, ((1,) if on_b[elr] > on_a[elr] else (-1,))
    return None


BRAKING = 0.5                   # m/s2: how a train slows for a restriction (a service brake, as planning rules take)
PULLING_AWAY = 0.4              # m/s2: how it gets back to the line speed (a typical electric unit)
_MS = 0.44704                   # metres a second in a mile an hour


def time_lost(miles: float, restricted: Optional[int], line_mph: int) -> Optional[float]:
    """The seconds a train loses to a restriction `miles` long, at most: one that would run at the line speed
    all the way, slows to the restricted speed for its length, and gets back to the line speed (5.0.81). None
    where either speed is not held or the restriction is no slower than the line. A train that stops or is already
    slower there loses less; the train's own length, which also runs at the restricted speed, is not counted."""
    if not restricted or restricted <= 0 or line_mph <= restricted:
        return None
    fast, slow = line_mph * _MS, restricted * _MS
    length = max(miles, 0.0) * 1609.344
    changing = (fast - slow) ** 2 / (2 * fast)          # (seconds lost changing speed, times the rate: each way)
    return length / slow - length / fast + changing / BRAKING + changing / PULLING_AWAY


def _over_it(runs: Sequence[Run], lo: float, hi: float, sign: int) -> Optional[Tuple[bool, int]]:
    """Whether runs along a route pass a restriction from `lo` to `hi` miles, running the way of `sign`: (all of
    it, the run's first point), or None."""
    if hi - lo < POINT:
        got = [run for run in _over(runs, (lo + hi) / 2) if (run[1] > run[0]) == (sign > 0)]
        return (True, got[0][2]) if got else None
    return _covers(runs, lo, hi) if sign > 0 else _covers(runs, hi, lo)


def match(rows: Sequence[Tuple[Restriction, Set[int]]], trains: Sequence[Tuple[Route, Set[int]]],
          find: Callable[[str], Optional[str]], where) -> Tuple[List[Matched], List[Matched]]:
    """(restrictions with the trains that pass each, those that could not be matched with why). `rows`: each with
    the days it is in force; `trains`: each with the days it runs."""
    done: List[Matched] = []
    left: List[Matched] = []
    learned = ups(rows, find, where)
    ways = [(t, days, _calls(t), runs_of(t, where)) for t, days in trains]
    for r, active in rows:
        m = Matched(r)
        a, b = find(r.start), find(r.end or r.start)
        if a is None or b is None:
            lost = r.start if a is None else r.end
            m.why = f"{lost}: no timing point of this name was found."
            left.append(m)
            continue
        kind = _kinds(r.line)
        both = r.direction.lower() not in ("up", "down")
        on_a, on_b = where.on(a, END_REACH), where.on(b, END_REACH)
        shared = sorted(on_a.keys() & on_b.keys())
        elr = shared[0] if len(shared) == 1 else ""
        exact = by_mileage(r, a, b, where, learned)
        if exact is not None:
            m.elr = exact[0]
            m.line_mph = where.line_speed(exact[0], exact[1], exact[2])
            m.lost = time_lost(exact[2] - exact[1], r.passenger, m.line_mph)
        if a == b and exact is None:
            through = sum(1 for _t, days, calls, runs in ways if days & active and _past(a, on_a, calls, runs))
            falls = where.up_falls(elr) if elr else None
            falls = learned.get(elr) if falls is None else falls
            if len(on_a) != 1 or not elr or (falls is None and not both):
                if through:
                    m.why = (f"Given at one location where routes meet or its direction is not known, so the trains on "
                             f"it cannot be told from the {plural(through, 'train')} running there.")
                    left.append(m)
                else:
                    done.append(m)
                continue
        for t, days, calls, runs in ways:
            on = days & active
            if not on:
                continue
            got: Optional[Tuple[str, int]] = None           # (how much of it, the point the train comes from)
            if exact is not None:                           # (by its own mileages: over the restriction itself)
                its, lo, hi, signs = exact
                for sign in signs:
                    part = _over_it(runs.get(its, ()), lo, hi, sign)
                    if part is not None and (got is None or part[0]):
                        got = (ALL if part[0] else PART,
                               _point_by_mile(t, where, its, part[1], lo if sign > 0 else hi, sign))
            elif a == b:
                for i in calls.get(a, ()):
                    rising = _rising(t, i, on_a[elr], elr, where)
                    if both or rising is not None and (rising is not falls) == (r.direction.lower() == "up"):
                        got = (ALL if 0 < i < len(t.points) - 1 else ENDS, i)
                        if got[0] == ALL:
                            break
                if a not in calls:                              # (not timed there: by the mileage either side)
                    for m1, m2, i in _over(runs.get(elr, ()), on_a[elr]):
                        if both or ((m2 > m1) is not falls) == (r.direction.lower() == "up"):
                            got = (ALL, _point_by_mile(t, where, elr, i, on_a[elr], 1 if m2 > m1 else -1))
            else:
                for x, y in ((a, b), (b, a)) if both else ((a, b),):
                    hit = _through(t, {x}, {y}, calls)
                    if hit is not None:
                        got = (ALL, hit[0])
                        break
                    if elr and on_a[elr] != on_b[elr]:
                        start, end = (on_a[elr], on_b[elr]) if x == a else (on_b[elr], on_a[elr])
                        part = _covers(runs.get(elr, ()), start, end)
                        if part is not None and (got is None or part[0]):
                            got = (ALL if part[0] else PART,
                                   _point_by_mile(t, where, elr, part[1], start, 1 if end > start else -1))
            if got is None:
                continue
            likely = _line_of(t, got[1]) if kind else ""
            if kind and likely == ONE_KIND[kind]:
                m.other_line += 1
                continue
            m.trains.append(Passing(t, on, got[1], got[0],
                                    "" if not kind else f"{likely} (likely)" if likely else NOT_KNOWN))
        m.trains.sort(key=lambda p: (p.route.points[p.at].time, p.route.train))
        done.append(m)
    return done, left


def survey(xml: str, held: Restrictions, at: Optional[float] = None,
           progress: Callable[[float, str], None] = lambda f, m: None) -> Report:
    """The restrictions held set against an Attune XML."""
    from types import SimpleNamespace

    from rstools.livefeed import tsr
    from rstools.statspack.summary import _versions_on
    from rstools.trackmap.route import RouteError, plan_of, trains_on
    from rstools.workload import WorkError, _date, _header
    if not any(held.by_route.values()):
        raise RestrictionsError(NONE_HELD)
    try:
        head = _header(xml)
        progress(0.1, "Reading the XML...")
        plan = plan_of(xml)
    except (RouteError, WorkError) as exc:
        raise RestrictionsError(str(exc)) from None
    first, last = _date(head.get("startdate", "")), _date(head.get("enddate", ""))
    if first is None or last is None or first > last:
        raise RestrictionsError(f"{os.path.basename(xml)} does not give the dates its timetable runs between, so the "
                                f"restrictions in force then cannot be found.")
    from rstools.network import bplan
    trains: Dict[int, Tuple[Route, Set[int]]] = {}         # each train version once, with its days
    versions: Dict[Tuple[str, str, str], int] = {}
    for d in range(7):
        for r in _versions_on(trains_on(xml, d), d):
            key = (r.train, r.key, r.plan)
            if key in versions:
                trains[versions[key]][1].add(d)
            else:
                versions[key] = len(trains)
                bplan.with_lines(r)
                trains[len(trains)] = (r, {d})
    if not trains:
        raise RestrictionsError(f"{os.path.basename(xml)} has no trains with timing points.")
    progress(0.4, "Matching the trains with the restrictions...")
    find = tsr.place_names(SimpleNamespace(names=plan.locations))
    timed = {p.loc for r, _days in trains.values() for p in r.points}
    elsewhere: List[str] = []
    rows: List[Tuple[Restriction, Set[int]]] = []
    seen: Set[tuple] = set()
    outside = 0
    for group in sorted(held.by_route):
        if not any(find(x) in timed for r in held.by_route[group] for x in (r.start, r.end)):
            elsewhere.append(group)
            continue
        for r in held.by_route[group]:
            key2 = (r.reference, r.start, r.end, r.line, r.direction, r.passenger, r.freight, r.valid_from, r.valid_to)
            if key2 in seen:                                # (Network Rail sends some rows two or three times)
                continue
            seen.add(key2)
            days = dates_in_force(r, first, last)
            if days:
                rows.append((r, days))
            else:
                outside += 1
    matched, unmatched = match(rows, list(trains.values()), find, Where())
    return Report(xml, first, last, matched, unmatched, outside, elsewhere, len(trains),
                  coverage_note(held.received, at))


# ------------------------------------------------------------------------------------------------- the workbook
NO_TIME = ("Time lost is the most a passenger train would lose: one that would run at the line speed all the way, "
           "slows for the restriction and gets back to the line speed. A train that stops nearby, or is slower there "
           "anyway, loses less. It is given only where the restriction's mileages and the line speed are both held.")
HOW = [
    "Trains are those of the Attune XML only: other operators' trains are not in it. Where the LTP and STP versions "
    "of a train both run on a day, the STP one is used.",
    "A restriction is taken for the days of the week it is in force on within the timetable's dates, and a train's "
    "days are those of its days that fall in them.",
    "Matched by Mileage: the restriction's own mileages are held (Network Rail's, or the two its comment gives where "
    "the feed sent none: 'from the comment') and were put on one route, named beside it. All of "
    "it: the train's timing points either side cover the restriction by Network Rail's route mileage. Part of it: "
    "the train runs over some of the restriction, starting or ending within it.",
    "Matched by Location names: the mileages are not held, or could not be put on one route. All of it: the train is "
    "timed at both ends in that order, or its timing points either side cover the stretch between the two "
    "locations. Part of it: it runs over some of that stretch, so it may miss the restriction itself.",
    "Line: only where the restriction names the Fast or Slow line. An Attune XML does not give a train's line, so "
    "it is the likely one from BPLAN's running times. Trains likely to be on the other line are left out and "
    "counted; Not known means the train may or may not pass it.",
    "A restriction given at one location is matched only where a single route runs there and its direction is "
    "known.",
    "Time lost, at most: the restriction's length (its two mileages) run at its passenger speed and not at the line "
    "speed, which is Network Rail's TPS figure for most passenger trains (the lowest along the restriction), with "
    f"slowing at {BRAKING} m/s2 and getting back to speed at {PULLING_AWAY} m/s2. The train's own length, which "
    "also runs at the restricted speed, is not counted, and a restriction given at one mileage has no length. It is "
    "blank where the restriction was matched by its location names, where no line speed is held there, where the "
    "restriction is no slower than the line, and for a train passing only part of it. A train's total adds up the "
    "restrictions it passes all of.",
]


def _day_text(when: Optional[float]) -> str:
    return _dt.date.fromtimestamp(when).strftime("%d/%m/%Y") if when is not None else ""


def miles_text(miles: Optional[float]) -> str:
    """A mileage as the railway writes it: '12 m 40 ch' ('' where it is not held)."""
    if miles is None:
        return ""
    chains = round(miles * 80)
    return f"{chains // 80} m {chains % 80:02d} ch"


def _name(r: Restriction) -> str:
    return f"{r.start} – {r.end}" if r.end and r.end != r.start else r.start


def sheets(rep: Report) -> List[Tuple[str, List[str], List[list], List[int], str, str]]:
    """Each tab: (title, headings, rows, widths, heading, note)."""
    from rstools.clock import clock
    from rstools.trackmap.route import days_text
    dates = f"{rep.first:%d/%m/%Y} to {rep.last:%d/%m/%Y}" if rep.first and rep.last else ""
    about = f"{os.path.basename(rep.xml)}, {dates}."

    def place(r: Restriction) -> list:
        return [r.route, r.reference, r.start, r.end, r.line, r.direction.capitalize()]

    def mileages(m: Matched) -> list:
        from rstools.livefeed.tsr import mileages as held_miles
        first, second, _routes, source = held_miles(m.restriction)     # (5.0.76: its comment's, where the feed
        noted = ", from the comment" if source not in ("", "feed") else ""      # sent none)
        return [miles_text(first), miles_text(second),
                f"Mileage ({m.elr}){noted}" if m.elr else "Location names"]

    def lost(m: Matched, t: Optional[Passing] = None) -> object:
        """The seconds lost at most, to the nearest 5 ('' where not known, or for a train passing part of it)."""
        return int(5 * round(m.lost / 5)) if m.lost is not None and (t is None or t.cover == ALL) else ""

    def speeds(r: Restriction) -> list:
        return [r.passenger, r.freight, _day_text(r.valid_from), _day_text(r.valid_to) or "Further notice", r.reason]
    with_trains = [m for m in rep.matched if m.trains]
    main: List[list] = []
    each: List[list] = []
    by_train: Dict[int, Tuple[Route, Set[int], List[str], List[float]]] = {}
    for m in with_trains:
        r = m.restriction
        main.append(place(r) + speeds(r) + mileages(m) + [m.a_day(range(5)), m.a_day([5]), m.a_day([6]),
                                            sum(1 for t in m.trains if t.cover != ALL),
                                            sum(1 for t in m.trains if t.line == NOT_KNOWN), m.other_line,
                                            m.line_mph or "", lost(m)])
        for t in m.trains:
            pts, on = t.route.points, t.route.points[t.at]
            each.append([_name(r), r.line, r.direction.capitalize(), r.passenger, r.reference, t.route.train,
                         days_text(t.days), pts[0].name, clock(pts[0].time), pts[-1].name, on.name, clock(on.time),
                         t.cover, t.line, lost(m, t)])
            _route, days, names, seconds = by_train.setdefault(id(t.route), (t.route, set(), [], []))
            days |= t.days
            if m.lost is not None and t.cover == ALL:
                seconds.append(m.lost)
            names.append(_name(r) + (f" ({r.line})" if r.line else ""))
    train_rows: List[list] = [[t.train, days_text(days), t.points[0].name, clock(t.start), t.points[-1].name,
                               len(names), "; ".join(names), round(sum(seconds) / 60, 1) if seconds else ""]
                              for t, days, names, seconds in by_train.values()]
    train_rows.sort(key=lambda row: (-row[5], row[0], row[3], row[1]))
    left = [place(m.restriction) + speeds(m.restriction) + [m.why or "No train in this timetable passes it."]
            for m in rep.unmatched + [m for m in rep.matched if not m.trains]]
    left.sort(key=lambda row: (row[0], row[2], row[3], row[1]))
    where = ["Route Group", "Reference", "From", "To", "Line", "Direction"]
    limits = ["Passenger mph", "Freight mph", "Valid From", "Valid To", "Reason"]
    notes = [[NO_TIME]] + [[x] for x in HOW]
    if rep.coverage:
        notes.append([rep.coverage])
    if rep.elsewhere:
        notes.append([f"Restrictions of {plural(len(rep.elsewhere), 'route group')} are held but not listed, as no "
                      f"train in this timetable is timed at any of their locations: {', '.join(rep.elsewhere)}."])
    if rep.outside:
        notes.append([f"{plural(rep.outside, 'restriction')} held {'is' if rep.outside == 1 else 'are'} not in force "
                      f"on any date of this timetable, so not listed."])
    return [
        (TABS[0], where + limits + ["Mileage From", "Mileage To", "Matched by", "Trains on a Weekday (Most)",
                                    "Trains on Saturday", "Trains on Sunday",
                                    "Trains Passing Part or Ending There", "Trains with Line Not Known",
                                    "Left Out: Likely on the Other Line", "Line Speed mph",
                                    "Time Lost per Train, at Most (s)"], main,
         [18, 14, 24, 24, 26, 10, 11, 10, 12, 14, 30, 12, 12, 18, 12, 11, 11, 14, 14, 14, 11, 14],
         "Speed restrictions the planned trains pass", f"{about} {NO_TIME}"),
        (TABS[1], ["Restriction", "Line", "Direction", "Passenger mph", "Reference", "Train", "Days", "From", "Starts",
                   "To", "Comes onto It from", "Time There", "Passes", "Train's Line", "Time Lost, at Most (s)"], each,
         [36, 26, 10, 11, 14, 11, 13, 26, 8, 26, 26, 8, 20, 14, 12], "The trains that pass each restriction", about),
        (TABS[2], ["Train", "Days", "From", "Starts", "To", "Restrictions Passed", "Which",
                   "Time Lost, at Most (min)"], train_rows,
         [11, 13, 28, 8, 28, 12, 90, 12], "The restrictions each train passes",
         "The most first. A restriction the train may only pass part of, or whose line is not known, counts too."),
        (TABS[3], where + limits + ["Why"], left, [18, 14, 24, 24, 26, 10, 11, 10, 12, 14, 30, 60],
         "Restrictions with no trains listed", "Held and in force within the timetable's dates."),
        (TABS[4], ["Note"], notes, [140], "How this report was made", ""),
    ]


@dataclass
class Done:
    path: str
    summary: str
    warning: str = ""


def held_here(path: str = "") -> Restrictions:
    """The restrictions Live trains keeps on this PC (or another file of them)."""
    from rstools.livefeed import download
    got = Restrictions()
    got.load(path or os.path.join(download.store_dir(), "tsr.json"))
    if path and not any(got.by_route.values()):         # (their own file: Live trains would not mend it)
        from rstools.naming import plain_file_name
        raise RestrictionsError(f"No speed restrictions could be read from {plain_file_name(path)}. Choose a "
                                "speed restrictions file Live trains saved (tsr.json), then run this again.")
    return got


def run(xml: str, out_dir: str = "", name: str = "", file: str = "",
        progress: Callable[[float, str], None] = lambda f, m: None) -> Done:
    """The report saved as a new Excel workbook in `out_dir`. `file`: restrictions other than those kept here."""
    from rstools.fsutil import output_folder, unique_stem
    from rstools.timetable.xlstyle import add_sheet, new_workbook, save
    rep = survey(xml, held_here(file), progress=progress)
    progress(0.8, "Writing the workbook...")
    wb = new_workbook()
    for title, heads, rows, widths, heading, note in sheets(rep):
        add_sheet(wb, title, heads, rows, widths, heading=heading, note=note)
    out = output_folder(out_dir)
    os.makedirs(out, exist_ok=True)
    stem = f"Speed Restrictions – {os.path.splitext(os.path.basename(xml))[0]}"
    path = os.path.join(out, unique_stem(out, name or stem, (".xlsx",)) + ".xlsx")
    save(wb, path, "Speed restrictions")
    progress(1.0, "Done")
    passed = [m for m in rep.matched if m.trains]
    trains = {id(t.route) for m in passed for t in m.trains}
    left = len(rep.unmatched)
    said = (f"{plural(len(trains), 'train')} of {rep.trains:,} pass{'es' if len(trains) == 1 else ''} "
            f"{plural(len(passed), 'speed restriction')}." if passed else
            "No train in this timetable was found to pass a speed restriction held.")
    if left:
        said += f" {plural(left, 'restriction')} could not be matched: see the {TABS[3]} tab."
    return Done(path, said, rep.coverage)
