"""The en-route passenger attaches and detaches of an Attune XML, found in its unit diagrams.

- Attach (ATT): a unit ends one passenger train at a station and next works a passenger train that runs through
  that station (it started before it). The one that carries on is the through train, the one that ended the
  portion.
- Detach (DET): a unit leaves a passenger train that runs on beyond a station and next starts a passenger train
  there. The one that runs on is the through train, the one that starts the portion.

Two trains that both end at a station and form a new one there, portions that start or finish together, and empty
stock are not associations, nor is a return working: a portion that leaves back along the line the joined train
came in on (a detach), or came in along the line the joined train leaves on (an attach), as at Eastbourne, where
the stock simply turns back (RETURN_POINTS timing points compared). Only the LTP plan is read (L, and Attune's
drafts). The diagrams' ATTTT / DETTT marks are kept as a cross-check: a join or split with no mark near it, and a
mark with no join or split near it.
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from typing import Dict, FrozenSet, List, Optional, Tuple, cast

from rstools.plainerror import because
from rstools.attune_xml import RawDiagram, RawTrain, plan_type, records, secs
from rstools.clock import DAY_SECONDS as DAY, clock, unroll
from rstools.days import days_of_mask
from rstools.naming import plural

PASSENGER_CLASSES = frozenset("129")        # headcode classes of passenger trains (5 is empty stock)
LTP = frozenset({"L", "D", ""})             # plan types read: LTP and Attune's drafts of it
MARKS = {"ATT": "ATTTT", "DET": "DETTT"}    # the diagram activity that marks each in Attune
MARK_WINDOW = 30 * 60                       # a mark this near a join or split (seconds) is its mark
RETURN_POINTS = 2                           # timing points either side compared to find a return working


class AssociationsError(Exception):
    """An XML, VPT or tracker that cannot be read for the associations check, with the reason."""


def passenger(train_id: str) -> bool:
    return bool(train_id) and train_id[0] in PASSENGER_CLASSES


@dataclass
class TrainTimes:
    """One version of a train (a <train> of the XML): its days, dates, and each call's times, continued past
    midnight from its start (seconds; arrival and departure by TIPLOC, first visit)."""
    id: str
    key: str
    days: FrozenSet[int]
    valid: Tuple[str, str]
    origin: str
    dest: str
    arr: Dict[str, int] = field(default_factory=dict)
    dep: Dict[str, int] = field(default_factory=dict)
    plat: Dict[str, str] = field(default_factory=dict)
    calls: List[str] = field(default_factory=list)      # every timing point, in order

    @property
    def start(self) -> Optional[int]:
        return self.dep.get(self.origin)


def _train_times(raw: RawTrain) -> Optional[TrainTimes]:
    a = raw.attrib
    if plan_type(a) not in LTP or not raw.legs:
        return None
    t = TrainTimes(a.get("id", "").strip(), a.get("trainKey", "").strip(), frozenset(days_of_mask(a.get("daysRun",
                   ""))), (a.get("validFrom", ""), a.get("validUntil", "")), raw.legs[0].get("origin", "").strip(),
                   raw.legs[-1].get("dest", "").strip())
    flat: List[Optional[int]] = []
    for leg in raw.legs:
        flat += [secs(leg.get("dep")), secs(leg.get("arr"))]
    times = unroll(flat)
    t.calls = [leg.get("origin", "").strip() for leg in raw.legs] + [t.dest]
    for i, leg in enumerate(raw.legs):
        o, d = leg.get("origin", "").strip(), leg.get("dest", "").strip()
        dep, arr = times[2 * i], times[2 * i + 1]
        if dep is not None:
            t.dep.setdefault(o, dep)
        if arr is not None:
            t.arr.setdefault(d, arr)
        if leg.get("depPlat"):
            t.plat.setdefault(o, leg["depPlat"].strip())
        if leg.get("arrPlat") and d not in t.plat:
            t.plat[d] = leg["arrPlat"].strip()
    return t


@dataclass
class Assoc:
    """One en-route attach or detach: its kind, station, the two trains (full ids), the days the through train
    starts on, each train's time at the station (seconds from its own start day's midnight: the through train's
    departure there, the portion's arrival for an attach or departure for a detach), and the date indicator:
    S when the portion starts the same day as the through train, N the next day, P the day before."""
    kind: str
    tiploc: str
    through: str
    portion: str
    days: FrozenSet[int]
    through_time: int
    portion_time: int
    date_ind: str = "S"
    plat: str = ""
    marked: bool = False
    diagrams: Tuple[str, ...] = ()

    @property
    def key(self) -> Tuple[str, str, str, str]:
        """What it is matched on: kind, station and the two headcodes (four characters, as the tracker writes)."""
        return self.kind, self.tiploc, self.through[:4], self.portion[:4]


@dataclass
class Found:
    """What an XML gave: the associations, the cross-check lines, the plan's dates and the station names."""
    assocs: List[Assoc]
    cross_check: List[str]
    dates: Tuple[str, str]
    names: Dict[str, str]
    trains: Dict[str, List[TrainTimes]]


def return_working(kind: str, here: str, through: TrainTimes, portion: TrainTimes) -> bool:
    """A detach whose portion leaves back along the line the through train came in on, or an attach whose portion
    came in along the line the through train leaves on: the stock turning back, not an onward train."""
    if here not in through.calls or here not in portion.calls:
        return False
    t, p = through.calls.index(here), portion.calls.index(here)
    if kind == "DET":
        back, other = through.calls[:t][::-1], portion.calls[p + 1:]
    else:
        back, other = through.calls[t + 1:], portion.calls[:p][::-1]
    n = min(RETURN_POINTS, len(back), len(other))
    return n > 0 and back[:n] == other[:n]


def _diagram_times(raw: RawDiagram):
    """Each move of a diagram with its departure and arrival continued past midnight from the diagram's start."""
    moves = [m for m in raw.moves if m.dep is not None and m.arr is not None]
    times = unroll([t for m in moves for t in (m.dep, m.arr)])
    return [(m, int(times[2 * i] or 0), int(times[2 * i + 1] or 0)) for i, m in enumerate(moves)]


def _shift(days: FrozenSet[int], by: int) -> FrozenSet[int]:
    return frozenset((d + by) % 7 for d in days)


def _mark_days(days: FrozenSet[int], when: int) -> FrozenSet[int]:
    """The days a diagram's mark can fall on: its diagram's days, and in the small hours the next day too (a mark
    is written with its clock time only, and a diagram runs on past midnight)."""
    return days | _shift(days, 1) if when < 6 * 3600 else days


def _start_day_offset(at_station: int, own_time: int) -> int:
    """How many days before the moment at the station (seconds on the diagram's clock) the train itself started:
    its own time there (seconds from its start day) past midnight counts whole days back."""
    return at_station // DAY - own_time // DAY


def find(path: str, log=lambda _m: None) -> Found:
    """The en-route passenger attaches and detaches in an Attune XML's LTP unit diagrams (see the module text)."""
    if not os.path.isfile(path):
        from rstools.fsutil import no_file
        raise AssociationsError(no_file(path))
    import xml.etree.ElementTree as ET
    by_key: Dict[str, TrainTimes] = {}
    trains: Dict[str, List[TrainTimes]] = {}
    diagrams: List[RawDiagram] = []
    names: Dict[str, str] = {}
    dates = ("", "")
    attune = False
    try:
        for kind, rec in records(path):
            if kind == "train":
                assert isinstance(rec, RawTrain)
                tt = _train_times(rec)
                if tt is not None and tt.id:
                    by_key[tt.key or f"{tt.id}#{len(by_key)}"] = tt
                    trains.setdefault(tt.id, []).append(tt)
            elif kind == "diagram":
                assert isinstance(rec, RawDiagram)
                if (rec.type or "L").upper() in LTP:
                    diagrams.append(rec)
            elif kind == "location":
                place = cast(Tuple[str, str], rec)
                names[place[0]] = place[1]
            elif kind == "meta":
                attune = True
                m = cast(Dict[str, str], rec)
                dates = (m.get("startdate", ""), m.get("enddate", ""))
    except (ET.ParseError, ValueError) as exc:
        raise AssociationsError(f"{os.path.basename(path)} could not be read as XML ({because(exc)}). Check it is a "
                                "complete Attune export.")
    except OSError as exc:
        raise AssociationsError(f"{os.path.basename(path)} could not be read ({because(exc)}).")
    if not attune:
        raise AssociationsError(f"'{os.path.basename(path)}' is not an Attune diagram XML. Choose the diagram XML "
                                "exported from Attune.")
    if not diagrams:
        raise AssociationsError(f"{os.path.basename(path)} has no LTP unit diagrams, so no attaches or detaches "
                                "can be found. Export the XML from Attune with its unit diagrams.")
    log(f"Read {plural(len(trains), 'train')} and {plural(len(diagrams), 'LTP unit diagram')} from "
        f"{os.path.basename(path)}")

    def version(train_id: str, key: str) -> Optional[TrainTimes]:
        got = by_key.get(key)
        if got is not None and got.id == train_id:
            return got
        versions = trains.get(train_id)
        return versions[0] if versions else None

    found: Dict[Tuple[str, str, str, str, str, int], Assoc] = {}
    marks: List[Tuple[str, str, int, FrozenSet[int], str]] = []
    for raw in diagrams:
        ddays = frozenset(days_of_mask(raw.days_mask))
        timed = _diagram_times(raw)
        for (a, _ad, a_arr), (b, b_dep, _ba) in zip(timed, timed[1:]):
            if not a.train or not b.train or a.train == b.train or a.dest != b.origin:
                continue
            ta, tb = version(a.train, a.key), version(b.train, b.key)
            if ta is None or tb is None or not (passenger(ta.id) and passenger(tb.id)):
                continue
            here = a.dest
            if ta.dest == here and tb.origin != here:
                kind, through, portion, t_at, p_at = "ATT", tb, ta, b_dep, a_arr
            elif ta.dest != here and tb.origin == here:
                kind, through, portion, t_at, p_at = "DET", ta, tb, a_arr, b_dep
            else:
                continue
            if return_working(kind, here, through, portion):
                continue
            t_time = through.dep.get(here)
            p_time = portion.arr.get(here) if kind == "ATT" else portion.dep.get(here)
            if t_time is None or p_time is None:
                continue
            t_off = _start_day_offset(t_at, t_time)        # days from the diagram's start to each train's start
            p_off = _start_day_offset(p_at, p_time)
            days = _shift(ddays, t_off)
            ind = {0: "S", 1: "N", -1: "P"}.get(p_off - t_off, "S")
            k = (kind, here, through.id, portion.id, ind, t_time)
            got = found.get(k)
            if got is None:
                found[k] = Assoc(kind, here, through.id, portion.id, days, t_time, p_time, ind,
                                 through.plat.get(here, ""), diagrams=(raw.key,))
            else:
                got.days = got.days | days
                if raw.key not in got.diagrams:
                    got.diagrams += (raw.key,)
        for loc, when, acts in raw.stops:
            for kind, mark in MARKS.items():
                if mark in acts and when is not None:
                    marks.append((kind, loc, when, ddays, raw.key))
    assocs = sorted(found.values(), key=lambda x: (x.tiploc, x.through_time, x.through, x.portion))
    cross: List[str] = []
    used = set()
    for x in assocs:
        on = _shift(x.days, x.through_time // DAY)          # the days it happens on (after midnight: the next)
        hit = [i for i, (k, loc, when, days, _d) in enumerate(marks)
               if k == x.kind and loc == x.tiploc and _mark_days(days, when) & on
               and min(abs(when - x.through_time) % DAY, DAY - abs(when - x.through_time) % DAY) <= MARK_WINDOW]
        x.marked = bool(hit)
        used.update(hit)
        if not hit:
            cross.append(f"{x.kind} {x.portion} / {x.through} at {names.get(x.tiploc, x.tiploc)}: no {MARKS[x.kind]} "
                         "mark on its diagrams near that time")
    for i, (kind, loc, when, _days, dname) in enumerate(marks):
        if i not in used:
            cross.append(f"{MARKS[kind]} mark on diagram {dname} at {names.get(loc, loc)} {clock(when)}: no "
                         f"{'attach' if kind == 'ATT' else 'detach'} of passenger trains found there")
    return Found(assocs, cross, dates, names, trains)
