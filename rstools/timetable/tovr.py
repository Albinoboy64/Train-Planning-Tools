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
'Cancelled - replaced by 2S97BV', 'Day split: MO and MSX. MO Victoria platform 14'.

A train split into two is shown by Attune as one Amended train (its days cut down) and one Additional train with the
same TID on the rest of the days. Both become one row under the days the train ran before, saying how it was split.

With the plan's VPT beside it, the trains are found in the VPT: a retime with no stop after it is worded as the
arrival it moves ('Retimed arrival at Victoria'), the two parts of a split are compared stop by stop, and a train the
VPT does not have is reported (the VPT may be from another plan)."""
from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from typing import Callable, Dict, List, Optional, Sequence, Set, Tuple

from rstools import days as daycodes
from rstools.naming import nonzero, plural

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


@dataclass
class Result:
    path: str
    summary: str
    rows: List[Row]
    warnings: List[str]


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
    """'05:43', '23+33:00', '22:01:30' -> seconds from midnight."""
    m = re.match(r"(\d\d)[:+](\d\d)(?::(\d\d))?", text)
    if not m:
        raise ValueError(text)
    return int(m.group(1)) * 3600 + int(m.group(2)) * 60 + int(m.group(3) or 0)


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
            text = f"Cancelled - replaced by {new.tid}" if new else "Cancelled"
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
        out.append(Row(e.tid, days, e.time, short(e.origin), short(e.dest), text, sheets_of(dayset)))
    out.sort(key=lambda r: (r.tid, r.days, r.time))
    if plan is not None:
        for e in entries:
            if e.kind != "Cancelled" and plan.train(e) is None:
                warnings.append(f"{e.tid} {days_shown(e.days)} {hhmm(e.time)} is not in the VPT: check the VPT is "
                                "the same plan as the report.")
    return out


# ------------------------------------------------------------------------------------------------------ the file
def write(rows: Sequence[Row], path: str) -> None:
    import openpyxl
    from openpyxl.styles import Alignment, Font
    from openpyxl.utils import get_column_letter
    from rstools.fsutil import clean_cell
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
                ws.append([clean_cell(v) for v in (r.tid, r.days, hhmm(r.time), r.origin, r.dest, r.alteration)]
                          + [None])
        for i, width in enumerate(WIDTHS, 1):
            ws.column_dimensions[get_column_letter(i)].width = width
        ws.freeze_panes = "A2"
        for line in ws.iter_rows(min_row=1, max_row=ws.max_row, max_col=len(HEADINGS)):
            for cell in line:
                cell.font = bold if cell.row == 1 else plain
                cell.alignment = wrap
                cell.number_format = "@"
    save_workbook(wb, path)


def default_stem(report: str) -> str:
    return f"{os.path.splitext(os.path.basename(report))[0]} - TOVR"


def run(report: str, vpt: str = "", out_dir: str = "", name: str = "", log: Log = lambda _m: None,
        progress: Progress = lambda _f, _m: None) -> Result:
    """Make a TOVR sheet from Attune's changes report (and the plan's VPT, for more detail)."""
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
    progress(0.7, "Writing the TOVR...")
    warnings: List[str] = []
    rows = rows_of(entries, plan, warnings)
    for w in warnings:
        log("WARNING: " + w)
    folder = output_folder(out_dir)
    stem = unique_stem(folder, naming.clip(naming.output_stem(name) or default_stem(report)))
    out = os.path.join(folder, stem + ".xlsx")
    save_output(lambda: write(rows, out), out, TovrError)
    log(f"Saved: {out}")
    tabs = {t: sum(t in r.sheets for r in rows) for t in SHEETS}
    kinds = nonzero([(sum(r.alteration.startswith("Day split") for r in rows), lambda n: "day split" + "s" * (n != 1)),
                     (sum(r.alteration in ("Additional",) or r.alteration.startswith("Replaces") for r in rows),
                      "additional"),
                     (sum(r.alteration.startswith("Cancelled") for r in rows), "cancelled")])
    summary = (f"{plural(len(rows), 'train')} on the TOVR ("
               + ", ".join(f"{n} {t}" for t, n in tabs.items() if n) + ")" + (f": {kinds}" if kinds else "") + ".")
    if warnings:
        summary += f" {plural(len(warnings), 'train')} not found in the VPT."
    return Result(out, summary, rows, warnings)
