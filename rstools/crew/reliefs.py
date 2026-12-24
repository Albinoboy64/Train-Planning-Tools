"""Relief points worked out from crew prints: every place a crew joins or leaves a train it works, and the print's
place names linked to the XML's TIPLOCs by headcode and time (a new timetable's prints exist only once its work is
done, so the latest prints are linked to the new XML)."""
from __future__ import annotations

import datetime
import re
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from typing import Dict, Iterable, List, Optional, Sequence, Set, Tuple

from .prints import CHOICES, Step, Version

NOT_WORKED = ("PASS", "TAXI")       # travelling as a passenger or by taxi: no train worked
BY_ROAD = ("TAXI", "S/CAR")         # travelling by no train at all
# linking a print's places to an XML's by headcode and time: a print of another operator's trains matches a few by
# chance (1 train time in 100, where a print of the XML's own operator matches 68 or more), and so does a place whose
# own trains the XML does not have
LEAST_PRINT = 0.1                   # the share of a print's train times the XML must have for the print to be linked
LEAST_PLACE = 0.03                  # and of a place's (right ones go as low as 4% with another timetable's XML)
MOST_NAMED = 8                      # places not linked named in the result before 'and 3 more'
# the activity codes that prepare a train, by what they start with (the compendiums' definitions: partial prep, prepare
# from berth, prepare circuits, full preparation, Hornsey preparation, third party prep, mobilise). UP is a train
# prepared by another driver, and IMM, BRTS and DISP put one away
PREP_CODES = ("PP", "PB", "PC", "PU", "HP", "FMOB", "MOB")


# other work with a train the turn does not work (the owner, 24 Dec 2026), by its activity code (the GN/TL compendium's
# Activity Abbreviations): what the turn does, as a list of turns marks it. The second four only when asked for
HELPS = {"AP": "attaches", "ASST": "assists"}
PUTS_AWAY = {"DP": "detaches", "BRTS": "berths and secures", "DISP": "disposes", "IMM": "immobilises"}
CALLS_WITHIN = 3600                 # a train brought in at a place this long or less before it leaves is calling there
PUT_AWAY_TEXT = "Also list turns that detach, berth, dispose of or immobilise the train"
PUT_AWAY_TIP = ("Beside the turns that work, prepare, attach to or assist with a changed train, list those that do "
                "this work with it. Left out where the crew prints do not show the train is there at the time.")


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
    return bool(step.train) and step.code not in NOT_WORKED and not (step.dep is not None and step.dep.info)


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
            if s.code in CHOICES:                   # (the next line is other work, not where this train is left)
                on = None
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
    votes: int                      # the prints' different train times that found this TIPLOC
    tried: int                      # the prints' different train times at this place


def train_times(v: Version) -> Iterable[Tuple[str, str, int]]:
    """A version's (place, headcode, seconds into the day) for each train time: a line's departure is its own
    train's, its arrival the train it came on (the line above's: a print gives a line the train that leaves it)."""
    came = ""
    for s in v.steps:
        if s.arr is not None and (s.train if s.dep is None and s.train else came) and s.place:
            yield s.place, (s.train if s.dep is None and s.train else came), s.arr.secs % 86400
        if s.dep is not None and s.train and s.place:
            yield s.place, s.train, s.dep.secs % 86400
        if s.train or s.code in BY_ROAD:            # (a taxi's arrival is no train's)
            came = s.train


def link_places(versions: Iterable[Version], calls: Dict[Tuple[str, int], Set[str]]) -> Dict[str, Linked]:
    """Each print place name's TIPLOC: the one most of its train times find in `calls` ((headcode, seconds into
    the day) -> TIPLOCs where that train calls then, from xml_calls), a train time counting once however many
    turns have it; of any that tie the one most turns' times find, then the first by name (CRW-12: it differed from
    run to run)."""
    times: Dict[str, Counter] = defaultdict(Counter)
    for v in versions:
        for place, train, secs in train_times(v):
            times[place][train, secs] += 1
    out = {}
    for place, its in times.items():
        votes: Dict[str, Tuple[int, int]] = {}
        for k, turns in its.items():
            for tiploc in calls.get(k, ()):
                n, of = votes.get(tiploc, (0, 0))
                votes[tiploc] = n + 1, of + turns
        if votes:
            tiploc = min(votes, key=lambda x: (-votes[x][0], -votes[x][1], x))
            out[place] = Linked(tiploc, votes[tiploc][0], len(its))
    return out


@dataclass
class Links:
    """The prints' places linked to an XML's, and what was not linked."""
    places: Dict[str, Linked] = field(default_factory=dict)
    refused: List[Tuple[str, int, int]] = field(default_factory=list)   # prints: file, train times found, train times
    weak: List[str] = field(default_factory=list)                       # places

    def said(self) -> str:
        """What was not linked, as sentences ('' when all was; the last without its full stop, as read_prints')."""
        from rstools.naming import agree, plural
        out = [f"{name} was not linked: the XML has only {found:,} of its {total:,} train times, so choose the XML of "
               "its own trains" for name, found, total in self.refused]
        if self.weak:
            n = len(self.weak)
            names = ", ".join(self.weak[:MOST_NAMED]) + (f" and {n - MOST_NAMED} more" if n > MOST_NAMED else "")
            out.append(f"{plural(n, 'place')} {agree(n, 'was', 'were')} not linked, as the XML has hardly any of "
                       f"{agree(n, 'its', 'their')} trains: {names}")
        return ". ".join(out)


def link_prints(prints: Sequence[Tuple[str, Sequence[Version]]], calls: Dict[Tuple[str, int], Set[str]]) -> Links:
    """The places of several prints (file name, its versions) linked together (link_places), less the prints and the
    places the XML hardly has. A place two prints name takes its link from the print that fits."""
    out = Links()
    fits: List[Version] = []
    for name, versions in prints:
        found, total = found_share(versions, calls)
        if found < LEAST_PRINT * total:
            out.refused.append((name, found, total))
        else:
            fits += versions
    for place, link in sorted(link_places(fits, calls).items()):
        if link.votes < LEAST_PLACE * link.tried:
            out.weak.append(place)
        else:
            out.places[place] = link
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
        if on is not None and s.code in CHOICES:        # (the next line is other work, not where this train is left)
            out.append((on, None))
            on = None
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
    activity whose departure is in brackets (when someone else takes the train out), or with only an arrival in
    brackets (a train someone else brings in, 5.0.39), of a train the turn does not work as well. Listed with the
    turns a changed train touches, marked as prep (the owner, 23 Dec 2026)."""
    mine = {train for train, *_r in worked(v)}
    out: Dict[str, Tuple[int, Step]] = {}
    for i, s in enumerate(v.steps):
        there = s.dep or s.arr
        if s.train and s.train not in mine and there is not None and there.info and s.code.startswith(PREP_CODES):
            out.setdefault(s.train, (i, s))
    return list(out.values())


def helped(v: Version, brought: Dict[Tuple[str, str], List[Tuple[int, Set[int]]]], days: Set[int]
           ) -> List[Tuple[int, Step, int]]:
    """The trains a version does other work with (HELPS, PUTS_AWAY) and does not work, in order: each as its position
    in the steps, its line and when the train is there. A train put away usually leaves long after the crew's work,
    or is the unit's next one: such a line counts only by the train's arrival, its own or one `brought` in there by
    another turn ((headcode, place) -> when, on which days) and calling (CALLS_WITHIN)."""
    mine = {train for train, *_r in worked(v)}
    out: Dict[Tuple[str, str], Tuple[int, Step, int]] = {}
    for i, s in enumerate(v.steps):
        if not s.train or s.train in mine or s.code not in {**HELPS, **PUTS_AWAY}:
            continue
        there = s.dep if s.dep is not None and s.code in HELPS else s.arr or s.dep
        if there is None:
            continue
        if s.code in PUTS_AWAY and s.arr is None and not any(
                on & days and (there.secs - at) % 86400 <= CALLS_WITHIN for at, on in brought.get((s.train, s.place),
                                                                                                  ())):
            continue
        out.setdefault((s.train, s.code), (i, s, there.secs))
    return list(out.values())


def doing(row: dict) -> str:
    """What the turn of a crew work row does with the train if it does not work it: 'prep', 'attaches'... (its Prep
    column has the activity); '' when it works it."""
    code = str(row.get("Prep") or "").strip("*`' ").upper()
    return {**HELPS, **PUTS_AWAY}.get(code, "prep") if code else ""


def puts_away(row: dict) -> bool:
    return doing(row) in PUTS_AWAY.values()


def without_help(rows: Iterable[dict]) -> List[dict]:
    """The crew work rows of trains the turns work or prepare."""
    return [r for r in rows if doing(r) in ("", "prep")]


def only_worked(rows: Iterable[dict]) -> List[dict]:
    """The crew work rows of trains the turns work: those they only prepare, attach to... are no part of their
    connections, walks or route knowledge."""
    return [r for r in rows if not doing(r)]


def choices(v: Version) -> List[str]:
    """Which of a choice of work each line of a version is in: '1 A' for the first Either, '1 B' for its Or; '' for a
    line that is no choice."""
    from .turnsplits import lettered
    out, group, which, inside = [], 0, 0, False
    for s in v.steps:
        if s.code == CHOICES[0]:
            group, which, inside = group + 1, 0, True
        elif s.code == CHOICES[1] and inside:
            which += 1
        elif s.code in CHOICES:
            inside = False
        out.append(f"{group} {lettered(which)}" if inside else "")
    return out


def connections(rows: Sequence[dict]) -> List[Tuple[int, int]]:
    """Which of a turn version's crew work rows follow which, as positions: each the one before it, but never one of
    a choice of work (Either) and one of another (Or), as a crew works only one of them (CRW-9). Each choice's first
    train follows the last before the choice, and the first train after it follows the last of each choice. (A row
    read before 5.0.36 has no Choice.)"""
    which = [str(r.get("Choice") or "") for r in rows]
    group = [w.split(" ")[0] for w in which]
    out: List[Tuple[int, int]] = []
    for j, here in enumerate(which):
        i = j - 1
        while i >= 0 and here and group[i] == group[j] and which[i] != here:
            i -= 1
        if i < 0:
            continue
        out.append((i, j))
        if which[i] and which[i] != here:           # after a choice: the last train of each of its others too
            seen = {which[i]}
            for k in range(i - 1, -1, -1):
                if group[k] != group[i]:
                    break
                if which[k] not in seen:
                    seen.add(which[k])
                    out.append((k, j))
    return out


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
    prepares, attaches to or puts away, with their activity under Prep: crew_work) and the crew turns list's rows
    (each turn version with its fingerprint, turn_print: crew_turns) worked out from crew prints (Word), each
    place linked to its TIPLOC through the XMLs given, and a line saying what was read and what was not linked."""
    import os

    from .prints import read_print
    from .turnsplits import work_of
    versions: List[Version] = []
    by_file: List[Tuple[str, Sequence[Version]]] = []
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
        by_file.append((os.path.basename(p), got.versions))
        turns += len(got.turns())
        kinds.add(got.kind)
    calls = xml_calls(list(xmls)) if xmls else {}
    links = link_prints(by_file, calls) if calls else Links()
    linked = links.places
    for sign in odd_signs(versions):
        log(f"Note: {sign}")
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
    from rstools.berthing.splitcrew import _days
    days_of = {id(v): _days(v.days) for v in versions}
    brought: Dict[Tuple[str, str], List[Tuple[int, Set[int]]]] = defaultdict(list)
    for v in versions:
        for train, _joins, _at, leaves, off in worked(v):
            if off is not None:
                brought[train, leaves].append((off, days_of[id(v)]))
    for v in versions:
        before: Optional[int] = None                # when the train before was left
        until: Optional[int] = None                 # and the last one before a choice of work
        now, which = "", choices(v)
        turn = {"Print": f"{kind_of[id(v)]} {v.grade}".strip(), "Depot": v.depot, "Turn": v.turn, "Days": v.days,
                "From": list_date(v.start), "To": list_date(v.end), "Signs on": _hhmm(v.on),
                "Signs off": _hhmm(v.off), "Source": src}
        its = []
        for (i, _j), (train, joins, at, leaves, off) in zip(stretches(v), worked(v)):
            if which[i] and which[i].split(" ")[0] != now.split(" ")[0]:
                until = before
            elif which[i] != now and which[i]:      # another choice: its crew comes from the train before the choice
                before = until
            now = which[i]
            its.append((i, {**turn, "Break before": _break_between(v, before, at), "Train": train, "Prep": "",
                            "Choice": which[i], "Joins": joins, "Joins at": _hhmm(at), "Joins TIPLOC": tip(joins),
                            "Leaves": leaves, "Leaves at": _hhmm(off), "Leaves TIPLOC": tip(leaves)}))
            before = off
        # (Joins at: when the train leaves, or for some other work arrives, by which it is matched)
        for i, s, when in [(i, s, there.secs if (there := s.dep or s.arr) else None) for i, s in prepared(v)] + helped(
                v, brought, days_of[id(v)]):
            its.append((i, {**turn, "Break before": "", "Train": s.train, "Prep": s.act, "Choice": which[i],
                            "Joins": s.place, "Joins at": _hhmm(when), "Joins TIPLOC": tip(s.place),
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
        said += f". {links.said()}" if links.said() else ""
    return rows, work, turn_rows, said


def not_linked(said: str) -> str:
    """The sentences of read_prints' line about what was not linked to the XML ('' when all was): those after its
    first, which ends with the count of train times."""
    first = re.match(r".*? train times?\. ", said)
    return f"{said[first.end():]}." if first else ""


def odd_signs(versions: Sequence[Version]) -> List[str]:
    """What to check in the prints read, counted: each has been a sign of lines read wrongly (CRW-1, 2 and 9)."""
    from rstools.naming import agree, plural

    def outside(v: Version) -> bool:
        times = [t.secs for s in v.steps for t in (s.arr, s.dep) if t is not None and not t.info]
        return bool(times) and (v.on is not None and min(times) < v.on - 3600
                                or v.off is not None and max(times) > v.off + 3600)
    out = []
    for n, what in ((sum(1 for v in versions if not v.grade), "no grade (DVR, OBS...)"),
                    (sum(1 for v in versions if outside(v)), "times more than an hour outside the turn"),
                    (sum(1 for v in versions if any(choices(v))), "a choice of work (Either / Or)")):
        if n:
            out.append(f"{plural(n, 'turn version')} {agree(n, 'has', 'have')} {what}.")
    return out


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
