"""A unit's day (DayDiagram) and its week (UnitWeek), as the unit reports follow them (split from
units.py, which still gives every name)."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

from rstools.days import DAYS


# --------------------------------------------------------------------------- #
# diagrams per day and the links between days
# --------------------------------------------------------------------------- #
@dataclass
class DayDiagram:
    day: int
    key: str
    fleet: str
    start_loc: str
    start_min: int
    end_loc: str
    end_min: int
    washes: int
    cets: int
    fuels: int
    fuel_times: List[int] = field(default_factory=list)   # minutes after the day's midnight of each FUEL
    standing: bool = False      # no train moves: the unit stands (berths) all day
    passenger: bool = False     # works at least one passenger train (class 1, 2 or 9)
    running_min: Optional[int] = None    # minutes the unit spends moving (None: not known, taken as running)
    stops: List[Tuple[str, int, int]] = field(default_factory=list)      # (location, arrives, departs) where it waits
    done: List[Tuple[str, str, int]] = field(default_factory=list)       # (WASH / CET / FUEL, location, minute)
    start_road: str = ""        # the platform or siding road it leaves from ('' if the print shows none)
    end_road: str = ""          # ... and stables on, with its place on it ('10F' front, '10R' rear)
    number: str = ""            # the diagram number without its depot ('209' of HE209)
    came_as: Tuple[str, ...] = ()       # the diagram numbers of the train it arrives in last, front first
    left_as: Tuple[str, ...] = ()       # ... and of the train it leaves in first
    assumed: bool = False       # (5.0.21) a WASH, CET or FUEL taken as done at the major depot it ends at

    @property
    def label(self) -> str:
        return f"{DAYS[self.day]} {self.key}"


@dataclass
class UnitWeek:
    """One unit followed through the days considered."""
    diagrams: List[DayDiagram]
    links: List[str] = field(default_factory=list)      # how each step was linked: 'XML' / 'berth' / 'inferred'
    inferred: List[dict] = field(default_factory=list)  # for each inferred link: where and why (see follow_units)
    checks: List[dict] = field(default_factory=list)    # next-day numbers missing, berths in another place
    could: Dict[str, List[str]] = field(default_factory=dict)    # WASH / CET / FUEL: where it could be added
    carry: bool = False         # the week repeats: days without a wash at its end run on into its start

    @property
    def whole_week(self) -> bool:
        """Followed from Monday to Sunday (DAYS 0 to 6)."""
        return bool(self.diagrams) and self.diagrams[0].day == 0 and self.diagrams[-1].day == 6

    @property
    def unchecked(self) -> bool:
        """Never held to the wash and CET limits (the owner, 22 Dec 2026): a MAINT unit (maintenance moves), and
        a unit that does not run on any day followed (it stands all week)."""
        return (any(d.fleet.upper() == "MAINT" for d in self.diagrams)
                or all(d.standing for d in self.diagrams))

    @property
    def washes(self) -> int:
        return sum(d.washes for d in self.diagrams)

    @property
    def cets(self) -> int:
        return sum(d.cets for d in self.diagrams)

    @property
    def wash_gap(self) -> int:
        """Most calendar days in a row the unit goes without a wash (a day it stables with no diagram counts). With
        `carry`, a unit followed from Monday to Sunday is taken as repeating: the days after its last wash run on
        into the days before its first (a unit never washed in the week goes all 7 days, and on). A unit followed
        for part of the week is not (5.0.21: one followed for a day, as a depot's units are, read as 7 days)."""
        if self.carry and self.whole_week:
            return self._carried_wash_gap()
        best = run = 0
        prev: Optional[DayDiagram] = None
        for d in self.diagrams:
            if prev is not None:
                run += max((d.day - prev.day) % 7 - 1, 0)
                best = max(best, run)           # the stabled days count even when this day has a wash
            run = 0 if d.washes else run + 1
            best = max(best, run)
            prev = d
        return best

    def _carried_wash_gap(self) -> int:
        ds = self.diagrams
        washed = [i for i, d in enumerate(ds) if d.washes]
        if not washed:
            return 7
        start = washed[0]
        best = run = 0
        for k in range(1, len(ds) + 1):               # round the week once, from the day after the first wash
            prev, d = ds[(start + k - 1) % len(ds)], ds[(start + k) % len(ds)]
            run += (d.day - prev.day - 1) % 7         # stabled days between them (6: one diagram, a week apart)
            best = max(best, run)
            run = 0 if d.washes else run + 1
            best = max(best, run)
        return best


    @property
    def cet_gap(self) -> int:
        """Most days in passenger service in a row without a CET (a day it stables, stands or only works empty
        trains does not count, and a CET on any day starts the count again)."""
        best = run = 0
        for d in self.diagrams:
            if d.cets:
                run = 0
            elif d.passenger:
                run += 1
                best = max(best, run)
        return best
