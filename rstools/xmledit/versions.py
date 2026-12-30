"""A unit diagram's versions: split into more by dates or days, merged back where they are the same, and renumbered so
that more of them are. What can be merged is the merge check's rule (rstools.statspack.merges)."""
from __future__ import annotations

import datetime as _dt
from collections import defaultdict
from dataclasses import dataclass
from typing import AbstractSet, Dict, List, Sequence, Set, Tuple

from rstools.naming import natural_key, plural
from rstools.rsid import days_words
from rstools.vptedit.doc import EditError

from .model import Diagram, Diagrams, Made, Note, Step, note_text, once, read_note, replaced, same_time
from .nexttrain import words

ALL_DAYS = frozenset(range(7))
WAYS = 20_000                           # how many ways of joining one diagram's versions are weighed up


# -------------------------------------------------------------------------------------------------------- splitting
def parts(doc: Diagrams, starts: Sequence[_dt.date]) -> List[Tuple[_dt.date, _dt.date]]:
    """The timetable cut where new versions start: (first date, last date) of each part, the first and last of them
    wide enough for a diagram moved outside the timetable."""
    first, last = doc.spread
    outside = [d for d in starts if not first < d <= last]
    if outside:
        raise EditError(f"{outside[0]:%d/%m/%Y} is not inside the timetable's dates ({first:%d/%m/%Y} to "
                        f"{last:%d/%m/%Y}).")
    at = [doc.date_at(0), *sorted(set(starts))]
    return [(a, (b - _dt.timedelta(1)) if b else doc.date_at(1500)) for a, b in zip(at, [*at[1:], None])]


def put_apart(doc: Diagrams, d: Diagram, pieces: Sequence[int]) -> List[Diagram]:
    """A diagram as a version for each set of dates, each with the next-day notes that are for its days."""
    out: List[Diagram] = []
    for runs in pieces:
        piece = doc.on_dates(d, runs)
        piece = doc.with_next(piece, _still_said(doc, d, piece))
        out.append(piece if not out else doc.new(piece))
    return out


def split(doc: Diagrams, rows: Sequence[Diagram], starts: Sequence[_dt.date] = (),
          days: Sequence[AbstractSet[int]] = ()) -> Step:
    """Each diagram as a version for each part of the timetable (new ones start on `starts`) and for each set of days,
    where it runs in more than one. Every version keeps the number, its work and the next-day notes that are for its
    days; its dates are the first and last it runs."""
    made = Made()
    cuts = parts(doc, starts)
    left = ALL_DAYS - frozenset().union(*days)
    groups = [*days, *([left] if left else [])] if days else [ALL_DAYS]
    for d in rows:
        pieces = [runs for wanted in groups for first, last in cuts
                  if (runs := d.runs & doc.bits(wanted, first, last))]
        if len(pieces) > 1:
            made.put[d.n] = put_apart(doc, d, pieces)
    words = [f"at {', '.join(f'{x:%d/%m/%Y}' for x in starts)}"] if starts else []
    words += ["by day"] if days else []
    return doc.commit(f"Split {' and '.join(words)}", made)


def _still_said(doc: Diagrams, was: Diagram, piece: Diagram) -> List[str]:
    """The next-day notes a version cut from a diagram keeps: those for its days, and of several for one day, those
    whose diagram runs then and leaves at the note's time."""
    if len(was.said) < 2 and len(piece.days) == len(was.days):
        return [note.text for note in was.said]
    kept: Dict[Note, Set[int]] = {}
    for day in sorted(piece.days):
        here = [(note, gap) for on, note, gap in was.followed() if on == day]
        runs = piece.runs & doc.on(day)
        real = [(note, gap) for note, gap in here if any(t.runs & runs << gap for t in doc.versions(note.key))]
        # (both numbers can run then: the one that leaves when its note says)
        right = [(note, gap) for note, gap in real
                 if any(same_time(doc.leaving(t, runs << gap)[0], note.time)
                        for t in doc.versions(note.key) if t.runs & runs << gap)]
        for note, gap in right or real or here:
            kept.setdefault(note, set()).add((day + gap) % 7)
    return [_on_days(note, kept[note]) for note in was.said if note in kept]


def _on_days(note: Note, days: Set[int]) -> str:
    """A note for these days of the next diagram: as it is where its own code says so."""
    return note.text if not note.code or note.days == days else _for(note, days)


def _for(note: Note, days: Set[int]) -> str:
    return note_text(note.key, note.time, days, note.place, note.more)


# --------------------------------------------------------------------------------------------------------- merging
SAME, ATTACHED, NEXT = "Identical", "Coupled unit's number differs", "Next-day number differs"
TRAIN = "Next-day train differs"                    # (one number, but its diagram works another train on some days)
KINDS = (("same", SAME), ("attached", ATTACHED), ("next", NEXT))


@dataclass
class Merge:
    """Versions of a diagram that could be one: `kind` says how alike they are."""
    kind: str
    rows: List[Diagram]
    runs: int
    numbers: str = ""                   # the numbers that differ, with their days

    @property
    def words(self) -> str:
        """The versions as they are, their dates once where they are the same: 'MO + TO 17/05/2027 to 09/12/2027'."""
        dates = {(d.raw.start, d.raw.end) for d in self.rows}
        return " + ".join([*(d.shown("days", {}) for d in self.rows[:-1]), self.rows[-1].dates_words()]
                          if len(dates) == 1 else [d.dates_words() for d in self.rows])


def merges(doc: Diagrams, rows: Sequence[Diagram], weekend: bool = False) -> List[Merge]:
    """What could be merged among these diagrams, the most alike first: versions of one number with the same work, unit
    type and notes that together run on every one of the merged version's days and dates, no more. Dates are joined
    before days, and only days side by side, Monday to Friday (`weekend`: any days)."""
    from rstools.statspack import merges as M
    week = M.Week(replaced(doc.xml, [d for d in doc.rows]))
    by: Dict[Tuple[str, str], List[Diagram]] = defaultdict(list)
    for d in rows:
        if d.runs:
            by[(d.key, d.raw.type)].append(d)
    out: List[Merge] = []
    for _key, some in sorted(by.items(), key=lambda kv: natural_key(kv[0][0])):
        if len(some) < 2:
            continue
        left = list(some)
        for level, kind in KINDS:
            alike: Dict[tuple, List[Diagram]] = defaultdict(list)
            for d in left:
                alike[(*_print(week, d, level), () if kind == NEXT else doc.nexts.of(d.unit))].append(d)
            for same in alike.values():
                for group, runs in _joined(doc, same, weekend):
                    if not keeps_next(group):
                        continue
                    out.append(_merge(doc, kind, group, runs))
                    left = [d for d in left if d not in group]
    order = [SAME, ATTACHED, TRAIN, NEXT]
    return sorted(out, key=lambda m: order.index(m.kind))


def _merge(doc: Diagrams, kind: str, group: List[Diagram], runs: int) -> Merge:
    trains = [doc.nexts.of(d.unit) for d in group]
    if kind == NEXT and len({tuple(note.key for note in d.said) for d in group}) == 1 < len(set(trains)):
        return Merge(TRAIN, group, runs, "Next day: " + "; ".join(
            f"{d.said[0].key} {words(some[:1], doc.xml.locations)} ({days_words(d.days)})"
            for d, some in zip(group, trains)))
    return Merge(kind, group, runs, _numbers(group) if kind != SAME else "")


def _print(week, d: Diagram, level: str) -> tuple:
    """The merge check's fingerprint of a diagram, by Attune's own version of each train at every level: a train split
    keeps its diagrams apart."""
    return *week.fp(d.unit, min(d.days), level), tuple(m.key for m in d.unit.moves), stands(d)


def stands(d: Diagram) -> tuple:
    """What the merge check passes over but a merged diagram has only one of: when it stands with no more than a note,
    and a next day later than usual (Friday's can be any)."""
    raw = d.raw
    return (tuple((after, loc, secs, tuple(ids)) for (loc, secs, ids), after in zip(raw.stops, raw.stop_after)),
            tuple(at for at, _text in raw.texts),
            tuple((day, gap) for day, _n, gap in d.followed() if gap > 1 and day != 4))


def keeps_next(rows: Sequence[Diagram]) -> bool:
    """Whether each day's next day is still the one it was once these are one diagram."""
    return leads_the_same([d.followed() for d in rows])


def leads_the_same(rows: Sequence[Sequence[Tuple[int, Note, int]]]) -> bool:
    """`keeps_next` from what each version is followed by (nexttrain.followed)."""
    notes = [note for text in _said_by_all(rows) if (note := read_note(text)) is not None]
    for some_days in rows:
        was: Dict[int, Set[Tuple]] = defaultdict(set)
        for day, note, gap in some_days:
            was[day].add((note.key, note.time, note.place, gap))
        for day, some in was.items():
            gap = min((note.after(day) for note in notes), default=0)
            if {(note.key, note.time, note.place, gap) for note in notes if note.after(day) == gap} != some:
                return False
    return True


def _joined(doc: Diagrams, same: Sequence[Diagram], weekend: bool) -> List[Tuple[List[Diagram], int]]:
    """Versions that go together, as few diagrams as they can make: (them, the dates they run) for each of two or
    more."""
    same = sorted(same, key=lambda d: (d.dates[0] or _dt.date.min, min(d.days)))
    out = []
    for some in joined(doc, [d.runs for d in same], weekend):
        if len(some) > 1:
            out.append(([same[i] for i in some], sum(same[i].runs for i in some)))      # (no date is on two)
    return out


def joined(doc: Diagrams, runs: Sequence[int], weekend: bool = False, gaps: bool = False) -> List[List[int]]:
    """Which versions of the same work to make one, from the dates each runs on, so that the fewest are left: each part
    runs on every date its days and its first and last dates give, and no other. Several days only side by side, Monday
    to Friday (`weekend`: any days; `gaps`: any of Monday to Friday). Two on one date stay apart."""
    if len(runs) < 2:
        return [[i] for i in range(len(runs))]
    layers: List[Tuple[int, List[int]]] = []
    for i, r in enumerate(runs):
        at = next((n for n, (taken, _some) in enumerate(layers) if not taken & r), None)
        if at is None:
            layers.append((r, [i]))
        else:
            layers[at] = (layers[at][0] | r, [*layers[at][1], i])
    return [part for _taken, some in layers for part in _fewest(doc, runs, some, weekend, gaps)]


def _fewest(doc: Diagrams, runs: Sequence[int], some: Sequence[int], weekend: bool, gaps: bool) -> List[List[int]]:
    """`joined` for versions with no date in common."""
    order = sorted(some, key=lambda i: runs[i] & -runs[i])
    spans = {i: doc.span_of(runs[i]) for i in order}
    own = {i: frozenset(day for day in range(7) if runs[i] & doc.on(day)) for i in order}
    days = sorted(frozenset().union(*own.values()))
    groups = {*own.values(), *(frozenset(days[a:b + 1]) for a in range(len(days)) for b in range(a, len(days)))}
    if weekend or gaps:
        groups |= {frozenset(day for at, day in enumerate(days) if n >> at & 1) for n in range(1, 1 << len(days))}
    fits: Dict[int, int] = {1 << at: 1 for at in range(len(order))}         # {versions, a bit each: how many}
    for on in groups:
        # versions of the same days, whichever those are, may be joined by date
        alike = not weekend and len(on) > 1 and (bool(on - {0, 1, 2, 3, 4})
                                                 or not gaps and len(on) != max(on) - min(on) + 1)
        for first in {a for a, _b in spans.values()}:
            for last in {b for _a, b in spans.values()}:
                whole = doc.bits(on, first, last) if first <= last else 0
                inside = [at for at, i in enumerate(order) if runs[i] & whole]
                if alike and any(own[order[at]] != on for at in inside):
                    continue
                if len(inside) > 1 and sum(runs[order[at]] for at in inside) == whole:
                    fits[sum(1 << at for at in inside)] = len(inside)
    by_first: Dict[int, List[int]] = defaultdict(list)
    for part in sorted(fits, key=lambda part: (-fits[part], part)):
        by_first[part & -part].append(part)
    best: Dict[int, Tuple[int, ...]] = {0: ()}

    def least(left: int) -> Tuple[int, ...]:
        got = best.get(left)
        if got is None:
            # (so many ways, as real timetables never have: the biggest part each time)
            for part in by_first[left & -left]:
                if not part & ~left and (got is None or len(got) > 1 and len(best) < WAYS):
                    way = (part, *least(left & ~part))
                    got = way if got is None or len(way) < len(got) else got
            assert got is not None                          # (one on its own always fits)
            best[left] = got
        return got
    return [[i for at, i in enumerate(order) if part >> at & 1] for part in least((1 << len(order)) - 1)]


def _numbers(group: Sequence[Diagram]) -> str:
    from rstools.statspack.merges import next_notes, numbers_apart
    return numbers_apart([d.days for d in group], [[once(m.coupled) for m in d.unit.moves] for d in group],
                         [next_notes(d.unit.notes) for d in group])[2]


def merge(doc: Diagrams, found: Sequence[Merge]) -> Step:
    """The versions of each merge made one: the first of them, on all their days and dates."""
    made = Made()
    for m in found:
        first, *rest = m.rows
        new = doc.with_next(doc.on_dates(first, m.runs), _said_by_all([d.followed() for d in m.rows]))
        others = once(text for d in m.rows for text in d.others)
        if len(others) > len(first.others):                 # (a note naming its own days: 'Wash TO only')
            new = doc.with_others(new, others)
        made.put[first.n] = [new]
        for d in rest:
            made.put[d.n] = []
            made.into[d.n] = first.n
    return doc.commit(f"Merged into {plural(len(found), 'diagram')}", made)


def _said_by_all(rows: Sequence[Sequence[Tuple[int, Note, int]]]) -> List[str]:
    """The next-day notes of versions made one: each number, time and place once, for all the days it is for."""
    found: Dict[Tuple[str, str, str, str], Tuple[Note, Set[int]]] = {}
    for some in rows:
        for day, note, gap in some:
            found.setdefault((note.key, note.time, note.place, note.more), (note, set()))[1].add((day + gap) % 7)
    if len(found) > 1:                                      # (one with no days of its own would be for every day)
        return [note.text if note.code and note.days == days else _for(note, days)
                for note, days in found.values()]
    return [_on_days(note, days) for note, days in found.values()]


def pick(doc: Diagrams, rows: Sequence[Diagram]) -> Merge:
    """The diagrams chosen by the planner as one merge (EditError where they cannot be)."""
    if len(rows) < 2:
        raise EditError("Select two or more versions of a diagram to merge.")
    found = [m for m in merges(doc, rows, weekend=True) if len(m.rows) == len(rows)]
    if found:
        return found[0]
    keys = once(d.key for d in rows)
    if len(keys) > 1:
        raise EditError(f"{keys[0]} and {keys[1]} have different numbers. Give them the same number first.")
    raise EditError(why_not(doc, rows))


def why_not(doc: Diagrams, rows: Sequence[Diagram]) -> str:
    """Why versions of one diagram cannot be merged, in words."""
    a = rows[0]
    never = next((d for d in rows if not d.runs), None)
    if never is not None:
        return f"One of them runs on no day ({never.dates_words()})."
    for b in rows[1:]:
        if a.raw.type != b.raw.type:
            return f"One is {a.raw.type} and another {b.raw.type}."
        if a.unit.fleet != b.unit.fleet:
            return f"Their unit types differ ({a.unit.fleet} and {b.unit.fleet})."
        for x, y in zip(a.unit.moves, b.unit.moves):
            if (x.train, x.origin, x.dest, x.dep, x.arr) != (y.train, y.origin, y.dest, y.dep, y.arr):
                return f"Their work differs from {x.train} at {doc.place(x.origin)}."
            if x.key != y.key:
                return f"{x.train} is a different version of the train in each. Merge the train in Attune first."
        if len(a.unit.moves) != len(b.unit.moves):
            return "One has more trains than another."
        if a.runs & b.runs:
            return "They run on some of the same dates."
    runs = 0
    for d in rows:
        runs |= d.runs
    if not keeps_next(rows):
        return "Merged, one of them would have another next day."
    extra = doc.dates_of(doc.bits(set().union(*(d.days for d in rows)), *doc.span_of(runs)) & ~runs)
    if extra:
        return (f"Merged, the diagram would run on {plural(len(extra), 'date')} none of them does, the first "
                f"{extra[0]:%d/%m/%Y}.")
    return "Their notes or activities differ."


# ------------------------------------------------------------------------------------------------------- numbering
def renumber(doc: Diagrams, changes: Sequence[Tuple[Diagram, str]], label: str = "Renumbered") -> Step:
    """Diagrams given other numbers, all at once (two can swap)."""
    return doc.commit(label, Made({d.n: [doc.numbered(d, new)] for d, new in changes}))


def in_order(doc: Diagrams, rows: Sequence[Diagram], start: str) -> List[Tuple[Diagram, str]]:
    """New numbers from `start` up, one for each number among `rows`, in the order they are listed."""
    import re
    m = re.fullmatch(r"([A-Z]{0,4})\s*(\d{1,5})", start.strip().upper())
    if m is None:
        raise EditError(f"'{start.strip()}' is not a diagram number. Type the first number to give, e.g. 201.")
    first = int(m.group(2))
    given = {key: first + i for i, key in enumerate(once(d.key for d in rows))}
    return [(d, f"{m.group(1) or d.raw.depot}{given[d.key]}") for d in rows]


def days_of(text: str) -> List[AbstractSet[int]]:
    """Sets of days typed with commas between them ('MTWThO, FO')."""
    from rstools.vptedit.doc import typed_days
    out: List[AbstractSet[int]] = []
    for part in filter(None, (p.strip() for p in text.split(","))):
        days = frozenset(typed_days(part))
        if any(days & other for other in out):
            raise EditError(f"{days_words(days)} has a day that is in another group already.")
        out.append(days)
    return out


def starts_of(doc: Diagrams) -> List[Tuple[_dt.date, str]]:
    """Where the timetable's own periods start, but the first, with their names."""
    return [(s.start, s.label()) for s in doc.spans[1:] if s.start > doc.spread[0]]


def merged_words(doc: Diagrams, m: Merge) -> str:
    """The days and dates of what a merge makes: 'FSX 17/05/2027 to 09/12/2027'."""
    days = days_words({day for day in range(7) if m.runs & doc.on(day)})
    return "{} {:%d/%m/%Y} to {:%d/%m/%Y}".format(days, *doc.span_of(m.runs))
