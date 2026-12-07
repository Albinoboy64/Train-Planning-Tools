"""Check a timetable against the Timetable Planning Rules: each pair of trains following each other through a section
against the section's headway (the TPRs' section 5.2.1, read from the route TPR PDFs), and each train's time between
two timing points against Network Rail's sectional running time for its kind of unit (BPLAN,
rstools.network.bplan).

Headways: a section 'A - B' of a line of route is timed in the Down direction from A to B and in the Up direction from
B to A. Two trains of the same day running through it the same way, the second after the first, must be at least the
headway apart at both ends; the 'stopping' headway applies when the first train stops in the section (at its start
or between), the 'non-stopping' one otherwise. Where a table gives the headway by line (Slow, Fast) the smaller is
used, as the train's line is not known from an Attune XML. Headways a table gives as words (single line, one train
working, AB) are not checked; every rule that could not be read or placed is listed.

Running times: a train timed between two consecutive timing points in less than BPLAN's running time for its unit
type, starting or passing and stopping or passing as it does, on the line BPLAN takes it to run on (the fastest
where it cannot tell)."""
from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from typing import Callable, Dict, List, Mapping, Optional, Sequence, Set, Tuple

_DASH = re.compile(r"\s+[–—\-]\s+|\s+to\s+|�", re.I)
_LOR = re.compile(r"^(S[OW]\d{3}[A-Z]?|[A-Z]{2}\d{3,4}[A-Z]?)\b")
_VALUE = re.compile(r"(\d+)\s*(½|�|1/2)?")
_HALF = ("½", "�", "1/2")



_DEPOT = re.compile(r"(?i)(?<![a-z])(depot|sidings?|yard|t&rsmd|t&rs\.?m\.?d|tmd|c\.?h\.?s|carriage|shed|"
                    r"reception|headshunt|gf|ground frame)(?![a-z])")


class TPRCheckError(Exception):
    pass


@dataclass
class Headway:
    lor: str                            # line of route ('SO500')
    a: str                              # the section's ends as the TPR names them
    b: str
    down: Tuple[float, float]           # minutes: (following a non-stopping train, following a stopping one)
    up: Tuple[float, float]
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


@dataclass
class TPRResult:
    breaches: List[Breach]
    rules: List[Headway]                # headways read and placed
    unplaced: List[str]                 # headways read whose places were not found in the timetable
    unread: List[str]                   # headway rows that could not be read
    trains: int
    legs_timed: int                     # legs checked against a running time


# ------------------------------------------------------------------------------------------- reading the rules
def _minutes(text: str) -> List[float]:
    """The headway figures in a cell, in order: '3½ - Non-Stopping 5 - Stopping' -> [3.5, 5.0]."""
    out = []
    for m in _VALUE.finditer(text or ""):
        out.append(int(m.group(1)) + (0.5 if m.group(2) in _HALF else 0.0))
    return out


def _value(cell: str) -> Optional[Tuple[float, float]]:
    """(non-stopping, stopping) from a headway cell, or None for one given as words ('SINGLE LINE', 'N/A')."""
    t = (cell or "").strip()
    if not t or re.search(r"N/A|single line|one train|AB\b|\+", t, re.I):
        return None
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
                if d is None or u is None:
                    if re.search(r"\d", downs + ups) and not re.search(r"N/A|single|one train|AB", downs + ups, re.I):
                        unread.append(f"{lor} {first}: {downs} / {ups}")
                    continue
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
    return out, unread


# ------------------------------------------------------------------------------------------- the check
def _visits(route, tips: Set[str]) -> List[int]:
    return [i for i, p in enumerate(route.points) if p.loc in tips]


def _through(route, a: Set[str], b: Set[str]) -> Optional[Tuple[int, int]]:
    """The train's run from a to b (the nearest visits, a first, within 12 points), or None."""
    best = None
    for i in _visits(route, a):
        for j in _visits(route, b):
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
    for rule in rules:
        for way, (start, end), (nonstop, stop) in (("Down", (rule.tips_a, rule.tips_b), rule.down),
                                                   ("Up", (rule.tips_b, rule.tips_a), rule.up)):
            place = f"{rule.a} to {rule.b}" if way == "Down" else f"{rule.b} to {rule.a}"
            for day, routes in routes_by_day.items():
                runs = []
                for r in routes:
                    _lines_of(r)
                    got = _through(r, start, end)
                    if got is None:
                        continue
                    i, j = got
                    stops = any(p.stops for p in r.points[i + 1:j + 1])     # (between its ends, or at the far end)
                    runs.append((r.points[i].time, r.points[j].first, stops, r, i, j))
                runs.sort(key=lambda x: (x[0], x[1]))
                for k, (t2, e2, _s2, r2, i2, _j2) in enumerate(runs):
                    ahead = None                        # the train ahead on the same line
                    for t1, e1, stops1, r1, i1, j1 in reversed(runs[:k]):
                        if r1 is not r2 and e2 >= e1 and not _apart(r1, i1, j1, r2, i2, _j2):
                            ahead = (t1, e1, stops1, r1)
                            break
                        if t2 - t1 > 1800:
                            break
                    if ahead is None:
                        continue
                    t1, e1, stops1, r1 = ahead
                    need = stop if stops1 else nonstop
                    gap = min(t2 - t1, e2 - e1) / 60
                    if gap < need:
                        tip_a, tip_b = r2.points[i2].loc, r2.points[_j2].loc
                        out.append(Breach("Headway", day, place, (tip_a, tip_b), r2.train, r1.train, t2, need, gap,
                                          f"{rule.lor} {place} {way}: {need:g} min following a "
                                          f"{'stopping' if stops1 else 'non-stopping'} train", rule.source))
    return out


def _lines_of(route) -> None:
    """A train of an Attune XML given BPLAN's likely lines once (rstools.network.bplan.guess_lines)."""
    if getattr(route, "lined", False):
        return
    pts = getattr(route, "points", None) or []
    if pts and not any(p.line for p in pts):
        from rstools.network.bplan import guess_lines
        guess_lines(pts, getattr(route, "fleets", []) or [])
    try:
        route.lined = True
    except AttributeError:
        pass


def check_running_times(routes_by_day: Mapping[int, Sequence], lines=None) -> Tuple[List[Breach], int]:
    """Each leg timed faster than BPLAN's running time for the train's unit type (module note), and the legs
    timed."""
    from rstools.network import bplan
    lines = bplan.load() if lines is None else lines
    out: List[Breach] = []
    timed = 0
    seen: Set[Tuple[str, int]] = set()
    for day, routes in routes_by_day.items():
        for r in routes:
            if (r.train, id(r)) in seen:
                continue
            seen.add((r.train, id(r)))
            traction = next((f.split("/")[0] for f in (r.fleets or []) if f), "")
            for p, q in zip(r.points, r.points[1:]):
                dep = p.dep if p.dep is not None else p.arr
                arr = q.arr if q.arr is not None else q.dep
                if dep is None or arr is None or arr < dep or getattr(q, "gap", False):
                    continue
                codes = [c for c in lines.between(p.loc, q.loc) if c]
                if not codes:
                    continue
                code = (p.line if p.line and p.line in codes else
                        lines.line_for(p.loc, q.loc, arr - dep, traction, bool(p.stops), bool(q.stops)))
                times = [lines.running_time(p.loc, q.loc, c, traction, bool(p.stops), bool(q.stops))
                         for c in ([code] if code else codes)]
                known = [t for t in times if t is not None]
                if not known:
                    continue
                timed += 1
                need = min(known)
                if arr - dep < need:
                    out.append(Breach("Running time", day, f"{p.name} to {q.name}", (p.loc, q.loc), r.train, "",
                                      dep, need / 60, (arr - dep) / 60,
                                      f"BPLAN {traction or 'unit'} on {code or '/'.join(codes)}: {need / 60:g} min",
                                      f"BPLAN {lines.issued}" if getattr(lines, "issued", "") else "BPLAN"))
    return out, timed


def check(xml: str, tpr_pdfs: Sequence[str], days: Sequence[int] = range(7),
          log: Callable[[str], None] = lambda m: None) -> TPRResult:
    """The whole check of an Attune XML against route TPR PDFs and BPLAN's running times."""
    from rstools.statspack.seats import Stations
    from rstools.trackmap.route import RouteError, plan_of, trains_on
    from rstools.timetable.tpr import read_tpr
    if not tpr_pdfs:
        raise TPRCheckError("Choose the route Timetable Planning Rules PDFs.")
    try:
        plan = plan_of(xml)
    except RouteError as e:
        raise TPRCheckError(str(e)) from None
    log("Reading the Timetable Planning Rules")
    doc = read_tpr(list(tpr_pdfs), log)
    rules, unread = headways(doc)
    stations = Stations(plan.locations)
    placed: List[Headway] = []
    unplaced: List[str] = []
    for h in rules:                         # (a depot's or sidings' own timing points are not the running line's)
        h.tips_a = {t for t in stations.find(h.a) if not _DEPOT.search(plan.locations.get(t, ""))}
        h.tips_b = {t for t in stations.find(h.b) if not _DEPOT.search(plan.locations.get(t, ""))}
        if h.tips_a and h.tips_b:
            placed.append(h)
        else:
            unplaced.append(f"{h.lor} {h.a} - {h.b}")
    routes_by_day = {d: list(trains_on(xml, d)) for d in days}
    log("Checking headways and running times")
    breaches = check_headways(routes_by_day, placed, plan.locations)
    timed_breaches, timed = check_running_times(routes_by_day)
    trains = len({r.train for rs in routes_by_day.values() for r in rs})
    return TPRResult(_unique(breaches + timed_breaches), placed, sorted(set(unplaced)), unread, trains, timed)


def _unique(breaches: List[Breach]) -> List[Breach]:
    """One breach per rule, place and train pair, its days together (kept on the first day it happens)."""
    seen: Set[Tuple] = set()
    out = []
    for b in sorted(breaches, key=lambda x: (x.kind, x.place, x.at, x.train, x.day)):
        key = (b.kind, b.place, b.train, b.other, b.at)
        if key not in seen:
            seen.add(key)
            out.append(b)
    return out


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
DAY_NAMES = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")


def report_sections(res: TPRResult, clock: Callable[[int], str]) -> list:
    from rstools.docexport import Section
    from rstools.naming import plural

    def mins(v: float) -> str:
        return f"{int(v)}½" if v % 1 >= 0.5 else f"{int(v)}"
    heads = [b for b in res.breaches if b.kind == "Headway"]
    runs = [b for b in res.breaches if b.kind == "Running time"]
    summary = Section("Timetable Planning Rules check", ["Item", "Detail"], [
        ["Trains checked", str(res.trains)],
        ["Headways read and placed", str(len(res.rules))],
        ["Headways closer than the rules", str(len(heads))],
        ["Legs timed against BPLAN", f"{res.legs_timed:,}"],
        ["Legs faster than BPLAN's running time (to check)", str(len(runs))],
        ["Headways whose places were not found", str(len(res.unplaced))],
        ["Headway rows that could not be read", str(len(res.unread))],
    ], note="Junction margins, dwells and turnrounds are not checked. Running times are BPLAN's as published, "
            "which can be older than the timetable: a leg shown faster than BPLAN is one to check against the "
            f"current sectional running times. {plural(len(heads), 'headway')} closer than the rules.")
    hw = Section("Headways", ["Day", "Section", "Train", "Following", "At", "Needs (min)", "Given (min)", "Rule",
                              "From"],
                 [[DAY_NAMES[b.day], b.place, b.train, b.other, clock(b.at), mins(b.required), f"{b.given:g}",
                   b.rule, b.source] for b in heads])
    rt = Section("Running times to check", ["Day", "Between", "Train", "Leaves", "BPLAN (min)", "Given (min)",
                                            "Running time", "From"],
                 [[DAY_NAMES[b.day], b.place, b.train, clock(b.at), f"{b.required:g}", f"{b.given:g}", b.rule,
                   b.source] for b in runs])
    notes = Section("Not checked", ["What", "Detail"], [["Places not found", u] for u in res.unplaced]
                    + [["Not read", u] for u in res.unread])
    return [summary, hw, rt, notes]


def write_report(path: str, res: TPRResult, clock: Callable[[int], str]) -> str:
    """The check as Excel, PDF or Word (by the path's ending)."""
    from rstools.fsutil import clean_cell
    from rstools.timetable.xlstyle import add_sheet, new_workbook, save
    secs = report_sections(res, clock)
    wb = new_workbook()
    for sec, title in zip(secs, ("Summary", "Headways", "Running times to check", "Not checked")):
        add_sheet(wb, title, sec.headers, [[clean_cell(c) for c in r] for r in sec.rows],
                  [16] + [22] * (len(sec.headers) - 1))
    save(wb, path, secs[0].title, secs)
    return path
