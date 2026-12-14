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
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from typing import Any, Callable, Dict, Iterable, List, Optional, Sequence, Set, Tuple

from rstools.days import DAY_NAMES, only_code

from .xmlread import Move, TrainVersion, UnitDiagram

Key = Tuple[int, str]                                       # (weekday, diagram)
STABLED, CET, WASH, ATTACH, DETACH = "stabled", "cet", "wash", "attach", "detach"
KINDS = (STABLED, CET, WASH, ATTACH, DETACH)
KIND_NAMES = {STABLED: "Stabled", CET: "CET", WASH: "Wash", ATTACH: "Attach", DETACH: "Detach"}
CODES = {STABLED: {"STABLD"}, CET: {"CET"}, WASH: {"WASH"}, ATTACH: {"ATTACH", "ATTTT"},
         DETACH: {"DETACH", "DETTT"}}
# the chart's fills for each kind, from the preset colours (the planner can choose others)
COLOURS = {STABLED: "FF99CC", CET: "9BC2E6", WASH: "92D050", ATTACH: "FFFF00", DETACH: "FFC000"}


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


def _acts(d: UnitDiagram, after: int) -> Set[str]:
    return {a for n, _loc, ids in d.stops if n == after for a in ids}


def _units(m: Move) -> int:
    return max(len(m.coupled), 1)


def _has(acts: Set[str], kind: str) -> bool:
    return bool(acts & CODES[kind])


def _day_words(days: Iterable[int]) -> str:
    days = sorted(set(days))
    return DAY_NAMES[days[0]] if len(days) == 1 else only_code(set(days))


Road = Callable[[UnitDiagram, Move, str, bool], str]


def check(best: Dict[Key, UnitDiagram], links: Sequence, road: Road) -> List[Missing]:
    """Every activity missing from the diagrams that run (`best`, (weekday, diagram) -> diagram) and the units'
    nights (`links`: rstools.berthing.nextday.Link, each with its road and its place on it when it leaves).
    `road(d, move, loc, arriving)`: the platform or road a move uses there. The checks across versions are
    across_versions()."""
    out: List[Missing] = []
    by_key: Dict[Tuple, List[Key]] = defaultdict(list)          # one line for the days that share a problem

    def add(kind: str, day: int, d: UnitDiagram, loc: str, rd: str, tin: str, tout: str, why: str,
            ends: bool = True) -> None:
        by_key[(kind, d.key, loc, rd, tin, tout, why, ends)].append((day, d.key))
    for (day, _key), d in sorted(best.items(), key=lambda kv: kv[0]):
        if not d.moves:
            continue
        last = d.moves[-1]
        if not _has(_acts(d, len(d.moves)), STABLED):
            add(STABLED, day, d, last.dest, road(d, last, last.dest, True), last.train, "",
                "It ends here with no STABLD.")
        for i in range(1, len(d.moves)):
            before, after = d.moves[i - 1], d.moves[i]
            acts = _acts(d, i)
            loc = after.origin
            if _units(after) > _units(before) and not _has(acts, ATTACH):
                add(ATTACH, day, d, loc, road(d, after, loc, False), before.train, after.train,
                    f"It comes in as {_units(before)} and leaves as {_units(after)} units, with no ATTACH.", False)
            elif _units(after) < _units(before) and not _has(acts, DETACH):
                add(DETACH, day, d, loc, road(d, before, loc, True), before.train, after.train,
                    f"It comes in as {_units(before)} and leaves as {_units(after)} units, with no DETACH.")
    # overnight at the berth: the arriving diagram's end and the next one's start
    reach: Dict[Tuple[str, str], int] = {}
    nights = []
    for lk in links:
        a, n = best.get((lk.day, lk.key)), best.get((lk.next_day, lk.next_key)) if lk.next_key else None
        if a is None or not a.moves or n is None or not n.moves:
            continue
        acts = _acts(a, len(a.moves)) | _acts(n, 0)
        # an attach or detach at the berth may be in any of the formation's diagrams
        shared = set(acts)
        for k in n.moves[0].coupled:
            other = best.get((lk.next_day, k))
            shared |= _acts(other, 0) if other is not None else set()
        for k in a.moves[-1].coupled:
            other = best.get((lk.day, k))
            shared |= _acts(other, len(other.moves)) if other is not None else set()
        nights.append((lk, a, n, acts, shared))
        if _has(acts, CET) and lk.road and lk.position:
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
        if most and lk.position and lk.position <= most and not _has(acts, CET):
            add(CET, lk.day, a, lk.loc, lk.road, lk.train_in, lk.train_out,
                f"CET is done on this road up to {_place(most)} from the end units leave by; this unit stands "
                f"{_place(lk.position)}, with no CET.")
    out += [Missing(kind, key, _day_words(k[0] for k in keys), loc, rd, tin, tout, why, tuple(keys), ends)
            for (kind, key, loc, rd, tin, tout, why, ends), keys in by_key.items()]
    return tidy(out)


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


def across_versions(diagrams: Sequence[UnitDiagram], road: Road) -> List[Missing]:
    """CET and WASH missing where another version of the same stand has it: the same diagram on other days or
    dates, or the same train in another diagram, standing at the same place on the same road. One without it is
    listed when it stands at least as long as one with it (overnight counts as long as any)."""
    groups: Dict[Tuple, List[_Stand]] = defaultdict(list)
    for d in diagrams:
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
                like = [h for h in have if h.road == s.road and h.d is not s.d
                        and (s.length is None or (h.length is not None and s.length >= h.length))]
                if not like:
                    continue
                h = like[0]
                other = "the same diagram" if h.d.key == s.d.key else f"{h.d.key}"
                out.append(Missing(kind, s.d.key, _day_words(s.d.days), s.loc, s.road, s.train_in, s.train_out,
                                   f"{other} has {'CET' if kind == CET else 'WASH'} here on "
                                   f"{_day_words(h.d.days)}{_dates(h.d)}, standing as long or less; this version"
                                   f"{_dates(s.d)} has none.", tuple((day, s.d.key) for day in sorted(s.d.days)),
                                   s.ends))
    return tidy(out)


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


def for_parts(xmls, parts: Sequence[Tuple[str, Any, Any]]) -> List[Tuple[str, List[Missing]]]:
    """Each part's missing activities ((label, keep, worked): its name, the diagrams it keeps as stays._choose
    takes them and its next-day workings, rstools.berthing.nextday.Worked), then those across versions, over every
    diagram of every date ('Across versions')."""
    from .nextday import chosen
    trains = {(x.diagrams[0].source if x.diagrams else 0, k): t for x in xmls for k, t in x.trains.items()}
    road = road_finder(trains)
    out = [(label or "Whole timetable", check(chosen(xmls, keep)[0], getattr(worked, "links", []), road))
           for label, keep, worked in parts]
    out.append(("Across versions", across_versions([d for x in xmls for d in x.diagrams], road)))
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
