"""TRENT's crew diagram prints, saved as Word (.docx): SNGX drivers' and on-board staff's, and TLGN drivers' (with
links, cars, unit diagrams and miles). Each line of a print is a paragraph whose columns are separated by tabs; the
number of tabs before the first column varies from line to line, so a line is read from its place column (the
'Train Working' column): unlabelled lines have it where the turn's Off line puts it, labelled lines (On, Off, Hrs,
Days, From, To, Miles) a fixed number of columns after their label. Real prints are for internal use only: read on
the planner's PC, never shipped; the tests use made-up prints."""
from __future__ import annotations

import datetime
import os
import re
import xml.etree.ElementTree as ET
import zipfile
from dataclasses import dataclass, field
from typing import Dict, Iterator, List, Optional, Sequence, Tuple

from rstools import clock, days

W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"

SNGX, TLGN = "SNGX", "TLGN"
# the place column's offset from a line's label column, and its neighbours' offsets from the place column
PLACE_AFTER_LABEL = {SNGX: 4, TLGN: 3}
COLUMNS = {SNGX: {"unit": -2, "act": -1, "arr": 1, "dep": 2, "train": 3},
           TLGN: {"act": -1, "arr": 1, "dep": 2, "train": 3, "route": 4, "diagram": 5, "refs": 6, "unit": 8}}
LABELS = ("On", "Off", "Hrs", "Days", "From", "To", "Miles")
BREAKS = ("PNB", "TEB", "CEB", "NB")                       # breaks: (start - end) in the place column, or none
RELIEFS = {"RELD": "relieved", "REL": "relieves"}          # TLGN: 'RELD by PED 704 at 07.45' / 'REL PED 704 at 08.57½'
CHOICES = ("Either", "Or", "Then")                        # SNGX: one of these stretches is worked, then the rest
GRADES = ("DVR", "OBS", "CNDR", "ASST", "GRD", "TM")       # the line under a turn's heading

_HEAD = re.compile(r"^(LTP|STP|VAR|SHORT\s*TERM)\s+(\S+)\s+(\S+)$")
_TIME = re.compile(r"^(\()?(\d\d)([.+])(\d\d)(½)?(\))?$")
_SPAN = re.compile(r"^\((\d\d[.+]\d\d½?)\s*-\s*(\d\d[.+]\d\d½?)\)$")
_RELIEF = re.compile(r"^(?:by\s+)?(\S+)\s+(\S+)\s+at\s+(\S+)$")
_DATE = re.compile(r"^(\d\d)/(\d\d)/(\d{4})$")


class PrintError(Exception):
    """A file that is not a crew diagram print TRENT saved as Word."""


@dataclass
class Time:
    secs: int                   # seconds after midnight, continued past 24:00 within a version
    ecs: bool = False           # written with '+' (an empty move's time)
    info: bool = False          # written in brackets: for information (when the unit's next train leaves), no time
                                # of the crew's own


@dataclass
class Step:
    """One line of a version's work: a train worked, travelled on, an activity at a place."""
    place: str
    act: str = ""               # activity code as TRENT writes it (PP, PASS, TAXI, IMM...); '' for a train worked
    unit: str = ""              # SNGX: the unit type ('387'); TLGN: the traction ('700')
    arr: Optional[Time] = None
    dep: Optional[Time] = None
    train: str = ""             # headcode
    route: str = ""             # TLGN: the route ('Catf Swan')
    diagram: str = ""           # TLGN: the unit diagram numbers ('435', '323/314')
    refs: str = ""              # TLGN: the Refs column (another operator's train: 'SE')
    days: str = ""              # a day code that limits this line ('FO')
    extra: Tuple[Tuple[int, str], ...] = ()    # other columns: (offset from the place column, text)

    @property
    def code(self) -> str:
        """The activity to decide by: real prints have DP*, AP* (see a note) and `RA (mistyped). `act` is as typed."""
        return self.act.strip("*`' ")


@dataclass
class Break:
    kind: str                   # PNB, TEB, CEB, NB
    start: Optional[int] = None
    end: Optional[int] = None
    days: str = field(default="", repr=False)   # a day code that limits it ('SO'): as a line's own, no crew work, so
                                                # left out of the texts versions are compared by (repr)


@dataclass
class Relief:
    kind: str                   # 'relieved' (RELD: relieved by) or 'relieves' (REL)
    depot: str
    turn: str
    at: Optional[int] = None    # seconds after midnight, continued past 24:00 as the turn's times are


@dataclass
class Version:
    """One version of a turn: its days and dates, and its work."""
    plan: str                   # LTP / STP
    depot: str                  # the depot's three-letter code ('BHD')
    turn: str
    link: str = ""              # the link within the depot, written after its code ('1' of 'BHD1')
    grade: str = ""
    days: str = ""
    start: Optional[datetime.date] = None
    end: Optional[datetime.date] = None
    on: Optional[int] = None    # sign on and off, seconds after midnight (off continued past 24:00)
    off: Optional[int] = None
    hours: Optional[int] = None     # minutes, as printed
    miles: Optional[float] = None
    steps: List[Step] = field(default_factory=list)
    breaks: List[Break] = field(default_factory=list)
    reliefs: List[Relief] = field(default_factory=list)
    routes: List[str] = field(default_factory=list)     # route codes signed (SNGX)
    notes: List[str] = field(default_factory=list)

    @property
    def key(self) -> Tuple[str, str]:
        return self.depot, self.turn


@dataclass
class CrewPrint:
    path: str
    kind: str                   # SNGX or TLGN
    versions: List[Version]
    odd: List[str] = field(default_factory=list)    # lines not understood (kept for the log, never guessed at)

    def turns(self) -> List[Tuple[str, str]]:
        return sorted({v.key for v in self.versions})

    def depots(self) -> List[str]:
        return sorted({v.depot for v in self.versions})


def is_day_code(text: str) -> bool:
    """A days code such as FO, FSX, TWThO, SX or Su (not a bare letter group, which could be anything)."""
    t = text.strip()
    if t in ("Su", "SuO"):
        return True
    return len(t) > 1 and t[-1] in "OX" and days.split_code(t) is not None


def time_of(text: str) -> Optional[Time]:
    """'04.15', '05+45' (an empty move), '06.37½', '(05.52)' (for information) -> Time; None for anything else."""
    m = _TIME.match(text.strip())
    if not m or bool(m.group(1)) != bool(m.group(6)) or int(m.group(2)) > 29 or int(m.group(4)) > 59:
        return None
    return Time(clock.secs_of(int(m.group(2)), int(m.group(4)), bool(m.group(5))), m.group(3) == "+",
                bool(m.group(1)))


def _secs(text: str) -> Optional[int]:
    t = time_of(text)
    return None if t is None else t.secs


def _date(text: str) -> Optional[datetime.date]:
    m = _DATE.match(text.strip())
    if not m:
        return None
    try:
        return datetime.date(int(m.group(3)), int(m.group(2)), int(m.group(1)))
    except ValueError:
        return None


def _minutes(text: str) -> Optional[int]:
    m = re.match(r"^(\d{1,2}):(\d\d)$", text.strip())
    return int(m.group(1)) * 60 + int(m.group(2)) if m else None


def lines_of(path: str) -> Iterator[str]:
    """A Word file's paragraphs as text, tabs kept (the guards of every Office reader first)."""
    from rstools import safexml
    from rstools.fsutil import word_body
    try:
        root = word_body(path)
    except (zipfile.BadZipFile, KeyError) as exc:
        raise PrintError(f"{os.path.basename(path)} is not a Word file, or it is damaged. Choose the crew print "
                         "TRENT saved as Word (.docx).") from exc
    except NotImplementedError as exc:          # audit 5: a zip packed in a way Python cannot open
        raise PrintError(f"{os.path.basename(path)} is packed in a way the app cannot open. Save it again in "
                         "Word.") from exc
    except safexml.UnsafeXMLError as exc:
        raise PrintError(str(exc)) from exc
    except (ET.ParseError, RecursionError) as exc:  # audit 5: document.xml not well formed (damaged, half saved)
        raise PrintError(f"{os.path.basename(path)} is damaged or was not saved in full. Save it again from "
                         "TRENT.") from exc
    for p in root.iter(W + "p"):
        parts = []
        for el in p.iter():
            if el.tag == W + "t":
                parts.append(el.text or "")
            elif el.tag == W + "tab":
                parts.append("\t")
        text = "".join(parts)
        if text.strip():
            yield text


def _cells(line: str) -> List[Tuple[int, str]]:
    return [(i, c.strip()) for i, c in enumerate(line.split("\t")) if c.strip()]


def kind_of(lines: Sequence[str]) -> Optional[str]:
    """SNGX or TLGN, from the column heading line (None when there is none)."""
    for line in lines[:400]:
        words = {c for _i, c in _cells(line)}
        if "Turn No" in words:
            return TLGN if words & {"PIDS", "Traction", "Units", "Route"} else SNGX
    return None


def read_print(path: str) -> CrewPrint:
    """Every version of every turn in a crew diagram print."""
    lines = list(lines_of(path))
    kind = kind_of(lines)
    if kind is None:
        raise PrintError(f"{os.path.basename(path)} is not a TRENT crew print (no Turn No heading).")
    out = CrewPrint(path, kind, [])
    parse(lines, kind, out)
    from rstools import formats                 # lines in no layout the reader knows: TRENT may have changed it
    formats.unread(path, "lines", [" ".join(line.split())[:80] for line in out.odd], shown=3, sep="; ")
    return out


def usual_place(lines: Sequence[str], kind: str) -> Optional[int]:
    """The place column of a print's unlabelled lines: where most labelled lines with work on them put it (a
    labelled line with nothing after its value, or a relief after it, starts further left, so only lines with work
    count)."""
    from collections import Counter
    seen: Counter = Counter()
    for line in lines:
        cells = _cells(line)
        if (len(cells) > 2 and cells[0][1] in LABELS and cells[1][0] == cells[0][0] + 1
                and cells[2][1] not in RELIEFS):
            seen[cells[0][0] + PLACE_AFTER_LABEL[kind]] += 1
    return seen.most_common(1)[0][0] if seen else None


def parse(lines: Sequence[str], kind: str, out: CrewPrint) -> None:
    after = PLACE_AFTER_LABEL[kind]
    cols = COLUMNS[kind]
    cur: Optional[Version] = None
    place_col = usual_place(lines, kind)
    last: Optional[int] = None
    chosen: Optional[int] = None        # the crew's last time before a choice of work (Either / Or / Then)
    noted = was_noted = False           # whether this line, and the one above it, ended in a note

    def timed(text: str) -> Optional[Time]:
        nonlocal last
        t = time_of(text)
        if t is not None:
            t.secs = clock.roll_on(t.secs, last)
            if not t.info:          # a bracketed time is for information (the unit's next train, a train before the
                last = t.secs       # crew joins it): the crew's own times do not carry on from it (CRW-1: one put
        return t                    # every later time a day on)

    def relief(cells: Sequence[Tuple[int, str]], line: str) -> None:
        """'RELD by PED 704 at 07.45': the relief's own columns, on a line of their own or after a label."""
        assert cur is not None
        m = _RELIEF.match(" ".join(c for _i, c in cells[1:]))
        if m:
            cur.reliefs.append(Relief(RELIEFS[cells[0][1]], m.group(1), m.group(2), _secs(m.group(3))))
        else:
            out.odd.append(line)

    def step_from(cells: Dict[int, str], at: int, line: str) -> None:
        """The work on a line whose place column is `at`."""
        nonlocal last, chosen, noted
        assert cur is not None
        get = lambda name: cells.get(at + cols[name], "") if name in cols else ""
        place, act = cells.get(at, ""), get("act")
        known = {at} | {at + o for o in cols.values()}
        rest = tuple((i - at, t) for i, t in sorted(cells.items()) if i > at - 3 and i not in known)
        day = next((t for _o, t in rest if is_day_code(t)), "")
        rest = tuple((o, t) for o, t in rest if t != day)
        if act in BREAKS:
            m = _SPAN.match(place)
            start = end = None
            if m and time_of(m.group(1)) and time_of(m.group(2)):
                start, end = timed(m.group(1)), timed(m.group(2))
            elif m:                                   # CRW-13: '(35.00 - 35.30)' gives no time
                out.odd.append(line)
            cur.breaks.append(Break(act, start.secs if start else None, end.secs if end else None,
                                    day or (get("train") if is_day_code(get("train")) else "")))
            return
        arr, dep, train = get("arr"), get("dep"), get("train")
        if is_day_code(train):                    # a day code under the train column (no headcode is one)
            day, train = day or train, ""
        if not (place or act or train or arr or dep):
            others = [t for o, t in rest] + [get(n) for n in ("unit", "diagram", "refs") if get(n)]
            if day and not others:                # a day code on a line of its own: the line above's (before
                if cur.steps:                     # any work, as in a spare turn, it repeats the version's days)
                    cur.steps[-1].days = cur.steps[-1].days or day
            elif get("route") and not others and cur.steps:     # TLGN: a route's second line
                cur.steps[-1].route = " ".join(x for x in (cur.steps[-1].route, get("route")) if x)
            elif others or day or get("route"):
                out.odd.append(line)
            return
        if place and not (act or train or arr or dep or get("unit") or any(o > 0 for o, _t in rest)):
            if time_of(place) is None:
                cur.notes.append(place)           # 'ALLOCATED DUTY', a place with nothing else
                noted = True
            elif was_noted:                       # CRW-15: a note's end, '... between 10.30 and' / '10.45'
                cur.notes[-1] += f" {place}"
            else:
                out.odd.append(line)
            return
        if act == CHOICES[0]:
            chosen = last
        elif act in CHOICES and chosen is not None:     # each stretch to choose from starts where the choice does:
            last = chosen                               # carried on from the one above it, its times were days later
        cur.steps.append(Step(place, act, get("unit"), timed(arr) if arr else None, timed(dep) if dep else None,
                              train, get("route"), get("diagram"), get("refs"), day, rest))

    for line in lines:
        cells = _cells(line)
        if not cells:
            continue
        was_noted, noted = noted, False
        first_i, first = cells[0]
        head = _HEAD.match(first)
        if head and len(cells) == 1:
            cur = Version(re.sub(r"\s+", " ", head.group(1)), head.group(2)[:3], head.group(3), head.group(2)[3:])
            out.versions.append(cur)
            last = chosen = None
            continue
        if first.startswith("---") or "Turn No" in {c for _i, c in cells} or (
                cur is None or first in ("Unit", "vity", "Activity")):
            continue
        by = dict(cells)
        if first == "Routes":
            cur.routes += " ".join(c for _i, c in cells[1:]).split()
            continue
        if first in GRADES and not cur.grade and not cur.steps and (
                len(cells) == 1 or place_col is None or first_i <= place_col - after + 1):
            cur.grade = first           # (left of the work's columns: 'ASST' in the activity column is work)
            cells = cells[1:]           # CRW-2: the grade can share its line with the turn's first work, a relief
            if not cells:               # or a note, which is then read as on a line of its own
                continue
            (first_i, first), by = cells[0], dict(cells)
        if first in RELIEFS and (place_col is None or first_i < place_col - 2):
            relief(cells, line)
            continue
        if first in LABELS and len(cells) >= 2 and cells[1][0] == first_i + 1:
            value = cells[1][1]
            if first == "On":
                cur.on = _secs(value)
                last = cur.on
            elif first == "Off":
                cur.off = _secs(value)
            elif first == "Hrs":
                cur.hours = _minutes(value)
            elif first == "Days":
                cur.days = value
            elif first == "From":
                cur.start = _date(value)
            elif first == "To":
                cur.end = _date(value)
            elif first == "Miles":
                try:
                    cur.miles = float(value)
                except ValueError:
                    out.odd.append(line)
            rest = cells[2:]                # CRW-7: a relief can share a label's line, as work can
            if rest and rest[0][1] in RELIEFS and rest[0][0] < first_i + after:
                relief(rest, line)
            elif rest:
                step_from(dict(rest), first_i + after, line)
            continue
        if place_col is not None and first_i >= place_col - 2:
            step_from(by, place_col, line)
        elif place_col is not None and first_i < place_col - 2:
            cur.notes.append(" ".join(c for _i, c in cells))     # 'SHUNTING AS REQUIRED', '(SAME)'
            noted = True
        else:
            out.odd.append(line)
    for v in out.versions:
        if v.on is not None and v.off is not None:
            v.off = clock.roll_on(v.off, v.on)
        for r in v.reliefs:                 # (past midnight as the turn's own times are: 24:45, not 00:45)
            if r.at is not None:
                r.at = clock.roll_on(r.at, v.on)

