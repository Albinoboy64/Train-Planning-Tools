"""Where trains wait at signals (A18 of the features plan, 5.0.56), from the train describer recordings Live trains
keeps on this PC: the track map's Reports menu and the signal-waits command save it.

A train is in a berth from the step into it to the step out of it, and the berth's signal is the one ahead of it. Each
berth has a usual time (the quickest quarter of its trains take no longer); a train that took a minute or more over it
is counted as held. A recording does not say why: the aspect of most signals is not known (few signalling bits are
learned), so a wait is told from the time alone.

That is only sound where nothing but the signal holds a train, so a berth is used only when its signal and those
before it are placed (tps.BerthSignals) and no station is between them: in a berth with a platform a wait cannot be
told from the stop. How many berths of each area that leaves is on the Coverage tab. Only signals on the routes the
chosen XML's trains run over are listed. The recordings say nothing of regular waits until there are enough days: the
report says how many it is made from, and warns below ENOUGH_DAYS."""
from __future__ import annotations

import datetime as _dt
import math
import os
from array import array
from collections import Counter
from dataclasses import dataclass, field
from typing import Callable, Dict, Iterable, List, Optional, Sequence, Set, Tuple

from rstools.livefeed.recording import Message
from rstools.naming import plural
from rstools.timetable.tprcheck import _DEPOT

TABS = ("Signals", "By Hour", "Trains Held", "Coverage", "Notes")
HELD = 60.0                     # seconds over the berth's usual time a train is counted as held from
MOST = 1800.0                   # seconds over which a train is taken to be put away there, or its step out missed
LEAST_TRAINS = 10               # trains through a berth before its usual time is worked out
LEAST_HELD = 3                  # trains held before a signal is listed
GAP = 60.0                      # seconds with no message from any area: the recording stopped, trains then not timed
ENOUGH_DAYS = 10                # days of recordings before a wait can be called regular (two working weeks)
ON_ROUTE = 60.0                 # metres: a signal this near a route's line is on it
STATION_REACH = 130.0           # metres: a station this near the straight line between two signals is between them
NONE_KEPT = ("No train describer recordings are kept on this PC yet. They are kept while Live trains is on: leave it "
             "on for some days, then run this again.")
NO_SMART = ("Network Rail's list of berths is not on this PC yet. Switch Live trains on: it fetches the list, then run "
            "this again.")

Key = Tuple[str, str]           # (area, berth)
Spot = Tuple[float, float]


class WaitsError(Exception):
    """A plain-words reason the report could not be made."""


@dataclass
class Stays:
    """The trains timed through one berth."""
    at: array = field(default_factory=lambda: array("q"))           # when each stepped in (ms since 1970)
    secs: array = field(default_factory=lambda: array("f"))         # how long it was there
    trains: List[str] = field(default_factory=list)                 # its headcode
    before: Counter = field(default_factory=Counter)                # the berths trains step in from


@dataclass
class Heard:
    stays: Dict[Key, Stays] = field(default_factory=dict)
    hours: Dict[_dt.date, Set[int]] = field(default_factory=dict)   # each day's hours recorded (UK time)
    secs: Dict[_dt.date, float] = field(default_factory=dict)       # each day's seconds recorded


def uk(ms: float) -> _dt.datetime:
    """A recording's time as the clock in Britain shows it."""
    from rstools.livefeed.model import summer_time
    t = ms / 1000.0 + (3600 if summer_time(ms / 1000.0) else 0)
    return _dt.datetime(1970, 1, 1) + _dt.timedelta(seconds=t)


def hear(messages: Iterable[Message], wanted: Callable[[str, str], bool],
         days: Callable[[_dt.date], bool] = lambda d: True) -> Heard:
    """How long each train was in each berth wanted, on the days asked for."""
    got = Heard()
    here: Dict[Key, Tuple[str, int]] = {}
    keep: Dict[Key, bool] = {}
    last = 0
    hour_of = -1
    when = _dt.datetime(1970, 1, 1)
    chosen = False
    for ms, area, kind, a, b, code in messages:
        if ms - last > GAP * 1000 or ms < last - GAP * 1000:        # (Live was off: where trains were is not known)
            here.clear()
        elif chosen and ms > last:
            got.secs[when.date()] = got.secs.get(when.date(), 0.0) + (ms - last) / 1000.0
        last = max(last, ms) if ms > last - GAP * 1000 else ms
        if ms // 3600000 != hour_of:
            hour_of = ms // 3600000
            when = uk(ms)
            chosen = days(when.date())
            if chosen:
                got.hours.setdefault(when.date(), set()).add(when.hour)
        if kind == "CC":                                            # (put in by hand: when it came is not known)
            here.pop((area, b), None)
        elif kind in ("CA", "CB"):
            key = (area, a)
            was = here.pop(key, None)
            if kind == "CB":
                continue
            if was is not None and was[0] == code and chosen:
                s = got.stays.get(key)
                if s is None:
                    s = got.stays[key] = Stays()
                s.at.append(was[1])
                s.secs.append((ms - was[1]) / 1000.0)
                s.trains.append(code)
            to = (area, b)
            if to not in keep:
                keep[to] = wanted(area, b)
            if keep[to]:
                here[to] = (code, ms)
                if chosen:
                    s = got.stays.get(to)
                    if s is None:
                        s = got.stays[to] = Stays()
                    s.before[a] += 1
    return got


# ------------------------------------------------------------------------------------------- where the signals are
class Railway:
    """Where berths' signals are, on which route and whether a station is between two of them."""

    def __init__(self, ref, legs: Dict[str, List[Tuple[float, float]]], named: Dict[str, str], where) -> None:
        from rstools.livefeed import position
        from rstools.network import stations
        made = position.berth_signals(ref)
        if made is None:
            raise WaitsError(NO_SMART)
        self.signals, self.legs, self.where = made, legs, where
        self.platforms = {(area, x) for (area, a, b), (_s, plat) in ref.steps.items() if plat for x in (a, b) if x}
        self.cells: Dict[Tuple[int, int], List[Spot]] = {}
        self.on_route: Dict[str, List[float]] = {}                  # each route's stations' miles
        for _name, e, n in stations.load().values():
            self.cells.setdefault((int(e // 1000), int(n // 1000)), []).append((e, n))
            for elr, miles, _d in where.miles.at(e, n):
                self.on_route.setdefault(elr, []).append(miles)
        self.names: List[Tuple[float, float, str]] = []
        for tip, name in named.items():
            at = where.spot(tip)
            if at is not None and not _DEPOT.search(name) and "signal" not in name.lower():
                self.names.append((at[0], at[1], name))
        self.ways: Dict[Key, Counter] = {}                          # which way SMART says trains step through a berth
        for (area, a, b), side in ref.ways.items():
            for x in (a, b):
                self.ways.setdefault((area, x), Counter())[side.capitalize()] += 1
        self._at: Dict[Key, Optional[Tuple[str, Spot, Dict[str, float]]]] = {}

    def way(self, area: str, berth: str, elr: str) -> str:
        """'Up' or 'Down': the way trains pass a berth's signal on a route, as SMART lists the berth, else by the
        route's mileage ('' where it is not known)."""
        said = self.ways.get((area, berth))
        if said and len(said) == 1:
            return next(iter(said))
        sg, falls = self.signals.find(area, berth), self.where.up_falls(elr)
        if sg is None or not sg.of or falls is None:
            return ""
        turn = math.radians(sg.heading)
        on = [dict((e, m) for e, m, _d in self.where.miles.at(sg.east + k * math.cos(turn), sg.north + k * math.sin(
            turn), 2 * ON_ROUTE)).get(elr) for k in (-100.0, 100.0)]
        if on[0] is None or on[1] is None or on[0] == on[1]:
            return ""
        return "Up" if (on[1] < on[0]) == falls else "Down"

    def at(self, area: str, berth: str) -> Optional[Tuple[str, Spot, Dict[str, float]]]:
        """(the berth's signal, where it is, its miles on each route there), or None when it is not placed."""
        key = (area, berth)
        if key not in self._at:
            sg = self.signals.find(area, berth)
            self._at[key] = None if sg is None else (
                sg.name, (sg.east, sg.north), {e: m for e, m, _d in self.where.miles.at(sg.east, sg.north, ON_ROUTE)})
        return self._at[key]

    def on_the_way(self, area: str, berth: str) -> bool:
        """Whether a berth's signal is on a route the timetable's trains run over (one not placed: False)."""
        got = self.at(area, berth)
        return got is not None and any(lo <= miles <= hi for elr, miles in got[2].items()
                                       for lo, hi in self.legs.get(elr, ()))

    def station_between(self, a: Tuple[str, Spot, Dict[str, float]], b: Tuple[str, Spot, Dict[str, float]]) -> bool:
        """Whether a station is between two signals: by the mileage of a route both are on, or near the straight
        line between them."""
        for elr in a[2].keys() & b[2].keys():
            lo, hi = sorted((a[2][elr], b[2][elr]))
            if any(lo - 0.05 <= m <= hi + 0.05 for m in self.on_route.get(elr, ())):
                return True
        (ax, ay), (bx, by) = a[1], b[1]
        dx, dy = bx - ax, by - ay
        far = dx * dx + dy * dy
        if far > 15000.0 ** 2:                                      # (not neighbours: one is placed wrongly)
            return True
        for i in range(int(min(ax, bx) // 1000) - 1, int(max(ax, bx) // 1000) + 2):
            for j in range(int(min(ay, by) // 1000) - 1, int(max(ay, by) // 1000) + 2):
                for e, n in self.cells.get((i, j), ()):
                    t = max(0.0, min(1.0, ((e - ax) * dx + (n - ay) * dy) / far)) if far else 0.0
                    if math.hypot(e - ax - dx * t, n - ay - dy * t) < STATION_REACH:
                        return True
        return False

    def near(self, spot: Spot) -> str:
        """The timetable's location nearest a signal."""
        return min(self.names, key=lambda x: math.hypot(x[0] - spot[0], x[1] - spot[1]))[2] if self.names else ""


# --------------------------------------------------------------------------------------------------- the waits
@dataclass
class Wait:
    area: str
    berth: str
    signal: str
    near: str
    route: str                  # 'VTB1 9m 64ch', and Up or Down where known
    way: str
    trains: int
    usual: float                # seconds
    held: List[Tuple[int, float, str]]          # (when it stepped in, ms; seconds over the usual; headcode)
    by_hour: Dict[int, int]                     # trains through it by hour of the day

    @property
    def minutes(self) -> float:
        return sum(x[1] for x in self.held) / 60.0

    def days_by_hour(self) -> Dict[int, Set[_dt.date]]:
        out: Dict[int, Set[_dt.date]] = {}
        for ms, _over, _code in self.held:
            t = uk(ms)
            out.setdefault(t.hour, set()).add(t.date())
        return out


USED, STATION, UNPLACED, FEW = "used", "station", "unplaced", "few"


def waits(heard: Heard, rail: Railway) -> Tuple[List[Wait], Dict[str, Counter]]:
    """(the signals trains were held at, the most minutes first; each area's berths by whether they could be used)."""
    out: List[Wait] = []
    cover: Dict[str, Counter] = {}
    for (area, berth), s in sorted(heard.stays.items()):
        count = cover.setdefault(area, Counter())
        if len(s.secs) < LEAST_TRAINS:
            count[FEW] += 1
            continue
        here = rail.at(area, berth)
        before = [rail.at(area, x) for x, n in s.before.items() if n >= LEAST_HELD]
        placed = [x for x in before if x is not None]
        if here is None or not before or len(placed) < len(before):
            count[UNPLACED] += 1
            continue
        if (area, berth) in rail.platforms or any(rail.station_between(x, here) for x in placed):
            count[STATION] += 1
            continue
        count[USED] += 1
        usual = sorted(s.secs)[len(s.secs) // 4]
        held = [(at, secs - usual, code) for at, secs, code in zip(s.at, s.secs, s.trains)
                if HELD <= secs - usual and secs <= MOST]
        if len(held) < LEAST_HELD:
            continue
        elr = next((e for e in here[2] if any(e in x[2] for x in placed)), next(iter(here[2]), ""))
        from rstools.network.mileage import miles_chains
        out.append(Wait(area, berth, here[0], rail.near(here[1]), f"{elr} {miles_chains(here[2][elr])}" if elr else "",
                        rail.way(area, berth, elr), len(s.secs), usual, held,
                        dict(Counter(uk(ms).hour for ms in s.at))))
    out.sort(key=lambda w: (-w.minutes, -w.trains, w.area, w.berth))
    once: Dict[Tuple[str, str], Wait] = {}          # (two areas that overlap both tell of the same trains)
    for w in out:
        once.setdefault((w.signal, w.route), w)
    return list(once.values()), cover


# ------------------------------------------------------------------------------------------------- the workbook
HOW = [
    "A train is timed from the step into a berth to the step out of it. The usual time is the one the quickest "
    "quarter of trains take no longer than; a train a minute or more over it is counted as held, and the minutes "
    "are those over the usual time.",
    "The recordings do not say why a train was slow: a booked wait, a fault or a slow train counts the same as a "
    "wait at a red signal. Few signals' aspects are known from the data, so they are not used.",
    "Berths with a station in them are left out, as a wait at the signal cannot be told from the station stop, "
    "and so are berths whose signal, or the one before it, could not be placed. Trains there may wait too: a "
    "signal not listed here is not a signal nobody waits at.",
    "Trains over half an hour in a berth, trains put into a berth by hand and those there when the recording "
    "started or stopped are not counted. Every operator's trains are, freight included.",
    f"Listed: signals with at least {LEAST_TRAINS} trains timed and {LEAST_HELD} held, on the routes the XML's trains "
    f"run over.",
]


def thin(heard: Heard) -> str:
    """The warning on a report made from too few days ('' with enough)."""
    n = len(heard.hours)
    if n >= ENOUGH_DAYS:
        return ""
    return (f"Made from {plural(n, 'day')} of recordings only, so these are the waits of those days, not regular ones: "
            f"it takes {ENOUGH_DAYS} days or more of the same kind (weekdays, say) to show which signals trains "
            f"regularly wait at.")


def sheets(found: Sequence[Wait], cover: Dict[str, Counter], heard: Heard, xml: str
           ) -> List[Tuple[str, List[str], List[list], List[int], str, str]]:
    """Each tab: (title, headings, rows, widths, heading, note)."""
    days = sorted(heard.hours)
    span = f"{days[0]:%d/%m/%Y}" + (f" to {days[-1]:%d/%m/%Y}" if len(days) > 1 else "") if days else ""
    total: Counter = Counter()
    for c in cover.values():
        total.update(c)
    berths = sum(total.values())
    share = (f"{total[USED]:,} of the {berths:,} berths on these routes could be used "
             f"({100 * total[USED] / max(berths, 1):.0f}%).")
    note = " ".join(x for x in (thin(heard), f"{plural(len(days), 'day')} recorded, {span}. {share}") if x)

    def head(w: Wait) -> list:
        return [w.signal, w.near, w.route, w.way, w.area, w.berth]
    rows, hours, each = [], [], []
    for w in found:
        by = w.days_by_hour()
        # an hour is said to repeat when trains were held in it on half the days recorded then, and on two or more
        often = [h for h, on in sorted(by.items())
                 if len(on) >= max(2, sum(1 for d in days if h in heard.hours[d]) / 2)]
        rows.append(head(w) + [w.trains, len(w.held), round(100 * len(w.held) / w.trains), round(w.usual),
                               round(w.minutes), round(w.minutes / len(w.held), 1),
                               round(max(x[1] for x in w.held) / 60, 1),
                               len({uk(x[0]).date() for x in w.held}), ", ".join(f"{h:02d}" for h in often)])
        held = Counter(uk(x[0]).hour for x in w.held)
        hours.append(head(w) + [held.get(h) or (0 if w.by_hour.get(h) else None) for h in range(24)])
        each += [[w.signal, w.near, uk(at).strftime("%d/%m/%Y"), uk(at).strftime("%H:%M"), code, round(over / 60, 1)]
                 for at, over, code in sorted(w.held)]
    coverage = [[a, sum(c.values()), c[USED], c[STATION], c[UNPLACED], c[FEW]] for a, c in sorted(cover.items())]
    recorded = [[f"{d:%A %d/%m/%Y}: {heard.secs.get(d, 0.0) / 3600:.1f} hours recorded, "
                 f"between {min(heard.hours[d]):02d}:00 and {max(heard.hours[d]) + 1:02d}:00."] for d in days]
    where = ["Signal", "Nearest Location", "Route and Mileage", "Direction", "Area", "Berth"]
    first = [10, 28, 16, 10, 7, 8]
    return [
        (TABS[0], where + ["Trains", "Held", "% Held", "Usual Seconds", "Minutes in All", "Average Minutes",
                           "Most Minutes", "Days Held on", "Hours Held on Half the Days or More"], rows,
         first + [9, 8, 8, 9, 10, 10, 9, 9, 28], "Signals trains were held at", note),
        (TABS[1], where + [f"{h:02d}" for h in range(24)], hours, first + [5] * 24,
         "Trains held by hour of the day", "The most held first. Blank: no train was timed there in that hour."),
        (TABS[2], ["Signal", "Nearest Location", "Date", "Time", "Headcode", "Minutes over the Usual"], each,
         [10, 28, 12, 8, 10, 12], "Each train held", "The time is when it came into the signal's berth."),
        (TABS[3], ["Area", "Berths", "Used", "Left Out: Station in It", "Left Out: Signal Not Placed",
                   "Left Out: Too Few Trains"], coverage, [8, 9, 9, 14, 16, 14], "How much of the railway this covers",
         f"{share} Berths on the routes run over by the trains of {os.path.basename(xml)}, by train describer area."),
        (TABS[4], ["Note"], ([[thin(heard)]] if thin(heard) else []) + [[x] for x in HOW] + recorded, [140],
         "How this report was made", ""),
    ]


@dataclass
class Done:
    path: str
    summary: str
    warning: str = ""


def legs_of(xml: str, where) -> Tuple[Dict[str, List[Tuple[float, float]]], Dict[str, str]]:
    """(the miles of each route the XML's trains run over, the names of the locations they are timed at)."""
    from rstools.restrictions import runs_of
    from rstools.trackmap.route import plan_of
    plan = plan_of(xml)
    found: Dict[str, Set[Tuple[float, float]]] = {}
    named: Dict[str, str] = {}
    done: Set[tuple] = set()
    for versions in plan.trains.values():
        for r in versions:
            way = tuple(p.loc for p in r.points)
            if way in done:
                continue
            done.add(way)
            named.update((p.loc, p.name) for p in r.points)
            for elr, runs in runs_of(r, where).items():
                found.setdefault(elr, set()).update((min(a, b), max(a, b)) for a, b, _i in runs)
    out: Dict[str, List[Tuple[float, float]]] = {}
    for elr, spans in found.items():
        joined: List[Tuple[float, float]] = []
        for lo, hi in sorted(spans):
            if joined and lo <= joined[-1][1]:
                joined[-1] = (joined[-1][0], max(hi, joined[-1][1]))
            else:
                joined.append((lo, hi))
        out[elr] = joined
    return out, named


def run(xml: str, out_dir: str = "", name: str = "", dates: Optional[Tuple[_dt.date, _dt.date]] = None,
        weekdays: Sequence[int] = range(7), folder: str = "") -> Done:
    """The report saved as a new Excel workbook in `out_dir`. `folder`: recordings other than this PC's (another Live
    trains folder's td-recordings: the list of berths kept beside it is used where there is one)."""
    from rstools.fsutil import DATES_WRONG_WAY, output_folder, unique_stem
    from rstools.livefeed import download, recording
    from rstools.livefeed.model import Reference
    from rstools.restrictions import Where
    from rstools.timetable.xlstyle import add_sheet, new_workbook, save
    from rstools.trackmap.route import RouteError
    if dates is not None and dates[0] > dates[1]:
        raise WaitsError(DATES_WRONG_WAY)
    paths = recording.files(folder or None)
    if dates is not None:                           # (a file is a UTC day: the one before holds a summer day's start)
        first, last = (dates[0] - _dt.timedelta(1)).isoformat(), dates[1].isoformat()
        paths = [p for p in paths if first <= os.path.basename(p)[3:13] <= last]
    if not paths and folder and dates is None:      # (their own folder: leaving Live trains on would not fill it)
        raise WaitsError("No train describer recordings were found in that folder. Choose a Live trains folder's "
                         "td-recordings, then run this again.")
    if not paths:
        raise WaitsError(NONE_KEPT if dates is None else "No train describer recordings are kept for those dates.")
    beside = os.path.dirname(os.path.abspath(folder)) if folder else download.store_dir()
    if not os.path.isfile(os.path.join(beside, "smart.json.gz")):
        beside = download.store_dir()
    smart, corpus = (os.path.join(beside, n) for n in ("smart.json.gz", "corpus.json.gz"))
    if not os.path.isfile(smart):
        raise WaitsError(NO_SMART)
    where = Where()
    try:
        legs, named = legs_of(xml, where)
    except RouteError as exc:
        raise WaitsError(str(exc)) from None
    rail = Railway(Reference.read(smart, corpus if os.path.isfile(corpus) else None), legs, named, where)
    heard = hear(recording.read(paths), rail.on_the_way,
                 lambda d: d.weekday() in weekdays and (dates is None or dates[0] <= d <= dates[1]))
    if not heard.stays:
        raise WaitsError("No train was recorded on the routes this timetable's trains run over, on the dates and days "
                         "chosen.")
    found, cover = waits(heard, rail)
    wb = new_workbook()
    for title, heads, rows, widths, heading, note in sheets(found, cover, heard, xml):
        add_sheet(wb, title, heads, rows, widths, heading=heading, note=note)
    out = output_folder(out_dir)
    os.makedirs(out, exist_ok=True)
    stem = f"Waits at Signals – {os.path.splitext(os.path.basename(xml))[0]}"
    path = os.path.join(out, unique_stem(out, name or stem, (".xlsx",)) + ".xlsx")
    save(wb, path, "Waits at signals")
    held = sum(len(w.held) for w in found)
    return Done(path, f"{plural(held, 'train')} held at {plural(len(found), 'signal')}, from "
                      f"{plural(len(heard.hours), 'day')} of recordings.", thin(heard))
