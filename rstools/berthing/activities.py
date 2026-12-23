"""Activities a unit's diagram could or should have where it stands, and which are missing: STABLD where a diagram
ends, ATTACH (or ATTTT) and DETACH (or DETTT) where its formation grows or shrinks, CET overnight on a road where
CET is done within reach of where the unit stands, and CET or WASH where another version of the same stand has it.

The rules are the owner's (14 Dec 2026):
- STABLD: every diagram that ends, wherever it ends (depots too).
- Attach and detach: wherever the diagrams' formations change, within a day or overnight at the berth.
- CET overnight: a unit berthed on a road where the plan does CET, no further from the end it leaves by than the
  furthest unit that has one there (CET reach is learned from the XML: the CET point serves only part of a long
  road), with no CET of its own.
- CET and WASH across versions: the same stand in another version (the same diagram on other days or in another
  part of a date split, or the same train in another diagram) has it, and this one stands at the same place, on
  the same road, for at least as long.

17 Dec 2026 (the owner): only certain roads can do CET and only certain places can wash, so where the rules read
(rstools.berthing.rules.Facilities: the chart's notes, the TPRs, the rule book) name a place's CET roads, CET is
looked for on those roads only, with the reach the chart gives ('Max 12 CET'), and WASH only at places with a
carriage washer. Where a source gives the time a shunt into the sidings takes with a wash (the rule book's Shunt
Moves), each such shunt is checked against it: one with the time and no WASH (Wash), one with WASH and not the
time (Wash without the time), and one without the time where the time around it (the unit's own wait before it
and after it, and the other trains through the same sidings) leaves room for the wash (Wash could fit).
"""
from __future__ import annotations

import re
from collections import defaultdict
from dataclasses import dataclass
from typing import Any, Callable, Dict, FrozenSet, Iterable, List, Optional, Sequence, Set, Tuple

from rstools.days import DAY_NAMES, only_code

from .xmlread import Move, TrainVersion, UnitDiagram
from rstools.clock import clock as _hhmm

Key = Tuple[int, str]                                       # (weekday, diagram)
STABLED, CET, WASH, ATTACH, DETACH = "stabled", "cet", "wash", "attach", "detach"
WASH_SHORT, WASH_FIT = "wash_short", "wash_fit"
KINDS = (STABLED, CET, WASH, ATTACH, DETACH, WASH_SHORT, WASH_FIT)
KIND_NAMES = {STABLED: "Stabled", CET: "CET", WASH: "Wash", ATTACH: "Attach", DETACH: "Detach",
              WASH_SHORT: "Wash without the time", WASH_FIT: "Wash could fit"}
# what a kind's colour means in a chart's colour key (the two wash timings are not missing activities)
KEY_NAMES = {**{k: f"Missing activity: {n}" for k, n in KIND_NAMES.items()},
             WASH_SHORT: "Wash planned without the time it needs", WASH_FIT: "Time to add a wash"}
CODES = {STABLED: {"STABLD"}, CET: {"CET"}, WASH: {"WASH"}, ATTACH: {"ATTACH", "ATTTT"},
         DETACH: {"DETACH", "DETTT"}}
# the chart's fills for each kind, from the preset colours (the planner can choose others)
COLOURS = {STABLED: "FF99CC", CET: "9BC2E6", WASH: "92D050", ATTACH: "FFFF00", DETACH: "FFC000",
           WASH_SHORT: "FF00FF", WASH_FIT: "BFBFBF"}


@dataclass(frozen=True)
class Missing:
    """An activity a diagram is missing: which, the diagram (its days as words: 'Monday' or 'SX'), where, the trains
    it stands between and why it could or should have it."""
    kind: str
    key: str
    days: str
    loc: str
    road: str
    train_in: str
    train_out: str
    why: str
    at: Tuple[Key, ...] = ()        # the (weekday, diagram)s it is in, for the chart's highlight
    ends: bool = True               # at the end of the diagram (its arrival on the chart), else at its start
    midday: bool = False            # between two of the diagram's trains, so not where it berths


def _acts(d: UnitDiagram, after: int) -> Set[str]:
    return {a for n, _loc, ids in d.stops if n == after for a in ids}


def _acts_on(d: UnitDiagram, m: Move, arriving: bool, fallback: bool = True) -> Set[str]:
    """The activities in diagram d where it has train m: just after m arrives (arriving), else just before it
    leaves. (18 Dec 2026) a unit coupled to the one that berths can go on with its day there: its DETACH is where
    the train comes in, not at the end of its diagram (Brighton: 'no DETACH' where the other unit had one). The
    end (or start) of d when it does not have m there, with `fallback`; else none."""
    for i, mv in enumerate(d.moves):
        if mv.train == m.train and (mv.dest == m.dest and mv.arr == m.arr if arriving
                                    else mv.origin == m.origin and mv.dep == m.dep):
            return _acts(d, i + 1 if arriving else i)
    return _acts(d, len(d.moves) if arriving else 0) if fallback else set()


def _maint(d: UnitDiagram) -> bool:
    """(18 Dec 2026, the owner: no false errors) a MAINT diagram is a maintenance move, not a unit: it is not
    stabled, cleaned or washed, so its activities are not checked."""
    return d.fleet.upper() == "MAINT"


def _units(m: Move) -> int:
    return max(len(m.coupled), 1)


def _has(acts: Set[str], kind: str) -> bool:
    return bool(acts & CODES[kind])


def _day_words(days: Iterable[int]) -> str:
    days = sorted(set(days))
    return DAY_NAMES[days[0]] if len(days) == 1 else only_code(set(days))


Road = Callable[[UnitDiagram, Move, str, bool], str]


def check(best: Dict[Key, UnitDiagram], links: Sequence, road: Road, found=None,
          cars_of: Callable[[str], Optional[int]] = lambda f: None) -> List[Missing]:
    """Every activity missing from the diagrams that run (`best`, (weekday, diagram) -> diagram) and the units'
    nights (`links`: rstools.berthing.nextday.Link, each with its road and its place on it when it leaves).
    `road(d, move, loc, arriving)`: the platform or road a move uses there. `found`: where CET and washing can be
    done (rstools.berthing.rules.Facilities; None: anywhere, as the plan does it); `cars_of(fleet)`: a unit's
    cars. The checks across versions are across_versions()."""
    out: List[Missing] = []
    by_key: Dict[Tuple, List[Key]] = defaultdict(list)          # one line for the days that share a problem

    def add(kind: str, day: int, d: UnitDiagram, loc: str, rd: str, tin: str, tout: str, why: str,
            ends: bool = True, midday: bool = False) -> None:
        by_key[(kind, d.key, loc, rd, tin, tout, why, ends, midday)].append((day, d.key))
    for (day, _key), d in sorted(best.items(), key=lambda kv: kv[0]):
        if not d.moves or _maint(d):
            continue
        last = d.moves[-1]
        if not _has(_acts(d, len(d.moves)), STABLED):
            add(STABLED, day, d, last.dest, road(d, last, last.dest, True), last.train, "",
                "It ends here with no STABLD.")
        for i in range(1, len(d.moves)):
            before, after = d.moves[i - 1], d.moves[i]
            acts = _acts(d, i)
            loc = after.origin
            if _units(after) != _units(before):     # (18 Dec 2026) the other units may have it in their diagrams
                for k, m, arriving in [(k, before, True) for k in before.coupled] + \
                        [(k, after, False) for k in after.coupled]:
                    other = best.get((day, k))
                    if other is not None and other is not d:
                        acts = acts | _acts_on(other, m, arriving, False)
            if _units(after) > _units(before) and not _has(acts, ATTACH):
                add(ATTACH, day, d, loc, road(d, after, loc, False), before.train, after.train,
                    f"It comes in as {_units(before)} and leaves as {_units(after)} units, with no ATTACH.",
                    False, True)
            elif _units(after) < _units(before) and not _has(acts, DETACH):
                add(DETACH, day, d, loc, road(d, before, loc, True), before.train, after.train,
                    f"It comes in as {_units(before)} and leaves as {_units(after)} units, with no DETACH.",
                    midday=True)
    # overnight at the berth: the arriving diagram's end and the next one's start
    reach: Dict[Tuple[str, str], int] = {}
    nights = []
    # (18 Dec 2026) where each unit goes next and came from, to find an attach or detach in the diagrams of the
    # units that join or leave the formation (Horsham: the units left behind have DETACH in their next diagrams)
    goes_on = {(lk.day, lk.key): best.get((lk.next_day, lk.next_key)) for lk in links if lk.next_key}
    came_on = {(lk.next_day, lk.next_key): best.get((lk.day, lk.key)) for lk in links if lk.next_key}
    for lk in links:
        a, n = best.get((lk.day, lk.key)), best.get((lk.next_day, lk.next_key)) if lk.next_key else None
        if a is None or not a.moves or n is None or not n.moves:
            continue
        acts = _acts(a, len(a.moves)) | _acts(n, 0)
        # an attach or detach at the berth may be in any of the formation's diagrams
        shared = set(acts)
        for k in n.moves[0].coupled:
            other = best.get((lk.next_day, k))
            shared |= _acts_on(other, n.moves[0], False) if other is not None else set()
        for k in a.moves[-1].coupled:
            other = best.get((lk.day, k))
            shared |= _acts_on(other, a.moves[-1], True) if other is not None else set()
            later = goes_on.get((lk.day, k)) if k != lk.key else None
            shared |= _acts(later, 0) if later is not None else set()
        for k in n.moves[0].coupled:
            earlier = came_on.get((lk.next_day, k)) if k != lk.next_key else None
            shared |= _acts(earlier, len(earlier.moves)) if earlier is not None else set()
        nights.append((lk, a, n, acts, shared))
        if _has(acts, CET) and lk.road and lk.position and _can_cet(found, lk.loc, lk.road) is not False:
            reach[(lk.loc, lk.road)] = max(reach.get((lk.loc, lk.road), 0), lk.position)
    for lk, a, n, acts, shared in nights:
        came, goes = _units(a.moves[-1]), _units(n.moves[0])
        if goes > came and not _has(shared, ATTACH):
            add(ATTACH, lk.day, a, lk.loc, lk.road, lk.train_in, lk.train_out,
                f"It berths as {came} and leaves as {goes} units, with no ATTACH.")
        elif goes < came and not _has(shared, DETACH):
            add(DETACH, lk.day, a, lk.loc, lk.road, lk.train_in, lk.train_out,
                f"It berths as {came} and leaves as {goes} units, with no DETACH.")
        most = reach.get((lk.loc, lk.road), 0)
        stated = found.cet_reach.get((lk.loc, lk.road)) if found is not None else None
        cars = cars_of(a.fleet) or 0
        if stated and cars and lk.position:             # (the chart's 'Max 12 CET': the cars it reaches)
            most = max(stated // cars, 1)
        timed = found.cet_times.get(lk.loc) if found is not None else None
        if timed and lk.loc != a.moves[-1].origin and a.moves[-1].origin in found.places.get(lk.loc, ()):
            need = _needed(timed, _units(a.moves[-1]) * cars)
            if need is not None and a.moves[-1].arr - a.moves[-1].dep < need:
                most = 0                                # (no time for CET on the way in)
        if _can_cet(found, lk.loc, lk.road) is False:
            most = 0
        if most and lk.position and lk.position <= most and not _has(acts, CET):
            add(CET, lk.day, a, lk.loc, lk.road, lk.train_in, lk.train_out,
                f"CET is done on this road up to {_place(most)} from the end units leave by; this unit stands "
                f"{_place(lk.position)}, with no CET.")
    out += [Missing(kind, key, _day_words(k[0] for k in keys), loc, rd, tin, tout, why, tuple(keys), ends,
                    midday)
            for (kind, key, loc, rd, tin, tout, why, ends, midday), keys in by_key.items()]
    return tidy(out)


def _needed(times, cars: int, route: str = "") -> Optional[int]:
    from .rules import needed
    return needed(times, cars, route)


def _can_cet(found, loc: str, rd: str) -> Optional[bool]:
    return None if found is None else found.can_cet(loc, rd)


def _can_wash(found, loc: str) -> Optional[bool]:
    return None if found is None else found.can_wash(loc)


def tidy(found: Iterable[Missing]) -> List[Missing]:
    """Each problem once, by location, kind and diagram."""
    seen: Set[Tuple] = set()
    kept = []
    for m in sorted(found, key=lambda m: (m.loc, KINDS.index(m.kind), m.key, m.days, m.train_in)):
        sig = (m.kind, m.key, m.days, m.loc, m.train_in, m.train_out)
        if sig not in seen:
            seen.add(sig)
            kept.append(m)
    return kept


def _place(n: int) -> str:
    return "the first unit" if n == 1 else f"the {n}{'nd' if n == 2 else 'rd' if n == 3 else 'th'} unit"


@dataclass
class _Stand:
    d: UnitDiagram
    loc: str
    road: str
    train_in: str
    train_out: str
    length: Optional[int]           # seconds it stands (None: overnight, as long as any)
    acts: Set[str]
    ends: bool


def _stands(d: UnitDiagram, road: Road) -> List[_Stand]:
    """Where a diagram stands: before its first move, between moves and after its last."""
    out = []
    for i in range(len(d.moves) + 1):
        before = d.moves[i - 1] if i else None
        after = d.moves[i] if i < len(d.moves) else None
        loc = before.dest if before is not None else after.origin if after is not None else ""
        if not loc:
            continue
        rd = road(d, before, loc, True) if before is not None else road(d, after, loc, False) if after else ""
        length = after.dep - before.arr if before is not None and after is not None else None
        out.append(_Stand(d, loc, rd, before.train if before else "", after.train if after else "", length,
                          _acts(d, i), after is None))
    return out


def across_versions(diagrams: Sequence[UnitDiagram], road: Road, found=None,
                    shown: Optional[Dict[Key, UnitDiagram]] = None) -> List[Missing]:
    """CET and WASH missing where another version of the same stand has it: the same diagram on other days or
    dates, or the same train in another diagram, standing at the same place on the same road. One without it is
    listed when it stands at least as long as one with it (overnight counts as long as any). `found`: CET only
    where it can be done, and WASH only at a place with a washer whose shunt times are not given (those are
    wash_timing()'s). `shown`: a chart part's diagrams ((weekday, diagram) as nextday.chosen gives them): a
    version is then listed only on the days that part shows it, while the versions it is compared with are still
    every one given (22 Dec 2026: a Leaf fall version without CET marked the main part's cell, whose own version
    has it)."""
    groups: Dict[Tuple, List[_Stand]] = defaultdict(list)
    for d in diagrams:
        if _maint(d):
            continue
        for s in _stands(d, road):
            groups[(s.loc, s.train_in) if s.train_in else (s.loc, "", s.train_out)].append(s)
            groups[(s.loc, "#", s.d.key, s.train_out)].append(s)
    out: List[Missing] = []
    for stands in groups.values():
        for kind in (CET, WASH):
            have = [s for s in stands if _has(s.acts, kind)]
            for s in stands:
                if _has(s.acts, kind):
                    continue
                if kind == CET and _can_cet(found, s.loc, s.road) is False:
                    continue
                if kind == WASH and (_can_wash(found, s.loc) is False
                                     or (found is not None and s.loc in found.wash_times)):
                    continue
                like = [h for h in have if h.road == s.road and h.d is not s.d
                        and (s.length is None or (h.length is not None and s.length >= h.length))]
                if not like:
                    continue
                days = sorted(day for day in s.d.days if shown is None or shown.get((day, s.d.key)) is s.d)
                if not days:
                    continue
                h = like[0]
                other = "the same diagram" if h.d.key == s.d.key else f"{h.d.key}"
                out.append(Missing(kind, s.d.key, _day_words(s.d.days), s.loc, s.road, s.train_in, s.train_out,
                                   f"{other} has {'CET' if kind == CET else 'WASH'} here on "
                                   f"{_day_words(h.d.days)}{_dates(h.d)}, standing as long or less; this version"
                                   f"{_dates(s.d)} has none.", tuple((day, s.d.key) for day in days),
                                   s.ends, s.length is not None))
    return tidy(out)


def _route_kind(name: str) -> str:
    """A place's name as the rule book's shunt routes name it: 'up sdgs', 'shed', 'sdgs' or 'station'."""
    n = name.lower()
    if "up" in n.split() and re.search(r"\bs(i)?d", n):
        return "up sdgs"
    return "shed" if "shed" in n else "sdgs" if re.search(r"\bsid|\bsdg", n) else "station"


def _mins(secs: int) -> str:
    from rstools.naming import plural
    return plural(round(secs / 60), "minute")


DEPOTS_DONE_NOTE = ("Units at the major depots (Lovers Walk, Selhurst, Stewarts Lane, Hornsey, Three Bridges TL "
                     "Up Depot, Bedford Cauldwell) are taken as washed and CET'd there: no CET or wash problem is "
                     "listed for them.")


def depots_done(found: Sequence[Missing]) -> List[Missing]:
    """(5.0.21, the owner's option, off unless chosen) the problems left once units at the major depots' own roads
    (rstools.statspack.units.DEPOT_ROADS) are taken as washed and CET'd there: no CET or wash problem there."""
    from rstools.statspack.units import depot_road
    return [m for m in found if not (m.kind in (CET, WASH, WASH_SHORT, WASH_FIT) and depot_road(m.loc))]


def wash_timing(best: Dict[Key, UnitDiagram], road: Road, found, cars_of: Callable[[str], Optional[int]],
                names: Optional[Dict[str, str]] = None) -> List[Missing]:
    """Each shunt into the sidings of a place whose wash time a source gives (Facilities.wash_times) against that
    time for its length: with the time and no WASH (WASH), with WASH and not the time (WASH_SHORT), and without
    the time but with room for it (WASH_FIT): the unit could leave as soon as it came in before the shunt and get
    in as late as its own next move, the next train through the same sidings, or the end of the day allow. A shunt
    is a move from one of the place's TIPLOCs to another; a train that runs straight in from elsewhere is left
    out, as its time is not the shunt's."""
    if found is None or not found.wash_times:
        return []
    names = names or {}
    shunts: Dict[Tuple[int, FrozenSet[str]], List[Tuple[int, int, str]]] = defaultdict(list)
    found_shunts = []
    for (day, _key), d in sorted(best.items(), key=lambda kv: kv[0]):
        if _maint(d):
            continue
        for i, j in _shunts(d, found):
            first, end = d.moves[i], d.moves[j]
            group = found.places[end.dest]
            shunts[(day, group)].append((first.dep, end.arr, first.train))
            found_shunts.append((day, d, i, j, group))
    out: List[Missing] = []
    for day, d, i, j, group in found_shunts:
        first, end = d.moves[i], d.moves[j]
        if _route_kind(names.get(end.dest, end.dest)) == "station":
            continue                                    # (only shunts into the sidings or sheds)
        cars = _units(end) * (cars_of(d.fleet) or 0)
        if not cars:
            continue
        route = f"{_route_kind(names.get(first.origin, first.origin))} to " \
                f"{_route_kind(names.get(end.dest, end.dest))}"
        need = _needed(found.wash_times[end.dest], cars, route)
        if need is None:
            continue
        took = end.arr - first.dep
        washed = any(_washed(best, day, d, k) for k in range(i, j + 1))
        later = j + 1                                   # (washed on a later shunt before it leaves the place)
        while later < len(d.moves) and d.moves[later].origin in group and d.moves[later].dest in group:
            later += 1
        washed_later = any(_washed(best, day, d, k) for k in range(j + 1, later))
        last = j == len(d.moves) - 1
        said = f"The shunt into the sidings takes {_mins(took)}; with a wash it needs {_mins(need)} for " \
               f"{cars} cars ({route})"
        kind, why = "", ""
        if washed and took < need:
            kind, why = WASH_SHORT, f"{said}, and it has WASH."
        elif washed or washed_later:
            pass
        elif took >= need:
            kind, why = WASH, f"{said}, and it has no WASH."
        else:
            start = d.moves[i - 1].arr if i and d.moves[i - 1].dest == first.origin else first.dep
            stop = d.moves[j + 1].dep if not last else 30 * 3600
            for dep, arr, other in shunts[(day, group)]:
                if other == first.train and dep == first.dep:
                    continue
                if arr <= first.dep:
                    start = max(start, arr)             # (one train through the washer at a time)
                elif dep >= first.dep:
                    stop = min(stop, dep)
            if stop - start >= need:
                kind, why = WASH_FIT, (f"{said}, and has no WASH; it could leave from {_hhmm(start)} and get in "
                                       f"by {_hhmm(stop)} ({_mins(stop - start)}), before the next train through "
                                       "the sidings or its own next move, so a wash would fit.")
        if kind:
            out.append(Missing(kind, d.key, DAY_NAMES[day], end.dest, road(d, end, end.dest, True), first.train,
                               d.moves[j + 1].train if not last else "", why, ((day, d.key),), last))
    return tidy(out)


def _shunts(d: UnitDiagram, found) -> List[Tuple[int, int]]:
    """A diagram's shunts within a place with wash times, as (first move, last move): moves between the place's
    TIPLOCs, one after another on the same headcode (through a washer the plan shows as its own stop) taken as one."""
    out = []
    i = 0
    while i < len(d.moves):
        m = d.moves[i]
        group = found.places.get(m.dest, frozenset())
        if m.dest in found.wash_times and m.origin in group and m.origin != m.dest:
            j = i
            while j + 1 < len(d.moves) and d.moves[j + 1].train == m.train and d.moves[j + 1].dest in group \
                    and d.moves[j + 1].origin == d.moves[j].dest and _has(_acts(d, j + 1), WASH) \
                    and _acts(d, j + 1) <= CODES[WASH]:
                j += 1
            if d.moves[j].dest != m.origin:
                out.append((i, j))
            i = j + 1
        else:
            i += 1
    return out


def _washed(best: Dict[Key, UnitDiagram], day: int, d: UnitDiagram, i: int) -> bool:
    """Whether a shunt (diagram d's move i) has WASH, at either end, in its own diagram or another unit's on it."""
    m = d.moves[i]
    if _has(_acts(d, i) | _acts(d, i + 1), WASH):
        return True
    for k in m.coupled:
        other = best.get((day, k))
        if other is None or other is d:
            continue
        j = next((n for n, x in enumerate(other.moves) if x.key == m.key), None)
        if j is not None and _has(_acts(other, j) | _acts(other, j + 1), WASH):
            return True
    return False


def _dates(d: UnitDiagram) -> str:
    """' (19/05/27 to 15/09/27)' for a diagram of a date split, '' for one without dates."""
    if not d.start and not d.end:
        return ""
    from rstools import datesplit as DS
    a, b = DS.parse(d.start), DS.parse(d.end)
    return f" ({a:%d/%m/%y} to {b:%d/%m/%y})" if a and b else ""


def road_finder(trains: Dict[Tuple[int, str], TrainVersion]) -> Road:
    """The road function check() takes, from the XML(s)' trains ((XML, trainKey) -> train)."""
    from .xmlread import platform

    def road(d: UnitDiagram, m: Move, loc: str, arriving: bool) -> str:
        return platform(trains.get((d.source, m.key)), loc, arriving)
    return road


HEADERS = ["Part", "Problem", "Location", "TIPLOC", "Platform or road", "Diagram", "Days", "Train in", "Train out",
           "Why"]
WIDTHS = [18, 10, 26, 10, 14, 10, 12, 10, 10, 90]


def rows(parts: Sequence[Tuple[str, List[Missing]]], names: Dict[str, str]) -> Tuple[List[list], Dict[int, str]]:
    """The Activities sheet's rows (each part's, with its label) and their fills (a row's colour by its kind)."""
    out: List[list] = []
    fills: Dict[int, str] = {}
    for label, found in parts:
        for m in found:
            fills[len(out)] = COLOURS[m.kind]
            out.append([label, KIND_NAMES[m.kind], names.get(m.loc, m.loc), m.loc, m.road, m.key, m.days, m.train_in,
                        m.train_out, m.why])
    return out, fills


def for_parts(xmls, parts: Sequence[Tuple[str, Any, Any]], found=None,
              cars_of: Callable[[str], Optional[int]] = lambda f: None) -> List[Tuple[str, List[Missing]]]:
    """Each part's missing activities ((label, keep, worked): its name, the diagrams it keeps as stays._choose
    takes them and its next-day workings, rstools.berthing.nextday.Worked), then those across versions, over every
    diagram of every date ('Across versions'). `found`, `cars_of`: as check() takes them."""
    from .nextday import chosen
    trains = {(x.diagrams[0].source if x.diagrams else 0, k): t for x in xmls for k, t in x.trains.items()}
    road = road_finder(trains)
    names: Dict[str, str] = {}
    for x in xmls:
        names.update(x.locations)
    out = []
    for label, keep, worked in parts:
        best = chosen(xmls, keep)[0]
        out.append((label or "Whole timetable",
                    tidy(check(best, getattr(worked, "links", []), road, found, cars_of)
                         + wash_timing(best, road, found, cars_of, names))))
    out.append(("Across versions", across_versions([d for x in xmls for d in x.diagrams], road, found)))
    return out


def summary(parts: Sequence[Tuple[str, List[Missing]]]) -> str:
    """'Activities missing: 30 stabled, 147 attach...' ('' when none), counting each problem once."""
    from rstools.naming import plural
    counts = {k: 0 for k in KINDS}
    for _label, found in parts:
        for m in found:
            counts[m.kind] += 1
    said = [f"{n} {KIND_NAMES[k] if k == CET else KIND_NAMES[k].lower()}" for k, n in counts.items() if n]
    total = sum(counts.values())
    return (f"{plural(total, 'activity', 'activities')} could or should be in the diagrams and "
            f"{'is' if total == 1 else 'are'} not ({', '.join(said)}): see the Activities sheet.") if total else ""
