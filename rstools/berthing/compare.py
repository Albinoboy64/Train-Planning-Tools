"""What changed between two versions of a berthing chart, berth by berth and column by column; and carrying an
earlier issue's highlight colours on to cells that have not changed.

Cells are compared as units and times, not as typed text: spacing slips ('(4 387) 00 45'), the old 'L' count
marker and '12700' / '12 700' do not count as changes."""
from __future__ import annotations

import re
from collections import Counter, defaultdict
from dataclasses import dataclass
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

from .layout import (DAY_COLUMNS, Block, Cell, DepotSheet, GridSheet, Layout, changed_words, day_heads,
                     vacated_text, vacated_words)
from .mapping import norm

Key = Tuple[str, str, int]              # (sheet, berth, day column)


def canonical(text: str) -> str:
    t = " ".join((text or "").split())
    t = re.sub(r"^L\s*(?=[(\d])", "", t)                         # the old counting marker
    t = re.sub(r"\(\s+", "(", t)
    t = re.sub(r"\s+\)", ")", t)
    t = re.sub(r"^(\(?)(\d{1,2})(\d{3})\b", r"\1\2 \3", t)        # '12700' -> '12 700'
    t = re.sub(r"(\d{2})\s*\+\s*(\d{2})", r"\1+\2", t)            # '06 +10' -> '06+10'
    t = re.sub(r"(?<=\s)(\d{2}) (\d{2})\b", r"\1\2", t)          # '00 45' -> '0045'
    t = re.sub(r"(RP)\s+", r"\1", t, flags=re.I)
    t = re.sub(r"\s*TLK$", " TLK", t)
    t = re.sub(r"\bberth\b", "Berth", t, flags=re.I)
    return t.strip()


def cells(layout: Layout) -> Dict[Key, List[Tuple[int, Cell]]]:
    """Every unit cell of a chart's location sheets: (sheet, berth, column) -> [(row, cell)] in row order."""
    out: Dict[Key, List[Tuple[int, Cell]]] = defaultdict(list)
    for sheet in layout.sheets:
        if isinstance(sheet, DepotSheet):
            for dblk in sheet.blocks:
                for r, row in enumerate(dblk.cells):
                    for c, cell in enumerate(row):
                        if cell is not None and cell.text:
                            out[(norm(sheet.name), norm(dblk.title), c)].append((r, cell))
            continue
        for blk in sheet.blocks:
            for off in sorted(blk.units):
                for c, unit in enumerate(blk.units[off]):
                    if unit is not None and unit.text:
                        out[(norm(sheet.name), norm(blk.label), c)].append((off, unit))
    return out


def vacated_cells(layout: Layout) -> Dict[Key, List[Tuple[int, Cell]]]:
    """Every cell of a chart that says a unit has left it (Cell.vacated), as cells() gives the units' cells."""
    out: Dict[Key, List[Tuple[int, Cell]]] = defaultdict(list)
    for sheet in layout.sheets:
        for blk in sheet.blocks:
            rows = sorted(blk.units.items()) if isinstance(blk, Block) else list(enumerate(blk.cells))
            label = blk.label if isinstance(blk, Block) else blk.title
            for r, row in rows:
                for c, cell in enumerate(row):
                    if cell is not None and cell.vacated:
                        out[(norm(sheet.name), norm(label), c)].append((r, cell))
    return out


CHANGED, ADDED, REMOVED = "Changed", "Added", "Removed"
KINDS = (CHANGED, ADDED, REMOVED)
WHOLE_SHEET = "(whole sheet)"


@dataclass
class Change:
    """One difference between two charts (see diff()).

    sheet / berth: the names as the newer chart writes them (berth is WHOLE_SHEET for a sheet only one chart has);
    column: the day / column heading ('SAT START', a depot column, or '' for a whole sheet);
    kind: one of KINDS - CHANGED (a cell's unit or time differs: old -> new), ADDED (only in the newer chart:
    old is '') or REMOVED (only in the older chart: new is '');
    old / new: the cell text as written in each chart ('' where there is none);
    section / rank: the siding location and its position on a sheet that has several ('' / 0 otherwise);
    col: the column's position on the sheet (0 first; -1 for a whole sheet), to put cells in chart order."""
    sheet: str
    berth: str
    column: str
    kind: str
    old: str
    new: str
    section: str = ""
    rank: int = 0
    col: int = -1


def same_cells(old: Layout, new: Layout) -> Dict[Tuple[str, str], List[Tuple[int, str, str]]]:
    """The cells that did not change: {(sheet key, berth key): [(column index, column heading, newer text)]},
    keys as mapping.norm() gives them. Used to show a changed berth's unchanged cells beside its changes."""
    a, b = cells(old), cells(new)
    heads = {norm(sheet.name): day_heads(sheet) for sheet in new.sheets}
    out: Dict[Tuple[str, str], List[Tuple[int, str, str]]] = defaultdict(list)
    for key in sorted(set(a) & set(b), key=lambda k: (k[0], k[1], k[2])):
        sheet_key, berth_key, col = key
        left = Counter(canonical(c.text) for _r, c in a[key])
        head = heads.get(sheet_key, DAY_COLUMNS)
        for _r, c in b[key]:
            t = canonical(c.text)
            if left[t] > 0:
                left[t] -= 1
                out[(sheet_key, berth_key)].append((col, head[col] if col < len(head) else str(col + 1), c.text))
    return out


Words = Dict[Tuple[Key, int], Tuple[int, ...]]     # (key, row) -> the changed words of a CHANGED cell
Gone = Dict[Key, List[Tuple[int, Cell]]]            # key -> the older chart's cells REMOVED: (row, cell)


def diff(old: Layout, new: Layout) -> Tuple[List[Change], Dict[Key, set]]:
    """(changes, marked) of diff_all."""
    changes, marked, _w, _g = diff_all(old, new)
    return changes, marked


def diff_all(old: Layout, new: Layout) -> Tuple[List[Change], Dict[Key, set], Words, Gone]:
    """(changes, marked, words, gone): every Change between the charts, in sheet / berth / column order, {key: rows
    of the newer chart that changed} (for highlighting), and (4.37.26) each CHANGED cell's changed words and the
    older chart's cells that are REMOVED (for the vacated cells). A cell counts as changed when its unit and time
    are not in the same berth's same column in the old chart; within a berth and column, added and removed cells
    are paired up as CHANGED, and any left over are ADDED / REMOVED."""
    a, b = cells(old), cells(new)
    # a sheet renamed slightly between issues ('RDH Up Tonb Goods Loop' / 'RDH Up Tonb Sdg') is the same sheet
    old_sheets = {norm(sh.name) for sh in old.sheets}
    new_sheets = {norm(sh.name) for sh in new.sheets}
    # ... but only when most of its berths are the same too: 'Three Bridges Up Yard' gone and 'Three Bridges Down
    # Sidings' added are two sheets, one removed and one added
    berths_a: Dict[str, set] = {}
    berths_b: Dict[str, set] = {}
    for cells_of, berths in ((a, berths_a), (b, berths_b)):
        for k in cells_of:
            berths.setdefault(k[0], set()).add(k[1])
    rename = {}
    for n in new_sheets - old_sheets:
        match = [o for o in old_sheets - new_sheets if o.split()[:2] == n.split()[:2]]
        if len(match) == 1:
            ob, nb = berths_a.get(match[0], set()), berths_b.get(n, set())
            if not ob or not nb or len(ob & nb) * 2 >= max(len(ob), len(nb)):
                rename[match[0]] = n
    if rename:
        a = {(rename.get(k[0], k[0]),) + k[1:]: v for k, v in a.items()}
        old_sheets = {rename.get(o, o) for o in old_sheets}
    names: Dict[object, str] = {}
    for lay in (old, new):
        for sheet in lay.sheets:
            names[norm(sheet.name)] = sheet.name
            for blk in sheet.blocks:
                names[(norm(sheet.name), norm(getattr(blk, "label", "") or getattr(blk, "title", "")))] = \
                    getattr(blk, "label", "") or getattr(blk, "title", "")
    # the siding location of each berth, on sheets that have several (the newer chart's wins; renamed sheets match)
    where: Dict[Tuple[str, str], Tuple[str, int]] = {}
    for lay in (old, new):
        for sheet in lay.sheets:
            if isinstance(sheet, GridSheet) and len(sheet.sections) > 1:
                sheet_key = norm(sheet.name)
                sheet_key = rename.get(sheet_key, sheet_key) if lay is old else sheet_key
                for blk in sheet.blocks:
                    name = sheet.sections[blk.section] if blk.section < len(sheet.sections) else ""
                    where[(sheet_key, norm(blk.label))] = (name, blk.section)
    changes: List[Change] = []
    marked: Dict[Key, set] = defaultdict(set)
    words: Words = {}
    went: Gone = defaultdict(list)
    heads = {sheet.name: day_heads(sheet) for lay in (old, new) for sheet in lay.sheets}
    for gone in sorted(old_sheets - new_sheets):
        changes.append(Change(names.get(gone, gone), WHOLE_SHEET, "", REMOVED, "Sheet not in the newer chart",
                              ""))
    for fresh in sorted(new_sheets - old_sheets):
        changes.append(Change(names.get(fresh, fresh), WHOLE_SHEET, "", ADDED, "", "Sheet new in this chart"))
    for key in sorted(set(a) | set(b), key=lambda k: (k[0], k[1], k[2])):
        sheet_key, berth_key, col = key
        if sheet_key not in old_sheets or sheet_key not in new_sheets:
            if sheet_key in new_sheets:
                marked[key] |= {r for r, _c in b.get(key, [])}     # a new sheet: all of it is new
            continue
        olds = [canonical(c.text) for _r, c in a.get(key, [])]
        news = b.get(key, [])
        left = Counter(olds)
        added: List[Tuple[int, Cell]] = []
        for r, c in news:
            t = canonical(c.text)
            if left[t] > 0:
                left[t] -= 1
            else:
                added.append((r, c))
        removed = []
        was: List[Tuple[int, Cell]] = []
        for (r0, c0), t in zip(a.get(key, []), olds):   # old cells not found in the new chart
            if left[t] > 0:
                removed.append(t)
                was.append((r0, c0))
                left[t] -= 1
        sheet_name = names.get(sheet_key, sheet_key)
        head = heads.get(sheet_name, DAY_COLUMNS)
        column = head[col] if col < len(head) else str(col + 1)
        berth = names.get((sheet_key, berth_key), berth_key)
        place, rank = where.get((sheet_key, berth_key), ("", 0))
        for i, (r, c) in enumerate(added):
            marked[key].add(r)
            if i < len(removed):
                changes.append(Change(sheet_name, berth, column, CHANGED, removed[i], c.text, place, rank, col))
                got = changed_words(was[i][1].text, c.text)
                if got:
                    words[(key, r)] = got
            else:
                changes.append(Change(sheet_name, berth, column, ADDED, "", c.text, place, rank, col))
        for t in removed[len(added):]:
            changes.append(Change(sheet_name, berth, column, REMOVED, t, "", place, rank, col))
        went[key] += was[len(added):]
    return changes, marked, words, dict(went)


def not_on_newer(changes: Sequence[Change], new: Layout) -> List[str]:
    """A line for each berth with changes that the newer chart does not have, though it has its sheet: nothing of it
    can be marked there (5.0.36, the owner's words)."""
    from rstools.naming import agree, plural
    sheets = {norm(sh.name): {norm(b.label if isinstance(b, Block) else b.title) for b in sh.blocks}
              for sh in new.sheets}
    lost = Counter((c.sheet, c.berth) for c in changes if c.berth != WHOLE_SHEET and
                   norm(c.berth) not in sheets.get(norm(c.sheet), {norm(c.berth)}))
    return [f"{sheet}, {berth} is not on the newer chart, so its {plural(n, 'change')} {agree(n, 'is', 'are')} only in "
            "the change report." for (sheet, berth), n in lost.items()]


def other_days(old: Layout, new: Layout) -> str:
    """Why two charts cannot be compared column by column: they show other nights ('' when they show the same). Two
    charts of the standard week always can."""
    def nights(layout: Layout) -> str:
        return (f"{layout.dates[0]:%d/%m/%Y} to {layout.dates[-2]:%d/%m/%Y}" if layout.dates else
                "the standard week")
    if old.dates == new.dates:
        return ""
    return (f"The two charts show different nights: the original {nights(old)}, the updated {nights(new)}. Choose two "
            "charts of the same nights.")


def highlight(layout: Layout, marked: Dict[Key, set], colour: str, words: Optional[Words] = None,
              gone: Optional[Gone] = None) -> List[str]:
    """Fill the changed cells of a chart with this round's colour, each with the words that changed (Cell.words:
    for a CHANGED cell those in `words`, else all). Each cell in `gone` (a unit that left, 4.37.26) is put back as
    a vacated cell: filled, with a note of what was there, on its old row where that is free, else the first free
    row of its berth. Returns the Notes lines for the vacated cells ('sheet, berth, COLUMN: Vacated: was ...')."""
    words = words or {}
    for sheet in layout.sheets:
        if isinstance(sheet, DepotSheet):
            for dblk in sheet.blocks:
                for r, row in enumerate(dblk.cells):
                    for c, cell in enumerate(row):
                        key = (norm(sheet.name), norm(dblk.title), c)
                        if cell is not None and r in marked.get(key, ()):
                            cell.fill, cell.changed = colour, True
                            cell.words = words.get((key, r))
            continue
        for blk in sheet.blocks:
            for off, units in blk.units.items():
                for c, unit in enumerate(units):
                    key = (norm(sheet.name), norm(blk.label), c)
                    if unit is not None and off in marked.get(key, ()):
                        unit.fill, unit.changed = colour, True
                        unit.words = words.get((key, off))
    return _vacate_all(layout, gone or {}, colour)


def sheet_room(sheet) -> Optional[int]:
    """The rows every berth's box on a location sheet will have as the writer lays it out (None for a depot)."""
    from .writer import sheet_rows
    return sheet_rows(sheet) if isinstance(sheet, GridSheet) else None


def _box_room(blk, room: Optional[int]) -> Optional[int]:
    """The rows one berth's box will have: `room` (sheet_room), or its own on a chart made with smaller boxes."""
    from .writer import box_rows
    return box_rows(blk, "full", room) if room is not None else None


def _vacate_all(layout: Layout, gone: Gone, colour: str) -> List[str]:
    lines: List[str] = []
    shown = vacated_cells(layout) if gone else {}       # (a newer chart that already shows a cell as left: a round's)
    for sheet in layout.sheets:
        heads = day_heads(sheet)
        room = sheet_room(sheet)
        for blk in sheet.blocks:
            label = getattr(blk, "label", "") or getattr(blk, "title", "")
            for c in range(len(heads)):
                key = (norm(sheet.name), norm(label), c)
                for r, was in gone.get(key, []):
                    told = next((x for _r, x in shown.get(key, []) if not x.text and canonical(vacated_text(x.vacated))
                                 == canonical(was.text)), None)
                    if told is not None:
                        shown[key] = [y for y in shown[key] if y[1] is not told]
                        note, told.fill = told.vacated, colour
                    else:
                        note = vacated_words(was)
                        put_vacated(blk, r, c, note, colour, _box_room(blk, room), len(heads))
                    lines.append(f"{sheet.name}, {label}, {heads[c]}: {note}")
    return lines


def carry_vacated(earlier: Layout, layout: Layout, skip: Iterable[str], colour: str) -> List[str]:
    """Earlier rounds' vacated cells put back on the chart in their own colour (5.0.32), after this round's own
    (highlight), and their Notes lines. One is no longer shown once its unit is back in the same berth and column,
    or another unit fills its place (the berth has more units there than on the earlier chart). `colour`: for a note
    that had no cell of its own (it was on a unit's cell, whose fill, unless in `skip`, may be the round's)."""
    held, before, after = vacated_cells(earlier), cells(earlier), cells(layout)
    marks = {s.upper() for s in skip}
    lines: List[str] = []
    for sheet in layout.sheets:
        heads = day_heads(sheet)
        room = sheet_room(sheet)
        for blk in sheet.blocks:
            label = blk.label if isinstance(blk, Block) else blk.title
            for c, head in enumerate(heads):
                key = (norm(sheet.name), norm(label), c)
                if key not in held:
                    continue
                more = Counter(canonical(x.text) for _r, x in after.get(key, []))
                more.subtract(canonical(x.text) for _r, x in before.get(key, []))
                extra = sum(more.values())
                kept = []
                for r, cell in held[key]:
                    fill = cell.fill if cell.fill.upper() not in marks else ""
                    for note in cell.vacated.split("\n"):
                        t = canonical(vacated_text(note))
                        if more[t] > 0:                         # the unit is back
                            more[t] -= 1
                            extra -= 1
                        else:
                            kept.append((r, note, fill or colour))
                for r, note, fill in kept[max(extra, 0):]:      # (another unit now fills the first ones' places)
                    put_vacated(blk, r, c, note, fill, _box_room(blk, room), len(heads))
                    lines.append(f"{sheet.name}, {label}, {head}: {note}")
    return lines


def put_vacated(blk, r: int, c: int, note: str, colour: str, room: Optional[int] = None, width: int = 16) -> None:
    """A vacated cell put in a berth's box (or depot block) without moving anything on the sheet (4.37.26): on row
    r if that cell is free, else the box's first free row in that column. Where every row is taken, the note joins
    a vacated cell in that column, else goes on the unit's cell on row r (or the column's last unit): a box never
    grows, as the boxes of a sheet share one height and one more row would move every row under it. `room`: the
    rows the box will have (sheet_room), else its own height; `width`: the sheet's day columns."""
    grid = isinstance(getattr(blk, "units", None), dict)
    height = (blk.height if room is None else room) if grid else len(blk.cells)
    if grid:                                    # (its long notes go under the units: leave them their rows)
        from .writer import _box_notes
        height = max(height - len(_box_notes(blk)), 1)

    def at(o: int) -> Optional[Cell]:
        if grid:
            row = blk.units.get(o)
            return row[c] if row is not None else None
        return blk.cells[o][c] if o < len(blk.cells) else None

    def empty(o: int) -> bool:
        cell = at(o)
        if cell is not None and (cell.text or cell.vacated):
            return False
        return not (grid and (o, c) in blk.data_notes)          # (a note stands there)
    spot = next((o for o in [r, *range(height)] if o < height and empty(o)), None)
    if spot is None and height:
        taken = [at(o) for o in range(height)]
        held = (next((x for x in taken if x is not None and x.vacated and not x.text), None)
                or (at(r) if r < height else None) or next((x for x in reversed(taken) if x is not None), None))
        if held is not None:
            held.vacated = f"{held.vacated}\n{note}" if held.vacated else note
            return
    spot = r if spot is None else spot
    cell = Cell("", fill=colour, vacated=note)
    if grid:
        blk.units.setdefault(spot, [None] * width)[c] = cell
        blk.height = max(blk.height, spot + 1)
        return
    while len(blk.cells) <= spot:
        blk.cells.append([None] * width)
    blk.cells[spot][c] = cell


def carry_colours(earlier: Layout, layout: Layout, skip: Iterable[str] = (), over: Iterable[str] = ()):
    """Earlier rounds' fills put back on the same unit and time in the same berth and column (a cell this
    round changes gets the new colour instead). Fills in `skip` (e.g. the STP fill) are not carried; an earlier
    fill goes over one in `over` (the mark of a next-day working that does not work: it is in the Notes too)."""
    skip = {s.upper() for s in skip}
    under = {s.upper() for s in over}
    old: Dict[Tuple[str, str, int, str], List[Tuple[int, str, Optional[Tuple[int, ...]]]]] = defaultdict(list)
    for key, items in cells(earlier).items():
        for r, c in items:
            if c.fill and c.fill.upper() not in skip:
                old[key + (canonical(c.text),)].append((r, c.fill, c.words))
    for key, items in cells(layout).items():
        # (of cells with the same text, '(4 377)' say, the one on the highlight's own row first: 5.0.33)
        for r, c in sorted(items, key=lambda x: all(o[0] != x[0] for o in old.get(key + (canonical(x[1].text),), ()))):
            fills = old.get(key + (canonical(c.text),))
            if fills and (not c.fill or c.fill.upper() in under):
                one = next((o for o in fills if o[0] == r), fills[0])
                fills.remove(one)
                _row, c.fill, c.words = one                     # (with the words it marked, 4.37.26)
                c.changed = True


def write_report(path: str, changes: List[Change], title: str, about: List[Tuple[str, str]]):
    """The change report: a summary, then every change by sheet, berth and column."""
    from rstools.timetable.xlstyle import add_sheet, new_workbook, save
    wb = new_workbook()
    counts = Counter(c.kind for c in changes)
    add_sheet(wb, "Summary", ["Item", "Detail"], about + [["Changed cells", counts.get("Changed", 0)],
                                                         ["Added", counts.get("Added", 0)],
                                                         ["Removed", counts.get("Removed", 0)]], [26, 90])
    fills = {i: ("review" if c.kind == "Changed" else "ok" if c.kind == "Added" else "bad")
             for i, c in enumerate(changes)}
    add_sheet(wb, "Changes", ["Sheet", "Berth", "Column", "Change", "Was", "Now"],
              [[c.sheet, c.berth, c.column, c.kind, c.old, c.new] for c in changes], [22, 22, 14, 11, 26, 26],
              fills=fills)
    save(wb, path, title)


def colour_name(hex_colour: str) -> Optional[str]:
    from cwn_compare.options import PRESET_COLOURS
    return next((n for n, v in PRESET_COLOURS.items() if v.upper() == hex_colour.upper()[-6:]), None)
