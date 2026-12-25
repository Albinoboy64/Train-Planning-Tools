"""Relief points and walking (stage 9 of the plan to 5.0): where units stand long enough for a crew change, at the
relief points the crew prints give (the relief_points list, Settings > Crew rules), by station and hour, with the
walk between the platforms and to the signing-on point (`crew-reliefs` on the command line).

A stand is a unit waiting at a relief point at least the least stand chosen (LEAST, the planner's to change):
between two trains its diagram works there (it turns round or goes on as another train), or within one train that
waits there. Its walks:

- between the platforms it arrives at and leaves from: none on the same platform; else the compendium's walking
  times where a row names the station and both platforms (or the station only); else an estimate from the map, the
  distance between the two platforms' middles in OpenStreetMap's platforms, plus CROSSING for the stairs or bridge,
  at WALK_PACE, marked *Estimated from the map*; else what the compendium that lists the station allows for a walk
  it does not list (the walking times' NOT_LISTED row);
- to the signing-on point, a depot of the compendium's sign-on list (its Depot column; the Location column is
  where a turn starts or ends its work there, 'All Platforms', 'Taxi Point', a siding, and is no place to sign on):
  a depot at the station itself, or one whose list names the station's platforms, has the walk in its sign-on
  allowance; else the walking times row from the station (and platform) to a depot's station; else the nearest
  depot the map places, estimated as above, when that is a walk (WALK_MOST minutes at most).

Where there is no depot and no such walk, the crew travels: how, and how long it takes, is read from the turns that
leave the train that arrives, or join the one that leaves, there and then (rstools.crew.travel: PASS on a train, a
taxi, with the walk to the taxi point where the walking times give it). Where the turns do not say, the time is left
blank with the reason; until 5.0.33 a walk of hours to the nearest depot was given.

Real compendiums and prints stay on the planner's PC (rstools.crew); the tests use made-up ones."""
from __future__ import annotations

import math
import os
import re
from dataclasses import dataclass, field
from typing import AbstractSet, Any, Callable, Dict, List, Optional, Sequence, Set, Tuple

from rstools.crew.compendium import NOT_LISTED
from rstools.naming import plural
from rstools.clock import clock as _clock
from rstools.days import weekdays_text

Log = Callable[[str], None]
Progress = Callable[[float, str], None]

LEAST = 5 * 60              # the least stand counted (seconds): long enough to change crews (assumed; set your own)
WALK_PACE = 80.0            # metres a minute (4.8 km/h)
CROSSING = 60.0             # metres added between two platforms: stairs or a footbridge
NEAR = 600.0                # metres: a platform this near a station's place is one of its platforms
WALK_MOST = 15.0            # minutes: a depot further than this on the map (1.2 km) is not walked to
SAME_TIME = 5 * 60          # a turn's time this near the timetable's is the same train's
FROM_LIST, FROM_MAP, SAME_PLACE, IN_ALLOWANCE, UNKNOWN, NO_WALK = (
    "Walking times", "Estimated from the map", "Same platform", "In the sign-on allowance", "Not known",
    "No depot or walk: see How the crew travels")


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
def called_at(parts: Sequence[Any]) -> Set[str]:
    """The TIPLOCs a plan's trains call at."""
    return {s.loc for part in parts for t in part.trains for s in t.stops if s.stops}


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
_PART = re.compile(r"(?:all|up|down|platforms?|plats?|p ?\d+|\d+|rooms?|taxi|sidings?|depot|sop|pnb|ceb)\b")


# a timing point's name as a walking list writes it: 'Dn Sdg Nth' -> down, siding, north
_SHORT = {"dn": "down", "sdg": "siding", "sdgs": "siding", "sidings": "siding", "nth": "north", "sth": "south",
          "jn": "junction", "sds": "siding"}
_NOT_THERE = {"room", "taxi", "lobby", "sop", "pnb", "ceb"}         # an end that is not where its trains stand


def _words(name: str) -> Set[str]:
    name = re.sub(r"T&R\.?\s?S\.?\s?M\.?\s?D\b\.?", "depot", re.sub(r"C\.H\.S\.?", "sidings", name))
    return {_SHORT.get(w, w) for w in _norm(name).split()} - {"&", ""}


class Walks:
    """The walks at relief points, from the compendium's lists and the map."""

    def __init__(self, walking: Sequence[dict], sign_on: Sequence[dict], stations: Dict[str, Tuple[str, float, float]],
                 platforms: Sequence[Any] = (), points: Sequence[dict] = (), called: AbstractSet[str] = frozenset()):
        """`points`: the relief points list, which settles a name that several stations start with (_settled), as do
        the TIPLOCs the timetable's trains call at (`called`)."""
        self.rows: List[Tuple[str, str, float]] = []
        self._ends_of: Dict[str, List[str]] = {}            # each operator's compendium's ends
        self._not_listed: Dict[str, float] = {}             # and what it allows for a walk it does not list
        for r in walking:
            try:
                mins, whose = float(r.get("Minutes") or ""), str(r.get("Operator") or "")
            except ValueError:
                continue
            if r.get("From") == NOT_LISTED:
                self._not_listed.setdefault(whose, mins)        # (the first is the one used, as for a walk)
                continue
            self.rows.append((_end(r.get("From", "")), _end(r.get("To", "")), mins))
            self._ends_of.setdefault(whose, []).extend(self.rows[-1][:2])
        self._called = called
        self.stations = stations
        self.platforms = list(platforms)
        self._by_name = {_norm(v[0]): k for k, v in stations.items()}
        self._points = [(_norm(p.get("Place", "")), str(p.get("TIPLOC", "")).strip().upper()) for p in points]
        self.settled: Dict[str, str] = {}           # a short name -> the station the crew prints settle it as
        self.only_one: Dict[str, str] = {}          # and the only one of its stations the timetable calls at
        self.unsettled: Dict[str, List[str]] = {}   # a short name -> the stations it could be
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
        return starts[0] if len(starts) == 1 else self._settled(name, starts)

    def _settled(self, name: str, starts: Sequence[str]) -> Optional[str]:
        """Which of several stations a short name means ('Sutton', 'St Albans', 'Ashford'): the only one where the
        crew prints' turns change crews, by the TIPLOC their place of that name is linked to ('Sutton': SUTTON) or
        by the place's own longer name ('StAlbansC': St Albans City); else the only one the timetable calls at
        ('Gillingham': Kent's, not Dorset's). None when neither says which."""
        if len(starts) < 2:
            return None
        if not any(name in known for known in (self.settled, self.only_one, self.unsettled)):
            short, found = name.replace(" ", ""), set()
            for place, tiploc in self._points:
                said = place.replace(" ", "")
                if said == short and tiploc in self.stations:
                    found |= {_norm(self.stations[tiploc][0])} & set(starts)
                elif len(said) > len(short) and said.startswith(short):
                    fits = [s for s in starts if s.replace(" ", "").startswith(said)]
                    found |= set(fits) if len(fits) == 1 else set()
            here = {_norm(self.stations[t][0]) for t in self._called if t in self.stations} & set(starts)
            if len(found) == 1:
                self.settled[name] = found.pop()
            elif len(here) == 1:
                self.only_one[name] = here.pop()
            else:
                self.unsettled[name] = sorted(starts)
        return self.settled.get(name) or self.only_one.get(name)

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
        mins = self.listed(loc, a, b)
        if mins is not None:
            return mins, FROM_LIST
        pa, pb = self._plat_middle(loc, a), self._plat_middle(loc, b)
        allowed = self.allowance(loc, a, b)
        if pa and pb:
            return round((math.hypot(pa[0] - pb[0], pa[1] - pb[1]) + CROSSING) / WALK_PACE, 1), FROM_MAP
        return (None, UNKNOWN) if allowed is None else (allowed, FROM_LIST)

    def listed(self, loc: str, a: str, b: str) -> Optional[float]:
        """The walk (minutes) the walking times list from platform a to platform b at a station."""
        for x, y, mins in self.rows:
            if (self._on(x, loc, a) and self._on(y, loc, b)) or (self._on(x, loc, b) and self._on(y, loc, a)):
                return mins
        return None

    def allowance(self, loc: str, a: str, b: str) -> Optional[float]:
        """What the compendium that lists the station allows (minutes) for a walk between platforms it does not
        list."""
        if not (_platform_key(a) and _platform_key(b)):
            return None
        return max((mins for whose, mins in self._not_listed.items()
                    if any(self._at(end, loc) for end in self._ends_of.get(whose, ()))), default=None)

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
            if near is not None and near[0] / WALK_PACE <= WALK_MOST:
                return round(near[0] / WALK_PACE, 1), near[1], FROM_MAP
            if near is not None:
                return None, "", NO_WALK
        return None, "", UNKNOWN

    def across(self, a: str, plat_a: str, b: str, plat_b: str, names: Dict[str, str]) -> Optional[float]:
        """The walk (minutes) the walking times give between two places (TIPLOCs): each a station, or a siding or
        depot by its timing point's name (`names`: TIPLOC -> name). None when they give none, or when rows that fit
        a siding's name equally well differ ('Townville Sidings' for its Up and its Down Sidings)."""
        def fits(end: str, loc: str, plat: str) -> Optional[int]:
            """How many words of the end the place's name leaves over (0: the same place); None: another place."""
            if loc in self.stations:
                return 0 if self._on(end, loc, plat) else None
            mine, said = _words(names.get(loc, "")), _words(end)
            return len(said - mine) if len(mine) > 1 and mine <= said and not said & _NOT_THERE else None
        found: Dict[int, Set[float]] = {}
        for x, y, mins in self.rows:
            for here, there in ((x, y), (y, x)):
                p, q = fits(here, a, plat_a), fits(there, b, plat_b)
                if p is not None and q is not None:
                    found.setdefault(p + q, set()).add(mins)
        best = found[min(found)] if found else set()
        return next(iter(best)) if len(best) == 1 else None

    def to_taxi(self, loc: str, plat: str) -> Optional[float]:
        """The walk (minutes) between a platform and the station's taxi point, where the walking times give it."""
        for x, y, mins in self.rows:
            for here, there in ((x, y), (y, x)):
                if self._on(here, loc, plat) and self._at(there, loc) and self._where(there)[1] in ("taxi point",
                                                                                                    "taxi"):
                    return mins
        return None


# ------------------------------------------------------------------------------------------------------ travel
class Travel:
    """How crews travel to and from the stands with no depot or walk, from the crew turns read."""

    def __init__(self, turns: Sequence[dict], points: Sequence[dict], walks: Walks):
        from rstools.crew import travel
        self.read = bool(turns)
        self.changes = travel.changes(turns)
        self.walks = walks
        self._tiplocs: Dict[str, Set[str]] = {}             # a print's place name -> its TIPLOCs
        for p in points:
            tiploc = str(p.get("TIPLOC", "")).strip().upper()
            if tiploc:
                self._tiplocs.setdefault(str(p.get("Place", "")), set()).add(tiploc)

    def _here(self, place: str, loc: str) -> bool:
        from rstools.livefeed.delays import place as same
        return any(same(t) == same(loc) for t in self._tiplocs.get(place, ()))

    def _found(self, s: Stand, leaving: bool) -> List[Any]:
        """The turns that leave the train arriving (or join the one leaving) at this stand."""
        by, head, at = ((self.changes.leaving, s.arrives, s.arr) if leaving
                        else (self.changes.joining, s.leaves, s.dep))
        return [c for c in by.get(head[:4].upper(), ())
                if c.days & s.weekdays and abs((c.at - at + 43200) % 86400 - 43200) <= SAME_TIME
                and self._here(c.place, s.loc)]

    def _said(self, s: Stand, c: Any, leaving: bool) -> str:
        """One turn's travel in words, with the walk between the platform and the taxi point where it is known."""
        from rstools.crew import travel
        near = c.legs[0] if leaving else c.legs[-1]
        by_taxi = near.how == "TAXI" and self._here(near.start if leaving else near.end, s.loc)
        walk = self.walks.to_taxi(s.loc, s.plat_in if leaving else s.plat_out) if by_taxi else None
        said = travel.legs_text(c.legs)
        if leaving:
            return (f"Off {s.arrives}: " + (f"walk to the taxi point ({walk:g} min), then {said[0].lower()}{said[1:]}"
                                            if walk is not None else said))
        return (f"To {s.leaves}: {said}"
                + (f", then walk from the taxi point ({walk:g} min)" if walk is not None else ""))

    def at(self, s: Stand) -> Tuple[Optional[float], str]:
        """(the shortest travel in minutes, how the crew travels) at a stand; the time None, with the reason, when
        no turn says."""
        from rstools.crew import travel
        found = [(c, leaving) for leaving in (True, False) for c in self._found(s, leaving)]
        said: Dict[str, List[str]] = {}
        times = []
        for c, leaving in found:
            if c.what == travel.TRAVELS:
                turns = said.setdefault(self._said(s, c, leaving), [])
                if c.turn not in turns:
                    turns.append(c.turn)
                mins = travel.minutes(c.legs)
                times += [mins] if mins is not None else []
        if said:
            return min(times, default=None), "; ".join(f"{text}: {', '.join(turns)}" for text, turns in said.items())
        if not found:
            if not self.read or self.changes.without_work:
                return None, "Not known: read the crew prints again (Settings > Crew rules) to see how crews travel"
            return None, "No turn read changes trains here at this time"
        what = {c.what for c, _l in found}
        if travel.ELSEWHERE in what:
            to = sorted({c.other for c, leaving in found if c.what == travel.ELSEWHERE})
            return None, f"The turn does not say how the crew gets between here and {' or '.join(to)}"
        if travel.CHOICE in what:
            return None, "The turn gives a choice of work here"
        if travel.SIGNS in what:
            return None, "The turn signs on or off here"
        return None, "No travel: the turn's trains before and after are both here"


# ------------------------------------------------------------------------------------------------------ report
STAND_HEAD = ["Part", "Days", "Station", "Hour", "Arrives", "Booked arrival", "Platform in", "Leaves",
              "Booked departure", "Platform out", "Stand (min)", "How it stands", "Units",
              "Walk between platforms (min)", "Walk from", "Walk to sign-on (min)", "Sign-on point",
              "Walk to sign-on from", "Crew travel (min)", "How the crew travels"]
HOUR_HEAD = ["Station", "Hour", "Stands", "Turning round or going on", "Waiting in a train", "Longest stand (min)",
             "Shortest walk to sign-on (min)", "Shortest crew travel (min)"]


_days = weekdays_text


def stand_row(s: Stand, walks: Walks, travel: Travel) -> list:
    mins, how = walks.between(s.loc, s.plat_in, s.plat_out) if s.kind != "Waits in its train" else (None, "")
    to, point, how_to = walks.to_sign_on(s.loc, s.plat_out or s.plat_in)
    by, by_how = travel.at(s) if how_to == NO_WALK else (None, "")
    return [s.part, _days(s.weekdays), walks.name(s.loc), f"{s.arr % 86400 // 3600:02d}:00", s.arrives,
            _clock(s.arr), s.plat_in, s.leaves, _clock(s.dep), s.plat_out, round(s.minutes, 1), s.kind,
            ", ".join(s.units), mins, how, to, point, how_to, by, by_how]


def hour_rows(rows: Sequence[list]) -> List[list]:
    """By station and hour of arrival: how many stands, of each kind, the longest and the shortest walk."""
    got: Dict[Tuple[str, str], List[list]] = {}
    for r in rows:
        got.setdefault((r[2], r[3]), []).append(r)
    out = []
    for (station, hour), rs in sorted(got.items()):
        walks, travel = ([r[c] for r in rs if isinstance(r[c], (int, float))] for c in (15, 18))
        out.append([station, hour, len(rs), sum(1 for r in rs if r[11] != "Waits in its train") or None,
                    sum(1 for r in rs if r[11] == "Waits in its train") or None, max(r[10] for r in rs),
                    min(walks) if walks else None, min(travel) if travel else None])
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
    walks = Walks(lists["walking"], lists["sign_on"], ST.load(), platforms, lists["relief_points"], called_at(parts))
    travel = Travel(lists["crew_turns"], lists["relief_points"], walks)
    rows = [stand_row(s, walks, travel) for s in found]
    progress(0.85, "Writing the workbook...")
    wb = new_workbook()
    add_sheet(wb, "By Station and Hour", HOUR_HEAD, hour_rows(rows), [26, 8, 8, 14, 12, 12, 14, 14],
              heading=f"Relief points and walking: {os.path.basename(xmls[0])}",
              note=f"Where units stand {least // 60} minutes or more at a relief point from the crew prints, by "
                   "station and the hour they arrive, long enough to change crews.")
    add_sheet(wb, "Stands", STAND_HEAD, [[clean_cell(c) for c in r] for r in rows],
              [22, 12, 22, 6, 8, 8, 8, 8, 8, 8, 8, 20, 14, 10, 20, 10, 24, 22, 10, 90],
              heading="Every stand, with its walks",
              note="Walks come from the compendium's walking times where a row names the station (and its "
                   "platforms); otherwise from the distance on the map between the platforms or to the nearest "
                   f"signing-on point at {WALK_PACE:g} metres a minute, with {CROSSING:g} metres for the stairs or "
                   "bridge between platforms, marked Estimated from the map. A signing-on point at the station "
                   "itself has the walk in its sign-on allowance. Where there is no signing-on point within "
                   f"{WALK_MOST:g} minutes' walk, How the crew travels is what the turns in the crew prints show "
                   "for the crew leaving the train that arrives or joining the one that leaves (PASS on a train, a "
                   "taxi or staff car), and Crew travel its time from setting off to arriving, the shortest where "
                   "turns differ.")
    from_map = sum(1 for r in rows if FROM_MAP in (r[14], r[17]))
    notes = [f"Relief points: {plural(len(reliefs), 'place')} from the crew prints read under Settings > Crew rules.",
             f"Least stand counted: {least // 60} minutes (set in Least stand, or with --least on the command line).",
             f"{plural(sum(1 for r in lists['walking'] if r.get('From') != NOT_LISTED), 'walking time')} and "
             f"{plural(len(walks.sign_on), 'signing-on point')} "
             "from the compendiums read."]
    no_walk = sum(1 for r in rows if r[17] == NO_WALK)
    by_turn = sum(1 for r in rows if r[17] == NO_WALK and r[18] is not None)
    if no_walk:
        notes.append(f"{plural(no_walk, 'stand')} with no signing-on point or listed walk: the crew's travel is read "
                     f"from the turns for {by_turn:,}; the rest have the reason under How the crew travels.")
    here = {_norm(r[2]) for r in rows}
    notes += [f"{name.title()} in the walking times is taken as {walks.stations[walks._by_name[got]][0]}, where the "
              "crew prints' turns change crews." for name, got in sorted(walks.settled.items()) if got in here]
    for name_, got in sorted(walks.only_one.items()):
        if got in here:
            log(f"Note: {name_.title()} in the walking times is taken as {walks.stations[walks._by_name[got]][0]}, the "
                "only station of that name this timetable calls at.")
    for name_, could in sorted(walks.unsettled.items()):
        if here & set(could):
            which = " or ".join(walks.stations[walks._by_name[x]][0] for x in could)
            notes.append(f"{name_.title()} in the walking times could be {which}: the crew prints do not settle which, "
                         "so its walks were not used.")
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
                                                                  "map" if from_map else "")
                      + (f"; crew travel read from the turns for {by_turn:,} of {plural(no_walk, 'stand')} with no "
                         "signing-on point or walk" if no_walk else "") + ".")
