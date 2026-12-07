"""Find on the track map (no window code): what a typed train or place is, and so where the map goes.

A headcode ('2C08', or a train's whole line from the list) is looked for among the trains drawn at the time shown,
then among the day's trains (to follow one that is elsewhere or not running now); anything else among the names
written on the page, then the places the map knows. The first exact match wins, then the first that starts with
the words typed, then the first that holds them."""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import List, Optional, Sequence, Tuple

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
    return Found(text=f"No train or place called {query} was found.")
