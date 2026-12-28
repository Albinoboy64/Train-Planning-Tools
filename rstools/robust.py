"""Robustness checks (stage 8 of the plan to 5.0): where a plan is fragile, from real running (Live's records, HSP,
or both, through rstools.livefeed.delays), each with a Word report and a workbook (rstools.robustreport) and each
able to compare the plan that ran with a new one.

- Tight unit turnarounds: two trains a unit diagram works one after the other at a place, where the first often
  arrives too late for the second to leave on time: how often (the first's arrival plus the minimum turnaround after
  the second's booked departure), the knock-on minutes and the margin needed to work nine days in ten (the 90th
  percentile of the first's arrival lateness, plus the minimum turnaround). The minimum turnaround is the TPRs'
  where given (crowding.Margins), else TURN_ROUND; a unit going on without turning back needs ONWARD, or the
  compendium's attach or detach time when the formation changes.
- Connections at interchanges: at the stations of the interchange list (the data folder's
  robustness_rules\\interchanges.csv, drafted from DRAFT_STATIONS and the owner's to change), each arriving train's
  first departure on to each place it does not go itself, within the station's minimum connection time and longest
  wait. Made, probably made (within a minute either way: HSP's times are to the minute), held (the departure
  evidently waited) or missed; the expected extra wait (missed share x the time to the next train there); the
  margin needed nine days in ten (the 90th percentile of the arrival lateness less the departure's, plus the
  minimum connection time). No connections policy is used: there is none for GTR's planners (the owner, 15 Dec).
- Platform use against the plan: from Live's TRUST reports (HSP has no platforms), where a train stays at a platform
  longer than booked and the next train into that platform loses time on its approach and arrives just after it
  leaves (it waited outside), by station and hour. A terminating train's stay ends when its unit leaves again.
- Replay of last period's delays: each run's estimated first-cause delay (a late start the late inward unit or crew
  does not explain, and the minutes lost on each section), each capped at CAP, replayed on a plan day by day through
  its unit diagrams and crew reliefs, with the recovery its sections showed (how much faster than booked the fastest
  quarter of runs went). Its accuracy first: the plan that ran, replayed with its own days, against how it really ran.
  The app cannot see the real first cause or who was responsible, so the words are *estimated first-cause delay*.

- Risky crew changeovers (stage 9): each relief, change of train and travel as a passenger in the crew prints
  (the crew_work list: a crew leaves one train and joins another), measured as a turnaround is: how often the train
  the crew leaves arrives too late for the crew to reach the next one (its arrival plus the walk between platforms,
  from the walking times list, after the next train's booked departure), the knock-on and the margin needed nine
  days in ten. A changeover whose incoming train itself follows a tight unit turnaround is marked.

Margins are measured on ordinary days: on a major-disruption day (DISRUPTED_SHARE of the runs recorded arriving
DISRUPTED_LATE or later) Control swaps units and cancels trains, which makes turnarounds look safer than they are;
those days are counted, not measured."""
from __future__ import annotations

import datetime as _dt
import math
import os
from collections import defaultdict
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, Iterable, List, Optional, Sequence, Set, Tuple

from rstools import csvfile
from rstools.naming import plural
from rstools.livefeed.delays import SOURCE_WORDS, place  # noqa: F401  (SOURCE_WORDS: robustreport's)
from rstools.clock import DAY_SECONDS as DAY, clock  # noqa: F401  (robust.clock: the reports' and Side by side's)

Log = Callable[[str], None]
Progress = Callable[[float, str], None]

CHECKS = ("turnarounds", "connections", "platforms", "replay", "crew")
CHECK_TITLES = {"turnarounds": "Tight unit turnarounds", "connections": "Connections at interchanges",
                "platforms": "Platform use against the plan", "replay": "Replay of last period's delays",
                "crew": "Risky crew changeovers"}
SOURCES = ("live", "hsp", "both")

TURN_LOOK = 90 * 60         # a unit waiting longer than this between two trains is not a tight turnaround
ONWARD = 60                 # least seconds between two trains a unit works without turning back (assumed)
FAIL = 60                   # seconds short by which a turnaround or connection counts as failed
NINE_IN_TEN = 0.9
LEAST_DAYS = 3              # days recorded a turnaround or connection needs to be ranked
TIGHT_OFTEN = 0.1           # a turnaround too late this share of days or more is tight (crew changeovers after it)
DISRUPTED_LATE = 15 * 60
DISRUPTED_SHARE = 0.15
DISRUPTED_LEAST = 20        # runs with an arrival recorded a day needs before it can count as disrupted
CAP = 30 * 60               # the most each incident puts into the replay (the owner, 15 Dec)
RECOVERY_SHARE = 0.25       # the fastest share of runs a section's recovery is measured from (fitted on 7-12 Dec)
PROBABLY = 60               # a connection made or missed by less than this is 'probably made'
HELD_NEAR = 120             # a departure this late, leaving within this of the connection, was held
NEXT_MOST = 120 * 60        # the longest wait counted for the next train when a connection is missed
WAIT_AFTER = 3 * 60         # a follower arriving within this after a platform's train leaves can have waited for it
LOST = 60                   # seconds lost on the approach for a follower to count as held outside
OVERSTAY = 60               # seconds over the booked stay that count as an overstay
WORST = 25
HSP_MOST = 100              # HSP is asked about the trains of the tightest turnarounds or connections only (one
#                             question a train and day)

RULES_FOLDER = "robustness_rules"
INTERCHANGES = "interchanges"
INTERCHANGE_COLUMNS = ("Station", "CRS", "Minimum connection (minutes)", "Longest wait (minutes)", "Source",
                       "Confirmed")
CONNECT_MCT = 5             # minutes, until the owner sets the station's own
CONNECT_WAIT = 30
DRAFT_STATIONS = (
    ("Clapham Junction", "CLJ"), ("East Croydon", "ECR"), ("Gatwick Airport", "GTW"), ("Three Bridges", "TBD"),
    ("Haywards Heath", "HHE"), ("Brighton", "BTN"), ("Hove", "HOV"), ("Lewes", "LWS"), ("Redhill", "RDH"),
    ("Horsham", "HRH"), ("Barnham", "BAA"), ("Norwood Junction", "NWD"), ("Purley", "PUR"), ("Sutton", "SUO"),
    ("London Bridge", "LBG"), ("Farringdon", "ZFD"), ("St Pancras International", "STP"), ("Finsbury Park", "FPK"),
    ("Stevenage", "SVG"), ("Hitchin", "HIT"), ("Cambridge", "CBG"), ("Peterborough", "PBO"), ("Bedford", "BDM"),
    ("Tonbridge", "TON"), ("Selhurst", "SRS"))
DRAFT_SOURCE = f"Drafted: {CONNECT_MCT} minutes assumed (set your own)"


class RobustError(Exception):
    pass


# ------------------------------------------------------------------------------------------------------ query
@dataclass
class Query:
    xmls: Tuple[str, ...]                   # the plan that ran (its trains are matched to real running)
    check: str = "turnarounds"
    new_xmls: Tuple[str, ...] = ()          # a new plan to compare (none: the plan that ran only)
    weekdays: Tuple[int, ...] = (0, 1, 2, 3, 4)
    source: str = "live"
    dates: Optional[Tuple[_dt.date, _dt.date]] = None   # real running between; None: default_dates
    operators: Tuple[str, ...] = ()
    records: Optional[str] = None           # Live records folder (None: the settings folder's)
    tprs: Tuple[str, ...] = ()              # Timetable Planning Rules PDFs (turnarounds)


def check_query(q: Query) -> str:
    if not q.xmls:
        return "Choose the Attune XML of the plan that ran."
    if q.check not in CHECKS:
        return "Choose a check: turnarounds, connections, platforms, replay or crew."
    if not q.weekdays:
        return "Choose at least one day."
    if q.source not in SOURCES:
        return "Choose Live records, HSP or both for real running."
    if q.check in ("platforms", "replay") and q.source != "live":
        return ("HSP has no platforms: choose Live records for the platform check." if q.check == "platforms" else
                "The replay needs every train's running: choose Live records for it (HSP is asked one train and "
                "day at a time).")
    if q.dates and q.dates[0] > q.dates[1]:
        return "The running dates are the wrong way round: put the earlier date first."
    for p in q.tprs:
        if not p.lower().endswith(".pdf"):
            return f"The Timetable Planning Rules should be PDF files:\n{p}"
    return ""


def default_dates(check: str, today: Optional[_dt.date] = None) -> Tuple[_dt.date, _dt.date]:
    """The replay's last complete rail period; the other checks' last 28 days (to yesterday)."""
    from rstools import raildate
    today = today or _dt.date.today()
    if check == "replay":
        now = raildate.rail_date(today)
        year, period = (now.year, now.period - 1) if now.period > 1 else (now.year - 1, 13)
        return raildate.span(year, period)
    return today - _dt.timedelta(28), today - _dt.timedelta(1)


# ------------------------------------------------------------------------------------------------------ rules
def rules_folder(where: Optional[str] = None) -> str:
    from rstools.branding import settings_dir
    return os.path.join(where or settings_dir(), RULES_FOLDER)


@dataclass
class Interchange:
    name: str
    crs: str
    mct: int                    # seconds
    wait: int                   # seconds
    source: str
    confirmed: bool


def _minutes(text: str, default: int) -> int:
    try:
        v = float((text or "").strip())
    except ValueError:
        return default * 60
    return int(round(v * 60)) if math.isfinite(v) and 0 <= v <= 600 else default * 60


def interchanges(where: Optional[str] = None, warn: Log = lambda m: None) -> List[Interchange]:
    """The interchange list (drafted on the first run, the owner's to change: a row taken out is not checked)."""
    path = os.path.join(rules_folder(where), INTERCHANGES + ".csv")
    if not os.path.exists(path):
        rows = [{"Station": n, "CRS": c, "Minimum connection (minutes)": str(CONNECT_MCT),
                 "Longest wait (minutes)": str(CONNECT_WAIT), "Source": DRAFT_SOURCE, "Confirmed": ""}
                for n, c in DRAFT_STATIONS]
        if not csvfile.write(path, INTERCHANGE_COLUMNS, rows):      # (it says so by its answer, never raises)
            warn("Warning: the interchange list could not be saved; the drafted list was used.")
    else:
        try:
            rows = csvfile.read(path, what="interchange list")[1]
        except OSError as exc:
            warn(f"Warning: {exc}, so the drafted list was used.")
            rows = [{"Station": n, "CRS": c, "Source": DRAFT_SOURCE} for n, c in DRAFT_STATIONS]
    out = []
    seen: Set[str] = set()
    for r in rows:
        crs = (r.get("CRS") or "").strip().upper()
        if not crs or crs in seen:
            continue
        seen.add(crs)
        out.append(Interchange((r.get("Station") or crs).strip(), crs,
                               _minutes(r.get("Minimum connection (minutes)", ""), CONNECT_MCT),
                               _minutes(r.get("Longest wait (minutes)", ""), CONNECT_WAIT),
                               (r.get("Source") or "").strip(),
                               (r.get("Confirmed") or "").strip().casefold() in csvfile.YES))
    return out


# ------------------------------------------------------------------------------------------------------ helpers
def percentile(values: Sequence[float], share: float) -> Optional[float]:
    """The value `share` of the way up (nearest rank, as the industry's percentiles), None for none."""
    if not values:
        return None
    s = sorted(values)
    return s[min(len(s) - 1, max(0, math.ceil(share * len(s)) - 1))]


def mins(secs: Optional[float], places: int = 1) -> Optional[float]:
    return None if secs is None else round(secs / 60.0, places)


def _pub(c, arrive: bool) -> Optional[int]:
    from rstools.livefeed.delays import pub_arr, pub_dep
    return pub_arr(c) if arrive else pub_dep(c)


@dataclass
class Runs:
    """The real runs of a plan's trains, by service and date (Live's preferred where both hold one: finer times,
    working times and platforms), with the major-disruption days."""
    by: Dict[Tuple[Any, _dt.date], Any] = field(default_factory=dict)
    disrupted: Set[_dt.date] = field(default_factory=set)
    dates: List[_dt.date] = field(default_factory=list)
    notes: List[str] = field(default_factory=list)

    def day(self, train, date: _dt.date):
        if train is None or train.version is None or not train.runs_on(date):
            return None
        return self.by.get((train.version.service, date))

    @property
    def ordinary(self) -> List[_dt.date]:
        return [d for d in self.dates if d not in self.disrupted]


def arrival_at(day, loc: str) -> Optional[int]:
    """The actual arrival at a place (seconds from the run's date's midnight), None when not recorded or the run
    starts there."""
    if day is None:
        return None
    key = place(loc)
    for p in reversed(day.points[1:]):
        if place(p.loc) == key and p.actual is not None:
            return int(p.actual)
    return None


def departure_at(day, loc: str) -> Optional[int]:
    """The actual departure from a place: the first point where the run starts there, else the departure recorded
    with the arrival."""
    if day is None or not day.points:
        return None
    key = place(loc)
    first = day.points[0]
    if place(first.loc) == key:
        return None if first.actual is None else int(first.actual)
    for p in day.points[1:]:
        if place(p.loc) == key:
            return None if p.left is None else int(p.left)
    return None


def disrupted_days(days: Iterable[Any]) -> Set[_dt.date]:
    """The major-disruption days: DISRUPTED_SHARE or more of the runs with an arrival recorded DISRUPTED_LATE late."""
    got: Dict[_dt.date, List[int]] = defaultdict(list)
    for d in days:
        if d.arrived is not None:
            got[d.date].append(d.arrived)
    return {date for date, late in got.items()
            if len(late) >= DISRUPTED_LEAST and sum(1 for x in late if x >= DISRUPTED_LATE) / len(late)
            >= DISRUPTED_SHARE}


def _versions(trains: Iterable[Any]) -> List[Any]:
    seen: Set[Any] = set()
    out = []
    for t in trains:
        if t.version is not None and t.version.service not in seen:
            seen.add(t.version.service)
            out.append(t.version)
    return out


def read_runs(trains: Sequence[Any], q: Query, dates: Sequence[_dt.date], key: str = "",
              progress: Progress = lambda f, m: None, log: Log = lambda m: None,
              stop: Callable[[], bool] = lambda: False, opener=None, cache: Optional[str] = "",
              hsp_trains: Optional[Sequence[Any]] = None) -> Runs:
    """The real runs of the trains on the dates: Live records of them all, HSP of `hsp_trains` (all when None)."""
    from rstools.livefeed import delays as DL
    out = Runs(dates=list(dates))
    days: List[Any] = []
    if q.source in ("live", "both"):
        progress(0.3, "Reading Live records...")
        got, _unmatched = DL.live_days(_versions(trains), dates, q.records, stop)
        days += got
        log(f"Live records: {plural(len(got), 'run')} matched to the XML.")
    if q.source in ("hsp", "both"):
        got, notes = DL.hsp_days(key, _versions(trains if hsp_trains is None else hsp_trains), dates, progress, log,
                                 stop, opener, cache)
        days += got
        out.notes += notes
    for d in days:
        k = (d.service, d.date)
        if k not in out.by or d.source == DL.LIVE:
            out.by[k] = d
    out.disrupted = disrupted_days(out.by.values())
    return out


# How a new plan's train is matched to the plan that ran (match_trains), tried in this order, each taking the
# nearest departure on a shared weekday: (by headcode, the same start and end, within seconds)
MATCH_STEPS = (("headcode", True, 30 * 60),       # the same train, retimed by up to half an hour
               ("ends", True, 10 * 60),           # renumbered: the same journey within 10 minutes
               ("headcode", False, 60 * 60))      # cut short or extended: the same headcode within the hour


def match_trains(new: Sequence[Any], old: Sequence[Any]) -> Dict[str, Any]:
    """Each new plan train's train in the plan that ran (by key), by MATCH_STEPS: the same headcode, start and end
    with the nearest departure within 30 minutes; else the same start and end within 10 minutes; else the same
    headcode within 60."""
    by_head: Dict[str, List[Any]] = defaultdict(list)
    by_ends: Dict[Tuple[str, str], List[Any]] = defaultdict(list)
    for t in old:
        by_head[t.headcode].append(t)
        by_ends[(place(t.origin), place(t.dest))].append(t)

    def nearest(cands: Iterable[Any], t, most: int, same_ends: bool):
        best, gap = None, most + 1
        for o in cands:
            if same_ends and (place(o.origin), place(o.dest)) != (place(t.origin), place(t.dest)):
                continue
            g = abs(o.dep - t.dep)
            if g < gap and set(o.weekdays) & set(t.weekdays):
                best, gap = o, g
        return best
    out: Dict[str, Any] = {}
    for t in new:
        for by, same_ends, most in MATCH_STEPS:
            cands = by_head.get(t.headcode, ()) if by == "headcode" else by_ends.get((place(t.origin),
                                                                                       place(t.dest)), ())
            got = nearest(cands, t, most, same_ends)
            if got is not None:
                out[t.key] = got
                break
    return out


# ------------------------------------------------------------------------------------------------------ unit links
@dataclass
class Link:
    """Two trains a unit diagram works one after the other at a place."""
    part: str
    loc: str
    inbound: Any                # crowding.Train
    outbound: Any
    arr: int                    # the inbound's booked (working) arrival, seconds from the day's midnight
    dep: int                    # the outbound's booked departure
    kind: str                   # 'Turnaround' or 'Onward'
    units: Tuple[str, ...]
    classes: Tuple[str, ...]
    weekdays: Set[int]
    least: int                  # the minimum turnaround, seconds
    least_from: str             # 'TPR', 'Assumed', 'Compendium'
    samples: List[Tuple[_dt.date, int, int, Optional[int]]] = field(default_factory=list)  # (date, in late, knock-on,
    #                                                                                        outbound left late)
    after: str = ""             # a crew changeover: where its incoming train follows a tight unit turnaround

    @property
    def gap(self) -> int:
        return self.dep - self.arr

    @property
    def key(self) -> Tuple[str, str, str]:
        return (place(self.loc), self.inbound.headcode, self.outbound.headcode)

    @property
    def timed(self) -> Tuple[str, str, str, int, int]:
        """The link with its times: two parts of a timetable can have one at different times."""
        return (*self.key, self.arr, self.dep)

    @property
    def fails(self) -> int:
        return sum(1 for s in self.samples if s[2] >= FAIL)

    @property
    def fail_share(self) -> Optional[float]:
        return self.fails / len(self.samples) if self.samples else None

    @property
    def knock_total(self) -> int:
        return sum(s[2] for s in self.samples)

    @property
    def needed(self) -> Optional[int]:
        got = percentile([max(0, s[1]) for s in self.samples], NINE_IN_TEN)
        return None if got is None else int(got) + self.least


def _turns_back(inbound, outbound, loc: str) -> bool:
    """True when the outbound leaves the way the inbound came: it goes on to a place the inbound came through (or
    either has no other place to tell by)."""
    key = place(loc)
    before = [place(s.loc) for s in inbound.stops]
    after = [place(s.loc) for s in outbound.stops]
    if key not in before or key not in after:
        return True
    i, j = len(before) - 1 - before[::-1].index(key), after.index(key)
    if i == 0 or j == len(after) - 1:
        return True
    return bool(set(before[:i]) & set(after[j + 1:]))


def unit_links(parts: Sequence[Any], margins, fleet, attach: Dict[str, float]) -> List[Link]:
    """Every pair of passenger trains a unit diagram works one after the other at a place, TURN_LOOK apart at
    most, one row a pair (the weekdays it is worked on joined)."""
    from rstools.crowding import capacity_of
    out: Dict[Tuple[str, str, str, str], Link] = {}
    for part in parts:
        trains = {t.key: t for t in part.trains}
        for wd, units in sorted(part.units.items()):
            for dkey, u in sorted(units.items()):
                for m1, m2 in zip(u.moves, u.moves[1:]):
                    if place(m1.dest) != place(m2.origin):
                        continue
                    t1, t2 = trains.get(f"{u.source}:{m1.key}"), trains.get(f"{u.source}:{m2.key}")
                    if t1 is None or t2 is None or t1 is t2 or not 0 <= m2.dep - m1.arr <= TURN_LOOK:
                        continue
                    k = (part.label, t1.key, t2.key, place(m1.dest))
                    link = out.get(k)
                    if link is not None:
                        link.weekdays.add(wd)
                        if dkey not in link.units:
                            link.units += (dkey,)
                        continue
                    coupled = tuple(m2.coupled) or (dkey,)
                    classes = tuple(units[c].cls if c in units else u.cls for c in coupled)
                    if _turns_back(t1, t2, m1.dest):
                        kind = "Turnaround"
                        least = margins.turnround(m1.dest, classes, capacity_of(classes, fleet).cars,
                                                  (t1.headcode, t2.headcode))
                        least_from = "TPR" if margins.turn_from_tpr(m1.dest) else "Assumed"
                    else:
                        kind, least, least_from = "Onward", ONWARD, "Assumed"
                        if tuple(m1.coupled) != tuple(m2.coupled):
                            got = [attach[c.split("/")[0]] for c in classes if c.split("/")[0] in attach]
                            if got:
                                least, least_from = int(round(max(got) * 60)), "Compendium"
                    out[k] = Link(part.label, m1.dest, t1, t2, m1.arr, m2.dep, kind, (dkey,), classes, {wd}, least,
                                  least_from)
    return sorted(out.values(), key=lambda x: (x.part, x.arr, x.inbound.headcode, x.outbound.headcode))


def measure_links(links: Sequence[Link], runs: Runs) -> None:
    """Each link's ordinary days: the inbound's arrival lateness against its working time, the knock-on (how much
    after the outbound's booked departure the unit could be ready) and how late the outbound left."""
    for link in links:
        link.samples = []
        for d in runs.ordinary:
            if d.weekday() not in link.weekdays:
                continue
            got = arrival_at(runs.day(link.inbound, d), link.loc)
            if got is None:
                continue
            left = departure_at(runs.day(link.outbound, d), link.loc)
            link.samples.append((d, got - link.arr, max(0, got + link.least - link.dep),
                                 None if left is None else left - link.dep))


def ranked_links(links: Sequence[Link]) -> List[Link]:
    have = [x for x in links if len(x.samples) >= LEAST_DAYS]
    return sorted(have, key=lambda x: (-(x.fail_share or 0), -x.knock_total, x.part, x.arr))


@dataclass
class Compared:
    """A new plan's turnaround or connection against the plan that ran."""
    status: str                 # 'New', 'Tighter', 'Looser', 'Same', 'Gone'
    old_gap: Optional[int]
    new_gap: Optional[int]
    old_fail: Optional[float]
    new_fail: Optional[float]   # estimated from the plan that ran's lateness at the place
    days: int
    what: Any                   # the new plan's Link or Connection (the old one for 'Gone')


def _status(old_gap: Optional[int], new_gap: Optional[int]) -> str:
    if old_gap is None:
        return "New"
    if new_gap is None:
        return "Gone"
    return "Tighter" if new_gap < old_gap - 30 else "Looser" if new_gap > old_gap + 30 else "Same"


def _alike(old: Sequence[Any], new: Any) -> Any:
    """Of the plan that ran's links (or connections) between the same two headcodes at a place, the one most like the
    new plan's: on its weekdays, then nearest in time. Two parts of a timetable can each have one."""
    return min(old, key=lambda x: (not x.weekdays & new.weekdays, abs(x.arr - new.arr) + abs(x.dep - new.dep)),
               default=None)


def compare_links(old: Sequence[Link], new: Sequence[Link], matched: Dict[str, Any], runs: Runs) -> List[Compared]:
    """Each new plan link with the failure share it would have had on the plan that ran's days: its inbound's
    arrival lateness there (the same link's where the plan that ran had it, else its matched inbound train's)."""
    by_key: Dict[Tuple[str, str, str], List[Link]] = defaultdict(list)
    for x in old:
        by_key[x.key].append(x)
    out: List[Compared] = []
    used: Set[Tuple[str, str, str]] = set()
    for link in new:
        was = _alike(by_key.get(link.key, ()), link)
        if was is not None:
            used.add(was.key)
            lates = [s[1] for s in was.samples]
        else:
            lates = []
            src = matched.get(link.inbound.key)
            if src is not None:
                for d in runs.ordinary:
                    got = arrival_at(runs.day(src, d), link.loc)
                    if got is not None:
                        row = [s for s in src.stops if place(s.loc) == place(link.loc)]
                        booked = row[-1].arr if row and row[-1].arr is not None else None
                        if booked is not None:
                            lates.append(got - booked)
        new_fail = (sum(1 for x in lates if link.arr + x + link.least - link.dep >= FAIL) / len(lates)
                    if lates else None)
        out.append(Compared(_status(was.gap if was else None, link.gap), was.gap if was else None, link.gap,
                            was.fail_share if was else None, new_fail, len(lates), link))
    for was in old:
        if was.key not in used and len(was.samples) >= LEAST_DAYS:
            out.append(Compared("Gone", was.gap, None, was.fail_share, None, len(was.samples), was))
    return out


# ------------------------------------------------------------------------------------------------------ connections
@dataclass
class Connection:
    """A booked connection: arriving train a, departing train b at a station."""
    part: str
    station: Interchange
    a: Any
    b: Any
    arr: int                    # a's booked public arrival
    dep: int                    # b's booked public departure
    weekdays: Set[int]
    serves: Tuple[str, ...]     # the places b is the first train on to (CRS, else TIPLOC)
    next_gap: Optional[int]     # seconds to the next train on to the first of them after b (None: none within
    #                             NEXT_MOST)
    samples: List[Tuple[_dt.date, int, int, bool]] = field(default_factory=list)   # (date, a late in, b late out,
    #                                                                                 held)

    @property
    def gap(self) -> int:
        return self.dep - self.arr

    @property
    def pair(self) -> Tuple[str, str, str]:
        return (self.station.crs, self.a.headcode, self.b.headcode)

    def outcome(self, s) -> str:
        spare = (self.dep + s[2]) - (self.arr + s[1] + self.station.mct)
        if s[3]:
            return "held"
        if spare >= PROBABLY:
            return "made"
        if spare > -PROBABLY:
            return "probably"
        return "missed"

    def share(self, what: str) -> Optional[float]:
        if not self.samples:
            return None
        return sum(1 for s in self.samples if self.outcome(s) == what) / len(self.samples)

    @property
    def extra_wait(self) -> Optional[float]:
        """Minutes a passenger can expect to wait for the next train, from the missed connections."""
        missed = self.share("missed")
        if missed is None:
            return None
        return missed * (self.next_gap if self.next_gap is not None else NEXT_MOST) / 60.0

    @property
    def needed(self) -> Optional[int]:
        got = percentile([s[1] - s[2] for s in self.samples], NINE_IN_TEN)
        return None if got is None else max(0, int(got)) + self.station.mct


def _calls(t) -> List[Any]:
    return list(t.version.train.calls) if t.version is not None else []


def booked_connections(parts: Sequence[Any], stations: Sequence[Interchange]) -> List[Connection]:
    """Each arriving train's first departure on to each place it does not go itself, at each interchange, within
    its minimum connection time and longest wait, not back the way it came."""
    from rstools.statspack.loadings import tiploc_crs
    tips = tiploc_crs()
    want = {s.crs: s for s in stations}
    out: Dict[Tuple[str, str, str, str], Connection] = {}
    for part in parts:
        # crs -> (train, call index, public arrival, public departure)
        at: Dict[str, List[Tuple[Any, int, Optional[int], Optional[int]]]] = defaultdict(list)
        for t in part.trains:
            calls = _calls(t)
            for i, c in enumerate(calls):
                crs = tips.get(c.loc, "")
                if crs in want and c.stops and c.passenger:
                    at[crs].append((t, i, _pub(c, True) if i else None,
                                    _pub(c, False) if i < len(calls) - 1 else None))
        for crs, here in at.items():
            st = want[crs]
            leaving = sorted((x for x in here if x[3] is not None), key=lambda x: x[3] or 0)
            for a, ai, arr, _d in here:
                if arr is None:
                    continue
                a_calls = _calls(a)
                onward_a = {place(c.loc) for c in a_calls[ai + 1:] if c.stops and c.passenger}
                came = place(a_calls[ai - 1].loc) if ai else ""
                firsts: Dict[str, Tuple[Any, int, int]] = {}
                a_days = set(a.weekdays)
                for b, bi, _arr, dep in leaving:
                    if dep is None or b is a or not st.mct <= dep - arr <= st.wait:
                        continue
                    if a_days.isdisjoint(b.weekdays):
                        continue
                    b_calls = _calls(b)
                    if bi + 1 < len(b_calls) and place(b_calls[bi + 1].loc) == came:
                        continue
                    for c in b_calls[bi + 1:]:
                        p = place(c.loc)
                        if c.stops and c.passenger and p not in onward_a and p not in firsts:
                            firsts[p] = (b, bi, dep)
                serves: Dict[str, List[str]] = defaultdict(list)
                info: Dict[str, Tuple[Any, int, int]] = {}
                for p, (b, bi, dep) in firsts.items():
                    serves[b.key].append(p)
                    info[b.key] = (b, bi, dep)
                for bkey, places in serves.items():
                    b, bi, dep = info[bkey]
                    k = (part.label, a.key, bkey, crs)
                    if k in out:
                        continue
                    out[k] = Connection(part.label, st, a, b, arr, dep, set(a.weekdays) & set(b.weekdays),
                                        tuple(places), _next_gap(leaving, b, dep, places[0]))
    return sorted(out.values(), key=lambda c: (c.part, c.station.name, c.arr, c.dep))


def _next_gap(leaving, b, dep: int, to: str) -> Optional[int]:
    for t, i, _arr, d in leaving:
        if t is b or d is None or d <= dep or d - dep > NEXT_MOST or not set(t.weekdays) & set(b.weekdays):
            continue
        if any(place(c.loc) == to and c.stops and c.passenger for c in _calls(t)[i + 1:]):
            return d - dep
    return None



def measure_connections(conns: Sequence[Connection], runs: Runs) -> None:
    """Each connection's ordinary days with both trains recorded: a's arrival lateness, b's departure lateness
    (against public times), and whether b was held for it (left late, near when a's passengers could reach it,
    though it had arrived or was ready in time)."""
    for c in conns:
        c.samples = []
        for d in runs.ordinary:
            if d.weekday() not in c.weekdays:
                continue
            b_day = runs.day(c.b, d)
            arr = _at_station(runs.day(c.a, d), c.station.crs, True)
            left = _at_station(b_day, c.station.crs, False)
            if arr is None or left is None:
                continue
            a_late, b_late = arr - c.arr, left - c.dep
            ready = arr + c.station.mct
            came = _at_station(b_day, c.station.crs, True)
            held = (b_late >= HELD_NEAR and abs(left - ready) <= HELD_NEAR
                    and (came is None or came <= c.dep - 60))
            c.samples.append((d, a_late, b_late, held))


def _at_station(day, crs: str, arrive: bool) -> Optional[int]:
    from rstools.statspack.loadings import tiploc_crs
    if day is None or not day.points:
        return None
    tips = tiploc_crs()

    def at(p) -> bool:
        return p.loc == crs or tips.get(p.loc) == crs
    if arrive:
        for p in reversed(day.points[1:]):
            if at(p) and p.actual is not None:
                return int(p.actual)
        return None
    if at(day.points[0]):
        return None if day.points[0].actual is None else int(day.points[0].actual)
    for p in day.points[1:]:
        if at(p):
            return None if p.left is None else int(p.left)
    return None



def ranked_connections(conns: Sequence[Connection]) -> List[Connection]:
    have = [c for c in conns if len(c.samples) >= LEAST_DAYS]
    return sorted(have, key=lambda c: (-(c.extra_wait or 0), -(c.share("missed") or 0), c.part, c.arr))


def compare_connections(old: Sequence[Connection], new: Sequence[Connection], matched: Dict[str, Any],
                        runs: Runs) -> List[Compared]:
    """Each new plan connection with the share it would have missed on the plan that ran's days (the same
    connection's lateness where it ran, else the matched trains' lateness at the station); and the connections
    the new plan breaks."""
    by_pair: Dict[Tuple[str, str, str], List[Connection]] = defaultdict(list)
    for c in old:
        by_pair[c.pair].append(c)
    out: List[Compared] = []
    used: Set[Any] = set()
    for c in new:
        was = _alike(by_pair.get(c.pair, ()), c)
        pairs: List[Tuple[int, int]] = []
        if was is not None:
            used.add(was.pair)
            pairs = [(s[1], s[2]) for s in was.samples]
        else:
            sa, sb = matched.get(c.a.key), matched.get(c.b.key)
            if sa is not None and sb is not None:
                a_booked, b_booked = _pub_at_crs(sa, c.station.crs, True), _pub_at_crs(sb, c.station.crs, False)
                for d in runs.ordinary:
                    arr = _at_station(runs.day(sa, d), c.station.crs, True)
                    left = _at_station(runs.day(sb, d), c.station.crs, False)
                    if None not in (arr, left, a_booked, b_booked):
                        pairs.append((int(arr or 0) - int(a_booked or 0), int(left or 0) - int(b_booked or 0)))
        miss = (sum(1 for a, b in pairs if (c.dep + b) - (c.arr + a + c.station.mct) <= -PROBABLY) / len(pairs)
                if pairs else None)
        out.append(Compared(_status(was.gap if was else None, c.gap), was.gap if was else None, c.gap,
                            was.share("missed") if was else None, miss, len(pairs), c))
    for was in old:
        if was.pair not in used and len(was.samples) >= LEAST_DAYS:
            out.append(Compared("Gone", was.gap, None, was.share("missed"), None, len(was.samples), was))
    return out


def _pub_at_crs(t, crs: str, arrive: bool) -> Optional[int]:
    """A train's booked public arrival at (or departure from) a station by its CRS."""
    from rstools.statspack.loadings import tiploc_crs
    tips = tiploc_crs()
    calls = _calls(t)
    for c in (reversed(calls[1:]) if arrive else calls[:-1]):
        if tips.get(c.loc) == crs and c.stops:
            return _pub(c, arrive)
    return None


# ------------------------------------------------------------------------------------------------------ platforms
@dataclass
class Stay:
    """A train's time at a platform on one day (a terminating train's until its unit leaves again)."""
    date: _dt.date
    crs: str
    plat: str
    train: Any
    out: Any                    # the train its unit leaves as (None: it runs on)
    arr: int                    # actual
    dep: Optional[int]          # (None: not recorded; it can still be held outside, not hold another)
    booked_arr: int             # working
    booked_dep: int
    expected: Optional[int] = None      # its arrival had it lost no time from its last point before
    lost: int = 0               # seconds lost on the approach

    @property
    def over(self) -> int:
        if self.dep is None:
            return 0
        return (self.dep - self.arr) - (self.booked_dep - self.booked_arr)


@dataclass
class Held:
    """A train that waited outside a platform for the train before."""
    first: Stay
    then: Stay
    minutes: float


def _norm_plat(text: str) -> str:
    t = (text or "").strip().upper()
    return t.lstrip("0") or t


def stays(parts: Sequence[Any], links: Sequence[Link], runs: Runs) -> List[Stay]:
    """Every recorded stay at a platform (Live's records: the platform TRUST reported, else the plan's)."""
    from rstools.livefeed import delays as DL
    from rstools.statspack.loadings import tiploc_crs
    tips = tiploc_crs()
    turns: Dict[Tuple[str, str], Link] = {}
    for x in links:
        turns.setdefault((x.inbound.key, place(x.loc)), x)
    out: List[Stay] = []
    for part in parts:
        for t in part.trains:
            calls = _calls(t)
            for d in runs.ordinary:
                day = runs.day(t, d)
                if day is None or day.source != DL.LIVE:
                    continue
                prev = None
                seen: Dict[str, int] = defaultdict(int)
                for n, p in enumerate(day.points):
                    call = _call_at(calls, p.loc, seen[p.loc])
                    seen[p.loc] += 1
                    if n == 0 or p.actual is None or p.working is None:
                        prev = p
                        continue
                    crs = tips.get(p.loc, "")
                    plat = _norm_plat(p.plat) or _norm_plat(call.plat or "" if call is not None else "")
                    if not crs or not plat:
                        prev = p
                        continue
                    last = n == len(day.points) - 1
                    link = turns.get((t.key, place(p.loc))) if last else None
                    left, booked_left = p.left, call.dep if call is not None else None
                    out_train = None
                    if link is not None:
                        out_train = link.outbound
                        left = departure_at(runs.day(link.outbound, d), link.loc)
                        booked_left = link.dep
                    if booked_left is None:
                        prev = p
                        continue
                    s = Stay(d, crs, plat, t, out_train, int(p.actual), None if left is None else int(left),
                             int(p.working), int(booked_left))
                    if prev is not None and prev.actual is not None and prev.working is not None:
                        s.expected = int(prev.actual + (p.working - prev.working))
                        s.lost = max(0, int(p.actual) - s.expected)
                    out.append(s)
                    prev = p
    return out


def _call_at(calls, loc: str, visit: int) -> Any:
    """The train's call at a place on its `visit`-th time there (0 the first; the last one there when it is
    recorded there more often than it calls; None when it does not call there). A train can be at one place twice:
    the first call's platform and departure are not the second's."""
    here = [c for c in calls if c.loc == loc]
    return here[min(visit, len(here) - 1)] if here else None


def held_outside(all_stays: Sequence[Stay]) -> List[Held]:
    """The followers that waited: into the same platform, arriving within WAIT_AFTER of the train before leaving,
    having lost LOST or more on the approach, and due in before it left."""
    by: Dict[Tuple[_dt.date, str, str], List[Stay]] = defaultdict(list)
    for s in all_stays:
        by[(s.date, s.crs, s.plat)].append(s)
    out: List[Held] = []
    for group in by.values():
        group.sort(key=lambda s: s.arr)
        for first, then in zip(group, group[1:]):
            if then.expected is None or then.lost < LOST or first.dep is None:
                continue
            if not 0 <= then.arr - first.dep <= WAIT_AFTER or then.expected >= first.dep:
                continue
            out.append(Held(first, then, min(then.lost, first.dep - then.expected) / 60.0))
    return out


@dataclass
class PlatformRow:
    crs: str
    hour: int
    stays: int = 0
    overstays: int = 0
    over_minutes: float = 0.0
    held: int = 0
    held_minutes: float = 0.0
    platforms: Dict[str, float] = field(default_factory=dict)      # platform -> minutes held


def platform_rows(all_stays: Sequence[Stay], held: Sequence[Held]) -> List[PlatformRow]:
    rows: Dict[Tuple[str, int], PlatformRow] = {}
    for s in all_stays:
        r = rows.setdefault((s.crs, (s.booked_arr // 3600) % 24), PlatformRow(s.crs, (s.booked_arr // 3600) % 24))
        r.stays += 1
        if s.over >= OVERSTAY:
            r.overstays += 1
            r.over_minutes += s.over / 60.0
    for h in held:
        s = h.then
        r = rows.setdefault((s.crs, (s.booked_arr // 3600) % 24), PlatformRow(s.crs, (s.booked_arr // 3600) % 24))
        r.held += 1
        r.held_minutes += h.minutes
        r.platforms[s.plat] = r.platforms.get(s.plat, 0.0) + h.minutes
    return sorted(rows.values(), key=lambda r: (-r.held_minutes, -r.over_minutes, r.crs, r.hour))


@dataclass
class PlatformRisk:
    """A new plan's booked platform reoccupation shorter than the first train usually overstays."""
    part: str
    crs: str
    plat: str
    first: Any
    then: Any
    gap: int                    # seconds booked between the first leaving and the next arriving
    usual_over: int             # the first's matched train's overstay there, three days in four
    days: int
    leave: int = 0              # the first's booked departure (its unit's, when it ends there)
    arrive: int = 0             # the next's booked arrival


def platform_risks(new_parts: Sequence[Any], new_links: Sequence[Link], matched: Dict[str, Any],
                   all_stays: Sequence[Stay]) -> List[PlatformRisk]:
    from rstools.statspack.loadings import tiploc_crs
    tips = tiploc_crs()
    over: Dict[Tuple[str, str], List[int]] = defaultdict(list)
    for s in all_stays:
        over[(s.train.key, s.crs)].append(s.over)
    turns = {(x.inbound.key, place(x.loc)): x for x in new_links}
    out: List[PlatformRisk] = []
    for part in new_parts:
        booked: Dict[Tuple[str, str, int], List[Tuple[int, int, Any]]] = defaultdict(list)
        for t in part.trains:
            calls = _calls(t)
            for n, c in enumerate(calls):
                crs = tips.get(c.loc, "")
                if not crs or not c.plat or c.arr is None or n == 0:
                    continue
                dep = c.dep
                if n == len(calls) - 1:
                    link = turns.get((t.key, place(c.loc)))
                    dep = link.dep if link is not None else None
                if dep is None:
                    continue
                for wd in t.weekdays:
                    booked[(crs, _norm_plat(c.plat), wd)].append((c.arr, dep, t))
        seen: Set[Tuple[str, str, str, str]] = set()
        for (crs, plat, _wd), group in booked.items():
            group.sort(key=lambda x: x[0])
            for (_a1, d1, t1), (a2, _d2, t2) in zip(group, group[1:]):
                k = (crs, plat, t1.key, t2.key)
                if k in seen:
                    continue
                seen.add(k)
                src = matched.get(t1.key)
                got = over.get((src.key, crs), []) if src is not None else []
                usual = percentile(got, 0.75)
                if usual is None or len(got) < LEAST_DAYS:
                    continue
                if usual >= OVERSTAY and a2 - d1 < usual + 60:
                    out.append(PlatformRisk(part.label, crs, plat, t1, t2, a2 - d1, int(usual), len(got), d1, a2))
    return sorted(out, key=lambda r: (r.gap - r.usual_over, r.part, r.crs))


# ------------------------------------------------------------------------------------------------------ replay
NOT_LISTED_WALK = "Compendium's allowance for a walk not listed"


@dataclass
class CrewLink:
    """A crew relief from the crew prints: leaves train a at a place, joins train b."""
    turn: str
    a: Any
    leave_loc: str
    leave: int
    b: Any
    join: int
    least: int                  # walking time, seconds
    weekdays: Set[int]
    walk_from: str = "Same place"       # or 'Walking times', NOT_LISTED_WALK, the turn's own journey ('Taxi, 15 min')
    #                                     or that no walk is listed between the two


def crew_links(parts: Sequence[Any], where: Optional[str] = None) -> Tuple[List[CrewLink], int]:
    """The crew reliefs between the plan's trains (the crew_work list from the crew prints: each turn's trains in
    order), matched by headcode and the time a train is joined or left there (within 5 minutes); (links, rows of
    turns read). The least time is that of the turn's own journey (PASS, a taxi) where it shows one, else the walk:
    between two places, or two platforms of a station, the walking times' (for platforms they do not list, what the
    compendium allows)."""
    from rstools.crew import compendium
    from rstools.days import days_of_code
    try:
        lists = compendium.load(os.path.join(where, compendium.FOLDER) if where else None)
    except OSError:
        return [], 0
    from rstools.crew import travel, turnsplits
    from rstools.crew.reliefs import connections, only_worked, stretches
    from rstools.crewstands import SAME_PLACE, Walks, called_at
    from rstools.network import places as PL, stations as ST
    rows = only_worked(lists.get("crew_work", []))
    # (the walking times name their places: looked up by TIPLOC, no walk was ever found)
    walks = Walks(lists.get("walking", []), lists.get("sign_on", []), ST.load(), (), lists.get("relief_points", []),
                  called_at(parts))
    names = {tiploc: p.name for tiploc, p in PL.load().items()}
    known: Dict[Tuple[str, str, str, str], Optional[float]] = {}

    def walk_between(a: str, plat_a: str, b: str, plat_b: str) -> Optional[float]:
        key = (a, plat_a, b, plat_b)
        if key not in known:
            known[key] = walks.across(*key, names)
        return known[key]
    def way(t1: str, plat_a: str, t2: str, plat_b: str) -> Tuple[Optional[float], str]:
        """(minutes, where they come from) between the two trains' platforms."""
        if place(t1) != place(t2):
            walk = walk_between(t1, plat_a, t2, plat_b)
            return walk, "Walking times" if walk is not None else "No walk listed"
        if not plat_a or not plat_b or walks.between(t2, plat_a, plat_b)[1] == SAME_PLACE:
            return 0, "Same place"
        walk = walks.listed(t2, plat_a, plat_b)
        if walk is not None:
            return walk, "Walking times"
        walk = walks.allowance(t2, plat_a, plat_b)
        return walk, "No walk listed" if walk is None else NOT_LISTED_WALK
    trains: Dict[str, List[Any]] = defaultdict(list)
    for part in parts:
        for t in part.trains:
            trains[t.headcode].append(t)
    from rstools import clock as CK

    def find(head: str, tip: str, when: Optional[int], wds: Set[int], leaving: bool):
        if when is None:
            return None, "", 0
        for t in trains.get(head.upper()[:4], ()):
            if wds and not wds & set(t.weekdays):
                continue
            for c in _calls(t):
                at = (c.arr if c.arr is not None else c.dep) if leaving else (c.dep if c.dep is not None else c.arr)
                if place(c.loc) == place(tip) and at is not None and abs(at % DAY - when % DAY) <= 300:
                    return t, str(c.plat or ""), at
        return None, "", 0
    by_turn: Dict[Tuple[str, ...], List[dict]] = defaultdict(list)     # (each version of a turn: its days and dates)
    which = ("Print", "Depot", "Turn", "Days", "From", "To")
    for r in rows:
        by_turn[tuple(r.get(k, "") for k in which)].append(r)
    kept = {tuple(r.get(k, "") for k in which): r for r in lists.get("crew_turns", [])}
    out: List[CrewLink] = []
    for key, rs in by_turn.items():
        _p, depot, turn, days, _from, _to = key
        v = turnsplits.version_of(kept[key]) if key in kept else None
        if v is not None and [v.steps[i].train for i, _j in stretches(v)] != [r.get("Train", "") for r in rs]:
            v = None                                # (rows a planner changed: not known to be these lines)
        try:
            wds = set(days_of_code(days)) if days else set()
        except (ValueError, KeyError):
            wds = set()
        for i, j in connections(rs):
            r1, r2 = rs[i], rs[j]
            leave, join = CK.work_secs(r1.get("Leaves at", "")), CK.work_secs(r2.get("Joins at", ""))
            t1, t2 = (r1.get("Leaves TIPLOC") or "").strip(), (r2.get("Joins TIPLOC") or "").strip()
            a, plat_a, left_at = find(r1.get("Train", ""), t1, leave, wds, True)
            b, plat_b, joined_at = find(r2.get("Train", ""), t2, join, wds, False)
            if a is None or b is None or a is b or leave is None or join is None:
                continue
            # (5.0.75) The link is timed on the trains' own clocks, which real running is measured on: a turn's clock
            # runs on from its sign-on, so after midnight it was a day out from a train that left before midnight
            # (every such changeover read as a day too late). Where the two trains are of different dates (the train
            # joined starts after midnight), one day's running cannot measure the pair: left out.
            if abs((joined_at - left_at) - (join - leave)) > 600:
                continue
            leave, join = left_at, joined_at
            own = travel.journey(v, i, j) if v is not None else None
            walk, how = way(t1.upper(), plat_a, t2.upper(), plat_b) if own is None else (own.needs / 60, own.text)
            out.append(CrewLink(f"{depot} {turn}".strip(), a, t1, leave, b, join, int(round((walk or 0) * 60)),
                                (wds or set(a.weekdays)) & set(a.weekdays) & set(b.weekdays), how))
    return out, len(rows)


def changeover_links(crews: Sequence[CrewLink]) -> List[Link]:
    """The crew's changeovers as links to measure like turnarounds: the train left (inbound) and the train joined
    (outbound) at the place, the walk or journey between them as the least time, one row a pair (its
    turns joined, with the longest least time where they differ)."""
    out: Dict[Tuple[str, str, str], Link] = {}
    for c in crews:
        if c.join < c.leave:                    # (the next day's train, or not a changeover)
            continue
        k = (c.a.key, c.b.key, place(c.leave_loc))
        link = out.get(k)
        if link is not None:
            link.weekdays |= c.weekdays
            if c.turn not in link.units:
                link.units += (c.turn,)
            if c.least > link.least:
                link.least, link.least_from = c.least, c.walk_from
            continue
        same = c.a.key == c.b.key
        kind = "Same train" if same else "Changeover"
        out[k] = Link("", c.leave_loc, c.a, c.b, c.leave, c.join, kind, (c.turn,), (), set(c.weekdays), c.least,
                      c.walk_from)
    return sorted((x for x in out.values() if x.kind != "Same train"),
                  key=lambda x: (x.arr, x.inbound.headcode, x.outbound.headcode))


def mark_after_tight(crews: Sequence[Link], units: Sequence[Link]) -> None:
    """Mark each changeover whose incoming train follows a unit turnaround too late on TIGHT_OFTEN of its days or more
    (`after`: where)."""
    tight: Dict[str, Link] = {}
    for u in units:
        if u.samples and len(u.samples) >= LEAST_DAYS and (u.fail_share or 0) >= TIGHT_OFTEN:
            tight.setdefault(u.outbound.key, u)
    for c in crews:
        hit = tight.get(c.inbound.key)
        if hit is not None:
            c.after = hit.loc


def _refs(day) -> List[Tuple[str, int, int]]:
    """A run's recorded points as (place, actual, booked: working, else public) in order."""
    out = []
    for p in day.points:
        ref = p.working if p.working is not None else p.booked
        if p.actual is not None and ref is not None:
            out.append((place(p.loc), int(p.actual), int(ref)))
    return out


@dataclass
class Incidents:
    """A run's estimated first-cause delays: at its start, and lost on each section into a place."""
    start: int = 0
    lost: Dict[Tuple[str, str], int] = field(default_factory=dict)      # (from place, to place) -> seconds
    at: Dict[str, int] = field(default_factory=dict)                    # to place -> seconds (any section)
    capped: int = 0


def recovery(runs: Runs) -> Dict[Tuple[str, str], int]:
    """Each section's recovery: how much faster than booked the fastest quarter of runs over it went (seconds)."""
    got: Dict[Tuple[str, str], List[int]] = defaultdict(list)
    for d in runs.by.values():
        if d.date in runs.disrupted:
            continue
        pts = _refs(d)
        for (p1, a1, r1), (p2, a2, r2) in zip(pts, pts[1:]):
            got[(p1, p2)].append((a2 - a1) - (r2 - r1))
    out = {}
    for k, v in got.items():
        if len(v) >= LEAST_DAYS:
            low = percentile(v, RECOVERY_SHARE)
            out[k] = max(0, -int(low or 0))
    return out


def incidents(day, explained_start: int) -> Incidents:
    """A run's estimated first-cause delays: the late start less what the inward unit or crew explains, and the
    minutes lost on each section (more than booked), each capped at CAP."""
    out = Incidents()
    pts = _refs(day)
    if not pts:
        return out
    start = max(0, pts[0][1] - pts[0][2] - explained_start)
    out.start = min(start, CAP)
    out.capped += start > CAP
    for (p1, a1, r1), (p2, a2, r2) in zip(pts, pts[1:]):
        loss = (a2 - a1) - (r2 - r1)
        if loss > 0:
            out.capped += loss > CAP
            loss = min(loss, CAP)
            out.lost[(p1, p2)] = loss
            out.at[p2] = out.at.get(p2, 0) + loss
    return out


@dataclass
class Replayed:
    """One train's replay on one day."""
    train: Any
    date: _dt.date
    late: int                   # at its last place, seconds
    start: int                  # at its start
    from_unit: int = 0          # the start delay the inward unit passed on
    from_crew: int = 0
    real: Optional[int] = None  # how late it really was there (the plan that ran's own replay only)


@dataclass
class ReplayResult:
    label: str                  # the plan's part
    runs: List[Replayed] = field(default_factory=list)
    passed: Dict[Tuple[str, str, str, int, int], float] = field(default_factory=dict)   # link -> minutes passed on
    crew_passed: Dict[str, float] = field(default_factory=dict)                 # 'turn: a > b' -> minutes
    unmatched: int = 0
    days: int = 0


def _route(t, timing: Set[str]) -> List[Tuple[str, int]]:
    """A train's places that real running records (TRUST's timing points), with its booked working time there."""
    out: List[Tuple[str, int]] = []
    for c in _calls(t):
        p = place(c.loc)
        when = c.arr if c.arr is not None else c.dep
        if p in timing and when is not None and (not out or out[-1][0] != p):
            out.append((p, when))
    if not out and t.stops:
        out = [(place(t.origin), t.dep), (place(t.dest), t.arr)]
    return out


def replay(parts: Sequence[Any], links: Sequence[Link], crews: Sequence[CrewLink], runs: Runs,
           source: Dict[str, Any], rec: Dict[Tuple[str, str], int], own: bool,
           stop: Callable[[], bool] = lambda: False) -> List[ReplayResult]:
    """Replay the ordinary days' estimated first-cause delays on each part of a plan. `source`: each train's train
    in the plan that ran (itself when `own`), whose run that day gives the delays; trains with none take only what
    others pass on."""
    timing: Set[str] = set()
    for d in runs.by.values():
        timing.update(p for p, _a, _r in _refs(d))
    by_out: Dict[str, List[Link]] = defaultdict(list)
    for x in links:
        by_out[x.outbound.key].append(x)
    crew_out: Dict[str, List[CrewLink]] = defaultdict(list)
    for c in crews:
        crew_out[c.b.key].append(c)
    # the plan that ran's own late starts explained by its unit links (for the incidents)
    own_links: Dict[str, List[Link]] = defaultdict(list)
    for x in links if own else ():
        own_links[x.outbound.key].append(x)
    results = []
    for part in parts:
        res = ReplayResult(part.label)
        res.unmatched = sum(1 for t in part.trains if t.key not in source)
        routes = {t.key: _route(t, timing) for t in part.trains}
        for d in runs.ordinary:
            if stop():                  # (a part-finished replay would read as a whole one)
                raise RobustError("Stopped.")
            wd = d.weekday()
            todays = [t for t in part.trains if wd in t.weekdays and (not own or t.runs_on(d))]
            if not todays:
                continue
            res.days += 1
            todays.sort(key=lambda t: (t.dep, t.key))
            at_end: Dict[str, Tuple[List[Tuple[str, int]], List[int]]] = {}
            for t in todays:
                src = source.get(t.key)
                run = runs.day(src, d) if src is not None else None
                explained = 0
                if run is not None and own:
                    for x in own_links.get(t.key, ()):
                        got = arrival_at(runs.day(x.inbound, d), x.loc)
                        if got is not None:
                            explained = max(explained, got + x.least - x.dep)
                inc = incidents(run, max(0, explained)) if run is not None else Incidents()
                start = inc.start
                from_unit = from_crew = 0
                for x in by_out.get(t.key, ()):
                    if wd not in x.weekdays or x.inbound.key not in at_end:
                        continue
                    late_in = _late_at(at_end[x.inbound.key], x.loc)
                    knock = max(0, x.arr + late_in + x.least - x.dep)
                    if knock > from_unit:
                        from_unit = knock
                    if knock:
                        res.passed[x.timed] = res.passed.get(x.timed, 0.0) + knock / 60.0
                for c in crew_out.get(t.key, ()):
                    if wd not in c.weekdays or c.a.key not in at_end:
                        continue
                    late_in = _late_at(at_end[c.a.key], c.leave_loc)
                    knock = max(0, c.leave + late_in + c.least - c.join)
                    from_crew = max(from_crew, knock)
                    if knock:
                        name = f"{c.turn}: {c.a.headcode} to {c.b.headcode}"
                        res.crew_passed[name] = res.crew_passed.get(name, 0.0) + knock / 60.0
                late = max(start, from_unit, from_crew)
                route = routes[t.key]
                lates = [late]
                for (p1, _w1), (p2, _w2) in zip(route, route[1:]):
                    lost = inc.lost.get((p1, p2), inc.at.get(p2, 0))    # (5.0.75: also on the plan that ran, where
                    #                                     a run with a report missing lost its section's delay)
                    back = rec.get((p1, p2), 0) if late > 0 else 0
                    late = max(0, late + lost - back)
                    lates.append(late)
                at_end[t.key] = (route, lates)
                real = None
                if own and run is not None:
                    pts = _refs(run)
                    if pts and route and pts[-1][0] == route[-1][0]:
                        real = pts[-1][1] - pts[-1][2]
                res.runs.append(Replayed(t, d, late, lates[0], from_unit, from_crew, real))
        results.append(res)
    return results


def _late_at(route_lates: Tuple[List[Tuple[str, int]], List[int]], loc: str) -> int:
    """How late a replayed train was at a place (its last recorded place at or before it on its route)."""
    route, lates = route_lates
    key = place(loc)
    for (p, _w), late in zip(reversed(route), reversed(lates)):
        if p == key:
            return late
    return lates[-1] if lates else 0


@dataclass
class Accuracy:
    pairs: int
    within3: Optional[float]
    median_off: Optional[float]     # minutes
    real_mean: Optional[float]
    replay_mean: Optional[float]


def accuracy(results: Sequence[ReplayResult]) -> Accuracy:
    pairs = [(r.late, r.real) for res in results for r in res.runs if r.real is not None]
    if not pairs:
        return Accuracy(0, None, None, None, None)
    offs = [abs(a - max(0, b)) for a, b in pairs]
    return Accuracy(len(pairs), sum(1 for o in offs if o < 180) / len(offs), (percentile(offs, 0.5) or 0) / 60.0,
                    sum(max(0, b) for _a, b in pairs) / len(pairs) / 60.0, sum(a for a, _b in pairs) / len(pairs)
                    / 60.0)


# ------------------------------------------------------------------------------------------------------ the check
@dataclass
class Report:
    query: Query
    dates: Tuple[_dt.date, _dt.date]
    names: Callable[[str], str]
    parts: List[Any]
    new_parts: List[Any]
    runs: Runs
    links: List[Link] = field(default_factory=list)
    compared: List[Compared] = field(default_factory=list)
    connections: List[Connection] = field(default_factory=list)
    stations: List[Interchange] = field(default_factory=list)
    stays: List[Stay] = field(default_factory=list)
    held: List[Held] = field(default_factory=list)
    platforms: List[PlatformRow] = field(default_factory=list)
    risks: List[PlatformRisk] = field(default_factory=list)
    own: List[ReplayResult] = field(default_factory=list)
    new: List[ReplayResult] = field(default_factory=list)
    fit: Optional[Accuracy] = None
    all_links: List[Link] = field(default_factory=list)        # the timetable that ran's unit links (the replay)
    new_links: List[Link] = field(default_factory=list)
    crews: int = 0
    crew_rows: int = 0
    capped: int = 0
    notes: List[str] = field(default_factory=list)


def turn_notes(margins, links: Sequence[Link], name: Callable[[str], str]) -> List[str]:
    """What the report says about the minimum turnarounds it used."""
    tpr = sorted({name(x.loc) for x in links if x.least_from == "TPR"})
    assumed = sorted({name(x.loc) for x in links if x.kind == "Turnaround" and x.least_from == "Assumed"})
    out = []
    if not margins.tprs and not margins.stations:
        out.append("No Timetable Planning Rules were given, so every turnaround's minimum is "
                   f"{margins_default() // 60} minutes (assumed, not the TPRs' figure).")
    else:
        if tpr:
            out.append(f"Minimum turnarounds from the TPRs at {plural(len(tpr), 'place')}.")
        if margins.used_metro:
            from rstools.crowding import METRO_NOTE
            out += [f"At {name(loc)} the TPR's suburban turnaround ({m:g} minutes) is used between two Southern Metro "
                    "trains, and its main line one for every other train."
                    for loc, m in sorted(margins.used_metro.items())] + [METRO_NOTE]
        if assumed:
            shown = ", ".join(assumed[:10]) + (f" and {len(assumed) - 10} more" if len(assumed) > 10 else "")
            out.append(f"Minimum turnarounds of {margins_default() // 60} minutes (assumed) where the TPRs give "
                       f"none for the train: {shown}.")
    if any(x.kind == "Onward" for x in links):
        out.append(f"A unit going on without turning back needs {ONWARD // 60} minute (assumed), or the "
                   "compendium's attach or detach time where its formation changes.")
    return out


def margins_default() -> int:
    from rstools.crowding import TURN_ROUND
    return TURN_ROUND


def run_check(q: Query, key: str = "", log: Log = lambda m: None, progress: Progress = lambda f, m: None,
              stop: Callable[[], bool] = lambda: False, opener=None, where: Optional[str] = None,
              today: Optional[_dt.date] = None, cache: Optional[str] = "") -> Report:
    from rstools.crowding import CrowdingError, _compendium, read_plan, tpr_margins
    from rstools.livefeed import delays as DL
    from rstools.statspack.fleet import FleetTable
    problem = check_query(q)
    if problem:
        raise RobustError(problem)
    if q.source in ("hsp", "both") and not key:
        raise RobustError("Add your Rail Data Marketplace key for HSP in Settings > Accounts and keys, or choose "
                          "Live records only.")
    progress(0.02, "Reading the timetable...")
    try:
        parts, name, _x = read_plan(q.xmls, q.weekdays, q.operators, log)
        new_parts = read_plan(q.new_xmls, q.weekdays, q.operators, log)[0] if q.new_xmls else []
    except CrowdingError as exc:
        raise RobustError(str(exc)) from None
    trains = [t for p in parts for t in p.trains]
    if not trains:
        raise RobustError("The XML has no passenger trains on the days chosen.")
    d1, d2 = q.dates or default_dates(q.check, today)
    dates = DL.dates_in(d1, d2, q.weekdays)
    fleet = FleetTable.load()
    attach, _turns = _compendium(where)
    margins = tpr_margins(q.tprs, {s.loc for p in parts + new_parts for t in p.trains for s in t.stops}, name, log)
    links = unit_links(parts, margins, fleet, attach)
    new_links = unit_links(new_parts, margins, fleet, attach) if new_parts else []
    stations = interchanges(where, log) if q.check == "connections" else []
    conns = booked_connections(parts, stations) if stations else []
    hsp_trains: Optional[List[Any]] = None
    notes: List[str] = []
    crew_found: List[Link] = []
    if q.check == "crew":
        crews, crew_rows = crew_links(parts, where)
        if not crew_rows:
            raise RobustError("No crew prints have been read: read them under Settings > Crew rules > Read crew "
                              "prints... first.")
        crew_found = changeover_links(crews)
    if q.source in ("hsp", "both"):
        if q.check == "crew":
            tight = sorted(crew_found, key=lambda x: (x.gap - x.least, x.arr))[:HSP_MOST]
            pairs = [(x.inbound, x.outbound) for x in tight]
            what = "crew changeover"
        elif q.check == "turnarounds":
            tight = sorted(links, key=lambda x: (x.gap - x.least, x.arr))[:HSP_MOST]
            pairs = [(x.inbound, x.outbound) for x in tight]
            what = "turnaround"
        else:
            near = sorted(conns, key=lambda c: (c.gap - c.station.mct, c.arr))[:HSP_MOST]
            pairs = [(c.a, c.b) for c in near]
            what = "connection"
        hsp_trains = [t for pair in pairs for t in pair]
        notes.append(f"HSP was asked about the trains of the {plural(len(pairs), 'tightest ' + what)} only (the "
                     "least time to spare as booked).")
    runs = read_runs(trains, q, dates, key, progress, log, stop, opener, cache, hsp_trains)
    rep = Report(q, (d1, d2), name, parts, new_parts, runs, stations=stations)
    rep.notes += runs.notes + notes
    if not runs.by:
        rep.notes.append(f"No real running was found between {d1:%d/%m/%Y} and {d2:%d/%m/%Y} for the XML's trains: "
                         "check the dates fall in the XML's and that Live was on (or HSP chosen) then.")
    progress(0.6, "Checking the plan...")
    measure_links(links, runs)
    rep.all_links, rep.new_links = links, new_links
    ran = [t for t in trains if any(t.runs_on(d) for d in dates)]
    matched = match_trains([t for p in new_parts for t in p.trains], ran) if new_parts else {}
    if q.check == "turnarounds":
        rep.links = links
        if new_parts:
            rep.compared = compare_links(links, new_links, matched, runs)
        rep.notes += turn_notes(margins, links + new_links, name)
    elif q.check == "crew":
        measure_links(crew_found, runs)
        mark_after_tight(crew_found, links)
        rep.links, rep.crew_rows, rep.crews = crew_found, crew_rows, len(crew_found)
        if new_parts:
            new_crews, _n = crew_links(new_parts, where)
            rep.compared = compare_links(crew_found, changeover_links(new_crews), matched, runs)
    elif q.check == "connections":
        rep.connections = conns
        measure_connections(conns, runs)
        if new_parts:
            rep.compared = compare_connections(conns, booked_connections(new_parts, stations), matched, runs)
    elif q.check == "platforms":
        rep.stays = stays(parts, links, runs)
        rep.held = held_outside(rep.stays)
        rep.platforms = platform_rows(rep.stays, rep.held)
        if new_parts:
            rep.risks = platform_risks(new_parts, new_links, matched, rep.stays)
    else:
        crews, rep.crew_rows = crew_links(parts, where)
        rec = recovery(runs)
        rep.own = replay(parts, links, crews, runs, {t.key: t for t in trains}, rec, True, stop)
        rep.fit = accuracy(rep.own)
        rep.crews = len(crews)
        rep.capped = sum(incidents(d, 0).capped for d in runs.by.values() if d.date not in runs.disrupted)
        if new_parts:
            new_crews, _n = crew_links(new_parts, where)
            rep.new = replay(new_parts, new_links, new_crews, runs, matched, rec, False, stop)
        rep.notes += turn_notes(margins, links + new_links, name)
    return rep
