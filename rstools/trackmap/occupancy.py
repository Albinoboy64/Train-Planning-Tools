"""Where every unit stands at a station or siding through one day, from an Attune XML's unit diagrams (the same
reading as berthing charts: rstools.berthing.xmlread): for each unit, each time it is at one of the place's locations,
on which platform or road, from when to when, the train it arrived as and the one it leaves as, and the units it is
coupled to (front first)."""
from __future__ import annotations

import functools
import re
from dataclasses import dataclass
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

from rstools import coupling
from rstools.clock import DAY_SECONDS as DAY

END = 30 * 3600                     # the day shown runs to 06:00 the next morning (units stabled overnight)


@dataclass
class Stand:
    """One unit at one location, on one platform or road, for a while."""
    unit: str                       # diagram key, e.g. 'BI19'
    fleet: str                      # '377/4'
    loc: str                        # TIPLOC
    plat: str                       # platform or road as the XML gives it ('' if not given)
    start: int                      # seconds from the day's midnight
    end: int
    arrived_as: str                 # headcode ('' when the unit was there at the start of the day)
    leaves_as: str                  # headcode ('' when it is still there at the end)
    formation: Tuple[str, ...]      # the units it stands with, front first (from the train it arrived as)
    order: int = 0                  # its place in that formation (0 = front)
    passing: bool = False           # a call in the middle of a train's journey (not standing between trains)
    was: str = ""                   # the diagram it arrived on, when it then forms another (BI1 -> BI10)
    next_train: str = ""            # berthed overnight: the train it leaves as the next day ...
    next_unit: str = ""             # ... the diagram it then works ...
    next_time: int = -1             # ... when (seconds from that day's midnight) ...
    next_day: str = ""              # ... and the day, when not the next one ('Mon')
    leaves_from: str = ""           # the platform or road it leaves from, when not the one it arrived on (`plat`)

    def at(self, t: int) -> bool:
        return self.start <= t < self.end


def _times(call, base: int) -> Tuple[Optional[int], Optional[int]]:
    arr = None if call.arr is None else call.arr + base
    dep = None if call.dep is None else call.dep + base
    return arr, dep


def _calls_on_move(train, move) -> List[Tuple[Any, Optional[int], Optional[int]]]:
    """The train's calls during this move (its part of the train), with times on the diagram's own clock (a train
    timed from its own midnight is moved by whole days to match the move)."""
    if train is None or not train.calls:
        return []
    first = next((c for c in train.calls if c.loc == move.origin and c.dep is not None), None)
    shift = 0
    if first is not None:
        shift = round((move.dep - first.dep) / DAY) * DAY
    out = []
    inside = False
    for c in train.calls:
        arr, dep = _times(c, shift)
        if not inside and c.loc == move.origin and dep is not None and abs(dep - move.dep) <= 120:
            inside = True
        if inside:
            out.append((c, arr, dep))
            if c.loc == move.dest and arr is not None and abs(arr - move.arr) <= 120:
                break
    return out


def stands(xml, locs: Iterable[str], day: int) -> List[Stand]:
    """Every unit's stands at these locations (TIPLOCs) on `day` (0 = Monday), from the BerthXML `xml`."""
    want = set(locs)
    out: List[Stand] = []
    ranges = coupling.day_ranges(xml.diagrams)      # (17 Dec 2026) whose coupled units really run together
    for d in xml.diagrams:
        if day not in d.days or (d.fleet or "").upper() == "MAINT":
            continue
        moves = sorted(d.moves, key=lambda m: m.dep)
        here: Optional[Tuple[str, str, int, str, Tuple[str, ...]]] = None   # loc, plat, since, arrived as, formation
        for m in moves:
            train = xml.trains.get(m.key)
            calls = _calls_on_move(train, m)
            form = tuple(coupling.together(m.coupled, day, d.key, m.train, ranges)) or (d.key,)
            if m.origin in want:
                dep_plat = next((c.plat for c, _a, _d in calls if c.loc == m.origin), "")
                same = here is not None and here[0] == m.origin
                plat = (here[1] if same and here else "") or dep_plat     # where it was put: the road it came
                since, arrived, f0 = (here[2], here[3], here[4]) if same and here else (0, "", form)  # in on
                if m.dep > since:
                    out.append(Stand(d.key, d.fleet, m.origin, plat, since, m.dep, arrived, m.train, f0,
                                     f0.index(d.key) if d.key in f0 else 0,
                                     leaves_from=dep_plat if dep_plat and dep_plat != plat else ""))
            for c, arr, dep in calls[1:-1]:                 # calls on the way, where the train waits
                if c.loc in want and c.stops and arr is not None and dep is not None and dep > arr:
                    out.append(Stand(d.key, d.fleet, c.loc, c.plat, arr, dep, m.train, m.train, form,
                                     form.index(d.key) if d.key in form else 0, passing=True))
            plat = next((c.plat for c, _a, _d in reversed(calls) if c.loc == m.dest), "")
            here = (m.dest, plat, m.arr, m.train, form)
        if here and here[0] in want and here[2] < END:
            out.append(Stand(d.key, d.fleet, here[0], here[1], here[2], END, here[3], "", here[4],
                             here[4].index(d.key) if d.key in here[4] else 0))
    out = _join_next(out, {d.key: d for d in xml.diagrams if day in d.days})
    out.sort(key=lambda s: (s.loc, s.plat, s.start, s.order))
    return out


_NEXT = re.compile(r"^\s*([A-Z]{1,4})\s*(\d+[A-Z]?)\s+(\d{1,2})[:+.](\d{2})")


def _join_next(found: List[Stand], diagrams) -> List[Stand]:
    """A unit that arrives in the small hours and then forms another diagram the same morning (its end note says
    so: 'BI10 05:00') is one unit: its arrival and the other diagram's 'there from the start of the day' are joined
    into one stand, so it is not drawn twice."""
    first = {(s.unit, s.loc): s for s in found if not s.arrived_as and s.start == 0}
    drop = set()
    for s in found:
        if s.leaves_as or s.end != END:
            continue
        d = diagrams.get(s.unit)
        nxt = next((m for m in (_NEXT.match(n) for n in getattr(d, "notes", []) or []) if m), None)
        if nxt is None:
            continue
        follow = first.get((nxt.group(1) + nxt.group(2), s.loc))
        if follow is not None and s.start < follow.end:      # it arrives before the next diagram leaves
            follow.start, follow.arrived_as, follow.was = s.start, s.arrived_as, s.unit
            follow.formation, follow.order = s.formation, s.order
            if s.plat and s.plat != follow.plat:           # on the road it came in on, until it leaves
                follow.leaves_from = follow.leaves_from or follow.plat
                follow.plat = s.plat
            drop.add(id(s))
    return [s for s in found if id(s) not in drop]


def present(all_stands: Sequence[Stand], t: int) -> Dict[Tuple[str, str], List[Stand]]:
    """The units on each (location, platform / road) at time t, in the order they stand from the stop end: those
    that arrived first nearest it, and within a train its formation from the front."""
    by: Dict[Tuple[str, str], List[Stand]] = {}
    for s in all_stands:
        if s.at(t):
            by.setdefault((s.loc, s.plat), []).append(s)
    for group in by.values():
        group.sort(key=lambda s: (s.start, s.order))
    return by


# the words that make a location part of the station it is named after ('Brighton Wall Siding', 'Selhurst Depot
# Gullet Road'), not a station of its own ('Streatham Common', 'Luton Airport Parkway'; not 'North' alone: Cambridge
# North is a station)
_PART = re.compile(r"\b(?:sid(?:i(?:n(?:gs?)?)?)?|sdgs?|yard|yd|depot|t&rsmd|tmd|e\.?m\.?u\.?d|emud|traincare|"
                   r"shed|carriage|c\.?h\.?s|chs|c\.?\s?s\.?(?:\s?d\.?)?|csd|roads?|rd|reception|rec|loop|lp|lines?|"
                   r"bay|headshunt|neck|dock|stabling|berthing|turnback|wash|cet|fuel|stops?|run\s*round|r\.?r\.?l|a/d|"
                   r"platforms?|[a-z]{0,3}\d+[a-z]?)(?=\W|$)", re.I)
_NOT_STAND = (" jn", "junction", "signal", " sig ")
_SHORT = ((r"^3\s*bdgs\b", "three bridges"), (r"\bpeterboro\b", "peterborough"), (r"\bnth\b", "north"),
          (r"\bsth\b", "south"), (r"\bjct?\b", "junction"))


@functools.lru_cache(maxsize=16384)
def _norm(name: str) -> str:
    """A location name as compared: the XML's shortenings written out ('3Bdgs' -> 'three bridges', 'Peterboro',
    'Hertford Nth'), and words run together where a long name was cut ('Three BridgesTilgate Sdgs')."""
    text = re.sub(r"(?<=[a-z]{3})(?=[A-Z][a-z])", " ", name or "")
    text = " ".join(text.split()).casefold()
    for pat, full in _SHORT:
        text = re.sub(pat, full, text)
    return text


def part_of(name: str, place: str) -> bool:
    """Whether a location named `name` is part of the place: the place itself, or a siding, depot, yard or road
    named after it ('Gillingham Reception Road' of 'Gillingham (Kent)' too) - never a junction or signal, or
    another station sharing its first word."""
    n = _norm(name)
    for key in dict.fromkeys((_norm(place), _norm(re.sub(r"\([^)]*\)", " ", place or "")))):
        if not key:
            continue
        if n == key:
            return True                             # 'Watford Junction' is the place itself
        rest = n[len(key):] + " "
        if n.startswith(key + " ") and not any(w in rest for w in _NOT_STAND) and _PART.search(rest):
            return True
    return False


def _station_like(name: str) -> bool:
    n = _norm(name)
    return not _PART.search(n) and not any(w in n + " " for w in _NOT_STAND) and " sig" not in n


def parent_of(xml_locations: Dict[str, str], name: str) -> str:
    """The place a location is part of: the station it is named after, the most particular one ('Streatham Hill'
    for 'Streatham Hill Shed', not 'Streatham'), else the one station sharing its first word ('Bognor Regis' for
    'Bognor Middle Road'); the location itself when neither. A location the Map names list puts at a station
    ('Up Goods Loop @ Southampton Central', rstools.trackmap.mapnames) is part of that station."""
    from .mapnames import map_place, places_named
    if places_named():
        at = next((p for p in (map_place(t, name) for t, n in xml_locations.items() if n == name) if p), "")
        if at:
            return at
    first = _norm(name).split(" ")[0]
    names = sorted({p for p in xml_locations.values() if p != name and _norm(p).split(" ")[0] == first},
                   key=lambda p: (not _station_like(p), -len(p)))
    head = next((p for p in names if len(p) < len(name) and part_of(name, p)), None)
    if head is not None:
        return head
    if not first or any(w in _norm(name) + " " for w in _NOT_STAND) or not _PART.search(_norm(name)[len(first):]):
        return name
    same = [p for p in names if _station_like(p)]
    return same[0] if len(same) == 1 else name


_SIDE = re.compile(r"\s*\(\s*[A-Za-z]{1,2}\s*\)\s*$")          # '(C)', '(E)': a side of a station (as norm_place)


def station_of(name: str) -> str:
    """The station a side of it belongs to: 'London Victoria (C)' -> 'London Victoria'; other names as they are."""
    return _SIDE.sub("", name or "").strip()


def sides_of(xml_locations: Dict[str, str], place: str) -> List[str]:
    """The XML's names for the sides of the station `place` is (or is a side of): 'London Victoria' and 'London
    Victoria (C)', the Eastern and Central sides of one station drawn on one diagram. One name when it has no
    sides; none when the XML does not name it."""
    base = station_of(place)
    return sorted({n for n in xml_locations.values() if n == place or (base and station_of(n) == base
                                                                       and _station_like(n))})


def whole_place(xml_locations: Dict[str, str], name: str) -> str:
    """The place the track map view lists for a location's place `name`: the whole station when the XML names two
    or more sides of it ('London Victoria' for 'London Victoria (C)'), so units on either side are shown in one
    view; else `name` itself."""
    return station_of(name) if len(sides_of(xml_locations, name)) > 1 else name


def _own_locations(xml_locations: Dict[str, str], place: str) -> List[str]:
    from .mapnames import map_place, places_named
    first = _norm(place).split(" ")[0]
    named = places_named()                          # (the Map names list puts some at a station: 'Victoria C.H.S.'
    return [tip for tip, name in xml_locations.items()                  # at London Victoria)
            if name == place or (_norm(name).split(" ")[0] == first and parent_of(xml_locations, name) == place)
            or (named and map_place(tip, name) == place)]


def place_locations(xml_locations: Dict[str, str], place: str) -> List[str]:
    """The XML's locations that are part of a place: its name, and those named after it ('Brighton', 'Brighton Wall
    Siding', 'Brighton Down Siding'; 'Bognor Middle Road' of 'Bognor Regis'), not junctions or signals. A station
    with sides ('London Victoria', 'London Victoria (C)') is the whole station, whichever side is named."""
    sides = sides_of(xml_locations, place)
    if len(sides) < 2:
        return sorted(_own_locations(xml_locations, place))
    return sorted({tip for side in sides for tip in _own_locations(xml_locations, side)})
