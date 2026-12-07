"""Marks on the network for other tools' results: each a place (TIPLOC), a state (its colour), a count and a few
lines of words for its card.

* Live View: every item that says where it is (LiveItem.where: TIPLOCs or place names, such as a CWN location tab's
  name, a Section 4 clash's ends, an association's station or a TPR breach's section), marked in the worst state of
  the items there (an issue, then removed, changed, added).
* Stabling: the units each place has overnight, from the day's trains (where each unit diagram's last train ends).
* A diagram's day: the trains one unit diagram works, in order, so the network can draw its whole day and pick the
  one it is on.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

from rstools.live.model import ADDED, CHANGED, ISSUE, REMOVED, SAME

STABLED = "stabled"                 # a mark's state for overnight stabling counts
ORDER = {ISSUE: 4, REMOVED: 3, CHANGED: 2, ADDED: 1, SAME: 0, STABLED: 0}
COLOURS = {ISSUE: "#C0392B", REMOVED: "#8E44AD", CHANGED: "#E0902F", ADDED: "#2E8B57", SAME: "#7F8C8D",
           STABLED: "#3F7CB8"}
LINES_SHOWN = 6                     # lines of words a mark's card shows (then '... and N more')


@dataclass
class Mark:
    tip: str
    state: str
    count: int = 0
    lines: List[str] = field(default_factory=list)

    @property
    def colour(self) -> str:
        return COLOURS.get(self.state, COLOURS[SAME])

    def card(self, name: str) -> List[Tuple[str, str]]:
        rows: List[Tuple[str, str]] = [(name, "title")]
        rows += [(line, "") for line in self.lines[:LINES_SHOWN]]
        if len(self.lines) > LINES_SHOWN:
            rows.append((f"... and {len(self.lines) - LINES_SHOWN} more", ""))
        return rows


def place_of(net, text: str) -> Optional[str]:
    """The network place (TIPLOC) a TIPLOC or a place's name means, or None when the network has none such."""
    from rstools.network.model import _Names, _norm
    text = (text or "").strip()
    if not text:
        return None
    if text.upper() in net.places:
        return text.upper()
    want = _norm(text)
    named = [(tip, _norm(net.names.get(tip, tip))) for tip in net.places]
    hit = next((tip for tip, n in named if n == want), None)
    if hit is not None:
        return hit
    stations = [(net.names.get(t, t), t) for t in net.places if net.stations.get(t)]
    got, rest = _Names(stations, net.places, unique=True).match(text, loose=False)
    return got if got is not None and not rest else None


def live_marks(items: Iterable, net) -> Tuple[List[Mark], int]:
    """(the marks of the Live View items that differ, the busiest first; how many such items the network has no
    place for). An item with no `where` is left out."""
    found: Dict[str, Mark] = {}
    lost = 0
    for it in items:
        where = tuple(getattr(it, "where", ()) or ())
        if not where or it.state == SAME:
            continue
        tips = list(dict.fromkeys(t for t in (place_of(net, w) for w in where) if t))
        if not tips:
            lost += 1
            continue
        for tip in tips:
            m = found.setdefault(tip, Mark(tip, it.state))
            if ORDER.get(it.state, 0) > ORDER.get(m.state, 0):
                m.state = it.state
            m.count += 1
            m.lines.append(f"{it.label}: {it.status}" if it.status else it.label)
    return sorted(found.values(), key=lambda m: (-ORDER.get(m.state, 0), -m.count, m.tip)), lost


def stabling(net, day: Optional[int] = None) -> List[Mark]:
    """Each place's units overnight: where each unit's last train of the day ends (on `day`, 0 = Monday, when
    given), the most first."""
    last: Dict[str, Tuple[float, str, str]] = {}           # unit -> (end, TIPLOC, fleet)
    for r in net.routes:
        if day is not None and hasattr(r, "runs") and not r.runs(day):
            continue
        if not r.points or not r.units:
            continue
        fleets = list(getattr(r, "fleets", ())) + [""] * len(r.units)
        for unit, fleet in zip(r.units, fleets):
            if unit and (unit not in last or r.end > last[unit][0]):
                last[unit] = (r.end, r.points[-1].loc, fleet)
    found: Dict[str, Mark] = {}
    for unit, (_end, tip, fleet) in sorted(last.items()):
        if tip not in net.places:
            continue
        m = found.setdefault(tip, Mark(tip, STABLED))
        m.count += 1
        m.lines.append(f"{fleet} {unit}".strip())
    for m in found.values():
        from rstools.naming import plural
        m.lines.insert(0, f"{plural(m.count, 'unit')} here overnight")
    return sorted(found.values(), key=lambda m: (-m.count, m.tip))


def unit_day(net, unit: str, day: Optional[int] = None) -> List[int]:
    """The trains (net.routes indexes) one unit works through the day, in order."""
    unit = (unit or "").strip()
    got = [i for i, r in enumerate(net.routes) if unit and unit in (r.units or ())
           and (day is None or not hasattr(r, "runs") or r.runs(day))]
    return sorted(got, key=lambda i: net.routes[i].start)


def on_now(net, indexes: Sequence[int], t: float) -> Optional[int]:
    """Which of the unit's trains it is on (or last ran) at t: the one running, else the last to have started."""
    best = None
    for i in indexes:
        r = net.routes[i]
        if r.start <= t <= r.end:
            return i
        if r.start <= t:
            best = i
    return best if best is not None else (indexes[0] if indexes else None)
