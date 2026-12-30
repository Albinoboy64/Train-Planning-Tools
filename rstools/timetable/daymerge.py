"""How day versions of trains and unit diagrams in an Attune plan compare, for the merge check
(rstools.statspack.merges; Timing Tools' own day merge task, which used it first, was retired in stage 1 of the
plan to 5.0).

A train's versions are the same when they share their TID and plan type, cover the same weeks and have no difference
in anything that matters: times, platforms, stops, lines, allowances, timing load and the rest of the train's details
(from the VPT, when one is read; the XML alone gives times, platforms and stops), and the same formation (the units
of the XML's diagrams working it). A unit diagram's versions are the same when they share their name, fleet and plan
type and work the same trains at the same times with the same units coupled, the same activities and the same notes
(a note that differs only in a day code, BI20 04+29TO and BI20 04+29WO, reads the same). Versions on separate days
that differ in one thing only are nearly the same. Edit stamps, Attune's own keys and the bid status are not
compared."""
from __future__ import annotations

import os
import re
from collections import defaultdict
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Dict, FrozenSet, List, Optional, Sequence, Set, Tuple

from rstools import days as daycodes

from .engine import TimetableRunError


NEAR_MOST = 1                  # a pair differing in up to this many things is 'nearly the same'


class DayMergeError(TimetableRunError):
    pass


@dataclass
class Version:
    """One day version of a train or diagram: what is compared (part -> value) and what the sheet shows."""
    name: str
    plan: str
    days: FrozenSet[int]
    parts: Dict[str, object]
    keys: Tuple[str, ...] = ()              # Attune's train keys (a train: its own; a diagram: those it works)
    origin: str = ""
    dest: str = ""
    time: Optional[int] = None
    fleet: str = ""
    notes: Tuple[str, ...] = ()
    moves: int = 0
    trains: Tuple[str, ...] = ()            # a diagram's trains, in order
    start: str = ""                         # the dates it runs between, 'yyyy-mm-dd' ('' when not given)
    end: str = ""


@dataclass
class Group:
    kind: str                               # 'Train' or 'Diagram'
    versions: List[Version]

    @property
    def days(self) -> FrozenSet[int]:
        return frozenset().union(*(v.days for v in self.versions))


@dataclass
class Near:
    kind: str
    a: Version
    b: Version
    differs: List[str]


# ---------------------------------------------------------------------------------------------------- day codes
_CODE = re.compile(r"(?<![A-Za-z])((?:Su|Sa|Th|M|T|W|F|S)+)([OX])(?![A-Za-z])")


def code_free(note: str) -> Tuple[str, Tuple[str, ...]]:
    """A note with its day codes taken out (so 'BI20 04+29TO' and 'BI20 04+29WO' read the same), and the codes."""
    codes: List[str] = []

    def take(m: "re.Match[str]") -> str:
        if not daycodes.days_of_code(m.group(0)):
            return m.group(0)
        codes.append(m.group(0))
        return "\x00"
    return _CODE.sub(take, note), tuple(codes)


def _week(iso: str) -> str:
    try:
        d = date.fromisoformat(iso)
    except ValueError:
        return iso
    return (d - timedelta(days=d.weekday())).isoformat()


# ---------------------------------------------------------------------------------------------------- reading
def read_xml(path: str):
    """(trains: [Version], diagrams: [Version], formation: {train key: ((origin, dest, fleet), ...)}, keys:
    {(TID, days): train key}, names: {TIPLOC: name}) from an Attune XML."""
    from rstools import attune_xml as ax
    from rstools.days import days_of_mask
    raw_trains: List[ax.RawTrain] = []
    diagrams: List[Version] = []
    names: Dict[str, str] = {}
    form: Dict[str, List[Tuple[str, str, str]]] = defaultdict(list)
    for kind, rec in ax.records(path):
        if kind == "train" and isinstance(rec, ax.RawTrain):
            raw_trains.append(rec)
        elif kind == "location" and isinstance(rec, tuple):
            names.setdefault(str(rec[0]), str(rec[1]))
        elif kind == "diagram" and isinstance(rec, ax.RawDiagram):
            for m in rec.moves:
                form[m.key].append((m.origin, m.dest, rec.fleet))
            stops = sorted(((loc, t or 0, tuple(sorted(acts))) for loc, t, acts in rec.stops), key=lambda s: s[:2])
            notes = tuple(rec.notes)
            parts: Dict[str, object] = {
                     "trains worked": tuple((m.train, m.origin, m.dest, m.dep, m.arr) for m in rec.moves),
                     "units coupled": tuple(tuple(m.coupled) for m in rec.moves),
                     "activities": (tuple(sorted(rec.activities.items())), tuple(sorted(stops))),
                     "notes": tuple(code_free(n)[0] for n in notes)}
            first = rec.moves[0] if rec.moves else None
            diagrams.append(Version(rec.key, (rec.type or "L").strip().upper()[:1],
                                    frozenset(days_of_mask(rec.days_mask)), parts,
                                    tuple(m.key for m in rec.moves), first.origin if first else "",
                                    rec.moves[-1].dest if first else "", first.dep if first else None, rec.fleet,
                                    notes, len(rec.moves), tuple(m.train for m in rec.moves), rec.start, rec.end))
    formation = {k: tuple(sorted(v)) for k, v in form.items()}
    trains: List[Version] = []
    keys: Dict[Tuple[str, FrozenSet[int]], str] = {}
    for rec in raw_trains:
        a = rec.attrib
        tid, key = a.get("id", "").strip(), a.get("trainKey", "").strip()
        days = frozenset(days_of_mask(a.get("daysRun", "")))
        keys[(tid, days)] = key
        legs = rec.legs
        tparts: Dict[str, object] = {
                 "times": tuple((leg.get("origin"), leg.get("dest"), leg.get("dep"), leg.get("arr"), leg.get("depPub"),
                                 leg.get("arrPub")) for leg in legs),
                 "platforms": tuple((leg.get("depPlat"), leg.get("arrPlat")) for leg in legs),
                 "stops": tuple((leg.get("depStopType"), leg.get("arrStopType")) for leg in legs),
                 "dates": (_week(a.get("validFrom", "")), _week(a.get("validUntil", ""))),
                 "other details": (a.get("bus"), a.get("provisional")),
                 **({"formation": formation[key]} if key in formation else {})}
        trains.append(Version(tid, ax.plan_type(a), days, tparts, (key,), legs[0].get("origin", "") if legs else "",
                              legs[-1].get("dest", "") if legs else "",
                              ax.secs(legs[0].get("dep")) if legs else None, start=a.get("validFrom", ""),
                              end=a.get("validUntil", "")))
    return trains, diagrams, formation, keys, names


# VPT columns (header 01, leg 04) left out of the comparison: the record kind, Attune's keys and version numbers, the
# UID (each version has its own; 5.0.92: with it compared, no two that had one could merge),
# the dates and days (compared by week, and they are what is merged), edit stamps and the bid status.
_HEAD_SKIP = {0, 1, 2, 6, 12, 13, 16, 48, 60, 61, 72, 73, 74, 75, 76, 77, 85}
_HEAD_NAMES = {11: "timing load", 46: "power type", 47: "limiting speed", 34: "train category", 20: "times",
               22: "times", 8: "times", 9: "times", 49: "next working", 35: "RSID", 36: "service code",
               78: "service code"}
_LEG_NAMES = {3: "times", 4: "times", 9: "times", 11: "times", 19: "platforms", 20: "activities", 21: "lines",
              22: "allowances",
              23: "allowances", 24: "allowances", 25: "allowances", 26: "stops"}
_LEG_SKIP = {0, 1, 27, 28, 29, 30, 31, 32}


def vpt_parts(head: Sequence[str], legs: Sequence[Sequence[str]]) -> Dict[str, list]:
    """What is compared of a VPT's train, from its 01 record and its path's: part -> its values."""
    parts: Dict[str, list] = defaultdict(list)
    for j, value in enumerate(head):
        if j not in _HEAD_SKIP:
            parts[_HEAD_NAMES.get(j, "other details")].append((j, value.strip()))
    for n, r in enumerate(legs):
        for j, value in enumerate(r):
            if j not in _LEG_SKIP:
                parts[_LEG_NAMES.get(j, "other details")].append((n, j, value.strip()))
    return parts


def read_vpt(path: str, formation: Dict[str, tuple], keys: Dict[Tuple[str, FrozenSet[int]], str]) -> List[Version]:
    """The trains of a VPT, each with every detail that matters, and its formation from the XML where it has it."""
    from . import vpt
    from .vpt import days_from_bits
    from .prints import PrintError
    try:
        _top, heads, legs = vpt._records(path)
    except PrintError as exc:
        raise DayMergeError(str(exc)) from None
    out = []
    for h in heads:
        tid = h[1].strip()
        try:
            days = frozenset(days_from_bits(int(h[13] or 0)))
            rows = sorted(legs.get(h[6], []), key=lambda r: int(r[2] or 0))
        except ValueError:
            raise DayMergeError(f"'{os.path.basename(path)}' has a train ({tid}) that could not be read.") from None
        parts = vpt_parts(h, rows)
        parts["dates"] = [_week(vpt._iso(h[2])), _week(vpt._iso(h[12]))]
        key = keys.get((tid, days))
        if key is not None and key in formation:            # (unknown where the XML has no diagram working it)
            parts["formation"] = list(formation[key])
        first = rows[0] if rows else None
        out.append(Version(tid, h[3].strip() or "L", days, {k: tuple(v) for k, v in parts.items()},
                           (key,) if key else (), first[3].strip() if first else "",
                           rows[-1][4].strip() if rows else "",
                           int(first[11] or 0) if first else None, start=vpt._iso(h[2]), end=vpt._iso(h[12])))
    return out


# ---------------------------------------------------------------------------------------------------- matching
UNKNOWN_OK = ("formation",)      # a part one version lacks (no diagram in the XML works it) is not a difference


def differs(a: Version, b: Version) -> List[str]:
    names = sorted(set(a.parts) | set(b.parts))
    return [n for n in names if a.parts.get(n) != b.parts.get(n)
            and not (n in UNKNOWN_OK and (n not in a.parts or n not in b.parts))]


def signature(v: Version) -> tuple:
    return tuple(sorted((k, val) for k, val in v.parts.items() if k not in UNKNOWN_OK))


def groups_of(versions: Sequence[Version], kind: str, fleet: bool = False) -> Tuple[List[Group], List[Near]]:
    """The versions that can be merged (same name and plan type, separate days, nothing different), and the pairs on
    separate days that differ in a few things."""
    by: Dict[Tuple[str, str, str], List[Version]] = defaultdict(list)
    for v in versions:
        by[(v.name, v.plan, v.fleet if fleet else "")].append(v)
    groups: List[Group] = []
    near: List[Near] = []
    for _name, vs in sorted(by.items()):
        vs = sorted(vs, key=lambda v: (min(v.days, default=9), sorted(v.days)))
        if len(vs) < 2:
            continue
        same: Dict[tuple, List[Version]] = defaultdict(list)
        for v in vs:
            same[signature(v)].append(v)
        placed: Dict[int, int] = {}
        for g in same.values():
            taken: Set[int] = set()
            pick: List[Version] = []
            for v in g:
                if v.days and not v.days & taken and not any(differs(v, p) for p in pick):
                    taken |= v.days
                    pick.append(v)
            if len(pick) > 1:
                groups.append(Group(kind, pick))
                for v in pick:
                    placed[id(v)] = len(groups)
        for i, a in enumerate(vs):
            for b in vs[i + 1:]:
                if a.days & b.days or (placed.get(id(a)) and placed.get(id(a)) == placed.get(id(b))):
                    continue
                d = differs(a, b)
                if 0 < len(d) <= NEAR_MOST:
                    near.append(Near(kind, a, b, d))
    return groups, near
