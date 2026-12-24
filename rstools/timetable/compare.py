"""Compare a GTR timetable against the Network Rail (NR) timetable (NR is the reference).

Rules (from the agreed comparison method):
* Sections are compared like-for-like (OUT SX with OUT SX ...). Trains are matched only when
  they share a day (GTR 'SX' with NR 'FO', not GTR 'MO' with NR 'FO'); a matched pair whose days
  differ is said in the warnings, with the days of each.
* Operators in scope are the GTR operators in the GTR timetable (normally SN / TL / GX); other
  operators in the NR table (e.g. London Overground) are not assessed.
* Only locations shown in the GTR table are compared; passing / pathing rows, blank layout
  placeholders and GTR-only extra timings are never reported.
* A train that calls at a place twice has each call compared with the other table's same call. Where
  the GTR table lists the place fewer times than the train calls, the calls it cannot show are left out.
* Every train is matched at most once (one-to-one), using timings, roles, headcode, calling
  pattern, end points and chronological position - never headcode alone.
* Confidence: 80%+ confident; 50-79.9% possible (review) unless the evidence is unambiguous;
  below 50% no match. NR trains without a match are 'missing from GTR' (Missing Trains only).
"""
from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass, field
from itertools import combinations
from typing import Dict, List, Optional, Set, Tuple

from rstools.clock import hhmm_minutes
from rstools.days import timetable_days
from rstools.naming import agree, plural

from .parse import SECTIONS, Event, Timetable, TTrain

CONFIDENT, POSSIBLE = 80.0, 50.0
GTR_OPERATORS = frozenset({"SN", "TL", "GX", "GN"})
STATUS_CONFIDENT = "Confident match"
STATUS_UNAMBIGUOUS = "Confident match (unambiguous)"
STATUS_REVIEW = "Possible match – review"
STATUS_NONE = "Not matched"
ISSUE_TIME = "Time mismatch"
ISSUE_MISSING = "Time/location missing"
ISSUE_ARR_FOR_DEP = "Arrival time shown instead of departure"
ISSUE_DEP_FOR_ARR = "Departure time shown instead of arrival"
OTHERS_MISMATCH = "Time mismatch elsewhere on this train"
OTHERS_MATCH = "All other times present in both timetables match"


def day_set(code: str, section: str) -> Set[int]:
    days = timetable_days(code)
    return days if days is not None else timetable_days(section.split()[1]) or set(range(7))


@dataclass
class Issue:
    location: str
    role: str
    nr_time: str
    gtr_time: str
    summary: str
    others: str = ""
    at: int = -1                     # which of the NR train's events it is about


@dataclass
class Match:
    nr: TTrain
    gtr: Optional[TTrain]
    confidence: float
    status: str
    issues: List[Issue] = field(default_factory=list)
    nr_points: int = 0
    gtr_points: int = 0
    partners: Dict[int, int] = field(default_factory=dict)     # NR event -> the GTR event at the same call (positions)


@dataclass
class GtrGap:
    gtr: TTrain
    group: str


@dataclass
class SectionResult:
    section: str
    nr_trains: List[TTrain]
    gtr_trains: List[TTrain]
    matches: List[Match]             # one per NR train in scope (gtr None = missing)
    gaps: List[GtrGap]
    cells: int = 0                   # NR timing cells in scope
    compared: int = 0
    not_compared: int = 0
    out_of_scope: int = 0            # NR trains of other operators
    not_in_table: int = 0            # NR trains (in scope) not shown at any location of the GTR table

    @property
    def matched(self) -> List[Match]:
        return [m for m in self.matches if m.gtr is not None]

    @property
    def missing(self) -> List[Match]:
        return [m for m in self.matches if m.gtr is None]

    @property
    def headcode_mismatches(self) -> List[Match]:
        return [m for m in self.matched if m.gtr is not None and m.gtr.headcode != m.nr.headcode]


@dataclass
class Comparison:
    nr: Timetable
    gtr: Timetable
    operators: Set[str]
    sections: List[SectionResult]
    warnings: List[str]
    base_label: str = "NR"           # who is the reference (NR timetable, train print, Attune list)
    other_label: str = "GTR"         # the timetable being checked


# --------------------------------------------------------------------------- #
def compare_timetables(gtr: Timetable, nr: Timetable, operators: Optional[Set[str]] = None,
                       base_label: str = "NR", other_label: str = "GTR",
                       base_name: str = "Network Rail timetable", other_name: str = "GTR timetable") -> Comparison:
    """Compare `gtr` (the timetable being checked) with `nr` (the reference: the Network Rail
    timetable, or train prints / an Attune train list turned into a timetable)."""
    from .parse import has_halves, to_public
    halves_g, halves_n = has_halves(gtr), has_halves(nr)
    note = []
    if halves_g != halves_n:            # only one side shows half minutes: compare in public (whole) minutes
        rounded = other_name if halves_g else base_name
        gtr, nr = (to_public(gtr), nr) if halves_g else (gtr, to_public(nr))
        shows = "show" if rounded.endswith("prints") else "shows"          # ('the train prints show')
        note.append(f"The {rounded} {shows} half minutes and the other does not, so its times were rounded to whole "
                    "public minutes (departures down, arrivals up) to compare them.")
    elif halves_g:
        note.append("Both use half minutes, so times were compared to the half minute.")
    warnings = list(gtr.warnings) + list(nr.warnings) + note
    if operators is None:                       # GTR's own operators, as shown in its TOC row
        own = {t.operator for trains in gtr.sections.values() for t in trains if t.operator}
        operators = own & GTR_OPERATORS
        if own and not operators:               # another operator's timetable: check its own trains
            operators = own
            warnings.append(f"The {other_name} is for {', '.join(sorted(own))}, not a GTR operator, so "
                            f"{base_label} trains of {', '.join(sorted(own))} were compared.")
    ops = set(operators) or set(GTR_OPERATORS)
    results, neither = [], []
    for sec in SECTIONS:
        g_trains, n_trains = gtr.sections.get(sec, []), nr.sections.get(sec, [])
        if not g_trains and not n_trains:
            neither.append(sec)
            continue
        if not n_trains:
            warnings.append(f"{sec}: not in the {base_name} – not assessed.")
            continue
        if not g_trains:
            warnings.append(f"{sec}: not in the {other_name} – every {base_label} train in it is reported missing.")
        results.append(_compare_section(sec, g_trains, n_trains, ops, gtr.locations.get(sec, []),
                                        gtr.calls.get(sec, {})))
        warnings += _days_apart(results[-1], base_label, other_label)
    if neither:
        warnings.append(f"Not in either file, so not assessed: {', '.join(neither)}.")
    if any(r.out_of_scope for r in results) and not any(r.nr_trains for r in results):
        warnings.append(f"Every {base_label} train is run by an operator outside {', '.join(sorted(ops))}, so none "
                        "was compared. Check that the two files are for the same operator.")
    return Comparison(nr, gtr, ops, results, warnings, base_label, other_label)


DAY_EXAMPLES = 5                                  # trains named in a section's warning of days that differ
_SIDE = {"NR": "Network Rail", "Print": "print"}  # a side's label as a sentence says it (else the label)


def _days_apart(res: SectionResult, base_label: str, other_label: str) -> List[str]:
    """A line for the matched trains whose other-side train (GTR) runs on days the reference's does not, and one for
    those where only the reference's runs on more, with the days of each. Days outside the section do not count."""
    base, other = _SIDE.get(base_label, base_label), _SIDE.get(other_label, other_label)
    within = day_set("", res.section)
    more: List[str] = []
    fewer: List[str] = []
    for m in res.matches:
        if m.gtr is None:
            continue
        ours, theirs = day_set(m.gtr.days, res.section) & within, day_set(m.nr.days, res.section) & within
        if ours == theirs or not ours or not theirs:
            continue
        own = res.section.split()[1]
        (more if ours - theirs else fewer).append(
            f"{m.gtr.headcode or m.nr.headcode or m.gtr.label()}: {other} {m.gtr.days or own}, "
            f"{base} {m.nr.days or own}")
    out = []
    for found, one, two in ((more, other, base), (fewer, base, other)):
        if found:
            n, rest = len(found), len(found) - DAY_EXAMPLES
            out.append(f"{res.section}: {plural(n, f'{one} train')} {agree(n, 'runs', 'run')} on days "
                       f"{agree(n, 'its', 'their')} {two} train does not ({'; '.join(found[:DAY_EXAMPLES])}"
                       f"{f'; and {rest} more' if rest > 0 else ''}).")
    return out


def _compare_section(sec: str, g_trains: List[TTrain], n_trains: List[TTrain], ops: Set[str],
                     gtr_rows: List[Tuple[str, str]], gtr_calls: Dict[str, int]) -> SectionResult:
    gtr_locs = {loc for loc, _role in gtr_rows}
    gtr_rowset = set(gtr_rows)
    nr_scope = [t for t in n_trains if not t.operator or t.operator in ops]
    out_of_scope = len(n_trains) - len(nr_scope)
    g_scope = [t for t in g_trains if not t.operator or t.operator in ops]
    nr_calls = {id(t): _calls(t) for t in nr_scope}
    nr_events = {id(t): _shared_events(t, nr_calls[id(t)], gtr_locs, gtr_rowset) for t in nr_scope}
    shown = [t for t in nr_scope if nr_events[id(t)]]          # trains not shown at any GTR location are
    not_in_table = len(nr_scope) - len(shown)                  # counted, not compared
    nr_scope = shown
    g_index = {id(g): _index(g) for g in g_scope}
    room = dict(gtr_calls)                                     # calls at a place the GTR table can show a train with
    for index in g_index.values():
        for loc, call, _role in index:
            room[loc] = max(room.get(loc, 1), call + 1)
    g_days = {id(g): day_set(g.days, sec) for g in g_scope}
    # only trains sharing a time at a location, or the headcode, can score anything (see _score), so
    # each NR train is scored against those alone rather than against every GTR train
    by_time: Dict[Tuple[str, str], List[TTrain]] = defaultdict(list)
    by_hc: Dict[str, List[TTrain]] = defaultdict(list)
    for g in g_scope:
        for key in {(e.loc, e.time) for e in g.events}:
            by_time[key].append(g)
        if g.headcode:
            by_hc[g.headcode].append(g)
    pairs = []
    for n in nr_scope:
        nd = day_set(n.days, sec)
        events = nr_events[id(n)]
        cands = {id(g): g for _i, e in events for g in by_time.get((e.loc, e.time), ())}
        cands.update((id(g), g) for g in by_hc.get(n.headcode, ()) if n.headcode)
        for g in cands.values():
            overlap = len(nd & g_days[id(g)])
            if not overlap:
                continue
            lined = _line_up(n, nr_calls[id(n)], events, g, g_index[id(g)], room)
            score = _score(n, lined, g, gtr_locs)
            if score is not None and score[0] >= POSSIBLE:
                pairs.append((score + (-overlap,), n, g))           # prefer the closest day variant
    # one-to-one assignment: best confidence first, then closest in time, then table order
    pairs.sort(key=lambda p: (-p[0][0], p[0][1], p[0][4], p[1].column, p[2].column))
    used_n, used_g = set(), set()
    chosen: Dict[int, Tuple[tuple, TTrain]] = {}
    per_nr: Dict[int, int] = defaultdict(int)
    for _sc, n, _gt in pairs:
        per_nr[id(n)] += 1
    for score, n, g in pairs:
        if id(n) in used_n or id(g) in used_g:
            continue
        used_n.add(id(n))
        used_g.add(id(g))
        chosen[id(n)] = (score, g)
    matches = []
    cells = compared = 0
    for n in sorted(nr_scope, key=lambda t: (t.column, t.headcode)):
        events = nr_events[id(n)]
        if id(n) not in chosen:
            cells += len(events)
            matches.append(Match(n, None, 0.0, STATUS_NONE, nr_points=len(events)))
            continue
        (conf, *_rest), g = chosen[id(n)]
        lined = _line_up(n, nr_calls[id(n)], events, g, g_index[id(g)], room)
        cells += len(lined)
        compared += len(lined)
        unambiguous = (conf >= POSSIBLE and n.headcode and n.headcode == g.headcode and per_nr[id(n)] == 1)
        status = STATUS_CONFIDENT if conf >= CONFIDENT else (STATUS_UNAMBIGUOUS if unambiguous else STATUS_REVIEW)
        issues = _issues(lined)
        matches.append(Match(n, g, round(conf, 1), status, issues, len(lined),
                             len([e for e in g.events if e.loc in {x.loc for x in n.events} or e.loc in gtr_locs]),
                             _partners(n, nr_calls[id(n)], g_index[id(g)], g)))
    gaps = _isolated_gaps(sec, g_scope, used_g, matches)
    return SectionResult(sec, nr_scope, g_scope, matches, gaps, cells, compared, cells - compared, out_of_scope,
                         not_in_table)


def _calls(t: TTrain) -> List[int]:
    """Which call at its place each of the train's events belongs to: 0 throughout, unless the train calls at a
    place twice, when that place's events are numbered 0, 1... in the order of the table."""
    out = [0] * len(t.events)
    if len({(e.loc, e.role) for e in t.events}) == len(t.events):
        return out
    seen = Counter((e.loc, e.role) for e in t.events)
    for loc in {loc for (loc, _role), n in seen.items() if n > 1}:
        call, last = 0, -1
        roles: Set[str] = set()
        for i, e in enumerate(t.events):
            if e.loc != loc:
                continue
            if roles and (e.role in roles or i != last + 1):    # a second time in the row, or it has been elsewhere
                call, roles = call + 1, set()
            roles.add(e.role)
            out[i], last = call, i
    return out


def _shared_events(t: TTrain, calls: List[int], locs: Set[str], rows: Set[Tuple[str, str]]) -> List[Tuple[int, Event]]:
    """The train's times (with their positions) that the other table can show: at its locations, and in a row of
    the same kind (arrival / departure). Where the other table has no row of that kind at a station, the time is
    left out when the train's other time at that call is compared instead (a layout difference, not a train
    difference); a call with only that one time keeps it, so a time shown in the wrong row is still found."""
    out = []
    for i, e in enumerate(t.events):
        if e.loc not in locs:
            continue
        if (e.loc, e.role) not in rows and any(
                x.loc == e.loc and x.role != e.role and calls[j] == calls[i] and (x.loc, x.role) in rows
                for j, x in enumerate(t.events)):
            continue
        out.append((i, e))
    return out


def _index(g: TTrain) -> Dict[Tuple[str, int, str], int]:
    """Where each of a train's times is: (place, which call there, arr/dep) -> position in its events."""
    return {(e.loc, call, e.role): i for i, (e, call) in enumerate(zip(g.events, _calls(g)))}


def _call_times(loc: str, calls) -> Dict[int, Dict[str, float]]:
    out: Dict[int, Dict[str, float]] = defaultdict(dict)
    for e, call in calls:
        if e.loc == loc:
            out[call][e.role] = hhmm_minutes(e.time)
    return out


def _apart(a: Dict[str, float], b: Dict[str, float]) -> float:
    """Minutes between two calls: by the kind of time both have, else by any."""
    gaps = [abs(a[r] - b[r]) for r in a.keys() & b.keys()] or [abs(x - y) for x in a.values() for y in b.values()]
    return min(min(d, 1440 - d) for d in gaps)


def _pair_calls(n: TTrain, calls: List[int], gidx, g: TTrain) -> Optional[Dict[Tuple[str, int], int]]:
    """Which GTR call each NR call is, {(place, NR call): GTR call}, or None when neither train calls at a place
    twice. The calls stay in order; where one train has more, the ones closest in time go together."""
    if not any(calls) and not any(call for _loc, call, _role in gidx):
        return None
    out = {}
    g_calls = [(g.events[i], call) for (_loc, call, _role), i in gidx.items()]
    for loc in {e.loc for e in n.events}:
        ours, theirs = _call_times(loc, zip(n.events, calls)), _call_times(loc, g_calls)
        few, many = (ours, theirs) if len(ours) <= len(theirs) else (theirs, ours)
        best = min((sum(_apart(few[a], many[b]) for a, b in zip(few, picked)), i, picked)
                   for i, picked in enumerate(combinations(many, len(few))))[2]
        for a, b in zip(few, best):
            out[(loc, a) if few is ours else (loc, b)] = b if few is ours else a
    return out


def _partners(n: TTrain, calls: List[int], gidx, g: TTrain) -> Dict[int, int]:
    """The GTR event at the same call, place and kind for each of the NR train's events that has one."""
    pairs = _pair_calls(n, calls, gidx, g)
    out = {}
    for i, e in enumerate(n.events):
        call = calls[i] if pairs is None else pairs.get((e.loc, calls[i]), -1)
        if (e.loc, call, e.role) in gidx:
            out[i] = gidx[e.loc, call, e.role]
    return out


@dataclass
class _Lined:
    """One NR time beside the GTR train's times at the same call."""
    at: int
    event: Event
    same: Optional[Event]            # the GTR time in the same row
    other: Optional[Event]           # the GTR time in the other row (arrival for departure)
    own: Optional[Event]             # the NR train's own time in the other row


def _line_up(n: TTrain, calls: List[int], events: List[Tuple[int, Event]], g: TTrain, gidx,
             room: Dict[str, int]) -> List[_Lined]:
    """The NR train's times beside the GTR train's. A call the GTR train does not have is left out when the GTR
    table does not list the place often enough to show it."""
    pairs = _pair_calls(n, calls, gidx, g)
    mine = {(e.loc, calls[i], e.role): e for i, e in events}
    paired = {loc for loc, _call in pairs or ()}
    called: Dict[str, int] = {}
    for i, e in events:
        called[e.loc] = max(called.get(e.loc, 0), calls[i] + 1)
    out = []
    for i, e in events:
        call = calls[i]
        theirs = call if pairs is None else pairs.get((e.loc, call), -1)
        if theirs < 0 and called[e.loc] > room.get(e.loc, 1) and e.loc in paired:
            continue
        same, other = gidx.get((e.loc, theirs, e.role)), gidx.get((e.loc, theirs, _OTHER_ROLE[e.role]))
        out.append(_Lined(i, e, None if same is None else g.events[same], None if other is None else g.events[other],
                          mine.get((e.loc, call, _OTHER_ROLE[e.role]))))
    return out


_OTHER_ROLE = {"arr": "dep", "dep": "arr"}


def _score(n: TTrain, lined: List[_Lined], g: TTrain, gtr_locs) -> Optional[tuple]:
    """(confidence %, minutes apart, -headcode match, -pattern) for a candidate pair, or None."""
    exact = role_swap = 0
    for x in lined:
        if x.same is not None and x.same.time == x.event.time:
            exact += 1
        elif x.other is not None and x.other.time == x.event.time:
            role_swap += 1
    time_score = (exact + 0.8 * role_swap) / len(lined)
    hc = 1.0 if n.headcode and n.headcode == g.headcode else 0.0
    if time_score == 0 and not hc:
        return None
    first, last = lined[0].event, lined[-1].event
    n_locs = {x.event.loc for x in lined}
    g_locs = {e.loc for e in g.events if e.loc in gtr_locs}
    pattern = len(n_locs & g_locs) / len(n_locs | g_locs) if (n_locs | g_locs) else 0.0
    ends = 0.5 * (first.loc in g_locs) + 0.5 * (last.loc in g_locs)
    conf = 100 * (0.5 * time_score + 0.2 * hc + 0.2 * pattern + 0.1 * ends)
    apart = abs(hhmm_minutes(first.time) - hhmm_minutes(g.events[0].time))
    apart = min(apart, 1440 - apart)
    return (conf, apart, -hc, -pattern)


def _issues(lined: List[_Lined]) -> List[Issue]:
    issues = []
    for x in lined:
        e = x.event
        if x.same is not None:
            if x.same.time != e.time:
                issues.append(Issue(e.name, e.role, e.time, x.same.time, ISSUE_TIME, at=x.at))
            continue
        if x.other is not None and (x.own is None or x.own.time != x.other.time):
            # GTR shows a time only in the other row here, and it is not that row's own (correct) time
            issues.append(Issue(e.name, e.role, e.time, x.other.time,
                                ISSUE_ARR_FOR_DEP if e.role == "dep" else ISSUE_DEP_FOR_ARR, at=x.at))
            continue
        issues.append(Issue(e.name, e.role, e.time, "", ISSUE_MISSING, at=x.at))
    n_time = sum(i.summary == ISSUE_TIME for i in issues)
    for i in issues:                       # is there a time mismatch elsewhere on this train?
        elsewhere = n_time - (1 if i.summary == ISSUE_TIME else 0)
        i.others = OTHERS_MISMATCH if elsewhere else OTHERS_MATCH
    return issues


def _isolated_gaps(sec: str, g_scope: List[TTrain], used_g: set, matches: List[Match]) -> List[GtrGap]:
    """A GTR-only train counts as an 'isolated gap in NR' only where it sits exactly in a hole of an
    otherwise matched, regular all-day pattern (same headcode group and calling pattern, at the
    group's usual interval) - a single NR train apparently absent from a clockface service."""
    matched = [m.gtr for m in matches if m.gtr is not None]
    by_key = defaultdict(list)
    for g in matched:
        by_key[_pattern_key(g)].append(hhmm_minutes(g.events[0].time))
    gaps = []
    for g in g_scope:
        if id(g) in used_g or not g.headcode or day_set(g.days, sec) != day_set("", sec):
            continue
        times = sorted(by_key.get(_pattern_key(g), []))
        if len(times) < 6:
            continue
        steps = Counter(b - a for a, b in zip(times, times[1:]) if b > a)
        headway, seen = steps.most_common(1)[0]
        if headway < 10 or seen < 4:
            continue
        t = hhmm_minutes(g.events[0].time)
        before = max((x for x in times if x < t), default=None)
        after = min((x for x in times if x > t), default=None)
        if before is None or after is None:
            continue
        if abs((after - before) - 2 * headway) <= 2 and abs((t - before) - headway) <= 3:
            gaps.append(GtrGap(g, g.headcode[:2] + "xx"))
    return gaps


def _pattern_key(t: TTrain) -> tuple:
    return (t.headcode[:2], tuple(e.loc for e in t.events if e.role == "dep") or tuple(e.loc for e in t.events))


# --------------------------------------------------------------------------- #
def service_groups(res: SectionResult) -> List[Tuple[str, int, int, int]]:
    """(group, NR count, GTR count, difference) for headcode groups with NR trains missing from GTR.
    A group ('1Kxx') is used only for 5+ missing trains of a group; otherwise each headcode is listed."""
    missing = Counter(m.nr.headcode[:2] for m in res.missing if m.nr.headcode)
    total = Counter(t.headcode[:2] for t in res.nr_trains if t.headcode)
    rows = []
    for grp, n_missing in sorted(missing.items()):
        if n_missing >= 5:
            rows.append((f"{grp}xx", total[grp], total[grp] - n_missing, n_missing))
            continue
        heads = Counter(m.nr.headcode for m in res.missing if m.nr.headcode[:2] == grp)
        for hc in sorted(heads):
            nr_n = sum(1 for t in res.nr_trains if t.headcode == hc)
            rows.append((hc, nr_n, nr_n - heads[hc], heads[hc]))
    return rows
