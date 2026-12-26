"""What a CWN made from the Attune XML copies from an earlier CWN (26 Dec 2026, the owner's choice): the AM column and
the letters TRENT puts after a diagram number ('19A'), neither of which the XML has.

TRENT letters the portions of a diagram whose unit berths in the middle of the day: the trains before that berth have
the A and an AM location, those after it the B. Both are read for each train (or, on a Berth row, the train units came
in on) and diagram number on each weekday the earlier CWN covers, so a Saturday CWN teaches a weekday one nothing. A
train whose diagram has another number now takes the AM of the train alone, where all its units have the same one there;
a letter is taken only where the diagram matches. What the earlier CWN gives two values for is left out."""
from __future__ import annotations

import re
from collections import defaultdict
from dataclasses import dataclass, field, replace
from typing import Dict, FrozenSet, List, Optional, Set, Tuple

from rstools.naming import plural

_DIAGRAM = re.compile(r"^\D*(\d+)([A-Z]*)$")
_JOINED = re.compile(r"[()\s]")
Key = Tuple[str, str, int, bool]                # (the train, the diagram's number, the weekday, a Berth row)


@dataclass
class Earlier:
    """The earlier CWN's AM and letters, and the weekdays it covers."""
    units: Dict[Key, Tuple[str, str]] = field(default_factory=dict)         # -> (AM, letter)
    trains: Dict[Tuple[str, int], str] = field(default_factory=dict)        # (train, weekday) -> the AM of every unit
    diagrams: Set[Tuple[str, int]] = field(default_factory=set)             # (number, weekday)
    days: FrozenSet[int] = frozenset()


def _number(diag: str) -> Tuple[str, str]:
    """'(19A)' -> ('19', 'A'); ('', '') for no diagram number."""
    m = _DIAGRAM.match(_JOINED.sub("", diag or "").upper())
    return (m.group(1), m.group(2)) if m else ("", "")


def read(model, path: str = "") -> Earlier:
    """The AM column and diagram letters of a CWN (cwn_compare.model.CWNModel; `path` its file, whose name may say
    its days)."""
    from .days import block_days, coverage
    base = coverage(model, path)[0]
    units: Dict[Key, Set[Tuple[str, str]]] = defaultdict(set)
    trains: Dict[Tuple[str, int], Set[str]] = defaultdict(set)
    out = Earlier(days=frozenset(base))
    for sheet in model.sheets.values():
        for b in sheet.blocks:
            train = b.base_id.upper()
            for day in block_days(b.days, base):
                for u in b.units:
                    am = (u.raw.get("am") or "").strip()
                    number, letter = _number(u.raw.get("diag") or "")
                    if not b.is_berth:
                        trains[(train, day)].add(am)
                    if number:
                        units[(train, number, day, b.is_berth)].add((am, letter))
                        out.diagrams.add((number, day))
    out.units = {k: next(iter(v)) for k, v in units.items() if len(v) == 1}
    out.trains = {k: next(iter(v)) for k, v in trains.items() if len(v) == 1}
    return out


@dataclass
class Counts:
    """What a run took from the earlier CWN, by train and by diagram number."""
    with_am: Set[str] = field(default_factory=set)
    no_am: Set[str] = field(default_factory=set)            # in the earlier CWN, with none
    not_in_it: Set[str] = field(default_factory=set)
    by_train: Set[str] = field(default_factory=set)         # AM by the train alone, its diagram being another now
    lettered: Set[str] = field(default_factory=set)
    diagrams: Set[str] = field(default_factory=set)         # every diagram number
    diagrams_in_it: Set[str] = field(default_factory=set)

    def words(self) -> str:
        """The run's sentence: what came from the earlier CWN, and what it does not have."""
        blank = len(self.no_am - self.with_am)
        gone = len(self.not_in_it - self.with_am - self.no_am)
        other = len(self.diagrams - self.diagrams_in_it)
        return (f"From the earlier CWN: AM for {plural(len(self.with_am), 'train')} ({blank} have none there, {gone} "
                f"are not in it) and letters for {plural(len(self.lettered), 'diagram')} "
                f"({other} are not in it).")

    def notes(self) -> List[str]:
        n = len(self.by_train)
        return [f"{plural(n, 'train')} took AM by the train alone, as the diagram number is not the earlier CWN's."] \
            if n else []


def fill(tabs, earlier: Earlier) -> Counts:
    """Give each unit row of the built tabs (fromxml.Tab) the earlier CWN's AM and diagram letter. Days of one row
    that differ there become a row each; a day the earlier CWN has nothing for goes with the row's other days."""
    from .fromxml import Block
    counts = Counts()
    for tab in tabs:
        blocks = []
        for b in tab.blocks:
            c = b.content
            known: Dict[int, List[Optional[Tuple[str, str]]]] = {}
            for day in sorted(b.days):
                known[day] = [_of(earlier, c.id or u.in_id or c.in_id, u.diag, day, c.berth, counts) for u in c.units]
            usual = [next((known[d][n] for d in sorted(known) if known[d][n] is not None), None)
                     for n in range(len(c.units))]
            made: Dict[Tuple[Optional[Tuple[str, str]], ...], Set[int]] = defaultdict(set)
            for day, got in known.items():
                made[tuple(g if g is not None else u for g, u in zip(got, usual))].add(day)
            if c.units and not c.berth:
                _count(counts, c, usual)
            for given, days in made.items():
                units = tuple(replace(u, am=g[0], diag=u.diag + (g[1] if u.diag.isdecimal() else "")) if g else u
                              for u, g in zip(c.units, given))
                blocks.append(Block(replace(c, units=units), days, (*b.order[:-1], min(days))))
        tab.blocks = sorted(blocks, key=lambda b: b.order)
    return counts


def _count(counts: Counts, c, usual: List[Optional[Tuple[str, str]]]) -> None:
    if any(g is not None and g[0] for g in usual):
        counts.with_am.add(c.id)
    elif any(g is not None for g in usual):
        counts.no_am.add(c.id)
    else:
        counts.not_in_it.add(c.id)


def _of(earlier: Earlier, train: str, diag: str, day: int, berth: bool, counts: Counts) -> Optional[Tuple[str, str]]:
    """(AM, letter) of one unit row on one weekday, None when the earlier CWN does not have it."""
    train, number = train.upper(), _number(diag)[0]
    if number:
        counts.diagrams.add(number)
        if (number, day) in earlier.diagrams:
            counts.diagrams_in_it.add(number)
    got = earlier.units.get((train, number, day, berth)) if number else None
    if got is not None:
        if got[1]:
            counts.lettered.add(number)
        return got
    am = None if berth else earlier.trains.get((train, day))
    if am is None:
        return None
    if am:
        counts.by_train.add(train)
    return am, ""
