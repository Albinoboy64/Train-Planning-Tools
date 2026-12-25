"""Late running from the real train times kept while Live was on (TRUST, kept day by day on this PC): each place's
reports, how many were on time, up to 5 minutes late and more, and the average and most minutes late; then the same
by hour of the day, by train, by service group and by day of the week. Evidence for a timetable change: where and when
the plan is not kept. The track map's Reports menu, the Timing Tools task and the late-running command all save it
through `run`."""
from __future__ import annotations

import datetime as _dt
import os
import time
from dataclasses import dataclass, field
from typing import Callable, Dict, Iterable, Iterator, List, Mapping, Optional, Sequence, Set, Tuple

from rstools.days import DAY_NAMES
from rstools.livefeed.model import Movement
from rstools.naming import plural

STEM = "Late running"
NONE_KEPT = "No live times are kept yet: switch Live trains on, and the real times are kept as trains run."
NONE_THEN = ("No live times are kept for the dates and days chosen. They are kept while Live trains is on, for the "
             "days set in Settings > Accounts and keys.")


class LateRunningError(Exception):
    """A plain-words reason the report could not be made."""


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


@dataclass
class Tallies:
    """The reports counted each way the report shows, in one pass."""
    places: Dict[str, Tally] = field(default_factory=dict)                   # TIPLOC
    hours: Dict[int, Tally] = field(default_factory=dict)                    # 0-23
    trains: Dict[Tuple[str, str], Tally] = field(default_factory=dict)       # (headcode, TRUST operator code)
    groups: Dict[Tuple[str, str], Tally] = field(default_factory=dict)       # (its first two characters, operator)
    weekdays: Dict[int, Tally] = field(default_factory=dict)                 # 0 = Monday
    days: Set[str] = field(default_factory=set)                              # 2026-12-01, each day reported on


def tally(movements: Iterable[Movement]) -> Tallies:
    """The tallies and the days reported on, in one pass (the reports may come a day at a time, never all held)."""
    out = Tallies()
    for m in movements:
        at = time.localtime(m.actual)
        out.days.add(time.strftime("%Y-%m-%d", at))
        if m.late is None or not m.tiploc:
            continue
        out.places.setdefault(m.tiploc, Tally()).add(m)
        out.hours.setdefault(at.tm_hour, Tally()).add(m)
        out.trains.setdefault((m.headcode, m.toc), Tally()).add(m)
        out.groups.setdefault((m.headcode[:2], m.toc), Tally()).add(m)
        out.weekdays.setdefault(at.tm_wday, Tally()).add(m)
    return out


def _operator(toc: str) -> str:
    """TRUST's operator code, with GTR named (the one this app is for)."""
    from rstools.livefeed.runrecord import GTR
    return f"GTR ({toc})" if toc in GTR else toc


def _worst_first(found: Mapping[Tuple[str, str], Tally]) -> List[list]:
    order = sorted(found.items(), key=lambda kv: (-(kv[1].minutes / kv[1].reports), kv[0]))
    return [[code, _operator(toc)] + t.row() for (code, toc), t in order]


def sections(got: Tallies, names: Callable[[str], str] = lambda t: t) -> list:
    """The report as sections (rstools.docexport.Section): places, latest first by average lateness; hours; trains and
    service groups, latest first; days of the week."""
    from rstools.docexport import Section
    places, hours = got.places, got.hours
    days = [f"{d[8:10]}/{d[5:7]}/{d[:4]}" for d in sorted(got.days)]    # (kept as 2026-12-01, shown as 01/12/2026)
    span = f"{days[0]} to {days[-1]}" if len(days) > 1 else (days[0] if days else "no days kept")
    note = ("From Network Rail's train movements (TRUST), kept on this PC while Live was on. On time includes early "
            "running; lateness is as TRUST reports it at each place.")
    order = sorted(places.items(), key=lambda kv: (-(kv[1].minutes / kv[1].reports), names(kv[0])))
    by_place = Section(f"Late running by place, {span}", ["Place", "TIPLOC"] + HEADERS,
                       [[names(tip), tip] + t.row() for tip, t in order], note=note)
    by_hour = Section("Late running by hour", ["Hour"] + HEADERS,
                      [[f"{h:02d}:00"] + hours[h].row() for h in sorted(hours)])
    each = ("Operator is TRUST's code for the train's operator, as operators use the same headcodes (blank where it "
            "was not kept). ")
    by_train = Section("Late running by train", ["Train", "Operator"] + HEADERS, _worst_first(got.trains),
                       note=each + "Trains counts each run of the headcode.")
    by_group = Section("Late running by service group", ["Service group", "Operator"] + HEADERS,
                       _worst_first(got.groups),
                       note=each + "A service group is the first two characters of the headcode.")
    by_day = Section("Late running by day of the week", ["Day"] + HEADERS,
                     [[DAY_NAMES[d]] + got.weekdays[d].row() for d in sorted(got.weekdays)],
                     note="The day of each report: a train running past midnight counts on both days.")
    return [by_place, by_hour, by_train, by_group, by_day]


TABS = ("By place", "By hour", "By train", "By service group", "By day of the week")


def write(path: str, secs: Sequence) -> str:
    """The report's sections as an Excel workbook, written safely; the path."""
    from rstools.fsutil import clean_cell
    from rstools.timetable.xlstyle import add_sheet, new_workbook, save
    wb = new_workbook()
    for sec, title in zip(secs, TABS):
        add_sheet(wb, title, sec.headers, [[clean_cell(c) for c in r] for r in sec.rows],
                  [24] + [12] * (len(sec.headers) - 1), formats={sec.headers.index("Average min late") + 1: "0.0"},
                  heading=sec.title, note=sec.note)
    save(wb, path, secs[0].title)
    return path


# ------------------------------------------------------------------------------------------------- the whole report
@dataclass
class Done:
    path: str
    summary: str


def kept_dates(folder: Optional[str] = None) -> Optional[Tuple[_dt.date, _dt.date]]:
    """The first and last days with real times kept on this PC (None: none kept)."""
    from rstools.livefeed import model
    days = model.kept_days(folder)
    return (_dt.date.fromisoformat(days[0]), _dt.date.fromisoformat(days[-1])) if days else None


def run(out_dir: str, name: str = "", dates: Optional[Tuple[_dt.date, _dt.date]] = None,
        weekdays: Sequence[int] = range(7), names: Optional[Mapping[str, str]] = None,
        folder: Optional[str] = None, log: Callable[[str], None] = lambda m: None,
        progress: Callable[[float, str], None] = lambda f, m: None) -> Done:
    """The late running report of the real times kept on this PC (`folder`: another folder of them), saved as Excel in
    `out_dir`, a new file: every day kept, or the reports between `dates` and on `weekdays`. `names`: places' names
    beside the shipped stations' (the map's own). The kept days are read one at a time."""
    from rstools.fsutil import DATES_WRONG_WAY, output_folder, unique_stem
    from rstools.livefeed import model
    from rstools.network import stations
    if dates is not None and dates[0] > dates[1]:
        raise LateRunningError(DATES_WRONG_WAY)
    if not weekdays:
        raise LateRunningError("Choose at least one day.")
    kept = max(len(model.kept_days(folder)), 1)
    some = dates is not None or len(set(weekdays)) < 7
    any_kept = False

    def reports() -> Iterator[Movement]:
        nonlocal any_kept
        for k, day in enumerate(model.kept_by_day(folder)):
            progress(0.9 * k / kept, "Reading the real times kept...")
            any_kept = any_kept or bool(day)
            for m in day:
                if some:
                    on = _dt.date.fromtimestamp(m.actual)
                    if on.weekday() not in weekdays or dates is not None and not dates[0] <= on <= dates[1]:
                        continue
                yield m
    got = tally(reports())
    if not any_kept:
        raise LateRunningError(NONE_KEPT)
    if not got.days:
        raise LateRunningError(NONE_THEN)
    called = {tip: place[0] for tip, place in stations.load().items()}
    called.update(names or {})
    progress(0.9, "Writing the workbook...")
    secs = sections(got, lambda tip: called.get(tip, tip))
    out = output_folder(out_dir)
    os.makedirs(out, exist_ok=True)
    path = os.path.join(out, unique_stem(out, name or STEM, (".xlsx",)) + ".xlsx")
    write(path, secs)
    progress(1.0, "Done")
    total = sum(t.reports for t in got.hours.values())
    late = sum(t.late_5 + t.late_more for t in got.hours.values())
    summary = (f"{plural(total, 'report')} from {plural(len(got.days), 'day')} at "
               f"{plural(len(got.places), 'location')}, {late:,} of them late.")
    log(summary)
    return Done(path, summary)
