"""Which units really run together on a coupled train (17 Dec 2026, the owner: date splits are not extra units).

Attune lists every version's units on a coupled move: BI138's 5B65 lists BI125, BI214 and BI138 twice, where BI125
works it on most dates and BI214 in the summer, so only two units ever run. Every reader that counts a train's units
or names their places in it (the berthing chart, the station book, CWN from XML, the Stats Pack's allowance check,
the track map) takes the list through `together` first: each unit once, and only those that run with the unit's own
diagram. On a given date that is exact; on a weekday taken for every date (a standard week), the diagrams that
never run on the same date share one place, kept by the one that runs on the most dates."""
from __future__ import annotations

import datetime as _dt
from collections import defaultdict
from typing import Callable, Dict, Iterable, List, Optional, Sequence, Set, Tuple

Ranges = Tuple[Tuple[str, str], ...]           # a diagram's dates, ((first, last), ...) as 'yyyy-mm-dd', '' open
DayRanges = Dict[Tuple[int, str, str], Ranges]  # (weekday, diagram, headcode) -> the dates it works that train
OPEN: Ranges = (("", ""),)


def disjoint(a: Ranges, b: Ranges) -> bool:
    """Whether two sets of dates never meet (a blank date is open, so it meets everything)."""
    return all((x[1] and y[0] and x[1] < y[0]) or (y[1] and x[0] and y[1] < x[0]) for x in a for y in b)


def span(r: Tuple[str, str]) -> int:
    """How many dates a range holds (an open one: more than any other)."""
    try:
        return (_dt.date.fromisoformat(r[1]) - _dt.date.fromisoformat(r[0])).days + 1
    except ValueError:
        return 10 ** 6


def day_ranges(pool: Iterable, days_of: Callable = lambda d: d.days, key_of: Callable = lambda d: d.key
               ) -> DayRanges:
    """The dates each diagram works each train on each weekday, from every version of every diagram in `pool`
    (objects with .start, .end and .moves of .train): a number can do one working on some dates and another on
    others (BI125 and BI214 swap 5B65)."""
    got: Dict[Tuple[int, str, str], Set[Tuple[str, str]]] = defaultdict(set)
    for d in pool:
        key = key_of(d)
        for day in days_of(d):
            for train in {m.train for m in d.moves}:
                got[(day, key, train)].add(((d.start or "")[:10], (d.end or "")[:10]))
    return {k: tuple(sorted(v)) for k, v in got.items()}


def _on(r: Ranges, date: str) -> bool:
    return any((not a or a <= date) and (not b or date <= b) for a, b in r)


def together(coupled: Sequence[str], day: int, own: str, train: str, ranges: DayRanges,
             date: Optional[str] = None) -> List[str]:
    """`coupled` (front first) as the units that run on `train` with `own` on weekday `day`: each once, in the
    list's order. With `date` ('yyyy-mm-dd'), those working it that date; without, a unit whose dates never meet
    own's is left out, and of units whose dates never meet each other, only the one with the most dates stays
    (own first), where it stands. A unit the ranges do not know (another XML's) is kept."""
    keys: List[str] = []
    for k in coupled:
        if k not in keys:
            keys.append(k)
    if len(keys) < 2:
        return keys
    dates = {k: ranges.get((day, k, train), OPEN) for k in keys}
    if date is not None:
        return [k for k in keys if k == own or _on(dates[k], date)]
    mine = dates.get(own, OPEN)
    others = [k for k in keys if k != own and not disjoint(dates[k], mine)]   # (the rest never run with this unit)
    # Places by first date (first fit in date order needs the fewest places, so no more units than ever run at
    # once: longest first could need one more, the audit of 5.0.0); own has a place of its own, as every unit
    # left meets it. Each place is then kept by its unit with the most dates.
    slots: List[List[str]] = [[own]] if own in keys else []
    for k in sorted(others, key=lambda k: (min(r[0] for r in dates[k]), keys.index(k))):
        slot = next((sl for sl in slots if own not in sl and all(disjoint(dates[k], dates[o]) for o in sl)), None)
        if slot is None:
            slots.append([k])
        else:
            slot.append(k)
    lead = {own if own in sl else min(sl, key=lambda k: (-sum(span(r) for r in dates[k]), keys.index(k)))
            for sl in slots}
    return [k for k in keys if k in lead]
