"""Relief points worked out from crew prints: every place a crew joins or leaves a train it works, and the print's
place names linked to the XML's TIPLOCs by headcode and time (a new timetable's prints exist only once its work is
done, so the latest prints are linked to the new XML)."""
from __future__ import annotations

import datetime
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from typing import Dict, Iterable, List, Optional, Sequence, Set, Tuple

from .prints import Step, Version

NOT_WORKED = ("PASS", "TAXI")       # travelling as a passenger or by taxi: no train worked
# the activity codes that prepare a train, by what they start with (the compendiums' definitions: partial prep, prepare
# from berth, prepare circuits, full preparation, Hornsey preparation, third party prep, mobilise). UP is a train
# prepared by another driver, and IMM, BRTS and DISP put one away
PREP_CODES = ("PP", "PB", "PC", "PU", "HP", "FMOB", "MOB")


@dataclass
class ReliefPoint:
    place: str                      # as the prints write it ('Lham', 'Vic (C)')
    joins: int = 0                  # times a crew takes a train over here
    leaves: int = 0                 # times a crew hands a train over here
    depots: Set[str] = field(default_factory=set)
    tiploc: str = ""                # linked through the XML ('' when the prints' times found none)


def _worked(step: Step) -> bool:
    """Whether a line is of a train the crew works. One whose departure is in brackets is not: the crew prepares or
    couples it for whoever takes it out."""
    return bool(step.train) and step.act not in NOT_WORKED and not (step.dep is not None and step.dep.info)


def relief_points(versions: Iterable[Version]) -> List[ReliefPoint]:
    """Each place where a crew joins a train it works (its line departs on a train the line above was not on) or
    leaves one (its line arrives off a train the next line is not on), busiest first."""
    points: Dict[str, ReliefPoint] = {}

    def at(place: str, depot: str) -> ReliefPoint:
        p = points.setdefault(place, ReliefPoint(place))
        p.depots.add(depot)
        return p
    for v in versions:
        on: Optional[Step] = None                   # the train being worked, by its line
        for s in v.steps:
            if on is not None and s.arr is not None and s.train != on.train and s.place:
                at(s.place, v.depot).leaves += 1
                on = None
            if s.dep is not None and _worked(s) and s.place and (on is None or on.train != s.train):
                at(s.place, v.depot).joins += 1
                on = s
            elif not _worked(s) and s.dep is not None and not (s.dep.info and on is not None and on.train == s.train):
                on = None
    return sorted(points.values(), key=lambda p: (-(p.joins + p.leaves), p.place))


@dataclass
class Linked:
    tiploc: str
    votes: int                      # the print's train times that found this TIPLOC
    tried: int                      # the print's train times at this place


def train_times(v: Version) -> Iterable[Tuple[str, str, int]]:
    """A version's (place, headcode, seconds into the day) for each train time: a line's departure is its own
    train's, its arrival the train it came on (the line above's: a print gives a line the train that leaves it)."""
    came = ""
    for s in v.steps:
        if s.arr is not None and (s.train if s.dep is None and s.train else came) and s.place:
            yield s.place, (s.train if s.dep is None and s.train else came), s.arr.secs % 86400
        if s.dep is not None and s.train and s.place:
            yield s.place, s.train, s.dep.secs % 86400
        if s.train:
            came = s.train


def link_places(versions: Iterable[Version], calls: Dict[Tuple[str, int], Set[str]]) -> Dict[str, Linked]:
    """Each print place name's TIPLOC: the one most of its train times find in `calls` ((headcode, seconds into
    the day) -> TIPLOCs where that train calls then, from xml_calls)."""
    votes: Dict[str, Counter] = defaultdict(Counter)
    tried: Counter = Counter()
    for v in versions:
        for place, train, secs in train_times(v):
            tried[place] += 1
            for tiploc in calls.get((train, secs), ()):
                votes[place][tiploc] += 1
    out = {}
    for place, n in tried.items():
        if votes[place]:
            tiploc, got = votes[place].most_common(1)[0]
            out[place] = Linked(tiploc, got, n)
    return out


def found_share(versions: Sequence[Version], calls: Dict[Tuple[str, int], Set[str]]) -> Tuple[int, int]:
    """(train times found in the XML, train times in the prints): how well the prints fit the XML's timetable."""
    times = [(train, secs) for v in versions for _p, train, secs in train_times(v)]
    return sum(1 for k in times if k in calls), len(times)


def xml_calls(paths: Sequence[str]) -> Dict[Tuple[str, int], Set[str]]:
    """(headcode, seconds into the day) -> the TIPLOCs where a train with that headcode arrives or departs then."""
    from rstools import attune_xml, clock
    out: Dict[Tuple[str, int], Set[str]] = defaultdict(set)
    for path in paths:
        for kind, rec in attune_xml.records(path):
            if kind != "train":
                continue
            head = str(rec.attrib.get("id", ""))[:4]                  # type: ignore[attr-defined]
            for leg in rec.legs:                                       # type: ignore[attr-defined]
                for tiploc, when in ((leg.get("origin", ""), leg.get("dep")), (leg.get("dest", ""), leg.get("arr"))):
                    secs = clock.xml_secs(when)
                    if tiploc and secs is not None:
                        out[(head, secs % 86400)].add(tiploc)
    return out


MADE = "Crew prints"        # the Source of a row worked out from the prints: 'Crew prints (SNGX DVR): file names'
                            # (any other row is the planner's own)


def list_date(d: Optional[datetime.date]) -> str:
    """A date as the crew lists write it, 'dd/mm/yy' ('' when not given)."""
    return f"{d:%d/%m/%y}" if d else ""


def date_of(text) -> Optional[datetime.date]:
    """A date in the crew lists, 'dd/mm/yy' (list_date's), as a date; None when not given or not a date."""
    try:
        return datetime.datetime.strptime(str(text or "").strip(), "%d/%m/%y").date()
    except ValueError:
        return None


def _hhmm(secs: Optional[int]) -> str:
    """'05:12', or '25:10' past midnight (a turn's times continue past 24:00)."""
    from rstools.clock import work_text
    return work_text(secs)


def _break_between(v: Version, after: Optional[int], until: int) -> str:
    """The version's break (PNB, TEB...) that lies between two trains worked, with its minutes ('PNB 30'); ''."""
    if after is None:
        return ""
    for b in v.breaks:
        if b.start is not None and b.end is not None and after <= b.start and b.end <= until:
            return f"{b.kind} {(b.end - b.start) // 60}"
    return ""


Worked = Tuple[str, str, int, str, Optional[int]]


def stretches(v: Version) -> List[Tuple[int, Optional[int]]]:
    """A version's trains worked, in order, as the positions in its steps of the line each is joined on and the line
    it is left on (None when the print does not say), as relief_points reads joins and leaves."""
    out: List[Tuple[int, Optional[int]]] = []
    on: Optional[int] = None
    train = ""
    for i, s in enumerate(v.steps):
        if on is not None and s.arr is not None and s.train != train and s.place:
            out.append((on, i))
            on = None
        if s.dep is not None and _worked(s) and s.place and (on is None or train != s.train):
            if on is not None:
                out.append((on, None))
            on, train = i, s.train
        elif not _worked(s) and s.dep is not None and on is not None and not (s.dep.info and train == s.train):
            out.append((on, None))
            on = None
    if on is not None:
        out.append((on, None))
    return out


def worked(v: Version) -> List[Worked]:
    """A version's trains worked, in order: (headcode, where it is joined, when, where it is left, when; '' and
    None when the print does not say)."""
    out: List[Worked] = []
    for i, j in stretches(v):
        joined, left = v.steps[i], v.steps[j] if j is not None else None
        out.append((joined.train, joined.place, joined.dep.secs if joined.dep else 0,
                    left.place if left else "", left.arr.secs if left and left.arr else None))
    return out


def prepared(v: Version) -> List[Tuple[int, Step]]:
    """The trains a version only prepares, in order, each as its position in the steps and its line: a prep
    activity whose departure is in brackets (when someone else takes the train out), of a train the turn does not
    work as well. Listed with the turns a changed train touches, marked as prep (the owner, 23 Dec 2026)."""
    mine = {train for train, *_r in worked(v)}
    out: Dict[str, Tuple[int, Step]] = {}
    for i, s in enumerate(v.steps):
        if s.train and s.train not in mine and s.dep is not None and s.dep.info and s.act.startswith(PREP_CODES):
            out.setdefault(s.train, (i, s))
    return list(out.values())


def is_prep(row: dict) -> bool:
    """Whether a crew work row is of a train the turn only prepares (its Prep column has the activity)."""
    return bool(str(row.get("Prep") or "").strip())


def only_worked(rows: Iterable[dict]) -> List[dict]:
    """The crew work rows of trains the turns work: those they only prepare are no part of their connections, walks
    or route knowledge."""
    return [r for r in rows if not is_prep(r)]


def turn_print(v: Version) -> str:
    """A short fingerprint of everything in a turn version but its days and dates (the merge check compares
    versions by it): its work, breaks, reliefs, routes, notes and times. A line's own day code is left out where
    it covers the whole version (TRENT marks the lines of an FO version FO)."""
    import dataclasses
    import hashlib

    from rstools.days import days_of_code

    def own(code: str) -> Set[int]:
        try:
            return set(days_of_code(code)) if code else set()
        except (ValueError, KeyError):
            return set()
    mine = own(v.days)
    steps = [dataclasses.replace(s, days="") if s.days and mine and mine <= own(s.days) else s for s in v.steps]
    text = repr((v.plan, v.grade, v.link, v.on, v.off, v.hours, v.miles, steps, v.breaks, v.reliefs, v.routes,
                 v.notes))
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def read_prints(prints: Sequence[str], xmls: Sequence[str] = (), log=lambda m: None
                ) -> Tuple[List[dict], List[dict], List[dict], str]:
    """The relief points list's rows, the crew work list's rows (each version's trains worked, and those it only
    prepares, with their activity under Prep: crew_work) and the
    crew turns list's rows (each turn version with its fingerprint, turn_print: crew_turns) worked out from crew
    prints (Word), each place linked to its TIPLOC through the XMLs given, and a line saying what was read."""
    import os

    from .prints import read_print
    from .turnsplits import work_of
    versions: List[Version] = []
    kind_of: Dict[int, str] = {}
    turns = 0
    kinds = set()
    of_print: Dict[str, List[Version]] = {}         # each print's versions ('SNGX DVR': the layout and the grade)
    files: Dict[str, List[str]] = {}                # and the files they came from
    for p in prints:
        log(f"Reading {os.path.basename(p)}")
        got = read_print(p)
        for v in got.versions:
            kind_of[id(v)] = got.kind
            name = f"{got.kind} {v.grade}".strip()
            of_print.setdefault(name, []).append(v)
            if os.path.basename(p) not in files.setdefault(name, []):
                files[name].append(os.path.basename(p))
        versions += got.versions
        turns += len(got.turns())
        kinds.add(got.kind)
    calls = xml_calls(list(xmls)) if xmls else {}
    linked = link_places(versions, calls) if calls else {}
    src = f"{MADE} ({' and '.join(sorted(kinds))}): " + ", ".join(os.path.basename(p) for p in prints)
    # CRW-4: a row for each print a place is in (drivers' and on-board staff's are prints of one layout), so that
    # keep() can replace one print's rows and leave the other's
    rows = [{"Place": r.place, "TIPLOC": linked[r.place].tiploc if r.place in linked else "", "Joins": str(r.joins),
             "Leaves": str(r.leaves), "Depots": " ".join(sorted(r.depots)),
             "Source": f"{MADE} ({name}): " + ", ".join(files[name])}
            for name, its in of_print.items() for r in relief_points(its)]

    def tip(place: str) -> str:
        return linked[place].tiploc if place in linked else ""
    work = []
    for v in versions:
        before: Optional[int] = None                # when the train before was left
        turn = {"Print": f"{kind_of[id(v)]} {v.grade}".strip(), "Depot": v.depot, "Turn": v.turn, "Days": v.days,
                "From": list_date(v.start), "To": list_date(v.end), "Signs on": _hhmm(v.on),
                "Signs off": _hhmm(v.off), "Source": src}
        its = []
        for (i, _j), (train, joins, at, leaves, off) in zip(stretches(v), worked(v)):
            its.append((i, {**turn, "Break before": _break_between(v, before, at), "Train": train, "Prep": "",
                            "Joins": joins, "Joins at": _hhmm(at), "Joins TIPLOC": tip(joins), "Leaves": leaves,
                            "Leaves at": _hhmm(off), "Leaves TIPLOC": tip(leaves)}))
            before = off
        for i, s in prepared(v):                    # (Joins at: when the train leaves, by which it is matched)
            its.append((i, {**turn, "Break before": "", "Train": s.train, "Prep": s.act, "Joins": s.place,
                            "Joins at": _hhmm(s.dep.secs if s.dep else None), "Joins TIPLOC": tip(s.place),
                            "Leaves": "", "Leaves at": "", "Leaves TIPLOC": ""}))
        work += [r for _i, r in sorted(its, key=lambda x: x[0])]
    turn_rows = [{"Print": f"{kind_of[id(v)]} {v.grade}".strip(), "Depot": v.depot, "Turn": v.turn, "Plan": v.plan,
                  "Days": v.days, "From": list_date(v.start),
                  "To": list_date(v.end), "Signs on": _hhmm(v.on), "Signs off": _hhmm(v.off),
                  "Trains": " ".join(t for t, *_r in worked(v)),
                  "Prepares": " ".join(s.train for _i, s in prepared(v)), "Fingerprint": turn_print(v),
                  "Routes": " ".join(dict.fromkeys(v.routes)), "Work": work_of(v), "Source": src}
                 for v in versions]
    from rstools.naming import plural
    said = f"{plural(len({r['Place'] for r in rows}), 'relief point')} from {plural(turns, 'turn')}"
    if calls:
        found, total = found_share(versions, calls)
        places = len({r["Place"] for r in rows if r["TIPLOC"]})
        said += (f"; {places} linked to the XML's places, which has {found} of the "
                 f"prints' {plural(total, 'train time')}".replace(f"has {found} ", f"has {found:,} "))
    return rows, work, turn_rows, said


def _prints(row: dict) -> Set[str]:
    """The prints a row was worked out from: its Print column ('SNGX DVR': the layout and the grade), else those
    its Source names ('Crew prints (SNGX DVR): ...'; 'Crew prints (SNGX and TLGN): ...' before 5.0.30, which gave
    the layouts only). None for a planner's own row."""
    import re
    m = re.match(re.escape(MADE) + r" \(([^)]*)\)", str(row.get("Source", "")))
    if not m:
        return set()
    own = str(row.get("Print") or "").strip()
    return {own} if own else {x.strip() for x in m.group(1).split(" and ") if x.strip()}


def keep(name: str, rows: List[dict], where=None) -> List[dict]:
    """Save a list worked out from the prints (relief_points, crew_work or crew_turns), replacing the rows worked
    out before from the same print (its layout and grade: SNGX DVR, SNGX OBS, TLGN DVR) and keeping the rest: the
    other prints', and the rows the planner added (the whole list returned). CRW-4: rows were replaced by layout
    alone, so reading the on-board staff's print took the drivers' rows away. A row that names no grade (read
    before 5.0.30, or from a turn with no grade line) goes when any print of its layout is read again, and a read
    that gives no grade at all for a layout replaces every row of that layout, as nothing tells them apart."""
    from . import compendium
    now: Set[str] = set().union(*(_prints(r) for r in rows)) if rows else set()
    layouts = {p.split(" ")[0] for p in now}
    bare = {k for k in layouts if not any(p.startswith(k + " ") for p in now)}

    def read_again(p: str) -> bool:
        return p in now or (" " not in p and p in layouts) or p.split(" ")[0] in bare
    own = [r for r in compendium.load(where)[name] if not any(read_again(p) for p in _prints(r))]
    out = rows + own                # (a place two prints use has a row for each)
    compendium.save({name: out}, where)
    return out
