"""What the two files of the Timetable editor share: a detail of a train or diagram and how it is typed, the changes
made and how they are undone. The VPT is rstools.vptedit.model, the XML's unit diagrams rstools.xmledit.model."""
from __future__ import annotations

import datetime as _dt
from dataclasses import dataclass, field
from typing import AbstractSet, Any, Callable, Dict, List, Optional, Protocol, Sequence, Set, Tuple

from rstools.days import timetable_days
from rstools.rsid import _date as read_date

NOT_DAYS = "'{}' is not a days code. Type SX, SO, Su, FSX, MO or the day letters (MTWThFSSu)."


class EditError(Exception):
    """A change that cannot be made, or a file that cannot be opened or saved, in words for the planner."""


@dataclass(frozen=True)
class Field:
    """A detail of a train or diagram and how it is typed. `at`: where it is in a train's 01 record; `also`: the
    fields repeating it."""
    key: str
    name: str
    at: int = 0
    kind: str = "text"                  # text, date, days, time, place, number
    pattern: str = ""                   # what a typed value must match ('' anything that fits)
    hint: str = ""                      # what it may be, in words, for the message when it does not
    choices: Tuple[Tuple[str, str], ...] = ()       # (value, meaning), offered beside those the file has
    edit: bool = True
    also: Tuple[int, ...] = ()

    @property
    def words(self) -> str:
        """Its name inside a sentence."""
        return self.name if self.name[:2].isupper() else self.name[0].lower() + self.name[1:]


@dataclass
class Change:
    """One detail changed: `what` in words, `was` and `now` as the planner reads them. `train`: the train's (or
    diagram's) number in the file; `raw`: what undoing it needs."""
    train: int
    place: str
    what: str
    was: str
    now: str
    raw: List[Any]


@dataclass
class Batch:
    """What one action changed; undone and done again together."""
    label: str
    changes: List[Change] = field(default_factory=list)


class Row(Protocol):
    """A train or a unit diagram, as the table, the filters and the workbook read it."""
    n: int

    def __getitem__(self, key: str, /) -> str: ...

    def shown(self, key: str, places: Dict[str, str]) -> str: ...

    def secs(self, key: str) -> Optional[int]: ...

    def locations(self, through: bool) -> List[str]: ...

    @property
    def days(self) -> frozenset: ...

    @property
    def dates(self) -> Tuple[Optional[_dt.date], Optional[_dt.date]]: ...


@dataclass(frozen=True)
class Book:
    """How the workbook of changes lists a train or diagram: its columns, and what it says of the copy."""
    heads: Tuple[str, ...]
    widths: Tuple[int, ...]
    dates: Tuple[int, ...]              # the columns that are dates, counted from 1
    checked: str                        # what To Check looks for
    left: str                           # what the copy does not change
    part: str                           # what to know of a copy with only some of them
    new: str                            # what to know of those whose `new_keys` changed ('{}': how many)
    new_keys: Tuple[str, ...]


class Document:
    """A file open for editing: its actions, each undone and done again whole."""
    noun = ""                           # train, diagram
    ext = ""                            # .vpt, .xml
    fields: Tuple[Field, ...] = ()
    where: Tuple[Tuple[str, str], ...] = ()         # beside a row's details, the locations on its way
    book: Book
    path = ""
    name = ""
    places: Dict[str, str]

    def __init__(self) -> None:
        self.done: List[Any] = []
        self.undone: List[Any] = []
        self._saved: Optional[Tuple[Any, ...]] = ()

    @property
    def rows(self) -> Sequence[Any]:
        raise NotImplementedError

    def row(self, n: int) -> Any:
        """A train or diagram by its number in the file."""
        raise NotImplementedError

    def row_name(self, n: int) -> str:
        raise NotImplementedError

    def about(self, row: Any) -> List[Any]:
        """The cells of a row in the workbook (book.heads)."""
        raise NotImplementedError

    def problems(self) -> List[Tuple[Any, str]]:
        """What to look at before the copy is used: (train or diagram, what about it)."""
        raise NotImplementedError

    def set_each(self, texts: Sequence[Tuple[Any, str, str]], label: str) -> Any:
        raise NotImplementedError

    def set_field(self, rows: Sequence[Any], key: str, text: str, label: str = "") -> Any:
        raise NotImplementedError

    def replace(self, rows: Sequence[Any], key: str, find: str, put: str) -> Any:
        raise NotImplementedError

    def save(self, dst: str, only: Optional[AbstractSet[int]] = None) -> None:
        raise NotImplementedError

    def place(self, tiploc: str) -> str:
        return self.places.get(tiploc, tiploc)

    def field(self, key: str) -> Field:
        return next(f for f in self.fields if f.key == key)

    def _turn(self, batch: Any, back: bool) -> None:
        raise NotImplementedError

    def changes(self) -> List[Change]:
        """What differs from the file, one row a detail however often it was changed."""
        raise NotImplementedError

    def preview(self, action: Callable[[], Any]) -> List[Change]:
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

    def undo(self) -> Optional[Any]:
        if not self.done:
            return None
        batch = self.done.pop()
        self._turn(batch, back=True)
        self.undone.append(batch)
        return batch

    def redo(self) -> Optional[Any]:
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
        """{train or diagram: the details changed}, for the colours of the table."""
        out: Dict[int, set] = {}
        for change in self.changes():
            out.setdefault(change.train, set()).add(change.what if not change.place else "path")
        return out


def typed_date(text: str) -> _dt.date:
    day = read_date(text) if not text.strip().isdecimal() else None
    if day is None:
        raise EditError(f"'{text.strip()}' is not a date. Type it as dd/mm/yyyy.")
    return day


def typed_dates(text: str) -> List[_dt.date]:
    """Dates typed with commas between them, in order, each once."""
    return sorted({typed_date(part) for part in text.replace(";", ",").split(",") if part.strip()})


def typed_days(text: str) -> Set[int]:
    days = set(range(6)) if text.strip().casefold() == "sux" else timetable_days(text)
    if not days:
        raise EditError(NOT_DAYS.format(text.strip()))
    return days

