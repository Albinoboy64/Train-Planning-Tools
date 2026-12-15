"""Relief points worked out from crew prints: every place a crew joins or leaves a train it works, and the print's
place names linked to the XML's TIPLOCs by headcode and time (a new timetable's prints exist only once its work is
done, so the latest prints are linked to the new XML)."""
from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass, field
from typing import Dict, Iterable, List, Optional, Sequence, Set, Tuple

from .prints import Step, Version

NOT_WORKED = ("PASS", "TAXI")       # travelling as a passenger or by taxi: no train worked


@dataclass
class ReliefPoint:
    place: str                      # as the prints write it ('Lham', 'Vic (C)')
    joins: int = 0                  # times a crew takes a train over here
    leaves: int = 0                 # times a crew hands a train over here
    depots: Set[str] = field(default_factory=set)
    tiploc: str = ""                # linked through the XML ('' when the prints' times found none)


def _worked(step: Step) -> bool:
    return bool(step.train) and step.act not in NOT_WORKED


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
            elif not _worked(s) and s.dep is not None:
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


MADE = "Crew prints"        # the Source of a row worked out from the prints: 'Crew prints (SNGX): file names' (any
                            # other row is the planner's own)


def relief_rows(prints: Sequence[str], xmls: Sequence[str] = (), log=lambda m: None) -> Tuple[List[dict], str]:
    """The relief points list's rows worked out from crew prints (Word), each place linked to its TIPLOC through
    the XMLs given, and a line saying what was read."""
    import os

    from .prints import read_print
    versions: List[Version] = []
    turns = 0
    kinds = set()
    for p in prints:
        log(f"Reading {os.path.basename(p)}")
        got = read_print(p)
        versions += got.versions
        turns += len(got.turns())
        kinds.add(got.kind)
    calls = xml_calls(list(xmls)) if xmls else {}
    linked = link_places(versions, calls) if calls else {}
    src = f"{MADE} ({' and '.join(sorted(kinds))}): " + ", ".join(os.path.basename(p) for p in prints)
    rows = [{"Place": r.place, "TIPLOC": linked[r.place].tiploc if r.place in linked else "", "Joins": str(r.joins),
             "Leaves": str(r.leaves), "Depots": " ".join(sorted(r.depots)), "Source": src}
            for r in relief_points(versions)]
    from rstools.naming import plural
    said = f"{plural(len(rows), 'relief point')} from {plural(turns, 'turn')}"
    if calls:
        found, total = found_share(versions, calls)
        said += (f"; {sum(1 for r in rows if r['TIPLOC'])} linked to the XML's places, which has {found} of the "
                 f"prints' {plural(total, 'train time')}".replace(f"has {found} ", f"has {found:,} "))
    return rows, said


def _kinds(source: str) -> Set[str]:
    """The print kinds a row was worked out from ('Crew prints (SNGX and TLGN): ...' -> {'SNGX', 'TLGN'})."""
    import re
    m = re.match(re.escape(MADE) + r" \(([^)]*)\)", source)
    return set(m.group(1).split(" and ")) if m else set()


def keep_points(rows: List[dict], where=None) -> List[dict]:
    """Save the relief points worked out, replacing those worked out before from the same kind of print (SNGX or
    TLGN) and keeping the rest: the other kind's, and the rows the planner added (the whole list returned)."""
    from . import compendium
    now = set().union(*(_kinds(str(r.get("Source", ""))) for r in rows)) if rows else set()
    own = [r for r in compendium.load(where)["relief_points"] if not _kinds(str(r.get("Source", ""))) & now]
    out = rows + own                # (a place both kinds use has a row for each)
    compendium.save({"relief_points": out}, where)
    return out
