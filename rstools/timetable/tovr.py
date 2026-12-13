"""Attune's changes report (printed to PDF) made into a TOVR sheet: the planners' own layout and wording.

The report lists each train Attune holds as changed since the last issue, one after another:

    Amended: 1F63BT SO 20:33 from Eastbourne to London Victoria (C)
    Changes at Pouparts Jn
    Journey Time changed from 1'30 to 1'00
    Changes at London Victoria (C)
    Platform changed from 10 to 12
    Additional: 1G06BS MSX 05:43 from London Victoria (C) to Gatwick Airport
    Cancelled: 5T20BS ThO 21+03:00 from London Victoria (C) to Stewarts Lane T&RSMD

(a train's line can wrap onto the next; each page ends with the browser's 'Page N of M' and address lines).

The TOVR has a tab for each day type (SX, Sat, Sun) with one row a train: TID, Days run, Time, From, To, Alteration
and Other information (left for the planner: the report gives no reasons). The alteration is worded as the
planners word it: 'Victoria platform 13F', 'Retimed from Pouparts Jn, UBS from Battersea Pier Jn', 'Additional',
'Cancelled – replaced by 2S97BV', 'Day split: MO and MSX. MO Victoria platform 14'.

A train split into two is shown by Attune as one Amended train (its days cut down) and one Additional train with the
same TID on the rest of the days. Both become one row under the days the train ran before, saying how it was split.

With the plan's VPT beside it, the trains are found in the VPT: a retime with no stop after it is worded as the
arrival it moves ('Retimed arrival at Victoria'), the two parts of a split are compared stop by stop, and a train the
VPT does not have is reported (the VPT may be from another plan)."""
from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional, Sequence, Set, Tuple

from rstools import days as daycodes
from rstools.naming import nonzero, plural, same_dash

from .engine import TimetableRunError

Log = Callable[[str], None]
Progress = Callable[[float, str], None]

HEADINGS = ("TID", "Days run", "Time", "From", "To", "Alteration", "Other information")
SHEETS = ("SX", "Sat", "Sun")
WIDTHS = (9.3, 12.1, 9.3, 26.4, 26.4, 93.3, 32.3)          # the planners' own TOVR's columns
KINDS = ("Amended", "Additional", "Cancelled")
HEAD = re.compile(r"(Amended|Additional|Cancelled):\s+(\w{4,8})\s+(\S+)\s+(\d\d[:+]\d\d(?::\d\d)?)\s+from\s+(.+?)"
                  r"\s+to\s+(.+)$")
CHANGES_AT = re.compile(r"Changes at (.+)$")
REPLACE_WITHIN = 15 * 60          # a cancelled train and an added one this close on the same route: replaced by it

# Attune's location names as the planners write them
SHORT = {"london victoria": "Victoria", "london bridge": "London Bridge", "clapham junction": "Clapham Jn",
         "gatwick airport": "Gatwick", "lovers walk t&r.s.m.d": "Lovers Walk", "lovers walk t&rsmd": "Lovers Walk",
         "stewarts lane t&rsmd": "Stewarts Lane", "stewarts lane t&r.s.m.d": "Stewarts Lane",
         "hove yard sidings 3-6": "Hove Yd", "victoria c.h.s.": "Victoria CS", "littlehampton outside shed":
         "Littlehampton OS", "selhurst t&rsmd": "Selhurst depot", "selhurst t&r.s.m.d": "Selhurst depot",
         "streatham hill depot sidings": "Streatham Hill DS", "norwood junction": "Norwood Jn",
         "bognor regis": "Bognor", "hastings": "Hastings"}
WORDS = ((r"\bJunction\b", "Jn"), (r"\bSidings\b", "Sdgs"), (r"\bSiding\b", "Sdg"), (r"^East ", "E "),
         (r"^West ", "W "), (r"\bCarriage Sdgs\b", "CS"), (r"\bHarbour\b", "Hbr"), (r"\bTown\b", "Tn"))


class TovrError(TimetableRunError):
    pass


@dataclass
class Entry:
    """One train of the report."""
    kind: str                          # Amended, Additional or Cancelled
    tid: str
    days: str                          # as the report gives them ('SX', 'MSX', 'Su')
    time: int                          # start, seconds from midnight
    origin: str                        # Attune's names
    dest: str
    items: List[Tuple[str, str]] = field(default_factory=list)       # (Changes at ..., the change)

    @property
    def dayset(self) -> Set[int]:
        return daycodes.days_of_code(self.days)


@dataclass
class Row:
    tid: str
    days: str
    time: int
    origin: str
    dest: str
    alteration: str
    sheets: Tuple[str, ...]
    entries: List["Entry"] = field(default_factory=list)       # the report's trains on this row
    until: Optional[int] = None                                 # a standard-hour row: the last train's time
    other: str = ""                                             # the planner's own tag (Other information)


@dataclass
class Result:
    path: str
    summary: str
    rows: List[Row]
    warnings: List[str]
    checked: List[str] = field(default_factory=list)            # the VPT check (coverage)


# ------------------------------------------------------------------------------------------------------ reading
def _report_lines(path: str) -> List[str]:
    """The report's text, line by line (run in a helper process: PDFium is native code)."""
    import pypdfium2 as pdfium
    from rstools import limits
    from rstools.fsutil import long_path
    doc = pdfium.PdfDocument(long_path(path))
    try:
        limits.check_pages(len(doc), path)
        out: List[str] = []
        for page in doc:
            tp = page.get_textpage()
            try:
                out += tp.get_text_range().splitlines()
            finally:
                tp.close()
        return out
    finally:
        doc.close()


def read_lines(path: str) -> List[str]:
    from rstools import isolate, limits
    try:
        limits.check_pdf(path)
        return isolate.run(_report_lines, path, name=os.path.basename(path))
    except limits.TooLargeError as exc:
        raise TovrError(str(exc)) from None
    except OSError as exc:
        raise TovrError(f"'{os.path.basename(path)}' could not be read ({exc}).") from None
    except Exception:                                 # noqa: BLE001 - PDFium's own errors: a damaged file
        raise TovrError(f"'{os.path.basename(path)}' could not be read as a PDF. Print the changes report from "
                        "Attune to PDF again.") from None


def secs(text: str) -> int:
    """'05:43', '23+33:00', '22:01:30' -> seconds from midnight (rstools.clock.report_secs); ValueError if not a
    time."""
    from rstools.clock import report_secs
    sec = report_secs(text)
    if sec is None:
        raise ValueError(text)
    return sec


def _page_furniture(line: str) -> bool:
    return bool(re.match(r"Page \d+ of \d+$", line) or line.startswith(("about:blank", "file:///"))
                or re.match(r"\d\d/\d\d/\d{4},? \d\d:\d\d", line))


def _continues(line: str) -> bool:
    """A line that carries on the train line above it (its destination wrapped), not a change of its own."""
    return not (HEAD.match(line) or CHANGES_AT.match(line) or re.search(r"\b(changed|[Aa]dded|[Rr]emoved)\b", line)
                or re.match(r"(Date Validity|Bid / Offer|Platform|Line|Path|Journey|Running|SRT|Pathing|"
                            r"Engineering|Performance|Departure|Arrival|Activit)", line))


def parse(lines: Sequence[str]) -> List[Entry]:
    """The report's trains (see the module text)."""
    from rstools.fsutil import clean_cell
    kept: List[str] = []
    for raw in lines:
        line = re.sub(r"\s+", " ", str(clean_cell(raw) or "")).strip()
        if not line or _page_furniture(line):
            continue
        if kept and re.match(r"(Amended|Additional|Cancelled):", kept[-1]) and _continues(line):
            kept[-1] += " " + line
        else:
            kept.append(line)
    out: List[Entry] = []
    at = ""
    for line in kept:
        m = HEAD.match(line)
        if m:
            out.append(Entry(m.group(1), m.group(2).upper(), m.group(3), secs(m.group(4)), m.group(5).strip(),
                             m.group(6).strip()))
            at = ""
            continue
        if not out:
            continue                                   # (the report's own title and heading)
        c = CHANGES_AT.match(line)
        if c:
            at = c.group(1).strip()
        else:
            out[-1].items.append((at, line))
    return out


# ------------------------------------------------------------------------------------------------------ wording
def short(name: str) -> str:
    """A location as the planners write it: 'London Victoria (C)' -> 'Victoria', 'East Croydon' -> 'E Croydon'."""
    name = re.sub(r"\s*\(C\)$", "", name.strip())
    got = SHORT.get(name.lower()) or SHORT.get(name.rstrip(".").lower())
    name = name.rstrip(".").strip()
    if got:
        return got
    name = re.sub(r"\s+T&R\.?S\.?M\.?D\.?$|\s+TMD$|\s+T&RSMD$", "", name)
    for pattern, word in WORDS:
        name = re.sub(pattern, word, name)
    return name


def hhmm(sec: int) -> str:
    """'06.15', a half minute as '06.15½'."""
    sec %= 86400
    return f"{sec // 3600:02d}.{sec % 3600 // 60:02d}" + ("½" if sec % 60 >= 30 else "")


def days_shown(code: str) -> str:
    return "SU" if code.strip().lower() in ("su", "suo") else code.strip()


def _minutes(n: int) -> str:
    n = abs(n)
    whole, half = n // 60, n % 60 >= 30
    text = (str(whole) if whole else "") + ("½" if half else "")
    return f"{text or '0'} minute" + ("" if n <= 60 else "s")


def _date(text: str) -> str:
    """'04/10/2027' -> '4/10/27', as the planners write a date."""
    m = re.match(r"(\d\d)/(\d\d)/\d\d(\d\d)$", text)
    return f"{int(m.group(1))}/{int(m.group(2))}/{m.group(3)}" if m else text


def sheets_of(dayset: Set[int]) -> Tuple[str, ...]:
    got = tuple(s for s, days in zip(SHEETS, ({0, 1, 2, 3, 4}, {5}, {6})) if dayset & days)
    return got or ("SX",)


@dataclass
class Said:
    """An Amended train's changes, sorted into what the TOVR says first."""
    retimed: List[str] = field(default_factory=list)         # the places a retime starts at, in order
    starts: Optional[int] = None                              # the start moved by this many seconds
    lines: List[str] = field(default_factory=list)            # 'UBS from Battersea Pier Jn'
    platforms: Dict[str, Tuple[str, str]] = field(default_factory=dict)   # place -> (was, now)
    other: List[str] = field(default_factory=list)
    days_from: str = ""                                        # Date Validity: the days before and after
    days_to: str = ""
    dated: List[str] = field(default_factory=list)            # 'Re-dated to start 4/10/27'


def said(e: Entry) -> Said:
    s = Said()
    vias: List[str] = []
    for at, item in e.items:
        place = short(at) if at else ""
        m = re.match(r"Date Validity changed from (\S+) -> (\S+) (\S+) to (\S+) -> (\S+) (\S+)", item)
        if m:
            if daycodes.days_of_code(m.group(3)) != daycodes.days_of_code(m.group(6)):
                s.days_from, s.days_to = days_shown(m.group(3)), days_shown(m.group(6))
                continue                               # (its first and last dates follow from the new days)
            if m.group(1) != m.group(4):
                s.dated.append(f"Re-dated to start {_date(m.group(4))}")
            if m.group(2) != m.group(5):
                s.dated.append(f"Re-dated to end {_date(m.group(5))}")
            continue
        m = re.match(r"Bid / Offer Status changed from (\S+) to (\S+)", item)
        if m:
            if m.group(2) == "OF" and m.group(1) == "CA":
                s.other.append("Reinstated")
            continue
        m = re.match(r"Platform changed from (\S*) to (\S*)$", item)
        if m:
            s.platforms[place] = (m.group(1), m.group(2))
            continue
        m = re.match(r"Departure Time changed from (\S+) to (\S+)", item)
        if m and at == e.origin:
            s.starts = (s.starts or 0) + secs(m.group(2)) - secs(m.group(1))
            continue
        if m or re.match(r"(Arrival Time|Journey Time|Running Time|SRT adjustment|Pathing allowance|Engineering "
                         r"allowance|Performance allowance|Adjustment allowance|Dwell)", item, re.I):
            if place not in s.retimed:
                s.retimed.append(place)
            continue
        m = re.match(r"Line Code changed from (\S*) to (\S*)$", item)
        if m:
            s.lines.append(f"{m.group(2)} from {place}" if m.group(2) else f"No line code from {place}")
            continue
        m = re.match(r"Added pass at (.+?) \d\d:\d\d(?::\d\d)?\b", item)
        if m:
            vias.append(short(m.group(1)))
            continue
        m = re.match(r"Added stop at (.+?) \d\d:\d\d(?::\d\d)?\b", item)
        if m:
            s.other.append(f"Extra stop at {short(m.group(1))}")
            continue
        m = re.match(r"Removed (stop|pass) at (.+?)(?: \d\d:\d\d(?::\d\d)?\b.*)?$", item)
        if m:
            s.other.append(f"{short(m.group(2))} stop removed" if m.group(1) == "stop"
                           else f"No longer runs via {short(m.group(2))}")
            continue
        m = re.match(r"(.+?) changed from (.*?) to (.*)$", item)
        if m:                                          # anything else Attune changes, in plain words
            what, was, now = m.group(1).strip(), m.group(2).strip(), m.group(3).strip()
            text = f"{what} {'now ' + now if now else 'removed'}" + (f" (was {was})" if was else "")
            s.other.append(f"{text} at {place}" if place else text)
            continue
        s.other.append(f"{place}: {item}" if place else item)       # (copied as Attune words it)
    if vias and not s.lines:                         # (a pass added with a line change is the way the line runs)
        s.other.append("Now runs via " + " and ".join(dict.fromkeys(vias)))
    return s


# ------------------------------------------------------------------------------------------------------ the VPT
def _key(name: str) -> str:
    name = re.sub(r"\(c\)|[^a-z0-9 ]", " ", name.lower())
    name = re.sub(r"\bjunction\b", "jn", name)
    name = re.sub(r"^london ", "", " ".join(name.split()))
    return name


class Plan:
    """The VPT's trains, found by TID, days and start time."""

    def __init__(self, path: str):
        from .vpt import read_plan
        self.plan = read_plan(path)
        self.names = {code: _key(name) for code, name in self.plan.locations.items()}

    def train(self, e: Entry):
        best = None
        for t in self.plan.trains.get(e.tid, []):
            if not t.calls or not (set(t.days) & e.dayset):
                continue
            first = t.calls[0].dep if t.calls[0].dep is not None else t.calls[0].arr
            if first is not None and abs(first - e.time) <= 60:
                return t
            best = best or t
        return best

    def index(self, t, name: str) -> Optional[int]:
        """The call of train t at Attune's location `name` (None when not found)."""
        want = _key(name)
        for i, c in enumerate(t.calls):
            got = self.names.get(c.loc, c.loc.lower())
            if got and (got == want or got.startswith(want) or want.startswith(got)):
                return i
        return None

    def name(self, code: str) -> str:
        return short(self.plan.locations.get(code, code))


def _retime_words(e: Entry, s: Said, plan: Optional[Plan], warnings: List[str]) -> List[str]:
    if not s.retimed:
        return []
    first = s.retimed[0]
    if plan is not None:
        t = plan.train(e)
        if t is not None:
            raw = next((at for at, _i in e.items if short(at) == first), first)
            i = plan.index(t, raw)
            if i is not None and not any(c.passenger for c in t.calls[i + 1:-1]):
                return [f"Retimed arrival at {short(e.dest)}"]
    return [f"Retimed from {first}"]


def _platform(place: str, now: str) -> str:
    """'Victoria platform 13F'; a siding road ('S5') as 'Hove Yd siding 5'."""
    if not now:
        return f"{place} no platform"
    road = re.match(r"S(\d+\w?)$", now)
    return f"{place} siding {road.group(1)}" if road else f"{place} platform {now}"


def _changes(e: Entry, s: Said, plan: Optional[Plan], warnings: List[str], shown_days: bool = True) -> List[str]:
    """The changes of an Amended train, in the planners' order: the retime, the lines, the platforms, the rest."""
    parts: List[str] = []
    if s.starts:
        parts.append(f"Starts {_minutes(s.starts)} {'later' if s.starts > 0 else 'earlier'}")
    parts += _retime_words(e, s, plan, warnings) + s.lines
    parts += [_platform(place, now) for place, (_was, now) in s.platforms.items()]
    parts += s.dated + s.other
    if shown_days and s.days_to:
        parts.insert(0, f"Now runs {s.days_to}")
    return parts


def _split_words(e: Entry, s: Said, parts: Sequence[Entry], plan: Optional[Plan]) -> str:
    """One row for a train split into two (or more) by its days."""
    names = [s.days_to] + [days_shown(p.days) for p in parts]
    text = "Day split: " + " and ".join(names)
    changes = _changes(e, s, plan, [], shown_days=False)
    out = [text] + ([f"{s.days_to} " + ", ".join(changes)] if changes else [])
    rest = set(daycodes.days_of_code(s.days_from)) - daycodes.days_of_code(s.days_to)
    for p in parts:
        rest -= p.dayset
        if p.time != e.time:
            out.append(f"{days_shown(p.days)} starts {hhmm(p.time)}")
    if rest:
        out.append(f"No longer runs {daycodes.only_code(rest)}")
    if plan is not None:                                # the parts compared stop by stop
        a = plan.train(e)
        for p in parts:
            b = plan.train(p)
            if a is None or b is None:
                continue
            plat_a = {c.loc: c.plat for c in a.calls if c.stops}
            for c in b.calls:
                if not c.stops or c.loc not in plat_a:
                    continue
                place = plan.name(c.loc)
                was = s.platforms.get(place, (plat_a[c.loc], ""))[0]
                if c.plat and c.plat != was and c.plat != plat_a[c.loc]:
                    out.append(f"{days_shown(p.days)} {place} platform {c.plat}")
            if [c.loc for c in a.calls if c.passenger] != [c.loc for c in b.calls if c.passenger]:
                out.append(f"{days_shown(p.days)} calls differ (see the VPT)")
    return ". ".join(out)


def rows_of(entries: Sequence[Entry], plan: Optional[Plan] = None,
            warnings: Optional[List[str]] = None) -> List[Row]:
    """The TOVR's rows: one for each train, a split train's parts on one row (see the module text)."""
    warnings = warnings if warnings is not None else []
    saids = {id(e): said(e) for e in entries if e.kind == "Amended"}
    used: Set[int] = set()
    split_of: Dict[int, List[Entry]] = {}
    for e in entries:                                   # splits: Amended with its days cut, Additional on the rest
        s = saids.get(id(e))
        if s is None or not s.days_to:
            continue
        before, after = daycodes.days_of_code(s.days_from), daycodes.days_of_code(s.days_to)
        rest = before - after
        parts = [p for p in entries if p.kind == "Additional" and p.tid == e.tid and id(p) not in used
                 and p.dayset and p.dayset <= rest]
        if parts and rest:
            split_of[id(e)] = parts
            used.update(id(p) for p in parts)
    replaced: Dict[int, Entry] = {}
    for e in entries:                                   # a cancelled train and the one added in its place
        if e.kind != "Cancelled":
            continue
        near = [p for p in entries if p.kind == "Additional" and id(p) not in used and p.tid != e.tid
                and short(p.origin) == short(e.origin) and short(p.dest) == short(e.dest)
                and p.dayset & e.dayset and abs(p.time - e.time) <= REPLACE_WITHIN]
        if len(near) == 1 and not any(near[0] is r for r in replaced.values()):
            replaced[id(e)] = near[0]
    by: Dict[int, Entry] = {id(p): e for e in entries for p in [replaced.get(id(e))] if p is not None}
    out: List[Row] = []
    for e in entries:
        if id(e) in used:
            continue
        days = days_shown(e.days)
        if e.kind == "Cancelled":
            new = replaced.get(id(e))
            text = f"Cancelled – replaced by {new.tid}" if new else "Cancelled"
        elif e.kind == "Additional":
            old = by.get(id(e))
            text = f"Replaces {old.tid}" if old else "Additional"
        elif id(e) in split_of:
            s = saids[id(e)]
            days = s.days_from
            text = _split_words(e, s, split_of[id(e)], plan)
        else:
            s = saids[id(e)]
            if s.days_to:
                days = s.days_from
            text = ", ".join(_changes(e, s, plan, warnings)) or "Retimed"
        dayset = daycodes.days_of_code(days) or e.dayset
        out.append(Row(e.tid, days, e.time, short(e.origin), short(e.dest), text, sheets_of(dayset),
                       [e] + split_of.get(id(e), [])))
    out.sort(key=lambda r: (r.tid, r.days, r.time))
    if plan is not None:
        for e in entries:
            if e.kind != "Cancelled" and plan.train(e) is None:
                warnings.append(f"{e.tid} {days_shown(e.days)} {hhmm(e.time)} is not in the VPT: check the VPT is "
                                "the same plan as the report.")
    return out


# ------------------------------------------------------------------------------------------------------ merging
EVERY = {15 * 60: "Every 15 minutes", 20 * 60: "Every 20 minutes", 30 * 60: "Every 30 minutes",
         60 * 60: "Every hour", 120 * 60: "Every 2 hours"}
MERGE_LEAST = 3                    # trains in a standard-hour run before they are put on one row


def _mergeable(r: Row) -> bool:
    """A change the same for every train of a pattern (not a split, or one that names another train)."""
    return len(r.entries) == 1 and not r.alteration.startswith(("Day split", "Cancelled – replaced", "Replaces"))


def merge_hours(rows: Sequence[Row]) -> List[Row]:
    """Trains with the same change, days and route at a standard interval (every 15, 20 or 30 minutes, hourly or
    two-hourly; at least MERGE_LEAST of them) put on one row: 'Victoria platform 13F. Every 30 minutes, 14 trains:
    1W15BS, 1W17BS, ...'. Every other row is kept as it is."""
    groups: Dict[tuple, List[Row]] = {}
    for r in rows:
        if _mergeable(r):
            groups.setdefault((r.days, r.origin, r.dest, r.alteration, r.sheets), []).append(r)
    merged: Dict[int, Optional[Row]] = {}               # id(row) -> the merged row in its place (None: dropped)
    for group in groups.values():
        group.sort(key=lambda r: r.time)
        i = 0
        while i < len(group):
            gap = group[i + 1].time - group[i].time if i + 1 < len(group) else 0
            j = i + 1
            if gap in EVERY:
                while j < len(group) and group[j].time - group[j - 1].time == gap:
                    j += 1
            run = group[i:j]
            if len(run) >= MERGE_LEAST:
                first, last = run[0], run[-1]
                text = (f"{first.alteration}. {EVERY[gap]}, {plural(len(run), 'train')}: "
                        + ", ".join(r.tid for r in run))
                merged[id(first)] = Row(f"{first.tid}-{last.tid}", first.days, first.time, first.origin, first.dest,
                                        text, first.sheets, [e for r in run for e in r.entries], last.time)
                for r in run[1:]:
                    merged[id(r)] = None
                i = j
            else:
                i += 1
    out = [merged.get(id(r), r) for r in rows]
    return [r for r in out if r is not None]


# ------------------------------------------------------------------------------------------------------ VPT check
def _train_text(plan: Plan, t) -> str:
    from .vpt import days_text
    first = t.calls[0]
    start = first.dep if first.dep is not None else first.arr
    return (f"{t.id} {days_shown(days_text(frozenset(t.days)))} {hhmm(start or 0)} "
            f"{plan.name(first.loc)} to {plan.name(t.calls[-1].loc)}")


def coverage(rows: Sequence[Row], plan: Plan, entries: Sequence[Entry]) -> List[str]:
    """Why the VPT's train count and the TOVR's row count differ, term by term (the terms add up), and which of the
    VPT's trains have no entry."""
    every = [t for ts in plan.plan.trains.values() for t in ts if t.calls]
    found: Dict[int, object] = {}
    for e in entries:
        t = plan.train(e)
        if t is not None:
            found[id(e)] = t
    union: Set[int] = set()
    splits = merges = fewer_split = fewer_merge = more = dup = 0
    more_cancelled = 0
    for r in rows:
        ids = {id(found[id(e)]) for e in r.entries if id(e) in found}
        dup += len(ids & union)
        union |= ids
        if not ids:
            more += 1
            more_cancelled += all(e.kind == "Cancelled" for e in r.entries)
        elif len(ids) > 1:
            if r.until is not None:
                merges += 1
                fewer_merge += len(ids) - 1
            else:
                splits += 1
                fewer_split += len(ids) - 1
    missing = [t for t in every if id(t) not in union]
    lines = [f"The VPT has {plural(len(every), 'train')} and the TOVR {plural(len(rows), 'row')}."]
    if splits:
        lines.append(f"{plural(splits, 'day split')}: each puts the two parts the VPT has on one row "
                     f"({plural(fewer_split, 'row')} fewer).")
    if merges:
        lines.append(f"{plural(merges, 'standard-hour row')} put {plural(fewer_merge + merges, 'train')} on "
                     f"{plural(merges, 'row')} ({plural(fewer_merge, 'row')} fewer).")
    if dup:
        lines.append(f"{plural(dup, 'row')} of the report found a VPT train another row has already "
                     f"({plural(dup, 'row')} more).")
    if more:
        why = nonzero([(more_cancelled, "cancelled"), (more - more_cancelled, "added or amended")])
        lines.append(f"{plural(more, 'row')} {'is' if more == 1 else 'are'} for trains the VPT does not have "
                     f"({why}): {plural(more, 'row')} more.")
    if missing:
        lines.append(f"{plural(len(missing), 'train')} in the VPT {'is' if len(missing) == 1 else 'are'} not in the "
                     f"changes report, so {'it has' if len(missing) == 1 else 'they have'} no row "
                     f"({plural(len(missing), 'row')} fewer).")
        if len(missing) > max(50, 3 * len(entries)):
            lines.append("This VPT holds far more than the report's trains: export only the bid's trains from "
                         "Attune to check every one has an entry.")
        else:
            lines += [f"No entry: {_train_text(plan, t)} is in the VPT but not in the changes report." for t in
                      sorted(missing, key=lambda t: (t.id, min(t.days, default=0)))]
    else:
        lines.append("Every train in the VPT has an entry.")
    return lines


# ------------------------------------------------------------------------------------------------------ the file
def _cells(r: Row) -> List:
    from rstools.fsutil import clean_cell
    time = hhmm(r.time) + (f"-{hhmm(r.until)}" if r.until is not None else "")
    return [clean_cell(v) for v in (r.tid, r.days, time, r.origin, r.dest, r.alteration)] + [
        clean_cell(r.other) if r.other else None]


def write(rows: Sequence[Row], path: str) -> None:
    import openpyxl
    from openpyxl.styles import Alignment, Font
    from openpyxl.utils import get_column_letter
    from rstools.xlsave import save_workbook
    wb = openpyxl.Workbook()
    wb.remove(wb.active)
    plain, bold = Font(name="Calibri", size=11), Font(name="Calibri", size=11, bold=True)
    wrap = Alignment(wrap_text=True, vertical="top")
    for title in SHEETS:
        ws = wb.create_sheet(title)
        ws.append(list(HEADINGS))
        for r in rows:
            if title in r.sheets:
                ws.append(_cells(r))
        for i, width in enumerate(WIDTHS, 1):
            ws.column_dimensions[get_column_letter(i)].width = width
        ws.freeze_panes = "A2"
        for line in ws.iter_rows(min_row=1, max_row=ws.max_row, max_col=len(HEADINGS)):
            for cell in line:
                cell.font = bold if cell.row == 1 else plain
                cell.alignment = wrap
                cell.number_format = "@"
    save_workbook(wb, path)


# ------------------------------------------------------------------------------------------------------ the tracker
TAB_NAMES = {"SX": ("sx", "weekday", "weekdays", "mon-fri"), "Sat": ("sat", "so", "saturday", "saturdays"),
             "Sun": ("sun", "su", "sunday", "sundays")}


def _norm(text) -> str:
    """A tracker cell's words for comparing: spaces and case aside, and a dash written by an older version
    ('Cancelled - replaced by ...') the same as this version's en dash."""
    return same_dash(" ".join(str(text or "").split())).casefold()


def _heading_row(ws) -> Tuple[int, Dict[str, int]]:
    """(the heading row, {heading: column}) of a tracker tab: the row (of the first five) with 'TID' in it."""
    want = {_norm(h): h for h in HEADINGS}
    for r in range(1, 6):
        cols = {want[_norm(ws.cell(r, c).value)]: c for c in range(1, 20) if _norm(ws.cell(r, c).value) in want}
        if "TID" in cols:
            return r, cols
    return 0, {}


def _last_row(ws, col: int) -> int:
    """The last row with a TID in it (column `col`): a tab formatted, or with a stray cell, at the foot of the sheet
    is not 'used' that far."""
    rows = [r for (r, c), cell in ws._cells.items() if c == col and str(cell.value or "").strip()]
    return max(rows, default=0)


def _free(ws, row: int, cols) -> bool:
    """Nothing in the row's heading columns (a row is only ever written where it is empty)."""
    return all(not str(ws.cell(row, c).value or "").strip() for c in cols)


@dataclass
class Added:
    path: str
    added: Dict[str, int]                               # tab -> rows added
    already: List[str]                                  # the report's rows the tracker has word for word
    notes: List[str]                                    # rows added for a train the tracker already has


def add_to_tracker(tracker: str, rows: Sequence[Row], out: str) -> Added:
    """A copy of the tracker with the rows added below the ones it has, on each day's tab. Nothing it has is
    changed, moved or removed: its rows, formatting, formulas and other tabs are kept as they are, and the copy is
    saved under a new name (the tracker itself is not touched). A row the tracker has word for word is not added
    twice."""
    from copy import copy
    from cwn_compare.loader import LoadError, load_any
    from rstools.xlsave import save_workbook
    if not tracker.lower().endswith(".xlsx"):
        raise TovrError(f"The tracker should be an Excel workbook (.xlsx): {os.path.basename(tracker)}")
    try:
        wb = load_any(tracker, formulas=True)
    except LoadError as exc:
        raise TovrError(str(exc)) from None
    tabs: Dict[str, Any] = {}
    for title, names in TAB_NAMES.items():
        for ws in wb.worksheets:
            if _norm(ws.title) == title.casefold() or _norm(ws.title) in names:
                tabs[title] = ws
                break
    model: Any = next(iter(tabs.values()), None)
    added = {t: 0 for t in SHEETS}
    already: List[str] = []
    notes: List[str] = []
    for title in SHEETS:
        mine = [r for r in rows if title in r.sheets]
        if not mine:
            continue
        ws = tabs.get(title)
        if ws is None:                                   # a day the tracker has no tab for: one in its style
            ws = wb.create_sheet(title)
            if model is not None:
                head, cols = _heading_row(model)
                for c in range(1, len(HEADINGS) + 2):
                    src, dst = model.cell(head or 1, c), ws.cell(1, c)
                    dst.value = src.value
                    dst._style = copy(src._style)
                    letter = src.column_letter
                    if model.column_dimensions[letter].width:
                        ws.column_dimensions[letter].width = model.column_dimensions[letter].width
            else:
                ws.append(list(HEADINGS))
            ws.freeze_panes = "A2"
            tabs[title] = ws
        head, cols = _heading_row(ws)
        if not head:
            raise TovrError(f"The tracker's {ws.title} tab has no TID heading in its first five rows, so the "
                            "changes could not be added to it.")
        last = max(_last_row(ws, cols["TID"]), head)
        have: Dict[Tuple[str, str], List[Tuple[int, str]]] = {}
        for n in range(head + 1, last + 1):
            tid = _norm(ws.cell(n, cols["TID"]).value)
            if tid:
                key = (tid, _norm(ws.cell(n, cols["Days run"]).value) if "Days run" in cols else "")
                have.setdefault(key, []).append((n, _norm(ws.cell(n, cols["Alteration"]).value)
                                                 if "Alteration" in cols else ""))
        style_row = last if last > head else 0
        row = last
        for r in mine:
            key = (_norm(r.tid), _norm(r.days))
            seen = have.get(key, [])
            if any(alt == _norm(r.alteration) for _n, alt in seen):
                already.append(f"{r.tid} {r.days} ({ws.title}, row {seen[0][0]})")
                continue
            if seen:
                notes.append(f"{r.tid} {r.days} is on the tracker's {ws.title} tab already (row {seen[0][0]}): "
                             "this report's change was added below it as well.")
            row += 1
            while not _free(ws, row, cols.values()):
                row += 1
            for heading, value in zip(HEADINGS, _cells(r)):
                col = cols.get(heading)
                if col is None:
                    continue
                cell = ws.cell(row, col)
                if style_row:
                    cell._style = copy(ws.cell(style_row, col)._style)
                cell.value = value
            added[title] += 1
    save_workbook(wb, out, trim="")
    return Added(out, added, already, notes)


# ------------------------------------------------------------------------------------------------------ the run
def default_stem(report: str, tracker: str = "") -> str:
    if tracker:
        return f"{os.path.splitext(os.path.basename(tracker))[0]} – updated"
    return f"{os.path.splitext(os.path.basename(report))[0]} – TOVR"


def run(report: str, vpt: str = "", out_dir: str = "", name: str = "", log: Log = lambda _m: None,
        progress: Progress = lambda _f, _m: None, tracker: str = "", merge: bool = False,
        other: str = "") -> Result:
    """Make a TOVR sheet from Attune's changes report (and the plan's VPT, for more detail and to check every one of
    its trains has an entry), or add the changes to a copy of an existing tracker. `merge`: trains with the same
    change at a standard interval on one row. `other`: the planner's own tag, put in every row's Other information
    (a bid's name, a reason: e.g. TOVR 5 or Signaller request)."""
    from rstools import naming
    from rstools.fsutil import output_folder, save_output, unique_stem
    progress(0.05, "Reading the changes report...")
    entries = parse(read_lines(report))
    if not entries:
        raise TovrError(f"No Amended, Additional or Cancelled trains were found in '{os.path.basename(report)}'. "
                        "Choose Attune's changes report, printed to PDF.")
    log(f"Read {plural(len(entries), 'train')} from {os.path.basename(report)}")
    plan = None
    if vpt:
        progress(0.4, "Reading the VPT...")
        from .prints import PrintError
        try:
            plan = Plan(vpt)
        except PrintError as exc:
            raise TovrError(str(exc)) from None
        log(f"Read {plural(sum(len(v) for v in plan.plan.trains.values()), 'train')} from {os.path.basename(vpt)}")
    progress(0.7, "Writing the changes...")
    warnings: List[str] = []
    rows = rows_of(entries, plan, warnings)
    if merge:
        before = len(rows)
        rows = merge_hours(rows)
        if before != len(rows):
            log(f"Standard-hour changes merged: {plural(before, 'row')} became {plural(len(rows), 'row')}.")
    tag = " ".join(other.split())
    for r in rows:
        r.other = tag
    for w in warnings:
        log("Warning: " + w)
    checked = coverage(rows, plan, entries) if plan is not None else []
    for line in checked:
        log(("Warning: " if line.startswith("No entry") else "VPT check: ") + line)
    folder = output_folder(out_dir)
    stem = unique_stem(folder, naming.clip(naming.output_stem(name) or default_stem(report, tracker)))
    out = os.path.join(folder, stem + ".xlsx")
    tabs = {t: sum(t in r.sheets for r in rows) for t in SHEETS}
    kinds = nonzero([(sum(r.alteration.startswith("Day split") for r in rows), lambda n: "day split" + "s" * (n != 1)),
                     (sum(r.until is not None for r in rows), lambda n: "standard-hour row" + "s" * (n != 1)),
                     (sum(r.alteration in ("Additional",) or r.alteration.startswith("Replaces") for r in rows),
                      "additional"),
                     (sum(r.alteration.startswith("Cancelled") for r in rows), "cancelled")])
    if tracker:
        got: List[Added] = []
        save_output(lambda: got.append(add_to_tracker(tracker, rows, out)), out, TovrError)
        a = got[0]
        for line in a.notes:
            log("Note: " + line)
        for line in a.already:
            log("Already on the tracker, not added again: " + line)
        summary = (f"{plural(sum(a.added.values()), 'row')} added to the tracker ("
                   + ", ".join(f"{n} {t}" for t, n in a.added.items() if n) + ")"
                   + (f": {kinds}" if kinds else "") + ". Nothing already on it was changed or removed.")
        if a.already:
            summary += f" {plural(len(a.already), 'row')} {'was' if len(a.already) == 1 else 'were'} on it already."
    else:
        save_output(lambda: write(rows, out), out, TovrError)
        summary = (f"{plural(len(rows), 'row')} on the TOVR ("
                   + ", ".join(f"{n} {t}" for t, n in tabs.items() if n) + ")" + (f": {kinds}" if kinds else "") + ".")
    log(f"Saved: {out}")
    if checked:
        summary += " " + " ".join(line for line in checked if not line.startswith("No entry"))
    elif warnings:
        summary += f" {plural(len(warnings), 'train')} not found in the VPT."
    return Result(out, summary, rows, warnings, checked)
