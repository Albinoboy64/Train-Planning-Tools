"""Next-day numbers for unit diagrams, worked out date by date.

Attune's own go by a standard week, so a number that is right before the summer can be wrong during it. Here each date
is played with the diagrams that run on the days round it, through the berthing chart's engine
(rstools.berthing.nextday): which units stand on each road that night, in what order and which way each road lets them
out. A number is certain only where the road is known, its closed end is known and the unit can leave as planned;
the rest are listed with the reason and left for the planner."""
from __future__ import annotations

import datetime as _dt
from collections import defaultdict
from dataclasses import dataclass, field
from typing import Callable, Dict, List, Optional, Sequence, Set, Tuple

from rstools.naming import plural

from .model import Diagram, Diagrams, Made, Note, Step, note_text, read_note, replaced

NEW, DETAIL, DIFFERS, UNSURE, DEPOT, NONE = "new", "detail", "differs", "unsure", "depot", "none"
KINDS = {NEW: "No next-day number yet", DETAIL: "Right diagram, but the note's time, days or place is wrong",
         DIFFERS: "Another diagram than the note's", UNSURE: "Not certain", DEPOT: "Ends at a depot",
         NONE: "None found"}
EVERY = frozenset(range(7))
NIGHTS = 3                              # days either side of a date played with it: units stand over a weekend


@dataclass
class Suggestion:
    """What a diagram's next-day working should be. `ticked`: certain enough to be put in unasked."""
    row: Diagram
    kind: str
    was: str
    notes: List[str]
    where: str = ""                     # where it berths, in words
    why: str = ""
    cuts: List[_dt.date] = field(default_factory=list)      # the dates its next diagram changes from
    found: Dict[int, _Night] = field(default_factory=dict)  # where its unit goes on each date

    @property
    def now(self) -> str:
        return "; ".join(self.notes)

    @property
    def ticked(self) -> bool:
        return self.kind in (NEW, DETAIL)


@dataclass(frozen=True)
class _Night:
    gap: int
    key: str
    sure: bool
    fault: str
    loc: str
    road: str


def work_out(doc: Diagrams, rows: Sequence[Diagram], tick: Callable[[int, int], None] = lambda _n, _of: None
             ) -> List[Suggestion]:
    """A suggestion for each diagram whose next-day working could be put in or put right, in the file's order.
    `tick`: told how many dates are done, of how many (it may end the work by raising)."""
    nights = _nights(doc, rows, tick)
    out = []
    for d in rows:
        got = _suggest(doc, d, nights.get(d.n, {}))
        if got is not None:
            out.append(got)
    return out


def _nights(doc: Diagrams, rows: Sequence[Diagram], tick: Callable[[int, int], None]) -> Dict[int, Dict[int, _Night]]:
    """{diagram: {date's bit: where its unit goes the next day it runs}}."""
    from rstools.berthing import nextday as N
    from rstools.berthing.stays import one_date
    from rstools.berthing.xmlread import platform
    x = replaced(doc.xml, doc.rows)
    trains = {(0, key): t for key, t in x.trains.items()}
    places = N.Places()
    N.add_signals(places, [x])
    ends = N.guess_ends(N.events(N.chosen([x])[0], trains, places, platform), {}, places, None)
    on: Dict[int, Dict[str, Diagram]] = defaultdict(dict)       # {date: its diagrams}, an STP one before an LTP one
    for d in sorted(doc.rows, key=lambda d: d.raw.type != "S"):
        for at in _bits(d.runs):
            on[at].setdefault(d.key, d)
    wanted = 0
    for d in rows:
        wanted |= doc.stands(d) & doc.window
    dates = list(_bits(wanted))
    played: Dict[tuple, Dict[str, _Night]] = {}                 # (most weeks are the same: each is played once)
    out: Dict[int, Dict[int, _Night]] = defaultdict(dict)
    for i, at in enumerate(dates):
        tick(i, len(dates))
        near = range(at - NIGHTS, at + NIGHTS + 1)
        same = (at % 7, tuple(tuple(d.n for d in on[day].values()) if day in on else () for day in near))
        if same not in played:
            best = {(_weekday(doc, day), key): d.unit for day in near if day in on for key, d in on[day].items()}
            best = one_date(best, list(best.values()))
            today = _weekday(doc, at)
            played[same] = {}
            for lk in N.work_out(best, trains, platform, {}, "berths", places, None, ends).links:
                if lk.day == today and (lk.next_key or lk.faults):
                    keep = lk.attune if lk.alike and lk.attune is not None else (lk.next_day, lk.next_key)
                    played[same][lk.key] = _Night((keep[0] - lk.day) % 7 or 7, keep[1], lk.sure and bool(lk.road),
                                                  lk.faults[0] if lk.faults else "", lk.loc, lk.road)
        for key, night in played[same].items():
            here = on[at].get(key)
            if here is not None:
                out[here.n][at] = night
    tick(len(dates), len(dates))
    return out


def _bits(runs: int):
    while runs:
        low = runs & -runs
        yield low.bit_length() - 1
        runs ^= low


def _weekday(doc: Diagrams, at: int) -> int:
    return doc.date_at(at).weekday()


def _suggest(doc: Diagrams, d: Diagram, nights: Dict[int, _Night]) -> Optional[Suggestion]:
    """What to put on a diagram, from where its unit goes on each of its dates."""
    if d.raw.fleet == "MAINT" or not d.unit.moves or not doc.stands(d) & doc.window:
        return None
    was = d.shown("next", doc.places)
    found = _settled(doc, {at: n for at, n in nights.items()
                           if n.key and any(doc.stands(t) >> (at + n.gap) & 1 for t in doc.versions(n.key))})
    if not found:
        if d.said:
            return None                                         # (nothing better than the note it has)
        fault = next((n.fault for n in nights.values() if n.fault), "")
        return Suggestion(d, NONE, was, [], doc.place(d.ends_at),
                          fault or "No unit leaves there after it that is not taken already.")
    notes = _notes(doc, d, found)
    said = [note.text for note in d.said]
    if _same(notes, said):
        return None
    some = next(iter(found.values()))
    where = _where(doc, some)
    fault = next((n.fault for n in found.values() if n.fault), "")
    sure = all(n.sure for n in found.values()) and not fault
    aims = {(doc.date_at(at).weekday(), n.gap, n.key) for at, n in found.items()}
    said_aims = {(day, gap, note.key) for day, note, gap in d.followed()}
    cuts = _changes(doc, found)
    why = ""
    if cuts:
        why = (f"Its next diagram changes on {', '.join(f'{c:%d/%m/%Y}' for c in cuts[:3])}"
               + (f" and {plural(len(cuts) - 3, 'other date')}" if len(cuts) > 3 else "")
               + ": split it there for one number each.")
    wider = d.runs & ~doc.window
    if wider:
        only = f"The file is for {doc.first:%d/%m/%Y} to {doc.last:%d/%m/%Y} only, and it runs on other dates too."
        why = f"{why} {only}".strip()
    if d.said:
        named = {(day, gap, key) for day, gap, key in said_aims if (day, gap) in {a[:2] for a in aims}}
        if named == aims and not wider:
            return Suggestion(d, DETAIL, was, notes, where, why, cuts, found)
        wrong = sorted(at for at, n in found.items() if (doc.date_at(at).weekday(), n.gap, n.key) not in said_aims)
        words = f"On {plural(len(wrong), 'date')} from {doc.date_at(wrong[0]):%d/%m/%Y}." if wrong else ""
        why = " ".join(filter(None, (words, _doubt(some, sure, fault), why)))
        return Suggestion(d, DIFFERS, was, notes, where, why, cuts, found)
    from rstools.statspack.units import depot_road
    kind = DEPOT if depot_road(d.ends_at) else NEW if sure and len(cuts) < 2 and not wider else UNSURE
    return Suggestion(d, kind, was, notes, where, " ".join(filter(None, (_doubt(some, sure, fault), why))), cuts,
                      found)


def _settled(doc: Diagrams, found: Dict[int, _Night]) -> Dict[int, _Night]:
    """Without the timetable's first and last few dates where a weekday has others: which units stand there from
    before it, or leave after it, is not in the file."""
    first, last = doc.bit_of(doc.first) + NIGHTS, doc.bit_of(doc.last) - NIGHTS
    inside = {at % 7 for at in found if first <= at <= last}
    return {at: n for at, n in found.items() if first <= at <= last or at % 7 not in inside}


def _doubt(night: _Night, sure: bool, fault: str) -> str:
    if sure:
        return ""
    return fault or ("The XML does not say which road it berths on." if not night.road else
                     "Which end of the road units leave by is not known, so their order is not certain.")


def _where(doc: Diagrams, night: _Night) -> str:
    from rstools.berthing.nextday import road_words
    name = doc.place(night.loc)
    return f"{name}, {road_words(night.road, name)}" if night.road else name


def _changes(doc: Diagrams, found: Dict[int, _Night]) -> List[_dt.date]:
    """The dates from which a weekday's next diagram is another one for good (not for one date only and back)."""
    out: Set[int] = set()
    by_day: Dict[int, List[Tuple[int, str]]] = defaultdict(list)
    for at in sorted(found):
        by_day[doc.date_at(at).weekday()].append((at, found[at].key))
    for some in by_day.values():
        out |= {at for (_a, was), (at, now) in zip(some, some[1:]) if was != now}
    first: List[int] = []
    for at in sorted(out):                                      # (days of one week that change together: its first)
        if not first or at - first[-1] >= 7:
            first.append(at)
    return [doc.date_at(at) for at in first]


def _notes(doc: Diagrams, d: Diagram, found: Dict[int, _Night]) -> List[str]:
    """The notes for where a unit goes: one for each diagram, with every day it is for; those of the weekdays nothing
    was found for are left as they are."""
    heads: Dict[Tuple[str, str, str], Set[int]] = {}
    seen: Set[int] = set()
    for at, n in sorted(found.items()):
        t = next(t for t in doc.versions(n.key) if doc.stands(t) >> (at + n.gap) & 1)
        time, place = doc.leaving(t, 1 << (at + n.gap))
        day = doc.date_at(at).weekday()
        seen.add(day)
        heads.setdefault((n.key, time, place), set()).add((day + n.gap) % 7)
    out = [note_text(key, time, days, place) for (key, time, place), days in heads.items()]
    for day, note, _gap in d.followed():
        if day not in seen and note.text not in out:
            out.append(note.text)
    return out


def _same(a: Sequence[str], b: Sequence[str]) -> bool:
    """Whether two sets of notes say the same, however their day codes are written."""
    def said(texts: Sequence[str]) -> Set[tuple]:
        read: List[Tuple[str, Optional[Note]]] = [(t, read_note(t)) for t in texts]
        return {(n.key, n.time.replace("+", ":").zfill(5), frozenset(n.days), n.place) if n else (t,) for t, n in read}
    return said(a) == said(b)


def apply(doc: Diagrams, chosen: Sequence[Suggestion], split: bool = False) -> Step:
    """The suggestions chosen put on their diagrams. `split`: one whose next diagram changes part way is made into a
    version for each part, with its own number."""
    from .versions import parts, put_apart
    made = Made()
    for s in chosen:
        if not s.notes:
            continue
        cuts = [c for c in s.cuts if c > doc.spread[0]]
        pieces = [r for a, b in parts(doc, cuts) if (r := s.row.runs & doc.bits(EVERY, a, b))] if split and cuts else []
        if len(pieces) < 2:
            made.put[s.row.n] = [doc.with_next(s.row, s.notes)]
            continue
        made.put[s.row.n] = [doc.with_next(v, _notes(doc, v, {at: n for at, n in s.found.items() if v.runs >> at & 1}))
                             for v in put_apart(doc, s.row, pieces)]
    return doc.commit(f"Next-day numbers for {plural(len(made.put), 'diagram')}", made)
