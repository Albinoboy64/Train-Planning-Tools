"""Inserting rows into a worksheet with everything below moving with its rows. openpyxl's insert_rows moves
cell values and styles only: merged cells, row heights / hidden / outline levels, each hyperlink's own cell
reference, data validations and conditional formats stay behind, so they would land on the wrong rows."""
from __future__ import annotations

from typing import Callable, Dict, Iterable, List, Optional, Tuple

# (openpyxl is imported where it is used: reorder.py imports this module, and the window imports reorder.py just
# for its output name, where loading openpyxl took 180 ms)


def set_link(cell, link) -> None:
    """cell.hyperlink = link, leaving an empty cell empty: openpyxl's setter writes the link's address into an empty
    cell as its text, so a CWN row cleared of its values but not of its links would read as a train named 'SOU'!N4."""
    empty = cell._value is None
    cell.hyperlink = link
    if empty and link is not None:
        cell._value = None
        cell.data_type = "n"


def empty_linked_cells(wb) -> None:
    """Cells read with their own sheet link's address as their text made empty again: openpyxl gives an empty cell
    with a link that text as it reads a workbook (not in read-only mode, which reads no links), and a cell whose text
    is exactly the place it links to was empty in the file. A link to a web address is left alone (Excel links
    a typed address to itself)."""
    for ws in wb.worksheets:
        for cell in getattr(ws, "_cells", {}).values():
            link = getattr(cell, "_hyperlink", None)       # (a merged cell has none)
            if link is not None and not link.target and link.location and cell._value == link.location:
                cell._value = None
                cell.data_type = "n"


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
            set_link(cell, cell.hyperlink)          # the setter points the link at the cell's new address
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


def _reordered(sqref, new_row: Callable[[int], Optional[int]], lo: int, hi: int) -> List[str]:
    """The cell ranges of `sqref` when rows `lo` to `hi` change order: each row of a range there goes to its own
    new place (the range is split where its rows part), rows outside stay put."""
    out = []
    for rng in sqref.ranges:
        a, b = rng.min_row, rng.max_row
        pieces = [(a, min(b, lo - 1))] if a < lo else []
        if b > hi:
            pieces.append((max(a, hi + 1), b))
        rows = (new_row(r) for r in range(max(a, lo), min(b, hi) + 1))
        pieces += [(n, n) for n in rows if n is not None]
        joined: List[list] = []
        for start, end in sorted(pieces):
            if joined and start <= joined[-1][1] + 1:
                joined[-1][1] = max(joined[-1][1], end)
            else:
                joined.append([start, end])
        out += [rng.__class__(min_col=rng.min_col, max_col=rng.max_col, min_row=start, max_row=end).coord
                for start, end in joined]
    return out


def move_ranges(ws, new_row: Callable[[int], Optional[int]], reordered: Optional[Tuple[int, int]] = None) -> None:
    """Data validations and conditional formats follow their rows (LOW-11). `new_row(old row)`: its new row, or
    None if it is gone. `reordered` (first, last): only those rows move, each to its own place, in any order
    (reorder.py); otherwise rows keep their order and rows put in between widen a range. A conditional format's
    formulas move with its range's top row (data validations' formulas, lists elsewhere, are left as they are)."""
    from openpyxl.worksheet.cell_range import MultiCellRange

    def moved(sqref) -> List[str]:
        return _reordered(sqref, new_row, *reordered) if reordered else _moved(sqref, new_row)
    for dv in list(ws.data_validations.dataValidation):
        ranges = moved(dv.sqref)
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
        ranges = moved(sqref)
        if not ranges:
            continue
        was, now = _top(sqref.ranges), _top(MultiCellRange(" ".join(ranges)).ranges)
        for rule in rules:
            ws.conditional_formatting.add(" ".join(ranges), _rule_moved(rule, was, now))


def _top(ranges) -> int:
    return min((r.min_row for r in ranges), default=1)


def _rule_moved(rule, was: int, now: int):
    """A conditional format's rule for its range moved from top row `was` to `now`: its formulas are relative to
    the range's top-left cell, so they move with it (a rule testing $C3 on rows 3 to 10 tests $C5 on 5 to 12)."""
    if was == now or not getattr(rule, "formula", None):
        return rule
    import copy

    from openpyxl.formula.translate import Translator
    out = copy.copy(rule)
    out.formula = [Translator("=" + f, origin=f"A{was}").translate_formula(f"A{now}")[1:] for f in rule.formula]
    return out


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
