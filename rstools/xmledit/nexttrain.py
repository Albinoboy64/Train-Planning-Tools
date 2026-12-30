"""The train a unit diagram's next-day number really leads to. The number can be the same on two days while the diagram
of that number works something else on each, so the days need a diagram each (the owner, 5.0.94). Every merge asks this:
the merge check, the Timetable editor's Merge... and Renumber and merge."""
from __future__ import annotations

import datetime as _dt
from collections import defaultdict
from functools import cached_property
from typing import Any, Dict, FrozenSet, Iterable, List, Mapping, Optional, Sequence, Set, Tuple

from rstools.clock import clock

Train = Tuple[str, str, str, Optional[int], Optional[int]]      # headcode, from, to, departs, arrives
STANDS: Train = ("", "", "", None, None)                        # a diagram with no train


def first_train(d) -> Train:
    """What a diagram (a UnitDiagram) starts with. Attune's version of the train is no part of it: a train split by date
    with nothing else changed is still the same train."""
    if not d.moves:
        return STANDS
    m = d.moves[0]
    return m.train[:4], m.origin, m.dest, m.dep, m.arr


def followed(days: Iterable[int], said: Sequence[Any]) -> List[Tuple[int, Any, int]]:
    """(weekday, note, days later) for each day a diagram with these next-day notes (model.Note) runs: the notes for the
    soonest day (stays.next_note's rule), more than one where they are for different dates."""
    out = []
    for day in sorted(days):
        gaps = [(note.after(day), note) for note in said]
        out += [(day, note, g) for g, note in gaps if g == min(gap for gap, _n in gaps)]
    return out


class NextTrains:
    """The next-day trains of an XML's unit diagrams, by the dates each version runs."""

    def __init__(self, diagrams: Iterable[Any], start: str, end: str) -> None:
        self.start, self.end = start, end
        self.by_key: Dict[str, List[Any]] = defaultdict(list)
        for d in diagrams:
            self.by_key[d.key].append(d)
        self._bits: Dict[Tuple[FrozenSet[int], str, str], int] = {}
        self._kept: Dict[int, Tuple[Tuple[Train, ...], ...]] = {}

    @cached_property
    def zero(self) -> int:
        """The day the dates count from: the earliest any diagram starts."""
        starts = [day for some in self.by_key.values() for d in some if (day := _date(d.start or self.start))]
        return min(starts, default=_dt.date(2000, 1, 3)).toordinal()

    def runs(self, days: Iterable[int], start: str, end: str) -> int:
        """The dates of some weekdays between two dates, a bit each (none where the file gives no dates: one week)."""
        key = (frozenset(days), start or self.start, end or self.end)
        got = self._bits.get(key)
        if got is None:
            a, b = _date(key[1]), _date(key[2])
            first = a.toordinal() if a else self.zero
            last = min(b.toordinal() if b else first + 6, first + 1500)
            got = sum(1 << at - self.zero for at in range(first, last + 1) if (at - 1) % 7 in key[0])
            self._bits[key] = got
        return got

    def of(self, d) -> Tuple[Tuple[Train, ...], ...]:
        """For each of a diagram's next-day notes, in order, the trains it leads to on the dates the diagram runs (more
        than one: the next day changes part way; none: it cannot be told)."""
        got = self._kept.get(id(d))
        if got is None:
            got = self._kept[id(d)] = self._of(d)
        return got

    def _of(self, d) -> Tuple[Tuple[Train, ...], ...]:
        from .model import read_note
        said = [note for text in d.notes if (note := read_note(str(text))) is not None]
        on = [0] * len(said)
        for day in d.days if said else ():
            gaps = [note.after(day) for note in said]
            for i, gap in enumerate(gaps):
                if gap == min(gaps):
                    on[i] |= self.runs({day}, d.start, d.end) << gap
        return tuple(tuple(sorted(self._first(d, note.key, dates), key=str)) for note, dates in zip(said, on))

    def _first(self, d, key: str, dates: int) -> Set[Train]:
        """The trains the diagrams numbered `key` start with on these dates: an LTP diagram's are the LTP ones', as an
        STP week is not its own plan; an STP one's are those that stand on each date."""
        from rstools.statspack.merges import plan_class
        some = self.by_key.get(key, [])
        found = [(t, runs) for t in some if (runs := self.runs(t.days, t.start, t.end) & dates)]
        ltp = [(t, runs) for t, runs in found if plan_class(t.plan) == "LTP"]
        stp = [(t, runs) for t, runs in found if plan_class(t.plan) != "LTP"]
        if plan_class(d.plan) == "LTP":
            found = ltp or stp
        else:
            over = 0
            for _t, runs in stp:
                over |= runs
            found = stp + [(t, runs) for t, runs in ltp if runs & ~over]
        if found:
            return {first_train(t) for t, _runs in found}
        # the last days of the timetable lead past its end: what that number works the rest of the time, if one thing
        ever = {first_train(t) for t in some if plan_class(t.plan) == plan_class(d.plan)}
        return ever if len(ever) == 1 else set()


def _date(text: str) -> Optional[_dt.date]:
    try:
        return _dt.date.fromisoformat((text or "")[:10])
    except ValueError:
        return None


def words(trains: Sequence[Tuple[Train, ...]], places: Mapping[str, str]) -> str:
    """'5A02 05:00 Hove Yard to Brighton 05:30'."""
    def one(t: Train) -> str:
        if t == STANDS:
            return "no train"
        return f"{t[0]} {clock(t[3])} {places.get(t[1], t[1])} to {places.get(t[2], t[2])} {clock(t[4])}"
    return " and ".join(" or ".join(map(one, some)) if some else "not in the XML" for some in trains)
