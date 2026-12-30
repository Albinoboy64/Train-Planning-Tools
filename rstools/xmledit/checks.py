"""What to look at in an XML's unit diagrams before a copy goes to Attune."""
from __future__ import annotations

from collections import defaultdict
from typing import AbstractSet, Dict, List, Optional, Tuple

from rstools.naming import plural

from .model import Diagram, Diagrams, Note, once, same_time, train_runs
from .nexttrain import words


def problems(doc: Diagrams, about: Optional[AbstractSet[int]] = None) -> List[Tuple[Diagram, str]]:
    """(diagram, what is wrong), in the file's order; `about`: these diagrams only, and those whose next-day working
    is one of them (None: every diagram)."""
    if about is not None and not about:
        return []
    by_key: Dict[str, List[Diagram]] = defaultdict(list)
    named: Dict[int, List[Tuple[Diagram, int]]] = defaultdict(list)     # {diagram: (who names it, on which dates)}
    for d in doc.rows:
        by_key[d.key].append(d)
    keys = {d.key for d in doc.rows if about is None or d.n in about}
    beside = {note.key for d in doc.rows if about is not None and d.n in about for note in d.said}
    out: Dict[int, List[str]] = defaultdict(list)
    for d in doc.rows:
        mine = about is None or d.n in about
        if mine:
            out[d.n] += _own(doc, d, by_key[d.key])
        if mine or any(note.key in keys for note in d.said):
            out[d.n] += _next(doc, d, by_key, named)
        elif any(note.key in beside for note in d.said):                # (only to see whether two work one diagram)
            _next(doc, d, by_key, named)
    for d in doc.rows:
        others = named.get(d.n, ())
        clash = next(((a, b, x & y) for i, (a, x) in enumerate(others) for b, y in others[i + 1:] if x & y), None)
        if clash is not None and (about is None or about & {d.n, clash[0].n, clash[1].n}):
            out[d.n].append(f"{clash[0].key} and {clash[1].key} both work it next on {_dates(doc, clash[2])}.")
    return [(d, text) for d in doc.rows for text in out.get(d.n, ())]


def _dates(doc: Diagrams, runs: int) -> str:
    dates = doc.dates_of(runs)
    return f"{dates[0]:%d/%m/%Y}" if len(dates) == 1 else f"{plural(len(dates), 'date')} from {dates[0]:%d/%m/%Y}"


def _own(doc: Diagrams, d: Diagram, same: List[Diagram]) -> List[str]:
    out = []
    first, last = doc.spread
    stands = doc.stands(d) & doc.window
    if not d.runs:
        out.append("It runs on no day: none of its days falls within its dates.")
    if d.runs & ~doc.bits(frozenset(range(7)), first, last):
        out.append(f"Its dates go outside the timetable's ({first:%d/%m/%Y} to {last:%d/%m/%Y}).")
    for o in same:
        if o.n > d.n and o.raw.type == d.raw.type and o.runs & d.runs:
            out.append(f"Another {d.key} runs on {_dates(doc, o.runs & d.runs)}.")
    late: Dict[str, int] = {}
    for m in d.unit.moves:
        train = doc.xml.trains.get(m.key)
        runs = 0 if train is None else train_runs(doc, train)
        left = stands & ~runs & ~(runs >> m.dep // 86400)               # (one worked after midnight: the day after's)
        if left:
            late.setdefault(m.train, left)
    if late:
        train_id, runs = next(iter(late.items()))
        who = f"{train_id} and {plural(len(late) - 1, 'other train')} do" if len(late) > 1 else f"{train_id} does"
        out.append(f"{who} not run on {_dates(doc, runs)}, when this diagram does.")
    return out


def _next(doc: Diagrams, d: Diagram, by_key: Dict[str, List[Diagram]], named: Dict[int, List[Tuple[Diagram, int]]]
          ) -> List[str]:
    """Whether its next-day notes fit the diagrams they name."""
    out: List[str] = []
    days: Dict[Note, int] = defaultdict(int)
    followed = d.followed()
    for day, note, gap in followed:
        days[note] |= (doc.stands(d) & doc.on(day)) << gap
    several = len(followed) > len(d.days)                               # (two for one day: for different dates)
    for note, wanted in days.items():
        wanted &= doc.window
        found = 0
        for t in by_key.get(note.key, ()):
            here = doc.stands(t) & wanted
            if not here:
                continue
            found |= here
            if not several:
                named[t.n].append((d, here))
            if t.raw.fleet != d.raw.fleet:
                out.append(f"Its next day is {t.key}, a {t.raw.fleet} diagram.")
            if t.unit.moves and d.unit.moves and t.starts_at != d.ends_at:
                out.append(f"It ends at {doc.place(d.ends_at)}, but its next day, {t.key}, starts at "
                           f"{doc.place(t.starts_at)}.")
            time, place = doc.leaving(t, here)
            if not same_time(time, note.time) and not (several and any(     # (right on its other dates)
                    same_time(doc.leaving(o, on)[0], note.time) for o in by_key[note.key]
                    if (on := doc.stands(o) & wanted))):
                out.append(f"Its note says {t.key} leaves at {note.time}: it leaves at {time}.")
            elif place != note.place and not several:
                out.append(f"Its note puts it {_place(note.place)} on {t.key}'s first train: it is {_place(place)}.")
        if not wanted & found and wanted:
            out.append(f"Its next day, {note.key}, does not run then.")
        elif wanted & ~found and not several:
            out.append(f"Its next day, {note.key}, does not run on {_dates(doc, wanted & ~found)}.")
    if not several:
        for note, trains in zip(d.said, doc.nexts.of(d.unit)):
            if len(trains) > 1:                             # (one number, but its diagram's work changes)
                out.append(f"Its next day, {note.key}, is not the same train each time: "
                           f"{words([trains], doc.xml.locations)}. Split it where that changes.")
    elif len({train for trains in doc.nexts.of(d.unit) for train in trains}) > 1:
        names = " or ".join(once(note.key for note in days))
        out.append(f"Its next day changes part way through its dates ({names}). Split it where that changes.")
    return once(out)


def _place(letter: str) -> str:
    return {"F": "at the front", "M": "in the middle", "R": "at the rear"}.get(letter, "on its own")
