"""An Attune diagram XML open for editing: its unit diagrams, the changes made (each can be undone), what to look at
before saving, and the copy saved.

The file opened is only read. A diagram changed has only the parts asked for rewritten (rstools.xmledit.blocks), and
what follows from them: the units coupled to it list it as it now is, and next-day notes that name it follow its number.
Attune lists a coupled unit once for every version of it that shares the move and a date, and so does the copy. The
trains and locations are never changed. A saved copy is read back and compared with what is on screen."""
from __future__ import annotations

import datetime as _dt
import os
import re
import xml.etree.ElementTree as ET
from collections import Counter, defaultdict
from dataclasses import dataclass, field, replace
from functools import cached_property
from typing import AbstractSet, Dict, FrozenSet, Iterable, List, Mapping, Optional, Sequence, Set, Tuple

from rstools import clock
from rstools.attune_xml import RawDiagram, RawTrain, records
from rstools.berthing.stays import _NOTE
from rstools.berthing.xmlread import BerthingError, BerthXML, TrainVersion, UnitDiagram, diagram_of, from_records
from rstools.naming import plural
from rstools.rsid import days_words
from rstools.vptedit.doc import (NOT_FOR, Batch, Book, Change, Document, EditError, Field, typed_date,
                                 typed_days)

from . import blocks
from .nexttrain import NextTrains, followed

FIELDS: Tuple[Field, ...] = (
    Field("number", "Diagram", kind="number", pattern=r"([A-Z]{1,4})?\s*(\d{1,5}[A-Z]?)",
          hint="a number, with or without its depot, e.g. 19 or BI19"),
    Field("unit", "Unit type", pattern=r"[A-Z0-9][A-Z0-9/ -]{0,11}", hint="a unit type, e.g. 377/4"),
    Field("days", "Days", kind="days"),
    Field("first", "From", kind="date"),
    Field("last", "To", kind="date"),
    Field("period", "Period", edit=False),
    Field("origin", "Starts at", kind="place", edit=False),
    Field("dep", "Starts", kind="time", edit=False),
    Field("dest", "Ends at", kind="place", edit=False),
    Field("arr", "Ends", kind="time", edit=False),
    Field("trains", "Trains", edit=False),
    Field("next", "Next day", hint="a diagram number, or a whole note such as BI19 05+00WO (F)"),
    Field("notes", "Notes", hint="any words, with ; between two notes"),
    Field("plan", "Plan", edit=False),
)
BY_KEY = {f.key: f for f in FIELDS}
ALONE = "Runs alone"

Way = Tuple[str, str, str, Optional[int]]        # a move: its train version, where from, where to, when it leaves


def mask_of(days: Iterable[int]) -> str:
    """Attune's daysrun for some weekdays (days.days_of_mask reads it back)."""
    on = set(days)
    return "N" + "".join("Y" if d in on else "N" for d in (6, 0, 1, 2, 3, 4, 5)) + "N"


@dataclass(frozen=True)
class Note:
    """A next-day note: the diagram a unit works next, when it leaves, on which days and where in its train."""
    text: str
    key: str
    time: str                           # '05+00', as written
    code: str
    place: str                          # F, M, R or ''
    more: str = ""                      # any words after it

    @property
    def days(self) -> Set[int]:
        from rstools.days import days_of_code
        return days_of_code(self.code) if self.code else set()

    def after(self, day: int) -> int:
        """How many days after a diagram of weekday `day` it is worked."""
        days = self.days or {(day + 1) % 7}
        return next(g for g in range(1, 8) if (day + g) % 7 in days)


def same_time(a: str, b: str) -> bool:
    """Whether two notes' times are one, however written ('05+00', '5:00')."""
    one, two = (t.replace("+", ":").replace(".", ":").zfill(5) for t in (a, b))
    return one == two


def note_text(key: str, time: str, days: Iterable[int], place: str, more: str = "") -> str:
    """A next-day note as Attune writes it: 'BI19 05+00WO (F)', with no days when it is for every day."""
    on = set(days)
    return f"{key} {time}{days_words(on) if len(on) < 7 else ''}" + (f" ({place})" if place else "") + (
        f" {more}" if more else "")


def read_note(text: str) -> Optional[Note]:
    m = _NOTE.match(text)
    if m is None:
        return None
    time = re.search(r"\d{1,2}[:+.]\d{2}", text[m.end(2):])
    return Note(text, m.group(1) + m.group(2), time.group(0) if time else "", m.group(5), m.group(6) or "",
                text[m.end():].strip())


class Diagram:
    """One version of a unit diagram: its text in the file and what it says. Never changed: an edit makes another."""

    def __init__(self, doc: Diagrams, n: int, text: str, raw: Optional[RawDiagram] = None) -> None:
        self.doc, self.n, self.text = doc, n, text
        self.raw = raw if raw is not None else blocks.read(text)
        self.key = self.raw.key

    @cached_property
    def unit(self) -> UnitDiagram:
        """It as the berthing chart and the merge check read it."""
        return diagram_of(self.raw)

    @cached_property
    def days(self) -> FrozenSet[int]:
        return frozenset(self.unit.days)

    @cached_property
    def dates(self) -> Tuple[Optional[_dt.date], Optional[_dt.date]]:
        return _iso(self.raw.start) or self.doc.first, _iso(self.raw.end) or self.doc.last

    @cached_property
    def runs(self) -> int:
        """The dates it runs, a bit for each from the timetable's first."""
        return self.doc.bits(self.days, *self.dates)

    @cached_property
    def ways(self) -> Tuple[Way, ...]:
        return tuple((m.key, m.origin, m.dest, m.dep) for m in self.raw.moves)

    @cached_property
    def said(self) -> Tuple[Note, ...]:
        """Its next-day notes."""
        return tuple(note for t in self.raw.static_notes if (note := read_note(t)) is not None)

    @property
    def others(self) -> List[str]:
        """Its other notes."""
        return [t for t in self.raw.static_notes if _NOTE.match(t) is None]

    @property
    def ends_at(self) -> str:
        return self.unit.moves[-1].dest if self.unit.moves else self.raw.static_loc

    @property
    def starts_at(self) -> str:
        return self.unit.moves[0].origin if self.unit.moves else self.raw.static_loc

    @property
    def leaves(self) -> Optional[int]:
        return self.unit.moves[0].dep if self.unit.moves else None

    @property
    def back(self) -> Optional[int]:
        return self.unit.moves[-1].arr if self.unit.moves else None

    def followed(self) -> List[Tuple[int, Note, int]]:
        """(weekday, note, days later) for each day it runs."""
        return followed(self.days, self.said)

    def secs(self, key: str) -> Optional[int]:
        return self.leaves if key == "dep" else self.back

    def __getitem__(self, key: str) -> str:
        """A detail as it sorts and is searched."""
        f = BY_KEY[key]
        if f.kind == "date":
            day = self.dates[0 if key == "first" else 1]
            return f"{day:%Y%m%d}" if day else ""
        if f.kind == "time":
            secs = self.secs(key)
            return "" if secs is None else str(secs)
        if f.kind == "place":
            return self.starts_at if key == "origin" else self.ends_at
        return self.shown(key, {})

    def shown(self, key: str, places: Mapping[str, str]) -> str:
        """A detail as the window and the workbook write it."""
        if key == "number":
            return self.key
        if key == "unit":
            return self.raw.fleet
        if key == "days":
            return days_words(self.days)
        if key in ("first", "last"):
            day = self.dates[0 if key == "first" else 1]
            return f"{day:%d/%m/%Y}" if day else ""
        if key == "period":
            return self.doc.period_of(self)
        if key in ("origin", "dest"):
            return places.get(self[key], self[key])
        if key in ("dep", "arr"):
            return clock.clock_half(self.secs(key))
        if key == "trains":
            return str(len({m.key for m in self.raw.moves}))
        if key == "next":
            return "; ".join(note.text for note in self.said)
        return "; ".join(self.others) if key == "notes" else self.raw.type

    def work(self) -> List[Tuple[str, ...]]:
        """Its trains and what it does where it stands, in order, as the page lists them: train or activity, from,
        departs, to, arrives, the units on the train."""
        raw, place = self.raw, self.doc.place
        out: List[Tuple[str, ...]] = []
        at = 0
        for i in range(len(raw.moves) + 1):
            while at < len(raw.stops) and raw.stop_after[at] <= i:
                loc, _secs, ids = raw.stops[at]
                said = [t.title() if t.isupper() else t for t in ids] + [t for n, t in raw.texts if n == at]
                out += [(words, place(loc), "", "", "", "") for words in said]
                at += 1
            if i < len(raw.moves):
                m = raw.moves[i]
                out.append((m.train, place(m.origin), clock.clock_half(m.dep), place(m.dest), clock.clock_half(m.arr),
                            _units(m.coupled) if m.coupled else ""))
        return out

    def dates_words(self) -> str:
        """'TO 18/05/2027 to 24/08/2027'."""
        return f"{self.shown('days', {})} {self.shown('first', {})} to {self.shown('last', {})}"

    def locations(self, through: bool) -> List[str]:
        """Where its trains stop while it works them, or every location they pass as well."""
        out: List[str] = []
        for m in self.raw.moves:
            train = self.doc.xml.trains.get(m.key)
            calls = train.calls if train is not None else []
            on = [c.loc for c in calls if (m.dep is None or c.dep is None or c.dep >= m.dep)
                  and (m.arr is None or c.arr is None or c.arr <= m.arr) and (through or c.stops)]
            out += [m.origin, *on, m.dest]
        return out


_NOT_XML = re.compile("[^\t\n\r\x20-\ud7ff\ue000-\ufffd\U00010000-\U0010ffff]")       # (what a paste can bring)


def _iso(text: str) -> Optional[_dt.date]:
    from rstools.datesplit import parse
    return parse(text)


def once(names: Iterable[str]) -> List[str]:
    return list(dict.fromkeys(names))


@dataclass
class Step(Batch):
    """An action: every diagram before it and after it."""
    before: List[Diagram] = field(default_factory=list)
    after: List[Diagram] = field(default_factory=list)


@dataclass
class Made:
    """What an action makes of the diagrams: {diagram: what stands in its place} (none: it is taken out), and which
    diagram took over one taken out."""
    put: Dict[int, List[Diagram]] = field(default_factory=dict)
    into: Dict[int, int] = field(default_factory=dict)


class Diagrams(Document):
    """The unit diagrams of an Attune XML, open for editing."""
    noun, ext = "diagram", ".xml"
    fields = FIELDS
    where = (("calls", "Trains call at"), ("through", "Trains run through"))
    book = Book(("Diagram", "Unit type", "Plan", "Days", "From", "To", "Period", "Starts at", "Leaves", "Ends at"),
                (10, 10, 7, 9, 11, 11, 24, 24, 9, 24), (5, 6),
                "Diagrams changed whose number is on two diagrams on one date, whose dates or next-day working do not "
                "fit, or whose trains do not run on their dates.",
                "The trains and locations in the XML are as they were. How Attune takes an edited XML has not been "
                "checked: import it into a copy of the timetable first.",
                "Each diagram is saved whole, with all its own days and dates, and every train and location is in the "
                "copy. How Attune treats diagrams that are not in the file has not been checked.",
                "{} added, taken out, renumbered or given other days or dates. How Attune matches these to the "
                "diagrams it has is not known, so look for old versions left beside the new ones after the import.",
                ("number", "days", "first", "last"))

    def __init__(self, path: str) -> None:
        super().__init__()
        from rstools import safexml
        from rstools.errors import own_words
        from rstools.fsutil import long_path
        self.path, self.name = path, os.path.basename(path)
        try:
            safexml.check_file(long_path(path))
            with open(long_path(path), "rb") as fh:
                data = fh.read()
            self._text, self._encoding = blocks.decode(data)
            got = list(records(path))
            self.xml: BerthXML = from_records(path, got)
        except (ET.ParseError, UnicodeError, LookupError) as exc:
            raise EditError(f"'{self.name}' could not be read as an Attune XML. Export it from Attune again. ({exc})")
        except Exception as exc:
            if not isinstance(exc, own_words()):
                raise
            raise EditError(str(exc))
        self._top, texts, self._end = blocks.cut(self._text)
        raws = [item for _kind, item in got if isinstance(item, RawDiagram)]
        if len(texts) != len(raws) or blocks.encode(self._text, self._encoding) != data:
            raise EditError(f"'{self.name}' is not laid out as Attune writes a diagram XML, so it cannot be edited "
                            "safely. Export it from Attune again.")
        self.places = self.xml.locations
        dates = [d for d in (_iso(t) for r in raws for t in (r.start, r.end)) if d]
        self.first = _iso(self.xml.start) or min(dates, default=_dt.date(2000, 1, 3))
        self.last = _iso(self.xml.end) or max(dates, default=self.first + _dt.timedelta(6))    # (no dates: one week)
        # an STP week's export is dated that week, with diagrams in it that run for the whole timetable
        self.spread = (min([self.first, *dates]), max([self.last, *dates]))
        self._zero = self.spread[0].toordinal() - 7
        self._bits: Dict[Tuple[FrozenSet[int], Optional[_dt.date], Optional[_dt.date]], int] = {}
        self._rows: List[Diagram] = [Diagram(self, n, text, raw)
                                    for n, (text, raw) in enumerate(zip(texts, raws), 1)]
        self.file: Dict[int, Diagram] = {d.n: d for d in self.rows}
        self._known: Dict[int, Diagram] = dict(self.file)          # (every diagram there has been, the latest of each)
        self._count = len(self.rows)
        self._periods: Dict[Tuple, str] = {}

    # ------------------------------------------------------------------------------------------------- dates
    def bits(self, days: AbstractSet[int], first: Optional[_dt.date], last: Optional[_dt.date]) -> int:
        """The dates some weekdays fall on between two dates, a bit each."""
        key = (frozenset(days), first, last)
        got = self._bits.get(key)
        if got is None:
            got = 0
            if first is not None and last is not None:
                for at in range(max(first.toordinal(), self._zero), min(last.toordinal(), self._zero + 1500) + 1):
                    if (at - 1) % 7 in days:
                        got |= 1 << (at - self._zero)
            self._bits[key] = got
        return got

    def dates_of(self, runs: int) -> List[_dt.date]:
        return [self.date_at(i) for i in range(runs.bit_length()) if runs >> i & 1]

    def date_at(self, bit: int) -> _dt.date:
        return _dt.date.fromordinal(self._zero + bit)

    def bit_of(self, day: _dt.date) -> int:
        return day.toordinal() - self._zero

    def span_of(self, runs: int) -> Tuple[_dt.date, _dt.date]:
        return (_dt.date.fromordinal(self._zero + (runs & -runs).bit_length() - 1),
                _dt.date.fromordinal(self._zero + runs.bit_length() - 1))

    @cached_property
    def window(self) -> int:
        """Every date the file is for: outside it, what else runs is not all in the file."""
        return self.bits(frozenset(range(7)), self.first, self.last)

    def on(self, day: int) -> int:
        """Every date that is this weekday."""
        return self.bits({day}, _dt.date.fromordinal(self._zero), _dt.date.fromordinal(self._zero + 1500))

    @cached_property
    def spans(self) -> List:
        """The timetable's periods, named (merges.Periods), as the file opened has them."""
        from rstools.statspack.merges import Periods
        self._named = Periods(self.xml)
        return self._named.spans

    def period_of(self, d: Diagram) -> str:
        from rstools.statspack.merges import WHOLE
        if len(self.spans) < 2:
            return WHOLE
        key = (d.raw.type, d.raw.start, d.raw.end, d.raw.days_mask)
        if key not in self._periods:
            self._periods[key] = self._named.of([d.unit])
        return self._periods[key]

    @property
    def rows(self) -> List[Diagram]:
        return self._rows

    def about(self, d: Diagram) -> List:
        first, last = d.dates
        return [d.key, d.raw.fleet, d.raw.type, d.shown("days", self.places), first, last, self.period_of(d),
                d.shown("origin", self.places), d.shown("dep", self.places), d.shown("dest", self.places)]

    def problems(self) -> List[Tuple[Diagram, str]]:
        """What to look at before the copy goes to Attune, for the diagrams changed and those they work with."""
        from .checks import problems
        return problems(self, {c.train for c in self.changes()})

    def row(self, n: int) -> Diagram:
        """A diagram by its number in the file, one taken out included."""
        return self._known[n]

    def row_name(self, n: int) -> str:
        return self._known[n].key

    # ------------------------------------------------------------------------------------------------- the changes
    def _turn(self, batch: Step, back: bool) -> None:
        self._rows = batch.before if back else batch.after
        self._known.update((d.n, d) for d in self._rows)

    def new(self, d: Diagram) -> Diagram:
        """Another diagram the same as this one."""
        self._count += 1
        return Diagram(self, self._count, d.text, d.raw)

    def again(self, d: Diagram, text: str, **read) -> Diagram:
        """The same diagram with other text. `read`: what of its RawDiagram that changes, where that is known, as
        reading the text again takes most of a big change's time (a saved copy is read back and compared)."""
        if text == d.text:
            return d
        return Diagram(self, d.n, text, replace(d.raw, **read) if read else None)

    def commit(self, label: str, made: Made) -> Step:
        """An action done: the diagrams it made put in place, and what follows from them."""
        before = self.rows
        after = [x for d in before for x in made.put.get(d.n, (d,))]
        after = _follow(self, before, after, made)
        step = Step(label, self.differences({d.n: d for d in before}, after), before, after)
        if step.changes:
            self._turn(step, back=False)
            self.done.append(step)
            self.undone.clear()
        return step

    def changes(self) -> List[Change]:
        return self.differences(self.file, self.rows) if self.done else []

    def differences(self, before: Mapping[int, Diagram], after: Sequence[Diagram]) -> List[Change]:
        """What differs between two states of the diagrams, in their order; one taken out comes where it was."""
        have = {d.n for d in after}
        gone = [d for d in before.values() if d.n not in have]
        out: List[Tuple[int, List[Change]]] = []
        for d in after:
            was = before.get(d.n)
            if was is None:
                self._known[d.n] = d
                out.append((d.n, [Change(d.n, "", "Version added", "", d.dates_words(), [])]))
            elif was.text != d.text:
                out.append((d.n, _apart(was, d)))
        for d in gone:
            out.append((d.n, [Change(d.n, "", "Version taken out", d.dates_words(), "", [])]))
        order = {d.n: i for i, d in enumerate(after)}
        last = {d.key: i for i, d in enumerate(after)}
        out.sort(key=lambda row: (order.get(row[0], last.get(self._known[row[0]].key, len(after))), row[0]))
        return [c for _n, some in out for c in some]

    # ------------------------------------------------------------------------------------------- a diagram's details
    def set_field(self, rows: Sequence[Diagram], key: str, text: str, label: str = "") -> Step:
        """The detail `key` of each diagram as typed."""
        f = BY_KEY[key]
        return self.set_each([(d, key, text) for d in rows], label or f"{f.name} set to {text.strip() or 'blank'}")

    def set_each(self, texts: Sequence[Tuple[Diagram, str, str]], label: str) -> Step:
        """(diagram, detail, text) rows, each set as typed, as one action (a paste, a fill), all or nothing."""
        now: Dict[int, Diagram] = {d.n: d for d in self.rows}
        made = Made()
        for d, key, text in texts:
            f = BY_KEY[key]
            if not f.edit:
                raise EditError(f"{f.name} cannot be typed here: it comes from the diagram's work. Nothing was "
                                "changed.")
            try:
                new = self._typed(now[d.n], f, _NOT_XML.sub(" ", text).strip())
            except EditError as exc:
                raise EditError(f"{d.key}: {exc} Nothing was changed.") from None
            if new is not now[d.n]:
                now[d.n] = new
                made.put[d.n] = [new]
        return self.commit(label, made)

    def replace(self, rows: Sequence[Diagram], key: str, find: str, put: str) -> Step:
        """`find` changed to `put` wherever it is in the detail of each diagram."""
        f = BY_KEY[key]
        find, put = find.strip(), put.strip()
        if not find:
            raise EditError("Type what to find.")
        spot = re.compile(re.escape(find), re.IGNORECASE)
        return self.set_each([(d, key, spot.sub(lambda _m: put, was)) for d in rows
                              if spot.search(was := d.shown(key, self.places))],
                             f"{f.name}: {find} replaced with {put or 'nothing'}")

    def _typed(self, d: Diagram, f: Field, text: str) -> Diagram:
        if f.kind == "days":
            return self.dated(d, typed_days(text), *d.dates)
        if f.kind == "date":
            day = typed_date(text)
            first, last = d.dates
            return self.dated(d, d.days, *((day, last) if f.key == "first" else (first, day)))
        if f.key == "next":
            return self.with_next(d, self.next_typed(d, text))
        if f.key == "notes":
            return self.with_others(d, [t for part in text.split(";") if (t := part.strip())])
        text = text.upper()
        m = re.fullmatch(f.pattern, text)
        if m is None:
            raise EditError(NOT_FOR.format(text, f.words, f.hint))
        if f.key == "unit":
            return self.again(d, blocks.with_unit(d.text, text))
        return self.numbered(d, (m.group(1) or d.raw.depot) + m.group(2))

    def numbered(self, d: Diagram, key: str) -> Diagram:
        """A diagram with another number (and depot, when that differs)."""
        m = re.fullmatch(r"([A-Z]*)(\d+[A-Z]?)", key)
        if m is None:
            raise EditError(f"'{key}' is not a diagram number.")
        whole = d.raw.number[:1].isalpha()                       # (an export that names it whole, 'BI7')
        text = blocks.with_attrs(d.text, id=key if whole else m.group(2))
        return self.again(d, blocks.with_depot(text, m.group(1)) if m.group(1) != d.raw.depot else text)

    def dated(self, d: Diagram, days: AbstractSet[int], first: Optional[_dt.date], last: Optional[_dt.date]
              ) -> Diagram:
        """A diagram on other days or dates. Attune's dates are the first and last a diagram runs, so they are moved
        in to those."""
        from rstools.fsutil import DATES_WRONG_WAY
        if first is not None and last is not None and first > last:
            raise EditError(DATES_WRONG_WAY)
        for day in filter(None, (first, last)):
            if not self._zero <= day.toordinal() <= self._zero + 1500:
                raise EditError(f"{day:%d/%m/%Y} is too far outside the timetable's dates ({self.spread[0]:%d/%m/%Y} "
                                f"to {self.spread[1]:%d/%m/%Y}).")
        runs = self.bits(days, first, last)
        if not runs:
            raise EditError("it would run on no day: none of its days falls within its dates.")
        return self.on_dates(d, runs)

    def on_dates(self, d: Diagram, runs: int) -> Diagram:
        """The diagram on these dates (all of its weekdays between the first and the last)."""
        first, last = self.span_of(runs)
        days = {day for day in range(7) if runs & self.on(day)}
        assert self.bits(days, first, last) == runs
        mask, start, end = mask_of(days), first.isoformat(), last.isoformat()
        return self.again(d, blocks.with_attrs(d.text, daysrun=mask, startdate=start, enddate=end),
                          days_mask=mask, start=start, end=end)

    # ------------------------------------------------------------------------------------------------- its notes
    def with_next(self, d: Diagram, notes: Sequence[str]) -> Diagram:
        """The diagram with these next-day notes in place of its own; one put in takes the place of 'Stabld'."""
        if list(notes) == [note.text for note in d.said]:
            return d
        left = list(notes)
        swap = not d.said and bool(notes)

        def change(_i: int, text: str) -> Optional[str]:
            if _NOTE.match(text) or (swap and left == list(notes) and text.strip().casefold() == STABLED):
                return left.pop(0) if left else None
            return text
        return self.again(d, self._added(d, blocks.with_notes(d.text, change), left))

    def with_others(self, d: Diagram, notes: Sequence[str]) -> Diagram:
        """The diagram with these notes in place of its others (its next-day notes left)."""
        left = list(notes)

        def change(_i: int, text: str) -> Optional[str]:
            if _NOTE.match(text):
                return text
            return left.pop(0) if left else None
        return self.again(d, self._added(d, blocks.with_notes(d.text, change), left))

    def _added(self, d: Diagram, text: str, notes: Sequence[str]) -> str:
        if not notes:
            return text
        when = d.back
        return blocks.with_added(text, notes, d.ends_at, "00:00:00" if when is None else
                                 "{:02d}:{:02d}:{:02d}".format(when // 3600 % 24, when // 60 % 60, when % 60))

    def next_typed(self, d: Diagram, text: str) -> List[str]:
        """What was typed as a next-day working: whole notes as they are, a number alone as its note."""
        out: List[str] = []
        for part in filter(None, (p.strip() for p in text.split(";"))):
            alone = re.fullmatch(BY_KEY["number"].pattern, part.upper())
            if alone is not None:
                out += self.notes_to(d, (alone.group(1) or d.raw.depot) + alone.group(2))
            elif read_note(part) is None:
                raise EditError(NOT_FOR.format(part, "next day", BY_KEY["next"].hint))
            else:
                out.append(part)
        return out

    def versions(self, key: str) -> List[Diagram]:
        return self._by_key().get(key, [])

    def _by_key(self) -> Dict[str, List[Diagram]]:
        at = getattr(self, "_keyed", None)
        if at is None or at[0] is not self.rows:
            out: Dict[str, List[Diagram]] = defaultdict(list)
            for d in self.rows:
                out[d.key].append(d)
            at = self._keyed = (self.rows, dict(out))
        return at[1]

    @property
    def nexts(self) -> NextTrains:
        """The trains the next-day notes lead to, as the diagrams are now."""
        at = getattr(self, "_nexts", None)
        if at is None or at[0] is not self.rows:
            at = self._nexts = (self.rows, NextTrains([d.unit for d in self.rows], self.xml.start, self.xml.end))
        return at[1]

    def stands(self, d: Diagram) -> int:
        """The dates a diagram is the one worked: an LTP one gives way to an STP one of its number."""
        over = 0
        if d.raw.type != "S":
            for t in self.versions(d.key):
                over |= t.runs if t.raw.type == "S" else 0
        return d.runs & ~over

    def notes_to(self, d: Diagram, key: str) -> List[str]:
        """The notes that send a diagram's unit to `key`, the next day it runs: when it leaves, its days and the unit's
        place in the train come from that diagram. More than one where it leaves differently on some dates."""
        heads: Dict[Tuple[str, str], Set[int]] = {}
        for day in sorted(d.days):
            runs = d.runs & self.on(day)
            for gap in range(1, 8):
                found = [t for t in self.versions(key) if t.runs & runs << gap and t.raw.type == d.raw.type] or \
                        [t for t in self.versions(key) if t.runs & runs << gap]
                for t in found:
                    heads.setdefault(self.leaving(t, runs << gap), set()).add((day + gap) % 7)
                if found:
                    break
        if not heads:
            raise EditError(f"{key} does not run in the week after it.")
        return [note_text(key, time, days, place) for (time, place), days in heads.items()]

    def leaving(self, d: Diagram, runs: int) -> Tuple[str, str]:
        """When a diagram's unit leaves on these dates, as a note writes it ('05+00', a passenger train '05:00'), and
        its place in the train."""
        from rstools.statspack.trent import is_empty_headcode
        if not d.unit.moves:
            return "00+00", ""
        first = d.unit.moves[0]
        time = "{:02d}{}{:02d}".format(first.dep // 3600 % 24, "+" if is_empty_headcode(first.train) else ":",
                                       first.dep // 60 % 60)
        units = self.formation(d, 0, runs)
        at = units.index(d.key) if d.key in units else 0
        return time, "" if len(units) < 2 else "F" if at == 0 else "R" if at == len(units) - 1 else "M"

    def formation(self, d: Diagram, move: int, runs: int) -> List[str]:
        """The units on one of its timed moves on these dates, front first."""
        m = d.unit.moves[move]
        way = (m.key, m.origin, m.dest)
        names = once(m.coupled)
        if len(names) < 2:
            return names
        return [k for k in names if k == d.key or any(
            t.runs & runs and any(w[:3] == way for w in t.ways) for t in self.versions(k))] or names

    # ------------------------------------------------------------------------------------------------- saving
    def text_of(self, rows: Sequence[Diagram]) -> str:
        return self._top + "".join(d.text for d in rows) + self._end

    def save(self, dst: str, only: Optional[AbstractSet[int]] = None) -> None:
        """Save a copy with every change to the new file `dst`, read it back and check it. `only`: these diagrams (by
        their number) and no others; the trains and locations all go in."""
        from rstools.fsutil import atomic_new_path
        rows = self.rows if only is None else [d for d in self.rows if d.n in only]
        with atomic_new_path(dst) as tmp, open(tmp, "wb") as fh:
            fh.write(blocks.encode(self.text_of(rows), self._encoding))
        wrong = self._differs(dst, rows)
        if wrong:
            os.remove(dst)
            raise EditError(f"The copy did not read back as it should at {wrong}, so it was not kept.")
        if only is None or not {c.train for c in self.changes()} - only:
            self._saved = tuple(self.done)

    def _differs(self, path: str, rows: Sequence[Diagram]) -> str:
        """The first of the diagrams that the file at `path` does not give as held ('' for none)."""
        try:
            got = list(records(path))
        except ET.ParseError:
            return "its layout"
        raws = [item for _kind, item in got if isinstance(item, RawDiagram)]
        if len(raws) != len(rows):
            return "its number of diagrams"
        if len({item.attrib.get("trainKey") for _kind, item in got if isinstance(item, RawTrain) and item.legs}
               ) != len(self.xml.trains):
            return "its trains"
        return next((f"diagram {d.key}" for d, raw in zip(rows, raws) if d.raw != raw), "")


STABLED = "stabld"                      # Attune's own word where a unit has no next-day working


def _apart(was: Diagram, now: Diagram) -> List[Change]:
    """What differs between two texts of one diagram, as the planner reads it."""
    places = now.doc.places
    out = [Change(now.n, "", f.name, a, b, []) for f in FIELDS if f.edit
           if (a := was.shown(f.key, places)) != (b := now.shown(f.key, places))]
    seen: Dict[Tuple[str, str], List[str]] = {}
    for m, n in zip(was.raw.moves, now.raw.moves):
        if m.coupled != n.coupled:
            seen.setdefault((_units(m.coupled), _units(n.coupled)), []).append(n.train)
    for (x, y), trains in seen.items():
        some = once(trains)
        where = ", ".join(some[:3]) + (f" and {plural(len(some) - 3, 'other')}" if len(some) > 3 else "")
        out.append(Change(now.n, where, "Units coupled", x, y, []))
    return out or [Change(now.n, "", "Text", "As it was", "Rewritten", [])]


def _units(coupled: Sequence[str]) -> str:
    """'BI19, BI20': the units on a move, with how many versions of one it lists where that is more than one."""
    count = Counter(coupled)
    return ", ".join(k if count[k] == 1 else f"{k} ({count[k]} versions)" for k in once(coupled)) or ALONE


# ------------------------------------------------------------------------------------------ what follows from a change
def _follow(doc: Diagrams, before: Sequence[Diagram], after: List[Diagram], made: Made) -> List[Diagram]:
    """`after` with the units coupled to a diagram whose number or dates changed listing it as it is now, and the
    next-day notes that name it following its number."""
    b, a = {d.n: d for d in before}, {d.n: d for d in after}
    became = {d.n: [x.n for x in made.put[d.n]] or [made.into.get(d.n, d.n)] if d.n in made.put else [d.n]
              for d in before}
    came: Dict[int, List[int]] = defaultdict(list)          # {diagram: those it comes from, its own first}
    for old, news in became.items():
        for n in news:
            came[n].insert(0 if n == old else len(came[n]), old)

    def same(n: int) -> bool:
        x, y = b.get(n), a.get(n)
        return x is y or (x is not None and y is not None and (x.key, x.runs) == (y.key, y.runs))
    moved = [n for n in {**b, **a} if not same(n)]
    if not moved:
        return after
    touched = {way for n in moved for d in (b.get(n), a.get(n)) if d is not None for way in d.ways}
    then, now = _sharing(before, touched), _sharing(after, touched)
    renamed = {b[n].key for n in moved if n in b and {a[m].key for m in became[n] if m in a} != {b[n].key}}
    by_key: Dict[str, List[Diagram]] = defaultdict(list)
    for d in before:
        if d.key in renamed:
            by_key[d.key].append(d)
    ids: Dict[str, Tuple[str, str]] = {d.key: (d.raw.depot, d.raw.number) for d in after}
    out = []
    for d in after:
        olds = [b[n] for n in came[d.n]]
        lists: Dict[int, Sequence[str]] = {}
        for i, way in enumerate(d.ways):
            if way not in touched:
                continue
            have = [o.raw.moves[i].coupled for o in olds]
            units = _in_place(d, olds[0], have[0], then[way], now[way], became)
            if units is None:
                units = _coupled_now(d, olds[0], have, then[way], now[way], lambda n: b[came[n][0]].key)
            if units != d.raw.moves[i].coupled:
                lists[i] = units
        new = d if not lists else doc.again(
            d, blocks.with_coupled(d.text, lists, ids.__getitem__),
            moves=[m if i not in lists else replace(m, coupled=list(lists[i])) for i, m in enumerate(d.raw.moves)])
        if renamed and any(note.key in renamed for note in d.said):
            new = doc.with_next(new, _renamed(doc, d, by_key, became, a))
        out.append(new)
    return out


def _sharing(rows: Iterable[Diagram], touched: AbstractSet[Way]) -> Dict[Way, List[Diagram]]:
    out: Dict[Way, List[Diagram]] = {way: [] for way in touched}
    for d in rows:
        for way in d.ways:
            if way in out:
                out[way].append(d)
    return out


def _with(own: Diagram, rows: Sequence[Diagram]) -> List[Diagram]:
    """Those of a move's diagrams that are on it with this one: of its plan type, on a date it runs."""
    return [x for x in rows if x.runs & own.runs and x.raw.type == own.raw.type]


def _in_place(d: Diagram, old: Diagram, have: Sequence[str], then: Sequence[Diagram], now: Sequence[Diagram],
              became: Mapping[int, Sequence[int]]) -> Optional[List[str]]:
    """A move's units after a change, each where the diagram it was stood, so that two can swap numbers and keep their
    places in the train. None: the list names one that is not on the move, or one is new to it. (Attune lists some with
    fewer entries than they have versions: they keep as many.)"""
    was, wanted = _with(old, then), {x.n: x for x in _with(d, now)}
    if len(was) < 2 or Counter(have) - Counter(x.key for x in was) or {x.key for x in was} - set(have):
        return None
    left: Dict[str, List[Diagram]] = defaultdict(list)
    for x in was:
        left[x.key].append(x)
    out: List[str] = []
    for key in have:
        for n in became[left[key].pop(0).n]:
            if n in wanted:
                out.append(wanted.pop(n).key)
    if set(wanted) - {n for some in left.values() for x in some for n in became[x.n]}:
        return None
    return out if len(out) > 1 or wanted else []


def _coupled_now(d: Diagram, old: Diagram, have: Sequence[Sequence[str]], then: Sequence[Diagram],
                 now: Sequence[Diagram], was_key) -> List[str]:
    """A move's units after a change: its list (`have`: the diagram's own, then those merged into it) with each unit
    there more or fewer times by as much as its versions sharing the move and a date are. A new number stands where the
    old one did."""
    def count(own: Diagram, rows: Sequence[Diagram]) -> Counter:
        got = Counter(x.key for x in _with(own, rows))
        return got if sum(got.values()) > 1 else Counter()
    was, wanted = count(old, then), count(d, now)
    units = list(have[0])
    if was == wanted:
        return units
    if not wanted:
        return []
    if not units:                                   # (it ran alone: its own number first, as it is)
        units, was = [d.key], Counter({d.key: 1})
    for x in now:
        while was[x.key] < wanted[x.key] and x.runs & d.runs and x.raw.type == d.raw.type:
            units.insert(_spot(units, x.key, was_key(x.n), have), x.key)
            was[x.key] += 1
    for key in once(units):
        spare = was[key] - wanted[key]
        if spare > 0:
            keep = min(wanted[key], units.count(key)) if wanted[key] else 0
            keep = max(keep, units.count(key) - spare) if wanted[key] else 0
            at = [i for i, k in enumerate(units) if k == key][keep:]
            units = [k for i, k in enumerate(units) if i not in at]
    return units


def _spot(units: Sequence[str], key: str, old: str, have: Sequence[Sequence[str]]) -> int:
    """Where a unit goes in a list: after the last of its own number, or of the one it had, or where a list merged
    into this one has it, else at the end."""
    for name in (key, old):
        if name in units:
            return len(units) - list(reversed(units)).index(name)
    for other in have[1:]:
        if old in other:
            before = other[:other.index(old)]
            return max((len(units) - list(reversed(units)).index(k) for k in before if k in units), default=0)
    return len(units)


def _renamed(doc: Diagrams, d: Diagram, by_key: Mapping[str, Sequence[Diagram]], became: Mapping[int, Sequence[int]],
             after: Mapping[int, Diagram]) -> List[str]:
    """A diagram's next-day notes with each number that changed: two notes where it is now two."""
    out: List[str] = []
    dates: Dict[Note, int] = defaultdict(int)
    for day, note, gap in d.followed():
        dates[note] |= (d.runs & doc.on(day)) << gap

    def now(olds: Sequence[Diagram], runs: int) -> List[str]:
        """The numbers these have now, on the dates they run of `runs`."""
        return [after[n].key for old in olds if old.runs & runs for n in became[old.n]
                if n in after and after[n].runs & runs]
    for note in d.said:
        own = [old for old in by_key.get(note.key, ()) if old.raw.type == d.raw.type]
        rest = [old for old in by_key.get(note.key, ()) if old.raw.type != d.raw.type]
        # (an LTP diagram leads to LTP ones: an STP week is not its own plan; an STP one to what stands each day)
        runs = dates[note]
        keys = now(own, runs)
        if d.raw.type == "S":
            for old in own:
                runs &= ~old.runs
            keys += now(rest, runs)
        keys = keys or now(rest, runs)
        if not keys:                                        # (past the last date in the file: where all of them went)
            ever = once(after[n].key for old in own or rest for n in became[old.n] if n in after)
            keys = ever if len(ever) == 1 else []
        m = _NOTE.match(note.text)
        assert m is not None
        out += [note.text if key == note.key else key + note.text[m.end(2):] for key in once(keys) or [note.key]]
    return once(out)


def replaced(x: BerthXML, rows: Sequence[Diagram]) -> BerthXML:
    """The XML as the app's other tools read it, with these diagrams."""
    return replace(x, diagrams=[d.unit for d in rows if d.key and d.days])


def train_runs(doc: Diagrams, t: TrainVersion) -> int:
    return doc.bits(t.days, _iso(t.start) or doc.first, _iso(t.end) or doc.last)


__all__ = ["BY_KEY", "FIELDS", "BerthingError", "Diagram", "Diagrams", "Made", "Note", "Step", "note_text", "once",
           "replaced", "train_runs"]
