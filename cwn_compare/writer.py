"""Apply a list of changes to the updated CWN workbook.

* changed cells are filled with the round's highlight colour
* with "show previous value" on, the old value is shown struck through on the
  line above the new value in the same cell, in the cell's own font
* explanatory notes (e.g. what an inbound used to form) go in a 'Change notes' column to the right of
  the CWN, on the row of the change they explain
* only cells holding text are coloured (a new or re-inserted train is not coloured across empty cells)
* cancelled trains (and removed rows) are re-inserted struck through
* tabs containing changes get their tab colour set
* ACWN output keeps only changed trains and only changed tabs
"""
from __future__ import annotations

import re
from collections import defaultdict
from copy import copy
from typing import Dict, List, Optional, Set, Tuple

from openpyxl.cell.cell import MergedCell
from openpyxl.cell.rich_text import CellRichText, TextBlock
from openpyxl.cell.text import InlineFont
from openpyxl.styles import PatternFill, Alignment

from rstools.fsutil import clean_cell
from .compare import Change
from .model import CWNModel, SheetModel, Block, cell_text
from .options import Options
from .sheetrows import set_link
from rstools.xlsave import MAX_AUTO_WIDTH, col_dim, text_width

_LINK_RE = re.compile(r"^'?(.*?)'?!\$?([A-Z]{1,3})\$?(\d+)(.*)$")


def _fill(colour: str) -> PatternFill:
    from rstools.xlsave import fill
    return fill(colour)


def _font_with(font, **kw):
    f = copy(font)
    for k, v in kw.items():
        setattr(f, k, v)
    return f


def _set_fill(cell, fill: PatternFill, known: Dict[int, Tuple[PatternFill, int]]) -> None:
    """cell.fill = fill, the fill's number in the workbook found once (`known`: id of the fill -> the fill, kept so
    its id is never reused, and its number)."""
    got = known.get(id(fill))
    if got is None or cell._style is None:         # (a cell with no style record of its own: the usual way)
        cell.fill = fill
        known[id(fill)] = (fill, cell._style.fillId)
    else:
        cell._style.fillId = got[1]


def _inline(font, strike: bool = False) -> InlineFont:
    """Rich-text run font identical to the cell's own font (optionally struck through)."""
    return InlineFont(rFont=font.name, charset=font.charset, family=font.family, b=font.b, i=font.i,
                      strike=True if strike else None, outline=font.outline, shadow=font.shadow,
                      condense=font.condense, extend=font.extend,
                      color=copy(font.color) if font.color is not None else None,
                      sz=font.sz, u=font.u, vertAlign=font.vertAlign, scheme=font.scheme)


def resolve_row(c: Change, blk: Optional[Block]) -> Optional[int]:
    if blk is None:
        return None
    if c.target == "unit":
        if c.target_key.startswith("#") and c.target_key[1:].isdecimal():      # a unit with no diagram number
            i = int(c.target_key[1:])
            return blk.units[i].row if i < len(blk.units) else None
        for u in blk.units:
            if u.diag == c.target_key:
                return u.row
        return blk.units[0].row if len(blk.units) == 1 else None
    if c.target == "note":
        for r, t, _d in blk.notes:
            if t == c.target_key:
                return r
        return None
    if c.target == "nw":
        for r, key, _d in blk.nw:
            if key == c.target_key:
                return r
        return None
    if c.target == "inrow":
        for u in blk.units:
            if u.in_id == c.target_key:
                return u.row
    return blk.start_row


class _SheetOps:
    def __init__(self, sm: SheetModel):
        self.sm = sm
        self.cells: Dict[tuple, dict] = {}
        self.row_fill: Dict[int, str] = {}
        self.inserts: Dict[int, list] = defaultdict(list)
        self.changed_blocks: Set[str] = set()
        self.notes: Dict[int, List[tuple]] = defaultdict(list)    # row -> [(note, colour)]
        self.rounds: List[tuple] = []   # (round, colour) of applied changes
        self.footer_changed = False

    def cell(self, r, c):
        return self.cells.setdefault((r, c), {"fill": None, "old": [], "cur": None, "seen": set(), "prev": None})

    @property
    def any(self):
        return bool(self.cells or self.row_fill or self.inserts or self.notes)


def apply_changes(wb, model: CWNModel, changes: List[Change], opts: Options,
                  acwn: bool = False, only_blocks: bool = False) -> Dict[str, int]:
    """Mutates wb.  Returns {sheet title: number of changes applied}. only_blocks: `model` holds only
    some trains (chosen days) - every other train's rows are left out of the output."""
    by_sheet: Dict[str, List[Change]] = defaultdict(list)
    for c in sorted(changes, key=lambda x: x.round):
        if opts.cat(c.category, "cwn"):
            by_sheet[c.sheet].append(c)

    if not opts.keep_links:
        # first, so rich-text old/new values and re-inserted rows pick up the plain fonts
        remove_hyperlinks(wb)
    summary: Dict[str, int] = {}
    row_maps: Dict[str, Dict[int, Optional[int]]] = {}
    removed_titles = set()
    for sk, sm in model.sheets.items():
        ws = wb[sm.title]
        ops = _SheetOps(sm)
        blocks = sm.block_by_key()
        n_applied = 0
        for c in by_sheet.get(sk, []):
            if _apply_one(c, ops, blocks, opts):
                n_applied += 1
                ops.rounds.append((c.round, c.colour))
        if not ops.any:
            if acwn:                                # ACWN: tabs without changes are left out
                removed_titles.add(ws.title)
                wb.remove(ws)
                continue
            if not only_blocks:                     # nothing to change on this tab
                continue
        else:
            summary[sm.title] = n_applied
        dims = ws.row_dimensions                 # .get: looking a row up must not create one for every row
        orig_heights = {r: d.height for r, d in dims.items() if r > sm.header_row}
        _write_cell_ops(ws, ops, opts.only_changed)
        if ops.inserts or acwn or only_blocks:
            keep: Optional[Set[int]] = None
            if acwn or only_blocks:
                keep = set()
                for b in sm.blocks:
                    if not acwn or b.key in ops.changed_blocks:
                        keep.update(range(b.start_row, b.end_row + 1))
                if ops.footer_changed or only_blocks:        # the berthing arrangements stay with their trains
                    keep.update(e["r"] for e in sm.footer)
            row_maps[ws.title] = _rebuild(ws, sm, keep, ops.inserts, orig_heights)
        if opts.highlight_tabs and ops.rounds:
            ws.sheet_properties.tabColor = "FF" + max(ops.rounds)[1][-6:].upper()

    if opts.keep_links:
        _fix_hyperlinks(wb, row_maps, removed_titles)
    tidy_workbook(wb)
    return summary


def _anchor_row(c: Change, sm: SheetModel, blocks: Dict[str, Block]) -> int:
    if c.anchor == "__TOP__":
        return sm.header_row
    if c.anchor in blocks:
        return blocks[c.anchor].end_row
    after = sm.header_row          # anchor gone: fall back to time order
    for b in sm.blocks:
        st = b.sort_time
        if c.sort_time is None or (st is not None and st <= c.sort_time):
            after = b.end_row
    return after


def _apply_one(c: Change, ops: _SheetOps, blocks: Dict[str, Block], opts: Options) -> bool:
    sm = ops.sm
    show_old = opts.cat(c.category, "show_old") and not c.hide_old
    colour = c.colour
    if c.kind == "remove_block":
        insert = True if c.category == "CANCELLED" else show_old
        if not insert or not c.rows:
            return False
        after = _anchor_row(c, sm, blocks)
        ops.inserts[after].append({"type": "rows", "rows": c.rows, "colour": colour,
                                   "template": max(after, sm.header_row + 1)})
        return True

    if c.target == "footer":                 # a line of the platform workings' berthing arrangements
        entry = next((e for e in sm.footer if e["label"] == c.target_key), None)
        if entry is None or not c.new:
            return False
        st = ops.cell(entry["r"], entry["col"])
        st["fill"] = colour
        st["cur"] = c.new
        if st["prev"] is None and c.old:
            st["prev"] = c.old
        if show_old and c.old and c.old != c.new:
            st["old"].append(c.old)
        ops.footer_changed = True
        return True

    blk = blocks.get(c.block_key)
    if blk is None:
        return False
    ops.changed_blocks.add(blk.key)

    if c.kind == "add_block":
        for row in range(blk.start_row, blk.end_row + 1):
            ops.row_fill[row] = colour
        return True
    if c.kind == "add_row":
        r = resolve_row(c, blk)
        if r is None:
            return False
        ops.row_fill[r] = colour
        return True
    if c.kind == "remove_row":
        if show_old and c.rows:
            ops.inserts[blk.end_row].append({"type": "rows", "rows": c.rows, "colour": colour,
                                             "template": blk.start_row})
        else:   # flag the train so the change is still visible
            ops.cell(blk.start_row, sm.cols["id"])["fill"] = colour
        return True

    # modify
    r = resolve_row(c, blk)
    col = sm.cols.get(c.field)
    if r is None or col is None:
        return False
    st = ops.cell(r, col)
    st["fill"] = colour
    if c.target != "inrow":
        st["cur"] = c.new
        if st["prev"] is None and c.old:
            st["prev"] = c.old                       # (the first value it had: what the words are marked against)
        old_text = c.old or "-"
        if show_old and c.old != c.new and (c.round, old_text) not in st["seen"]:
            st["seen"].add((c.round, old_text))       # never stack the same old value twice
            st["old"].append(old_text)
    if show_old and c.note and all(n != c.note for n, _c in ops.notes[r]):
        ops.notes[r].append((c.note, colour))           # shown to the right of the change
    if c.target == "inrow" and not blk.is_berth:
        ops.cell(blk.start_row, sm.cols["id"])["fill"] = colour
    return True


def _marked(cell, st: dict):
    """A changed cell's text with only its changed words marked (rstools.richmark), or None where nothing would
    show the change (no text left, or a number or date): that cell keeps its fill."""
    from rstools.richmark import marked_text
    cur = clean_cell(st["cur"] if st["cur"] is not None else cell_text(cell.value))
    if not cur or (st["cur"] is None and not isinstance(cell.value, str)):
        return None
    return marked_text(cur, clean_cell(st["prev"]) if st["prev"] else None, st["fill"][-6:], cell.font)


def _mark_merged(ws, cells: Dict[tuple, dict], inside: Dict[tuple, str]) -> None:
    """Changes on a merged area's cells other than its first (`inside`: their places and colours), which hold and
    show nothing: the area's first cell is filled, its text left alone, unless it has a change of its own. What
    changed is in the report (5.0.47; it stopped the comparison)."""
    for area in ws.merged_cells.ranges:
        first = (area.min_row, area.min_col)
        colours = [colour for (r, c), colour in inside.items()
                   if area.min_row <= r <= area.max_row and area.min_col <= c <= area.max_col]
        if colours and first not in cells:
            ws.cell(*first).fill = _fill(colours[-1])


def _write_cell_ops(ws, ops: _SheetOps, words: bool = False):
    """The changes on a tab: each changed cell filled (words: its changed words bold in a darker shade of the
    colour, no fill, 4.37.31), with its old values struck through above where shown, and added rows filled."""
    default_h = ws.sheet_format.defaultRowHeight or 15
    lines_per_row: Dict[int, tuple] = {}
    col_need: Dict[int, float] = {}
    inside: Dict[tuple, str] = {}
    for (r, c), st in ops.cells.items():
        cell = ws.cell(row=r, column=c)
        if isinstance(cell, MergedCell):
            inside[(r, c)] = st["fill"]
            continue
        marked = _marked(cell, st) if words and st["fill"] else None
        if st["fill"] and marked is None:
            cell.fill = _fill(st["fill"])
        if not st["old"]:
            if marked is not None:
                cell.value = marked
            continue
        font = cell.font
        cur = clean_cell(st["cur"] if st["cur"] is not None else cell_text(cell.value))
        runs = []
        olds = [clean_cell(o) for o in st["old"]]
        for k, old in enumerate(olds):
            last = k == len(olds) - 1
            # the line break sits inside the struck run so it is never a whitespace-only run
            runs.append(TextBlock(_inline(font, strike=True), old if (last and not cur) else old + "\n"))
        if cur:
            runs += list(marked) if marked is not None else [TextBlock(_inline(font), cur)]
        cell.value = CellRichText(runs)
        al = cell.alignment
        cell.alignment = Alignment(horizontal=al.horizontal, vertical=al.vertical, wrap_text=True,
                                   indent=al.indent, text_rotation=al.text_rotation)
        n_lines = len(olds) + (1 if cur else 0)
        sz = float(font.sz or 11)
        prev = lines_per_row.get(r, (1, 0))
        lines_per_row[r] = (max(prev[0], n_lines), max(prev[1], sz))
        need = max(text_width(t, font) for t in olds + [cur])
        col_need[c] = max(col_need.get(c, 0), need)

    if inside:
        _mark_merged(ws, ops.cells, inside)

    for r, (n, sz) in lines_per_row.items():
        line_h = max(ws.row_dimensions[r].height or default_h, sz * 1.32)
        ws.row_dimensions[r].height = round(line_h * n, 2)
    for c, need in col_need.items():
        dim = col_dim(ws, c)
        cur_w = dim.width if dim.width else 8.43
        if need > cur_w:
            dim.width = min(round(need, 1), max(cur_w, MAX_AUTO_WIDTH))

    max_col = ops.sm.max_col
    for r, colour in ops.row_fill.items():
        f = _fill(colour)
        for c in range(1, max_col + 1):
            cell = ws.cell(row=r, column=c)
            if cell.value not in (None, ""):             # colour the text, not the empty cells
                if words and isinstance(cell.value, str) and cell.value.strip():
                    from rstools.richmark import marked_text   # (a new row: all its text marked)
                    cell.value = marked_text(clean_cell(cell.value), None, colour[-6:], cell.font)
                else:
                    cell.fill = f
    if ops.notes:
        _write_notes(ws, ops)


NOTES_HEADING = "Change notes"


def _write_notes(ws, ops: _SheetOps):
    """Notes in a column just right of the CWN, beside the change they explain: the first one free, as a CWN may
    have a column of its own there (Remarks), which is kept (CWN-8). An earlier comparison's notes are written on."""
    sm = ops.sm
    col = sm.max_col + 1
    used = {c for (r, c), cell in ws._cells.items() if c >= col and r >= sm.header_row and cell_text(cell.value)}
    while ((col in used and cell_text(ws.cell(row=sm.header_row, column=col).value) != NOTES_HEADING)
           or any(isinstance(ws._cells.get((r, col)), MergedCell) for r in (sm.header_row, *ops.notes))):
        col += 1                                   # (a merged area's later cells can hold no note, 5.0.47)
    head = ws.cell(row=sm.header_row, column=col)
    src = ws.cell(row=sm.header_row, column=sm.max_col)
    head.value = NOTES_HEADING
    if src.has_style:
        head._style = copy(src._style)
    width = len(NOTES_HEADING) + 2
    for r, notes in ops.notes.items():
        cell = ws.cell(row=r, column=col)
        text = "; ".join(n for n, _c in notes)
        cell.value = clean_cell(text)
        if cell.data_type == "f":
            cell.data_type = "s"           # a note is text, never a formula
        cell.fill = _fill(notes[-1][1])
        cell.font = _font_with(ws.cell(row=r, column=1).font, i=True, strike=None, u=None)
        cell.alignment = Alignment(vertical="center", wrap_text=len(text) > MAX_AUTO_WIDTH)
        width = max(width, min(len(text) + 2, MAX_AUTO_WIDTH))
    col_dim(ws, col).width = width


def _rebuild(ws, sm: SheetModel, keep: Optional[set], inserts: Dict[int, list],
             orig_heights: Dict[int, Optional[float]]) -> Dict[int, Optional[int]]:
    """Rewrite the data area of a sheet with inserted rows and/or only kept rows.

    Returns {original row: new row (None if dropped)} so hyperlinks can be re-pointed.
    """
    from rstools.xlsave import data_extent
    hr = sm.header_row
    max_row, data_cols = data_extent(ws)          # not formatting that runs on past the data
    max_row = max(max_row, hr)
    mc = max(data_cols, sm.max_col + 1)
    merged = [(m.min_row, m.max_row, m.min_col, m.max_col) for m in list(ws.merged_cells.ranges)
              if m.min_row > hr or (m.max_row > hr and m.min_col <= mc)]     # (or a heading joined to the rows below)
    for mr in merged:                              # (platform workings: merged label cells) moved with their rows
        ws.unmerge_cells(start_row=mr[0], end_row=mr[1], start_column=mr[2], end_column=mr[3])
    snap = {}
    for r in range(hr + 1, max_row + 1):
        cells = []
        for c in range(1, mc + 1):
            cell = ws.cell(row=r, column=c)
            cells.append((cell.value, copy(cell._style), cell.hyperlink, copy(cell.comment) if cell.comment else None))
            cell.hyperlink = None
            cell.comment = None               # comments move with their rows (as in reorder._rewrite)
        dim = ws.row_dimensions.get(r)
        snap[r] = (cells, (dim.height, dim.hidden, dim.outlineLevel) if dim is not None else None)

    seq = [("ins", x) for x in inserts.get(hr, [])]
    for r in range(hr + 1, max_row + 1):
        if keep is None or r in keep:
            seq.append(("src", r))
        seq.extend(("ins", x) for x in inserts.get(r, []))

    row_map: Dict[int, Optional[int]] = dict.fromkeys(snap)
    struck: Dict[tuple, int] = {}                  # (font number, bold, italic) -> the struck-through font's number
    fills: Dict[int, Tuple[PatternFill, int]] = {}   # id of a fill -> it and its number in the workbook
    no_fill = PatternFill(fill_type=None)
    t = hr + 1
    for kind, item in seq:
        if kind == "src":
            cells, dim = snap[item]
            for c, (v, style, link, comment) in enumerate(cells, start=1):
                cell = ws.cell(row=t, column=c)
                cell.value = v
                if cell.data_type == "f":      # the CWN is read as values, so this is text: never a live formula
                    cell.data_type = "s"
                cell._style = copy(style)
                if link is not None:
                    set_link(cell, copy(link))
                if comment is not None:
                    cell.comment = comment
            if dim is not None or t in ws.row_dimensions:      # height, and hidden / grouped rows stay hidden
                d = ws.row_dimensions[t]
                d.height, d.hidden, d.outlineLevel = dim if dim is not None else (None, False, 0)
            row_map[item] = t
            t += 1
            continue
        tmpl_cells = snap.get(item["template"], snap.get(hr + 1, ([], None)))[0]
        tmpl_h = orig_heights.get(item["template"])
        fill = _fill(item["colour"])
        for spec in item["rows"]:                      # removed rows put back, struck through
            vals = spec.get("v", [])
            fmts = spec.get("nf") or {}                # its times' own formats (LOW-12)
            for c in range(1, mc + 1):
                cell = ws.cell(row=t, column=c)
                v = vals[c - 1] if c - 1 < len(vals) else None
                cell.value = None if v in ("", None) else clean_cell(v)
                if cell.data_type == "f":
                    cell.data_type = "s"       # a re-inserted train's text, never a live formula
                if c - 1 < len(tmpl_cells):
                    cell._style = copy(tmpl_cells[c - 1][1])
                fmt = fmts.get(str(c - 1)) if isinstance(fmts, dict) else None
                if isinstance(fmt, str) and isinstance(cell.value, (int, float)):
                    cell.number_format = fmt           # a time shown as a time, not as the row beside it is
                if cell.value is not None:             # strike and colour the text, not the empty cells
                    key = (getattr(cell._style, "fontId", None), bool(spec.get("b")), bool(spec.get("i")))
                    # the struck font's number in the workbook, found once (hashing a new copy of the font for every
                    # cell was most of a run)
                    if key[0] is not None and key in struck:
                        cell._style.fontId = struck[key]
                    else:
                        cell.font = _font_with(cell.font, b=key[1], i=key[2], strike=True)
                        if key[0] is not None and cell._style is not None:
                            struck[key] = cell._style.fontId
                    _set_fill(cell, fill, fills)
                else:                                  # (which may have copied a neighbour's highlight)
                    _set_fill(cell, no_fill, fills)
            d = ws.row_dimensions[t]
            d.height, d.hidden, d.outlineLevel = tmpl_h, False, 0     # a put-back train is always shown
            t += 1

    for r0, r1, c0, c1 in merged:
        a, b = r0 if r0 <= hr else row_map.get(r0), row_map.get(r1)
        if a is not None and b is not None and (a, c0) != (b, c1):
            ws.merge_cells(start_row=a, end_row=b, start_column=c0, end_column=c1)
    if t <= max_row:
        ws.delete_rows(t, max_row - t + 1)
    for r in range(t, max_row + 1):
        if r in ws.row_dimensions:
            del ws.row_dimensions[r]
    if ws.auto_filter.ref:
        m = re.match(r"^([A-Z]+\d+):([A-Z]+)\d+$", ws.auto_filter.ref)
        if m:
            ws.auto_filter.ref = f"{m.group(1)}:{m.group(2)}{max(t - 1, hr)}"
    from .sheetrows import move_ranges
    tail = t - 1 - max_row                     # rows below the data move by as many rows as were added or dropped

    def new_row(r: int) -> Optional[int]:
        return r if r <= hr else row_map[r] if r in row_map else r + tail
    move_ranges(ws, new_row)                   # data validations and conditional formats follow (LOW-11)
    return row_map


def _fix_hyperlinks(wb, row_maps: "Dict[str, Dict[int, Optional[int]]] | Dict[str, Dict[int, int]]",
                    removed_titles: set):
    """CWN cells link to rows on other tabs: re-point them after rows were inserted/removed."""
    if not row_maps and not removed_titles:
        return
    for ws in wb.worksheets:
        for cell in list(ws._cells.values()):
            link = cell.hyperlink
            if link is None or not link.location:
                continue
            m = _LINK_RE.match(link.location)
            if not m:
                continue
            title, col, row, rest = m.group(1).replace("''", "'"), m.group(2), int(m.group(3)), m.group(4)
            if title in removed_titles:
                cell.hyperlink = None
                continue
            rmap = row_maps.get(title)
            if not rmap or row not in rmap:
                continue
            new_row = rmap[row]
            q = "'" + title.replace("'", "''") + "'"
            nl = copy(link)
            nl.location = f"{q}!{col}{new_row}{rest}" if new_row else f"{q}!A1"
            set_link(cell, nl)


def remove_hyperlinks(wb, where=None):
    """Drop the tab-to-tab headcode links (tens of thousands of them make Excel slow to open).
    The link styling (underline and link colour) goes too, so the text reads as normal text.
    `where(sheet_title, row, column)`, if given, limits this to the cells it returns True for."""
    plain = {}
    for ws in wb.worksheets:
        for cell in ws._cells.values():
            if cell.hyperlink is None:
                continue
            if where is not None and not where(ws.title, cell.row, cell.column):
                continue
            cell.hyperlink = None
            style = getattr(cell, "_style", None)
            if style is None:                       # merged cells / cells moved without a style record
                continue
            font_id = style.fontId
            if font_id not in plain:
                font = cell.font
                plain[font_id] = _font_with(font, u=None, color=None) if font.u else None
            if plain[font_id] is not None:
                cell.font = plain[font_id]
        if where is None:
            ws._hyperlinks = []


def tidy_workbook(wb):
    """Write empty-string cells as truly empty cells (Excel can reject empty inline strings)
    and drop out-of-range print settings carried over from the source file."""
    for ws in wb.worksheets:
        ps = ws.page_setup
        for attr in ("copies", "horizontalDpi", "verticalDpi", "scale", "paperSize"):
            if getattr(ps, attr, None) in (0, "0"):
                setattr(ps, attr, None)
        for cell in ws._cells.values():
            if cell._value == "":
                cell._value = None
                cell.data_type = "n"
