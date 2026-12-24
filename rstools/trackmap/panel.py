"""The side panel beside the track map as rows of text (no window code): the trains at the place at the time shown,
those not drawn on the page, warnings, a comparison's rows and the picked train's units in full. Each row is
(text, tag): tags 'trainN' (a train drawn: click picks it), 'followT' (follow train T), 'handN' (pick a track for
the Nth place not drawn), 'gotoN' (show page N of the choices), 'head', 'warn', 'note' or ''. Both windows show the
same rows."""
from __future__ import annotations

from typing import Callable, Dict, List, Optional, Sequence, Tuple

from rstools.naming import plural

Row = Tuple[str, str]


def trains_of(group, cars: Dict[str, int]):
    """Units not on the page as trains, for listing (no position)."""
    from .scene import TrainDraw, _trains
    return [TrainDraw(("", ""), t, (0.0, 0.0), (0.0, 0.0), 0.0, sum(cars.get(s.fleet) or 4 for s in t))
            for t in _trains(group)]


def heading(view, t: int) -> str:
    from .engine import clock_day
    return "Berthed overnight" if view.night else f"At {view.place} at {clock_day(t)}"


def trains_at(sc, i: int) -> List[str]:
    """The trains a picked train's units leave as and came in as (to follow one)."""
    if sc is None or not 0 <= i < len(sc.trains):
        return []
    return list(dict.fromkeys(t for s in sc.trains[i].stands for t in (s.leaves_as, s.arrived_as) if t))[:2]


def index_of(sc, train: str) -> Optional[int]:
    """The train drawn (its place in the picture) that comes in as or leaves as `train` (the XML's id)."""
    if sc is None or not train:
        return None
    return next((i for i, tr in enumerate(sc.trains) for s in tr.stands if train in (s.leaves_as, s.arrived_as)),
                None)


def where_of(view, tr) -> str:
    """Where a train drawn stands, as the panel writes it: the map's name for its road ('Brighton Plat 7'), with
    the part of the platform it is on ('(7F)'), else the place's name and its platform as the XML gives it."""
    from .pdfmap import map_text
    from .scene import _base_plat
    road = view.roads.get(tr.key) or view.roads.get((tr.key[0], _base_plat(tr.key[1])))
    where = map_text(road.name) if road else (view.locations.get(tr.key[0], tr.key[0]) + " " + tr.key[1]).strip()
    if road is not None and road.key != tr.key:
        where += f" ({tr.key[1]})"
    return where


def route_for(routes: Sequence, train: str, loc: str, t: int, day: Optional[int] = None):
    """The route of the day that `train` (a headcode or the XML's id) runs, calling at `loc` nearest to t; None
    when no route of that train is known."""
    if not train:
        return None
    found = [r for r in routes if (r.train == train or r.headcode == train[:4]) and (day is None or r.runs(day))]
    if not found:
        return None

    def off(r) -> int:
        return min((abs(p.time - t) for p in r.points if p.loc == loc), default=10 ** 9)
    return min(found, key=off)


def card(view, tr, routes: Sequence = (), day: Optional[int] = None, clock: Callable[[int], str] = str
         ) -> List[Row]:
    """What the card beside the pointer says about a train drawn: (text, kind) rows, kind 'title', 'warn' or ''.
    Its headcode and where it goes next, where it stands and from when to when, its next stop, what it came in as,
    its units and length, and a warning when it is longer than its platform or siding."""
    from .scene import train_text
    first = tr.stands[0]
    loc = tr.key[0]
    out: List[Row] = []
    night = view.night or any(s.next_train or s.next_unit for s in tr.stands)
    leaves = list(dict.fromkeys(s.leaves_as for s in tr.stands if s.leaves_as))
    end = max(s.end for s in tr.stands)
    went = route_for(routes, leaves[0], loc, end, day) if leaves and not night else None
    if night:
        nxt = list(dict.fromkeys(s.next_train for s in tr.stands if s.next_train))
        when = next((s for s in tr.stands if s.next_time >= 0), None)
        title = (f"{nxt[0][:4]} next" + (f" at {clock(when.next_time)}" if when else "")
                 + (f" {when.next_day}" if when and when.next_day else "")) if nxt else "Berthed overnight"
    elif leaves:
        title = leaves[0][:4] + (f" to {went.points[-1].name}" if went and went.points else "")
        if len(leaves) > 1:
            title += " (" + ", ".join(x[:4] for x in leaves[1:]) + " too)"
    else:
        title = "Stays here to the end of the day"
    out.append((title, "title"))
    where, station = where_of(view, tr), view.locations.get(loc, "")
    out.append((f"At {station}, {where}" if station and station.casefold() not in where.casefold() else f"At {where}",
                ""))
    if not night:
        came = clock(first.start) if first.arrived_as or first.start > 0 else "the start of the day"
        out.append((f"Here from {came} to {clock(end) if leaves else 'the end of the day'}", ""))
        if went is not None:
            at = min((i for i, p in enumerate(went.points) if p.loc == loc),
                     key=lambda i: abs(went.points[i].time - end), default=None)
            nxt_stop = next((p for p in went.points[at + 1:] if p.stops), None) if at is not None else None
            if nxt_stop is not None:
                out.append((f"Next stop {nxt_stop.name} at {clock(nxt_stop.first)}", ""))
    if first.arrived_as:
        came_from = route_for(routes, first.arrived_as, loc, first.start, day)
        out.append((f"Came in as {first.arrived_as[:4]}"
                    + (f" from {came_from.points[0].name}" if came_from and came_from.points else ""), ""))
    units = train_text(tr, {"headcodes": False, "diagrams": True, "types": True, "length": False}, clock, night)
    out += [(line, "") for line in units if line]
    out.append((plural(tr.cars, "car"), ""))
    if tr.over:
        out.append(("Longer than the platform or siding", "warn"))
    return out


def rows(view, sc, t: int, show: Dict[str, bool], picked: Optional[int], following: bool, route_only: bool,
         elsewhere: Callable[[Tuple[str, str]], Optional[int]], choice_names: Sequence[str],
         compare_rows: Sequence[Row] = ()) -> Tuple[List[Row], List[Tuple[str, str, str]]]:
    """(rows, hand keys): the panel's rows, and (location, platform, name) of each place not drawn on the page whose
    track can be picked by hand ('handN' rows)."""
    from .engine import clock, describe
    from .pdfmap import map_text
    from .scene import _base_plat, road_order, train_text
    hand: List[Tuple[str, str, str]] = []
    names = view.locations
    flags = dict(show, headcodes=True, diagrams=True, types=True, times=True)
    out: List[Row] = []
    for i, tr in sorted(enumerate(sc.trains), key=lambda it: road_order(it[1].key)):
        road = view.roads.get(tr.key) or view.roads.get((tr.key[0], _base_plat(tr.key[1])))
        where = map_text(road.name) if road else (names.get(tr.key[0], tr.key[0]) + " " + tr.key[1])
        if road is not None and road.key != tr.key:
            where += f" ({tr.key[1]})"               # the front or rear part of the platform (7F)
        room = ""
        if road is not None and road.capacity and not (road.cars and "car" in where.lower()):
            room = f" ({road.metres:.0f} m)" if road.metres else f" ({road.cars} cars)"
        out.append((f"{where}{room}: " + "  ".join(train_text(tr, flags, clock, view.night)) + "\n", f"train{i}"))
    for name, _where, n in sc.counts:
        out.append((f"{name}: {plural(n, 'unit')}\n", ""))
    if sc.unplaced:
        out.append(("\nNot drawn on this page\n", "head"))
        for (loc, plat), group in sorted(sc.unplaced.items(), key=lambda it: road_order(it[0])):
            where = names.get(loc, loc) + (f" {plat}" if plat else "")
            j = elsewhere((loc, plat))
            for tr in trains_of(group, view.cars):
                out.append((f"{where}: " + "  ".join(train_text(tr, flags, clock, view.night)), ""))
                if j is not None:
                    out.append(("  on " + choice_names[j], f"goto{j}"))
                else:
                    out.append(("  (not found on the kept maps)", "note"))
                hand.append((loc, plat, where))
                out.append(("  pick its track here", f"hand{len(hand) - 1}"))
                out.append(("\n", ""))
    if sc.warnings:
        out.append(("\n", ""))
        out += [(w + "\n", "warn") for w in sc.warnings]
    if not out and not route_only:
        out = [("No unit is berthed here." if view.night else "No unit is at this location now.", "")]
    out = list(compare_rows) + out
    if picked is not None:
        out.append(("\nPicked\n", "head"))
        for s in sc.trains[picked].stands:
            extra = f"; then works {s.next_unit} as {s.next_train}" if s.next_train else ""
            out.append((describe(s, names) + extra + "\n", ""))
        if not following and not view.night:
            for train in trains_at(sc, picked):
                out.append((f"Follow {train[:4]} through its journey\n", f"follow{train}"))
    return out, hand
