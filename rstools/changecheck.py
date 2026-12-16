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
import math
import random
import re
import statistics
from collections import defaultdict
from dataclasses import dataclass, field
from typing import Callable, Dict, List, Optional, Sequence, Tuple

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
DISRUPTED = 0.05                 # the comparison trains' worst share of days (by Time to 15) left out of the headline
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
        xmas, boxing = xmas + _dt.timedelta(days=2), boxing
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
    one day once there are 20; none before)."""
    if len(t15_by_day) < 20:
        return []
    n = max(1, int(len(t15_by_day) * DISRUPTED))
    return sorted(sorted(t15_by_day, key=lambda d: (t15_by_day[d], d))[:n])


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


def _late(p) -> Optional[int]:
    return p.late


def run_figures(points: Sequence, arrived: Optional[int], aim: Aim) -> RunFigures:
    """One run's figures (`points`: rstools.livefeed.delays.Point, in running order; `arrived`: seconds late at
    destination, None when no arrival was recorded) for an aim."""
    out = RunFigures()
    if arrived is not None:
        out.destination = min(max(arrived, 0), CAP) / 60
        out.t15_ok = arrived < 900
    recorded = [p for p in points if p.late is not None and p.actual is not None]
    if aim.kind == PLACE and aim.places:
        at = next((i for i, p in enumerate(recorded) if p.loc == aim.places[0]), None)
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


def _ends(recorded: Sequence, places: Sequence[str]):
    """The first and last points a journey time is measured between: the two places named, else the first and last
    recorded."""
    if not recorded:
        return None, None
    if len(places) >= 2:
        a = next((p for p in recorded if p.loc == places[0]), None)
        b = next((p for p in reversed(recorded) if p.loc == places[-1]), None)
        return a, b
    if len(places) == 1:
        b = next((p for p in reversed(recorded) if p.loc == places[0]), None)
        return recorded[0], b
    return recorded[0], recorded[-1]


DECIDING = {PLACE: "gained", DESTINATION: "destination", JOURNEY: "journey", RESILIENCE: "recovered"}
MEDIAN_MEASURES = {"journey", "arrival_clock"}


def daily(runs: Sequence[Tuple[_dt.date, RunFigures]], measure: str) -> Dict[_dt.date, float]:
    """Each day's figure for a group: the average of its runs' values (the median for journey times), days with no
    value left out."""
    by_day: Dict[_dt.date, List[float]] = defaultdict(list)
    for d, f in runs:
        v = getattr(f, measure)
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
