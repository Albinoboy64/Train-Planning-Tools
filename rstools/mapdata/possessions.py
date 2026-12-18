"""Section 4 possessions (the Engineering Access Statement, rstools.timetable.section4) on the network view: each
section checked drawn along the rails between its ends, grey; amber while one of its possessions is in force at the
time shown; red while a train of the plan runs through it then (a clash the check found and its remarks do not
lift)."""
from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from typing import Callable, Dict, List, Optional, Sequence, Set, Tuple

WEEK = 7 * 1440                     # minutes
OFF, ON, CLASH = "off", "on", "clash"
Point = Tuple[float, float]


@dataclass
class Band:
    label: str                                  # '110.3 Three Bridges - Gatwick Airport'
    path: List[Point]                           # along the rails, in network units
    windows: List[Tuple[int, int]]              # minutes from Monday 00:00 the possession is in force
    clashes: List[Tuple[int, int, str]] = field(default_factory=list)   # (from, to, train) in those minutes


def _between(net, a: Sequence[str], b: Sequence[str]) -> Optional[List[Point]]:
    """The way along the rails between any TIPLOC of end a and of end b, from a train of the plan that runs between
    them (its placed points and the lines' shapes); None when no train does."""
    from rstools.network.model import shape_of
    for r in net.routes:
        placed = [p.loc for p in r.points if p.loc in net.places]
        ia = next((i for i, t in enumerate(placed) if t in a), None)
        ib = next((i for i, t in enumerate(placed) if t in b), None)
        if ia is None or ib is None or ia == ib:
            continue
        lo, hi = min(ia, ib), max(ia, ib)
        out: List[Point] = []
        for p, q in zip(placed[lo:hi], placed[lo + 1:hi + 1]):
            if p == q:
                continue
            got = shape_of(net.shapes, p, q) or [net.places[p], net.places[q]]
            out += got if not out else got[1:]
        return out or None
    return None


def bands(result, net) -> List[Band]:
    """Each possession the check placed (CheckResult.placed) as a band on the network `net` (rstools.network.model),
    with its windows and the clashes in them; one whose ends are not both on the network is left out."""
    out: List[Band] = []
    by_possession: Dict[int, List] = {}
    for c in getattr(result, "clashes", []):
        by_possession.setdefault(id(c.possession), []).append(c)
    for p, ends in getattr(result, "placed", []):
        if len(ends) < 2:
            continue
        path = _between(net, ends[0], ends[-1])
        if path is None:
            continue
        windows = [(w.start, w.end) for w in p.windows]
        clashes = [(c.minutes[0], c.minutes[1], c.train) for c in by_possession.get(id(p), [])]
        out.append(Band(f"{p.number} {p.section}".strip(), path, windows, clashes))
    return out


def check_plan(xml: str, vpt: str = ""):
    """The Section 4 check of an Attune XML against the rule set in use (Settings > Section 4 rules; the built-in one
    unless
    another is chosen), as Timing Tools runs it (section4.check). Raises section4.Section4Error with a plain message
    when no rule set can be read."""
    from rstools import rules
    from rstools.stationbook import plan_of, read_plan
    from rstools.timetable.section4 import Section4Error, check
    statement = rules.load_set()
    if statement is None:
        raise Section4Error("No Section 4 rule set could be read. Add one in Settings > Section 4 rules.")
    plan = read_plan(xml)
    return check(plan, statement, plan_of(vpt) if vpt else None)


def state_at(band: Band, minute: int) -> str:
    """A band at `minute` from Monday 00:00 (the week round): CLASH, ON or OFF."""
    def within(lo: int, hi: int) -> bool:
        return any(lo + k <= minute < hi + k or (lo == hi and minute == lo + k) for k in (-WEEK, 0, WEEK))
    if not any(within(lo, hi) for lo, hi in band.windows):
        return OFF
    return CLASH if any(within(lo, hi) for lo, hi, _t in band.clashes) else ON


def in_force_on(statement, day) -> list:
    """The rule set's possessions whose periods cover the date `day`."""
    return [p for p in statement.possessions if any(per.start <= day <= per.end for per in p.periods)]


def next_start(statement, day):
    """The first date after `day` a period of the rule set starts on (None when none does)."""
    return min((per.start for p in statement.possessions for per in p.periods if per.start > day), default=None)


FAR_APART = 500.0                   # network units (50 km): two ends further apart than this are not one section

_TRIM = re.compile(r"\s+(?:[LC]/End|London End|Country End|Station|Stn|Area|LC|AHB|Crossovers?|Xovers?|Sidings?|"
                   r"Jn|Junction|Jns|(?:North|South|East|West|Up|Down)(?:\s+(?:Jn|Junction))?)$", re.I)


def end_finder(net) -> Callable[[str], Set[str]]:
    """A Section 4 end's name ('Colchester L/End', 'Gillingham', 'Trent East Jn') to the TIPLOCs it may be: the
    stations', Network Rail's timing points' (BPLAN) and the plan's names, tried as written, in Section 4's other
    spellings, with its 'L/End', 'Jn' and the like taken off one by one, and as the start of a longer name
    ('Ashford' finds 'Ashford International', a station first). More than one is given where the name is not settled
    ('Gillingham (Kent)' and 'Gillingham (Dorset)'): rule_bands keeps the pair of ends nearest each other."""
    from rstools.network import places as place_list
    from rstools.network import stations as station_list
    from rstools.network.model import _norm
    from rstools.timetable.section4 import _alternatives
    index: Dict[str, Set[str]] = {}
    for tip, p in place_list.load().items():
        index.setdefault(_norm(p.name), set()).add(tip)
    station_tips = set()
    for tip, (name, _e, _n) in station_list.load().items():
        index.setdefault(_norm(name), set()).add(tip)
        station_tips.add(tip)
    for tip, name in net.names.items():
        index.setdefault(_norm(name), set()).add(tip)
    by_first: Dict[str, List[Tuple[str, Set[str]]]] = {}
    for key, tips in index.items():
        if key:
            by_first.setdefault(key.split()[0], []).append((key, tips))
    kept: Dict[str, Set[str]] = {}

    def find(name: str) -> Set[str]:
        if name in kept:
            return kept[name]
        tries = []
        parts = [name] + [part.strip() for part in name.split("/") if part.strip()] if "/" in name else [name]
        for alt in (a for part in parts for a in _alternatives(part)):
            while alt:
                tries.append(alt)
                shorter = _TRIM.sub("", alt).strip()
                alt = shorter if shorter != alt else ""
        got: Set[str] = set()
        for alt in tries:
            got = set(index.get(_norm(alt), ()))
            if got:
                break
        if not got:
            for alt in tries:
                want = _norm(alt)
                if want:
                    got = {t for key, tips in by_first.get(want.split()[0], ()) if key.startswith(want + " ")
                           for t in tips}
                    got = (got & station_tips) or got    # ('Gillingham (Kent)', not 'Gillingham Down Sidings')
                if got:
                    break
        kept[name] = got
        return got
    return find


def nearest_ends(find, place, a_name: str, b_name: str) -> Optional[Tuple[Point, Point]]:
    """The places of two ends named (end_finder's `find`, placed with `place`): of the places each name may be, the
    two nearest each other, if within FAR_APART; None when they are not found or too far apart."""
    a_spots = [q for q in (place(t) for t in sorted(find(a_name))) if q is not None]
    b_spots = [q for q in (place(t) for t in sorted(find(b_name))) if q is not None]
    pairs = [(math.dist(a, b), a, b) for a in a_spots for b in b_spots if a != b]
    if not pairs:
        return None
    far, a, b = min(pairs)
    return (a, b) if far <= FAR_APART else None


def rule_bands(possessions: Sequence, net, place, way, find=None) -> Tuple[List[Band], int]:
    """The possessions of a rule set alone, with no plan checked (Live, or no Attune XML chosen): each section along
    the rails between its two ends, found by name (end_finder; of the places a name may be, the two ends nearest
    each other) and placed with `place` (TIPLOC -> point) and `way` (point, point -> points along the rails); a
    section's possessions share one band with all their windows. Returns (the bands, how many sections could not be
    placed). A section of one place ('Liverpool Street Station') is left out: there is no stretch of line to draw."""
    find = find or end_finder(net)
    ways: Dict[Tuple[Point, Point], Optional[List[Point]]] = {}
    by_section: Dict[Tuple[str, str], Band] = {}
    lost = set()

    def ends_of(a_name: str, b_name: str) -> Optional[Tuple[Point, Point]]:
        return nearest_ends(find, place, a_name, b_name)
    for p in possessions:
        if len(p.ends) < 2:
            continue
        key = (p.number, p.section)
        windows = [(w.start, w.end) for w in p.windows]
        band = by_section.get(key)
        if band is not None:
            band.windows += [w for w in windows if w not in band.windows]
            continue
        if key in lost:
            continue
        got_ends = ends_of(p.ends[0], p.ends[-1])
        if got_ends is None:
            lost.add(key)
            continue
        if got_ends not in ways:
            got = way(*got_ends)
            ways[got_ends] = got if got and len(got) > 1 else None
        path = ways[got_ends]
        if path is None:
            lost.add(key)
            continue
        by_section[key] = Band(f"{p.number} {p.section}".strip(), path, windows)
    return list(by_section.values()), len(lost)
