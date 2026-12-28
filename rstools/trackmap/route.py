"""A train's whole planned journey from an Attune XML: every timing point it calls at or passes, in order, with its
times, platform, the line it leaves on and the path it takes in, which points are junctions, and the units that work
it; and where it is at any moment by the plan (standing at a call, or between two timing points and how far along),
worked out from the times between the points. Used by Side by side's route pane and to follow a train on the track
map view (the place to show at each moment)."""
from __future__ import annotations

import os
import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Sequence, Set, Tuple, cast

from rstools.plainerror import because
from rstools import coupling
from rstools.naming import plural
from rstools.clock import DAY_SECONDS as DAY
from rstools.clock import clock_half as clock   # ('05:34½': a train's own times; Side by side's route pane imports it)
from rstools.days import DAY_LABELS, days_of_mask

_HEADCODE = re.compile(r"(?<![0-9A-Z])(\d[A-Z]\d{2})(?![0-9])")
_JUNCTION = re.compile(r"\b(?:jn|jcn|jct|junc|junction)\b\.?", re.I)


class RouteError(Exception):
    pass


@dataclass
class Point:
    """One timing point of the journey."""
    loc: str                            # TIPLOC
    name: str
    arr: Optional[int]                  # seconds from the train's day's midnight (past 24:00 after midnight)
    dep: Optional[int]
    plat: str = ""
    stops: bool = True                  # stops here (not a pass)
    passenger: bool = True              # ...for passengers
    line: str = ""                      # the line it leaves on, where the XML gives it
    path: str = ""                      # the path it takes in
    junction: bool = False
    estimated: bool = False             # a time the XML leaves out, estimated from the points either side
    gap: bool = False                   # no leg of the XML joins it to the point before (the legs do not meet)
    line_guess: bool = False            # `line` is BPLAN's likely line (rstools.network.bplan.guess_lines), not given

    @property
    def time(self) -> int:
        """When it is here: its departure (or arrival where it ends, or passing time)."""
        return int(self.dep if self.dep is not None else self.arr if self.arr is not None else 0)

    @property
    def first(self) -> int:
        """When it gets here (its arrival, else its departure or passing time)."""
        return int(self.arr if self.arr is not None else self.time)


def given_line(p: Point) -> str:
    """The line the plan itself gives a timing point ('' where it gives none, or only BPLAN's guess fills it)."""
    return "" if getattr(p, "line_guess", False) else getattr(p, "line", "") or ""


@dataclass
class Route:
    train: str                          # the XML's train id ('1A23XX')
    key: str                            # its trainKey
    plan: str
    days: Set[int]
    points: List[Point]
    units: List[str] = field(default_factory=list)     # the diagrams working it, front first
    fleets: List[str] = field(default_factory=list)
    notes: List[str] = field(default_factory=list)      # what the XML left out and how it was filled in
    operator: str = ""                  # another operator's train (its code), from its own file; '' for GTR's own
    unit_fleets: List[str] = field(default_factory=list)     # each unit's fleet, as `units` ('' where not known)
    lined: bool = False                 # its points given BPLAN's likely lines (rstools.trackmap.running.with_lines)
    service: str = ""                   # another operator's train: Network Rail's train service code, where known

    @property
    def headcode(self) -> str:
        return self.train[:4]

    @property
    def start(self) -> int:
        return self.points[0].time if self.points else 0

    @property
    def end(self) -> int:
        return self.points[-1].first if self.points else 0

    def runs(self, day: int) -> bool:
        return day in self.days

    def days_text(self) -> str:
        return days_text(self.days)

    def label(self) -> str:
        """'1A23 06:12 Brighton – London Victoria (Mon-Fri)'."""
        if not self.points:
            return self.headcode
        return (f"{self.headcode} {clock(self.start)} {self.points[0].name} – {self.points[-1].name}"
                f" ({self.days_text()})")

    def junctions(self) -> List[Point]:
        return [p for p in self.points if p.junction]

    def where(self, t: float) -> "Where":
        """Where the train is at t (seconds from its day's midnight) by the plan."""
        pts = self.points
        if not pts:
            return Where("after", 0, 0, 1.0)
        if t < pts[0].time:
            return Where("before", 0, 0, 0.0)
        if t >= self.end:
            return Where("after", len(pts) - 1, len(pts) - 1, 1.0)
        for i, p in enumerate(pts):
            if p.first <= t < p.time:
                return Where("at", i, i, 0.0)
            if i + 1 < len(pts) and p.time <= t < pts[i + 1].first:
                span = pts[i + 1].first - p.time
                return Where("moving", i, i + 1, (t - p.time) / span if span > 0 else 0.0)
        return Where("after", len(pts) - 1, len(pts) - 1, 1.0)

    def describe(self, t: int) -> str:
        """The train's position in words ('Between Gatwick Airport (dep 06:45) and Three Bridges (pass 06:49)')."""
        w = self.where(t)
        pts = self.points
        if not pts:
            return "No timing points."
        if w.state == "before":
            return f"Not started: leaves {pts[0].name} at {clock(pts[0].time)} (in {_mins(pts[0].time - t)})."
        if w.state == "after":
            return f"Finished: arrived at {pts[-1].name} at {clock(pts[-1].first)} ({_mins(t - pts[-1].first)} ago)."
        if w.state == "at":
            p = pts[w.index]
            plat = f", platform {p.plat}" if p.plat else ""
            return f"At {p.name}{plat}: leaves at {clock(p.time)} (in {_mins(p.time - t)})."
        a, b = pts[w.index], pts[w.next]
        nxt = next((p for p in pts[w.next:] if p.stops), pts[-1])
        how = "arr" if b.stops else "pass"
        text = (f"Between {a.name} ({'dep' if a.stops else 'pass'} {clock(a.time)}) and {b.name} ({how} "
                f"{clock(b.first)}), {round(w.frac * 100)}% of the way")
        if nxt is not b:
            text += f"; next stop {nxt.name} at {clock(nxt.first)}"
        return text + "."

    def stop_at(self, t: int) -> Tuple[int, str]:
        """The point to show the train at, at t: where it stands, else the next place it stops at (where it is
        heading), the first before it starts and the last once it has finished. (index, 'at' / 'next' / ...)."""
        w = self.where(t)
        if w.state in ("before", "after", "at"):
            return w.index, w.state
        j = next((k for k in range(w.next, len(self.points)) if self.points[k].stops), len(self.points) - 1)
        return j, "next"


def unit_fleets(route) -> List[str]:
    """Each of a train's units' fleets, as its units ('' where not known): its unit diagrams' own fleets
    (Route.unit_fleets) when given for every unit, a gap filled when the train has only one fleet; with no
    unit_fleets, its one fleet for every unit, else '' for each (Route.fleets is each fleet once, in no unit's
    order, so it is never paired with the units)."""
    units = list(getattr(route, "units", None) or ())
    own = list(getattr(route, "unit_fleets", None) or ())
    fleets = list(dict.fromkeys(f for f in getattr(route, "fleets", None) or () if f))
    one = fleets[0] if len(fleets) == 1 else ""
    if len(own) == len(units):
        return [f or one for f in own]
    return [one] * len(units)


def formation_text(route) -> str:
    """A train's units with their fleets, front first: '377/4 377401 + 377/4 377402'; the fleets said after the
    units when no unit's fleet is known ('377401 + 387101 (377/4, 387/1)'), '' with no units."""
    units = list(getattr(route, "units", None) or ())
    if not units:
        return ""
    each = unit_fleets(route)
    if any(each):
        return " + ".join(f"{f} {u}".strip() for f, u in zip(each, units))
    fleets = list(dict.fromkeys(f for f in getattr(route, "fleets", None) or () if f))
    return " + ".join(units) + (f" ({', '.join(fleets)})" if fleets else "")


@dataclass
class Where:
    state: str                          # 'before' / 'at' (standing at a call) / 'moving' / 'after'
    index: int                          # the point it is at, or last passed
    next: int                           # the point it is heading for (= index unless moving)
    frac: float                         # how far from index to next (0..1)


@dataclass
class Plan:
    """What a route needs from one XML, read once."""
    path: str
    locations: Dict[str, str]
    trains: Dict[str, List[Route]]      # headcode -> its versions (units not yet filled)
    # trainKey -> (days, units, fleets, the unit diagram that worked it: its fleet is its own, and (17 Dec 2026)
    # that diagram's dates, (first, last) as 'yyyy-mm-dd', '' open)
    workings: Dict[str, List[Tuple[Set[int], List[str], List[str], str, Tuple[str, str]]]]


def _mins(secs: int) -> str:
    m = max(0, int(secs)) // 60
    if m < 1:
        return "under a minute"
    return f"{m} min" if m < 60 else f"{m // 60} h {m % 60:02d} min"


def days_text(days: Set[int]) -> str:
    """'Mon-Fri', 'Sat', 'Mon, Wed'."""
    d = sorted(days)
    if not d:
        return "no days"
    if len(d) == 7:
        return "every day"
    if d == list(range(d[0], d[-1] + 1)) and len(d) > 2:
        return f"{DAY_LABELS[d[0]]}-{DAY_LABELS[d[-1]]}"
    return ", ".join(DAY_LABELS[i] for i in d)


def headcode_in(text: str) -> str:
    """The headcode in a Side by side item's name ('1A23 MO' -> '1A23'), else ''."""
    m = _HEADCODE.search((text or "").upper())
    return m.group(1) if m else ""


def time_in(text: str) -> Optional[int]:
    """The first time in a text ('...|06:12' or '0612'), as seconds, else None."""
    m = re.search(r"(?<!\d)([01]\d|2[0-3])[:.]?([0-5]\d)(?!\d)", text or "")
    return int(m.group(1)) * 3600 + int(m.group(2)) * 60 if m else None


def item_hint(label: str, key: str = "") -> Tuple[str, Optional[Set[int]], Optional[int]]:
    """What a Side by side item says of its train: its headcode, the days written beside it ('1A23 SX'), and the time
    its key ends with (several trains share a headcode: the one starting nearest it is meant)."""
    from rstools.days import days_of_code
    code = headcode_in(label) or headcode_in(key)
    days: Optional[Set[int]] = None
    for word in re.split(r"[\s,;/()]+", label or ""):
        got = days_of_code(word) if word and not _HEADCODE.search(word.upper()) else set()
        if got:
            days = (days or set()) | got
    near = time_in((key or "").rsplit("|", 1)[-1]) if "|" in (key or "") else None
    return code, days, near


def is_junction(name: str) -> bool:
    return bool(_JUNCTION.search(name or ""))


def _leg_line(leg: Dict[str, str]) -> str:
    """The line a leg leaves on (Attune: depLine / line), where the XML gives it."""
    for k in ("depLine", "line", "lineOut"):
        if leg.get(k):
            return leg[k].strip()
    return next((v.strip() for k, v in leg.items() if "line" in k.lower() and not k.lower().startswith("arr")
                 and v.strip()), "")


def _leg_path(leg: Dict[str, str]) -> str:
    """The path a leg takes into its destination (Attune: arrPath / path / arrLine)."""
    for k in ("arrPath", "path", "arrLine"):
        if leg.get(k):
            return leg[k].strip()
    return next((v.strip() for k, v in leg.items() if "path" in k.lower() and "allow" not in k.lower()
                 and v.strip()), "")


def _names(locations: Dict[str, str]):
    """TIPLOC -> name: the XML's own, else the app's list of TIPLOCs (rstools.timetable), else the code itself."""
    from rstools.fsutil import clean_cell
    known: Dict[str, str] = {}
    try:
        from rstools.timetable.base import load_tiplocs
        known = load_tiplocs()
    except Exception as exc:                        # the list is a help only: never stops a route being shown
        from rstools import errorlog
        errorlog.note_once("Train route: the TIPLOC list could not be read", exc)
        known = {}

    def name(loc: str) -> str:
        got = locations.get(loc) or known.get(loc) or known.get(loc.upper()) or loc
        return clean_cell(got.strip() or loc)
    return name


def points_of(legs: Sequence[Dict[str, str]], name=lambda loc: loc) -> Tuple[List[Point], List[str]]:
    """A train's legs as its timing points in order, every one kept: where one leg does not start where the one
    before it ended, both places are timing points (the gap is marked and noted); a time the XML leaves out is
    estimated evenly between the times either side (marked); times run on past 24:00 after midnight and never go
    backwards. Returns (points, notes on what was filled in)."""
    from rstools.attune_xml import secs
    from rstools.clock import unroll
    from rstools.fsutil import clean_cell
    rows: List[dict] = []
    gaps: List[str] = []
    for leg in legs:
        origin = (leg.get("origin") or "").strip()
        dep = secs(leg.get("dep")) if leg.get("dep") else secs(leg.get("depPub"))
        last = rows[-1] if rows else None
        if last is not None and last["loc"] == origin and last["dep"] is None:
            last["dep"] = dep                       # the train calls or passes here between two legs
            last["plat"] = leg.get("depPlat") or last["plat"]
            last["line"] = _leg_line(leg)
        else:
            if last is not None:
                gaps.append(f"{name(last['loc'])} – {name(origin)}")
            rows.append({"loc": origin, "arr": None, "dep": dep, "plat": leg.get("depPlat") or "",
                         "kind": leg.get("depStopType", ""), "line": _leg_line(leg), "path": "",
                         "gap": last is not None})
        dest = (leg.get("dest") or "").strip()
        arr = secs(leg.get("arr")) if leg.get("arr") else secs(leg.get("arrPub"))
        rows.append({"loc": dest, "arr": arr, "dep": None, "plat": leg.get("arrPlat") or "",
                     "kind": leg.get("arrStopType", ""), "line": "", "path": _leg_path(leg), "gap": False})
    rows = [r for r in rows if r["loc"]]
    if not rows:
        return [], []
    times = unroll([v for r in rows for v in (r["arr"], r["dep"])])
    flat: List[Optional[int]] = []
    for i, r in enumerate(rows):
        r["arr"], r["dep"] = times[2 * i], times[2 * i + 1]
        flat.append(r["arr"] if r["arr"] is not None else r["dep"])
    known = [i for i, v in enumerate(flat) if v is not None]
    estimated = 0
    for i, r in enumerate(rows):
        if flat[i] is not None:
            continue
        before = max((k for k in known if k < i), default=None)
        after = min((k for k in known if k > i), default=None)
        if before is not None and after is not None:
            a, b = cast(int, flat[before]), cast(int, flat[after])
            v = a + (b - a) * (i - before) // (after - before)
        elif before is not None or after is not None:
            v = cast(int, flat[cast(int, before if before is not None else after)])
        else:
            v = 0
        r["arr"] = r["dep"] = v
        r["estimated"] = True
        estimated += 1
    pts: List[Point] = []
    floor = None
    for i, r in enumerate(rows):
        arr, dep = r["arr"], r["dep"]
        if floor is not None:                       # never backwards (a slip in the XML)
            arr = None if arr is None else max(arr, floor)
            dep = None if dep is None else max(dep, floor)
        if arr is not None and dep is not None and dep < arr:
            dep = arr
        floor = dep if dep is not None else arr if arr is not None else floor
        end = i in (0, len(rows) - 1)
        loc_name = name(r["loc"])
        pts.append(Point(clean_cell(r["loc"]), loc_name, arr, dep, clean_cell(r["plat"]), r["kind"] != "P" or end,
                         r["kind"] not in ("P", "N"), clean_cell(r["line"]), clean_cell(r["path"]),
                         is_junction(loc_name), bool(r.get("estimated")), r["gap"]))
    notes = []
    if estimated:
        notes.append(f"{plural(estimated, 'time')} not in the XML, estimated from the points "
                     "either side (shown ~)")
    if gaps:
        notes.append("The XML's legs do not meet between " + ", ".join(gaps[:4])
                     + (f" and {len(gaps) - 4} more" if len(gaps) > 4 else "")
                     + ": the train is taken to run straight from one to the next")
    return pts, notes


def read_plan(path: str) -> Plan:
    """Every train in an Attune XML with its timing points, and the units working each (read through
    rstools.safexml's checks). Raises RouteError with a plain message for a file that cannot be used."""
    from rstools import attune_xml as AX
    from rstools.fsutil import clean_cell
    name = os.path.basename(path)
    locations: Dict[str, str] = {}
    raw: List[Tuple[str, str, str, Set[int], List[dict]]] = []
    workings: Dict[str, List[Tuple[Set[int], List[str], List[str], str, Tuple[str, str]]]] = {}
    units = AX.UnitDiagramParser()
    cur: Optional[dict] = None
    legs: List[dict] = []
    seen = False
    try:
        for event, tag, el in AX.walk(path):
            got = units.feed(event, tag, el)
            if got is not None:
                days = days_of_mask(got.days_mask)
                for m in got.moves:
                    if m.key and days:
                        workings.setdefault(m.key, []).append((days, list(m.coupled) or [got.key], [got.fleet],
                                                               got.key, (got.start[:10], got.end[:10])))
                continue
            if units.inside:
                continue
            if event == "start":
                if tag == "diagramExchange":
                    seen = True
                elif tag == "train":
                    cur = {"id": el.get("id", ""), "key": el.get("trainKey", ""), "plan": AX.plan_type(el.attrib),
                           "days": days_of_mask(el.get("daysRun", ""))}
                    legs = []
                continue
            if tag == "leg" and cur is not None:
                legs.append(dict(el.attrib))
            elif tag == "train" and cur is not None:
                if legs and cur["id"]:
                    raw.append((cur["id"], cur["key"], cur["plan"], cur["days"], legs))
                cur = None
                el.clear()
            elif tag == "location":
                loc = AX.location(el)
                if loc:
                    locations[loc[0]] = loc[1]
                el.clear()
    except ET.ParseError as exc:
        raise RouteError(f"'{name}' could not be read as XML ({because(exc)}). Check it is a complete Attune export.")
    except OSError as exc:
        raise RouteError(f"'{name}' could not be opened: {because(exc)}")
    if not seen and not raw:
        raise RouteError(f"'{name}' is not an Attune diagram XML. Choose the diagram XML exported from Attune.")
    names = _names(locations)
    trains: Dict[str, List[Route]] = {}
    for tid, key, plan, days, lg in raw:
        pts, notes = points_of(lg, names)
        if pts:
            trains.setdefault(tid[:4].upper(), []).append(Route(clean_cell(tid), key, plan, days, pts, notes=notes))
    for versions in trains.values():
        versions.sort(key=lambda r: (r.start, sorted(r.days)))
    return Plan(path, locations, trains, workings)


def plan_of(path: str) -> Plan:
    """The XML read once while it is unchanged (rstools.filecache)."""
    from rstools import filecache
    if not os.path.isfile(path):
        from rstools.fsutil import no_file
        raise RouteError(no_file(path))
    return filecache.remember(read_plan, path)


def _with_units(plan: Plan, r: Route, day: Optional[int]) -> Route:
    work = [w for w in plan.workings.get(r.key, []) if day is None or day in w[0]]
    units = list(dict.fromkeys(u for w in work for u in w[1]))
    if day is not None and len(units) > 1:
        # (17 Dec 2026) only the units that run together on one date: diagrams of a date split that work the train
        # on different dates (BI125, and BI214 in the summer) are one unit, the one with the most dates
        ranges: Dict[Tuple[int, str, str], Set[Tuple[str, str]]] = {}
        for w in work:
            ranges.setdefault((day, w[3], r.key), set()).add(w[4])
        dates = {k: tuple(sorted(v)) for k, v in ranges.items()}
        own = max(work, key=lambda w: sum(coupling.span(x) for x in dates[(day, w[3], r.key)]))[3]
        units = coupling.together(units, day, own, r.key, dates)
    fleets = list(dict.fromkeys(f for w in work for f in w[2] if f))
    fleet_of = {w[3]: w[2][0] for w in work if w[2] and w[2][0]}    # each unit diagram's own fleet
    return Route(r.train, r.key, r.plan, r.days, r.points, units, fleets, r.notes,
                 unit_fleets=[fleet_of.get(u, "") for u in units])


def routes_for(path: str, headcode: str, day: Optional[int] = None, near: Optional[int] = None) -> List[Route]:
    """The versions of a train (by headcode) in the XML: those running on `day` when it is given (all of them when
    none does), the one starting nearest `near` (seconds) first, else in time order; each with its units."""
    plan = plan_of(path)
    versions = plan.trains.get((headcode or "")[:4].upper(), [])
    if day is not None and any(r.runs(day) for r in versions):
        versions = [r for r in versions if r.runs(day)]
    if near is not None:
        versions = sorted(versions, key=lambda r: (min(abs(r.start - near), abs(r.start - near - DAY)), r.start))
    return [_with_units(plan, r, day) for r in versions]


def trains_on(path: str, day: int) -> List[Route]:
    """Every train running on `day`, in time order (to pick one to follow)."""
    plan = plan_of(path)
    out = [_with_units(plan, r, day) for vs in plan.trains.values() for r in vs if r.runs(day) and r.points]
    return sorted(out, key=lambda r: (r.start, r.headcode))


def still_running(path: str, day: int) -> List[Route]:
    """The trains of the day before `day` still running after midnight, as copies on `day`'s clock (their times
    before midnight negative): the map shows them on their way in the small hours."""
    return carried_over(trains_on(path, (day - 1) % 7), day)


def days_run(path: str) -> List[int]:
    """The weekdays (0 = Monday) the XML has trains on."""
    return sorted({d for vs in plan_of(path).trains.values() for r in vs if r.points for d in r.days if 0 <= d < 7})


def carried_over(routes: Sequence[Route], day: int) -> List[Route]:
    """Those of the day before's trains (`routes`) still running after midnight, as copies on `day`'s clock."""
    from dataclasses import replace
    out = []
    for r in routes:
        if r.end <= DAY:
            continue
        pts = [replace(p, arr=None if p.arr is None else p.arr - DAY, dep=None if p.dep is None else p.dep - DAY)
               for p in r.points]
        out.append(replace(r, points=pts, days={day}))
    return out


def running_now(routes: Sequence[Route], day: int, t: int) -> Tuple[Optional[Route], int, int]:
    """The version running at t on `day` (one that started the day before and runs past midnight counts too):
    (it, the day it started, t on its own clock - past 24:00 for the day before's); else the next one to start that
    day, else the first. (None, day, t) when there is none."""
    for r in routes:
        if r.runs(day) and r.start <= t <= r.end:
            return r, day, t
        if r.runs((day - 1) % 7) and r.end > DAY and r.start <= t + DAY <= r.end:
            return r, (day - 1) % 7, t + DAY
    later = [r for r in routes if r.runs(day) and r.start > t]
    if later:
        return min(later, key=lambda r: r.start), day, t
    return (routes[0], day, t) if routes else (None, day, t)


def follow_when(route: Route, shown_day: Optional[int], shown_t: int, t: Optional[int] = None,
                day: Optional[int] = None) -> Tuple[int, int]:
    """(day, time) to show a followed train at: `day` (the day it started, e.g. the night before, from running_now)
    when it runs then, else the day shown when it runs then, else its first day; `t` when given, else the time shown
    when that is within half an hour of its run, else a minute before it starts."""
    pick = next((d for d in (day, shown_day) if d is not None and route.runs(d)), None)
    if pick is None:
        pick = min(route.days) if route.days else 0
    if t is None:
        t = shown_t if route.start - 1800 <= shown_t <= route.end + 1800 else route.start - 60
    return pick, t


def place_of(locations: Dict[str, str], loc: str) -> str:
    """The station or siding (as the track map view names places) a timing point is part of."""
    from .occupancy import parent_of, whole_place
    return whole_place(locations, parent_of(locations, locations.get(loc, loc)))


def follow_target(path: str, route: Route, t: int) -> Tuple[str, str, int]:
    """Where to show a followed train on the track map at t: (place, the point's TIPLOC, its index); the place it
    stands at, else the next place it stops at. With no XML (`path` ''), places are named from the route itself."""
    i, _state = route.stop_at(t)
    p = route.points[i]
    locations = {q.loc: q.name for q in route.points}
    if path:                                    # (a place the XML gives no name goes by the app's own, not its code)
        locations.update(plan_of(path).locations)
    return place_of(locations, p.loc), p.loc, i


# --------------------------------------------------------------------------- two versions of a train compared
@dataclass
class Comparison:
    """The same train in two plans (Side by side's original and updated), for the track map view: the updated
    version drawn as usual, the original as a ghost beside it, and what changed in words."""
    a: Optional[Route]                  # original (None: the train is new)
    b: Optional[Route]                  # updated (None: the train was taken off)
    xml_a: str
    xml_b: str
    names: Tuple[str, str] = ("Original", "Updated")
    changes: List[str] = field(default_factory=list)
    notes: List[str] = field(default_factory=list)     # Side by side's own words for the differences

    @property
    def headcode(self) -> str:
        r = self.b or self.a
        return r.headcode if r is not None else ""

    @property
    def start(self) -> int:
        return min(r.start for r in (self.a, self.b) if r is not None)

    @property
    def end(self) -> int:
        return max(r.end for r in (self.a, self.b) if r is not None)

    def lead(self, t: int) -> Tuple[Optional[Route], str]:
        """The version the map follows at t: the updated one while it runs (or is yet to), else the original
        while that runs; with its XML."""
        b, a = self.b, self.a
        if b is not None and (a is None or t <= b.end or not a.start <= t <= a.end):
            return b, self.xml_b
        return a, self.xml_a

    def describe(self, t: int) -> List[Tuple[str, str]]:
        """Where each version is at t: [(name, words)]."""
        out = []
        for name, r in zip(self.names, (self.a, self.b)):
            out.append((name, r.describe(t) if r is not None else "Not in this plan."))
        return out


def _gap_words(secs: int) -> str:
    m = round(abs(secs) / 60)
    if m == 0:
        return "under a minute " + ("later" if secs > 0 else "earlier")
    return f"{m} min {'later' if secs > 0 else 'earlier'}"


def _when(p: Point) -> str:
    if p.stops:
        parts = []
        if p.arr is not None:
            parts.append(f"arr {clock(p.arr)}")
        if p.dep is not None:
            parts.append(f"dep {clock(p.dep)}")
        return " ".join(parts) or clock(p.time)
    return f"pass {clock(p.time)}"


def compare_routes(a: Optional[Route], b: Optional[Route], names: Tuple[str, str] = ("Original", "Updated"),
                   limit: int = 40) -> List[str]:
    """What changed from version a to version b of a train, in words, most telling first: days, start and end,
    timing points added or taken off, calls made or dropped, times, platforms, lines and paths, units."""
    import difflib
    if a is None and b is None:
        return []
    if a is None:
        return [f"New in the {names[1].lower()} plan: {cast(Route, b).label()}."]
    if b is None:
        return [f"Taken off in the {names[1].lower()} plan (was {a.label()})."]
    out: List[str] = []
    if a.days != b.days:
        out.append(f"Days: {a.days_text()} -> {b.days_text()}")
    pa, pb = a.points, b.points
    if pa and pb and pa[0].loc != pb[0].loc:
        out.append(f"Starts at {pb[0].name} (was {pa[0].name})")
    if pa and pb and pa[-1].loc != pb[-1].loc:
        out.append(f"Terminates at {pb[-1].name} (was {pa[-1].name})")
    if a.start != b.start:
        out.append(f"Leaves {clock(b.start)} (was {clock(a.start)}, {_gap_words(b.start - a.start)})")
    if a.end != b.end:
        out.append(f"Arrives {clock(b.end)} (was {clock(a.end)}, {_gap_words(b.end - a.end)})")
    detail: List[str] = []
    sm = difflib.SequenceMatcher(a=[p.loc for p in pa], b=[p.loc for p in pb], autojunk=False)
    for op, i1, i2, j1, j2 in sm.get_opcodes():
        if op in ("delete", "replace"):
            for p in pa[i1:i2]:
                detail.append(f"No longer {'calls at' if p.stops else 'passes'} {p.name} (was {_when(p)})")
        if op in ("insert", "replace"):
            for p in pb[j1:j2]:
                detail.append(f"Now {'calls at' if p.stops else 'passes'} {p.name} ({_when(p)})")
        if op != "equal":
            continue
        for x, y in zip(pa[i1:i2], pb[j1:j2]):
            bits = []
            told = (x is pa[0] and y is pb[0] and a.start != b.start
                    and x.first == x.time and y.first == y.time) or (
                x is pa[-1] and y is pb[-1] and a.end != b.end and x.time == x.first and y.time == y.first)
            if x.stops != y.stops:
                bits.append("now stops" if y.stops else "now passes")
            if (x.arr, x.dep) != (y.arr, y.dep) and (x.time != y.time or x.first != y.first) and not told:
                bits.append(f"{_when(x)} -> {_when(y)}")
            if x.plat != y.plat and (x.plat or y.plat):
                bits.append(f"platform {x.plat or '-'} -> {y.plat or '-'}")
            lx, ly = given_line(x), given_line(y)             # (BPLAN's guesses are not the plan's)
            if lx != ly and (lx or ly):
                bits.append(f"line {lx or '-'} -> {ly or '-'}")
            if x.path != y.path and (x.path or y.path):
                bits.append(f"path {x.path or '-'} -> {y.path or '-'}")
            if bits:
                detail.append(f"{y.name}: " + "; ".join(bits))
    jn_a = [p.name for p in a.junctions()]
    jn_b = [p.name for p in b.junctions()]
    if jn_a != jn_b:
        out.append("Junctions: " + (", ".join(jn_b) or "none") + " (was " + (", ".join(jn_a) or "none") + ")")
    if a.units != b.units and (a.units or b.units):
        out.append(f"Units: {' + '.join(b.units) or '-'} (was {' + '.join(a.units) or '-'})")
    out += detail
    if not out:
        out.append("The planned route and times are the same in both plans.")
    if len(out) > limit:
        out = out[:limit] + [f"... and {len(out) - limit} more"]
    return out


def compare_for(xml_a: str, xml_b: str, headcode: str, day: Optional[int] = None, near: Optional[int] = None,
                train: str = "", names: Tuple[str, str] = ("Original", "Updated"),
                notes: Sequence[str] = ()) -> Comparison:
    """A train (by headcode) in both plans, the versions running on `day` that start nearest `near` (the very
    train id `train` when given), with what changed. Raises RouteError when neither plan has it."""
    def pick(path: str) -> Optional[Route]:
        if not path:
            return None
        found = routes_for(path, headcode, day, near)
        exact = [r for r in found if train and r.train == train]
        return (exact or found)[0] if (exact or found) else None
    a, b = pick(xml_a), pick(xml_b)
    if a is None and b is None:
        raise RouteError(f"{headcode} is not a train in {os.path.basename(xml_a)} or {os.path.basename(xml_b)}.")
    if a is not None and b is not None and near is None:          # both nearest each other
        found = routes_for(xml_b, headcode, day, a.start)
        b = found[0] if found else b
    return Comparison(a, b, xml_a, xml_b, names, compare_routes(a, b, names), list(notes))


# --------------------------------------------------------------------------- trains from Side by side's own files
def _time_of(text) -> Optional[int]:
    """'0552', '05a52½', '05:52' -> seconds (a half minute as 30); None for anything else (rstools.clock)."""
    from rstools.clock import plain_secs
    return plain_secs(text)


def _codes_by_name() -> Dict[str, str]:
    from rstools.timetable.base import load_tiplocs
    out: Dict[str, str] = {}
    for code, name in load_tiplocs().items():
        out.setdefault(" ".join(name.casefold().split()), code)
    return out


def _days_of(text, exact=None) -> Set[int]:
    from rstools.days import days_of_code
    if exact:
        return set(exact)
    found = days_of_code(str(text or ""))
    return set(found) if found else set(range(7))


def _route_from_rows(train: str, days: Set[int], rows: List[dict], plan: str) -> Route:
    """Timing points from rows of {loc, name, arr, dep, plat, line, stops} (times in seconds or None): run on past
    midnight, missing times estimated between their neighbours, never backwards."""
    from rstools.clock import unroll
    from rstools.fsutil import clean_cell
    rows = [r for r in rows if r["loc"]]
    times = unroll([v for r in rows for v in (r["arr"], r["dep"])])
    for i, r in enumerate(rows):
        r["arr"], r["dep"] = times[2 * i], times[2 * i + 1]
    flat = [r["arr"] if r["arr"] is not None else r["dep"] for r in rows]
    known = [i for i, v in enumerate(flat) if v is not None]
    estimated = 0
    for i, r in enumerate(rows):
        if flat[i] is not None:
            continue
        before = max((k for k in known if k < i), default=None)
        after = min((k for k in known if k > i), default=None)
        if before is None and after is None:
            continue
        if before is not None and after is not None:
            a, b = cast(int, flat[before]), cast(int, flat[after])
            v = a + (b - a) * (i - before) // (after - before)
        else:
            v = cast(int, flat[cast(int, before if before is not None else after)])
        r["arr"] = r["dep"] = v
        r["estimated"] = True
        estimated += 1
    pts: List[Point] = []
    floor = None
    for i, r in enumerate(rows):
        arr, dep = r["arr"], r["dep"]
        if arr is None and dep is None:
            continue
        if floor is not None:
            arr = None if arr is None else max(arr, floor)
            dep = None if dep is None else max(dep, floor)
        if arr is not None and dep is not None and dep < arr:
            dep = arr
        floor = dep if dep is not None else arr
        name = clean_cell(r["name"]) or r["loc"]
        pts.append(Point(clean_cell(r["loc"]), name, arr, dep, clean_cell(r.get("plat", "")),
                         r.get("stops", True) or i in (0, len(rows) - 1), r.get("stops", True),
                         clean_cell(r.get("line", "")), "", is_junction(name), bool(r.get("estimated"))))
    if pts:                                         # it leaves its first point and arrives at its last
        pts[0].arr = None if pts[0].dep is not None else pts[0].arr
        pts[-1].dep = None if pts[-1].arr is not None else pts[-1].dep
    notes = [f"{plural(estimated, 'time')} not given, estimated from the points either side "
             "(shown ~)"] if estimated else []
    return Route(clean_cell(train), "", plan, days, pts, notes=notes)


def from_print(t) -> Route:
    """A train print's or VPT's train (rstools.timetable.prints.PrintTrain) as a Route: its calls and passes with
    working times (public times where it has no working ones), platforms and lines; locations by their TIPLOC where
    the print gives it, else looked up by name."""
    codes = _codes_by_name()
    rows = []
    for c in t.calls:
        tm = c.times
        arr = next((_time_of(tm[k]) for k in ("wtt_arr", "arr", "pub_arr") if tm.get(k)), None)
        dep = next((_time_of(tm[k]) for k in ("wtt_dep", "dep", "pub_dep") if tm.get(k)), None)
        stops = True
        if arr is None and dep is None and tm.get("pass"):
            dep, stops = _time_of(tm["pass"]), False
        elif arr is None and dep is None and tm.get("time"):
            dep = _time_of(tm["time"])
        f = {k.casefold(): v for k, v in (c.fields or {}).items()}
        name = c.loc.strip()
        loc = (c.tiploc or codes.get(" ".join(name.casefold().split()), "") or name.upper()).strip()
        rows.append({"loc": loc, "name": name, "arr": arr, "dep": dep, "plat": f.get("plat", ""),
                     "line": f.get("line", ""), "stops": stops})
    return _route_from_rows(t.ident or t.headcode, _days_of(t.days, t.dayset), rows, t.source or "")


def from_timetable(t) -> Route:
    """A timetable's train (rstools.timetable.parse.TTrain) as a Route: the arrival and departure times it shows."""
    codes = _codes_by_name()
    rows: List[dict] = []
    for e in t.events:
        secs_ = _time_of(e.time)
        last = rows[-1] if rows else None
        if last is not None and last["name"] == e.name and e.role == "dep" and last["dep"] is None:
            last["dep"] = secs_
            continue
        loc = codes.get(" ".join(e.name.casefold().split()), "") or e.name.strip().upper()
        rows.append({"loc": loc, "name": e.name.strip(), "arr": secs_ if e.role == "arr" else None,
                     "dep": secs_ if e.role != "arr" else None})
    return _route_from_rows(t.raw_id or t.headcode, _days_of(t.days), rows, "")


def route_of_train(train) -> Optional[Route]:
    """A train Side by side compared (a print's, a VPT's or a timetable's) as a Route; None for anything else or
    a train with no times."""
    if train is None:
        return None
    r = from_print(train) if hasattr(train, "calls") else from_timetable(train) if hasattr(train, "events") else None
    return r if r is not None and r.points else None


def from_plan_train(t, names: Dict[str, str], operator: str = "") -> Route:
    """Another operator's train as the station book reads it (rstools.stationbook.Train, from an Attune XML, VPT,
    CIF or F3 print) as a Route: its calls and passes with their working times (already run on past midnight),
    platforms, and the VPT's line codes (`Train.lines`: the leg into call i, so the line call i - 1 leaves on).
    No units: other operators' files carry no unit diagrams the track map can draw."""
    from rstools.fsutil import clean_cell
    calls = [(k, c) for k, c in enumerate(t.calls) if c.arr is not None or c.dep is not None]
    lines = getattr(t, "lines", {}) or {}
    pts: List[Point] = []
    for i, (k, c) in enumerate(calls):
        name = clean_cell(names.get(c.loc, "")) or clean_cell(c.loc)
        line = clean_cell(lines.get(k + 1, ""))
        pts.append(Point(clean_cell(c.loc), name, c.arr, c.dep, clean_cell(c.plat or ""),
                         bool(c.stops) or i in (0, len(calls) - 1), bool(c.passenger), line, "", is_junction(name)))
    if pts:                                         # it leaves its first point and arrives at its last
        if pts[0].dep is not None:
            pts[0].arr = None
        if pts[-1].arr is not None:
            pts[-1].dep = None
    floor: Optional[int] = None                     # never backwards (a time the file gives out of order)
    for p in pts:
        if floor is not None:
            p.arr = None if p.arr is None else max(p.arr, floor)
            p.dep = None if p.dep is None else max(p.dep, floor)
        if p.arr is not None and p.dep is not None and p.dep < p.arr:
            p.dep = p.arr
        floor = p.dep if p.dep is not None else p.arr
    return Route(clean_cell(t.id), "", t.plan, set(t.days), pts, operator=clean_cell(operator),
                 service=clean_cell(getattr(t, "service", "") or ""))


VPT_MATCH = 300                     # seconds: a VPT train starting this near an XML train's start (same headcode,
                                    # same first point) is the same train


def with_running_lines(routes: Sequence[Route], vpt: Sequence[Route]) -> Tuple[List[Route], int]:
    """The XML's trains with the timing points of the same trains in a VPT of the same timetable: its passing points,
    platforms and line codes (the Attune XML gives no running lines), so a train keeps to the line it is booked on
    and passes the junctions and stations between its stops. A train is the VPT train with its headcode starting at
    the same first point within VPT_MATCH seconds of it (the nearest); a platform the XML gives is kept. Trains with
    no such VPT train are as they were. (the trains, how many were matched)."""
    by_code: Dict[str, List[Route]] = {}
    for v in vpt:
        if v.points:
            by_code.setdefault(v.headcode, []).append(v)
    out: List[Route] = []
    matched = 0
    for r in routes:
        cands = [v for v in by_code.get(r.headcode, ()) if r.points and v.points[0].loc == r.points[0].loc
                 and abs(v.start - r.start) <= VPT_MATCH]
        if not cands:
            out.append(r)
            continue
        v = min(cands, key=lambda c: abs(c.start - r.start))
        plats: Dict[str, List[str]] = {}
        for p in r.points:
            plats.setdefault(p.loc, []).append(p.plat)
        pts: List[Point] = []
        for p in v.points:
            own = plats.get(p.loc)
            plat = (own.pop(0) if own else "") or p.plat
            pts.append(Point(p.loc, p.name, p.arr, p.dep, plat, p.stops, p.passenger, given_line(p), p.path,
                             p.junction))
        out.append(Route(r.train, r.key, r.plan, set(r.days), pts, list(r.units), list(r.fleets), list(r.notes),
                         unit_fleets=list(r.unit_fleets)))
        matched += 1
    return out, matched


def compare_trains(a, b, names: Tuple[str, str] = ("Original", "Updated"), notes: Sequence[str] = ()) -> Comparison:
    """Two versions of a train as Side by side has them (no Attune XML needed): their routes and what changed."""
    ra, rb = route_of_train(a), route_of_train(b)
    if ra is None and rb is None:
        raise RouteError("Neither version of this train has any times to show on the map.")
    return Comparison(ra, rb, "", "", names, compare_routes(ra, rb, names), list(notes))
