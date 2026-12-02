"""The planners' associations tracker workbook: read as the base, and written again as the next base.

Its SX, SO and Sun tabs have one row per train in an association: columns A-D the RSID's four digits, E-F the
portion ('0' + '1' through, '0' + '2' attaching or detaching), G the headcode, H the partner ('X' on a MAIN row,
which is the through train; an ATT or DET row names both trains, a DET row through train first and an ATT row
portion first), I the departure from its
origin ('hh.mm'), J from, K to, L the station of the association, M the days, N MAIN / ATT / DET, O the planner's
notes. A row whose headcode is in grey or italic font is an association that no longer exists. The 'SN RSID Plan'
tab gives the numbering (the second digit for each station is read from it).

The tool writes P (what this run found about the row) and, from R on, grouped and collapsed, what the next run
needs (the trains' full ids, the station's TIPLOC, the times there, the date indicator).
"""
from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

from rstools.fsutil import clean_cell

TABS = ("SX", "SO", "Sun")
KINDS = ("MAIN", "ATT", "DET")
PLAN_TAB = "SN RSID Plan"
# the second RSID digit for each station when the plan tab cannot be read
STATION_DIGITS = {"HHE": "2", "HRH": "3", "WRH": "4", "EBN": "5", "TBD": "6", "BAA": "7", "LEW": "8", "PUR": "9",
                  "RDH": "0"}
HEADERS = ("X", "X", "X", "X", 0, "X", "Headcode 1", "Headcode 2", "Time", "Dep", "Dest", "Location", "Days Run",
           "Train Portion")
CHECK_COL = 16                                  # P: what this run found
EXTRA_COL = 18                                  # R onwards: what the next run needs
EXTRA = ("Through train", "Portion train", "Station TIPLOC", "Through time there", "Portion time there",
         "Date indicator", "Days", "Timetable")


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
    t = t.strip()
    if t.isdigit() and len(t) in (3, 4):                    # 1510, as typed on some rows
        t = f"{t[:-2]}.{t[-2:]}"
    try:
        h, m = t.replace(":", ".").split(".")[:2]
        return int(h) * 60 + int(m)
    except ValueError:
        return None


def _time(v) -> str:
    """The Time column as 'hh.mm' (Excel may hold it as text '05.37', a number 5.37 or a time)."""
    import datetime
    if isinstance(v, datetime.time):
        return f"{v.hour:02d}.{v.minute:02d}"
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


def read(path: str) -> Tracker:
    """The tracker's rows and associations, with what does not fit listed in `issues`."""
    from cwn_compare.loader import LoadError, load_any
    if not os.path.isfile(path):
        raise TrackerError(f"This file could not be found:\n{path}")
    try:
        wb = load_any(path)
    except (LoadError, OSError) as exc:
        raise TrackerError(str(exc))
    rows: Dict[str, List[Row]] = {t: [] for t in TABS}
    issues: List[str] = []
    found_tabs = set()
    for ws in wb.worksheets:
        tab = tab_of(ws.title)
        if not tab:
            continue
        found_tabs.add(tab)
        heads = [_text(ws.cell(1, c).value) for c in range(EXTRA_COL, EXTRA_COL + len(EXTRA))]
        for r in range(2, ws.max_row + 1):
            v = [ws.cell(r, c).value for c in range(1, 16)]
            hc = _text(v[6]).upper()
            if not hc and not any(_text(x) for x in v[7:14]):
                continue
            digits = "".join(_text(x) for x in v[0:4])
            row = Row(tab, r, digits, _text(v[5]), hc, _text(v[7]).upper(), _time(v[8]), _text(v[9]).upper(),
                      _text(v[10]).upper(), _text(v[11]).upper(), _text(v[12]).upper(), _text(v[13]).upper(),
                      _text(v[14]), not _grey(ws.cell(r, 7)))
            row.extra = {h: _text(ws.cell(r, EXTRA_COL + i).value) for i, h in enumerate(heads) if h in EXTRA}
            rows[tab].append(row)
            if row.live and not re.fullmatch(r"\d[A-Z]\d\d", hc):
                issues.append(f"{tab} row {r}: '{hc or '(blank)'}' is not a headcode, but the row is not greyed "
                              "out")
                row.live = False                     # read as greyed out: it is not an association
            elif row.live and row.kind not in KINDS:
                issues.append(f"{tab} row {r} ({hc}): Train Portion is '{row.kind}', not MAIN, ATT or DET")
            night = (_mins(row.time) or 0) < 5 * 60 and bool(row.time)
            if row.live and row.days and _days_tab(row.days) not in ("", tab) and not night:
                issues.append(f"{tab} row {r} ({hc}): days '{row.days}' on the {tab} tab")
    for t in TABS:
        if t not in found_tabs:
            issues.append(f"The tracker has no {t} tab")
    assocs = _pair(rows, issues)
    return Tracker(path, rows, assocs, issues, station_digits(wb))


def _days_tab(days: str) -> str:
    d = days.upper()
    if d.startswith("SU"):
        return "Sun"
    if d == "SO":
        return "SO"
    if d in ("SX",) or d.endswith("SX") or d.endswith("O") or d.endswith("X"):
        return "SX"
    return ""


def _pair(rows: Dict[str, List[Row]], issues: List[str]) -> List[BaseAssoc]:
    """Each ATT / DET row with its MAIN row: the one on the same tab and station whose headcode is one of the ATT /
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
            out.append(BaseAssoc(tab, p.kind, p.loc, through, portion, main, p, p.live))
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


FILLS = {"new": "FFC6EFCE", "changed": "FFFFEB9C", "removed": "FFF2F2F2", "rsid": "FFFFC7CE", "dwell": "FFFFD8A8",
         "time": "FFBDD7EE"}


def write(base_path: str, rows: List[OutRow], extra_tabs: List[Tuple[str, List[str], List[List[str]]]],
          out: str) -> None:
    """The next tracker: the base workbook with its three day tabs written again from `rows` (in order), the RSID
    plan tab and any other tab kept, and `extra_tabs` (title, header, rows) added at the front."""
    from openpyxl.styles import Alignment, Font, PatternFill
    from cwn_compare.loader import load_any
    from rstools.xlsave import save_workbook
    wb = load_any(base_path)
    bold = Font(bold=True)
    for ws in list(wb.worksheets):
        tab = tab_of(ws.title)
        if not tab:
            continue
        keep_widths = {k: v.width for k, v in ws.column_dimensions.items()}
        if ws.max_row > 1:
            ws.delete_rows(2, ws.max_row)
        for c in range(CHECK_COL, EXTRA_COL + len(EXTRA) + 1):
            ws.cell(1, c).value = None
        ws.cell(1, CHECK_COL, "Check (this run)").font = bold
        for i, h in enumerate(EXTRA):
            ws.cell(1, EXTRA_COL + i, h).font = bold
        r = 2
        for o in (x for x in rows if x.tab == tab):
            cells = [o.digits[0:1], o.digits[1:2], o.digits[2:3], o.digits[3:4], "0" if o.portion else "",
                     o.portion, o.hc, o.partner, o.time, o.frm, o.to, o.loc, o.days, o.kind, o.note]
            for c, v in enumerate(cells, 1):
                cell = ws.cell(r, c, int(v) if c <= 6 and v.isdigit() else (v or None))
                if not o.live:
                    cell.font = Font(italic=True, color="FF7F7F7F")
            if o.style in FILLS:
                for c in range(7, 15):
                    ws.cell(r, c).fill = PatternFill("solid", fgColor=FILLS[o.style])
            if o.rsid_bad:
                for c in range(1, 7):
                    ws.cell(r, c).fill = PatternFill("solid", fgColor=FILLS["rsid"])
            if o.time_was:                       # retimed: the new time highlighted, the old one beside it
                ws.cell(r, 9).fill = PatternFill("solid", fgColor=FILLS["time"])
                ws.cell(r, 9).font = Font(bold=True)
            elif o.dwell_bad:
                ws.cell(r, 9).fill = PatternFill("solid", fgColor=FILLS["dwell"])
            flags = ([f"Time was {o.time_was}"] if o.time_was else []) + o.flags
            if flags:
                ws.cell(r, CHECK_COL, "; ".join(flags)).alignment = Alignment(wrap_text=False)
            for i, h in enumerate(EXTRA):
                if o.extra.get(h):
                    ws.cell(r, EXTRA_COL + i, o.extra[h])
            r += 1
        for k, w in keep_widths.items():
            if w:
                ws.column_dimensions[k].width = w
        from openpyxl.utils import get_column_letter
        ws.column_dimensions[get_column_letter(CHECK_COL)].width = 60
        first, last = get_column_letter(EXTRA_COL), get_column_letter(EXTRA_COL + len(EXTRA) - 1)
        ws.column_dimensions.group(first, last, hidden=True, outline_level=1)
        ws.freeze_panes = "A2"
    for i, (title, header, body) in enumerate(extra_tabs):
        ws = wb.create_sheet(title[:31], i)
        for c, h in enumerate(header, 1):
            ws.cell(1, c, h).font = bold
        for r, line in enumerate(body, 2):
            for c, v in enumerate(line, 1):
                ws.cell(r, c, clean_cell(str(v)) if v not in (None, "") else None)
        for c, h in enumerate(header, 1):
            from openpyxl.utils import get_column_letter
            longest = max([len(str(h))] + [len(str(line[c - 1])) for line in body if len(line) >= c])
            ws.column_dimensions[get_column_letter(c)].width = min(90, max(8, longest + 2))
        ws.freeze_panes = "A2"
    wb.active = 0
    save_workbook(wb, out, trim="")
