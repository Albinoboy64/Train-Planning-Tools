"""The Summary sheet at the front of a report workbook (the owner's choice of 16 Dec 2026, Q-020): stage 4's data
note, one line each for the files and their dates, the choices made and the headline counts, as the reports' own
"What was compared" / "What was checked" text says them. Reports that already start with a summary keep theirs;
the station working book, printed and handed out as it is, has none."""
from __future__ import annotations

from typing import Iterable

TITLE = "Summary"
WIDTH = 120                     # characters: the lines wrap within one A4 landscape page


def add(wb, heading: str, lines: Iterable[str]) -> None:
    """Put a Summary sheet, headed `heading` ('What was checked'), first in the openpyxl workbook `wb`, and open
    the workbook on it."""
    from openpyxl.styles import Alignment
    from rstools.timetable.xlstyle import add_sheet
    rows = [[line] for line in lines if line]
    add_sheet(wb, TITLE, [heading], rows, [WIDTH])
    ws = wb.worksheets[-1]
    for row in ws.iter_rows(min_row=2, max_col=1):
        for cell in row:
            cell.alignment = Alignment(wrap_text=True, vertical="top")
    wb.move_sheet(ws, offset=-(len(wb.worksheets) - 1))
    wb.active = 0
    for other in wb.worksheets[1:]:
        other.sheet_view.tabSelected = False
