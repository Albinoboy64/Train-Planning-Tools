"""Check whether timetable changes worked (stage 5 of the plan to 5.0): read a finished change summary's reasons
(rstools.changesummary), measure the changed trains before and after the change against comparable unchanged trains,
and give each reason a verdict.

The method is the research chat's (TPT plans/research/opus-05-before-after.md), with the owner's decisions of 15 Dec
2026: the smallest change that matters is 2 points of Time to 3, half a minute of lateness and 1 minute of journey
time; ranges are 90%; the app proposes the comparison group and the planner can change it; reliability and
resilience reasons are recognised.

- **One deciding measure per aim, fixed before looking** (AIMS): the aim read from the reason picks it; the others
  are shown beside it, never as verdicts.
- *Improved* or *worse* also needs the estimate itself to reach the smallest change that matters: a difference that
  beats the day-to-day swing by less than that (a bad spell before the change ending, say) is not enough data yet.
- **Daily difference-in-differences:** each day, the changed trains' figure minus the comparison trains' figure on
  the same day; the estimate is the average daily gap after the change less the average gap before, so what hits
  both groups alike (season, weather, disruption across the route) cancels out.
- **Ranges from whole weeks:** the before weeks and the after weeks are each resampled with replacement (a block
  bootstrap, DRAWS draws from a fixed seed, so the same inputs give the same report), keeping runs of bad days
  together. Days, not runs, set the uncertainty.
- **Verdicts** (verdict): *no clear change* when the whole range lies within the smallest change that matters,
  *improved* or *worse* when it lies wholly one side of zero, else *not enough data yet* with how many more days
  would settle it at the spread seen. No verdict before MIN_WEEKS of each day type after the change, nor when the
  share of runs recorded differs by more than COVERAGE_GAP points between the periods.
- **Days left out, and listed:** bank holidays and 24 December to 2 January always; days of major disruption (the
  comparison trains' Time to 15 in its worst DISRUPTED share of days, judged on the comparison trains only, never
  the changed ones) from the headline, with a second line keeping every day. A resilience aim keeps every day.

It says what it understood from each reason (*aim: punctuality; place: Haywards Heath; trains: the 3 in this
group*) and lists the reasons it could not read with the forms it accepts (FORMS, also in the guide). It never says
the change caused a result: *after the change, the changed trains did this much better than the comparison
trains*."""
from __future__ import annotations

import datetime as _dt
import os
import math
import random
import re
import statistics
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

from rstools.plainerror import because
from rstools import days as D
from rstools.clock import clock, hhmm
from rstools.naming import plural
from rstools.livefeed.delays import MATCH_SECONDS, SOURCE_WORDS

# ------------------------------------------------------------------------------------------------------ the aims
PLACE, DESTINATION, JOURNEY, RESILIENCE, CROWDING = "place", "destination", "journey", "resilience", "crowding"


@dataclass(frozen=True)
class AimKind:
    word: str                    # what the report calls the aim
    measure: str                 # the deciding measure, in words
    unit: str                    # 'min' or '%'
    smallest: float              # the smallest change that matters (the owner's, 15 Dec 2026)
    lower_better: bool = True


AIMS: Dict[str, AimKind] = {
    PLACE: AimKind("punctuality", "average minutes of lateness gained on the way into {place}", "min", 0.5),
    DESTINATION: AimKind("punctuality at destination", "average minutes late at destination", "min", 0.5),
    JOURNEY: AimKind("journey time", "median journey time{between}", "min", 1.0),
    RESILIENCE: AimKind("reliability", "minutes recovered{between} by trains starting it 3 or more minutes late",
                        "min", 0.5, lower_better=False),
    CROWDING: AimKind("crowding", "share of seats used at the busiest point", "%", 5.0),
}
T3_SMALLEST = 2.0                # points of Time to 3, shown beside the deciding measure
CAP = 15 * 60                    # a run's lateness (or minutes gained) counts at most this much in an average

FORMS = ("to improve punctuality at [place]",
         "to improve punctuality (at destination)",
         "to shorten journey times between [place] and [place] (or to [place])",
         "to make the timetable more reliable (or resilient), optionally between [place] and [place]",
         "to cut crowding (on these trains)")


@dataclass
class Aim:
    """What a reason was understood to aim at: its kind (AIMS) and the places it names (TIPLOCs, in order)."""
    kind: str
    places: Tuple[str, ...] = ()

    def text(self, name: Callable[[str], str], trains: int) -> str:
        """'aim: punctuality; place: Haywards Heath; trains: the 3 in this group'."""
        parts = [f"aim: {AIMS[self.kind].word}"]
        if len(self.places) == 1:
            parts.append(f"place: {name(self.places[0])}")
        elif self.places:
            parts.append(f"between: {name(self.places[0])} and {name(self.places[-1])}")
        parts.append(f"trains: the {trains} in this group" if trains != 1 else "trains: the 1 in this group")
        return "; ".join(parts)


_WORDS = [  # (pattern, aim kind) in the order tried: the first that matches the reason decides
    (r"\b(crowd\w*|capacity|seats?|overcrowd\w*|standing)\b", CROWDING),
    (r"\b(reliab\w*|resilien\w*|robust\w*|recover\w*)\b", RESILIENCE),
    (r"\b(journey|running|end[- ]to[- ]end)\s+times?\b|\b(faster|quicker|shorter)\b|\bshorten\w*\b|\bspeed\w*\s+up\b",
     JOURNEY),
    (r"\b(punctual\w*|on[- ]time|lateness|late running|delays?|performance|ppm|time to 3|t-?3)\b", PLACE),
]


def understand(reason: str, places: Dict[str, str]) -> Optional[Aim]:
    """The aim a reason states, in one of the recognised forms (FORMS), else None. `places`: a place's name in
    lower case -> its TIPLOC (the timetables' and the station list's names). A punctuality reason naming a place is
    about that place; naming none (or 'at destination'), about arrival at destination."""
    text = " ".join(reason.lower().split())
    kind = next((k for pat, k in _WORDS if re.search(pat, text)), None)
    if kind is None:
        return None
    found = _places_in(text, places)
    if kind == PLACE:
        return Aim(DESTINATION) if not found or "destination" in text else Aim(PLACE, tuple(found[:1]))
    if kind in (JOURNEY, RESILIENCE):
        return Aim(kind, tuple(found[:2]))
    return Aim(kind)


def _places_in(text: str, places: Dict[str, str]) -> List[str]:
    """The places named in a reason, in the order they appear, the longest name winning where names overlap
    ('Haywards Heath' over 'Heath')."""
    spans: List[Tuple[int, int, str]] = []
    for name in sorted(places, key=len, reverse=True):
        if len(name) < 3:
            continue
        for m in re.finditer(r"(?<![a-z])" + re.escape(name) + r"(?![a-z])", text):
            if not any(a <= m.start() < b or a < m.end() <= b for a, b, _t in spans):
                spans.append((m.start(), m.end(), places[name]))
    out: List[str] = []
    for _a, _b, tip in sorted(spans):
        if tip not in out:
            out.append(tip)
    return out


# ------------------------------------------------------------------------------------------------------ the days
DISRUPTED = 0.05                 # the comparison trains' worst share of days (by Time to 15) left out of the headline,
DISRUPTED_BELOW = 10.0           # ...each at least this many points below a typical day (none in a calm period)
COVERAGE_GAP = 5.0               # points: a bigger difference in runs recorded between the periods gives no verdict
MIN_WEEKS = 4                    # weeks of a day type after the change before any verdict
BEDDING_IN = 14                  # days after the change shown apart as settling in
DRAWS = 2000                     # bootstrap draws
SEED = 20261216                  # fixed, so the same inputs give the same ranges
RANGE = 0.90


def _easter(year: int) -> _dt.date:
    """Easter Sunday (the anonymous Gregorian algorithm)."""
    a, b, c = year % 19, year // 100, year % 100
    d, e = b // 4, b % 4
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = c // 4, c % 4
    m = (32 + 2 * e + 2 * i - h - k) % 7
    n = (a + 11 * h + 22 * m) // 451
    month = (h + m - 7 * n + 114) // 31
    return _dt.date(year, month, (h + m - 7 * n + 114) % 31 + 1)


def _monday(year: int, month: int, last: bool) -> _dt.date:
    day = _dt.date(year, month, 31 if month in (5, 8) else 1) if last else _dt.date(year, month, 1)
    while day.weekday() != 0:
        day += _dt.timedelta(days=-1 if last else 1)
    return day


def holidays(year: int) -> Dict[_dt.date, str]:
    """England and Wales bank holidays of a year (with the substitute days when one falls at a weekend), and the
    days from 24 December to 2 January, which the railway runs as no other week."""
    out: Dict[_dt.date, str] = {}
    easter = _easter(year)
    out[easter - _dt.timedelta(days=2)] = "Good Friday"
    out[easter + _dt.timedelta(days=1)] = "Easter Monday"
    out[_monday(year, 5, False)] = "early May bank holiday"
    out[_monday(year, 5, True)] = "spring bank holiday"
    out[_monday(year, 8, True)] = "summer bank holiday"
    new_year = _dt.date(year, 1, 1)
    out[new_year + _dt.timedelta(days={5: 2, 6: 1}.get(new_year.weekday(), 0))] = "New Year's Day"
    xmas, boxing = _dt.date(year, 12, 25), _dt.date(year, 12, 26)
    if xmas.weekday() == 5:
        xmas, boxing = xmas + _dt.timedelta(days=2), boxing + _dt.timedelta(days=2)
    elif xmas.weekday() == 6:
        xmas += _dt.timedelta(days=2)
    elif boxing.weekday() == 5:
        boxing += _dt.timedelta(days=2)
    out[xmas], out[boxing] = "Christmas Day", "Boxing Day"
    for d in [_dt.date(year, 12, 24 + k) for k in range(8)] + [_dt.date(year, 1, 1), _dt.date(year, 1, 2)]:
        out.setdefault(d, "Christmas and New Year")
    return out


def left_out(dates: Sequence[_dt.date]) -> Dict[_dt.date, str]:
    """The dates always left out, with why."""
    years = {d.year for d in dates}
    hols: Dict[_dt.date, str] = {}
    for y in years:
        hols.update(holidays(y))
    return {d: hols[d] for d in dates if d in hols}


def disrupted(t15_by_day: Dict[_dt.date, float]) -> List[_dt.date]:
    """The days of major disruption: the comparison trains' worst DISRUPTED share of days by Time to 15 (at least
    one once there are 20 days; none before), each DISRUPTED_BELOW points or more below the median day's."""
    if len(t15_by_day) < 20:
        return []
    n = max(1, int(len(t15_by_day) * DISRUPTED))
    typical = statistics.median(t15_by_day.values())
    worst = sorted(t15_by_day, key=lambda d: (t15_by_day[d], d))[:n]
    return sorted(d for d in worst if t15_by_day[d] <= typical - DISRUPTED_BELOW)


# ------------------------------------------------------------------------------------------------------ the verdict
IMPROVED, WORSE, NO_CLEAR, NOT_ENOUGH, NO_VERDICT = ("improved", "worse", "no clear change", "not enough data yet",
                                                      "no verdict")


@dataclass
class Estimate:
    """The difference the change is linked with, in the deciding measure's unit, signed so that more is better;
    its 90% range; the days behind it; the verdict and why."""
    value: Optional[float]
    low: Optional[float]
    high: Optional[float]
    days_before: int
    days_after: int
    verdict: str
    why: str = ""
    more_days: Optional[int] = None          # days after the change that would likely settle it
    spread: Optional[float] = None           # the daily gap's standard deviation


def _week(d: _dt.date) -> Tuple[int, int]:
    iso = d.isocalendar()
    return iso[0], iso[1]


def _gaps(changed: Dict[_dt.date, float], comparison: Dict[_dt.date, float]) -> Dict[_dt.date, float]:
    return {d: changed[d] - comparison[d] for d in changed if d in comparison}


def _mean_by_weeks(weeks: List[List[float]]) -> float:
    values = [v for w in weeks for v in w]
    return sum(values) / len(values)


def estimate(changed_before: Dict[_dt.date, float], comparison_before: Dict[_dt.date, float],
             changed_after: Dict[_dt.date, float], comparison_after: Dict[_dt.date, float], smallest: float,
             lower_better: bool = True, min_days: int = MIN_WEEKS * 5, coverage: Tuple[float, float] = (100.0, 100.0)
             ) -> Estimate:
    """The daily difference-in-differences and its verdict (see the module's notes). Each dict: day -> that day's
    figure for the group. `min_days`: the fewest days after the change a verdict needs (4 weeks of the day type);
    `coverage`: the share of planned runs recorded before and after (percent)."""
    before, after = _gaps(changed_before, comparison_before), _gaps(changed_after, comparison_after)
    nb, na = len(before), len(after)
    if not before or not after:
        return Estimate(None, None, None, nb, na, NOT_ENOUGH,
                        "no day has both the changed and the comparison trains recorded "
                        + ("before the change" if not before else "after the change"))
    sign = -1.0 if lower_better else 1.0
    value = sign * (statistics.fmean(after.values()) - statistics.fmean(before.values()))
    weeks_b: Dict[Tuple[int, int], List[float]] = defaultdict(list)
    weeks_a: Dict[Tuple[int, int], List[float]] = defaultdict(list)
    for d in sorted(before):
        weeks_b[_week(d)].append(before[d])
    for d in sorted(after):
        weeks_a[_week(d)].append(after[d])
    wb, wa = list(weeks_b.values()), list(weeks_a.values())
    rng = random.Random(SEED)
    draws = []
    for _ in range(DRAWS):
        b = [wb[rng.randrange(len(wb))] for _w in wb]
        a = [wa[rng.randrange(len(wa))] for _w in wa]
        draws.append(sign * (_mean_by_weeks(a) - _mean_by_weeks(b)))
    draws.sort()
    tail = (1 - RANGE) / 2
    low, high = draws[int(tail * DRAWS)], draws[min(DRAWS - 1, int((1 - tail) * DRAWS))]
    every = list(before.values()) + list(after.values())
    spread = statistics.pstdev(every) if len(every) > 1 else 0.0
    out = Estimate(round(value, 2), round(low, 2), round(high, 2), nb, na, NOT_ENOUGH, spread=round(spread, 2))
    if abs(coverage[0] - coverage[1]) > COVERAGE_GAP:
        out.verdict = NO_VERDICT
        out.why = (f"runs recorded: {coverage[0]:.0f}% before, {coverage[1]:.0f}% after, too different to compare "
                   "fairly")
        return out
    if na < min_days:
        out.why = f"{na} days after the change; a verdict needs at least {min_days}"
        out.more_days = min_days - na
        return out
    if -smallest <= low and high <= smallest:
        out.verdict = NO_CLEAR
        out.why = ("slightly better, by less than matters" if low > 0 else
                   "slightly worse, by less than matters" if high < 0 else "")
    elif low > 0 and value >= smallest:
        out.verdict = IMPROVED
    elif high < 0 and value <= -smallest:
        out.verdict = WORSE
    else:
        need = math.ceil(12 * (spread / smallest) ** 2) if smallest else None
        out.more_days = max(1, need - na) if need else None
        out.why = ("the range spans both better and worse" if low <= 0 <= high else
                   "the difference beats the day-to-day swing but is smaller than matters") + (
            f"; about {out.more_days} more days at this spread would likely settle it" if out.more_days else "")
    return out


# ------------------------------------------------------------------------------------------------------ a run's figures
@dataclass
class RunFigures:
    """What one run of one train on one day gives each measure (None where it was not recorded)."""
    gained: Optional[float] = None           # minutes of lateness gained on the way into the place
    at_place: Optional[float] = None         # minutes late at the place
    destination: Optional[float] = None      # minutes late at destination (None: no arrival recorded)
    journey: Optional[float] = None          # minutes from the first place to the second (or end to end)
    recovered: Optional[float] = None        # minutes recovered by a run that started its section 3+ minutes late
    arrival_clock: Optional[float] = None    # actual arrival at the journey's end, minutes from midnight
    t15_ok: Optional[bool] = None            # within 15 minutes at destination

    def value(self, measure: str) -> Optional[float]:
        """One measure's figure by its name (DECIDING, MEDIAN_MEASURES)."""
        return {"gained": self.gained, "at_place": self.at_place, "destination": self.destination,
                "journey": self.journey, "recovered": self.recovered, "arrival_clock": self.arrival_clock}[measure]


def run_figures(points: Sequence, arrived: Optional[int], aim: Aim) -> RunFigures:
    """One run's figures (`points`: rstools.livefeed.delays.Point, in running order; `arrived`: seconds late at
    destination, None when no arrival was recorded) for an aim."""
    out = RunFigures()
    if arrived is not None:
        out.destination = min(max(arrived, 0), CAP) / 60
        out.t15_ok = arrived < 900
    recorded = [p for p in points if p.late is not None and p.actual is not None]
    if aim.kind == PLACE and aim.places:
        at = next((i for i, p in enumerate(recorded) if _same_place(p.loc, aim.places[0])), None)
        if at is not None:
            out.at_place = min(max(recorded[at].late, 0), CAP) / 60
            if at > 0:
                gain = recorded[at].late - recorded[at - 1].late
                out.gained = max(-CAP, min(gain, CAP)) / 60
    first, last = _ends(recorded, aim.places)
    if first is not None and last is not None and last.actual is not None and first.actual is not None:
        out.journey = (last.actual - first.actual) / 60
        out.arrival_clock = (last.actual % 86400) / 60
        if first.late is not None and last.late is not None and first.late >= 180:
            out.recovered = max(-CAP, min(first.late - last.late, CAP)) / 60
    return out


def _same_place(loc: str, tiploc: str) -> bool:
    """Whether a recorded point is the aim's place: HSP names its points by CRS and Live by TIPLOC, while the aim's
    places are the XML's TIPLOCs (audit 5: every HSP run had no figure at a place), so both go through
    `delays.place`."""
    from rstools.livefeed.delays import place
    return loc == tiploc or place(loc) == place(tiploc)


def _ends(recorded: Sequence, places: Sequence[str]):
    """The first and last points a journey time is measured between: the two places named, else the first and last
    recorded."""
    if not recorded:
        return None, None
    if len(places) >= 2:
        a = next((p for p in recorded if _same_place(p.loc, places[0])), None)
        b = next((p for p in reversed(recorded) if _same_place(p.loc, places[-1])), None)
        return a, b
    if len(places) == 1:
        b = next((p for p in reversed(recorded) if _same_place(p.loc, places[0])), None)
        return recorded[0], b
    return recorded[0], recorded[-1]


DECIDING = {PLACE: "gained", DESTINATION: "destination", JOURNEY: "journey", RESILIENCE: "recovered"}
MEDIAN_MEASURES = {"journey", "arrival_clock"}


def daily(runs: Sequence[Tuple[_dt.date, RunFigures]], measure: str) -> Dict[_dt.date, float]:
    """Each day's figure for a group: the average of its runs' values (the median for journey times), days with no
    value left out."""
    by_day: Dict[_dt.date, List[float]] = defaultdict(list)
    for d, f in runs:
        v = f.value(measure)
        if v is not None:
            by_day[d].append(float(v))
    pick = statistics.median if measure in MEDIAN_MEASURES else statistics.fmean
    return {d: pick(vs) for d, vs in by_day.items()}


def t3_share(runs: Sequence[Tuple[_dt.date, RunFigures]]) -> Optional[float]:
    """Time to 3 at the place (percent of runs recorded there under 3 minutes late)."""
    vals = [f.at_place for _d, f in runs if f.at_place is not None]
    return round(100.0 * sum(v < 3 for v in vals) / len(vals), 1) if vals else None


@dataclass
class Periods:
    """The before and after ranges, each a first and last date, and the weekdays judged (0 = Monday)."""
    before: Tuple[_dt.date, _dt.date]
    after: Tuple[_dt.date, _dt.date]
    weekdays: Tuple[int, ...] = (0, 1, 2, 3, 4)
    notes: List[str] = field(default_factory=list)


# ------------------------------------------------------------------------------------------------------ the trains
COMPARE_WINDOW = 90 * 60         # comparison trains are at the place within this of a changed train...
WIDER_WINDOW = 180 * 60          # ...or this, when too few are found
SPILL_WINDOW = 5 * 60            # a train this near a changed one at the place, in either plan, may be knocked on
MIN_COMPARISON = 3               # fewer comparison trains than this: the search widens (and says so)
MATCH = MATCH_SECONDS            # seconds: an XML version's departure this near a run's is the same train
WEEKDAY_OF_TYPE = {"weekdays": 2, "saturdays": 5, "sundays": 6}      # the weekday a day type's trains are read on


def reading_day(day_type: str, days: Sequence[int], items: Sequence[Any]) -> int:
    """The weekday a day type's trains are read on: its usual one (Wednesday for weekdays) when the changed trains
    run then within the chosen periods, else the first weekday of the periods they run on (a Monday-only or
    Friday-only change was read on a Wednesday, where its trains do not run, 5.0.1)."""
    usual = WEEKDAY_OF_TYPE[day_type]
    runs = sorted(set(days) & {d for i in items for d in i.days})
    return usual if usual in runs or not runs else runs[0]


@dataclass(frozen=True)
class TrainKey:
    """A train as both the train comparison and the delay check know it: headcode, origin and departure."""
    headcode: str
    origin: str
    dep: Optional[int]

    @classmethod
    def of(cls, run) -> "TrainKey":
        return cls(run.headcode[:4].upper(), run.origin, run.dep)

    def label(self, name: Callable[[str], str]) -> str:
        dep = "" if self.dep is None else f"{clock(self.dep)} "
        return f"{self.headcode} {dep}{name(self.origin)}"


def _time_at(run, loc: str) -> Optional[int]:
    for c in run.calls:
        if c.loc == loc:
            return c.dep if c.dep is not None else c.arr
    return None


def _next_after(run, loc: str) -> Optional[str]:
    locs = [c.loc for c in run.calls]
    if loc not in locs:
        return None
    i = locs.index(loc)
    return locs[i + 1] if i + 1 < len(locs) else None


@dataclass
class Chosen:
    """The trains a reason is judged on: the changed trains (as they run in the old and the new timetable), the
    comparison trains proposed (unchanged, the same way through the same place at nearby times) and the trains
    near the changed ones that a change could knock on (kept out of the comparison, shown on their own)."""
    place: Optional[str]
    changed_old: List[TrainKey]
    changed_new: List[TrainKey]
    comparison: List[TrainKey]
    spill: List[TrainKey]
    notes: List[str] = field(default_factory=list)


def choose_trains(changed: Sequence[Tuple[Optional[Any], Any]], old_runs: Sequence, new_runs: Sequence,
                  place: Optional[str], changing: Sequence[str]) -> Chosen:
    """The trains for one reason on one day type. `changed`: (old run or None, new run) of each changed train;
    `old_runs` / `new_runs`: every train of each timetable on the day type's weekday (rstools.trainchange.Run);
    `place`: the TIPLOC the trains are compared at (None: their origin); `changing`: the headcodes of every train in
    any group of the change summary (never comparison trains)."""
    olds = [o for o, _n in changed if o is not None]
    news = [n for _o, n in changed]
    out = Chosen(place, [TrainKey.of(o) for o in olds], [TrainKey.of(n) for n in news], [], [])
    if place is None:
        place = Counter(r.origin for r in olds + news).most_common(1)[0][0] if olds + news else None
        out.place = place
    if place is None:
        return out
    times = [t for r in olds + news for t in [_time_at(r, place)] if t is not None]
    ways = {w for r in olds + news for w in [_next_after(r, place)] if w is not None}
    new_by = {TrainKey.of(r): r for r in new_runs}
    skip = {h[:4].upper() for h in changing} | {k.headcode for k in out.changed_new + out.changed_old}

    def pick(window: int, any_way: bool) -> Tuple[List[TrainKey], List[TrainKey]]:
        comp: List[TrainKey] = []
        spill: List[TrainKey] = []
        for r in old_runs:
            key = TrainKey.of(r)
            same = new_by.get(key)
            if key.headcode in skip or same is None or tuple(c.loc for c in same.calls) != tuple(
                    c.loc for c in r.calls):
                continue
            t, t2 = _time_at(r, place), _time_at(same, place)
            if t is None or t2 is None or (not any_way and _next_after(r, place) not in ways):
                continue
            near = min((abs(t - x) for x in times), default=None)
            near2 = min((abs(t2 - x) for x in times), default=None)
            if near is None or near2 is None:
                continue
            if min(near, near2) <= SPILL_WINDOW:
                spill.append(key)
            elif near <= window:
                comp.append(key)
        return comp, spill

    comp, spill = pick(COMPARE_WINDOW, False)
    if len(comp) < MIN_COMPARISON:
        wider, spill2 = pick(WIDER_WINDOW, True)
        if len(wider) > len(comp):
            out.notes.append(f"Too few comparison trains the same way within {COMPARE_WINDOW // 60} minutes; "
                             f"taken from either way within {WIDER_WINDOW // 3600} hours.")
            comp, spill = wider, spill2
    key_sort = (lambda k: (k.dep if k.dep is not None else -1, k.headcode))
    out.comparison, out.spill = sorted(comp, key=key_sort), sorted(spill, key=key_sort)
    if len(out.comparison) < MIN_COMPARISON:
        out.notes.append(f"Only {plural(len(out.comparison), 'comparison train')} "
                         "found: add more to make the comparison fairer.")
    return out


def versions_of(plan, keys: Sequence[TrainKey]):
    """The delay check's train versions (rstools.livefeed.delays.Version) of the trains, matched by headcode,
    origin and departure (within MATCH seconds); trains the XML has no version of are left out."""
    from rstools.livefeed import delays as DL
    if not keys:
        return []
    picks = [DL.Pick(h, "headcode") for h in sorted({k.headcode for k in keys})]
    out = []
    for v in DL.choose(plan, picks):
        s = v.service
        for k in keys:
            if s.headcode[:4].upper() == k.headcode and s.origin == k.origin and (
                    k.dep is None or s.dep is None or abs((s.dep - k.dep + 43200) % 86400 - 43200) <= MATCH):
                out.append(v)
                break
    return out


# ------------------------------------------------------------------------------------------------------ judging
@dataclass
class Result:
    """One reason judged on one day type: the headline (days of major disruption left out, unless the aim is
    reliability), the same with every day kept, and what is shown beside it."""
    day_type: str
    headline: Estimate
    every_day: Optional[Estimate]
    measure: str                                    # the deciding measure, in words
    unit: str
    t3: Dict[str, Optional[float]] = field(default_factory=dict)      # Time to 3 at the place: changed / comparison,
    #                                                                   before / after ('changed before'...)
    padding: Dict[str, Optional[float]] = field(default_factory=dict)  # the changed trains' median journey time and
    #                                                                   arrival clock time, before and after
    spill: Dict[str, Optional[float]] = field(default_factory=dict)   # the knocked-on trains' deciding figure
    left_out: Dict[_dt.date, str] = field(default_factory=dict)       # days left out always, with why
    disrupted: List[_dt.date] = field(default_factory=list)           # days of major disruption (headline only)
    coverage: Tuple[float, float] = (0.0, 0.0)
    settling: Optional[float] = None                # the first BEDDING_IN days' average gap less the rest's
    worst_tenth: bool = False                       # the changed trains were in the corridor's worst tenth before
    notes: List[str] = field(default_factory=list)


Reader = Callable[[Sequence[Any], Sequence[_dt.date]], List[Any]]    # (versions, dates) -> delays.Day records


def _figures_of(days: Sequence[Any], services: set, aim: Aim) -> List[Tuple[_dt.date, RunFigures]]:
    return [(d.date, run_figures(d.points, d.arrived, aim)) for d in days if d.service in services]


def _median(runs: Sequence[Tuple[_dt.date, RunFigures]], measure: str) -> Optional[float]:
    vals = [v for _d, f in runs for v in [f.value(measure)] if v is not None]
    return round(statistics.median(vals), 1) if vals else None


def _median_clock(runs: Sequence[Tuple[_dt.date, RunFigures]]) -> Optional[float]:
    """The median arrival, minutes after midnight, of runs that can arrive either side of midnight (23:59 and 00:01
    are two minutes apart, not a day less two)."""
    vals = [f.arrival_clock for _d, f in runs if f.arrival_clock is not None]
    if not vals:
        return None
    near = [(v - vals[0] + 720) % 1440 + vals[0] - 720 for v in vals]
    return round(statistics.median(near) % 1440, 1)


def _mean(runs: Sequence[Tuple[_dt.date, RunFigures]], measure: str) -> Optional[float]:
    vals = [v for _d, f in runs for v in [f.value(measure)] if v is not None]
    return round(statistics.fmean(vals), 2) if vals else None


def judge(aim: Aim, day_type: str, weekdays: Sequence[int], periods: Periods, old_versions: Sequence[Any],
          new_versions: Sequence[Any], comparison_old: Sequence[Any], comparison_new: Sequence[Any],
          spill_old: Sequence[Any], spill_new: Sequence[Any], read: Reader) -> Result:
    """One reason on one day type. *_versions: the delay check's train versions (each timetable's own for the
    changed trains, the knocked-on trains and the comparison trains); `read`: their recorded runs on dates."""
    from rstools.livefeed import delays as DL
    kind = AIMS[aim.kind]
    measure = DECIDING.get(aim.kind, "destination")
    words = kind.measure.format(
        place="the place" if not aim.places else "{place}",
        between="" if len(aim.places) < 2 else " between the places")
    before = [d for d in DL.dates_in(periods.before[0], periods.before[1], weekdays)]
    after = [d for d in DL.dates_in(periods.after[0], periods.after[1], weekdays)]
    out_always = left_out(before + after)
    before = [d for d in before if d not in out_always]
    after = [d for d in after if d not in out_always]
    old_all = list(old_versions) + list(comparison_old) + list(spill_old)
    new_all = list(new_versions) + list(comparison_new) + list(spill_new)
    days_b, days_a = DL.measured(read(old_all, before)), DL.measured(read(new_all, after))
    svc = (lambda vs: {v.service for v in vs})
    ch_b, ch_a = _figures_of(days_b, svc(old_versions), aim), _figures_of(days_a, svc(new_versions), aim)
    cp_b, cp_a = _figures_of(days_b, svc(comparison_old), aim), _figures_of(days_a, svc(comparison_new), aim)
    sp_b, sp_a = _figures_of(days_b, svc(spill_old), aim), _figures_of(days_a, svc(spill_new), aim)
    planned_b = sum(len(DL.running_on(list(old_versions) + list(comparison_old), d)) for d in before)
    planned_a = sum(len(DL.running_on(list(new_versions) + list(comparison_new), d)) for d in after)
    coverage = (100.0 * (len(ch_b) + len(cp_b)) / planned_b if planned_b else 0.0,
                100.0 * (len(ch_a) + len(cp_a)) / planned_a if planned_a else 0.0)
    t15: Dict[_dt.date, List[bool]] = defaultdict(list)
    for d, f in cp_b + cp_a:
        if f.t15_ok is not None:
            t15[d].append(f.t15_ok)
    bad = [] if aim.kind == RESILIENCE else disrupted({d: 100.0 * sum(v) / len(v) for d, v in t15.items()})
    # (four weeks of the days the changed trains run on: a Friday train's are four Fridays)
    min_days = MIN_WEEKS * max(1, len({d.weekday() for d in after if DL.running_on(list(new_versions), d)}))

    def est(drop: List[_dt.date]) -> Estimate:
        keep = (lambda runs: [(d, f) for d, f in runs if d not in drop])
        return estimate(daily(keep(ch_b), measure), daily(keep(cp_b), measure), daily(keep(ch_a), measure),
                        daily(keep(cp_a), measure), kind.smallest, kind.lower_better, min_days, coverage)

    headline = est(bad)
    result = Result(day_type, headline, est([]) if bad else None, words, kind.unit,
                    left_out={d: w for d, w in out_always.items()}, disrupted=bad,
                    coverage=(round(coverage[0], 1), round(coverage[1], 1)))
    if aim.kind == PLACE:
        result.t3 = {"changed before": t3_share(ch_b), "changed after": t3_share(ch_a),
                     "comparison before": t3_share(cp_b), "comparison after": t3_share(cp_a)}
    result.padding = {"journey before": _median(ch_b, "journey"), "journey after": _median(ch_a, "journey"),
                      "arrival before": _median_clock(ch_b), "arrival after": _median_clock(ch_a)}
    result.spill = {"before": _mean(sp_b, measure), "after": _mean(sp_a, measure)}
    first = periods.after[0] + _dt.timedelta(days=BEDDING_IN)
    gaps = _gaps(daily(ch_a, measure), daily(cp_a, measure))
    early, late = [v for d, v in gaps.items() if d < first], [v for d, v in gaps.items() if d >= first]
    if early and late:
        result.settling = round(statistics.fmean(early) - statistics.fmean(late), 2)
    if ch_b and cp_b:
        changed_avg = _mean(ch_b, measure)
        per_train = sorted(v for v in (daily(cp_b, measure) or {}).values())
        if changed_avg is not None and per_train and kind.lower_better:
            result.worst_tenth = changed_avg >= per_train[int(0.9 * (len(per_train) - 1))]
    return result


# ------------------------------------------------------------------------------------------------------ the check
class CheckError(Exception):
    """A change check that cannot run (said in plain words)."""


DAY_TYPES = tuple((words.lower(), D.DAY_TYPES[k]) for k, words in D.DAY_TYPE_WORDS.items())   # ('weekdays', (0...4))


@dataclass
class Judged:
    """One reason of the change summary: its group, what it was understood as, the trains chosen and the result
    for each day type the group's trains run on."""
    ref: str
    heading: str
    reason: str
    aim: Optional[Aim]
    understood: str
    chosen: Dict[str, Chosen] = field(default_factory=dict)
    results: List[Result] = field(default_factory=list)
    crowding: List[str] = field(default_factory=list)          # loads before and after, for a crowding aim
    trains: List[str] = field(default_factory=list)            # the group's headcodes (the change history)
    others: List[str] = field(default_factory=list)            # the summary's other groups at the same places


@dataclass
class Report:
    summary: str
    old: List[str]
    new: List[str]
    periods: Periods
    source: str
    judged: List[Judged]
    unread: List[Tuple[str, str]]                              # (heading, reason) of reasons not understood
    missing: List[Tuple[str, str]]                             # (ref, reason) of groups not found again
    names: Callable[[str], str]
    notes: List[str] = field(default_factory=list)


def check_periods(p: Periods) -> str:
    """What stops a check of these dates ('' when it can run)."""
    from rstools import limits
    for (a, b), what in ((p.before, "before"), (p.after, "after")):
        if b < a:
            return f"The {what} range's last date is before its first."
    if p.after[0] <= p.before[1]:
        return "The after range must start after the before range ends."
    if not p.weekdays:
        return "Choose at least one day of the week."
    most = limits.get("HSP_MAX_DAYS")
    for a, b in (p.before, p.after):
        if (b - a).days + 1 > most:
            return f"Choose at most {most:,} days in a range."
    return ""


def reader(source: str, key: str, records: Optional[str], log, stop, opener=None, progress=lambda f, m: None
           ) -> Reader:
    """The runs of versions on dates from Live's records, HSP or both (as the delay check reads them)."""
    from rstools.livefeed import delays as DL

    from rstools.livefeed.hsp import HspError

    def read(versions: Sequence[Any], dates: Sequence[_dt.date]) -> List[Any]:
        days: List[Any] = []
        if not versions or not dates:
            return days
        try:
            if source in ("both", "live"):
                got, _unmatched = DL.live_days(list(versions), list(dates), records, stop)
                days += got
            if source in ("both", "hsp") and key:
                got, notes = DL.hsp_days(key, list(versions), list(dates), progress, log, stop, opener)
                days += got
                for n in notes:
                    log("Note: " + n)
        except (HspError, DL.DelayError) as exc:
            raise CheckError(str(exc)) from None
        return days
    return read


def run_check(summary_path: str, old_paths: Sequence[str], new_paths: Sequence[str], periods: Periods,
              source: str = "both", key: str = "", records: Optional[str] = None,
              loadings: Tuple[Sequence[str], Sequence[str]] = ((), ()), log=lambda m: None,
              progress=lambda f, m: None, stop: Callable[[], bool] = lambda: False, opener=None,
              read: Optional[Reader] = None) -> Report:
    """Check whether the changes a finished change summary gives reasons for worked (see the module's notes)."""
    from rstools import changesummary as CS, stationbook, trainchange as TC
    from rstools.livefeed import delays as DL
    from rstools.splitcause import names_for
    problem = check_periods(periods)
    if problem:
        raise CheckError(problem)
    if source not in DL.SOURCES:
        raise CheckError("Choose HSP, Live records or both.")
    if source in ("both", "hsp") and not key and read is None:
        raise CheckError("Add your Rail Data Marketplace key for HSP in Settings > Accounts and keys, or choose "
                         "Live records only.")
    try:
        reasons = CS.read_reasons(summary_path)
    except Exception as exc:                  # a file that is not a summary: said plainly
        raise CheckError(f"{_base(summary_path)} could not be read as a change summary ({because(exc)}).") from None
    if not reasons:
        raise CheckError(f"{_base(summary_path)} has no Reason lines filled in. Fill in the reasons in Word, save "
                         "it, and choose it again.")
    progress(0.05, "Reading the two timetables...")
    try:
        old, new = CS.side(old_paths, (), log), CS.side(new_paths, (), log)
    except CS.SummaryError as exc:
        raise CheckError(str(exc)) from None
    name = names_for(list(old.xmls) + list(new.xmls))
    progress(0.15, "Finding the summary's groups again...")
    s = CS.summarise_sides(old, new, old_paths, new_paths, name, {}, real=False, reasons_file=_NOWHERE,
                           crew_from=_NOWHERE)
    groups = {g.ref: g for g in s.groups}
    changing = sorted({i.headcode for g in s.groups for i in g.items})
    plan_old, plan_new = stationbook.read_plan(old_paths[0]), stationbook.read_plan(new_paths[0])
    places: Dict[str, str] = {}
    tips = {c.loc for side in (old, new) for wd in sorted(side.main.shown().weekdays())[:1] + [5, 6]
            for r in TC.runs(side.xmls, side.main, wd) for c in r.calls}
    for plan in (plan_old, plan_new):
        tips |= set(plan.locations)
    for tip in sorted(tips):
        for plan in (plan_old, plan_new):
            for word in {str(name(tip)), str(plan.locations.get(tip) or "")}:
                if word and word != tip:
                    places.setdefault(word.lower(), tip)
    read = read or reader(source, key, records, log, stop, opener, progress)
    report = Report(summary_path, list(old_paths), list(new_paths), periods, source, [], [], [], name)
    wanted = [(ref, reason) for ref, reason in reasons.items()]
    runs_on: Dict[int, Tuple[List[TC.Run], List[TC.Run]]] = {}
    for k, (ref, reason) in enumerate(wanted):
        if stop():                      # (a part-finished report would read as a whole one)
            raise CheckError("Stopped.")
        g = groups.get(ref)
        if g is None:
            report.missing.append((ref, reason))
            continue
        aim = understand(reason, places)
        n = len({i.headcode for i in g.items})
        if aim is None:
            report.unread.append((g.heading, reason))
            continue
        j = Judged(ref, g.heading, reason, aim, aim.text(name, n), trains=sorted({i.headcode for i in g.items}))
        here = set(aim.places) | set(CS.places_of(g.kind, g.key))
        j.others = [o.heading for o in s.groups if o.ref != ref and here & set(CS.places_of(o.kind, o.key))][:6]
        report.judged.append(j)
        progress(0.2 + 0.75 * k / max(1, len(wanted)), f"Judging: {g.heading}...")
        if aim.kind == CROWDING:
            j.crowding = _crowding(g.items, loadings, log)
            continue
        for day_type, wds in DAY_TYPES:
            days = tuple(d for d in periods.weekdays if d in wds)
            items = [i for i in g.items if set(i.days) & set(wds)]
            if not days or not items:
                continue
            wd = reading_day(day_type, days, items)
            if wd not in runs_on:                      # (the same for every group: worked out once)
                runs_on[wd] = TC.runs(old.xmls, old.main, wd), TC.runs(new.xmls, new.main, wd)
            old_runs, new_runs = runs_on[wd]
            place = aim.places[0] if aim.places else next(iter(CS.places_of(g.kind, g.key)), None)
            chosen = choose_trains([(i.change.was, i.change.run) for i in items], old_runs, new_runs, place,
                                   changing)
            j.chosen[day_type] = chosen
            result = judge(aim, day_type, days, periods,
                           versions_of(plan_old, chosen.changed_old), versions_of(plan_new, chosen.changed_new),
                           versions_of(plan_old, chosen.comparison), versions_of(plan_new, chosen.comparison),
                           versions_of(plan_old, chosen.spill), versions_of(plan_new, chosen.spill), read)
            result.notes += chosen.notes
            j.results.append(result)
    progress(0.97, "Writing the report...")
    return report


_NOWHERE = "\0none"              # a path no file can have: no saved reasons or crew prints are read


def _base(path: str) -> str:
    return os.path.basename(path)


def _crowding(items: Sequence[Any], loadings: Tuple[Sequence[str], Sequence[str]], log) -> List[str]:
    """The trains' loads from GTR's loading files of each period (no daily verdict: the counts cover a few days)."""
    from rstools import changesummary as CS
    import dataclasses
    out: List[str] = []
    for files, when, as_was in ((loadings[0], "Before", True), (loadings[1], "After", False)):
        if not files:
            out.append(f"{when}: no loading files given.")
            continue
        from rstools.statspack import loadings as LD
        try:
            book, tips = LD.read(list(files)), LD.tiploc_crs()
        except Exception as exc:          # shown in the report
            out.append(f"{when}: the loading files could not be read ({because(exc)}).")
            continue
        its = items if as_was else [dataclasses.replace(i, change=dataclasses.replace(i.change, was=i.change.run))
                                    for i in items]
        lines = CS.crowding_evidence(book, its, tips)
        out += [f"{when}: {line}" for line in lines] or [f"{when}: no counts for these trains."]
    return out


# ------------------------------------------------------------------------------------------------------ the report
VERDICT_WORDS = {IMPROVED: "Improved", WORSE: "Worse", NO_CLEAR: "No clear change", NOT_ENOUGH: "Not enough data yet",
                 NO_VERDICT: "No verdict"}
DAY_WORDS = {words.lower(): words for words in D.DAY_TYPE_WORDS.values()}


def _num(v: Optional[float], unit: str) -> str:
    if v is None:
        return "not recorded"
    text = f"{abs(v):.1f}".rstrip("0").rstrip(".") if unit == "min" else f"{abs(v):.0f}"
    return f"{text} min" if unit == "min" else f"{text}%"


def _clock(mins: Optional[float]) -> str:
    if mins is None:
        return "not recorded"
    return hhmm(round(mins), ":")


def _dates(d: Tuple[_dt.date, _dt.date]) -> str:
    return f"{d[0]:%d/%m/%Y} to {d[1]:%d/%m/%Y}"


# what the changed trains did, against the comparison trains: (when better, when worse), in minutes
CHANGE_WORDS = {
    PLACE: ("lost {v} less on the way into {place}", "lost {v} more on the way into {place}"),
    DESTINATION: ("arrived {v} less late at their destination", "arrived {v} later at their destination"),
    JOURNEY: ("took {v} less{between}", "took {v} longer{between}"),
    RESILIENCE: ("made up {v} more{between} when they started 3 or more minutes late",
                 "made up {v} less{between} when they started 3 or more minutes late"),
}


def change_sentence(aim: Aim, value: float, low: float, high: float, name: Callable[[str], str]) -> str:
    """'Against the comparison trains, the changed trains lost 2.1 min less on the way into Haywards Heath after
    the change (likely between 1.8 and 2.4 min).' (low and high: signed, more is better)"""
    places = [name(p) for p in aim.places]
    fill = {"place": places[0] if places else "the place",
            "between": f" between {places[0]} and {places[1]}" if len(places) > 1 else ""}
    better, worse = CHANGE_WORDS[aim.kind]
    said = (better if value >= 0 else worse).format(v=_num(value, "min"), **fill)
    if (low >= 0) == (high >= 0):
        a, b = sorted((abs(low), abs(high)))
        likely = f"likely between {_num(a, 'min').removesuffix(' min')} and {_num(b, 'min')}"
    else:
        likely = f"likely anywhere from {_num(low, 'min')} worse to {_num(high, 'min')} better"
    return f"Against the comparison trains, the changed trains {said} after the change ({likely})."


def result_lines(r: Result, name: Callable[[str], str], aim: Aim) -> List[str]:
    """One day type's result in words, the verdict first."""
    e = r.headline
    lines = [f"{DAY_WORDS[r.day_type]}: {VERDICT_WORDS[e.verdict]}."]
    if e.value is not None and e.low is not None and e.high is not None:
        lines.append(change_sentence(aim, e.value, e.low, e.high, name))
    if e.why:
        lines.append(e.why[0].upper() + e.why[1:] + ".")
    if r.t3 and any(v is not None for v in r.t3.values()):
        t = r.t3
        lines.append(f"Time to 3 at {name(aim.places[0])}: changed trains {_pc(t['changed before'])} before and "
                     f"{_pc(t['changed after'])} after; comparison trains {_pc(t['comparison before'])} and "
                     f"{_pc(t['comparison after'])}.")
        cb, ca, pb, pa = (t[k] for k in ("changed before", "changed after", "comparison before", "comparison after"))
        if cb is not None and ca is not None and pb is not None and pa is not None:
            moved = (ca - cb) - (pa - pb)
            if abs(moved) >= T3_SMALLEST:
                lines.append(f"Against the comparison trains, the changed trains' Time to 3 "
                             f"{'rose' if moved > 0 else 'fell'} by {abs(moved):.0f} points.")
    left = f"{e.days_before} days before and {e.days_after} after"
    extra = []
    if r.left_out:
        extra.append(f"{len(r.left_out)} left out (bank holidays and Christmas)")
    if r.disrupted:
        extra.append(f"{len(r.disrupted)} of major disruption left out (" + ", ".join(
            f"{d:%d/%m/%Y}" for d in r.disrupted[:6]) + (", ..." if len(r.disrupted) > 6 else "") + ")")
    lines.append(f"Days: {left}" + (f"; {'; '.join(extra)}" if extra else "") + ".")
    if r.every_day is not None and r.every_day.value is not None:
        lines.append(f"With every day kept: {VERDICT_WORDS[r.every_day.verdict].lower()}, "
                     f"{_signed(r.every_day.value, r.unit)} (likely between {_signed(r.every_day.low, r.unit)} and "
                     f"{_signed(r.every_day.high, r.unit)}).")
    p = r.padding
    if p.get("journey before") is not None or p.get("journey after") is not None:
        lines.append(f"As run: the changed trains' journey took {_num(p['journey before'], 'min')} before and "
                     f"{_num(p['journey after'], 'min')} after (medians), and they arrived at "
                     f"{_clock(p['arrival before'])} before and {_clock(p['arrival after'])} after.")
    if r.spill.get("before") is not None or r.spill.get("after") is not None:
        lines.append(f"Knock-on to the trains just ahead and behind: {_num(r.spill['before'], r.unit)} before and "
                     f"{_num(r.spill['after'], r.unit)} after, on the same measure.")
    if r.settling is not None and abs(r.settling) >= AIMS[aim.kind].smallest / 2:
        lines.append(f"Settling in: in the first two weeks the gap to the comparison trains was "
                     f"{_num(r.settling, r.unit)} {'larger' if r.settling > 0 else 'smaller'} than later.")
    lines.append(f"Runs recorded: {r.coverage[0]:.0f}% before, {r.coverage[1]:.0f}% after.")
    if r.worst_tenth:
        lines.append("Before the change, the changed trains were as late as the comparison trains' worst tenth of "
                     "days: part of any improvement may have come anyway.")
    lines += r.notes
    return lines


def _signed(v: Optional[float], unit: str) -> str:
    if v is None:
        return "not known"
    return ("-" if v < 0 else "") + _num(v, unit)


def _pc(v: Optional[float]) -> str:
    return "not recorded" if v is None else f"{v:.0f}%"


def default_name(summary_path: str) -> str:
    from rstools.fsutil import safe_stem
    stem = os.path.splitext(os.path.basename(summary_path))[0] or "change summary"
    return safe_stem(f"Did the changes work – {stem}")


def doc_sections(rep: Report):
    from rstools.docexport import Section
    name = rep.names
    p = rep.periods
    from rstools.days import weekdays_text
    out = [Section("What was checked", [], [], paras=[
        f"Change summary: {os.path.basename(rep.summary)}.",
        f"Earlier timetable: {', '.join(os.path.basename(x) for x in rep.old)}; before the change: {_dates(p.before)}.",
        f"New timetable: {', '.join(os.path.basename(x) for x in rep.new)}; after the change: {_dates(p.after)}.",
        f"Days: {weekdays_text(p.weekdays)}. Runs from: {SOURCE_WORDS.get(rep.source, rep.source)}.",
        f"{_count(len(rep.judged) + len(rep.unread) + len(rep.missing), 'reason')} read; "
        f"{_count(len(rep.judged), 'checked', 'checked')}"
        + (f", {_count(len(rep.unread), 'not understood', 'not understood')}" if rep.unread else "")
        + (f", {_count(len(rep.missing), 'whose group is not found between these timetables', 'whose groups are not found between these timetables')}"  # noqa: E501
           if rep.missing else "") + ".",
        "Each verdict compares the changed trains with similar unchanged trains on the same days, so what affects "
        "both (the season, the weather, disruption on the route) cancels out. It says what happened after the "
        "change, not that the change caused it."] + rep.notes)]
    for j in rep.judged:
        paras = [f"Reason: {j.reason}", f"Understood as: {j.understood}."]
        rows: List[list] = []
        for r in j.results:
            paras += result_lines(r, name, j.aim) if j.aim else []
            ch = j.chosen.get(r.day_type)
            if ch is not None:
                for what, keys in (("Changed", ch.changed_new), ("Comparison", ch.comparison),
                                   ("Just ahead or behind", ch.spill)):
                    rows += [[DAY_WORDS[r.day_type], what, k.label(name)] for k in keys]
        if j.aim is not None and j.aim.kind == CROWDING:
            paras.append("Crowding is judged from GTR's loading counts, which cover a few days a period, so there "
                         "is no verdict: the loads before and after are below.")
            paras += j.crowding
        if j.others:
            paras.append("Also changed at the same places in this timetable change: " + "; ".join(j.others) + ".")
        out.append(Section(j.heading, ["Days", "Used as", "Train"], rows or [["None identified", "", ""]],
                           paras=paras))
    if rep.unread:
        out.append(Section("Reasons not understood", ["Group", "Reason"], [list(x) for x in rep.unread],
                           note="Write a reason in one of these forms to have it checked: " + "; ".join(FORMS) + "."))
    if rep.missing:
        out.append(Section("Groups not found", ["Reason"], [[r] for _ref, r in rep.missing],
                           note="These groups' changes are not between the two timetables given: choose the "
                                "timetables the summary compared."))
    return out


def _count(n: int, one: str, many: str = "") -> str:
    from rstools.naming import plural
    return plural(n, one, many or one + "s")


@dataclass
class Done:
    path: str
    report: Report
    summary: str
    look: List[str] = field(default_factory=list)       # what needs looking at first (nothing could be judged)


def run(summary_path: str, old_paths: Sequence[str], new_paths: Sequence[str], periods: Periods, out_dir: str,
        name: str = "", source: str = "both", key: str = "", records: Optional[str] = None,
        loadings: Tuple[Sequence[str], Sequence[str]] = ((), ()), log=lambda m: None, progress=lambda f, m: None,
        stop: Callable[[], bool] = lambda: False, opener=None, read: Optional[Reader] = None) -> Done:
    """Check the changes and write the Word report (a new file, never over another)."""
    from rstools.docexport import write_docx
    from rstools.fsutil import output_folder, unique_stem
    rep = run_check(summary_path, old_paths, new_paths, periods, source, key, records, loadings, log, progress,
                    stop, opener, read)
    folder = output_folder(out_dir)
    stem = unique_stem(folder, name or default_name(summary_path), (".docx",))
    path = os.path.join(folder, stem + ".docx")
    write_docx(path, "Did the changes work?", doc_sections(rep))
    counts: Dict[str, int] = defaultdict(int)
    for j in rep.judged:
        for r in j.results:
            counts[r.headline.verdict] += 1
    said = ", ".join(f"{VERDICT_WORDS[v].lower()} {n}" for v, n in sorted(counts.items(), key=lambda x: x[0]))
    summary = (f"{_count(len(rep.judged), 'reason')} checked" + (f" ({said})" if said else "")
               + (f"; {_count(len(rep.unread), 'reason')} not understood" if rep.unread else "") + ".")
    judged = sum(n for v, n in counts.items() if v not in (NOT_ENOUGH, NO_VERDICT))
    first = ([] if judged else
             ["Nothing was judged: " + ("there is not enough data yet." if counts.get(NOT_ENOUGH) else
                                        "no reason in the summary could be checked.")])
    for text in first:
        log("Warning: " + text)
    keep_verdicts(rep, old_paths, new_paths, log)
    return Done(path, rep, summary, first)


def keep_verdicts(rep: "Report", old_paths: Sequence[str], new_paths: Sequence[str], log=lambda m: None) -> None:
    """The verdicts put on the change history's summary of the same two timetables (rstools.changehistory), so a
    later summary that undoes one of these changes can say what was found."""
    from rstools import changehistory as H
    found: Dict[str, str] = {}
    for j in rep.judged:
        words = "; ".join(f"{DAY_WORDS.get(r.day_type, r.day_type).lower()} "
                          f"{VERDICT_WORDS[r.headline.verdict].lower()}" for r in j.results)
        for train in j.trains:
            if words:
                found[train] = words
    if not found:
        return
    entries = H.load()
    if H.add_verdicts(entries, old_paths, new_paths, found) and not H.save(entries):
        log("Warning: the verdicts could not be kept in the change history.")
