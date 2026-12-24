"""Writing a berthing chart workbook: the cover, one sheet per location in the chosen chart's order and
formatting - tidied (one font, consistent borders and column widths, no formulas, macros or old counting
sections) - and a Notes sheet with anything that needs checking."""
from __future__ import annotations

import datetime
import functools
import re
from contextvars import ContextVar
from typing import Any, Callable, Dict, List, Optional, Sequence, Set, Tuple, Union
from rstools.clock import clock as _hhmm

from dataclasses import dataclass, field

from .chart import FLAG_FILL, STP_FILL, fix_text
from .layout import (APP_NAME, COUNTS_END, COUNTS_HEAD, COVER_DATES, DAY_COLUMNS, DEPOT_DAYS, KEY_LEFT, KEY_TITLE,
                     NOTE_COLOUR, NOTE_MARK, OTHER_PREFIX, SECTION_HEAD, SECTION_LINE, Block, Cell, CoverRow,
                     DepotSheet, GridSheet, Layout, text_shade)

FONT = "Arial"
HEADER_FILL = "FFFF00"
SIDING_FILL = "CCFFFF"          # the siding names and capacities, light blue as on the original charts
NOTE_FILL = "FFF2CC"            # a long note inside a berth's box: pale yellow
NIGHT_LINE = "595959"           # the line between one day's FINISH and the next day's START (before each START column)
COUNT_FILL = "EDEDED"
OVER_FILL = "FFC7CE"            # more cars than the siding location holds
DAY_WIDTH = 17.0
ROW_HEIGHT = 15.0
MIN_ROWS = 3                    # rows in every berth's box, at least (as built: ROW_MODES' "full")
# (5.0.21, the owner) how tall each berth's box is: "full", as built (every box on a sheet as tall as its tallest, at
# least MIN_ROWS); "capacity", one row for each 4 cars it holds, rounded up (12 cars: 3 rows; 13 to 16: 4), or as
# many as the units shown need; "shown", only the rows its units need. A note that no longer fits goes in a hover
# note on the berth's name, which ends NOTE_MARK
ROW_MODES = ("full", "capacity", "shown")
LONG_NOTE = 40                  # a note longer than this goes on its own full-width row under the location
WIDE_LABEL_CAP = 80.0           # column A's widest, for the 'Other - ...' labels and the counts headings
LONG_DATA_NOTE = 18             # ... and a note in the day columns longer than this (it would spill over the boxes)

# (4.37.26) the hover notes a planner can choose (Excel notes on each train's cell), in the order they are written
NOTE_KINDS = ("units", "acts", "trains")
NOT_HIGHLIGHTS = (STP_FILL, FLAG_FILL)  # fills that mark what a cell is, not a change: never turned into marked words


@dataclass
class Marking:
    """How a chart's cells are marked beyond their fill (the planner's choices, 4.37.26). `notes`: which hover
    notes each train's cell gets (NOTE_KINDS); `names`: place names by TIPLOC, for the trains in and out; `words`:
    a highlight marks only the changed words, bold in a darker shade of its colour, with no fill (a vacated cell
    keeps its fill). The defaults leave the chart as before."""
    notes: Sequence[str] = ()
    names: Dict[str, str] = field(default_factory=dict)
    words: bool = False
    # (4.45.1, the owner's choice) a colour key beside each sheet's grid: (kind 'fill' or 'text', 'RRGGBB', what it
    # means) for every colour the chart can use; a sheet lists only those its cells show. None: no key.
    key: Optional[Sequence[Tuple[str, str, str]]] = None
    # (17 Dec 2026) whether the chart can hold an earlier round's highlights (one made from an XML cannot: a fill of
    # this run's change colour on a cell not marked changed is still this run's, never 'an earlier round')
    earlier: bool = True


EARLIER = "Changed in an earlier round"     # a highlight carried from the chart a round was added to ...
THIS_ROUND = "Changed in this round"        # ... that its own key says this of
UNKNOWN = "Marked before this round"        # ... and one that key does not name


def key_lines(cells: Sequence[Cell], key: Sequence[Tuple[str, str, str]], words: bool = False,
              earlier: bool = True, before: Optional[Dict[str, str]] = None) -> List[Tuple[str, str, str]]:
    """The key's lines for a sheet: each colour its cells show, in the key's order, with what it means (meanings
    that share a colour are joined). Key kinds: 'fill' (what a cell is), 'change' (a highlight this run made: only
    the cells it marks) and 'text' (a text colour). Any other fill is a highlight the chart already had: it keeps the
    words of the chart's own key (`before`, a colour -> its words; 5.0.36, the owner)."""
    fills: Set[str] = set()
    changed: Set[str] = set()
    texts: Set[str] = set()
    shaded: Set[str] = set()
    ruled: Set[str] = set()                             # broken-rule marks shown as their words
    for c in cells:
        fill, colour = (c.fill or "").upper()[-6:], (c.colour or "").upper()[-6:]    # (a chart read back: ARGB)
        if words and c.changed and fill and fill not in NOT_HIGHLIGHTS:
            (ruled if c.rule else shaded).add(fill)     # (only the changed words, in a darker shade, no fill)
        elif fill:
            (changed if (c.changed and not c.rule) or c.vacated else fills).add(fill)
        if colour:
            texts.add(colour)
    made = {c.upper()[-6:] for kind, c, _m in key if kind == "change"}
    if not earlier:                                     # (no earlier round: a fill of a change colour is this one's)
        changed |= fills & made
        fills -= made
    out: Dict[Tuple[str, str], List[str]] = {}
    for kind, colour, meaning in key:
        colour = colour.upper()[-6:]
        pools = {"fill": (("fill", fills | changed), ("words", ruled)), "text": (("text", texts),),
                 "change": (("fill", changed), ("words", shaded))}[kind]
        for got, shown in pools:
            if colour in shown and meaning not in out.setdefault((got, colour), []):
                out[(got, colour)].append(meaning)
    marks = {c.upper()[-6:] for kind, c, _m in key if kind == "fill"} | {f.upper() for f in NOT_HIGHLIGHTS}
    for fill in sorted((fills | changed) - marks):
        if earlier and (fill in fills or fill not in made):     # a highlight this run did not make: on the chart
            out.setdefault(("fill", fill), []).append(_said_before(fill, before))
    for fill in sorted(shaded - made) if earlier else ():       # (one shown as its changed words)
        out.setdefault(("words", fill), []).append(_said_before(fill, before))
    out = {k: m for k, m in out.items() if m}
    # a fill only cells a unit has left show (with only the changed words marked, they keep their fill) says so
    left = {(c.fill or "").upper()[-6:] for c in cells if c.vacated} - {
        (c.fill or "").upper()[-6:] for c in cells if not c.vacated}
    # ('words': a highlight shown as its changed words in bold, in the darker shade of its colour)
    return [("text", text_shade(c).upper(), "; ".join(m)) if k == "words" else
            (k, c, "; ".join(m) + (KEY_LEFT if k == "fill" and c in left else ""))
            for (k, c), m in out.items()]


def _said_before(fill: str, before: Optional[Dict[str, str]]) -> str:
    """What a highlight the chart already had means: its own key's words, where it had one that names the colour."""
    return (before or {}).get(fill, UNKNOWN).replace(THIS_ROUND, EARLIER)


def _colour_key(ws, cells: Sequence[Cell], mark: Marking, column: int, before: Dict[str, str]):
    """The sheet's colour key in `column` from row 1: each line a cell in its colour (filled, or its text in it).
    `before`: the words of the key it had (GridSheet.key)."""
    lines = key_lines(cells, mark.key or (), mark.words, mark.earlier, before)
    if not lines:
        return
    from openpyxl.styles import Alignment
    from openpyxl.utils import get_column_letter
    ws.column_dimensions[get_column_letter(column)].width = 62
    ws.cell(1, column, KEY_TITLE).font = _font(11, True)
    for r, (kind, colour, meaning) in enumerate(lines, start=2):
        cell = ws.cell(r, column, _clean(meaning))
        cell.font = _font(10, kind == "text", colour if kind == "text" else "")
        if kind == "fill":
            cell.fill = _fill(colour)
        cell.alignment = Alignment(wrap_text=True, vertical="top")
        cell.border = _border(left="thin", right="thin", top="thin", bottom="thin")


def note_text(cell: Cell, mark: Marking) -> str:
    """A cell's hover note: a line for each note ticked that it has something for, the vacated line last. The
    owner's short form (15 December): 'BI8 + BI12' / 'CET 22:40, WASH' / '1A23 Brighton 22:28 → 2B05 London
    Victoria 05:42'. 4.45.1 (the owner, 16 December): the unit's next-day diagram ('Next day BI20', or both where
    the berths and Attune's notes give different ones), the trains' times marked in and out, and why a light orange
    cell is filled."""
    lines = []
    told = cell.about
    if told is not None:
        place = lambda t: mark.names.get(t, t)
        if "units" in mark.notes and told.units:
            lines.append(" + ".join(told.units))
        if "units" in mark.notes and told.dates:
            lines += list(told.dates)
        if "units" in mark.notes and told.prev:
            lines.append(f"Previous day {told.prev}")
        if "units" in mark.notes and told.next:
            lines.append(f"Next day {told.next} in Attune's notes, {told.berths} from the berths" if told.berths
                         else f"Next day {told.next}")
        if "acts" in mark.notes and told.acts:
            lines.append(", ".join(f"{a} {_hhmm(t)}" if t is not None else a for a, t in told.acts))
        if "trains" in mark.notes and (told.came or told.goes):
            text = ""
            if told.came:
                train, origin, secs = told.came
                text = " ".join(t for t in (train, place(origin), "in" if secs is not None else "", _hhmm(secs)) if t)
            if told.goes:
                train, _p, secs, _u = told.goes[0]
                places = [place(p) for _t, p, _s, _u in told.goes]
                if len(set(places)) == 1:
                    out = " ".join(t for t in (train, places[0], "out", _hhmm(secs)) if t)
                else:                       # a train that divides: where each unit's portion goes
                    out = f"{train} out {_hhmm(secs)} to " + ", ".join(f"{place(p)} ({u})"
                                                                       for _t, p, _s, u in told.goes)
                text = f"{text} → {out}" if text else f"→ {out}"
            lines.append(text)
        if mark.notes and told.issue:
            lines.append(told.issue)
    if cell.vacated:
        lines.append(cell.vacated)
    return "\n".join(lines)


def _marked_text(unit: Cell, text: str):
    """The cell's text with its changed words (all of them when Cell.words is None) bold in the shade of its
    highlight, as Excel rich text."""
    from openpyxl.cell.text import InlineFont

    from rstools.richmark import rich
    shade = "FF" + text_shade(unit.fill)
    plain = InlineFont(rFont=FONT, sz=10, b=unit.bold or None, i=unit.italic or None,
                       color=("FF" + unit.colour) if unit.colour else None)
    marked = InlineFont(rFont=FONT, sz=10, b=True, i=unit.italic or None, color=shade)
    return rich(text, unit.words, plain, marked)


def _note(text: str):
    from rstools.timetable.xlstyle import hover_note
    return hover_note(text)



def _clean(value):
    """Text from a chart or XML put in a cell: never with characters an Excel file cannot hold."""
    from rstools.fsutil import clean_cell
    return clean_cell(value)

def _styles():
    from openpyxl.styles import Border, Font, PatternFill, Side
    return Border, Font, PatternFill, Side


@functools.lru_cache(maxsize=None)        # one object for each look: a chart has thousands of cells (and is quicker)
def _font(size: float = 10, bold: bool = False, colour: str = "", italic: bool = False):
    _B, Font, _P, _S = _styles()
    return Font(name=FONT, size=size, bold=bold, italic=italic, color=("FF" + colour) if colour else None)


def _fill(colour: str):
    from rstools.xlsave import fill
    return fill(colour)


@functools.lru_cache(maxsize=None)
def _border(left: str = "", right: str = "", bottom: str = "", left_colour: str = "", bottom_colour: str = "",
            top: str = ""):
    Border, _F, _P, Side = _styles()

    def side(style: str, colour: str = ""):
        return Side(style=style, color=("FF" + colour) if colour else None) if style else Side()
    return Border(left=side(left, left_colour), right=side(right), bottom=side(bottom, bottom_colour), top=side(top))


def write(layout: Layout, path: str, cover: Callable[[str], str] = lambda t: t,
          legend: Sequence[str] = (), notes: Sequence[str] = (), counts: bool = False,
          summary: Optional[tuple] = None, mark: Optional[Marking] = None,
          calendar: Optional[Callable[[Any, int], Any]] = None, rows: str = "full"):
    """Save the chart. `mark`: the hover notes and word marking the planner chose (Marking; None: neither).
    `calendar(wb, index)` adds the date splits' Calendar tab after the cover (and the front page).
    `cover` rewrites each cover line (issue, dates); `legend` lines are added to the cover;
    `notes` go on a Notes sheet at the end; `counts` adds the unit counts of each siding location. `summary`
    (its title and the most diagrams of each unit type, berthing.summary.diagram_counts) adds the front page
    after the cover, its counts Excel formulas over the location sheets; a third item, a dated chart's dates,
    gives it a column group for each date. `rows`: how tall each berth's box is (ROW_MODES)."""
    token = _ROWS.set(rows if rows in ROW_MODES else "full")
    try:
        _write(layout, path, cover, legend, notes, counts, summary, mark, calendar)
    finally:
        _ROWS.reset(token)


def _write(layout: Layout, path: str, cover: Callable[[str], str], legend: Sequence[str], notes: Sequence[str],
           counts: bool, summary: Optional[tuple], mark: Optional[Marking],
           calendar: Optional[Callable[[Any, int], Any]]):
    import openpyxl
    from rstools.xlsave import save_workbook
    from rstools.fsutil import sheet_title
    wb = openpyxl.Workbook()
    wb.remove(wb.active)
    _cover(wb.create_sheet(sheet_title(layout.cover_name or "Cover", wb.sheetnames)), layout.cover, cover, legend)
    widths = _siding_widths(layout, counts)
    located = []                                  # (sheet, its rows) for the front page
    for sheet in layout.sheets:
        ws = wb.create_sheet(sheet_title(sheet.name, wb.sheetnames))
        if isinstance(sheet, DepotSheet):
            _depot(ws, sheet, mark)
            shown = [c for blk in sheet.blocks for row in blk.cells for c in row if c is not None]
        else:
            rows = _grid(ws, sheet, widths, counts, mark)
            if not sheet.hidden and rows.berths:
                located.append((ws, rows))
            shown = [c for blk in sheet.blocks for row in blk.units.values() for c in row if c is not None]
        if mark is not None and mark.key is not None:
            # (column T on a location sheet: one clear of the day columns, before the summary's hidden helpers in U)
            _colour_key(ws, shown, mark, 18 if isinstance(sheet, DepotSheet) else 20, sheet.key)
        if sheet.hidden:
            ws.sheet_state = "hidden"
        if sheet.tab:
            ws.sheet_properties.tabColor = "FF" + sheet.tab
    if notes:
        ws = wb.create_sheet("Notes")
        ws.column_dimensions["A"].width = 140
        ws.cell(1, 1, "Notes").font = _font(12, True)
        for i, text in enumerate(notes, start=3):
            c = ws.cell(i, 1, _clean(text))
            c.font = _font()
            from openpyxl.styles import Alignment
            c.alignment = Alignment(wrap_text=True, vertical="top")
    wb.properties.creator = wb.properties.lastModifiedBy = APP_NAME
    if summary is not None:                  # its formulas are the app's own: save_workbook keeps them and saves
                                             # any other formula-looking text as text
        from . import summary as front
        cols = front.dated_columns(summary[2]) if len(summary) > 2 else front.WEEK
        whole = {rows.name for _ws, rows in located if not rows.week_of}
        located = [(ws, rows) for ws, rows in located if rows.week_of not in whole]   # (read from the whole one)
        for ws, rows in located:
            front.add_helpers(ws, rows)
            front.mark_full_berths(ws, rows, cols)
        page = wb.create_sheet(front.SHEET_NAME, 1)
        front.write_sheet(page, [rows for _ws, rows in located], summary[1], summary[0], cols)
        wb.calculation.fullCalcOnLoad = True      # Excel works the counts out as the chart opens
    if calendar is not None:
        calendar(wb, 2 if summary is not None else 1)
    save_workbook(wb, path)


def _cover(ws, rows: List[CoverRow], rewrite: Callable[[str], str], legend: Sequence[str]):
    from openpyxl.styles import Alignment
    r = 0
    for r, row in enumerate(rows, start=1):
        for col, (text, size, bold, colour) in row.cells.items():
            c = ws.cell(r, col, fix_text(rewrite(text)))
            c.font = _font(size, bold, colour if colour not in ("000000",) else "")
            if row.merged:
                c.alignment = Alignment(horizontal="center", vertical="center")
        if row.merged and row.cells:
            first = min(row.cells)
            ws.merge_cells(start_row=r, start_column=first, end_row=r, end_column=15)
            size = max(v[1] for v in row.cells.values())
            ws.row_dimensions[r].height = max(15, size * 1.35)
    present = {t for row in rows for (t, _s, _b, _c) in row.cells.values()}
    extra = [line for line in legend if line not in present]   # a chart made by the app already has them
    r += 2 if extra else 0
    for line in extra:
        ws.cell(r, 3, _clean(line)).font = _font(10, True)
        r += 1
    for letter, width in (("A", 10), ("B", 10), ("C", 14)):
        ws.column_dimensions[letter].width = width
    ws.page_setup.orientation = "landscape"
    ws.page_setup.paperSize = ws.PAPERSIZE_A4
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    ws.page_setup.fitToWidth, ws.page_setup.fitToHeight = 1, 1
    ws.sheet_view.showGridLines = False


def _siding_widths(layout: Layout, counts: bool = False) -> Tuple[float, float]:
    """Columns A and B (siding, capacity) one width on every sheet: wide enough for the longest label or short
    note. The 'Other - ...' berth labels and, with `counts`, the 'Unit counts - <location>' headings are long and
    sit beside column B, so they may widen column A further than ordinary labels do (up to WIDE_LABEL_CAP)."""
    a = b = 0
    wide = 0
    for sheet in layout.sheets:
        if not isinstance(sheet, GridSheet):
            continue
        for blk in sheet.blocks:
            if blk.label.startswith(OTHER_PREFIX):
                wide = max(wide, len(blk.label))
            else:
                a = max(a, len(blk.label))
            b = max(b, len(blk.capacity))
            for na, nb in blk.notes.values():
                if len(na) <= LONG_NOTE:
                    a = max(a, len(na))
                if len(nb) <= LONG_NOTE:
                    b = max(b, len(nb))
        if counts:
            for sec in sorted({blk.section for blk in sheet.blocks}):
                name = sheet.sections[sec] if sec < len(sheet.sections) else ""
                wide = max(wide, len(f"{COUNTS_HEAD} \u2013 {name}" if name else COUNTS_HEAD))
    a_width = max(14.0, min(a * 1.15 + 3, 30.0))
    if wide:
        a_width = max(a_width, min(wide * 1.15 + 3, WIDE_LABEL_CAP))
    return a_width, max(10.0, min(b * 1.15 + 3, 18.0))


def _short_notes(blk: Block) -> Tuple[List[Tuple[str, str]], List[str]]:
    """A berth's notes: the short ones, in order, for the rows under its label (gaps closed up), and the long
    ones, which go on their own row under its siding location."""
    short: List[Tuple[str, str]] = []
    long: List[str] = []
    for off in sorted(blk.notes):
        a, b = blk.notes[off]
        if off == 0:
            if _beside(blk) or not b:
                continue                                # beside the label, in column B
            a = ""              # its capacity is in column B: the note leads the rows under its name
        long += [t for t in (a, b) if len(t) > LONG_NOTE]
        a = a if len(a) <= LONG_NOTE else ""
        b = b if len(b) <= LONG_NOTE else ""
        if a or b:
            short.append((a, b))
    return short, long


def _beside(blk: Block) -> str:
    """The note written beside a berth's name, in column B: none when its capacity is there (the note is then the
    first of the rows under its name, _short_notes)."""
    if blk.capacity or 0 not in blk.notes:
        return ""
    return blk.notes[0][1]


def _long_notes(blk: Block) -> List[str]:
    """A berth's long notes, in order: they are written inside its own box (not between two locations)."""
    _short, long = _short_notes(blk)
    return long + [t for _k, t in sorted(blk.data_notes.items()) if len(t) > LONG_DATA_NOTE]


def _is_tucked(blk: Block, text: str) -> bool:
    """Whether a note was in the hover note on the berth's name on the chart a round is added to, and so stays there
    (a smaller box: Block.box)."""
    return bool(blk.box) and fix_text(text) in blk.tucked


def _box_notes(blk: Block) -> List[str]:
    """The long notes a berth's box shows (or would, with room for them), in order."""
    return [t for t in _long_notes(blk) if not _is_tucked(blk, t)]


def _notes_start(blk: Block) -> int:
    """The first row of the box (counting its label row as 0) below the units, where its long notes start."""
    used = [o for o, row in blk.units.items() if any(row)] + [
        o for (o, _i), t in blk.data_notes.items() if len(t) <= LONG_DATA_NOTE]
    return max(used) + 1 if used else 0


def rows_needed(blk: Block) -> int:
    short, _long = _short_notes(blk)
    used = [o for o, row in blk.units.items() if any(row)] + [o for o, _i in blk.data_notes]
    notes = _box_notes(blk)
    return max([MIN_ROWS, 1 + len(short)] + [o + 1 for o in used] + ([_notes_start(blk) + len(notes)] if notes else []))


def sheet_rows(sheet: GridSheet) -> int:
    """The rows every berth's box on a location sheet has, as built: enough for the fullest, and no fewer than on the
    chart the sheet was read from (a round of changes moves no berth)."""
    return max([rows_needed(b) for b in sheet.blocks] + [MIN_ROWS, sheet.box_rows])


def pad_format(tail: str) -> str:
    """A number format showing a cell's text with blank room after it as wide as `tail` (Excel's '_x' leaves the
    width of character x): a coupled train's later unit, aligned right, then sits right under the first unit,
    whose time is in that room on the row above."""
    return "@" + "".join("_" + ch for ch in tail if ch not in '"\\')


def _put(cell, unit: Optional[Cell], mark: Optional[Marking]) -> bool:
    """A unit's cell written: its text and font (its changed words marked when the planner chose that), its fill,
    and its hover note. False when there is nothing to write (no unit)."""
    from rstools.fsutil import clean_cell
    if unit is None or not (unit.text or unit.vacated):
        return False
    if unit.text:
        text = clean_cell(unit.text)
        cell.font = _font(10, unit.bold, unit.colour, unit.italic)
        if mark is not None and mark.words and unit.changed and unit.fill \
                and unit.fill.upper() not in NOT_HIGHLIGHTS:
            cell.value = _marked_text(unit, text)
        else:
            cell.value = text
            cell.fill = _fill(unit.fill)
    else:
        cell.fill = _fill(unit.fill)                # a vacated cell: filled, with only its note
    if mark is not None or unit.vacated:
        note = note_text(unit, mark or Marking())
        if note:
            cell.comment = _note(note)
    return True


_LAST: ContextVar[int] = ContextVar("berthing_last_column", default=18)
_ROWS: ContextVar[str] = ContextVar("berthing_row_mode", default="full")


def capacity_cars(capacity: str) -> Optional[int]:
    """The cars a berth holds, from its capacity ('12', '8/4' or '12 (8 car)': the first number), or None."""
    m = re.match(r"\s*(\d+)", capacity or "")
    return int(m.group(1)) if m and int(m.group(1)) > 0 else None


def box_rows(blk: Block, mode: str, sheet_rows: int) -> int:
    """How many rows a berth's box takes (ROW_MODES): `sheet_rows` as built, else its own height. On a round of a
    chart made with smaller boxes (Block.box, 5.0.33, the owner): the rows it has there, or as many as its units
    need."""
    if mode == "full" and not blk.box:
        return sheet_rows
    used = [o for o, row in blk.units.items() if any(row)] + [
        o for (o, _i), t in blk.data_notes.items() if len(t) <= LONG_DATA_NOTE]
    need = max(used) + 1 if used else 1
    cars = capacity_cars(blk.capacity) if mode == "capacity" else None
    return max(need, -(-cars // 4) if cars else 1, blk.box)


def day_notes(blk: Block, height: int, nights: int,
              heads: Sequence[str]) -> Tuple[Dict[Tuple[int, int], str], List[str]]:
    """Where a berth's short notes in the day columns go in a box of `height` rows: {(row, column): note}, each in its
    own cell, or where a unit (or a cell one has left) is there, in the nearest free row of its column (5.0.33). One
    with no free row in its column is in the second list, for the hover note on the berth's name, after its column's
    heading (layout._hidden_notes puts it back)."""
    first = _notes_start(blk)
    boxed = range(first, first + len(_box_notes(blk)))      # (rows a long note goes across)
    short = {k: t for k, t in sorted(blk.data_notes.items()) if len(t) <= LONG_DATA_NOTE and k[1] < nights}

    def free(off: int, i: int) -> bool:
        row = blk.units.get(off)
        cell = row[i] if row is not None and i < len(row) else None
        return cell is None or not (cell.text or cell.vacated)
    out = {k: t for k, t in short.items() if k[0] < height and free(*k)}
    hidden = []
    for (off, i), text in short.items():
        if (off, i) in out:
            continue
        spot = next((o for o in sorted(range(height), key=lambda o: abs(o - off))
                     if o not in boxed and (o, i) not in out and free(o, i)), None)
        if spot is None:
            hidden.append(f"{heads[i]}: {text}")
        else:
            out[(spot, i)] = text
    return out, hidden


def _last() -> int:
    """The sheet's last column: R (18) on a chart's standard week, further on a dated chart (GridSheet.heads)."""
    return _LAST.get()


def _grid(ws, sheet: GridSheet, widths: Tuple[float, float] = (18.0, 10.0), counts: bool = False,
          mark: Optional[Marking] = None):
    """A location sheet. Returns where its berths are, for the front page (berthing.summary)."""
    token = _LAST.set(2 + (len(sheet.heads) or len(DAY_COLUMNS)))
    try:
        return _grid_body(ws, sheet, widths, counts, mark)
    finally:
        _LAST.reset(token)


def _grid_body(ws, sheet: GridSheet, widths: Tuple[float, float], counts: bool, mark: Optional[Marking]):
    from openpyxl.styles import Alignment
    from .summary import Berth, LocationSheet
    rows = LocationSheet(ws.title, fix_text(sheet.name), 0, 0,
                         sections=[fix_text(n) for n in sheet.sections], first_col=sheet.first_col,
                         count=len(sheet.heads) or len(DAY_COLUMNS), week_of=fix_text(sheet.week_of))
    from openpyxl.utils import get_column_letter
    # a long unit shrinks, never spills; each night reads across its night line: the arrival (a FINISH column)
    # against the right of its cell, the departure (a START column) against the left
    fit = Alignment(horizontal="left", vertical="center", shrink_to_fit=True)
    fit_right = Alignment(horizontal="right", vertical="center", shrink_to_fit=True)
    r = 0
    for a, b in sheet.preface:
        r += 1
        _note_row(ws, r, a, b)
    r += 1
    hdr = r
    head = [sheet.corner[0] or "Siding", sheet.corner[1] or "Capacity"] + (list(sheet.heads) or DAY_COLUMNS)
    nights = len(head) - 2
    for c, text in enumerate(head, start=1):
        cell = ws.cell(r, c, _clean(text or None))
        cell.font = _font(10, True)
        cell.fill = _fill(SIDING_FILL if c <= 2 else HEADER_FILL)
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell.border = _line(c, bottom="medium")
    ws.row_dimensions[r].height = 27
    for a, b in sheet.lead:
        r += 1
        if len(a) > LONG_NOTE or len(b) > LONG_NOTE:
            _wide_note(ws, r, " ".join(t for t in (a, b) if t))
            continue
        _note_row(ws, r, a, b)
        _frame(ws, r)
    tallest = sheet_rows(sheet)                         # as built: every box the same
    mode = _ROWS.get()
    sections = sorted({b.section for b in sheet.blocks})
    for sec in sections:
        blocks = [b for b in sheet.blocks if b.section == sec]
        if len(sections) > 1:                           # a sheet with several siding locations: name each one
            name = sheet.sections[sec] if sec < len(sheet.sections) else ""
            if name and not blocks[0].label.startswith(OTHER_PREFIX):       # an 'Other - ...' berth is its own name
                r += 1
                _location_banner(ws, r, name)
        for blk in blocks:
            short, _long = _short_notes(blk)
            notes, first = _box_notes(blk), _notes_start(blk)
            height = box_rows(blk, mode, tallest)
            hidden: List[str] = []
            under = " ".join(t for pair in short for t in pair if t)
            # (the notes under its name read on from row to row: all of them, or none)
            if len(short) > height - 1 or under and _is_tucked(blk, under):
                hidden.append(under)
                short = []
            kept = notes[:max(height - first, 0)]
            hidden += [t for t in _long_notes(blk) if t not in kept]
            in_days, no_room = day_notes(blk, height, nights, head[2:])
            hidden += no_room
            hidden.sort(key=lambda t: blk.tucked.index(fix_text(t)) if fix_text(t) in blk.tucked else len(blk.tucked))
            cap = (blk.capacity or "").strip()
            rows.berths.append(Berth(r + 1, r + height, int(cap) if cap.isdecimal() else None, sec))
            for off in range(height):
                r += 1
                if off == 0:
                    _siding(ws, r, fix_text(blk.label) + (NOTE_MARK if hidden else ""), blk.capacity,
                            _beside(blk))
                    if hidden:                  # the notes this smaller box has no room for: on its name
                        ws.cell(r, 1).comment = _note("\n".join(fix_text(t) for t in hidden))
                else:
                    a, b = short[off - 1] if off - 1 < len(short) else ("", "")
                    _note_row(ws, r, a, b)
                cells = blk.units.get(off, [None] * nights)
                for i in range(nights):
                    cell = ws.cell(r, 3 + i)
                    unit = cells[i] if i < len(cells) else None
                    if _put(cell, unit, mark):
                        pass
                    elif (off, i) in in_days:
                        cell.value = fix_text(in_days[(off, i)])
                        cell.font = _font(10, True, NOTE_COLOUR)
                    cell.alignment = fit_right if i % 2 == 0 and unit is not None and unit.text else fit
                    if i % 2 == 0 and unit is not None and unit.text and unit.pad:
                        cell.number_format = pad_format(unit.pad)
                _frame(ws, r, bottom="thin" if off == height - 1 else "")
                ws.row_dimensions[r].height = ROW_HEIGHT
                if first <= off < first + len(notes):   # a long note: across the day columns, in this berth's box
                    _box_note(ws, r, notes[off - first], bottom="thin" if off == height - 1 else "")
        if counts:
            name = sheet.sections[sec] if sec < len(sheet.sections) else ""
            r = _counts(ws, r, name, blocks)
        if len(sections) > 1 or counts:
            for c in range(1, _last() + 1):                      # the line under each siding location
                cell = ws.cell(r, c)
                old = cell.border
                cell.border = _border(left=old.left.style or "", right=old.right.style or "", bottom="medium",
                                      left_colour=_colour_of(old.left), bottom_colour=SECTION_LINE)
    a_width, b_width = widths
    for c in range(1, _last() + 1):
        ws.column_dimensions[get_column_letter(c)].width = {1: a_width, 2: b_width}.get(c, DAY_WIDTH)
    ws.freeze_panes = f"C{hdr + 1}"
    ws.print_title_rows = f"{hdr}:{hdr}"
    ws.print_area = f"A1:{get_column_letter(_last())}{max(r, hdr)}"
    _print(ws, len(sheet.heads) // 2, 2)
    if rows.berths:
        rows.first, rows.last = rows.berths[0].first, rows.berths[-1].last
    return rows


def _location_banner(ws, r: int, name: str):
    """The name of a siding location across the whole sheet (white bold on the location line's blue), above its berths.
    A chart made by the app is read back with these rows skipped (layout.SECTION_HEAD)."""
    from openpyxl.styles import Alignment
    cell = ws.cell(r, 1, f"{SECTION_HEAD} \u2013 {fix_text(name)}")
    cell.font = _font(11, True, "FFFFFF")
    cell.alignment = Alignment(horizontal="left", vertical="center", indent=1)
    for c in range(1, _last() + 1):
        ws.cell(r, c).fill = _fill(SECTION_LINE)
        ws.cell(r, c).border = _border(left="medium" if c == 1 else "", right="medium" if c == _last() else "",
                                       bottom="thin")
    ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=_last())
    ws.row_dimensions[r].height = ROW_HEIGHT * 1.35


def _box_note(ws, r: int, text: str, bottom: str = ""):
    """A long note about a berth, across all the day columns of one of its rows (red bold on pale yellow)."""
    from openpyxl.styles import Alignment
    cell = ws.cell(r, 3)
    cell.value = fix_text(text)
    ws.merge_cells(start_row=r, start_column=3, end_row=r, end_column=_last())
    for c in range(3, _last() + 1):         # set after merging, so every edge of the range keeps its line
        part = ws.cell(r, c)
        part.fill = _fill(NOTE_FILL)
        part.border = _border(left="medium" if c == 3 else "", right="medium" if c == _last() else "", bottom=bottom)
    cell.font = _font(10, True, NOTE_COLOUR)
    cell.alignment = Alignment(horizontal="left", vertical="center", wrap_text=True, indent=1)


def _wide_note(ws, r: int, text: str):
    """A long note about the sidings on its own row, across the whole sheet, in red bold on the siding blue."""
    from openpyxl.styles import Alignment
    cell = ws.cell(r, 1, fix_text(text))
    cell.font = _font(10, True, NOTE_COLOUR)
    cell.alignment = Alignment(wrap_text=True, vertical="center")
    for c in range(1, _last() + 1):
        ws.cell(r, c).fill = _fill(SIDING_FILL)
        ws.cell(r, c).border = _border(bottom="thin", right="medium" if c == _last() else "")
    ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=_last())
    ws.row_dimensions[r].height = ROW_HEIGHT * max(1, -(-len(text) // 170))


def _colour_of(side) -> str:
    try:
        rgb = side.color.rgb if side is not None and side.color is not None else ""
        return rgb[-6:] if isinstance(rgb, str) else ""
    except AttributeError:
        return ""


_TYPE = re.compile(r"^\s*L?\s*\(?\s*(\d{1,2})\s*(\d{3})")


def unit_type(text: str) -> Optional[Tuple[int, str]]:
    """(cars, class) of a unit on the chart - '4 387 02+02', '(4 377)', 'L4 377 Berth', '12700 0228TLK' - or None
    for anything else ('TLK' continuation rows, 'SPARE', notes)."""
    m = _TYPE.match(text or "")
    return (int(m.group(1)), m.group(2)) if m else None


def _counts(ws, r: int, name: str, blocks: List[Block]) -> int:
    """The unit counts of one siding location under its berths: a row per unit type (cars and class) with the
    number of units each night's FINISH and START, and a Cars row, red where it is over the location's
    capacity. Returns the last row used."""
    from openpyxl.styles import Alignment
    per: Dict[str, List[int]] = {}
    width = _last() - 2
    cars = [0] * width
    for blk in blocks:
        for row in blk.units.values():
            for i, unit in enumerate(row[:width]):
                t = unit_type(unit.text) if unit is not None else None
                if t is None:
                    continue
                per.setdefault(f"{t[0]} {t[1]}", [0] * width)[i] += 1
                cars[i] += t[0]
    caps = [re.match(r"\s*(\d+)", b.capacity) for b in blocks]
    capacity = sum(int(m.group(1)) for m in caps if m) if caps and all(caps) else 0
    centre = Alignment(horizontal="center", vertical="center")
    r += 1
    middle = Alignment(vertical="center")
    head = ws.cell(r, 1, _clean(f"{COUNTS_HEAD} – {name}" if name else COUNTS_HEAD))
    head.font = _font(10, True)
    head.alignment = middle
    for c in range(1, _last() + 1):
        ws.cell(r, c).fill = _fill(COUNT_FILL)
        ws.cell(r, c).border = _line(c, top="thin")
    ws.row_dimensions[r].height = ROW_HEIGHT
    rows = sorted(per.items(), key=lambda kv: (kv[0].split()[1], int(kv[0].split()[0])))
    for key, values in rows + [(COUNTS_END, cars)]:
        r += 1
        label = ws.cell(r, 1, _clean(key))
        label.font, label.alignment = _font(10, True), middle
        if key == COUNTS_END and capacity:
            cap = ws.cell(r, 2, _clean(f"of {capacity}"))
            cap.font, cap.alignment = _font(10, True), Alignment(horizontal="center", vertical="center")
        for c in range(1, _last() + 1):
            ws.cell(r, c).fill = _fill(COUNT_FILL)
            ws.cell(r, c).border = _line(c)
        for i, v in enumerate(values):
            cell = ws.cell(r, 3 + i, v or None)
            cell.font = _font(10, key == COUNTS_END)
            cell.alignment = centre
            if key == COUNTS_END and capacity and v > capacity:
                cell.fill = _fill(OVER_FILL)
        ws.row_dimensions[r].height = ROW_HEIGHT
    return r


def _siding(ws, r: int, label: str, capacity: str, side_note: str):
    """A berth's first row in columns A and B: its name, and its capacity (or a note, in red)."""
    from openpyxl.styles import Alignment
    a = ws.cell(r, 1, _clean(label or None))
    a.font = _font(10, True)
    a.fill = _fill(SIDING_FILL)
    a.alignment = Alignment(vertical="center")
    shown: Union[str, int, None] = fix_text(capacity or side_note) or None
    if capacity and str(capacity).strip().isdecimal():
        shown = int(str(capacity).strip())          # (a capacity as the number it is; "12 (8 car)" stays text)
    b = ws.cell(r, 2, shown)
    b.font = _font(10, True, "" if capacity else NOTE_COLOUR)
    b.fill = _fill(SIDING_FILL)
    b.alignment = Alignment(horizontal="center" if capacity else "left", vertical="center")


def _line(c: int, bottom: str = "", top: str = ""):
    """The vertical lines of column `c`: a box round the siding columns, a darker line between one day's FINISH
    and the next day's START (before each START column) and a thin one between a day's own START and FINISH."""
    right = "medium" if c == _last() else ""
    if c == 2:
        return _border(left="medium", right="medium", bottom=bottom, top=top)
    if c >= 4 and c % 2 == 0:
        return _border(left="medium", left_colour=NIGHT_LINE, right=right, bottom=bottom, top=top)
    if c >= 5:
        return _border(left="thin", right=right, bottom=bottom, top=top)
    return _border(right=right, bottom=bottom, top=top)


def _note_row(ws, r: int, a: str, b: str):
    """A row's columns A and B: notes about the sidings in red bold, on the siding columns' blue."""
    for col, text in ((1, a), (2, b)):
        cell = ws.cell(r, col, fix_text(text) if text else None)
        cell.fill = _fill(SIDING_FILL)
        if text:
            cell.font = _font(10, True, NOTE_COLOUR)


def _frame(ws, r: int, bottom: str = ""):
    """The borders on a body row (see _line), with a line under the last row of each berth."""
    for c in range(1, _last() + 1):
        cell = ws.cell(r, c)
        cell.border = _line(c, bottom=bottom)
        if cell.font is None or cell.font.name != FONT:
            cell.font = _font()


def _depot(ws, sheet: DepotSheet, mark: Optional[Marking] = None):
    from openpyxl.styles import Alignment
    from openpyxl.utils import get_column_letter
    days = list(sheet.heads) or DEPOT_DAYS         # (a dated chart's: each date)
    width = 2 * (len(days) - 1)
    r = 0
    for blk in sheet.blocks:
        r += 1
        ws.cell(r, 1, _clean(blk.title)).font = _font(12, True)
        ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=width)
        r += 1
        ws.cell(r, 1, days[0])
        for i, day in enumerate(days[1:-1]):
            ws.cell(r, 2 + 2 * i, day)
            ws.merge_cells(start_row=r, start_column=2 + 2 * i, end_row=r, end_column=3 + 2 * i)
        ws.cell(r, width, days[-1])
        r += 1
        for c in range(1, width + 1):
            ws.cell(r, c, "FINISH" if c % 2 else "START")
        for rr in (r - 1, r):
            for c in range(1, width + 1):
                cell = ws.cell(rr, c)
                cell.font, cell.fill = _font(), _fill(HEADER_FILL)
                cell.alignment = Alignment(horizontal="center")
                cell.border = _border(left="thin" if c % 2 == 0 else "", bottom="medium" if rr == r else "")
        for row in range(max(blk.rows, len(blk.cells))):
            r += 1
            cells = blk.cells[row] if row < len(blk.cells) else [None] * width
            for c in range(width):
                cell = ws.cell(r, c + 1)
                v = cells[c] if c < len(cells) else None
                if not _put(cell, v, mark):
                    cell.font = _font()
                cell.border = _border(left="thin" if c % 2 == 1 else "",
                                      bottom="thin" if row == max(blk.rows, len(blk.cells)) - 1 else "")
        r += 1
    for c in range(1, width + 1):
        ws.column_dimensions[get_column_letter(c)].width = 11
    ws.freeze_panes = None
    _print(ws, len(sheet.heads) - 1 if sheet.heads else 0, 1)


ONE_PAGE_NIGHTS, PAGE_NIGHTS = 10, 7    # a dated chart's nights on one page, and on each page of a longer one


def _print(ws, nights: int = 0, before: int = 2):
    """The shared page set-up (rstools.timetable.xlstyle.print_setup: A3 for a wide chart, page numbers), with the
    chart's own gridlines and narrower margins. `nights`: a dated chart's (0: the standard week). Up to
    ONE_PAGE_NIGHTS are one page wide; a longer chart (5.0.36, the owner) is printed at 60%, PAGE_NIGHTS to a page,
    with the siding and capacity columns on each. `before`: the columns before the first page's nights (a depot sheet
    has no sidings: its first day's FINISH, so no day's heading is cut by a page's edge)."""
    from openpyxl.worksheet.pagebreak import Break
    from openpyxl.worksheet.properties import PageSetupProperties

    from rstools.timetable.xlstyle import print_setup
    print_setup(ws, 0, gridlines=ws.sheet_view.showGridLines is not False, key_cols=2, one_wide=nights > 0)
    if nights > ONE_PAGE_NIGHTS:
        ws.page_setup.fitToWidth = ws.page_setup.fitToHeight = None
        ws.sheet_properties.pageSetUpPr = PageSetupProperties(fitToPage=False)
        ws.page_setup.scale, ws.page_setup.paperSize = 60, ws.PAPERSIZE_A3
        if before == 2:
            ws.print_title_cols = "A:B"
        for n in range(PAGE_NIGHTS, nights, PAGE_NIGHTS):
            ws.col_breaks.append(Break(id=before + 2 * n))
    ws.page_margins.left = ws.page_margins.right = 0.4
    ws.page_margins.top = ws.page_margins.bottom = 0.5


def cover_rewriter(issue: str = "", start: str = "", end: str = "",
                   today: Optional[datetime.date] = None) -> Callable[[str], str]:
    """Rewrites the cover's issue line ('Proof 1'), date range ('13/12/26 – 15/05/27') and 'Issued ...' date."""
    import re
    today = today or datetime.date.today()

    def short(iso: str) -> str:
        try:
            return datetime.date.fromisoformat(iso[:10]).strftime("%d/%m/%y")
        except ValueError:
            return ""
    dates = f"{short(start)} – {short(end)}" if short(start) and short(end) else ""

    def rewrite(text: str) -> str:
        if issue and re.fullmatch(r"(proof|draft|final|issue|supp\w*|version|stp)\b.*", text.strip(), re.I) \
                and len(text) < 40:
            return issue
        if dates and COVER_DATES.fullmatch(text):
            return dates
        if re.match(r"^\s*issued\b", text, re.I):
            return f"Issued {today:%d/%m/%Y}"
        return text
    return rewrite


LEGEND = ["Text colour: 387/2 Gatwick Express red, 387/3 Southern green.",
          "RP: the unit forms the rear portion of a train; another unit moves onto it and attaches that day.",
          "Berth: the unit stays berthed all that day."]
STP_LEGEND = "STP trains are shown in bold on a lavender fill."
OTHERS_LEGEND = "Other operators' units are shown in grey, by headcode where their unit type is not known."
FLAG_LEGEND = ("A light orange fill marks a unit whose next-day working does not work at the berth, one that leaves "
               "from another road than it berthed on, or a departure no unit is linked into, shown as Attune plans "
               "it (see Notes for why).")
