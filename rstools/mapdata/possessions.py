"""Section 4 possessions (the Engineering Access Statement, rstools.timetable.section4) on the network view: each
section checked drawn along the rails between its ends, grey; amber while one of its possessions is in force at the
time shown; red while a train of the plan runs through it then (a clash the check found and its remarks do not
lift)."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Sequence, Tuple

WEEK = 7 * 1440                     # minutes
OFF, ON, CLASH = "off", "on", "clash"
Point = Tuple[float, float]


@dataclass
class Band:
    label: str                                  # '110.3 Three Bridges - Gatwick Airport'
    path: List[Point]                           # along the rails, in network units
    windows: List[Tuple[int, int]]              # minutes from Monday 00:00 the possession is in force
    clashes: List[Tuple[int, int, str]] = field(default_factory=list)   # (from, to, train) in those minutes


def _between(net, a: Sequence[str], b: Sequence[str]) -> Optional[List[Point]]:
    """The way along the rails between any TIPLOC of end a and of end b, from a train of the plan that runs between
    them (its placed points and the lines' shapes); None when no train does."""
    from rstools.network.model import shape_of
    for r in net.routes:
        placed = [p.loc for p in r.points if p.loc in net.places]
        ia = next((i for i, t in enumerate(placed) if t in a), None)
        ib = next((i for i, t in enumerate(placed) if t in b), None)
        if ia is None or ib is None or ia == ib:
            continue
        lo, hi = min(ia, ib), max(ia, ib)
        out: List[Point] = []
        for p, q in zip(placed[lo:hi], placed[lo + 1:hi + 1]):
            if p == q:
                continue
            got = shape_of(net.shapes, p, q) or [net.places[p], net.places[q]]
            out += got if not out else got[1:]
        return out or None
    return None


def bands(result, net) -> List[Band]:
    """Each possession the check placed (CheckResult.placed) as a band on the network `net` (rstools.network.model),
    with its windows and the clashes in them; one whose ends are not both on the network is left out."""
    out: List[Band] = []
    by_possession: Dict[int, List] = {}
    for c in getattr(result, "clashes", []):
        by_possession.setdefault(id(c.possession), []).append(c)
    for p, ends in getattr(result, "placed", []):
        if len(ends) < 2:
            continue
        path = _between(net, ends[0], ends[-1])
        if path is None:
            continue
        windows = [(w.start, w.end) for w in p.windows]
        clashes = [(c.minutes[0], c.minutes[1], c.train) for c in by_possession.get(id(p), [])]
        out.append(Band(f"{p.number} {p.section}".strip(), path, windows, clashes))
    return out


def check_plan(xml: str, vpt: str = ""):
    """The Section 4 check of an Attune XML against the rule set in use (Settings > Rules; the built-in one unless
    another is chosen), as Timing Tools runs it (section4.check). Raises section4.Section4Error with a plain message
    when no rule set can be read."""
    from rstools import rules
    from rstools.stationbook import plan_of, read_plan
    from rstools.timetable.section4 import Section4Error, check
    statement = rules.load_set()
    if statement is None:
        raise Section4Error("No Section 4 rule set could be read. Add one in Settings > Rules.")
    plan = read_plan(xml)
    return check(plan, statement, plan_of(vpt) if vpt else None)


def state_at(band: Band, minute: int) -> str:
    """A band at `minute` from Monday 00:00 (the week round): CLASH, ON or OFF."""
    def within(lo: int, hi: int) -> bool:
        return any(lo + k <= minute < hi + k or (lo == hi and minute == lo + k) for k in (-WEEK, 0, WEEK))
    if not any(within(lo, hi) for lo, hi in band.windows):
        return OFF
    return CLASH if any(within(lo, hi) for lo, hi, _t in band.clashes) else ON
