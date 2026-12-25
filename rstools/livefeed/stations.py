"""The delay check between two stations, with no XML (rstools.livefeed.delays with `Query.stations`): every train HSP
has from one station to another in a range of booked departure times, and how each kept its booked (public) times.
Until 5.0.49 this was a check of its own, Check running against the plan.

- By Train: each train's arrival at the second station: days run, arrivals recorded, on time, up to 5 and more than 5
  minutes late, the average and most minutes late, and days with no arrival (cancelled or not recorded); then the
  delay check's measures between the two stations, PPM and CaSL counted at the second one.
- Time Lost Between Stations: each stretch between two calls, in line order: the booked and actual minutes from
  departure to arrival on average, the minutes lost (gained when negative), the runs that lost 2 minutes or more and
  the most lost. Where the plan's running times are too tight.
HSP's times are to the minute (Darwin's public times), so a train counts as on time when it arrives in the booked
minute or earlier."""
from __future__ import annotations

import datetime as _dt
import itertools
from collections import defaultdict
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any, Callable, Dict, List, Optional, Tuple

from rstools.days import day_type
from rstools.naming import plural

from .hsp import Call, Run, Service

if TYPE_CHECKING:
    from .delays import Day, Found, Query

LOST = 2                                # minutes lost on a stretch that a run counts in 'or more'


def _mins(t: str) -> Optional[int]:
    return int(t[:2]) * 60 + int(t[2:]) if t else None


def _after(base: Optional[int], t: Optional[int]) -> Optional[int]:
    """`t` carried past midnight when it is well before `base` (a train running over midnight)."""
    if base is None or t is None:
        return t
    return t + 1440 if t < base - 720 else t


def _late(booked: str, actual: str) -> Optional[int]:
    b, a = _mins(booked), _mins(actual)
    if b is None or a is None:
        return None
    a = _after(b, a)
    if a is not None and a > b + 720:                       # (early, before midnight, for a train booked after)
        a -= 1440
    return (a - b) if a is not None else None


@dataclass
class Tally:
    days: int = 0
    known: int = 0
    on_time: int = 0
    late_5: int = 0
    late_more: int = 0
    minutes: int = 0
    most: int = 0

    def add(self, late: Optional[int]) -> None:
        self.days += 1
        if late is None:
            return
        self.known += 1
        late = max(late, 0)
        self.minutes += late
        self.most = max(self.most, late)
        if late == 0:
            self.on_time += 1
        elif late <= 5:
            self.late_5 += 1
        else:
            self.late_more += 1

    def row(self) -> list:
        avg = round(self.minutes / self.known, 1) if self.known else None
        return [self.days, self.known, self.on_time, self.late_5, self.late_more, avg,
                self.most if self.known else None, self.days - self.known]


def _part(run: Run, frm: str, to: str) -> List[Call]:
    """The run's calls from the first station to the second (empty when it does not call at both in that order)."""
    crs = [c.crs for c in run.calls]
    if frm not in crs or to not in crs:
        return []
    a = crs.index(frm)
    b = crs.index(to, a) if to in crs[a:] else -1
    return run.calls[a:b + 1] if b > a else []


def _ends(c: Call) -> Tuple[Optional[int], Optional[int]]:
    """Where a stretch ends at a call, booked and actual, like with like so both cover the same span: the arrivals,
    or the departures when the call has no arrival at all (neither booked nor recorded). (None, None) when only one
    arrival is known: an actual departure would add the dwell to the actual time."""
    if c.pta or c.ata:
        return (_mins(c.pta), _mins(c.ata)) if c.pta and c.ata else (None, None)
    return _mins(c.ptd), _mins(c.atd)


@dataclass
class Between:
    """What HSP gave between the two stations: its trains, each run read, and what was not."""
    services: List[Service]
    runs: Dict[str, Run]                       # by RID
    days: Dict[str, "Day"]                     # by RID: every run, one with nothing recorded too
    missing: List[str] = field(default_factory=list)
    unread: int = 0
    ended: str = ""                            # why the query ended part way
    through: List["Day"] = field(default_factory=list)        # the runs with calls at both stations


TRAIN_HEADERS = ["Booked departure", "From", "Booked arrival", "To", "Train from", "Train to", "Operator",
                 "Days run", "Arrivals recorded", "On time", "Up to 5 min late", "More than 5 min late",
                 "Average min late", "Most min late", "No arrival recorded", "Station stops recorded"]
STRETCH_HEADERS = ["From", "From CRS", "To", "To CRS", "Runs", "Booked (min)", "Actual (min)", "Lost (min)",
                   f"Runs losing {LOST} min or more", "Most lost (min)"]


def _hh(t: str) -> str:
    return f"{t[:2]}:{t[2:]}" if t else ""


def by_train(q: "Query", found: "Found") -> List[list]:
    from .delays import Measures
    assert q.stations is not None and found.between is not None
    frm, to, got = q.stations.frm, q.stations.to, found.between
    rows: List[list] = []
    for svc in got.services:
        tally, m = Tally(), Measures()
        for rid in svc.rids:
            run = got.runs.get(rid)
            part = _part(run, frm, to) if run is not None else []
            tally.add(_late(part[-1].pta, part[-1].ata) if part else None)
            m.add(got.days[rid])
        rows.append([_hh(svc.ptd), found.names(frm), _hh(svc.pta), found.names(to), found.names(svc.origin),
                     found.names(svc.destination), svc.toc] + tally.row() + [m.stops] + m.figures()[:5])
    return rows


def stretches(q: "Query", found: "Found") -> List[list]:
    """The time lost between each two calls, from departure to the next arrival, in line order."""
    assert q.stations is not None and found.between is not None
    times: Dict[Tuple[str, str], List[Tuple[int, int]]] = defaultdict(list)      # (booked, actual) minutes
    place: Dict[str, List[int]] = defaultdict(list)          # station -> its positions along the runs (line order)
    for svc in found.between.services:
        for rid in svc.rids:
            run = found.between.runs.get(rid)
            part = _part(run, q.stations.frm, q.stations.to) if run is not None else []
            for i, c in enumerate(part):
                place[c.crs].append(i)
            for a, b in itertools.pairwise(part):
                dep_b, dep_a = _mins(a.ptd), _mins(a.atd)
                arr_b, arr_a = _ends(b)
                booked, actual = _after(dep_b, arr_b), _after(dep_a, arr_a)
                if booked is None or actual is None or dep_b is None or dep_a is None:
                    continue
                times[(a.crs, b.crs)].append((booked - dep_b, actual - dep_a))
    order = {crs: sum(p) / len(p) for crs, p in place.items()}
    rows: List[list] = []
    for (a_crs, b_crs), got in sorted(times.items(), key=lambda kv: (order.get(kv[0][0], 0), kv[0])):
        n, lost = len(got), [act - bkd for bkd, act in got]
        rows.append([found.names(a_crs), a_crs, found.names(b_crs), b_crs, n, round(sum(b for b, _a in got) / n, 1),
                     round(sum(a for _b, a in got) / n, 1), round(sum(lost) / n, 1),
                     sum(1 for x in lost if x >= LOST), max(lost)])
    return rows


def station_names() -> Callable[[str], str]:
    """CRS -> the station's name (from the built-in CRS and TIPLOC lists), or the code itself."""
    from rstools.statspack.loadings import crs_table
    from rstools.timetable.base import load_tiplocs
    tips, names = crs_table(), load_tiplocs()

    def name(crs: str) -> str:
        for tip in tips.get(crs, []):
            if names.get(tip):
                return names[tip]
        return crs
    return name


def described(q: "Query", names: Callable[[str], str]) -> str:
    """'Brighton to London Victoria, departing 07:00 to 10:00'."""
    s = q.stations
    assert s is not None
    return f"{names(s.frm)} to {names(s.to)}, departing {_hh(s.t1)} to {_hh(s.t2)}"


def problem(q: "Query") -> str:
    """What stops the check between two stations ('' when it can run), in plain words."""
    from . import hsp
    from .delays import dates_in
    s = q.stations
    assert s is not None
    if q.source == "live":
        return "Choose HSP: Live records need the timetable's XML."
    if q.compare:
        return "A second range of dates needs the timetable's XML."
    dates = dates_in(q.d1, q.d2, q.weekdays)
    return hsp.check_query(s.frm, s.to, s.t1, s.t2, q.d1, q.d2,
                           day_type(dates[0].weekday() if dates else q.weekdays[0]))


def _services(q: "Query", key: str, cache: Any, progress: Callable[[float, str], None], stop: Callable[[], bool],
              opener: Any) -> List[Service]:
    """HSP's trains between the two stations on the days chosen, asked by kind of day; an answer about days long
    settled is kept with the delay check's (delays._Cache)."""
    from . import hsp
    from .delays import EMPTY_DAYS, SETTLED_DAYS, dates_in
    s = q.stations
    assert s is not None
    dates = {d.strftime("%Y%m%d") for d in dates_in(q.d1, q.d2, q.weekdays)}
    kinds = [k for k in hsp.DAY_TYPES if any(day_type(d.weekday()) == k for d in dates_in(q.d1, q.d2, q.weekdays))]
    age = (_dt.date.today() - q.d2).days
    merged: Dict[Tuple[str, str, str, str, str], Service] = {}
    some = len({d for d in q.weekdays if d < 5}) < 5             # (some weekdays only: told apart by the RID's date)
    for n, kind in enumerate(kinds):
        k = "|".join((s.frm, s.to, kind, s.t1, s.t2, q.d1.isoformat(), q.d2.isoformat(), ",".join(s.tocs) or "all"))
        kept = cache.metrics.get(k)
        if kept is not None:
            svcs = [Service(o, d, ptd, pta, toc, list(rid)) for o, d, ptd, pta, toc, rid in kept]
        else:
            svcs = hsp.services(key, s.frm, s.to, s.t1, s.t2, q.d1, q.d2, kind, s.tocs, opener, stop,
                                lambda i, of, at=n: progress(                    # type: ignore[misc]
                                    0.02 + 0.18 * (at + i / of) / len(kinds),
                                    f"Asking HSP for the trains (part {i + 1:,} of {of:,})..." if i < of
                                    else "Asking HSP for the trains..."))
            if age > EMPTY_DAYS or svcs and age > SETTLED_DAYS:
                cache.metrics[k] = [[v.origin, v.destination, v.ptd, v.pta, v.toc, v.rids] for v in svcs]
                cache.dirty.add("metrics.json.gz")
        for v in svcs:
            one = merged.setdefault((v.ptd, v.pta, v.origin, v.destination, v.toc),
                                    Service(v.origin, v.destination, v.ptd, v.pta, v.toc))
            one.rids += [r for r in v.rids if r[:8] in dates or not (some and kind == "WEEKDAY")]
    out = [merged[k] for k in sorted(merged)]
    for v in out:
        v.rids = sorted(dict.fromkeys(v.rids))
    return [v for v in out if v.rids]


def read(q: "Query", key: str, progress: Callable[[float, str], None] = lambda f, m: None,
         log: Callable[[str], None] = lambda m: None, stop: Callable[[], bool] = lambda: False, opener: Any = None,
         folder: Optional[str] = "") -> "Found":
    """Ask HSP for the trains between the two stations and each run's details (`folder`: where HSP's answers are
    kept, as delays.hsp_days). HspError in plain words."""
    from . import hsp
    from .delays import HSP, SETTLED_DAYS, Day, Found, Service as Train, Version, _Cache, _hsp_day, cache_dir
    from rstools.clock import cif_secs
    s = q.stations
    assert s is not None
    cache = _Cache(cache_dir() if folder == "" else folder)
    progress(0.02, "Asking HSP for the trains...")
    svcs = _services(q, key, cache, progress, stop, opener)
    rids = [r for v in svcs for r in v.rids]
    if not rids:
        raise hsp.HspError(f"HSP has no trains from {s.frm} to {s.to} at those times and dates. Check the stations "
                           "(three-letter codes), times and dates.")
    log(f"HSP: {plural(len(svcs), 'train')}, {plural(len(rids), 'run')}.")
    runs: Dict[str, Run] = {}
    for rid in rids:
        run = cache.run(rid, _rid_date(rid, q.d1))
        if run is not None:
            runs[rid] = run
    todo = [r for r in rids if r not in runs]
    got = hsp.all_details(key, todo, lambda n, of: progress(0.2 + 0.7 * n / of, f"Reading run {n:,} of {of:,}..."),
                          opener, stop) if todo else hsp.Details([], [])
    today = _dt.date.today()
    for run in got.runs:
        runs[run.rid] = run
        when = _rid_date(run.rid, q.d1)
        if (today - when).days > SETTLED_DAYS:               # (HSP fills in a day over the days after it)
            cache.keep(run, when)
    cache.save_or_say(log)
    names = station_names()
    here = {s.frm: s.frm, s.to: s.to}
    between = Between(svcs, runs, {}, got.missing, len(got.unread), got.ended)
    planned: Dict[Train, int] = defaultdict(int)
    for v in svcs:
        train = Train(f"{names(v.origin)} to {names(v.destination)}", s.frm, s.to, cif_secs(v.ptd), cif_secs(v.pta))
        for rid in v.rids:
            planned[train] += 1
            when, found_run = _rid_date(rid, q.d1), runs.get(rid)
            if found_run is not None and found_run.date is not None:
                when = found_run.date
            if found_run is None:
                between.days[rid] = Day(train, when, HSP, [], None)
                continue
            if s.frm not in {c.crs for c in found_run.calls}:           # (its other calls are not between the two)
                between.days[rid] = Day(train, when, HSP, [], None, [c.reason for c in found_run.calls if c.reason])
                continue
            between.days[rid] = _hsp_day(Version(train, (), None), when, found_run, here)
            if _part(found_run, s.frm, s.to):
                between.through.append(between.days[rid])
    notes = [f"Found: {plural(len(svcs), 'train')}, {plural(len(between.through), 'run')} with times at both stations."]
    if got.missing:
        notes.append(f"HSP gave no details for {plural(len(got.missing), 'run')} (e.g. "
                     f"{', '.join(list(got.missing)[:5])}); they count as no arrival recorded.")
    if got.unread:
        notes.append(cut_short(len(got.unread)) + " Run the check again for complete figures.")
    return Found([], dict(planned), list(between.days.values()), names, notes, between)


def _rid_date(rid: str, otherwise: _dt.date) -> _dt.date:
    """The date a RID starts with (HSP's run IDs do)."""
    try:
        return _dt.datetime.strptime(rid[:8], "%Y%m%d").date()
    except ValueError:
        return otherwise


def cut_short(unread: int) -> str:
    """The note for a query that ended part way, with this many runs not read."""
    return (f"The query to HSP ended part way, so {plural(unread, 'run')} {'was' if unread == 1 else 'were'} not "
            "read; they count as no arrival recorded.")
