"""Units matched overnight by where they stable, for diagrams with no next-day number (most of TLGN's have none).

A train that ends one day on a siding road or platform is matched to the train that leaves the same road the next
day, a whole train at a time: the same location, the same road where the print shows one ('S2', '10'; its place on
the road, '10F' front or '10R' rear, must agree too) and the same units (fleets). A match is made only where it is
the one train of its kind on both sides. In a train of two or more units, the units are taken to have stood against
the buffers: the unit at the front on arrival leaves at the rear, as most sidings are dead ends. On the SNGX plan of
December 2026, with the XML's next-day numbers set aside, 437 of the 511 links made this way that the XML also gives
agreed with it; most of the rest are units the XML moves to another siding overnight, a move the print does not show.
"""
from __future__ import annotations

import re
from collections import defaultdict
from dataclasses import dataclass
from typing import Dict, List, Sequence, Tuple

from .units_model import DayDiagram

_PLACE = re.compile(r"^(\d+[A-Z]?)([FR])$")         # '10F': the front of platform 10, '2R' the rear of it


def road_of(text: str) -> Tuple[str, str]:
    """(road, place on it): '10F' -> ('10', 'F'), 'S2' -> ('S2', '')."""
    m = _PLACE.match(text.strip().upper())
    return (m.group(1), m.group(2)) if m else (text.strip().upper(), "")


def same_road(a: str, b: str) -> bool:
    """Both roads shown and the same one. The print cuts some lettered roads short ('RE' for 'REC', 'SD' for
    'SDG'), so two letters or more may start the other; a numbered road never ('S1' is not 'S12', '1' not '1A'). A
    place on the road counts only when both show one."""
    (ra, pa), (rb, pb) = road_of(a), road_of(b)
    short, long_ = sorted((ra, rb), key=len)
    cut = len(short) >= 2 and short.isalpha() and long_.startswith(short) and long_[len(short):].isalpha()
    if not (ra and rb) or not (ra == rb or cut):
        return False
    return not (pa and pb) or pa == pb


@dataclass
class Train:
    """The units that arrive (or leave) together, front first."""
    units: List[DayDiagram]
    road: str

    @property
    def fleets(self) -> Tuple[str, ...]:
        return tuple(sorted(u.fleet for u in self.units))


def trains(diagrams: Sequence[DayDiagram], arriving: bool) -> Dict[str, List[Train]]:
    """{location: [Train]}: the diagrams ending (arriving) or starting there, grouped into the trains they run in."""
    groups: Dict[Tuple[str, int, Tuple[str, ...]], List[DayDiagram]] = defaultdict(list)
    for x in diagrams:
        key = (x.end_loc, x.end_min, x.came_as) if arriving else (x.start_loc, x.start_min, x.left_as)
        groups[key].append(x)
    out: Dict[str, List[Train]] = defaultdict(list)
    for (loc, _at, order), units in sorted(groups.items(), key=lambda kv: (kv[0][0], kv[0][1], kv[0][2])):
        units.sort(key=lambda u: (order.index(u.number) if u.number in order else len(order), u.key))
        road = next((u.end_road if arriving else u.start_road for u in units
                     if (u.end_road if arriving else u.start_road)), "")
        out[loc].append(Train(units, road))
    return out


def _fits(a: Train, b: Train) -> bool:
    """Could train b be train a again? The same units, and the same road where both show one (a road shown on one
    side only is no reason against)."""
    if a.fleets != b.fleets:
        return False
    return same_road(a.road, b.road) if (a.road and b.road) else True


def _pairs(a: Train, b: Train) -> List[Tuple[DayDiagram, DayDiagram]]:
    """Each unit of a with its diagram in b: turned round (it stood against the buffers), the unit at the front on
    arrival leaving at the rear; units of another fleet are paired with their own fleet."""
    pool = list(reversed(b.units))
    out = []
    for u in a.units:
        mate = next(v for v in pool if v.fleet == u.fleet)
        pool.remove(mate)
        out.append((u, mate))
    return out


def match(ends: Sequence[DayDiagram], starts: Sequence[DayDiagram],
          roads_only: bool = False) -> List[Tuple[DayDiagram, DayDiagram, str]]:
    """(diagram, next day's diagram, 'berth' where both show the same road, else 'only'), for the trains that
    can only be one another: the one train of its kind ending there and the one of its kind leaving. roads_only:
    the 'berth' ones alone ('only' needs every train that ended there)."""
    arrive, leave = trains(ends, True), trains(starts, False)
    out: List[Tuple[DayDiagram, DayDiagram, str]] = []
    for loc in sorted(arrive):
        left_in = list(arrive[loc])
        free = list(leave.get(loc, ()))
        changed = True
        while changed:                  # a match can settle another (two trains on one road, one known elsewhere)
            changed = False
            for a in list(left_in):
                could = [b for b in free if _fits(a, b)]
                if len(could) != 1 or sum(1 for a2 in left_in if _fits(a2, could[0])) != 1:
                    continue
                b = could[0]
                kind = "berth" if (a.road and b.road) else "only"
                if roads_only and kind == "only":
                    continue
                out += [(x, y, kind) for x, y in _pairs(a, b)]
                left_in.remove(a)
                free.remove(b)
                changed = True
    return out
