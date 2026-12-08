"""Late running from the real train times kept while Live was on (TRUST, kept day by day on this PC): each place's
reports, how many were on time, up to 5 minutes late and more, and the average and most minutes late; then the same
by hour of the day. Evidence for a timetable change: where and when the plan is not kept."""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Callable, Dict, Iterable, Optional, Set, Tuple

from rstools.livefeed.model import Movement


@dataclass
class Tally:
    reports: int = 0
    on_time: int = 0                # on time or early
    late_5: int = 0                 # 1 to 5 minutes late
    late_more: int = 0              # more than 5
    minutes: int = 0                # minutes late in all (early counts as 0)
    most: int = 0
    trains: set = field(default_factory=set)

    def add(self, m: Movement) -> None:
        late = m.late or 0
        self.reports += 1
        self.trains.add(m.train_id)
        if late <= 0:
            self.on_time += 1
        elif late <= 5:
            self.late_5 += 1
        else:
            self.late_more += 1
        self.minutes += max(late, 0)
        self.most = max(self.most, late)

    def row(self) -> list:
        """The counts and minutes as numbers (so they sort and add up in Excel); the share on time as a percentage."""
        mean = self.minutes / self.reports if self.reports else 0.0
        share = 100.0 * self.on_time / self.reports if self.reports else 0.0
        return [self.reports, len(self.trains), f"{share:.0f}%", self.late_5, self.late_more, round(mean, 1),
                self.most]


HEADERS = ["Reports", "Trains", "On time", "Up to 5 min late", "More than 5 min late", "Average min late",
           "Most min late"]


def tallies(movements: Iterable[Movement], wanted: Optional[Callable[[Movement], bool]] = None):
    """(by place: TIPLOC -> Tally, by hour: 0-23 -> Tally) of the reports with a lateness (and `wanted`)."""
    places, hours, _days = _tally(movements, wanted)
    return places, hours


def _tally(movements: Iterable[Movement], wanted: Optional[Callable[[Movement], bool]]
           ) -> Tuple[Dict[str, Tally], Dict[int, Tally], Set[str]]:
    """The tallies and the days reported on, in one pass (the reports may come a day at a time, never all held)."""
    places: Dict[str, Tally] = {}
    hours: Dict[int, Tally] = {}
    days: Set[str] = set()
    for m in movements:
        days.add(time.strftime("%Y-%m-%d", time.localtime(m.actual)))
        if m.late is None or not m.tiploc or (wanted is not None and not wanted(m)):
            continue
        places.setdefault(m.tiploc, Tally()).add(m)
        hours.setdefault(time.localtime(m.actual).tm_hour, Tally()).add(m)
    return places, hours, days


def sections(movements: Iterable[Movement], names: Callable[[str], str] = lambda t: t,
             wanted: Optional[Callable[[Movement], bool]] = None) -> list:
    """The report as sections (rstools.docexport.Section): places, latest first by average lateness; hours."""
    from rstools.docexport import Section
    places, hours, seen = _tally(movements, wanted)
    days = [f"{d[8:10]}/{d[5:7]}/{d[:4]}" for d in sorted(seen)]    # (kept as 2026-12-01, shown as 01/12/2026)
    span = f"{days[0]} to {days[-1]}" if len(days) > 1 else (days[0] if days else "no days kept")
    note = ("From Network Rail's train movements (TRUST), kept on this PC while Live was on. On time includes early "
            "running; lateness is as TRUST reports it at each place.")
    order = sorted(places.items(), key=lambda kv: (-(kv[1].minutes / kv[1].reports), names(kv[0])))
    by_place = Section(f"Late running by place, {span}", ["Place", "TIPLOC"] + HEADERS,
                       [[names(tip), tip] + t.row() for tip, t in order], note=note)
    by_hour = Section("Late running by hour", ["Hour"] + HEADERS,
                      [[f"{h:02d}:00"] + hours[h].row() for h in sorted(hours)])
    return [by_place, by_hour]


def write(path: str, movements: Iterable[Movement], names: Callable[[str], str] = lambda t: t,
          wanted: Optional[Callable[[Movement], bool]] = None) -> str:
    """The report as Excel, PDF or Word (by the path's ending), written safely; the path."""
    from rstools.fsutil import clean_cell
    from rstools.timetable.xlstyle import add_sheet, new_workbook, save
    secs = sections(movements, names, wanted)
    wb = new_workbook()
    for sec, title in zip(secs, ("By place", "By hour")):
        add_sheet(wb, title, sec.headers, [[clean_cell(c) for c in r] for r in sec.rows],
                  [24] + [12] * (len(sec.headers) - 1), formats={sec.headers.index("Average min late") + 1: "0.0"},
                  heading=sec.title, note=sec.note)
    save(wb, path, secs[0].title, secs)
    return path
