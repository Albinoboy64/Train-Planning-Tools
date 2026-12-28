"""Check crowding and performance (stage 6 of the plan to 5.0): GTR's worst trains for crowding, delays and
cancellations, the reasons the evidence suggests, and fixes checked against the plan.

Inputs: the Attune XML(s), GTR's passenger loading files (rstools.statspack.loadings) and real running (Live's
records, HSP, or both, through rstools.livefeed.delays). Each count is matched to the part of the timetable its date
falls in (the date split report's parts, rstools.berthing.splitcheck.survey) and to the train version valid that day,
so summer trains are not judged on term-time loads. A train with no arrival recorded stays out of PPM and CaSL and is
counted in its own column (Q-014).

Crowding is measured at the train's busiest point: the load as a share of the planned formation's capacity (seats and
standing, from the fleet list), the days it was full (GTR caps a count at the capacity of the formation counted), and
the minutes it ran with people standing (the load above the seats, between counted stops). The Department for
Transport's measure (passengers in excess of capacity, PiXC) is given where it applies: trains arriving at a city
centre station 07:00-09:59 or leaving one 16:00-18:59, standard class only, at the critical load point, with the
standing allowance only where the time from the stop before (morning) or to the stop after (evening) is 20 minutes
or less. It is the DfT's method on GTR's counts, not the DfT's own figures.

Fixes are proposed only where the rules the owner confirmed allow them (CONFIRM_FOLDER: which formations may run, the
longest train each platform takes); each lists what it checked and what it did not."""
from __future__ import annotations

import datetime as _dt
import os
import re
import statistics
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, Iterable, List, Optional, Sequence, Set, Tuple

from rstools.plainerror import because
from rstools import csvfile
from rstools.livefeed.delays import SOURCE_WORDS as DL_SOURCE_WORDS
from rstools.clock import DAY_SECONDS as DAY, clock
from rstools.naming import plural

Log = Callable[[str], None]
Progress = Callable[[float, str], None]

CITY_CENTRE = frozenset({"VIC", "LBG", "BFR", "CTK", "ZFD", "STP", "KGX", "MOG", "BTN", "CBG"})
AM_PEAK, PM_PEAK = (7 * 3600, 10 * 3600), (16 * 3600, 19 * 3600)
STANDING_LIMIT = 20 * 60        # DfT: standing allowed only within 20 minutes of the critical point
CROWDED = 90.0                  # % of capacity at the busiest point from which a train is crowded
LIGHT = 60.0                    # % at or under which a train is lightly loaded (it can give up room)
SWAP_WINDOW = 90 * 60
GAP_LONG = 1.5                  # a gap in front this many times the usual one is long...
GAP_LEAST = 10 * 60             # ...and at least this long
GROWN = 10.0                    # points of capacity a load must grow by between periods
STOP_LOST = 60                  # seconds lost on average at a crowded stop to count as a long stop
HEADWAY = 3 * 60                # the headway a retimed train keeps, where no TPR given has one for the place
TURN_ROUND = 4 * 60             # a unit's least time between arriving and leaving again, where no TPR row applies
FIXES_FOR = 40                  # the most crowded trains fixes are looked for
WORST = 25                      # trains in the report's own tables

RULES_FOLDER = "crowding_rules"
FORMATIONS, PLATFORMS = "unit_formations", "platform_lengths"
RULE_LISTS: Dict[str, Tuple[str, ...]] = {
    FORMATIONS: ("Formation", "Allowed", "Source", "Confirmed"),
    PLATFORMS: ("Station", "Platform", "Usable metres", "Source", "Confirmed"),
}


class CrowdingError(Exception):
    pass


# ------------------------------------------------------------------------------------------------------ rules
def rules_folder(where: Optional[str] = None) -> str:
    from rstools.branding import settings_dir
    return os.path.join(where or settings_dir(), RULES_FOLDER)


def _yes(text: str) -> bool:
    return (text or "").strip().casefold() in csvfile.YES


def formation_key(classes: Iterable[str]) -> str:
    """One way of writing a formation: its unit classes in order of name, '377/4+387/1'."""
    return "+".join(sorted(c for c in classes if c))


@dataclass
class Rules:
    formations: Dict[str, Tuple[bool, bool, str]] = field(default_factory=dict)  # key -> (allowed, confirmed, source)
    platforms: Dict[Tuple[str, str], Tuple[float, bool, str]] = field(default_factory=dict)  # (crs, plat) -> ...

    def formation_ok(self, classes: Sequence[str]) -> Optional[bool]:
        """True when the owner confirmed it may run, False when not allowed, None when not confirmed."""
        got = self.formations.get(formation_key(classes))
        if got is None or not got[1]:
            return None
        return got[0]

    def platform(self, crs: str, plat: str) -> Optional[Tuple[float, bool]]:
        got = self.platforms.get((crs, (plat or "").strip().upper()))
        return (got[0], got[1]) if got else None


def load_rules(where: Optional[str] = None, warn: Log = lambda m: None) -> Rules:
    folder = rules_folder(where)
    out = Rules()
    for name in RULE_LISTS:
        path = os.path.join(folder, name + ".csv")
        if not os.path.exists(path):
            continue
        try:
            rows = csvfile.read(path, what="crowding rules list")[1]
        except OSError as exc:
            warn(f"Warning: {exc}, so its rules were left out.")
            continue
        for r in rows:
            if name == FORMATIONS:
                key = formation_key(p.strip() for p in (r.get("Formation") or "").split("+"))
                if key:
                    out.formations[key] = (_yes(r.get("Allowed", "")), _yes(r.get("Confirmed", "")),
                                           r.get("Source", ""))
            else:
                crs = (r.get("Station") or "").strip().upper()
                try:
                    metres = float(r.get("Usable metres") or "")
                except ValueError:
                    continue
                if crs:
                    out.platforms[(crs, (r.get("Platform") or "").strip().upper())] = (
                        metres, _yes(r.get("Confirmed", "")), r.get("Source", ""))
    return out


def draft_rules(formations: Iterable[Sequence[str]], platforms: Dict[Tuple[str, str], float],
                where: Optional[str] = None) -> Tuple[int, int]:
    """Add to the rules lists what the plan suggests, for the owner to confirm: each formation the plan or GTR's
    counts run (Allowed yes, as it runs today; not confirmed) and each platform length the TPRs give for the
    stations the trains call at. Rows already there are kept as the owner left them. (formations, platforms) added."""
    folder = rules_folder(where)
    added = []
    for name, new in ((FORMATIONS, [{"Formation": formation_key(f), "Allowed": "Yes", "Source": "Runs in the plan",
                                     "Confirmed": ""} for f in formations if formation_key(f)]),
                      (PLATFORMS, [{"Station": crs, "Platform": plat, "Usable metres": f"{m:g}", "Source": "TPR",
                                    "Confirmed": ""} for (crs, plat), m in sorted(platforms.items())])):
        path = os.path.join(folder, name + ".csv")
        rows: List[Dict[str, str]] = []
        cols = list(RULE_LISTS[name])
        if os.path.exists(path):
            try:
                theirs, rows = csvfile.read(path, what="crowding rules list")
                if not theirs and os.path.getsize(path):
                    raise OSError("not a list that can be read")
            except OSError:                             # (5.0.75: not read, so not written over with the drafted
                added.append(0)                         # rows alone)
                continue
            cols = list(theirs) + [c for c in cols if c not in theirs]    # (a column the planner added is kept)
        key_cols = RULE_LISTS[name][:1] if name == FORMATIONS else RULE_LISTS[name][:2]
        seen = {tuple((r.get(c) or "").strip().upper() for c in key_cols) for r in rows}
        more = []
        for r in new:
            k = tuple(r[c].strip().upper() for c in key_cols)
            if k not in seen:
                seen.add(k)
                more.append(r)
        saved = csvfile.write(path, cols, rows + more) if more or not os.path.exists(path) else True
        added.append(len(more) if saved else 0)         # (held open elsewhere: nothing was added)
    return added[0], added[1]


# ------------------------------------------------------------------------------------------------------ on the map
EXPECTED_FILE = "expected_loads.json.gz"
LOAD_BANDS = ((CROWDED, "#C0392B"), (75.0, "#E0902F"), (50.0, "#3F7CB8"), (0.0, "#8FB3D9"))   # (as the lines by
#                                             trains an hour, style.TPH_COLOURS: no red beside green)
NOT_COUNTED = "#9AA5B8"


def save_expected(found: Sequence["Checked"], where: Optional[str] = None) -> int:
    """Each counted train's capacity used (a percentage, no counts), by headcode and departure minute, for the
    network view (Show > Colour the lines by > How full the plan's trains are). The last check's replace the
    ones before. How many were kept."""
    import gzip
    import json
    from rstools.fsutil import atomic_path
    table: Dict[str, float] = {}
    for c in found:
        if c.fig.used is not None:
            k = f"{c.train.headcode}|{(c.train.dep // 60) % 1440}"
            table[k] = max(table.get(k, 0.0), c.fig.used)
    path = os.path.join(rules_folder(where), EXPECTED_FILE)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with atomic_path(path) as tmp:
        with gzip.open(tmp, "wt", encoding="utf-8") as fh:
            json.dump({"version": 1, "used": dict(sorted(table.items()))}, fh)
    return len(table)


def expected_loads(where: Optional[str] = None) -> Dict[str, float]:
    """The last check's capacity used by train ({} when there is none, or it cannot be read)."""
    import gzip
    import zlib
    from rstools import limits
    from rstools.fsutil import loads_json, read_most
    most = limits.get("SETTINGS_CSV_MAX_BYTES")     # a small file in the data folder (a backup can put one there)
    try:
        with gzip.open(os.path.join(rules_folder(where), EXPECTED_FILE), "rb") as fh:
            body = read_most(fh, most)
        if len(body) > most:
            return {}
        got = loads_json(body.decode("utf-8"))
        return {str(k): float(v) for k, v in (got.get("used") or {}).items()}
    except (OSError, ValueError, AttributeError, TypeError, EOFError, zlib.error):     # (audit 5: zlib.error)
        return {}


def load_colour(headcode: str, dep: int, table: Dict[str, float]) -> Optional[str]:
    """A train's colour by how full it is expected to be (LOAD_BANDS), or None when it was not counted (or its share
    is one no check writes, below 0 or not a number: audit 5). Its departure may be a minute off the check's."""
    minute = (dep // 60) % 1440
    for m in (minute, (minute - 1) % 1440, (minute + 1) % 1440):
        used = table.get(f"{headcode[:4].upper()}|{m}")
        if used is not None:
            return next((colour for least, colour in LOAD_BANDS if used >= least), None)
    return None


# ------------------------------------------------------------------------------------------------------ the plan
@dataclass
class Stop:
    loc: str
    crs: str
    arr: Optional[int]
    dep: Optional[int]
    plat: str
    stops: bool                 # a stop for passengers


@dataclass
class Train:
    """A train version in one part of the timetable, with its planned formation where it is busiest."""
    part: str
    key: str                    # the XML's trainKey (with the XML's number: two XMLs can share keys)
    headcode: str
    weekdays: Tuple[int, ...]   # chosen weekdays it runs on in the part
    start: _dt.date             # the dates it runs between, within the part
    end: _dt.date
    stops: List[Stop]
    units: Dict[int, Tuple[str, ...]]   # call index -> diagram keys working it there
    diagram_classes: Dict[str, str]     # diagram key -> unit class
    version: Any = None                 # rstools.livefeed.delays.Version, for its real running

    @property
    def origin(self) -> str:
        return self.stops[0].loc

    @property
    def dest(self) -> str:
        return self.stops[-1].loc

    @property
    def dep(self) -> int:
        s = self.stops[0]
        return s.dep if s.dep is not None else (s.arr or 0)

    @property
    def arr(self) -> int:
        s = self.stops[-1]
        return s.arr if s.arr is not None else (s.dep or 0)

    def classes_at(self, i: int) -> Tuple[str, ...]:
        return tuple(self.diagram_classes.get(k, "?") for k in self.units.get(i, ()))

    def runs_on(self, date: _dt.date) -> bool:
        return self.start <= date <= self.end and date.weekday() in self.weekdays


@dataclass
class Unit:
    """A unit diagram's day: its class and its moves in order, for the fixes (where it stands, what it works)."""
    key: str
    cls: str
    moves: List[Any]            # rstools.berthing.xmlread.Move, by departure
    source: int = 0             # the XML it came from (its moves' trains are that XML's)


@dataclass
class Part:
    label: str
    start: _dt.date
    end: _dt.date
    trains: List[Train]
    units: Dict[int, Dict[str, Unit]]    # weekday -> diagram key -> its day


def _date(text: str, default: _dt.date) -> _dt.date:
    try:
        return _dt.date.fromisoformat(text)
    except (TypeError, ValueError):
        return default


def read_plan(xml_paths: Sequence[str], weekdays: Sequence[int], operators: Sequence[str] = (),
              log: Log = lambda m: None, progress: Progress = lambda f, m: None
              ) -> Tuple[List[Part], Callable[[str], str], List[Any]]:
    """The parts of the timetable, each with its passenger trains and unit diagrams on the chosen weekdays."""
    from rstools import stationbook
    from rstools.berthing import engine, splitcheck
    from rstools.livefeed import delays as DL
    from rstools.splitcause import names_for
    from rstools.statspack.loadings import tiploc_crs
    try:
        got = splitcheck.survey(list(xml_paths), log=log, progress=progress, operators=operators)
    except engine.BerthingError as exc:
        raise CrowdingError(str(exc)) from None
    tips = tiploc_crs()
    parts: List[Part] = []
    spans = [s for s in got.spans if not s.kind] or list(got.spans)
    for span in spans:
        shown = span.shown()
        versions = engine.versions(shown, got.xmls)
        units: Dict[int, Dict[str, Unit]] = defaultdict(dict)
        work: Dict[str, dict] = {}
        for dkey, diagrams in sorted(versions.items()):
            for d in diagrams:
                for wd in weekdays:
                    if wd not in d.days or wd not in shown.weekdays():
                        continue
                    units[wd].setdefault(dkey, Unit(dkey, d.fleet, sorted(d.moves, key=lambda m: m.dep), d.source))
                    for m in d.moves:
                        tkey = f"{d.source}:{m.key}"
                        tv = got.xmls[d.source].trains.get(m.key)
                        if tv is None or not tv.calls or not tv.id or tv.id[0] not in "129":
                            continue
                        w = work.setdefault(tkey, {"tv": tv, "days": set(), "units": {}, "classes": {}})
                        w["days"].add(wd)
                        locs = [c.loc for c in tv.calls]
                        start = locs.index(m.origin) if m.origin in locs else 0
                        end = max((n for n, loc in enumerate(locs) if loc == m.dest), default=len(locs) - 1)
                        on_day = w["units"].setdefault(wd, defaultdict(set))
                        for i in range(start, max(end, start + 1)):
                            on_day[i].add(dkey)
                        w["classes"][dkey] = d.fleet
        trains = []
        for tkey, w in work.items():
            tv = w["tv"]
            stops = [Stop(c.loc, tips.get(c.loc, ""), c.arr, c.dep, c.plat or "", bool(c.stops and c.passenger))
                     for c in tv.calls]
            st = stationbook.Train(tv.id, set(tv.days), tv.plan, list(tv.calls), tv.start, tv.end)
            o, dep, dd, arr = DL._ends(st)
            ver = DL.Version(DL.Service(tv.id[:4].upper(), o, dd, dep, arr), ("all",), st)
            t_start = max(shown.start, _date(tv.start, shown.start))
            t_end = min(shown.end, _date(tv.end, shown.end))
            if t_start > t_end:
                continue
            trains.append(Train(span.label(), tkey, tv.id[:4].upper(), tuple(sorted(w["days"])), t_start, t_end,
                                stops, _usual_units(w["units"], w["classes"]), dict(w["classes"]), ver))
        trains.sort(key=lambda t: (t.dep, t.headcode, t.key))
        parts.append(Part(span.label(), shown.start, shown.end, trains, dict(units)))
    return parts, names_for(got.xmls), got.xmls


def _usual_units(by_day: Dict[int, Dict[int, Set[str]]], classes: Dict[str, str]) -> Dict[int, Tuple[str, ...]]:
    """The units working a train at each call on the weekday whose formation (unit classes at each call) is the
    most usual among the days it runs (different units can work it on different days); of equals, the first day."""
    shapes = {wd: tuple((i, tuple(sorted(classes.get(k, "?") for k in ks))) for i, ks in sorted(units.items()))
              for wd, units in by_day.items()}
    usual = Counter(shapes.values()).most_common(1)[0][0] if shapes else ()
    wd = min(d for d, shape in shapes.items() if shape == usual) if shapes else None
    return {i: tuple(sorted(k)) for i, k in by_day[wd].items()} if wd is not None else {}


# ------------------------------------------------------------------------------------------------------ loads
@dataclass
class Counted:
    """One date's counts of a train: the load leaving each counted stop (call index -> load), and the formation
    and capacity GTR counted at the busiest one."""
    date: _dt.date
    loads: Dict[int, int]
    formation: str
    capacity: int
    file: int                   # which loading file (0 = the first given)


def _near(a: int, b: int) -> bool:
    d = abs(a % DAY - b % DAY)
    return min(d, DAY - d) <= 120


def counts_of(train: Train, books: Sequence[Any], by_date: bool = True) -> List[Counted]:
    """The train's counts in each loading file, on the dates it runs in its part (`by_date`), else on any date
    (counts from another timetable, matched by headcode, day and time as the capacity report matches them: a
    count's time is near the train's arrival or its departure there)."""
    found: Dict[Tuple[int, _dt.date], Counted] = {}
    for n, book in enumerate(books):
        for i, s in enumerate(train.stops[:-1]):
            if not s.stops or not s.crs or s.dep is None:
                continue
            for wd in train.weekdays:
                run_day = (wd + train.dep // DAY) % 7
                for secs, c in book.at(train.headcode, run_day, s.crs):
                    if not (_near(secs, s.dep) or (s.arr is not None and _near(secs, s.arr))):
                        continue
                    if by_date and not train.start <= c.date <= train.end:
                        continue
                    got = found.setdefault((n, c.date), Counted(c.date, {}, c.formation, c.capacity, n))
                    if c.load > max(got.loads.values(), default=-1):
                        got.formation, got.capacity = c.formation, c.capacity
                    got.loads[i] = max(got.loads.get(i, 0), c.load)
    return sorted(found.values(), key=lambda c: (c.date, c.file))


# ------------------------------------------------------------------------------------------------------ measures
@dataclass
class Capacity:
    seats: int = 0              # first and standard
    first: int = 0
    standing: int = 0
    cars: int = 0
    metres: float = 0.0
    known: bool = True

    @property
    def total(self) -> int:
        return self.seats + self.standing


def capacity_of(classes: Sequence[str], fleet) -> Capacity:
    cap = Capacity()
    for cls in classes:
        info = fleet.get(cls)
        if info is None or info.standard is None:
            cap.known = False
            continue
        cap.first += info.first or 0
        cap.seats += (info.first or 0) + (info.standard or 0)
        cap.standing += info.standing or 0
        cap.cars += info.cars or 0
        cap.metres += info.length or 0.0
    return cap


@dataclass
class Figures:
    """What one train's counts and running say. Crowding is at its busiest point; lateness at its destination."""
    days_counted: int = 0
    average_load: Optional[float] = None
    busiest_stop: int = -1      # call index where it is busiest most often
    used: Optional[float] = None            # % of the planned capacity (seats and standing)
    days_full: int = 0
    standing_minutes: Optional[float] = None
    pixc: Optional[float] = None            # DfT: standard-class passengers in excess of capacity
    pixc_city: str = ""
    pixc_peak: str = ""
    critical_load: Optional[float] = None
    short_days: int = 0
    days_planned: int = 0
    days_recorded: int = 0
    no_arrival: int = 0
    average_late: Optional[float] = None    # minutes at destination (early counted as 0)
    minutes_lost: Optional[float] = None    # lateness gained along the way, on average
    reasons: Tuple[Tuple[str, int], ...] = ()
    lost_at: Dict[int, float] = field(default_factory=dict)   # call index -> average seconds lost after it


@dataclass
class Checked:
    train: Train
    cap: Capacity
    classes: Tuple[str, ...]
    fig: Figures
    counts: List[Counted]
    score: Optional[float] = None
    ranks: Dict[str, Optional[float]] = field(default_factory=dict)
    evidence: List[str] = field(default_factory=list)


def _busiest(c: Counted) -> Tuple[int, int]:
    i = max(c.loads, key=lambda k: (c.loads[k], -k))
    return i, c.loads[i]


def _units_in(formation: str) -> int:
    return len([p for p in formation.split("+") if p.strip()])


def crowd_figures(t: Train, counts: Sequence[Counted], fleet) -> Tuple[Figures, Capacity, Tuple[str, ...]]:
    fig = Figures()
    where = Counter(_busiest(c)[0] for c in counts) if counts else Counter()
    fig.busiest_stop = where.most_common(1)[0][0] if where else max(
        (i for i in t.units if i < len(t.stops) - 1), key=lambda i: len(t.units[i]), default=0)
    classes = t.classes_at(fig.busiest_stop) or t.classes_at(min(t.units, default=0))
    cap = capacity_of(classes, fleet)
    if not counts:
        return fig, cap, classes
    loads = [_busiest(c)[1] for c in counts]
    fig.days_counted = len(counts)
    fig.average_load = statistics.fmean(loads)
    if cap.total:
        fig.used = round(100 * fig.average_load / cap.total, 1)
    fig.days_full = sum(1 for c, ld in zip(counts, loads) if ld >= (c.capacity or cap.total) > 0)
    fig.short_days = sum(1 for c in counts if 0 < _units_in(c.formation) < len(classes))
    if cap.seats:
        minutes = []
        for c in counts:
            done = 0.0
            idx = sorted(c.loads)
            for a, b in zip(idx, idx[1:] + [len(t.stops) - 1]):
                ta, tb = t.stops[a].dep, t.stops[b].arr if t.stops[b].arr is not None else t.stops[b].dep
                if ta is not None and tb is not None and c.loads[a] > cap.seats:
                    done += max(tb - ta, 0) / 60
            minutes.append(done)
        fig.standing_minutes = round(statistics.fmean(minutes), 1)
    _pixc(t, counts, cap, fig)
    return fig, cap, classes


def _pixc(t: Train, counts: Sequence[Counted], cap: Capacity, fig: Figures) -> None:
    """The DfT measure where it applies (see the module's notes)."""
    stops = t.stops
    city = [i for i, s in enumerate(stops) if s.crs in CITY_CENTRE and s.stops]
    if not cap.known:
        return
    arriving = [i for i in city if i > 0]            # a train is timed arriving at a city, or leaving one
    leaving = [i for i in city if i < len(stops) - 1]
    first = arriving[0] if arriving else 0
    arr = stops[first].arr if arriving else None
    if arr is not None and AM_PEAK[0] <= arr % DAY < AM_PEAK[1]:
        before = max((i for i in range(first) if stops[i].stops and stops[i].dep is not None), default=None)
        if before is None:
            return
        point, peak, gap = before, "Morning", arr - (stops[before].dep or arr)
    else:
        if not leaving:
            return
        last = leaving[-1]
        dep = stops[last].dep
        if dep is None or not PM_PEAK[0] <= dep % DAY < PM_PEAK[1]:
            return
        after = next((i for i in range(last + 1, len(stops)) if stops[i].stops), None)
        if after is None:
            return
        nxt = stops[after].arr if stops[after].arr is not None else stops[after].dep
        point, peak, gap = last, "Evening", (nxt or dep) - dep
    loads = [c.loads[point] for c in counts if point in c.loads]
    if not loads:
        return
    load = statistics.fmean(loads)
    standard = max(load - cap.first, 0.0)          # first class taken as full, the rest counted as standard
    room = (cap.seats - cap.first) + (cap.standing if gap <= STANDING_LIMIT else 0)
    fig.critical_load = round(standard, 1)
    fig.pixc = round(max(standard - room, 0.0), 1)
    fig.pixc_city = stops[first if peak == "Morning" else leaving[-1]].crs
    fig.pixc_peak = peak


def run_figures(fig: Figures, t: Train, days: Sequence[Any], planned: int) -> None:
    """Lateness and runs with no arrival recorded (rstools.livefeed.delays.Day, HSP's preferred where both hold
    one), and where along the way time was lost."""
    fig.days_planned = planned
    fig.days_recorded = len(days)
    fig.no_arrival = sum(1 for d in days if d.arrived is None)
    arrived = [max(d.arrived, 0) / 60 for d in days if d.arrived is not None]
    fig.average_late = round(statistics.fmean(arrived), 1) if arrived else None
    lost, at = [], defaultdict(list)
    index = {s.loc: i for i, s in reversed(list(enumerate(t.stops)))}
    crs_index = {s.crs: i for i, s in reversed(list(enumerate(t.stops))) if s.crs}
    for d in days:
        pts = [p for p in d.points if p.late is not None]
        lost.append(sum(max(b.late - a.late, 0) for a, b in zip(pts, pts[1:])) / 60)
        for a, b in zip(pts, pts[1:]):
            i = index.get(a.loc, crs_index.get(a.loc))
            if i is not None:
                at[i].append(b.late - a.late)
    fig.minutes_lost = round(statistics.fmean(lost), 1) if lost else None
    fig.lost_at = {i: statistics.fmean(v) for i, v in at.items() if len(v) >= 2}
    fig.reasons = tuple(Counter(r for d in days for r in d.reasons).most_common(3))


# ------------------------------------------------------------------------------------------------------ ranking
def _rank(values: Dict[int, Optional[float]]) -> Dict[int, Optional[float]]:
    """Each value's place among the others, 0 (best) to 1 (worst); None stays None."""
    have = sorted((v, k) for k, v in values.items() if v is not None)
    if len(have) < 2:
        return {k: (0.0 if v is not None else None) for k, v in values.items()}
    out: Dict[int, Optional[float]] = {k: None for k in values}
    n = len(have) - 1
    i = 0
    while i < len(have):
        j = i
        while j + 1 < len(have) and have[j + 1][0] == have[i][0]:
            j += 1
        for k in range(i, j + 1):
            out[have[k][1]] = round((i + j) / 2 / n, 4)
        i = j + 1
    return out


MEASURE_NAMES = {"crowding": "Crowding", "delay": "Delays", "cancelled": "No arrival recorded"}


def rank(found: List[Checked]) -> None:
    """Rank on each measure (crowding: capacity used, then days full and standing time; delays: lateness at
    destination and time lost along the way; runs with no arrival recorded) and together (their average)."""
    idx = dict(enumerate(found))
    crowd = {n: (c.fig.used + c.fig.days_full / max(c.fig.days_counted, 1) * 10
                 + (c.fig.standing_minutes or 0) / 10) if c.fig.used is not None else None for n, c in idx.items()}
    delay = {n: ((c.fig.average_late or 0) + (c.fig.minutes_lost or 0) / 2) if c.fig.days_recorded else None
             for n, c in idx.items()}
    gone = {n: (100 * c.fig.no_arrival / c.fig.days_recorded) if c.fig.days_recorded else None
            for n, c in idx.items()}
    ranks = {"crowding": _rank(crowd), "delay": _rank(delay), "cancelled": _rank(gone)}
    for n, c in idx.items():
        c.ranks = {k: r[n] for k, r in ranks.items()}
        have = [v for v in c.ranks.values() if v is not None]
        c.score = round(100 * statistics.fmean(have), 1) if have else None
    found.sort(key=lambda c: (-(c.score if c.score is not None else -1), c.train.dep, c.train.headcode))


# ------------------------------------------------------------------------------------------------------ evidence
def _at(t: Train, loc: str) -> Optional[int]:
    """The train's time at a place (departure, else arrival)."""
    for s in t.stops:
        if s.loc == loc:
            return s.dep if s.dep is not None else s.arr
    return None


def _calls_at(t: Train, loc: str) -> Optional[int]:
    return next((i for i, s in enumerate(t.stops) if s.loc == loc), None)


def neighbours(c: Checked, others: Sequence[Checked], i: int) -> Tuple[Optional[Checked], Optional[Checked]]:
    """The trains just before and after it at call `i` going on the same way (the same next stop or place), on a
    day they share."""
    t = c.train
    loc, here = t.stops[i].loc, _at(t, t.stops[i].loc)
    after = t.stops[i + 1].loc if i + 1 < len(t.stops) else ""
    if here is None:
        return None, None
    before_b: Optional[Tuple[int, Checked]] = None
    after_b: Optional[Tuple[int, Checked]] = None
    for o in others:
        if o is c or o.train.part != t.part or not set(o.train.weekdays) & set(t.weekdays):
            continue
        j = _calls_at(o.train, loc)
        if j is None or j + 1 >= len(o.train.stops) or o.train.stops[j + 1].loc != after:
            continue
        there = _at(o.train, loc)
        if there is None:
            continue
        gap = (here - there) % DAY
        if 0 < gap <= 4 * 3600 and (before_b is None or gap < before_b[0]):
            before_b = (gap, o)
        back = (there - here) % DAY
        if 0 < back <= 4 * 3600 and (after_b is None or back < after_b[0]):
            after_b = (back, o)
    return (before_b[1] if before_b else None), (after_b[1] if after_b else None)


def _usual_gap(c: Checked, others: Sequence[Checked], i: int) -> Optional[float]:
    """The median gap between trains going the same way past call `i`'s place within an hour of the train."""
    t = c.train
    loc = t.stops[i].loc
    after = t.stops[i + 1].loc if i + 1 < len(t.stops) else ""
    here = _at(t, loc)
    if here is None:
        return None
    times = []
    for o in others:
        if o.train.part != t.part or not set(o.train.weekdays) & set(t.weekdays):
            continue
        j = _calls_at(o.train, loc)
        if j is None or j + 1 >= len(o.train.stops) or o.train.stops[j + 1].loc != after:
            continue
        there = _at(o.train, loc)
        if there is not None and abs((there - here + DAY // 2) % DAY - DAY // 2) <= 3600:
            times.append(there % DAY)
    times.sort()
    gaps = [b - a for a, b in zip(times, times[1:]) if b > a]
    return statistics.median(gaps) if gaps else None


def evidence(c: Checked, everyone: Sequence[Checked], name: Callable[[str], str]) -> List[str]:
    """The suspected reasons the evidence supports, each with its figures."""
    t, fig = c.train, c.fig
    out: List[str] = []
    i = fig.busiest_stop
    where = name(t.stops[i].loc) if 0 <= i < len(t.stops) else ""
    if fig.short_days:
        out.append(f"Ran with fewer units than planned on {fig.short_days} of "
                   f"{plural(fig.days_counted, 'day')} counted (GTR's counts).")
    if not where:
        return out
    before, after = neighbours(c, everyone, i)
    if before is not None and before.fig.days_recorded:
        b = before.fig
        bits = []
        if b.no_arrival:
            bits.append(f"had no arrival recorded on {b.no_arrival} of {plural(b.days_recorded, 'day')}")
        if b.average_late is not None and b.average_late >= 5:
            bits.append(f"was {b.average_late:.0f} minutes late on average at its destination")
        if bits:
            out.append(f"The train before it at {where} ({before.train.headcode}, "
                       f"{clock(_at(before.train, t.stops[i].loc))}) {' and '.join(bits)}.")
    if before is not None:
        here, there = _at(t, t.stops[i].loc), _at(before.train, t.stops[i].loc)
        usual = _usual_gap(c, everyone, i)
        if here is not None and there is not None and usual:
            gap = (here - there) % DAY
            if gap >= max(GAP_LONG * usual, GAP_LEAST):
                out.append(f"A long gap in front at {where}: {gap // 60} minutes after the train before, where "
                           f"trains going the same way are usually {usual / 60:.0f} minutes apart at that time.")
    skipped = []
    for k, s in enumerate(t.stops[:-1]):
        if not s.stops or k == 0:
            continue
        rise = [cn.loads[k] - cn.loads[p] for cn in c.counts if k in cn.loads
                for p in [max((q for q in cn.loads if q < k), default=None)] if p is not None]
        if not rise or not c.cap.total or statistics.fmean(rise) < 0.15 * c.cap.total:
            continue
        skip_by = [o for o in (before, after) if o is not None and (j := _calls_at(o.train, s.loc)) is not None
                   and not o.train.stops[j].stops]
        if skip_by:
            skipped.append(f"{name(s.loc)} (about {statistics.fmean(rise):.0f} more people on board after it; "
                           f"{', '.join(o.train.headcode for o in skip_by)} pass without stopping)")
    if skipped:
        out.append("It serves busy stations neighbouring trains skip: " + "; ".join(skipped) + ".")
    by_file: Dict[int, List[int]] = defaultdict(list)
    for cn in c.counts:
        by_file[cn.file].append(_busiest(cn)[1])
    if len(by_file) >= 2 and c.cap.total:
        files = sorted(by_file)
        last, prev = statistics.fmean(by_file[files[-1]]), statistics.fmean(by_file[files[-2]])
        grown = 100 * (last - prev) / c.cap.total
        if grown >= GROWN:
            out.append(f"Loads have grown since the period before: {prev:.0f} to {last:.0f} people on average at "
                       f"its busiest point ({grown:.0f} points of its capacity).")
    long_stops = []
    for k, lost in sorted(fig.lost_at.items()):
        if k >= len(t.stops) or not t.stops[k].stops or lost < STOP_LOST:
            continue
        loads = [cn.loads[k] for cn in c.counts if k in cn.loads]
        if loads and c.cap.total and 100 * statistics.fmean(loads) / c.cap.total >= CROWDED:
            long_stops.append(f"{name(t.stops[k].loc)} ({lost / 60:.1f} minutes lost on average from arriving "
                              "there to the next place recorded)")
    if long_stops:
        out.append("Long stops at crowded stations: " + "; ".join(long_stops) + ".")
    return out


# ------------------------------------------------------------------------------------------------------ fixes
LENGTHEN, SWAP, STOPS, RETIME = "Lengthen", "Swap units", "Change stopping pattern", "Retime"
NOT_CHECKED = {
    LENGTHEN: "maintenance exams, fuel and mileage, depot and berthing room for the unit afterwards, crew traction "
              "knowledge, Section 4 possessions",
    SWAP: "maintenance exams, route clearance for each class, crew traction knowledge, Section 4 possessions",
    STOPS: "TPR headways, junction margins and stopping allowances, the running time an extra stop costs, Section "
           "4 possessions",
    RETIME: "TPR headways and junction margins (a 3-minute gap from every other train is assumed), connections, "
            "Section 4 possessions",
}


@dataclass
class Fix:
    kind: str
    train: Checked
    what: str
    relieved: float             # people no longer standing (estimated) at the busiest point, on average
    checked: List[str]
    problems: List[str]         # rules not confirmed or broken: a fix with any is not proposed, only listed
    trains: Tuple[str, ...]     # headcodes it touches
    crew: List[str] = field(default_factory=list)
    rules: List[str] = field(default_factory=list)

    @property
    def proposed(self) -> bool:
        return not self.problems

    @property
    def not_checked(self) -> str:
        return NOT_CHECKED[self.kind]


# ---------------------------------------------------------------------------------------- headways and turn-rounds
_OTHER_TRAINS = re.compile(
    r"\b(?:LNER|Hull Trains|Grand Central|Lumo|GWR|EMR|East Midlands|CrossCountry|Cross Country|Southeastern|"
    r"Eurostar|Chiltern|c2c|Avanti|TransPennine|Northern|Greater Anglia|Elizabeth line|Freight|DMU|HST|ECS|"
    r"shunt)\b", re.I)
_OUR_TRAINS = re.compile(r"\b(?:GTR|Thameslink|Southern|Great Northern|Gatwick Express|9J)", re.I)


def _row_classes(words: str) -> Set[str]:
    """The unit classes a turn-round row names ('Class 378 or 710', '222/810', 'Class 80X' -> '80')."""
    got = set(re.findall(r"(?<![\d.:])([1-9]\d{2})(?![\d:])", re.sub(r"\b\d{3,4}\s*[-–]\s*\d{3,4}\b", "", words)))
    return got | set(re.findall(r"\b([1-9]\d)X\b", words))


def _row_fits_cars(words: str, cars: int) -> bool:
    if not cars:
        return True
    low = words.casefold()
    m = re.search(r"up to (\d{1,2}) cars?", low)
    if m and cars > int(m.group(1)):
        return False
    m = re.search(r"(\d{1,2}) to (\d{1,2}) cars?", low)
    if m and not int(m.group(1)) <= cars <= int(m.group(2)):
        return False
    m = re.search(r"\((\d{1,2})[- ]cars?\)", low)
    return not (m and cars != int(m.group(1)))


def turn_row_for(rows: Sequence[Tuple[str, float]], classes: Sequence[str], cars: int
                 ) -> Tuple[Optional[float], str]:
    """A train's minimum turn-round at a station from its TPR rows: the longest of those that may apply to it
    (turn_rows_for). (minutes, '') or (None, why none applies)."""
    fit = turn_rows_for(rows, classes, cars)
    if fit:
        return max(m for _w, m in fit), ""
    return None, "other trains only" if rows else "none given"


def turn_rows_for(rows: Sequence[Tuple[str, float]], classes: Sequence[str], cars: int) -> List[Tuple[str, float]]:
    """A station's TPR turn-round rows that may apply to a train: the rows for one of its classes, else those
    naming no class; leaving out other operators', ECS, shunting and DMU rows and rows for other lengths."""
    ours = {c.split("/")[0][:3] for c in classes} | {c.split("/")[0][:2] for c in classes}
    fit: List[Tuple[str, float, bool]] = []
    for words, minutes in rows:
        named = _row_classes(words)
        if _OTHER_TRAINS.search(words) and not _OUR_TRAINS.search(words):
            continue
        if named and not named & ours:
            continue
        if not _row_fits_cars(words, cars):
            continue
        fit.append((words, minutes, bool(named)))
    own = [(w, m) for w, m, named in fit if named]
    return own or [(w, m) for w, m, _named in fit]


# The Southern Metro service groups (26 Dec 2026, the owner: London Bridge's suburban turnaround is for them only). An
# Attune XML gives a train no service code, so its headcode tells: these starts are the London Bridge and Victoria
# metro trains' in the National Rail timetable's service codes 24782000 to 24787000 (Epsom, Dorking and Horsham trains,
# 24780000, are not among them).
METRO_STARTS = ("1K", "1P", "2B", "2F", "2G", "2H", "2J", "2K", "2N", "2P", "2S", "2T", "2W")
SUBURBAN_AT = "london bridge"           # the station whose suburban row they turn round by


METRO_NOTE = ("Southern Metro trains were told by their headcodes, as the XML gives no service group: those starting "
              f"{', '.join(METRO_STARTS[:-1])} and {METRO_STARTS[-1]}.")


def is_metro(headcode: str) -> bool:
    """Whether a train at SUBURBAN_AT is in a Southern Metro service group, by its headcode's start."""
    return (headcode or "").strip().upper()[:2] in METRO_STARTS


def rows_for_service(station: str, fit: Sequence[Tuple[str, float]], trains: Sequence[str]
                     ) -> Tuple[List[Tuple[str, float]], bool]:
    """London Bridge's turnaround rows for a unit between two trains (`trains`: the headcode it comes in as and the
    one it leaves as): the suburban ones when both are Southern Metro, else the others (a train not known among
    them), and whether they are the suburban ones. Every row at any other station, or where the TPR has only one
    kind."""
    from rstools.trackmap.pdfmap import place_variants
    rows = list(fit)
    suburban = [r for r in rows if "suburban" in r[0].casefold()]
    if not suburban or len(suburban) == len(rows) or SUBURBAN_AT not in place_variants(station, at=False):
        return rows, False
    if len(trains) == 2 and all(is_metro(t) for t in trains):
        return suburban, True
    return [r for r in rows if r not in suburban], False


@dataclass
class Margins:
    """The headways and minimum turn-rounds the fixes keep: the TPRs' at each place where they give one, else
    HEADWAY and TURN_ROUND; which places used which is kept for the report's notes."""
    headways: Dict[str, float] = field(default_factory=dict)        # TIPLOC -> minutes (the longest of its sections)
    stations: Dict[str, Any] = field(default_factory=dict)          # the TPRs' stations (trackmap.lengths)
    name: Callable[[str], str] = str
    tprs: Tuple[str, ...] = ()                                      # the TPRs given ('' when kept in Settings)
    headway_from_tpr: bool = False                                  # section 5.2 was read
    used_headway: Set[str] = field(default_factory=set)
    assumed_headway: Set[str] = field(default_factory=set)
    used_turn: Dict[str, float] = field(default_factory=dict)
    used_metro: Dict[str, float] = field(default_factory=dict)      # ... between two Southern Metro trains
    assumed_turn: Dict[str, str] = field(default_factory=dict)      # TIPLOC -> why
    _rows: Dict[str, Any] = field(default_factory=dict)

    def headway(self, loc: str) -> int:
        """Seconds a retimed train keeps from every other train at a place."""
        got = self.headways.get(loc)
        if got is None:
            self.assumed_headway.add(loc)
            return HEADWAY
        self.used_headway.add(loc)
        return int(round(got * 60))

    def turnround(self, loc: str, classes: Sequence[str], cars: int, trains: Sequence[str] = ()) -> int:
        """Seconds a unit needs at a place between arriving and leaving again (`trains`: the headcodes it comes in
        and leaves as, where known: rows_for_service)."""
        if loc not in self._rows:
            from rstools.trackmap import lengths as TL
            st = TL.station_with("turns", self.name(loc), self.stations) if self.stations else None
            self._rows[loc] = list(st.turns) if st is not None else []
        rows, metro = rows_for_service(self.name(loc), turn_rows_for(self._rows[loc], classes, cars), trains)
        if not rows:
            self.assumed_turn.setdefault(loc, turn_row_for(self._rows[loc], classes, cars)[1])
            return TURN_ROUND
        used, minutes = self.used_metro if metro else self.used_turn, max(m for _w, m in rows)
        used[loc] = max(used.get(loc, 0.0), minutes)
        return int(round(minutes * 60))

    def turn_from_tpr(self, loc: str) -> bool:
        """Whether the turnaround given for a place was a TPR's."""
        return loc in self.used_turn or loc in self.used_metro

    def notes(self) -> List[str]:
        """What the report says about the headways and turn-rounds the fixes kept."""
        def places(tips, most: int = 10) -> str:
            names = sorted({self.name(t) for t in tips})
            return ", ".join(names[:most]) + (f" and {len(names) - most} more" if len(names) > most else "")
        out: List[str] = []
        if not (self.used_headway or self.assumed_headway or self.used_turn or self.used_metro or self.assumed_turn):
            return out
        if not self.tprs and not self.stations:
            return ["No Timetable Planning Rules were given, so the fixes kept a headway of "
                    f"{HEADWAY // 60} minutes and a minimum turnaround of {TURN_ROUND // 60} minutes everywhere "
                    "(assumed, not the TPRs' figures)."]
        if self.used_headway:
            out.append(f"Headways: the TPRs' at {plural(len(self.used_headway), 'place')} (the longest of the "
                       "sections each place ends).")
        if self.assumed_headway:
            why = ("the TPRs given have no headway for a section it ends" if self.headway_from_tpr else
                   "no TPRs were given for headways")
            out.append(f"Headways: {HEADWAY // 60} minutes (assumed) at {plural(len(self.assumed_headway), 'place')}"
                       f", as {why}: {places(self.assumed_headway)}.")
        if self.used_turn or self.used_metro:
            def figures(t: str) -> str:
                metro = f"{self.used_metro[t]:g} minutes between two Southern Metro trains" \
                    if t in self.used_metro else ""
                other = f"{self.used_turn[t]:g} minutes" if t in self.used_turn else ""
                return ", ".join(x for x in (other, metro) if x)
            out.append("Minimum turnarounds: the TPRs' at " + ", ".join(
                f"{self.name(t)} ({figures(t)})"
                for t in sorted({**self.used_turn, **self.used_metro}, key=self.name)) + ".")
        if self.used_metro:
            out.append(METRO_NOTE)
        for why, words in (("none given", "the TPRs give no turnaround for the station"),
                           ("other trains only", "the TPRs' turnarounds there are for other operators' trains, "
                                                 "classes or lengths")):
            tips = [t for t, w in self.assumed_turn.items() if w == why and not self.turn_from_tpr(t)]
            if tips:
                out.append(f"Minimum turnarounds: {TURN_ROUND // 60} minutes (assumed) at {places(tips)}, as "
                           f"{words}.")
        return out


def tpr_stations(tprs: Sequence[str], log: Log = lambda m: None) -> Dict[str, Any]:
    """The stations of the TPR PDFs given (rstools.trackmap.lengths.StationLengths by norm_place): their platform
    lengths, turn-rounds and platform re-occupation margins, a station in two routes' TPRs with both's."""
    from rstools import cores
    from rstools.isolate import helper, run
    from rstools.trackmap import lengths as TL
    stations: Dict[str, Any] = {}
    ahead: list = []
    if len(tprs) > 1:                             # (side by side; one at a time when any fails, to name it)
        try:
            with helper("The Timetable Planning Rules", cores.helpers(len(tprs), 300)) as call:
                ahead = call.all(TL.read_tpr_lengths, [(p,) for p in tprs])
        except Exception:
            ahead = []
    for i, path in enumerate(tprs):
        try:
            rows = ahead[i] if ahead else run(TL.read_tpr_lengths, path, name=os.path.basename(path))
        except Exception as exc:                  # PDFium's own errors: reported, the rest goes on
            log(f"Warning: the turnarounds and platform lengths in {os.path.basename(path)} could not be read "
                f"({because(exc)}).")
            continue
        for r in rows:
            st = TL.StationLengths(r["name"], dict(r["platforms"]), dict(r["berths"]),
                                   [(str(w), float(m)) for w, m in r.get("turns") or []],
                                   [(str(w), float(m)) for w, m in r.get("reoccupy") or []],
                                   dict(r.get("turn_notes") or {}), dict(r.get("reoccupy_notes") or {}))
            old = stations.get(TL.norm_place(r["name"]))
            if old is not None:
                st.platforms = {**old.platforms, **st.platforms}
                st.turns, st.reoccupy = old.turns + st.turns, old.reoccupy + st.reoccupy
                st.turn_notes = {**old.turn_notes, **st.turn_notes}
                st.reoccupy_notes = {**old.reoccupy_notes, **st.reoccupy_notes}
            stations[TL.norm_place(r["name"])] = st
    return stations


def tpr_margins(tprs: Sequence[str], tips: Iterable[str], name: Callable[[str], str],
                log: Log = lambda m: None) -> Margins:
    """The TPRs' headways (section 5.2.1, placed on the timetable's TIPLOCs) and stations (turn-rounds and
    platform lengths) from the PDFs given; with none given, the stations of the TPRs added on the track map
    (Maps > Add PDFs...)."""
    from rstools.trackmap import lengths as TL
    if not tprs:
        return Margins(stations=TL.stored(), name=name)
    from rstools.statspack.seats import Stations
    from rstools.timetable.tpr import TPRError, read_tpr
    from rstools.timetable.tprcheck import headways
    stations = tpr_stations(tprs, log)
    found: Dict[str, float] = {}
    try:
        rules, _unread = headways(read_tpr(list(tprs), log))
    except TPRError as exc:
        log(f"Warning: the headways could not be read from the TPRs ({because(exc)}).")
        rules = []
    places = Stations({t: name(t) for t in tips})
    for h in rules:
        figures = [x for pair in (h.down, h.up) if pair for x in pair if x]
        if not figures:
            continue
        for t in places.find(h.a) | places.find(h.b):
            found[t] = max(found.get(t, 0.0), max(figures))
    log(f"TPRs: headways for {plural(len(found), 'place')}, turnarounds for "
        f"{plural(sum(1 for s in stations.values() if s.turns), 'station')}.")
    return Margins(found, stations, name, tuple(tprs), bool(rules))


@dataclass
class Plan:
    """What the fixes check against: the rules, the fleet, TPR lengths, compendium lists and the crew turns."""
    rules: Rules
    fleet: Any
    lengths: Callable[[str, str, str], Optional[Tuple[float, str, bool]]]
    attach: Dict[str, float]            # unit class -> attach allowance in minutes (compendium)
    turns: Dict[str, List[str]]         # headcode -> crew turns working it
    name: Callable[[str], str]
    margins: Margins = field(default_factory=Margins)


def platform_check(plan: Plan, t: Train, metres: float, calls: Optional[Iterable[int]] = None
                   ) -> Tuple[List[str], List[str], List[str]]:
    """(too short, not known, not confirmed) among the train's passenger stops for a train `metres` long."""
    short, unknown, unconfirmed = [], [], []
    for i in (calls if calls is not None else range(len(t.stops))):
        s = t.stops[i]
        if not s.stops:
            continue
        got = plan.lengths(s.crs, s.loc, s.plat)
        label = f"{plan.name(s.loc)}" + (f" platform {s.plat}" if s.plat else "")
        if got is None:
            unknown.append(label)
            continue
        usable, _src, confirmed = got
        if not confirmed:
            unconfirmed.append(label)
        if metres > usable + 0.5:
            short.append(f"{label} ({usable:g} m)")
    return short, unknown, unconfirmed


def _formation_problem(plan: Plan, classes: Sequence[str]) -> Optional[str]:
    ok = plan.rules.formation_ok(classes)
    if ok is None:
        return f"the formation {formation_key(classes)} is not confirmed in the unit formations list"
    if not ok:
        return f"the formation {formation_key(classes)} is not allowed (unit formations list)"
    return None


def _standing(load: float, seats: int) -> float:
    return max(load - seats, 0.0)


def _platform_lines(plan: Plan, t: Train, metres: float, calls=None) -> Tuple[List[str], List[str]]:
    short, unknown, unconfirmed = platform_check(plan, t, metres, calls)
    checked, problems = [], []
    if short:
        problems.append("too long for " + "; ".join(short))
    if unconfirmed:
        problems.append("platform lengths not confirmed at " + "; ".join(unconfirmed[:6])
                        + (f" and {len(unconfirmed) - 6} more" if len(unconfirmed) > 6 else ""))
    if unknown:
        problems.append("no platform length for " + "; ".join(unknown[:6])
                        + (f" and {len(unknown) - 6} more" if len(unknown) > 6 else ""))
    if not short and not unknown and not unconfirmed:
        checked.append(f"every platform it stops at takes {metres:.0f} m")
    return checked, problems


def _crew(plan: Plan, heads: Iterable[str]) -> List[str]:
    return sorted({turn for h in heads for turn in plan.turns.get(h, [])})


def _diagram_of(part: Part, t: Train, wd: int) -> List[Unit]:
    src, key = t.key.split(":", 1)                  # (5.0.75: its own XML's diagrams only, as _until_back)
    return [u for u in part.units.get(wd, {}).values()
            if str(u.source) == src and any(m.key == key for m in u.moves)]


def _until_back(part: Part, own: Sequence[Unit], t: Train, back: int, fleet) -> List[Tuple[Train, float]]:
    """The other passenger trains a train's units work before they are `back` at its origin, with each one's
    planned length in metres."""
    trains = {o.key: o for o in part.trains}
    out: Dict[str, Tuple[Train, float]] = {}
    for u in own:
        for m in u.moves:
            o = trains.get(f"{u.source}:{m.key}")
            if o is not None and o.key != t.key and t.dep < m.dep and m.arr <= back:
                units = tuple(m.coupled) or (u.key,)
                metres = capacity_of([o.diagram_classes.get(k, u.cls) for k in units], fleet).metres
                out[o.key] = (o, max(metres, out[o.key][1] if o.key in out else 0.0))
    return list(out.values())


def lengthen(c: Checked, part: Part, plan: Plan) -> Optional[Fix]:
    """A unit standing at the train's origin when it leaves, back there before the unit's next work, of a class
    the confirmed formations allow with the train's own."""
    t, fig = c.train, c.fig
    if fig.average_load is None or not c.cap.seats:
        return None
    wd = t.weekdays[0]
    own = _diagram_of(part, t, wd)
    if not own:
        return None
    back = None                     # when the train's own units are next at its origin
    for u in own:
        later = [m for m in u.moves if m.dep > t.dep and m.dest == t.origin]
        if later:
            back = min(m.arr for m in later) if back is None else min(back, min(m.arr for m in later))
    best: Optional[Fix] = None
    for u in part.units.get(wd, {}).values():
        if u in own or u.cls in ("", "MAINT"):
            continue
        for a, b in zip(u.moves, u.moves[1:]):
            if a.dest != t.origin or b.origin != t.origin or not a.arr <= t.dep < b.dep:
                continue
            allowance = plan.attach.get(u.cls)
            need = (allowance or 0) * 60
            if t.dep - a.arr < need:
                continue
            if back is None or b.dep < back + need:
                continue                     # it would not be back for its next work
            classes = tuple(c.classes) + (u.cls,)
            added = capacity_of((u.cls,), plan.fleet)
            relieved = _standing(fig.average_load, c.cap.seats) - _standing(fig.average_load,
                                                                             c.cap.seats + added.seats)
            if relieved <= 0:
                continue
            problems = []
            bad = _formation_problem(plan, classes)
            if bad:
                problems.append(bad)
            checked, plat = _platform_lines(plan, t, c.cap.metres + added.metres)
            problems += plat
            for o, metres in _until_back(part, own, t, back, plan.fleet):       # (the unit stays on till then)
                more = _platform_lines(plan, o, metres + added.metres)
                checked += [f"{o.headcode}: {text}" for text in more[0]]
                problems += [f"{o.headcode}: {text}" for text in more[1]]
            checked.insert(0, f"unit {u.key} ({u.cls}) stands at {plan.name(t.origin)} from {clock(a.arr)} to "
                              f"{clock(b.dep)} and is back before its next work at {clock(b.dep)} (the train's "
                              f"units are back at {clock(back)})")
            rules = []
            if allowance is None:
                rules.append(f"no attach allowance for class {u.cls} in the compendium lists")
            else:
                rules.append(f"attach allowance {allowance:g} minutes met ({(t.dep - a.arr) // 60} minutes)")
            fix = Fix(LENGTHEN, c, f"Attach unit {u.key} ({u.cls}) to {t.headcode} at {plan.name(t.origin)}, "
                                   f"detach on its return there", round(relieved, 1), checked, problems,
                      (t.headcode,), _crew(plan, [t.headcode]), rules)
            if best is None or (fix.proposed, fix.relieved) > (best.proposed, best.relieved):
                best = fix
    return best


def _route(t: Train) -> Tuple[str, ...]:
    return tuple(s.loc for s in t.stops)


def swap(c: Checked, everyone: Sequence[Checked], part: Part, plan: Plan) -> Optional[Fix]:
    """A lightly loaded train over the same route near the same time with more room: the two diagrams change
    trains for that journey and each is back in time for its own next work."""
    t, fig = c.train, c.fig
    if fig.average_load is None:
        return None
    wd = t.weekdays[0]
    own = _diagram_of(part, t, wd)
    best: Optional[Fix] = None
    for o in everyone:
        ot = o.train
        if o is c or ot.part != t.part or wd not in ot.weekdays or o.fig.used is None or o.fig.used > LIGHT:
            continue
        if ot.origin != t.origin or ot.dest != t.dest or abs(ot.dep - t.dep) > SWAP_WINDOW:
            continue
        if o.cap.total <= c.cap.total or o.fig.average_load is None or o.fig.average_load > 0.9 * c.cap.total:
            continue
        theirs = _diagram_of(part, ot, wd)
        if not own or not theirs:
            continue
        problems, checked = [], []
        turns = []
        for units, take, give, cls in ((own, ot, t, c), (theirs, t, ot, o)):
            for u in units:
                before = [m for m in u.moves if m.dep < give.dep and m.dest == give.origin]
                after = [m for m in u.moves if m.dep > give.dep and m.origin == give.dest]
                came = [max(before, key=lambda m: m.arr).train, take.headcode] if before else []
                goes = [take.headcode, min(after, key=lambda m: m.dep).train] if after else []
                at_start = plan.margins.turnround(take.origin, cls.classes, cls.cap.cars, came)
                at_end = plan.margins.turnround(take.dest, cls.classes, cls.cap.cars, goes)
                turns += [at_start, at_end]
                if before and max(m.arr for m in before) + at_start > take.dep:
                    problems.append(f"unit {u.key} reaches {plan.name(take.origin)} too late for {take.headcode}")
                if after and take.arr + at_end > min(m.dep for m in after):
                    problems.append(f"unit {u.key} would be back too late for its next work")
        if _route(t) != _route(ot):
            problems.append("the two trains do not run the same way: route clearance needs checking")
        bad = _formation_problem(plan, o.classes)
        if bad:
            problems.append(bad)
        plat_ok, plat = _platform_lines(plan, t, o.cap.metres)
        checked += plat_ok
        problems += plat
        checked.insert(0, f"both diagrams are at {plan.name(t.origin)} in time and back for their next work "
                          f"(at least {_minutes_text(turns)} each way)" if not any("too late" in p
                                                                                         for p in problems)
                       else "the diagrams' times were compared")
        relieved = (_standing(fig.average_load, c.cap.seats) - _standing(fig.average_load, o.cap.seats)
                    - _standing(o.fig.average_load, c.cap.seats) + _standing(o.fig.average_load, o.cap.seats))
        if relieved <= 0:
            continue
        fix = Fix(SWAP, c, f"Swap units between {t.headcode} ({clock(t.dep)}, {formation_key(c.classes)}) and "
                           f"{ot.headcode} ({clock(ot.dep)}, {formation_key(o.classes)})", round(relieved, 1),
                  checked, problems, (t.headcode, ot.headcode), _crew(plan, [t.headcode, ot.headcode]))
        if best is None or (fix.proposed, fix.relieved) > (best.proposed, best.relieved):
            best = fix
    return best


def add_stop(c: Checked, everyone: Sequence[Checked], plan: Plan) -> Optional[Fix]:
    """A lightly loaded neighbour that passes a station where this train fills up stops there too, taking (it is
    assumed) half the people who board there, as far as its room allows."""
    t = c.train
    if not c.cap.total:
        return None
    best: Optional[Fix] = None
    for k, s in enumerate(t.stops[:-1]):
        if not s.stops or k == 0:
            continue
        rise = [cn.loads[k] - cn.loads[p] for cn in c.counts if k in cn.loads
                for p in [max((q for q in cn.loads if q < k), default=None)] if p is not None]
        if not rise or statistics.fmean(rise) <= 0:
            continue
        for o in neighbours(c, everyone, k):
            if o is None or o.fig.used is None or o.fig.used > LIGHT or o.fig.average_load is None:
                continue
            j = _calls_at(o.train, s.loc)
            if j is None or o.train.stops[j].stops:
                continue
            room = max(o.cap.seats - o.fig.average_load, 0.0)
            moved = min(statistics.fmean(rise) / 2, room)
            relieved = min(moved, _standing(c.fig.average_load or 0, c.cap.seats))
            if relieved <= 0:
                continue
            stop_as = o.train.stops[j]
            probe = Train(o.train.part, o.train.key, o.train.headcode, o.train.weekdays, o.train.start,
                          o.train.end, [Stop(stop_as.loc, stop_as.crs, stop_as.arr, stop_as.dep, stop_as.plat,
                                             True)], {}, {})
            short, unknown, unconfirmed = platform_check(plan, probe, o.cap.metres, [0])
            problems = []
            if short:
                problems.append("too long for " + "; ".join(short))
            if unknown:
                problems.append("no platform length for " + "; ".join(unknown))
            if unconfirmed:
                problems.append("platform length not confirmed at " + "; ".join(unconfirmed))
            checked = [f"{o.train.headcode} passes {plan.name(s.loc)} at {clock(_at(o.train, s.loc))}, "
                       f"{o.fig.used:.0f}% full on average"]
            if not problems:
                checked.append(f"the platform at {plan.name(s.loc)} takes {o.cap.metres:.0f} m")
            fix = Fix(STOPS, c, f"Stop {o.train.headcode} ({clock(o.train.dep)}) at {plan.name(s.loc)}",
                      round(relieved, 1), checked, problems, (o.train.headcode,), _crew(plan, [o.train.headcode]))
            if best is None or (fix.proposed, fix.relieved) > (best.proposed, best.relieved):
                best = fix
    return best


def _minutes_text(secs: Sequence[int]) -> str:
    """'4 minutes', or '6 to 12 minutes' for several."""
    lo, hi = min(secs) / 60, max(secs) / 60
    return f"{lo:g} minutes" if lo == hi else f"{lo:g} to {hi:g} minutes"


def retime(c: Checked, everyone: Sequence[Checked], part: Part, plan: Plan) -> Optional[Fix]:
    """Where a long gap runs in front of the train at its busiest point, move it earlier into that gap (by a third
    of it, at most 10 minutes), keeping the headway (the TPRs', else 3 minutes) from every other train at every
    place it passes and leaving its units their minimum turn-round. Taking (it is assumed) a quarter of the people
    standing to it."""
    t, fig = c.train, c.fig
    i = fig.busiest_stop
    if fig.average_load is None or i < 0 or i >= len(t.stops) - 1:
        return None
    standing = _standing(fig.average_load, c.cap.seats)
    if standing <= 0:
        return None
    before, _after = neighbours(c, everyone, i)
    if before is None:
        return None
    here, there = _at(t, t.stops[i].loc), _at(before.train, t.stops[i].loc)
    if here is None or there is None:
        return None
    gap = (here - there) % DAY
    shift = min(gap // 3, 600) // 60 * 60
    if shift < 120:
        return None
    problems, checked = [], []
    clash = []
    kept: List[int] = []
    for o in everyone:
        if o is c or o.train.part != t.part or not set(o.train.weekdays) & set(t.weekdays):
            continue
        times: Dict[str, Optional[int]] = {}             # (its time at each place, the first visit's, as _at; 5.0.75)
        for x in reversed(o.train.stops):
            times[x.loc] = x.dep if x.dep is not None else x.arr
        for s in t.stops:
            new = (s.dep if s.dep is not None else s.arr)
            if new is None:
                continue
            new -= shift
            theirs = times.get(s.loc)
            if theirs is None:
                continue
            gap_needed = plan.margins.headway(s.loc)
            kept.append(gap_needed)
            if abs((theirs - new + DAY // 2) % DAY - DAY // 2) < gap_needed:
                clash.append(f"{o.train.headcode} at {plan.name(s.loc)}")
                break
    if clash:
        problems.append("within the headway of " + "; ".join(clash[:5]) + (f" and {len(clash) - 5} more"
                                                                            if len(clash) > 5 else ""))
    else:
        checked.append(f"at least the headway ({_minutes_text(kept or [HEADWAY])}) from every other train at every "
                       f"place it passes, {shift // 60} minutes earlier")
    turn = 0
    for u in _diagram_of(part, t, t.weekdays[0]):
        before_m = [m for m in u.moves if m.dep < t.dep and m.dest == t.origin]
        came = [max(before_m, key=lambda m: m.arr).train, t.headcode] if before_m else []
        need = plan.margins.turnround(t.origin, c.classes, c.cap.cars, came)
        turn = max(turn, need)
        if before_m and max(m.arr for m in before_m) + need > t.dep - shift:
            problems.append(f"unit {u.key} arrives at {plan.name(t.origin)} too late to leave earlier")
    turn = turn or plan.margins.turnround(t.origin, c.classes, c.cap.cars)
    if not any("too late" in p for p in problems):
        checked.append(f"its units are at {plan.name(t.origin)} at least {_minutes_text([turn])} before (the "
                       "minimum turnaround)")
    relieved = round(min(standing / 4, max(before.cap.seats - (before.fig.average_load or before.cap.seats), 0)), 1)
    if relieved <= 0:
        return None
    return Fix(RETIME, c, f"Retime {t.headcode} {shift // 60} minutes earlier ({clock(t.dep)} to "
                          f"{clock(t.dep - shift)})", relieved, checked, problems, (t.headcode,),
               _crew(plan, [t.headcode]))


def fixes_for(found: Sequence[Checked], parts: Sequence[Part], plan: Plan) -> List[Fix]:
    """Fixes for the most crowded trains, ranked by people relieved (the proposed first)."""
    by_part = {p.label: p for p in parts}
    crowded = [c for c in found if c.fig.used is not None and c.fig.used >= CROWDED]
    crowded.sort(key=lambda c: -(c.fig.used or 0))
    out: List[Fix] = []
    for c in crowded[:FIXES_FOR]:
        part = by_part[c.train.part]
        same = [o for o in found if o.train.part == c.train.part]
        for fx in (lengthen(c, part, plan), swap(c, same, part, plan), add_stop(c, same, plan),
                   retime(c, same, part, plan)):
            if fx is not None:
                out.append(fx)
    out.sort(key=lambda f: (not f.proposed, -f.relieved, f.train.train.dep, f.kind))
    return out


# ------------------------------------------------------------------------------------------------------ the check
@dataclass
class Query:
    xmls: Tuple[str, ...]
    loadings: Tuple[str, ...]
    weekdays: Tuple[int, ...] = (0, 1, 2, 3, 4)
    source: str = "live"                    # live, hsp, both or none (no real running)
    dates: Optional[Tuple[_dt.date, _dt.date]] = None   # real running between; None: the loadings' dates
    operators: Tuple[str, ...] = ()
    records: Optional[str] = None           # Live records folder (None: the settings folder's)
    tprs: Tuple[str, ...] = ()              # Timetable Planning Rules PDFs (headways, turn-rounds, platform lengths)


SOURCES = ("live", "hsp", "both", "none")
SOURCE_WORDS = {**DL_SOURCE_WORDS, "none": "none"}
HSP_MOST = 100                  # HSP is asked about the most crowded trains only (a question a train and hour)


@dataclass
class Report:
    query: Query
    parts: List[Part]
    found: List[Checked]
    fixes: List[Fix]
    rules: Rules
    names: Callable[[str], str]
    loads_span: str
    running_span: str
    notes: List[str] = field(default_factory=list)
    drafted: Tuple[int, int] = (0, 0)


def check_query(q: Query) -> str:
    if not q.xmls:
        return "Choose the Attune XML."
    if not q.loadings:
        return "Choose GTR's passenger loading file for one or more periods."
    if not q.weekdays:
        return "Choose at least one day."
    if q.source not in SOURCES:
        return "Choose Live records, HSP, both or none for real running."
    if q.dates and q.dates[0] > q.dates[1]:
        from rstools.fsutil import RUNNING_WRONG_WAY
        return RUNNING_WRONG_WAY
    for p in q.tprs:
        if not p.lower().endswith(".pdf"):
            return f"The Timetable Planning Rules should be PDF files:\n{p}"
    return ""


def _lengths_from(rules: Rules) -> Callable[[str, str, str], Optional[Tuple[float, str, bool]]]:
    def look(crs: str, loc: str, plat: str) -> Optional[Tuple[float, str, bool]]:
        got = rules.platform(crs, plat)
        if got is None and plat:
            import re
            m = re.match(r"^(\d+|[A-Z])", plat.upper())
            got = rules.platform(crs, m.group(1)) if m else None
        return (got[0], "list", got[1]) if got else None
    return look


def _tpr_platforms(parts: Sequence[Part], name: Callable[[str], str], table: Dict[str, Any]
                   ) -> Dict[Tuple[str, str], float]:
    """The TPRs' platform lengths (those given, else those added on the track map) for every platform the
    trains use, by CRS and platform."""
    import re
    from rstools.trackmap import lengths as TL
    if not table:
        return {}
    out: Dict[Tuple[str, str], float] = {}
    seen: Set[Tuple[str, str]] = set()
    held: Dict[str, Dict[str, float]] = {}
    for p in parts:
        for t in p.trains:
            for s in t.stops:
                if not s.stops or not s.crs or not s.plat or (s.loc, s.plat) in seen:
                    continue
                seen.add((s.loc, s.plat))
                m = re.match(r"^(\d+|[A-Z])", s.plat.upper())
                if not m:
                    continue
                if s.loc not in held:
                    held[s.loc] = TL.platforms_at(name(s.loc), table)[0]
                if m.group(1) in held[s.loc]:
                    out[(s.crs, m.group(1))] = held[s.loc][m.group(1)]
    return out


def _compendium(where: Optional[str] = None) -> Tuple[Dict[str, float], Dict[str, List[str]]]:
    from rstools.crew import compendium
    lists = compendium.load(os.path.join(where, compendium.FOLDER) if where else None)
    attach: Dict[str, float] = {}
    for r in lists.get("attach_detach", []):
        try:
            attach[(r.get("Traction") or "").strip()] = float(r.get("Passenger") or "")
        except ValueError:
            continue
    turns: Dict[str, List[str]] = defaultdict(list)
    from rstools.crew.reliefs import without_help
    for r in without_help(lists.get("crew_work", [])):
        head = (r.get("Train") or "").strip().upper()[:4]
        turn = " ".join(x for x in ((r.get("Depot") or "").strip(), (r.get("Turn") or "").strip(),
                                    "(prep)" if (r.get("Prep") or "").strip() else "") if x)
        if head and turn and turn not in turns[head]:
            turns[head].append(turn)
    return attach, dict(turns)


def run_check(q: Query, key: str = "", log: Log = lambda m: None, progress: Progress = lambda f, m: None,
              stop: Callable[[], bool] = lambda: False, opener=None, where: Optional[str] = None) -> Report:
    from rstools.livefeed import delays as DL
    from rstools.statspack import loadings as LD
    from rstools.statspack.fleet import FleetTable
    problem = check_query(q)
    if problem:
        raise CrowdingError(problem)
    if q.source in ("hsp", "both") and not key:
        raise CrowdingError("Add your Rail Data Marketplace key for HSP in Settings > Accounts and keys, or choose "
                            "Live records only.")
    from rstools import filecache
    books = []
    for n, path in enumerate(q.loadings):
        progress(0.02 + 0.2 * n / len(q.loadings), f"Reading {os.path.basename(path)}...")
        if not os.path.isfile(path):
            from rstools.fsutil import no_file
            raise CrowdingError(no_file(path))
        try:
            books.append(filecache.remember(LD.read_or_kept, path))
        except LD.LoadingsError as exc:
            raise CrowdingError(str(exc)) from None
    firsts = [b.first for b in books if b.first]
    lasts = [b.last for b in books if b.last]
    if not firsts or not lasts:
        raise CrowdingError("The loading files have no counts.")
    loads_span = (min(firsts), max(lasts))
    progress(0.25, "Reading the timetable...")
    parts, name, _xmls = read_plan(q.xmls, q.weekdays, q.operators, log)
    fleet = FleetTable.load()
    found: List[Checked] = []
    notes: List[str] = []
    overlap = {p.label: p.start <= loads_span[1] and loads_span[0] <= p.end for p in parts}
    for p in parts:
        if not any(overlap.values()):
            notes.append(f"The counts are from outside the timetable's dates: {p.label}'s trains were matched to "
                         "them by headcode, day of the week and time, as the capacity report matches them.")
        elif not overlap[p.label]:
            notes.append(f"No counts for {p.label}: the counts are from {loads_span[0]:%d/%m/%Y} to "
                         f"{loads_span[1]:%d/%m/%Y}, outside its dates, so its trains are judged on running only.")
        for t in p.trains:
            counts = (counts_of(t, books, overlap[p.label]) if overlap[p.label] or not any(overlap.values())
                      else [])
            fig, cap, classes = crowd_figures(t, counts, fleet)
            found.append(Checked(t, cap, classes, fig, counts))
    log(f"Loads found for {plural(sum(1 for c in found if c.counts), 'train')} of {len(found)}.")
    d1, d2 = q.dates or loads_span
    if q.source != "none":
        progress(0.45, "Reading real running...")
        dates = DL.dates_in(d1, d2, q.weekdays)
        versions = [c.train.version for c in found]
        days: List[Any] = []
        if q.source in ("live", "both"):
            got, _unmatched = DL.live_days(versions, dates, q.records, stop)
            days += got
            log(f"Live records: {plural(len(got), 'run')} matched to the XML.")
        if q.source in ("hsp", "both"):
            most = sorted((c for c in found if c.fig.used is not None), key=lambda c: -(c.fig.used or 0))[:HSP_MOST]
            got, hsp_notes = DL.hsp_days(key, [c.train.version for c in most], dates, progress, log, stop, opener)
            days += got
            notes += hsp_notes
            notes.append(f"HSP was asked about the {plural(len(most), 'most crowded train')} only.")
        by_service: Dict[Any, List[Any]] = defaultdict(list)
        for d in DL.measured(days):
            by_service[d.service].append(d)
        for c in found:
            planned = sum(1 for d in dates if c.train.runs_on(d))
            run_figures(c.fig, c.train, [d for d in by_service.get(c.train.version.service, [])
                                         if c.train.runs_on(d.date)], planned)
    progress(0.75, "Ranking the trains...")
    rank(found)
    rules = load_rules(where, log)
    margins = tpr_margins(q.tprs, {s.loc for p in parts for t in p.trains for s in t.stops}, name, log)
    drafted = draft_rules(sorted({c.classes for c in found if c.classes}),
                          _tpr_platforms(parts, name, margins.stations), where)
    if any(drafted):
        rules = load_rules(where, log)
    for c in found[:WORST * 4]:
        c.evidence = evidence(c, [o for o in found if o.train.part == c.train.part], name)
    attach, turns = _compendium(where)
    plan = Plan(rules, fleet, _lengths_from(rules), attach, turns, name, margins)
    try:
        save_expected(found, where)
    except OSError as exc:
        log(f"Warning: the trains' loads could not be kept for the network view ({because(exc)}).")
    progress(0.85, "Looking for fixes...")
    fixes = fixes_for(found, parts, plan)
    notes += margins.notes()
    running = f"{d1:%d/%m/%Y} to {d2:%d/%m/%Y}" if q.source != "none" else ""
    return Report(q, parts, found, fixes, rules, name, f"{loads_span[0]:%d/%m/%Y} to {loads_span[1]:%d/%m/%Y}",
                  running, notes, drafted)
