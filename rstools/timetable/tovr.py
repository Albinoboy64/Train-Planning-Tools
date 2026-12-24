"""Attune's changes report (printed to PDF) made into a changes sheet (once called the TOVR sheet): the planners'
own layout and wording.

The report lists each train Attune holds as changed since the last issue, one after another:

    Amended: 1F63BT SO 20:33 from Eastbourne to London Victoria (C)
    Changes at Pouparts Jn
    Journey Time changed from 1'30 to 1'00
    Changes at London Victoria (C)
    Platform changed from 10 to 12
    Additional: 1G06BS MSX 05:43 from London Victoria (C) to Gatwick Airport
    Cancelled: 5T20BS ThO 21+03:00 from London Victoria (C) to Stewarts Lane T&RSMD

(a train's line can wrap onto the next; each page ends with the browser's 'Page N of M' and address lines).

The changes sheet has a tab for each day type (SX, Sat, Sun) with one row a train: TID, Days run, Time, From, To,
Alteration and Other information (left for the planner: the report gives no reasons). The alteration is worded as the
planners word it: 'Victoria platform 13F', 'Retimed from Pouparts Jn, UBS from Battersea Pier Jn', 'Additional',
'Cancelled – replaced by 2S97BV', 'Day split: MO and MSX. MO Victoria platform 14'.

A train split into two is shown by Attune as one Amended train (its days cut down) and one Additional train with the
same TID on the rest of the days. Both become one row under the days the train ran before, saying how it was split.
The other way round, a day merge (an FO train cancelled and the FSX train extended to SX) is one row under the new
days: 'Day merge: now runs SX vice FSX and FO'.

With the plan's VPT beside it, the trains are found in the VPT: a retime with no stop after it is worded as the
arrival it moves ('Retimed arrival at Victoria'), the two parts of a split are compared stop by stop, and a train the
VPT does not have is reported (the VPT may be from another plan). With the plan's Attune XML, each train's operator
is found from the units that work it, so the sheet can be cut down to some operators. A list of trains (the ones the
planner meant to change) is checked against the sheet and against Attune, to find any left out of either."""
from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional, Sequence, Set, Tuple

from rstools.plainerror import because
from rstools import days as daycodes
from rstools.naming import nonzero, plural, same_dash
from rstools.trackmap.operators import ORDER as OPERATORS

from .engine import TimetableRunError

Log = Callable[[str], None]
Progress = Callable[[float, str], None]

HEADINGS = ("TID", "Days run", "Time", "From", "To", "Alteration", "Other information")
SHEETS = ("SX", "Sat", "Sun")
WIDTHS = (9.3, 12.1, 9.3, 26.4, 26.4, 93.3, 32.3)          # the planners' own sheet's columns
KINDS = ("Amended", "Additional", "Cancelled")
# a train's line: its kind (Amended, Additional, Cancelled, or one this version does not know), TID, days, start,
# from and to
HEAD = re.compile(r"([A-Z][a-z]+(?: [a-z]+)?):\s+(\w{4,8})\s+(\S+)\s+(\d\d[:+]\d\d(?::\d\d)?)\s+from\s+(.+?)"
                  r"\s+to\s+(.+)$")
HEAD_START = re.compile(r"[A-Z][a-z]+(?: [a-z]+)?:\s+\w{4,8}\s+\S+\s+\d\d[:+]\d\d")   # (its destination may wrap)
PAGE = re.compile(r"Page (\d+) of (\d+)$")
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


def days_of(code: str) -> Set[int]:
    """The days of a train's days code in the report (rstools.days.days_of_code), 'Daily' and 'SUN' too; none when it
    cannot be read."""
    return {"daily": set(range(7)), "sun": {6}}.get(code.strip().lower()) or daycodes.days_of_code(code)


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
        return days_of(self.days)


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
    related: List[str] = field(default_factory=list)            # other trains the row names (replaced by, merged)
    operator: str = ""                                          # its GTR operator(s), from the XML
    before: str = ""                                            # against the previous plan (compare_before)
    as_before: bool = False                                     # ...the same as it: nothing to tell NR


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
        raise TovrError(f"'{os.path.basename(path)}' could not be read ({because(exc)}).") from None
    except Exception:                                 # PDFium's own errors: a damaged file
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
    return bool(PAGE.match(line) or line.startswith(("about:blank", "file:///", "http://", "https://"))
                or re.match(r"\d\d/\d\d/\d{4},? \d\d:\d\d", line))


def _continues(line: str) -> bool:
    """A line that carries on the train line above it (its destination wrapped), not a change of its own."""
    return not (HEAD.match(line) or CHANGES_AT.match(line) or re.search(r"\b(changed|[Aa]dded|[Rr]emoved)\b", line)
                or re.match(r"(Date Validity|Bid / Offer|Platform|Line|Path|Journey|Running|SRT|Pathing|"
                            r"Engineering|Performance|Departure|Arrival|Activit)", line))


def _wrapped(line: str) -> bool:
    """The end of a destination wrapped onto the next line: short, and not a sentence of its own."""
    return len(line) <= 40 and not line.endswith(".")


def _open_item(line: str) -> bool:
    """A change cut short where the browser wrapped it ('Date Validity changed from ... SX to'): the next line
    carries it on."""
    if re.match(r"Date Validity changed", line):
        return not re.match(r"Date Validity changed from \S+ -> \S+ \S+ to \S+ -> \S+ \S+", line)
    return bool(re.search(r"\bchanged from\b", line) and not re.search(r"\bchanged from\b.*\bto\b", line)
                or re.search(r"(?:->| to| from| at)$", line))


def _clean(raw) -> str:
    """One line of the report's text: spaces evened out, and the soft hyphens and zero-width characters PDF text
    can carry taken out."""
    from rstools.fsutil import clean_cell
    text = re.sub(r"[\u00ad\u200b\u200c\u200d\ufeff]", "", str(clean_cell(raw) or ""))
    return re.sub(r"\s+", " ", text).strip()


TID_AND_ROUTE = re.compile(r"\b\d[A-Z]\d\d[A-Z0-9]{0,4}\b.*\bfrom\b.+\bto\b")


def missing_pages(lines: Sequence[str]) -> List[int]:
    """The report's pages not in the PDF, from each page's 'Page N of M' (none when the browser printed no page
    numbers)."""
    seen: Set[int] = set()
    total = 0
    for raw in lines:
        m = PAGE.match(" ".join(str(raw).split()))
        if m:
            seen.add(int(m.group(1)))
            total = max(total, int(m.group(2)))
    return [n for n in range(1, total + 1) if n not in seen]


def parse(lines: Sequence[str], unread: Optional[List[str]] = None) -> List[Entry]:
    """The report's trains (see the module text). `unread`: lines that look like a train's line (a TID, from and
    to) but could not be read as one, for a warning: its changes would otherwise be put under the train above."""
    kept: List[str] = []
    for raw in lines:
        line = _clean(raw)
        if not line or _page_furniture(line):
            continue
        if kept and HEAD_START.match(kept[-1]) and not HEAD.match(kept[-1] + " ") and _continues(line):
            kept[-1] += " " + line                     # (a train line cut before its destination)
        elif kept and HEAD_START.match(kept[-1]) and _continues(line) and _wrapped(line):
            kept[-1] += " " + line
        elif kept and not HEAD_START.match(kept[-1]) and _open_item(kept[-1]) and _continues(line):
            kept[-1] += " " + line                     # (a change wrapped onto the next line)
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
        if unread is not None and (HEAD_START.match(line) or TID_AND_ROUTE.search(line)) and not CHANGES_AT.match(
                line) and not re.search(r"\bchanged\b", line):
            unread.append(line)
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


def _moved(was: int, now: int) -> int:
    """Seconds from one start to another, the short way round midnight (TT-5: 00:02 to 23:58 is 4 minutes earlier, not
    1,436 later)."""
    apart = (now - was) % 86400
    return apart - 86400 if apart > 43200 else apart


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
    """An Amended train's changes, sorted into what the changes sheet says first."""
    retimed: List[str] = field(default_factory=list)         # the places a retime starts at, in order
    starts: Optional[int] = None                              # the start moved by this many seconds
    lines: List[str] = field(default_factory=list)            # 'UBS from Battersea Pier Jn'
    platforms: Dict[str, Tuple[str, str]] = field(default_factory=dict)   # place -> (was, now)
    other: List[str] = field(default_factory=list)
    days_from: str = ""                                        # Date Validity: the days before and after
    days_to: str = ""
    dated: List[str] = field(default_factory=list)            # 'Re-dated to start 4/10/27'
    unread: List[str] = field(default_factory=list)           # changes to the start whose times could not be read


def said(e: Entry) -> Said:
    s = Said()
    vias: List[str] = []
    for at, item in e.items:
        place = short(at) if at else ""
        m = re.match(r"Date Validity changed from (\S+) -> (\S+) (\S+) to (\S+) -> (\S+) (\S+)", item)
        if m:
            if (days_of(m.group(3)) or m.group(3)) != (days_of(m.group(6)) or m.group(6)):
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
            elif m.group(1) != m.group(2):               # (once left out: a train withdrawn showed as 'Retimed')
                s.other.append(f"Bid / Offer status now {m.group(2)} (was {m.group(1)})")
            continue
        m = re.match(r"Platform changed from (\S*) to (\S*)$", item)
        if m:
            s.platforms[place] = (m.group(1), m.group(2))
            continue
        m = re.match(r"Departure Time changed from (\S+) to (\S+)", item)
        if at == e.origin and item.startswith("Departure Time"):
            try:
                moved = _moved(secs(m.group(1)), secs(m.group(2))) if m else None
            except ValueError:
                moved = None
            if moved is None:                                      # (copied as Attune words it, with a warning)
                s.other.append(f"{place}: {item}")
                s.unread.append(item)
            else:
                s.starts = (s.starts or 0) + moved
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
    rest = set(days_of(s.days_from)) - days_of(s.days_to)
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


def _merge_words(e: Entry, s: Said, gone: Sequence[Entry], plan: Optional[Plan]) -> str:
    """One row for a day merge: the train extended over the days of the cancelled ones."""
    before, after = days_of(s.days_from), days_of(s.days_to)
    names = [s.days_from] + [days_shown(c.days) + (f" ({c.tid})" if c.tid != e.tid else "") for c in gone]
    out = [f"Day merge: now runs {s.days_to} vice " + " and ".join(names)]
    changes = _changes(e, s, plan, [], shown_days=False)
    if changes:
        out.append(", ".join(changes))
    for c in gone:
        if c.time != e.time:
            out.append(f"{days_shown(c.days)} started {hhmm(c.time)}")
    extra = (after - before) - set().union(*(c.dayset for c in gone))
    if extra:
        out.append(f"Now runs {daycodes.only_code(extra)} too")
    lost = before - after
    if lost:
        out.append(f"No longer runs {daycodes.only_code(lost)}")
    return ". ".join(out)


def _merged_into(e: Entry, s: Said, entries: Sequence[Entry], used: Set[int]) -> List[Entry]:
    """The cancelled trains an Amended train took the days of: its own TID first, else the same route within
    REPLACE_WITHIN of its start, on days it gained (each day taken once, the nearest in time first)."""
    gained = days_of(s.days_to) - days_of(s.days_from)
    if not gained:
        return []
    free = [c for c in entries if c.kind == "Cancelled" and id(c) not in used and c.dayset and c.dayset <= gained]
    same = [c for c in free if c.tid == e.tid]
    pool = same or [c for c in free if short(c.origin) == short(e.origin) and short(c.dest) == short(e.dest)
                    and abs(c.time - e.time) <= REPLACE_WITHIN]
    taken: List[Entry] = []
    days: Set[int] = set()
    for c in sorted(pool, key=lambda c: abs(c.time - e.time)):
        if not c.dayset & days:
            taken.append(c)
            days |= c.dayset
    return taken


def rows_of(entries: Sequence[Entry], plan: Optional[Plan] = None,
            warnings: Optional[List[str]] = None) -> List[Row]:
    """The sheet's rows: one for each train, a split train's parts on one row and a day merge on one row (see the
    module text)."""
    warnings = warnings if warnings is not None else []
    saids = {id(e): said(e) for e in entries if e.kind == "Amended"}
    used: Set[int] = set()
    split_of: Dict[int, List[Entry]] = {}
    for e in entries:                                   # splits: Amended with its days cut, Additional on the rest
        s = saids.get(id(e))
        if s is None or not s.days_to:
            continue
        before, after = days_of(s.days_from), days_of(s.days_to)
        rest = before - after
        parts = [p for p in entries if p.kind == "Additional" and p.tid == e.tid and id(p) not in used
                 and p.dayset and p.dayset <= rest]
        if parts and rest:
            split_of[id(e)] = parts
            used.update(id(p) for p in parts)
    merged_of: Dict[int, List[Entry]] = {}
    for e in entries:                                   # day merges: Amended with days added, Cancelled on them
        s = saids.get(id(e))
        if s is None or not s.days_to or id(e) in split_of:
            continue
        gone = _merged_into(e, s, entries, used)
        if gone:
            merged_of[id(e)] = gone
            used.update(id(c) for c in gone)
        elif days_of(s.days_to) - days_of(s.days_from):
            warnings.append(f"{e.tid} {days_shown(e.days)} {hhmm(e.time)} now runs {s.days_to} (was {s.days_from}), "
                            "but no train on the days it gained is cancelled in the report: check whether one "
                            "should be.")
    replaced: Dict[int, Entry] = {}
    for e in entries:                                   # a cancelled train and the one added in its place
        if e.kind != "Cancelled" or id(e) in used:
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
        related: List[str] = []
        if e.kind == "Cancelled":
            new = replaced.get(id(e))
            text = f"Cancelled – replaced by {new.tid}" if new else "Cancelled"
            related = [new.tid] if new else []
        elif e.kind == "Additional":
            old = by.get(id(e))
            text = f"Replaces {old.tid}" if old else "Additional"
            related = [old.tid] if old else []
        elif e.kind != "Amended":                       # a kind this version does not know: copied as it is
            text = e.kind
            warnings.append(f"{e.tid} {days} {hhmm(e.time)} is listed as {e.kind}, which this version does not "
                            "know: check its row.")
        elif id(e) in split_of:
            s = saids[id(e)]
            days = s.days_from
            text = _split_words(e, s, split_of[id(e)], plan)
        elif id(e) in merged_of:
            s = saids[id(e)]
            days = s.days_to
            text = _merge_words(e, s, merged_of[id(e)], plan)
            related = [c.tid for c in merged_of[id(e)] if c.tid != e.tid]
        else:
            s = saids[id(e)]
            if s.days_to:
                days = s.days_from
            text = ", ".join(_changes(e, s, plan, warnings))
            if not text:
                text = "Amended – no detail in the report"
                warnings.append(f"{e.tid} {days} {hhmm(e.time)} is amended, but the report says nothing about "
                                "how: check it in Attune.")
        if e.kind in ("Additional", "Cancelled") and any(not i.startswith("Bid / Offer Status") for _a, i in e.items):
            warnings.append(f"{e.tid} {days} {hhmm(e.time)} is {e.kind.lower()}, and the report lists changes to it "
                            "as well, which the sheet does not show: check them in the report.")
        dayset = days_of(days) or e.dayset
        if not dayset:
            warnings.append(f"{e.tid} {days} {hhmm(e.time)}: its days ({days}) could not be read, so it is on the SX "
                            "tab only. Check which tabs it belongs on.")
        for item in saids[id(e)].unread if id(e) in saids else []:
            warnings.append(f"{e.tid} {days} {hhmm(e.time)}: its new start time could not be read, so Alteration has "
                            f"the report's own line ({item}). Check it in Attune.")
        out.append(Row(e.tid, days, e.time, short(e.origin), short(e.dest), text, sheets_of(dayset),
                       [e] + split_of.get(id(e), []) + merged_of.get(id(e), []), related=related))
    out.sort(key=lambda r: (r.tid, r.days, r.time))
    if plan is not None:
        for e in entries:
            if e.kind != "Cancelled" and plan.train(e) is None:
                warnings.append(f"{e.tid} {days_shown(e.days)} {hhmm(e.time)} is not in the VPT: check the VPT is "
                                "the same plan as the report.")
    return out


def unique(entries: Sequence[Entry], warnings: List[str]) -> List[Entry]:
    """The report's trains with any listed twice (word for word: a page printed twice) taken once."""
    seen: Set[tuple] = set()
    out: List[Entry] = []
    for e in entries:
        key = (e.kind, e.tid, e.days, e.time, e.origin, e.dest, tuple(e.items))
        if key in seen:
            warnings.append(f"{e.tid} {days_shown(e.days)} {hhmm(e.time)} is in the report twice, word for word: "
                            "it is on the sheet once.")
            continue
        seen.add(key)
        out.append(e)
    return out


# ------------------------------------------------------------------------------------------------------ merging
EVERY = {15 * 60: "Every 15 minutes", 20 * 60: "Every 20 minutes", 30 * 60: "Every 30 minutes",
         60 * 60: "Every hour", 120 * 60: "Every 2 hours"}
MERGE_LEAST = 3                    # trains in a standard-hour run before they are put on one row


def _mergeable(r: Row) -> bool:
    """A change the same for every train of a pattern (not a split, or one that names another train)."""
    return len(r.entries) == 1 and not r.alteration.startswith(("Day split", "Day merge", "Cancelled – replaced",
                                                                "Replaces"))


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
    """Why the VPT's train count and the sheet's row count differ, term by term (the terms add up), and which of the
    VPT's trains have no entry."""
    every = [t for ts in plan.plan.trains.values() for t in ts if t.calls]
    found: Dict[int, object] = {}
    for e in entries:
        t = plan.train(e)
        if t is not None:
            found[id(e)] = t
    union: Set[int] = set()
    splits = merges = fewer_split = fewer_merge = more = dup = day_merges = fewer_day = 0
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
            elif r.alteration.startswith("Day merge"):
                day_merges += 1
                fewer_day += len(ids) - 1
            else:
                splits += 1
                fewer_split += len(ids) - 1
    missing = [t for t in every if id(t) not in union]
    lines = [f"The VPT has {plural(len(every), 'train')} and the changes sheet {plural(len(rows), 'row')}."]
    if splits:
        lines.append(f"{plural(splits, 'day split')}: each puts the two parts the VPT has on one row "
                     f"({plural(fewer_split, 'row')} fewer).")
    if day_merges:
        lines.append(f"{plural(day_merges, 'day merge')}: each puts the trains the VPT still has for it on one row "
                     f"({plural(fewer_day, 'row')} fewer).")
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
OPERATOR_HEADING = "Operator"                     # the column added when asked for (after Other information)
OPERATOR_WIDTH = 18.0


def _cells(r: Row, operator: bool = False) -> List:
    from rstools.fsutil import clean_cell
    time = hhmm(r.time) + (f"-{hhmm(r.until)}" if r.until is not None else "")
    return [clean_cell(v) for v in (r.tid, r.days, time, r.origin, r.dest, r.alteration)] + [
        clean_cell(r.other) if r.other else None] + ([clean_cell(r.operator) or None] if operator else [])


def write(rows: Sequence[Row], path: str, operator: bool = False, about: Sequence[str] = ()) -> None:
    """The changes sheet; `about`: the lines of its Summary sheet (none: no Summary sheet)."""
    import openpyxl
    from openpyxl.styles import Alignment, Font
    from openpyxl.utils import get_column_letter
    from rstools.xlsave import save_workbook
    wb = openpyxl.Workbook()
    wb.remove(wb.active)
    plain, bold = Font(name="Calibri", size=11), Font(name="Calibri", size=11, bold=True)
    wrap = Alignment(wrap_text=True, vertical="top")
    heads = list(HEADINGS) + ([OPERATOR_HEADING] if operator else [])
    widths = WIDTHS + ((OPERATOR_WIDTH,) if operator else ())
    for title in SHEETS:
        ws = wb.create_sheet(title)
        ws.append(heads)
        for r in rows:
            if title in r.sheets:
                ws.append(_cells(r, operator))
        for i, width in enumerate(widths, 1):
            ws.column_dimensions[get_column_letter(i)].width = width
        ws.freeze_panes = "A2"
        for line in ws.iter_rows(min_row=1, max_row=ws.max_row, max_col=len(heads)):
            for cell in line:
                cell.font = bold if cell.row == 1 else plain
                cell.alignment = wrap
                cell.number_format = "@"
    if about:
        from rstools import made, summarysheet
        summarysheet.add(wb, "What was read", about)
        made.add(wb)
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
    want = {_norm(h): h for h in HEADINGS + (OPERATOR_HEADING,)}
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
    removable: List[str] = field(default_factory=list)  # tracker rows of trains back as the previous plan has them


def add_to_tracker(tracker: str, rows: Sequence[Row], out: str, operator: bool = False) -> Added:
    """A copy of the tracker with the rows added below the ones it has, on each day's tab. Nothing it has is
    changed, moved or removed: its rows, formatting, formulas and other tabs are kept as they are, and the copy is
    saved under a new name (the tracker itself is not touched). A row the tracker has word for word is not added
    twice. A train the tracker has already (on any tab, on any days) is noted with what its row there says, and a
    train back as the previous plan has it is noted with its rows there, which can come off: the tracker itself is
    never changed. `operator`: each row's operator in the tracker's Operator column, where it has one."""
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
    if not any("Alteration" in _heading_row(ws)[1] for ws in tabs.values()):
        raise TovrError(f"{os.path.basename(tracker)} is not a changes tracker: it has no {', '.join(SHEETS[:-1])} or "
                        f"{SHEETS[-1]} tab with the headings TID and Alteration (no TID heading in the first five "
                        "rows), so nothing was added to it.")
    model: Any = next(iter(tabs.values()), None)
    added = {t: 0 for t in SHEETS}
    already: List[str] = []
    notes: List[str] = []
    removable: List[str] = []
    by_tid: Dict[str, List[Tuple[str, int, str, str]]] = {}      # every tab's rows: TID -> (tab, row, days, words)
    for ws in tabs.values():
        head, cols = _heading_row(ws)
        if not head:
            continue
        for n in range(head + 1, _last_row(ws, cols["TID"]) + 1):
            tid = " ".join(str(ws.cell(n, cols["TID"]).value or "").split())
            if tid:
                by_tid.setdefault(tid.casefold(), []).append(
                    (ws.title, n, str(ws.cell(n, cols["Days run"]).value or "") if "Days run" in cols else "",
                     " ".join(str(ws.cell(n, cols["Alteration"]).value or "").split()) if "Alteration" in cols
                     else ""))
    told: Set[str] = set()
    for r in rows:                                       # (once a train, whichever tabs its rows are on)
        theirs = [x for tid in {r.tid} | set(r.related) for x in by_tid.get(tid.casefold(), [])]
        if r.as_before and theirs and r.tid not in told:
            told.add(r.tid)
            removable.append(f"{r.tid} {r.days} is back as the previous plan has it ({r.before}): its "
                             + ", ".join(f"{tab} row {n}" for tab, n, _d, _w in theirs)
                             + " on the tracker can come off, and this report's row with them.")
    no_operator = False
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
            theirs = by_tid.get(r.tid.casefold(), [])
            if theirs and not r.as_before:
                tab, n, days, words = theirs[-1]
                notes.append(f"{r.tid} {r.days} is on the tracker already ({tab} row {n}, {days or 'no days'}: "
                             f"{words[:120] or 'no alteration'}). This report's change was added as well: check "
                             "whether the earlier row still says what NR need, as this is a second change to it.")
            row += 1
            while not _free(ws, row, cols.values()):
                row += 1
            if operator and OPERATOR_HEADING not in cols:
                no_operator = True
            for heading, value in zip(HEADINGS + (OPERATOR_HEADING,), _cells(r, operator)):
                col = cols.get(heading)
                if col is None:
                    continue
                cell = ws.cell(row, col)
                if style_row:
                    cell._style = copy(ws.cell(style_row, col)._style)
                cell.value = value
            added[title] += 1
    if no_operator:
        notes.append("The tracker has no Operator column, so the operators were not added: add the heading "
                     "Operator to its tabs to have them filled in next time.")
    save_workbook(wb, out, trim="")
    return Added(out, added, already, notes, removable)


# ------------------------------------------------------------------------------------------------------ operators
def operators_from(records) -> Dict[str, Set[str]]:
    """xml_operators from an Attune XML's records (rstools.attune_xml.records), read once with its plan."""
    from rstools import attune_xml
    from rstools.trackmap.operators import operator_of
    out: Dict[str, Set[str]] = {}
    for kind, rec in records:
        if kind == "train":
            assert isinstance(rec, attune_xml.RawTrain)
            out.setdefault(rec.attrib.get("id", "").strip().upper(), set())
        elif kind == "diagram":
            assert isinstance(rec, attune_xml.RawDiagram)
            for m in rec.moves:
                tid = m.train.strip().upper()
                if tid:
                    op = operator_of(rec.fleet, rec.key, tid[:4])
                    got = out.setdefault(tid, set())
                    if op:
                        got.add(op)
    out.pop("", None)
    return out


def operators_of(r: Row, ops: Dict[str, Set[str]]) -> Set[str]:
    """A row's operators: its trains', else (a cancelled train is not in the new plan) the trains it names."""
    got = set().union(*(ops.get(e.tid, set()) for e in r.entries))
    return got or set().union(*(ops.get(t, set()) for t in r.related))


@dataclass
class Kept:
    rows: List[Row]
    left_out: List[Row]                                 # another operator's
    unknown: List[Row]                                  # no operator found: kept


def keep_operators(rows: Sequence[Row], ops: Dict[str, Set[str]], wanted: Sequence[str]) -> Kept:
    """The rows of the operators wanted; a row whose operator is not known is kept (and listed)."""
    keep, left, unknown = [], [], []
    for r in rows:
        got = operators_of(r, ops)
        if not got:
            unknown.append(r)
            keep.append(r)
        elif got & set(wanted):
            keep.append(r)
        else:
            left.append(r)
    return Kept(keep, left, unknown)


# ------------------------------------------------------------------------------------------------------ trains to check
TID_IN = re.compile(r"(?<![A-Z0-9])(\d[A-Z]\d\d)([A-Z]{2})?(?![A-Z0-9])")


def train_ids(path: str) -> List[str]:
    """The trains of a list the planner made (an Excel workbook, a CSV or text file, or a VPT of the trains chosen
    in Attune): every TID ('1F63BT') or headcode ('1F63') in it, in order, each once."""
    ext = os.path.splitext(path)[1].lower()
    found: List[str] = []
    if ext == ".vpt":
        from .prints import PrintError
        from .vpt import read_plan
        try:
            return sorted(read_plan(path).trains)
        except PrintError as exc:
            raise TovrError(str(exc)) from None
    if ext in (".xlsx", ".xlsm"):
        from cwn_compare.loader import LoadError, load_any
        try:
            wb = load_any(path, read_only=True)
        except LoadError as exc:
            raise TovrError(str(exc)) from None
        try:
            for ws in wb.worksheets:
                for line in ws.iter_rows(values_only=True):
                    for v in line:
                        if isinstance(v, str):
                            found += ["".join(m.groups("")) for m in TID_IN.finditer(v.upper())]
        finally:
            wb.close()
    else:
        from rstools import limits
        try:
            limits.check_size(path, "CSV_MAX_BYTES")
            with open(path, encoding="utf-8-sig", errors="replace") as fh:
                text = fh.read()
        except OSError as exc:
            raise TovrError(f"'{os.path.basename(path)}' could not be read ({because(exc)}).") from None
        found = ["".join(m.groups("")) for m in TID_IN.finditer(text.upper())]
    return list(dict.fromkeys(found))


def _has(tid: str, have: Set[str]) -> bool:
    """A TID in a set of them; a headcode alone ('1F63') matches any TID it starts."""
    return tid in have or (len(tid) == 4 and any(t.startswith(tid) for t in have))


def check_trains(wanted: Sequence[str], rows: Sequence[Row], every: Sequence[Row],
                 attune: Optional[Set[str]]) -> List[str]:
    """The trains of the planner's list missing from the sheet (`rows`; `every` before the operator filter), and
    those missing from Attune (the XML's or VPT's trains; None when neither was given). A train the sheet shows
    as cancelled is expected to be gone from Attune."""
    on = {e.tid for r in rows for e in r.entries}
    before = {e.tid for r in every for e in r.entries}
    gone = {e.tid for r in every for e in r.entries if e.kind == "Cancelled"}
    lines: List[str] = []
    for tid in wanted:
        if not _has(tid, on):
            why = ("the operator filter left it out" if _has(tid, before) else "the changes report does not list it")
            lines.append(f"Not on the changes sheet: {tid} ({why}).")
        if attune is not None and not _has(tid, attune) and not _has(tid, gone):
            lines.append(f"Not in Attune: {tid} is in the list but not in the plan's XML or VPT.")
    head = f"{plural(len(wanted), 'train')} in the list to check"
    if not lines:
        lines.append(f"{head}: every one is on the changes sheet" + (" and in Attune." if attune is not None else
                                                                     "."))
    else:
        lines.insert(0, f"{head}: {plural(sum(x.startswith('Not on') for x in lines), 'train')} not on the sheet"
                     + (f", {plural(sum(x.startswith('Not in Attune') for x in lines), 'train')} not in Attune"
                        if attune is not None else "") + ".")
    return lines


# ------------------------------------------------------------------------------------------------------ previous plan
#   (the shared reader, rstools.stationbook.read_plan: Attune XML and VPT, Attune single train prints, Network Rail
#   CIF)


@dataclass
class Plans:
    """A plan read from one or more files (each through rstools.stationbook.read_plan), the trains of the first
    file that has a train used first, and the operators its Attune XML gives."""
    plans: List[Any] = field(default_factory=list)
    names: Dict[str, str] = field(default_factory=dict)            # TIPLOC -> name
    operators: Dict[str, Set[str]] = field(default_factory=dict)
    files: List[str] = field(default_factory=list)

    @property
    def tids(self) -> Set[str]:
        return {t for p in self.plans for t in p.trains}


def read_plans(paths: Sequence[str], log: Log = lambda _m: None) -> Plans:
    """Each file's trains; a VPT is read first where there is one (it has the lines), then the XML, the CIF and
    the prints."""
    import xml.etree.ElementTree as ET
    from rstools import attune_xml
    from rstools.stationbook import StationBookError, plan_from_records, read_plan
    order = {".vpt": 0, ".xml": 1, ".cif": 2, ".mca": 2}
    out = Plans()
    for path in sorted(paths, key=lambda p: order.get(os.path.splitext(p)[1].lower(), 3)):
        records: list = []
        try:
            if path.lower().endswith(".xml"):
                try:
                    records = list(attune_xml.records(path))
                except ET.ParseError as exc:
                    raise TovrError(f"'{os.path.basename(path)}' could not be read as an Attune XML ({because(exc)})."
                                    ) from None
                for tid, ops in operators_from(records).items():
                    out.operators.setdefault(tid, set()).update(ops)
                try:
                    plan = plan_from_records(path, records)
                except StationBookError:              # (units only: its operators are still used)
                    log(f"Read the operators of {plural(len(out.operators), 'train')} from {os.path.basename(path)}"
                        " (it has no trains' times)")
                    out.files.append(path)
                    continue
            else:
                plan = read_plan(path)
        except (StationBookError, OSError) as exc:
            raise TovrError(f"'{os.path.basename(path)}' could not be read as a plan ({because(exc)}).") from None
        except Exception as exc:                      # each reader's own errors, in plain words
            from .prints import PrintError
            if isinstance(exc, PrintError):
                raise TovrError(str(exc)) from None
            raise
        out.plans.append(plan)
        out.files.append(path)
        for code, name in plan.locations.items():
            out.names.setdefault(code, name)
        log(f"Read {plural(sum(len(v) for v in plan.trains.values()), 'train')} from {os.path.basename(path)}")
    return out


def _first(t) -> Optional[int]:
    c = t.calls[0]
    return c.dep if c.dep is not None else c.arr


def _apart(a: int, b: int) -> int:
    """Seconds between two times of day (either side of midnight)."""
    d = (a - b) % 86400
    return min(d, 86400 - d)


def find_train(plans: Plans, tid: str, days: Set[int], start: Optional[int]):
    """A train of the plan by TID (a CIF has only the headcode), on any of `days`, the nearest `start` first."""
    return find_with_kind(plans, tid, days, start)[0]


def find_with_kind(plans: Plans, tid: str, days: Set[int], start: Optional[int]) -> Tuple[Any, str]:
    """find_train, with the kind of file it came from ('.vpt', '.xml', '.cif'...)."""
    for plan in plans.plans:
        got = [t for t in plan.trains.get(tid, []) or plan.trains.get(tid[:4], [])
               if t.calls and (not days or set(t.days) & days)]
        if got:
            if start is not None:
                got.sort(key=lambda t: _apart(_first(t) or 0, start))
            ext = os.path.splitext(plan.path)[1].lower()
            return got[0], {".mca": ".cif", ".docx": ".pdf", ".docm": ".pdf"}.get(ext, ext)
    return None, ""


def differences(now, old, names: Dict[str, str], kinds: bool = True) -> List[str]:
    """How train `now` differs from `old` (the same train in the previous plan): its days, a call or time, a
    platform or a line. None: the same. Only what both files give is compared, and never so loosely that a
    change is missed: a pass one file leaves out counts as a difference. `kinds`: whether a passenger stop and
    another call are told apart (only between files of one type: a VPT and an XML of the same plan mark about a
    sixth of their trains' stops differently)."""
    from .vpt import days_text
    out: List[str] = []
    if set(now.days) != set(old.days):
        out.append(f"days (it ran {days_shown(days_text(frozenset(old.days)))})")

    def t(x: Optional[int]) -> Optional[int]:
        return None if x is None else x % 86400

    def same_call(c, d) -> bool:
        """The same place, time and kind of call. A time one file leaves out (an arrival at a pass or at the
        start: the VPT gives one, the XML not) is not a difference; a time both give that differs is."""
        if c.loc != d.loc or (kinds and c.passenger != d.passenger):
            return False
        if t(c.dep if c.dep is not None else c.arr) != t(d.dep if d.dep is not None else d.arr):
            return False
        return c.arr is None or d.arr is None or t(c.arr) == t(d.arr)
    if len(now.calls) != len(old.calls) or not all(same_call(c, d) for c, d in zip(now.calls, old.calls)):
        a, b = now.calls, old.calls
        at = next((c.loc for c, d in zip(a, b) if not same_call(c, d)), None)
        if at is None:                               # (one has more calls: the first it has that the other lacks)
            at = (a[len(b)] if len(a) > len(b) else b[len(a)]).loc
        out.append(f"calls or times at {short(names.get(at, at))}")
    else:
        for c, d in zip(now.calls, old.calls):
            if c.plat and d.plat and c.plat != d.plat:
                out.append(f"platform at {short(names.get(c.loc, c.loc))}")
                break
        if now.lines and old.lines and now.lines != old.lines:
            out.append("lines")
    return out


def compare_before(rows: Sequence[Row], now: Plans, old: Plans) -> None:
    """Each row against the previous plan (the one Network Rail already have): a train now just as it was there
    (changed and changed back), or one cancelled that was never in it (added since), needs nothing telling NR, so
    its rows can come off the tracker. Sets each row's `before` and `as_before`; a day split, a standard-hour row
    and a train not found in either plan are left blank."""
    for r in rows:
        if r.until is not None or r.alteration.startswith("Day split"):
            continue
        live = [e for e in r.entries if e.kind != "Cancelled"]
        if not live:
            e = r.entries[0]
            if find_train(old, e.tid, e.dayset, e.time) is None and old.plans:
                r.before, r.as_before = "not in the previous plan: added since, and now cancelled", True
            else:
                r.before = "in the previous plan"
            continue
        e = live[0]
        t, kind = find_with_kind(now, e.tid, days_of(r.days) or e.dayset, e.time)
        if t is None:
            continue
        was, kind_was = find_with_kind(old, e.tid, set(t.days), _first(t))
        if was is None:
            r.before = "not in the previous plan"
            continue
        diffs = differences(t, was, {**old.names, **now.names}, kind == kind_was)
        if diffs:
            r.before = "differs from the previous plan: " + ", ".join(diffs)
        else:
            r.before, r.as_before = "the same as the previous plan", True


# ------------------------------------------------------------------------------------------------------ notes kept
NOTES_FILE = "changes_notes.json"      # the review table's notes and edits, by report (in the settings folder)
NOTES_KEPT = 40                        # reports kept, the latest last


def notes_path() -> str:
    from rstools.branding import settings_dir
    return os.path.join(settings_dir(), NOTES_FILE)


def _report_id(report: str) -> str:
    return os.path.normcase(os.path.abspath(report))


def _all_notes() -> Dict[str, Any]:
    from rstools.fsutil import read_json
    try:
        got = read_json(notes_path(), "SETTINGS_MAX_BYTES")
    except (OSError, ValueError):
        return {}
    return got if isinstance(got, dict) else {}


def load_review(report: str) -> Dict[str, Dict[str, Any]]:
    """The notes, edited alterations and rows left off kept for this report: row_key -> {'note', 'alteration',
    'leave'} (what is missing or not valid is left out)."""
    rows = _all_notes().get(_report_id(report), {})
    out: Dict[str, Dict[str, Any]] = {}
    if isinstance(rows, dict):
        for key, v in rows.items():
            if isinstance(key, str) and isinstance(v, dict):
                out[key] = {"note": v.get("note", "") if isinstance(v.get("note"), str) else "",
                            "alteration": v.get("alteration", "") if isinstance(v.get("alteration"), str) else "",
                            "leave": v.get("leave") is True}
    return out


def save_review(report: str, review: Dict[str, Dict[str, Any]]) -> bool:
    """Keep this report's notes, edits and rows left off (only rows with any), the latest NOTES_KEPT reports."""
    from rstools.fsutil import write_json
    data = _all_notes()
    rid = _report_id(report)
    data.pop(rid, None)
    kept = {k: {"note": str(v.get("note", "")), "alteration": str(v.get("alteration", "")),
                "leave": bool(v.get("leave"))}
            for k, v in review.items() if v.get("note") or v.get("alteration") or v.get("leave")}
    if kept:
        data[rid] = kept
    data = dict(list(data.items())[-NOTES_KEPT:])
    return write_json(notes_path(), data)


def apply_review(rows: Sequence[Row], other: str, notes: Dict[str, str], edits: Dict[str, str],
                 leave: Sequence[str]) -> List[Row]:
    """The planner's choices from the review table: each row's Other information (the tag, then its note), its
    alteration as edited, and the rows left off the sheet taken out."""
    gone = set(leave)
    out: List[Row] = []
    for r in rows:
        key = row_key(r)                          # (before an edit: the key is TID, days and time)
        if key in gone:
            continue
        r.other = other_of(other, notes.get(key, ""))
        edited = " ".join(str(edits.get(key, "")).split())
        if edited:
            r.alteration = edited
        out.append(r)
    return out


# ------------------------------------------------------------------------------------------------------ the run
def default_stem(report: str, tracker: str = "") -> str:
    if tracker:
        return f"{os.path.splitext(os.path.basename(tracker))[0]} – updated"
    return f"{os.path.splitext(os.path.basename(report))[0]} – Changes sheet"


def row_key(r: Row) -> str:
    """A row's name for its note (the review table in the window): TID, days and time as the sheet shows them."""
    return f"{r.tid} {r.days} {_cells(r)[2]}"


def other_of(tag: str, note: str) -> str:
    """Other information: the planner's tag for every row, then the row's own note."""
    parts = [" ".join(tag.split()), " ".join(note.split())]
    return " – ".join(p for p in parts if p)


@dataclass
class Prepared:
    """The report read and made into rows, before saving (the window shows them for notes)."""
    rows: List[Row]
    every: List[Row]                                    # before the operator filter
    entries: List[Entry]
    warnings: List[str]
    checked: List[str]                                  # the VPT check
    trains: List[str]                                   # the check of the planner's list of trains
    plan: Optional[Plan] = None
    left_out: int = 0                                   # rows of other operators
    before: List[str] = field(default_factory=list)     # the check against the previous plan

    def log_lines(self, vpt_check: bool = False) -> Tuple[List[str], int]:
        """What the run logs, each line starting Warning: or Note: (the window and the command line alike), and
        how many are warnings. `vpt_check`: the VPT check's lines too (the saved run lists them; the window shows
        them in its review table)."""
        lines = ["Warning: " + w for w in self.warnings]
        if vpt_check:
            lines += [("Warning: " if x.startswith("No entry") else "Note: ") + x for x in self.checked]
        lines += [("Warning: " if x.startswith("Not ") else "Note: ") + x for x in self.trains]
        lines += ["Note: " + x for x in self.before]
        return lines, sum(x.startswith("Warning: ") for x in lines)


def prepare(report: str, vpt: str = "", log: Log = lambda _m: None, progress: Progress = lambda _f, _m: None,
            merge: bool = False, xml: str = "", operators: Sequence[str] = (), trains: str = "",
            previous: Sequence[str] = ()) -> Prepared:
    """Read the changes report (and the VPT, the XML, the list of trains to check and the previous plan's files,
    each if given) and make the sheet's rows. `operators`: with the XML, only these operators' rows are kept (none:
    every row). `previous`: the plan Network Rail already have (XML, VPT, prints or CIF), to find trains changed
    back to it."""
    progress(0.05, "Reading the changes report...")
    lines = read_lines(report)
    warnings: List[str] = []
    gaps = missing_pages(lines)
    if gaps:
        warnings.append(f"The report's {'page' if len(gaps) == 1 else 'pages'} "
                        f"{', '.join(map(str, gaps))} {'is' if len(gaps) == 1 else 'are'} not in the PDF: print it "
                        "to PDF again, as its trains are missing from the sheet.")
    unread: List[str] = []
    entries = unique(parse(lines, unread), warnings)
    for line in unread:
        warnings.append(f"This line looks like a train's but could not be read, so its changes may be under the "
                        f"train above it: {line[:150]}")
    if not entries:
        raise TovrError(f"No Amended, Additional or Cancelled trains were found in '{os.path.basename(report)}'. "
                        "Choose Attune's changes report, printed to PDF.")
    log(f"Read {plural(len(entries), 'train')} from {os.path.basename(report)}")
    plan = None
    if vpt:
        progress(0.3, "Reading the VPT...")
        from .prints import PrintError
        try:
            plan = Plan(vpt)
        except PrintError as exc:
            raise TovrError(str(exc)) from None
        log(f"Read {plural(sum(len(v) for v in plan.plan.trains.values()), 'train')} from {os.path.basename(vpt)}")
    ops: Optional[Dict[str, Set[str]]] = None
    now = Plans()
    if plan is not None:
        now.plans.append(plan.plan)
        now.names.update(plan.plan.locations)
    if xml:
        progress(0.45, "Reading the XML...")
        got_xml = read_plans([xml], log)
        ops = got_xml.operators
        now.plans += got_xml.plans
        for code, place in got_xml.names.items():
            now.names.setdefault(code, place)
    old: Optional[Plans] = None
    if previous:
        progress(0.55, "Reading the previous plan...")
        old = read_plans(previous, log)
        if ops is not None:
            for tid, got in old.operators.items():              # (a cancelled train's, from the plan it was in)
                if not ops.get(tid):
                    ops[tid] = set(got)
    progress(0.7, "Writing the changes...")
    rows = rows_of(entries, plan, warnings)
    if merge:
        before = len(rows)
        rows = merge_hours(rows)
        if before != len(rows):
            log(f"Standard-hour changes merged: {plural(before, 'row')} became {plural(len(rows), 'row')}.")
    if ops is not None:
        for r in rows:
            r.operator = ", ".join(o for o in OPERATORS if o in operators_of(r, ops))
    against: List[str] = []
    if old is not None:
        if not now.plans:
            warnings.append("The previous plan was not compared: add the VPT or XML of the plan now as well.")
        else:
            compare_before(rows, now, old)
            back = [r for r in rows if r.as_before]
            against.append(f"Against the previous plan: {plural(len(back), 'row')} back as NR already have "
                          f"{'it' if len(back) == 1 else 'them'}"
                          + (", so nothing need be sent for " + ("it" if len(back) == 1 else "them") if back else "")
                          + ".")
            against += [f"{r.tid} {r.days} {hhmm(r.time)}: {r.before}." for r in back]
    every = list(rows)
    left_out = 0
    if ops is not None and operators and set(operators) != set(OPERATORS):
        kept = keep_operators(rows, ops, operators)
        rows, left_out = kept.rows, len(kept.left_out)
        log(f"Operators kept: {', '.join(o for o in OPERATORS if o in operators)}. {plural(left_out, 'row')} of "
            "other operators left out.")
        for r in kept.unknown:
            log(f"Note: {r.tid} {r.days} {hhmm(r.time)}: its operator is not in the XML, so it was kept.")
    checked = coverage(rows, plan, entries) if plan is not None else []
    check: List[str] = []
    if trains:
        progress(0.85, "Checking the list of trains...")
        wanted = train_ids(trains)
        if not wanted:
            raise TovrError(f"No TIDs or headcodes were found in '{os.path.basename(trains)}'. Choose a list of "
                            "the trains (Excel, CSV or text), or a VPT of them from Attune.")
        attune: Optional[Set[str]] = None
        if ops is not None or plan is not None:
            attune = set(ops or ()) | (set(plan.plan.trains) if plan is not None else set())
        check = check_trains(wanted, rows, every, attune)
    return Prepared(rows, every, entries, warnings, checked, check, plan, left_out, against)


def run(report: str, vpt: str = "", out_dir: str = "", name: str = "", log: Log = lambda _m: None,
        progress: Progress = lambda _f, _m: None, tracker: str = "", merge: bool = False,
        other: str = "", xml: str = "", operators: Sequence[str] = (), notes: Optional[Dict[str, str]] = None,
        trains: str = "", previous: Sequence[str] = (), operator_column: bool = False,
        edits: Optional[Dict[str, str]] = None, leave: Sequence[str] = ()) -> Result:
    """Make a changes sheet from Attune's changes report (and the plan's VPT, for more detail and to check every one
    of its trains has an entry), or add the changes to a copy of an existing tracker. `merge`: trains with the same
    change at a standard interval on one row. `other`: the planner's own tag, put in every row's Other information
    (a bid's name, a reason: e.g. Bid 5 or Signaller request); `notes`: a note of the planner's for some rows
    (row_key -> words), after the tag; `edits`: an alteration reworded (row_key -> words); `leave`: rows left off
    (row_keys). `xml` and `operators`: only these operators' trains; `operator_column`: an Operator column (the
    XML's operators). `trains`: a list of the trains meant to change, each checked for a row and for a place in
    Attune. `previous`: the previous plan's files (prepare)."""
    from rstools import naming
    from rstools.fsutil import output_folder, save_output, unique_stem
    if operator_column and not xml:
        raise TovrError("The Operator column needs the plan's Attune XML, which tells each train's operator.")
    got_rows = prepare(report, vpt, log, progress, merge, xml, operators, trains, previous)
    warnings, checked = got_rows.warnings, got_rows.checked
    before_left = len(got_rows.rows)
    rows = apply_review(got_rows.rows, other, notes or {}, edits or {}, leave)
    if len(rows) != before_left:
        log(f"Note: {plural(before_left - len(rows), 'row')} left off the sheet, as chosen.")
    for line in got_rows.log_lines(vpt_check=True)[0]:
        log(line)
    progress(0.9, "Saving...")
    folder = output_folder(out_dir)
    stem = unique_stem(folder, naming.clip(naming.output_stem(name) or default_stem(report, tracker)))
    out = os.path.join(folder, stem + ".xlsx")
    tabs = {t: sum(t in r.sheets for r in rows) for t in SHEETS}
    kinds = kinds_text(rows)
    if tracker:
        got: List[Added] = []
        save_output(lambda: got.append(add_to_tracker(tracker, rows, out, operator_column)), out, TovrError)
        a = got[0]
        for line in a.notes:
            log("Note: " + line)
        for line in a.removable:
            log("Can come off the tracker: " + line)
        for line in a.already:
            log("Already on the tracker, not added again: " + line)
        summary = (f"{plural(sum(a.added.values()), 'row')} added to the tracker ("
                   + ", ".join(f"{n} {t}" for t, n in a.added.items() if n) + ")"
                   + (f": {kinds}" if kinds else "") + ". Nothing already on it was changed or removed.")
        if a.already:
            summary += f" {plural(len(a.already), 'row')} {'was' if len(a.already) == 1 else 'were'} on it already."
        if a.removable:
            summary += (f" {plural(len(a.removable), 'train')} {'is' if len(a.removable) == 1 else 'are'} back as "
                        "NR already have them: their rows can come off (each is listed under Details).")
    else:
        summary = (f"{plural(len(rows), 'row')} on the changes sheet ("
                   + ", ".join(f"{n} {t}" for t, n in tabs.items() if n) + ")" + (f": {kinds}" if kinds else "") + ".")
        about = [f"Changes report: {os.path.basename(report)}."]
        about += [f"{what}: {', '.join(os.path.basename(p) for p in paths)}." for what, paths in (
            ("The plan's VPT", [vpt] if vpt else []), ("The plan's Attune XML", [xml] if xml else []),
            ("The previous plan", list(previous)), ("Trains meant to change", [trains] if trains else [])) if paths]
        if got_rows.left_out:                     # (operators are told apart by the XML alone)
            about += [f"Operators: {', '.join(operators)} only ({plural(got_rows.left_out, 'row')} of other "
                      "operators left out)."]
        about += [f"Tag in every row's Other information: {other}." if other else ""]
        about += ["Found: " + summary] + list(checked)
        save_output(lambda: write(rows, out, operator_column, about), out, TovrError)
    log(f"Saved: {out}")
    if got_rows.left_out:
        summary += f" {plural(got_rows.left_out, 'row')} of other operators left out."
    if checked:
        summary += " " + " ".join(line for line in checked if not line.startswith("No entry"))
    elif any(w.endswith("the same plan as the report.") for w in warnings):
        summary += (f" {plural(sum(w.endswith('the same plan as the report.') for w in warnings), 'train')} not "
                    "found in the VPT.")
    if got_rows.trains:
        summary += " " + got_rows.trains[0]
    if got_rows.before:
        summary += " " + got_rows.before[0]
    return Result(out, summary, rows, warnings, checked + got_rows.trains)


def kinds_text(rows: Sequence[Row]) -> str:
    """The kinds of row on the sheet, counted ('2 day splits, 1 day merge, 1 cancelled')."""
    return nonzero([(sum(r.alteration.startswith("Day split") for r in rows), lambda n: "day split" + "s" * (n != 1)),
                    (sum(r.alteration.startswith("Day merge") for r in rows), lambda n: "day merge" + "s" * (n != 1)),
                    (sum(r.until is not None for r in rows), lambda n: "standard-hour row" + "s" * (n != 1)),
                    (sum(r.alteration in ("Additional",) or r.alteration.startswith("Replaces") for r in rows),
                     "additional"),
                    (sum(r.alteration.startswith("Cancelled") for r in rows), "cancelled")])
