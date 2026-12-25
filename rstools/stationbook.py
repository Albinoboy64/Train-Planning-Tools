"""Station Working Book in the TRACS-RS layout, made from an Attune diagram XML.

One row for every train departing the station (or a chosen group of its platforms), in departure order,
on one sheet per day type (SX, SO, Su):

  A  inward working(s): headcode, origin time, origin, arrival time - 'Berth' when the unit starts
     the day in the platform, 'RP' / 'FP' when it is the rear / front portion of a train that divides here
  B  outward headcode and the stock, one unit per line from the front: '1C00HA\\n(387/1)\\n(387/1)'
  C  origin time, D origin, E destination of the outward train
  F  departure time and platform: '05 02\\n(9)'
  G  calling points with public times, the destination in capitals ('Empty to ...' for empty stock),
     how the train divides on the way, and 'Runs Monday and Friday only' where a row differs by day

Passenger trains (classes 1, 2, 9) show public times as 'HH MM'; other trains show working times as
'HH+MM'. Everything comes from the XML: trains (times, public times, platforms, stops) and unit diagrams
(which units work each train, front to rear, and the train each unit arrived on).
"""
from __future__ import annotations

import os
from copy import copy
import re
import xml.etree.ElementTree as ET
from collections import defaultdict
from dataclasses import dataclass, field
from typing import Callable, Dict, Iterable, List, Optional, Sequence, Set, Tuple, cast

from rstools.plainerror import because, sentence
from rstools import coupling
from rstools.attune_xml import Record as AttuneRecord
from rstools.clock import roll_on
from rstools.fsutil import no_file, output_folder
from rstools.days import DAY_NAMES, days_of_mask
from rstools.naming import agree, plural
from rstools.statspack.model import plan_rank      # one rule: STP over draft over LTP

DAY_GROUPS = {"SX": (0, 1, 2, 3, 4), "SO": (5,), "Su": (6,)}
SINGLE_DAYS = {"MO": (0,), "TO": (1,), "WO": (2,), "ThO": (3,), "FO": (4,), "SO": (5,), "Su": (6,)}
PASSENGER_CLASSES = "129"
NBSP = "\xa0"
HEADINGS = ["Train ID    Origin Time\nStation of Origin\nArrival Time", "Train ID\n(Stock)", "Origin Time", "Origin",
            "Destination", "Departure Time (Platform)", ""]
WIDTHS = {"A": 20, "B": 10, "D": 20, "F": 10, "G": 60}          # C and E keep Excel's standard width
LINE_HEIGHT = 17.25                                             # Calibri 13: one line of text
WRAP = {"A": 22, "B": 22, "C": 22, "D": 22, "E": 22, "F": 22, "G": 70}   # characters a line before wrapping
DIVIDE_WINDOW = 3600                                            # a portion leaves within an hour of dividing


class StationBookError(Exception):
    pass


# --------------------------------------------------------------------------- #
# reading the XML
# --------------------------------------------------------------------------- #
def _secs(text: Optional[str]) -> Optional[int]:
    from rstools.attune_xml import secs
    return secs(text)


@dataclass
class Call:
    loc: str
    arr: Optional[int]
    arr_pub: Optional[int]
    dep: Optional[int]
    dep_pub: Optional[int]
    plat: str
    stops: bool                 # the train stops here (not a pass)
    passenger: bool             # ...and the stop is for passengers (not an operational 'N' stop)


@dataclass
class Train:
    id: str
    days: Set[int]
    plan: str
    calls: List[Call] = field(default_factory=list)
    valid_from: str = ""        # 'yyyy-mm-dd', from the XML
    valid_until: str = ""
    rar: str = ""               # how the XML marks it 'runs as required' ('' if it does not)
    operator: str = ""          # another operator's train merged in from its own XML ('' for the book's own)
    lines: Dict[int, str] = field(default_factory=dict)     # VPT only: call index -> line of the leg ending there
    service: str = ""           # CIF only: Network Rail's 8-digit train service code
    uid: str = ""               # CIF only: the train's UID, the same on every version of it

    @property
    def passenger(self) -> bool:
        return bool(self.id) and self.id[0] in PASSENGER_CLASSES


@dataclass
class Move:
    train: str
    origin: str
    dest: str
    dep: int
    arr: int
    coupled: List[str]          # diagram keys, front first ([] when the unit runs alone)


@dataclass
class Diagram:
    key: str                    # depot + number, e.g. 'SL611'
    fleet: str
    days: Set[int]
    moves: List[Move] = field(default_factory=list)
    plan: str = ""              # 'L' / 'S': an XML can hold the LTP and STP versions of a diagram for a day
    start: str = ""             # (17 Dec 2026) the dates it runs between, 'yyyy-mm-dd' ('' open), for
    end: str = ""               # rstools.coupling: which coupled units really run together


@dataclass
class Plan:
    path: str
    start: str
    locations: Dict[str, str]
    trains: Dict[str, List[Train]]
    diagrams: List[Diagram]
    end: str = ""
    operator: str = ""          # from the XML heading, where it says
    warnings: List[str] = field(default_factory=list)       # what the reader had to leave out (CIF), for the user

    @property
    def diagram_days(self) -> Set[int]:
        return set().union(*(d.days for d in self.diagrams)) if self.diagrams else set()


def _unroll_calls(values: List[Optional[int]]) -> List[Optional[int]]:
    """Calls' times in fours (arr, arr_pub, dep, dep_pub): only the working times move the day (rstools.clock
    .unroll_calls; a public time before midnight for a train just after it no longer moved the rest a day on)."""
    from rstools.clock import unroll_calls
    return unroll_calls(values)


def read_plan(path: str, records: Optional[list] = None) -> Plan:
    """Trains, unit diagrams and location names from an Attune diagram XML (or the trains of a VPT export).
    records: a list to keep an Attune XML's records in (rstools.attune_xml.records), for another view of the same
    reading (the berthing chart's of another operator's XML, IMP-18)."""
    if path.lower().endswith(".vpt"):
        from rstools.timetable.vpt import read_plan as read_vpt_plan
        return read_vpt_plan(path)
    if path.lower().endswith((".pdf", ".docx", ".docm")):      # an Attune Single Train Report (F3 print)
        from rstools.fsutil import check_office_file
        from rstools.timetable.attune_print import read_plan as read_print_plan
        from rstools.timetable.prints import PrintError
        try:
            check_office_file(path)
            return read_print_plan(path)
        except (PrintError, OSError) as exc:
            raise StationBookError(sentence(exc))
    from rstools.timetable.cif import CifError, is_cif
    if path.lower().endswith((".cif", ".mca", ".txt")) or is_cif(path):
        from rstools.timetable.cif import read_plan as read_cif_plan
        try:
            return read_cif_plan(path)
        except CifError as exc:
            raise StationBookError(str(exc))
    from rstools import attune_xml as AX
    try:
        if records is None:
            return plan_from_records(path, AX.records(path))
        records[:] = AX.records(path)
        return plan_from_records(path, records)
    except ET.ParseError as exc:
        raise StationBookError(f"'{os.path.basename(path)}' could not be read as XML ({because(exc)}). Check it is "
                               "a complete Attune export.")
    except OSError as exc:
        raise StationBookError(f"'{os.path.basename(path)}' could not be opened: {because(exc)}")


def plan_from_records(path: str, records: Iterable[AttuneRecord]) -> Plan:
    """The station book's view of an Attune XML's records (rstools.attune_xml.records): every train with at least
    one leg, by headcode, and every unit diagram with its timed moves."""
    from rstools import attune_xml as AX
    locations: Dict[str, str] = {}
    trains: Dict[str, List[Train]] = defaultdict(list)
    diagrams: List[Diagram] = []
    meta: Dict[str, str] = {}
    for kind, item in records:
        if kind == "diagram":
            raw = cast(AX.RawDiagram, item)
            diagrams.append(Diagram(raw.key, raw.fleet, days_of_mask(raw.days_mask), plan=raw.type,
                                    start=raw.start, end=raw.end,
                                    moves=[Move(m.train, m.origin, m.dest, dep, arr, m.coupled)
                                           for m, dep, arr in AX.timed_moves(raw)]))
        elif kind == "train":
            rt = cast(AX.RawTrain, item)
            if rt.legs:
                a = rt.attrib
                trains[a.get("id", "")].append(Train(a.get("id", ""), days_of_mask(a.get("daysRun", "")),
                                                     AX.plan_type(a), _calls(rt.legs),
                                                     valid_from=a.get("validFrom", ""),
                                                     valid_until=a.get("validUntil", ""),
                                                     rar=runs_as_required(a)))
        elif kind == "location":
            tip, name = cast(Tuple[str, str], item)
            locations[tip] = name
        elif kind == "meta":
            meta = cast(Dict[str, str], item)
    name = os.path.basename(path)
    if not meta:
        raise StationBookError(f"'{name}' is not an Attune diagram XML. Choose the diagram XML exported from Attune.")
    if not trains:
        raise StationBookError(f"'{name}' has no trains, so there are no departures to list. Export the XML from "
                               "Attune with its trains and choose it again.")
    plan = Plan(path, meta.get("startdate", ""), locations, dict(trains), diagrams, meta.get("enddate", ""))
    plan.operator = next((meta[k].strip() for k in meta if k.lower() in _OPERATOR_KEYS and meta[k].strip()), "")
    return plan


_OPERATOR_KEYS = ("toc", "operator", "owner", "company", "toccode", "operatorcode")


_RAR_NAMES = ("runsasrequired", "asrequired", "rar", "runasrequired", "asreq")
_RAR_CHAR_NAMES = ("operatingcharacteristics", "operatingchars", "opchars", "characteristics", "opchar")
_RAR_STATUS_NAMES = ("status", "trainstatus", "timingstatus")
_TRUE = ("true", "y", "yes", "1", "q")


def runs_as_required(attrib: Dict[str, str]) -> str:
    """How a <train>'s attributes mark it 'runs as required' (e.g. 'runsAsRequired=true',
    'operatingCharacteristics=Q'), or '' if they do not."""
    for name, value in attrib.items():
        key = name.rsplit("}", 1)[-1].lower().replace("_", "").replace("-", "")
        v = (value or "").strip()
        if key in _RAR_NAMES and v.lower() in _TRUE:
            return f"{name}={v}"
        if key in _RAR_CHAR_NAMES and "Q" in v.upper().replace(" ", ""):
            return f"{name}={v}"
        if key in _RAR_STATUS_NAMES and v.upper() in ("Q", "RAR", "RUNS AS REQUIRED"):
            return f"{name}={v}"
    return ""


def _calls(legs: List[dict]) -> List[Call]:
    raw: List[list] = []
    for i, leg in enumerate(legs):
        prev = legs[i - 1] if i else None
        kind_arr = (prev or {}).get("arrStopType", "")
        kind_dep = leg.get("depStopType", "")
        kind = kind_arr if prev else kind_dep
        raw.append([leg.get("origin", ""), _secs(prev.get("arr")) if prev else None,
                    _secs(prev.get("arrPub")) if prev else None, _secs(leg.get("dep")), _secs(leg.get("depPub")),
                    leg.get("depPlat") or (prev or {}).get("arrPlat") or "", kind])
    last = legs[-1]
    raw.append([last.get("dest", ""), _secs(last.get("arr")), _secs(last.get("arrPub")), None, None,
                last.get("arrPlat") or "", last.get("arrStopType", "")])
    times = _unroll_calls([t for r in raw for t in r[1:5]])
    out = []
    for i, r in enumerate(raw):
        arr, arr_pub, dep, dep_pub = times[4 * i:4 * i + 4]
        kind = r[6]
        out.append(Call(r[0], arr, arr_pub, dep, dep_pub, r[5], kind != "P", kind not in ("P", "N")))
    return out


# --------------------------------------------------------------------------- #
# times and names as TRACS-RS writes them
# --------------------------------------------------------------------------- #
def _clock(sec: Optional[int], sep: str) -> str:
    """A time missing from the XML is shown blank rather than failing (rstools.clock)."""
    from rstools.clock import clock
    return clock(sec, sep)


def show_dep(train: Train, call: Call) -> str:
    """'05 34' (public, passenger) or '08+09' (working, other trains)."""
    if train.passenger:
        t = call.dep_pub if call.dep_pub is not None else call.dep
        return _clock(t, " ")
    return _clock(call.dep, "+")


def show_arr(train: Train, call: Call) -> str:
    if train.passenger:
        if call.arr_pub is not None:
            return _clock(call.arr_pub, " ")
        return _clock(call.arr + 59 if call.arr is not None else None, " ")   # never shown early
    return _clock(call.arr, "+")


def _hhmm(train: Train, call: Call) -> str:
    """Calling-point time: the public arrival (or the departure at the origin)."""
    if call.arr is None:
        return show_dep(train, call).replace(" ", "").replace("+", "")
    return show_arr(train, call).replace(" ", "").replace("+", "")


def _nb(text: str) -> str:
    return text.replace(" ", NBSP)


def days_phrase(days: Sequence[int]) -> str:
    """'Monday only', 'Monday and Friday only', 'Tuesday to Thursday only', 'Monday, Wednesday and Friday only'."""
    days = sorted(days)
    names = [DAY_NAMES[d] for d in days]
    if len(days) == 1:
        return f"{names[0]} only"
    if len(days) >= 3 and days == list(range(days[0], days[-1] + 1)):
        return f"{names[0]} to {names[-1]} only"
    return (", ".join(names[:-1]) + f" and {names[-1]} only") if len(days) > 2 else f"{names[0]} and {names[1]} only"


# --------------------------------------------------------------------------- #
# building the rows
# --------------------------------------------------------------------------- #
@dataclass
class Row:
    sort: Tuple
    cells: List[str]            # A..G without the day note
    note: str = ""              # the hover note on the train (Builder.note_kinds; 4.37.31)
    train: Optional[Train] = None                # the train and the call it leaves from, and the calendar day it runs
    call: int = 0                                # on (0 = Monday): for comparing two books (rstools.bookchanges)
    cal: int = 0


@dataclass
class SheetRow:
    """A row of a day type's sheet: the days that share it, and each day's own row."""
    cells: List[str]                             # as on the sheet, the day note included
    days: List[int]
    rows: List[Tuple[int, Row]]
    note: str = ""                               # the hover note (a note that differs by day says the days)
    day_note: str = ""                           # 'Runs Monday only' ('' when it runs every day of the sheet)


class Builder:
    def __init__(self, plan: Plan, station_tips: Set[str], station_name: str, platforms: Optional[Set[str]] = None,
                 names: Optional[Dict[str, str]] = None, cars: Optional[Dict[str, int]] = None):
        self.plan, self.tips, self.station_name = plan, station_tips, station_name
        self.platforms = platforms
        self.names = dict(plan.locations)
        self.names.update(names or {})
        self.cars = cars or {}
        self.by_key = {d.key: d for d in plan.diagrams}
        self._ranges = coupling.day_ranges(plan.diagrams)
        self.warnings: List[str] = []
        self.keep: Optional[Callable[[Train], bool]] = None        # which trains the book has (None: all)
        self.note_kinds: Sequence[str] = ()          # hover notes: 'units' and/or 'trains' (4.37.31)

    def name(self, tip: str) -> str:
        if tip in self.tips:
            return self.station_name
        name = self.names.get(tip, tip)
        return name.title() if name.isupper() and " " in name else name      # 'COULSDON TOWN' -> 'Coulsdon Town'

    def train(self, hc: str, day: int) -> Optional[Train]:
        versions = [t for t in self.plan.trains.get(hc, []) if day in t.days]
        if not versions:
            return None
        return max(versions, key=lambda t: plan_rank(t.plan))

    # ---------------------------------------------------------------- unit diagrams
    def _move_at(self, hc: str, day: int, tip_dep: int, train: Train, call_index: int):
        """The diagrams (with the move) working train hc away from this station: a move starting here, or
        one passing through it (a through train)."""
        dep_mod = tip_dep % 86400
        found = []
        for d, i in self._index[day].get(hc, []):
            m = d.moves[i]
            gap = abs(m.dep % 86400 - dep_mod)
            if m.origin in self.tips and min(gap, 86400 - gap) <= 1800:     # 23:55 and 00:05 are 10 minutes apart
                found.append((d, i, False))
            elif m.origin not in self.tips and _covers(m, train, call_index):
                found.append((d, i, True))
        return found

    def build(self, day: int) -> List[Row]:
        """The rows of one stock day. A train belongs to the stock day of the unit diagram that works it, so a
        train running after midnight on the previous day's diagram is at the end of that day (not the start of
        the next), and the day's first train is the first of its diagrams. Trains with no diagram here stay on
        the calendar day they run."""
        nxt, prev = (day + 1) % 7, (day - 1) % 7
        self.day_diagrams = {k: day_diagrams(self.plan.diagrams, k) for k in {day, nxt, prev}}
        self._index: Dict[int, Dict[str, list]] = {}
        for k, ds in self.day_diagrams.items():
            self._index[k] = defaultdict(list)
            for d in ds:
                for i, m in enumerate(d.moves):
                    self._index[k][m.train].append((d, i))
        from rstools.berthing.nextday import road_of     # '7F' (the front of platform 7) is platform 7
        rows = []
        for hc in self.plan.trains:
            for cal, t in ((day, self.train(hc, day)), (nxt, self.train(hc, nxt))):
                if t is None or (self.keep is not None and not self.keep(t)):
                    continue
                if self._stock_day(t, cal) != day:
                    continue
                for i, c in enumerate(t.calls[:-1]):
                    if c.loc not in self.tips or not c.stops or c.dep is None:
                        continue
                    if self.platforms and c.plat not in self.platforms and road_of(c.plat) not in self.platforms:
                        continue
                    row = self._row(t, i, day)
                    row.train, row.call, row.cal = t, i, cal
                    rows.append(row)
        rows.sort(key=lambda r: r.sort)
        return rows

    @staticmethod
    def _after_midnight(t: Train, m: Move) -> bool:
        """Whether move `m` works train `t` on the calendar day after its diagram's: the diagram's clock is a day
        ahead of the train's own where the move starts (a train that itself runs past midnight is not)."""
        at = next((c.dep for c in t.calls if c.loc == m.origin and c.dep is not None), t.calls[0].dep or 0)
        return m.dep - at >= 43200

    def _stock_day(self, t: Train, cal: int) -> int:
        """The stock day train `t` running on calendar day `cal` belongs to: the day before when it is worked
        after midnight by that day's diagram (and by no diagram of its own day), else `cal`. A diagram that runs
        every weekday has the train on its own day too, but after midnight: that is the next day's."""
        def worked(stock: int, after: bool) -> bool:
            return any(self._after_midnight(t, d.moves[i]) == after
                       for d, i in self._index.get(stock, {}).get(t.id, []))
        before = (cal - 1) % 7
        return before if not worked(cal, False) and worked(before, True) else cal

    def _row(self, t: Train, i: int, day: int) -> Row:
        c = t.calls[i]
        dep = cast(int, c.dep)                  # build() only makes rows for calls with a departure
        origin, dest = t.calls[0], t.calls[-1]
        units = self._move_at(t.id, day, dep, t, i)
        formation = self._formation(units, day)
        inward = self._inward(t, i, day, units, formation)
        stock = "\n".join(f"({self.by_key[k].fleet if k in self.by_key else '?'})" for k in formation)
        b = t.id + (("\n" + stock) if stock else "") + (f"\n[{t.operator}]" if t.operator else "")
        f = show_dep(t, c) + (f"\n({c.plat})" if c.plat else "")
        g = self._calling(t, i, day, units, formation) if t.passenger else f"Empty to {self.name(dest.loc)}"
        cells = [inward, b, show_dep(t, origin), self.name(origin.loc), self.name(dest.loc), f, g]
        return Row((self._day_time(dep, units), t.id), cells, self._note(units, day) if self.note_kinds else "")

    def _note(self, units, day: int) -> str:
        """The hover note on a train's cell (4.37.31): its unit diagrams and their units (units), and the train
        each works next after this one (trains): 'BI8 (377/4) + BI9 (377/4)' / 'BI8 next: 1A55 07:10 to Brighton'."""
        lines = []
        if "units" in self.note_kinds:
            keys = self._formation(units, day)
            if keys:
                lines.append(" + ".join(f"{k} ({self.by_key[k].fleet})" if k in self.by_key and self.by_key[k].fleet
                                        else k for k in keys))
        if "trains" in self.note_kinds:
            for d, i, _through in units:
                later = next((m for m in d.moves[i + 1:] if m.train and m.train != d.moves[i].train), None)
                if later is not None:
                    lines.append(f"{d.key} next: {later.train} {_clock(later.dep, ":")} to {self.name(later.dest)}")
                else:
                    lines.append(f"{d.key}: no more trains in its diagram")
        return "\n".join(lines)

    @staticmethod
    def _day_time(dep: int, units) -> int:
        """Where the departure falls in the operating day, on the unit diagram's own clock (which carries on
        past 24:00): a trip after midnight at the end of the day's diagrams sorts at the end (24:01), a first
        trip at 01:15 at the start."""
        if not units:
            return dep
        d, i, _through = units[0]
        m = d.moves[i]
        t = m.dep // 86400 * 86400 + dep % 86400
        # a through train reaching here after midnight: the six-hour rule (t is on the same day as m.dep, so it moves
        # on at most one day)
        return roll_on(t, m.dep)

    def _coupled(self, d: Diagram, m: Move, day: int) -> List[str]:
        """The units on move m of diagram d that really run together on `day` (rstools.coupling)."""
        return coupling.together(m.coupled, day, d.key, m.train, self._ranges)

    def _formation(self, units, day: int) -> List[str]:
        for d, i, _through in units:
            if d.moves[i].coupled:
                return self._coupled(d, d.moves[i], day)
        return [d.key for d, _i, _t in units]

    def _inward(self, t: Train, i: int, day: int, units, formation: List[str]) -> str:
        """Column A: where each unit came from - in arrival order, one entry per inward train."""
        if not units:
            return ""
        entries: Dict[str, Tuple[int, str]] = {}       # inward train -> (front-most position, text)
        position = {k: n for n, k in enumerate(formation)}
        berth = False
        for d, k, through in units:
            if through or (k and d.moves[k - 1].train == t.id):
                pos = position.get(d.key, 99)
                old = entries.get(t.id)
                entries[t.id] = (min(pos, old[0]) if old else pos, old[1] if old else self._inward_text(t, i))
                continue
            prev = d.moves[k - 1] if k else None
            if prev is None or prev.dest not in self.tips:
                berth = True
                continue
            tin = (self.train(prev.train, day) or self.train(prev.train, (day + 1) % 7)
                   or self.train(prev.train, (day - 1) % 7))
            if tin is None:
                berth = True
                continue
            j = max((n for n, cc in enumerate(tin.calls) if cc.loc in self.tips), default=None)
            if j is None:
                berth = True
                continue
            text = self._inward_text(tin, j)
            portion = self._portion(self._coupled(d, prev, day) or [d.key], d, formation)
            if portion:
                text += "\n" + portion
            pos = position.get(d.key, 99)
            old = entries.get(tin.id)
            entries[tin.id] = (min(pos, old[0]) if old else pos, old[1] if old else text)
        texts = [txt for _a, txt in sorted(entries.values())]
        if berth and not texts:
            return "Berth"
        if berth:
            texts.append("Berth")
        return "\n".join(texts)

    def _inward_text(self, tin: Train, j: int) -> str:
        call = tin.calls[j]
        arr = show_arr(tin, call) if call.arr is not None else show_dep(tin, call)
        return f"{tin.id}    {show_dep(tin, tin.calls[0])}\n{self.name(tin.calls[0].loc)}\n{arr}"

    def _portion(self, inbound: List[str], d: Diagram, formation: List[str]) -> str:
        """'RP' / 'FP' when only the rear / front part of the inward train (its units, front first) forms this
        train."""
        taken = [k for k in inbound if k in formation]
        if not taken or len(taken) == len(inbound):
            return ""
        pos = [inbound.index(k) for k in taken]
        return "RP" if max(pos) == len(inbound) - 1 and min(pos) > 0 else "FP"

    # ---------------------------------------------------------------- calling points
    def _stops_text(self, t: Train, calls: List[Call], last_caps: bool = True) -> str:
        parts = []
        stops = [c for c in calls if c.passenger]
        for n, c in enumerate(stops):
            name = self.name(c.loc)
            if last_caps and n == len(stops) - 1:
                name = name.upper()
            parts.append(f"{_nb(name)}{NBSP}({_hhmm(t, c)})")
        return " ".join(parts)

    def _calling(self, t: Train, i: int, day: int, units, formation: List[str]) -> str:
        after = t.calls[i + 1:]
        split = self._divide(t, i, day, units, formation)
        if split is None:
            return self._stops_text(t, after)
        at, groups = split
        cut = next(n for n, c in enumerate(after) if c.loc == at and c.arr is not None)
        head = self._stops_text(t, after[:cut + 1], last_caps=False)
        lines = [f"{head} The train divides at {_nb(self.name(at)).replace(NBSP, ' ')}"]
        for word, coaches, text in groups:
            lines.append(f"The {word} {coaches} coaches call at: {text}")
        return "\n".join(lines)

    def _divide(self, t: Train, i: int, day: int, units, formation: List[str]):
        """Where the train divides after leaving here, and what each portion does: (location,
        [('front'/'rear', coaches, calling points)]), or None."""
        if len(formation) < 2 or not units:
            return None
        ends = {}
        for d, k, _through in units:
            n = k
            while n + 1 < len(d.moves) and d.moves[n + 1].train == t.id:
                n += 1
            ends[d.key] = (d, n)
        dest = t.calls[-1].loc
        leaving = {key: v for key, v in ends.items() if v[0].moves[v[1]].dest != dest}
        if not leaving or len(leaving) == len(ends):
            return None
        at = next(iter(leaving.values()))[0].moves[next(iter(leaving.values()))[1]].dest
        if not any(c.loc == at and c.arr is not None for c in t.calls[i + 1:]):
            return None         # the unit leaves where the train does not stop after here (e.g. a pass)
        staying = [k for k in formation if k not in leaving]
        groups = []
        for keys, other in ((staying, None), ([k for k in formation if k in leaving], leaving)):
            if not keys:
                continue
            pos = min(formation.index(k) for k in keys)
            word = "front" if pos == 0 else "rear"
            coaches = sum(self.cars.get(self.by_key[k].fleet, 0) if k in self.by_key else 0 for k in keys)
            if other is None:
                cut = next((n for n, c in enumerate(t.calls) if c.loc == at and n > i), None)
                text = self._stops_text(t, t.calls[cut + 1:]) if cut is not None else ""
            else:
                d, n = other[keys[0]]
                nxt = d.moves[n + 1] if n + 1 < len(d.moves) else None
                t2 = (self.train(nxt.train, day) or self.train(nxt.train, (day + 1) % 7)) if nxt is not None else None
                if nxt is None or t2 is None or nxt.origin != at or nxt.dep - d.moves[n].arr > DIVIDE_WINDOW:
                    return None
                text = self._stops_text(t2, t2.calls[1:])
            groups.append((word, coaches or "?", text))
        groups.sort(key=lambda g: g[0] != "front")
        return at, groups


def day_diagrams(diagrams: List[Diagram], day: int) -> List[Diagram]:
    """The unit diagrams running on `day`; where the XML has the LTP and the STP version of a diagram for the
    day, the STP one only (as Attune works it)."""
    from rstools.statspack.model import on_day
    return on_day(diagrams, day)[0]


def _covers(m: Move, train: Train, call_index: int) -> bool:
    """A diagram move working `train` through the call at `call_index` (it started further back)."""
    c = train.calls[call_index]
    locs = [cc.loc for cc in train.calls]
    try:
        start = locs.index(m.origin)
    except ValueError:
        return False
    end = next((n for n in range(len(locs) - 1, -1, -1) if locs[n] == m.dest), None)
    return end is not None and start < call_index < end and c.dep is not None


# --------------------------------------------------------------------------- #
# the workbook
# --------------------------------------------------------------------------- #
def _lines(text: str, width: int) -> int:
    """Lines a cell needs: its own line breaks, plus wrapping at spaces (names use non-breaking ones)."""
    total = 0
    for para in text.split("\n"):
        cur, lines = 0, 1
        for tok in para.split(" "):
            add = len(tok) + (1 if cur else 0)
            if cur and cur + add > width:
                lines, cur = lines + 1, len(tok)
            else:
                cur += add
        total += lines
    return total


def sheet_rows(builder: Builder, days: Sequence[int]) -> Tuple[List[SheetRow], Set[int]]:
    """The rows of one sheet (a day type): each day's rows, merged where identical, with 'Runs ... only'
    added to a row that does not run on every day of the sheet. Returns (rows, days without diagrams)."""
    seen: Dict[tuple, dict] = {}
    no_diagrams = set()
    for d in days:
        built = builder.build(d)
        if built and not any(d in dg.days for dg in builder.plan.diagrams):
            no_diagrams.add(d)                     # trains run, but the XML has no unit diagrams that day
        for r in built:
            key = tuple(r.cells)
            entry = seen.setdefault(key, {"sort": r.sort, "days": set(), "cells": r.cells, "notes": {}, "rows": []})
            entry["days"].add(d)
            entry["rows"].append((d, r))
            if r.note:
                entry["notes"].setdefault(r.note, []).append(d)
            entry["sort"] = min(entry["sort"], r.sort)
    out = []
    for entry in sorted(seen.values(), key=lambda e: (e["sort"], min(e["days"]))):
        cells, day_note = list(entry["cells"]), ""
        if len(days) > 1 and entry["days"] != set(days):
            lines = max(len(cells[0].split("\n")), len(cells[1].split("\n")))
            pad = max(lines - len(cells[6].split("\n")), 1)
            day_note = "Runs " + days_phrase(sorted(entry["days"]))
            cells[6] = cells[6] + "\n" * pad + day_note
        by = entry["notes"]
        note = (next(iter(by)) if len(by) == 1 else
                "\n".join(f"{days_phrase(sorted(ds))}:\n{text}" for text, ds in by.items()))
        out.append(SheetRow(cells, sorted(entry["days"]), entry["rows"], note, day_note))
    return out, no_diagrams


def write_book(path: str, sheets: List[Tuple[str, List[List[str]]]], header: str,
               notes: Optional[List[List[str]]] = None, changes=None):
    """The book's workbook: a sheet for each day type; `notes`: each sheet's hover notes, one for each row, put
    on the train's cell (column B; 4.37.31). `changes` (rstools.bookchanges.Changes): what changed since an earlier
    timetable, marked in the rows and listed on a tab of its own."""
    import openpyxl
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
    from rstools.timetable.xlstyle import print_setup
    from rstools.fsutil import clean_cell, plain_text, sheet_title
    from rstools.richmark import marked_pieces
    wb = openpyxl.Workbook()
    wb.properties.creator = wb.properties.lastModifiedBy = "Train Planning Tools"
    wb.remove(wb.active)
    thin = Side(style="thin", color="FF000000")
    border = Border(left=thin, right=thin, top=thin, bottom=thin)
    normal, italic = Font(name="Calibri", size=13), Font(name="Calibri", size=13, italic=True)
    centre = Alignment(horizontal="center", vertical="top", wrap_text=True)
    left = Alignment(horizontal="left", vertical="top", wrap_text=True)
    head_fill = PatternFill("solid", fgColor="FF99CCFF")
    for n_sheet, (title, rows) in enumerate(sheets):
        marks = changes.marks[n_sheet] if changes is not None else {}
        ws = wb.create_sheet(sheet_title(title, wb.sheetnames))
        for col, w in WIDTHS.items():
            ws.column_dimensions[col].width = w
        for c, text in enumerate(HEADINGS, start=1):
            cell = ws.cell(1, c, text)
            cell.font, cell.alignment, cell.border, cell.fill = normal, centre, border, head_fill
        ws.row_dimensions[1].height = 3 * LINE_HEIGHT
        looks: dict = {}                            # each column's look, set once and copied (much quicker)
        for r, cells in enumerate(rows, start=2):
            n = 1
            for c, text in enumerate(cells, start=1):
                cell = ws.cell(r, c, clean_cell(text))
                if c in looks:
                    cell._style = copy(looks[c])
                else:
                    cell.font = italic if c == 1 else normal
                    cell.alignment = left if c == 7 else centre
                    cell.border = border
                    looks[c] = copy(cell._style)
                places = marks.get((r - 2, c - 1))
                if places:
                    cell.value = marked_pieces(clean_cell(text), places, changes.colour, italic if c == 1 else normal)
                n = max(n, _lines(text or "", WRAP["ABCDEFG"[c - 1]]))
            ws.row_dimensions[r].height = n * LINE_HEIGHT
        if notes:
            from rstools.timetable.xlstyle import hover_note
            for r, text in enumerate(notes[n_sheet], start=2):
                if text:
                    ws.cell(r, 2).comment = hover_note(clean_cell(text))
        print_setup(ws, 1, gridlines=True)          # landscape, one page wide, heading and page numbers on every page
        ws.freeze_panes = "A2"                      # (the heading stays in view as the rows scroll)
        ws.oddHeader.center.text = page_header(header)
        plain_text(ws)
    if changes is not None:
        changes.add_tab(wb)
    from rstools.xlsave import save_workbook
    save_workbook(wb, path)


# --------------------------------------------------------------------------- #
# the whole book
# --------------------------------------------------------------------------- #
def timetable_name(plan: Plan) -> str:
    """'Dec23' from the plan's start date (2023-12-10)."""
    m = re.match(r"(\d{4})-(\d{2})", plan.start or "")
    if not m:
        return ""
    from rstools.naming import MONTHS
    month = int(m.group(2))
    if not 1 <= month <= 12:                        # a damaged date: no name rather than a wrong one
        return ""
    return f"{MONTHS[month - 1].title()}{m.group(1)[2:]}"


PAGE_HEADER_MAX = 120       # Excel's limit for a header is 255 characters, codes included: room for every '&' doubled


def page_header(text: str) -> str:
    """The printed page header: plain text (no formula start or control characters), '&' doubled so Excel prints
    it rather than reading a header code, and cut to fit Excel's limit."""
    from rstools.fsutil import clean_cell
    return str(clean_cell(text or ""))[:PAGE_HEADER_MAX].replace("&", "&&")


PLATFORM_SPAN_MAX = 200     # '1-999999999' would build a billion platform names
PLATFORM_MAX = 3            # a platform's name is at most three letters or numbers (CIF's platform field)


def parse_platforms(text: str) -> Optional[Set[str]]:
    """'10-15' -> {'10'..'15'}; '1, 2, 4A' -> {'1', '2', '4A'}; '' -> None (every platform)."""
    out = set()
    for part in re.split(r"[,;\s]+", (text or "").strip()):
        if not part:
            continue
        m = re.fullmatch(r"(\d+)\s*-\s*(\d+)", part)
        if m:
            a, b = sorted((int(m.group(1)), int(m.group(2))))
            if b - a >= PLATFORM_SPAN_MAX:
                raise StationBookError(f"The platform range {part} is too wide: give at most {PLATFORM_SPAN_MAX} "
                                       "platforms in one range.")
            out |= {str(n) for n in range(a, b + 1)}
        elif re.fullmatch(r"[A-Za-z0-9]{1,%d}" % PLATFORM_MAX, part):
            out.add(part.upper())
        else:
            raise StationBookError(f"'{part}' is not a platform: give platform numbers or names of up to "
                                   f"{PLATFORM_MAX} letters or numbers, such as 1, 4A or 10-15.")
    return out or None


def _check_xml(xml: str) -> None:
    """The XML box: none chosen, or a path given that is not there (said as such, not 'Choose the Attune XML')."""
    if not xml:
        raise StationBookError("Choose the Attune XML.")
    if not os.path.isfile(xml):
        raise StationBookError(no_file(xml))


def make_book(xml: str, station: str, out_dir: str = "", out_name: str = "", operator: str = "",
              timetable: str = "", services: str = "", label: str = "", platforms: str = "",
              day_types: Sequence[str] = ("SX", "SO", "Su"),
              log: Callable[[str], None] = lambda m: None,
              progress: Callable[[float, str], None] = lambda f, m: None,
              merge_xml: Sequence[str] = (), book_operator: str = "",
              other_operators: Optional[Sequence[str]] = None,
              cell_notes: Sequence[str] = (), earlier: str = "", colour: str = "") -> Tuple[str, List[str], str]:
    """Write the Station Working Book (cell_notes: hover notes on each train, 'units' and/or 'trains', 4.37.31;
    `earlier`: an earlier timetable's file, what changed since it marked in a darker shade of `colour` and listed on a
    Changes tab: rstools.bookchanges).
    Returns (path, warnings, summary). `merge_xml`: other operators' files
    (Attune XML, VPT or F3 print) whose trains are added to the book (marked with their operator).
    `book_operator`: 'TLGN' / 'SNGX' (only that operator's own trains, by unit diagram depot - see train_groups)
    or 'GTR' (all of them); it also gives the operator and services in the heading unless those are given.
    '' keeps every train. `other_operators`: the merged operators to show (None: all of them)."""
    from rstools.statspack.fleet import FleetTable
    from rstools.statspack.seats import Stations
    from rstools.fsutil import unique_stem
    plats = parse_platforms(platforms)          # a range too wide is refused before the XML is read
    _check_xml(xml)
    if not station.strip():
        raise StationBookError("Choose the station.")
    missing = [p for p in merge_xml if not os.path.isfile(p)]
    if missing:
        raise StationBookError(no_file(missing[0]) if len(missing) == 1 else
                               "These other operators' files could not be found:\n" + "\n".join(missing))
    group = book_operator_of(book_operator) if book_operator.strip() else ""
    if book_operator.strip() and not group:
        raise StationBookError(f"'{book_operator}' is not an operator choice: use TLGN, SNGX or GTR.")
    day_groups = [(dt, days) for dt, days in ((dt, DAY_GROUPS.get(dt) or SINGLE_DAYS.get(dt)) for dt in day_types)
                  if days]
    if not day_groups:                          # checked before the XML is read
        raise StationBookError("Choose at least one day type (SX, SO or Su).")
    if group:
        operator = operator.strip() or BOOK_OPERATORS[group][0]
        services = services.strip() or BOOK_OPERATORS[group][1]
    if earlier:
        from rstools import bookchanges
        bookchanges.check_file(xml, earlier)
    log(f"Reading {os.path.basename(xml)}")
    progress(0.03, "Reading the XML...")
    plan = plan_of(xml)
    was = None
    if earlier:
        log(f"Reading {os.path.basename(earlier)}")
        progress(0.25, "Reading the earlier XML...")
        was = plan_of(earlier)
    read_notes: List[str] = list(plan.warnings)
    if merge_xml:
        others = []
        for p in merge_xml:
            log(f"Merging {os.path.basename(p)}")
            try:
                others.append(plan_of(p))
            except Exception as exc:                  # a VPT that cannot be read (PrintError)
                if p.lower().endswith((".vpt", ".cif", ".mca")):
                    raise StationBookError(str(exc))
                raise
        read_notes += [w for o in others for w in o.warnings]
        plan = merge_plans(plan, others)
    progress(0.45, f"Finding the trains at {station.strip()}...")
    tips = Stations(plan.locations).find(station.strip())
    if not tips:
        raise StationBookError(f"'{station}' is not a location in the XML. Check the name is spelt as the XML "
                               "spells it, or choose the XML that covers that station.")
    if plats:                                   # platforms the station does not have: said, not an empty book
        there = {c.plat for vs in plan.trains.values() for t in vs for c in t.calls if c.loc in tips and c.plat}
        from rstools.berthing.nextday import road_of
        if there and not plats & (there | {road_of(p) for p in there}):
            raise StationBookError(f"{station.strip()} has no {_plat_label(plats)} in the XML. Its platforms are "
                                   + ", ".join(sorted(there, key=_plat_order)) + ".")
    timetable = timetable.strip() or timetable_name(plan)
    label = label.strip() or station.strip() + (f" ({_short(operator)})" if operator.strip() else "")
    fleet = FleetTable.load()
    cars = {r.cls: r.cars for r in fleet.rows if r.cars}
    # the station as the book names it (Origin / Destination columns): the sheet name without '(TLGN)'
    shown = re.sub(r"\s*\([^)]*\)\s*$", "", label).strip() or station.strip()
    builder = Builder(plan, tips, shown, plats, cars=cars)
    own_vpt = xml.lower().endswith(".vpt")      # a VPT has no unit diagrams: no depots to choose trains by
    by_depot = group in ("TLGN", "SNGX") and not own_vpt
    groups = train_groups(plan) if by_depot else {}
    shown_ops = None if other_operators is None else {o.strip() for o in other_operators}

    def keep(t: Train) -> bool:
        if t.operator:
            return shown_ops is None or t.operator in shown_ops
        return not by_depot or group in groups.get(t.id, ())

    builder.keep = keep
    here = [t for vs in plan.trains.values() for t in vs                # the book's own trains leaving the station
            if not t.operator and any(c.loc in tips and c.stops for c in t.calls[:-1])]
    unknown = sorted({t.id for t in here if t.id not in groups}) if by_depot else []
    # the other GTR operator's trains there (an SNGX XML read for a TLGN book, say): said, not left out silently
    other = {"TLGN": "SNGX", "SNGX": "TLGN"}.get(group, "") if by_depot else ""
    theirs = sorted({t.id for t in here if groups.get(t.id) == {other}}) if other else []
    sheets: List[Tuple[str, List[List[str]]]] = []
    warnings, total = list(read_notes), 0
    found: List[List[SheetRow]] = []
    builder.note_kinds = tuple(k for k in cell_notes if k in ("units", "trains"))
    missing_days: Set[int] = set()
    for n, (dt, days) in enumerate(day_groups):
        progress(0.45 + 0.4 * n / len(day_groups), f"{station.strip()}: {dt} departures...")
        rows, no_diag = sheet_rows(builder, days)
        found.append(rows)
        missing_days |= no_diag
        log(f"{dt}: {plural(len(rows), 'row')}")
        total += len(rows)
        sheets.append((day_sheet_title(label, dt), [r.cells for r in rows]))
    changes = None
    if was is not None:
        progress(0.86, "Comparing with the earlier timetable...")
        old_tips = Stations(was.locations).find(station.strip())
        if not old_tips:
            raise StationBookError(f"'{station}' is not a location in the earlier XML ({os.path.basename(earlier)}), "
                                   "so there is nothing to compare the book with.")
        before = Builder(was, old_tips, shown, plats, cars=cars)
        old_groups = train_groups(was) if by_depot else {}
        before.keep = lambda t: not by_depot or group in old_groups.get(t.id, ())
        changes = bookchanges.compare(before, builder, [(dt, days) for dt, days in day_groups], found, colour)
        warnings += changes.warnings
        log(changes.summary)
    vpts = [os.path.basename(p) for p in merge_xml
            if p.lower().endswith((".vpt", ".cif", ".mca", ".pdf", ".docx", ".docm"))]
    if vpts:
        warnings.append("Trains from " + ", ".join(vpts) + " come from a VPT or CIF file or an F3 print, which has "
                        "no unit diagrams: their stock is blank, and working times are shown where there are no public "
                        "times. An Attune XML gives the stock as well.")
    if unknown:
        warnings.append(f"{plural(len(unknown), 'train')} at {station.strip()} {agree(len(unknown), 'is', 'are')} "
                        "worked by no unit diagram from a TLGN "
                        "(HE, TB) or SNGX (BI, SU, SL) depot in the XML, so "
                        f"{agree(len(unknown), 'it is', 'they are')} left out of the {group} book (e.g. "
                        + ", ".join(unknown[:5])
                        + f"). Choose All GTR to include {agree(len(unknown), 'it', 'them')}.")
    if own_vpt:
        warnings.append(f"{os.path.basename(xml)} is a VPT, which has no unit diagrams: the stock and inward "
                        "workings are blank, working times are shown where there are no public times"
                        + (f", and every train is in the book, not only {group}'s" if group in ("TLGN", "SNGX")
                           else "") + ". An Attune XML gives the stock as well.")
    elif missing_days:
        warnings.append("The XML has no unit diagrams for " + ", ".join(DAY_NAMES[d] for d in sorted(missing_days))
                        + ", so the stock and inward workings are missing on those days. Export the XML with the "
                          "unit diagrams for every day.")
    if theirs:
        warnings.append(f"{plural(len(theirs), 'train')} at {station.strip()} {agree(len(theirs), 'is', 'are')} "
                        f"worked by {other} unit diagrams, so {agree(len(theirs), 'it is', 'they are')} left out of "
                        f"the {group} book (e.g. " + ", ".join(theirs[:5]) + f"). Choose {other} or All GTR to "
                        f"include {agree(len(theirs), 'it', 'them')}.")
    if not total:
        warnings.append(f"No {group + ' ' if theirs else ''}train departs {station}"
                        + (f" from {_plat_label(plats)}" if plats else "") + " in this XML.")
    else:
        warnings += empty_sheet_notes(day_groups, [rows for _, rows in sheets],
                                      range(7) if own_vpt else plan.diagram_days,       # (a VPT: said above)
                                      f"{group + ' ' if theirs else ''}train departs {station.strip()}"
                                      + (f" from {_plat_label(plats)}" if plats else ""))
    header = (f"{operator.strip() + ' ' if operator.strip() else ''}{timetable + ' ' if timetable else ''}"
              f"Station Working Book – {station.strip()}" + (f" ({services.strip()})" if services.strip() else ""))
    folder = output_folder(out_dir)
    from rstools.naming import output_stem
    stem = output_stem(out_name) or (f"{operator.strip() + ' ' if operator.strip() else ''}"
                                f"{timetable + ' ' if timetable else ''}Station Working Book – {station.strip()}"
                                + (f" {_plat_label(plats)}" if plats else ""))
    path = os.path.join(folder, unique_stem(folder, stem, (".xlsx",)) + ".xlsx")
    progress(0.88, "Saving...")
    from rstools.fsutil import save_output
    notes = [[r.note for r in rows] for rows in found] if builder.note_kinds else None
    save_output(lambda: write_book(path, sheets, header, notes, changes), path, StationBookError)   # (plain message)
    log(f"Saved: {path}")
    progress(1.0, "Done")
    summary = f"{plural(total, 'departure row')} on {plural(len(sheets), 'sheet')} for {station.strip()}."
    if changes is not None:
        summary += f" {changes.summary}"
    return path, warnings, summary


def day_sheet_title(label: str, day_type: str) -> str:
    """A day type's tab: the label shortened so the day type always fits in Excel's 31 characters ('London St
    Pancras Internatio SX', never three tabs that differ only by ' (2)')."""
    from rstools.fsutil import sheet_title
    tail = f" {day_type}"
    return sheet_title(sheet_title(label)[:31 - len(tail)].rstrip("' ") + tail)


def empty_sheet_notes(day_groups: Sequence[Tuple[str, Sequence[int]]], sheet_rows: Sequence[Sequence[object]],
                      diagram_days: Iterable[int], what: str) -> List[str]:
    """Why a sheet of a book that has rows elsewhere is empty (a Week 37 XML with no Saturday unit diagrams gave
    an empty SO sheet with nothing said). `what`: 'train departs Brighton', say. Names the days the XML has no unit
    diagrams for either, which usually means it was exported without them."""
    have = set(diagram_days)
    notes = []
    for (dt, days), rows in zip(day_groups, sheet_rows):
        if rows:
            continue
        when = days_phrase(sorted(days)).removesuffix(" only")
        note = f"The {dt} sheet is empty: no {what} on {when} in this XML."
        if not have & set(days):
            note = note[:-1] + (f", and it has no unit diagrams for {when} either. Check that it was exported for "
                                f"{agree(len(days), 'that day', 'those days')}.")
        notes.append(note)
    return notes


def xml_summary(xml: str) -> Tuple[List[str], str, List[int], str]:
    """What the window shows about an XML chosen for a station book: (its stations, its timetable name, the days
    it has unit diagrams for, its start date). The plan read is kept (plan_of), so making the book does not read
    the XML again."""
    from rstools import filecache
    from rstools.fsutil import long_path
    from rstools.statspack.attune import from_records, parse_attune_xml
    from rstools.statspack.engine import cached
    from rstools.statspack.seats import network_stations
    if xml.lower().endswith(".vpt"):                # a VPT: its trains' places, no unit diagrams
        plan = plan_of(xml)
        called = {c.loc for vs in plan.trains.values() for t in vs for c in t.calls}
        stations = sorted({plan.locations.get(tip) or tip for tip in called})
        return stations, timetable_name(plan), [], plan.start
    key, stamp = filecache.key_of(parse_attune_xml, xml)
    records: list = []
    plan = plan_of(xml, records)
    if records and filecache.get(key, stamp) is None:   # the XML was read just now: the Stats Pack's view of it
        filecache.put(key, stamp, from_records(long_path(xml), records))   # from the same reading (audit 4)
    del records
    stations = network_stations(cached(parse_attune_xml, xml))
    return stations, timetable_name(plan), sorted(plan.diagram_days), plan.start


def unknown_stations(xml: str, stations: Sequence[str], merge_xml: Sequence[str] = ()) -> List[str]:
    """The stations that are not locations in the XML (with the other operators' files merged), checked before a
    run from the plans already read (plan_of's store): a file not read yet is not read here (the window's
    thread), and nothing is said about it ([]); the run then checks each station as before."""
    from rstools import filecache
    from rstools.statspack.seats import Stations
    plans = []
    for path in (xml, *merge_xml):
        key, stamp = filecache.key_of(plan_of, path)
        plan = filecache.get(key, stamp)
        if plan is None:
            return []
        plans.append(plan)
    found = Stations(merge_plans(plans[0], plans[1:]).locations if len(plans) > 1 else plans[0].locations)
    return [s for s in dict.fromkeys(x.strip() for x in stations if x.strip()) if not found.find(s)]


def plan_of(xml: str, records: Optional[list] = None) -> Plan:
    """read_plan, kept while the file is unchanged (several books from one XML read it once), in the app's
    shared store of files read (rstools.filecache). A file that fails to read is never kept. `records`: a list
    to keep an Attune XML's records in when it is read now (read_plan)."""
    from rstools import filecache
    key, stamp = filecache.key_of(plan_of, xml)
    plan = filecache.get(key, stamp)
    if plan is None:
        plan = read_plan(xml, records)
        filecache.put(key, stamp, plan)
    return plan


def not_overlapping(plan: Plan, other: Plan) -> str:
    """Why another operator's file cannot be merged into the book's plan (its dates do not overlap), or ''."""
    if plan.start and plan.end and other.start and other.end and (other.start[:10] > plan.end[:10]
                                                                  or other.end[:10] < plan.start[:10]):
        from rstools.rules import show_date
        return (f"{os.path.basename(other.path)} covers {show_date(other.start[:10])} to {show_date(other.end[:10])}, "
                f"which does not overlap the main XML ({show_date(plan.start[:10])} to {show_date(plan.end[:10])}).")
    return ""


def merge_problems(xml: str, paths: Sequence[str]) -> List[str]:
    """The other operators' files that cannot be merged into a book made from `xml` (said when they are added, not
    only when the book is made); a file that cannot be read is left to the run to report."""
    try:
        plan = plan_of(xml)
    except Exception:
        return []
    out = []
    for p in paths:
        try:
            problem = not_overlapping(plan, plan_of(p))
        except Exception:
            continue
        if problem:
            out.append(problem)
    return out


def merge_plans(plan: Plan, others: Sequence[Plan]) -> Plan:
    """The book's own plan with other operators' plans (their own Attune XMLs) added: their trains and unit
    diagrams join the book, each train marked with its operator. A train or diagram whose ID the plan already
    has is renamed 'ID/OPERATOR' so nothing is overwritten. The plans must cover overlapping dates."""
    import copy
    merged = Plan(plan.path, plan.start, dict(plan.locations), {k: list(v) for k, v in plan.trains.items()},
                  list(plan.diagrams), plan.end, plan.operator)
    for other in others:
        op = other.operator or os.path.splitext(os.path.basename(other.path))[0][:12]
        problem = not_overlapping(plan, other)
        if problem:
            raise StationBookError(problem)
        for tip, name in other.locations.items():
            merged.locations.setdefault(tip, name)
        renamed: Dict[str, str] = {}
        for tid, versions in other.trains.items():
            new_id = tid if tid not in merged.trains else f"{tid}/{op}"
            renamed[tid] = new_id
            out = []
            for t in versions:
                t2 = copy.copy(t)
                t2.id, t2.operator = new_id, t.operator or op
                out.append(t2)
            merged.trains[new_id] = out
        keys = {d.key for d in merged.diagrams}
        for d in other.diagrams:
            d2 = copy.deepcopy(d)
            if d2.key in keys:
                d2.key = f"{d.key}/{op}"
            for m in d2.moves:
                m.train = renamed.get(m.train, m.train)
            merged.diagrams.append(d2)
    return merged


def parse_station_list(text: str) -> List[Tuple[str, str]]:
    """'London Kings Cross; London Bridge [10-15]; Cambridge' -> [(station, platforms)]."""
    out = []
    for part in re.split(r"[;\n]", text or ""):
        part = part.strip()
        if not part:
            continue
        m = re.fullmatch(r"(.*?)\s*\[([^\]]*)\]", part)
        out.append((m.group(1).strip(), m.group(2).strip()) if m else (part, ""))
    return [(s, p) for s, p in out if s]


def _books_job(xml: str, entries: Sequence[Tuple[str, str]], kw: dict) -> List[tuple]:
    """Make several books (in a helper process): [(station, path, warnings, summary, error)]."""
    out = []
    for station, plats in entries:
        try:
            path, warnings, summary = make_book(xml, station, platforms=plats, **kw)
            out.append((station, path, warnings, summary, ""))
        except StationBookError as exc:
            out.append((station, "", [], "", str(exc)))
        except Exception as exc:                # any other failure is this station's alone: the rest are still made
            from rstools import errorlog
            out.append((station, "", [], "", errorlog.file_problem(exc) or errorlog.describe(exc)))
    return out


def _books_in_pool(pool, xml: str, entries: Sequence[Tuple[str, str]], kw: dict, done: Dict[int, tuple],
                   progress: Callable[[float, str], None]) -> None:
    """Each station's book made by the pool's helpers, put in `done` by its place in `entries`. The helpers save the
    books, so this process notes each one for a Stop to report (rstools.cancel), and a Stop is looked for here, not
    only as a book ends: the helpers are ended, what they were part-way through is removed and any book that had
    just taken its name is kept and noted."""
    from concurrent.futures import FIRST_COMPLETED, wait
    from rstools import cancel
    from rstools.fsutil import output_folder, safe_stem
    from rstools.pools import stoppable
    folder = output_folder(kw["out_dir"])
    before = set(_names_in(folder))
    try:
        with stoppable(pool, folder), cancel.held():
            jobs = {pool.submit(_books_job, xml, [e], kw): i for i, e in enumerate(entries)}
            pending = set(jobs)
            while pending:
                ended, pending = wait(pending, timeout=0.25, return_when=FIRST_COMPLETED)
                for fut in ended:
                    res = done[jobs[fut]] = fut.result()[0]  # each station's own errors are in its result
                    if res[1]:
                        cancel.saved(res[1])
                cancel.check()
                if ended:
                    progress(0.02 + 0.98 * len(done) / len(entries), f"{len(done)} of {len(entries)} books made")
    except cancel.Cancelled:
        known = before | {os.path.basename(r[1]) for r in done.values() if r[1]}
        left = [safe_stem(entries[i][0]).lower() for i in range(len(entries)) if i not in done]
        for name in _names_in(folder):                      # (a book saved just before its helper was ended)
            if name not in known and name.lower().endswith(".xlsx") and any(s in name.lower() for s in left):
                cancel.saved(os.path.join(folder, name))
        cancel.check()                                      # (the window told, now that all is known)
        raise


def _names_in(folder: str) -> List[str]:
    try:
        return os.listdir(folder)
    except OSError:
        return []


def make_books(xml: str, entries: Sequence[Tuple[str, str]], out_dir: str = "", operator: str = "",
               timetable: str = "", services: str = "", day_types: Sequence[str] = ("SX", "SO", "Su"),
               log: Callable[[str], None] = lambda m: None,
               progress: Callable[[float, str], None] = lambda f, m: None,
               merge_xml: Sequence[str] = (), book_operator: str = "",
               other_operators: Optional[Sequence[str]] = None, cell_notes: Sequence[str] = (),
               earlier: str = "", colour: str = "") -> List[tuple]:
    """A Station Working Book for each (station, platforms), one file each, shared over the CPU cores (each
    helper reads the XML once). Returns [(station, path, warnings, summary, error)] in the order given; a
    station that cannot be made gives its error, the others are still made."""
    _check_xml(xml)
    entries = list(dict.fromkeys((s.strip(), p.strip()) for s, p in entries if s.strip()))   # each book once
    if not entries:
        raise StationBookError("Choose the stations.")
    if earlier:
        from rstools.bookchanges import check_file
        check_file(xml, earlier)
    kw = dict(out_dir=out_dir, operator=operator, timetable=timetable, services=services, day_types=tuple(day_types),
              merge_xml=tuple(merge_xml), book_operator=book_operator,
              other_operators=None if other_operators is None else tuple(other_operators),
              cell_notes=tuple(cell_notes), earlier=earlier, colour=colour)
    import multiprocessing
    done: Dict[int, tuple] = {}
    from rstools import cores
    workers = cores.helpers(len(entries) // 2) if len(entries) >= 4 else 0
    if workers >= 2 and multiprocessing.parent_process() is None:
        from concurrent.futures import ProcessPoolExecutor
        from multiprocessing import get_context
        from rstools.isolate import end_with_app
        log(f"Making {len(entries)} books on {workers} CPU cores...")
        progress(0.02, f"Making {len(entries)} books...")
        try:                                        # one job per station: each helper reads the XML once (cached)
            pool = ProcessPoolExecutor(max_workers=workers, mp_context=get_context("spawn"), initializer=end_with_app)
            _books_in_pool(pool, xml, entries, kw, done, progress)
            results = [done[i] for i in range(len(entries))]
            for st, _path, _w, summary, err in results:
                log(f"{st}: {summary or err}")
            return results
        except Exception as exc:                    # helpers unavailable or lost: make the rest here instead
            log(f"(the rest made one at a time: {exc})")
    results = []
    for n, (station, plats) in enumerate(entries):
        if n in done:                               # already made by a helper: never made twice
            results.append(done[n])
            continue
        part = (lambda f, m, n=n: progress((n + f) / len(entries), m))
        res = _books_job(xml, [(station, plats)], dict(kw, log=log, progress=part))[0]
        results.append(res)
    return results


# --------------------------------------------------------------------------- #
# which of GTR's operators (TLGN / SNGX) a train belongs to
# --------------------------------------------------------------------------- #
from rstools.book_operators import BOOK_OPERATORS  # noqa: E402  (its own module, so the window need not load this one)
TOC_GROUP = {"SN": "SNGX", "GX": "SNGX", "SNGX": "SNGX", "TL": "TLGN", "GN": "TLGN", "TLGN": "TLGN"}


def book_operator_of(text: str) -> str:
    """'TLGN' / 'SNGX' / 'GTR' for an operator choice ('GTR(SNGX)', 'sngx', 'All GTR' ...), '' for free text
    that names none of them (the book then has every train)."""
    t = re.sub(r"[^A-Z]", "", (text or "").upper())
    for key in ("TLGN", "SNGX"):
        if t.endswith(key):
            return key
    return "GTR" if t in ("GTR", "ALLGTR") else ""


def train_groups(plan: Plan) -> Dict[str, Set[str]]:
    """{train ID: {'TLGN' and/or 'SNGX'}} for the book's own trains, from the depot of each unit diagram that
    works them (SNGX: BI, SU, SL; TLGN: HE, TB - rstools.statspack.model.OPERATOR_DEPOTS). A train with no such
    diagram takes the operator of its plan where that is a GTR operator (a VPT's header, e.g. 'SN')."""
    from rstools.statspack.model import OPERATOR_DEPOTS, operator_of
    out: Dict[str, Set[str]] = defaultdict(set)
    for d in plan.diagrams:
        m = re.match(r"[A-Z]+", d.key)
        op = operator_of(m.group()) if m else ""
        if op not in OPERATOR_DEPOTS:
            continue
        for mv in d.moves:
            if mv.train:
                out[mv.train].add(op)
    fallback = TOC_GROUP.get(plan.operator.strip().upper(), "")
    if fallback:
        for tid, versions in plan.trains.items():
            if tid not in out and not any(t.operator for t in versions):
                out[tid].add(fallback)
    return dict(out)


def list_operators(paths: Sequence[str]) -> List[str]:
    """The operators of the trains in other operators' files (XML, VPT or F3 print), sorted; a file that
    cannot be read is skipped. Shown in the app so a book can leave some of them out."""
    found: Set[str] = set()
    for p in paths:
        try:
            other = plan_of(p)
        except Exception:
            continue
        op = other.operator or os.path.splitext(os.path.basename(p))[0][:12]
        found |= {t.operator or op for versions in other.trains.values() for t in versions}
    return sorted(x for x in found if x)


def _short(operator: str) -> str:
    """'GTR(TLGN)' -> 'TLGN' for the sheet names."""
    m = re.search(r"\(([^)]+)\)", operator)
    return m.group(1) if m else operator.strip()


def _plat_order(plat: str) -> Tuple[int, str]:
    """Platforms in number order ('2' before '10', '4A' after '4')."""
    m = re.match(r"\d+", plat)
    return (int(m.group()) if m else 10 ** 6, plat)


def _plat_label(plats: Optional[Set[str]]) -> str:
    """The platforms for the default file name, runs of numbers as ranges: 'platforms 1-3, 5, 7A'."""
    if not plats:
        return ""
    if len(plats) == 1:
        return f"platform {next(iter(plats))}"
    nums = sorted(int(p) for p in plats if p.isdecimal())
    parts: List[str] = []
    for n in nums:
        if parts and parts[-1].split("-")[-1] == str(n - 1):
            parts[-1] = parts[-1].split("-")[0] + f"-{n}"
        else:
            parts.append(str(n))
    parts += sorted(p for p in plats if not p.isdecimal())
    return "platforms " + ", ".join(parts)
