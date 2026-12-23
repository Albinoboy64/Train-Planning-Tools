"""The formations GTR's trains actually ran, for the capacity report: from the Passenger Train Allocation and Consist
(PTAC) archive.

Network Rail's PTAC feed says which units and vehicles formed each passenger train, from the operators' allocation
systems (Gemini). OpenTrainTimes keeps a day's messages in one file on the Rail Data Marketplace (*Passenger Train
Allocation and Consist archive*, e.g. 'passenger-consist-20261203.log.gz', about 60 MB): one message a line, each a
UNIX time in milliseconds, '$' and a TAF TSI PassengerTrainConsistMessage (XML). A message names the train
(OperationalTrainNumber: the headcode; StartDate; TrainOriginDateTime and TrainOriginLocation) and lists its
Allocations: each unit (ResourceGroup: its number, FleetId such as '377/4' and its Vehicles), where and when it joins
and leaves the train (AllocationOrigin... / AllocationDestination...) and its unit diagram (DiagramNo, e.g. 'BI117').
A train's allocation can be sent again, hours or days after it ran, when it changes: the last message sent wins.

Only GTR's trains are read (ResponsibleRU OPERATOR_RU). The capacity report matches each of its trains to them by
headcode, day of the week, the stations it starts from and ends at and the time it leaves (within TOLERANCE), as
with GTR's loadings, so the archive of one timetable can be laid against the plan of the next (a headcode given to
another journey in the other timetable does not match: 1T87 Three Bridges - Redhill in December 2026, Three Bridges
- London Victoria in the May 2027 plan). The licence (OpenTrainTimes) allows use that is not for commercial gain;
the app reads the planner's own copy and never ships one.
"""
from __future__ import annotations

import datetime as _dt
import gzip
import os
import xml.etree.ElementTree as ET
import zlib
from collections import Counter
from dataclasses import dataclass, field
from typing import Callable, Dict, Iterable, List, Optional, Sequence, Tuple

from rstools.plainerror import because
from .fleet import diagrammed_as

SOURCE = "Passenger Train Allocation and Consist archive (OpenTrainTimes, Rail Data Marketplace)"
OPERATOR_RU = "9988"            # GTR's code as the responsible railway undertaking in the feed
TOLERANCE = 120                 # seconds: a train's booked start may differ this much from the plan's and still match
DAY_SECONDS = 86400
NS = "{http://www.era.europa.eu/schemes/TAFTSI/5.3}"


class ConsistsError(Exception):
    pass


@dataclass(frozen=True, slots=True)
class Unit:
    number: str                 # ResourceGroupId: '377418'
    fleet: str                  # FleetId: '377/4'
    cars: int                   # its vehicles in the message
    start: int                  # seconds from the train's start date at which it joins the train
    end: int                    # ... and leaves it
    diagram: str = ""           # the unit diagram it works, e.g. 'BI117'


@dataclass(frozen=True, slots=True)
class Ran:
    """One train on one date as it ran: its units in order."""
    date: _dt.date
    origin: int                 # seconds from the start date it left its origin
    sent: str                   # MessageDateTime of the message it came from (ISO: sorts as text)
    units: Tuple[Unit, ...]
    start_at: str = ""          # the TIPLOC it starts from (TrainOriginLocation)
    end_at: str = ""            # ... and ends at (TrainDestLocation)


@dataclass
class Consists:
    """Every GTR train read, by (headcode, day of the week (Monday 0)) -> [Ran], one for each date."""
    trains: Dict[Tuple[str, int], List[Ran]] = field(default_factory=dict)
    files: List[str] = field(default_factory=list)
    first: Optional[_dt.date] = None
    last: Optional[_dt.date] = None
    messages: int = 0           # GTR's messages read
    replaced: int = 0           # earlier messages for a train and date, replaced by a later one

    @property
    def span(self) -> str:
        if self.first is None or self.last is None:
            return ""
        return f"{self.first:%d/%m/%Y} to {self.last:%d/%m/%Y}"

    def runs(self, headcode: str, day: int) -> List[Ran]:
        return self.trains.get((headcode.upper(), day), [])


def _text(el: Optional[ET.Element], path: str) -> str:
    found = el.find(path) if el is not None else None
    return (found.text or "").strip() if found is not None else ""


def _secs(stamp: str, start: _dt.date) -> Optional[int]:
    """'2026-12-04T00:41:00' as seconds from the start date's midnight (past 24:00 for the next day)."""
    try:
        when = _dt.datetime.fromisoformat(stamp)
    except ValueError:
        return None
    return (when.date() - start).days * DAY_SECONDS + when.hour * 3600 + when.minute * 60 + when.second


def _message(xml: bytes, name: str) -> Optional[Tuple[str, Ran]]:
    """(headcode, Ran) of one GTR message; None when it is not one the report can use."""
    from rstools import safexml
    root = safexml.fromstring(xml, name)
    if _text(root, f"{NS}ResponsibleRU") != OPERATOR_RU:
        return None
    code = _text(root, f"{NS}OperationalTrainNumberIdentifier/{NS}OperationalTrainNumber").upper()
    start_text = _text(root, f"{NS}TrainOperationalIdentification/{NS}TransportOperationalIdentifiers/{NS}StartDate")
    try:
        start = _dt.date.fromisoformat(start_text)
    except ValueError:
        return None
    sent = _text(root, f"{NS}MessageHeader/{NS}MessageReference/{NS}MessageDateTime")
    units: List[Tuple[int, Unit]] = []
    origin: Optional[int] = None
    start_at = end_at = ""
    for alloc in root.iter(f"{NS}Allocation"):
        if origin is None:
            origin = _secs(_text(alloc, f"{NS}TrainOriginDateTime"), start)
            start_at = _text(alloc, f"{NS}TrainOriginLocation/{NS}LocationSubsidiaryIdentification/"
                                    f"{NS}LocationSubsidiaryCode").upper()
            end_at = _text(alloc, f"{NS}TrainDestLocation/{NS}LocationSubsidiaryIdentification/"
                                  f"{NS}LocationSubsidiaryCode").upper()
        group = alloc.find(f"{NS}ResourceGroup")
        number = _text(group, f"{NS}ResourceGroupId")
        if not number:
            continue
        begin = _secs(_text(alloc, f"{NS}AllocationOriginDateTime"), start)
        end = _secs(_text(alloc, f"{NS}AllocationDestinationDateTime"), start)
        try:
            pos = int(_text(alloc, f"{NS}ResourceGroupPosition") or 0)
        except ValueError:
            pos = 0
        cars = len(group.findall(f"{NS}Vehicle")) if group is not None else 0
        units.append((pos, Unit(number, diagrammed_as(_text(group, f"{NS}FleetId")), cars,
                                begin if begin is not None else 0, end if end is not None else 2 * DAY_SECONDS,
                                _text(alloc, f"{NS}DiagramNo"))))
    if len(code) != 4 or origin is None or not units:
        return None
    return code, Ran(start, origin, sent, tuple(u for _p, u in sorted(units, key=lambda x: x[0])), start_at,
                     end_at)


def read_file(path: str, cancel: Callable[[], None] = lambda: None) -> Consists:
    """One archive file (a day's messages, gzipped or not)."""
    from rstools import limits
    from rstools.safexml import UnsafeXMLError
    name = os.path.basename(path)
    try:
        limits.check_size(path, "CONSISTS_MAX_BYTES", "PTAC archive file")
    except limits.TooLargeError as exc:
        raise ConsistsError(str(exc)) from None
    most, longest = limits.get("CONSISTS_MAX_MESSAGES"), limits.get("XML_PART_MAX_BYTES")
    with open(path, "rb") as raw:
        gz = raw.read(2) == b"\x1f\x8b"
    book = Consists()
    latest: Dict[Tuple[str, _dt.date, int], Ran] = {}
    lines = 0
    try:
        with (gzip.open(path, "rb") if gz else open(path, "rb")) as fh:
            while True:
                line = fh.readline(longest + 1)
                if not line:
                    break
                lines += 1
                if lines % 5000 == 0:
                    cancel()
                if lines > most:
                    raise ConsistsError(f"{name} has more messages than any day of the PTAC archive (the limit is "
                                        f"{most:,}), so it was not read. If it is genuine, raise "
                                        f"'{limits.label('CONSISTS_MAX_MESSAGES')}' in Settings > File limits.")
                if len(line) > longest:                  # one message longer than any real one: not a message
                    while line and not line.endswith(b"\n"):
                        line = fh.readline(longest + 1)
                    continue
                stamp, sep, xml = line.partition(b"$")
                if not sep or OPERATOR_RU.encode() not in xml or not stamp.strip().isdigit():  # bytes
                    continue                             # another operator's train (checked again once read)
                try:
                    got = _message(xml.strip(), name)
                except (ET.ParseError, UnsafeXMLError):
                    continue                             # a damaged message: the others are still read
                if got is None:
                    continue
                code, ran = got
                book.messages += 1
                key = (code, ran.date, ran.origin)
                was = latest.get(key)
                if was is None or ran.sent >= was.sent:
                    if was is not None:
                        book.replaced += 1
                    latest[key] = ran
                else:
                    book.replaced += 1
    except (OSError, EOFError, zlib.error) as exc:
        raise ConsistsError(f"{name} could not be read as a PTAC archive file ({because(exc)}).") from None
    if not lines or (not book.messages and b"PassengerTrainConsistMessage" not in _head(path, gz)):
        raise ConsistsError(f"{name} is not a PTAC archive file: it holds no PassengerTrainConsistMessage. Choose a "
                            "day's file from the Passenger Train Allocation and Consist archive.")
    for (code, date, _origin), ran in sorted(latest.items(), key=lambda kv: (kv[0][0], kv[0][1], kv[0][2])):
        book.trains.setdefault((code, date.weekday()), []).append(ran)
        book.first = date if book.first is None else min(book.first, date)
        book.last = date if book.last is None else max(book.last, date)
    book.files.append(path)
    return book


def _head(path: str, gz: bool) -> bytes:
    try:
        with (gzip.open(path, "rb") if gz else open(path, "rb")) as fh:
            return fh.read(4096)
    except (OSError, EOFError, zlib.error):
        return b""


def _read_stoppable(path: str) -> Consists:
    from rstools import cancel
    return read_file(path, cancel.check)               # (Stop ends a long read)


def read(paths: Sequence[str], progress: Callable[[float, str], None] = lambda f, m: None,
         cancel: Callable[[], None] = lambda: None) -> Consists:
    """Every file together (a file named twice is read once; a train in two files: the later message wins); each
    file read once while it is unchanged (rstools.filecache)."""
    from rstools import filecache
    paths = list(dict.fromkeys(os.path.abspath(p) for p in paths if p))
    best: Dict[Tuple[str, _dt.date, int], Ran] = {}
    book = Consists()
    for i, path in enumerate(paths):
        progress(i / max(len(paths), 1), f"Reading {os.path.basename(path)}...")
        if not os.path.isfile(path):
            raise ConsistsError(f"{os.path.basename(path)} was not found. Choose the PTAC archive file again.")
        cancel()
        one = filecache.remember(_read_stoppable, path)
        book.files += one.files
        book.messages += one.messages
        book.replaced += one.replaced
        for (code, _day), runs in one.trains.items():
            for ran in runs:
                key = (code, ran.date, ran.origin)
                was = best.get(key)
                if was is None or ran.sent >= was.sent:
                    best[key] = ran
    for (code, date, _o), ran in sorted(best.items(), key=lambda kv: kv[0]):
        book.trains.setdefault((code, date.weekday()), []).append(ran)
        book.first = date if book.first is None else min(book.first, date)
        book.last = date if book.last is None else max(book.last, date)
    return book


# --------------------------------------------------------------------------- #
# a train's formations as run
# --------------------------------------------------------------------------- #
@dataclass
class RanAs:
    days: int                   # dates found
    short: int                  # dates it ran with fewer cars than planned
    fewest: int                 # the fewest cars it ran with
    formations: Tuple[Tuple[str, int], ...]    # each formation run (units in order: '377/4+377/4') and its days


def _near(a: int, b: int) -> bool:
    d = abs(a % DAY_SECONDS - b % DAY_SECONDS)
    return min(d, DAY_SECONDS - d) <= TOLERANCE


def _at(ran: Ran, times: Iterable[int], smallest: bool) -> List[Unit]:
    """The units working the train at the report's places (`times`, seconds from the start of the day as the plan
    has them): the most cars among them, or the fewest for a journey (as the plan's formation is chosen). A train
    whose units cover none of those times is taken whole."""
    found = []
    for t in times:
        t = ran.origin + ((t - ran.origin + DAY_SECONDS // 2) % DAY_SECONDS) - DAY_SECONDS // 2  # the run's own day
        units = [u for u in ran.units if u.start <= t <= u.end]
        if units:
            found.append(units)
    if not found:
        return list(ran.units)
    pick = min if smallest else max
    return pick(found, key=lambda us: sum(u.cars for u in us))


def formation_of(units: Sequence[Unit]) -> str:
    return "+".join(sorted(u.fleet or "?" for u in units))


def _same_station(a: str, b: str) -> bool:
    """Two TIPLOCs of one station: the same, or with one CRS (London Victoria's VICTRIC and VICTRIE)."""
    if not a or not b or a == b:
        return a == b
    from .loadings import tiploc_crs
    crs = tiploc_crs()
    return crs.get(a) is not None and crs.get(a) == crs.get(b)


def train_ran(book: Consists, headcode: str, day: int, origin: int, times: Sequence[int], planned_cars: int,
              smallest: bool = False, start_at: str = "", end_at: str = "") -> Optional[RanAs]:
    """How one train of the plan ran on that day of the week: every date with a train of its headcode leaving its
    origin (`start_at`, a TIPLOC) at its time (within TOLERANCE) for the same destination (`end_at`). None when the
    archive has none."""
    runs = [r for r in book.runs(headcode, day)
            if _near(r.origin, origin) and (not start_at or _same_station(r.start_at, start_at.upper()))
            and (not end_at or _same_station(r.end_at, end_at.upper()))]
    if not runs:
        return None
    forms: Counter = Counter()
    short, fewest = 0, None
    for ran in runs:
        units = _at(ran, times or [origin], smallest)
        cars = sum(u.cars for u in units)
        forms[formation_of(units)] += 1
        if planned_cars and cars < planned_cars:
            short += 1
        fewest = cars if fewest is None else min(fewest, cars)
    return RanAs(len(runs), short, fewest or 0, tuple(sorted(forms.items(), key=lambda f: (-f[1], f[0]))))


def formation_ran(plan: str, ran: RanAs) -> str:
    """'As planned' when every date ran the planned formation; otherwise the formation run most often, with how many
    of the days (e.g. '377/4 (3 of 4 days)'); of formations run equally often, the planned one."""
    from .loadings import same_formation
    top = ran.formations[0][1]
    form, n = next((f for f in ran.formations if f[1] == top and same_formation(plan, f[0])), ran.formations[0])
    shown = "As planned" if same_formation(plan, form) else form
    return shown if n == ran.days and len(ran.formations) == 1 else f"{shown} ({n} of {ran.days} days)"


def notes(book: Consists, matched: int, unmatched: int) -> List[str]:
    """The Notes tab's lines about the formations used."""
    from rstools.naming import plural
    files = "; ".join(os.path.basename(f) for f in book.files)
    out = [f"Formations run: {SOURCE}, {files}, trains from {book.span}. GTR's own allocations (Gemini), sent to "
           "Network Rail; a train sent again later takes the last allocation sent.",
           f"Formations matched to {plural(matched, 'train')} by headcode, day of the week, the stations it starts "
           f"from and ends at and the time it leaves (within {TOLERANCE // 60} minutes); "
           f"{plural(unmatched, 'train')} had none. A train is short-formed on a day it ran with fewer cars than "
           "planned at the places the report counts it."]
    if book.first is not None and book.last is not None:
        from rstools.raildate import label_of
        out.append(f"Rail periods of the archive's days: {label_of(book.first)} to {label_of(book.last)}.")
    return out
