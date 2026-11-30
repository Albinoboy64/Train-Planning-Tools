"""Fuel for diesel units: how long each goes between fuellings over the week (split from units.py, which
still gives every name)."""
from __future__ import annotations

from typing import Sequence

from rstools.days import DAYS
from .units_model import DayDiagram, UnitWeek  # noqa: F401


FUEL_LIMIT = 48 * 60          # minutes: a diesel unit must be fuelled at least this often
WEEK = 7 * 1440


def _when(minute: int) -> str:
    """'WO 14:20' for a minute of the week."""
    minute %= WEEK
    return f"{DAYS[minute // 1440]} {minute % 1440 // 60:02d}:{minute % 60:02d}"


RUNNING_DAY_MIN = 120          # minutes moving in a day for it to count as a day the unit is really running


def _runs(x: DayDiagram) -> bool:
    return x.running_min is None or x.running_min >= RUNNING_DAY_MIN


def fuel_state(u: UnitWeek, days: Sequence[int]):
    """(fuel times, gaps (length, from, to), followed for the whole week, over-48-hour gaps, those of them with at
    least two days of real running). Times are minutes of the week."""
    full_week = len(days) == 7
    first = u.diagrams[0]
    fuels = sorted(x.day * 1440 + t for x in u.diagrams for t in x.fuel_times)
    start = first.day * 1440 + first.start_min
    end = u.diagrams[-1].day * 1440 + u.diagrams[-1].end_min
    whole = full_week and len(u.diagrams) == 7
    gaps = []
    if fuels:
        gaps += [(b - a, a, b) for a, b in zip(fuels, fuels[1:])]
        if whole:
            gaps.append((fuels[0] + WEEK - fuels[-1], fuels[-1], fuels[0] + WEEK))
        else:
            gaps.append((fuels[0] - start, start, fuels[0]))
            gaps.append((end - fuels[-1], fuels[-1], end))
    else:
        gaps.append((WEEK if whole else end - start, start, end))
    over = [g for g in gaps if g[0] > FUEL_LIMIT]
    real = [g for g in over if _running_days(u, g) >= 2]
    return fuels, gaps, whole, over, real


def _running_days(u: UnitWeek, gap) -> int:
    """Days touched by a gap on which the unit really runs (a day it only stands, or moves for under two hours,
    does not count)."""
    _length, a, b = gap
    days = set()
    for x in u.diagrams:
        for shift in (0, WEEK):
            lo = x.day * 1440 + shift
            if lo < b and lo + 1440 > a and _runs(x):
                days.add((x.day, shift))
    return len(days)


def fuel_over(u: UnitWeek, days: Sequence[int]) -> bool:
    """True if the unit goes more than 48 hours without fuel while really running for two or more days of it."""
    return bool(fuel_state(u, days)[4])
