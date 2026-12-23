"""What each signalling bit means, worked out from the train describer recordings (rstools.livefeed.recording) by
trying every answer, rather than counted as messages arrive (rstools.livefeed.sclass.Learner).

For each bit that changed often enough, every berth whose trains step near its changes is tried, as the bit's signal
and as its track circuit, with the bit's value either way round:

- signal X, off at value v: each change away from v (put back to danger) comes a steady time after a train steps out
  of X, and each change to v (cleared) comes before the next train steps out of X, the bit staying at v until then;
- track circuit of Y, occupied at value v: each change to v comes a steady time after a train steps into Y, and each
  change back a steady time after it steps out.

For the steady times every lag from a couple of minutes before to a few minutes after is tried, and the one most
changes agree with is kept. Each side's agreement is measured against what chance would give with that berth's trains
(its lift: 0 no better than chance, 1 every change), and an answer's score is its weaker side's lift. The best answer is
kept when it stands clear of the next one about another berth, and still holds in each half of the recording on its
own. A track circuit just past signal X also fits 'signal X, the other way round' (the berth steps say X is followed
by Y); the track circuit is taken then.

Where a planner has added Network Rail's signalling tables, `score` says how many of the answers agree with them."""
from __future__ import annotations

import math
import re
from bisect import bisect_left, bisect_right
from dataclasses import dataclass, field
from typing import Callable, Dict, Iterable, List, Optional, Sequence, Set, Tuple

from rstools.livefeed.sclass import BitKey, Meaning
from rstools.naming import plural

LEAST_CHANGES = 6                   # a bit must change at least this often to be worked out
SCAN = 120.0                        # seconds either side of a change looked at for berths to try
TRY_BERTHS = 12                     # the berths tried for a bit (those stepping nearest its changes most often)
REPLACE_LAGS = (-30.0, 10.0)        # a step out of X this long before (negative) or after a signal's change to danger
OCCUPY_LAGS = (-15.0, 15.0)         # ... a step into Y, round a track circuit's change to occupied
CLEARS_LAGS = (-180.0, 10.0)        # ... a step out of Y, round its change to clear (the train's length behind)
TOGETHER = 3.0                      # a change this near a train stepping into the berth is its track, not its signal
SHARP = 4.0                         # seconds either side of the steady lag a change still agrees
CLEARS_SLACK = 10.0                 # ... for a track circuit clearing (the train's length)
CLEARED_BEFORE = (1.0, 600.0)       # a signal clears this long before the next train steps past it
LEAST_LIFT = 0.5                    # an answer is kept from this score...
HALF_LIFT = 0.4                     # ... when each half of the recording alone gives at least this
TRACK_FIRST = 0.9                   # a track circuit is taken over its signal-the-other-way-round within this


class SignallingError(ValueError):
    """The recordings cannot be worked through, with the reason in words."""


@dataclass
class Area:
    """One TD area's recording: its berth steps (seconds, from, to) and each bit's changes (seconds, new value)."""
    steps: List[Tuple[float, str, str]] = field(default_factory=list)
    changes: Dict[Tuple[int, int], List[Tuple[float, int]]] = field(default_factory=dict)
    first: float = math.inf
    last: float = 0.0

    @property
    def seconds(self) -> float:
        return max(self.last - self.first, 1.0)


def gather(messages: Iterable[Tuple[int, str, str, str, str, str]]) -> Dict[str, Area]:
    """The recordings' messages by area: berth steps (CA), and bit changes heard as SF against the byte heard before
    (a refresh, SG or SH, sets the bytes only)."""
    areas: Dict[str, Area] = {}
    data: Dict[Tuple[str, int], int] = {}
    for ms, area, kind, a, b, _descr in messages:
        t = ms / 1000.0
        got = areas.get(area)
        if got is None:
            got = areas[area] = Area()
        got.first, got.last = min(got.first, t), max(got.last, t)
        if kind == "CA":
            if b:
                got.steps.append((t, a, b))
            continue
        if kind not in ("SF", "SG", "SH"):
            continue
        try:
            address, raw = int(a, 16), bytes.fromhex(b)
        except ValueError:
            continue
        if len(raw) != (1 if kind == "SF" else 4) or not 0 <= address <= 255:
            continue
        for i, byte in enumerate(raw):
            at = address + i
            if at > 255:
                break
            old = data.get((area, at))
            data[(area, at)] = byte
            if kind != "SF" or old is None or old == byte:
                continue
            for bit in range(8):
                if (old ^ byte) >> bit & 1:
                    got.changes.setdefault((at, bit), []).append((t, byte >> bit & 1))
    for got in areas.values():
        got.steps.sort()
    return areas


# ------------------------------------------------------------------------------------------- measuring
def _peak(times: Sequence[float], events: Sequence[float], lo: float, hi: float, slack: float) -> Tuple[int, float]:
    """(how many changes, the lag): the lag (event time less change time, from lo to hi) the most changes have an
    event within `slack` of."""
    pairs = []
    for i, c in enumerate(times):
        j = bisect_left(events, c + lo - slack)
        while j < len(events) and events[j] <= c + hi + slack:
            pairs.append((events[j] - c, i))
            j += 1
    pairs.sort()
    best, best_lag = 0, 0.0
    held: Dict[int, int] = {}
    left = 0
    for lag, i in pairs:
        held[i] = held.get(i, 0) + 1
        while pairs[left][0] < lag - 2 * slack:
            k = pairs[left][1]
            held[k] -= 1
            if not held[k]:
                del held[k]
            left += 1
        centre = lag - slack
        if len(held) > best and lo <= centre <= hi:
            best, best_lag = len(held), centre
    return best, best_lag


def _within(times: Sequence[float], events: Sequence[float], lag: float, slack: float) -> int:
    """How many changes have an event within `slack` of `lag` after them."""
    n = 0
    for c in times:
        j = bisect_left(events, c + lag - slack)
        if j < len(events) and events[j] <= c + lag + slack:
            n += 1
    return n


def _cleared(changes: Sequence[Tuple[float, int]], level: int, events: Sequence[float],
             entered: Sequence[float]) -> Tuple[int, int]:
    """(changes to `level`, of them how many are followed by an event within CLEARED_BEFORE with the bit staying at
    `level` until the event; a change as a train steps into the berth (`entered`) is not one)."""
    n = fits = 0
    for k, (c, v) in enumerate(changes):
        if v != level:
            continue
        n += 1
        i = bisect_left(entered, c - TOGETHER)
        if i < len(entered) and entered[i] <= c + TOGETHER:
            continue
        j = bisect_right(events, c + CLEARED_BEFORE[0])
        if j < len(events) and events[j] <= c + CLEARED_BEFORE[1]:
            stays_to = changes[k + 1][0] if k + 1 < len(changes) else math.inf
            if stays_to >= events[j] - SHARP:
                fits += 1
    return n, fits


def _chance(rate: float, width: float) -> float:
    return 1.0 - math.exp(-rate * width)


def _lift(fits: int, n: int, chance: float) -> float:
    if n <= 0 or chance >= 1.0:
        return 0.0
    return max(0.0, (fits / n - chance) / (1.0 - chance))


@dataclass
class Answer:
    kind: str                       # 'signal' or 'track'
    berth: str
    level: int
    score: float
    fits: int
    lags: Tuple[float, float]       # the steady lag of each side (a signal's clearing side: 0)


def _try(kind: str, berth: str, level: int, changes: Sequence[Tuple[float, int]], outs: Dict[str, List[float]],
         ins: Dict[str, List[float]], seconds: float, lags: Optional[Tuple[float, float]] = None) -> Answer:
    """One answer measured over these changes (at its given lags, else at the best ones found)."""
    out = outs.get(berth, [])
    if kind == "signal":
        back = [c for c, v in changes if v != level]
        if lags is None:
            fits_a, lag_a = _peak(back, out, REPLACE_LAGS[0], REPLACE_LAGS[1], SHARP)
        else:
            lag_a = lags[0]
            fits_a = _within(back, out, lag_a, SHARP)
        lift_a = _lift(fits_a, len(back), _chance(len(out) / seconds, 2 * SHARP))
        n_b, fits_b = _cleared(changes, level, out, ins.get(berth, []))
        lift_b = _lift(fits_b, n_b, _chance(len(out) / seconds, CLEARED_BEFORE[1] - CLEARED_BEFORE[0]))
        return Answer(kind, berth, level, min(lift_a, lift_b), min(fits_a, fits_b), (lag_a, 0.0))
    into = ins.get(berth, [])
    taken = [c for c, v in changes if v == level]
    freed = [c for c, v in changes if v != level]
    if lags is None:
        fits_a, lag_a = _peak(taken, into, OCCUPY_LAGS[0], OCCUPY_LAGS[1], SHARP)
        fits_b, lag_b = _peak(freed, out, CLEARS_LAGS[0], CLEARS_LAGS[1], CLEARS_SLACK)
    else:
        lag_a, lag_b = lags
        fits_a, fits_b = _within(taken, into, lag_a, SHARP), _within(freed, out, lag_b, CLEARS_SLACK)
    lift_a = _lift(fits_a, len(taken), _chance(len(into) / seconds, 2 * SHARP))
    lift_b = _lift(fits_b, len(freed), _chance(len(out) / seconds, 2 * CLEARS_SLACK))
    return Answer(kind, berth, level, min(lift_a, lift_b), min(fits_a, fits_b), (lag_a, lag_b))


def solve_area(area: Area) -> Dict[Tuple[int, int], Meaning]:
    """Each bit's meaning worked out in one area ((address, bit) -> Meaning; bits with no clear answer are left
    out)."""
    outs: Dict[str, List[float]] = {}
    ins: Dict[str, List[float]] = {}
    follows: Set[Tuple[str, str]] = set()
    times = [s[0] for s in area.steps]
    for t, a, b in area.steps:
        if a:
            outs.setdefault(a, []).append(t)
        ins.setdefault(b, []).append(t)
        if a:
            follows.add((a, b))
    found: Dict[Tuple[int, int], Meaning] = {}
    for key, changes in sorted(area.changes.items()):
        if len(changes) < LEAST_CHANGES:
            continue
        near: Dict[str, int] = {}
        for c, _v in changes:
            for j in range(bisect_left(times, c - SCAN), bisect_right(times, c + SCAN)):
                _t, a, b = area.steps[j]
                for berth in (a, b) if a else (b,):
                    near[berth] = near.get(berth, 0) + 1
        tried = sorted(near, key=lambda x: (-near[x], x))[:TRY_BERTHS]
        answers = [_try(kind, berth, level, changes, outs, ins, area.seconds)
                   for berth in tried for kind in ("signal", "track") for level in (0, 1)]
        answers.sort(key=lambda x: (-x.score, x.kind == "signal", x.berth, x.level))
        if not answers or answers[0].score < LEAST_LIFT:
            continue
        best = answers[0]
        if best.kind == "signal":                    # (a track circuit just past it, the other way round)
            pair = [x for x in answers if x.kind == "track" and x.level != best.level and
                    (best.berth, x.berth) in follows and x.score >= TRACK_FIRST * best.score]
            best = pair[0] if pair else best
        partners = {(x.kind, x.berth) for x in answers if x.level != best.level and x.kind != best.kind and
                    ((best.berth, x.berth) in follows if best.kind == "signal" else (x.berth, best.berth) in follows)}
        rival = max((x.score for x in answers if x.berth != best.berth and (x.kind, x.berth) not in partners),
                    default=0.0)
        mid = (changes[0][0] + changes[-1][0]) / 2
        halves = [[c for c in changes if c[0] < mid], [c for c in changes if c[0] >= mid]]
        if any(_try(best.kind, best.berth, best.level, h, outs, ins, area.seconds / 2, best.lags).score < HALF_LIFT
               for h in halves):
            continue
        sure = best.score * min(1.0, 2.0 * (1.0 - rival / best.score))
        if sure < LEAST_LIFT:
            continue
        found[key] = Meaning(best.kind, best.berth, best.level, best.fits, len(changes), round(sure, 3),
                             "recordings")
    return found


def solve(messages: Iterable[Tuple[int, str, str, str, str, str]],
          said: Callable[[str], None] = lambda _s: None) -> Tuple[Dict[BitKey, Meaning], Dict[str, int]]:
    """Every area's bits worked out: (meanings by bit, how many bits changed often enough in each area)."""
    areas = gather(messages)
    out: Dict[BitKey, Meaning] = {}
    tried: Dict[str, int] = {}
    for name in sorted(areas):
        area = areas[name]
        tried[name] = sum(1 for c in area.changes.values() if len(c) >= LEAST_CHANGES)
        if not tried[name]:
            continue
        got = solve_area(area)
        said(f"{name}: {len(got)} of {plural(tried[name], 'bit')} worked out")
        for (address, bit), m in got.items():
            out[(name, address, bit)] = m
    return out, tried


# ------------------------------------------------------------------------------------------- against the tables
def _number(text: str) -> Optional[int]:
    m = re.search(r"(\d+)", text or "")
    return int(m.group(1)) if m else None


@dataclass
class Score:
    """How the answers compare with Network Rail's tables, in the areas a table covers."""
    areas: List[str] = field(default_factory=list)
    agree: int = 0                  # answers the table says the same of (a signal, or a route set from that signal,
    differ: int = 0                 # or a track for a track section) ... and the rest
    signals_found: int = 0          # the table's signals that changed often enough: worked out right...
    signals_wrong: int = 0          # ... given another meaning...
    signals_missed: int = 0         # ... or none


def score(found: Dict[BitKey, Meaning], table: Dict[BitKey, Meaning], changed: Iterable[BitKey]) -> Score:
    changed = list(changed)
    out = Score(sorted({k[0] for k in table} & ({k[0] for k in found} | {k[0] for k in changed})))
    for key, m in found.items():
        t = table.get(key)
        if t is None or t.kind == "other":
            continue
        same = ((t.kind in ("signal", "route") and m.kind == "signal" and _number(t.berth) == _number(m.berth))
                or (t.kind == "section" and m.kind == "track"))
        if same:
            out.agree += 1
        else:
            out.differ += 1
    for key in changed:
        t = table.get(key)
        if t is None or t.kind != "signal":
            continue
        got = found.get(key)
        if got is None:
            out.signals_missed += 1
        elif got.kind == "signal" and _number(got.berth) == _number(t.berth):
            out.signals_found += 1
        else:
            out.signals_wrong += 1
    return out


def score_words(s: Score) -> str:
    if not s.areas:
        return "No signalling table covers the areas recorded."
    shown = s.agree + s.differ
    found = s.signals_found + s.signals_wrong + s.signals_missed
    share = f" ({round(100 * s.agree / shown)}%)" if shown else ""
    return (f"Against Network Rail's tables ({', '.join(s.areas)}): {s.agree} of {plural(shown, 'answer')} agree"
            f"{share}; of {plural(found, 'signal')} in the tables that changed often enough, {s.signals_found} "
            f"were worked out right, {s.signals_wrong} given another meaning and {s.signals_missed} not worked out.")
