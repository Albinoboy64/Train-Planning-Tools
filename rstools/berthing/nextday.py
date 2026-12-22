"""Next-day workings worked out from where the units berth, not from Attune's next-working notes.

Each location's week is played through, night after night. A train that ends its diagram puts its units on its
platform or siding road from the end it comes in at; a train that starts a diagram takes units off from the end it
leaves by. A road closed at one end (buffer stops) is entered and left only at its open end, so the last unit in
is the first out. The units a departing train takes are the ones at that end, front first, of the unit types its
diagrams need: those units' diagrams lead to the departing ones, which gives every next-day diagram number.

Where nothing fits (the unit types at the end of the road are not the ones the train needs, the unit it needs is
behind others, or no unit of that type is there) the working is flagged, and the unit nearest the end that fits is
taken so the rest of the week can still be played through.

Attune's own next-working notes ('BI8 05+03TO (R)') are read as well. In 'berths' mode the worked-out links replace
them and every difference is listed; in 'attune' mode Attune's links are kept and each one is checked against the
road: a unit Attune sends out from behind another, from another road or another location is flagged.

Ends of roads are 'L' (the London end) and 'C' (the Country end), as GTR's berthing charts mark them. Which end a
train comes in at or leaves by is the side its neighbouring timing point is on (nearer London or further away).
Which end of a road is closed is the planner's own setting where given (berth_ends.json), else Network Rail's TPS
track model where it shows the road ending at buffer stops, else the trains themselves: a road every train comes
into and leaves from the same end is taken as closed at the other."""
from __future__ import annotations

import math
import os
import re
from collections import defaultdict
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Callable, Dict, Iterable, List, Optional, Sequence, Set, Tuple

from .stays import WEEK as A_WEEK, Keep, came_from, goes_to, next_note, starts_at  # notes read as stays read them
from .xmlread import BerthXML, Move, TrainVersion, UnitDiagram

if TYPE_CHECKING:
    from . import unitorder

LONDON = (530000.0, 180000.0)       # British National Grid: Charing Cross, near enough
NEAR = 1500.0                       # metres: a neighbouring point nearer than this tells nothing of the side
NEAR_SIGNAL = 250.0                 # ... or this, for a signal placed from the track model (its place is exact)
SIGNAL_MARGIN = 150.0               # metres nearer or further from London before a signal's side is taken
SIGNAL_FROM = 5000.0                # metres: the furthest a signal can be from the place its timing point names
SIGNAL_NAME = re.compile(r"\bSig(?:nal)?\.?\s+([A-Z]{0,4})\s*(\d{1,4})\s*$", re.IGNORECASE)
SIDE_MARGIN = 400.0                 # metres nearer or further from London before a side is taken
ON_ROUTE = 150.0                    # metres: a point further than this from a route's reference line is not on it
METRES_A_MILE = 1609.344
WEEK = 7 * 86400
SIDES = {"L": "London end", "C": "Country end"}
CLOSED = {"": "Open at both ends", "L": "Closed at the London end", "C": "Closed at the Country end"}
SOURCES = {"set": "set by you", "chart": "the berthing chart's notes", "model": "Network Rail's track model",
           "trains": "the trains using it",
           "": "not known"}
LEFT_OUT = {"MAINT"}                # fleets that are not units (fleet moves, ghost trains)


Key = Tuple[int, str]                # (weekday, diagram)


def road_of(plat: str) -> str:
    """A platform or siding road as one road: '7F' (the front of platform 7) is platform 7."""
    text = " ".join((plat or "").upper().split())
    return text[:-1] if len(text) > 1 and text.endswith("F") and text[-2].isdecimal() else text


# ------------------------------------------------------------------------------------------- road ends
def ends_path() -> str:
    from rstools.branding import settings_dir
    return os.path.join(settings_dir(), "berth_ends.json")


def load_ends(path: str = "") -> Dict[Tuple[str, str], str]:
    """The road ends the planner has set: (TIPLOC, road) -> '' (open at both ends), 'L' or 'C' (the closed end).
    {} when there are none or the file cannot be read."""
    from rstools.fsutil import read_json
    path = path or ends_path()
    if not os.path.isfile(path):
        return {}
    try:
        data = read_json(path, "SETTINGS_MAX_BYTES", "Road ends file")
    except (OSError, ValueError):
        return {}
    out: Dict[Tuple[str, str], str] = {}
    for k, v in (data.items() if isinstance(data, dict) else ()):
        loc, _bar, road = str(k).partition("|")
        if loc and isinstance(v, str) and v in CLOSED:
            out[(loc.upper(), road_of(road))] = v
    return out


def save_ends(ends: Dict[Tuple[str, str], str], path: str = "") -> bool:
    from rstools.fsutil import write_json
    return write_json(path or ends_path(), {f"{loc}|{road}": v for (loc, road), v in sorted(ends.items())
                                            if v in CLOSED})


class Places:
    """Where timing points are (British National Grid) and which side of a place another one is on: by Network Rail's
    mileage where both are on one route (ELR), as the railway counts its London and Country ends, else by which is
    nearer London as the crow flies (which a branch that curves back, such as Tattenham Corner's, gets wrong)."""

    def __init__(self, at: Optional[Dict[str, Tuple[float, float]]] = None,
                 lines: Optional[Sequence[Tuple[str, List[Tuple[float, float, float]]]]] = None):
        if at is None:
            at = {}
            try:
                from rstools.network import places
                at = {k: (p.east, p.north) for k, p in places.load().items()}
            except (OSError, ValueError):
                pass
            if lines is None:
                try:
                    from rstools.network import mileage
                    lines = mileage.load()
                except (OSError, ValueError):
                    lines = []
        self.at = at
        self.signals: Set[str] = set()      # timing points placed at their signal (add_signals): exact places
        self.names: Dict[str, str] = {}     # (5.0.21) the XMLs' place names (add_signals), for road_words
        self.lines = list(lines or [])
        self._boxes = [(min(x for x, _y, _m in pts) - ON_ROUTE, min(y for _x, y, _m in pts) - ON_ROUTE,
                        max(x for x, _y, _m in pts) + ON_ROUTE, max(y for _x, y, _m in pts) + ON_ROUTE)
                       for _elr, pts in self.lines]
        self._miles: Dict[Tuple[float, float], Dict[str, float]] = {}

    def miles(self, p: Tuple[float, float]) -> Dict[str, float]:
        """The mileage of point p on each route (ELR) whose reference line passes within ON_ROUTE of it."""
        key = (round(p[0]), round(p[1]))
        if key in self._miles:
            return self._miles[key]
        out: Dict[str, float] = {}
        for (elr, pts), (x0, y0, x1, y1) in zip(self.lines, self._boxes):
            if not (x0 <= p[0] <= x1 and y0 <= p[1] <= y1):
                continue
            best = (ON_ROUTE, 0.0)
            for (ax, ay, am), (bx, by, bm) in zip(pts, pts[1:]):
                dx, dy = bx - ax, by - ay
                d2 = dx * dx + dy * dy
                t = 0.0 if d2 == 0 else max(0.0, min(1.0, ((p[0] - ax) * dx + (p[1] - ay) * dy) / d2))
                d = math.hypot(p[0] - ax - dx * t, p[1] - ay - dy * t)
                if d < best[0]:
                    best = (d, am + (bm - am) * t)
            if best[0] < ON_ROUTE:
                out[elr] = best[1]
        self._miles[key] = out
        return out

    def side_of_point(self, here: Tuple[float, float], other: Tuple[float, float], margin: float) -> str:
        """'L' when `other` is at the London end of `here`, 'C' at the Country end, '' when it cannot be told: by
        mileage (higher is further from London) where `here` is on one route only and `other` is on it too, else as
        the crow flies, `margin` metres nearer or further at least. (Where routes meet, as at Brighton, their
        mileages can run opposite ways from one throat, so there the crow's way is the better guess.)"""
        a = self.miles(here)
        if len(a) == 1:
            elr, at = next(iter(a.items()))
            there = self.miles(other).get(elr)
            if there is not None:
                gap = there - at
                return ("L" if gap < 0 else "C") if abs(gap) * METRES_A_MILE >= margin else ""
        da, db = math.dist(here, LONDON), math.dist(other, LONDON)
        if abs(da - db) < margin:
            return ""
        return "L" if db < da else "C"

    def add_signals(self, names: Dict[str, str], trains: Iterable[TrainVersion] = ()) -> int:
        """Place the timing points that are signals ('Barnham Signal BH115', 'Streatham Hill Signal 658') and have no
        place of their own at that signal in Network Rail's TPS model: of the signals with that plate, the one
        nearest the places the trains run to and from it (or whose TIPLOC begins its own, BRHM for BRHM115), no
        more than SIGNAL_FROM away; a plate given by its number alone, or not found, is matched by its number when
        one signal of that number is that near. Trains reverse at such signals just outside a station (5.0.20:
        Barnham's platform 1 is entered from the London end through BH115). Returns how many were placed."""
        found = ((tip, SIGNAL_NAME.search(desc or "")) for tip, desc in names.items() if tip not in self.at)
        wanted = {tip: m for tip, m in found if m}
        if not wanted:
            return 0
        anchors: Dict[str, Set[Tuple[float, float]]] = defaultdict(set)
        for t in trains:
            locs = [c.loc for c in t.calls]
            for i, loc in enumerate(locs):
                if loc in wanted:
                    for j in (i - 1, i + 1):
                        if 0 <= j < len(locs) and locs[j] in self.at:
                            anchors[loc].add(self.at[locs[j]])
        for tip in wanted:
            prefix = next((tip[:n] for n in range(len(tip) - 1, 2, -1) if tip[:n] in self.at), "")
            if prefix:
                anchors[tip].add(self.at[prefix])
        by_name = _signal_places()
        placed = 0
        for tip, m in wanted.items():
            near = anchors.get(tip)
            if not near:
                continue
            area, number = m.group(1).upper(), m.group(2).lstrip("0") or "0"
            plates = {area + number, area + m.group(2)} if area else set()
            exact = sorted((_nearest(p, near), p) for plate in plates for p in by_name.get(plate, ()))
            if exact and exact[0][0] <= SIGNAL_FROM:
                self.at[tip] = exact[0][1]
            else:
                alike = sorted((_nearest(p, near), p) for p in _signal_numbers().get(number, ()))
                alike = [(d, p) for d, p in alike if d <= SIGNAL_FROM / 2]
                if len(alike) != 1:
                    continue
                self.at[tip] = alike[0][1]
            self.signals.add(tip)
            placed += 1
        return placed

    def near(self, here: str, other: str) -> float:
        """The distance below which `other` tells nothing of which side of `here` it is on."""
        return NEAR_SIGNAL if here in self.signals or other in self.signals else NEAR

    def side(self, here: str, other: str) -> str:
        """'L' when `other` is at the London end of `here`, 'C' when at the Country end, '' when it cannot be told."""
        a, b = self.at.get(here), self.at.get(other)
        if a is None or b is None or math.dist(a, b) < self.near(here, other):
            return ""
        exact = here in self.signals or other in self.signals
        return self.side_of_point(a, b, SIGNAL_MARGIN if exact else SIDE_MARGIN)


def _nearest(p: Tuple[float, float], anchors: Iterable[Tuple[float, float]]) -> float:
    return min(math.dist(p, a) for a in anchors)


_SIGNALS: Dict[str, List[Tuple[float, float]]] = {}
_NUMBERS: Dict[str, List[Tuple[float, float]]] = {}


def _signal_places() -> Dict[str, List[Tuple[float, float]]]:
    """Every numbered signal in the TPS model, by its plate (BH115), where it is: read once (about a second)."""
    if not _SIGNALS:
        try:
            from rstools.network import tps
            for sg in tps.load_model().signals:
                plate = sg.name.upper()
                _SIGNALS.setdefault(plate, []).append((sg.east, sg.north))
                number = re.search(r"(\d+)$", plate)
                if number:
                    _NUMBERS.setdefault(number.group(1).lstrip("0") or "0", []).append((sg.east, sg.north))
        except (OSError, ValueError):
            pass
    return _SIGNALS


def _signal_numbers() -> Dict[str, List[Tuple[float, float]]]:
    """The same signals by their number alone (658 for TVC658)."""
    _signal_places()
    return _NUMBERS


def _side_of(train: Optional[TrainVersion], loc: str, places: Places, arriving: bool) -> str:
    """The end of `loc` a train comes in at (arriving) or leaves by: the side of the nearest timing point before
    (or after) it that is far enough away to tell."""
    if train is None:
        return ""
    calls = [c.loc for c in train.calls]
    idx = [i for i, c in enumerate(calls) if c == loc]
    if not idx:
        return ""
    order = list(range(idx[-1] - 1, -1, -1) if arriving else range(idx[0] + 1, len(calls)))
    for n, i in enumerate(order):
        if calls[i] == loc:
            return ""                   # (it shunts out and back through a siding nearby: which end is not known)
        again = next((m for m in range(n + 1, len(order)) if calls[order[m]] == calls[i]), None)
        if again is not None and _turns_nearby(loc, [calls[j] for j in order[n + 1:again]], places):
            # (5.0.20) it turns back just beyond a point it passes twice, as through Streatham Hill's Up Sidings
            # to signal 658 and back: the yard between may lead to either end, so which end is not known (a turn
            # further off, as at Gatwick for Redhill, says nothing of that: the walk goes on)
            return ""
        side = places.side(loc, calls[i])
        if side:
            return side
        if (loc in places.at and calls[i] in places.at
                and math.dist(places.at[loc], places.at[calls[i]]) >= places.near(loc, calls[i])):
            return ""
    return ""


def _turns_nearby(loc: str, between: Sequence[str], places: Places) -> bool:
    """Whether the points a train passes between two calls at the same place are all near `loc` (unknown ones
    count as near): it turned back in a yard beside it."""
    here = places.at.get(loc)
    return all(here is None or t not in places.at or math.dist(here, places.at[t]) < NEAR for t in between)


def model_ends(locs: Iterable[Tuple[str, str]], places: Places, model=None) -> Dict[Tuple[str, str], str]:
    """The closed end of each road (TIPLOC, road) where Network Rail's TPS track model shows its platform ending at
    buffer stops: 'L' or 'C'. Roads the model does not name (most sidings) are left out."""
    wanted = {(loc, road) for loc, road in locs if road}
    if not wanted:
        return {}
    if model is None:
        try:
            from rstools.network import tps
            model = tps.load_model()
        except (OSError, ValueError):
            return {}
    ends_of: Dict[int, List[Tuple[int, bool]]] = defaultdict(list)     # node -> [(chain, at its first point)]
    where: Dict[int, int] = {}                                          # node -> a chain it is inside
    for ci, ch in enumerate(model.chains):
        if not ch.nodes:
            continue
        ends_of[ch.nodes[0]].append((ci, True))
        ends_of[ch.nodes[-1]].append((ci, False))
        for n in ch.nodes:
            where.setdefault(n, ci)
    out: Dict[Tuple[str, str], str] = {}
    for loc, road in wanted:
        tracks = [t for t in model.tracks.get(loc, ()) if road_of(t.platform) == road and t.nodes]
        closed: Set[str] = set()
        for t in tracks:
            for node in (t.nodes[0], t.nodes[-1]):
                inside = where.get(node)
                if inside is None:
                    continue
                ch = model.chains[inside]
                for term, first in ((ch.nodes[0], True), (ch.nodes[-1], False)):
                    if len(ends_of.get(term, ())) != 1 or not ch.marks:
                        continue                    # (a buffer stop: one stretch only ends there)
                    near = ch.marks[0] if first else ch.marks[-1]
                    far = ch.marks[-1] if first else ch.marks[0]
                    side = places.side_of_point((far.east, far.north), (near.east, near.north), 20)
                    if side:
                        closed.add(side)
        if len(closed) == 1:
            out[(loc, road)] = closed.pop()
    return out


# ------------------------------------------------------------------------------------------- the week's events
@dataclass
class Event:
    when: int                       # seconds from Monday 00:00 of week 0
    arriving: bool
    loc: str
    road: str
    side: str                       # the end it comes in at / leaves by ('' not known)
    train: str                      # headcode
    units: List[Tuple[str, str]]    # (diagram, fleet), front first
    day: int                        # the diagram's weekday


@dataclass
class OnRoad:
    """A unit standing on a road: the diagram it arrived on (its weekday, its key), its fleet, when it came."""
    day: int
    key: str
    fleet: str
    came: int
    train: str
    road: str
    sure: bool = True               # the end it came in at is known (so its place on the road is)
    week: int = 0                   # which time round the week it came (the middle one is kept)


@dataclass
class Link:
    """One unit's night (or nights): the diagram it arrives on, where it berths and the diagram it works next."""
    day: int                        # weekday it arrives
    key: str                        # the diagram it arrives on
    fleet: str
    loc: str
    road: str
    arrived: int                    # seconds from its day's midnight
    train_in: str
    position: int = 0               # 1 = nearest the end it leaves by, when it leaves
    of: int = 0                     # units on the road then
    next_day: int = -1              # weekday it leaves (-1: it never leaves in the week)
    next_key: str = ""
    left: int = 0                   # seconds from that day's midnight
    train_out: str = ""
    attune: Optional[Key] = None    # Attune's next-day working, when its notes give one
    flags: List[str] = field(default_factory=list)
    sure: bool = True               # (4.46.0) the end it came in at is known, so its place on the road is
    alike: bool = False             # (5.0.20) Attune's next diagram is another one of the same train doing the
                                    # same work all day (same_work): no difference

    @property
    def nights(self) -> int:
        return (self.next_day - self.day) % 7 or 7 if self.next_day >= 0 else 0

    @property
    def faults(self) -> List[str]:
        """Its flags that say the working does not work at the berth (not only that Attune's notes differ)."""
        return [f for f in self.flags if not f.startswith("Attune's notes send")]

    @property
    def agrees(self) -> Optional[bool]:
        """Whether Attune names the same next-day diagram (None when either has none)."""
        if self.attune is None or not self.next_key:
            return None
        return self.alike or self.attune == (self.next_day, self.next_key)


@dataclass
class Worked:
    links: List[Link]
    flags: List[str]                                    # workings nothing could be found for, with where
    ends: Dict[Tuple[str, str], Tuple[str, str]]        # (TIPLOC, road) -> (closed end, where that came from)
    mode: str = "berths"


    def counts(self) -> Dict[str, int]:
        out = {"links": sum(1 for lk in self.links if lk.next_key),
               "agree": sum(1 for lk in self.links if lk.agrees is True),
               "differ": sum(1 for lk in self.links if lk.agrees is False),
               "flagged": sum(1 for lk in self.links if lk.faults) + len(self.flags)}
        return out


def attune_next(best: Dict[Key, UnitDiagram], day: int, key: str) -> Optional[Key]:
    """The diagram Attune's notes send a unit to next (through any diagrams it only stands in): (weekday, key)."""
    at, notes = day, best[(day, key)].notes
    d = best[(day, key)]
    here = starts_at(best, d.moves[-1].dest if d.moves else d.static_loc)
    for _hop in range(7):
        m, nday = next_note(notes, at, A_WEEK, lambda day, k: (day, k) in best, here)
        if m is None or nday is None:
            return None
        nxt = best.get((nday, m.group(1) + m.group(2)))
        if nxt is None:
            return None
        if nxt.moves:
            return nday, nxt.key
        at, notes = nday, nxt.notes
    return None


def attune_missing(best: Dict[Key, UnitDiagram], day: int, key: str, days: Set[int]) -> Optional[Key]:
    """The diagram Attune's notes name next when it is not in the XML though its day is: (weekday, key)."""
    d = best[(day, key)]
    m, nday = next_note(d.notes, day, A_WEEK, lambda day, k: (day, k) in best,
                        starts_at(best, d.moves[-1].dest if d.moves else d.static_loc))
    if m is None or nday is None:
        return None
    named = (nday, m.group(1) + m.group(2))
    return named if nday in days and named not in best else None


def events(best: Dict[Key, UnitDiagram], trains: Dict[Tuple[int, str], TrainVersion], places: Places,
           platform: Callable[[Optional[TrainVersion], str, bool], str]) -> List[Event]:
    """Every diagram's last arrival and first departure as the trains that make them, one week (week 0)."""
    arr: Dict[Tuple[int, int, str, str], List[Tuple[int, str, str]]] = defaultdict(list)
    dep: Dict[Tuple[int, int, str, str], List[Tuple[int, str, str]]] = defaultdict(list)
    info: Dict[Tuple[bool, int, int, str, str], Tuple[int, Move, Optional[TrainVersion]]] = {}
    for (day, key), d in best.items():
        if not d.moves or d.fleet.upper() in LEFT_OUT:
            continue
        last, first = d.moves[-1], d.moves[0]
        for arriving, m, loc in ((True, last, last.dest), (False, first, first.origin)):
            # (18 Dec 2026) the train by its headcode and time, not each XML's own trainKey: units of an LTP and an
            # STP diagram on one train are one departure, not two one after the other
            group = (day, m.arr if arriving else m.dep, m.train or m.key, loc)
            pos = m.coupled.index(key) if key in m.coupled else 0
            (arr if arriving else dep)[group].append((pos, key, d.fleet))
            info[(arriving,) + group] = ((m.arr if arriving else m.dep) or 0, m, trains.get((d.source, m.key)))
    out = []
    for arriving, table in ((True, arr), (False, dep)):
        for group, units in table.items():
            when, m, train = info[(arriving,) + group]
            day, _when, _tk, loc = group
            out.append(Event(day * 86400 + when, arriving, loc, road_of(platform(train, loc, arriving)),
                             _side_of(train, loc, places, arriving), m.train,
                             [(k, f) for _p, k, f in sorted(units)], day))
    return out


def chart_ends(layout=None) -> Dict[Tuple[str, str], str]:
    """The closed end the berthing chart's notes give a berth ('LE': closed at the London end, 'CE': at the Country
    end), by (TIPLOC, road); road '*' for a berth whose roads the chart does not name (all of that TIPLOC's).
    A berth whose notes give both is left out. `layout`: the built-in SNGX layout (with any saved set) when None."""
    from . import rules, sets
    layout = sets.base_layout("SNGX") if layout is None else layout
    ids = rules.berth_ids(layout)
    out: Dict[Tuple[str, str], str] = {}
    for sh in layout.sheets:
        for b in sh.blocks:
            said = {m.upper() for n in b.notes.values() for x in n if x
                    for m in re.findall(r"\b(LE|CE)\b", str(x))}
            if len(said) != 1 or (sh.name, b.label) not in ids:
                continue
            tip, codes = ids[(sh.name, b.label)]
            for code in codes:
                out[(tip, code)] = "L" if said == {"LE"} else "C"
    return out


def guess_ends(evs: Sequence[Event], set_ends: Dict[Tuple[str, str], str], places: Places,
               model=None, chart: Optional[Dict[Tuple[str, str], str]] = None
               ) -> Dict[Tuple[str, str], Tuple[str, str]]:
    """Each road's closed end and where that came from: the planner's setting, the berthing chart's LE / CE notes
    (`chart`: chart_ends(), read when None), Network Rail's track model, or the trains (every train comes in at and
    leaves by the same end: closed at the other), else open at both ends."""
    roads = {(e.loc, e.road) for e in evs}
    from_model = model_ends(roads, places, model) if roads else {}
    chart = chart_ends() if chart is None and roads else chart or {}
    sides: Dict[Tuple[str, str], Set[str]] = defaultdict(set)
    count: Dict[Tuple[str, str], int] = defaultdict(int)
    for e in evs:
        count[(e.loc, e.road)] += 1
        if e.side:
            sides[(e.loc, e.road)].add(e.side)
    out: Dict[Tuple[str, str], Tuple[str, str]] = {}
    for road in roads:
        if road in set_ends:
            out[road] = (set_ends[road], "set")
        elif road[1] and (road in chart or (road[0], "*") in chart):
            out[road] = (chart.get(road) or chart[(road[0], "*")], "chart")
        elif road in from_model:
            out[road] = (from_model[road], "model")
        elif road[1] and len(sides[road]) == 1 and count[road] >= 2:
            out[road] = ("C" if sides[road] == {"L"} else "L", "trains")
        elif road[1] and len(sides[road]) == 2:
            out[road] = ("", "trains")
        else:
            out[road] = ("", "")
    return out


# ------------------------------------------------------------------------------------------- playing the week
def _fleets_match(units: Sequence[OnRoad], want: Sequence[str]) -> bool:
    return len(units) == len(want) and all(u.fleet == f for u, f in zip(units, want))


class _Yard:
    """One location's roads as the week is played: each road its units from the London end to the Country end."""

    def __init__(self, loc: str, ends: Dict[Tuple[str, str], Tuple[str, str]],
                 exits: Optional[Dict[str, List[Tuple[int, str]]]] = None):
        self.loc = loc
        self.roads: Dict[str, List[OnRoad]] = defaultdict(list)
        self.ends = ends
        self.exits = exits or {}            # road -> [(when, the end it is left by)] of its departures, in time

    def next_exit(self, road: str, when: int) -> str:
        """The end the next train to leave a road leaves by ('' when none says)."""
        for t, side in self.exits.get(road, ()):
            if t > when and side:
                return side
        return ""

    def closed(self, road: str) -> str:
        return self.ends.get((self.loc, road), ("", ""))[0]

    def way(self, road: str, side: str) -> str:
        """The end a train uses: the open end of a closed road, else its own side, else the London end."""
        shut = self.closed(road)
        if shut:
            return "C" if shut == "L" else "L"
        return side or "L"

    def arrive(self, e: Event, when: int = 0) -> List[OnRoad]:
        sure = bool(self.closed(e.road) or e.side)
        units = [OnRoad(e.day, k, f, e.when, e.train, e.road, sure) for k, f in e.units]
        road = self.roads[e.road]
        side = e.side or self.next_exit(e.road, when)     # (not known: put where the next train out leaves by)
        if self.way(e.road, side) == "L":           # front of the train goes furthest in
            road[:0] = list(reversed(units))
        else:
            road.extend(units)
        return units

    def at_end(self, road: str, end: str, n: int) -> List[OnRoad]:
        """The `n` units at `end` of a road, front first for a train leaving by that end."""
        units = self.roads.get(road, [])
        return units[:n] if end == "L" else list(reversed(units[-n:])) if n else []

    def take(self, u: OnRoad) -> None:
        """Take a unit off its road."""
        units = self.roads.get(u.road, [])
        if u in units:
            units.remove(u)

    def position(self, u: OnRoad, end: str) -> Tuple[int, int]:
        units = self.roads.get(u.road, [])
        if u not in units:
            return 0, 0
        i = units.index(u)
        return (i + 1 if end == "L" else len(units) - i), len(units)


def _find(yard: _Yard, road: str, end: str, fleet: str, skip: Set[int]) -> Tuple[Optional[OnRoad], str]:
    """The unit of `fleet` nearest `end` of `road` (or, failing that, on another road here): it and why it is not
    the obvious one ('' when it is at the end)."""
    units = yard.roads.get(road, [])
    order = units if end == "L" else list(reversed(units))
    for i, u in enumerate(order):
        if id(u) in skip:
            continue
        if u.fleet == fleet:
            return u, ("" if i == sum(1 for v in order[:i] if id(v) in skip) else "behind")
    for other, units in yard.roads.items():
        if other == road:
            continue
        for u in units:
            if u.fleet == fleet and id(u) not in skip:
                return u, "road"
    return None, "none"


def _as_attune(front: List[OnRoad], e: Event, wanted_by: Dict[Key, Key]) -> List[OnRoad]:
    """The units leaving, matched to the departing diagrams as Attune's notes match them, where which end they came
    in at or leave by is not known (so the road says which units leave, but not which is in front). Kept as the
    road gives them when Attune's notes name other units, or would put a unit on a diagram of another type."""
    named = {wanted_by.get((e.day, k)): i for i, (k, _f) in enumerate(e.units)}
    order: List[Optional[OnRoad]] = [None] * len(front)
    for u in front:
        i = named.get((u.day, u.key))
        if i is None or order[i] is not None or e.units[i][1] != u.fleet:
            return front
        order[i] = u
    return [u for u in order if u is not None] if all(order) else front


def _berths_take(yard: _Yard, e: Event, end: str, wanted_by: Dict[Key, Key],
                 attune: Optional[Dict[Key, Optional[Key]]] = None) -> Tuple[List[Tuple[Optional[OnRoad], str]], str]:
    """The units a departing train takes as the road gives them, and the end it leaves by. A named road gives the
    units at its end (either end of an open road whose side is not known); a road the XML does not name (no
    platform given) says nothing of order, so there the unit Attune's notes name is taken when it is here and of
    the right type, else the one that came in last of those Attune's notes do not send to another working, and none
    when Attune's notes send every one there to another (5.0.20: at St Leonards' depot each unit stands two nights,
    one more unit than the XML brings in, and taking the last one in put every night a day out)."""
    want = [f for _k, f in e.units]
    n = len(e.units)
    if e.road:
        tries = [end] if yard.closed(e.road) or e.side else ["L", "C"]
        fits = [(way, yard.at_end(e.road, way, n)) for way in tries]
        fits = [(way, front) for way, front in fits if _fleets_match(front, want)]
        if fits:
            asked = {wanted_by.get((e.day, k)) for k, _f in e.units}
            # (either end could be the one: the one with the units Attune's notes name, else the first)
            way, front = max(fits, key=lambda wf: sum((u.day, u.key) in asked for u in wf[1]))
            if len(tries) > 1 or not all(u.sure for u in front):
                front = _as_attune(front, e, wanted_by)
            return [(u, "") for u in front], way
    taken: List[Tuple[Optional[OnRoad], str]] = []
    skip: Set[int] = set()
    sure = bool(e.road) and bool(yard.closed(e.road) or e.side)
    for key, fleet in e.units:
        u: Optional[OnRoad] = None
        why = ""
        src = wanted_by.get((e.day, key))
        if src is not None:
            named = next((v for units in yard.roads.values() for v in units
                          if (v.day, v.key) == src and v.fleet == fleet and id(v) not in skip), None)
            if named is not None and (not e.road or not named.road or named.road == e.road):
                u = named
        if u is None and not e.road:
            pool = [v for v in yard.roads.get("", []) if v.fleet == fleet and id(v) not in skip]
            free = [v for v in pool if (attune or {}).get((v.day, v.key)) in (None, (e.day, key))]
            u = max(free, key=lambda v: v.came) if free else None
            if pool and not free:
                taken.append((None, "none"))
                continue
        if u is None:
            u, why = _find(yard, e.road, end, fleet, skip)
        if u is not None:
            skip.add(id(u))
            if why == "behind" and not sure:
                why = ""                        # (which end it leaves by is not known: no order to break)
            if why == "road" and (not u.road or not e.road):
                why = ""                        # (one end gives no platform: nothing says it is another road)
        taken.append((u, why))
    return taken, end


def _label(day: int, key: str) -> str:
    from rstools.days import DAY_NAMES
    return f"{key} ({DAY_NAMES[day][:3]})"


def work_out(best: Dict[Key, UnitDiagram], trains: Dict[Tuple[int, str], TrainVersion],
             platform: Callable[[Optional[TrainVersion], str, bool], str], set_ends: Optional[Dict] = None,
             mode: str = "berths", places: Optional[Places] = None, model=None,
             ends: Optional[Dict[Tuple[str, str], Tuple[str, str]]] = None) -> Worked:
    """Play every location's week (three times over, so units berthed from the week before are there; the middle
    week is kept) and give each arriving unit's next-day working. `mode` 'berths' takes the units the road gives;
    'attune' takes the ones Attune's notes name and flags where the road could not give them. `ends`: each road's
    closed end to play with (unitorder's confirmed ones), in place of guess_ends'."""
    places = places or Places()
    week = events(best, trains, places, platform)
    if ends is None:
        ends = guess_ends(week, set_ends or {}, places, model)
    attune = {k: attune_next(best, *k) for k, d in best.items() if d.moves}
    wanted_by: Dict[Key, Key] = {}
    named_twice: Dict[Key, List[Key]] = defaultdict(list)
    for k, v in sorted(attune.items()):
        if v is not None:
            named_twice[v].append(k)
            wanted_by.setdefault(v, k)
    days = {day for day, _k in best}
    links: Dict[Tuple[int, Key], Link] = {}
    flags: List[str] = []
    by_loc: Dict[str, List[Event]] = defaultdict(list)
    for e in week:
        by_loc[e.loc].append(e)
    for loc, evs in sorted(by_loc.items()):
        played = sorted(((e.when + w * WEEK, not e.arriving, w, e) for w in range(3) for e in evs),
                        key=lambda t: (t[0], t[1]))
        exits: Dict[str, List[Tuple[int, str]]] = defaultdict(list)
        for when, _d, _w, e in played:
            if not e.arriving:
                exits[e.road].append((when, e.side))
        yard = _Yard(loc, ends, exits)
        # a day the XML does not have could take any unit away: at its noon the yard is known no more
        blanks = sorted(w * WEEK + d * 86400 + 43200 for w in range(3) for d in range(7) if d not in days)
        for when, _dep_first, w, e in played:
            while blanks and blanks[0] <= when:
                blanks.pop(0)
                yard.roads.clear()
            if e.arriving:
                for came in yard.arrive(e, when):
                    came.came, came.week = when, w
                    if w == 1:
                        links[(1, (came.day, came.key))] = Link(came.day, came.key, came.fleet, loc, e.road,
                                                                e.when - e.day * 86400, e.train,
                                                                attune=attune.get((came.day, came.key)),
                                                                sure=came.sure)
                continue
            end = yard.way(e.road, e.side)
            taken: List[Tuple[Optional[OnRoad], str]] = []
            skip: Set[int] = set()
            if mode == "attune":
                for key, fleet in e.units:
                    src = wanted_by.get((e.day, key))
                    found = next((u for units in yard.roads.values() for u in units
                                  if src is not None and (u.day, u.key) == src and id(u) not in skip), None)
                    why = "none" if found is None else ""
                    if found is not None:
                        skip.add(id(found))
                        if found.road != e.road:
                            why = "road" if found.road and e.road else ""
                        elif e.road and (yard.closed(e.road) or e.side):
                            ahead = yard.at_end(e.road, end, len(e.units))
                            if found not in ahead:
                                why = "behind"
                            elif len(e.units) > 1 and found.sure and ahead.index(found) != len(taken):
                                # (a unit that would work the diagram of one it is coupled to all day, doing
                                # the same work, is no fault: the train is the same, the berthing chart does
                                # not follow units by number; the owner, 18 Dec 2026)
                                stands = ahead.index(found)
                                if not (stands < len(e.units)
                                        and same_work(best.get((e.day, key)), best.get((e.day, e.units[stands][0])))):
                                    why = "order"
                        if found.fleet != fleet:
                            why = why or "fleet"
                    taken.append((found, why))
            else:
                taken, end = _berths_take(yard, e, end, wanted_by, attune)
            standing = {id(u): yard.position(u, end) for u, _why in taken if u is not None}
            for (key, fleet), (u, why) in zip(e.units, taken):
                if u is None:
                    after_blank = any((e.day - k) % 7 not in days for k in (1, 2, 3))   # (it may be there)
                    if w == 1 and (mode != "attune" or (e.day, key) in wanted_by) and not after_blank:
                        flags.append(f"{_label(e.day, key)} {e.train} from {loc}"
                                     f"{' road ' + e.road if e.road else ''}: no {fleet} unit berthed there to "
                                     "work it.")
                    continue
                pos, of = standing[id(u)]
                yard.take(u)
                link = links.get((1, (u.day, u.key))) if u.week == 1 else None
                if link is None or link.next_key:
                    continue
                link.next_day, link.next_key = e.day, key
                link.left, link.train_out = e.when - e.day * 86400, e.train
                link.position, link.of = pos, of
                if why == "behind":
                    link.flags.append(f"Not at the {SIDES[end]} of {road_words(e.road, places.names.get(loc, ''))} "
                                      f"when {e.train} leaves "
                                      f"({_ordinal(pos)} of {of}).")
                elif why == "road":
                    here = places.names.get(loc, "")
                    link.flags.append(f"Berthed on {road_words(u.road, here)}, but {e.train} leaves from "
                                      f"{road_words(e.road, here)}.")
                elif why == "fleet":
                    link.flags.append(f"A {u.fleet} unit, but {_label(e.day, key)} needs a {fleet}.")
                elif why == "order":
                    link.flags.append(f"Would leave on {e.train} as its {_ordinal(pos)} unit from the front, "
                                      f"not as Attune's notes put it (units leave a road in the order they stand).")
    out = sorted(links.values(), key=lambda lk: (lk.loc, lk.day, lk.road, lk.arrived, lk.key))
    for lk in out:
        if lk.next_key and lk.attune is not None and lk.attune != (lk.next_day, lk.next_key):
            # (5.0.20) two units leaving on one train that work the same trains all day can swap diagrams: no
            # difference to list (the owner's rule of 18 Dec 2026 for the order check, East Grinstead's 1L03)
            lk.alike = same_work(best.get(lk.attune), best.get((lk.next_day, lk.next_key)))
        if not lk.next_key:
            # flagged only where Attune's notes send it somewhere (a unit Attune leaves stabled, as at a depot, is
            # not a fault) and the XML has the next day (an export without Saturday cannot say what leaves then)
            if lk.attune is not None and (lk.day + 1) % 7 in days:
                lk.flags.append(_not_taken(lk, best, named_twice))
        if lk.attune is None:
            gone = attune_missing(best, lk.day, lk.key, days)
            if gone is not None:
                lk.flags.append(f"Its next working in Attune's notes, {_label(*gone)}, is not in the XML."
                                if mode == "attune" else
                                f"Attune's notes send it to {_label(*gone)}, which is not in the XML.")
        elif mode == "berths" and lk.agrees is False and lk.attune is not None:
            lk.flags.append(f"Attune's notes send it to {_label(*lk.attune)}.")
    return Worked(out, flags, ends, mode)


# activities that only say a unit joined or left (one unit of a pair often records them alone): not work
_COUPLING = {"ATTACH", "ATTTT", "DETACH", "DETTT"}


def same_work(a: Optional[UnitDiagram], b: Optional[UnitDiagram]) -> bool:
    """Whether two units leaving on one train could swap diagrams with nothing working otherwise: the same unit
    type, the same trains at the same times all day (so coupled until they next berth, together), the same end
    and the same activities where they stand (attach and detach left out)."""
    if a is None or b is None or a.fleet != b.fleet:
        return False

    def work(d: UnitDiagram):
        acts = []
        for n, loc, ids in d.stops:
            kept = tuple(sorted({i.strip() for i in ids} - _COUPLING - {""}))
            if kept:
                acts.append((n, loc, kept))
        return [(m.key, m.origin, m.dest, m.dep, m.arr) for m in d.moves], d.static_loc, sorted(acts)
    return work(a) == work(b)


def _not_taken(lk: Link, best: Dict[Key, UnitDiagram], named_twice: Dict[Key, List[Key]]) -> str:
    """Why nothing took a unit out that Attune's notes send somewhere."""
    assert lk.attune is not None
    target = _label(*lk.attune)
    d = best.get(lk.attune)
    if d is not None and d.moves and d.moves[0].origin != lk.loc:
        return f"Attune's notes send it to {target}, which starts at {d.moves[0].origin}, not here."
    others = [k for k in named_twice.get(lk.attune, ()) if k != (lk.day, lk.key)]
    if others:
        return f"Attune's notes send it to {target}, as they do {_label(*others[0])}."
    return f"Nothing takes it out again during the week (Attune's notes send it to {target})."


# (5.0.21, the owner) a word in a place's name that says it is not a station, its full stops taken out: its
# numbered roads are roads, not platforms (the STP macro's CiNotStation has the same list)
NOT_A_STATION = frozenset("sdg sdgs siding sidings sidin sid yard depot shed chs t&rsmd tmd emud cs csd "
                          "carriage".split())


def not_a_station(name: str) -> bool:
    """Whether a place's name has a word of NOT_A_STATION, letters written apart joined up ('Bedford C S')."""
    words = [w.strip("(),-") for w in name.lower().replace(".", "").split()]
    run = ""
    for w in words + [""]:
        if len(w) == 1:
            run += w
        elif run:
            words.append(run)
            run = ""
    return any(w in NOT_A_STATION for w in words)


def road_words(road: str, name: str = "") -> str:
    """A road as the Notes name it: 'platform 2' at a station, 'road 2' at a place whose name (`name`, the XML's)
    says it is a siding, yard or depot, and 'road S2' or 'road 8F' for any road that is not a plain number."""
    if not road:
        return "an unnamed road"
    return f"platform {road}" if road.isdecimal() and not not_a_station(name) else f"road {road}"


def _ordinal(n: int) -> str:
    return f"{n}{'th' if 10 <= n % 100 <= 20 else {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th')}"


def chosen(xmls: Sequence[BerthXML], keep: Optional[Keep] = None
           ) -> Tuple[Dict[Key, UnitDiagram], Dict[Tuple[int, str], TrainVersion]]:
    """Each (weekday, diagram)'s diagram as the chart uses it (STP over LTP, then the later XML), only those
    `keep` allows (a date split's, filled from the nearest part: stays._choose), and every train by (XML, trainKey)."""
    from .stays import _choose
    best = _choose(xmls, keep)
    trains = {(x.diagrams[0].source if x.diagrams else 0, k): t for x in xmls for k, t in x.trains.items()}
    return best, trains


def from_xmls(xmls: Sequence[BerthXML], mode: str = "berths", keep: Optional[Keep] = None,
              set_ends: Optional[Dict] = None, places: Optional[Places] = None, model=None) -> Worked:
    from .xmlread import platform
    best, trains = chosen(xmls, keep)
    places = places or Places()
    add_signals(places, xmls)
    return work_out(best, trains, platform, load_ends() if set_ends is None else set_ends, mode, places, model)


def add_signals(places: Places, xmls: Sequence[BerthXML]) -> int:
    """Place the XMLs' signal timing points (Places.add_signals)."""
    names = location_names(xmls)
    places.names.update(names)
    return places.add_signals(names, (t for x in xmls for t in x.trains.values()))


def location_names(xmls: Sequence[BerthXML]) -> Dict[str, str]:
    """Every location's description in the XMLs, by TIPLOC."""
    names: Dict[str, str] = {}
    for x in xmls:
        names.update(x.locations)
    return names


@dataclass
class RoadEnd:
    """A road as Road ends... lists it: its guess (from the track model or the trains) and the planner's setting."""
    loc: str
    name: str
    road: str
    guess: str                       # '' (open at both ends), 'L' or 'C': the closed end
    source: str                      # 'chart', 'model', 'trains' or '' (not known)
    set_to: Optional[str] = None     # the planner's setting, None when there is none

    def guess_words(self) -> str:
        return f"{CLOSED[self.guess]} ({SOURCES[self.source]})" if self.source else "Not known"


def road_ends(xmls: Sequence[BerthXML], set_ends: Optional[Dict[Tuple[str, str], str]] = None,
              places: Optional[Places] = None, model=None) -> List[RoadEnd]:
    """Every named platform or road units berth on in the XML(s), by location, with its guessed ends and the
    planner's setting."""
    from .xmlread import platform
    best, trains = chosen(xmls)
    places = places or Places()
    add_signals(places, xmls)
    set_ends = load_ends() if set_ends is None else set_ends
    evs = [e for e in events(best, trains, places, platform) if e.road]
    guessed = guess_ends(evs, {}, places, model)
    names: Dict[str, str] = {}
    for x in xmls:
        names.update(x.locations)
    return sorted((RoadEnd(loc, names.get(loc, loc), road, g, src, set_ends.get((loc, road)))
                   for (loc, road), (g, src) in guessed.items() if road),
                  key=lambda r: (r.name, r.loc, (len(r.road), r.road)))


# ------------------------------------------------------------------------------------------- the list
LIST_HEADERS = ["Night", "Location", "TIPLOC", "Platform or road", "Ends of the road", "Place when it leaves",
                "Diagram in", "Unit type", "Arrives on", "Arrives", "Next-day diagram", "Day", "Leaves on", "Leaves",
                "Attune's notes give", "Same as Attune", "Check"]
LIST_WIDTHS = [10, 26, 10, 12, 24, 12, 11, 10, 11, 8, 13, 8, 11, 8, 15, 10, 70]


def _in_order(worked: Worked, names: Dict[str, str]) -> List[Link]:
    """The links as the list shows them: by location, night, road and place."""
    return sorted(worked.links, key=lambda lk: (names.get(lk.loc, lk.loc), lk.loc, lk.day, lk.road,
                                                lk.position or 99, lk.key))


def link_about(lk: Link, best: Dict[Key, UnitDiagram]):
    """What a next-day list row's hover note can show (layout.CellAbout, as a chart cell's): the units on the train
    it arrives on, its activities where it stands and the trains in and out with their places (4.37.31)."""
    from .layout import CellAbout
    from .stays import _acts_at
    came, goes = best.get((lk.day, lk.key)), best.get((lk.next_day, lk.next_key)) if lk.next_key else None
    last = came.moves[-1] if came is not None and came.moves else None
    first = goes.moves[0] if goes is not None and goes.moves else None
    units = tuple(last.coupled) if last is not None and len(last.coupled) > 1 else (lk.key,)
    differs = lk.agrees is False and lk.attune is not None and lk.next_key
    return CellAbout(units, _acts_at(came, goes, lk.loc) if came is not None else (),
                     (lk.train_in, came_from(None, came, len(came.moves) - 1) if came is not None and last is not None
                      else "", lk.arrived) if lk.train_in else None,
                     ((lk.train_out, goes_to(goes, 0) if goes is not None and first is not None else "", lk.left,
                       lk.next_key),)
                     if lk.train_out else (),
                     next=(_label(*lk.attune) if differs and lk.attune else lk.next_key),
                     berths=_label(lk.next_day, lk.next_key) if differs else "", issue=" ".join(lk.faults))


def list_notes(worked: Worked, names: Dict[str, str], note_of: Callable[[Link], str]) -> Dict[int, Tuple[int, str]]:
    """Each row's hover note (on its Diagram in column), as list_rows orders the rows: row -> (column, text)."""
    col = LIST_HEADERS.index("Diagram in") + 1
    return {i: (col, text) for i, lk in enumerate(_in_order(worked, names)) for text in [note_of(lk)] if text}


def list_rows(worked: Worked, names: Dict[str, str]) -> Tuple[List[list], Dict[int, str]]:
    """The next-day list's rows for one part of the timetable (by location, night, road and place), and the rows
    to shade: 'bad' for a working that does not work at the berth, 'review' where Attune's notes differ."""
    from rstools.clock import clock as hhmm
    from rstools.days import DAY_NAMES
    rows: List[list] = []
    fills: Dict[int, str] = {}
    for lk in _in_order(worked, names):
        closed, source = worked.ends.get((lk.loc, lk.road), ("", ""))
        ends = CLOSED[closed] + (f" ({SOURCES[source]})" if source else "") if lk.road else ""
        same = "" if lk.agrees is None else "Yes" if lk.agrees else "No"
        if lk.faults:
            fills[len(rows)] = "bad"
        elif lk.agrees is False:
            fills[len(rows)] = "review"
        said = road_words(lk.road, names.get(lk.loc, ""))
        rows.append([DAY_NAMES[lk.day][:3], names.get(lk.loc, lk.loc), lk.loc, said[:1].upper()
                     + said[1:] if lk.road else "Not given", ends,
                     f"{lk.position} of {lk.of}" if lk.position else "", lk.key, lk.fleet, lk.train_in,
                     hhmm(lk.arrived, "+"), lk.next_key, DAY_NAMES[lk.next_day][:3] if lk.next_key else "",
                     lk.train_out, hhmm(lk.left, "+") if lk.next_key else "",
                     f"{lk.attune[1]} ({DAY_NAMES[lk.attune[0]][:3]})" if lk.attune else "", same,
                     " ".join(lk.flags)])
    for f in worked.flags:
        fills[len(rows)] = "bad"
        rows.append([""] * (len(LIST_HEADERS) - 1) + [f])
    return rows, fills


def write_list(parts: Sequence[Tuple[str, Worked]], names: Dict[str, str], path: str, about: List[list],
               missing: Sequence[Tuple[str, list]] = (), placed: Optional[Sequence] = None,
               broken: Optional[Sequence[Tuple[str, list]]] = None,
               titles: Optional[Sequence[str]] = None,
               notes: Optional[Sequence[Callable[[Link], str]]] = None,
               order: Optional[Sequence[Tuple[str, "unitorder.Checked"]]] = None) -> None:
    """The next-day diagram numbers as a workbook: a summary, a sheet for each part of the timetable (one when there
    are no date splits), the ends of every road as used and, given `missing` (rstools.berthing.activities.for_parts),
    the activities the diagrams could or should have and do not. Given `placed` and `broken`
    (rstools.berthing.rules), the units that break a berthing rule and every rule read. `titles`: each part's
    sheet name, where its label (the parts it lists) is longer. `notes`: each part's hover note for a row
    (list_notes; None: none). `order`: each part's unit order check (unitorder.check; 4.46.0)."""
    from rstools.timetable.xlstyle import add_sheet, new_workbook, save
    wb = new_workbook()
    summary = list(about)
    for label, worked in parts:
        c = worked.counts()
        summary.append([f"{label}: next-day workings found" if label else "Next-day workings found", c["links"]])
        summary.append([f"{label}: the same as Attune's notes" if label else "The same as Attune's notes",
                        c["agree"]])
        summary.append([f"{label}: different from Attune's notes" if label else "Different from Attune's notes",
                        c["differ"]])
        summary.append([f"{label}: to check" if label else "To check (red rows)", c["flagged"]])
    from . import activities, unitorder
    if order is not None:
        summary += unitorder.summary(order)
    for label, found in missing:
        counts = {k: sum(1 for m in found if m.kind == k) for k in activities.KINDS}
        summary.append([f"{label}: activities missing", ", ".join(f"{activities.KIND_NAMES[k]} {n}"
                                                                    for k, n in counts.items() if n) or "None"])
    from . import rules
    for label, found in broken or ():
        counts = {k: sum(1 for m in found if m.kind == k) for k in rules.RULE_KINDS}
        summary.append([f"{label}: berthing rules broken", ", ".join(f"{rules.RULE_NAMES[k]} {n}"
                                                                      for k, n in counts.items()
                                                                      if n and k not in rules.NOTE_KINDS) or "None"])
        if any(counts[k] for k in rules.NOTE_KINDS):
            summary.append([f"{label}: from the crew compendium", ", ".join(
                f"{rules.RULE_NAMES[k]} {counts[k]}" for k in rules.NOTE_KINDS if counts[k])])
    add_sheet(wb, "Summary", ["Item", "Detail"], summary, [44, 90])
    for n, (label, worked) in enumerate(parts):
        rows, fills = list_rows(worked, names)
        title = (titles[n] if titles else label) or "Next-day workings"
        add_sheet(wb, title, LIST_HEADERS, rows, LIST_WIDTHS, fills=fills,
                  notes=list_notes(worked, names, notes[n]) if notes else None,
                  heading=f"Next-day diagram numbers{' – ' + label if label else ''}",
                  note="Worked out from where each unit berths: its platform or road, the order units came in and "
                       "the end each road is left by. Red: it does not work at the berth (see Check). Amber: "
                       "Attune's notes give another diagram.")
    ends: Dict[Tuple[str, str], Tuple[str, str]] = {}
    for _label, worked in parts:
        ends.update(worked.ends)
    add_sheet(wb, "Road ends", ["Location", "TIPLOC", "Platform or road", "Ends of the road", "From"],
              [[names.get(loc, loc), loc, road, CLOSED[c], SOURCES[src]] for (loc, road), (c, src)
               in sorted(ends.items(), key=lambda kv: (names.get(kv[0][0], kv[0][0]), kv[0][1])) if road],
              [26, 10, 16, 26, 30],
              note="Change a road's ends in the berthing chart's Road ends... window; they are kept for every run.")
    if order is not None:
        unitorder.write(wb, order, names, add_sheet)
    if missing:
        rows, fills = activities.rows(missing, names)
        add_sheet(wb, "Activities", activities.HEADERS, rows or [["None identified"] + [""] * 9], activities.WIDTHS,
                  fills=fills, heading="Activities the diagrams could or should have",
                  note="STABLD where a diagram ends; ATTACH or DETACH where its formation changes; CET overnight on "
                       "a road where CET is done, as far along it as units there get one; CET or WASH where another "
                       "version of the same stand has it and this one stands as long, at the same place and road.")
    if broken is not None:
        rows, fills = rules.rows(broken, names)
        add_sheet(wb, "Berthing rules", rules.HEADERS, rows or [["None identified"] + [""] * 9], rules.WIDTHS,
                  fills=fills, heading="Units that break a berthing rule",
                  note="Attaching or detaching where it is not allowed; more cars on a road on a night than it "
                       "holds; a unit on a road another road's cars block that night; a 12-car Class 700 where it "
                       "must not be planned. The rules are listed on the Rules read sheet.")
    if placed is not None:
        add_sheet(wb, "Rules read", rules.READ_HEADERS, rules.read_rows(placed) or [["None identified"] + [""] * 8],
                  rules.READ_WIDTHS, heading="The berthing rules read",
                  note="Every rule from the berthing chart's notes and capacities and each TPR or rule book given, "
                       "with the platforms or roads of the XML it was matched to. A rule not matched is not checked.")
    save(wb, path, "Next-day diagram numbers")


def merge_ends(kept: Dict[Tuple[str, str], str], chosen: Dict[Tuple[str, str], Optional[str]]
                ) -> Dict[Tuple[str, str], str]:
    """The planner's road ends with the window's choices put in (a road set back to as guessed is taken out);
    roads of other XMLs are kept."""
    out = dict(kept)
    for key, value in chosen.items():
        if value is None:
            out.pop(key, None)
        else:
            out[key] = value
    return out
