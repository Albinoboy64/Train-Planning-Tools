"""Create a CWN from the Attune XML (stage 8b of the plan to 5.0): a tab for each location with every train that
starts, calls or passes there, its units, where they came from and where they berth, in TRENT's layout.

What each column holds (as TRENT's CWN, read against SNGX's May 27 books):
- ID, DAYS, TIME (hh.mm for a passenger train, hh+mm empty, hh/mm passing), PL, DESTINATION (and its route lines,
  '(via ...)' and '(Reverses at ...)'), UNIT and DIAG (coupled units in brackets, one row each, front first), PM (where
  the unit berths at the end of its diagram), the inward working (its time from, FROM, its arrival time and ID) and
  LOC (S where the train starts or its stock changes: units attached or detached, or a reversal; C calling; P
  passing). A starting train's inward is the working its first unit came on ('Berth' when its diagram starts
  there), and a unit that came another way has its own on its row; a train calling or passing shows its own start.
- A portion's own end or start in square brackets, in DESTINATION and FROM, where it is not the train's: followed
  through each place Attune's plan has it join or leave a through train (ATTTT, DETTT), and given again on a further
  unit's row only when it is another place than the row above's.
- A Berth row for each train units end on, a row for each unit: its next working and, where it leaves coupled, its
  position on the road ((1) the front, as Attune's (F), (M) and (R)).
- Under a start and a berth, the activities Attune's plan has there (CET REQUIRED...) and the notes typed on the
  diagram, in capitals as TRENT prints them.
- Days: each train is worked out for every day of the CWN's week; days alike make one row with its DAYS code.
- The VPT (optional) gives each stop's activities: a reversal, attach or detach makes the train start (S) there.
- An earlier CWN (optional) gives TRENT's own names for places, its tabs and their order, and the route lines it
  wrote for each route: a train's '(via ...)' lines are taken from a train with the same route, and only
  otherwise worked out from its reversals.
- The AM column and the letters after diagram numbers ('19A') are not in the XML: they are copied from the earlier CWN
  (cwn_compare.amletters), and left out without one."""
from __future__ import annotations

import datetime
import itertools
import os
import re
from collections import Counter, defaultdict
from dataclasses import dataclass, field, replace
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
_NEXT = re.compile(r"^([A-Z]{1,4}\d+[A-Z]?)\s+(\d{1,2})([:.+])(\d{2})([A-Za-z]*)\s*(?:\(([FMR])\))?")
VIA = re.compile(r"\(via (?:[^()]|\([^()]*\))*\)")     # '(via WCR/BAL(R))' has brackets of its own
# the activities TRENT's CWN gives a line of their own ('CET REQUIRED'), in its order: attaching and detaching are shown
# where units berth and at depots and sidings, not under a train at a station
REQUIRED = ("ATTACH", "CET", "DETACH", "FUEL", "WASH")
AT_DEPOTS = frozenset({"ATTACH", "DETACH"})
THROUGH = frozenset({"ATTTT", "DETTT"})      # joining or leaving a through train: the unit's working goes on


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
    dest: str = ""              # a berth row: this unit's own next working ('' for the first, which is Content's)
    dep: str = ""               # a further unit's own inward working, where it is not the one of the row above; its
    frm: str = ""               # FROM alone ('[Reigate]') where only its portion's start differs
    fp: str = ""
    inwards: str = ""
    in_id: str = ""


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
            if b.is_berth:                 # (only the route its train came by)
                _learn_inward(by_id, b, tips, via)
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
                f = re.sub(rf"{VIA.pattern}|\[.*?\]", "", frm).strip()
                if f:
                    votes[t.calls[0].loc][f] += 1
            else:
                _learn_inward(by_id, b, tips, via)
            at = [i for _tab, i in _visits(t, dict.fromkeys(tips, 0))]
            if not at:
                continue
            i = _nearest_visit(t, at, b.sort_time)
            lines = tuple(n for _r, _k, n in b.notes if n.startswith(("(via ", "(Reverses at ")))
            dest[tuple(c.loc for c in t.calls[i:])][lines] += 1
            if _clean(b.raw.get("loc")).upper() != "S":
                v = VIA.findall(frm)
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
    own = {key for key in model.sheets if key in xml.locations and key not in crs}
    if own:                                # a place with a tab of its own beside its station's (Bognor's platforms and
        for tp in own:                     # its sidings): units berth on that one, and TRENT gives its code
            out.codes[tp] = tp
        out.tabs = [(key, title, tips if key in own else (tips - own or tips)) for key, title, tips in out.tabs]
    return out


def _learn_inward(by_id: Dict[str, list], b, tips: Set[str], via: Dict[Tuple[str, ...], Counter]) -> None:
    """The '(via ...)' an earlier CWN gives in FROM to the inward working of a train that starts, or units that berth
    (block `b`), counted against that working's route to the place (`tips`)."""
    came, frm = by_id.get(_clean(b.raw.get("in_id")).upper()), _clean(b.raw.get("from"))
    ends = [i for i, c in enumerate(came[0].calls) if i and c.loc in tips] if came and frm else []
    if came and ends:
        via[tuple(c.loc for c in came[0].calls[:ends[-1] + 1])][" ".join(VIA.findall(frm))] += 1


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
        self.stations = {c.loc for t in xml.trains.values() if not is_empty_class(t.id) for c in t.calls if c.stops}
        self.ending: Dict[int, Dict[str, list]] = {}          # day -> where units berth -> their diagrams
        for day in self.dates:
            at: Dict[str, list] = defaultdict(list)
            for dg in xml.diagrams:
                if dg.moves and self.diagram_runs(dg, day):
                    at[dg.moves[-1].dest].append(dg)
            self.ending[day] = at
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

    def activities(self, t, i: int, day: int) -> Optional[FrozenSet[str]]:
        """The VPT's activities of train `t` at its call `i`: those of that visit alone where it is at the place more
        than once, or of the place's every visit when the VPT has another number of them."""
        loc = t.calls[i].loc
        for days, at in self.acts.get(t.id, ()):
            if day in days:
                visits = [j for j, c in enumerate(t.calls[:-1]) if c.loc == loc]
                if i in visits and (loc, len(visits) - 1) in at and (loc, len(visits)) not in at:
                    return at[loc, visits.index(i)]
                return at.get(loc, frozenset())
        return None

    def reverses(self, t, i: int, day: int) -> bool:
        a = self.activities(t, i, day) or frozenset()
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
            acts = self.activities(t, i, day) or frozenset()
            changed = came != {dg.key for dg, _ in units}
            loc = "S" if changed or self.reverses(t, i, day) or acts & set(STOCK_CHANGES) else ("C" if c.stops else "P")
        sep = "/" if loc == "P" else ("+" if ecs else ".")
        when = c.dep if c.dep is not None else c.arr
        ends = [self.name(_goes_to(dg, k)) for dg, k in units]
        divides = any(e != self.name(t.calls[-1].loc) for e in ends)
        came_in = self.inwards(t, i, units, day, sep if loc != "S" else "+" if ecs else ".", loc == "S")
        ahead = tuple(x.loc for x in t.calls[i:])
        lines = self.learned.dest_lines.get(ahead)
        if lines is None:
            lines = tuple(f"(via {self.name(x.loc)})" for j, x in enumerate(t.calls[i + 1:-1], i + 1)
                          if self.reverses(t, j, day))
        if loc == "S":
            lines += _required([(dg, k) for dg, k in units if dg.moves[k].origin == c.loc], c.loc,
                               c.loc not in self.stations)
        first = came_in[0] if came_in else Inward()
        return Content(id=t.id, loc=loc, time=hm(when, sep), plat=c.plat or "", dest=self.name(t.calls[-1].loc),
                       units=tuple(Unit(dg.fleet, diag_number(dg.key), self.code(dg.moves[-1].dest),
                                        ends=e if divides else "", **own)
                                   for (dg, _k), e, own in zip(units, ends, _further(came_in))),
                       lines=lines, dep=first.dep, frm=first.whence(), fp=first.fp, inwards=first.inwards,
                       in_id=first.in_id)

    # -- where the units came from --
    def inwards(self, t, i: int, units: list, day: int, sep: str, starts: bool) -> List["Inward"]:
        """The inward working of each of the `units` train `t` has as it leaves call `i`: the train they came in on, or
        `t` itself for one that was on it before (every one, where it calls or passes: not `starts`)."""
        if not units:
            return [] if starts else [self.arriving(t, i, day, sep, passing=True)]
        found: List[Tuple[Inward, str, int]] = []        # (the inward, its train's key, the move it came in on)
        for dg, k in units:
            here = dg.moves[k].origin == t.calls[i].loc and i in (0, (_span(t, dg.moves[k]) or (0, 0))[0])
            if not here or k and dg.moves[k - 1].key == t.key:
                at = k - 1 if here else k
                found.append((self.portion_of(self.arriving(t, i, day, sep, passing=not starts), dg, at), t.key, at))
            elif k == 0:
                found.append((Inward(frm="Berth"), "", -1))
            else:
                found.append((self.came_on(dg, k - 1, day), dg.moves[k - 1].key, k - 1))
        if starts:
            for n, (one, key, at) in enumerate(found):
                if at >= 0 and at < units[n][1]:
                    group = {dg.key for (dg, _k), (_o, other, _a) in zip(units, found) if other == key}
                    found[n] = (replace(one, fp=self.portion(units[n][0], at, group, day)), key, at)
        return [one for one, _key, _at in found]

    def arriving(self, t, i: int, day: int, sep: str, later: int = 0, passing: bool = False) -> "Inward":
        """Train `t` as the inward working at its call `i`: from its own start. `later`: seconds its unit's diagram has
        counted on past midnight. `passing`: the train goes on, and where no earlier CWN gives its route its
        reversals show it (for one that ends or starts afresh they were wrong more often than right). TRENT gives
        '+1' to the time in, never to the time from."""
        o, c = t.calls[0], t.calls[i]
        behind = tuple(x.loc for x in t.calls[:i + 1])
        via = self.learned.from_via.get(behind)
        if via is None and passing:
            via = " ".join(f"(via {self.code(x.loc)})" for j, x in enumerate(t.calls[1:i], 1)
                           if self.reverses(t, j, day))
        arr = c.arr if c.arr is not None else c.dep
        dep, name = o.dep % 86400 if o.dep is not None else None, self.name(o.loc)
        return Inward(t.id, hm(dep, "+" if is_empty_class(t.id) else "."), name + (f" {via}" if via else ""),
                      hm(arr + later if arr is not None else None, sep), origin=name, start=name)

    def came_on(self, dg, k: int, day: int) -> "Inward":
        """The train a unit's move `k` came in on, as an inward working."""
        mv = dg.moves[k]
        sep = "+" if is_empty_class(mv.train) else "."
        t = self.xml.trains.get(mv.key) or self.version(mv.train, day)
        span = _span(t, mv) if t is not None else None
        if t is None or span is None:
            return Inward(mv.train, hm(mv.dep % 86400, sep), self.name(mv.origin), hm(mv.arr, sep))
        arr = t.calls[span[1]].arr
        return self.portion_of(self.arriving(t, span[1], day, sep, mv.arr - int(arr) if arr is not None else 0), dg, k)

    def portion_of(self, inward: "Inward", dg, k: int) -> "Inward":
        """`inward` with where the unit's own portion of that train (its move `k`) started: the train's own start for a
        unit that only joined it on the way, with no working brought into it."""
        start = _comes_from(dg, k)
        return replace(inward, start=self.name(start)) if start else inward

    def portion(self, dg, k: int, group: Set[str], day: int) -> str:
        """FP, MP or RP: which portion of the train of its move `k` a unit was in, when only `group` of that train's
        units go on together."""
        mv = dg.moves[k]
        inbound = coupling.together(mv.coupled, day, dg.key, mv.train, self.ranges, self.dates[day])
        if len(inbound) < 2 or group >= set(inbound) or not group & set(inbound):
            return ""
        return "FP" if inbound[0] in group else "RP" if inbound[-1] in group else "MP"

    # -- units berthing --
    def berths(self, dgs: list, day: int) -> Content:
        """The berth rows of the units whose diagrams end here on one train, front first."""
        order = dgs[0].moves[-1].coupled
        dgs = sorted(dgs, key=lambda d: order.index(d.key) if d.key in order else len(order))
        last = dgs[0].moves[-1]
        t = self.version(last.train, day)
        plat = ""
        if t is not None:
            ends = [c for c in t.calls if c.loc == last.dest]
            plat = ends[-1].plat if ends else ""
        group = {d.key for d in dgs}
        came_in = [self.came_on(d, len(d.moves) - 1, day) for d in dgs]
        came_in = [replace(one, fp=self.portion(d, len(d.moves) - 1, group, day)) for one, d in zip(came_in, dgs)]
        units = tuple(Unit(d.fleet, diag_number(d.key), dest=self.next_working(d, day, False) if n else "", **own)
                      for n, (d, own) in enumerate(zip(dgs, _further(came_in))))
        return Content(id="", loc="S", time="", plat=plat or "", dest=self.next_working(dgs[0], day), units=units,
                       lines=_required([(d, len(d.moves)) for d in dgs], last.dest, True), berth=True,
                       dep=came_in[0].dep, frm=came_in[0].whence(), fp=came_in[0].fp, inwards=came_in[0].inwards,
                       in_id=came_in[0].in_id)

    def next_working(self, dg, day: int, first: bool = True) -> str:
        """'Berth BI150 05.10ThO (2)': the diagram the unit works next, when, and its position on the road where it
        leaves coupled, as Attune's note has them ((F), (M), (R)); 'Berth' with none (nothing on a
        further unit's row, not `first`). TRENT counts from the front, so
        the rear unit's number is how many leave together: those berthed here with a note for the same departure."""
        nxt = self.next_note(dg, day)
        if nxt is None:
            return "Berth" if first else ""
        diagram, hour, sep, minute, day_code = nxt.group(1, 2, 3, 4, 5)
        text = f"Berth {diagram} {hour}{'.' if sep == ':' else sep}{minute}{day_code}"
        middle = 0
        if nxt.group(6) in ("M", "R"):
            for other in self.ending[day].get(dg.moves[-1].dest, ()):
                note = self.next_note(other, day)
                middle += note is not None and note.group(6) == "M" and note.group(2, 4, 5) == nxt.group(2, 4, 5)
        place = {"F": "1", "M": "2" if middle == 1 else "", "R": str(middle + 2)}.get(nxt.group(6) or "", "")
        return f"{text} ({place})" if place else text

    def next_note(self, dg, day: int) -> Optional[re.Match]:
        # one note per day code ('HE321 06.45MSX', 'HE321 05.45SO'): the one for this day, as the berthing chart
        # reads them (18 Dec 2026: the first was always used, so a Monday berth showed Saturday's working)
        from rstools.berthing.stays import WEEK, next_note
        own, _nday = next_note(dg.notes, day, WEEK)
        nxt = _NEXT.match(own.string) if own is not None else None
        return nxt or next((m for m in (_NEXT.match(n) for n in dg.notes) if m), None)


@dataclass(frozen=True)
class Inward:
    """A unit's inward working as FROM and the columns beside it show it."""
    in_id: str = ""
    dep: str = ""
    frm: str = ""               # its start, with the route it came by
    inwards: str = ""
    fp: str = ""
    origin: str = ""            # its start's name alone, and where the unit's own portion of it started
    start: str = ""

    def whence(self) -> str:
        """FROM: the train's start, and the portion's own after it where that is another place."""
        return f"{self.frm} [{self.start}]" if self.start != self.origin else self.frm


def _further(came_in: Sequence[Inward]) -> List[Dict[str, str]]:
    """What each unit's own row says of its inward working: nothing for the first (the main row has it) or for one
    that came as the unit above did, its portion's start alone where only that differs, else all of it."""
    out: List[Dict[str, str]] = [{}]
    for above, one in itertools.pairwise(came_in):
        if (one.in_id, one.dep, one.inwards) != (above.in_id, above.dep, above.inwards):
            out.append(dict(dep=one.dep, frm=one.whence(), fp=one.fp, inwards=one.inwards, in_id=one.in_id))
        else:
            out.append(dict(frm=f"[{one.start}]") if one.start != above.start else {})
    return out


def _goes_through(dg, k: int) -> bool:
    """Whether the unit's working goes on from its move `k` - 1 into its move `k` with the train divided or joined, not
    ended: the same train, or a stop Attune marks as joining or leaving a through train."""
    return dg.moves[k - 1].key == dg.moves[k].key or any(n == k and THROUGH & set(ids) for n, _loc, ids in dg.stops)


def _goes_to(dg, k: int) -> str:
    """Where the portion the unit is in on its move `k` ends (Attune may give one train in several moves)."""
    while k + 1 < len(dg.moves) and _goes_through(dg, k + 1):
        k += 1
    return dg.moves[k].dest


def _comes_from(dg, k: int) -> str:
    """Where the portion the unit is in on its move `k` started, when another train brought it into that one; ''
    otherwise."""
    key = dg.moves[k].key
    while k and _goes_through(dg, k):
        k -= 1
    return dg.moves[k].origin if dg.moves[k].key != key else ""


def _required(at: Sequence[Tuple], loc: str, berth: bool) -> Tuple[str, ...]:
    """The lines for what the units do at `loc` before their move there (`at`: [(diagram, that move)]), each once: the
    notes typed on a diagram there, then its activities. `berth`: attaching and detaching too."""
    out: Dict[str, None] = {}
    for dg, k in at:
        for n, where, text in dg.texts:
            if n == k and where == loc and not _NEXT.match(text) and text.casefold() != "stabld":
                out[text.upper()] = None
        acts = {a for n, where, ids in dg.stops if n == k and where == loc for a in ids}
        for a in REQUIRED:
            if a in acts and (berth or a not in AT_DEPOTS):
                out[f"{a} REQUIRED"] = None
    return tuple(out)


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
        for place, dgs in plan.ending[day].items():
            end = where.get(place)
            if end is None:
                continue
            trains: Dict[Tuple, list] = defaultdict(list)      # the units that come in together
            for dg in dgs:
                last = dg.moves[-1]
                trains[(last.train, last.key, last.arr)].append(dg)
            for (headcode, _key, _arr), together in trains.items():
                found[end][("B", headcode)].setdefault(plan.berths(together, day), set()).add(day)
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
        if n == 0:
            dest = f"{c.dest} [{u.ends}]" if u.ends and u.ends != c.dest else c.dest
            out.append([c.id, block.code(base), c.time, c.plat, dest, fleet, u.am, u.pm, diag, c.dep, c.frm,
                        c.fp, c.inwards, c.in_id, c.loc])
        else:                    # (a portion's end once, not again under the row that gives it)
            dest = u.dest or (f"[{u.ends}]" if u.ends and u.ends != us[n - 1].ends else "")
            out.append(["", "", "", "", dest, fleet, u.am, u.pm, diag, u.dep, u.frm, u.fp, u.inwards, u.in_id, c.loc])
    for line in c.lines:
        out.append(["", "", "", "", line, "", "", "", "", "", "", "", "", "", c.loc])
    return out


def has_inward(c: Content) -> bool:
    """Whether the row's units come in on a train (TRENT prints such a row bold), not off a berth."""
    return bool(c.in_id)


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
    from rstools.xlrows import rows_for
    from rstools.xlsave import Looks, save_written, text_cell
    wb = Workbook(write_only=True)
    looks = Looks()
    head = Font(name=FONT, size=12, bold=True)
    fonts = {"plain": Font(name=FONT, size=12), "bold": head,
             "through": Font(name=FONT, size=12, bold=True, italic=True)}
    band = PatternFill("solid", fgColor="FF" + BAND)
    hair = Border(bottom=Side(style="hair"))
    left, right, centre = Alignment(horizontal="left"), Alignment(horizontal="right"), Alignment(horizontal="center")
    front = {"big": (Font(name=FONT, size=42, bold=True), centre), "small": (Font(name=FONT, size=10), None)}

    ws = wb.create_sheet("Cover")
    ws.column_dimensions["A"].width = 110
    fit(ws)                                  # (before the first row: a write-only sheet writes its set-up then)
    rows = rows_for(ws, looks)
    for line, look in cover_rows(tabs, cover):
        if not look:
            rows.row([text_cell(ws, v) for v in line])
            continue
        font, alignment = front[look]            # (no format on an empty cell: Excel counts each one)
        rows.row([(v, font, None, alignment, None, "") if v or look == "big" else None for v in line])
    rows.done()
    for title, tab in titled(tabs):
        ws = wb.create_sheet(title)
        for n, w in enumerate(WIDTHS, 1):
            ws.column_dimensions[chr(64 + n)].width = w
        ws.freeze_panes = "A3"
        fit(ws)
        ws.print_title_rows = "1:2"
        rows = rows_for(ws, looks)
        rows.row([(tab.title, head, None, None, None, "")])
        rows.row([(h, head, None, left, None, "") if h else None for h in HEAD])
        for values, look, shaded in tab_rows(tab, base):
            font, fill = fonts[look], band if shaded else None
            rows.row([(v or None, font, hair, right if col == 6 else left, fill, "")
                      for col, v in enumerate(values, 1)])
        rows.done()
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
    `learn_from` an earlier CWN for TRENT's names, tabs, route lines, AM column and diagram letters. Returns
    {'path', 'summary', 'warnings'}."""
    from rstools.berthing.xmlread import BerthingError, read_xml
    from rstools.fsutil import atomic_new_path, output_folder, save_output, unique_stem
    from rstools.naming import output_stem

    from . import amletters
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
    learned, earlier = Learned(), None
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
        earlier = amletters.read(model, learn_from)
        del wb, model, titles                    # (not held while the new one is written)
        log(f"Learned {plural(len(learned.names), 'place name')} and {plural(len(learned.tabs), 'tab')}")
    progress(0.3, "Working out the trains...")
    tabs = build(xml, acts, learned, monday, BASES[days], crs)
    tabs = [t for t in tabs if t.blocks]
    if not tabs:
        where = " at the earlier CWN's locations" if learned.tabs else ""
        raise BuildError(f"The Attune XML has no {days} trains{where} in the week of {monday:%d/%m/%Y}, so no CWN was "
                         "made.")
    copied = ""
    if earlier is not None and earlier.days & BASES[days]:
        counts = amletters.fill(tabs, earlier)
        copied = " " + counts.words()
        for note in counts.notes():
            log(f"Note: {note}")
    elif earlier is not None:
        warnings.append(f"The earlier CWN is not for {days} days, so the AM column and the letters after diagram "
                        "numbers are left out.")
    folder = output_folder(out_dir)
    stem = output_stem(name) or default_stem(xml_path, days)
    out = os.path.join(folder, unique_stem(folder, stem, (".xlsx",)) + ".xlsx")
    first, last = span_of(xml.start, xml.end, BASES[days])
    plan_name = os.path.splitext(os.path.basename(xml_path))[0]
    cover = [operator or "", "Carriage Working Notice", title or f"{days} {plan_name}",
             f"{first:%d/%m/%y} To {last:%d/%m/%y}", f"Made from the Attune XML{' and VPT' if vpt_path else ''}, "
             f"week of {monday:%d/%m/%Y}"]
    del xml, acts, learned                       # (their memory is wanted for the workbook)
    progress(0.8, "Saving...")
    def save() -> None:
        with atomic_new_path(out) as tmp:      # never over a file that appeared meanwhile, never half-written
            write(tabs, BASES[days], cover, tmp)
    save_output(save, out, BuildError)
    log(f"Saved: {out}")
    progress(1.0, "Done")
    rows = sum(len(t.blocks) for t in tabs)
    return {"path": out, "warnings": warnings,
            "summary": f"{plural(len(tabs), 'tab')} and {plural(rows, 'train row')} made from the XML.{copied}"}

