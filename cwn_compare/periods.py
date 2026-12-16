"""Combine CWNs by timetable period (stage 8b of the plan to 5.0): TRENT makes a CWN for one week of each period;
this lays them out together, the first (base) period against each later one.

Trains are matched within each location tab by headcode (a berth row by its inward), day by day: day versions
grouped differently in two periods are not a change, only what a train does on a day is. A change is anything
that shows on the sheet (the DAYS cell apart), with unit diagram numbers counted or not.

Layouts:
- merged: each base tab once, a train another period changes followed by that period's version (its days, in the
  period's colour), a train a period adds put in at its time, and a note on the right of what changed and for
  which period (detailed or short);
- separate: each base tab, then beside it a tab for each period that differs there, with the period's full working
  or only its changes.
In both, a base train another period changes is highlighted in that period's colour (cells changed, or the whole
row), with a note naming every period that changes it. Highlighting can be turned off. The day-order function
(cwn_compare.reorder) can be run on each CWN first."""
from __future__ import annotations

import os
import re
import shutil
import tempfile
from collections import defaultdict
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional, Sequence, Set, Tuple

from rstools.naming import plural

Log = Callable[[str], None]
LAYOUTS = ("merged", "separate")
SHORT = {"time": "retimed", "inwards": "inward retimed", "dep": "inward retimed", "plat": "platform",
         "dest": "destination", "unit": "units", "diag": "unit diagrams", "am": "berths", "pm": "berths",
         "from": "inward working", "in_id": "inward working", "fp": "inward working", "loc": "start, call or pass",
         "id": "headcode"}


class PeriodsError(Exception):
    """CWNs that cannot be combined (shown as it is)."""


@dataclass
class Period:
    path: str
    name: str
    dates: str
    model: Any
    wb: Any
    cover: Set[int]
    colour: str = ""


@dataclass
class Diff:
    period: int                         # index into the later periods (0: the first after the base)
    kind: str                           # 'changed', 'added' or 'gone'
    base: Any                           # the base period's block (None when added)
    other: Any                          # the period's block (None when gone)
    days: Set[int]
    cells: Set[Tuple[int, int]] = field(default_factory=set)   # (row offset, column) that differ, in the base
    words: str = ""                     # what changed, in full
    short: str = ""                     # what changed, in a few words
    their_cells: Set[Tuple[int, int]] = field(default_factory=set)   # the cells that differ the period's version


# --------------------------------------------------------------------------- #
# Reading
# --------------------------------------------------------------------------- #
def read_period(path: str, progress: Callable[[float], None] = lambda f: None) -> Period:
    """A TRENT CWN and its period: the name and dates on its cover (rows 3 and 4 of the first tab)."""
    from .days import coverage
    from .loader import LoadError, load_any
    from .model import parse_workbook
    try:
        wb = load_any(path, progress=progress)
    except LoadError as exc:
        raise PeriodsError(str(exc)) from exc
    model = parse_workbook(wb)
    if not model.sheets:
        raise PeriodsError(f"No CWN location tabs (with an ID / TIME heading row) were found in "
                           f"'{os.path.basename(path)}'.")
    name, dates = "", ""
    if model.other_sheets:
        ws = wb[model.other_sheets[0]]
        lines = [_clean(ws.cell(r, 1).value) for r in range(1, 8)]
        dated = re.compile(r"\d{2}/\d{2}/\d{2,4}\s+to\s+\d{2}/\d{2}/\d{2,4}$", re.I)
        found = [i for i, t in enumerate(lines) if dated.match(t)]
        if found and found[0] > 0:
            name, dates = lines[found[0] - 1], lines[found[0]]
    cover, guessed = coverage(model, path)
    if guessed and name:                          # the cover's name says which days ('SX May 27')
        cover, still = coverage(model, name + ".xlsx")
        if still:
            cover = coverage(model, path)[0]
    return Period(path, name or os.path.splitext(os.path.basename(path))[0], dates, model, wb, cover)


def _clean(v) -> str:
    return re.sub(r"\s+", " ", str(v if v is not None else "")).strip()


def ident(b) -> Tuple[str, str]:
    return ("B", _clean(b.raw.get("in_id")).upper()) if b.is_berth else ("T", (b.base_id or "").upper())


def days_of(b, cover: Set[int]) -> Set[int]:
    from .days import block_days
    return block_days(_clean(b.raw.get("days")) or b.variant or "", cover)


# --------------------------------------------------------------------------- #
# Comparing
# --------------------------------------------------------------------------- #
def _values(b) -> List[List[str]]:
    return [[_clean(v) for v in r["v"]] for r in b.rows]


def _row_pairs(va: List[List[str]], vb: List[List[str]], unit_cols: Set[int]
               ) -> List[Tuple[Optional[int], Optional[int]]]:
    """The rows of two versions of a train paired up: the main rows together, then rows the same in both (lines
    in another order are no change), then unit rows by diagram and note rows in order; a row left over has
    None for its partner."""
    def key(row):
        return tuple(x.casefold() for x in row)

    def is_unit(row):
        return any(c - 1 < len(row) and row[c - 1] for c in unit_cols)

    pairs: List[Tuple[Optional[int], Optional[int]]] = [(0, 0)] if va and vb else []
    left_a = list(range(1, len(va)))
    left_b = list(range(1, len(vb)))
    for i in list(left_a):
        for j in left_b:
            if key(va[i]) == key(vb[j]):
                pairs.append((i, j))
                left_a.remove(i)
                left_b.remove(j)
                break
    for unit in (True, False):
        ka = [i for i in left_a if is_unit(va[i]) == unit]
        kb = [j for j in left_b if is_unit(vb[j]) == unit]
        for n in range(max(len(ka), len(kb))):
            pairs.append((ka[n] if n < len(ka) else None, kb[n] if n < len(kb) else None))
    return pairs


def _differ(a, b, skip: Set[int], unit_cols: Set[int]
            ) -> Tuple[Set[Tuple[int, int]], Set[Tuple[int, int]], List[str]]:
    """The cells that differ between two versions of a train, as (row offset, column) in each, and what kind of
    change each pair of rows shows ('main:COLUMN', 'units', 'notes')."""
    va, vb = _values(a), _values(b)
    in_a: Set[Tuple[int, int]] = set()
    in_b: Set[Tuple[int, int]] = set()
    what: List[str] = []
    width = max([len(r) for r in va + vb] or [0])
    for i, j in _row_pairs(va, vb, unit_cols):
        ra = va[i] if i is not None else []
        rb = vb[j] if j is not None else []
        unit_row = any(c - 1 < len(r) and r[c - 1] for r in (ra, rb) for c in unit_cols)
        for c in range(1, width + 1):
            if c in skip:
                continue
            x = ra[c - 1] if c - 1 < len(ra) else ""
            y = rb[c - 1] if c - 1 < len(rb) else ""
            if x.casefold() == y.casefold():
                continue
            if i is not None and x:
                in_a.add((i, c))
            if j is not None and y:
                in_b.add((j, c))
            what.append(f"main:{c}" if i == 0 and j == 0 else "units" if unit_row else "notes")
    return in_a, in_b, what


def _describe(a, b, what: List[str], cols: Dict[str, int]) -> Tuple[str, str]:
    """What changed from block a to block b: in full ('Time 06.33 (was 06.35)') and in short ('retimed')."""
    from .model import FIELD_LABELS
    name_of = {c: f for f, c in cols.items()}
    va, vb = _values(a), _values(b)
    full: List[str] = []
    short: List[str] = []
    for item in dict.fromkeys(what):
        if item.startswith("main:"):
            c = int(item[5:])
            f = name_of.get(c, "")
            old = va[0][c - 1] if c - 1 < len(va[0]) else ""
            new = vb[0][c - 1] if c - 1 < len(vb[0]) else ""
            label = FIELD_LABELS.get(f, f or f"column {c}")
            full.append(f"{label} {new or 'blank'} (was {old or 'blank'})")
            short.append(SHORT.get(f, label.lower()))
        elif item == "units":
            full.append("Units")
            short.append("units")
        else:
            full.append("Route or note lines")
            short.append("notes")
    return "; ".join(dict.fromkeys(full)) or "Rows changed", ", ".join(dict.fromkeys(short)).capitalize() or "Changed"


def compare_tab(base_sm, other_sm, base_cover: Set[int], other_cover: Set[int], period: int,
                count_diagrams: bool = True) -> List[Diff]:
    """Every difference between a base tab and a period's, train by train and day by day."""
    skip = {base_sm.cols.get("days")}
    if not count_diagrams:
        skip.add(base_sm.cols.get("diag"))
    skip.discard(None)
    units = {base_sm.cols[k] for k in ("unit", "diag", "am", "pm") if base_sm.cols.get(k)}
    mine: Dict[tuple, list] = defaultdict(list)
    theirs: Dict[tuple, list] = defaultdict(list)
    for b in base_sm.blocks:
        mine[ident(b)].append((b, days_of(b, base_cover)))
    for b in (other_sm.blocks if other_sm is not None else ()):
        theirs[ident(b)].append((b, days_of(b, other_cover)))
    out: List[Diff] = []
    on_both = base_cover & other_cover
    for key in list(mine) + [k for k in theirs if k not in mine]:
        ours, others = mine.get(key, []), theirs.get(key, [])
        # a headcode can be on a tab more than once on a day (a train passing twice): each version is paired with
        # the other period's closest one, fewest differences first, and each day is used once on each side
        tried = []
        for x, (b, bd) in enumerate(ours):
            for y, (o, od) in enumerate(others):
                if bd & od:
                    cells, theirs_cells, what = _differ(b, o, skip, units)
                    tried.append((len(what), x, y, cells, theirs_cells, what))
        tried.sort(key=lambda t: (t[0], t[1], t[2]))
        used_b: Dict[int, Set[int]] = defaultdict(set)
        used_o: Dict[int, Set[int]] = defaultdict(set)
        for _count, x, y, cells, theirs_cells, what in tried:
            (b, bd), (o, od) = ours[x], others[y]
            both = (bd & od) - used_b[x] - used_o[y]
            if not both:
                continue
            used_b[x] |= both
            used_o[y] |= both
            if what:
                words, short = _describe(b, o, what, base_sm.cols)
                out.append(Diff(period, "changed", b, o, both, cells, words, short, theirs_cells))
        for x, (b, bd) in enumerate(ours):
            gone = (bd & on_both) - used_b[x]
            if gone:
                out.append(Diff(period, "gone", b, None, gone, set(), "Does not run", "Does not run"))
        for y, (o, od) in enumerate(others):
            added = (od & on_both) - used_o[y]
            if added:
                out.append(Diff(period, "added", None, o, added, set(), "Added", "Added"))
    return out


# --------------------------------------------------------------------------- #
# Writing
# --------------------------------------------------------------------------- #
class _Writer:
    """A fresh workbook in the CWNs' own look: the base's cover, then the tabs as asked."""

    def __init__(self, base: Period):
        from openpyxl import Workbook
        self.wb = Workbook(write_only=True)
        self.base = base
        self.taken: List[str] = []
        self.fonts: Dict[tuple, object] = {}
        self.fills: Dict[str, object] = {}

    def font(self, name: str, size: float, bold: bool, italic: bool):
        from openpyxl.styles import Font
        key = (name, size, bold, italic)
        if key not in self.fonts:
            self.fonts[key] = Font(name=name, size=size, bold=bold, italic=italic)
        return self.fonts[key]

    def fill(self, colour: str):
        from openpyxl.styles import PatternFill
        if colour not in self.fills:
            self.fills[colour] = PatternFill("solid", fgColor="FF" + colour[-6:])
        return self.fills[colour]

    def sheet(self, name: str):
        from rstools.fsutil import sheet_title
        title = sheet_title(name, self.taken)
        self.taken.append(title)
        return self.wb.create_sheet(title)

    def copy_cover(self):
        from openpyxl.cell import WriteOnlyCell
        from rstools.fsutil import clean_cell
        for title in self.base.model.other_sheets[:1]:
            src = self.base.wb[title]
            ws = self.sheet(title.strip() or "Cover")
            for col, dim in src.column_dimensions.items():
                if dim.width:
                    ws.column_dimensions[col].width = dim.width
            for row in src.iter_rows(min_row=1, max_row=min(src.max_row, 200)):
                cells = []
                for c in row:
                    cell = WriteOnlyCell(ws, clean_cell(c.value) if c.value is not None else None)
                    if c.value is not None:
                        cell.font = self.font(c.font.name or "Calibri", float(c.font.sz or 11), bool(c.font.b),
                                              bool(c.font.i))
                    cells.append(cell)
                ws.append(cells)

    def tab(self, name: str, src_title: str, sm, rows: List[Tuple[list, dict, Dict[int, str], str]],
            title_suffix: str = "") -> None:
        """rows: (values, the row's spec, {column: fill colour}, note)."""
        from openpyxl.cell import WriteOnlyCell
        from openpyxl.styles import Alignment, Border, Side
        from rstools.fsutil import clean_cell
        src = self.base.wb[src_title] if src_title in self.base.wb.sheetnames else None
        ws = self.sheet(name)
        width = sm.max_col
        note_col = width + 1
        if src is not None:
            for col, dim in src.column_dimensions.items():
                if dim.width:
                    ws.column_dimensions[col].width = dim.width
        from openpyxl.utils import get_column_letter
        ws.column_dimensions[get_column_letter(note_col)].width = 60
        ws.freeze_panes = f"A{sm.header_row + 1}"
        sample = src.cell(sm.header_row + 1, 1) if src is not None else None
        fname = (sample.font.name if sample is not None else None) or "Courier New"
        fsize = float((sample.font.sz if sample is not None else None) or 12)
        aligns = {}
        if src is not None:
            for c in range(1, width + 1):
                h = src.cell(sm.header_row + 1, c).alignment.horizontal
                aligns[c] = Alignment(horizontal=h) if h else None
        hair = Border(bottom=Side(style="hair"))
        for r in range(1, sm.header_row + 1):          # the title and heading rows as they are
            cells = []
            for c in range(1, width + 2):
                v = src.cell(r, c).value if src is not None and c <= width else None
                if r == 1 and c == 1 and title_suffix:
                    v = f"{_clean(v)} – {title_suffix}"
                if r == sm.header_row and c == note_col:
                    v = "NOTES"
                cell = WriteOnlyCell(ws, clean_cell(v) if v is not None else None)
                if v is not None:
                    cell.font = self.font(fname, fsize, True, False)
                cells.append(cell)
            ws.append(cells)
        for values, spec, fills, note in rows:
            font = self.font(fname, fsize, bool(spec.get("b")), bool(spec.get("i")))
            base_fill = spec.get("fill")
            cells = []
            for c in range(1, note_col + 1):
                v = values[c - 1] if c <= len(values) else None
                if c == note_col:
                    if not note:                    # no format on an empty cell (Excel counts each one)
                        cells.append(None)
                        continue
                    v = note
                cell = WriteOnlyCell(ws, clean_cell(v) if v not in (None, "") else None)
                cell.font = font
                if c < note_col:
                    cell.border = hair
                    if aligns.get(c) is not None:
                        cell.alignment = aligns[c]
                colour = fills.get(c) or (str(base_fill)[-6:] if base_fill and c < note_col else "")
                if colour:
                    cell.fill = self.fill(colour)
                cells.append(cell)
            ws.append(cells)

    def save(self, path: str):
        self.wb.save(path)


def _code(days: Set[int], cover: Set[int]) -> str:
    """A DAYS code within the CWN's days; blank for every day of it, as TRENT writes it."""
    from rstools.days import code_within
    if set(days) >= set(cover):
        return ""
    return code_within(set(days), set(cover), sx_style=5 not in cover and 6 not in cover)


def _block_rows(b, fills: Dict[Tuple[int, int], str], note: str, whole: Optional[str] = None,
                days: Optional[str] = None, days_col: Optional[int] = None) -> list:
    out = []
    for n, r in enumerate(b.rows):
        values = list(r["v"])
        if days is not None and n == 0 and days_col:
            while len(values) < days_col:
                values.append("")
            values[days_col - 1] = days
        row_fills = {c: colour for (o, c), colour in fills.items() if o == n}
        if whole:
            row_fills = {c: whole for c in range(1, len(values) + 1)}
        out.append((values, r, row_fills, note if n == 0 else ""))
    return out


def _note(diffs: List[Diff], periods: Sequence[Period], cover: Set[int], detailed: bool) -> str:
    parts = []
    for d in diffs:
        what = d.words if detailed else d.short
        parts.append(f"{periods[d.period].name} ({_code(d.days, cover) or 'every day'}): {what}")
    return " | ".join(parts)


def _base_marks(diffs: List[Diff], periods: Sequence[Period], whole: bool, highlight: bool
                ) -> Tuple[Dict[Tuple[int, int], str], Optional[str]]:
    """How a base block is highlighted: the cells each period changes, in its colour (the first period's where
    two change the same cell), or the whole block in the first changing period's colour."""
    if not highlight or not diffs:
        return {}, None
    first = periods[min(d.period for d in diffs)].colour
    if whole:
        return {}, first
    marks: Dict[Tuple[int, int], str] = {}
    for d in sorted(diffs, key=lambda d: -d.period):
        for cell in d.cells:
            marks[cell] = periods[d.period].colour
    return marks, None


def _sort_minutes(b) -> int:
    t = _clean(b.raw.get("time")) or _clean(b.raw.get("inwards"))
    m = re.match(r"(\d{1,2})\D(\d{2})", t)
    return int(m.group(1)) * 60 + int(m.group(2)) if m else 99999


def combine(base_path: str, other_paths: Sequence[str], names: Optional[Sequence[str]] = None,
            layout: str = "merged", only_changes: bool = False, highlight: bool = True, whole_row: bool = False,
            count_diagrams: bool = True, detailed: bool = True, reorder: bool = False,
            colours: Optional[Sequence[str]] = None, out_dir: str = "", name: str = "",
            log: Log = lambda m: None, progress: Callable[[float, str], None] = lambda f, m: None) -> dict:
    """One workbook of the base period's CWN (`base_path`) laid out with each later period's (`other_paths`).
    names: the periods' names, base first ('' keeps the cover's). Returns {'path', 'summary', 'warnings',
    'counts'}."""
    from rstools import datesplit as DS
    from rstools.fsutil import output_folder, save_output, unique_stem
    from rstools.naming import output_stem
    if layout not in LAYOUTS:
        raise PeriodsError("Choose how to lay the periods out: merged or separate.")
    if not other_paths:
        raise PeriodsError("Choose the CWN of at least one other timetable period.")
    for given_path in [base_path, *other_paths]:
        if not os.path.isfile(given_path):
            raise PeriodsError(f"This file could not be found:\n{given_path}")
    temp = tempfile.mkdtemp(prefix="tpt-periods-") if reorder else ""
    try:
        periods: List[Period] = []
        paths = [base_path, *other_paths]
        for n, path in enumerate(paths):
            progress(0.05 + 0.5 * n / len(paths), f"Reading {os.path.basename(path)}...")
            log(f"Reading {os.path.basename(path)}")
            use = path
            if reorder:
                from .reorder import ReorderError, reorder_cwn
                try:
                    use = reorder_cwn(path, temp, f"period {n}", merge=True)["path"] or path   # '': in order
                except ReorderError as exc:
                    raise PeriodsError(str(exc)) from exc
            periods.append(read_period(use))
            periods[-1].path = path
    finally:
        if temp:
            shutil.rmtree(temp, ignore_errors=True)
    for n, given in enumerate(names or ()):
        if n < len(periods) and given.strip():
            periods[n].name = given.strip()
    base, others = periods[0], periods[1:]
    palette = list(colours or ()) + [c for c in DS.COLOURS if c not in (colours or ())]
    for n, p in enumerate(others):
        p.colour = palette[n % len(palette)][-6:]
    warnings: List[str] = []
    for p in others:
        extra = sorted(set(p.model.sheets) - set(base.model.sheets))
        if extra:
            warnings.append(f"{p.name} has {plural(len(extra), 'tab')} the base period does not have, so "
                            f"{'it is' if len(extra) == 1 else 'they are'} left out: {', '.join(extra)}.")
    progress(0.6, "Comparing the periods...")
    by_tab: Dict[str, List[Diff]] = {}
    for key, sm in base.model.sheets.items():
        found: List[Diff] = []
        for n, p in enumerate(others):
            found += compare_tab(sm, p.model.sheets.get(key), base.cover, p.cover, n, count_diagrams)
        by_tab[key] = found
    w = _Writer(base)
    w.copy_cover()
    counts = {p.name: {"changed": 0, "added": 0, "gone": 0} for p in others}
    progress(0.75, "Writing...")
    for key, sm in base.model.sheets.items():
        diffs = by_tab[key]
        for d in diffs:
            counts[others[d.period].name][d.kind] += 1
        on_base: Dict[str, List[Diff]] = defaultdict(list)
        for d in diffs:
            if d.base is not None:
                on_base[d.base.key].append(d)
        added = [d for d in diffs if d.kind == "added"]
        rows: list = []
        days_col = sm.cols.get("days")
        inserts = sorted(added, key=lambda d: (_sort_minutes(d.other), d.period))
        k = 0
        for b in sm.blocks:
            if layout == "merged":
                while k < len(inserts) and _sort_minutes(inserts[k].other) < _sort_minutes(b):
                    rows += _added_rows(inserts[k], others, base.cover, highlight, detailed, days_col)
                    k += 1
            mine = on_base.get(b.key, [])
            marks, whole = _base_marks([d for d in mine if d.kind == "changed"], others, whole_row, highlight)
            if highlight and not whole and any(d.kind == "gone" for d in mine) and not marks:
                whole = others[min(d.period for d in mine)].colour
            rows += _block_rows(b, marks, _note(mine, others, base.cover, detailed), whole)
            if layout == "merged":
                for d in sorted((d for d in mine if d.kind == "changed"), key=lambda d: d.period):
                    colour = others[d.period].colour
                    fills = {cell: colour for cell in d.their_cells} if highlight and not whole_row else {}
                    rows += _block_rows(d.other, fills, _note([d], others, base.cover, detailed),
                                        colour if highlight and whole_row else None,
                                        _code(d.days, base.cover), days_col)
        if layout == "merged":
            while k < len(inserts):
                rows += _added_rows(inserts[k], others, base.cover, highlight, detailed, days_col)
                k += 1
        w.tab(sm.title, sm.title, sm, rows)
        if layout == "separate":
            for n, p in enumerate(others):
                mine_p = [d for d in diffs if d.period == n]
                if not mine_p:
                    continue
                psm = p.model.sheets.get(key)
                if psm is None:
                    continue
                by_other: Dict[str, List[Diff]] = defaultdict(list)
                for d in mine_p:
                    if d.other is not None:
                        by_other[d.other.key].append(d)
                prow: list = []
                for b in psm.blocks:
                    ds = by_other.get(b.key, [])
                    if only_changes and not ds:
                        continue
                    whole = p.colour if highlight and (whole_row or any(d.kind == "added" for d in ds)) and ds \
                        else None
                    fills = {cell: p.colour for d in ds for cell in d.their_cells} if highlight and not whole \
                        else {}
                    note = " | ".join(f"{_code(d.days, base.cover) or 'Every day'}: "
                                      f"{d.words if detailed else d.short}" for d in ds)
                    prow += _block_rows(b, fills, note, whole)
                w.tab(f"{sm.title} {p.name}", psm.title if psm.title in p.wb.sheetnames else sm.title, psm, prow,
                      p.name + (" (changes only)" if only_changes else ""))
    folder = output_folder(out_dir)
    stem = output_stem(name) or default_stem(base, others)
    out = os.path.join(folder, unique_stem(folder, stem, (".xlsx",)) + ".xlsx")
    progress(0.9, "Saving...")
    save_output(lambda: w.save(out), out, PeriodsError)
    log(f"Saved: {out}")
    progress(1.0, "Done")
    parts = [f"{p.name}: {plural(c['changed'], 'train change')}, {plural(c['added'], 'added train')}, "
             f"{plural(c['gone'], 'train')} not running" for p, c in zip(others, counts.values())]
    return {"path": out, "warnings": warnings, "counts": counts,
            "summary": f"{base.name} combined with {', '.join(p.name for p in others)} ({layout}). " +
                       "; ".join(parts) + "."}


def _added_rows(d: Diff, others: Sequence[Period], cover: Set[int], highlight: bool, detailed: bool,
                days_col: Optional[int]) -> list:
    colour = others[d.period].colour if highlight else None
    return _block_rows(d.other, {}, _note([d], others, cover, detailed), colour, _code(d.days, cover), days_col)


def default_stem(base: Period, others: Sequence[Period]) -> str:
    return f"{base.name} – with {', '.join(p.name for p in others)}"[:120]
