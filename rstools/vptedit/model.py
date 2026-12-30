"""An Attune VPT export open for editing: its trains and their calls, the changes made (each can be undone), what to
look at before saving, and the copy saved.

The file opened is only read. Only the fields a planner changes are written, and the ones that repeat them (a train's
ID is in three fields, its service code in two, its first departure and last arrival are in its header and its path);
every other byte of the copy is Attune's (rstools.timetable.vptwrite). A saved copy is read back and compared, record
by record, with what is on screen."""
from __future__ import annotations

import datetime as _dt
import os
import re
from collections import defaultdict
from dataclasses import dataclass
from typing import AbstractSet, Callable, Dict, Iterable, List, Optional, Sequence, Tuple

from rstools import clock
from rstools.naming import agree, plural
from rstools.rsid import _date as read_date, days_words
from rstools.timetable import vpt
from rstools.timetable.vptwrite import FREE, Key, VptWriteError, save_records

from .doc import NOT_FOR, Batch, Book, Change, Document, EditError, Field, typed_date, typed_days

DAY = clock.DAY_SECONDS
ALL_TIMES = "All times"

CATEGORIES = (("OO", "Ordinary passenger"), ("XX", "Express passenger"), ("EE", "Empty stock"))
CHARACTERISTICS = (("D", "Driver only (passenger)"), ("G", "Guard"), ("Q", "Runs as required"),
                   ("Y", "Runs as required to terminals or yards"))
SEATING = (("S", "Standard class only"), ("B", "First and standard class"), ("", "Not given"))
PORTIONS = (("", "On its own"), ("1", "Through portion"), ("2", "Attaching or detaching portion"))

FIELDS: Tuple[Field, ...] = (
    Field("id", "Train", 1, pattern=r"\d[A-Z]\d\d[A-Z0-9]{0,4}",
          hint="a headcode and the letters after it, e.g. 1A23BT"),
    Field("days", "Days", 13, "days"),
    Field("first", "From", 2, "date"),
    Field("last", "To", 12, "date"),
    Field("origin", "Origin", 8, "place", edit=False),
    Field("dep", "Departs", 20, "time", edit=False),
    Field("dest", "Destination", 9, "place", edit=False),
    Field("arr", "Arrives", 22, "time", edit=False),
    Field("service", "Service code", 36, pattern=r"\d{8}|", hint="8 digits", also=(78,)),
    Field("category", "Category", 34, pattern=r"[A-Z]{2}|", hint="two letters", choices=CATEGORIES),
    Field("chars", "Characteristics", 43, pattern=r"[A-Z]{0,6}", hint="up to 6 letters", choices=CHARACTERISTICS),
    Field("load", "Timing load", 11, pattern=r"[A-Z0-9]{0,8}", hint="up to 8 letters or digits"),
    Field("power", "Power", 46, pattern=r"[A-Z]{0,3}", hint="up to 3 letters", choices=(("EMU", "Electric unit"),
                                                                                        ("DMU", "Diesel unit"))),
    Field("speed", "Speed", 47, pattern=r"\d{2,3}|", hint="mph, 2 or 3 digits"),
    Field("seating", "Seating", 37, pattern=r"[A-Z]?", hint="one letter, or blank", choices=SEATING),
    Field("reservations", "Reservations", 40, pattern=r"[A-Z]?", hint="one letter, or blank"),
    Field("rsid", "RSID", 35, pattern=r"\d{4}|", hint="4 digits"),
    Field("portion", "RSID portion", 44, pattern=r"[12]?", hint="1, 2 or blank", choices=PORTIONS),
    Field("status", "Status", 48, edit=False),
    Field("uid", "UID", 16, edit=False),
)
BY_KEY = {f.key: f for f in FIELDS}

# a call's details: where each is in its leg (04 record)
END, START, DWELL, PLATFORM, ACTIVITY, LINE, KIND = 9, 11, 18, 19, 20, 21, 26
ALLOWANCES = (("eng", "Engineering", 22), ("path", "Pathing", 23), ("perf", "Performance", 24),
              ("adj", "Adjustment", 25))
CALL_NAMES = {"arr": "Arrives", "dep": "Departs", "plat": "Platform", "line": "Line", "activity": "Activity",
              **{key: name for key, name, _at in ALLOWANCES}}
CALL_TEXT = {"plat": PLATFORM, "line": LINE, "activity": ACTIVITY}
CALL_PATTERN = {"plat": r"[A-Z0-9]{0,3}", "line": r"[A-Z0-9]{0,4}", "activity": r"[A-Z0-9 -]{0,12}"}
CALL_HINT = {"plat": "up to 3 letters or digits", "line": "up to 4 letters or digits",
             "activity": "activity codes, up to 12 characters"}


@dataclass
class Record:
    """One record of the file, as it is now. `key` is its place in the file (vptwrite.Key)."""
    key: Key
    cells: List[str]

    def text(self, i: int) -> str:
        return self.cells[i].strip() if i < len(self.cells) else ""


@dataclass
class Call:
    """A train at a location. `leg` leaves it, `into` arrives there (None at the origin); the destination's `leg` is
    the path's closing record, None where the file has none."""
    loc: str
    leg: Optional[Record]
    into: Optional[Record]

    @property
    def last(self) -> bool:
        return self.leg is None or self.leg.text(3) == self.leg.text(4)

    @property
    def kind(self) -> str:
        """'S' stops, 'P' passes, 'N' stops but not for passengers; the destination always stops."""
        return "S" if self.leg is None else self.leg.text(KIND)

    @property
    def arr(self) -> Optional[int]:
        return None if self.into is None or self.kind == "P" else _secs(self.into.text(END))

    @property
    def dep(self) -> Optional[int]:
        return None if self.leg is None or self.last else _secs(self.leg.text(START))

    def shown(self, what: str) -> str:
        """A detail as the window and the changes list write it."""
        if what in ("arr", "dep"):
            return clock.clock_half(self.arr if what == "arr" else self.dep)
        if self.leg is None:
            return ""
        if what in CALL_TEXT:
            return self.leg.text(CALL_TEXT[what])
        at = next(at for key, _name, at in ALLOWANCES if key == what)
        secs = _secs(self.leg.text(at))
        return ("-" if secs < 0 else "") + vpt._minutes(abs(secs)) if secs else ""

    def editable(self, what: str) -> bool:
        if what == "arr":
            return self.arr is not None
        if what == "dep":
            return self.dep is not None
        return self.leg is not None and (what == "plat" or not self.last)


def _secs(text: str) -> int:
    return vpt._num(text, "time")


def _times(leg: Record) -> Tuple[int, ...]:
    """The time fields of a leg: when it starts and ends. The path's closing record has only its first, the time the
    train arrives (Attune leaves 0 in the other)."""
    return (START,) if leg.text(3) == leg.text(4) else (START, END)


class Train:
    """A train of the file: its header record, its path's records in running order, and what changes on its way."""

    def __init__(self, n: int, head: Record, legs: List[Record], notes: List[Record], shared: bool) -> None:
        self.n, self.head, self.legs, self.notes, self.shared = n, head, legs, notes, shared

    def __getitem__(self, key: str) -> str:
        """A detail as the file has it."""
        return self.head.text(BY_KEY[key].at)

    def shown(self, key: str, places: Dict[str, str]) -> str:
        f, text = BY_KEY[key], self[key]
        if f.kind == "date":
            return vpt._date(text)
        if f.kind == "days":
            return days_words(self.days)
        if f.kind == "time":
            return clock.clock_half(_secs(text))
        if f.kind == "place":
            return places.get(text.upper(), text)
        return text

    def secs(self, key: str) -> Optional[int]:
        return _secs(self[key])

    def locations(self, through: bool) -> List[str]:
        """Where it calls, or every location it runs through."""
        return [c.loc for c in self.calls() if through or c.kind != "P"]

    @property
    def id(self) -> str:
        return self["id"]

    @property
    def headcode(self) -> str:
        return self["id"][:4]

    @property
    def days(self) -> frozenset:
        return vpt.days_from_bits(vpt._num(self["days"], "days field"))

    @property
    def dates(self) -> Tuple[Optional[_dt.date], Optional[_dt.date]]:
        return read_date(self["first"]), read_date(self["last"])

    @property
    def cancelled(self) -> bool:
        return self["status"].startswith("CA")

    def calls(self) -> List[Call]:
        out: List[Call] = []
        into: Optional[Record] = None
        for leg in self.legs:
            out.append(Call(leg.text(3), leg, into))
            into = leg
        if self.legs and self.legs[-1].text(3) != self.legs[-1].text(4):
            out.append(Call(self.legs[-1].text(4), None, self.legs[-1]))
        return out

    def runs(self) -> List[_dt.date]:
        """The dates it runs."""
        first, last = self.dates
        if first is None or last is None:
            return []
        days = self.days
        return [d for i in range((last - first).days + 1) if (d := first + _dt.timedelta(i)).weekday() in days]


def typed_time(text: str) -> int:
    """'05:37', '0537', '05:37½' or '0537H' in seconds, up to 29:59 (past midnight)."""
    got = clock.plain_secs(re.sub(r"\s*(?:H|h|1/2)$", "½", (text or "").strip()).replace(".", ":"))
    if got is None:
        raise EditError(f"'{text.strip()}' is not a time. Type it as 05:37, with ½ or H after it for a half minute.")
    return got


def typed_minutes(text: str) -> int:
    """'2', '½', '1½', '1.5', '-3' minutes in seconds, to a half minute."""
    m = re.fullmatch(r"\s*([+-]?)\s*(\d{0,4})(½|[Hh]|\.5|\.0)?\s*", text or "")
    if not m or not (m[2] or m[3]):
        raise EditError(f"'{(text or '').strip()}' is not a number of minutes. Type it as 2, ½ or 1½.")
    secs = int(m[2] or 0) * 60 + (30 if m[3] in ("½", "H", "h", ".5") else 0)
    return -secs if m[1] == "-" else secs


def typed(f: Field, text: str) -> str:
    """What the planner typed for a detail, as the file writes it."""
    text = (text or "").strip()
    if f.kind == "date":
        return f"{typed_date(text):%Y%m%d}"
    if f.kind == "days":
        return str(sum(vpt.WEEKDAY_BIT[d] for d in typed_days(text)))
    text = text.upper()
    if not re.fullmatch(f.pattern, text):
        raise EditError(NOT_FOR.format(text, f.words, f.hint))
    return text


Edit = Callable[[Batch, Train], None]


class Timetable(Document):
    """A VPT open for editing."""
    noun, ext = "train", ".vpt"
    fields = FIELDS
    where = (("calls", "Calls at"), ("through", "Runs through"))
    book = Book(("Train", "Days", "From", "To", "Origin", "Departs", "Destination"), (10, 9, 11, 11, 24, 9, 24), (3, 4),
                "Trains changed that run on no day, run outside the timetable's dates, or share a train ID with "
                "another on the same day.",
                "Unit diagrams and next-day workings are in Attune's XML, which is not changed.",
                "Each train is saved whole, with all its own days and dates. How Attune treats trains that are not in "
                "the file has not been checked: import it into a copy of the timetable first.",
                "{} changed ID, days or dates. Voyager Plan matches trains by these, so it may add such a train as a "
                "new one, or refuse it where the dates overlap.", ("id", "days", "first", "last"))

    def __init__(self, path: str) -> None:
        super().__init__()
        self._was: Dict[Key, Dict[int, str]] = {}      # what the file has in each field changed, by record
        self._rows: Dict[int, List[Change]] = {}       # each train's changes, until it is changed again
        from rstools.timetable.base import load_tiplocs
        try:
            top, heads, legs = vpt._records(path)
            notes = vpt.en_route(path)
        except vpt.PrintError as exc:
            raise EditError(str(exc))
        if not heads:
            raise EditError(f"No trains were found in '{os.path.basename(path)}'.")
        self.path, self.name, self.places = path, os.path.basename(path), load_tiplocs()
        self.first, self.last = (read_date(top[i]) if len(top) > i else None for i in (5, 6))
        used: Dict[str, int] = defaultdict(int)
        for h in heads:
            used[h[6]] += 1
        self.trains: List[Train] = []
        try:
            for n, h in enumerate(heads, 1):
                path_id = h[6]
                rows = [Record(("04", path_id, k), r) for k, r in enumerate(legs.get(path_id, ()), 1)]
                rows.sort(key=lambda r: vpt._num(r.text(2), "leg order"))
                train = Train(n, Record(("01", "", n), h), rows,
                              [Record(("03", path_id, k), r) for k, r in enumerate(notes.get(path_id, ()), 1)],
                              used[path_id] > 1)
                _check_numbers(train)
                self.trains.append(train)
        except vpt.PrintError as exc:
            raise EditError(str(exc))

    # ------------------------------------------------------------------------------------------------- the changes
    def _put(self, raw: List[Tuple[Record, int, str, str]], rec: Record, i: int, text: str) -> None:
        """A field of a record changed (padded to its width), and noted in `raw`."""
        if i >= len(rec.cells):                        # (a field that only repeats another, not in this file)
            return
        was = rec.cells[i]
        now = text if i in FREE.get(rec.key[0], ()) else text.ljust(len(was))
        if len(text) > len(was) and i not in FREE.get(rec.key[0], ()):
            raise EditError(f"'{text}' is too long: the file has room for {plural(len(was), 'character')} there.")
        if now != was:
            self._was.setdefault(rec.key, {}).setdefault(i, was)
            rec.cells[i] = now
            raw.append((rec, i, was, now))

    def _apply(self, label: str, trains: Iterable[Train], edit: Edit) -> Batch:
        """One action on some trains, all or nothing: a train it cannot be made on undoes the rest and says why."""
        batch = Batch(label)
        try:
            for t in trains:
                try:
                    edit(batch, t)
                except EditError as exc:
                    raise EditError(f"{t.id}: {exc} Nothing was changed.") from None
        except Exception:
            self._turn(batch, back=True)
            raise
        for c in batch.changes:
            self._rows.pop(c.train, None)
        batch.changes = [c for c in batch.changes if c.raw]
        if batch.changes:
            self.done.append(batch)
            self.undone.clear()
        return batch

    def _turn(self, batch: Batch, back: bool) -> None:
        for change in reversed(batch.changes) if back else batch.changes:
            self._rows.pop(change.train, None)
            for rec, i, was, now in reversed(change.raw) if back else change.raw:
                rec.cells[i] = was if back else now

    def changes(self) -> List[Change]:
        """What differs from the file, one row a detail however often it was changed, by train. Read from the file's own
        fields, never from what each action said it did: one can move times it does not name, or put another's back."""
        out: List[Change] = []
        for n in sorted({c.train for batch in self.done for c in batch.changes}):
            if n not in self._rows:
                self._rows[n] = self._differs_from_file(self.trains[n - 1])
            out += self._rows[n]
        return out

    def _before(self, rec: Record) -> Record:
        """A record as the file has it."""
        was = self._was.get(rec.key)
        return rec if not was else Record(rec.key, [was.get(i, text) for i, text in enumerate(rec.cells)])

    def _differs_from_file(self, t: Train) -> List[Change]:
        old = Train(t.n, self._before(t.head), t.legs, t.notes, t.shared)
        out = [Change(t.n, "", f.name, was, now, []) for f in FIELDS if f.edit
               and (was := old.shown(f.key, self.places)) != (now := t.shown(f.key, self.places))]
        moved, others = set(), False
        for leg in t.legs:
            was_at, times = self._was.get(leg.key, {}), _times(leg)
            moved |= {_secs(leg.text(at)) - _secs(was_at.get(at, leg.cells[at])) for at in times}
            others |= any(i not in times and i != DWELL and leg.cells[i] != text for i, text in was_at.items())
        whole = len(moved) == 1 and moved != {0}           # (every time by as much: one row says it)
        if whole:
            was, now = (f"{x.shown('dep', self.places)} to {x.shown('arr', self.places)}" for x in (old, t))
            out.append(Change(t.n, "", ALL_TIMES, was, now, []))
        if others or not whole and moved - {0}:
            out += [Change(t.n, _visit(self, t, n), CALL_NAMES[what], was, t.calls()[n].shown(what), [])
                    for (n, what), was in self.path_changes(t).items() if not (whole and what in ("arr", "dep"))]
        return out

    @property
    def rows(self) -> Sequence[Train]:
        return self.trains

    def row(self, n: int) -> Train:
        return self.trains[n - 1]

    def row_name(self, n: int) -> str:
        return self.trains[n - 1].id

    def about(self, t: Train) -> List:
        first, last = t.dates
        return [t.id, t.shown("days", self.places), first, last, t.shown("origin", self.places),
                t.shown("dep", self.places), t.shown("dest", self.places)]

    def path_changes(self, t: Train) -> Dict[Tuple[int, str], str]:
        """{(call, detail): what the file has} for the details of a train's calls that differ from the file."""
        out: Dict[Tuple[int, str], str] = {}
        if not any(leg.key in self._was for leg in t.legs):
            return out
        for n, call in enumerate(t.calls()):
            old = Call(call.loc, *(None if rec is None else self._before(rec) for rec in (call.leg, call.into)))
            for what in CALL_NAMES:
                if old.shown(what) != call.shown(what):
                    out[(n, what)] = old.shown(what)
        return out

    # ------------------------------------------------------------------------------------------- a train's details
    def set_field(self, trains: Sequence[Train], key: str, text: str, label: str = "") -> Batch:
        """The detail `key` of each train as typed."""
        f = BY_KEY[key]
        raw = typed(f, text)

        def edit(batch: Batch, t: Train) -> None:
            self._one(batch, t, f, raw)
            _in_order(t, [f])
        return self._apply(label or f"{f.name} set to {text.strip() or 'blank'}", trains, edit)

    def set_each(self, texts: Sequence[Tuple[Train, str, str]], label: str) -> Batch:
        """(train, detail, text) rows, each set as typed, as one action (a paste, a fill)."""
        rows: Dict[int, List[Tuple[Field, str]]] = defaultdict(list)
        for t, key, text in texts:
            f = BY_KEY[key]
            if not f.edit:
                raise EditError(f"{f.name} cannot be typed here: it comes from the train's calls. Nothing was changed.")
            rows[t.n].append((f, text))

        def edit(batch: Batch, t: Train) -> None:
            for f, text in rows[t.n]:
                self._one(batch, t, f, typed(f, text))
            _in_order(t, [f for f, _text in rows[t.n]])
        return self._apply(label, [self.trains[n - 1] for n in rows], edit)

    def replace(self, trains: Sequence[Train], key: str, find: str, put: str) -> Batch:
        """`find` changed to `put` wherever it is in the detail of each train."""
        f = BY_KEY[key]
        find, put = find.strip(), put.strip()
        if not find:
            raise EditError("Type what to find.")
        spot = re.compile(re.escape(find), re.IGNORECASE)

        def edit(batch: Batch, t: Train) -> None:
            was = t.shown(key, self.places)
            if spot.search(was):
                self._one(batch, t, f, typed(f, spot.sub(lambda _m: put, was)))
                _in_order(t, [f])
        return self._apply(f"{f.name}: {find} replaced with {put or 'nothing'}", trains, edit)

    def _one(self, batch: Batch, t: Train, f: Field, raw: str) -> None:
        was, before = t.shown(f.key, self.places), t[f.key]
        out: List[Tuple[Record, int, str, str]] = []
        batch.changes.append(Change(t.n, "", f.name, was, "", out))
        for i in (f.at, *f.also):
            self._put(out, t.head, i, raw)
        if f.key == "id":                              # (its class, and its ID with the operator's code before it)
            self._put(out, t.head, 23, raw[:1])
            self._put(out, t.head, 52, t.head.text(26) + raw)
        if f.kind == "date":
            for note in t.notes:                       # (its changes on the way carry its dates)
                at = 3 if f.key == "first" else 9
                if note.text(at) == before:
                    self._put(out, note, at, raw)
        batch.changes[-1].now = t.shown(f.key, self.places)

    # --------------------------------------------------------------------------------------------- times and calls
    def retime(self, trains: Sequence[Train], secs: int) -> Batch:
        """Every time of each train moved by `secs`."""
        def edit(batch: Batch, t: Train) -> None:
            _own_path(t)
            self._shift(batch, t, secs)
        words = clock_minutes(abs(secs))
        return self._apply(f"Retimed {words} {'later' if secs > 0 else 'earlier'}", trains, edit)

    def _shift(self, batch: Batch, t: Train, secs: int) -> None:
        """Every time of a train moved."""
        if not t.legs:
            raise EditError("the file has no times for it.")
        was = f"{clock.clock_half(_secs(t['dep']))} to {clock.clock_half(_secs(t['arr']))}"
        out: List[Tuple[Record, int, str, str]] = []
        change = Change(t.n, "", ALL_TIMES, was, "", out)
        batch.changes.append(change)
        for leg in t.legs:
            for at in _times(leg):
                self._put(out, leg, at, str(_secs(leg.text(at)) + secs))
        self._settle(t, out)
        change.now = f"{clock.clock_half(_secs(t['dep']))} to {clock.clock_half(_secs(t['arr']))}"

    def set_call(self, t: Train, n: int, what: str, text: str, follow: bool = False) -> Batch:
        """A detail of the n-th call (from 0) of a train as typed. `follow`: a time changed moves every later one by
        as much."""
        name = CALL_NAMES[what]
        call = t.calls()[n]
        if not call.editable(what):
            raise EditError("There is nothing to change there.")
        where = self.place(call.loc)

        def edit(batch: Batch, t: Train) -> None:
            _own_path(t)
            out: List[Tuple[Record, int, str, str]] = []
            change = Change(t.n, _visit(self, t, n), name, call.shown(what), "", out)
            batch.changes.append(change)
            if what in ("arr", "dep"):
                self._time(batch, t, n, what, text, follow, out)
            elif what in CALL_TEXT:
                value = text.strip().upper()
                if not re.fullmatch(CALL_PATTERN[what], value):
                    raise EditError(NOT_FOR.format(value, name.lower(), CALL_HINT[what]))
                self._put(out, call.leg, CALL_TEXT[what], value)                              # type: ignore[arg-type]
            else:
                at = next(at for key, _name, at in ALLOWANCES if key == what)
                secs = typed_minutes(text) if text.strip() else 0
                self._put(out, call.leg, at, str(secs))                                       # type: ignore[arg-type]
            change.now = call.shown(what)
        return self._apply(f"{t.id} at {where}: {name.lower()}", [t], edit)

    def _time(self, batch: Batch, t: Train, n: int, what: str, text: str, follow: bool,
              out: List[Tuple[Record, int, str, str]]) -> None:
        calls = t.calls()
        call = calls[n]
        old = call.arr if what == "arr" else call.dep
        assert old is not None
        new = typed_time(text)
        while new < old - DAY // 2:                    # (typed as a clock shows it: the train is past midnight)
            new += DAY
        while new > old + DAY // 2 and new >= DAY:
            new -= DAY
        if new == old:
            return
        if what == "arr" or call.kind == "P":          # (a passing train arrives as it leaves)
            if call.into is not None:
                self._put(out, call.into, END, str(new))
            if call.last and call.leg is not None:
                self._put(out, call.leg, START, str(new))
        if what == "dep":
            self._put(out, call.leg, START, str(new))                                         # type: ignore[arg-type]
        if follow and not call.last:
            for leg in t.legs[n:]:
                for at in _times(leg):
                    if leg is not call.leg or at == END or what == "arr":
                        self._put(out, leg, at, str(_secs(leg.text(at)) + new - old))
        self._settle(t, out)

    def _settle(self, t: Train, out: List[Tuple[Record, int, str, str]]) -> None:
        """What repeats a train's times put right (each wait, the header's first and last), and the times checked."""
        last: Optional[int] = None
        for leg in t.legs:
            for at in _times(leg):
                now = _secs(leg.text(at))
                if last is not None and now < last:
                    raise EditError(f"the times would run backwards at {self.place(leg.text(3 if at == START else 4))} "
                                    f"({clock.clock_half(now)} after {clock.clock_half(last)}).")
                last = now
        start = _secs(t.legs[0].text(START))
        if not 0 <= start < DAY:
            raise EditError("it would start on another day. Change its days and dates in Attune instead.")
        for a, b in zip(t.legs, t.legs[1:]):
            wait = str(_secs(b.text(START)) - _secs(a.text(END)))
            if a.text(DWELL) != wait:
                self._put(out, a, DWELL, wait)
        for i, end in ((20, start), (22, last)):
            if t.head.text(i) != str(end):
                self._put(out, t.head, i, str(end))

    def platforms(self, trains: Sequence[Train], loc: str) -> Dict[str, int]:
        """{platform: how many of the trains' calls at a location have it}, '' for none."""
        out: Dict[str, int] = defaultdict(int)
        for t in trains:
            for c in t.calls():
                if c.loc.upper() == loc.upper() and c.leg is not None:
                    out[c.shown("plat")] += 1
        return dict(out)

    def replatform(self, trains: Sequence[Train], loc: str, was: Optional[str], now: str) -> Batch:
        """The platform of each train at a location: from `was` (None: whatever it is) to `now`."""
        value = now.strip().upper()
        if not re.fullmatch(CALL_PATTERN["plat"], value):
            raise EditError(NOT_FOR.format(value, "platform", CALL_HINT["plat"]))

        def edit(batch: Batch, t: Train) -> None:
            for n, c in enumerate(t.calls()):
                if c.loc.upper() != loc.upper() or c.leg is None or (was is not None and c.shown("plat") != was):
                    continue
                _own_path(t)
                out: List[Tuple[Record, int, str, str]] = []
                change = Change(t.n, _visit(self, t, n), "Platform", c.shown("plat"), value, out)
                batch.changes.append(change)
                self._put(out, c.leg, PLATFORM, value)
        return self._apply(f"Platform at {self.place(loc)} set to {value or 'blank'}", trains, edit)

    def place(self, tiploc: str) -> str:
        return self.places.get(tiploc.upper(), tiploc)

    # --------------------------------------------------------------------------------------- before and after saving
    def problems(self) -> List[Tuple[Train, str]]:
        """What to look at before the copy goes to Attune, for the trains changed: one that runs on no day, one
        outside the timetable's dates, and a train ID on two trains on one day."""
        changes = self.changes()
        touched = {c.train for c in changes}
        recoded = {c.train for c in changes if c.what == BY_KEY["service"].name}
        out: List[Tuple[Train, str]] = []
        same: Dict[str, List[Train]] = defaultdict(list)
        for t in self.trains:
            if not t.cancelled:
                same[t.id].append(t)
        for n in sorted(touched):
            t = self.trains[n - 1]
            runs = t.runs()
            first, last = t.dates
            if not runs:
                out.append((t, "It runs on no day: none of its days falls within its dates."))
            if self.first and self.last and first and last and (first < self.first or last > self.last):
                out.append((t, f"Its dates go outside the timetable's ({self.first:%d/%m/%Y} to "
                               f"{self.last:%d/%m/%Y})."))
            for o in same[t.id]:
                if o is t or t.cancelled or (o.n in touched and o.n < n):
                    continue
                both = sorted(set(runs) & set(o.runs()))
                if both:
                    out.append((t, f"Another {t.id} runs on {plural(len(both), 'date')} it runs, from "
                                   f"{both[0]:%d/%m/%Y}."))
            if n in recoded and any(note.text(4) == "CONTRACT" for note in t.notes):
                out.append((t, "Its service code changes on the way as well, and that code is as it was."))
        return out

    def _edits(self) -> Dict[Key, Dict[int, str]]:
        return {rec.key: kept for t in self.trains for rec in (t.head, *t.legs, *t.notes) if rec.key in self._was
                if (kept := {i: rec.cells[i] for i, was in self._was[rec.key].items() if rec.cells[i] != was})}

    def save(self, dst: str, only: Optional[AbstractSet[int]] = None) -> None:
        """Save a copy with every change to the new file `dst`, read it back and check it. `only`: these trains (by
        their number) and no others."""
        edits = self._edits()
        trains = self.trains if only is None else [t for t in self.trains if t.n in only]
        if only is not None:
            theirs = {r.key for t in trains for r in (t.head, *t.legs, *t.notes)}
            edits = {key: fields for key, fields in edits.items() if key in theirs}
        try:
            save_records(self.path, dst, edits, only)
            wrong = self._differs(dst, trains)
        except FileNotFoundError:
            raise EditError(f"'{self.name}' is no longer where it was opened from, and the copy is made from it. Put "
                            "it back there, then save again.") from None
        except (VptWriteError, vpt.PrintError) as exc:
            raise EditError(str(exc))
        if wrong:
            os.remove(dst)
            raise EditError(f"The copy did not read back as it should at {wrong}, so it was not kept. The file opened "
                            "may have changed since: open it again.")
        if only is None or not {c.train for c in self.changes()} - only:
            self._saved = tuple(self.done)

    def _differs(self, path: str, trains: Sequence[Train]) -> str:
        """The first of the trains whose records in the file at `path` are not those held ('' for none)."""
        _top, heads, legs = vpt._records(path)
        notes = vpt.en_route(path)
        if len(heads) != len(trains):
            return "its number of trains"
        for t, h in zip(trains, heads):
            held = {r.key: r.cells for r in (t.head, *t.legs, *t.notes)}
            got = {("01", "", t.n): h, **{("04", h[6], k): r for k, r in enumerate(legs.get(h[6], ()), 1)},
                   **{("03", h[6], k): r for k, r in enumerate(notes.get(h[6], ()), 1)}}
            if held != got:
                return f"train {t.id}"
        return ""


def _check_numbers(t: Train) -> None:
    """Every number the page shows is one (vpt.PrintError where it is not), so the page never meets a damaged one."""
    for i in (13, 20, 22):
        vpt._num(t.head.text(i), "time")
    for leg in t.legs:
        for i in (END, START, DWELL, 22, 23, 24, 25):
            vpt._num(leg.text(i), "time")


def _in_order(t: Train, changed: Sequence[Field]) -> None:
    """Refuses a train whose dates, once all of them are changed, end before they start."""
    first, last = t.dates
    if any(f.kind == "date" for f in changed) and first is not None and last is not None and first > last:
        raise EditError(f"it would end ({last:%d/%m/%Y}) before it starts ({first:%d/%m/%Y}).")


def _own_path(t: Train) -> None:
    if t.shared:
        raise EditError("its path in the file is another train's as well, so its times and platforms cannot be changed "
                        "here.")


def _visit(tt: Timetable, t: Train, n: int) -> str:
    """The location of a call, with which visit it is where the train is there more than once."""
    calls = t.calls()
    at = [i for i, c in enumerate(calls) if c.loc == calls[n].loc]
    return tt.place(calls[n].loc) + (f" (visit {at.index(n) + 1})" if len(at) > 1 else "")


def clock_minutes(secs: int) -> str:
    """'1 minute', '2½ minutes', '½ minute'."""
    return f"{vpt._minutes(secs)} {agree(1 if secs <= 60 else 2, 'minute', 'minutes')}"
