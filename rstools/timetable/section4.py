"""Network Rail Engineering Access Statement, Section 4 (Standard Possession Opportunities): reader and the check of
a timetable (Attune XML) against it.

The Section 4 PDF is a table per line of route ('SO110 VICTORIA EASTERN TO RAMSGATE'): one row group per section
('Shepherds Lane Jn and Herne Hill 110.3') with a row for each kind of night (WEEK END, SUN/MON, MID WEEK), a column
for each timetable period (e.g. Periods A and B 13.12.2026 to 14.02.2027) and a REMARKS column. A possession that
applies to several periods is one cell spanning their columns, so the cells are found from the table's drawn grid
lines, not from where the text sits. Each cell holds one or more windows ('0140 T-F to 0350 T-F') and what is
blocked ('Down and Up Chatham Main BLOCKED').

The check finds the trains in the XML that run over a section (they call at or pass both of its ends) at a time
inside one of its possession windows, on a day and in a period both apply to.
"""
from __future__ import annotations

import copy
import os
import re
from dataclasses import dataclass, field, replace
from datetime import date, datetime
from typing import Any, Callable, Dict, List, Optional, Sequence, Set, Tuple

from rstools.run_texts import warned
from rstools.plainerror import because, sentence
from rstools.days import DAY_LABELS as DAY_SHORT, DAY_LETTERS, DAY_WORDS, days_in_order
from rstools.naming import agree, plural

from . import s4lines as S4L
from .s4lines import line_codes, verdict as line_verdict
from .prints import PrintError
from .s4remarks import EXEMPT as R_EXEMPT
from .pdfgrid import (Run, cluster, find_furniture, line_text, lines_of, not_a_pdf, rect_from_visual, rect_to_visual,
                      segments, text_in, text_runs, to_visual)

WEEK = 7 * 1440
# a window as written: '0140 T-F to 0350 T-F', or with its days once, after the times ('0005 to 0550 TWTh'). The
# days are up to nine letters ('Wednesday', 'MTWThFSSu') and may be missing, so that a window the reader cannot
# read is still seen, and said (parse_windows' `unread`), not passed over
_DAYS = r"[A-Za-z]{1,9}(?:\s*[-/]\s*[A-Za-z]{1,9})?"
# 'to', and what the PDFs have in its place here and there: '0140 TO 0420 F', '0105 TW until 0420 TW',
# '2345 Sat o 0700 Sun', '2330 M-Th to *0530 T-F' (the star points to a note in the cell)
_TO = r"\s+(?:to|TO|until|o)\s+\*?"
_WINDOW = re.compile(rf"(?<![\d.:])(\d{{2}})[.:]?(\d{{2}})(?:\s*({_DAYS}))?{_TO}"
                     rf"(\d{{2}})[.:]?(\d{{2}})(?![\d.:])(?:\s*({_DAYS})\b)?")
_SECTION_NO = re.compile(r"\b(?:[A-Z]{2})?(\d{2,4}\.\d{1,3}[a-z]?)\b")     # '110.3', or with its route: 'EA1390.1'
_LINE_WORDS = re.compile(r"\b(fast|slow|main|relief|local|suburban|electric|loop|platforms?|reversible|goods|chatham|"
                         r"thameslink|quarry|hendon|bay|siding|no\.?\s*\d|[a-f]\s*&\s*[a-f]|[a-f] lines?)\b", re.I)
_ROUTE = re.compile(r"^\s*([A-Z]{2}\d{3,4}[A-Z]?(?:\s*/\s*[A-Z]{2}\d{3,4}[A-Z]?)*)\s+(.+?)\s*$")
_DATES = re.compile(r"(\d{1,2})[./](\d{1,2})[./](\d{4})\s*to\s*(\d{1,2})[./](\d{1,2})[./](\d{4})")


class Section4Error(Exception):
    pass


@dataclass
class Period:
    name: str                   # 'Periods A and B'
    start: date
    end: date


@dataclass
class Window:
    start: int                  # minutes from Monday 00:00
    end: int
    text: str                   # '0140 Tue to 0350 Tue'


@dataclass
class Possession:
    route: str                  # 'SO110 VICTORIA EASTERN TO RAMSGATE'
    section: str                # 'Shepherds Lane Jn and Herne Hill'
    number: str                 # '110.3'
    ends: Tuple[str, ...]       # ('Shepherds Lane Jn', 'Herne Hill'), or one place
    night: str                  # 'WEEK END' / 'SUN/MON' / 'MID WEEK'
    periods: List[Period]
    windows: List[Window]
    blocked: str                # 'Down and Up Chatham Main BLOCKED'
    remarks: str
    source: str                 # file and page
    refs: List[Tuple] = field(default_factory=list)     # (path, page index, (left, bottom, right, top)) in the PDF

    @property
    def available(self) -> str:
        """'8 weeks a year' where the possession is not every week ('8 w.p.a'), else 'Every week'."""
        m = re.search(r"(\d+)\s*w\.?\s*p\.?\s*a\b", self.blocked + " " + self.remarks, re.I)
        return f"{m.group(1)} weeks a year" if m else "Every week"

    @property
    def every_line(self) -> bool:
        """The possession blocks every line of the section (not only, say, the slow lines)."""
        b = self.blocked.lower()
        return bool(re.search(r"\ball\b", b)) or not _LINE_WORDS.search(b)

    @property
    def direction(self) -> str:
        """'Down' / 'Up' when only that line is blocked, else '' (rstools.timetable.s4lines.blocked_direction)."""
        from .s4lines import blocked_direction
        return blocked_direction(self.blocked)


@dataclass
class RouteNote:
    """Text outside the possession tables: a route's timetable construction notes or its NOTES."""
    route: str                  # 'LN101 KING’S CROSS TO SHAFTHOLME JN'
    kind: str                   # 'Notes' / 'Timetable construction notes' / 'Other text'
    scope: str                  # construction notes: the stretch of line they are for
    text: str
    source: str                 # file and page
    refs: List[Tuple] = field(default_factory=list)


@dataclass
class Statement:
    possessions: List[Possession] = field(default_factory=list)
    files: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)
    notes: List[RouteNote] = field(default_factory=list)            # read from PDFs (saved rule sets have none)
    info: List[Tuple[str, str]] = field(default_factory=list)       # (file, what its page header says)


# --------------------------------------------------------------------------- reading the PDF
def _days(code: str) -> List[int]:
    """'T-F' -> [1, 2, 3, 4]; 'Sun' -> [6]; 'Th-S' -> [3, 4, 5]; day letters run together, each day named
    ('TWThF' -> [1, 2, 3, 4], 'FS' -> [4, 5]: rstools.days.days_in_order), Thursday written as H between Wednesday
    and the next day too ('TWHFSa'); 'T/Th' -> [1, 3], the days on either side of the stroke; '' / unknown -> []."""
    parts = [p.strip().lower() for p in re.split(r"\s*[-/]\s*", code.strip()) if p.strip()]
    if len(parts) == 1 and parts[0] not in DAY_WORDS:
        return days_in_order(re.sub(r"(?<=w)h(?=[fs]|$)", "th", parts[0]))
    found = [DAY_WORDS.get(p) for p in parts]
    if not found or any(n is None for n in found):
        return []
    nums = [n for n in found if n is not None]
    if len(nums) == 1:
        return nums
    a, b = nums[0], nums[-1]
    if "/" in code:
        return [a, b] if a != b else [a]
    return list(range(a, b + 1)) if a <= b else list(range(a, 7)) + list(range(b + 1))


MAX_WINDOW = 4 * 1440                  # a possession window longer than this is not read as one (minutes)
# words the PDFs run on to a window's last day with no space: '0530 SDown BLOCKED', '0550 MonDown/ Up Alton BLOCKED'
_RUN_ON = re.compile(r"(?<![\d.:])(\d{2}[.:]?\d{2}\s+)([A-Za-z]{1,9}?)((?:Down|Up|All|Both|Fast|Slow|Main|Relief)s?\b|"
                     r"BLOCKED\b)")
# a number left after a window's first time or day that no clock shows: '0010 Mon1379 to 0445 Mon', '0205 00 to 0420 M'
_NO_TIME = re.compile(r"(?<![\d.:])(\d{4}(?:\s*[A-Za-z]{1,9}?)?)\s*(?<!\d)(\d{2})(\d{2})?(?=\s+to\s)")
# a second end for some of the nights, with no start of its own: '2350 M-F to 0610 T-F 0605 S', '0515 TWF / 0445 Th'
_TWO_ENDS = re.compile(rf"(?<![\d.:])(\d{{4}})\s*({_DAYS})\s+to\s+(\d{{4}})\s*({_DAYS}?)\s*[\s/]\s*(\d{{4}})\s*"
                       rf"({_DAYS})\b(?!{_TO}\d)")
# a dash for 'to', with a day after it: '0010 – 0455 T-S' (bare times are in the cells' own notes: '0645-0715')
_DASH_TO = re.compile(rf"(?<![\d.:])(\d{{4}}(?:\s*{_DAYS})?)\s*[-–]\s*(\d{{4}}\s*({_DAYS}))\b")
# a window with its 'to' left out: '2355 M-F 0430 T-S All BLOCKED'
_NO_TO = re.compile(rf"(?<![\d.:])(?<!to )(?<!until )(\d{{4}}\s*({_DAYS}))\s+(\d{{4}}\s*({_DAYS}))\b(?!{_TO}\d)")
# a time with its day, or two times, and 'BLOCKED' after: a possession, whether or not its window is read
_LOOKS_BLOCKED = re.compile(r"(?<![\d/.])(?:[01]\d|2[0-3])[0-5]\d\s*(?:-\s*\d{4}|"
                            r"(?:[MTWF]|Th|Sa?|Su|Mon|Tue|Wed|Thu|Fri|Sat|Sun)\b).*\bBLOCKED\b")
_NEXT_WEEK = re.compile(r"[\s(]*(?:of\s+)?(?:the\s+)?(?:following|next)\s+week\b", re.I)


def _tidy_window_text(text: str) -> str:
    """A cell's text with the PDFs' own slips put right where they leave one reading: words run on to a window's last
    day, a number that is no time of day before 'to', a 'to' left out or written as a dash, and a window with two
    ends, written as two ('2350 M-F to 0610 T-F 0605 S': the Friday night ends at 0605). Text whose days are not
    read either way is left as it is."""
    def spaced(m: re.Match) -> str:
        return f"{m[1]}{m[2]} {m[3]}" if _days(m[2]) else m[0]

    def dropped(m: re.Match) -> str:
        day = m[1][4:].strip()
        if m[3] is None:                                    # two digits on their own, straight after a time
            return m[1] if not day else m[0]
        return m[1] if (_days(day) or not day) and (int(m[2]) > 23 or int(m[3]) > 59) else m[0]

    def two(m: re.Match) -> str:
        starts, first, second = _days(m[2]), _days(m[4]), _days(m[6])
        overnight = m[3] < m[1]
        ends = _mornings(starts) if overnight else starts
        if not first or not second or sorted(first + second) != sorted(ends):
            return m[0]
        lists = ["".join(DAY_LETTERS[d] for d, end in zip(starts, ends) if end in part) for part in (first, second)]
        return f"{m[1]} {lists[0]} to {m[3]} {m[4]} {m[1]} {lists[1]} to {m[5]} {m[6]}"

    def joined(m: re.Match) -> str:
        first, last = _days(m[2]), _days(m[4])
        return f"{m[1]} to {m[3]}" if first and last in (first, _mornings(first)) else m[0]
    text = _DASH_TO.sub(lambda m: f"{m[1]} to {m[2]}" if _days(m[3]) else m[0], _RUN_ON.sub(spaced, text))
    text = _NO_TIME.sub(dropped, text)
    return _NO_TO.sub(joined, _TWO_ENDS.sub(two, text))


def _mornings(days: Sequence[int]) -> List[int]:
    return [(d + 1) % 7 for d in days]


def _missing_days(a: List[int], b: List[int], d2: str, overnight: bool, night: str) -> Tuple[List[int], List[int]]:
    """A window's days where one end's could not be read and the rest of the row leaves only one reading:
      * '2350 to 0415 S' on the MID WEEK row: Saturday night is WEEK END's, so Saturday is the morning it ends;
      * '2155 MTWThF to 0620 TWThFSaln': a letter or two after days that are the morning after each night."""
    if overnight and not a and b and night == "MID WEEK" and 5 in b and all(1 <= d <= 5 for d in b):
        return [d - 1 for d in b], b
    if overnight and a and not b:
        for cut in (1, 2):
            if d2[-cut:].isalpha() and d2[-cut:].islower() and _days(d2[:-cut]) == _mornings(a) and len(a) > 1:
                return a, _mornings(a)
    return a, b


def parse_windows(text: str, skipped: Optional[List[str]] = None, long: Optional[List[str]] = None,
                  unread: Optional[List[str]] = None, night: str = "") -> List[Window]:
    """Every '0140 T-F to 0350 T-F' in a cell as windows (one per day: Tue, Wed, Thu, Fri). Text written as a
    window whose days or times are not read ('0100 XYZ to 0400 XYZ', '2330 Sat to 2400 Sat') gives no window and is
    added to `unread`, so that the caller can say so. '0005 to 0550 TWTh' (the days once, after the times) is that
    time on each of those days; where it would run past midnight ('2300 to 0500 Mon') the days could be its start
    or its end, so it is not read, unless the row's kind of `night` settles it (_missing_days). A window that runs
    into the next week and would be longer than MAX_WINDOW is left out and its text added to `skipped`; one
    within the week that is longer than MAX_WINDOW is kept, and its text added to `long` to be checked. A window
    ending at or before its start on the same day ('2300 Mon to 0500 Mon') runs overnight into the next day, unless
    the text goes on to say the following week; 'M-F to T-F' (day lists of different lengths) is each night."""
    out = []
    for m in _WINDOW.finditer(text):
        h1, m1, d1, h2, m2, d2 = m.groups()
        t1, t2 = int(h1) * 60 + int(m1), int(h2) * 60 + int(m2)
        if d1 is None and d2 and t1 < t2:                     # '0005 to 0550 TWTh'
            d1 = d2
        a, b = _missing_days(_days(d1 or ""), _days(d2 or ""), d2 or "", t1 >= t2 and not d1 or t1 > t2, night)
        if not a or not b or t1 >= 1440 or t2 >= 1440:
            if unread is not None:
                unread.append(" ".join(m.group(0).split()))
            continue
        if len(a) == len(b):                                  # 'T-F to T-F', 'Sun to Sun', 'T to W'
            pairs = list(zip(a, b))
        else:                                   # 'M-F to T-F': each night, ending the same day or the next
            pairs = [(x, x if t2 > t1 else (x + 1) % 7) for x in a]
        next_week = bool(_NEXT_WEEK.match(text, m.end()))
        for x, y in pairs:
            start = x * 1440 + t1
            end = y * 1440 + t2
            if end <= start and y == x and not next_week:
                y = (x + 1) % 7                 # '2300 Mon to 0500 Mon': overnight, into the next day
                end = start - t1 + 1440 + t2
            elif end <= start:                  # it ends on a day of the next week: '0100 Sat to 0500 Mon'
                end += WEEK
                if y != x and end - start > MAX_WINDOW:     # (the same day a week on, said so: the whole week)
                    if skipped is not None:
                        skipped.append(f"{h1}{m1} {DAY_SHORT[x]} to {h2}{m2} {DAY_SHORT[y]}")
                    continue
            elif y != x and end - start > MAX_WINDOW and long is not None:
                long.append(f"{h1}{m1} {DAY_SHORT[x]} to {h2}{m2} {DAY_SHORT[y]}")
            out.append(Window(start, end, f"{h1}{m1} {DAY_SHORT[x]} to {h2}{m2} {DAY_SHORT[y]}"))
    return out


_Struck = List[Tuple[str, float, float, bool]]      # a page's characters: each, its centre's x and y, struck or not


def _struck_text(tp, lines: Set[Tuple[float, float, float]]) -> Optional[_Struck]:
    """The page's characters with those a coloured line runs through marked; None when there are none. An issue of the
    PDFs shows each time it changes in red with the old one struck through beside it ('0350 0400 Mon', the 0350
    struck): the old one is no longer in force. A line under changed text runs below its letters, so it marks
    nothing."""
    import pypdfium2.raw as R
    if not lines:
        return None
    boxes: List[Tuple[str, float, float, float, float]] = []
    for i in range(tp.count_chars()):
        left, bottom, right, top = tp.get_charbox(i)
        boxes.append((chr(R.FPDFText_GetUnicode(tp.raw, i)), left, bottom, right, top))
    struck: Set[int] = set()
    for x, lo, hi in lines:                       # the page is turned: x runs down a letter, y along the line of text
        on = [i for i, (_c, l, b, r, t) in enumerate(boxes)
              if l - 4 <= x <= r + 4 and lo - 0.5 <= (b + t) / 2 <= hi + 0.5]
        tall = [i for i in on if boxes[i][0].isalnum() and boxes[i][3] - boxes[i][1] > 3]
        through = [i for i in tall
                   if 0.2 <= (x - boxes[i][1]) / (boxes[i][3] - boxes[i][1]) <= 0.85]
        if len(through) * 2 > len(tall):
            struck.update(on)
    if not struck:
        return None
    return [(c, (l + r) / 2, (b + t) / 2, i in struck) for i, (c, l, b, r, t) in enumerate(boxes)]


def _text_in(tp, x0: float, y0: float, x1: float, y1: float, struck: Optional[_Struck] = None) -> str:
    """The shared grid reader's text in a box (pdfgrid.text_in), without the control characters some PDFs hold
    (a list marker comes out as '\\x01'), which no output file can carry, nor text struck through (`struck`)."""
    from rstools.fsutil import clean_cell
    text = text_in(tp, x0, y0, x1, y1)
    if struck is not None:
        inside = [(c, gone) for c, x, y, gone in struck if x0 <= x <= x1 and y0 <= y <= y1]
        if any(gone for _c, gone in inside):
            text = "".join(" " if gone else c for c, gone in inside).replace("\ufffe", "").replace("\x02", "-")
    return " ".join(clean_cell(text).split())


def _runs_in_force(page) -> List[Run]:
    """A page's text as drawn (pdfgrid.text_runs) with the letters struck through left out: a space stands for each,
    so the words either side stay apart and a line struck out whole still parts the paragraphs around it."""
    runs = text_runs(page)
    struck = _struck_text(page.get_textpage(), _coloured_rows(page))
    if struck is None:
        return runs
    out = []
    for r in runs:
        inside = [(c, gone) for c, x, y, gone in struck if r.x0 <= x <= r.x1 and r.y0 <= y <= r.y1]
        if any(gone for _c, gone in inside):
            text = "".join(" " if gone else c for c, gone in inside).replace("\ufffe", "").replace("\x02", "-")
            r = replace(r, text=text)
        out.append(r)
    return out


def _coloured_rows(page) -> Set[Tuple[float, float, float]]:
    """The thin lines the table's rows are made of (pdfgrid.segments' second list: the page is turned through 90
    degrees) that are filled in a colour, not black or grey."""
    import ctypes
    import pypdfium2.raw as R
    out = set()
    for obj in page.get_objects():
        if obj.type != R.FPDF_PAGEOBJ_PATH:
            continue
        left, bottom, right, top = obj.get_bounds()
        if not (right - left < 3 and top - bottom > 3):
            continue
        rgba = [ctypes.c_uint() for _ in range(4)]
        R.FPDFPageObj_GetFillColor(obj.raw, *rgba)
        r, g, b = (c.value for c in rgba[:3])
        if max(r, g, b) - min(r, g, b) > 40:
            out.add(((left + right) / 2, bottom, top))
    return out


def _grid_rows(rows: Sequence[Tuple[float, float, float]], cols: Sequence[Tuple[float, float, float]],
               coloured: Set[Tuple[float, float, float]], tol: float = 3.0) -> List[Tuple[float, float, float]]:
    """The drawn row lines that are the table's own. The PDFs underline changed text in red: such a line starts
    and ends inside its cell, and would otherwise cut the cell in two, its window in one half and what it blocks
    in the other. So a coloured line counts only where it ends on a column line at both ends."""
    def meets(x: float, at: float) -> bool:
        return any(abs(y - at) <= tol and lo - tol <= x <= hi + tol for y, lo, hi in cols)
    return [(x, b, t) for x, b, t in rows if (x, b, t) not in coloured or (meets(x, b) and meets(x, t))]


_segments = segments
_cluster = cluster


def read_statement(paths: Sequence[str], log=lambda m: None) -> Statement:
    """The possessions of these Section 4 PDFs, in the order given. Several are read at once, each in a helper
    process of its own (timetable.engine.read_all); the statement is the same as when they were read in turn."""
    import multiprocessing
    if len(paths) > 1 and multiprocessing.parent_process() is None:
        from .engine import read_all, read_section4_pdf
        log(f"Reading {plural(len(paths), 'Section 4 PDF')}")
        st = Statement()
        for path, one in zip(paths, read_all(read_section4_pdf, list(paths), pdfs=True)):
            st.possessions += one.possessions
            st.files += one.files
            st.warnings += one.warnings
            st.notes += one.notes
            st.info += one.info
            if one.possessions:
                log(f"  {os.path.basename(path)}: {plural(len(one.possessions), 'possession row')}")
        return st
    st = Statement()
    for path in paths:
        log(f"Reading {os.path.basename(path)}")
        before = len(st.possessions)
        _read_isolated(path, st)
        st.files.append(path)
        found = len(st.possessions) - before
        if not found:
            st.warnings.append(f"No Section 4 possessions were found in '{os.path.basename(path)}'. Use Network "
                               "Rail's Engineering Access Statement Section 4 (Standard Possession Opportunities) PDF.")
        else:
            log(f"  {plural(found, 'possession row')}")
    return st


def _read_one(path: str, limit_values=None) -> Statement:
    from rstools import limits
    limits.use(limit_values)                     # the same limits as the app (a helper process starts afresh)
    one = Statement()
    import pypdfium2 as pdfium
    try:
        _read_pdf(path, one)
    except pdfium.PdfiumError as exc:            # audit 2: a damaged page, said in the reader's own words
        raise Section4Error(f"'{os.path.basename(path)}' has a page that could not be read ({because(exc)}). It may be "
                            "damaged: try saving or printing it to a new PDF.")
    return one


def _read_isolated(path: str, st: Statement):
    """_read_pdf in a helper process (PDFium is native code: see rstools.isolate)."""
    from rstools.isolate import ReaderCrashed, run
    try:
        from rstools import limits
        one = run(_read_one, path, limits.current(), name=f"'{os.path.basename(path)}'")
    except ReaderCrashed as exc:
        raise Section4Error(str(exc))
    st.possessions += one.possessions
    st.warnings += one.warnings
    st.notes += one.notes
    st.info += one.info


def _read_pdf(path: str, st: Statement):
    boxes: Dict[int, Tuple[float, float, float, float]] = {}
    try:
        import pypdfium2 as pdfium
    except ImportError:
        raise Section4Error("The app's PDF reader is missing. Install the app again.")
    from rstools import limits
    try:
        limits.check_pdf(path)
    except OSError as exc:
        raise Section4Error(sentence(exc))
    try:
        pdf = pdfium.PdfDocument(path)
    except Exception as exc:
        raise Section4Error(not_a_pdf(path)) from exc
    try:
        limits.check_pages(len(pdf), path)
    except limits.TooLargeError as exc:
        pdf.close()
        raise Section4Error(str(exc))
    route, section, number = "", "", ""
    ends: Tuple[str, ...] = ()
    known: Dict[str, str] = {}             # route number ('1110') -> its title, for tables that start mid-page
    try:
        for pno in range(len(pdf)):
            page = pdf[pno]
            tp = page.get_textpage()
            cols, rows = _segments(page)
            if not cols or not rows:
                continue
            # the header row: the band holding 'Period'
            row_x = _cluster([x for x, _b, _t in rows])
            header = None
            for x0, x1 in zip(row_x, row_x[1:]):
                txt = _text_in(tp, x0, 0, x1, 2000)
                if re.search(r"\bPeriods?\b", txt) and "SECTION" in txt.upper():
                    header = (x0, x1)
                    break
            if header is None:
                continue
            hx0, hx1 = header
            mid = (hx0 + hx1) / 2
            edges = _cluster([y for y, l, r in cols if l - 1 <= mid <= r + 1])
            if len(edges) < 4:
                continue
            cells = list(zip(edges, edges[1:]))
            titles = [_text_in(tp, hx0, a, hx1, b) for a, b in cells]
            try:
                first = next(i for i, t in enumerate(titles) if re.search(r"Period", t))
                last = next(i for i, t in enumerate(titles) if re.search(r"REMARKS", t, re.I))
            except StopIteration:
                continue
            periods: List[Tuple[Period, float, float]] = []
            for (a, b), t in zip(cells[first:last], titles[first:last]):
                m = _DATES.search(t)
                if not m:
                    continue
                d = [int(v) for v in m.groups()]
                name = re.sub(r"\s+", " ", t[:m.start()]).strip() or "Period"
                if name.upper().startswith("SECTION"):
                    name = name[7:].strip()
                periods.append((Period(name, date(d[2], d[1], d[0]), date(d[5], d[4], d[3])), a, b))
            if not periods:
                continue
            p_lo, p_hi = periods[0][1], periods[-1][2]
            sec_lo, sec_hi = cells[0][0], cells[0][1]           # SECTION column
            day_lo, day_hi = cells[first - 1] if first >= 2 else (cells[0][1], p_lo)
            if first < 2:            # the header's SECTION cell also covers the night column: split from the body
                inner = _cluster([y for y, l, r in cols if l > hx1 - 1 and sec_lo + 5 < y < p_lo - 5])
                if inner:
                    sec_hi, day_lo, day_hi = inner[0], inner[0], p_lo
            rem_lo, rem_hi = cells[last]
            # the route title above the table
            route = _route_title(tp, hx0) or route         # a table without its own title continues the last
            try:
                _by_number(_titles(tp.get_text_range()), known)     # titles further down the page too
            except Exception:
                pass
            # body rows: bands between row edges that cross the period columns
            coloured = _coloured_rows(page)
            struck = _struck_text(tp, coloured)
            rows = _grid_rows(rows, cols, coloured)
            body =sorted({round(x, 1) for x, b, t in rows if b <= (p_lo + p_hi) / 2 <= t and x > hx1 - 1})
            body = _cluster(body)
            sec_edges = _cluster([x for x, b, t in rows if b <= (sec_lo + sec_hi) / 2 <= t and x > hx1 - 1])
            rem_edges = _cluster([x for x, b, t in rows if b <= (rem_lo + rem_hi) / 2 <= t and x > hx1 - 1])
            day_edges = _cluster([x for x, b, t in rows if b <= (day_lo + day_hi) / 2 <= t and x > hx1 - 1])
            if body:
                boxes[pno] = (min(hx0, body[0]) - 2, edges[0] - 2, max(hx1, body[-1]) + 2, edges[-1] + 2)
            for x0, x1 in zip(body, body[1:]):
                if x1 - x0 < 4:
                    continue
                xm = (x0 + x1) / 2
                s_cell = next(((a, b) for a, b in zip(sec_edges, sec_edges[1:]) if a <= xm <= b), None)
                if s_cell:
                    stext = _text_in(tp, s_cell[0], sec_lo, s_cell[1], sec_hi, struck)
                    if re.match(r"(?:NOTES?|SECTION)\b", stext):
                        section, number, ends = "", "", ()     # a notes box or the next table's header: no rows
                    elif stext:
                        section, number, ends = _section(stext)
                r_cell = next(((a, b) for a, b in zip(rem_edges, rem_edges[1:]) if a <= xm <= b), None)
                remarks = _text_in(tp, r_cell[0], rem_lo, r_cell[1], rem_hi, struck) if r_cell else ""
                d_cell = next(((a, b) for a, b in zip(day_edges, day_edges[1:]) if a <= xm <= b), (x0, x1))
                night = _night(_text_in(tp, d_cell[0], day_lo, d_cell[1], day_hi, struck))     # can span two rows
                if not section or not night:
                    continue
                splits = _cluster([y for y, l, r in cols if l - 1 <= xm <= r + 1 and p_lo + 2 < y < p_hi - 2])
                bounds = [p_lo] + splits + [p_hi]
                for a, b in zip(bounds, bounds[1:]):
                    text = _text_in(tp, x0, a, x1, b, struck)
                    covered = [p for p, pa, pb in periods if min(b, pb) - max(a, pa) > (pb - pa) / 2]
                    if not covered:
                        continue
                    skipped: List[str] = []
                    long: List[str] = []
                    unread: List[str] = []
                    for windows, blocked in _segments_of(text, skipped, long, unread, night):
                        line_of_route = known.get(number.split(".")[0].lstrip("0"), route)
                        st.possessions.append(Possession(line_of_route, section, number, ends,
                                                         night_of(night, windows), covered, windows,
                                                         blocked, remarks, f"{os.path.basename(path)} p{pno + 1}",
                                                         [(path, pno, (x0, min(sec_lo, rem_lo), x1,
                                                                       max(sec_hi, rem_hi)))]))
                    for w in skipped:
                        st.warnings.append(f"Section {number} ({os.path.basename(path)} p{pno + 1}): the possession "
                                           f"window '{w}' is longer than {MAX_WINDOW // 1440} days and was not "
                                           "checked.")
                    for w in long:
                        st.warnings.append(f"Section {number} ({os.path.basename(path)} p{pno + 1}): the possession "
                                           f"window '{w}' is longer than {MAX_WINDOW // 1440} days. It was "
                                           "checked as read: make sure it is right.")
                    for w in unread:
                        st.warnings.append(f"Section {number} ({os.path.basename(path)} p{pno + 1}): the possession "
                                           f"window '{w}' could not be read and was not checked.")
        try:
            _read_notes(pdf, path, boxes, st)
        except Exception as exc:                    # the notes are extra: never lose the possessions over them
            st.warnings.append(f"The notes in '{os.path.basename(path)}' could not be read ({because(exc)}).")
    finally:
        pdf.close()


_SCOPE = re.compile(r"\s*Timetable Construction Notes\s*$", re.I)


def _read_notes(pdf, path: str, boxes: Dict[int, Tuple[float, float, float, float]], st: Statement):
    """Each route's NOTES and Timetable Construction Notes: the text outside the possession tables, with the page
    header and footer (found by repetition) left out and kept as information, and text struck through left out."""
    name = os.path.basename(path)
    pages, lines, heights = [], [], []
    for i in range(len(pdf)):
        page = pdf[i]
        runs = to_visual(_runs_in_force(page), page)
        pages.append(page)
        lines.append(lines_of(runs))
        heights.append(page.get_size()[1])
    furniture = find_furniture(lines, heights)
    if furniture.info.get("Header"):
        head = "; ".join(f"{k} {v}" for k, v in furniture.info.items() if k != "Header")
        st.info.append((name, (head + " – " if head else "") + furniture.info["Header"]))
    route, scope, kind = "", "", "Other text"
    para: List[str] = []
    para_box: List[float] = []                  # the paragraph's box on the displayed page: x0, y0, x1, y1
    last_y, last_size = 0.0, 10.0

    def flush(page_no: int):
        if any(c.isalnum() for c in "".join(para)):         # (a bullet whose words are all struck through says nothing)
            refs = []
            if para_box:
                refs = [(path, page_no - 1, rect_from_visual(pages[page_no - 1], *para_box))]
            st.notes.append(RouteNote(route, kind, scope, " ".join(para), f"{name} p{page_no}", refs))
        para.clear()
        para_box.clear()
    for pno, page_lines in enumerate(lines):
        box = rect_to_visual(pages[pno], *boxes[pno]) if pno in boxes else None
        for line in page_lines:
            cx, cy = (line[0].x0 + line[-1].x1) / 2, line[0].cy
            text = line_text(line)
            if furniture.is_furniture(text, cy, heights[pno]):
                continue
            if box and box[0] <= cx <= box[2] and box[1] <= cy <= box[3]:
                continue                                    # a possession table's own text
            size = max(r.size for r in line)
            title = _titles(text)
            if title and len(text) < 140:
                flush(pno + 1)
                if not re.search(r"Continued\W*$", text):          # 'Continued....' is the same route's next page
                    route, scope, kind = title[-1][1], "", "Other text"
                continue
            if _SCOPE.search(text):
                flush(pno + 1)
                scope, kind = _SCOPE.sub("", text), "Timetable construction notes"
                continue
            m = re.match(r"^NOTES?\b\s*:?\s*(.*)$", text)
            if m:
                flush(pno + 1)
                scope, kind = "", "Notes"
                text = m.group(1)
            elif para and last_y - cy > 1.8 * max(size, last_size):
                flush(pno + 1)
            if text:
                para.append(text)
                box_now = [min(r.x0 for r in line), min(r.y0 for r in line), max(r.x1 for r in line),
                           max(r.y1 for r in line)]
                para_box[:] = box_now if not para_box else [min(para_box[0], box_now[0]), min(para_box[1], box_now[1]),
                                                           max(para_box[2], box_now[2]), max(para_box[3], box_now[3])]
            last_y, last_size = cy, size
        flush(pno + 1)


def _titles(raw: str) -> List[Tuple[str, str]]:
    """The line of route titles in some PDF text, in order: (codes, title), e.g. ('SO110', 'SO110 VICTORIA
    EASTERN TO RAMSGATE'). A title starts with the route code and goes on in capitals; notes after it on the same
    line ('Published on behalf of ...', '(see also SW183)') are left off, and signal numbers and 'see LN3222 in
    ...' notes are not titles."""
    raw = raw.replace("\ufffe", "").replace("\x02", "-")
    # lines the PDF runs together with no break: 'RETFORDNOTES: ...', '... documentLN235 ...', 'STRATFORDIncludes'
    raw = re.sub(r"(?<=[A-Z]{2})(?=NOTES:)|(?<=[a-z.])(?=[A-Z]{2}\d{3})|(?<=[A-Z]{2})(?=[A-Z][a-z])", "\n", raw)
    lines = [" ".join(x.split()) for x in raw.splitlines()]
    out = []
    for k, line in enumerate(lines):
        nxt = lines[k + 1] if k + 1 < len(lines) else ""
        if re.fullmatch(r"[A-Z]{1,2}", nxt):                   # a title wrapped by one letter or two ('EAST J' 'N')
            line += nxt
        for piece in re.split(r"(?<=\s)(?=[A-Z]{2}\d{3,4}[A-Z]?\s)", line):      # two titles on one line
            m = _ROUTE.match(piece)
            if not m:
                continue
            name = re.sub(r"\s*\((?:see|refer)\b[^)]*\)?", "", m.group(2), flags=re.I)      # '(see also SW183)'
            words = []
            for w in name.split():
                if any(c.islower() for c in w):               # a note starts: 'Published ...', 'cont', 'in ...'
                    break
                words.append(w)
            name = re.sub(r"\s+SECTION$", "", " ".join(words)).strip(" .…-–")
            if sum(c.isalpha() for c in name) >= 3:
                out.append((m.group(1), f"{m.group(1)} {name}"))
    return out


def _route_title(tp, hx0: float) -> str:
    """The line of route title above a page's (first) table, or '' when there is none."""
    try:
        found = _titles(tp.get_text_bounded(left=0, bottom=0, right=hx0 - 1, top=2000))
    except Exception:
        return ""
    return found[-1][1] if found else ""


def _by_number(titles: Sequence[Tuple[str, str]], known: Dict[str, str]):
    """Remember each title under its route number ('SO511/EA1325' -> '511' and '1325')."""
    for codes, title in titles:
        for code in re.findall(r"[A-Z]{2}(\d{3,4})", codes):
            known[code.lstrip("0")] = title


def _segments_of(text: str, skipped: Optional[List[str]] = None, long: Optional[List[str]] = None,
                 unread: Optional[List[str]] = None, night: str = "") -> List[Tuple[List[Window], str]]:
    """A cell can hold several possessions, each a window (or a run of windows) then what it blocks:
    '2350 Sat to 0750 Sun Fast Lines BLOCKED or 0150 Sun to 0750 Sun Slow Lines BLOCKED'."""
    text = _tidy_window_text(text)
    found = list(_WINDOW.finditer(text))
    out: List[Tuple[List[Window], str]] = []
    pending: List[Window] = []
    for i, m in enumerate(found):
        upto = found[i + 1].start() if i + 1 < len(found) else len(text)
        # (with what follows: '... next week')
        pending += parse_windows(text[m.start():upto], skipped, long, unread, night)
        after = text[m.end():upto]
        after = " ".join(re.sub(r"^\s*(or|and|/)\s+|\s+(or|and)\s*$", " ", after, flags=re.I).split())
        if after.strip(" ,;/") or i + 1 == len(found):      # its own blocked text: one possession
            if pending:
                out.append((pending, after.strip(" ,;/")))
            pending = []
    if not out and unread is not None and not unread and _LOOKS_BLOCKED.search(text):      # never passed over unsaid
        unread.append(text[:80].rstrip() + (" ..." if len(text) > 80 else ""))
    return out


NIGHTS = ("WEEK END", "SUN/MON", "MID WEEK")
# letters of each kind of night as the PDF text sometimes comes out (a letter lost, or words run together)
_NIGHT_HINTS = (("WEEK END", ("WEEEND", "WEEKEN", "WKEND")), ("SUN/MON", ("SUMO", "SUNMO", "SUNM")),
                ("MID WEEK", ("MIDWE", "MIWE", "MIDW")))


def _night(text: str) -> str:
    t = re.sub(r"[^A-Z/]", "", text.upper())
    if "WEEKEND" in t:
        return "WEEK END"
    if "SUN/MON" in t or "SUNMON" in t:
        return "SUN/MON"
    if "MIDWEEK" in t:
        return "MID WEEK"
    if t.startswith("SAT"):
        return "SAT"
    hits = {night for night, hints in _NIGHT_HINTS if any(h in t for h in hints)}
    if len(hits) == 1:                              # one kind of night, misspelt
        return hits.pop()
    return " ".join(text.split())[:20]              # none, or several run together: night_of decides


def night_of(night: str, windows: Sequence[Window]) -> str:
    """The kind of night, from the PDF's own wording where it reads as one, else from the first window's days
    (from Saturday or Sunday into Monday: SUN/MON; starting Saturday or Sunday: WEEK END; else MID WEEK)."""
    if night in NIGHTS or night == "SAT" or not windows:
        return night
    start, end = windows[0].start // 1440 % 7, windows[0].end // 1440 % 7
    if start == 6 and end == 0:
        return "SUN/MON"
    return "WEEK END" if start in (5, 6) else "MID WEEK"


def _section(text: str) -> Tuple[str, str, Tuple[str, ...]]:
    """'Shepherds Lane Jn and Herne Hill 110.3' -> ('Shepherds Lane Jn and Herne Hill', '110.3', ends)."""
    text = " ".join(text.split())
    m = _SECTION_NO.search(text)
    number = m.group(1) if m else ""
    where = text[:m.start()].strip() if m else text
    extra = text[m.end():].strip() if m else ""                  # e.g. 'Thameslink Lines'
    name = where + (f" ({extra})" if extra else "")
    parts = re.split(r"\s+(?:and|to)\s+", where)
    ends = tuple(p.strip(" ,") for p in parts if p.strip(" ,"))
    if len(ends) > 2:                                            # 'A and B and C': the outer two
        ends = (ends[0], ends[-1])
    return name, number, ends


# --------------------------------------------------------------------------- the check
@dataclass
class Clash:
    possession: Possession
    period: Period
    window: Window
    train: str
    day: int                    # the day the train runs (0 = Monday)
    at_a: str                   # time at each end
    at_b: str
    direction: str
    remark: str = ""            # what the remarks mean for this train ('' when there are none)
    outcome: str = ""           # s4remarks.STANDS / CHECK / EXEMPT
    every_line: Optional[bool] = None   # the remarks leave some lines open (else the Blocked text decides)
    line: str = ""              # the line(s) the train runs on through the section, from a VPT
    line_verdict: str = ""      # s4lines.BLOCKED / OPEN / UNKNOWN ('' when no VPT line was found)
    line_why: str = ""
    operator: str = ""          # another operator's train (from its VPT)
    tips_a: Tuple[str, ...] = ()    # the TIPLOCs each end was found as (for the map: rstools.mapdata.possessions)
    tips_b: Tuple[str, ...] = ()
    minutes: Tuple[int, int] = (0, 0)   # minutes from Monday 00:00 the train is at the first and last end

    @property
    def all_lines(self) -> bool:
        return self.possession.every_line if self.every_line is None else self.every_line


@dataclass
class CheckResult:
    clashes: List[Clash]
    not_found: Dict[str, List[str]]          # place name -> sections it ends
    checked: int                             # possession rows checked
    trains: int
    periods: List[Period]
    warnings: List[str]
    exempt: List[Clash] = field(default_factory=list)          # clashes the remarks lift
    skipped: List[Tuple[str, str]] = field(default_factory=list)   # (train, why it was not checked)
    by_line: int = 0                         # clashes a VPT's running lines settled (blocked or open)
    other_trains: int = 0                    # trains of other operators checked
    placed: List[Tuple[Possession, List[Tuple[str, ...]]]] = field(default_factory=list)   # each possession checked,
    #                                                                   its ends' TIPLOCs (for the map)
    routes: Dict[str, List[str]] = field(default_factory=dict)  # place not found -> each note's line of route
    looked: int = 0                          # train versions looked at
    out_of_date: int = 0                     # possession rows whose periods are outside the timetable's dates
    stale: str = ""                          # what the rules do not cover of the timetable's dates
    look: List[str] = field(default_factory=list)   # what left out needs a look: windows not read (or read as very
    #                                                 long) on a section the timetable's trains use. The rest is routine

    def nothing(self) -> str:
        """Why the check checked nothing at all, in words; '' when it checked something. 'No clashes' is said only
        when there is something it is true of."""
        if self.checked and self.looked:
            return ""
        why = ("the XML has no train to check" if self.checked or not self.looked else
               "the Section 4 periods are outside the timetable's dates" if not self.periods else
               "no Section 4 section is between places in the XML")
        return f"Nothing was checked: {why}."

    def not_found_rows(self) -> List[list]:
        """Places Not Checked by line of route: [line of route, place, sections, e.g.], a place on two lines of
        route once under each with the sections there (planners look a line of route up as a whole)."""
        grouped: Dict[Tuple[str, str], List[str]] = {}
        for place, notes in self.not_found.items():
            lines = self.routes.get(place, [])
            for i, note in enumerate(notes):
                grouped.setdefault((lines[i] if i < len(lines) else "", place), []).append(note)
        return [[route, place, len(v), "; ".join(v[:6]) + (" ..." if len(v) > 6 else "")]
                for (route, place), v in sorted(grouped.items(), key=lambda kv: (kv[0][0] == "",
                                                                                kv[0][0].casefold(),
                                                                                kv[0][1].casefold()))]


def maint_trains(plan) -> Set[str]:
    """Trains worked by a MAINT (maintenance) unit diagram."""
    return {m.train for d in getattr(plan, "diagrams", []) if (d.fleet or "").upper() == "MAINT"
            for m in d.moves if m.train}


def skip_reason(t, maint: Set[str]) -> str:
    """Why a train is left out of the check ('' if it is checked): runs as required and not a passenger train,
    or worked by a MAINT diagram."""
    if t.id in maint:
        return "On a MAINT diagram"
    if getattr(t, "rar", "") and not t.passenger:
        return f"Runs as required, not a passenger train ({t.rar})"
    return ""


def _alternatives(name: str) -> List[str]:
    """Names to try for an EAS place: 'Battersea Pier Jn (Grosvenor Bridge Jn)' -> both names;
    'Victoria Eastern' -> 'London Victoria (Eastern)'."""
    out = [name]
    name = re.sub(r"\s*\((?:excl?|exc|inc|incl)\.?\)", "", name, flags=re.I).strip()    # '(Excl.)', '(inc.)'
    out.append(name)
    inner = re.findall(r"\(([^)]+)\)", name)
    base = re.sub(r"\s*\([^)]*\)", "", name).strip()
    if base and base != name:
        out.append(base)
    out += inner
    for n in list(out):
        m = re.match(r"^(.*?)\s+(Eastern|Central)$", n, re.I)
        if m:
            out += [f"London {m.group(1)} ({m.group(2).title()})", f"{m.group(1)} ({m.group(2).title()})"]
        if not n.lower().startswith("london "):
            out.append("London " + n)
        out.append(re.sub(r"(\s+(station|stn|area|sidings?|platforms?))+$", "", n, flags=re.I))
        out.append(re.sub(r"\bJunction\b", "Jn", n))
    return list(dict.fromkeys(o for o in out if o))


def _times_of(t) -> Dict[str, List[Tuple[int, int]]]:
    times: Dict[str, List[Tuple[int, int]]] = {}
    for n, c in enumerate(t.calls):
        tm = c.dep if c.dep is not None else c.arr
        if tm is not None:
            times.setdefault(c.loc, []).append((n, tm // 60))
    return times


def _lines_between(vt, tips_a: Set[str], tips_b: Set[str], minute: int, day: int) -> Optional[List[str]]:
    """The line codes of the legs of VPT train `vt` between the section's ends, or None when the train is not at
    the first end at `minute` on `day`."""
    if day not in vt.days:
        return None
    times = _times_of(vt)
    hit_a = [x for tip in tips_a for x in times.get(tip, []) if (x[1] - minute) % 1440 == 0]
    hit_b = [x for tip in tips_b for x in times.get(tip, [])]
    if not hit_a or not hit_b:
        return None
    ia = min(hit_a)[0]
    ib = min(hit_b, key=lambda x: abs(x[0] - ia))[0]
    return list(line_codes(vt, ia, ib).values())


def _in_window(s: float, e: float, start: float, end: float) -> bool:
    """A train there from minute `s` to `e` is in a window open from `start` until `end`. A train passing in a
    single minute (`s == e`) is in it at the minute the window opens, not at the minute it closes (LOW-143)."""
    if s == e:
        return start <= s < end
    return s < end and e > start


def check(plan, statement: Statement, lines=None, others=()) -> CheckResult:
    """The trains in `plan` (stationbook.read_plan) running over a Section 4 section in one of its windows.
    `lines`: the same timetable as a VPT plan, whose running lines settle the clashes where only some lines are
    blocked. `others`: other operators' VPT or F3 print plans,
    whose trains are checked too (marked with their operator)."""
    from rstools.statspack.seats import Stations
    stations = Stations(plan.locations)
    cache: Dict[str, Set[str]] = {}

    def tips(name: str) -> Set[str]:
        if name not in cache:
            found: Set[str] = set()
            for alt in _alternatives(name):
                found = stations.find(alt)
                if found:
                    break
            cache[name] = found
        return cache[name]

    start, end = _plan_dates(plan)
    periods = {}
    for p in statement.possessions:
        for per in p.periods:
            periods[(per.name, per.start)] = per
    used = [per for per in sorted(periods.values(), key=lambda x: x.start)
            if not start or not end or (per.start <= end and per.end >= start)]
    used_keys = {(p.name, p.start) for p in used}
    # each train version: the times it reaches each place, by day
    versions = []
    rivals: Dict[int, List[Any]] = {}                      # each version: the other versions of the same train
    maint = maint_trains(plan)
    skipped: Dict[str, str] = {}
    for vs in plan.trains.values():
        for t in vs:
            why = skip_reason(t, maint)
            if why:
                skipped[t.id] = why
                continue
            versions.append((t, _times_of(t)))
            rivals[id(t)] = _versions_of(t, vs)
    for other in others:                                   # other operators: nothing says RAR or MAINT, all checked
        op = other.operator or os.path.splitext(os.path.basename(other.path))[0][:12]
        for vs in other.trains.values():
            for t in vs:
                same = _versions_of(t, vs)
                if not t.operator:                  # an F3 print names each train's own operator
                    t = copy.copy(t)                # the plan may be shared with the file cache: never change it
                    t.operator = op
                versions.append((t, _times_of(t)))
                rivals[id(t)] = same
    by_id: Dict[str, List[Any]] = {}
    for vs in (lines.trains.values() if lines is not None else ()):
        for vt in vs:
            by_id.setdefault(vt.id, []).append(vt)
    clashes: List[Clash] = []
    found: List[Tuple[int, Any, int]] = []
    not_found: Dict[str, List[str]] = {}
    routes: Dict[str, List[str]] = {}
    checked = out_of_date = 0
    placed: List[Tuple[Possession, List[Tuple[str, ...]]]] = []
    # lines of route the timetable reaches: a section between two places both in the XML. A section of one place
    # ('Reedham Station Area') is checked only on such a line: matched by its name alone, it found another station
    # of the same name (Reedham in Surrey for the Norwich - Lowestoft line, BUG-11)
    reached = {p.route for p in statement.possessions if len(p.ends) > 1 and all(tips(e) for e in p.ends)}
    for p in statement.possessions:
        pers = [per for per in p.periods if (per.name, per.start) in used_keys]
        if not pers:
            out_of_date += 1
            continue
        ends = [tips(e) for e in p.ends]
        missing = [e for e, f in zip(p.ends, ends) if not f]
        if not missing and len(p.ends) == 1 and p.route not in reached:
            note = (f"{p.number} {p.section} (no other place on this line of route is in the XML: the one found "
                    "may be another station of the same name)")
            if note not in not_found.setdefault(p.ends[0], []):
                not_found[p.ends[0]].append(note)
                routes.setdefault(p.ends[0], []).append(p.route)
            continue
        if missing:
            for e in missing:
                not_found.setdefault(e, []).append(f"{p.number} {p.section}")
                routes.setdefault(e, []).append(p.route)
            continue
        checked += 1
        placed.append((p, [tuple(sorted(e)) for e in ends]))
        want = p.direction
        for t, times in versions:
            hit_a = [x for tip in ends[0] for x in times.get(tip, [])]
            hit_b = [x for tip in ends[-1] for x in times.get(tip, [])] if len(ends) > 1 else hit_a
            if not hit_a or not hit_b:
                continue
            # the visits to the two ends next to each other in its journey (a train calling at an end twice, or
            # coming back round, is judged on the run between them, not from its first call at each)
            (ia, ta), (ib, tb) = min(((a, b) for a in hit_a for b in hit_b),
                                     key=lambda ab: (abs(ab[0][0] - ab[1][0]), ab[0][0]))
            direction = "" if len(ends) == 1 or ia == ib else ("Down" if ia < ib else "Up")
            if want and direction and direction != want:
                continue
            lo, hi = min(ta, tb), max(ta, tb)
            for day in t.days:
                for w in p.windows:
                    s, e = day * 1440 + lo, day * 1440 + hi
                    if not any(_in_window(s, e, w.start + k, w.end + k) for k in (-WEEK, 0, WEEK)):
                        continue
                    for per in pers:
                        if not _valid_in(t, per, start, end) or _superseded(t, day, per, rivals.get(id(t), ()),
                                                                           start, end):
                            continue
                        c = Clash(p, per, w, t.id, day, _when(day, ta), _when(day, tb), direction, operator=t.operator,
                                  tips_a=tuple(sorted(ends[0])), tips_b=tuple(sorted(ends[-1])),
                                  minutes=(day * 1440 + lo, day * 1440 + hi))
                        if not p.every_line:
                            codes = _vpt_lines(t, by_id, ends, ta, day) if t.operator == "" else \
                                [x for _i, x in sorted(line_codes(t, ia, ib).items())]
                            if codes is not None:
                                c.line_verdict, c.line_why = line_verdict(p.blocked, codes)
                                c.line = ", ".join(dict.fromkeys(codes))
                        clashes.append(c)
                        found.append((len(clashes) - 1, t, lo))
    # one row per train, day, possession and period (a train in two windows of the same night once). Nothing a
    # reader gives names a train for certain (a CIF file's trains share headcodes; the UID is not kept), so two
    # trains are one only where the row would read the same: the operator, the ID, the direction and the time at
    # each end
    seen, unique = set(), []
    for i, c in enumerate(clashes):
        key = (id(c.possession), c.period.name, c.operator, c.train, c.day, c.direction, c.minutes)
        if key not in seen:
            seen.add(key)
            unique.append(i)
    info = {i: (t, lo) for i, t, lo in found}
    kept, exempt = _apply_remarks([clashes[i] for i in unique], [info[i] for i in unique], tips, versions)
    settled = 0
    for c in list(kept):                                  # the running lines of a VPT settle some clashes
        if c.line_verdict == S4L.BLOCKED:
            c.every_line, settled = True, settled + 1
            c.remark = (c.remark + "; " if c.remark else "") + c.line_why
        elif c.line_verdict == S4L.OPEN:
            kept.remove(c)
            c.outcome, c.remark, settled = R_EXEMPT, (c.remark + "; " if c.remark else "") + c.line_why, settled + 1
            exempt.append(c)
    of = {id(clashes[i]): info[i][0] for i in unique}
    trains = _count_trains([(c, of[id(c)]) for c in kept], start, end)
    warnings = []
    if not_found:
        warnings.append(f"{plural(len(not_found), 'place')} in the Section 4 tables "
                        f"{agree(len(not_found), 'is', 'are')} not in the XML (see 'Not "
                        "Checked'), so those sections were not checked – most are lines GTR does not run on.")
    if skipped:
        warnings.append(f"{plural(len(skipped), 'train')} {agree(len(skipped), 'was', 'were')} not checked (runs as "
                        "required and not passenger, or on a "
                        "MAINT diagram) – see 'Trains Not Checked'.")
    other_trains = _count_trains([(c, of[id(c)]) for c in kept if c.operator], start, end)
    return CheckResult(kept, not_found, checked, trains, used, warnings, exempt, sorted(skipped.items()), settled,
                       other_trains, placed, routes, len(versions), out_of_date,
                       look=_worth_a_look(statement, tips, reached, [times for _t, times in versions]))


def _worth_a_look(statement: Statement, tips: Callable[[str], Set[str]], reached: Set[str],
                  journeys: Sequence[Dict[str, List[Tuple[int, int]]]]) -> List[str]:
    """The statement's warnings that matter to this timetable: a window that could not be read (or was read as very
    long) only where one of its trains runs through the section, whatever the day; any other warning always. A
    section none of the rows read name is taken as used, as nothing says where it is."""
    ends_of: Dict[Tuple[str, str], Set[Tuple[str, Tuple[str, ...]]]] = {}
    for p in statement.possessions:
        for source in ("", p.source):
            ends_of.setdefault((p.number, source), set()).add((p.route, p.ends))

    def used(route: str, ends: Tuple[str, ...]) -> bool:
        if len(ends) == 1 and route not in reached:            # (another station of the same name: see check)
            return False
        places = [tips(e) for e in ends]
        return all(places) and any(all(any(tip in times for tip in tip_set) for tip_set in places)
                                   for times in journeys)

    out = []
    for w in statement.warnings:
        m = _WINDOW_SAID.match(w)
        if m:
            where = ends_of.get((m[1], m[2])) or ends_of.get((m[1], ""))
            if where and not any(used(route, ends) for route, ends in where):
                continue
        out.append(w)
    return out


def _count_trains(clashes: Sequence[Tuple[Clash, Any]], start, end) -> int:
    """How many trains these clashes (each with its train version) are of. Versions of one train ID are one train,
    except two that both run on a day of the same dates, neither a stronger version of the other: those are two
    trains sharing a headcode, as a CIF file's do."""
    from rstools.statspack.model import plan_rank

    def meet(x, y) -> bool:
        ax, bx = _date(getattr(x, "valid_from", "")) or start, _date(getattr(x, "valid_until", "")) or end
        ay, by = _date(getattr(y, "valid_from", "")) or start, _date(getattr(y, "valid_until", "")) or end
        return (bool(set(x.days) & set(y.days))
                and plan_rank(getattr(x, "plan", "")) == plan_rank(getattr(y, "plan", ""))
                and not (ax and by and ax > by) and not (ay and bx and ay > bx))
    trains: Dict[Tuple[str, str], List[List[Any]]] = {}        # each ID's trains, each the versions put to it
    done: Set[int] = set()
    for c, t in clashes:
        if id(t) in done:
            continue
        done.add(id(t))
        known = trains.setdefault((c.operator, c.train), [])
        home = next((g for g in known if not any(meet(t, o) for o in g)), None)
        if home is None:
            known.append([t])
        else:
            home.append(t)
    return sum(len(g) for g in trains.values())


def _vpt_lines(t, by_id, ends, minute: int, day: int) -> Optional[List[str]]:
    """The line codes for XML train `t` from our own VPT (None when no VPT train matches it)."""
    for vt in by_id.get(t.id, []):
        codes = _lines_between(vt, ends[0], ends[-1], minute, day)
        if codes is not None:
            return codes
    return None


def _apply_remarks(clashes: List[Clash], info, tips, versions) -> Tuple[List[Clash], List[Clash]]:
    """Each clash's possession remarks applied to its train: (clashes that stand, clashes the remarks lift)."""
    from . import s4remarks as R
    rules: Dict[int, R.Remarks] = {}
    kept: List[Clash] = []
    exempt: List[Clash] = []
    by_head: Dict[str, List[Tuple[Any, Dict[str, List[Tuple[int, int]]]]]] = {}
    for t, times in versions:
        by_head.setdefault(t.id[:4].upper(), []).append((t, times))
    for c, (t, _lo) in zip(clashes, info):
        p = c.possession
        if id(p) not in rules:
            rules[id(p)] = R.parse_remarks(p.remarks)
        r = rules[id(p)]
        if not r.text:
            kept.append(c)
            continue
        end_tips = set().union(*(tips(e) for e in p.ends))

        def other_time(hc: str, near: int, end_tips=end_tips) -> Optional[int]:
            """The named train's passage of the section nearest minute `near` of the week (the window's start or
            end), on whichever day it runs; None when it has none within half a day of it."""
            best = None
            for ot, otimes in by_head.get(hc[:4].upper(), []):
                at = [tm for tip in end_tips for _n, tm in otimes.get(tip, [])]
                if not at:
                    continue
                for day in ot.days:
                    for k in (-WEEK, 0, WEEK):
                        m = day * 1440 + min(at) + k
                        if abs(m - near) <= 720 and (best is None or abs(m - near) < abs(best - near)):
                            best = m
            return best
        # the window as the train meets it: in the week the train's own minutes are counted in
        s, e = c.minutes
        k = next((k for k in (0, -WEEK, WEEK) if _in_window(s, e, c.window.start + k, c.window.end + k)), 0)
        view = R.TrainView(t.id, [x.loc for x in t.calls], _date(t.valid_from), _date(t.valid_until), s,
                           other_time, (c.window.start + k, c.window.end + k))
        v = R.apply(r, view, tips)
        c.remark, c.outcome, c.every_line = v.text, v.outcome, v.every_line
        (exempt if v.outcome == R.EXEMPT else kept).append(c)
    return kept, exempt


def _date(s: str) -> Optional[date]:
    """'2027-05-16' (or the start of '2027-05-16T00:00:00') as a date; None for anything else."""
    try:
        return datetime.strptime((s or "")[:10], "%Y-%m-%d").date()
    except ValueError:
        return None


def _plan_dates(plan) -> Tuple[Optional[date], Optional[date]]:
    return _date(getattr(plan, "start", "")), _date(getattr(plan, "end", ""))


def _valid_in(t, per: Period, start, end) -> bool:
    """The train version runs at some time in the period (its own dates, else the XML's)."""
    a = _date(getattr(t, "valid_from", "")) or start
    b = _date(getattr(t, "valid_until", "")) or end
    if a and per.end < a:
        return False
    if b and per.start > b:
        return False
    return True


def _versions_of(t, trains: Sequence[Any]) -> List[Any]:
    """Of the trains with t's ID, the versions of the train t is (itself included): all of them in Attune's files,
    where an ID is one train's; those with its UID in a CIF, where the ID is only the headcode."""
    return [o for o in trains if o.uid == t.uid]


def _superseded(t, day: int, per: Period, rivals, start, end) -> bool:
    """A stronger version of the same train (STP or draft over LTP: plan_rank, the one rule) runs on `day` for the
    whole of the time this version runs in the period, so this one does not run then."""
    from rstools.statspack.model import plan_rank
    mine = plan_rank(getattr(t, "plan", ""))
    a = max(filter(None, (_date(getattr(t, "valid_from", "")) or start, per.start)))
    b = min(filter(None, (_date(getattr(t, "valid_until", "")) or end, per.end)))
    for o in rivals:
        if o is t or day not in o.days or plan_rank(getattr(o, "plan", "")) <= mine:
            continue
        oa = _date(getattr(o, "valid_from", "")) or start
        ob = _date(getattr(o, "valid_until", "")) or end
        if oa and ob and oa <= a and ob >= b:
            return True
    return False


def _hhmm(minutes: int) -> str:
    from rstools.clock import hhmm
    return hhmm(minutes)


def _when(day: int, minutes: int) -> str:
    """'Tue 0008': the train's time on the day it falls (a train of Monday night reaches here on Tuesday)."""
    return f"{DAY_SHORT[(day + minutes // 1440) % 7]} {_hhmm(minutes)}"


# --------------------------------------------------------------------------- output
_CLASH_HEAD = ["Clash", "Line of route", "Section", "Between", "Period", "Night", "Possession", "Available",
               "Blocked", "Train", "Train runs", "First place", "Time there", "Second place", "Time there",
               "Direction", "Remarks", "Remarks for this train", "Line used (VPT)", "Operator"]
_CLASH_WIDTHS = [20, 28, 9, 34, 16, 10, 24, 14, 30, 9, 8, 22, 10, 22, 10, 9, 40, 50, 16, 14]


def clash_row(c: Clash) -> list:
    p = c.possession
    return ["Every line blocked" if c.all_lines else "Some lines: check the line used", p.route, p.number,
            p.section, c.period.name, p.night, c.window.text, p.available, p.blocked or "-", c.train,
            DAY_SHORT[c.day], p.ends[0], c.at_a, p.ends[-1], c.at_b, c.direction or "-", p.remarks or "-",
            c.remark or "-", c.line or "-", c.operator or "-"]


def _clash_order(c: Clash):
    return (not c.all_lines, c.possession.route, _num_key(c.possession.number), c.period.start, c.day, c.at_a)


_WINDOW_NOTE = re.compile(r"(Section .+?) \((.+)\): the possession (window '.*') (could not be read|is longer than \d+ "
                          r"days) and was not checked\.$", re.S)
_CHECKED_AS_READ = "checked as read"
_WINDOW_SAID = re.compile(r"Section (\S+) \((.+?)\): the possession window ", re.S)     # its number, file and page


def not_checked_rows(result: CheckResult, statement: Statement) -> List[list]:
    """The 'Not Checked' sheet: everything the check left out and why, [what, why, where to look]: each possession
    window that could not be read, then the rows, sections and trains left out, with the sheet that lists them."""
    rows: List[list] = []
    if result.nothing():
        why = result.nothing().split(": ", 1)[1].rstrip(".")
        rows.append(["Everything", why[:1].upper() + why[1:], ""])
    if result.stale:
        rows.append(["Dates the rules do not cover", result.stale, ""])
    for w in statement.warnings:
        m = _WINDOW_NOTE.match(w)
        if m:
            rows.append([f"{m[1]}, {m[3]}", f"The window {m[4]}", m[2]])
        elif _CHECKED_AS_READ not in w:
            rows.append(["Part of a file", w, ""])
    if result.out_of_date:
        rows.append([plural(result.out_of_date, "possession row"), "Their periods are outside the timetable's dates",
                     ""])
    if result.not_found:
        n = sum(len(v) for v in result.not_found.values())
        rows.append([plural(n, "section end"), "The place is not in the XML", "See 'Places Not Checked'"])
    if result.skipped:
        rows.append([plural(len(result.skipped), "train"), "Runs as required and not passenger, or on a MAINT diagram",
                     "See 'Trains Not Checked'"])
    return rows


def build_workbook(result: CheckResult, statement: Statement, xml: str):
    from .s4remarks import CHECK
    from .xlstyle import add_sheet, new_workbook, print_setup
    wb = new_workbook()
    by_section: Dict[str, int] = {}
    for c in result.clashes:
        by_section[f"{c.possession.number} {c.possession.section}"] = by_section.get(
            f"{c.possession.number} {c.possession.section}", 0) + 1
    every = sum(1 for c in result.clashes if c.all_lines)
    to_check = sum(1 for c in result.clashes if c.outcome == CHECK)
    summary = [["Trains in a Section 4 possession window", result.trains],
               ["Clashes (train, day, section and period)", len(result.clashes)],
               ["...where every line of the section is blocked", every],
               ["...where only some lines are blocked (check the line the train uses)", len(result.clashes) - every],
               ["...whose remarks need checking by hand", to_check],
               ["Clashes lifted by the remarks (see 'Exempt')", len(result.exempt)],
               ["Trains not checked (see 'Trains Not Checked')", len(result.skipped)],
               ["Clashes settled by the running lines in a VPT", result.by_line],
               ["Trains of other operators in the clashes", result.other_trains],
               ["Sections with clashes", len(by_section)],
               ["Possession rows checked", result.checked],
               ["Possession rows read", len(statement.possessions)],
               ["Places not in the XML (sections not checked)", len(result.not_found)]]
    add_sheet(wb, "Summary", ["Figure", "Count"], summary, [62, 12], center=[2],
              fills={2: "bad" if every else "review" if result.nothing() else "ok",
                     4: "review" if to_check or result.nothing() else "ok"})
    rows: List[list] = []
    fills: Dict[int, str] = {}
    for c in sorted(result.clashes, key=_clash_order):
        if c.all_lines:
            fills[len(rows)] = "bad"
        elif c.outcome == CHECK:
            fills[len(rows)] = "review"
        rows.append(clash_row(c))
    print_setup(add_sheet(wb, "Clashes", _CLASH_HEAD, rows, _CLASH_WIDTHS, fills=fills,
                          center=[3, 10, 11, 13, 15, 16]), one_wide=True)
    ex = [clash_row(c) for c in sorted(result.exempt, key=_clash_order)]
    print_setup(add_sheet(wb, "Exempt", _CLASH_HEAD, ex, _CLASH_WIDTHS, center=[3, 10, 11, 13, 15, 16]), one_wide=True)
    add_sheet(wb, "Not Checked", ["What was not checked", "Why", "Where"], not_checked_rows(result, statement),
              [44, 80, 40])
    add_sheet(wb, "Trains Not Checked", ["Train", "Why it was not checked"], [list(x) for x in result.skipped],
              [12, 80])
    sec_rows = [[k, v] for k, v in sorted(by_section.items(), key=lambda kv: (-kv[1], kv[0]))]
    add_sheet(wb, "By Section", ["Section", "Clashes"], sec_rows, [60, 10], center=[2])
    add_sheet(wb, "Places Not Checked", ["Line of route", "Place in Section 4", "Sections", "e.g."],
              result.not_found_rows(), [40, 36, 10, 90], center=[3])
    audit = [["Timetable (Attune XML)", os.path.basename(xml)]]
    audit += [["Section 4", os.path.basename(f)] for f in statement.files]
    audit += [["Periods checked", "; ".join(f"{p.name} ({p.start:%d/%m/%Y} to {p.end:%d/%m/%Y})"
                                            for p in result.periods) or "None"],
              ["How", "A train clashes when it calls at or passes both ends of a section, on a day and in a period "
                      "the possession applies to, at a time inside the possession window. Where only the Down "
                      "or Up line is blocked, trains are taken as Down when they reach the first-named place "
                      "first. The XML has no line codes, so a train on a line left open (e.g. the fast lines "
                      "when the slow lines are blocked) is still listed: check the Blocked column."],
              ["Remarks", "Each possession's remarks are applied to the train: excepted train types (e.g. ECS, "
                          "passenger, freight), named trains or headcodes, 'after / until passage of' a train, "
                          "access to a depot via a route (the train must go to or from the depot and pass the "
                          "route), dates, and lines left open. A lifted clash is on 'Exempt' with the reason; a "
                          "remark that needs checking by hand (weeks, other possessions, unknown wording) keeps "
                          "the clash and says so."],
              ["Running lines (VPT)",
               "With a VPT of this timetable, a clash where only some lines are blocked is settled by the line the "
               "train runs on through the section: on a blocked line it stands as an 'every line' clash; on a line "
               "that is not blocked it is listed on 'Exempt'; where the line is not known it stays 'check the line "
               "used'. " + S4L.CODE_TEXT],
              ["Not checked", "Trains that run as required (unless they are passenger trains) and trains worked "
                              "by a MAINT diagram (see 'Trains Not Checked')."]]
    add_sheet(wb, "What Was Compared", ["Item", "Detail"], audit, [26, 110])
    return wb


from rstools.naming import natural_key  # noqa: E402 (one rule, kept with the names)

_num_key = natural_key


def run_check(xml: str, pdfs: Sequence[str], out_dir: str, name: str = "", fmt: str = "xlsx",
              progress=lambda f, m: None, log=lambda m: None, vpt: str = "", others: Sequence[str] = ()):
    """Read the XML and the Section 4 PDFs - or, with no PDFs, the Section 4 rule set in use (Settings >
    Section 4 rules) - check, and save the report. `vpt`: a VPT of the same timetable, for the running lines;
    `others`: other operators' VPTs or Attune Single Train Report (F3) prints, whose trains are checked
    too. Returns (path, result, statement, plan start)."""
    from rstools.stationbook import StationBookError, plan_of
    from rstools import naming, rules
    from rstools.fsutil import output_folder
    out_dir = output_folder(out_dir)       # a folder on this PC (blank or a network path: Downloads)
    if pdfs:
        progress(0.05, "Reading the Section 4 PDFs...")
        statement = read_statement(pdfs, log)
    else:
        info = rules.active_set_info()
        stored = rules.load_set() if info else None
        if info is None or stored is None:
            raise Section4Error("Choose the Section 4 PDFs, or add a Section 4 rule set in Settings > "
                                f"Section 4 rules.\n\nThe latest rules can be downloaded from {rules.RULES_URL}")
        statement = stored
        log(f"Section 4 rule set in use: {info['name']}, {plural(len(statement.possessions), 'possession row')}")
    if not statement.possessions:
        raise Section4Error("No Section 4 possessions were found. Use Network Rail's Engineering Access Statement "
                            f"Section 4 (Standard Possession Opportunities) PDFs, from {rules.RULES_URL}")
    progress(0.4, "Reading the Attune XML...")
    log(f"Reading {os.path.basename(xml)}")
    try:
        plan = plan_of(xml)                        # kept while the file is unchanged: a repeat check is quicker
    except StationBookError as exc:
        raise Section4Error(str(exc))
    own, theirs = None, []
    try:
        if vpt:
            log(f"Reading {os.path.basename(vpt)} for the running lines")
            own = plan_of(vpt)
        for o in others:
            log(f"Reading {os.path.basename(o)} (another operator)")
            theirs.append(plan_of(o))
            for w in theirs[-1].warnings:
                log(warned(w))
    except (StationBookError, PrintError) as exc:
        raise Section4Error(str(exc))
    progress(0.6, "Checking...")
    result = check(plan, statement, own, theirs)
    stale = rules.coverage_warning(statement, plan.start, plan.end)
    if stale:
        result.warnings.insert(0, stale)
        result.stale = stale
        result.look.insert(0, stale)
    progress(0.85, "Saving...")
    from .engine import _out, _save
    path = _out(out_dir, name or naming.clip(f"Section 4 check – {os.path.splitext(os.path.basename(xml))[0]}"),
                fmt)
    _save(build_workbook(result, statement, xml), path)
    return path, result, statement, plan.start
