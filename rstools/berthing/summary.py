"""The berthing chart's front page: every location with the units leaving (Out) and arriving (In) each day and
every unit there each night (Night), and how many of its sidings and platforms are over their capacity (Full),
with the units of each type on the chart each night against the diagrams the XML has for that type.

Everything on it is an Excel formula over the location sheets, so it follows any change made to the chart in
Excel. Each location sheet gets two sets of hidden columns beside its day columns: the unit text tidied
('L(4 377) 23+05' -> '4 377 23+05'), and a short code for each unit - 'T' (moving that day) or 'B' (standing,
'Berth'), its cars (two digits) and class: 'T04377'. The second row of a coupled pair ('(4 377)') takes the
'T' or 'B' of the row above it. The front page counts and adds up these codes.

The day columns are layout.DAY_COLUMNS: the chart starts with Friday night and ends with the next Saturday.
Friday night and Saturday morning are shown twice; Saturday is read from the pair at the end of the week, the
one where every Saturday departure is written (a stay that began before Friday night leaves only there, see
chart.py)."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Sequence, Tuple

from openpyxl.utils import get_column_letter

SHEET_NAME = "Summary"
DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
# each weekday (0 = Monday): its START and FINISH day columns (0-based in DAY_COLUMNS), and the night before it
START_COL = {0: 5, 1: 7, 2: 9, 3: 11, 4: 13, 5: 15, 6: 3}
FINISH_COL = {0: 6, 1: 8, 2: 10, 3: 12, 4: 14, 5: 2, 6: 4}
NIGHT_BEFORE = {0: 4, 1: 6, 2: 8, 3: 10, 4: 12, 5: 14, 6: 2}
FIRST_DAY_COL = 3               # the location sheets' day columns are C to R
CODE_COL = 21                   # hidden: U onwards, a unit code for each day column
TEXT_COL = 41                   # hidden: AO onwards, the unit text tidied
OVER_FILL = "FFC7CE"            # over capacity (Excel's own light red)
OVER_TEXT = "9C0006"
ODD_FILL = "FFEB9C"             # units in the morning not the units there the night before (light amber)
ODD_TEXT = "9C5700"


@dataclass
class Berth:
    first: int                  # its rows on the location sheet
    last: int
    capacity: Optional[int]     # cars, where its capacity is a number


@dataclass
class LocationSheet:
    title: str                  # the sheet's name in the workbook
    name: str                   # the location, as listed on the front page
    first: int                  # the first and last rows of its berths
    last: int
    berths: List[Berth] = field(default_factory=list)


def unit_key(cars: int, cls: str) -> str:
    """The code part of a unit type: '04377' for a 4-car 377 (as the hidden columns write it). Only letters and
    digits are kept: the key goes inside a formula's quotes."""
    return f"{cars:02d}" + "".join(ch for ch in cls if ch.isascii() and ch.isalnum())[:3]


def diagram_counts(xmls, fleets=None, table=None) -> Dict[Tuple[int, str], int]:
    """The most diagrams of each unit type (cars, class) on any day of the week in the XML(s), STP over LTP as
    the chart has them: a type cannot have more units on the chart in one night than that. `fleets` (a set of
    classes) limits it to one operator's types; MAINT and types the fleet table has no cars for are left out."""
    from collections import Counter
    from .chart import Units
    from .stays import _choose
    units = Units(table)
    per_day: Dict[int, Counter] = {}
    for (day, _key), d in _choose(xmls).items():
        if not d.fleet or d.fleet.upper() == "MAINT" or (fleets is not None and d.fleet not in fleets):
            continue
        f = units.of(d.fleet)
        if f.cars:
            per_day.setdefault(day, Counter())[(f.cars, f.cls)] += 1
    out: Dict[Tuple[int, str], int] = {}
    for counts in per_day.values():
        for k, n in counts.items():
            out[k] = max(out.get(k, 0), n)
    return out


def _put(ws, row: int, col: int, formula):
    """Write one of the front page's own formulas, and mark it as the app's (xlsave.save_workbook stores every
    other formula-looking text as plain text, so nothing copied from an input can run as a formula)."""
    cell = ws.cell(row, col)
    cell.value = formula
    if isinstance(formula, str) and formula.startswith("="):
        ws.parent.__dict__.setdefault("tpt_formulas", {}).setdefault(ws.title, set()).add(cell.coordinate)
    return cell


def _ref(title: str) -> str:
    return "'" + title.replace("'", "''") + "'!"


def _code(day_index: int) -> str:
    return get_column_letter(CODE_COL + day_index)


def add_helpers(ws, sheet: LocationSheet):
    """The hidden columns that read each unit cell of a location sheet (see the module notes). Only the berths'
    own rows get them: rows between berths (a location's banner, its unit counts) are never read as units."""
    for i in range(16):
        data, text, code = (get_column_letter(FIRST_DAY_COL + i), get_column_letter(TEXT_COL + i),
                            get_column_letter(CODE_COL + i))
        for b in sheet.berths:
            for r in range(b.first, b.last + 1):
                x = f"{data}{r}"
                plain = f'SUBSTITUTE(SUBSTITUTE(TRIM({x}),"(",""),")","")'
                # (trimmed again after a leading L: some charts write 'L 5 377 Berth')
                _put(ws, r, TEXT_COL + i, f'=TRIM(IF(LEFT({plain})="L",MID({plain},2,99),{plain}))')
                t = f"{text}{r}"
                space = f'FIND(" ",{t}&" ")'
                berth = f'IF(ISNUMBER(SEARCH("Berth",{x})),"B","T")'
                # the second unit of a coupled pair takes 'moving' or 'standing' from the row above (not on a
                # berth's first row: the row above belongs to another berth)
                above = f'IF(LEFT({code}{r - 1})="B","B","T")'
                moving = berth if r == b.first else f'IF(RIGHT(TRIM({x}))=")",{above},{berth})'
                # a unit: 1 or 2 digits of cars, a space, a 3-digit class ('3 car max' is a note, not a unit)
                cars, cls = f"LEFT({t},{space}-1)", f"MID({t},{space}+1,3)"
                unit = f"ISNUMBER(-{cars})*({space}<4)*ISNUMBER(-{cls})"
                _put(ws, r, CODE_COL + i, f'=IF({unit},{moving}&TEXT({cars},"00")&{cls},"")')
    ws.column_dimensions.group(get_column_letter(CODE_COL), get_column_letter(TEXT_COL + 15), hidden=True)


def _range(sheet: LocationSheet, day_index: int, first: int = 0, last: int = 0) -> str:
    c = _code(day_index)
    return f"{_ref(sheet.title)}{c}{first or sheet.first}:{c}{last or sheet.last}"


def _cars(rng: str) -> str:
    return f'SUMPRODUCT(--(0&MID({rng},2,2)))'


def _cap(cell: str) -> str:
    """A capacity cell as a number, 0 when it is blank or a note (then it is not checked), never an error."""
    return f"IFERROR(--{cell},0)"


def mark_full_berths(ws, sheet: LocationSheet):
    """On the location sheet itself: a siding or platform's cells for a night in light red when the cars on it
    that night are over its capacity."""
    from openpyxl.formatting.rule import FormulaRule
    from openpyxl.styles import Font, PatternFill
    fill, font = PatternFill("solid", fgColor=OVER_FILL), Font(color=OVER_TEXT)
    for b in sheet.berths:
        if not b.capacity:
            continue
        for i in sorted(set(FINISH_COL.values()) | {0}):
            data, code = get_column_letter(FIRST_DAY_COL + i), _code(i)
            cap = _cap(f"$B${b.first}")
            formula = f"AND({cap}>0,{_cars(f'${code}${b.first}:${code}${b.last}')}>{cap})"
            ws.conditional_formatting.add(f"{data}{b.first}:{data}{b.last}",
                                          FormulaRule(formula=[formula], fill=fill, font=font))


def write_sheet(ws, sheets: Sequence[LocationSheet], diagrams: Dict[Tuple[int, str], int], title: str):
    """The front page (see the module notes)."""
    from openpyxl.formatting.rule import CellIsRule, FormulaRule
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
    from openpyxl.worksheet.hyperlink import Hyperlink
    from rstools.fsutil import clean_cell
    bold, centre = Font(name="Calibri", size=10, bold=True), Alignment(horizontal="center", vertical="center")
    plain = Font(name="Calibri", size=10)
    head_fill = PatternFill("solid", fgColor="DDEBF7")
    thin = Side(style="thin", color="BFBFBF")
    box = Border(left=thin, right=thin, top=thin, bottom=thin)
    over = (PatternFill("solid", fgColor=OVER_FILL), Font(color=OVER_TEXT, bold=True))
    odd = (PatternFill("solid", fgColor=ODD_FILL), Font(color=ODD_TEXT, bold=True))
    hide_zero = '0;-0;;@'

    ws["A1"] = clean_cell(f"Summary - {title}" if title else "Summary")
    ws["A1"].font = Font(name="Calibri", size=14, bold=True)
    notes = ["Counts for each location and day, worked out from the location sheets: they change as the chart "
             "is changed in Excel.",
             "Out: units leaving in the morning. In: units arriving at night. Night: every unit there overnight, "
             "including those standing all day. Full: sidings and platforms over their capacity that night.",
             "Red: over capacity (Night: the location's sidings and platforms together; Full: one or more of them, "
             "also shown on its sheet). Amber Out: the number of units there in the morning is not the number there "
             "the night before (a unit appears or vanishes, e.g. one with no next working in the XML)."]
    for i, text in enumerate(notes, start=2):
        ws.cell(i, 1, text).font = plain
    top = len(notes) + 3
    ws.cell(top, 1, "Location").font = bold
    ws.cell(top, 2, "Capacity (cars)").font = bold
    parts = ["Out", "In", "Night", "Full"]
    hidden0 = 3 + 4 * 7 + 1                       # hidden working columns: cars at night, units in the morning,
    for d, day in enumerate(DAYS):                # units the night before
        c = 3 + 4 * d
        ws.cell(top, c, day).font = bold
        ws.merge_cells(start_row=top, start_column=c, end_row=top, end_column=c + 3)
        for k, part in enumerate(parts):
            ws.cell(top + 1, c + k, part).font = bold
    for c in range(1, 3 + 4 * 7):
        for r in (top, top + 1):
            cell = ws.cell(r, c)
            cell.fill, cell.alignment, cell.border = head_fill, centre, box
    ws.merge_cells(start_row=top, start_column=1, end_row=top + 1, end_column=1)
    ws.merge_cells(start_row=top, start_column=2, end_row=top + 1, end_column=2)
    r = top + 1
    for sh in sheets:
        r += 1
        name = clean_cell(sh.name)
        a = ws.cell(r, 1, name)
        a.font = Font(name="Calibri", size=10, bold=True, color="0563C1", underline="single")
        a.hyperlink = Hyperlink(ref=a.coordinate, location=f"{_ref(sh.title)}A1", display=name)
        held = [b for b in sh.berths if b.capacity]           # the berths with a number for their capacity

        def cap(b: Berth, sheet: str = _ref(sh.title)) -> str:
            return _cap(f"{sheet}B{b.first}")
        _put(ws, r, 2, f"=SUM({','.join(cap(b) for b in held)})" if held else None).font = plain
        for d in range(7):
            c = 3 + 4 * d
            out_rng, in_rng = _range(sh, START_COL[d]), _range(sh, FINISH_COL[d])
            _put(ws, r, c, f'=COUNTIF({out_rng},"T*")')
            _put(ws, r, c + 1, f'=COUNTIF({in_rng},"T*")')
            _put(ws, r, c + 2, f'=COUNTIF({in_rng},"?*")')
            night = {id(b): _cars(_range(sh, FINISH_COL[d], b.first, b.last)) for b in held}
            full = [f"({cap(b)}>0)*({night[id(b)]}>{cap(b)})" for b in held]
            _put(ws, r, c + 3, "=" + "+".join(full) if full else None)
            h = hidden0 + 3 * d
            # cars that night on the berths with a capacity (a berth whose capacity is a note is left out of both)
            capped = [f"({cap(b)}>0)*{night[id(b)]}" for b in held]
            _put(ws, r, h, "=" + "+".join(capped) if capped else 0)
            _put(ws, r, h + 1, f'=COUNTIF({out_rng},"?*")')                         # there in the morning
            _put(ws, r, h + 2, f'=COUNTIF({_range(sh, NIGHT_BEFORE[d])},"?*")')    # there the night before
            for k in range(4):
                cell = ws.cell(r, c + k)
                cell.font, cell.alignment, cell.border, cell.number_format = plain, centre, box, hide_zero
        ws.cell(r, 1).border = ws.cell(r, 2).border = box
        ws.cell(r, 2).alignment = centre
    last = r
    if sheets:
        r += 1
        ws.cell(r, 1, "All locations").font = bold
        for c in range(2, 3 + 4 * 7):
            col = get_column_letter(c)
            cell = _put(ws, r, c, f"=SUM({col}{top + 2}:{col}{last})")
            cell.font, cell.alignment, cell.border, cell.number_format = bold, centre, box, hide_zero
        ws.cell(r, 1).border = box
        first_row = top + 2
        L = get_column_letter

        def span(col: int) -> str:
            return f"{L(col)}{first_row}:{L(col)}{last}"
        for d in range(7):
            c = 3 + 4 * d
            h = hidden0 + 3 * d
            ws.conditional_formatting.add(span(c + 2), FormulaRule(
                formula=[f"AND(${L(2)}{first_row}>0,${L(h)}{first_row}>${L(2)}{first_row})"],
                fill=over[0], font=over[1]))
            ws.conditional_formatting.add(span(c), FormulaRule(
                formula=[f"${L(h + 1)}{first_row}<>${L(h + 2)}{first_row}"], fill=odd[0], font=odd[1]))
            ws.conditional_formatting.add(span(c + 3), CellIsRule(operator="greaterThan", formula=["0"],
                                                                  fill=over[0], font=over[1]))
    ws.column_dimensions.group(get_column_letter(hidden0), get_column_letter(hidden0 + 3 * 7 - 1), hidden=True)
    r = _diagram_table(ws, r + 3, sheets, diagrams, bold, plain, centre, box, head_fill, over)
    ws.column_dimensions["A"].width = 34
    ws.column_dimensions["B"].width = 10
    for c in range(3, 3 + 4 * 7):
        ws.column_dimensions[get_column_letter(c)].width = 6.5
    ws.freeze_panes = ws.cell(top + 2, 3)
    ws.sheet_view.showGridLines = False
    ws.page_setup.orientation = "landscape"
    ws.page_setup.paperSize = ws.PAPERSIZE_A4
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    ws.page_setup.fitToWidth, ws.page_setup.fitToHeight = 1, 0
    ws.print_area = f"A1:{get_column_letter(2 + 4 * 7)}{max(r, last)}"


def _diagram_table(ws, r, sheets, diagrams, bold, plain, centre, box, head_fill, over) -> int:
    """Below the locations: each unit type's units on the chart each night against its diagrams in the XML."""
    from openpyxl.formatting.rule import FormulaRule
    from rstools.fsutil import clean_cell
    if not diagrams:
        return r
    ws.cell(r, 1, "Units on the chart each night against the diagrams in the XML").font = bold
    ws.cell(r + 1, 1, "Diagrams: the most of that unit type on any day of the week. Red: more units on the chart "
                      "that night than there are diagrams. Fewer is normal, as units at depots are not on the "
                      "chart.").font = plain
    r += 3
    ws.cell(r, 1, "Unit type").font = bold
    ws.cell(r, 2, "Diagrams").font = bold
    for d, day in enumerate(DAYS):
        ws.cell(r, 3 + d, day).font = bold
    for c in range(1, 3 + 7):
        cell = ws.cell(r, c)
        cell.fill, cell.alignment, cell.border = head_fill, centre, box
    first = r + 1
    for (cars, cls), n in sorted(diagrams.items(), key=lambda kv: (kv[0][1], kv[0][0])):
        r += 1
        ws.cell(r, 1, clean_cell(f"{cars} {cls}")).font = bold
        ws.cell(r, 2, n).font = plain
        key = unit_key(cars, cls)
        for d in range(7):
            parts = [f'COUNTIF({_range(sh, FINISH_COL[d])},"?{key}")' for sh in sheets]
            _put(ws, r, 3 + d, "=" + "+".join(parts) if parts else 0)
        for c in range(1, 3 + 7):
            cell = ws.cell(r, c)
            cell.border = box
            if c > 1:
                cell.alignment = centre
                cell.font = plain
    if r >= first:
        ws.conditional_formatting.add(f"C{first}:{get_column_letter(2 + 7)}{r}", FormulaRule(
            formula=[f"C{first}>$B{first}"], fill=over[0], font=over[1]))
    return r
