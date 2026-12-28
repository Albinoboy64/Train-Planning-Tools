"""Reader for the Attune rolling-stock diagram XML ('diagramExchange', Tracsis TTVP interface).

Only the parts the stats pack needs are kept: trains (legs with times, public times,
platforms and stop/pass flags), location names and unit diagrams (for day checks).
Plan types: 'L' (LTP), 'S' (STP) and drafts (other plan types, or provisional="true") are all
read; where versions overlap, STP is used before a draft, and a draft before LTP.
"""
from __future__ import annotations

import os
import xml.etree.ElementTree as ET
from collections import defaultdict
from dataclasses import dataclass, field
from typing import Dict, Iterable, List, Optional, Set, Tuple, cast

from rstools.plainerror import because
from rstools import attune_xml as AX
from rstools.attune_xml import secs
from rstools.days import days_of_mask


class AttuneError(Exception):
    pass




@dataclass
class Leg:
    origin: str
    dep: int
    dest: str
    arr: int
    dep_pub: Optional[int]
    arr_pub: Optional[int]
    origin_stop: bool          # False when the train passes the origin of this leg
    dest_stop: bool
    origin_pass_kind: str      # '', 'P' (pass) or 'N' (non-passenger / operational stop)
    dest_pass_kind: str


@dataclass
class Train:
    id: str
    days: Set[int]
    plan: str
    legs: List[Leg] = field(default_factory=list)


@dataclass
class UnitDiagram:
    """An Attune unit diagram: its depot / number, days, end-of-diagram notes (the next-day
    working, e.g. 'BI20 04+29ThO (F)', or 'Stabld') and its WASH / CET / FUEL activities."""
    depot: str
    number: str
    days: Set[int]
    notes: List[str] = field(default_factory=list)
    activities: Dict[str, int] = field(default_factory=dict)
    plan: str = ""              # 'L' (LTP) / 'S' (STP): an XML can hold both versions of a diagram for a day
    start: str = ""             # (18 Dec 2026) the dates it runs between, 'yyyy-mm-dd' ('' when not given), so the
    end: str = ""               # parts of a date split are told apart as the other readers tell them (on_day)

    @property
    def key(self) -> str:
        return f"{self.depot}{self.number}"


@dataclass
class AttuneData:
    path: str
    plan: str
    start: str
    end: str
    locations: Dict[str, str]
    trains: Dict[str, List[Train]]          # headcode -> versions (LTP/STP, different days)
    diagram_days: Set[int]
    warnings: List[str]
    unit_diagrams: List[UnitDiagram] = field(default_factory=list)

    def train_days(self) -> Set[int]:
        """The days the trains run (whatever the unit diagrams cover)."""
        return {d for versions in self.trains.values() for t in versions for d in t.days}

    def days(self) -> Set[int]:
        if self.diagram_days:
            return set(self.diagram_days)
        out = set()
        for versions in self.trains.values():
            for t in versions:
                out |= t.days
        return out


def parse_attune_xml(path: str) -> AttuneData:
    from rstools.fsutil import long_path
    path = long_path(path)              # files in very deep folders
    try:
        return from_records(path, AX.records(path))
    except ET.ParseError as exc:
        raise AttuneError(f"'{os.path.basename(path)}' could not be read as XML ({because(exc)}). Check it is a "
                          "complete Attune export.")
    except OSError as exc:
        raise AttuneError(f"'{os.path.basename(path)}' could not be opened: {because(exc)}")


def from_records(path: str, records: Iterable[AX.Record]) -> AttuneData:
    """The Stats Pack's view of an Attune XML's records (rstools.attune_xml.records): every train with a timed
    leg, by headcode (a leg without times and a train without legs are left out with a warning), and every unit
    diagram's days, end-of-diagram notes and WASH / CET / FUEL activities."""
    warnings: List[str] = []
    locations: Dict[str, str] = {}
    trains: Dict[str, List[Train]] = defaultdict(list)
    diagram_days: Set[int] = set()
    meta: Dict[str, str] = {}
    units: List[UnitDiagram] = []
    for kind, item in records:
        if kind == "diagram":
            raw = cast(AX.RawDiagram, item)
            days = days_of_mask(raw.days_mask)
            diagram_days |= days
            units.append(UnitDiagram(raw.depot, raw.number, days, list(raw.notes),
                                     {a: n for a, n in raw.activities.items() if a in ("WASH", "CET", "FUEL")},
                                     plan=raw.type, start=raw.start, end=raw.end))
        elif kind == "train":
            rt = cast(AX.RawTrain, item)
            a = rt.attrib
            train = Train(id=a.get("id", ""), days=days_of_mask(a.get("daysRun", "")), plan=AX.plan_type(a))
            for leg in rt.legs:
                dep, arr = secs(leg.get("dep")), secs(leg.get("arr"))
                if dep is None or arr is None:
                    warnings.append(f"Train {train.id}: a leg without times was ignored.")
                    continue
                ok, dk = leg.get("depStopType", ""), leg.get("arrStopType", "")
                train.legs.append(Leg(
                    origin=leg.get("origin", ""), dep=dep, dest=leg.get("dest", ""), arr=arr,
                    dep_pub=secs(leg.get("depPub")), arr_pub=secs(leg.get("arrPub")),
                    origin_stop=ok != "P", dest_stop=dk != "P", origin_pass_kind=ok, dest_pass_kind=dk))
            if train.legs:
                _unroll(train)
                trains[train.id].append(train)
            else:
                warnings.append(f"Train {train.id} has no legs and was ignored.")
        elif kind == "location":
            tip, name = cast(Tuple[str, str], item)
            locations[tip] = name
        elif kind == "meta":
            meta = cast(Dict[str, str], item)
    if not meta:
        raise AttuneError(f"'{os.path.basename(path)}' is not an Attune diagram XML. Choose the diagram XML exported "
                          "from Attune.")
    if not trains:
        raise AttuneError(f"'{os.path.basename(path)}' has no trains. Export the XML from Attune with its trains and "
                          "choose it again.")
    return AttuneData(path=path, plan=meta.get("plantype", ""), start=meta.get("startdate", ""),
                      end=meta.get("enddate", ""), locations=locations, trains=dict(trains),
                      diagram_days=diagram_days, warnings=warnings, unit_diagrams=units)


def _unroll(t: Train):
    """Leg times after midnight continue past 24:00 so they always increase: rstools.clock.unroll, the rule every
    reader of train times uses (IMP-04; the same times as this module's own copy gave for all 17,015 trains of
    the owner's four real Attune XMLs)."""
    from rstools.clock import unroll_calls
    attrs = ("dep", "dep_pub", "arr", "arr_pub")
    times = unroll_calls([getattr(leg, a) for leg in t.legs for a in attrs])
    for i, leg in enumerate(t.legs):
        for k, a in enumerate(attrs):
            setattr(leg, a, times[4 * i + k])
