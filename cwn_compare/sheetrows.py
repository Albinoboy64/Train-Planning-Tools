"""Inserting rows into a worksheet with everything below moving with its rows. openpyxl's insert_rows moves
cell values and styles only: merged cells, row heights / hidden / outline levels, each hyperlink's own cell
reference, data validations and conditional formats stay behind, so they would land on the wrong rows."""
from __future__ import annotations

from typing import Callable, Dict, Iterable, List, Optional, Tuple

from openpyxl.worksheet.cell_range import MultiCellRange


def insert_rows(ws, at: int, n: int) -> None:
    """Insert `n` empty rows above row `at`; merged cells, row formats and hyperlinks below move with their rows."""
    if n <= 0:
        return
    dims = {r: (d.height, d.hidden, d.outlineLevel) for r, d in ws.row_dimensions.items()
            if r >= at and (d.height or d.hidden or d.outlineLevel)}
    moved = [m for m in ws.merged_cells.ranges if m.min_row >= at]
    for m in moved:
        ws.merged_cells.remove(m)
    ws.insert_rows(at, n)
    for r in dims:
        d = ws.row_dimensions[r]
        d.height, d.hidden, d.outlineLevel = None, False, 0
    for r, (height, hidden, level) in dims.items():
        d = ws.row_dimensions[r + n]
        d.height, d.hidden, d.outlineLevel = height, hidden, level
    for m in moved:
        m.shift(0, n)
        ws.merged_cells.add(m)
    for cell in list(ws._cells.values()):
        if cell.row >= at + n and cell.hyperlink is not None:
            cell.hyperlink = cell.hyperlink          # the setter points the link at the cell's new address
    move_ranges(ws, lambda r: r + n if r >= at else r)


MAX_ROW = 1048576                                    # Excel's last row


def _moved(sqref, new_row: Callable[[int], Optional[int]]) -> List[str]:
    """The cell ranges of `sqref` on their rows' new places: each from its first to its last row still there (rows
    put in between widen it, as in Excel); a range with none of its rows left is dropped."""
    out = []
    for rng in sqref.ranges:
        first = next((new_row(r) for r in range(rng.min_row, rng.max_row + 1) if new_row(r) is not None), None)
        last = next((new_row(r) for r in range(rng.max_row, rng.min_row - 1, -1) if new_row(r) is not None), None)
        if first is None or last is None:
            continue
        rng = rng.__class__(min_col=rng.min_col, max_col=rng.max_col, min_row=min(first, MAX_ROW),
                            max_row=min(max(first, last), MAX_ROW))
        out.append(rng.coord)
    return out


def move_ranges(ws, new_row: Callable[[int], Optional[int]]) -> None:
    """Data validations and conditional formats follow their rows (LOW-11). `new_row(old row)`: its new row, or
    None if it is gone. (Formulas inside a rule are not rewritten.)"""
    for dv in list(ws.data_validations.dataValidation):
        ranges = _moved(dv.sqref, new_row)
        if ranges:
            dv.sqref = MultiCellRange(" ".join(ranges))
        else:
            ws.data_validations.dataValidation.remove(dv)
    if not ws.conditional_formatting:
        return
    from openpyxl.formatting.formatting import ConditionalFormattingList
    old = [(cf.sqref, list(cf.rules)) for cf in ws.conditional_formatting]
    ws.conditional_formatting = ConditionalFormattingList()
    for sqref, rules in old:
        ranges = _moved(sqref, new_row)
        for rule in rules if ranges else ():
            ws.conditional_formatting.add(" ".join(ranges), rule)


def row_map(inserts: Iterable[Tuple[int, int]], last_row: int) -> Dict[int, int]:
    """{old row: new row} after inserting (at, n) blocks given bottom-up (each `at` in the sheet's original rows,
    highest first), for the rows that moved. Used to re-point links from other tabs (writer._fix_hyperlinks)."""
    points = sorted(inserts)
    out: Dict[int, int] = {}
    for r in range(1, last_row + 1):
        shift = sum(n for at, n in points if at <= r)
        if shift:
            out[r] = r + shift
    return out
