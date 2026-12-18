"""Every route's detail from Network Rail's timetable for the day (the SCHEDULE feed Live fetches and keeps,
rstools.livefeed.schedule): each place's trains (calls and passes, operators, platforms, the busiest hour and the
next departures), how busy each stretch between timing points is (its trains in the busiest hour), and any train's
planned journey, for the network view, for the whole of Great Britain and not only the Attune XML's trains."""
from __future__ import annotations

from collections import Counter
from typing import Callable, Dict, List, Optional, Sequence, Tuple

from rstools.livefeed.schedule import Plan
from rstools.clock import DAY_SECONDS as DAY

NEXT_SHOWN = 10                     # departures listed in a place's Details


class National:
    """The day's trains (schedule.Plan) indexed for the map."""

    def __init__(self, plans: Sequence[Plan]) -> None:
        self.plans = list(plans)
        self.at: Dict[str, List[Tuple[int, int]]] = {}         # TIPLOC -> (plan index, call index)
        self.hours: Dict[Tuple[str, str], Counter] = {}        # stretch (TIPLOCs, sorted) -> hour -> trains
        self.by_headcode: Dict[str, List[int]] = {}
        self.bad: set = set()                                  # timing points placed wrongly (doubtful), left out
        self._busiest: Optional[Dict[Tuple[str, str], int]] = None
        for i, p in enumerate(self.plans):
            self.by_headcode.setdefault(p.headcode.upper(), []).append(i)
            for j, c in enumerate(p.calls):
                self.at.setdefault(c.tiploc, []).append((i, j))
            for c, d in zip(p.calls, p.calls[1:]):
                if c.tiploc == d.tiploc:
                    continue
                key = (c.tiploc, d.tiploc) if c.tiploc < d.tiploc else (d.tiploc, c.tiploc)
                self.hours.setdefault(key, Counter())[(c.at // 3600) % 24] += 1

    def busiest(self) -> Dict[Tuple[str, str], int]:
        """Each stretch's trains in its busiest hour (both ways together), none touching a point placed wrongly;
        worked out once."""
        if self._busiest is None:
            self.bad = doubtful(self.plans, gb_place)
            self._busiest = {k: max(v.values()) for k, v in self.hours.items()
                             if v and k[0] not in self.bad and k[1] not in self.bad}
        return self._busiest

    def calls(self, tip: str) -> int:
        return sum(1 for i, j in self.at.get(tip, ()) if self.plans[i].calls[j].passes is None)

    def find(self, headcode: str, t: float) -> Optional[Plan]:
        """The train with this headcode running nearest the time t."""
        got = [self.plans[i] for i in self.by_headcode.get(headcode.strip().upper(), [])]
        if not got:
            return None
        return min(got, key=lambda p: 0 if p.start <= t <= p.end else min(abs(t - p.start), abs(t - p.end)))

    def place_rows(self, tip: str, t: float, names: Callable[[str], str] = lambda s: s,
                   clock: Callable[[int], str] = str) -> List[Tuple[str, str]]:
        """A place's rows from Network Rail's timetable for its Details window: (heading, text)."""
        from rstools.naming import plural
        from rstools.trackmap.operators import key_name, operator_key
        here = [(self.plans[i], self.plans[i].calls[j], j) for i, j in self.at.get(tip, ())]
        if not here:
            return [("Network Rail's timetable", "No train is timed here today.")]
        stops = [(p, c, j) for p, c, j in here if c.passes is None]
        rows: List[Tuple[str, str]] = [("Network Rail's timetable",
                                        f"{plural(len(stops), 'call')} and {plural(len(here) - len(stops), 'pass')}"
                                        " today, all operators")]
        ops = Counter(operator_key(p.operator, getattr(p, "service", "")) for p, _c, _j in here)
        rows.append(("Operators", ", ".join(f"{key_name(o)} {n}" for o, n in ops.most_common())))
        if stops:
            times = sorted(c.at for _p, c, _j in stops)
            rows.append(("First and last call", f"{clock(times[0] % DAY)} and {clock(times[-1] % DAY)}"))
            hours = Counter((c.at // 3600) % 24 for _p, c, _j in stops)
            hour, n = max(hours.items(), key=lambda kv: (kv[1], -kv[0]))
            rows.append(("Busiest hour", f"{hour:02d}:00 to {(hour + 1) % 24:02d}:00, {plural(n, 'call')}"))
            plats = Counter(c.platform for _p, c, _j in stops if c.platform)
            if plats:
                rows.append(("Platforms", ", ".join(f"{k} ({v})" for k, v in sorted(plats.items(), key=_plat))))
        later = sorted(((c.dep if c.dep is not None else c.at), p, c, j) for p, c, j in stops
                       if j < len(p.calls) - 1 and (c.dep if c.dep is not None else c.at) % DAY >= t % DAY)
        for when, p, c, _j in later[:NEXT_SHOWN]:
            who = key_name(operator_key(p.operator, getattr(p, "service", "")))
            rows.append((f"Next {clock(when % DAY)}", f"{p.headcode} to {names(p.calls[-1].tiploc)}"
                         + (f", platform {c.platform}" if c.platform else "") + f" ({who})"))
        return rows


FASTEST = 250 / 3.6                 # m/s: a timing point no train could reach from its neighbours in the timetable
#                                     without going faster than this (250 km/h; no train in Great Britain's timetable
#                                     runs above 225) is placed wrongly (BPLAN puts a few so; they are left out)


def _leaves(c) -> Optional[int]:
    return c.dep if c.dep is not None else c.passes if c.passes is not None else c.arr


def _reaches(c) -> Optional[int]:
    return c.arr if c.arr is not None else c.passes if c.passes is not None else c.dep


def doubtful(plans: Sequence[Plan], place: Callable[[str], Optional[Tuple[float, float]]]) -> set:
    """The timing points placed wrongly: the trains' runs to and from them, timed by the timetable and measured by
    `place` (metres), typically (the median over their neighbours) need more than FASTEST even for the slowest
    train timed between the two. The worst is taken out first and its neighbours judged again without it (a point
    beside a wrongly placed one looks out of reach only because of it). Points far apart are not wrong in
    themselves: on rural and main lines timing points are often 20 to 50 km apart."""
    import math
    import statistics
    slowest: Dict[str, Dict[str, float]] = {}          # point -> neighbour -> the longest time timed between them
    gaps: Dict[Tuple[str, str], float] = {}
    for p in plans:
        for c, d in zip(p.calls, p.calls[1:]):
            a, b = c.tiploc, d.tiploc
            t0, t1 = _leaves(c), _reaches(d)
            if a == b or t0 is None or t1 is None or t1 <= t0:
                continue
            key = (a, b) if a < b else (b, a)
            if key not in gaps:
                pa, pb = place(a), place(b)
                if pa is None or pb is None:
                    continue
                gaps[key] = math.dist(pa, pb)
            secs = float(t1 - t0)
            if secs > slowest.get(a, {}).get(b, 0.0):
                slowest.setdefault(a, {})[b] = secs
                slowest.setdefault(b, {})[a] = secs
    near = {a: {b: gaps[(a, b) if a < b else (b, a)] / secs for b, secs in n.items()} for a, n in slowest.items()}
    median = {t: statistics.median(n.values()) for t, n in near.items() if n}
    bad = set()
    while median:
        fast = [t for t, m in median.items() if m > FASTEST]
        if not fast:
            break
        worst = max(fast, key=lambda t: (sum(1 for v in near[t].values() if v > FASTEST), median[t]))
        bad.add(worst)
        del median[worst]
        for other in near.pop(worst, {}):
            others = near.get(other)
            if others is None:
                continue
            others.pop(worst, None)
            if others:
                median[other] = statistics.median(others.values())
            else:
                median.pop(other, None)
    return bad


def gb_place(tip: str) -> Optional[Tuple[float, float]]:
    """A timing point's place in metres (British National Grid): the station list's, else BPLAN's."""
    from rstools.network import places as place_list
    from rstools.network import stations as station_list
    s = station_list.load().get(tip)
    if s is not None:
        return s[1], s[2]
    p = place_list.load().get(tip)
    return (p.east, p.north) if p is not None else None


def _plat(kv: Tuple[str, int]) -> Tuple[int, str]:
    k = kv[0]
    digits = "".join(ch for ch in k if ch in "0123456789")
    return (int(digits) if digits else 999, k)


def load_today(day=None) -> Optional[National]:
    """The day's national timetable as kept by Live today (None when it has not been fetched today)."""
    from rstools.livefeed import schedule
    plans = schedule.load_day(day or schedule.today())
    return National(plans) if plans else None


def plan_way(plan: Plan, place: Callable[[str], Optional[Tuple[float, float]]],
             leg: Callable[[str, str], List[Tuple[float, float]]]) -> List[Tuple[float, float]]:
    """A train's whole planned way (network units), leg after leg; `leg(a, b)` gives the way between two timing
    points (along the rails, or straight)."""
    pts = [c.tiploc for c in plan.calls if place(c.tiploc) is not None]
    way: List[Tuple[float, float]] = []
    for a, b in zip(pts, pts[1:]):
        if a == b:
            continue
        got = leg(a, b)
        way += got if not way else got[1:]
    return way
