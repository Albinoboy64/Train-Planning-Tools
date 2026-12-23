"""The order of the units in a coupled train as it leaves a berth (stage 7b of the plan to 5.0, 4.46.0).

Attune lists a train's units front first (`<coupled position="n">`, position 1 at the front in the direction of
travel). Where units stay coupled through a turnround it swaps them when the train reverses, nearly always rightly;
the risk is stabling, where units come in apart, or on other days, and leave together. Here every departure of two
or more units from a berth is played out on its road (`nextday`'s week, with the units Attune's notes name) and the
order the road gives them is compared with Attune's.

An order is only ever reported as confirmed when the road is: its closed end (or that it is open at both ends) set by
the planner in Road ends..., or given alike by two independent sources (the berthing chart's LE / CE notes, Network
Rail's TPS track model, buffer stops in Network Rail's network model at the end of that track, and the trains that
use it), with none of them saying otherwise. Anything else is *Not confirmed*: nothing is guessed. A stay the XML
gives no platform or road for takes the berthing chart's road where the chart has only one there.

Also checked, with no geography needed: every diagram on one train lists its units in the same order, and units kept
coupled through a turnround swap order exactly when the train reverses (`formations`)."""
from __future__ import annotations

import math
from collections import defaultdict
from dataclasses import dataclass, field
from typing import Callable, Dict, List, Optional, Sequence, Set, Tuple

from rstools.days import DAY_NAMES

from . import nextday
from .nextday import Event, Places
from .stays import Keep
from .xmlread import BerthXML, TrainVersion

RoadKey = Tuple[str, str]                   # (TIPLOC, platform or road)
INFRA_NEAR = 60.0                           # metres: a buffer stop this near the end of a TPS track is that end's
SOURCES = ("chart", "model", "infra", "trains")
SOURCE_NAMES = {"set": "Set by you", "chart": "Berthing chart (LE / CE)", "model": "TPS track model",
                "infra": "Network model buffer stops", "trains": "Trains using it"}
SOURCE_WORDS = {"chart": "the berthing chart's LE / CE notes", "model": "Network Rail's TPS track model",
                "infra": "buffer stops in Network Rail's network model", "trains": "the trains using it"}
ANSWERS: Dict[Optional[str], str] = {None: "", "": "Open at both ends", "L": "Closed at the London end",
                                     "C": "Closed at the Country end"}
SAME, REVERSED, OTHER, NOT_CONFIRMED = "Same", "Reversed", "Other", "Not confirmed"
STATUSES = (SAME, REVERSED, OTHER, NOT_CONFIRMED)
GREY = "D9D9D9"


@dataclass
class Road:
    """A road's ends as every source gives them, and whether that is confirmed."""
    loc: str
    road: str
    says: Dict[str, Optional[str]] = field(default_factory=dict)  # source -> 'L' / 'C' closed, '' open, None silent
    set_to: Optional[str] = None            # the planner's own setting

    @property
    def end(self) -> Optional[str]:
        """The closed end ('' open at both ends) when confirmed, else None."""
        return self._verdict()[0]

    def why_not(self) -> str:
        """Why its ends are not confirmed ('' when they are)."""
        return self._verdict()[1]

    def _verdict(self) -> Tuple[Optional[str], str]:
        """Its confirmed ends and why not. The trains say which end they use: all one end fits a road closed at the
        other or open at both; both ends used means open at both."""
        if self.set_to is not None:
            return self.set_to, ""
        hard = {s: v for s, v in self.says.items() if v is not None and s != "trains"}
        used = self.says.get("trains")
        closed = {v for v in hard.values() if v}
        opened = any(v == "" for v in hard.values())
        if len(closed) > 1 or (closed and opened) or (closed and used is not None and used not in closed):
            given = {s: v for s, v in self.says.items() if v is not None}
            return None, "The sources disagree on its ends: " + "; ".join(
                f"{SOURCE_WORDS[s]}: {self._words(s, v)}" for s, v in given.items()) + "."
        if closed:
            end = next(iter(closed))
            backing = sum(1 for v in hard.values() if v == end) + (used == end)
            if backing >= 2:
                return end, ""
            s, v = next(iter(hard.items()))
            return None, f"Only one source gives its ends ({SOURCE_WORDS[s]}: {self._words(s, v)})."
        if opened:
            if used == "":
                return "", ""
            if used:
                return None, (f"The track model shows no buffer stop on it, and only the trains say which end is used "
                              f"(they all use the {nextday.SIDES[_other(used)]}).")
            return None, "Only one source gives its ends (the track model shows no buffer stop on it)."
        if used is not None:
            return None, f"Only one source gives its ends (the trains: {self._words('trains', used)})."
        return None, "No source gives its ends."

    @staticmethod
    def _words(source: str, v: str) -> str:
        if source == "trains":
            return "they use both ends" if v == "" else f"they all use the {nextday.SIDES[_other(v)]}"
        return ANSWERS[v].lower()

    def confirmed_by(self) -> str:
        if self.set_to is not None:
            return SOURCE_NAMES["set"]
        end = self.end
        if end is None:
            return ""
        return ", ".join(SOURCE_NAMES[s] for s in SOURCES if self.says.get(s) == end)


def _other(end: str) -> str:
    return "C" if end == "L" else "L"


@dataclass
class Departure:
    """One departure of two or more units from a berth, with Attune's order and the road's."""
    day: int
    loc: str
    road: str
    train: str
    leaves: int                             # seconds from its day's midnight
    attune: List[str]                       # diagrams, front first, as Attune lists them
    real: List[str]                         # as the road gives them (empty when not known)
    status: str
    why: str = ""
    road_from_chart: bool = False


@dataclass
class Formation:
    """A train whose units Attune lists in an order that does not hold together."""
    day: int
    train: str
    place: str
    at: int
    orders: List[str]                       # the orders found, each as 'A, B'
    why: str


@dataclass
class Checked:
    departures: List[Departure]
    formations: List[Formation]
    roads: Dict[RoadKey, Road]

    def counts(self) -> Dict[str, int]:
        return {s: sum(1 for d in self.departures if d.status == s) for s in STATUSES}


# ------------------------------------------------------------------------------------------- the roads
def _track_ends(roads: Set[RoadKey], places: Places, model=None, buffers=None
                ) -> Dict[RoadKey, Tuple[Optional[str], Optional[str]]]:
    """What Network Rail's TPS track model says of each road it names (closed end 'L' / 'C', '' open at both ends)
    and whether the network model has a buffer stop at that closed end ('L' / 'C' when it has, None when not)."""
    if model is None:
        try:
            from rstools.network import tps
            model = tps.load_model()
        except (OSError, ValueError):
            return {}
    if buffers is None:
        from rstools.network import infra
        buffers = infra.load()["ends"]
    grid: Dict[Tuple[int, int], List[Tuple[float, float]]] = defaultdict(list)
    for e in buffers:
        grid[(int(e[0] // 100), int(e[1] // 100))].append((e[0], e[1]))

    def buffer_near(p: Tuple[float, float]) -> bool:
        gx, gy = int(p[0] // 100), int(p[1] // 100)
        return any(math.dist(p, q) <= INFRA_NEAR for dx in (-1, 0, 1) for dy in (-1, 0, 1)
                   for q in grid.get((gx + dx, gy + dy), ()))

    ends_of: Dict[int, int] = defaultdict(int)
    where: Dict[int, int] = {}
    for ci, ch in enumerate(model.chains):
        if ch.nodes:
            ends_of[ch.nodes[0]] += 1
            ends_of[ch.nodes[-1]] += 1
            for n in ch.nodes:
                where.setdefault(n, ci)
    out: Dict[RoadKey, Tuple[Optional[str], Optional[str]]] = {}
    for loc, road in roads:
        tracks = [t for t in model.tracks.get(loc, ()) if nextday.road_of(t.platform) == road and t.nodes]
        if not tracks:
            continue
        closed: Set[str] = set()
        backed: Set[str] = set()
        known = False
        for t in tracks:
            for node in (t.nodes[0], t.nodes[-1]):
                inside = where.get(node)
                if inside is None:
                    continue
                ch = model.chains[inside]
                if not ch.marks:
                    continue
                known = True
                for term, first in ((ch.nodes[0], True), (ch.nodes[-1], False)):
                    if ends_of.get(term, 0) != 1:
                        continue
                    near = ch.marks[0] if first else ch.marks[-1]
                    far = ch.marks[-1] if first else ch.marks[0]
                    side = places.side_of_point((far.east, far.north), (near.east, near.north), 20)
                    if side:
                        closed.add(side)
                        if buffer_near((near.east, near.north)):
                            backed.add(side)
        if not known:
            continue
        tps_says = closed.pop() if len(closed) == 1 else "" if not closed else None
        out[(loc, road)] = (tps_says, tps_says if tps_says and tps_says in backed else None)
    return out


def _trains_say(evs: Sequence[Event]) -> Dict[RoadKey, Optional[str]]:
    """The ends the trains show: closed at the other end when two or more all use one end, open when both are used."""
    sides: Dict[RoadKey, Set[str]] = defaultdict(set)
    count: Dict[RoadKey, int] = defaultdict(int)
    for e in evs:
        count[(e.loc, e.road)] += 1
        if e.side:
            sides[(e.loc, e.road)].add(e.side)
    out: Dict[RoadKey, Optional[str]] = {}
    for road, got in sides.items():
        if len(got) == 2:
            out[road] = ""
        elif count[road] >= 2:
            out[road] = "C" if got == {"L"} else "L"
    return out


def register(evs: Sequence[Event], set_ends: Dict[RoadKey, str], places: Places, model=None,
             chart: Optional[Dict[RoadKey, str]] = None, buffers=None) -> Dict[RoadKey, Road]:
    """Every named road the units use, with what each source says of its ends."""
    roads = {(e.loc, e.road) for e in evs if e.road}
    chart = nextday.chart_ends() if chart is None else chart
    track = _track_ends(roads, places, model, buffers) if roads else {}
    trains = _trains_say([e for e in evs if e.road])
    out: Dict[RoadKey, Road] = {}
    for key in sorted(roads):
        tps_says, infra_says = track.get(key, (None, None))
        out[key] = Road(key[0], key[1], {"chart": chart.get(key, chart.get((key[0], "*"))), "model": tps_says,
                                         "infra": infra_says, "trains": trains.get(key)},
                        set_ends.get(key))
    return out


def chart_roads(layout=None) -> Dict[str, str]:
    """TIPLOC -> its one road, where the berthing chart has only one berth there with only one road named."""
    from . import rules, sets
    layout = sets.base_layout("SNGX") if layout is None else layout
    codes: Dict[str, Set[str]] = defaultdict(set)
    for tip, got in rules.berth_ids(layout).values():
        codes[tip].update(got)
    return {tip: next(iter(got)) for tip, got in codes.items() if len(got) == 1 and "*" not in got}


# ------------------------------------------------------------------------------------------- formations
def formations(best, trains: Dict[Tuple[int, str], TrainVersion], places: Places) -> List[Formation]:
    """Trains whose diagrams list their units in different orders, and units kept coupled through a turnround whose
    order does not swap exactly when the train reverses (each end as nextday._side_of tells it; not told: left out)."""
    from rstools.clock import clock as hhmm
    seen: Dict[tuple, Dict[str, Tuple[str, ...]]] = defaultdict(dict)
    for (day, key), d in best.items():
        for m in d.moves:
            if len(m.coupled) > 1:
                seen[(day, d.source, m.key or m.train, m.train, m.origin, m.dep or 0)][key] = tuple(m.coupled)
    out: List[Formation] = []
    for (day, _src, _k, train, origin, dep), by in seen.items():
        orders = sorted(set(by.values()))
        if len(orders) > 1:
            out.append(Formation(day, train, origin, dep, [", ".join(o) for o in orders],
                                 "Its diagrams list its units in different orders."))
    for (day, key), d in best.items():
        for a, b in zip(d.moves, d.moves[1:]):
            if (len(a.coupled) < 2 or a.coupled[0] != key or set(a.coupled) != set(b.coupled)
                    or a.dest != b.origin):
                continue
            came = nextday._side_of(trains.get((d.source, a.key)), a.dest, places, True)
            goes = nextday._side_of(trains.get((d.source, b.key)), b.origin, places, False)
            if not came or not goes:
                continue
            before, after = list(a.coupled), list(b.coupled)
            if came == goes and after == before[::-1] or came != goes and after == before:
                continue
            why = ("The train reverses here, but Attune keeps the order" if came == goes and after == before else
                   "The train runs straight through, but Attune swaps the order" if after == before[::-1] else
                   "Attune changes the order though the units stay coupled")
            out.append(Formation(day, f"{a.train} → {b.train}", a.dest, b.dep or 0,
                                 [", ".join(before), ", ".join(after)],
                                 f"{why} (in at the {nextday.SIDES[came]}, out at the {nextday.SIDES[goes]}, "
                                 f"{hhmm(b.dep) if b.dep else ''})".replace(", )", ")")))
    return sorted(out, key=lambda f: (f.day, f.at, f.train, f.place))


# ------------------------------------------------------------------------------------------- the check
def check(xmls: Sequence[BerthXML], keep: Optional[Keep] = None, set_ends: Optional[Dict[RoadKey, str]] = None,
          places: Optional[Places] = None, model=None, layout=None, chart: Optional[Dict[RoadKey, str]] = None,
          buffers=None) -> Checked:
    """Each departure of two or more units from a berth: Attune's order against the order its road gives them."""
    from .xmlread import platform
    places = places or nextday.Places()
    nextday.add_signals(places, xmls)
    set_ends = nextday.load_ends() if set_ends is None else set_ends
    best, trains = nextday.chosen(xmls, keep)
    one_road = chart_roads(layout)

    def platform_or_chart(train: Optional[TrainVersion], loc: str, arriving: bool) -> str:
        return platform(train, loc, arriving) or one_road.get(loc, "")

    week = nextday.events(best, trains, places, platform_or_chart)
    roads = register(week, set_ends, places, model, chart, buffers)
    ends = nextday.guess_ends(week, set_ends, places, model, chart)
    for key, rd in roads.items():
        if rd.end is not None:
            ends[key] = (rd.end, "confirmed")
    worked = nextday.work_out(best, trains, platform_or_chart, set_ends, "attune", places, model, ends=ends)
    by_next = {(lk.next_day, lk.next_key): lk for lk in worked.links if lk.next_key}
    out: List[Departure] = []
    for e in week:
        if e.arriving or len(e.units) < 2:
            continue
        keys = [k for k, _f in e.units]
        dep = Departure(e.day, e.loc, e.road, e.train, e.when - e.day * 86400, keys, [], NOT_CONFIRMED)
        r: Optional[Road] = roads.get((e.loc, e.road)) if e.road else None
        if e.road and e.road == one_road.get(e.loc):
            d0 = best[(e.day, keys[0])]
            dep.road_from_chart = not platform(trains.get((d0.source, d0.moves[0].key)), e.loc, False)
        links = [by_next.get((e.day, k)) for k in keys]
        if not e.road:
            dep.why = ("The XML gives no platform or road, and the berthing chart has more than one road here."
                       if e.loc not in one_road else "The berthing chart's road is not in its berth list.")
        elif r is None or r.end is None:
            dep.why = r.why_not() if r is not None else "No source gives its ends."
        elif r.end == "" and not e.side:
            dep.why = "The road is open at both ends, and which end the train leaves by is not known."
        elif any(lk is None for lk in links):
            gone = [k for k, lk in zip(keys, links) if lk is None]
            dep.why = (f"No unit is found on the road for {', '.join(gone)}: Attune's notes name none, or it came "
                       "in on a day the XML does not have.")
        elif any(lk is not None and not lk.sure for lk in links):
            dep.why = "Which end a unit came in at is not known, so its place on the road is not."
        else:
            faults = [f for lk in links if lk is not None for f in lk.faults if not f.startswith("Would leave on")]
            moved = [f for f in faults if f.startswith("Berthed on")]
            if moved:
                dep.why = moved[0] + " The move between the roads is not in the XML, so the order is not known."
            elif faults:
                dep.status, dep.why = OTHER, faults[0]
            else:
                dep.real = [lk.next_key for lk in sorted((lk for lk in links if lk is not None),
                                                         key=lambda lk: lk.position)]
                dep.status = (SAME if dep.real == keys else REVERSED if dep.real == keys[::-1] else OTHER)
                if dep.status != SAME:
                    dep.why = "The units stand on the road in another order from Attune's."
                    if all(nextday.same_work(best.get((e.day, a)), best.get((e.day, b)))
                           for a, b in zip(keys, dep.real) if a != b):
                        dep.why += (" Their diagrams do the same work all day, coupled, so it makes no difference"
                                    " which unit works which: not flagged on the chart.")
        out.append(dep)
    out.sort(key=lambda d: (d.loc, d.day, d.leaves, d.train))
    return Checked(out, formations(best, trains, places), roads)


# ------------------------------------------------------------------------------------------- the sheets
HEADERS = ["Day", "Location", "TIPLOC", "Platform or road", "Ends of the road", "Confirmed by", "Train", "Leaves",
           "Attune's order (front first)", "Order on the road (front first)", "Status", "Why"]
WIDTHS = [10, 26, 10, 12, 24, 30, 8, 8, 28, 28, 13, 70]
FORMATION_HEADERS = ["Day", "Train", "At", "Time", "Orders found", "Why"]
FORMATION_WIDTHS = [10, 16, 26, 8, 44, 90]
ROAD_HEADERS = ["Location", "TIPLOC", "Platform or road", "Departures it decides"] + [
    SOURCE_NAMES[s] for s in SOURCES] + ["Why not confirmed", "Map"]
ROAD_WIDTHS = [26, 10, 12, 12, 24, 24, 24, 24, 60, 40]


def rows(parts: Sequence[Tuple[str, Checked]], names: Dict[str, str]) -> Tuple[List[list], Dict[int, str]]:
    from rstools.clock import clock as hhmm
    out: List[list] = []
    fills: Dict[int, str] = {}
    labelled = len(parts) > 1
    for label, got in parts:
        for d in got.departures:
            r = got.roads.get((d.loc, d.road))
            road = d.road + (" (from the chart)" if d.road_from_chart else "")
            row = [DAY_NAMES[d.day], names.get(d.loc, d.loc), d.loc, road,
                   ANSWERS[r.end] if r is not None and r.end is not None else "Not confirmed" if d.road else "",
                   r.confirmed_by() if r is not None else "", d.train, hhmm(d.leaves),
                   ", ".join(d.attune), ", ".join(d.real), d.status, d.why]
            if labelled:
                row = [label] + row
            if d.status in (REVERSED, OTHER):
                fills[len(out)] = "bad"
            elif d.status == NOT_CONFIRMED:
                fills[len(out)] = GREY
            out.append(row)
    return out, fills


def formation_rows(parts: Sequence[Tuple[str, Checked]], names: Dict[str, str]) -> List[list]:
    from rstools.clock import clock as hhmm
    seen: Set[tuple] = set()
    out: List[list] = []
    for _label, got in parts:
        for f in got.formations:
            row = (DAY_NAMES[f.day], f.train, names.get(f.place, f.place), hhmm(f.at) if f.at else "",
                   " / ".join(f.orders), f.why)
            if row not in seen:
                seen.add(row)
                out.append(list(row))
    return out


def road_rows(parts: Sequence[Tuple[str, Checked]], names: Dict[str, str]) -> List[list]:
    """Every road not confirmed that decides a departure of two or more units, with each source's answer."""
    count: Dict[RoadKey, int] = defaultdict(int)
    roads: Dict[RoadKey, Road] = {}
    for _label, got in parts:
        for d in got.departures:
            r = got.roads.get((d.loc, d.road))
            if r is not None and r.end is None:
                count[(d.loc, d.road)] += 1
                roads[(d.loc, d.road)] = r
    places = _where()
    out = []
    for key in sorted(roads, key=lambda k: (names.get(k[0], k[0]), k)):
        r = roads[key]
        said = [_said(s, r.says.get(s)) for s in SOURCES]
        out.append([names.get(r.loc, r.loc), r.loc, r.road, count[key]] + said
                   + [r.why_not(), _map_link(places.get(r.loc))])
    return out


def _said(source: str, v: Optional[str]) -> str:
    if v is None:
        return ""
    words = Road._words(source, v)
    return words[:1].upper() + words[1:]


def _where() -> Dict[str, Tuple[float, float]]:
    try:
        from rstools.network import places
        return {k: (p.east, p.north) for k, p in places.load().items()}
    except (OSError, ValueError):
        return {}


def _map_link(p: Optional[Tuple[float, float]]) -> str:
    """An OpenStreetMap link to a place given in British National Grid metres."""
    if p is None:
        return ""
    from rstools.network import grid
    lat, lon = grid.from_grid(p[0], p[1], grid.BNG)
    return f"https://www.openstreetmap.org/?mlat={lat:.5f}&mlon={lon:.5f}#map=17/{lat:.5f}/{lon:.5f}"


def summary(parts: Sequence[Tuple[str, Checked]]) -> List[list]:
    out = []
    for label, got in parts:
        c = got.counts()
        out.append([f"{label}: unit order" if label else "Unit order (departures of two or more units)",
                    ", ".join(f"{s} {c[s]}" for s in STATUSES)])
    return out


def write(wb, parts: Sequence[Tuple[str, Checked]], names: Dict[str, str],
          add_sheet: Callable[..., object]) -> None:
    """The Unit order, Formations to check and Roads to confirm sheets."""
    got, fills = rows(parts, names)
    headers = (["Date split"] if len(parts) > 1 else []) + HEADERS
    widths = ([20] if len(parts) > 1 else []) + WIDTHS
    add_sheet(wb, "Unit order", headers, got or [["None identified"] + [""] * (len(headers) - 1)], widths,
              fills=fills, heading="The order of the units in each train that leaves a berth with two or more",
              note="Attune's order against the order the units stand on the road. Red: Attune's order is not the "
                   "road's. Grey: not confirmed, as the road's ends are not confirmed by two sources or by you (see "
                   "Roads to confirm), or the XML and the berthing chart give no road. Nothing is guessed.")
    add_sheet(wb, "Formations to check", FORMATION_HEADERS,
              formation_rows(parts, names) or [["None identified"] + [""] * 5], FORMATION_WIDTHS,
              heading="Trains whose unit order does not hold together",
              note="A train whose diagrams list its units in different orders, or units kept coupled through a "
                   "turnaround whose order does not swap exactly when the train reverses.")
    add_sheet(wb, "Roads to confirm", ROAD_HEADERS,
              road_rows(parts, names) or [["None identified"] + [""] * (len(ROAD_HEADERS) - 1)], ROAD_WIDTHS,
              heading="Roads whose ends decide a unit order but are not confirmed",
              note="What each source says of the road's ends. Set the closed end once in the berthing chart's Road "
                   "ends... window; it is kept for every run. The map link shows the location, not the road.")
