"""Relief points and walking (stage 9 of the plan to 5.0): where units stand long enough for a crew change, at the
relief points the crew prints give (the relief_points list, Settings > Crew rules), by station and hour, with the
walk between the platforms and to the signing-on point (`crew-reliefs` on the command line).

A stand is a unit waiting at a relief point at least the least stand chosen (LEAST, the planner's to change):
between two trains its diagram works there (it turns round or goes on as another train), or within one train that
waits there. Its walks:

- between the platforms it arrives at and leaves from: none on the same platform; else the compendium's walking
  times where a row names the station and both platforms (or the station only); else an estimate from the map, the
  distance between the two platforms' middles in OpenStreetMap's platforms, plus CROSSING for the stairs or bridge,
  at WALK_PACE, marked *Estimated from the map*;
- to the signing-on point, a depot of the compendium's sign-on list (its Depot column; the Location column is
  where a turn starts or ends its work there, 'All Platforms', 'Taxi Point', a siding, and is no place to sign on):
  a depot at the station itself, or one whose list names the station's platforms, has the walk in its sign-on
  allowance; else the walking times row from the station (and platform) to a depot's station; else the nearest
  depot the map places, estimated as above.

Real compendiums and prints stay on the planner's PC (rstools.crew); the tests use made-up ones."""
from __future__ import annotations

import math
import os
import re
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional, Sequence, Set, Tuple

from rstools.naming import plural
from rstools.clock import clock as _clock
from rstools.days import weekdays_text

Log = Callable[[str], None]
Progress = Callable[[float, str], None]

LEAST = 5 * 60              # the least stand counted (seconds): long enough to change crews (assumed; set your own)
WALK_PACE = 80.0            # metres a minute (4.8 km/h)
CROSSING = 60.0             # metres added between two platforms: stairs or a footbridge
NEAR = 600.0                # metres: a platform this near a station's place is one of its platforms
FROM_LIST, FROM_MAP, SAME_PLACE, IN_ALLOWANCE, UNKNOWN = ("Walking times", "Estimated from the map", "Same platform",
                                                          "In the sign-on allowance", "Not known")


class CrewStandsError(Exception):
    """A plain-words reason the report could not be made."""


@dataclass
class Stand:
    """A unit standing at a relief point long enough for a crew change."""
    part: str
    loc: str
    kind: str                   # 'Turns round' / 'Goes on as another train' / 'Waits in its train'
    arrives: str                # headcodes
    leaves: str
    arr: int                    # booked arrival and departure, seconds from the day's midnight
    dep: int
    plat_in: str
    plat_out: str
    units: Tuple[str, ...]
    weekdays: Set[int] = field(default_factory=set)

    @property
    def minutes(self) -> float:
        return (self.dep - self.arr) / 60


def _stop_at(train, loc: str, arriving: bool):
    hits = [s for s in train.stops if s.loc == loc]
    if not hits:
        return None
    return hits[-1] if arriving else hits[0]


def stands(parts: Sequence[Any], reliefs: Set[str], least: int = LEAST) -> List[Stand]:
    """Every stand of at least `least` seconds at a relief point (TIPLOCs), one row a stand (weekdays joined)."""
    from rstools.robust import _turns_back
    out: Dict[Tuple, Stand] = {}

    def add(key, made: Stand, wd, unit):
        got = out.setdefault(key, made)
        got.weekdays.add(wd)
        if unit and unit not in got.units:
            got.units += (unit,)
    for part in parts:
        trains = {t.key: t for t in part.trains}
        for wd, units in sorted(part.units.items()):
            for dkey, u in sorted(units.items()):
                for m1, m2 in zip(u.moves, u.moves[1:]):
                    loc = m1.dest
                    if loc != m2.origin or loc not in reliefs or m2.dep - m1.arr < least:
                        continue
                    t1, t2 = trains.get(f"{u.source}:{m1.key}"), trains.get(f"{u.source}:{m2.key}")
                    if t1 is None or t2 is None:
                        continue
                    a, b = _stop_at(t1, loc, True), _stop_at(t2, loc, False)
                    kind = "Turns round" if _turns_back(t1, t2, loc) else "Goes on as another train"
                    add((part.label, loc, t1.key, t2.key),
                        Stand(part.label, loc, kind, t1.headcode, t2.headcode, m1.arr, m2.dep,
                              a.plat if a else "", b.plat if b else "", ()), wd, dkey)
        for t in part.trains:
            for s in t.stops[1:-1]:
                if s.loc in reliefs and s.arr is not None and s.dep is not None and s.dep - s.arr >= least:
                    for wd in t.weekdays:
                        add((part.label, s.loc, t.key, t.key, s.arr),
                            Stand(part.label, s.loc, "Waits in its train", t.headcode, t.headcode, s.arr, s.dep,
                                  s.plat, s.plat, ()), wd, "")
    return sorted(out.values(), key=lambda x: (x.part, x.loc, x.arr, x.arrives))


# ------------------------------------------------------------------------------------------------------ walks
def _end(text: str) -> str:
    """A walking list end as _norm leaves a name, a range of platforms kept as one ('P1-3' -> 'p1 to 3')."""
    return _norm(re.sub(r"(?<=\d)\s*[-–]\s*(?=\d)", " to ", str(text)))


def _norm(text: str) -> str:
    text = re.sub(r"['’]", "", str(text).lower())           # (King's Lynn, as the station list writes it: Kings Lynn)
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9& ]", " ", text)).strip()


def _plats(text: str) -> Set[str]:
    """The platform numbers a walking list end names ('Brighton P1 & 2' -> {'1', '2'}, 'Platforms 3 to 5' ->
    {'3', '4', '5'}; none: the station)."""
    out = set(re.findall(r"\d+[a-z]?", text))
    for a, b in re.findall(r"(?<!\d)(\d{1,2}) to (\d{1,2})\b", text):
        out |= {str(n) for n in range(int(a), int(b) + 1)}
    return out


def _platform_key(plat: str) -> str:
    m = re.match(r"\d+[a-z]?", str(plat).strip().lower())
    return m.group(0) if m else ""


# a sign-on list Location that names another station's platforms: 'Bigcity All Platforms', 'Bigcity Platforms 1 to
# 3' (not 'All Platforms' or 'Platforms 1 to 3', the depot's own)
_PLATFORMS_OF = re.compile(r"(?!all\b)(.+?) (?:all )?platforms?\b")


# what a walking list end has after its station's name: its platforms, or a part of the station
_AT_PLATFORMS = re.compile(r"\bplat(?:form)?s?\b|\bp ?\d|^\d")
_PART = re.compile(r"(?:all|up|down|platforms?|plats?|p ?\d+|\d+|rooms?|taxi|sidings?|depot)\b")


class Walks:
    """The walks at relief points, from the compendium's lists and the map."""

    def __init__(self, walking: Sequence[dict], sign_on: Sequence[dict], stations: Dict[str, Tuple[str, float, float]],
                 platforms: Sequence[Any] = ()):
        self.rows: List[Tuple[str, str, float]] = []
        for r in walking:
            try:
                self.rows.append((_end(r.get("From", "")), _end(r.get("To", "")), float(r.get("Minutes") or "")))
            except ValueError:
                continue
        self.stations = stations
        self.platforms = list(platforms)
        self._by_name = {_norm(v[0]): k for k, v in stations.items()}
        # CRW-3: the signing-on points are the list's depots. Each depot's stations (by name, as a station can have
        # several TIPLOCs): its own, and those whose platforms its Locations name ('Bigcity All Platforms' under
        # another depot)
        self._depots: Dict[str, Tuple[Set[str], Set[str]]] = {}
        for r in sign_on:
            depot = str(r.get("Depot", "")).strip()
            if not depot:
                continue
            own, named = self._depots.setdefault(depot, (set(), set()))
            station = self._station(_norm(depot))
            if station:
                own.add(station)
            m = _PLATFORMS_OF.match(_norm(r.get("Location", "")))
            station = self._station(m.group(1)) if m else None
            if station:
                named.add(station)
        self.sign_on = sorted(self._depots)
        self._ends: Dict[str, Tuple[Optional[str], str]] = {}       # (each end's station found once)
        self._sign_ons: Dict[Tuple[str, str], Tuple[Optional[float], str, str]] = {}     # (each walk worked out once)

    def name(self, loc: str) -> str:
        got = self.stations.get(loc)
        return got[0] if got else loc

    def _station(self, name: str) -> Optional[str]:
        """The station a sign-on list names (`name` and the answer as _norm leaves a name): by its name, with
        'London' before it (a terminus written as 'Victoria'), 'Jn' as Junction, or the only station whose name
        starts with it ('Gatwick'); None when no one station fits."""
        name = re.sub(r"\bjn\b", "junction", name)
        if not name:
            return None
        for known in (name, "london " + name):
            if known in self._by_name:
                return known
        starts = [n for n in self._by_name if n.startswith(name + " ")]
        return starts[0] if len(starts) == 1 else None

    def _depot_at(self, end: str) -> Optional[str]:
        """The depot a walking list end is at: the end starts with the depot's name or its station's."""
        for depot in self.sign_on:
            own, _named = self._depots[depot]
            for known in [_norm(depot)] + sorted(own):
                if known and (end == known or end.startswith(known + " ")):
                    return depot
        return None

    def _where(self, end: str) -> Tuple[Optional[str], str]:
        """The station a walking list end is at (as _norm leaves its name) and the rest of the end: the longest
        station's name it starts with ('Epsom Downs Platforms' is not Epsom's), else a station written another way
        (_station: 'Victoria Platforms', 'Gatwick Platforms 3 to 7') with a part of it after the name; None when it
        names no station."""
        if end not in self._ends:
            words = end.split()
            cuts = [(" ".join(words[:n]), " ".join(words[n:])) for n in range(len(words), 0, -1)]
            got = next(((name, rest) for name, rest in cuts if name in self._by_name), None)
            if got is None:
                got = next(((known, rest) for name, rest in cuts if not rest or _PART.match(rest)
                            for known in [self._station(name)] if known), None)
            self._ends[end] = got or (None, "")
        return self._ends[end]

    def _at(self, end: str, loc: str) -> bool:
        """Whether a walking list end is at this station."""
        station = _norm(self.name(loc))
        return bool(station) and self._where(end)[0] == station

    def _on(self, end: str, loc: str, plat: str) -> bool:
        """Whether a walking list end is this station's platforms (this platform, when it names any), or the station
        itself: not its room, taxi point or sidings."""
        rest = self._where(end)[1]
        if not self._at(end, loc) or rest and not _AT_PLATFORMS.search(rest):
            return False
        named = _plats(rest)
        return not named or not plat or _platform_key(plat) in named

    def _plat_middle(self, loc: str, plat: str) -> Optional[Tuple[float, float]]:
        got = self.stations.get(loc)
        key = _platform_key(plat)
        if got is None or not key:
            return None
        _n, e0, n0 = got
        best = None
        for row in self.platforms:
            flat, ref = row[0], str(row[1] if len(row) > 1 else "")
            if key not in re.split(r"[;,/ ]+", ref.lower()):
                continue
            xs, ys = flat[0::2], flat[1::2]
            if not xs:
                continue
            e, n = sum(xs) / len(xs), sum(ys) / len(ys)
            d = math.hypot(e - e0, n - n0)
            if d <= NEAR and (best is None or d < best[0]):
                best = (d, e, n)
        return None if best is None else (best[1], best[2])

    def between(self, loc: str, a: str, b: str) -> Tuple[Optional[float], str]:
        """The walk (minutes) from platform a to platform b at a station, and where it comes from."""
        if (_platform_key(a) or a.strip().lower()) == (_platform_key(b) or b.strip().lower()) != "":
            return 0.0, SAME_PLACE
        for x, y, mins in self.rows:
            if (self._on(x, loc, a) and self._on(y, loc, b)) or (self._on(x, loc, b) and self._on(y, loc, a)):
                return mins, FROM_LIST
        pa, pb = self._plat_middle(loc, a), self._plat_middle(loc, b)
        if pa and pb:
            return round((math.hypot(pa[0] - pb[0], pa[1] - pb[1]) + CROSSING) / WALK_PACE, 1), FROM_MAP
        return None, UNKNOWN

    def to_sign_on(self, loc: str, plat: str) -> Tuple[Optional[float], str, str]:
        """The walk (minutes) from a platform to the nearest signing-on point, the point and where it comes from."""
        if (loc, plat) not in self._sign_ons:
            self._sign_ons[loc, plat] = self._to_sign_on(loc, plat)
        return self._sign_ons[loc, plat]

    def _to_sign_on(self, loc: str, plat: str) -> Tuple[Optional[float], str, str]:
        station = _norm(self.name(loc))
        for which in (0, 1):                        # a depot at this station, then one whose list names its platforms
            for depot in self.sign_on:
                if station in self._depots[depot][which]:
                    return None, depot, IN_ALLOWANCE
        best: Optional[Tuple[float, str]] = None
        for x, y, mins in self.rows:
            for here, there in ((x, y), (y, x)):
                if self._on(here, loc, plat) and not self._at(there, loc):          # (not a walk within the station)
                    hit = self._depot_at(there)
                    if hit and (best is None or mins < best[0]):
                        best = (mins, hit)
        if best:
            return best[0], best[1], FROM_LIST
        got = self.stations.get(loc)
        if got is not None:
            near: Optional[Tuple[float, str]] = None
            for depot in self.sign_on:
                own, named = self._depots[depot]
                for name in sorted(own or named):
                    _n, e, n = self.stations[self._by_name[name]]
                    d = math.hypot(e - got[1], n - got[2])
                    if near is None or d < near[0]:
                        near = (d, depot)
            if near is not None:
                return round(near[0] / WALK_PACE, 1), near[1], FROM_MAP
        return None, "", UNKNOWN


# ------------------------------------------------------------------------------------------------------ report
STAND_HEAD = ["Part", "Days", "Station", "Hour", "Arrives", "Booked arrival", "Platform in", "Leaves",
              "Booked departure", "Platform out", "Stand (min)", "How it stands", "Units",
              "Walk between platforms (min)", "Walk from", "Walk to sign-on (min)", "Sign-on point",
              "Walk to sign-on from"]
HOUR_HEAD = ["Station", "Hour", "Stands", "Turning round or going on", "Waiting in a train", "Longest stand (min)",
             "Shortest walk to sign-on (min)"]


_days = weekdays_text


def stand_row(s: Stand, walks: Walks) -> list:
    mins, how = walks.between(s.loc, s.plat_in, s.plat_out) if s.kind != "Waits in its train" else (None, "")
    to, point, how_to = walks.to_sign_on(s.loc, s.plat_out or s.plat_in)
    return [s.part, _days(s.weekdays), walks.name(s.loc), f"{s.arr % 86400 // 3600:02d}:00", s.arrives,
            _clock(s.arr), s.plat_in, s.leaves, _clock(s.dep), s.plat_out, round(s.minutes, 1), s.kind,
            ", ".join(s.units), mins, how, to, point, how_to]


def hour_rows(rows: Sequence[list]) -> List[list]:
    """By station and hour of arrival: how many stands, of each kind, the longest and the shortest walk."""
    got: Dict[Tuple[str, str], List[list]] = {}
    for r in rows:
        got.setdefault((r[2], r[3]), []).append(r)
    out = []
    for (station, hour), rs in sorted(got.items()):
        walks = [r[15] for r in rs if isinstance(r[15], (int, float))]
        out.append([station, hour, len(rs), sum(1 for r in rs if r[11] != "Waits in its train") or None,
                    sum(1 for r in rs if r[11] == "Waits in its train") or None, max(r[10] for r in rs),
                    min(walks) if walks else None])
    return out


@dataclass
class Done:
    path: str
    summary: str
    warnings: List[str] = field(default_factory=list)


def default_name(xml: str) -> str:
    from rstools.fsutil import safe_stem
    return safe_stem(f"Relief points and walking – {os.path.splitext(os.path.basename(xml))[0]}")


def run(xmls: Sequence[str], out_dir: str, name: str = "", weekdays: Sequence[int] = (0, 1, 2, 3, 4),
        operators: Sequence[str] = (), least: int = LEAST, log: Log = lambda m: None,
        progress: Progress = lambda f, m: None, where: Optional[str] = None) -> Done:
    """Find the stands at the relief points and save the workbook in `out_dir` (a new file, never over another).
    `where`: the crew rules folder (default: the data folder's)."""
    from rstools.crew import compendium
    from rstools.crowding import CrowdingError, read_plan
    from rstools.fsutil import clean_cell, output_folder, unique_stem
    from rstools.network import osm, stations as ST
    from rstools.timetable.xlstyle import add_sheet, new_workbook, save
    if not xmls:
        raise CrewStandsError("Choose the Attune XML of the timetable.")
    if not weekdays:
        raise CrewStandsError("Choose at least one day.")
    lists = compendium.load(where)
    reliefs = {str(r.get("TIPLOC", "")).strip().upper() for r in lists["relief_points"]} - {""}
    if not reliefs:
        raise CrewStandsError("No relief points have been worked out: read the crew prints, with the timetable's "
                              "Attune XML, under Settings > Crew rules > Read crew prints... first.")
    progress(0.05, "Reading the timetable...")
    try:
        parts, _names, _x = read_plan(list(xmls), weekdays, operators, log)
    except CrowdingError as exc:
        raise CrewStandsError(str(exc)) from None
    progress(0.5, "Finding where units stand...")
    found = stands(parts, reliefs, least)
    try:
        platforms = osm.load().get("platforms", [])
    except Exception:                       # the map only helps estimate the walks
        platforms = []
    walks = Walks(lists["walking"], lists["sign_on"], ST.load(), platforms)
    rows = [stand_row(s, walks) for s in found]
    progress(0.85, "Writing the workbook...")
    wb = new_workbook()
    add_sheet(wb, "By Station and Hour", HOUR_HEAD, hour_rows(rows), [26, 8, 8, 14, 12, 12, 14],
              heading=f"Relief points and walking: {os.path.basename(xmls[0])}",
              note=f"Where units stand {least // 60} minutes or more at a relief point from the crew prints, by "
                   "station and the hour they arrive, long enough to change crews.")
    add_sheet(wb, "Stands", STAND_HEAD, [[clean_cell(c) for c in r] for r in rows],
              [22, 12, 22, 6, 8, 8, 8, 8, 8, 8, 8, 20, 14, 10, 20, 10, 24, 22],
              heading="Every stand, with its walks",
              note="Walks come from the compendium's walking times where a row names the station (and its "
                   "platforms); otherwise from the distance on the map between the platforms or to the nearest "
                   f"signing-on point at {WALK_PACE:g} metres a minute, with {CROSSING:g} metres for the stairs or "
                   "bridge between platforms, marked Estimated from the map. A signing-on point at the station "
                   "itself has the walk in its sign-on allowance.")
    from_map = sum(1 for r in rows if FROM_MAP in (r[14], r[17]))
    notes = [f"Relief points: {plural(len(reliefs), 'place')} from the crew prints read under Settings > Crew rules.",
             f"Least stand counted: {least // 60} minutes (set with --least on the command line).",
             f"{plural(len(lists['walking']), 'walking time')} and {plural(len(walks.sign_on), 'signing-on point')} "
             "from the compendiums read."]
    if from_map:
        notes.append(f"{plural(from_map, 'stand')} with a walk estimated from the map: check them against the "
                     "station's own walking times.")
    add_sheet(wb, "Notes", ["Note"], [[n] for n in notes], [120], heading="Notes")
    folder = output_folder(out_dir)
    stem = unique_stem(folder, name or default_name(xmls[0]), (".xlsx",))
    path = os.path.join(folder, stem + ".xlsx")
    save(wb, path, "By Station and Hour")
    progress(1.0, "Done")
    places = {r[2] for r in rows}
    return Done(path, f"{plural(len(rows), 'stand')} long enough for a crew change at "
                      f"{plural(len(places), 'relief point')}" + (f"; {plural(from_map, 'walk')} estimated from the "
                                                                  "map." if from_map else "."))
