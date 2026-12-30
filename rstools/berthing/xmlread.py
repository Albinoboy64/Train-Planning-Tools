"""The parts of an Attune diagram XML a berthing chart needs: every train version (by its trainKey) with the
platform at each call, and every unit diagram with its moves, coupled units and end-of-diagram notes (the
next-day working, e.g. 'BI8 05+03TO (R)')."""
from __future__ import annotations

import os
import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field, replace
from typing import Dict, Iterable, List, Optional, Set, Tuple, cast

from rstools.plainerror import because
from rstools.days import days_of_mask
from rstools.attune_xml import RawDiagram, Record as AttuneRecord, timed_moves
from rstools.stationbook import Call, _calls

# (5.0.21) words Attune runs together where it cut a long name ('Three BridgesTilgate Sdgs'), parted for the
# chart's Notes; three small letters before the capital, so a name such as 'MacDonald' is left as it is
RUN_TOGETHER = re.compile(r"(?<=[a-z]{3})(?=[A-Z][a-z])")


class BerthingError(Exception):
    pass


@dataclass
class Move:
    train: str                  # headcode, e.g. '5H73BV'
    key: str                    # the train version's trainKey (unique within one XML)
    origin: str
    dest: str
    dep: int                    # seconds from the diagram day's midnight (past 24:00 after midnight)
    arr: int
    coupled: List[str]          # every unit on the move, front first, own diagram included ([] alone)


@dataclass
class UnitDiagram:
    key: str                    # depot + number, e.g. 'BI19'
    fleet: str                  # e.g. '387/3', 'MAINT'
    days: Set[int]              # 0 = Monday
    plan: str                   # 'L', 'S', 'D'...
    source: int                 # which XML it came from (0 = the first given)
    moves: List[Move] = field(default_factory=list)
    notes: List[str] = field(default_factory=list)
    static_loc: str = ""        # where the diagram ends (its last fixed activity)
    start: str = ""             # the dates it runs between, 'yyyy-mm-dd' ('' when not given: the whole export)
    end: str = ""
    # its activities where it stands (STABLD, CET, WASH, ATTACH...): (how many of `moves` come before, TIPLOC, ids)
    stops: List[Tuple[int, str, Tuple[str, ...]]] = field(default_factory=list)
    stop_secs: List[Optional[int]] = field(default_factory=list)     # each stop's time (seconds; None: not given)
    # (5.0.54) the notes typed where it stands, placed as `stops` are: (moves before, TIPLOC, the note)
    texts: List[Tuple[int, str, str]] = field(default_factory=list)


@dataclass
class TrainVersion:
    id: str
    key: str
    plan: str
    days: Set[int]
    calls: List[Call]
    start: str = ""             # validFrom and validUntil, 'yyyy-mm-dd' ('' when not given)
    end: str = ""


@dataclass
class BerthXML:
    path: str
    start: str                  # the export's date range, 'yyyy-mm-dd'
    end: str
    locations: Dict[str, str]
    trains: Dict[str, TrainVersion]
    diagrams: List[UnitDiagram]


def read_xml(path: str, source: int = 0) -> BerthXML:
    """Read one Attune XML. Raises BerthingError with a plain message for a file that cannot be used. The file is
    parsed once while it is unchanged (rstools.filecache: one can be 400 MB, and the berthing chart, CWN tools and
    track maps each read it); the result is shared, so it is never changed by its users. Another `source` gets its
    own diagrams (the same moves) marked with it."""
    from rstools import filecache
    got = filecache.remember(_read, path)
    if source == 0:
        return got
    return replace(got, diagrams=[replace(d, source=source) for d in got.diagrams])


def _read(path: str) -> BerthXML:
    """read_xml's parse of the file (as source 0), the one remembered."""
    from rstools import attune_xml as AX
    name = os.path.basename(path)
    try:
        return from_records(path, AX.records(path), 0)
    except ET.ParseError as exc:
        raise BerthingError(f"'{name}' could not be read as XML ({because(exc)}). Check it is a "
                            "complete Attune export.")
    except OSError as exc:
        raise BerthingError(f"'{name}' could not be opened: {because(exc)}")


def diagram_of(raw: RawDiagram, source: int = 0) -> UnitDiagram:
    """A unit diagram as the berthing chart reads it."""
    cur = UnitDiagram(raw.key, raw.fleet, days_of_mask(raw.days_mask), raw.type, source, notes=list(raw.static_notes),
                      static_loc=raw.static_loc, start=raw.start, end=raw.end)
    timed = timed_moves(raw)
    cur.moves = [Move(m.train, m.key, m.origin, m.dest, dep, arr, m.coupled) for m, dep, arr in timed]
    kept = {id(m) for m, _d, _a in timed}
    cur.stops = [(sum(1 for m in raw.moves[:after] if id(m) in kept), loc, tuple(ids))
                 for (loc, _t, ids), after in zip(raw.stops, raw.stop_after) if ids]
    cur.stop_secs = [t for (_l, t, ids) in raw.stops if ids]
    cur.texts = [(sum(1 for m in raw.moves[:raw.stop_after[at]] if id(m) in kept), raw.stops[at][0], text)
                 for at, text in raw.texts]
    return cur


def from_records(path: str, records: Iterable[AttuneRecord], source: int = 0) -> BerthXML:
    """The berthing chart's view of an Attune XML's records (rstools.attune_xml.records): every train version with
    a leg and a trainKey, by trainKey, and every unit diagram with a name and days, with its timed moves."""
    from rstools import attune_xml as AX
    name = os.path.basename(path)
    locations: Dict[str, str] = {}
    trains: Dict[str, TrainVersion] = {}
    diagrams: List[UnitDiagram] = []
    meta: Dict[str, str] = {}
    for kind, item in records:
        if kind == "diagram":
            raw = cast(AX.RawDiagram, item)
            cur = diagram_of(raw, source)
            if cur.key and cur.days:
                diagrams.append(cur)
        elif kind == "train":
            rt = cast(AX.RawTrain, item)
            a = rt.attrib
            if rt.legs and a.get("trainKey", ""):
                trains[a.get("trainKey", "")] = TrainVersion(a.get("id", ""), a.get("trainKey", ""),
                                                            AX.plan_type(a), days_of_mask(a.get("daysRun", "")),
                                                            _calls(rt.legs), a.get("validFrom", ""),
                                                            a.get("validUntil", ""))
        elif kind == "location":
            tip, desc = cast(Tuple[str, str], item)
            locations[tip] = RUN_TOGETHER.sub(" ", desc)
        elif kind == "meta":
            meta = cast(Dict[str, str], item)
    if not meta:
        raise BerthingError(f"'{name}' is not an Attune diagram XML. Choose the diagram XML exported from Attune.")
    if not diagrams:
        raise BerthingError(f"'{name}' has no unit diagrams, which this task needs. Export the XML from Attune with "
                            "its unit diagrams.")
    if not trains:
        raise BerthingError(f"'{name}' has no trains, which this task needs. Export the XML from Attune with its "
                            "trains as well as its unit diagrams.")
    return BerthXML(path, meta.get("startdate", ""), meta.get("enddate", ""), locations, trains, diagrams)


def platform(train: Optional[TrainVersion], loc: str, arriving: bool) -> str:
    """The platform (or siding road) a train uses at a location: the last call there when arriving, the first
    when departing. '' if the XML does not give one."""
    if train is None:
        return ""
    calls = [c for c in train.calls if c.loc == loc]
    if not calls:
        return ""
    return (calls[-1] if arriving else calls[0]).plat or ""
