"""The railway calendar: a date's financial year, control period, period (1-13) and day of the period.

The financial year runs from 1 April to 31 March. Period 1 starts on 1 April and ends on the first Saturday on or
after 26 April (26 to 32 days); periods 2 to 12 are four weeks each, Sunday to Saturday; period 13 runs from the
Sunday after period 12 to 31 March (25 to 32 days). Control periods are Network Rail's five-year funding periods
(CP1 1994-2001, CP2 2001-2004, CP3 2004-2009, then every five years: CP7 2024-2029).

The rule was checked on 2026-12-08 against OpenTrainTimes' Rail Date API (Rail Data Marketplace, P-a4da6f0b) on
17 dates from 1996 to 2034, each financial year's period 1 end and period 13 among them; nothing from the API is
kept in the app."""
from __future__ import annotations

import datetime as _dt
import re
from dataclasses import dataclass
from typing import List, Optional, Tuple

PERIODS = 13
FIRST_YEAR = 1994                       # CP1 starts in April 1994


class RailDateError(ValueError):
    pass


@dataclass(frozen=True)
class RailDate:
    year: int                           # the financial year's first calendar year: 2026 for 2026-27
    control_period: int                 # 0 before April 1994
    period: int                         # 1 to 13
    day: int                            # day of the period, from 1

    @property
    def financial_year(self) -> str:
        return year_label(self.year)

    @property
    def label(self) -> str:
        """'2026-27 P09 day 24'."""
        return f"{period_label(self.year, self.period)} day {self.day}"


def year_label(year: int) -> str:
    return f"{year}-{(year + 1) % 100:02d}"


def period_label(year: int, period: int) -> str:
    """'2026-27 P09', as GTR's loading files and the industry write a period."""
    return f"{year_label(year)} P{period:02d}"


def _year_of(date: _dt.date) -> int:
    return date.year if date >= _dt.date(date.year, 4, 1) else date.year - 1


def _p1_end(year: int) -> _dt.date:
    a = _dt.date(year, 4, 26)
    return a + _dt.timedelta(days=(5 - a.weekday()) % 7)


def control_period(year: int) -> int:
    if year < FIRST_YEAR:
        return 0
    if year < 2001:
        return 1
    if year < 2004:
        return 2
    return 3 + (year - 2004) // 5


def span(year: int, period: int) -> Tuple[_dt.date, _dt.date]:
    """The first and last dates of a period of the financial year starting in `year`."""
    if not 1 <= period <= PERIODS:
        raise RailDateError(f"A rail period is numbered 1 to {PERIODS}, not {period}.")
    p1 = _p1_end(year)
    if period == 1:
        return _dt.date(year, 4, 1), p1
    first = p1 + _dt.timedelta(days=1 + 28 * (period - 2))
    last = _dt.date(year + 1, 3, 31) if period == PERIODS else first + _dt.timedelta(days=27)
    return first, last


def rail_date(date: _dt.date) -> RailDate:
    year = _year_of(date)
    p1 = _p1_end(year)
    if date <= p1:
        period, day = 1, (date - _dt.date(year, 4, 1)).days + 1
    else:
        n = (date - p1).days - 1
        period = min(2 + n // 28, PERIODS)
        day = n - 28 * (period - 2) + 1
    return RailDate(year, control_period(year), period, day)


def periods_between(first: _dt.date, last: _dt.date) -> List[Tuple[int, int]]:
    """(year, period) of every rail period from the one holding `first` to the one holding `last`."""
    out: List[Tuple[int, int]] = []
    if last < first:
        return out
    r = rail_date(first)
    year, period = r.year, r.period
    while span(year, period)[0] <= last:
        out.append((year, period))
        year, period = (year + 1, 1) if period == PERIODS else (year, period + 1)
    return out


_TYPED = (re.compile(r"^(\d{4})\s*[-/]\s*(\d{2}|\d{4})\s*,?\s*p(?:eriod)?\s*(\d{1,2})$", re.I),
          re.compile(r"^p(?:eriod)?\s*(\d{1,2})\s*,?\s*(\d{4})\s*[-/]\s*(\d{2}|\d{4})$", re.I))


def parse_period(text: str) -> Tuple[int, int]:
    """(year, period) from '2026-27 P09', '2026/27 P9', 'P9 2026-27' or '2026-2027 period 9'."""
    t = re.sub(r"\s+", " ", (text or "").strip())
    year = period = end = None
    m = _TYPED[0].match(t)
    if m:
        year, end, period = int(m.group(1)), m.group(2), int(m.group(3))
    else:
        m = _TYPED[1].match(t)
        if m:
            period, year, end = int(m.group(1)), int(m.group(2)), m.group(3)
    if year is None or period is None or end is None or int(end) % 100 != (year + 1) % 100 \
            or (len(end) == 4 and int(end) != year + 1):
        raise RailDateError(f"The rail period '{t}' is not a period: use e.g. 2026-27 P09.")
    if not 1 <= period <= PERIODS:
        raise RailDateError(f"A rail period is numbered 1 to {PERIODS}, not {period}.")
    return year, period


def label_of(date: Optional[_dt.date]) -> str:
    """'2026-27 P09 day 24' (blank for no date)."""
    return rail_date(date).label if date else ""
