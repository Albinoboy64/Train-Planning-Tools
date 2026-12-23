"""Running against the plan, from HSP (rstools.livefeed.hsp): how trains between two stations kept their booked
(public) times on past days, and where they lost time.

- Running by Train: each train's arrival at the second station: days run, arrivals recorded, on time, up to 5 and
  more than 5 minutes late, the average and most minutes late, and days with no arrival (cancelled or not recorded).
- Time Lost Between Stations: each stretch between two calls from the first station to the second, in line order:
  the booked and actual minutes from departure to arrival on average, the minutes lost (gained when negative), the
  runs that lost 2 minutes or more and the most lost. Where the plan's running times are too tight.
- Dwells: each call between them: the booked and actual minutes stood, on average, and how often 2 minutes or more
  over. A train arriving early is counted from its booked arrival (waiting for its booked departure is not over).
- Delay Reasons: the reason codes Darwin gave for late running or cancellation at those calls, in words
  (rstools.livefeed.reasons), with how often.
HSP's times are to the minute (Darwin's public times), so a train counts as on time when it arrives in the booked
minute or earlier."""
from __future__ import annotations

import datetime as _dt
import itertools
from collections import defaultdict
from dataclasses import dataclass, field
from typing import Callable, Dict, List, Optional, Sequence, Tuple

from rstools.naming import plural

from .hsp import DAY_TYPES, SOURCE, Call, Details, Run, Service

LOST = 2                                # minutes lost (or stood over) that a run counts in 'or more'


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


@dataclass
class Spread:
    booked: List[int] = field(default_factory=list)
    actual: List[int] = field(default_factory=list)

    def add(self, booked: int, actual: int) -> None:
        self.booked.append(booked)
        self.actual.append(actual)

    def row(self) -> list:
        n = len(self.booked)
        lost = [a - b for a, b in zip(self.actual, self.booked)]
        return [n, round(sum(self.booked) / n, 1), round(sum(self.actual) / n, 1), round(sum(lost) / n, 1),
                sum(1 for x in lost if x >= LOST), max(lost)]


def _part(run: Run, frm: str, to: str) -> List[Call]:
    """The run's calls from the first station to the second (empty when it does not call at both in that order)."""
    crs = [c.crs for c in run.calls]
    if frm not in crs or to not in crs:
        return []
    a = crs.index(frm)
    b = crs.index(to, a) if to in crs[a:] else -1
    return run.calls[a:b + 1] if b > a else []


def calls_between(run: Run, frm: str, to: str) -> List[Call]:
    """The run's calls from the first station to the second, as the report counts them (empty when it does not call
    at both in that order): for Side by side, which lists each run."""
    return _part(run, frm, to)


def minutes_late(booked: str, actual: str) -> Optional[int]:
    """Minutes late (early when negative) of an actual public time against the booked one ('HHMM'), carried over
    midnight as the report does; None when either is not known."""
    return _late(booked, actual)


def _ends(c: Call) -> Tuple[Optional[int], Optional[int]]:
    """Where a stretch ends at a call, booked and actual, like with like so both cover the same span: the arrivals,
    or the departures when the call has no arrival at all (neither booked nor recorded). (None, None) when only one
    arrival is known: an actual departure would add the dwell to the actual time."""
    if c.pta or c.ata:
        return (_mins(c.pta), _mins(c.ata)) if c.pta and c.ata else (None, None)
    return _mins(c.ptd), _mins(c.atd)


@dataclass
class Result:
    by_train: List[list]
    stretches: List[list]
    dwells: List[list]
    reasons: List[list]
    trains: int
    runs: int


def analyse(svcs: Sequence[Service], runs: Sequence[Run], frm: str, to: str,
            names: Callable[[str], str] = lambda c: c) -> Result:
    by_rid = {r.rid: r for r in runs}
    by_train: List[list] = []
    stretch: Dict[Tuple[str, str], Spread] = defaultdict(Spread)
    dwell: Dict[str, Spread] = defaultdict(Spread)
    reasons: Dict[str, int] = defaultdict(int)
    place: Dict[str, List[int]] = defaultdict(list)          # station -> its positions along the runs (line order)
    used = 0
    for svc in svcs:
        tally = Tally()
        for rid in svc.rids:
            run = by_rid.get(rid)
            part = _part(run, frm, to) if run is not None else []
            if not part:
                tally.add(None)
                continue
            used += 1
            end = part[-1]
            tally.add(_late(end.pta, end.ata))
            for i, c in enumerate(part):
                place[c.crs].append(i)
                if c.reason:
                    reasons[c.reason] += 1
            for a, b in itertools.pairwise(part):
                dep_b, dep_a = _mins(a.ptd), _mins(a.atd)
                arr_b, arr_a = _ends(b)
                if None in (dep_b, dep_a, arr_b, arr_a):
                    continue
                booked = _after(dep_b, arr_b)
                actual = _after(dep_a, arr_a)
                if booked is not None and actual is not None and dep_b is not None and dep_a is not None:
                    stretch[(a.crs, b.crs)].add(booked - dep_b, actual - dep_a)
            for c in part[1:-1]:
                pta, ptd = _mins(c.pta), _mins(c.ptd)
                arr_late, dep_late = _late(c.pta, c.ata), _late(c.ptd, c.atd)
                db = _after(pta, ptd)
                if pta is None or db is None or arr_late is None or dep_late is None:
                    continue
                booked = db - pta                # stood from the booked arrival, or the real one when it was late:
                stood = booked + dep_late - max(arr_late, 0)    # waiting after arriving early is not counted
                dwell[c.crs].add(booked, stood)
        by_train.append([_hh(svc.ptd), names(frm), _hh(svc.pta), names(to), names(svc.origin),
                         names(svc.destination), svc.toc] + tally.row())
    order = {crs: sum(p) / len(p) for crs, p in place.items()}
    stretches = [[names(a), a, names(b), b] + s.row()
                 for (a, b), s in sorted(stretch.items(), key=lambda kv: (order.get(kv[0][0], 0), kv[0]))]
    dwells = [[names(c), c] + s.row() for c, s in sorted(dwell.items(), key=lambda kv: (order.get(kv[0], 0), kv[0]))]
    from .reasons import name
    reason_rows = [[code, name(code), n] for code, n in sorted(reasons.items(), key=lambda kv: (-kv[1], kv[0]))]
    return Result(by_train, stretches, dwells, reason_rows, len(svcs), used)


def _hh(t: str) -> str:
    return f"{t[:2]}:{t[2:]}" if t else ""


TRAIN_HEADERS = ["Booked departure", "From", "Booked arrival", "To", "Train from", "Train to", "Operator",
                 "Days run", "Arrivals recorded", "On time", "Up to 5 min late", "More than 5 min late",
                 "Average min late", "Most min late", "No arrival recorded"]
STRETCH_HEADERS = ["From", "From CRS", "To", "To CRS", "Runs", "Booked (min)", "Actual (min)", "Lost (min)",
                   f"Runs losing {LOST} min or more", "Most lost (min)"]
DWELL_HEADERS = ["Station", "CRS", "Runs", "Booked dwell (min)", "Actual dwell (min)", "Over (min)",
                 f"Runs {LOST} min or more over", "Most over (min)"]
REASON_HEADERS = ["Reason code", "Reason", "Calls"]


def default_stem(frm: str, to: str, d1: _dt.date, d2: _dt.date) -> str:
    return f"Running against the plan {frm}-{to} {d1:%d-%m-%Y} to {d2:%d-%m-%Y}"


def write(path: str, res: Result, query: dict, missing: Sequence[str] = (), unread: int = 0) -> str:
    """The report as Excel (the path's ending .xlsx), written safely; the path."""
    from rstools.docexport import Section
    from rstools.fsutil import clean_cell
    from rstools.timetable.xlstyle import add_sheet, new_workbook, save
    span = f"{query['from_date']:%d/%m/%Y} to {query['to_date']:%d/%m/%Y}"
    what = (f"{query['from_name']} to {query['to_name']}, departing {_hh(query['from_time'])} to "
            f"{_hh(query['to_time'])}, {DAY_TYPES[query['days']].lower()} {span}")
    note = (f"From {SOURCE}. Booked and actual public times, to the minute: a train is on time when it arrives in "
            "the booked minute or earlier.")
    secs = [Section(f"Running by train: {what}", TRAIN_HEADERS, res.by_train, note=note),
            Section("Time lost between stations (booked and actual minutes from departure to the next arrival, "
                    "on average)", STRETCH_HEADERS, res.stretches,
                    note="Lost is the actual minutes less the booked, on average; a negative figure is time gained."),
            Section("Dwells (booked and actual minutes stood at each call, on average)", DWELL_HEADERS, res.dwells,
                    note="A train that arrives early is counted from its booked arrival, so waiting for its booked "
                         "departure is not time over."),
            Section("Delay reasons at these calls (Darwin's late running and cancellation codes)", REASON_HEADERS,
                    res.reasons, note="Reasons in words from National Rail's Darwin reference data, via the Open "
                                      "Rail Data wiki (CC BY-SA 4.0).")]
    notes = [[f"Query: {what}" + (f", operators {', '.join(query['tocs'])}" if query.get("tocs") else "") + "."],
             [f"Trains: {plural(res.trains, 'train')}, {plural(res.runs, 'run')} with times at both stations."],
             [f"Source: {SOURCE}. Shared under its Rail Data Marketplace licence (not to be resold as it is)."]]
    if missing:
        notes.append([f"HSP gave no details for {plural(len(missing), 'run')} (e.g. "
                      f"{', '.join(list(missing)[:5])}); they count as no arrival recorded."])
    if unread:
        notes.append([cut_short(unread) + " Run the check again for complete figures."])
    secs.append(Section("Notes", ["Note"], notes))
    wb = new_workbook()
    widths = {"Running by Train": [10, 20, 10, 20, 20, 20, 9], "Time Lost Between Stations": [22, 9, 22, 9],
              "Dwells": [22, 9], "Delay Reasons": [12, 60, 10], "Notes": [120]}
    for sec, title in zip(secs, widths):
        cols = widths[title] + [12] * (len(sec.headers) - len(widths[title]))
        fmts = {i + 1: "0.0" for i, h in enumerate(sec.headers) if h.startswith(("Average", "Booked (", "Actual (",
                                                                               "Lost (", "Booked dwell",
                                                                               "Actual dwell", "Over ("))}
        add_sheet(wb, title, sec.headers, [[clean_cell(c) for c in r] for r in sec.rows], cols, formats=fmts,
                  heading=sec.title, note=sec.note)
    save(wb, path, secs[0].title, secs)
    return path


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


@dataclass
class Fetched:
    """What HSP gave for a query: its trains, and each run's details (with the runs it gave nothing for, and those
    not read when the query ended part way)."""
    services: List[Service]
    details: Details


def fetch(key: str, frm: str, to: str, from_time: str, to_time: str, from_date: _dt.date, to_date: _dt.date,
          days: str, tocs: Sequence[str] = (), progress: Callable[[float, str], None] = lambda f, m: None,
          log: Callable[[str], None] = lambda m: None, stop: Callable[[], bool] = lambda: False,
          opener=None) -> Fetched:
    """Ask HSP for the trains between two stations and each run's details (the report's and Side by side's
    reading). HspError in plain words."""
    from . import hsp
    frm, to = frm.strip().upper(), to.strip().upper()
    problem = hsp.check_query(frm, to, from_time, to_time, from_date, to_date, days)
    if problem:
        raise hsp.HspError(problem)
    progress(0.02, "Asking HSP for the trains...")
    svcs = hsp.services(key, frm, to, from_time, to_time, from_date, to_date, days, tocs, opener, stop,
                        lambda n, of: progress(0.02 + 0.18 * n / of, f"Asking HSP for the trains (part {n + 1:,} "
                                               f"of {of:,})..." if n < of else "Asking HSP for the trains..."))
    rids = [r for s in svcs for r in s.rids]
    if not rids:
        raise hsp.HspError(f"HSP has no trains from {frm} to {to} at those times and dates. Check the stations "
                           "(three-letter codes), times and dates.")
    log(f"HSP: {plural(len(svcs), 'train')}, {plural(len(rids), 'run')}.")
    got = hsp.all_details(key, rids, lambda n, of: progress(0.2 + 0.7 * n / of, f"Reading run {n:,} of {of:,}..."),
                          opener, stop)
    return Fetched(list(svcs), got)


def run(key: str, frm: str, to: str, from_time: str, to_time: str, from_date: _dt.date, to_date: _dt.date,
        days: str, out_dir: str, name: str = "", tocs: Sequence[str] = (),
        progress: Callable[[float, str], None] = lambda f, m: None, log: Callable[[str], None] = lambda m: None,
        stop: Callable[[], bool] = lambda: False, opener=None) -> Tuple[str, str, str]:
    """Ask HSP and save the report: (path, summary, warning). The warning is '' unless the query ended part way (the
    runs read by then are reported). HspError in plain words."""
    import os

    from rstools.fsutil import output_folder, unique_stem
    frm, to = frm.strip().upper(), to.strip().upper()
    fetched = fetch(key, frm, to, from_time, to_time, from_date, to_date, days, tocs, progress, log, stop, opener)
    svcs, got = fetched.services, fetched.details
    names = station_names()
    res = analyse(svcs, got.runs, frm, to, names)
    folder = output_folder(out_dir)
    os.makedirs(folder, exist_ok=True)
    stem = unique_stem(folder, name or default_stem(frm, to, from_date, to_date), (".xlsx",))
    path = os.path.join(folder, stem + ".xlsx")
    progress(0.95, "Saving...")
    write(path, res, {"from_name": names(frm), "to_name": names(to), "from_time": from_time, "to_time": to_time,
                      "from_date": from_date, "to_date": to_date, "days": days, "tocs": list(tocs)}, got.missing,
          len(got.unread))
    worst = max(res.stretches, key=lambda r: r[7], default=None)
    summary = f"{plural(res.trains, 'train')}, {plural(res.runs, 'run')}"
    if worst is not None and worst[7] > 0:
        summary += f"; most time lost {worst[0]} to {worst[2]}, {worst[7]:.1f} min on average"
    warning = f"{cut_short(len(got.unread))} {got.ended}" if got.unread else ""
    if not res.runs:
        warning = " ".join(t for t in ("Nothing was measured: no runs were found.", warning) if t)
    return path, summary + ".", warning


def cut_short(unread: int) -> str:
    """The note for a query that ended part way, with this many runs not read."""
    return (f"The query to HSP ended part way, so {plural(unread, 'run')} {'was' if unread == 1 else 'were'} not "
            "read; they count as no arrival recorded.")
