"""Create a CWN from the Attune XML (stage 8b of the plan to 5.0): a tab for each location with every train that
starts, calls or passes there, its units, where they came from and where they berth, in TRENT's layout.

What each column holds (as TRENT's CWN, read against SNGX's May 27 books):
- ID, DAYS, TIME (hh.mm for a passenger train, hh+mm empty, hh/mm passing), PL, DESTINATION (and its route lines,
  '(via ...)' and '(Reverses at ...)'), UNIT and DIAG (coupled units in brackets, one row each, front first), PM (where
  the unit berths at the end of its diagram), the inward working (its time from, FROM, its arrival time and ID) and
  LOC (S where the train starts or its stock changes: units attached or detached, or a reversal; C calling; P
  passing). A starting train's inward is the working its first unit came on ('Berth' when its diagram starts
  there); a train calling or passing shows its own start.
- Days: each train is worked out for every day of the CWN's week; days alike make one row with its DAYS code.
- The VPT (optional) gives each stop's activities: a reversal, attach or detach makes the train start (S) there.
- An earlier CWN (optional) gives TRENT's own names for places, its tabs and their order, and the route lines it
  wrote for each route: a train's '(via ...)' lines are taken from a train with the same route, and only
  otherwise worked out from its reversals.
Nothing else is guessed: the AM column is left empty (how TRENT sets it is still to be confirmed)."""
from __future__ import annotations

import datetime
import itertools
import os
import re
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from functools import partial
from types import SimpleNamespace
from typing import Callable, Dict, FrozenSet, Iterator, List, NamedTuple, Optional, Sequence, Set, Tuple

from rstools import coupling
from rstools.days import code_within
from rstools.naming import plural

Log = Callable[[str], None]
WEEKDAYS = frozenset(range(5))
BASES = {"SX": WEEKDAYS, "SO": frozenset({5}), "SU": frozenset({6})}
STOCK_CHANGES = ("-U", "-D")              # VPT activities: attach, detach
_NEXT = re.compile(r"^([A-Z]{1,4}\d+[A-Z]?)\s+(\d{1,2}[.+]\d{2}[A-Za-z]*)")


class BuildError(Exception):
    """A CWN that cannot be made (shown as it is)."""


# --------------------------------------------------------------------------- #
# What the rows hold
# --------------------------------------------------------------------------- #
@dataclass(frozen=True)
class Unit:
    fleet: str
    diag: str
    pm: str = ""
    am: str = ""
    ends: str = ""              # where this unit's portion ends, when the train divides on the way ('' otherwise)


@dataclass(frozen=True)
class Content:
    """One train's rows at one place on one day (days alike share it)."""
    id: str
    loc: str                    # 'S', 'C' or 'P'
    time: str
    plat: str
    dest: str
    units: Tuple[Unit, ...]
    dep: str = ""               # the inward working: its time from, from where, arrival and ID
    frm: str = ""
    fp: str = ""                # FP / MP / RP: the portion of the inward the units came in
    inwards: str = ""
    in_id: str = ""
    lines: Tuple[str, ...] = ()     # route lines under the destination
    berth: bool = False         # a berth row: units staying here at the end of their diagram


@dataclass
class Block:
    content: Content
    days: Set[int]
    order: Tuple = ()

    def code(self, base: FrozenSet[int]) -> str:
        return code_within(self.days, set(base), sx_style=base == WEEKDAYS)


@dataclass
class Tab:
    code: str                   # the tab's name: CRS, depot code or TIPLOC
    title: str                  # 'Brighton (BTN)'
    tiplocs: FrozenSet[str]
    blocks: List[Block] = field(default_factory=list)


# --------------------------------------------------------------------------- #
# Small helpers
# --------------------------------------------------------------------------- #
def is_empty_class(headcode: str) -> bool:
    from .model import is_ecs
    return is_ecs(headcode)


def hm(secs: Optional[int], sep: str) -> str:
    """A CWN time: hh.mm, hh+mm or hh/mm; '+1' after it past midnight."""
    if secs is None:
        return ""
    secs = int(secs)
    extra = "+1" if secs >= 86400 else ""
    secs %= 86400
    return f"{secs // 3600:02d}{sep}{secs % 3600 // 60:02d}{extra}"


def diag_number(key: str) -> str:
    """'BI19' -> '19': the CWN shows a unit diagram without its depot letters."""
    m = re.match(r"^[A-Za-z]+(\d.*)$", key)
    return m.group(1) if m else key


def _runs(start: str, end: str, date: str) -> bool:
    return (not start or start <= date) and (not end or date <= end)


def first_monday(start: str) -> datetime.date:
    d = datetime.date.fromisoformat(start)
    return d + datetime.timedelta(days=(7 - d.weekday()) % 7)


# --------------------------------------------------------------------------- #
# What an earlier CWN teaches
# --------------------------------------------------------------------------- #
@dataclass
class Learned:
    names: Dict[str, str] = field(default_factory=dict)             # TIPLOC -> TRENT's name
    codes: Dict[str, str] = field(default_factory=dict)             # TIPLOC -> its tab code
    tabs: List[Tuple[str, str, FrozenSet[str]]] = field(default_factory=list)    # (code, title, TIPLOCs)
    dest_lines: Dict[Tuple[str, ...], Tuple[str, ...]] = field(default_factory=dict)   # route ahead -> lines
    from_via: Dict[Tuple[str, ...], str] = field(default_factory=dict)                 # route behind -> '(via X)'
    cover: List[str] = field(default_factory=list)


def _crs() -> Dict[str, List[str]]:
    from rstools.statspack.loadings import crs_table
    try:
        return crs_table()
    except (OSError, ValueError):
        return {}


def _clean(v) -> str:
    return re.sub(r"\s+", " ", str(v or "")).strip()


def learn(model, xml, titles: Optional[Dict[str, str]] = None, crs: Optional[Dict[str, List[str]]] = None
          ) -> Learned:
    """Names, tabs and route lines from an earlier CWN (`model`, cwn_compare.model.CWNModel; `titles` its tabs'
    titles by key, 'Brighton (BTN)') read against the XML (`xml`, a BerthXML), its trains matched by headcode."""
    titles = titles or {}
    crs = _crs() if crs is None else crs
    out = Learned()
    by_id: Dict[str, list] = defaultdict(list)
    for t in xml.trains.values():
        by_id[t.id].append(t)
    votes: Dict[str, Counter] = defaultdict(Counter)
    dest: Dict[Tuple[str, ...], Counter] = defaultdict(Counter)
    via: Dict[Tuple[str, ...], Counter] = defaultdict(Counter)
    tab_tips: Dict[str, Set[str]] = {}
    for key, sm in model.sheets.items():
        tips = set(crs.get(key, [])) or {key}
        tab_tips[key] = tips
        for b in sm.blocks:
            if b.is_berth:
                continue
            versions = by_id.get(b.base_id.upper(), [])
            if not versions:
                continue
            t = versions[0]
            d = re.sub(r"\[.*?\]", "", _clean(b.raw.get("dest"))).strip()
            if d:
                votes[t.calls[-1].loc][d] += 1
            frm = _clean(b.raw.get("from"))
            if _clean(b.raw.get("loc")).upper() != "S":
                f = re.sub(r"\(via .*?\)", "", frm).strip()
                if f:
                    votes[t.calls[0].loc][f] += 1
            at = [i for _tab, i in _visits(t, dict.fromkeys(tips, 0))]
            if not at:
                continue
            i = _nearest_visit(t, at, b.sort_time)
            lines = tuple(n for _r, _k, n in b.notes if n.startswith(("(via ", "(Reverses at ")))
            dest[tuple(c.loc for c in t.calls[i:])][lines] += 1
            if _clean(b.raw.get("loc")).upper() != "S":
                v = re.findall(r"\(via [^)]*\)", frm)
                via[tuple(c.loc for c in t.calls[:i + 1])][" ".join(v)] += 1
    out.names = {k: v.most_common(1)[0][0] for k, v in votes.items()}
    out.dest_lines = {k: v.most_common(1)[0][0] for k, v in dest.items()}
    out.from_via = {k: v.most_common(1)[0][0] for k, v in via.items()}
    by_name: Dict[str, Set[str]] = defaultdict(set)
    for tip, name in out.names.items():
        by_name[name.casefold()].add(tip)
    for key in model.sheets:
        title = _clean(titles.get(key)) or key
        tips = tab_tips[key]
        if tips == {key}:                  # a depot named by its own code ('XBI'): its TIPLOC by name
            name = re.sub(r"\s*\([^)]*\)\s*$", "", title).casefold()
            tips = by_name.get(name, set()) or tips
        out.tabs.append((key, title, frozenset(tips)))
        for tp in tips:
            out.codes.setdefault(tp, key)
    return out


# --------------------------------------------------------------------------- #
# Building
# --------------------------------------------------------------------------- #
class _Plan:
    """The XML (and VPT) worked out day by day for the CWN's week."""

    def __init__(self, xml, acts: Optional[dict], monday: datetime.date, learned: Learned,
                 crs: Dict[str, List[str]]):
        self.xml, self.acts, self.learned = xml, acts or {}, learned
        self.dates = {d: (monday + datetime.timedelta(days=d)).isoformat() for d in range(7)}
        self.by_id: Dict[str, list] = defaultdict(list)
        for t in xml.trains.values():
            self.by_id[t.id].append(t)
        self.on: Dict[str, list] = defaultdict(list)          # train key -> [(diagram, move index)]
        self.ranges = coupling.day_ranges(xml.diagrams)       # (17 Dec 2026) whose coupled units run together
        for dg in xml.diagrams:
            for i, mv in enumerate(dg.moves):
                self.on[mv.key].append((dg, i))
        self.tip_crs: Dict[str, str] = {}
        for code, tips in crs.items():
            for tp in tips:
                self.tip_crs.setdefault(tp, code)

    # -- names and codes --
    def name(self, tip: str) -> str:
        return self.learned.names.get(tip) or self.xml.locations.get(tip) or tip

    def code(self, tip: str) -> str:
        return self.learned.codes.get(tip) or self.tip_crs.get(tip) or tip

    # -- day by day --
    def version(self, headcode: str, day: int):
        date = self.dates[day]
        for t in self.by_id.get(headcode, ()):
            if day in t.days and _runs(t.start, t.end, date):
                return t
        return None

    def diagram_runs(self, dg, day: int) -> bool:
        return day in dg.days and _runs(dg.start, dg.end, self.dates[day])

    def units_leaving(self, t, i: int, day: int) -> list:
        """The diagrams on train `t` as it leaves call `i`, front first: [(diagram, move index)]."""
        found = []
        for dg, k in self.on.get(t.key, ()):
            if not self.diagram_runs(dg, day):
                continue
            span = _span(t, dg.moves[k])
            if span is not None and span[0] <= i < span[1]:
                found.append((dg, k))
        if len(found) > 1:
            order = found[0][0].moves[found[0][1]].coupled
            found.sort(key=lambda f: order.index(f[0].key) if f[0].key in order else len(order))
        return found

    def activities(self, t, loc: str, day: int) -> Optional[FrozenSet[str]]:
        for days, at in self.acts.get(t.id, ()):
            if day in days:
                return at.get(loc, frozenset())
        return None

    def reverses(self, t, i: int, day: int) -> bool:
        a = self.activities(t, t.calls[i].loc, day) or frozenset()
        return any("RM" in x for x in a)

    # -- one train at one place --
    def content(self, t, i: int, day: int) -> Content:
        c = t.calls[i]
        ecs = is_empty_class(t.id)
        units = self.units_leaving(t, i, day)
        if i == 0:
            loc = "S"
        else:
            came = {dg.key for dg, _ in self.units_leaving(t, i - 1, day)}
            acts = self.activities(t, c.loc, day) or frozenset()
            changed = came != {dg.key for dg, _ in units}
            loc = "S" if changed or self.reverses(t, i, day) or acts & set(STOCK_CHANGES) else ("C" if c.stops else "P")
        sep = "/" if loc == "P" else ("+" if ecs else ".")
        when = c.dep if c.dep is not None else c.arr
        last = [_off_train(dg, k) for dg, k in units]
        ends = [self.name(x) for x in last]
        divides = any(x != t.calls[-1].loc for x in last)
        shown = tuple(Unit(dg.fleet, diag_number(dg.key), self.code(dg.moves[-1].dest), ends=e if divides else "")
                      for (dg, _k), e in zip(units, ends))
        ahead = tuple(x.loc for x in t.calls[i:])
        lines = self.learned.dest_lines.get(ahead)
        if lines is None:
            lines = tuple(f"(via {self.name(x.loc)})" for j, x in enumerate(t.calls[i + 1:-1], i + 1)
                          if self.reverses(t, j, day))
        base = dict(id=t.id, loc=loc, time=hm(when, sep), plat=c.plat or "", dest=self.name(t.calls[-1].loc),
                    units=shown, lines=lines)
        joined_here = bool(units) and units[0][0].moves[units[0][1]].origin == c.loc
        if loc == "S" and units and not joined_here and i > 0:
            o = t.calls[0]                  # its front unit came on this train: the train's own start
            base.update(frm=self.name(o.loc), dep=hm(o.dep, "+" if ecs else "."), in_id=t.id,
                        inwards=hm(c.arr if c.arr is not None else c.dep, "+" if ecs else "."))
        elif loc == "S":
            if units:
                dg, k = units[0]
                if k == 0:
                    base.update(frm="Berth")
                else:
                    p = dg.moves[k - 1]
                    s = "+" if is_empty_class(p.train) else "."
                    fp = ""
                    inbound = coupling.together(p.coupled, day, dg.key, p.train, self.ranges, self.dates[day])
                    if len(inbound) > 1 and len(units) < len(inbound):
                        pos = inbound.index(dg.key) if dg.key in inbound else -1
                        fp = "FP" if pos == 0 else "RP" if pos == len(inbound) - 1 else "MP" if pos > 0 else ""
                    base.update(frm=self.name(p.origin), dep=hm(p.dep, s), inwards=hm(p.arr, s), in_id=p.train, fp=fp)
        else:
            o = t.calls[0]
            behind = tuple(x.loc for x in t.calls[:i + 1])
            via = self.learned.from_via.get(behind)
            if via is None:
                via = " ".join(f"(via {self.code(x.loc)})" for j, x in enumerate(t.calls[1:i], 1)
                               if self.reverses(t, j, day))
            frm = self.name(o.loc) + (f" {via}" if via else "")
            base.update(frm=frm, dep=hm(o.dep, "+" if ecs else "."), in_id=t.id,
                        inwards=hm(c.arr if c.arr is not None else c.dep, sep))
        return Content(**base)

    def berth(self, dg, day: int) -> Content:
        """The berth row of a unit whose diagram ends at the place."""
        last = dg.moves[-1]
        t = self.version(last.train, day)
        plat = ""
        if t is not None:
            ends = [c for c in t.calls if c.loc == last.dest]
            plat = ends[-1].plat if ends else ""
        # one note per day code ('HE321 06.45MSX', 'HE321 05.45SO'): the one for this day, as the berthing chart
        # reads them (18 Dec 2026: the first was always used, so a Monday berth showed Saturday's working)
        from rstools.berthing.stays import WEEK, next_note
        own, _nday = next_note(dg.notes, day, WEEK)
        nxt = _NEXT.match(own.string) if own is not None else None
        nxt = nxt or next((m for m in (_NEXT.match(n) for n in dg.notes) if m), None)
        dest = f"Berth {nxt.group(1)} {nxt.group(2)}" if nxt else "Berth"
        s = "+" if is_empty_class(last.train) else "."
        return Content(id="", loc="S", time="", plat=plat or "", dest=dest,
                       units=(Unit(dg.fleet, diag_number(dg.key)),), frm=self.name(last.origin),
                       dep=hm(last.dep, s), inwards=hm(last.arr, s), in_id=last.train, berth=True)


def _span(t, mv) -> Optional[Tuple[int, int]]:
    """The calls of train `t` a unit's move covers: (the call it leaves, the call it arrives at), or None when the
    train does not call at both. Where the train calls at the place more than once (out to a depot and back), the
    call is the one at the move's own time; without one, the first for its origin and the last for its
    destination, as for every other train."""
    starts = [j for j, c in enumerate(t.calls) if c.loc == mv.origin]
    ends = [j for j, c in enumerate(t.calls) if c.loc == mv.dest]
    if not starts or not ends:
        return None
    a, b = starts[0], ends[-1]
    if len(starts) > 1:
        a = next((j for j in starts if _same_time(t.calls[j].dep, mv.dep)), a)
    if len(ends) > 1:
        b = next((j for j in ends if j > a and _same_time(t.calls[j].arr, mv.arr)), b)
    return a, b


def _same_time(call: Optional[int], move: Optional[int]) -> bool:
    """A call's time and a move's are the same time of day (a diagram counts on past midnight, a train from its
    own day)."""
    return call is not None and move is not None and (int(call) - int(move)) % 86400 == 0


def _visits(t, where: Dict[str, int]) -> List[Tuple[int, int]]:
    """(tab, call index) of each visit train `t` makes to a tab's places before its last call: calls one after
    another at one tab (two TIPLOCs of a station) are one visit, listed at the first; a call there again after
    the train has been elsewhere is another visit, with rows of its own (TRENT's CWN lists both)."""
    out: List[Tuple[int, int]] = []
    before: Optional[int] = None
    for i, c in enumerate(t.calls[:-1]):
        at = where.get(c.loc)
        if at is not None and at != before:
            out.append((at, i))
        before = at
    return out


def _nearest_visit(t, at: Sequence[int], when: Optional[int]) -> int:
    """Which of train `t`'s visits to a place (`at`, the call each starts at) a CWN's row there is for: the one
    nearest the row's time (minutes), as each visit has its own route ahead and behind; the first without a
    time."""
    if len(at) == 1 or when is None:
        return at[0]
    from .reorder import time_gap

    def gap(i: int) -> int:
        c = t.calls[i]
        secs = c.dep if c.dep is not None else c.arr
        return time_gap(int(secs) // 60, when) if secs is not None else 1440
    return min(at, key=gap)


def _off_train(dg, k: int) -> str:
    """Where the unit leaves the train of its move `k` (Attune may give one train in several moves)."""
    while k + 1 < len(dg.moves) and dg.moves[k + 1].key == dg.moves[k].key:
        k += 1
    return dg.moves[k].dest


def _order_key(c: Content) -> Tuple:
    t = c.time if c.time else c.inwards
    m = re.match(r"(\d{2})\D(\d{2})(\+1)?", t or "")
    mins = (int(m.group(1)) * 60 + int(m.group(2)) + (1440 if m.group(3) else 0)) if m else 99999
    return (1 if c.berth else 0, mins, c.id or c.in_id)


def build(xml, acts: Optional[dict], learned: Learned, monday: datetime.date, base: FrozenSet[int],
          crs: Optional[Dict[str, List[str]]] = None, tabs: Optional[Sequence[Tuple[str, str, FrozenSet[str]]]] = None
          ) -> List[Tab]:
    """Every tab's blocks: each train starting, calling or passing there, and each unit berthing there at the end
    of its diagram, worked out for every day of `base` and merged where the days are alike."""
    crs = _crs() if crs is None else crs
    plan = _Plan(xml, acts, monday, learned, crs)
    chosen = list(tabs or learned.tabs or default_tabs(xml, plan))
    where: Dict[str, int] = {}
    for n, (_code, _title, tips) in enumerate(chosen):
        for tp in tips:
            where.setdefault(tp, n)
    found: List[Dict[Tuple, Dict[Content, Set[int]]]] = [defaultdict(dict) for _ in chosen]
    for day in sorted(base):
        date = plan.dates[day]
        for t in xml.trains.values():
            if day not in t.days or not _runs(t.start, t.end, date):
                continue
            nth: Dict[int, int] = defaultdict(int)             # tab -> the train's visits there so far
            for at, i in _visits(t, where):
                content = plan.content(t, i, day)
                found[at][("T", t.id, nth[at])].setdefault(content, set()).add(day)
                nth[at] += 1
        for dg in xml.diagrams:
            if not plan.diagram_runs(dg, day) or not dg.moves:
                continue
            end = where.get(dg.moves[-1].dest)
            if end is None:
                continue
            content = plan.berth(dg, day)
            found[end][("B", dg.key)].setdefault(content, set()).add(day)
    out = []
    for (code, title, tips), groups in zip(chosen, found):
        tab = Tab(code, title, frozenset(tips))
        # each version at its own time, as TRENT lists them (one headcode can be two trains, hours apart); versions at
        # the same time by day
        for variants in groups.values():
            for content, days in variants.items():
                tab.blocks.append(Block(content, days, _order_key(content) + (min(days),)))
        tab.blocks.sort(key=lambda b: b.order)
        out.append(tab)
    return out


def default_tabs(xml, plan: _Plan) -> List[Tuple[str, str, FrozenSet[str]]]:
    """Without an earlier CWN: a tab for every place a train starts or ends, by its tab code, in code order."""
    tips: Dict[str, Set[str]] = defaultdict(set)
    for t in xml.trains.values():
        for c in (t.calls[0], t.calls[-1]):
            tips[plan.code(c.loc)].add(c.loc)
    return [(code, f"{plan.name(sorted(ts)[0])} ({code})", frozenset(ts)) for code, ts in sorted(tips.items())]


# --------------------------------------------------------------------------- #
# Writing
# --------------------------------------------------------------------------- #
HEAD = ("ID", "DAYS", "TIME", "PL", "DESTINATION", "UNIT", "AM", "PM", "DIAG", "", "FROM", "", "INWARDS", "ID",
        "LOC")
WIDTHS = (9, 6.1, 10, 5, 39, 9, 13, 13, 9, 10, 39, 4, 10, 9, 3)
BAND = "F5F5F5"
KEY = (("(377", "120)", "Units/diagrams shown in brackets indicate coupled units"), ("(377", "121)", ""),
       ("[Eastbourne]", "", "Portion of train detaches en route and terminates at this location"),
       ("", "", "Through trains with no stock alterations are shown in italics"),
       ("AM", "", "Location where unit berths after the end of the morning peak"),
       ("PM", "", "Location where unit berths after the end of the day"))
FONT = "Courier New"


def rows_of(block: Block, base: FrozenSet[int]) -> List[List[str]]:
    """The sheet rows of one block: its main row, a row for each further coupled unit, then its route lines."""
    c = block.content
    us = c.units or (Unit("", ""),)
    many = len(us) > 1
    out = []
    for n, u in enumerate(us):
        fleet = f"({u.fleet}" if many else u.fleet
        diag = f"{u.diag})" if many else u.diag
        portion = f"[{u.ends}]" if u.ends else ""
        if n == 0:
            dest = f"{c.dest} {portion}" if portion and u.ends != c.dest else c.dest
            out.append([c.id, block.code(base), c.time, c.plat, dest, fleet, u.am, u.pm, diag, c.dep, c.frm,
                        c.fp, c.inwards, c.in_id, c.loc])
        else:
            out.append(["", "", "", "", portion, fleet, u.am, u.pm, diag, "", "", "", "", "", c.loc])
    for line in c.lines:
        out.append(["", "", "", "", line, "", "", "", "", "", "", "", "", "", c.loc])
    return out


def has_inward(c: Content) -> bool:
    """Whether the row's units come in on a train (TRENT prints such a row bold), not off a berth."""
    return bool(c.in_id)


def text_cell(ws, value):
    """A write-only cell holding `value` (through fsutil.clean_cell), text starting with '=' kept as text, not
    made a formula (fsutil.plain_text's rule: plain_text cannot visit a write-only sheet's cells)."""
    from openpyxl.cell import WriteOnlyCell

    from rstools.fsutil import clean_cell
    cell = WriteOnlyCell(ws, clean_cell(value))
    if cell.data_type == "f":
        cell.data_type = "s"
    return cell


class Looks:
    """A workbook's cell formats, each worked out once: openpyxl looks a font, border, alignment and fill up in its
    lists for every cell given them, most of the time a CWN took to write (5.0.41). `put` gives a cell a look set
    before by its number; the look's objects are kept, so an id is never another object's."""

    def __init__(self) -> None:
        self.known: Dict[tuple, tuple] = {}

    def put(self, cell, font=None, border=None, alignment=None, fill=None, number_format: str = "") -> None:
        key = (id(font), id(border), id(alignment), id(fill), number_format)
        got = self.known.get(key)
        if got is not None:
            cell._style = got[0]                  # (a write-only cell: nothing changes its look after this)
            return
        if number_format:
            cell.number_format = number_format
        for name, value in (("font", font), ("border", border), ("alignment", alignment), ("fill", fill)):
            if value is not None:
                setattr(cell, name, value)
        self.known[key] = (cell._style, font, border, alignment, fill)


def cover_rows(tabs: Sequence[Tab], cover: Sequence[str]) -> Iterator[Tuple[Sequence[str], str]]:
    """The first sheet's rows, each with its look: '' (none), 'big' or 'small'."""
    for line in cover:
        yield (line,), "big"
    yield (), ""
    for row in KEY:
        yield row, "small"
    yield (), ""
    for tab in tabs:
        yield (f"{tab.code} {tab.title}",), ""


def tab_rows(tab: Tab, base: FrozenSet[int]) -> Iterator[Tuple[List[str], str, bool]]:
    """A tab's rows under its title and heading rows: (values, 'plain', 'bold' or 'through', whether shaded). What
    `write` writes and `read_built` reads, so a week read from memory is the week the file would hold."""
    # (as TRENT's CWNs: every row bold but a start whose units come off a berth, with no inward working; the
    #  owner, 17 Dec 2026)
    for n, block in enumerate(tab.blocks):
        look = "through" if block.content.loc in ("C", "P") else "bold" if has_inward(block.content) else "plain"
        for values in rows_of(block, base):
            yield values, look, n % 2 == 0


def titled(tabs: Sequence[Tab]) -> List[Tuple[str, Tab]]:
    """Each tab with its sheet's name in the workbook."""
    from rstools.fsutil import sheet_title
    taken = ["Cover"]
    for tab in tabs:
        taken.append(sheet_title(tab.code, taken))
    return list(zip(taken[1:], tabs))


def write(tabs: Sequence[Tab], base: FrozenSet[int], cover: Sequence[str], path: str) -> None:
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side

    from rstools.printfit import fit
    wb = Workbook(write_only=True)
    looks = Looks()
    head = Font(name=FONT, size=12, bold=True)
    fonts = {"plain": Font(name=FONT, size=12), "bold": head,
             "through": Font(name=FONT, size=12, bold=True, italic=True)}
    band = PatternFill("solid", fgColor="FF" + BAND)
    hair = Border(bottom=Side(style="hair"))
    left, right, centre = Alignment(horizontal="left"), Alignment(horizontal="right"), Alignment(horizontal="center")
    front = {"big": (Font(name=FONT, size=42, bold=True), centre), "small": (Font(name=FONT, size=10), None),
             "": (None, None)}

    ws = wb.create_sheet("Cover")
    ws.column_dimensions["A"].width = 110
    fit(ws)                                  # (before the first row: a write-only sheet writes its set-up then)
    for line, look in cover_rows(tabs, cover):
        cells: list = []
        for v in line:
            if not v and look == "small":        # (no format on an empty cell: Excel counts each one)
                cells.append(None)
                continue
            cell = text_cell(ws, v)
            if look:
                font, alignment = front[look]
                looks.put(cell, font=font, alignment=alignment)
            cells.append(cell)
        ws.append(cells)
    for title, tab in titled(tabs):
        ws = wb.create_sheet(title)
        for n, w in enumerate(WIDTHS, 1):
            ws.column_dimensions[chr(64 + n)].width = w
        ws.freeze_panes = "A3"
        fit(ws)
        ws.print_title_rows = "1:2"
        cell = text_cell(ws, tab.title)
        looks.put(cell, font=head)
        ws.append([cell])
        cells = []
        for h in HEAD:
            if not h:
                cells.append(None)
                continue
            cell = text_cell(ws, h)
            looks.put(cell, font=head, alignment=left)
            cells.append(cell)
        ws.append(cells)
        for values, look, shaded in tab_rows(tab, base):
            cells = []
            for col, v in enumerate(values, 1):
                cell = text_cell(ws, v or None)
                looks.put(cell, font=fonts[look], border=hair, alignment=right if col == 6 else left,
                          fill=band if shaded else None)
                cells.append(cell)
            ws.append(cells)
    from rstools.xlsave import save_written
    save_written(wb, path)


class _Cell(NamedTuple):
    """One cell as the CWN reader looks at it."""
    value: Optional[str]
    font: SimpleNamespace
    fill: Optional[SimpleNamespace]
    number_format: str = "General"


class _Sheet:
    """One built sheet as the CWN reader asks for it, its rows made as they are read so none stay in memory."""

    def __init__(self, title: str, rows: Callable[[], Iterator[Tuple[_Cell, ...]]]):
        self.title, self.rows = title, rows

    def iter_rows(self, min_row: int = 1, max_row: Optional[int] = None, max_col: Optional[int] = None,
                  values_only: bool = False) -> Iterator[tuple]:
        for row in itertools.islice(self.rows(), min_row - 1, max_row):
            yield tuple(c.value for c in row[:max_col]) if values_only else row[:max_col]


def read_built(tabs: Sequence[Tab], base: FrozenSet[int], cover: Sequence[str] = ("",)):
    """The CWN `write` would make of these tabs as the CWN reader reads it (a CWNModel), with no file written: writing
    each week and reading it back was two fifths of the time CWNs by period took (5.0.41)."""
    from rstools.fsutil import clean_cell

    from .model import parse_workbook
    fonts = {"plain": SimpleNamespace(b=False, i=False), "bold": SimpleNamespace(b=True, i=False),
             "through": SimpleNamespace(b=True, i=True)}
    band = SimpleNamespace(fill_type="solid", fgColor=SimpleNamespace(rgb="FF" + BAND))
    seen: Dict[str, Optional[str]] = {"": None}

    def row_of(values: Sequence[str], look: str, shaded: bool = False) -> Tuple[_Cell, ...]:
        for v in values:
            if v not in seen:
                seen[v] = clean_cell(v)
        font, fill = fonts[look], band if shaded else None
        return tuple([_Cell(seen[v], font, fill) for v in values])

    def front() -> Iterator[Tuple[_Cell, ...]]:
        for line, _look in cover_rows(tabs, cover):
            yield row_of(line, "plain")

    def rows_in(tab: Tab) -> Iterator[Tuple[_Cell, ...]]:
        yield row_of((tab.title,), "bold")
        yield row_of(HEAD, "bold")
        for values, look, shaded in tab_rows(tab, base):
            yield row_of(values, look, shaded)
    sheets = [_Sheet("Cover", front)] + [_Sheet(title, partial(rows_in, tab)) for title, tab in titled(tabs)]
    return parse_workbook(SimpleNamespace(worksheets=sheets))


# --------------------------------------------------------------------------- #
# The tool
# --------------------------------------------------------------------------- #
def span_of(start: str, end: str, base: FrozenSet[int]) -> Tuple[datetime.date, datetime.date]:
    """The first and last date in start..end that falls on one of `base`'s days (the CWN's dates on its cover)."""
    a, b = datetime.date.fromisoformat(start), datetime.date.fromisoformat(end)
    while a.weekday() not in base and a < b:
        a += datetime.timedelta(days=1)
    while b.weekday() not in base and b > a:
        b -= datetime.timedelta(days=1)
    return a, b


def _week_of(xml, week: str, base: FrozenSet[int]) -> datetime.date:
    """The Monday of the week the CWN is for: the one typed, else the XML's first whole week (the week it starts in,
    when it has none). BuildError when the XML gives no dates or the week is outside them."""
    try:
        first, last = datetime.date.fromisoformat(xml.start), datetime.date.fromisoformat(xml.end)
    except ValueError:
        raise BuildError("The Attune XML does not give the dates it runs from and to, so a CWN cannot be made from "
                         "it. Export it from Attune again.") from None
    try:
        monday = datetime.date.fromisoformat(week) if week else first_monday(xml.start)
    except ValueError:
        raise BuildError(f"'{week}' is not a date: type it as yyyy-mm-dd, e.g. 2027-05-17.") from None
    if monday.weekday() != 0:
        raise BuildError(f"The week must start on a Monday: {monday:%d/%m/%Y} is a {monday:%A}.")

    def outside() -> bool:
        return not any(first <= monday + datetime.timedelta(days=d) <= last for d in base)
    if not week and outside():
        monday = first - datetime.timedelta(days=first.weekday())
    if outside():
        raise BuildError(f"The Attune XML runs from {first:%d/%m/%Y} to {last:%d/%m/%Y}, which has none of the CWN's "
                         f"days in the week of {monday:%d/%m/%Y}, so no CWN was made. Choose a week or days it covers.")
    return monday


def default_stem(xml_path: str, days: str) -> str:
    stem = os.path.splitext(os.path.basename(xml_path))[0]
    return f"{stem} – {days} CWN"


def create_cwn(xml_path: str, vpt_path: str = "", learn_from: str = "", days: str = "SX", week: str = "",
               out_dir: str = "", name: str = "", title: str = "", operator: str = "", log: Log = lambda m: None,
               progress: Callable[[float, str], None] = lambda f, m: None) -> dict:
    """A CWN for `days` ('SX', 'SO' or 'SU') of the week starting `week` (a Monday, 'yyyy-mm-dd'; default the
    first of the XML), from the Attune XML at `xml_path`; `vpt_path` the timetable's VPT for its activities;
    `learn_from` an earlier CWN for TRENT's names, tabs and route lines. Returns {'path', 'summary', 'warnings'}."""
    from rstools.berthing.xmlread import BerthingError, read_xml
    from rstools.fsutil import atomic_new_path, output_folder, save_output, unique_stem
    from rstools.naming import output_stem
    days = days.upper()
    if days not in BASES:
        raise BuildError("Choose the days the CWN is for: SX, SO or SU.")
    for p in (xml_path, vpt_path, learn_from):
        if p and not os.path.isfile(p):
            from rstools.fsutil import no_file
            raise BuildError(no_file(p))
    progress(0.05, "Reading the timetable...")
    log(f"Reading {os.path.basename(xml_path)}")
    try:
        xml = read_xml(xml_path)
    except BerthingError as exc:
        raise BuildError(str(exc)) from exc
    monday = _week_of(xml, week, BASES[days])
    acts = None
    warnings: List[str] = []
    if vpt_path:
        from rstools.timetable import vpt
        from rstools.timetable.prints import PrintError
        log(f"Reading {os.path.basename(vpt_path)}")
        try:
            acts = vpt.activities(vpt_path)
        except PrintError as exc:
            raise BuildError(str(exc)) from exc
    else:
        warnings.append("No VPT was given, so reversals, attaching and detaching are not known: a train is marked S "
                        "only where it starts or its units change.")
    crs = _crs()
    learned = Learned()
    if learn_from:
        from .loader import LoadError, load_any
        from .model import parse_workbook
        progress(0.15, "Reading the earlier CWN...")
        log(f"Reading {os.path.basename(learn_from)}")
        try:
            wb = load_any(learn_from, read_only=True)         # (only read: no formats, a fraction of the memory)
        except LoadError as exc:
            raise BuildError(str(exc)) from exc
        try:
            model = parse_workbook(wb)
            titles = {k: str(wb[sm.title].cell(1, 1).value or "") for k, sm in model.sheets.items()}
            if not operator and model.other_sheets:
                operator = _clean(wb[model.other_sheets[0]].cell(1, 1).value)
        finally:
            wb.close()
        if not model.sheets:
            raise BuildError("No CWN location tabs (with an ID / TIME heading row) were found in the earlier CWN.")
        learned = learn(model, xml, titles, crs)
        log(f"Learned {plural(len(learned.names), 'place name')} and {plural(len(learned.tabs), 'tab')}")
    progress(0.3, "Working out the trains...")
    tabs = build(xml, acts, learned, monday, BASES[days], crs)
    tabs = [t for t in tabs if t.blocks]
    if not tabs:
        where = " at the earlier CWN's locations" if learned.tabs else ""
        raise BuildError(f"The Attune XML has no {days} trains{where} in the week of {monday:%d/%m/%Y}, so no CWN was "
                         "made.")
    folder = output_folder(out_dir)
    stem = output_stem(name) or default_stem(xml_path, days)
    out = os.path.join(folder, unique_stem(folder, stem, (".xlsx",)) + ".xlsx")
    first, last = span_of(xml.start, xml.end, BASES[days])
    plan_name = os.path.splitext(os.path.basename(xml_path))[0]
    cover = [operator or "", "Carriage Working Notice", title or f"{days} {plan_name}",
             f"{first:%d/%m/%y} To {last:%d/%m/%y}", f"Made from the Attune XML{' and VPT' if vpt_path else ''}, "
             f"week of {monday:%d/%m/%Y}"]
    progress(0.8, "Saving...")
    def save() -> None:
        with atomic_new_path(out) as tmp:      # never over a file that appeared meanwhile, never half-written
            write(tabs, BASES[days], cover, tmp)
    save_output(save, out, BuildError)
    log(f"Saved: {out}")
    progress(1.0, "Done")
    rows = sum(len(t.blocks) for t in tabs)
    return {"path": out, "warnings": warnings,
            "summary": f"{plural(len(tabs), 'tab')} and {plural(rows, 'train row')} made from the XML."}

