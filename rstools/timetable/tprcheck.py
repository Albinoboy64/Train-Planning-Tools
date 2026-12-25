"""Check a timetable against the Timetable Planning Rules: each pair of trains following each other through a section
against the section's headway (the TPRs' section 5.2.1, read from the route TPR PDFs), and each train's time between
two timing points against Network Rail's sectional running time for its kind of unit (BPLAN,
rstools.network.bplan).

Headways: a section 'A - B' of a line of route is timed in the Down direction from A to B and in the Up direction from
B to A. Two trains running through it the same way, the second after the first, must be at least the headway apart at
both ends; the trains of one day are checked together with those of the night before (on one clock, Sunday night
running into Monday), so a pair either side of midnight is checked too. The 'stopping' headway applies when the first
train stops in the section (at a point between its ends, or at its far end), the 'non-stopping' one otherwise. Where a
table gives the headway by line (Slow, Fast), in one cell or on rows of their own for the same section and direction,
the smaller is used, as the train's line is not known from an Attune XML. Headways a table gives as words (single
line, one train working, AB) are not checked; where only one direction is given in words the other is still checked,
and every rule or direction that could not be read or placed is listed. Where the LTP and STP versions of a train
both run on a day, only the STP one is checked (rstools.statspack.summary._versions_on).

Running times: a train timed between two consecutive timing points in less than BPLAN's running time for its unit
type, starting or passing and stopping or passing as it does, on the line BPLAN takes it to run on (the fastest
where it cannot tell)."""
from __future__ import annotations

import os
import re
from dataclasses import dataclass, field, replace
from typing import TYPE_CHECKING, Callable, Dict, List, Mapping, Optional, Sequence, Set, Tuple
from rstools.clock import DAY_SECONDS as DAY

if TYPE_CHECKING:
    from .tprstations import StationChecks

_DASH = re.compile(r"\s+[–—\-]\s+|\s+to\s+|�", re.I)
_LOR = re.compile(r"^(S[OW]\d{3}[A-Z]?|[A-Z]{2}\d{3,4}[A-Z]?)\b")
_VALUE = re.compile(r"(\d+)\s*(½|�|1/2)?")
_HALF = ("½", "�", "1/2")
_WORDS = re.compile(r"N/A|single line|one train|AB\b|\+", re.I)       # a headway given as words, not checked
_LINE = re.compile(r"(?i)\b(?:fast|slow|main|relief|local|through)(?:\s+lines?)?\b\s*:?")    # 'Fast 3 Slow 4'



_DEPOT = re.compile(r"(?i)(?<![a-z])(depot|sidings?|yard|t&rsmd|t&rs\.?m\.?d|tmd|c\.?h\.?s|carriage|shed|"
                    r"reception|headshunt|gf|ground frame)(?![a-z])")


class TPRCheckError(Exception):
    pass


@dataclass
class Headway:
    lor: str                            # line of route ('SO500')
    a: str                              # the section's ends as the TPR names them
    b: str
    down: Optional[Tuple[float, float]]     # minutes: (following a non-stopping train, following a stopping one);
    up: Optional[Tuple[float, float]]       # None where the table gives that direction in words
    note: str = ""
    source: str = ""                    # the PDF and page
    tips_a: Set[str] = field(default_factory=set)
    tips_b: Set[str] = field(default_factory=set)


@dataclass
class Breach:
    kind: str                           # 'Headway' or 'Running time'
    day: int                            # 0 = Monday
    place: str                          # where (a section 'A to B')
    tips: Tuple[str, str]               # its ends' TIPLOCs, for the map
    train: str                          # the train breaking the rule (the second, for a headway)
    other: str                          # the train ahead (headway) or '' (running time)
    at: int                             # seconds from the day's midnight: when it is at the first end
    required: float                     # minutes
    given: float
    rule: str                           # the rule as the TPR or BPLAN gives it
    source: str = ""
    days: Tuple[int, ...] = ()          # every day it happens (_unique; `day` is the first)

    def days_text(self) -> str:
        from rstools.trackmap.route import days_text
        return days_text(set(self.days or (self.day,)))


@dataclass
class TPRResult:
    breaches: List[Breach]
    rules: List[Headway]                # headways read and placed
    unplaced: List[str]                 # headways read whose places were not found in the timetable
    unread: List[str]                   # headway rows that could not be read
    trains: int
    legs_timed: int                     # legs checked against a running time
    warnings: List[str] = field(default_factory=list)      # about the PDFs read (for the log; not in the report)
    stations: Optional["StationChecks"] = None      # turnarounds, platforms and train lengths, when asked for

    @property
    def count(self) -> int:
        """Everything the check lists as against the rules."""
        return len(self.breaches) + (self.stations.count if self.stations is not None else 0)


# ------------------------------------------------------------------------------------------- reading the rules
def _minutes(text: str) -> List[float]:
    """The headway figures in a cell, in order: '3½ - Non-Stopping 5 - Stopping' -> [3.5, 5.0]."""
    out = []
    for m in _VALUE.finditer(text or ""):
        out.append(int(m.group(1)) + (0.5 if m.group(2) in _HALF else 0.0))
    return out


def _smaller(x: Optional[Tuple[float, float]], y: Optional[Tuple[float, float]]) -> Optional[Tuple[float, float]]:
    """The smaller of two headways, figure by figure (either may be None: not given)."""
    if x is None or y is None:
        return x if y is None else y
    return (min(x[0], y[0]), min(x[1], y[1]))


def _value(cell: str) -> Optional[Tuple[float, float]]:
    """(non-stopping, stopping) from a headway cell, or None for one given as words ('SINGLE LINE', 'N/A'). A cell
    giving it by line ('Fast 3 Slow 4') gives the smaller."""
    t = (cell or "").strip()
    if not t or _WORDS.search(t):
        return None
    if _LINE.search(t):
        parts = [p for p in _LINE.split(t) if p.strip(" -–—,;/")]
        got = [_one(p) for p in parts]
        if not got or any(g is None for g in got):
            return None
        best: Optional[Tuple[float, float]] = None
        for g in got:
            best = _smaller(best, g)
        return best
    return _one(t)


def _one(t: str) -> Optional[Tuple[float, float]]:
    """(non-stopping, stopping) from one headway figure or pair of figures."""
    t = t.strip()
    if re.search(r"stopping", t, re.I):
        parts = re.split(r"(?i)stopping", t)
        nums = _minutes(t)
        if len(nums) >= 2:
            first_non = re.search(r"(?i)non", parts[0] or "") is not None
            return (nums[0], nums[1]) if first_non else (nums[1], nums[0])
        return (nums[0], nums[0]) if nums else None
    nums = _minutes(t)
    return (nums[0], nums[0]) if len(nums) == 1 else None


def _halve(seg: str) -> str:
    """A section's end written twice where two rows ran together ('Clapham Junction Clapham Junction')."""
    words = seg.split()
    n = len(words)
    if n % 2 == 0 and words[: n // 2] == words[n // 2:]:
        return " ".join(words[: n // 2])
    return seg


def _sections(cell: str) -> List[Tuple[str, str]]:
    """The sections a cell names: 'A - B' or several run together ('A - B B - C')."""
    text = re.sub(r"\((?:inclusive|exclusive|via)[^)]*\)", "", cell or "", flags=re.I)
    parts = [" ".join(p.split()) for p in _DASH.split(text) if p and p.strip()]
    if len(parts) < 2:
        return []
    ends = [parts[0]] + [_halve(p) for p in parts[1:-1]] + [parts[-1]]
    return [(ends[i], ends[i + 1]) for i in range(len(ends) - 1) if ends[i] and ends[i + 1]]


def headways(doc) -> Tuple[List[Headway], List[str]]:
    """The headways of a read TPR (tpr.TPRDoc's tables of section 5.2), and the rows that could not be read."""
    out: List[Headway] = []
    unread: List[str] = []
    for t in doc.tables:
        if "5.2" not in t.section and "headway" not in t.section.lower():
            continue
        lor = ""
        m = _LOR.match(t.title or "")
        if m:
            lor = m.group(1)
        source = f"{os.path.basename(t.source)} page {t.pages[0] + 1}" if t.pages else os.path.basename(t.source)
        for row in [t.headers] + list(t.rows):
            if not row:
                continue
            first = (row[0] or "").strip()
            m = _LOR.match(first)
            if m and len(row) <= 2:
                lor = m.group(1)
                continue
            if len(row) < 3 or first.upper().startswith(("TIMING POINT", "TIMING")):
                continue
            pairs = _sections(first)
            if not pairs:
                continue
            downs, ups = row[1], row[2]
            if len(pairs) == 1:
                d, u = _value(downs), _value(ups)
                if d is None and u is None:
                    if re.search(r"\d", downs + ups) and not re.search(r"N/A|single|one train|AB", downs + ups, re.I):
                        unread.append(f"{lor} {first}: {downs} / {ups}")
                    continue
                for way, cell, got in (("Down", downs, d), ("Up", ups, u)):     # the other direction is checked
                    if got is None and (cell or "").strip():
                        unread.append(f"{lor} {first} {way}: {cell}")
                note = row[3] if len(row) > 3 else ""
                out.append(Headway(lor, pairs[0][0], pairs[0][1], d, u, note, source))
                continue
            dn, un = _minutes(downs), _minutes(ups)          # several sections run together: a figure each
            if len(dn) == len(pairs) and len(un) == len(pairs):
                for (a, b), x, y in zip(pairs, dn, un):
                    out.append(Headway(lor, a, b, (x, x), (y, y), "", source))
            elif len(dn) == len(pairs) and not un:
                for (a, b), x in zip(pairs, dn):
                    out.append(Headway(lor, a, b, (x, x), (x, x), "", source))
            else:
                unread.append(f"{lor} {first}: {downs} / {ups}")
    return _merged(out), unread


def _merged(rules: List[Headway]) -> List[Headway]:
    """One rule per section: rules for the same section and direction (by line, on rows or tables of their own) give
    the smaller headway, the first rule's place and order kept."""
    def key(name: str) -> str:
        return " ".join(name.split()).casefold()
    by: Dict[Tuple[str, str], Headway] = {}
    out: List[Headway] = []
    for h in rules:
        old, same = by.get((key(h.a), key(h.b))), True
        if old is None:
            old, same = by.get((key(h.b), key(h.a))), False
        if old is None:
            by[(key(h.a), key(h.b))] = h
            out.append(h)
            continue
        old.down = _smaller(old.down, h.down if same else h.up)
        old.up = _smaller(old.up, h.up if same else h.down)
        if h.lor and h.lor not in old.lor.split("/"):
            old.lor = f"{old.lor}/{h.lor}" if old.lor else h.lor
        if h.source and h.source not in old.source.split("; "):
            old.source = f"{old.source}; {h.source}" if old.source else h.source
    return out


# ------------------------------------------------------------------------------------------- the check
def _calls(route) -> Dict[str, List[int]]:
    """Where each timing point comes in a train's points (made once a train, not looked through for every rule)."""
    at: Dict[str, List[int]] = {}
    for i, p in enumerate(route.points):
        at.setdefault(p.loc, []).append(i)
    return at


def _through(route, a: Set[str], b: Set[str], at: Optional[Dict[str, List[int]]] = None
             ) -> Optional[Tuple[int, int]]:
    """The train's run from a to b (the nearest visits, a first, within 12 points), or None (`at`: _calls(route),
    when made already)."""
    if at is None:
        at = _calls(route)
    starts = sorted(i for tip in a for i in at.get(tip, ()))
    if not starts:
        return None
    ends = sorted(j for tip in b for j in at.get(tip, ()))
    best = None
    for i in starts:
        for j in ends:
            if 0 < j - i <= 12 and (best is None or j - i < best[1] - best[0]):
                best = (i, j)
    return best


def _apart(r1, i1: int, j1: int, r2, i2: int, j2: int) -> bool:
    """Two trains through a section on different lines, as far as the timetable shows: a different platform at
    either end, or a different line (a VPT's code, or BPLAN's likely one) leaving its start; the headway is between
    trains on the same line."""
    from rstools.network.bplan import _kind
    for a, b in ((r1.points[i1], r2.points[i2]), (r1.points[j1], r2.points[j2])):
        if a.plat and b.plat and a.plat.rstrip("ABFR") != b.plat.rstrip("ABFR"):
            return True
    la, lb = r1.points[i1].line, r2.points[i2].line
    return bool(la and lb and _kind(la) != _kind(lb))


def check_headways(routes_by_day: Mapping[int, Sequence], rules: Sequence[Headway], names: Dict[str, str]
                   ) -> List[Breach]:
    """Each pair of following trains closer than a section's headway (module note)."""
    out: List[Breach] = []
    calls: Dict[int, Dict[str, List[int]]] = {}
    for r in (r for routes in routes_by_day.values() for r in routes):
        _lines_of(r)
        calls[id(r)] = _calls(r)
    for rule in rules:
        for way, (start, end), value in (("Down", (rule.tips_a, rule.tips_b), rule.down),
                                         ("Up", (rule.tips_b, rule.tips_a), rule.up)):
            if value is None:                           # given in words (listed as not read)
                continue
            nonstop, stop = value
            place = f"{rule.a} to {rule.b}" if way == "Down" else f"{rule.b} to {rule.a}"
            runs_of: Dict[int, list] = {}
            for day, routes in routes_by_day.items():
                runs = []
                for r in routes:
                    got = _through(r, start, end, calls[id(r)])
                    if got is None:
                        continue
                    i, j = got
                    stops = any(p.stops for p in r.points[i + 1:j + 1])     # (between its ends, or at the far end)
                    runs.append((r.points[i].time, r.points[j].first, stops, r, i, j))
                runs_of[day] = runs
            for day, runs in runs_of.items():
                # the day's trains and the night before's late ones on one clock (seconds from this day's midnight)
                before = (day - 1) % 7
                night = runs_of.get(before, []) if before != day else []
                both = ([(t, e, s, r, i, j, day, True) for t, e, s, r, i, j in runs]
                        + [(t - DAY, e - DAY, s, r, i, j, before, False) for t, e, s, r, i, j in night
                           if e > DAY - 3600])
                both.sort(key=lambda x: (x[0], x[1]))
                for k, (t2, e2, _s2, r2, i2, j2, day2, own2) in enumerate(both):
                    ahead = None                        # the train ahead on the same line
                    for t1, e1, stops1, r1, i1, j1, _d1, own1 in reversed(both[:k]):
                        if r1 is not r2 and e2 >= e1 and not _apart(r1, i1, j1, r2, i2, j2):
                            ahead = (t1, e1, stops1, r1, own1)
                            break
                        if t2 - t1 > 1800:
                            break
                    if ahead is None or not (own2 or ahead[4]):     # (two of the night before: checked that day)
                        continue
                    t1, e1, stops1, r1, _own1 = ahead
                    need = stop if stops1 else nonstop
                    gap = min(t2 - t1, e2 - e1) / 60
                    if gap < need:
                        tip_a, tip_b = r2.points[i2].loc, r2.points[j2].loc
                        out.append(Breach("Headway", day2, place, (tip_a, tip_b), r2.train, r1.train,
                                          t2 if own2 else t2 + DAY, need, gap,
                                          f"{rule.lor} {place} {way}: {need:g} min following a "
                                          f"{'stopping' if stops1 else 'non-stopping'} train", rule.source))
    return out


def _lines_of(route) -> None:
    """A train of an Attune XML given BPLAN's likely lines once (rstools.network.bplan.with_lines)."""
    from rstools.network.bplan import with_lines
    with_lines(route)


def check_running_times(routes_by_day: Mapping[int, Sequence], lines=None) -> Tuple[List[Breach], int]:
    """Each leg timed faster than BPLAN's running time for the train's unit type (module note), and the legs
    timed."""
    from rstools.network import bplan
    from rstools.trackmap.route import given_line
    lines = bplan.load() if lines is None else lines
    out: List[Breach] = []
    timed = 0
    seen: Dict[Tuple, List[Breach]] = {}        # each version of a train timed once: its breaches, by its first day
    for day, routes in routes_by_day.items():
        for r in routes:
            same = (getattr(r, "key", "") or r.train, r.train, tuple(r.fleets or ()),
                    tuple((p.loc, p.arr, p.dep) for p in r.points))
            if same in seen:                    # (the same train on another day: its breaches on that day too)
                out += [replace(b, day=day) for b in seen[same]]
                continue
            mine: List[Breach] = []
            seen[same] = mine
            traction = next((f.split("/")[0] for f in (r.fleets or []) if f), "")
            for p, q in zip(r.points, r.points[1:]):
                dep = p.dep if p.dep is not None else p.arr
                arr = q.arr if q.arr is not None else q.dep
                if dep is None or arr is None or arr < dep or getattr(q, "gap", False):
                    continue
                codes = [c for c in lines.between(p.loc, q.loc) if c]
                if not codes:
                    continue
                given = given_line(p)               # (a line BPLAN only guessed is not the plan's own)
                code = (given if given and given in codes else
                        lines.line_for(p.loc, q.loc, arr - dep, traction, bool(p.stops), bool(q.stops)))
                times = [lines.running_time(p.loc, q.loc, c, traction, bool(p.stops), bool(q.stops))
                         for c in ([code] if code else codes)]
                known = [t for t in times if t is not None]
                if not known:
                    continue
                timed += 1
                need = min(known)
                if arr - dep < need:
                    mine.append(Breach("Running time", day, f"{p.name} to {q.name}", (p.loc, q.loc), r.train, "",
                                       dep, need / 60, (arr - dep) / 60,
                                       f"BPLAN {traction or 'unit'} on {code or '/'.join(codes)}: {need / 60:g} min",
                                       f"BPLAN {lines.issued}" if getattr(lines, "issued", "") else "BPLAN"))
            out += mine
    return out, timed


def check(xml: str, tpr_pdfs: Sequence[str], days: Sequence[int] = range(7),
          log: Callable[[str], None] = lambda m: None,
          progress: Callable[[float, str], None] = lambda f, m: None, station_checks: bool = False) -> TPRResult:
    """The whole check of an Attune XML against route TPR PDFs and BPLAN's running times; `station_checks`: its
    turnarounds, platform re-occupation and train lengths as well (tprstations)."""
    from rstools.statspack.seats import Stations
    from rstools.trackmap.route import RouteError, plan_of, trains_on
    from rstools.timetable.tpr import read_tpr
    if not tpr_pdfs:
        raise TPRCheckError("Choose the route Timetable Planning Rules PDFs.")
    progress(0.05, "Reading the Attune XML...")
    try:
        plan = plan_of(xml)
    except RouteError as e:
        raise TPRCheckError(str(e)) from None
    log("Reading the Timetable Planning Rules")
    progress(0.15, "Reading the Timetable Planning Rules...")
    doc = read_tpr(list(tpr_pdfs), log)
    rules, unread = headways(doc)
    from rstools.timetable.tpr import not_tpr_warnings
    warnings = not_tpr_warnings(doc) + list(doc.warnings)
    if not rules and not unread:
        warnings.append("No headways (section 5.2.1) were found in the TPR PDFs, so only running times were checked. "
                        "Choose the route's Timetable Planning Rules.")
    stations = Stations(plan.locations)
    placed: List[Headway] = []
    unplaced: List[str] = []
    for h in rules:                         # (a depot's or sidings' own timing points are not the running line's)
        h.tips_a = {t for t in stations.find(h.a) if not _DEPOT.search(plan.locations.get(t, ""))}
        h.tips_b = {t for t in stations.find(h.b) if not _DEPOT.search(plan.locations.get(t, ""))}
        if h.tips_a and h.tips_b:
            placed.append(h)
        else:
            unplaced.append(f"{h.lor} {h.a} – {h.b}")
    from rstools.statspack.summary import _versions_on         # (STP over LTP, as every reader of the plan)
    progress(0.5, "Finding each day's trains...")
    routes_by_day = {d: _versions_on(trains_on(xml, d), d) for d in days}
    log("Checking headways and running times")
    progress(0.6, "Checking headways...")
    breaches = check_headways(routes_by_day, placed, plan.locations)
    progress(0.7, "Checking running times...")
    timed_breaches, timed = check_running_times(routes_by_day)
    trains = len({r.train for rs in routes_by_day.values() for r in rs})
    res = TPRResult(_unique(breaches + timed_breaches), placed, sorted(set(unplaced)), unread, trains, timed,
                    warnings)
    if station_checks:
        from .tprstations import check as check_stations
        res.stations = check_stations(xml, tpr_pdfs, days, log, lambda f, m: progress(0.75 + 0.05 * f, m))
    return res


def notes(res: TPRResult) -> List[str]:
    """The run's warnings for the log: the PDFs read, and the headways not checked (listed in 'Not checked')."""
    from rstools.naming import agree, plural
    out = list(res.warnings)
    if res.unplaced:
        n = len(res.unplaced)
        out.append(f"{plural(n, 'headway')} {agree(n, 'is', 'are')} at places not in the XML, so "
                   f"{agree(n, 'it was', 'they were')} not checked (see 'Not checked').")
    if res.unread:
        n = len(res.unread)
        out.append(f"{plural(n, 'headway row')} could not be read, so {agree(n, 'it was', 'they were')} not "
                   "checked (see 'Not checked').")
    return out


def unchecked(res: TPRResult) -> List[Tuple[str, str]]:
    """(what was not checked at all, why) for the check's two halves; both when it checked nothing."""
    out = []
    if not res.rules or not res.trains:
        out.append(("headways", "the XML has no trains" if not res.trains else
                    "none of their places are in the XML" if res.unplaced else
                    "none could be read from the TPR PDFs"))
    if not res.legs_timed:
        out.append(("running times", "the XML has no trains" if not res.trains else
                    "no leg in the XML has a BPLAN running time"))
    return out


def look(res: TPRResult) -> List[str]:
    """What needs looking at in the check's result, the most important first: a half that checked nothing, then the
    warnings."""
    halves = unchecked(res)
    out = [f"No {what} were checked: {why}." for what, why in halves]
    if len(halves) == 2:
        out = ["Nothing was checked: " + ", and ".join(dict.fromkeys(why for _what, why in halves)) + "."]
        if res.stations is not None and res.stations.any_checked:
            out = [f"No {what} were checked: {why}." for what, why in halves]
    if res.stations is not None:
        from .tprstations import unchecked as stations_unchecked
        out += [f"No {what} were checked: {why}." for what, why in stations_unchecked(res.stations)]
    return out


def summary(res: TPRResult) -> str:
    """The check's result in a sentence (counts of 0 left out). It says there were none only of what was checked."""
    from rstools.naming import nonzero
    from .tprstations import counts as station_counts, none_found
    heads = sum(1 for b in res.breaches if b.kind == "Headway")
    found = nonzero([(heads, lambda n: "headway" + "s" * (n != 1) + " closer than the rules"),
                     (len(res.breaches) - heads, lambda n: "leg" + "s" * (n != 1) + " faster than BPLAN to check")]
                    + (station_counts(res.stations) if res.stations is not None else []))
    if not found:
        left = {what for what, _why in unchecked(res)}
        none = [words for what, words in (("headways", "no headways closer than the rules"),
                                          ("running times", "no legs faster than BPLAN")) if what not in left]
        none += none_found(res.stations) if res.stations is not None else []
        words = ", ".join(none[:-1]) + (" and " if none[1:] else "") + "".join(none[-1:])
        return words[:1].upper() + words[1:] + "." if none else ""
    return found[:1].upper() + found[1:] + "."


def _unique(breaches: List[Breach]) -> List[Breach]:
    """One breach per rule, place, train pair and time, with every day it happens (`day` the first of them)."""
    by: Dict[Tuple, Breach] = {}
    days: Dict[Tuple, Set[int]] = {}
    for b in sorted(breaches, key=lambda x: (x.kind, x.place, x.at, x.train, x.day)):
        key = (b.kind, b.place, b.train, b.other, b.at)
        by.setdefault(key, b)
        days.setdefault(key, set()).update(b.days or (b.day,))
    return [replace(b, day=min(days[k]), days=tuple(sorted(days[k]))) for k, b in by.items()]


def on_map(res: TPRResult, places) -> List[Tuple[str, int, str]]:
    """Where the breaches are, for the network view: (TIPLOC of the section's first end, how many, what), the
    busiest first; only places the network has."""
    count: Dict[str, List[Breach]] = {}
    for b in res.breaches:
        if b.tips[0] in places:
            count.setdefault(b.tips[0], []).append(b)
    out = []
    for tip, bs in count.items():
        heads = sum(1 for b in bs if b.kind == "Headway")
        words = ", ".join(w for w in (f"{heads} headway" + "s" * (heads != 1) if heads else "",
                                      f"{len(bs) - heads} running time" + "s" * (len(bs) - heads != 1)
                                      if len(bs) > heads else "") if w)
        out.append((tip, len(bs), f"{bs[0].place}: {words}"))
    return sorted(out, key=lambda x: (-x[1], x[0]))


# ------------------------------------------------------------------------------------------- the report
def _num(v: float):
    """Minutes as a number (a whole one as an int, so it reads 4 and not 4.0)."""
    return int(v) if float(v).is_integer() else v


def report_sections(res: TPRResult, clock: Callable[[int], str]) -> list:
    from rstools.docexport import Section
    from rstools.naming import plural

    def mins(v: float) -> str:
        return f"{int(v)}½" if v % 1 >= 0.5 else f"{int(v)}"
    from . import tprstations
    more = res.stations
    left = "Junction margins and dwells" if more is not None else "Junction margins, dwells and turnarounds"
    heads = [b for b in res.breaches if b.kind == "Headway"]
    runs = [b for b in res.breaches if b.kind == "Running time"]
    summary = Section("Timetable Planning Rules check", ["Item", "Detail"], [
        ["Trains checked", res.trains],
        ["Headways read and placed", len(res.rules)],
        ["Headways closer than the rules", len(heads)],
        ["Legs timed against BPLAN", res.legs_timed],
        ["Legs faster than BPLAN's running time (to check)", len(runs)],
        ["Headways whose places were not found", len(res.unplaced)],
        ["Headway rows that could not be read", len(res.unread)],
    ] + (tprstations.summary_rows(more) if more is not None else []),
       note=f"{left} are not checked. Running times are BPLAN's as published, which can be older than the "
            "timetable: a leg shown faster than BPLAN is one to check against the "
            f"current sectional running times. {plural(len(heads), 'headway')} closer than the rules.")
    hw = Section("Headways", ["Days", "Section", "Train", "Following", "At", "Needs (min)", "Given (min)", "Rule",
                              "From"],
                 [[b.days_text(), b.place, b.train, b.other, clock(b.at), mins(b.required), _num(b.given),
                   b.rule, b.source] for b in heads])
    rt = Section("Running times to check", ["Days", "Between", "Train", "Leaves", "BPLAN (min)", "Given (min)",
                                            "Running time", "From"],
                 [[b.days_text(), b.place, b.train, clock(b.at), _num(b.required), _num(b.given), b.rule,
                   b.source] for b in runs])
    notes = Section("Not checked", ["What", "Detail"],
                    [[what.capitalize(), f"None were checked: {why}"] for what, why in unchecked(res)]
                    + [["Places not found", u] for u in res.unplaced]
                    + [["Not read", u] for u in res.unread]
                    + (tprstations.not_checked(more) if more is not None else []))
    return [summary, hw, rt] + (tprstations.sections(more, clock, _num) if more is not None else []) + [notes]


def write_report(path: str, res: TPRResult, clock: Callable[[int], str]) -> str:
    """The check as Excel, PDF or Word (by the path's ending)."""
    from rstools.fsutil import clean_cell
    from rstools.timetable.xlstyle import add_sheet, new_workbook, save
    from .tprstations import TABS, WIDTHS
    secs = report_sections(res, clock)
    wb = new_workbook()
    widths = {"Summary": [52, 14], "Headways": [10, 30, 10, 10, 8, 11, 11, 30, 20],
              "Running times to check": [10, 30, 10, 8, 11, 11, 24, 20], "Not checked": [20, 80], **WIDTHS}
    titles = ("Summary", "Headways", "Running times to check", *(TABS if res.stations is not None else ()),
              "Not checked")
    for sec, title in zip(secs, titles):
        add_sheet(wb, title, sec.headers, [[clean_cell(c) for c in r] for r in sec.rows], widths[title],
                  formats={2: "#,##0"} if title == "Summary" else None,
                  heading=sec.title if title == "Summary" else "", note=sec.note)
    save(wb, path, secs[0].title, secs)
    return path
