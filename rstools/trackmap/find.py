"""Find on the track map (no window code): what a typed train or place is, and so where the map goes.

A headcode ('2C08', or a train's whole line from the list) is looked for among the trains drawn at the time shown,
then among the day's trains (to follow one that is elsewhere or not running now); anything else among the names
written on the page, then the places the map knows. The first exact match wins, then the first that starts with
the words typed, then the first that holds them.

On the network (find_on_network) a train not running at the time shown is found at the time it runs, a unit diagram
is found by its name or number, and other places that match the words typed are named too."""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Collection, List, Optional, Sequence, Tuple

HEADCODE = re.compile(r"^\s*(\d[A-Z]\d{2})\b", re.I)


@dataclass
class Found:
    kind: str = ""                          # 'train', 'route', 'name', 'place' or '' (nothing)
    index: int = -1                         # 'train': the train drawn
    train: str = ""                         # 'route': the train to follow (the XML's id)
    where: Tuple[float, float] = (0.0, 0.0)     # 'name': the name's place on the page
    place: str = ""                         # 'place': the place to show
    text: str = ""                          # what the window says


def _best(query: str, items: Sequence[str]) -> Optional[int]:
    q = " ".join(query.casefold().split())
    if not q:
        return None
    folded = [" ".join(t.casefold().split()) for t in items]
    for test in (lambda t: t == q, lambda t: t.startswith(q), lambda t: q in t):
        hit = next((i for i, t in enumerate(folded) if test(t)), None)
        if hit is not None:
            return hit
    return None


def suggestions(scene, routes: Sequence, names: Sequence[str], places: Sequence[str],
                day: Optional[int] = None) -> List[str]:
    """What the Find box offers as it is typed in: the trains drawn now, the day's trains, then the places."""
    drawn = [s.leaves_as or s.arrived_as for tr in (scene.trains if scene is not None else []) for s in tr.stands]
    out = [t[:4] for t in drawn if t]
    out += [r.label() for r in routes if day is None or r.runs(day)]
    out += list(names) + list(places)
    return list(dict.fromkeys(x for x in out if x))


def find(query: str, scene, routes: Sequence, names: Sequence[Tuple[Tuple[float, float], str]],
         places: Sequence[str], day: Optional[int] = None) -> Found:
    """Where `query` is: a train drawn now, a train of the day, a name on this page or a place (see the module's
    note). `names`: ((x, y), text) of the names written on the page; `places`: the places the map can show."""
    query = query.strip()
    if not query:
        return Found()
    m = HEADCODE.match(query)
    if m:
        code = m.group(1).upper()
        if scene is not None:
            for i, tr in enumerate(scene.trains):
                if any(code in (s.leaves_as[:4], s.arrived_as[:4]) for s in tr.stands):
                    return Found("train", index=i, text=f"{code} is here.")
        day_routes = [r for r in routes if r.headcode.upper() == code and (day is None or r.runs(day))]
        if day_routes:
            return Found("route", train=day_routes[0].train, text=f"Following {code} through its journey.")
        if query.upper() == code:
            return Found(text=f"No train {code} runs on this day.")
    hit = _best(query, [t for _w, t in names])
    if hit is not None:
        return Found("name", where=names[hit][0], text=f"{names[hit][1]} is on this page.")
    j = _best(query, places)
    if j is not None:
        return Found("place", place=places[j], text=f"Showing {places[j]}.")
    return Found(text=f"No train or location called {query} was found.")


# ------------------------------------------------------------------------------------------------ on the network
UNIT_PREFIX = "Diagram "                    # how a unit diagram is offered in the Find box on the network
MOST_NAMED = 3                              # other places named when several match the words typed


@dataclass
class NetFound:
    kind: str = ""                          # 'train', 'unit', 'place' or '' (nothing)
    index: int = -1                         # 'train': the route (Network.routes)
    when: Optional[int] = None              # 'train': the time to move to (None: it is running now, or Live is on)
    place: str = ""                         # 'place': its TIPLOC
    unit: str = ""                          # 'unit': the unit diagram
    text: str = ""                          # what the window says ('unit': the window says its day)


def _listed(names: Sequence[str]) -> str:
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]


def _units(net) -> List[str]:
    return list(dict.fromkeys(u for r in net.routes for u in (r.units or ()) if u))


def network_suggestions(net) -> List[str]:
    """What the Find box offers on the network as it is typed in: the places, the unit diagrams, then the day's
    trains (last: most of their lines name a large station, and would bury it)."""
    places = sorted(net.places, key=lambda tip: (-net.stops[tip], net.names.get(tip, tip)))
    out = [net.names.get(tip, tip) for tip in places]
    out += [UNIT_PREFIX + u for u in sorted(_units(net))]
    out += [r.label() for r in net.routes]
    return list(dict.fromkeys(x for x in out if x))


def _units_in(net, query: str) -> List[str]:
    """The unit diagram typed ('BI104', 'Diagram BI104'), or every one with that number ('104')."""
    q = "".join(query.casefold().split())
    q = q[len(UNIT_PREFIX) - 1:] if q.startswith(UNIT_PREFIX.casefold().strip()) else q
    units = _units(net)
    hit = next((u for u in units if "".join(u.casefold().split()) == q), "")
    if hit or not (q.isascii() and q.isdecimal()):
        return [hit] if hit else []
    return sorted(u for u in units if (m := re.search(r"[0-9]+$", u)) and int(m.group()) == int(q))


def not_drawn(net, index: int, hidden: Collection[int] = ()) -> str:
    """Why a train of the network is not seen on it ('' when it is): none of its places is on the map, or its
    operator is unticked (`hidden`: those trains' indexes)."""
    code = net.routes[index].headcode
    if not net.timelines[index][0]:
        return f"{code} cannot be drawn: none of its locations are on the map."
    if index in hidden:
        return f"{code} is hidden: tick its operator under the map to see it."
    return ""


def _train(net, index: int, t: float, hidden: Collection[int], live: bool) -> NetFound:
    from .engine import clock_day
    r = net.routes[index]
    unseen = not_drawn(net, index, hidden)
    times = net.timelines[index][0]
    if not times:
        return NetFound(text=unseen)
    if times[0] <= t <= times[-1]:
        return NetFound("train", index, text=unseen or f"{r.headcode} is running now.")
    runs = f"{r.headcode} runs from {clock_day(max(r.start, 0))} to {clock_day(r.end)}"
    if live:
        return NetFound("train", index, text=f"{runs}, so it is not on the map now.")
    when = max(0, int(-(-times[0] // 1)))
    return NetFound("train", index, when, text=f"{runs}. The map has moved to {clock_day(when)}."
                    + (f" {unseen}" if unseen else ""))


def _other_places(net, query: str, tip: str) -> str:
    """The other places whose names hold the words typed, when they are not the whole of the name found."""
    q = " ".join(query.casefold().split())
    name = net.names.get(tip, tip)
    if name.casefold() == q:
        return ""
    order = sorted(net.places, key=lambda x: (-net.stops[x], not net.stations.get(x), net.names.get(x, x)))
    more = [n for n in dict.fromkeys(net.names.get(x, x) for x in order) if n != name and q in n.casefold()]
    if not more:
        return ""
    from rstools.naming import agree, plural
    return (f" {plural(len(more), 'other location')} {agree(len(more), 'matches', 'match')}"
            f"{', among them ' if len(more) > MOST_NAMED else ': '}{_listed(more[:MOST_NAMED])}.")


def find_on_network(net, query: str, t: float, hidden: Collection[int] = (), live: bool = False) -> NetFound:
    """Where `query` is on the network at time t: a train of the day (one line of the list, else its headcode: the
    one running, else the next to run, else the last), a unit diagram, or a place. `hidden`: the trains of operators
    unticked in the key. With `live` on the time is now, so it is not moved."""
    from rstools.network import model
    q = " ".join(query.split())
    if not q:
        return NetFound()
    exact = next((i for i, r in enumerate(net.routes) if r.label().casefold() == q.casefold()), None)
    if exact is not None:
        return _train(net, exact, t, hidden, live)
    units = _units_in(net, q)
    if len(units) == 1:
        return NetFound("unit", unit=units[0])
    if units:
        return NetFound(text=f"{len(units)} diagrams are numbered {q}: {_listed(units)}. Type one in full.")
    kind, what = model.find(net, q, t, None)
    if kind == "train" and isinstance(what, model.Spot):
        return _train(net, what.index, t, hidden, live)
    if kind == "route" and isinstance(what, int):
        same = [i for i, r in enumerate(net.routes) if r.headcode.upper() == net.routes[what].headcode.upper()]
        later = [i for i in same if net.routes[i].start > t]
        pick = min(later, key=lambda i: net.routes[i].start) if later else max(same, key=lambda i: net.routes[i].end)
        return _train(net, pick, t, hidden, live)
    if kind == "place" and isinstance(what, str):
        said = model.guess_text(net, what) or f"{net.names.get(what, what)}."
        return NetFound("place", place=what, text=said + _other_places(net, q, what))
    if HEADCODE.match(q):
        return NetFound(text=str(what))
    return NetFound(text=f"No train, location or diagram called {q} is on the network.")
