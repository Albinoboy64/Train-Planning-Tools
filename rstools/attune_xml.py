"""The parts every Attune diagram XML reader shares (Stats Pack, station working book, berthing chart): walking
the file safely, times, plan types and location names. Each reader builds its own view of the trains and
diagrams from these."""
from __future__ import annotations

import xml.etree.ElementTree as ET
from collections import Counter
from dataclasses import dataclass, field
from typing import Dict, Iterator, List, Optional, Tuple

from rstools.clock import xml_secs


# what Attune's diagram exchange XML holds (the May and December 2026 and May 2027 exports): a part or attribute
# outside these is noted as not read (rstools.formats), as Attune may have added or renamed it
KNOWN: Dict[str, frozenset] = {tag: frozenset(attrs.split()) for tag, attrs in {
    "diagramExchange": "creationdate enddate plantype startdate user version "
                       "company operator operatorcode owner toc toccode",      # (stationbook._OPERATOR_KEYS)
    "locationList": "", "location": "longDesc shortDesc tiploc",
    "trainList": "", "train": "bus daysRun id planType provisional trainKey validFrom validUntil",
    "leg": "arr arrPlat arrPub arrStopType dep depPlat depPub depStopType dest origin",
    "unitDiagramList": "", "unitDiagram": "daysrun enddate id startdate type", "res": "group id", "details": "",
    "diagMovement": "legno", "diagStatic": "legno loc time", "journey": "arr dep dest origin",
    "activity": "id trainKey trainid", "text": "", "coupled": "position", "depot": "id", "diagram": "id",
}.items()}


def walk(path: str) -> Iterator[Tuple[str, str, ET.Element]]:
    """(event, tag without namespace, element) for every start and end of the XML, after the size and
    DOCTYPE checks of rstools.safexml. Raises ET.ParseError or OSError as iterparse does. The share of the file
    read is told to a progress bar listening on this thread (rstools.progress)."""
    from rstools import progress, safexml
    from rstools.fsutil import long_path
    try:
        with progress.reading() as counted:
            events = ET.iterparse(counted(safexml.check_file(long_path(path))), events=("start", "end"))
            new: Dict[str, None] = {}
            try:
                for event, el in events:
                    tag = el.tag.rsplit("}", 1)[-1]
                    if event == "start":
                        known = KNOWN.get(tag)
                        if known is None:
                            new[f"<{tag}>"] = None
                        elif el.attrib and not known.issuperset(el.attrib):
                            new.update((f"{tag} {a}", None) for a in el.attrib if a not in known)
                    yield event, tag, el
                from rstools import formats
                formats.unread(path, "parts", new)          # (read to the end: a reader that stops early says none)
            finally:                          # (a reader that stops early closes the file now: Python 3.15 warns
                close = getattr(events, "close", None)   # of an iterparse left open, 3.14 closed it unseen)
                if close is not None:
                    close()
    except LookupError as exc:                # audit 2: encoding="utf-9" (damaged) is a parse error, as callers expect
        raise ET.ParseError(f"it names an encoding that does not exist ({exc})") from None


def secs(text: Optional[str]) -> Optional[int]:
    """'05:34:30' / '05:34' as seconds after midnight; None if blank or not a time (rstools.clock.xml_secs)."""
    return xml_secs(text)


def plan_type(attrib: Dict[str, str]) -> str:
    """A <train>'s plan type, with a draft (provisional) version of an LTP train shown as 'D'."""
    plan = attrib.get("planType", "")
    if attrib.get("provisional", "").lower() == "true" and plan.upper() in ("", "L"):
        return "D"
    return plan


def location(el: ET.Element) -> Optional[Tuple[str, str]]:
    """(TIPLOC, name) of a <location>; None for one without a code (it could never be looked up)."""
    tiploc = el.get("tiploc", "").strip()
    if not tiploc:
        return None
    return tiploc, el.get("longDesc") or el.get("shortDesc") or tiploc


# --------------------------------------------------------------------------- unit diagrams
@dataclass
class RawMove:
    """One <journey> of a unit diagram: the train it works (id and key, from its <activity>), where and when, and
    the units coupled to it (depot + diagram number, in position order)."""
    train: str
    key: str
    origin: str
    dest: str
    dep: Optional[int]
    arr: Optional[int]
    coupled: List[str]


@dataclass
class RawDiagram:
    """A <unitDiagram> as written in the XML, for each reader to turn into its own view. Everything inside a
    <coupled> block (another unit's depot, diagram, notes and activities) is kept apart from the diagram's own."""
    number: str                     # the diagram's id ('7', or already 'BI7' in some exports)
    depot: str                      # its own depot (the first <depot> outside a <coupled> block)
    fleet: str                      # the first <res>
    days_mask: str                  # daysrun
    type: str                       # plan type (L / S / D ...)
    moves: List[RawMove] = field(default_factory=list)
    notes: List[str] = field(default_factory=list)          # every <text> of its own
    static_notes: List[str] = field(default_factory=list)   # the <text> of its <diagStatic> (where it stands)
    static_loc: str = ""
    activities: Counter = field(default_factory=Counter)    # its own WASH / CET / FUEL ... activities
    # each of its own <diagStatic> stops: (location, time in seconds or None, its activity ids), in order
    stops: List[Tuple[str, Optional[int], List[str]]] = field(default_factory=list)
    stop_after: List[int] = field(default_factory=list)     # each stop's place: how many moves come before it
    texts: List[Tuple[int, str]] = field(default_factory=list)      # its stops' <text>s: (which stop, the text)
    start: str = ""                 # the dates it runs between, 'yyyy-mm-dd' ('' when the XML gives none): one
    end: str = ""                   # diagram of a date split (rstools.datesplit)

    @property
    def key(self) -> str:
        """Depot + number ('BI7'), as every report names a diagram (see diagram_key)."""
        return diagram_key(self.depot, self.number)


def diagram_key(depot: str, number: str) -> str:
    """A diagram's name: depot + number ('BI' + '7' = 'BI7'), or the id alone when it already starts with its
    depot ('BI7' in some exports), so it never becomes 'BIBI7'."""
    return number if number[:1] in _UPPER else depot + number


_UPPER = frozenset("ABCDEFGHIJKLMNOPQRSTUVWXYZ")


def _position(text: Optional[str]) -> int:
    """A <coupled> block's position (only its order is used); 0 when missing or not a number (audit 2: a damaged
    one ended the station book, berthing and Stats Pack readers in an unexpected error)."""
    try:
        return int((text or "0").strip())
    except ValueError:
        return 0


class UnitDiagramParser:
    """Reads the <unitDiagram> elements of an Attune XML from the walk() events it is given (start / end), so one
    reading of the file can also collect trains and locations. feed() returns a RawDiagram when one ends."""

    def __init__(self):
        self.cur: Optional[RawDiagram] = None
        self._move: Optional[dict] = None
        self._coupled: List[Tuple[int, str]] = []
        self._depth = 0                 # inside <coupled> (nested blocks counted)
        self._cpos = 0
        self._cdepot = self._cnum = ""
        self._static = False

    @property
    def inside(self) -> bool:
        return self.cur is not None

    def feed(self, event: str, tag: str, el: ET.Element) -> Optional[RawDiagram]:
        if event == "start":
            if tag == "unitDiagram":
                self.cur = RawDiagram(el.get("id", "").strip(), "", "", el.get("daysrun", ""), el.get("type", ""),
                                      start=el.get("startdate", "").strip(), end=el.get("enddate", "").strip())
                self._depth = 0
            elif self.cur is None:
                return None
            elif tag == "journey":
                self._move = dict(el.attrib)
                self._move["train"] = self._move["key"] = ""
                self._coupled = []
            elif tag == "coupled":
                self._depth += 1
                self._cpos, self._cdepot, self._cnum = _position(el.get("position")), "", ""
            elif tag == "diagStatic":
                self._static = True
                self.cur.static_loc = el.get("loc", "") or self.cur.static_loc
                if self._depth == 0:
                    self.cur.stops.append((el.get("loc", "").strip(), secs(el.get("time")), []))
                    self.cur.stop_after.append(len(self.cur.moves))
            return None
        cur = self.cur
        if cur is None:
            return None
        own = self._depth == 0
        if tag == "depot":
            if not own:
                self._cdepot = el.get("id", "").strip()
            elif not cur.depot:
                cur.depot = el.get("id", "").strip()
        elif tag == "res" and not cur.fleet:
            cur.fleet = el.get("id", "").strip()
        elif tag == "diagram" and not own:
            self._cnum = el.get("id", "").strip()
        elif tag == "coupled":
            self._coupled.append((self._cpos, diagram_key(self._cdepot, self._cnum)))
            self._depth = max(self._depth - 1, 0)
        elif tag == "activity":
            if own and el.get("id", "").strip():
                cur.activities[el.get("id", "").strip()] += 1
                if self._static and cur.stops:
                    cur.stops[-1][2].append(el.get("id", "").strip())
            if self._move is not None and el.get("trainid"):
                self._move["train"], self._move["key"] = el.get("trainid", ""), el.get("trainKey", "")
        elif tag == "text" and own and (el.text or "").strip():
            cur.notes.append((el.text or "").strip())
            if self._static:
                cur.static_notes.append((el.text or "").strip())
                if cur.stops:
                    cur.texts.append((len(cur.stops) - 1, (el.text or "").strip()))
        elif tag == "diagStatic":
            self._static = False
        elif tag == "journey" and self._move is not None:
            m = self._move
            cur.moves.append(RawMove(m["train"], m["key"], m.get("origin", ""), m.get("dest", ""),
                                     secs(m.get("dep")), secs(m.get("arr")), [k for _p, k in sorted(self._coupled)]))
            self._move = None
        elif tag == "unitDiagram":
            self.cur = None
            el.clear()
            return cur
        return None



def timed_moves(raw: RawDiagram) -> List[Tuple[RawMove, int, int]]:
    """A diagram's moves that have both times, each with its departure and arrival continued past 24:00 after
    midnight (rstools.clock.unroll), as the station book and the berthing chart read them."""
    from rstools.clock import unroll
    moves = [m for m in raw.moves if m.dep is not None and m.arr is not None]
    times = unroll([t for m in moves for t in (m.dep, m.arr)])
    return [(m, int(times[2 * i] or 0), int(times[2 * i + 1] or 0)) for i, m in enumerate(moves)]


# --------------------------------------------------------------------------- the one reader (IMP-04)
@dataclass
class RawTrain:
    """A <train> as written in the XML: its attributes and the attributes of its <leg>s, in order."""
    attrib: Dict[str, str]
    legs: List[Dict[str, str]]


Record = Tuple[str, object]


def records(path: str) -> Iterator[Record]:
    """Everything an Attune reader takes from the XML, in file order, from one walk() of it:
    ('meta', the <diagramExchange> attributes), ('train', RawTrain), ('location', (TIPLOC, name)) and
    ('diagram', RawDiagram). Each tool (station book, berthing chart, Stats Pack) builds its own view from these
    records, so the walk, the trains' legs and the diagrams are read one way for all of them. Raises ET.ParseError
    or OSError as walk() does, while it is being read."""
    units = UnitDiagramParser()
    cur: Optional[RawTrain] = None
    for event, tag, el in walk(path):
        raw = units.feed(event, tag, el)
        if raw is not None:
            yield "diagram", raw
            continue
        if units.inside:
            continue
        if event == "start":
            if tag == "diagramExchange":
                yield "meta", dict(el.attrib)
            elif tag == "train":
                cur = RawTrain(dict(el.attrib), [])
            continue
        if tag == "leg" and cur is not None:
            cur.legs.append(dict(el.attrib))
            el.clear()
        elif tag == "train" and cur is not None:
            yield "train", cur
            cur = None
            el.clear()
        elif tag == "location":
            loc = location(el)
            if loc:
                yield "location", loc
            el.clear()
