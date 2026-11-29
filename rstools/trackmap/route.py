"""A train's whole planned journey from an Attune XML: every timing point it calls at or passes, in order, with its
times, platform, the line it leaves on and the path it takes in, which points are junctions, and the units that work
it; and where it is at any moment by the plan (standing at a call, or between two timing points and how far along),
worked out from the times between the points. Used by the Live View's route pane and to follow a train on the track
map view (the place to show at each moment)."""
from __future__ import annotations

import os
import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Sequence, Set, Tuple

from rstools.days import DAY_LABELS, days_of_mask

DAY = 86400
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

    @property
    def time(self) -> int:
        """When it is here: its departure (or arrival where it ends, or passing time)."""
        return int(self.dep if self.dep is not None else self.arr if self.arr is not None else 0)

    @property
    def first(self) -> int:
        """When it gets here (its arrival, else its departure or passing time)."""
        return int(self.arr if self.arr is not None else self.time)


@dataclass
class Route:
    train: str                          # the XML's train id ('1A23XX')
    key: str                            # its trainKey
    plan: str
    days: Set[int]
    points: List[Point]
    units: List[str] = field(default_factory=list)     # the diagrams working it, front first
    fleets: List[str] = field(default_factory=list)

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
        """'1A23 06:12 Brighton - London Victoria (Mon-Fri)'."""
        if not self.points:
            return self.headcode
        return (f"{self.headcode} {clock(self.start)} {self.points[0].name} - {self.points[-1].name}"
                f" ({self.days_text()})")

    def junctions(self) -> List[Point]:
        return [p for p in self.points if p.junction]

    def where(self, t: int) -> "Where":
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
    workings: Dict[str, List[Tuple[Set[int], List[str], List[str]]]]   # trainKey -> (days, units, fleets)


def clock(t: int) -> str:
    t = int(t) % DAY
    return f"{t // 3600:02d}:{t % 3600 // 60:02d}" + ("½" if t % 60 >= 30 else "")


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
    """The headcode in a Live View item's name ('1A23 MO' -> '1A23'), else ''."""
    m = _HEADCODE.search((text or "").upper())
    return m.group(1) if m else ""


def time_in(text: str) -> Optional[int]:
    """The first time in a text ('...|06:12' or '0612'), as seconds, else None."""
    m = re.search(r"(?<!\d)([01]\d|2[0-3])[:.]?([0-5]\d)(?!\d)", text or "")
    return int(m.group(1)) * 3600 + int(m.group(2)) * 60 if m else None


def item_hint(label: str, key: str = "") -> Tuple[str, Optional[Set[int]], Optional[int]]:
    """What a Live View item says of its train: its headcode, the days written beside it ('1A23 SX'), and the time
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


def read_plan(path: str) -> Plan:
    """Every train in an Attune XML with its timing points, and the units working each (read through
    rstools.safexml's checks). Raises RouteError with a plain message for a file that cannot be used."""
    from rstools import attune_xml as AX
    from rstools.fsutil import clean_cell as plain_text
    from rstools.stationbook import _calls
    name = os.path.basename(path)
    locations: Dict[str, str] = {}
    raw: List[Tuple[str, str, str, Set[int], List[dict]]] = []
    workings: Dict[str, List[Tuple[Set[int], List[str], List[str]]]] = {}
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
                        workings.setdefault(m.key, []).append((days, list(m.coupled) or [got.key], [got.fleet]))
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
        raise RouteError(f"'{name}' could not be read as XML ({exc}). Check it is a complete Attune export.")
    except OSError as exc:
        raise RouteError(f"'{name}' could not be opened: {exc}")
    if not seen and not raw:
        raise RouteError(f"'{name}' is not an Attune diagram XML.")
    trains: Dict[str, List[Route]] = {}
    for tid, key, plan, days, lg in raw:
        pts = []
        for i, c in enumerate(_calls(lg)):
            loc_name = plain_text(locations.get(c.loc, c.loc))
            pts.append(Point(c.loc, loc_name, c.arr, c.dep, plain_text(c.plat or ""), c.stops or i == 0 or i == len(lg),
                             c.passenger, plain_text(_leg_line(lg[i])) if i < len(lg) else "",
                             plain_text(_leg_path(lg[i - 1])) if i else "", is_junction(loc_name)))
        trains.setdefault(tid[:4].upper(), []).append(Route(plain_text(tid), key, plan, days, pts))
    for versions in trains.values():
        versions.sort(key=lambda r: (r.start, sorted(r.days)))
    return Plan(path, locations, trains, workings)


def plan_of(path: str) -> Plan:
    """The XML read once while it is unchanged (rstools.filecache)."""
    from rstools import filecache
    if not os.path.isfile(path):
        raise RouteError(f"This file could not be found: {path}")
    return filecache.remember(read_plan, path)


def _with_units(plan: Plan, r: Route, day: Optional[int]) -> Route:
    work = [w for w in plan.workings.get(r.key, []) if day is None or day in w[0]]
    units = list(dict.fromkeys(u for w in work for u in w[1]))
    fleets = list(dict.fromkeys(f for w in work for f in w[2] if f))
    return Route(r.train, r.key, r.plan, r.days, r.points, units, fleets)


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


def running_now(routes: Sequence[Route], day: int, t: int) -> Tuple[Optional[Route], int]:
    """The version running at t on `day` (one that started the day before and runs past midnight counts too), with
    t on its own clock; else the next one to start that day, else the first. (None, t) when there is none."""
    for r in routes:
        if r.runs(day) and r.start <= t <= r.end:
            return r, t
        if r.runs((day - 1) % 7) and r.end > DAY and r.start <= t + DAY <= r.end:
            return r, t + DAY
    later = [r for r in routes if r.runs(day) and r.start > t]
    if later:
        return min(later, key=lambda r: r.start), t
    return (routes[0], t) if routes else (None, t)


def now_on_plan(now=None) -> Tuple[int, int]:
    """The day and time now on the plan's clock (0 = Monday, seconds): before 03:00 it is still the day before's
    plan, past 24:00 (the diagrams of a day run on past midnight)."""
    from datetime import datetime
    now = now or datetime.now()
    t = now.hour * 3600 + now.minute * 60 + now.second
    if t < 3 * 3600:
        return (now.weekday() - 1) % 7, t + DAY
    return now.weekday(), t


def place_of(locations: Dict[str, str], loc: str) -> str:
    """The station or siding (as the track map view names places) a timing point is part of."""
    from .occupancy import parent_of
    return parent_of(locations, locations.get(loc, loc))


def follow_target(path: str, route: Route, t: int) -> Tuple[str, str, int]:
    """Where to show a followed train on the track map at t: (place, the point's TIPLOC, its index); the place it
    stands at, else the next place it stops at."""
    plan = plan_of(path)
    i, _state = route.stop_at(t)
    p = route.points[i]
    return place_of(plan.locations, p.loc), p.loc, i
