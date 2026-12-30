"""A unit diagram's versions: split into more by dates or days, merged back where they are the same, and renumbered so
that more of them are. What can be merged is the merge check's rule (rstools.statspack.merges)."""
from __future__ import annotations

import dataclasses
import datetime as _dt
from collections import defaultdict
from dataclasses import dataclass
from typing import AbstractSet, Dict, List, Sequence, Set, Tuple

from rstools.naming import natural_key, plural
from rstools.rsid import days_words
from rstools.vptedit.doc import EditError

from .model import Diagram, Diagrams, Made, Note, Step, note_text, once, replaced

ALL_DAYS = frozenset(range(7))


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
    whose diagram runs then."""
    if len(was.said) < 2 and len(piece.days) == len(was.days):
        return [note.text for note in was.said]
    kept: Dict[Note, Set[int]] = {}
    for day in sorted(piece.days):
        here = [(note, gap) for on, note, gap in was.followed() if on == day]
        runs = piece.runs & doc.on(day)
        real = [(note, gap) for note, gap in here if any(t.runs & runs << gap for t in doc.versions(note.key))]
        for note, gap in real or here:
            kept.setdefault(note, set()).add((day + gap) % 7)
    return [_on_days(note, kept[note]) for note in was.said if note in kept]


def _on_days(note: Note, days: Set[int]) -> str:
    """A note for these days of the next diagram: as it is where its own code says so."""
    return note.text if not note.code or note.days == days else note_text(note.key, note.time, days, note.place)


# --------------------------------------------------------------------------------------------------------- merging
SAME, ATTACHED, NEXT = "Identical", "Coupled unit's number differs", "Next-day number differs"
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
        return " + ".join(d.dates_words() for d in self.rows)


def merges(doc: Diagrams, rows: Sequence[Diagram], weekend: bool = False) -> List[Merge]:
    """What could be merged among these diagrams, the most alike first: versions of one number with the same work, unit
    type and notes that together run on every one of the merged version's days and dates, no more. Dates are joined
    before days, and only days side by side, Monday to Friday (`weekend`: any days)."""
    from rstools.statspack import merges as M
    week = M.Week(replaced(doc.xml, [d for d in doc.rows]))
    by: Dict[Tuple[str, str], List[Diagram]] = defaultdict(list)
    for d in rows:
        by[(d.key, d.raw.type)].append(d)
    out: List[Merge] = []
    for _key, some in sorted(by.items(), key=lambda kv: natural_key(kv[0][0])):
        if len(some) < 2:
            continue
        left = list(some)
        for level, kind in KINDS:
            alike: Dict[tuple, List[Diagram]] = defaultdict(list)
            for d in left:
                alike[_print(week, d, level)].append(d)
            for same in alike.values():
                for group, runs in _joined(doc, same, weekend):
                    out.append(Merge(kind, group, runs, _numbers(group) if kind != SAME else ""))
                    left = [d for d in left if d not in group]
    order = [kind for _level, kind in KINDS]
    return sorted(out, key=lambda m: order.index(m.kind))


def _print(week, d: Diagram, level: str) -> tuple:
    """The merge check's fingerprint of a diagram, each coupled unit counted once however many versions it has."""
    unit = dataclasses.replace(d.unit, moves=[dataclasses.replace(m, coupled=once(m.coupled)) for m in d.unit.moves])
    return week.fp(unit, min(d.days), level)


def _joined(doc: Diagrams, same: Sequence[Diagram], weekend: bool) -> List[Tuple[List[Diagram], int]]:
    """Versions joined, two at a time, while what they make runs on just the dates they do."""
    have = [([d], d.runs) for d in sorted(same, key=lambda d: (d.dates[0] or _dt.date.min, min(d.days)))]

    def days(runs: int) -> Set[int]:
        return {day for day in range(7) if runs & doc.on(day)}

    def fits(a: int, b: int, by_date: bool) -> bool:
        x, y = days(a), days(b)
        if a & b or (x == y) != by_date:
            return False
        both = x | y
        if not by_date and not weekend and (both - {0, 1, 2, 3, 4} or len(both) != max(both) - min(both) + 1):
            return False
        return doc.bits(both, *doc.span_of(a | b)) == a | b
    for by_date in (True, False):
        again = True
        while again:
            again = False
            for i, (one, a) in enumerate(have):
                j = next((j for j in range(i + 1, len(have)) if fits(a, have[j][1], by_date)), None)
                if j is not None:
                    have[i] = ([*one, *have[j][0]], a | have[j][1])
                    del have[j]
                    again = True
                    break
    return [(some, runs) for some, runs in have if len(some) > 1]


def _numbers(group: Sequence[Diagram]) -> str:
    from rstools.statspack.merges import next_notes, numbers_apart
    return numbers_apart([d.days for d in group], [[once(m.coupled) for m in d.unit.moves] for d in group],
                         [next_notes(d.unit.notes) for d in group])[2]


def merge(doc: Diagrams, found: Sequence[Merge]) -> Step:
    """The versions of each merge made one: the first of them, on all their days and dates."""
    made = Made()
    for m in found:
        first, *rest = m.rows
        new = doc.with_next(doc.on_dates(first, m.runs), _said_by_all(m.rows))
        made.put[first.n] = [new]
        for d in rest:
            made.put[d.n] = []
            made.into[d.n] = first.n
    return doc.commit(f"Merged into {plural(len(found), 'diagram')}", made)


def _said_by_all(rows: Sequence[Diagram]) -> List[str]:
    """The next-day notes of versions made one: each number, time and place once, for all the days it is for."""
    found: Dict[Tuple[str, str, str], Tuple[Note, Set[int]]] = {}
    for d in rows:
        for day, note, gap in d.followed():
            found.setdefault((note.key, note.time, note.place), (note, set()))[1].add((day + gap) % 7)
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
    extra = doc.dates_of(doc.bits(set().union(*(d.days for d in rows)), *doc.span_of(runs)) & ~runs)
    if extra:
        return (f"Merged, the diagram would run on {plural(len(extra), 'date')} none of them does, the first "
                f"{extra[0]:%d/%m/%Y}.")
    return "Their notes or activities differ."


# ------------------------------------------------------------------------------------------------------- numbering
def numbering(doc: Diagrams) -> List[Tuple[Diagram, str]]:
    """The merge check's suggested numbering, for the diagrams as they are now."""
    from rstools.statspack import merges as M
    week = M.Week(replaced(doc.xml, doc.rows))
    found, _allowed = M.suggest_numbers(week)
    out: List[Tuple[Diagram, str]] = []
    at: Dict[Tuple[Tuple[str, str, str], int, str], Diagram] = {}
    for d in doc.rows:
        for day in d.days:
            at.setdefault((M.period(d.raw.type, d.raw.start, d.raw.end), day, d.key), d)
    for r in found:
        found_at = at.get((r.period, r.day, r.old))
        if found_at is not None and len(found_at.days) == 1:    # (a version of several days keeps its number)
            out.append((found_at, r.new))
    return out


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
