"""How a crew gets from the train it leaves to the next (or to one from the train before), read from its turn: TRENT
prints a line for each leg that is no work, its activity PASS (travel on a train, the headcode beside it), TAXI or
S/CAR, with when it leaves and, on the line below, where and when it arrives. The turns come from the crew turns list
(`crew_turns`, each version's work); a turn that shows no such line between two places does not say how the crew gets
there, and nothing is worked out in its place."""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from typing import Dict, FrozenSet, Iterable, List, Optional, Tuple

from .prints import CHOICES, Version

LEGS = {"PASS": "PASS", "TAXI": "Taxi", "S/CAR": "Staff car"}       # a leg's activity and how the report writes it
# what a turn does at a change of train, as far as it says
TRAVELS, ELSEWHERE, SIGNS, STAYS, CHOICE = "travels", "elsewhere", "signs", "stays", "choice"
DAY = 86400


@dataclass(frozen=True)
class Leg:
    how: str                    # LEGS' key
    train: str                  # PASS: the headcode ('' when not given)
    start: str                  # the print's place names
    dep: int                    # seconds, on past 24:00
    end: str = ""               # '' and None: the print does not say
    arr: Optional[int] = None


@dataclass(frozen=True)
class Change:
    """A turn leaving a train it worked (or joining one): where, when, and how the crew goes on (or came)."""
    turn: str                   # 'BHD 101 SX (DVR)'
    place: str
    at: int                     # seconds into the day
    days: FrozenSet[int]
    what: str                   # TRAVELS...
    legs: Tuple[Leg, ...] = ()
    other: str = ""             # ELSEWHERE: the other place


@dataclass
class Changes:
    leaving: Dict[str, List[Change]] = field(default_factory=lambda: defaultdict(list))     # headcode -> where left
    joining: Dict[str, List[Change]] = field(default_factory=lambda: defaultdict(list))
    without_work: int = 0       # turn versions kept before 4.57.0: their lines were not kept


@dataclass
class _Part:
    """One thing a turn does, in order: a train worked, a leg travelled, a train prepared, a choice of work."""
    kind: str                   # 'work', 'leg', 'other', 'choice'
    start: str = ""
    end: str = ""
    leg: Optional[Leg] = None
    steps: Tuple[int, Optional[int]] = (0, None)
    at: int = 0                 # its first line


def _parts(v: Version) -> List[_Part]:
    from .reliefs import stretches
    work = {i: j for i, j in stretches(v)}
    out: List[_Part] = []
    until = -1                                      # the last line of the train being worked
    for i, s in enumerate(v.steps):
        if i in work:
            j = work[i]
            out.append(_Part("work", s.place, v.steps[j].place if j is not None else "", None, (i, j)))
            until = j if j is not None else i
        elif s.code in CHOICES:
            out.append(_Part("choice"))
        elif s.code in LEGS and s.dep is not None:
            after = v.steps[i + 1] if i + 1 < len(v.steps) else None
            there = after is not None and after.arr is not None and not after.arr.info and bool(after.place)
            leg = Leg(s.code, s.train, s.place, s.dep.secs, after.place if after is not None and there else "",
                      after.arr.secs if after is not None and after.arr is not None and there else None)
            last, at = out[-1].leg if out else None, i
            if last is not None and last.how == leg.how and last.train and last.train == leg.train and (
                    last.end == leg.start):         # (one train, with a line for each place it calls at)
                leg = Leg(last.how, last.train, last.start, last.dep, leg.end, leg.arr)
                at = out.pop().at
            out.append(_Part("leg", leg.start, leg.end, leg, at=at))
        elif i > until and s.train and s.place:     # (prepared or put away: the crew is there)
            out.append(_Part("other", s.place, s.place))
    return out


def _going(parts: List[_Part], n: int, step: int) -> Tuple[str, Tuple[Leg, ...], str]:
    """(what, legs, other place) of the crew after (step 1) or before (step -1) the train worked at parts[n]."""
    here = parts[n].end if step > 0 else parts[n].start
    legs: List[Leg] = []
    i = n + step
    while 0 <= i < len(parts):
        leg = parts[i].leg
        if leg is None:
            break
        legs.append(leg)
        i += step
    if legs:
        return TRAVELS, tuple(legs if step > 0 else reversed(legs)), ""
    if not 0 <= i < len(parts):
        return SIGNS, (), ""
    if parts[i].kind == "choice":
        return CHOICE, (), ""
    there = parts[i].start if step > 0 else parts[i].end
    return (ELSEWHERE, (), there) if there and there != here else (STAYS, (), "")


def changes(rows: Iterable[dict]) -> Changes:
    """Every train the turns kept leave and join, by headcode (crew_turns rows)."""
    from rstools.berthing.splitcrew import _days, _turn
    from .turnsplits import version_of
    out = Changes()
    for row in rows:
        v = version_of(row)
        if v is None:
            out.without_work += 1
            continue
        parts, name, days = _parts(v), _turn(row), frozenset(_days(row.get("Days", "")))
        for n, p in enumerate(parts):
            if p.kind != "work":
                continue
            joined, left = v.steps[p.steps[0]], v.steps[p.steps[1]] if p.steps[1] is not None else None
            head = joined.train[:4].upper()
            if joined.dep is not None:
                out.joining[head].append(Change(name, joined.place, joined.dep.secs % DAY, days, *_going(parts, n, -1)))
            if left is not None and left.arr is not None:
                out.leaving[head].append(Change(name, left.place, left.arr.secs % DAY, days, *_going(parts, n, 1)))
    return out


def minutes(legs: Tuple[Leg, ...]) -> Optional[float]:
    """From when the crew sets off to when it gets there; None when the print does not say."""
    if not legs or legs[-1].arr is None:
        return None
    return round((legs[-1].arr - legs[0].dep) / 60, 1)


@dataclass(frozen=True)
class Journey:
    """How a turn gets from a train it leaves to the next it joins."""
    needs: int                  # the seconds it must have before the next train leaves
    text: str                   # 'PASS on 2Y20', 'Taxi, 15 min'


def journey(v: Version, i: int, j: int) -> Optional[Journey]:
    """The turn's own journey between its i-th and j-th trains worked (reliefs.stretches), as the time it needs: for
    PASS all of it from the train to be caught, for a taxi or staff car its booked minutes. None when it shows none,
    or one that does not fit between them. (Legs in another part of a choice of work are not this crew's.)"""
    from .reliefs import choices, stretches
    work, which = stretches(v), choices(v)
    (first, end), then = work[i], work[j][0]
    left, joins = v.steps[end].arr if end is not None else None, v.steps[then].dep
    if left is None or joins is None:
        return None
    mine = {"", which[first], which[then]}
    road, catch, said = 0, None, []
    for p in _parts(v):
        leg = p.leg
        if leg is None or not first < p.at < then or which[p.at] not in mine:
            continue
        if leg.how == "PASS":
            catch = leg.dep - road if catch is None else catch
            said.append(f"{LEGS[leg.how]} on {leg.train}" if leg.train else LEGS[leg.how])
            continue
        if leg.arr is None:
            return None
        if catch is None:
            road += leg.arr - leg.dep
        said.append(f"{LEGS[leg.how]}, {round((leg.arr - leg.dep) / 60, 1):g} min")
    needs = road if catch is None else joins.secs - catch
    if not said or not 0 <= needs <= joins.secs - left.secs:
        return None
    return Journey(needs, ", then ".join(said))


def legs_text(legs: Tuple[Leg, ...]) -> str:
    """'PASS on 2Y20, Lham 10:56 to Barnham 11:05, then Taxi, Barnham 11:20 to Bognor 11:35'."""
    from rstools.clock import clock_half
    return ", then ".join(
        f"{LEGS[x.how]}{f' on {x.train}' if x.train else ''}, {x.start} {clock_half(x.dep)}"
        + (f" to {x.end} {clock_half(x.arr)}" if x.end else "") for x in legs)
