"""When a report was made and by which version of the app: the one *Made* line of every Excel report (UXR-8).
CWNs, station working books, berthing charts and the trackers' own sheets are not reports and have none. A Stats Pack
says it on its Glossary (*Created (version)*), and the PDF and Word copies under their title (rstools.docexport)."""
from __future__ import annotations

import datetime
from copy import copy

LABEL = "Made"


def text() -> str:
    """'24/12/2026 10:05 by Train Planning Tools 5.0.35' (the date, time and version are masked where a check compares
    outputs: rstools.outputread.masker)."""
    from cwn_compare import __version__
    from rstools.branding import APP_NAME
    return f"{datetime.datetime.now():%d/%m/%Y %H:%M} by {APP_NAME} {__version__}"


def line() -> str:
    return f"{LABEL}: {text()}"


def said(ws) -> bool:
    """The sheet has its Made line already, as a line of its own or as a row of its Item and Detail table."""
    return any(isinstance(v, str) and (v == LABEL or f"{LABEL}: " in v)
               for (v,) in ws.iter_rows(max_col=1, values_only=True))


def add(wb) -> None:
    """Give an openpyxl workbook of results its Made line, unless it has one: at the foot of the Summary sheet, else of
    the Notes sheet; a report with neither has it in the note above its first table, or else under that table."""
    front = wb.worksheets[0]
    summary = next((ws for ws in wb.worksheets if ws.title == "Summary"), None)
    notes = next((ws for ws in wb.worksheets if ws.title == "Notes"), None)
    if any(said(ws) for ws in (front, summary, notes) if ws is not None):
        return
    if summary is not None or notes is not None:
        _foot(summary if summary is not None else notes)
    elif not to_note(front):
        _foot(front)


def to_note(ws) -> bool:
    """Put the line under the note above the sheet's table (xlstyle.add_sheet's `note`); False without a note."""
    row = getattr(ws, "tpt_note_row", 0)
    if not row:
        return False
    cell = ws.cell(row, 1)
    cell.value = f"{cell.value}\n{line()}"
    ws.row_dimensions[row].height = (ws.row_dimensions[row].height or 15) + 15
    return True


def _foot(ws) -> None:
    """The line below the sheet's last row: in the look of a one-column sheet's own lines, or a line clear of a
    table with more columns."""
    from openpyxl.styles import Alignment, Font
    last = ws.max_row
    if ws.max_column == 1:
        cell = ws.cell(last + 1, 1, line())
        cell._style = copy(ws.cell(last, 1)._style)
    else:
        cell = ws.cell(last + 2, 1, line())
        cell.font = Font(name="Calibri", size=11, italic=True, color="FF595959")
        cell.alignment = Alignment(vertical="top")          # (never wrapped: it runs on over the empty cells beside)
