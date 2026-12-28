"""List the trains at chosen locations (17 Dec 2026, the owner): every train that calls, stops or passes at each
chosen location on a date or over a range of dates, a tab for each location, with its times there, planned dwell,
platform, line, operator and stock; filtered by operator and by kind (passenger calls, other stops, passes, empty
stock). Optionally compared with another date or another timetable (each train paired with its version there, the
changes and the dwell difference named), and given the real dwells recorded on those dates (from HSP and Live's
records, for a timetable that has run).

Which trains run on a date is decided as the delay check decides it (rstools.livefeed.delays.running_on): the
date's weekday in the train's days, the date within its validity, and an STP (or draft) version over the LTP one.
Several files can be given for one timetable: its LTP XML, any STP XMLs and other operators' files (XML, VPT, CIF
or F3 print), read as the station book reads them (rstools.stationbook.read_plan).

No window code: the window and the command line both call run()."""
from __future__ import annotations

import datetime as _dt
import os
import statistics
from collections import defaultdict
from dataclasses import dataclass, field
from typing import Callable, Dict, List, Optional, Sequence, Set, Tuple

from rstools.naming import nonzero, plural

Progress = Callable[[float, str], None]
Log = Callable[[str], None]

CALLS, STOPS, PASSES, ECS = "calls", "stops", "passes", "ecs"
KINDS = (CALLS, STOPS, PASSES, ECS)
KIND_WORDS = {CALLS: "Passenger calls", STOPS: "Other stops", PASSES: "Passing", ECS: "Empty stock"}
OPERATORS = ("SNGX", "TLGN", "Other")
SOURCES = ("", "both", "hsp", "live")
MOST_DAYS = 400                     # dates in one run (a year and a bit)


class PlaceListError(Exception):
    """A list that cannot be made, in plain words."""


@dataclass(frozen=True)
class Query:
    files: Tuple[str, ...]                      # the timetable: its LTP XML, STP XMLs, other operators' files
    places: Tuple[str, ...]                     # names, TIPLOCs or CRS codes, a tab each
    d1: _dt.date
    d2: _dt.date
    weekdays: Tuple[int, ...] = (0, 1, 2, 3, 4, 5, 6)
    kinds: Tuple[str, ...] = (CALLS, STOPS, PASSES, ECS)
    operators: Tuple[str, ...] = ()             # SNGX, TLGN, Other or another operator's code; none: all
    compare_files: Tuple[str, ...] = ()         # another timetable to compare with ('' none: the same files)
    compare_date: Optional[_dt.date] = None     # ... on this date (with one date listed)
    real: str = ""                              # real dwells from 'both', 'hsp' or 'live' records ('' none)


@dataclass
class Row:
    """A train at a location on one date."""
    date: _dt.date
    headcode: str
    train_id: str
    operator: str
    kind: str                                   # Call, Stop or Pass
    passenger: bool
    origin: str                                 # TIPLOCs
    origin_dep: Optional[int]
    dest: str
    dest_arr: Optional[int]
    loc: str
    arr: Optional[int]                          # working times, seconds from the train's day's midnight
    dep: Optional[int]
    arr_pub: Optional[int]
    dep_pub: Optional[int]
    plat: str
    line: str
    stock: str
    plan: str                                   # LTP, STP
    train: object = None                        # rstools.stationbook.Train
    real: Optional[Tuple[Optional[float], Optional[float], int]] = None    # real dwell: median, most, days
    started: Optional[_dt.date] = None          # the train's own day, when it set off the day before the date

    @property
    def at(self) -> int:
        """Its time there on the row's date, to sort by (a train from the day before is there after midnight)."""
        for t in (self.arr, self.dep):
            if t is not None:
                return t - (DAY if self.started is not None else 0)
        return 0

    @property
    def run_day(self) -> _dt.date:
        """The date the train ran from (its records are filed under it)."""
        return self.started or self.date

    @property
    def dwell(self) -> Optional[int]:
        if self.kind == "Pass" or self.arr is None or self.dep is None:
            return None
        return self.dep - self.arr


# ------------------------------------------------------------------------------------------------------ reading
@dataclass
class Timetable:
    """The trains of one timetable's files, each version once, with what the list needs of it."""
    names: Dict[str, str]
    trains: List[Tuple[object, str, Dict[int, str]]]    # (stationbook.Train, operator, stock by weekday)
    start: str = ""                             # the dates its files cover, 'yyyy-mm-dd'
    end: str = ""
    files: Tuple[str, ...] = ()


def read(files: Sequence[str], log: Log = lambda m: None) -> Timetable:
    """Read a timetable's files. StationBookError for one that cannot be read becomes PlaceListError."""
    from rstools import stationbook
    from rstools.statspack.model import on_day
    names: Dict[str, str] = {}
    out: List[Tuple[object, str, Dict[int, str]]] = []
    seen: Set[tuple] = set()
    starts, ends = [], []
    for path in files:
        try:
            plan = stationbook.read_plan(path)
        except stationbook.StationBookError as exc:
            name = os.path.basename(path)
            raise PlaceListError(str(exc) if name in str(exc) else f"{name}: {exc}") from None
        for tip, name in plan.locations.items():
            names.setdefault(tip, name)
        if plan.start:
            starts.append(plan.start[:10])
        if plan.end:
            ends.append(plan.end[:10])
        groups = stationbook.train_groups(plan)
        fleets: Dict[Tuple[str, int], Set[str]] = defaultdict(set)     # (train ID, weekday): unit types
        for wd in range(7):
            for d in on_day(plan.diagrams, wd)[0]:
                for m in d.moves:
                    if d.fleet and m.train:
                        fleets[(m.train, wd)].add(d.fleet)
        for tid, versions in plan.trains.items():
            for t in versions:
                if not t.calls:
                    continue
                first = t.calls[0]
                key = (t.id, t.plan, t.valid_from, t.valid_until, tuple(sorted(t.days)), first.loc,
                       first.dep if first.dep is not None else first.arr)
                if key in seen:                 # (the same version in an LTP and an STP export)
                    continue
                seen.add(key)
                op = t.operator or "/".join(sorted(groups.get(tid) or {"Other"}))
                out.append((t, op, {wd: " + ".join(sorted(fleets[(tid, wd)])) for wd in range(7)
                                     if fleets.get((tid, wd))}))
    log(f"Read {plural(len(out), 'train version')} from {plural(len(files), 'file')}.")
    return Timetable(names, out, min(starts) if starts else "", max(ends) if ends else "", tuple(files))


def places_of(wanted: Sequence[str], names: Dict[str, str]) -> List[Tuple[str, Set[str]]]:
    """Each place asked for with its TIPLOCs: a TIPLOC, a CRS code (every TIPLOC of the station), or a name (the
    XML's name for a TIPLOC, or one that starts with it followed by a bracket: 'London Bridge' finds London Bridge
    and London Bridge (C)). PlaceListError names any not found."""
    from rstools.statspack.loadings import crs_table
    crs = crs_table()
    out, missing = [], []
    for w in wanted:
        text = w.strip()
        if not text:
            continue
        up = text.upper()
        tips: Set[str] = set()
        if up in names:
            tips = {up}
        elif len(up) == 3 and up in crs:
            tips = {t for t in crs[up] if t in names} or set(crs[up])
        else:
            low = text.lower()
            tips = {t for t, n in names.items() if n.lower() == low or n.lower().startswith(low + " (")}
        if tips:
            label = names.get(up, text) if up in names else text if len(up) != 3 or up not in crs else \
                names.get(sorted(tips)[0], text)
            out.append((label, tips))
        else:
            missing.append(text)
    if missing:
        raise PlaceListError(f"Not found in the timetable: {', '.join(missing)}. Type a location's name as the XML "
                             "names it, its TIPLOC or its three-letter code (CRS).")
    return out


def dates_of(q: Query) -> List[_dt.date]:
    from rstools.livefeed.delays import dates_in
    return dates_in(q.d1, q.d2, q.weekdays)


def trains_at(tt: Timetable, tips: Set[str]) -> Tuple[Dict[int, Tuple[str, Dict[int, str]]], list]:
    """(each train's operator and stock, the versions) of the trains that are at a place's TIPLOCs on any date:
    the same for every date, so found once for a place (5.0.75: found again for each date, a third of a long
    list's time)."""
    from rstools.livefeed.delays import Service, Version
    info: Dict[int, Tuple[str, Dict[int, str]]] = {}
    versions = []
    for t, op, stocks in tt.trains:
        if any(c.loc in tips for c in t.calls):                                     # type: ignore[attr-defined]
            info[id(t)] = (op, stocks)
            versions.append(Version(Service(t.id[:4], "", "", None, None), (), t))  # type: ignore[attr-defined]
    return info, versions


def rows_at(tt: Timetable, tips: Set[str], date: _dt.date, q: Query, here: Optional[tuple] = None) -> List[Row]:
    """The trains at a place's TIPLOCs on a date, as the query filters them, in time order: those that set off
    that day and are there before midnight, and those that set off the day before and are there after it.
    `here`: trains_at's answer for the place, when several dates are listed."""
    info, versions = here if here is not None else trains_at(tt, tips)
    out = _rows_from(winners(running_on_all(versions, date)), info, tips, date, q, False)
    before = date - _dt.timedelta(days=1)
    out += _rows_from(winners(running_on_all(versions, before)), info, tips, date, q, True)
    return sorted(out, key=lambda r: (r.date, r.at, r.headcode))


def _rows_from(on: Sequence, info: Dict[int, Tuple[str, Dict[int, str]]], tips: Set[str], date: _dt.date,
               q: Query, day_before: bool) -> List[Row]:
    """rows_at's rows from the versions running on one day: the date's own trains (before midnight) or the day
    before's (after it)."""
    from rstools.statspack.model import plan_rank
    started = date - _dt.timedelta(days=1) if day_before else None
    out = []
    ops = {o.upper() for o in q.operators}
    for v in on:
        t = v.train
        op, stocks = info[id(t)]
        stock = stocks.get((started or date).weekday(), "")
        if ops and not ({o.upper() for o in op.split("/")} & ops):
            continue
        passenger = bool(t.passenger)
        if not passenger and ECS not in q.kinds:
            continue
        calls = list(t.calls)
        for i, c in enumerate(calls):
            if c.loc not in tips:
                continue
            when = next((x for x in (c.arr if i else None, c.dep) if x is not None), 0)
            if (when >= DAY) != day_before:
                continue
            kind = "Call" if c.stops and c.passenger and passenger else "Stop" if c.stops else "Pass"
            if i == 0 or i == len(calls) - 1:
                kind = "Call" if passenger and c.passenger else "Stop"
            want = {"Call": CALLS, "Stop": STOPS, "Pass": PASSES}[kind]
            if want not in q.kinds:
                continue
            o, d = calls[0], calls[-1]
            out.append(Row(date, t.id[:4], t.id, op, kind, passenger, o.loc, o.dep, d.loc,
                           d.arr if d.arr is not None else d.dep, c.loc, c.arr if i else None,
                           c.dep if i < len(calls) - 1 else None, c.arr_pub if i else None,
                           c.dep_pub if i < len(calls) - 1 else None, c.plat or "",
                           _line(t, i), stock,
                           "STP" if plan_rank(t.plan) > plan_rank("L") else "LTP", t, started=started))
    return out


DAY = 24 * 3600
SAME_JOURNEY = 90 * 60          # an STP replaces the LTP versions of its headcode starting this near it


def running_on_all(versions: Sequence, date: _dt.date) -> List:
    """The versions whose days and dates take in the date, of every plan (the choice between them: winners)."""
    from rstools.livefeed.delays import running_on
    from rstools.statspack.model import plan_rank
    out = []
    for rank in sorted({plan_rank(v.train.plan) for v in versions}):
        out += running_on([v for v in versions if plan_rank(v.train.plan) == rank], date)
    return out


def _start(t) -> int:
    c = t.calls[0]
    return c.dep if c.dep is not None else c.arr if c.arr is not None else 0


def winners(on: Sequence) -> List:
    """Of the versions running on a date, those that run: an STP (or draft) version replaces the lower versions of
    the same train ID, and of the same headcode starting within 90 minutes of it, so a headcode used twice in a day
    keeps its other journey (150 such headcodes on a weekday in a real timetable)."""
    from rstools.statspack.model import plan_rank
    ranks = [plan_rank(v.train.plan) for v in on]
    lowest = min(ranks, default=0)
    above = [(r, w.train.id, _start(w.train)) for w, r in zip(on, ranks) if r > lowest]     # (few, or none)
    out = []
    for v, rank in zip(on, ranks):
        t = v.train
        if not any(r > rank and (i == t.id or (i[:4] == t.id[:4] and abs(s - _start(t)) <= SAME_JOURNEY))
                   for r, i, s in above):
            out.append(v)
    return out


# ------------------------------------------------------------------------------------------------------ comparing
def pair(a: Sequence[Row], b: Sequence[Row]) -> List[Tuple[Optional[Row], Optional[Row]]]:
    """Rows of the same headcode paired nearest in time first; those left over are removed (a) or added (b)."""
    by_a: Dict[str, List[Row]] = defaultdict(list)
    by_b: Dict[str, List[Row]] = defaultdict(list)
    for r in a:
        by_a[r.headcode].append(r)
    for r in b:
        by_b[r.headcode].append(r)
    out: List[Tuple[Optional[Row], Optional[Row]]] = []
    for hc in sorted(set(by_a) | set(by_b)):
        xs, ys = list(by_a.get(hc, [])), list(by_b.get(hc, []))
        options = sorted(((abs(x.at - y.at), i, j) for i, x in enumerate(xs) for j, y in enumerate(ys)))
        used_a, used_b = set(), set()
        for _gap, i, j in options:
            if i not in used_a and j not in used_b:
                used_a.add(i)
                used_b.add(j)
                out.append((xs[i], ys[j]))
        out += [(x, None) for i, x in enumerate(xs) if i not in used_a]
        out += [(None, y) for j, y in enumerate(ys) if j not in used_b]
    return sorted(out, key=lambda p: ((p[1] or p[0]).at, (p[1] or p[0]).headcode))   # type: ignore[union-attr]


def differences(a: Row, b: Row, names: Callable[[str], str]) -> List[str]:
    """What changed in a train at the place, in words."""
    said = []
    if a.kind != b.kind:
        said.append(f"{a.kind} → {b.kind}")
    for what, x, y in (("Arrival", a.arr, b.arr), ("Departure", a.dep, b.dep)):
        if x != y:
            said.append(f"{what} {hhmm(x) or 'none'} → {hhmm(y) or 'none'}")
    if a.dwell != b.dwell and a.dwell is not None and b.dwell is not None:
        said.append(f"Dwell {mins(a.dwell)} → {mins(b.dwell)} min")
    if a.plat != b.plat:
        said.append(f"Platform {a.plat or 'none'} → {b.plat or 'none'}")
    if a.line != b.line and a.line and b.line:
        said.append(f"Line {a.line} → {b.line}")
    if (a.origin, a.dest) != (b.origin, b.dest):
        said.append(f"Runs {names(a.origin)} to {names(a.dest)} → {names(b.origin)} to {names(b.dest)}")
    if a.stock != b.stock and a.stock and b.stock:
        said.append(f"Stock {a.stock} → {b.stock}")
    if a.operator != b.operator:
        said.append(f"Operator {a.operator} → {b.operator}")
    return said


# ------------------------------------------------------------------------------------------------------ real dwells
def add_real(rows: Sequence[Row], q: Query, key: str, progress: Progress, log: Log,
             stop: Callable[[], bool] = lambda: False, records: Optional[str] = None,
             cache: Optional[str] = "") -> List[str]:
    """Each row's real dwell over the dates listed (before today), from HSP and / or Live's records: the median
    and most minutes stood, and the days recorded. The notes to show."""
    from rstools.livefeed import delays as DL
    today = _dt.date.today()
    dates = sorted({r.run_day for r in rows if r.run_day < today})
    if not dates:
        return ["Real dwells: none of the dates listed has run yet, so there is nothing recorded."]
    versions: Dict[int, object] = {}
    for r in rows:
        if r.passenger and r.kind == "Call" and id(r.train) not in versions:
            o, dep, d, arr = DL._ends(r.train)
            versions[id(r.train)] = DL.Version(DL.Service(r.headcode, o, d, dep, arr), (), r.train)
    vs = list(versions.values())
    days: List = []
    notes: List[str] = []
    if q.real in ("both", "live"):
        progress(0.6, "Reading Live records...")
        got, _unmatched = DL.live_days(vs, dates, records, stop)          # type: ignore[arg-type]
        days += got
    if q.real in ("both", "hsp"):
        if not key:
            raise PlaceListError("Add your Rail Data Marketplace key for HSP in Settings > Accounts and keys, or "
                                 "choose Live records only for the real dwells.")
        got, hsp_notes = DL.hsp_days(key, vs, dates, progress, log, stop, None, cache)   # type: ignore[arg-type]
        days += got
        notes += hsp_notes
    # (5.0.76) A train can be at one place twice on a run: each visit keeps its own dwell. A visit is told by the
    # time planned there, else by its turn in the run.
    visits: Dict[Tuple[int, str], List[int]] = defaultdict(list)
    for r in rows:
        when = r.arr if r.arr is not None else r.dep
        if when is not None and when not in visits[(id(r.train), DL.place(r.loc))]:
            visits[(id(r.train), DL.place(r.loc))].append(when)
    for times in visits.values():
        times.sort()

    def visit(times: List[int], planned: Optional[int], nth: int) -> int:
        if len(times) < 2:
            return 0
        if planned is None:
            return min(nth, len(times) - 1)
        return min(range(len(times)), key=lambda n: abs(times[n] - planned))

    stood: Dict[Tuple[int, str, int], List[float]] = defaultdict(list)
    seen: Set[Tuple[int, str, int, _dt.date]] = set()
    by_service: Dict[object, list] = defaultdict(list)       # (5.0.75: once, not every version for every run)
    for v in vs:
        by_service[v.service].append(v)                                             # type: ignore[attr-defined]
    for day in sorted(days, key=lambda d: d.source != DL.HSP):
        same = by_service.get(day.service, [])
        if len(same) > 1:           # (versions alike in headcode, ends and times: the one running that day)
            same = winners(running_on_all(same, day.date)) or same
        train = same[0].train if same else None
        turn: Dict[str, int] = defaultdict(int)
        for p in day.points:
            here = DL.place(p.loc)
            nth, turn[here] = turn[here], turn[here] + 1
            if p.actual is None or p.left is None or p.left < p.actual:
                continue
            planned = p.working if p.working is not None else p.booked
            which = visit(visits.get((id(train), here), []), planned, nth)
            k = (id(train), here, which, day.date)
            if k in seen:                       # (HSP's run is used where both sources hold one)
                continue
            seen.add(k)
            stood[(id(train), here, which)].append((p.left - p.actual) / 60)
    for r in rows:
        here = DL.place(r.loc)
        mine = visits.get((id(r.train), here), [])
        when = r.arr if r.arr is not None else r.dep
        dwells = stood.get((id(r.train), here, mine.index(when) if when in mine else 0))
        if dwells:
            r.real = (round(statistics.median(dwells), 1), round(max(dwells), 1), len(dwells))
        elif r.kind == "Call" and r.passenger:
            r.real = (None, None, 0)
    notes.insert(0, f"Real dwells from {DL.SOURCE_LABELS.get(q.real, q.real)}: {plural(len(days), 'run')} "
                    f"recorded on {plural(len(dates), 'date')}. A dwell is the time "
                    "between the recorded arrival and departure.")
    return notes


# ------------------------------------------------------------------------------------------------------ writing
def hhmm(secs: Optional[int]) -> str:
    """Working time as hh:mm, with ½ for a half minute; '' for none."""
    if secs is None:
        return ""
    s = secs % 86400
    return f"{s // 3600:02d}:{s // 60 % 60:02d}" + ("½" if s % 60 >= 30 else "")


def mins(secs: Optional[int]) -> Optional[float]:
    return None if secs is None else round(secs / 60, 1)


LIST_HEADERS = ["Date", "Day", "Train", "Operator", "Kind", "From", "Departs", "To", "Arrives", "Arr", "Dep",
                "Public arr", "Public dep", "Dwell (min)", "Platform", "Line", "Stock", "Plan"]
REAL_HEADERS = ["Real dwell median (min)", "Real dwell most (min)", "Days recorded"]
COMPARE_HEADERS = ["Train", "Status", "Kind", "Arr", "Arr (new)", "Dep", "Dep (new)", "Dwell (min)",
                   "Dwell (new)", "Dwell change", "Platform", "Platform (new)", "From", "To", "What changed"]
STATUS_FILLS = {"Added": "E2EFDA", "Removed": "F8CBAD", "Changed": "FFF2CC"}


def list_cells(r: Row, names: Callable[[str], str], real: bool) -> list:
    out = [r.date, r.date.strftime("%a"), r.headcode, r.operator, r.kind, names(r.origin), hhmm(r.origin_dep),
           names(r.dest), hhmm(r.dest_arr), hhmm(r.arr), hhmm(r.dep), hhmm(r.arr_pub), hhmm(r.dep_pub),
           mins(r.dwell), r.plat, r.line, r.stock, r.plan]
    if real:
        out += list(r.real) if r.real else ["", "", ""]
    return out


def compare_cells(a: Optional[Row], b: Optional[Row], names: Callable[[str], str]) -> Tuple[list, str]:
    r = b or a
    assert r is not None
    if a is None or b is None:
        status = "Added" if a is None else "Removed"
        said: List[str] = []
    else:
        said = differences(a, b, names)
        status = "Changed" if said else "Same"
    change = mins(b.dwell - a.dwell) if a and b and a.dwell is not None and b.dwell is not None else None
    return [r.headcode, status, r.kind, hhmm(a.arr) if a else "", hhmm(b.arr) if b else "", hhmm(a.dep) if a else "",
            hhmm(b.dep) if b else "", mins(a.dwell) if a else None, mins(b.dwell) if b else None, change,
            a.plat if a else "", b.plat if b else "", names(r.origin), names(r.dest), "; ".join(said)], status


@dataclass
class Result:
    path: str
    summary: str
    warnings: List[str] = field(default_factory=list)
    counts: Dict[str, int] = field(default_factory=dict)


def check_query(q: Query) -> str:
    """What is wrong with the choices, in words ('' when nothing)."""
    if not q.files:
        return "Choose the timetable's files: its Attune XML, with any STP XMLs."
    if not [p for p in q.places if p.strip()]:
        return "Type at least one location."
    if q.d2 < q.d1:
        from rstools.fsutil import DATES_WRONG_WAY
        return DATES_WRONG_WAY
    if (q.d2 - q.d1).days >= MOST_DAYS:
        return f"Choose {MOST_DAYS} days or fewer."
    if not set(q.kinds) & {CALLS, STOPS, PASSES}:
        return "Tick passenger calls, other stops or passing trains."
    if (q.compare_files or q.compare_date) and q.d1 != q.d2:
        return "To compare, list one date (the first and last dates the same)."
    if q.real not in SOURCES:
        return "Choose where the real dwells come from."
    return ""


def default_name(q: Query) -> str:
    from rstools.fsutil import safe_stem
    where = ", ".join(p.strip() for p in q.places if p.strip())
    if len(where) > 60:
        where = where[:57].rstrip(" ,") + "..."
    when = f"{q.d1:%d.%m.%y}" + (f"-{q.d2:%d.%m.%y}" if q.d2 != q.d1 else "")
    what = "Trains compared" if (q.compare_files or q.compare_date) else "Trains"
    return safe_stem(f"{what} – {where} – {when}")


@dataclass
class Listing:
    """What the list found: each place's rows (and, comparing, its rows on the other side), for the workbook and
    for Side by side alike."""
    q: Query
    tabs: List[Tuple[str, Set[str], List[Row], List[Row]]]     # (label, TIPLOCs, rows, the other side's rows)
    dates: List[_dt.date]
    when_b: _dt.date
    names: Dict[str, str]
    notes: List[str]
    warnings: List[str]

    @property
    def compare(self) -> bool:
        return bool(self.q.compare_files or self.q.compare_date)

    def name_of(self, tip: str) -> str:
        return self.names.get(tip) or tip


def listing(q: Query, key: str = "", progress: Progress = lambda f, m: None, log: Log = lambda m: None,
            stop: Callable[[], bool] = lambda: False, records: Optional[str] = None,
            cache: Optional[str] = "") -> Listing:
    """Read the timetables and list each place's trains (with the real dwells asked for). PlaceListError in plain
    words."""
    from rstools.livefeed.hsp import HspError
    problem = check_query(q)
    if problem:
        raise PlaceListError(problem)
    progress(0.02, "Reading the timetable...")
    tt = read(q.files, log)
    other = read(q.compare_files, log) if q.compare_files else tt
    places = places_of(q.places, {**other.names, **tt.names})
    dates = dates_of(q)
    if not dates:
        raise PlaceListError("No date between the first and last dates falls on the days chosen.")
    warnings: List[str] = []
    sides = [("The timetable", tt, dates[0], dates[-1])]
    if q.compare_files:
        sides.append(("The timetable to compare with", other, q.compare_date or dates[0], q.compare_date or dates[0]))
    for label, t, first, last in sides:
        if t.start and t.end and (first.isoformat() < t.start or t.end < last.isoformat()):
            warnings.append(f"{label} covers {_dmy(t.start)} to {_dmy(t.end)}, not every date listed: the trains of "
                            "dates outside it are missing. Add the files of the timetable that covers them.")
    compare = bool(q.compare_files or q.compare_date)
    when_b = q.compare_date or dates[0]
    every: List[Row] = []
    tabs = []
    for n, (label, tips) in enumerate(places):
        if stop():
            raise PlaceListError("Stopped.")
        progress(0.05 + 0.5 * n / max(1, len(places)), f"Listing {label}...")
        here = trains_at(tt, tips)
        rows = [r for d in dates for r in rows_at(tt, tips, d, q, here)]
        every += rows
        tabs.append((label, tips, rows, rows_at(other, tips, when_b, q) if compare else []))
    notes: List[str] = []
    if q.real and every:
        try:
            notes += add_real(every, q, key, progress, log, stop, records, cache)
        except HspError as exc:
            raise PlaceListError(str(exc)) from None
    return Listing(q, tabs, dates, when_b, {**other.names, **tt.names}, notes, warnings)


def run(q: Query, out_dir: str, name: str = "", key: str = "", progress: Progress = lambda f, m: None,
        log: Log = lambda m: None, stop: Callable[[], bool] = lambda: False, records: Optional[str] = None,
        cache: Optional[str] = "") -> Result:
    """Make the list and save it (Excel). PlaceListError in plain words."""
    from rstools.fsutil import clean_cell, output_folder, unique_stem
    from rstools.timetable.xlstyle import add_sheet, new_workbook, save
    found = listing(q, key, progress, log, stop, records, cache)
    dates, when_b, compare, name_of = found.dates, found.when_b, found.compare, found.name_of
    notes, warnings, places = found.notes, found.warnings, found.tabs
    wb = new_workbook()
    counts: Dict[str, int] = defaultdict(int)
    summary_rows = []
    for label, _tips, rows, theirs in found.tabs:
        if compare:
            got = [compare_cells(a, b, name_of) for a, b in pair(rows, theirs)]
            fills = {i: STATUS_FILLS[s] for i, (_c, s) in enumerate(got) if s in STATUS_FILLS}
            by: Dict[str, int] = defaultdict(int)
            for _c, s in got:
                by[s] += 1
                counts[s] += 1
            add_sheet(wb, label, COMPARE_HEADERS, [[clean_cell(c) for c in cells] for cells, _s in got],
                      [8, 10, 7, 8, 9, 8, 9, 9, 9, 9, 9, 10, 22, 22, 60], formats={8: "0.0", 9: "0.0", 10: "0.0"},
                      fills=fills, heading=f"{label}: {_side(q, dates[0])} compared with "
                                           f"{_side(q, when_b, True)}",
                      note="Each train is paired with the same headcode there, nearest in time. Dwell change is "
                           "the new less the old, in minutes.")
            summary_rows.append([label, len(rows), len(theirs), by["Same"], by["Changed"], by["Added"],
                                 by["Removed"]])
        else:
            headers = LIST_HEADERS + (REAL_HEADERS if q.real else [])
            fmts = {1: "dd/mm/yyyy", 14: "0.0"}
            if q.real:
                fmts.update({19: "0.0", 20: "0.0"})
            add_sheet(wb, label, headers, [[clean_cell(c) for c in list_cells(r, name_of, bool(q.real))]
                                           for r in rows],
                      [11, 5, 7, 9, 6, 22, 8, 22, 8, 7, 7, 9, 9, 9, 8, 6, 14, 5] + ([12, 12, 9] if q.real else []),
                      formats=fmts, heading=f"{label}: {_side(q, dates[0])}",
                      note="Arr and Dep are working times (½ a half minute); Dwell is Dep less Arr. Departs and "
                           "Arrives are the train's own start and end.")
            dw = [r.dwell for r in rows if r.dwell is not None]
            summary_rows.append([label, len(rows), sum(r.kind == "Call" for r in rows),
                                 sum(r.kind == "Stop" for r in rows), sum(r.kind == "Pass" for r in rows),
                                 sum(not r.passenger for r in rows),
                                 mins(round(statistics.mean(dw))) if dw else None])
            counts["Trains"] += len(rows)
    if compare:
        add_sheet(wb, "By Location", ["Location", "Trains", "Trains (new)", "Same", "Changed", "Added", "Removed"],
                  summary_rows, [26, 9, 11, 8, 9, 8, 9], heading="Trains at each location compared")
    else:
        add_sheet(wb, "By Location", ["Location", "Trains", "Passenger calls", "Other stops", "Passing",
                                  "Empty stock", "Average dwell (min)"],
                  summary_rows, [26, 9, 14, 11, 9, 11, 16], formats={7: "0.0"},
                  heading="Trains at each location")
    wb.move_sheet("By Location", offset=-(len(wb.sheetnames) - 1))
    what = [f"Timetable: {', '.join(os.path.basename(p) for p in q.files)}.",
            f"Dates: {_dates_words(q, dates)}.",
            "Shown: " + ", ".join(KIND_WORDS[k].lower() if i else KIND_WORDS[k] for i, k in enumerate(q.kinds)) + "."]
    if q.operators:
        what.append(f"Operators: {', '.join(q.operators)} only.")
    if compare:
        what.append("Compared with: " + (", ".join(os.path.basename(p) for p in q.compare_files) if q.compare_files
                                         else "the same timetable") + f" on {when_b:%d/%m/%Y}.")
    from rstools import summarysheet
    summarysheet.add(wb, "What was listed", what + notes + warnings)
    folder = output_folder(out_dir)
    os.makedirs(folder, exist_ok=True)
    stem = unique_stem(folder, name or default_name(q), (".xlsx",))
    path = os.path.join(folder, stem + ".xlsx")
    progress(0.95, "Saving...")
    save(wb, path, "Trains at locations")
    if compare:
        summary = nonzero([(counts["Changed"], lambda n: "train changed" if n == 1 else "trains changed"),
                           (counts["Added"], lambda n: "added"), (counts["Removed"], lambda n: "removed")],
                          "No changes") + f" at {plural(len(places), 'location')}."
    else:
        summary = f"{plural(counts['Trains'], 'train')} at {plural(len(places), 'location')}."
    if not any(counts.values()):
        warnings = ["No trains were found at the locations on the dates and with the choices given."] + warnings
    return Result(path, summary, warnings, dict(counts))


def _line(t, i: int) -> str:
    """The line a train takes into a call (out of it at its start), where its file gives lines (a VPT)."""
    lines = getattr(t, "lines", None) or {}
    return lines.get(i) or lines.get(i + 1, "")


def _dmy(iso: str) -> str:
    return f"{iso[8:10]}/{iso[5:7]}/{iso[:4]}" if len(iso) >= 10 else iso


def _side(q: Query, date: _dt.date, other: bool = False) -> str:
    files = q.compare_files if other and q.compare_files else q.files
    if not other and q.d1 != q.d2:
        return f"{q.d1:%d/%m/%Y} to {q.d2:%d/%m/%Y}, {os.path.basename(files[0])}"
    return f"{date:%A %d/%m/%Y}, {os.path.basename(files[0])}"


def _dates_words(q: Query, dates: Sequence[_dt.date]) -> str:
    if q.d1 == q.d2:
        return f"{q.d1:%A %d/%m/%Y}"
    days = "" if len(q.weekdays) == 7 else " (" + ", ".join(
        ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")[d] for d in sorted(q.weekdays)) + " only)"
    return f"{q.d1:%d/%m/%Y} to {q.d2:%d/%m/%Y}{days}, {plural(len(dates), 'date')}"
