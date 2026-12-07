"""The timetable summary (a 'cheat sheet'): for each passenger service group of an Attune XML on a day, its trains,
routes, trains per hour in the standard hour, the extra peak trains, the unit diagrams that work it and the most
units it has in service at once, its stock and formations, first and last trains and journey times; and the
same for two plans side by side, saying what changed. Read from the Attune XML alone (its trains and unit
diagrams, through the track map's plan reader, rstools.trackmap.route), with the fleet data for the cars.

A service group is a headcode group (the first two characters: 1A, 1F, 2C...), named from the Service groups list
(as the capacity report names them). Each route is an origin and destination; a train is counted in the hour its
journey is half way through. The standard hour is the average of STANDARD (10:00 to 16:00); a peak's extra trains
are those in a peak window (PEAKS) beyond the standard hour's rate."""
from __future__ import annotations

import re
import statistics
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Sequence, Tuple

from rstools.days import DAY_NAMES
from rstools.naming import plural
from .model import plan_rank
from .units_report import Report

STANDARD = (10 * 3600, 16 * 3600)             # the standard hour: the average hour between these times
PEAKS = (("Morning peak", 7 * 3600, 10 * 3600), ("Evening peak", 16 * 3600, 19 * 3600))
PASSENGER = "1289"                             # headcode classes of passenger trains (as the capacity report)


AREAS = {"Southern": "SN", "Gatwick Express": "SN", "Great Northern": "GN", "Thameslink": "TL"}


def _plain(name: str) -> str:
    """A station's name without the XML's '(C)' (London Victoria (C): its 'central' part)."""
    return re.sub(r"\s*\(C\)$", "", name)


def _area(r) -> str:
    """The part of GTR a train is (SN, GN or TL), by its units' brand (rstools.trackmap.operators)."""
    from rstools.trackmap.operators import route_operator
    return AREAS.get(route_operator(r.fleets, r.units, r.headcode) or "", "")


def _description(text: str, area: str) -> str:
    """A shared headcode group's description for one part of GTR ('SN: ...; GN: ...' -> the SN part)."""
    if area and f"{area}:" in text:
        for part in text.split(";"):
            part = part.strip()
            if part.startswith(f"{area}:"):
                return part[len(area) + 1:].strip()
    return text


def _hhmm(seconds: Optional[float]) -> str:
    if seconds is None:
        return ""
    m = int(round(seconds / 60)) % (24 * 60)
    return f"{m // 60:02d}:{m % 60:02d}"


@dataclass
class RouteSummary:
    """One route of a service group: an origin and destination, its trains and their pattern."""
    origin: str
    destination: str
    trains: int = 0
    standard_tph: float = 0.0
    peak_extra: Dict[str, int] = field(default_factory=dict)       # peak name -> extra trains
    first: Optional[int] = None
    last: Optional[int] = None
    journey: Optional[float] = None              # minutes, the median of the standard hour's trains (else all)
    calls: List[str] = field(default_factory=list)     # the commonest stopping pattern (station names)
    patterns: int = 0                            # how many stopping patterns its trains have
    via: str = ""                                # the commonest pattern's first stop that sets it apart

    @property
    def name(self) -> str:
        return f"{self.origin} to {self.destination}"


@dataclass
class GroupSummary:
    code: str
    description: str
    trains: int = 0
    routes: List[RouteSummary] = field(default_factory=list)
    diagrams: List[str] = field(default_factory=list)        # the unit diagrams working any of its trains
    only_here: int = 0                                         # ... that work no other group's trains that day
    most_units: int = 0                                        # the most of its units in service at once
    most_at: Optional[int] = None
    stock: Counter = field(default_factory=Counter)           # fleet -> trains it works (each unit once)
    formations: Counter = field(default_factory=Counter)      # cars -> trains
    first: Optional[int] = None
    last: Optional[int] = None

    @property
    def standard_tph(self) -> float:
        return round(sum(r.standard_tph for r in self.routes), 1)

    def peak_extra(self, peak: str) -> int:
        return sum(r.peak_extra.get(peak, 0) for r in self.routes)


@dataclass
class DaySummary:
    day: int
    groups: List[GroupSummary]
    units_available: Dict[str, int] = field(default_factory=dict)   # fleet -> units available (fleet data)


def _versions_on(routes: Sequence, day: int) -> List:
    """Each train once on `day`: the STP (or draft) version over the LTP one, the first of equals (as every reader
    of the plan picks them: rstools.statspack.model.on_day)."""
    best: Dict[str, object] = {}
    for r in routes:
        if day not in r.days or not r.points:
            continue
        old = best.get(r.train)
        if old is None or plan_rank(r.plan) > plan_rank(old.plan):               # type: ignore[attr-defined]
            best[r.train] = r
    return list(best.values())


def _middle(r) -> float:
    return (r.start + r.end) / 2


def _calls(r) -> Tuple[str, ...]:
    """The stations a train calls at for passengers, between its first and last."""
    return tuple(_plain(p.name) for p in r.points[1:-1] if p.stops and p.passenger)


def _cars(fleets: Sequence[str], cars_of: Dict[str, Optional[int]]) -> Optional[int]:
    got = [cars_of.get(f) for f in fleets]
    return sum(c for c in got if c) if got and all(got) else None


def summarise(routes: Sequence, day: int, descriptions: Dict[str, str],
              cars_of: Optional[Dict[str, Optional[int]]] = None,
              available: Optional[Dict[str, int]] = None) -> DaySummary:
    """The summary of one day of a plan (route.Route trains of an Attune XML; other operators' trains and empty
    stock are left out)."""
    cars_of = cars_of or {}
    trains = [r for r in _versions_on(routes, day)
              if not getattr(r, "operator", "") and r.headcode[:1] in PASSENGER and len(r.headcode) >= 2]
    by_code: Dict[str, List] = defaultdict(list)
    for r in trains:
        by_code[r.headcode[:2].upper()].append(r)
    by_group: Dict[str, List] = defaultdict(list)          # a headcode group both SN and GN use is two groups
    group_desc: Dict[str, str] = {}
    for code, rs in by_code.items():
        areas = Counter(_area(r) for r in rs)
        areas.pop("", None)
        shared = len(set(areas) & {"SN", "GN"}) > 1
        usual = areas.most_common(1)[0][0] if areas else ""
        text = descriptions.get(code, "")
        for r in rs:
            area = _area(r) or usual                    # (a train with no units: its group's usual part)
            key = f"{code} {area}" if shared else code
            by_group[key].append(r)
            # a part the shared description does not name (Thameslink's 1C) is described from its routes; a
            # shared description where only one part runs that day: that part's
            group_desc[key] = ((_description(text, area) if f"{area}:" in text else "") if shared else
                               _description(text, usual))
    groups_of_diagram: Dict[str, set] = defaultdict(set)
    for code, rs in by_group.items():
        for r in rs:
            for d in r.units:
                groups_of_diagram[d].add(code)
    out: List[GroupSummary] = []
    for code in sorted(by_group):
        rs = sorted(by_group[code], key=lambda r: (r.start, r.train))
        g = GroupSummary(code, group_desc.get(code, ""), len(rs), first=rs[0].start, last=rs[-1].start)
        diagrams = sorted({d for r in rs for d in r.units})
        g.diagrams = diagrams
        g.only_here = sum(1 for d in diagrams if groups_of_diagram[d] == {code})
        g.most_units, g.most_at = _most_at_once([(r.start, r.end, len(r.units)) for r in rs])
        for r in rs:
            per_unit = r.unit_fleets if r.unit_fleets and all(r.unit_fleets) else list(r.fleets)
            for f in per_unit:
                g.stock[f] += 1
            cars = _cars(per_unit, cars_of)
            if cars:
                g.formations[cars] += 1
        if not g.description:
            ends = Counter(" - ".join(sorted((_plain(r.points[0].name), _plain(r.points[-1].name)))) for r in rs)
            g.description = "; ".join(e for e, _n in ends.most_common(2))
        g.routes = _routes(rs)
        out.append(g)
    return DaySummary(day, out, dict(available or {}))


def _most_at_once(spans: Sequence[Tuple[float, float, int]]) -> Tuple[int, Optional[int]]:
    """The most units in service at once (each train's units from its start to its end) and when."""
    events = sorted([(a, n) for a, _b, n in spans] + [(b, -n) for _a, b, n in spans], key=lambda e: (e[0], e[1]))
    now = best = 0
    when: Optional[int] = None
    for t, n in events:
        now += n
        if now > best:
            best, when = now, int(t)
    return best, when


def _routes(rs: Sequence) -> List[RouteSummary]:
    by_route: Dict[Tuple[str, str], List] = defaultdict(list)
    for r in rs:
        by_route[(_plain(r.points[0].name), _plain(r.points[-1].name))].append(r)
    out = []
    hours = (STANDARD[1] - STANDARD[0]) / 3600
    for (a, b), trains in sorted(by_route.items(), key=lambda kv: (-len(kv[1]), kv[0])):
        line = RouteSummary(a, b, len(trains), first=min(r.start for r in trains), last=max(r.start for r in trains))
        standard = [r for r in trains if STANDARD[0] <= _middle(r) < STANDARD[1]]
        line.standard_tph = round(len(standard) / hours, 1)
        for name, s, e in PEAKS:
            inside = sum(1 for r in trains if s <= _middle(r) < e)
            line.peak_extra[name] = max(0, inside - round(line.standard_tph * (e - s) / 3600))
        timed = standard or list(trains)
        line.journey = statistics.median((r.end - r.start) / 60 for r in timed)
        patterns = Counter(_calls(r) for r in timed)
        line.patterns = len(Counter(_calls(r) for r in trains))
        line.calls = list(patterns.most_common(1)[0][0]) if patterns else []
        out.append(line)
    return out


def summarise_xml(path: str, day: int, descriptions: Dict[str, str],
                  cars_of: Optional[Dict[str, Optional[int]]] = None,
                  available: Optional[Dict[str, int]] = None) -> DaySummary:
    """summarise() of an Attune XML's trains of `day`, each with the unit diagrams working it."""
    from rstools.trackmap.route import trains_on
    return summarise(trains_on(path, day), day, descriptions, cars_of, available)


def fleet_figures() -> Tuple[Dict[str, Optional[int]], Dict[str, int]]:
    """Each fleet's cars per unit and units available, from the fleet data (Settings > Fleet data)."""
    from .fleet import FleetTable
    rows = FleetTable.load().rows
    return {f.cls: f.cars for f in rows}, {f.cls: f.available for f in rows if f.available}


# ------------------------------------------------------------------------------------------------ the reports
GROUP_HEADERS = ["Group", "Description", "Trains", "Standard hour (tph)", "Morning peak extra", "Evening peak extra",
                 "Diagrams", "Diagrams only on it", "Most units in service", "At", "Stock", "Formations",
                 "First", "Last"]
ROUTE_HEADERS = ["Group", "Route", "Trains", "Standard hour (tph)", "Morning peak extra", "Evening peak extra",
                 "Journey (min)", "First", "Last", "Stopping patterns", "Usual calls (standard hour)"]


def _stock(c: Counter) -> str:
    return ", ".join(f"{f} ({n})" for f, n in sorted(c.items(), key=lambda kv: (-kv[1], kv[0])))


def _formations(c: Counter) -> str:
    return ", ".join(f"{cars} car ({n})" for cars, n in sorted(c.items()))


def _tph(v: float) -> str:
    return f"{v:g}"


def summary_reports(s: DaySummary) -> List[Report]:
    """The day's summary as reports: one row per service group, one per route, and the units the fleet data
    gives for each fleet the groups use."""
    day = DAY_NAMES[s.day][:3]
    groups, kinds = [], []
    for g in s.groups:
        groups.append([g.code, g.description, g.trains, _tph(g.standard_tph), g.peak_extra(PEAKS[0][0]),
                       g.peak_extra(PEAKS[1][0]), len(g.diagrams), g.only_here, g.most_units, _hhmm(g.most_at),
                       _stock(g.stock), _formations(g.formations), _hhmm(g.first), _hhmm(g.last)])
        kinds.append("body")
    total_trains = sum(g.trains for g in s.groups)
    all_diagrams = {d for g in s.groups for d in g.diagrams}
    groups.append(["All", plural(len(s.groups), "service group"), total_trains,
                   _tph(round(sum(g.standard_tph for g in s.groups), 1)),
                   sum(g.peak_extra(PEAKS[0][0]) for g in s.groups), sum(g.peak_extra(PEAKS[1][0]) for g in s.groups),
                   len(all_diagrams), "", "", "", "", "", "", ""])
    kinds.append("total")
    routes = []
    for g in s.groups:
        for r in g.routes:
            routes.append([g.code, r.name, r.trains, _tph(r.standard_tph), r.peak_extra.get(PEAKS[0][0], 0),
                           r.peak_extra.get(PEAKS[1][0], 0), round(r.journey) if r.journey is not None else "",
                           _hhmm(r.first), _hhmm(r.last), r.patterns, ", ".join(r.calls) or "Non-stop"])
    stock: Counter = Counter()
    for g in s.groups:
        stock.update(g.stock)
    fleets = [[f, n, s.units_available.get(f, "")] for f, n in sorted(stock.items(), key=lambda kv: (-kv[1], kv[0]))]
    note = (f"Passenger trains of {DAY_NAMES[s.day]} by headcode group. Standard hour: the average hour from "
            f"{_hhmm(STANDARD[0])} to {_hhmm(STANDARD[1])}; peak extra: trains in the peak beyond that rate "
            "(07:00-10:00, 16:00-19:00), each train counted when half way through its journey.")
    return [Report(f"Summary {day}", f"Timetable summary - {DAY_NAMES[s.day]}", GROUP_HEADERS, groups, kinds, note),
            Report(f"Routes {day}", f"Routes - {DAY_NAMES[s.day]}", ROUTE_HEADERS, routes, [], ""),
            Report(f"Stock {day}", f"Stock - {DAY_NAMES[s.day]}", ["Fleet", "Units on trains (each train once)",
                                                                   "Units available (fleet data)"], fleets, [], "")]


# ------------------------------------------------------------------------------------------------ two plans
CHANGE_HEADERS = ["Group", "Description", "What changed", "Trains (original)", "Trains (updated)",
                  "Standard hour (original)", "Standard hour (updated)", "Diagrams (original)", "Diagrams (updated)",
                  "Most units (original)", "Most units (updated)", "Stock (original)", "Stock (updated)"]
ROUTE_CHANGE_HEADERS = ["Group", "Route", "What changed", "Trains (original)", "Trains (updated)",
                        "Standard hour (original)", "Standard hour (updated)", "Journey (original)",
                        "Journey (updated)", "First (original)", "First (updated)", "Last (original)",
                        "Last (updated)", "Calls added", "Calls removed"]


def _signed(n: float) -> str:
    return f"{n:+g}" if n else "0"


def compare_reports(old: DaySummary, new: DaySummary) -> Tuple[List[Report], int]:
    """What changed between two plans' summaries of the same day: each service group and route new, gone or with
    changed figures (only changed ones are listed); and how many changes there were."""
    day = DAY_NAMES[new.day][:3]
    a = {g.code: g for g in old.groups}
    b = {g.code: g for g in new.groups}
    rows, route_rows, changes = [], [], 0
    for code in sorted(set(a) | set(b)):
        ga, gb = a.get(code), b.get(code)
        what = []
        if ga is None:
            what.append("New service group")
        elif gb is None:
            what.append("No longer runs")
        else:
            if ga.trains != gb.trains:
                what.append(f"{_signed(gb.trains - ga.trains)} trains")
            if ga.standard_tph != gb.standard_tph:
                what.append(f"standard hour {_tph(ga.standard_tph)} to {_tph(gb.standard_tph)} tph")
            for name, _s, _e in PEAKS:
                if ga.peak_extra(name) != gb.peak_extra(name):
                    what.append(f"{name.lower()} extras {ga.peak_extra(name)} to {gb.peak_extra(name)}")
            if len(ga.diagrams) != len(gb.diagrams):
                what.append(f"{_signed(len(gb.diagrams) - len(ga.diagrams))} diagrams")
            if set(ga.stock) != set(gb.stock):
                what.append("stock changed")
        g = gb or ga
        assert g is not None
        if what:
            changes += 1
            rows.append([code, g.description, "; ".join(what),
                         ga.trains if ga else "", gb.trains if gb else "",
                         _tph(ga.standard_tph) if ga else "", _tph(gb.standard_tph) if gb else "",
                         len(ga.diagrams) if ga else "", len(gb.diagrams) if gb else "",
                         ga.most_units if ga else "", gb.most_units if gb else "",
                         _stock(ga.stock) if ga else "", _stock(gb.stock) if gb else ""])
        ra = {r.name: r for r in (ga.routes if ga else [])}
        rb = {r.name: r for r in (gb.routes if gb else [])}
        for name in sorted(set(ra) | set(rb)):
            x, y = ra.get(name), rb.get(name)
            what = []
            if x is None:
                what.append("New route")
            elif y is None:
                what.append("No longer runs")
            else:
                if x.trains != y.trains:
                    what.append(f"{_signed(y.trains - x.trains)} trains")
                if x.standard_tph != y.standard_tph:
                    what.append(f"standard hour {_tph(x.standard_tph)} to {_tph(y.standard_tph)} tph")
                if x.journey is not None and y.journey is not None and round(x.journey) != round(y.journey):
                    what.append(f"journey {round(x.journey)} to {round(y.journey)} min")
                if x.first != y.first:
                    what.append("first train")
                if x.last != y.last:
                    what.append("last train")
                if x.calls != y.calls:
                    what.append("usual calls")
            if not what:
                continue
            changes += 1
            added = [c for c in (y.calls if y else []) if c not in (x.calls if x else [])]
            gone = [c for c in (x.calls if x else []) if c not in (y.calls if y else [])]
            route_rows.append([code, name, "; ".join(what), x.trains if x else "", y.trains if y else "",
                               _tph(x.standard_tph) if x else "", _tph(y.standard_tph) if y else "",
                               round(x.journey) if x and x.journey is not None else "",
                               round(y.journey) if y and y.journey is not None else "",
                               _hhmm(x.first) if x else "", _hhmm(y.first) if y else "",
                               _hhmm(x.last) if x else "", _hhmm(y.last) if y else "",
                               ", ".join(added) if x and y else "", ", ".join(gone) if x and y else ""])
    note = (f"Passenger service groups and routes of {DAY_NAMES[new.day]} whose trains, trains per hour, peak "
            "extras, diagrams, stock, journey times, first or last trains or usual calls changed.")
    return [Report(f"Changes {day}", f"What changed - {DAY_NAMES[new.day]}", CHANGE_HEADERS, rows, [], note),
            Report(f"Route changes {day}", f"Route changes - {DAY_NAMES[new.day]}", ROUTE_CHANGE_HEADERS,
                   route_rows, [], "")], changes
