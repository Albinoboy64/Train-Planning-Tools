"""Which trains of a timetable go in the copy saved: all, those changed, listed or selected, those running in a range
of dates or on some days, and those a planner's own filters find. A train goes in whole or not at all: its dates and
days are never cut down, as Voyager Plan would take it for another train."""
from __future__ import annotations

import datetime as _dt
from dataclasses import dataclass
from typing import Callable, Dict, FrozenSet, List, Optional, Sequence, Set, Tuple

from rstools.days import timetable_days
from rstools.naming import plural

from .model import BY_KEY, FIELDS, EditError, Timetable, Train, _secs, read_date, typed_time

ALL_DAYS = frozenset(range(7))
WHERE = (("calls", "Calls at"), ("through", "Runs through"))          # beside a train's details, its locations
DETAILS: Tuple[Tuple[str, str], ...] = (*((f.key, f.name) for f in FIELDS), *WHERE)
HOW: Tuple[Tuple[str, str], ...] = (
    ("is", "is"), ("not", "is not"), ("has", "contains"), ("hasnt", "does not contain"), ("starts", "starts with"),
    ("before", "is before"), ("after", "is after"), ("blank", "is blank"), ("filled", "is not blank"))
NO_TEXT = ("blank", "filled")                  # those that need nothing typed
NOT = {"not": "is", "hasnt": "has", "filled": "blank"}


def kind_of(key: str) -> str:
    """What a detail is: a Field's kind, or 'where' for the locations on a train's way."""
    return BY_KEY[key].kind if key in BY_KEY else "where"


def ways(key: str) -> List[Tuple[str, str]]:
    """How a detail can be filtered: before and after for dates and times only."""
    left_out = {"date": ("has", "hasnt", "starts"), "time": ("has", "hasnt", "starts", "blank", "filled"),
                "days": ("has", "hasnt", "starts", "before", "after"),
                "where": ("before", "after", "blank", "filled")}.get(kind_of(key), ("before", "after"))
    return [(k, words) for k, words in HOW if k not in left_out]


@dataclass(frozen=True)
class Rule:
    """One filter: a detail (or a location on the way), how it is compared, and what with; for is, contains and
    starts with, commas separate several, any of which will do."""
    key: str
    how: str
    text: str = ""

    @property
    def words(self) -> str:
        how = dict(HOW)[self.how]
        return f"{dict(DETAILS)[self.key]} {how}" + ("" if self.how in NO_TEXT else f" {self.text.strip()}")


@dataclass(frozen=True)
class Choice:
    """What goes in the copy. `among`: the trains it is chosen from, as `named` says (None: all of them)."""
    among: Optional[FrozenSet[int]] = None
    named: str = ""
    first: str = ""
    last: str = ""
    days: FrozenSet[int] = ALL_DAYS
    rules: Tuple[Rule, ...] = ()
    any_rule: bool = False

    def words(self) -> List[str]:
        """The choice in words, for the workbook."""
        from rstools.rsid import days_words
        first, last = (_day(text) for text in (self.first, self.last))
        dates = " ".join([*([f"from {first:%d/%m/%Y}"] if first else []), *([f"to {last:%d/%m/%Y}"] if last else [])])
        joined = (" or " if self.any_rule else " and ").join(r.words for r in self.rules)
        return [*([self.named] if self.among is not None else []), *([f"Running {dates}"] if dates else []),
                *([f"Running on {days_words(self.days)} days"] if self.days != ALL_DAYS else []),
                *([f"Filter: {joined}"] if joined else [])]


def pick(tt: Timetable, choice: Choice) -> List[Train]:
    """The trains chosen, in the file's order (EditError where the choice cannot be read)."""
    from rstools.fsutil import DATES_WRONG_WAY
    first, last = _day(choice.first), _day(choice.last)
    if first and last and first > last:
        raise EditError(DATES_WRONG_WAY)
    if not choice.days:
        raise EditError("Choose at least one day.")
    tests = [_test(tt, rule) for rule in choice.rules]
    some = any if choice.any_rule else all

    def runs(t: Train) -> bool:
        if first is None and last is None and choice.days == ALL_DAYS:
            return True
        a, b = t.dates
        if a is None or b is None:
            return False
        a, b = max(a, first or a), min(b, last or b)
        days = t.days & choice.days                    # (a week has every day, so no more than one is looked through)
        return any((a + _dt.timedelta(i)).weekday() in days for i in range(min((b - a).days + 1, 7)))
    return [t for t in tt.trains if (choice.among is None or t.n in choice.among)
            and (not tests or some(test(t) for test in tests)) and runs(t)]


def _day(text: str) -> Optional[_dt.date]:
    text = text.strip()
    if not text:
        return None
    day = read_date(text) if not text.isdecimal() else None
    if day is None:
        raise EditError(f"'{text}' is not a date. Type it as dd/mm/yyyy.")
    return day


def _test(tt: Timetable, rule: Rule) -> Callable[[Train], bool]:
    """Whether a train passes the filter."""
    key, how = rule.key, NOT.get(rule.how, rule.how)
    wanted = [w for part in rule.text.split(",") if (w := part.strip().casefold())]
    kind = kind_of(key)
    name = dict(DETAILS)[key]
    if how != "blank" and not wanted:
        raise EditError(f"Type what to look for in {name}, or take that filter out.")
    test: Callable[[Train], bool]
    if how == "blank":
        def test(t: Train) -> bool:
            return not t[key]
    elif kind == "days":
        sets: List[Set[int]] = []
        for w in wanted:
            days = set(range(6)) if w == "sux" else timetable_days(w)
            if not days:
                raise EditError(f"'{w}' is not a days code. Type SX, SO, Su, FSX, MO or the day letters (MTWThFSSu).")
            sets.append(days)

        def test(t: Train) -> bool:
            return t.days in sets
    elif kind in ("date", "time"):
        if how in ("before", "after") and len(wanted) > 1:
            raise EditError(f"Type one {kind} for {name} {dict(HOW)[how]}.")
        values = [(_day(w) or _dt.date.min).toordinal() if kind == "date" else typed_time(w) for w in wanted]

        def test(t: Train) -> bool:
            day = read_date(t[key]) if kind == "date" else None
            have = _secs(t[key]) if kind == "time" else day.toordinal() if day else None
            return have is not None and (have in values if how == "is"
                                         else have < values[0] if how == "before" else have > values[0])
    else:
        texts: Dict[str, Tuple[str, ...]] = {}

        def of(place: str) -> Tuple[str, ...]:
            got = texts.get(place)
            if got is None:
                got = texts[place] = (place.casefold(), tt.place(place).casefold())
            return got

        def test(t: Train) -> bool:
            if kind == "where":
                calls = t.calls()
                have = [w for c in calls if key == "through" or c.kind != "P" for w in of(c.loc)]
            else:
                have = [*of(t[key])] if kind == "place" else [t[key].casefold()]
            return any(h == w if how == "is" else w in h if how == "has" else h.startswith(w)
                       for h in have for w in wanted)
    return test if how == rule.how else lambda t: not test(t)


def count_words(tt: Timetable, trains: Sequence[Train]) -> str:
    """'412 of 6,426 trains will be saved, 31 of them changed. 5 trains changed are not in it.'"""
    changed = {c.train for c in tt.changes()}
    here = len(changed & {t.n for t in trains})
    if not trains:
        return "No train fits this, so there is nothing to save."
    whole = len(trains) == len(tt.trains)
    said = (f"All {plural(len(trains), 'train')}" if whole and len(trains) > 1 else
            f"{len(trains):,} of {plural(len(tt.trains), 'train')}") + " will be saved"
    said += f", {here:,} of them changed." if here else ", none of them changed."
    left = len(changed) - here
    return said + (f" {plural(left, 'train')} you changed {'is' if left == 1 else 'are'} not in it." if left else "")
