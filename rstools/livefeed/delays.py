"""Delays for chosen services: how the trains of one or more headcodes, service groups or corridors really ran
over a range of dates, from HSP (Historical Service Performance, past days) and Live's own records (TRUST reports
kept on this PC while Live was on), matched to the trains of a timetable XML.

The real-running engine (4.37.30): Timing Tools' delay check reads real running through `read_days` and measures it
with `Measures`, or, between two stations with no XML, through `stations.read` (5.0.49); the change check, the
crowding check and the robustness check's delay replay read it through the same matching (`live_days`, `hsp_days`).

How a run is matched to the XML's train:
- Live: TRUST reports carry the headcode and each place's planned (working) time. The reports of one TRUST train ID
  are matched to the XML version of that headcode running that date whose working times agree best (within
  MATCH_SECONDS at most of the places both have); lateness is then counted against the XML's public times.
- HSP: its trains are found by station pair (the train's first and last public calls) and matched to the XML by the
  booked public departure there; lateness is against the public times HSP gives.

The industry measures as Network Rail publishes them, from the station stops recorded:
- On Time: arrived at a station stop early or less than a minute late; Time to 3 and Time to 15: less than 3 and
  15 minutes late (each a share of station stops recorded; at the first stop, its departure).
- PPM: arrived at its destination less than 5 minutes late (the London and South East and regional measure); CaSL:
  arrived 30 minutes late or more (each a share of days with an arrival recorded). A day with no arrival recorded
  (cancelled, or not recorded) is counted in its own column, not in PPM or CaSL.
HSP's times are to the minute, so a train on time there arrived in its booked minute or earlier. Where the XML has
no public time at a stop, the working time stands in for it as the station book shows it (an arrival to the next
whole minute)."""
from __future__ import annotations

import calendar
import datetime as _dt
import gzip
import json
import os
import re
import statistics
import zlib
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any, Callable, Dict, Iterable, List, Optional, Sequence, Set, Tuple

from rstools.plainerror import because
from rstools.naming import agree, nonzero, plural
from rstools.days import day_type
from rstools.clock import cif_secs as _hsp_secs, clock as _hm, hhmm, roll_on

if TYPE_CHECKING:
    from .stations import Between

SOURCES = ("both", "hsp", "live")
SOURCE_WORDS = {"both": "HSP and Live records", "hsp": "HSP", "live": "Live records"}       # (in reports)
MATCH_SECONDS = 90          # a TRUST planned time this near the XML's working time is the same train's
LATE_DAILY = 180            # seconds late at a place that count as late, for Late day after day
LATE_DAILY_SHARE = 0.5      # ... on more than this share of the days recorded there
LATE_DAILY_DAYS = 3         # ... and on at least this many days
PLAT_SHARE = 0.5            # a train on another platform on more than this share of the days recorded there...
PLAT_DAYS = 3               # ... and on at least this many days is regularly replatformed
PLAT_NUMBERED = 10          # runs of 3 trains or more, all reported on one other platform: numbered so
LOST = 2                    # minutes lost on a section that a run counts in 'or more'
SECTION_RUNS = 3            # runs a section needs to be listed in Section running
PPM_SECONDS = 300
CASL_SECONDS = 1800
HSP, LIVE = "HSP", "Live"
SETTLED_DAYS, EMPTY_DAYS = 3, 14    # days after which HSP's answer is kept for good, and one with no trains is
KEPT_EARLY = _dt.date(2026, 12, 12)     # runs from here on, kept before 5.0.53, may have been kept too soon


class DelayError(Exception):
    pass


Progress = Callable[[float, str], None]
Log = Callable[[str], None]


# ------------------------------------------------------------------------------------------------------ choosing
@dataclass(frozen=True)
class Pick:
    """One thing typed in the trains box: a headcode ('1F23'), a service group ('1F', or any start of a headcode)
    or a corridor (by its name in Settings > Corridors)."""
    text: str
    kind: str               # 'headcode', 'group' or 'corridor'


def parse_picks(text: str, corridors: Sequence[str] = ()) -> List[Pick]:
    """The picks typed, separated by commas or semicolons (DelayError in plain words for one not understood)."""
    from rstools.statspack.seats import name_key
    out: List[Pick] = []
    names: Dict[str, str] = {}
    for c in corridors:                         # (a list holding both forms of a name: the first, as `named` does)
        names.setdefault(name_key(c), c)
    for raw in re.split(r"[,;]", text or ""):
        t = raw.strip()
        if not t:
            continue
        up = t.upper()
        if t in corridors or name_key(t) in names:
            out.append(Pick(t if t in corridors else names[name_key(t)], "corridor"))
        elif re.fullmatch(r"\d[A-Z]\d\d", up):
            out.append(Pick(up, "headcode"))
        elif re.fullmatch(r"\d[A-Z]?\d?", up):
            out.append(Pick(up, "group"))
        else:
            raise DelayError(f"'{t}' is not a headcode (e.g. 1F23), a service group (e.g. 1F) or a corridor in "
                             "Settings > Corridors.")
    if not out:
        raise DelayError("Type one or more headcodes or service groups, e.g. 1F23, 2H.")
    return list(dict.fromkeys(out))


def picks_text(picks: Sequence[Pick]) -> str:
    return ", ".join(p.text for p in picks)


@dataclass(frozen=True)
class Service:
    """A train of the XML as the report lists it: its headcode and journey (a headcode can be two journeys)."""
    headcode: str
    origin: str
    dest: str
    dep: Optional[int]                  # public (else working) departure from its origin, seconds
    arr: Optional[int]

    def sort_key(self) -> tuple:
        return (self.headcode, self.dep if self.dep is not None else -1, self.origin)


@dataclass
class Version:
    """An XML train version chosen: its service, the groups it was chosen by and the train (its calls)."""
    service: Service
    groups: Tuple[str, ...]
    train: Any                          # rstools.stationbook.Train


def pub_arr(c) -> Optional[int]:
    """A call's public arrival; where the XML gives none, the working one to the next whole minute (as the station
    book shows it: never early)."""
    if c.arr_pub is not None:
        return c.arr_pub
    return -(-c.arr // 60) * 60 if c.arr is not None else None


def pub_dep(c) -> Optional[int]:
    """A call's public departure; where the XML gives none, the working one to the whole minute."""
    if c.dep_pub is not None:
        return c.dep_pub
    return c.dep // 60 * 60 if c.dep is not None else None


def station_stop(train, c) -> bool:
    """A passenger train's stop for passengers (where the measures count it)."""
    return bool(train.passenger and c.stops and c.passenger)


def _ends(train) -> Tuple[str, Optional[int], str, Optional[int]]:
    """(origin, departure, destination, arrival): a passenger train's first and last stops for passengers with their
    public times, else the train's ends with working times."""
    calls = list(train.calls)
    pub = [c for c in calls if station_stop(train, c)]
    if len(pub) >= 2:
        return pub[0].loc, pub_dep(pub[0]), pub[-1].loc, pub_arr(pub[-1])
    a, b = calls[0], calls[-1]
    return a.loc, a.dep, b.loc, (b.arr if b.arr is not None else b.dep)


def choose(plan, picks: Sequence[Pick], corridors: Sequence[Any] = ()) -> List[Version]:
    """The XML's train versions the picks choose (a corridor takes the trains it would in the capacity report, by
    the places they call at or pass). Attune's train IDs add letters to the headcode (1F01BS): the headcode is the
    first four characters."""
    from rstools.statspack.seats import Call as SeatCall, Matcher, Stations
    matchers = []
    by_name: Dict[str, Any] = {getattr(g, "name", ""): g for g in corridors}
    stations = None
    for p in picks:
        if p.kind == "corridor":
            if stations is None:
                stations = Stations(plan.locations)
            matchers.append((p.text, Matcher.build(by_name[p.text], stations)))
    fleets = _fleets(plan)
    out: List[Version] = []
    for tid, versions in plan.trains.items():
        head = tid[:4].upper()
        for t in versions:
            if not t.calls:
                continue
            groups: List[str] = []
            for p in picks:
                if p.kind == "headcode" and head == p.text:
                    groups.append(p.text[:2])
                elif p.kind == "group" and head.startswith(p.text):
                    groups.append(p.text)
            if matchers:
                cs = [SeatCall(c.loc, (c.dep if c.dep is not None else c.arr) or 0, c.stops, None,  # type: ignore[arg-type]
                               c.arr, i == len(t.calls) - 1) for i, c in enumerate(t.calls)]
                for name, m in matchers:
                    if m.matches(cs, fleets.get(tid, set()), head):
                        groups.append(name)
            if groups:
                o, dep, d, arr = _ends(t)
                out.append(Version(Service(head, o, d, dep, arr), tuple(dict.fromkeys(groups)), t))
    return out


def _fleets(plan) -> Dict[str, Set[str]]:
    out: Dict[str, Set[str]] = defaultdict(set)
    for d in plan.diagrams:
        for m in d.moves:
            if d.fleet:
                out[m.train].add(d.fleet)
    return out


# ------------------------------------------------------------------------------------------------------ dates
def dates_in(d1: _dt.date, d2: _dt.date, weekdays: Iterable[int]) -> List[_dt.date]:
    days = set(weekdays)
    return [d1 + _dt.timedelta(n) for n in range((d2 - d1).days + 1) if (d1 + _dt.timedelta(n)).weekday() in days]


def _iso(text: str) -> str:
    t = (text or "").strip()[:10]
    if re.fullmatch(r"\d{2}/\d{2}/\d{4}", t):
        return f"{t[6:]}-{t[3:5]}-{t[:2]}"
    return t


def running_on(versions: Sequence[Version], date: _dt.date) -> List[Version]:
    """The versions that run on a date: its weekday in their days and the date within their validity; where an
    STP (or draft) version of a headcode runs, the LTP version nearest it in departure time does not
    (rstools.statspack.model.plan_rank). Attune gives an STP its own train ID, so the ID cannot say which LTP it
    replaces; a headcode can also be two journeys (07:00 and 19:00), and an STP of one took the other off too
    (audit 5)."""
    from rstools.statspack.model import plan_rank
    iso = date.isoformat()
    on = [v for v in versions if date.weekday() in v.train.days
          and (not _iso(v.train.valid_from) or _iso(v.train.valid_from) <= iso)
          and (not _iso(v.train.valid_until) or iso <= _iso(v.train.valid_until))]
    by_head: Dict[str, List[Version]] = defaultdict(list)
    for v in on:
        by_head[v.service.headcode].append(v)
    dropped: Set[int] = set()
    for vs in by_head.values():
        ranked = sorted(vs, key=lambda v: -plan_rank(v.train.plan))
        for i, high in enumerate(ranked):
            if id(high) in dropped:
                continue
            lower = [v for v in ranked[i + 1:] if id(v) not in dropped
                     and plan_rank(v.train.plan) < plan_rank(high.train.plan)]
            if lower:
                dropped.add(id(min(lower, key=lambda v: abs((v.service.dep or 0) - (high.service.dep or 0)))))
    return [v for v in on if id(v) not in dropped]


def place(tiploc: str) -> str:
    """A place to compare TRUST's reports with the XML by: the station's CRS (Attune and TRUST can name one station
    by different TIPLOCs: London Bridge's platforms), else the TIPLOC itself."""
    from rstools.statspack.loadings import tiploc_crs
    return tiploc_crs(first=True).get(tiploc, tiploc)


def midnight(date: _dt.date) -> int:
    """Seconds since 1970 of the date's midnight in Great Britain (GMT, or BST in summer)."""
    from .model import summer_time
    utc = calendar.timegm((date.year, date.month, date.day, 0, 0, 0))
    return utc - 3600 if summer_time(utc - 3600) else utc


def instant(date: _dt.date, secs: int) -> int:
    """Seconds since 1970 of a clock time in Great Britain, `secs` after the date's midnight on the clock (past
    24:00 for the next day). Not midnight plus secs: the clock-change Sundays are 23 and 25 hours long, and every
    time after 01:00 on them was an hour out, so no Live run was matched (audit 5). An hour that happens twice
    is its first (BST) one; one that is skipped is read as BST's."""
    from .model import summer_time
    wall = calendar.timegm((date.year, date.month, date.day, 0, 0, 0)) + secs
    return wall - 3600 if summer_time(wall - 3600) else wall


def clock(date: _dt.date, t: int) -> int:
    """The moment t as seconds after the date's midnight on Great Britain's clock (instant's inverse)."""
    from .model import summer_time
    return t + (3600 if summer_time(t) else 0) - calendar.timegm((date.year, date.month, date.day, 0, 0, 0))


# ------------------------------------------------------------------------------------------------------ real running
@dataclass
class Point:
    """A place a run was recorded at: whether it is a station stop, the booked public time there (seconds from the
    day's midnight; None away from station stops), the planned working time (Live's), the actual time and how late
    it was against the public time, else the working time (seconds; negative when early)."""
    loc: str
    stop: bool
    booked: Optional[int]
    working: Optional[int]
    actual: Optional[int]
    late: Optional[int]
    left: Optional[int] = None          # the actual departure where both an arrival and a departure were recorded
    plat: str = ""                      # the platform TRUST reported (Live records only)
    leaves: Optional[int] = None        # the booked public departure at a stop it arrived at...
    working_dep: Optional[int] = None   # ...and the working one (Live's)
    reason: str = ""                    # the delay reason HSP gives there
    booked_plat: str = ""               # the platform the XML books (Live records only)


@dataclass
class Day:
    """One run of a service on one date, from one source."""
    service: Service
    date: _dt.date
    source: str
    points: List[Point]
    arrived: Optional[int]              # seconds late at its destination (None: no arrival recorded)
    reasons: List[str] = field(default_factory=list)

    @property
    def stops(self) -> List[Point]:
        return [p for p in self.points if p.stop and p.late is not None]


def live_days(versions: Sequence[Version], dates: Sequence[_dt.date], folder: Optional[str] = None,
              stop: Callable[[], bool] = lambda: False) -> Tuple[List[Day], int]:
    """The runs Live records hold for the versions on the dates: (days, TRUST trains at the XML's places that no
    version matched). Other operators' trains with the same headcodes are left out without a count."""
    from .model import kept
    if not dates:
        return [], 0
    heads = {v.service.headcode for v in versions}
    first, last = midnight(min(dates)), midnight(max(dates)) + 86400 + 6 * 3600
    wanted = {d.isoformat() for d in dates}
    def chosen(m) -> bool:
        return m.headcode in heads and m.planned is not None and m.planned < last
    moves = kept(folder, since=first, stop=stop, wanted=chosen)
    if stop():                          # (part of the records would read as trains that did not run)
        raise DelayError("Stopped.")
    from . import model, runrecord
    live_days_kept = {model._kept_day(os.path.basename(p)) for p in model._kept_files(folder, first)}
    # (the record is filed by UTC day: in summer a day starts at 23:00 UTC the day before)
    gone = sorted({(d + _dt.timedelta(k)).isoformat() for d in dates for k in (-1, 0, 1)} - live_days_kept)
    if gone and folder is None:                    # (days Live no longer keeps: from the two-year record)
        moves += runrecord.movements(gone, wanted=lambda m: chosen(m) and m.actual >= first)
    by_id: Dict[str, list] = defaultdict(list)
    for m in moves:
        by_id[m.train_id].append(m)
    on_date: Dict[_dt.date, Dict[str, List[Version]]] = {}
    for d in dates:
        by_head = on_date[d] = defaultdict(list)
        for v in running_on(versions, d):
            by_head[v.service.headcode].append(v)
    working: Dict[int, Dict[str, List[int]]] = {}           # each version's times, worked out once
    places: Dict[str, Set[str]] = defaultdict(set)
    for v in versions:
        places[v.service.headcode].update(place(c.loc) for c in v.train.calls)
    ran: Dict[Tuple[Service, _dt.date], List[Tuple[int, Version, list]]] = defaultdict(list)
    unmatched = 0
    for reports in by_id.values():
        head = reports[0].headcode
        best: Optional[Tuple[int, _dt.date, Version]] = None
        for d in _dates_near(reports, dates):
            for v in on_date.get(d, {}).get(head, ()):
                if id(v) not in working:
                    working[id(v)] = _working(v)
                n = _agree(working[id(v)], reports, d)
                if n and (best is None or n > best[0]):
                    best = (n, d, v)
        if best is None:
            unmatched += sum(1 for m in reports if place(m.tiploc) in places[head]) > len(reports) // 2
            continue
        n, d, v = best
        if d.isoformat() in wanted:
            ran[(v.service, d)].append((n, v, reports))
    out: List[Day] = []
    for (_service, d), got in ran.items():
        # (TRUST can give one train a second ID part way: one run, the reports that agree most counting last)
        got.sort(key=lambda g: g[0])
        out.append(_live_day(got[-1][1], d, [m for _n, _v, reports in got for m in reports]))
    return out, unmatched


def _dates_near(reports, dates: Sequence[_dt.date]) -> List[_dt.date]:
    """The dates a TRUST train's reports could belong to (its first planned time's day, and the days either side
    for a train running past midnight)."""
    t = min(m.planned for m in reports)
    day = _dt.datetime.fromtimestamp(t, _dt.UTC).date()
    near = {day, day - _dt.timedelta(1), day + _dt.timedelta(1)}
    return [d for d in dates if d in near]


def _agree(times: Dict[str, List[int]], reports, date: _dt.date) -> int:
    """How many of the train's TRUST reports agree with a version's working times (`_working`; 0 when most do not)."""
    n = bad = 0
    for m in reports:
        got = times.get(place(m.tiploc))
        if not got:
            continue
        if any(abs(instant(date, s) - m.planned) <= MATCH_SECONDS for s in got):
            n += 1
        else:
            bad += 1
    return n if n > bad else 0


def _working(v: Version) -> Dict[str, List[int]]:
    out: Dict[str, List[int]] = defaultdict(list)
    for c in v.train.calls:
        for s in (c.arr, c.dep):
            if s is not None:
                out[place(c.loc)].append(s)
    return out


def _live_day(v: Version, d: _dt.date, reports) -> Day:
    """A run from Live records: each place TRUST reported, late against the public time at a station stop (the
    departure at the first, else the arrival) and against the working time elsewhere."""
    every: Dict[Tuple[str, str], List[Any]] = defaultdict(list)
    for m in reports:
        every[(place(m.tiploc), m.event)].append(m)
    train = v.train
    calls = list(train.calls)
    twice = {k for k, n in Counter(place(c.loc) for c in calls).items() if n > 1}

    def at(c, event: str, planned: Optional[int]) -> Any:
        """The report for a call: the last one for its place, or, where the train is there twice (5.0.76), the
        one planned nearest this call's own time, so each visit has its own report."""
        got = every.get((place(c.loc), event))
        if not got:
            return None
        if place(c.loc) not in twice or planned is None:
            return got[-1]
        return min(reversed(got), key=lambda m: abs(clock(d, m.planned) - planned))

    first = v.service.origin
    points: List[Point] = []
    arrived: Optional[int] = None
    for i, c in enumerate(calls):
        arr = at(c, "arrival", c.arr if c.arr is not None else c.dep)
        dep = at(c, "departure", c.dep if c.dep is not None else c.arr)
        m = (dep if dep is not None else arr) if c.loc == first or i == 0 else (arr if arr is not None else dep)
        if m is None:
            continue
        is_arr = m is arr
        work = c.arr if is_arr else c.dep
        if work is None:
            work = c.dep if c.dep is not None else c.arr
        stop = station_stop(train, c) and (is_arr or c.loc == first)
        booked = (pub_arr(c) if is_arr else pub_dep(c)) if stop else None
        actual = clock(d, m.actual)
        ref = booked if booked is not None else work
        late = actual - ref if ref is not None else None
        point = Point(c.loc, stop, booked, work, actual, late, plat=(m.platform or "").strip(),
                      booked_plat=(c.plat or "").strip())
        if is_arr and dep is not None:
            point.left = clock(d, dep.actual)
            point.plat = point.plat or (dep.platform or "").strip()
        if is_arr and stop:
            point.leaves, point.working_dep = pub_dep(c), c.dep
        points.append(point)
        if c.loc == v.service.dest and is_arr and stop:
            arrived = late
    return Day(v.service, d, LIVE, in_order(points), arrived)


def in_order(points: List[Point]) -> List[Point]:
    """The points less any whose actual time is after a later point's: TRUST can give a place the train passes
    twice (a junction into and out of a terminus) one report, against the first pass but at the second's time."""
    out: List[Point] = []
    least: Optional[int] = None
    for p in reversed(points):
        if p.actual is not None and least is not None and p.actual > least:
            continue
        if p.actual is not None:
            least = p.actual if least is None else min(least, p.actual)
        out.append(p)
    return out[::-1]


# HSP ---------------------------------------------------------------------------------------------------------
def cache_dir() -> str:
    from rstools.branding import settings_dir
    return os.path.join(settings_dir(), "hsp-cache")


class _Cache:
    """HSP's answers kept on this PC (the settings folder's hsp-cache), so a check asks only for days not asked
    before: each serviceMetrics query's trains, and each run by its RID (a month's runs to a file).

    HSP fills in a day over the days after it, so a run is kept only once its day has settled (SETTLED_DAYS), and is
    marked so. Copies before 5.0.53 kept a run as soon as it was asked for: one of theirs dated KEPT_EARLY or later
    (the first copy that kept runs is of 15 Dec 2026) has no mark, and is asked for once more."""

    def __init__(self, folder: Optional[str]) -> None:
        self.folder = folder
        self.metrics: Dict[str, list] = self._read("metrics.json.gz")
        self.runs: Dict[str, Dict[str, dict]] = {}
        self.dirty: Set[str] = set()

    def _read(self, name: str) -> dict:
        if not self.folder:
            return {}
        path = os.path.join(self.folder, name)
        try:
            with gzip.open(path, "rt", encoding="utf-8") as fh:
                got = json.load(fh)
            return got if isinstance(got, dict) else {}
        except (OSError, ValueError, EOFError, RecursionError, zlib.error):
            return {}

    def month(self, ym: str) -> Dict[str, dict]:
        if ym not in self.runs:
            self.runs[ym] = self._read(f"runs-{ym}.json.gz")
        return self.runs[ym]

    def run(self, rid: str, date: _dt.date) -> Any:
        """A run kept (hsp.Run), or None."""
        from . import hsp
        kept = self.month(date.strftime("%Y-%m")).get(rid)
        if not kept or date >= KEPT_EARLY and not kept.get("settled"):
            return None
        return hsp.Run(rid, date, kept.get("toc", ""), [hsp.Call(*c) for c in kept.get("calls", [])])

    def keep(self, run: Any, date: _dt.date) -> None:
        """Keep a run's details for good, if its day has settled."""
        if (_dt.date.today() - date).days <= SETTLED_DAYS:
            return
        ym = date.strftime("%Y-%m")
        self.month(ym)[run.rid] = {"toc": run.toc, "settled": True,
                                   "calls": [[c.crs, c.pta, c.ptd, c.ata, c.atd, c.reason] for c in run.calls]}
        self.dirty.add(f"runs-{ym}.json.gz")

    def save_or_say(self, log: Log) -> None:
        try:
            self.save()
        except OSError as exc:
            log(f"Warning: HSP's answers could not be kept on this PC ({because(exc)}); they will be asked for again.")

    def save(self) -> None:
        if not self.folder or not self.dirty:
            return
        from rstools.fsutil import atomic_path
        os.makedirs(self.folder, exist_ok=True)
        for name in sorted(self.dirty):
            data = self.metrics if name == "metrics.json.gz" else self.runs[name[5:12]]
            with atomic_path(os.path.join(self.folder, name)) as tmp:
                with gzip.open(tmp, "wt", encoding="utf-8") as fh:
                    json.dump(data, fh, separators=(",", ":"))
        self.dirty.clear()


def _hhmm(secs: Optional[int]) -> str:
    return _hm(secs, "")


def _windows(deps: Sequence[int]) -> List[Tuple[int, int]]:
    """Departure minutes in windows of under an hour (each asked of HSP as one query)."""
    out: List[Tuple[int, int]] = []
    for m in sorted(set(deps)):
        if out and m - out[-1][0] < 60:
            out[-1] = (out[-1][0], m)
        else:
            out.append((m, m))
    return out


def _weeks(dates: Sequence[_dt.date]) -> List[Tuple[_dt.date, _dt.date]]:
    """The dates in Monday-to-Sunday weeks (first and last date of each), so a later check over more days asks HSP
    again only for its new weeks."""
    by: Dict[_dt.date, List[_dt.date]] = defaultdict(list)
    for d in dates:
        by[d - _dt.timedelta(d.weekday())].append(d)
    return [(min(v), max(v)) for _k, v in sorted(by.items())]


def _clock4(mins: int) -> str:
    """HSP's 'HHMM' for a minute of the day (at most 23:59)."""
    return hhmm(min(mins, 1439))


def hsp_days(key: str, versions: Sequence[Version], dates: Sequence[_dt.date],
             progress: Progress = lambda f, m: None, log: Log = lambda m: None,
             stop: Callable[[], bool] = lambda: False, opener=None,
             folder: Optional[str] = "") -> Tuple[List[Day], List[str]]:
    """The runs HSP holds for the versions on the dates (before today): (days, notes). `folder`: where HSP's
    answers are kept ('' the settings folder's, None not kept)."""
    from . import hsp
    from rstools.statspack.loadings import tiploc_crs
    today = _dt.date.today()
    dates = [d for d in dates if d < today]
    if not dates:
        return [], []
    crs_of = tiploc_crs(first=True)
    cache = _Cache(cache_dir() if folder == "" else folder)
    # (from CRS, to CRS, day type) -> {booked departure HHMM: [(date, version)]}
    want: Dict[Tuple[str, str, str], Dict[str, List[Tuple[_dt.date, Version]]]] = defaultdict(
        lambda: defaultdict(list))
    no_crs = 0
    for d in dates:
        for v in running_on(versions, d):
            s = v.service
            a, b = crs_of.get(s.origin, ""), crs_of.get(s.dest, "")
            if not v.train.passenger or not a or not b or a == b or s.dep is None:
                no_crs += 1
                continue
            want[(a, b, day_type(d.weekday()))][_hhmm(s.dep)].append((d, v))
    queries = []
    for (a, b, kind), trains in want.items():
        ds = sorted({d for runs in trains.values() for d, _v in runs})
        mins = [int(p[:2]) * 60 + int(p[2:]) for p in trains]
        for w1, w2 in _windows(mins):
            for d1, d2 in _weeks(ds):
                # (HSP refuses a single minute: a lone 23:59 is asked from 23:58)
                queries.append((a, b, kind, _clock4(min(w1, 1438)), _clock4(w2 + 1), d1, d2))
    rids: Dict[str, Tuple[_dt.date, Version]] = {}
    asked = 0
    for n, (a, b, kind, t1, t2, d1, d2) in enumerate(queries):
        if stop():
            raise DelayError("Stopped.")
        progress(0.05 + 0.25 * n / max(1, len(queries)),
                 f"Asking HSP for the trains (query {n + 1:,} of {len(queries):,})...")
        k = "|".join((a, b, kind, t1, t2, d1.isoformat(), d2.isoformat()))
        # (HSP fills in a day over the days after it: an answer about the last few, or one with no trains about the
        # last fortnight, is asked for again, not kept for good; audit 5)
        age = (today - d2).days
        got = cache.metrics.get(k) if age > SETTLED_DAYS else None
        if not got and age <= EMPTY_DAYS:
            got = None
        if got is None:
            svcs = hsp.services(key, a, b, t1, t2, d1, d2, kind, (), opener, stop)
            got = [[s.ptd, s.pta, s.rids] for s in svcs]
            if age > EMPTY_DAYS or got and age > SETTLED_DAYS:
                cache.metrics[k] = got
                cache.dirty.add("metrics.json.gz")
            asked += 1
        trains = want[(a, b, kind)]
        for ptd, _pta, rid_list in got:
            for d, v in trains.get(ptd, []):
                for rid in rid_list:
                    if str(rid)[:8] == d.strftime("%Y%m%d"):
                        rids[str(rid)] = (d, v)
    todo = [r for r, (d, _v) in rids.items() if cache.run(r, d) is None]
    runs: Dict[str, Any] = {}
    unread = 0
    if todo:
        got_details = hsp.all_details(key, todo, lambda n, of: progress(0.3 + 0.6 * n / of,
                                                                         f"Reading run {n:,} of {of:,}..."),
                                      opener, stop)
        for r in got_details.runs:
            runs[r.rid] = r
            when = rids[r.rid][0] if r.rid in rids else r.date
            if when is not None:
                cache.keep(r, when)
        unread = len(got_details.unread)
    cache.save_or_say(log)
    out: List[Day] = []
    for rid, (d, v) in rids.items():
        run = runs.get(rid) or cache.run(rid, d)
        if run is None:
            continue
        out.append(_hsp_day(v, d, run, crs_of))
    notes = []
    if no_crs:
        notes.append(f"HSP was not asked for {plural(no_crs, 'run')} of empty trains, or whose first or last stop "
                     "has no station code.")
    if unread:
        notes.append(f"The query to HSP ended part way, so {plural(unread, 'run')} "
                     f"{agree(unread, 'was', 'were')} not read. Run the check again for complete figures.")
    log(f"HSP: {plural(len(rids), 'run')} matched to the XML ({plural(asked, 'query', 'queries')} asked, the rest "
        "kept from before).")
    return out, notes


def _over(base: int, t: Optional[int]) -> Optional[int]:
    """An HSP time put on the right day after `base` (clock.roll_on's six-hour rule)."""
    return None if t is None else roll_on(t, base)


def _actual(booked: Optional[int], t: Optional[int], base: int) -> Optional[int]:
    """An HSP actual time on the right day: after `base` as `_over` puts it, unless that is most of a day after its
    booked time (booked at 00:01, left at 23:59 the evening before)."""
    got = _over(base, t)
    return got - 86400 if got is not None and booked is not None and got - booked > 43200 else got


def _hsp_day(v: Version, d: _dt.date, run, crs_of: Dict[str, str]) -> Day:
    """A run from HSP: its calls from the service's first station on, each late against the public time (to the
    minute: the arrival, or the departure at the first), carried over midnight from the departure."""
    first = crs_of.get(v.service.origin, "")
    dest = crs_of.get(v.service.dest, "")
    crs = [c.crs for c in run.calls]
    start = crs.index(first) if first in crs else 0
    base = v.service.dep or 0
    points: List[Point] = []
    reasons: List[str] = []
    arrived: Optional[int] = None
    for i, c in enumerate(run.calls[start:]):
        is_arr = i > 0 and bool(c.pta)
        booked = _over(base, _hsp_secs(c.pta if is_arr else c.ptd))
        actual = _actual(booked, _hsp_secs(c.ata if is_arr else c.atd), base)
        if c.reason:
            reasons.append(c.reason)
        if booked is None:
            continue
        late = actual - booked if actual is not None else None
        point = Point(c.crs, True, booked, None, actual, late, reason=c.reason)
        if is_arr and c.atd:
            point.left = _over(base, _hsp_secs(c.atd))
        if is_arr:
            point.leaves = _over(base, _hsp_secs(c.ptd))
        points.append(point)
        if c.crs == dest and is_arr:
            arrived = late
            break
    return Day(v.service, d, HSP, points, arrived, reasons)


# ------------------------------------------------------------------------------------------------------ measures
@dataclass
class Measures:
    """The industry measures and lateness over a set of runs."""
    stops: int = 0
    on_time: int = 0
    t3: int = 0
    t15: int = 0
    days: int = 0
    arrivals: int = 0
    ppm: int = 0
    casl: int = 0
    no_arrival: int = 0
    late_total: int = 0                 # seconds late at destinations, early counted as 0
    most: Optional[int] = None

    def add(self, day: Day) -> None:
        self.days += 1
        for p in day.stops:
            self.stops += 1
            late = p.late or 0
            self.on_time += late < 60
            self.t3 += late < 180
            self.t15 += late < 900
        if day.arrived is None:
            self.no_arrival += 1
            return
        self.arrivals += 1
        self.ppm += day.arrived < PPM_SECONDS
        self.casl += day.arrived >= CASL_SECONDS
        self.late_total += max(day.arrived, 0)
        self.most = max(self.most or 0, day.arrived)

    @staticmethod
    def _pc(n: int, of: int) -> Optional[float]:
        return round(100.0 * n / of, 1) if of else None

    def figures(self) -> list:
        """On Time, Time to 3, Time to 15, PPM, CaSL (percent), average and most minutes late at destination."""
        avg = round(self.late_total / self.arrivals / 60, 1) if self.arrivals else None
        most = round(max(self.most, 0) / 60) if self.most is not None else None
        return [self._pc(self.on_time, self.stops), self._pc(self.t3, self.stops), self._pc(self.t15, self.stops),
                self._pc(self.ppm, self.arrivals), self._pc(self.casl, self.arrivals), avg, most]


MEASURES = ["On Time (%)", "Time to 3 (%)", "Time to 15 (%)", "PPM (%)", "CaSL (%)", "Average min late",
            "Most min late"]


# ------------------------------------------------------------------------------------------------------ the check
@dataclass(frozen=True)
class Stations:
    """Every train between two stations, in place of an XML's (rstools.livefeed.stations; 5.0.49)."""
    frm: str                                   # CRS
    to: str
    t1: str                                    # booked departures from the first station, 'HHMM' to 'HHMM'
    t2: str
    tocs: Tuple[str, ...] = ()                 # Darwin's operator codes (none: all)


@dataclass
class Query:
    xml: str
    picks: str
    d1: _dt.date
    d2: _dt.date
    weekdays: Tuple[int, ...] = (0, 1, 2, 3, 4)
    source: str = "both"
    late_daily: bool = False
    sections: bool = False
    compare: Optional[Tuple[_dt.date, _dt.date]] = None
    operators: Tuple[str, ...] = ()            # only these operators' trains (SNGX, TLGN, Other; none: all; 4.37.31)
    dwells: bool = False
    every_run: bool = False
    stations: Optional[Stations] = None        # (then xml, picks and operators are not used)
    platforms: bool = False                    # (5.0.53: Live records only, HSP gives no platforms)


def of_operators(plan, versions: List[Version], operators: Sequence[str]) -> List[Version]:
    """The versions of trains `operators` work (by the depots of the unit diagrams that work them, as the station
    book tells them: stationbook.train_groups; a train no SNGX or TLGN diagram works is Other's); all when none."""
    if not operators:
        return versions
    from rstools.stationbook import train_groups
    groups = train_groups(plan)
    return [v for v in versions if (groups.get(v.train.id) or {"Other"}) & set(operators)]


@dataclass
class Found:
    """What a check read: the services chosen, how many days each was planned, and the runs from each source."""
    versions: List[Version]
    planned: Dict[Service, int]
    days: List[Day]
    names: Callable[[str], str]
    notes: List[str] = field(default_factory=list)
    between: Optional["Between"] = None        # HSP's own trains, for a check between two stations


def check_query(q: Query) -> str:
    """What stops a check ('' when it can run), in plain words."""
    from rstools import limits
    if q.source not in SOURCES:
        return "Choose HSP, Live records or both."
    if q.platforms and (q.source == "hsp" or q.stations):
        return "Platforms used come from Live records: choose Live records or both, with an XML."
    if q.d2 < q.d1:
        from rstools.fsutil import DATES_WRONG_WAY
        return DATES_WRONG_WAY
    if not q.weekdays:
        return "Choose at least one day of the week."
    if q.compare and q.compare[1] < q.compare[0]:
        return "The second range's last date is before its first."
    most = limits.get("HSP_MAX_DAYS")
    for a, b in [(q.d1, q.d2)] + ([q.compare] if q.compare else []):
        if (b - a).days + 1 > most:
            return f"Choose at most {most:,} days in a range."
    if q.stations:
        from .stations import problem
        return problem(q)
    return ""


def read_days(q: Query, d1: _dt.date, d2: _dt.date, key: str = "", plan=None, progress: Progress = lambda f, m: None,
              log: Log = lambda m: None, stop: Callable[[], bool] = lambda: False, opener=None,
              records: Optional[str] = None, cache: Optional[str] = "") -> Found:
    """The chosen services' runs between two dates, from the sources asked for (`records`: Live records folder,
    None the settings folder's; `cache`: HSP's answers, as hsp_days)."""
    from rstools import stationbook
    from rstools.statspack.choices import corridor_list
    if plan is None:
        progress(0.01, "Reading the XML...")
        plan = stationbook.read_plan(q.xml)
    corridors = corridor_list()
    picks = parse_picks(q.picks, [g.name for g in corridors])
    versions = choose(plan, picks, corridors)
    if not versions:
        raise DelayError(f"The XML has no trains for {picks_text(picks)}. Check the headcodes and service groups.")
    versions = of_operators(plan, versions, q.operators)
    if not versions:
        raise DelayError(f"None of the trains for {picks_text(picks)} are worked by {', '.join(q.operators)}. "
                         "Choose other operators, or none for all of them.")
    dates = dates_in(d1, d2, q.weekdays)
    planned: Dict[Service, int] = defaultdict(int)
    for d in dates:
        for v in running_on(versions, d):
            planned[v.service] += 1
    days: List[Day] = []
    notes: List[str] = []
    if not planned:
        notes.append(f"None of the chosen trains runs in the XML between {d1:%d/%m/%Y} and {d2:%d/%m/%Y} on the "
                     "days chosen: check the XML covers those dates.")
    if q.source in ("both", "live") and planned:
        progress(0.02, "Reading Live records...")
        got, unmatched = live_days(versions, dates, records, stop)
        days += got
        log(f"Live records: {plural(len(got), 'run')} matched to the XML" + (
            f"; {plural(unmatched, 'train')} of those headcodes at the XML's places did not match its times"
            if unmatched else "") + ".")
    if q.source in ("both", "hsp") and planned:
        if not key:
            raise DelayError("Add your Rail Data Marketplace key for HSP in Settings > Accounts and keys, or choose "
                             "Live records only.")
        got, hsp_notes = hsp_days(key, versions, dates, progress, log, stop, opener, cache)
        days += got
        notes += hsp_notes
    return Found(versions, dict(planned), days, _names(plan), notes)


def _names(plan) -> Callable[[str], str]:
    """A place's name: the XML's for a TIPLOC, the station's for a CRS (HSP's)."""
    from .stations import station_names
    crs = station_names()

    def name(code: str) -> str:
        return plan.locations.get(code) or crs(code)
    return name


def measured(days: Sequence[Day]) -> List[Day]:
    """The runs the measures count: HSP's where it has the service's run that day, else Live's."""
    has = {(d.service, d.date) for d in days if d.source == HSP}
    return [d for d in days if d.source == HSP or (d.service, d.date) not in has]


def compared(days: Sequence[Day]) -> List[Tuple[Day, Day]]:
    """(HSP's, Live's) for each run both hold."""
    live = {(d.service, d.date): d for d in days if d.source == LIVE}
    return [(d, live[(d.service, d.date)]) for d in days if d.source == HSP and (d.service, d.date) in live]


# ------------------------------------------------------------------------------------------------------ tables
def _min(secs: Optional[int]) -> Optional[float]:
    return round(secs / 60, 1) if secs is not None else None


TRAIN_HEADERS = ["Train", "Departs", "From", "To", "Arrives", "Chosen by", "Days planned", "Days recorded",
                 "Station stops recorded"] + MEASURES + ["No arrival recorded", "Days from HSP", "Days from Live"]
GROUP_HEADERS = ["Chosen by", "Trains", "Days planned", "Days recorded", "Station stops recorded"] + MEASURES + [
    "No arrival recorded"]
SECTION_HEADERS = ["Source", "From", "To", "Runs", "Average min lost", "Minutes lost in all",
                   f"Runs losing {LOST} min or more", "Most min lost"]
REASON_HEADERS = ["Reason code", "Reason", "Calls", "Trains"]
DAILY_HEADERS = ["Train", "Departs", "Place", "Days late 3 min or more", "Days recorded there", "Median min late"]
RUNNING_HEADERS = ["Source", "From", "To", "Runs", "Planned (min)", "Median actual (min)", "90th percentile (min)",
                   "Median over plan (min)", "90th percentile over plan (min)"]
COMPARED_HEADERS = ["Train", "Departs", "Date", "HSP min late at destination", "Live min late at destination",
                    "Difference (min)"]
DWELL_HEADERS = ["Source", "Station", "CRS", "Runs", "Booked dwell (min)", "Actual dwell (min)", "Over (min)",
                 f"Runs {LOST} min or more over", "Most over (min)"]
RUN_HEADERS = ["Train", "Departs", "Date", "Source", "Station", "Booked arrival", "Actual arrival",
               "Booked departure", "Actual departure", "Min late", "Note"]
PLATFORM_HEADERS = ["Station", "Booked platform", "Runs compared", "As booked", "As booked (%)", "Trains",
                    "Other platforms used (runs)", "Note"]
REPLATFORM_HEADERS = ["Train", "Departs", "From", "To", "Station", "Booked platform", "Mostly used", "Runs compared",
                      "As booked", "Other platforms used (runs)"]
MOST_RUN_ROWS = 200_000             # calls listed on Every Run
SOURCE_LABELS = {"both": "HSP and Live records", "hsp": "HSP", "live": "Live records"}


def _service_cells(s: Service, names: Callable[[str], str]) -> list:
    return [s.headcode, _hm(s.dep), names(s.origin), names(s.dest), _hm(s.arr)]


def _groups(found: Found) -> Dict[Service, Tuple[str, ...]]:
    out: Dict[Service, Tuple[str, ...]] = {}
    for v in found.versions:
        out[v.service] = tuple(dict.fromkeys(out.get(v.service, ()) + v.groups))
    return out


def by_train(found: Found) -> List[list]:
    per: Dict[Service, Measures] = defaultdict(Measures)
    src: Dict[Service, Dict[str, int]] = defaultdict(lambda: {HSP: 0, LIVE: 0})
    for d in measured(found.days):
        per[d.service].add(d)
    for d in found.days:
        src[d.service][d.source] += 1
    groups = _groups(found)
    rows = []
    for s in sorted(found.planned, key=Service.sort_key):
        m = per.get(s, Measures())
        rows.append(_service_cells(s, found.names) + [", ".join(groups.get(s, ())), found.planned[s], m.days,
                                                      m.stops] + m.figures() + [m.no_arrival, src[s][HSP],
                                                                                src[s][LIVE]])
    return rows


def by_group(found: Found) -> List[list]:
    runs = measured(found.days)
    groups = _groups(found)
    rows = []
    for g in sorted({g for gs in groups.values() for g in gs}):
        svcs = [s for s in found.planned if g in groups.get(s, ())]
        m = Measures()
        for d in runs:
            if g in groups.get(d.service, ()):
                m.add(d)
        rows.append([g, len(svcs), sum(found.planned[s] for s in svcs), m.days, m.stops] + m.figures()
                    + [m.no_arrival])
    return rows


def _sections(days: Sequence[Day]) -> Dict[Tuple[str, str, str], List[Tuple[Optional[int], int, int]]]:
    """(source, from, to) -> [(planned seconds, actual seconds, seconds lost)] between two places recorded in turn:
    Live's against the working times, HSP's against the public times."""
    out: Dict[Tuple[str, str, str], List[Tuple[Optional[int], int, int]]] = {}
    for d in days:
        pts = [p for p in d.points if p.actual is not None and p.late is not None]
        for a, b in zip(pts, pts[1:]):
            plan_a = a.working if d.source == LIVE else a.booked
            plan_b = b.working if d.source == LIVE else b.booked
            actual = b.actual - a.actual                                            # type: ignore[operator]
            if plan_a is not None and plan_b is not None:
                planned: Optional[int] = plan_b - plan_a
                lost = actual - plan_b + plan_a
            else:
                planned, lost = None, b.late - a.late                               # type: ignore[operator]
            out.setdefault((d.source, a.loc, b.loc), []).append((planned, actual, lost))
    return out


def lost_by_section(found: Found) -> List[list]:
    rows: List[List[Any]] = []
    for (src, a, b), runs in _sections(found.days).items():
        lost = [r[2] for r in runs]
        rows.append([src, found.names(a), found.names(b), len(lost), round(sum(lost) / len(lost) / 60, 1),
                     round(sum(x for x in lost if x > 0) / 60), sum(1 for x in lost if x >= LOST * 60),
                     round(max(lost) / 60)])
    rows.sort(key=lambda r: (-r[5], r[0], r[1], r[2]))
    return rows


def _pct(values: Sequence[int], share: float) -> int:
    s = sorted(values)
    return s[min(len(s) - 1, int(round(share * (len(s) - 1))))]


def section_running(found: Found) -> List[list]:
    rows: List[List[Any]] = []
    for (src, a, b), runs in _sections(found.days).items():
        have = [(p, act) for p, act, _l in runs if p is not None]
        if len(have) < SECTION_RUNS:
            continue
        planned = statistics.median(p for p, _a in have)
        actual = [act for _p, act in have]
        over = [act - p for p, act in have]
        rows.append([src, found.names(a), found.names(b), len(have), round(planned / 60, 1),
                     round(statistics.median(actual) / 60, 1), round(_pct(actual, 0.9) / 60, 1),
                     round(statistics.median(over) / 60, 1), round(_pct(over, 0.9) / 60, 1)])
    rows.sort(key=lambda r: (-r[7], -r[8], r[0], r[1], r[2]))
    return rows


def reasons(found: Found) -> List[list]:
    from .reasons import name
    calls: Dict[str, int] = defaultdict(int)
    trains: Dict[str, Set[Service]] = defaultdict(set)
    for d in found.days:
        for r in d.reasons:
            calls[r] += 1
            trains[r].add(d.service)
    return [[code, name(code), n, len(trains[code])]
            for code, n in sorted(calls.items(), key=lambda kv: (-kv[1], kv[0]))]


def late_daily(found: Found) -> List[list]:
    at: Dict[Tuple[Service, str], List[int]] = defaultdict(list)
    for d in measured(found.days):
        for p in d.points:
            if p.late is not None:                       # (by place: HSP names stations by CRS, Live by TIPLOC)
                at[(d.service, place(p.loc))].append(p.late)
    rows: List[list] = []
    for (s, loc), lates in at.items():
        n = sum(1 for x in lates if x >= LATE_DAILY)
        if n >= LATE_DAILY_DAYS and n > LATE_DAILY_SHARE * len(lates):
            rows.append([s.headcode, _hm(s.dep), found.names(loc), n, len(lates),
                         round(statistics.median(lates) / 60, 1)])
    rows.sort(key=lambda r: (-int(r[3]) / int(r[4]), -float(r[5]), str(r[0]), str(r[1]), str(r[2])))
    return rows


def dwells(found: Found) -> List[list]:
    """Each stop between a train's first and last: how long it stood against the booked (HSP's by the public times,
    Live's by the working times). A train arriving early is counted from its booked arrival: waiting for its booked
    departure is not time over. In line order between two stations, else the most over first."""
    from rstools.statspack.loadings import tiploc_crs
    crs_of = tiploc_crs(first=True)
    stood: Dict[Tuple[str, str], List[Tuple[int, int]]] = defaultdict(list)       # (booked, over) seconds
    at: Dict[str, List[int]] = defaultdict(list)
    for d in found.days if found.between is None else found.between.through:
        for i, p in enumerate(d.points):
            at[p.loc].append(i)
            arr, dep = (p.working, p.working_dep) if d.source == LIVE else (p.booked, p.leaves)
            if not p.stop or p.loc == d.service.dest or arr is None or dep is None or p.actual is None or \
                    p.left is None:
                continue
            stood[(d.source, p.loc)].append((dep - arr, p.left - dep - max(p.actual - arr, 0)))
    rows: List[list] = []
    line = found.between is not None
    for (src, loc), got in sorted(stood.items(), key=lambda kv: (sum(at[kv[0][1]]) / len(at[kv[0][1]]), kv[0])):
        n, over = len(got), [o for _b, o in got]
        rows.append([src, found.names(loc), crs_of.get(loc, loc), n, round(sum(b for b, _o in got) / n / 60, 1),
                     round(sum(b + o for b, o in got) / n / 60, 1), round(sum(over) / n / 60, 1),
                     sum(1 for x in over if x >= LOST * 60), round(max(over) / 60)])
    return rows if line else sorted(rows, key=lambda r: (-r[6], r[0], r[1]))


def _plat_number(plat: str) -> str:
    """A platform as Live records give it: TRUST has the number alone, the XML can add the part (2A is 2); one with
    no number (the A of St Pancras) as it is."""
    m = re.match(r"\d+", plat)
    return m.group().lstrip("0") or "0" if m else plat.upper()


@dataclass
class Platforms:
    """The platforms trains used against those booked, at station stops in Live records."""
    platforms: List[list]
    trains: List[list]                  # regularly on another platform
    stops: int = 0                      # station stops in Live records
    reported: int = 0                   # ... with a platform reported
    compared: int = 0                   # ... and one booked that can be compared
    as_booked: int = 0
    unlike: int = 0                     # booked by a name, reported by a number (or the other way): not compared


def platforms_used(found: Found) -> Platforms:
    """How often each booked platform, and each train at a station, was used as booked (5.0.53). A platform no run is
    reported at, while PLAT_NUMBERED runs or more of 3 trains or more are all reported at one other, is numbered
    differently in the two (Seaford's 1 is Live's 2): said beside it, and its trains are not listed as replatformed."""
    out = Platforms([], [])
    by_plat: Dict[Tuple[str, str], Dict[Tuple[Service, str], List[str]]] = defaultdict(lambda: defaultdict(list))
    for d in found.days:
        if d.source != LIVE:
            continue
        for p in d.points:
            if not p.stop:
                continue
            out.stops += 1
            out.reported += bool(p.plat)
            if not p.plat or not p.booked_plat:
                continue
            used, booked = _plat_number(p.plat), _plat_number(p.booked_plat)
            if used.isdecimal() != booked.isdecimal():
                out.unlike += 1
                continue
            out.compared += 1
            out.as_booked += used == booked
            by_plat[(p.loc, booked)][(d.service, p.booked_plat)].append(used)

    def others(used: Dict[str, int], booked: str) -> str:
        return ", ".join(f"{k} ({n})" for k, n in sorted(used.items(), key=lambda kv: (-kv[1], len(kv[0]), kv[0]))
                         if k != booked)
    shares: List[Tuple[tuple, list]] = []
    listed: List[Tuple[tuple, list]] = []
    for (loc, booked), trains in by_plat.items():
        every = Counter(u for got in trains.values() for u in got)
        n, ok = sum(every.values()), every[booked]
        numbered = not ok and len(every) == 1 and n >= PLAT_NUMBERED and len({s for s, _b in trains}) >= 3
        note = (f"Always reported as platform {next(iter(every))}: the timetable and Live records may number it "
                "differently") if numbered else ""
        name = found.names(loc)
        shares.append(((name, len(booked), booked), [name, booked, n, ok, round(100.0 * ok / n, 1),
                                                     len({s for s, _b in trains}), others(every, booked), note]))
        if numbered:
            continue
        for (s, as_typed), got in trains.items():
            mine = Counter(got)
            off = len(got) - mine[booked]
            if off < PLAT_DAYS or off <= PLAT_SHARE * len(got):
                continue
            most = min(mine, key=lambda k: (-mine[k], len(k), k))
            listed.append(((-off / len(got), -off, name, s.sort_key()),
                           [s.headcode, _hm(s.dep), found.names(s.origin), found.names(s.dest), name, as_typed, most,
                            len(got), mine[booked], others(mine, booked)]))
    out.platforms = [r for _k, r in sorted(shares, key=lambda t: t[0])]
    out.trains = [r for _k, r in sorted(listed, key=lambda t: t[0])]
    return out


def _platform_note(p: Platforms) -> str:
    from rstools.naming import plural
    if not p.stops:
        return "Platforms: Live records have no station stop of these trains on these dates."
    text = (f"Platforms: {p.reported:,} of {plural(p.stops, 'station stop')} in Live records had a platform "
            f"({100.0 * p.reported / p.stops:.1f}%), and {p.compared:,} could be compared with a platform "
            f"booked in the XML: {p.as_booked:,} used it.")
    if p.unlike:
        text += (f" {plural(p.unlike, 'stop')} booked at a platform with a name, not a number, "
                 f"{'was' if p.unlike == 1 else 'were'} left out.")
    return text + (" Live records give a platform's number only, so 2A counts as 2. HSP gives no platforms, nor does "
                   "the running record kept for days Live trains no longer keeps.")


def every_run(found: Found) -> List[list]:
    """Each run's station stops with their booked and actual times, the first MOST_RUN_ROWS of them; a run with no
    arrival recorded at its destination says so, and so does one the measures leave out."""
    from .reasons import name
    used = {id(d) for d in measured(found.days)}
    rows: List[list] = []
    for d in sorted(found.days, key=lambda d: (d.service.sort_key(), d.date, d.source)):
        head = [d.service.headcode, _hm(d.service.dep), d.date.strftime("%d/%m/%Y"), d.source]
        left_out = [] if id(d) in used else ["not counted: HSP has this run"]
        for p in d.points:
            if not p.stop:
                continue
            first = p.loc == d.service.origin
            arr = ["", ""] if first else [_hm(p.booked), _hm(p.actual)]
            dep = [_hm(p.booked), _hm(p.actual)] if first else [_hm(p.leaves), _hm(p.left)]
            rows.append(head + [found.names(p.loc)] + arr + dep + [_min(p.late), "; ".join(
                ([name(p.reason)] if p.reason else []) + left_out)])
        if d.arrived is None:
            rows.append(head + [found.names(d.service.dest), "", "", "", "", None,
                                "; ".join(["No arrival recorded (cancelled, or not recorded)"] + left_out)])
        if len(rows) > MOST_RUN_ROWS:
            break
    return rows[:MOST_RUN_ROWS]


def sources_compared(found: Found) -> List[list]:
    rows = []
    for h, li in sorted(compared(found.days), key=lambda p: (p[0].service.sort_key(), p[0].date)):
        a, b = _min(h.arrived), _min(li.arrived)
        rows.append([h.service.headcode, _hm(h.service.dep), h.date.strftime("%d/%m/%Y"), a, b,
                     round(b - a, 1) if a is not None and b is not None else None])
    return rows


ONLY_FIRST, ONLY_SECOND = "Only in the first range", "Only in the second range"   # (Two Date Ranges)


def _runs(found: Found) -> Dict[Service, Any]:
    """Each service chosen as trainchange.Run, from the first of its versions (for pairing the two ranges)."""
    from rstools import trainchange as TC
    out: Dict[Service, Any] = {}
    for v in found.versions:
        if v.service in found.planned and v.service not in out:
            out[v.service] = TC.Run(v.service.headcode, TC.stops_of(v.train.calls))
    return out


def two_ranges(first: Found, second: Found) -> Tuple[List[str], List[list]]:
    """Each train's and group's measures in the two ranges and the change (the second less the first). A train is
    paired across the ranges as the date splits report pairs them (rstools.trainchange: by headcode, in order of
    departure, once the trains the same in both are paired), so a train retimed between the two shows on one row,
    with what changed in its timetable; a train planned in one range only (another weekday's, or a new train) says
    so."""
    from rstools import trainchange as TC
    heads = ["Train or group", "Departs"]
    for m in MEASURES:
        heads += [f"{m} first", f"{m} second", f"{m} change"]
    heads.append("Timetable change")
    n = len(MEASURES)

    def figures(found: Found) -> Dict[Service, list]:
        rows = {(r[0], r[1], r[2], r[3]): r[9:9 + n] for r in by_train(found)}
        return {s: rows[(s.headcode, _hm(s.dep), found.names(s.origin), found.names(s.dest))]
                for s in found.planned}
    a, b = figures(first), figures(second)
    runs_a, runs_b = _runs(first), _runs(second)
    service_of = {id(r): s for runs in (runs_a, runs_b) for s, r in runs.items()}
    trains: List[Tuple[Optional[Service], Optional[Service], str]] = [(sv, sv, "") for sv in runs_a if sv in runs_b]
    by_dep = lambda r: (r.dep is None, r.dep or 0)
    order = sorted((r for sv, r in runs_a.items() if sv not in runs_b), key=by_dep)  # (the same train in both: paired)
    later = sorted((r for sv, r in runs_b.items() if sv not in runs_a), key=by_dep)
    paired, gone, new = TC.pairs(order, later)
    for ra, rb in paired:
        trains.append((service_of[id(ra)], service_of[id(rb)],
                       "; ".join(f"{k}: {d}" if d else k for k, d in TC.compare(ra, rb, first.names))))
    trains += [(service_of[id(r)], None, ONLY_FIRST) for r in gone]
    trains += [(None, service_of[id(r)], ONLY_SECOND) for r in new]

    def row(name: str, departs: str, x: Optional[list], y: Optional[list], change: str) -> list:
        out: list = [name, departs]
        for p, q in zip(x or [None] * n, y or [None] * n):
            out += [p, q, round(q - p, 1) if p is not None and q is not None else None]
        return out + [change]
    rows = []
    for sa, sb, change in sorted(trains, key=lambda t: Service.sort_key(t[1] or t[0])):   # type: ignore[arg-type]
        s = sb or sa
        assert s is not None
        rows.append(row(s.headcode, _hm(s.dep), a.get(sa) if sa else None, b.get(sb) if sb else None, change))
    ga = {str(r[0]): r[5:5 + n] for r in by_group(first)}
    gb = {str(r[0]): r[5:5 + n] for r in by_group(second)}
    rows += [row(g, "", ga.get(g), gb.get(g), "") for g in sorted(set(ga) | set(gb))]
    return heads, rows


# ------------------------------------------------------------------------------------------------------ saving
def default_name(picks: str, d1: _dt.date, d2: _dt.date) -> str:
    short = re.sub(r"[^\w ,]+", " ", picks).strip()
    short = short if len(short) <= 40 else short[:37].rstrip(" ,") + "..."
    return f"Delays {short} {d1:%d-%m-%Y} to {d2:%d-%m-%Y}"


def picked(q: Query) -> str:
    """What was chosen, for the output's name: the trains typed, or 'BTN to VIC'."""
    return f"{q.stations.frm} to {q.stations.to}" if q.stations else q.picks


@dataclass
class Result:
    path: str
    summary: str
    warning: str = ""
    found: Optional[Found] = None
    second: Optional[Found] = None


def _days_words(weekdays: Sequence[int]) -> str:
    from rstools.days import DAY_NAMES
    ds = sorted(set(weekdays))
    if ds == [0, 1, 2, 3, 4]:
        return "weekdays"
    return ", ".join(DAY_NAMES[d] + "s" for d in ds)


def recorded(found: Found) -> List[Day]:
    """The runs the measures count (between two stations, those HSP gave details of)."""
    return [d for d in measured(found.days) if d.points or found.between is None]


def trains_in(found: Found) -> int:
    return len(found.between.services) if found.between is not None else len(found.planned)


def write(path: str, q: Query, found: Found, second: Optional[Found] = None) -> str:
    """The workbook (Excel), written safely; the path."""
    from rstools.docexport import Section
    from rstools.fsutil import clean_cell
    from rstools.timetable.xlstyle import add_sheet, new_workbook, save
    span = f"{q.d1:%d/%m/%Y} to {q.d2:%d/%m/%Y}"
    note = ("On Time, Time to 3 and Time to 15 are shares of station stops recorded; PPM (arrived less than 5 "
            "minutes late) and CaSL (30 minutes late or more) are shares of days with an arrival recorded. Lateness "
            "is against the public times.")
    secs: List[Tuple[str, Section, List[int]]]
    if q.stations:
        from . import stations as ST
        what = ST.described(q, found.names)
        secs = [("By Train", Section(f"Delays by train: {what}, {span}", ST.TRAIN_HEADERS + MEASURES[:5],
                                     ST.by_train(q, found),
                                     note=f"{note} A train is on time when it arrives in the booked minute or earlier; "
                                          "the arrival counted is the one at the second station."),
                 [10, 20, 10, 20, 20, 20, 9]),
                ("Time Lost Between Stations", Section(
                    "Time lost between stations (booked and actual minutes from departure to the next arrival, on "
                    "average)", ST.STRETCH_HEADERS, ST.stretches(q, found),
                    note="Lost is the actual minutes less the booked, on average; a negative figure is time gained."),
                 [22, 9, 22, 9])]
    else:
        what = q.picks
        secs = [("By Train", Section(f"Delays by train: {q.picks}, {span}", TRAIN_HEADERS, by_train(found), note=note),
                 [8, 8, 22, 22, 8, 14]),
                ("By Service Group", Section("Delays by service group", GROUP_HEADERS, by_group(found)), [16]),
                ("Minutes Lost by Section", Section(
                    "Minutes lost by section (lateness gained between two places recorded in turn)",
                    SECTION_HEADERS, lost_by_section(found),
                    note="Live records count against the working times, HSP's against the public times; a negative "
                         "figure is time made up."), [8, 24, 24])]
    secs += [("Delay Reasons", Section("Delay reasons (Darwin's late running and cancellation codes, from HSP)",
                                      REASON_HEADERS, reasons(found),
                                      note="Reasons in words from National Rail's Darwin reference data, via the "
                                           "Open Rail Data wiki (CC BY-SA 4.0)."), [12, 60])]
    if q.late_daily:
        secs.append(("Late Day After Day", Section(
            "Late day after day: trains 3 minutes late or more at the same place on most days recorded there",
            DAILY_HEADERS, late_daily(found)), [8, 8, 24]))
    if q.sections:
        secs.append(("Section Running", Section(
            f"Section running against the plan (planned and actual minutes between two places recorded in turn, "
            f"where {SECTION_RUNS} runs or more were recorded)",
            RUNNING_HEADERS, section_running(found),
            note="Live records against the working times, HSP's against the public times."), [8, 24, 24]))
    if q.dwells:
        secs.append(("Dwells", Section(
            "Dwells (booked and actual minutes stood at each stop between a train's first and last, on average)",
            DWELL_HEADERS, dwells(found),
            note="HSP's by the public times, Live records' by the working times. A train that arrives early is counted "
                 "from its booked arrival, so waiting for its booked departure is not time over."), [8, 24, 8]))
    used = platforms_used(found) if q.platforms else None
    if used is not None:
        secs.append(("Platforms", Section(
            "Platforms used against those booked (station stops in Live records, by booked platform)",
            PLATFORM_HEADERS, used.platforms), [24, 9, 10, 9, 9, 8, 34, 50]))
        secs.append(("Regularly Replatformed", Section(
            "Regularly replatformed: trains at another platform on most of the days recorded there, and on "
            f"{PLAT_DAYS} or more", REPLATFORM_HEADERS, used.trains), [8, 8, 22, 22, 24, 9, 9, 10, 9, 34]))
    listed: List[list] = []
    if q.every_run:
        listed = every_run(found)
        secs.append(("Every Run", Section("Every run: its station stops, booked and actual public times", RUN_HEADERS,
                                          listed), [28 if q.stations else 8, 8, 12, 8, 24]))
    if second is not None and q.compare:
        heads, rows = two_ranges(found, second)
        secs.append(("Two Date Ranges", Section(
            f"Two date ranges compared: {span} (first) and {q.compare[0]:%d/%m/%Y} to {q.compare[1]:%d/%m/%Y} "
            "(second)", heads, rows, note="Change is the second range less the first."), [16, 8]))
    if q.source == "both" and not q.stations:
        secs.append(("Sources Compared", Section(
            "HSP and Live records compared (runs both hold)", COMPARED_HEADERS, sources_compared(found),
            note="The measures use HSP's figures where both hold a run."), [8, 8, 12]))
    of_xml = "" if q.stations else f", timetable {os.path.basename(q.xml)}"
    operators = q.stations.tocs if q.stations else q.operators
    source = "hsp" if q.stations else q.source
    notes = [[f"Trains: {what}, on {_days_words(q.weekdays)} from {span}{of_xml}."
              + (f" Operators: {', '.join(operators)} only." if operators else "")],
             [f"Source: {SOURCE_LABELS[source]}. HSP is Historical Service Performance, Rail Data Marketplace, "
              "from Darwin (shared under its licence, not to be resold as it is); Live records are Network Rail's "
              "train movements (TRUST) kept on this PC while Live was on."]]
    notes += [[n] for n in found.notes + (second.notes if second is not None else [])]
    if used is not None:
        notes.append([_platform_note(used)])
    if len(listed) == MOST_RUN_ROWS:
        notes.append([f"Every Run lists the first {MOST_RUN_ROWS:,} stops only: choose fewer trains or dates for all "
                      "of them."])
    secs.append(("Notes", Section("Notes", ["Note"], notes), [120]))
    wb = new_workbook()
    for title, sec, widths in secs:
        cols = widths + [12] * (len(sec.headers) - len(widths))
        fmts = {i + 1: "0.0" for i, h in enumerate(sec.headers)
                if "(%)" in h or "change" in h or h.endswith((" first", " second"))
                or h.startswith(("Average", "Median", "90th", "Planned (", "Difference", "HSP min", "Live min",
                                 "Booked (", "Actual (", "Lost (", "Booked dwell", "Actual dwell", "Over (",
                                 "Min late"))}
        add_sheet(wb, title, sec.headers, [[clean_cell(c) for c in r] for r in sec.rows], cols, formats=fmts,
                  heading=sec.title, note=sec.note)
    from rstools import summarysheet
    from rstools.naming import plural
    runs = recorded(found)
    summarysheet.add(wb, "What was checked", [notes[0][0], notes[1][0],
                                             f"Found: {plural(trains_in(found), 'train')}"
                                             + (f" and {plural(len(runs), 'run')} recorded." if runs else
                                                ", with no run recorded.")]
                     + ([f"Also compared with {q.compare[0]:%d/%m/%Y} to {q.compare[1]:%d/%m/%Y}."]
                        if second is not None and q.compare else []))
    save(wb, path, secs[0][1].title, [s for _t, s, _w in secs])
    return path


def run(q: Query, out_dir: str, name: str = "", key: str = "", progress: Progress = lambda f, m: None,
        log: Log = lambda m: None, stop: Callable[[], bool] = lambda: False, opener=None,
        records: Optional[str] = None, cache: Optional[str] = "") -> Result:
    """Check the chosen services' delays and save the workbook. DelayError in plain words."""
    from rstools import stationbook
    from rstools.fsutil import output_folder, unique_stem
    from .hsp import HspError
    problem = check_query(q)
    if problem:
        raise DelayError(problem)
    second: Optional[Found] = None
    try:
        if q.stations:
            from . import stations
            if not key:
                raise DelayError("Add your Rail Data Marketplace key for HSP in Settings > Accounts and keys.")
            found = stations.read(q, key, progress, log, stop, opener, cache)
        else:
            progress(0.01, "Reading the XML...")
            plan = stationbook.read_plan(q.xml)
            found = read_days(q, q.d1, q.d2, key, plan, progress, log, stop, opener, records, cache)
            second = read_days(q, q.compare[0], q.compare[1], key, plan, progress, log, stop, opener, records,
                               cache) if q.compare else None
    except HspError as exc:
        raise DelayError(str(exc)) from None
    except stationbook.StationBookError as exc:
        raise DelayError(str(exc)) from None
    folder = output_folder(out_dir)
    os.makedirs(folder, exist_ok=True)
    stem = unique_stem(folder, name or default_name(picked(q), q.d1, q.d2), (".xlsx",))
    path = os.path.join(folder, stem + ".xlsx")
    progress(0.95, "Saving...")
    write(path, q, found, second)
    runs = recorded(found)
    m = Measures()
    for d in runs:
        m.add(d)
    ppm = m.figures()[3]
    summary = nonzero([(trains_in(found), lambda n: agree(n, "train", "trains")),
                       (len(runs), lambda n: agree(n, "run", "runs"))], "No trains found") + (
        f"; PPM {ppm:.1f}%" if ppm is not None else "")
    if found.between is not None:
        from .stations import cut_short, stretches
        worst = max(stretches(q, found), key=lambda r: r[7], default=None)
        if worst is not None and worst[7] > 0:
            summary += f"; most time lost {worst[0]} to {worst[2]}, {worst[7]:.1f} min on average"
        ended = f"{cut_short(found.between.unread)} {found.between.ended}" if found.between.unread else ""
        nothing = "" if found.between.through else "No run between the two stations has its times recorded."
        return Result(path, summary + ".", " ".join(t for t in (nothing, ended) if t), found)
    summary += "."
    warning = "" if runs else "No runs were found for these trains and dates: " + (
        "Live records cover only days Live was on." if q.source == "live" else
        "check the dates are before today and covered by the XML.")
    if runs and second is not None and not measured(second.days):
        warning = "No runs were found on the dates to compare with, so nothing was compared."
    return Result(path, summary, warning, found, second)
