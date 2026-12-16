"""How a workbook prints when its writer chose nothing (the owner's choice of 16 Dec 2026, Q-021): a sheet wider than
an A4 page in portrait prints landscape, one page wide (any number of pages tall), its heading rows repeated on each
page; a narrower sheet repeats its heading rows on each page. The heading rows are those frozen on screen. A sheet
with a page set-up of its own (a writer's, or a planner's CWN copied into an output) keeps it, and nothing on
screen changes."""
from __future__ import annotations

import re

PORTRAIT = 90           # columns' widths in all (characters) that print readably across an A4 page in portrait


def untouched(ws) -> bool:
    """No page set-up chosen: no orientation, fitting, scale, paper or print titles."""
    ps, props = ws.page_setup, ws.sheet_properties.pageSetUpPr
    return (ps.orientation is None and ps.fitToWidth is None and ps.fitToHeight is None and ps.scale is None
            and ps.paperSize is None and not ws.print_title_rows and not ws.print_title_cols
            and (props is None or not props.fitToPage))


def frozen(ws) -> tuple:
    """(heading rows, key columns) frozen on screen: 'C3' is two rows and two columns; (0, 0) for none."""
    m = re.fullmatch(r"([A-Z]+)(\d+)", str(ws.freeze_panes or ""))
    if not m:
        return 0, 0
    from openpyxl.utils import column_index_from_string
    return int(m.group(2)) - 1, column_index_from_string(m.group(1)) - 1


def width(ws) -> float:
    """The sheet's columns' widths in all, in characters (Excel's default for a column not set); a write-only
    sheet, which keeps no cells, by its columns set."""
    from openpyxl.utils import get_column_letter
    dims = ws.column_dimensions
    across = (getattr(ws, "max_column", None) or max((d.max or 0 for d in dims.values()), default=0) or len(dims)
              or 1)
    letters = (get_column_letter(c) for c in range(1, across + 1))
    return sum(((dims[x].width or 8.43) if x in dims else 8.43) for x in letters)


def fit(ws) -> None:
    """Give an untouched sheet the shared page set-up where it needs one (see the module's note)."""
    if not untouched(ws):
        return
    rows, cols = frozen(ws)
    if width(ws) > PORTRAIT:
        from rstools.timetable.xlstyle import print_setup
        print_setup(ws, rows, gridlines=ws.sheet_view.showGridLines is not False, key_cols=max(cols, 1))
    elif rows:
        ws.print_title_rows = f"1:{rows}"


def fit_all(wb) -> None:
    """Every sheet of an ordinary workbook (a write-only sheet is fitted with fit() before its first row: its page
    set-up is written as the first row goes in)."""
    for ws in wb.worksheets:
        fit(ws)
