"""The planners' associations tracker workbook: read as the base, and written again as the next base.

Its SX, SO and Sun tabs have one row per train in an association: columns A-D the RSID's four digits, E-F the
portion ('0' + '1' through, '0' + '2' attaching or detaching), G the headcode, H the partner ('X' on a MAIN row,
which is the through train; an ATT or DET row names both trains, a DET row through train first and an ATT row
portion first), I the departure from its
origin ('hh.mm'), J from, K to, L the station of the association, M the days, N MAIN / ATT / DET, O the planner's
notes. A row whose headcode is in grey or italic font is an association that no longer exists. The 'SN RSID Plan'
tab gives the numbering (the second digit for each station is read from it).

The tool writes P (what this run found about the row) and, from R on, grouped and collapsed, what the next run
needs (the trains' full ids, the station's TIPLOC, the times there, the date indicator). A note in P that the
base's P did not have is new in this timetable and shown in bold red.

A removed association moves to the end of the Removed tab (all three days on it, the day tab each came from in a
hidden column), which keeps every association removed since the first base, and leaves it only if it comes back
into a timetable. Rows greyed on a hand-made base go there too.
"""
from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple

from rstools.plainerror import sentence
from rstools.clock import cell_hhmm, typed_secs
from rstools.fsutil import clean_cell

TABS = ("SX", "SO", "Sun")
KINDS = ("MAIN", "ATT", "DET")
PLAN_TAB = "SN RSID Plan"
# the second RSID digit for each station when the plan tab cannot be read
STATION_DIGITS = {"HHE": "2", "HRH": "3", "WRH": "4", "EBN": "5", "TBD": "6", "BAA": "7", "LEW": "8", "PUR": "9",
                  "RDH": "0"}
CHECK_COL = 16                                  # P: what this run found
CHECK_HEAD = "Check (this run)"
REMOVED = "Removed"                             # the tab of the associations removed in earlier timetables
OLD_REMOVED = " removed"                        # 'SX removed', ...: one per day in 3.42.78 and 3.42.79
REMOVED_HEAD = "Removed"
NEW_HEAD = "New since the base"                 # the last column of a list tab: 'New' on a row the base did not have
EXTRA_COL = 18                                  # R onwards: what the next run needs
EXTRA = ("Through train", "Portion train", "Station TIPLOC", "Through time there", "Portion time there",
         "Date indicator", "Days", "Timetable", "Removed from", "Day tab")


class TrackerError(Exception):
    """A tracker workbook that cannot be read, with the reason."""


@dataclass
class Row:
    tab: str
    row: int
    digits: str                 # A-D, e.g. '1202' ('' when blank)
    portion: str                # F: '1', '2' or ''
    hc: str                     # G
    partner: str                # H ('X' on a MAIN row)
    time: str                   # I, as written ('05.37')
    frm: str
    to: str
    loc: str
    days: str
    kind: str                   # MAIN / ATT / DET ('' when blank)
    note: str                   # O
    live: bool
    extra: Dict[str, str] = field(default_factory=dict)
    check: str = ""             # P, as the run that wrote the base left it
    archived: bool = False      # on the Removed tab


@dataclass
class BaseAssoc:
    """An association on the tracker: its MAIN row and its ATT or DET row."""
    tab: str
    kind: str
    loc: str
    through: str                # headcode (4 characters)
    portion: str
    main: Optional[Row]
    part: Row
    live: bool

    @property
    def key(self) -> Tuple[str, str, str, str, str]:
        return self.tab, self.kind, self.loc, self.through, self.portion


@dataclass
class Tracker:
    path: str
    rows: Dict[str, List[Row]]
    assocs: List[BaseAssoc]
    issues: List[str]
    station_digits: Dict[str, str]
    has_checks: bool = False    # written by the tool (its P column is a run's check), not by hand
    lists: Dict[str, List[Tuple[str, ...]]] = field(default_factory=dict)   # the base's list tabs, by title


def _text(v) -> str:
    if v is None:
        return ""
    if isinstance(v, float) and v.is_integer():
        v = int(v)
    return clean_cell(str(v)).strip()


def _grey(cell) -> bool:
    """Grey or italic font: the tracker's mark for an association that no longer exists."""
    f = cell.font
    if f is None:
        return False
    if f.i:
        return True
    c = f.color
    rgb = c.rgb if c is not None and c.type == "rgb" and isinstance(c.rgb, str) else ""
    if len(rgb) >= 6:
        r, g, b = (int(rgb[-6:][i:i + 2], 16) for i in (0, 2, 4))
        return r == g == b and 0x59 <= r <= 0xC0
    return False


def _mins(t: str) -> Optional[int]:
    """The Time column ('05.37', '05:37', '1510' as typed on some rows) as minutes after midnight; None when it is
    not a time (05.70, 27.15)."""
    secs = typed_secs(t)
    return None if secs is None else secs // 60


def _time(v) -> str:
    """The Time column as 'hh.mm' (Excel may hold it as text '05.37', a number 5.37 or a time). A whole number from
    25 up is a time typed without its point, 1510 or 0030 (Excel keeps 30): it is read as HHMM, as the text is. An
    Excel time (a time, an [h]:mm timedelta, or a time past 24:00 that openpyxl dates 1899) is read by
    clock.cell_hhmm, so 24:30 is 00.30."""
    import datetime
    if isinstance(v, (datetime.time, datetime.timedelta)) or (isinstance(v, datetime.datetime) and v.year < 1900):
        got = cell_hhmm(v)
        if got is not None:
            return f"{got[:2]}.{got[2:4]}"          # (to the minute, as the column is written)
    if isinstance(v, (int, float)) and not isinstance(v, bool) and float(v).is_integer() and 25 <= v <= 2400:
        h, m = divmod(int(v), 100)
        return f"{h:02d}.{m:02d}"
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        h, m = divmod(round(float(v) * 100), 100)
        return f"{h:02d}.{m:02d}"
    return _text(v)


def station_digits(wb) -> Dict[str, str]:
    """The second RSID digit for each station, from the plan tab's '2nd Digit' row ('2 (Split/Att HHE)')."""
    got: Dict[str, str] = {}
    ws = next((w for w in wb.worksheets if w.title.strip().lower() == PLAN_TAB.lower()), None)
    if ws is not None:
        for row in ws.iter_rows(values_only=True):
            for v in row:
                m = re.match(r"\s*(\d)\s*\(\s*split\s*/\s*att\s+([A-Z]{3})\s*\)", _text(v), re.I)
                if m:
                    got[m.group(2).upper()] = m.group(1)
    return got or dict(STATION_DIGITS)


def tab_of(title: str) -> str:
    t = title.strip().lower()
    return {"sx": "SX", "so": "SO", "sun": "Sun", "su": "Sun", "suo": "Sun"}.get(t, "")


def sheet_of(title: str) -> Tuple[str, bool]:
    """(day tab, removed) for a tracker sheet: ('*', True) for the Removed tab, whose rows give their own day tab;
    ('', False) for any other sheet."""
    t = title.strip()
    if t.lower() == REMOVED.lower():
        return "*", True
    if t.lower().endswith(OLD_REMOVED):
        tab = tab_of(t[:-len(OLD_REMOVED)])
        return (tab, True) if tab else ("", False)
    return tab_of(t), False


def _lists(ws) -> List[Tuple[str, ...]]:
    """A list tab's rows as text, without the 'New since the base' column."""
    rows = [tuple(_text(v) for v in r) for r in ws.iter_rows(values_only=True)]
    if not rows:
        return []
    head = list(rows[0])
    cut = head.index(NEW_HEAD) if NEW_HEAD in head else len(head)
    return [r[:cut] for r in rows[1:] if any(r)]


def read(path: str) -> Tracker:
    """The tracker's rows and associations, with what does not fit listed in `issues`."""
    from cwn_compare.loader import LoadError, load_any
    if not os.path.isfile(path):
        raise TrackerError(f"This file could not be found:\n{path}")
    try:
        wb = load_any(path)
    except (LoadError, OSError) as exc:
        raise TrackerError(sentence(exc))
    days = [ws for ws in wb.worksheets if sheet_of(ws.title)[0]]
    if not any(_text(ws.cell(1, 7).value).lower().startswith("headcode") for ws in days):
        # another workbook chosen (a CWN, whose station tabs may include 'SUO', or a train list): not a tracker
        raise TrackerError(f"'{os.path.basename(path)}' is not an associations tracker: it has no "
                           f"{', '.join(TABS[:-1])} or {TABS[-1]} tab with the Headcode columns. Choose the "
                           "associations tracker, or the one the last check saved.")
    rows: Dict[str, List[Row]] = {t: [] for t in TABS}         # by sheet: 'SX', ..., then 'SX removed', ...
    issues: List[str] = []
    found_tabs = set()
    has_checks = False
    lists: Dict[str, List[Tuple[str, ...]]] = {}
    for ws in wb.worksheets:
        tab, archived = sheet_of(ws.title)
        if not tab:
            if ws.title.strip().lower() != PLAN_TAB.lower():
                lists[ws.title.strip()] = _lists(ws)
            continue
        found_tabs.add(tab)
        has_checks = has_checks or _text(ws.cell(1, CHECK_COL).value) in (CHECK_HEAD, REMOVED_HEAD)
        heads = [_text(ws.cell(1, c).value) for c in range(EXTRA_COL, EXTRA_COL + len(EXTRA))]
        for r in range(2, ws.max_row + 1):
            v = [ws.cell(r, c).value for c in range(1, 17)]
            hc = _text(v[6]).upper()
            if not hc and not any(_text(x) for x in v[7:14]):
                continue
            digits = "".join(_text(x) for x in v[0:4])
            row = Row(tab, r, digits, _text(v[5]), hc, _text(v[7]).upper(), _time(v[8]), _text(v[9]).upper(),
                      _text(v[10]).upper(), _text(v[11]).upper(), _text(v[12]).upper(), _text(v[13]).upper(),
                      _text(v[14]), not _grey(ws.cell(r, 7)) and not archived, check=_text(v[15]),
                      archived=archived)
            row.extra = {h: _text(ws.cell(r, EXTRA_COL + i).value) for i, h in enumerate(heads) if h in EXTRA}
            if tab == "*":
                day = row.extra.get("Day tab", "")
                row.tab = day if day in TABS else (_days_tab(row.days) or "SX")
            rows.setdefault(REMOVED if archived else tab, []).append(row)
            if archived:
                continue
            if row.live and not re.fullmatch(r"\d[A-Z]\d\d", hc):
                issues.append(f"{tab} row {r}: '{hc or '(blank)'}' is not a headcode, but the row is not greyed "
                              "out")
                row.live = False                     # read as greyed out: it is not an association
            elif row.live and row.kind not in KINDS:
                issues.append(f"{tab} row {r} ({hc}): Train Portion is '{row.kind}', not MAIN, ATT or DET")
            if row.live and row.time and _mins(row.time) is None:
                issues.append(f"{tab} row {r} ({hc}): Time '{row.time}' is not a time (00.00 to 24.00)")
            night = (_mins(row.time) or 0) < 5 * 60 and bool(row.time)
            if row.live and row.days and _days_tab(row.days) not in ("", tab) and not night:
                issues.append(f"{tab} row {r} ({hc}): days '{row.days}' on the {tab} tab")
    for t in TABS:
        if t not in found_tabs:
            issues.append(f"The tracker has no {t} tab")
    assocs = _pair(rows, issues)
    return Tracker(path, rows, assocs, issues, station_digits(wb), has_checks, lists)


WEEKDAYS = {0, 1, 2, 3, 4}


def _days_tab(days: str) -> str:
    """The tab a row's days belong on: SX for weekdays only, SO for Saturday, Sun for Sunday; '' when they span
    tabs (SuX, FSO, SSuO) or cannot be read. Read by rstools.days; an excepted day other than Saturday or Sunday
    (MX, ThX) is within the weekdays, as the tracker writes it on its SX tab."""
    from rstools.days import days_of_code
    d = days.strip()
    mask = days_of_code(d)
    if not mask:                                # ('Sun', 'Sunday'...: not a code)
        return "Sun" if d.upper().startswith("SU") else ""
    if d.upper().endswith("X") and d.upper() not in ("SX", "SUX", "SSUX"):
        mask &= WEEKDAYS
    if mask == {6}:
        return "Sun"
    if mask == {5}:
        return "SO"
    return "SX" if mask and mask <= WEEKDAYS else ""


def _pair(rows: Dict[str, List[Row]], issues: List[str]) -> List[BaseAssoc]:
    """Each ATT / DET row with its MAIN row: the one on the same sheet and station whose headcode is one of the ATT /
    DET row's two headcodes (the nearest above it first). That headcode is the through train, the other the portion
    (the tracker writes a DET row through train first and an ATT row portion first)."""
    out: List[BaseAssoc] = []
    for tab, rs in rows.items():
        mains = [r for r in rs if r.kind == "MAIN"]
        used = set()
        for p in (r for r in rs if r.kind in ("ATT", "DET")):
            cands = [m for m in mains if m.loc == p.loc and m.hc in (p.hc, p.partner) and id(m) not in used]
            cands.sort(key=lambda m: (m.row > p.row, abs(m.row - p.row)))
            main = cands[0] if cands else None
            if main is not None:
                used.add(id(main))
                through = main.hc
                portion = p.partner if p.hc == through else p.hc
            elif (above := [m for m in mains if m.row == p.row - 1 and m.loc == p.loc and id(m) not in used]):
                main = above[0]                  # the MAIN row just above, its headcode mistyped on one of them
                used.add(id(main))
                through, portion = main.hc, (p.hc if p.kind == "ATT" else p.partner)
                if p.live:
                    issues.append(f"{tab} row {p.row}: the {p.kind} row names {p.partner if p.kind == 'ATT' else p.hc}"
                                  f" as the through train, but the MAIN row above it (row {main.row}) is {main.hc}")
            else:
                through, portion = (p.hc, p.partner) if p.kind == "DET" else (p.partner, p.hc)
                if p.live:
                    issues.append(f"{tab} row {p.row}: {p.kind} {p.hc} / {p.partner} at {p.loc} has no MAIN row")
            out.append(BaseAssoc(p.tab, p.kind, p.loc, through, portion, main, p, p.live))
        for m in mains:
            if id(m) not in used and m.live:
                issues.append(f"{tab} row {m.row}: MAIN {m.hc} at {m.loc} has no ATT or DET row")
    return out


# --------------------------------------------------------------------------- writing
@dataclass
class OutRow:
    """A row of the written tracker: its cells, whether it is live, and the flags this run puts on it."""
    tab: str
    digits: str
    portion: str
    hc: str
    partner: str
    time: str
    frm: str
    to: str
    loc: str
    days: str
    kind: str
    note: str
    live: bool
    flags: List[str] = field(default_factory=list)
    style: str = ""             # 'new', 'changed', 'removed' or ''
    rsid_bad: bool = False
    dwell_bad: bool = False
    extra: Dict[str, str] = field(default_factory=dict)
    order: Tuple = ()
    time_was: str = ""          # the base's time when this run's differs (the new time is highlighted)
    archived: bool = False      # written on the Removed tab
    was_check: Optional[str] = None     # the base row's P, to show which notes are new (None: nothing to compare)

    def check_items(self) -> List[str]:
        return ([f"Time was {self.time_was}"] if self.time_was else []) + self.flags

    def new_items(self) -> List[str]:
        """The notes in P that the base row's P did not have."""
        if self.was_check is None:
            return []
        old = set(split_check(self.was_check))
        return [f for f in self.check_items() if f not in old]


def split_check(text: str) -> List[str]:
    return [t.strip() for t in text.split("; ") if t.strip()]


FILLS = {"new": "FFC6EFCE", "changed": "FFFFEB9C", "removed": "FFF2F2F2", "rsid": "FFFFC7CE", "dwell": "FFFFD8A8",
         "time": "FFBDD7EE", "note": "FFFFF2CC"}
NEW_COLOUR = "FFC00000"         # a note new in this timetable: bold dark red


SUMMARY, SUMMARY_HEAD = "Summary", "What was checked"      # the front tab (Q-020), said again on each run


def write(base_path: str, rows: List[OutRow], extra_tabs: List[Tuple[str, List[str], List[List[str]]]],
          out: str) -> None:
    """The next tracker: the base workbook with its day tabs and the Removed tab written again from `rows` (in
    order), the RSID plan tab and any other tab kept, and `extra_tabs` (title, header, rows) added at the front (in
    place of the base's own lists). A list row whose last cell is under NEW_HEAD and not blank is highlighted."""
    from openpyxl.styles import Font, PatternFill
    from cwn_compare.loader import load_any
    from rstools.xlsave import save_workbook
    wb = load_any(base_path, formulas=True)      # LOW-148: formulas kept (cached values made them their last value)
    bold = Font(bold=True)
    titles = {t[:31].lower() for t, _h, _b in extra_tabs}
    for ws in list(wb.worksheets):
        if ws.title.strip().lower() in titles and (ws.title.strip().lower() != SUMMARY.lower()
                                                   or ws.cell(1, 1).value == SUMMARY_HEAD):
            wb.remove(ws)                         # a base written by the tool: its lists are replaced (a Summary
            #                                       tab only when the tool wrote it, not the planner's own)
    days: Dict[str, Any] = {}
    removed = None
    for ws in list(wb.worksheets):
        tab, archived = sheet_of(ws.title)
        if tab == "*":
            removed = ws
        elif archived:
            wb.remove(ws)                         # 3.42.78-79's tabs per day: their rows go on the one Removed tab
        elif tab:
            days.setdefault(tab, ws)
    if removed is None and days:
        day = next(iter(days.values()))
        removed = wb.create_sheet(REMOVED, max(wb.worksheets.index(w) for w in days.values()) + 1)
        for c in range(1, CHECK_COL):
            src = day.cell(1, c)
            removed.cell(1, c, src.value).font = Font(bold=bool(src.font and src.font.b))
        for k, d in day.column_dimensions.items():
            if d.width:
                removed.column_dimensions[k].width = d.width
    for tab, ws in days.items():
        _write_rows(ws, [o for o in rows if o.tab == tab and not o.archived], CHECK_HEAD)
    if removed is not None:
        gone = [o for o in rows if o.archived]
        for o in gone:
            o.extra["Day tab"] = o.tab
        _write_rows(removed, gone, REMOVED_HEAD)
    for i, (title, header, body) in enumerate(extra_tabs):
        ws = wb.create_sheet(title[:31], i)
        for c, h in enumerate(header, 1):
            ws.cell(1, c, h).font = bold
        marks = bool(header) and header[-1] == NEW_HEAD
        for r, line in enumerate(body, 2):
            for c, v in enumerate(line, 1):
                ws.cell(r, c, clean_cell(str(v)) if v not in (None, "") else None)
            if marks and line and line[-1]:
                for c in range(1, len(header) + 1):
                    ws.cell(r, c).fill = PatternFill("solid", fgColor=FILLS["note"])
                ws.cell(r, len(header)).font = Font(bold=True, color=NEW_COLOUR)
        if body:                                 # filters on every list (New since the base, a tab, a station...)
            from openpyxl.utils import get_column_letter
            ws.auto_filter.ref = f"A1:{get_column_letter(len(header))}{len(body) + 1}"
        for c, h in enumerate(header, 1):
            from openpyxl.utils import get_column_letter
            longest = max([len(str(h))] + [len(str(line[c - 1])) for line in body if len(line) >= c])
            ws.column_dimensions[get_column_letter(c)].width = min(90, max(8, longest + 2))
        _top_view(ws)
    for i, ws in enumerate(wb.worksheets):
        ws.sheet_view.tabSelected = i == 0       # only the first tab selected (no tabs grouped on opening)
    wb.active = 0
    save_workbook(wb, out, trim="")


def _top_view(ws) -> None:
    """Open the sheet at its top with the header row frozen. The base's own view is dropped: its first row shown
    or its selection could be below the rows written now, and LibreOffice then opens the frozen pane down there."""
    from openpyxl.worksheet.views import Selection, SheetView
    old = ws.sheet_view
    ws.views.sheetView[0] = SheetView(zoomScale=old.zoomScale, zoomScaleNormal=old.zoomScaleNormal,
                                      workbookViewId=old.workbookViewId)
    ws.freeze_panes = "A2"
    ws.sheet_view.selection = [Selection(pane="bottomLeft", activeCell="A2", sqref="A2")]


def _fit_ranges(ws, last: int) -> None:
    """A data validation or conditional format reaching the last row of the tab's old list reaches at least row
    `last` of the list written now (LOW-148: it stayed where the old list ended, so a longer list's new rows had
    none). One set up further down (for rows still to come) keeps its own end; one on a few rows is left alone."""
    from cwn_compare.sheetrows import move_ranges
    old = max(ws.max_row, 2)
    move_ranges(ws, lambda r: r if r < old else max(r, last))


def _write_rows(ws, rows: List[OutRow], check_head: str) -> None:
    from openpyxl.cell.rich_text import CellRichText, TextBlock
    from openpyxl.cell.text import InlineFont
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter
    bold = Font(bold=True)
    keep_widths = {k: v.width for k, v in ws.column_dimensions.items()}
    _fit_ranges(ws, len(rows) + 1)
    if ws.max_row > 1:
        ws.delete_rows(2, ws.max_row)
    for c in range(CHECK_COL, EXTRA_COL + len(EXTRA) + 1):
        ws.cell(1, c).value = None
    ws.cell(1, CHECK_COL, check_head).font = bold
    for i, h in enumerate(EXTRA):
        ws.cell(1, EXTRA_COL + i, h).font = bold
    for r, o in enumerate(rows, 2):
        cells = [o.digits[0:1], o.digits[1:2], o.digits[2:3], o.digits[3:4], "0" if o.portion else "",
                 o.portion, o.hc, o.partner, o.time, o.frm, o.to, o.loc, o.days, o.kind, o.note]
        for c, v in enumerate(cells, 1):
            v = clean_cell(v)                        # text from the VPT, XML or base tracker, made safe
            cell = ws.cell(r, c, int(v) if c <= 6 and v.isdecimal() else (v or None))
            if not o.live:
                cell.font = Font(italic=True, color="FF7F7F7F")
        if o.style in FILLS:
            for c in range(7, 15):
                ws.cell(r, c).fill = PatternFill("solid", fgColor=FILLS[o.style])
        if o.rsid_bad:
            for c in range(1, 7):
                ws.cell(r, c).fill = PatternFill("solid", fgColor=FILLS["rsid"])
        if o.time_was:                           # retimed: the new time highlighted, the old one beside it
            ws.cell(r, 9).fill = PatternFill("solid", fgColor=FILLS["time"])
            ws.cell(r, 9).font = Font(bold=True)
        elif o.dwell_bad:
            ws.cell(r, 9).fill = PatternFill("solid", fgColor=FILLS["dwell"])
        items = [clean_cell(t) for t in o.check_items()]
        if items:
            new = {clean_cell(t) for t in o.new_items()}
            cell = ws.cell(r, CHECK_COL)
            if new:                              # notes new in this timetable: bold dark red, the cell filled
                runs: List[Any] = []
                for k, t in enumerate(items):
                    runs += (["; "] if k else []) + [TextBlock(InlineFont(b=True, color=NEW_COLOUR), t) if t in new
                                                     else t]
                cell.value = CellRichText(*runs)
                cell.fill = PatternFill("solid", fgColor=FILLS["note"])
            else:
                cell.value = "; ".join(items)
            cell.alignment = Alignment(wrap_text=False)
        for i, h in enumerate(EXTRA):
            if o.extra.get(h):
                ws.cell(r, EXTRA_COL + i, clean_cell(o.extra[h]))
    for k, w in keep_widths.items():
        if w:
            ws.column_dimensions[k].width = w
    ws.column_dimensions[get_column_letter(CHECK_COL)].width = 60
    first, last = get_column_letter(EXTRA_COL), get_column_letter(EXTRA_COL + len(EXTRA) - 1)
    ws.column_dimensions.group(first, last, hidden=True, outline_level=1)
    _top_view(ws)
