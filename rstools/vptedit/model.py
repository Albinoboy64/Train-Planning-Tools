"""An Attune VPT export open for editing: its trains and their calls, the changes made (each can be undone), what to
look at before saving, and the copy saved.

The file opened is only read. Only the fields a planner changes are written, and the ones that repeat them (a train's
ID is in the file twice, its service code too, its first departure and last arrival are in its header and its path);
every other byte of the copy is Attune's (rstools.timetable.vptwrite). A saved copy is read back and compared, record
by record, with what is on screen."""
from __future__ import annotations

import datetime as _dt
import os
import re
from collections import defaultdict
from dataclasses import dataclass, field
from typing import AbstractSet, Callable, Dict, Iterable, List, Optional, Sequence, Tuple

from rstools import clock
from rstools.days import timetable_days
from rstools.naming import agree, plural
from rstools.rsid import _date as read_date, days_words
from rstools.timetable import vpt
from rstools.timetable.vptwrite import FREE, Key, VptWriteError, save_records

DAY = clock.DAY_SECONDS


class EditError(Exception):
    """A change that cannot be made, or a file that cannot be opened or saved, in words for the planner."""


@dataclass(frozen=True)
class Field:
    """A detail of a train: where it is in its 01 record and how it is typed. `also`: the fields repeating it."""
    key: str
    name: str
    at: int
    kind: str = "text"                  # text, date, days, time, place
    pattern: str = ""                   # what a typed value must match ('' anything that fits)
    hint: str = ""                      # what it may be, in words, for the message when it does not
    choices: Tuple[Tuple[str, str], ...] = ()       # (value, meaning), offered beside those the file has
    edit: bool = True
    also: Tuple[int, ...] = ()

    @property
    def words(self) -> str:
        """Its name inside a sentence."""
        return self.name if self.name[:2].isupper() else self.name[0].lower() + self.name[1:]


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
EDITABLE = tuple(f for f in FIELDS if f.edit)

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
class Change:
    """One field changed: `what` in words, `was` and `now` as the planner reads them, `raw` the fields themselves
    (field, before, after)."""
    train: int
    place: str
    what: str
    was: str
    now: str
    raw: List[Tuple[Record, int, str, str]]


@dataclass
class Batch:
    """What one action changed; undone and done again together."""
    label: str
    changes: List[Change] = field(default_factory=list)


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
        day = read_date(text) if not text.isdecimal() else None
        if day is None:
            raise EditError(f"'{text}' is not a date. Type it as dd/mm/yyyy.")
        return f"{day:%Y%m%d}"
    if f.kind == "days":
        days = set(range(6)) if text.casefold() == "sux" else timetable_days(text)
        if not days:
            raise EditError(f"'{text}' is not a days code. Type SX, SO, Su, FSX, MO or the day letters (MTWThFSSu).")
        return str(sum(vpt.WEEKDAY_BIT[d] for d in days))
    text = text.upper()
    if not re.fullmatch(f.pattern, text):
        raise EditError(f"'{text}' cannot be {'an' if f.key == 'rsid' else 'a'} {f.words}: it is {f.hint}.")
    return text


Edit = Callable[[Batch, Train], None]


class Timetable:
    """A VPT open for editing."""

    def __init__(self, path: str) -> None:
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
        self.done: List[Batch] = []
        self.undone: List[Batch] = []
        self._saved: Optional[Tuple[Batch, ...]] = ()

    # ------------------------------------------------------------------------------------------------- the changes
    def _put(self, raw: List[Tuple[Record, int, str, str]], rec: Record, i: int, text: str) -> None:
        """A field of a record changed (padded to its width), and noted in `raw`."""
        was = rec.cells[i]
        now = text if i in FREE.get(rec.key[0], ()) else text.ljust(len(was))
        if len(text) > len(was) and i not in FREE.get(rec.key[0], ()):
            raise EditError(f"'{text}' is too long: the file has room for {plural(len(was), 'character')} there.")
        if now != was:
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
        except EditError:
            self._turn(batch, back=True)
            raise
        batch.changes = [c for c in batch.changes if c.raw]
        if batch.changes:
            self.done.append(batch)
            self.undone.clear()
        return batch

    def _turn(self, batch: Batch, back: bool) -> None:
        for change in reversed(batch.changes) if back else batch.changes:
            for rec, i, was, now in reversed(change.raw) if back else change.raw:
                rec.cells[i] = was if back else now

    def preview(self, action: Callable[[], Batch]) -> List[Change]:
        """What an action would change, with nothing changed (EditError as the action would give it)."""
        done, undone = list(self.done), list(self.undone)
        try:
            batch = action()
        finally:
            made = [b for b in self.done if not any(b is d for d in done)]
            for b in reversed(made):
                self._turn(b, back=True)
            self.done, self.undone = done, undone
        return batch.changes

    def undo(self) -> Optional[Batch]:
        if not self.done:
            return None
        batch = self.done.pop()
        self._turn(batch, back=True)
        self.undone.append(batch)
        return batch

    def redo(self) -> Optional[Batch]:
        if not self.undone:
            return None
        batch = self.undone.pop()
        self._turn(batch, back=False)
        self.done.append(batch)
        return batch

    @property
    def unsaved(self) -> bool:
        return self._saved is None or len(self._saved) != len(self.done) \
            or any(a is not b for a, b in zip(self._saved, self.done))

    def edited(self) -> Dict[int, set]:
        """{train: the details changed}, for the colours of the table."""
        out: Dict[int, set] = defaultdict(set)
        for change in self.changes():
            out[change.train].add(change.what if not change.place else "path")
        return dict(out)

    def changes(self) -> List[Change]:
        """What differs from the file, one row a detail however often it was changed, by train."""
        first: Dict[Tuple[int, str, str], Change] = {}
        for batch in self.done:
            for c in batch.changes:
                key = (c.train, c.place, c.what)
                was = first[key].was if key in first else c.was
                first[key] = Change(c.train, c.place, c.what, was, c.now, c.raw)
        return sorted((c for c in first.values() if c.was != c.now), key=lambda c: c.train)

    def path_changes(self, t: Train) -> Dict[Tuple[int, str], str]:
        """{(call, detail): what the file has} for the details of a train's calls that differ from the file."""
        first: Dict[Tuple[Key, int], str] = {}
        for batch in self.done:
            for change in batch.changes:
                if change.train == t.n:
                    for rec, i, was, _now in change.raw:
                        first.setdefault((rec.key, i), was)
        if not first:
            return {}

        def before(rec: Optional[Record]) -> Optional[Record]:
            if rec is None:
                return None
            return Record(rec.key, [first.get((rec.key, i), text) for i, text in enumerate(rec.cells)])
        out: Dict[Tuple[int, str], str] = {}
        for n, call in enumerate(t.calls()):
            old = Call(call.loc, before(call.leg), before(call.into))
            for what in CALL_NAMES:
                if old.shown(what) != call.shown(what):
                    out[(n, what)] = old.shown(what)
        return out

    # ------------------------------------------------------------------------------------------- a train's details
    def set_field(self, trains: Sequence[Train], key: str, text: str, label: str = "") -> Batch:
        """The detail `key` of each train as typed."""
        f = BY_KEY[key]
        raw = typed(f, text)
        return self._apply(label or f"{f.name} set to {text.strip() or 'blank'}", trains,
                           lambda batch, t: self._one(batch, t, f, raw))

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
            first, last = t.dates
            if first is not None and last is not None and first > last:
                raise EditError(f"it would end ({last:%d/%m/%Y}) before it starts ({first:%d/%m/%Y}).")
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
            self._shift(batch, t, 0, secs, "All times")
        words = clock_minutes(abs(secs))
        return self._apply(f"Retimed {words} {'later' if secs > 0 else 'earlier'}", trains, edit)

    def _shift(self, batch: Batch, t: Train, call: int, secs: int, what: str) -> None:
        """The times from the departure of a call on, moved."""
        calls = t.calls()
        if not calls:
            raise EditError("the file has no times for it.")
        was = f"{clock.clock_half(_secs(t['dep']))} to {clock.clock_half(_secs(t['arr']))}"
        out: List[Tuple[Record, int, str, str]] = []
        change = Change(t.n, "" if call == 0 else self.place(calls[call].loc), what, was, "", out)
        batch.changes.append(change)
        for leg in t.legs[call:]:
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
                    raise EditError(f"'{value}' cannot be {'an' if what == 'activity' else 'a'} {name.lower()}: it is "
                                    f"{CALL_HINT[what]}.")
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
            raise EditError(f"'{value}' cannot be a platform: it is {CALL_HINT['plat']}.")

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
        now: Dict[Key, Dict[int, str]] = defaultdict(dict)
        first: Dict[Tuple[Key, int], str] = {}
        for batch in self.done:
            for change in batch.changes:
                for rec, i, was, _new in change.raw:
                    first.setdefault((rec.key, i), was)
                    now[rec.key][i] = rec.cells[i]
        return {key: kept for key, fields in now.items()
                if (kept := {i: text for i, text in fields.items() if text != first[(key, i)]})}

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
