"""Result sheets in the same look as the TT Comparison template.

Bold white headings on dark blue, Calibri 11, wrapped text, thin grey borders, frozen heading row,
filters, no gridlines, 'None identified' on an empty sheet, and print settings (A4 landscape, one
page wide, heading row repeated on every page).
"""
from __future__ import annotations

from copy import copy
from typing import Dict, Optional, Sequence, Tuple

NONE = "None identified"
HEAD_FILL = "FF1F4E78"
FILLS = {"bad": "FFF4CCCC", "review": "FFFFEB9C", "ok": "FFC6EFCE", "info": "FFDDEBF7"}


def new_workbook():
    import openpyxl
    wb = openpyxl.Workbook()
    wb.properties.creator = wb.properties.lastModifiedBy = "Train Planning Tools"
    wb.remove(wb.active)
    return wb


def hover_note(text: str):
    """An Excel note on a cell (shown when the pointer rests on it, a red corner marks it), sized to its text:
    the berthing chart's and the next-day list's hover notes (4.37.26, 4.37.31). The text is cleaned as a cell's is
    (fsutil.clean_cell): a control character copied from an input would make the workbook invalid."""
    from openpyxl.comments import Comment

    from rstools.fsutil import clean_cell
    text = clean_cell(text)
    c = Comment(text, "Train Planning Tools")
    lines = text.split("\n")
    c.width = max(150, min(420, 7 * max(len(t) for t in lines) + 20))
    c.height = 16 * len(lines) + 14
    return c


def add_sheet(wb, title: str, headers: Sequence[str], rows: Sequence[Sequence], widths: Sequence[float],
              formats: Optional[Dict[int, str]] = None, fills: Optional[Dict[int, str]] = None,
              bold_last: bool = False, center: Sequence[int] = (), heading: str = "", note: str = "",
              groups: Sequence[Tuple[str, int, int]] = (), notes: Optional[Dict[int, Tuple[int, str]]] = None):
    """A sheet of results. `formats` maps 1-based columns to number formats; `fills` maps 0-based row
    numbers to a FILLS key or an 'RRGGBB' colour (the whole row is shaded); `center` lists 1-based columns to
    centre. `heading` and `note`, when given, go above the table (what it covers, and how to read it), so the
    file says so itself. `groups`: a band over the headings naming columns that belong together, as (title, first
    column, last column), 1-based."""
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
    from openpyxl.utils import get_column_letter

    from rstools.fsutil import clean_cell, sheet_title
    ws = wb.create_sheet(sheet_title(title, wb.sheetnames))
    thin = Side(style="thin", color="FFBFBFBF")
    border = Border(left=thin, right=thin, top=thin, bottom=thin)
    head_font, head_fill = Font(name="Calibri", size=11, bold=True, color="FFFFFFFF"), PatternFill(
        "solid", fgColor=HEAD_FILL)
    head_align = Alignment(horizontal="left", vertical="center", wrap_text=True)
    body_font = Font(name="Calibri", size=11)
    left, middle = Alignment(vertical="top", wrap_text=True), Alignment(vertical="top", horizontal="center",
                                                                         wrap_text=True)
    formats, fills, centred = formats or {}, fills or {}, set(center)
    top = 1                                         # the table's heading row (below the heading and note)
    last_col = get_column_letter(max(len(headers), 1))
    if heading:
        ws.cell(top, 1, clean_cell(heading)).font = Font(name="Calibri", size=13, bold=True)
        top += 1
    if note:
        cell = ws.cell(top, 1, clean_cell(note))
        cell.font = Font(name="Calibri", size=11, italic=True, color="FF595959")
        cell.alignment = Alignment(vertical="top", wrap_text=True)
        if len(headers) > 1:
            ws.merge_cells(f"A{top}:{last_col}{top}")
        across = sum(widths[:len(headers)]) or 60
        ws.row_dimensions[top].height = 15 * max(1, -(-len(note) // max(int(across), 20)))
        ws.tpt_note_row = top                       # (rstools.made: where a report's Made line can go)
        top += 1
    if groups:
        for title, first, last in groups:
            cell = ws.cell(top, first, clean_cell(title))
            cell.font, cell.fill, cell.alignment = head_font, head_fill, Alignment(horizontal="center")
            for c in range(first, last + 1):
                ws.cell(top, c).border = border
                ws.cell(top, c).fill = head_fill
            if last > first:
                ws.merge_cells(start_row=top, start_column=first, end_row=top, end_column=last)
        top += 1
    for c, text in enumerate(headers, start=1):
        cell = ws.cell(top, c, clean_cell(text))     # headings may come from an input file
        cell.font, cell.fill, cell.alignment, cell.border = head_font, head_fill, head_align, border
        ws.column_dimensions[get_column_letter(c)].width = widths[c - 1] if c <= len(widths) else 14
    ws.row_dimensions[top].height = 30
    ws.freeze_panes = f"A{top + 1}"
    ws.sheet_view.showGridLines = False
    if not rows:
        ws.cell(top + 1, 1, NONE).font = Font(name="Calibri", size=11, italic=True, color="FF595959")
    shaded = {k: PatternFill("solid", fgColor=v) for k, v in FILLS.items()}
    shaded.update({k: PatternFill("solid", fgColor="FF" + k.upper()) for k in set((fills or {}).values())
                   if k not in FILLS and len(k) == 6 and all(ch in "0123456789abcdefABCDEF" for ch in k)})
    bold = Font(name="Calibri", size=11, bold=True)
    styles: dict = {}                   # (column, fill, bold) -> finished style, built once and copied
    from rstools import cancel
    for r, row in enumerate(rows, start=top + 1):
        if r % cancel.CHECK_EVERY == 0:
            cancel.check()                        # (Stop ends a long write)
        fill_key = fills.get(r - top - 1, "")
        is_bold = bold_last and r == len(rows) + top
        for c, value in enumerate(row, start=1):
            cell = ws.cell(r, c, clean_cell(value))
            key = (c, fill_key, is_bold)
            if key in styles:
                cell._style = copy(styles[key])
                continue
            cell.font = bold if is_bold else body_font
            cell.alignment = middle if c in centred else left
            cell.border = border
            if fill_key in shaded:
                cell.fill = shaded[fill_key]
            if c in formats:
                cell.number_format = formats[c]
            styles[key] = copy(cell._style)
    if rows:
        last = len(rows) + top - (1 if bold_last else 0)
        ws.auto_filter.ref = f"A{top}:{get_column_letter(len(headers))}{max(last, top + 1)}"
    for i, (col, text) in (notes or {}).items():     # hover notes: 0-based row -> (1-based column, text)
        if text:
            ws.cell(top + 1 + i, col).comment = hover_note(clean_cell(text))
    print_setup(ws, top)
    from rstools.fsutil import plain_text
    plain_text(ws)                       # text from the inputs is never stored as a formula
    return ws


A4_WIDE = 200                       # columns' widths in all (characters) that print readably one A4 page wide ...
A3_WIDE = 350                       # ... and one A3 page wide (fitted, about 60% at this width); a wider sheet
#                                     prints at 60% over several pages across, never smaller


def print_setup(ws, heading_rows: int = 1, gridlines: bool = False, key_cols: int = 1, footer: bool = True,
                one_wide: bool = False):
    """The shared page set-up: landscape, the heading rows repeated on every page, the sheet's name and page
    numbers at the foot, and (on screen) no gridlines. A sheet up to A4_WIDE prints one A4 page wide, up to
    A3_WIDE one A3 page wide; a wider one prints on A3 at 60%, several pages across, its first `key_cols`
    columns repeated on each, so it can still be read. `one_wide`: one A3 page wide however wide it is."""
    from openpyxl.utils import get_column_letter
    from openpyxl.worksheet.properties import PageSetupProperties
    ws.page_setup.orientation = "landscape"
    across = sheet_width(ws)
    ws.page_setup.paperSize = "9" if across <= A4_WIDE else "8"            # A4, A3 (openpyxl's PAPERSIZE_A4, A3)
    if one_wide or across <= A3_WIDE:
        ws.sheet_properties.pageSetUpPr = PageSetupProperties(fitToPage=True)
        ws.page_setup.fitToWidth, ws.page_setup.fitToHeight = 1, 0
    else:
        ws.sheet_properties.pageSetUpPr = PageSetupProperties(fitToPage=False)
        ws.page_setup.scale = 60
        ws.print_title_cols = f"A:{get_column_letter(max(key_cols, 1))}"
    if heading_rows:
        ws.print_title_rows = f"1:{heading_rows}"
    if footer:
        ws.oddFooter.left.text = "&A"
        ws.oddFooter.right.text = "Page &P of &N"
    ws.sheet_view.showGridLines = gridlines


def sheet_width(ws) -> float:
    """The sheet's columns' widths in all, in characters (Excel's default for a column not set)."""
    from rstools.printfit import width
    return width(ws)


def save(wb, path: str, title: str, sections=None):
    """Excel through the repaired writer (opens cleanly in Excel), or PDF / Word from the sheets
    (or from `sections`, when the sheets need laying out differently on paper). A workbook says when it was made and
    by which version (rstools.made); a PDF or Word copy says so under its title."""
    if path.lower().endswith(".xlsx"):
        from rstools import made
        from rstools.xlsave import save_workbook
        made.add(wb)
        save_workbook(wb, path, quick=True)          # (the same file sooner: 2 s of a big delay report)
    else:
        from rstools.docexport import sections_from_workbook, write_document
        write_document(path, title, sections if sections is not None else sections_from_workbook(wb))
