"""Post-save clean-up so output files open quickly and are strictly schema-valid.

* openpyxl writes every text cell as an *inline* string.  Excel's own files keep
  each distinct text once in a shared-string table; a CWN has ~300,000 text
  cells but only a few thousand distinct values, so inline strings make Excel
  much slower to open the file.  They are converted to a shared-string table.
* openpyxl asks Excel to recalculate the whole workbook on open
  (fullCalcOnLoad); CWNs hold no formulas, so that flag is removed.
* openpyxl writes the child elements of <font> in a non-standard order; they
  are re-ordered to the schema sequence (Excel's own order).
* row "spans" (a loading hint Excel itself always writes) are added.
* formatting outside the data (styled empty cells, whole-row and whole-column styles running far past the
  last train - common in CWNs) is trimmed, so Excel's Check Performance finds no unused formatting.
"""
from __future__ import annotations

import io
import re
import zipfile
from copy import copy
from functools import lru_cache
from typing import TYPE_CHECKING, Any, Dict, Optional

from rstools.zipw import write_zip

if TYPE_CHECKING:                      # (loads openpyxl)
    from rstools.xlrows import Book

_FONT_ORDER = ["b", "i", "strike", "condense", "extend", "outline", "shadow", "u", "vertAlign",
               "sz", "color", "name", "family", "charset", "scheme"]
_FONT_RANK = {n: i for i, n in enumerate(_FONT_ORDER)}
_FONT_RE = re.compile(r"<font>(.*?)</font>", re.S)
_CHILD_RE = re.compile(r"<(\w+)\b[^>]*?(?:/>|>.*?</\1>)", re.S)
_ROW_RE = re.compile(r"<row ([^>]*?)>(.*?)</row>", re.S)
_CELL_COL_RE = re.compile(r'<c r="([A-Z]{1,3})\d+"')
_INLINE_RE = re.compile(r'<c ([^>]*?)t="inlineStr"([^>]*)><is>(.*?)</is></c>', re.S)

@lru_cache(maxsize=256)
def fill(colour: str):
    """A solid fill of colour 'RRGGBB' (or 'AARRGGBB'), made once per colour; '' is no fill."""
    from openpyxl.styles import PatternFill
    if not colour:
        return PatternFill(fill_type=None)
    return PatternFill("solid", fgColor="FF" + colour[-6:].upper())


def text_cell(ws, value):
    """A write-only cell holding `value` (through fsutil.clean_cell), text starting with '=' kept as text, not
    made a formula (fsutil.plain_text's rule: plain_text cannot visit a write-only sheet's cells)."""
    from openpyxl.cell import WriteOnlyCell

    from rstools.fsutil import clean_cell
    cell = WriteOnlyCell(ws, clean_cell(value))
    if cell.data_type == "f":
        cell.data_type = "s"
    return cell


class Looks:
    """A workbook's cell formats, each worked out once: openpyxl looks a font, border, alignment and fill up in its
    lists for every cell given them, most of the time a CWN took to write (5.0.41). `put` gives a cell a look set
    before by its number; the look's objects are kept, so an id is never another object's."""

    def __init__(self) -> None:
        self.known: Dict[tuple, tuple] = {}
        self.book: Optional["Book"] = None         # (what xlrows keeps for the workbook: its texts and tabs,
        self.attrs: Dict[tuple, str] = {}          #  how a cell of each look says so,
        self.plain: Dict[str, Optional[int]] = {}  #  and each text's number)

    @staticmethod
    def key(font=None, border=None, alignment=None, fill=None, number_format: str = "") -> tuple:
        return id(font), id(border), id(alignment), id(fill), number_format

    def put(self, cell, font=None, border=None, alignment=None, fill=None, number_format: str = "") -> None:
        key = self.key(font, border, alignment, fill, number_format)
        got = self.known.get(key)
        if got is not None:
            cell._style = got[0]                  # (a write-only cell: nothing changes its look after this)
            return
        if number_format:
            cell.number_format = number_format
        for name, value in (("font", font), ("border", border), ("alignment", alignment), ("fill", fill)):
            if value is not None:
                setattr(cell, name, value)
        self.known[key] = (cell._style, font, border, alignment, fill)


SST_TYPE = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/sharedStrings"
# Excel's green "number stored as text" triangle is turned off on every tab: headcodes, platforms, car counts and
# diagram numbers are text on purpose (as in the CWNs), and openpyxl drops a workbook's own setting when it reads it.
# ignoredErrors goes after the page set-up and breaks, before any drawing, table or extension list (schema order).
_AFTER_IGNORED = re.compile(r"<(?:smartTags|drawing|legacyDrawing|legacyDrawingHF|drawingHF|picture|oleObjects|"
                            r"controls|webPublishItems|tableParts|extLst)[\s>/]|</worksheet>")
_DIM_RE = re.compile(r'<dimension ref="([A-Z]+\d+(?::[A-Z]+\d+)?)"')
_CELL_REF_RE = re.compile(r'<c r="([A-Z]+)(\d+)"')


def _used_range(xml: str) -> str:
    m = _DIM_RE.search(xml)
    if m:
        return m.group(1)
    cols = rows = 0
    for col, row in _CELL_REF_RE.findall(xml):
        n = 0
        for ch in col:
            n = n * 26 + ord(ch) - 64
        cols, rows = max(cols, n), max(rows, int(row))
    if not cols:
        return "A1"
    letters = ""
    while cols:
        cols, r = divmod(cols - 1, 26)
        letters = chr(65 + r) + letters
    return f"A1:{letters}{rows}"


def ignore_text_numbers(xml: str, used: str = "") -> str:
    """The sheet XML with numbers stored as text not flagged over the used range (`used` when the writer knows it:
    else every cell is looked at to find it; left as it is if it already says)."""
    if "<ignoredErrors" in xml:
        return xml
    m = _AFTER_IGNORED.search(xml, xml.rfind("</sheetData>") + 1)
    if m is None:
        return xml
    tag = f'<ignoredErrors><ignoredError sqref="{used or _used_range(xml)}" numberStoredAsText="1"/></ignoredErrors>'
    return xml[:m.start()] + tag + xml[m.start():]


SST_CT = "application/vnd.openxmlformats-officedocument.spreadsheetml.sharedStrings+xml"
MAIN_NS = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"


def _col_index(letters: str) -> int:
    n = 0
    for ch in letters:
        n = n * 26 + ord(ch) - 64
    return n


def _add_spans(m: re.Match) -> str:
    """Excel writes spans="first:last" on every row as a loading hint; openpyxl does not."""
    attrs, body = m.group(1), m.group(2)
    cols = _CELL_COL_RE.findall(body)
    if not cols or "spans=" in attrs:
        return m.group(0)
    return f'<row {attrs} spans="{_col_index(cols[0])}:{_col_index(cols[-1])}">{body}</row>'


def _sort_font(m: re.Match) -> str:
    children = [(c.group(1), c.group(0)) for c in _CHILD_RE.finditer(m.group(1))]
    children.sort(key=lambda nc: _FONT_RANK.get(nc[0], len(_FONT_RANK)))
    return "<font>" + "".join(x for _n, x in children) + "</font>"


class SharedStrings:
    def __init__(self):
        self.index = {}
        self.items = []
        self.count = 0

    def ref(self, inner: str) -> int:
        self.count += 1
        i = self.index.get(inner)
        if i is None:
            i = self.index[inner] = len(self.items)
            self.items.append(inner)
        return i

    def convert(self, sheet_xml: str) -> str:
        def sub(m):
            return f'<c {m.group(1)}t="s"{m.group(2)}><v>{self.ref(m.group(3))}</v></c>'
        xml = _INLINE_RE.sub(sub, sheet_xml)
        return xml.replace(' t="n"></c>', "/>")   # empty styled cells, written the way Excel does

    def xml(self) -> bytes:
        body = "".join(f"<si>{s}</si>" for s in self.items)
        return (f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
                f'<sst xmlns="{MAIN_NS}" count="{self.count}" uniqueCount="{len(self.items)}">'
                f"{body}</sst>").encode()


MAX_AUTO_WIDTH = 60


def text_width(text: str, font) -> float:
    """Approximate Excel column width needed to show text on one line."""
    sz = float(font.sz or 11)
    mono = (font.name or "").lower() in ("courier new", "courier", "consolas", "lucida console")
    em = 0.60 if mono else 0.55
    if font.b and not mono:
        em += 0.04
    px = len(text) * em * sz * 96 / 72
    return px / 7.0 + 1.5


def col_dim(ws, c: int):
    """Column dimension for column c, splitting a grouped <col min..max> range if needed
    (two overlapping column definitions make Excel repair the file)."""
    from copy import copy
    from openpyxl.utils import get_column_letter
    for dim in list(ws.column_dimensions.values()):
        if dim.min and dim.max and dim.min <= c <= dim.max:
            if dim.min == dim.max:
                return dim
            for i in range(dim.min, dim.max + 1):
                nd = copy(dim)
                nd.index = get_column_letter(i)
                nd.min = nd.max = i
                ws.column_dimensions[nd.index] = nd
            return ws.column_dimensions[get_column_letter(c)]
    return ws.column_dimensions[get_column_letter(c)]


def fit_column(ws, c: int, cells):
    """Widen column c (never narrow it, and not past MAX_AUTO_WIDTH unless it already is) so the text of
    `cells` shows in full on one line - e.g. a longer DAYS code after variants were merged."""
    from rstools.cells import cell_text
    need = max((text_width(cell_text(cell.value), cell.font) for cell in cells if cell.value not in (None, "")),
               default=0)
    if not need:
        return
    dim = col_dim(ws, c)
    cur = dim.width if dim.width else 8.43
    if need > cur:
        dim.width = min(round(need, 1), max(cur, MAX_AUTO_WIDTH))


def data_extent(ws):
    """(last row, last column) holding anything: a value, merged cells, a link, a comment or a drop-down."""
    rows = cols = 0
    for (r, c), cell in ws._cells.items():
        v = cell._value
        if (v is not None and v != "") or getattr(cell, "_hyperlink", None) is not None \
                or getattr(cell, "_comment", None) is not None:
            if r > rows:
                rows = r
            if c > cols:
                cols = c
    ranges = list(ws.merged_cells.ranges)
    for dv in ws.data_validations.dataValidation:
        ranges += list(dv.sqref.ranges)
    for rng in ranges:
        rows, cols = max(rows, rng.max_row), max(cols, rng.max_col)
    return rows, cols


def _visible(cell_or_dim) -> bool:
    """Formatting that shows on an empty cell: a fill or a border."""
    try:
        fill, border = cell_or_dim.fill, cell_or_dim.border
    except AttributeError:
        return False
    if fill is not None and fill.fill_type not in (None, "none"):
        return True
    return border is not None and any(getattr(border, side) is not None and getattr(border, side).style
                                      for side in ("left", "right", "top", "bottom"))


def trim_unused_formatting(ws, keep_visible: bool = True):
    """Remove formatting outside the data: styled empty cells beyond the last row and column with data, and
    row and column styles (which Excel applies to every one of the row's 16,384 cells / the column's million
    rows). Fills and borders a row or column style showed inside the data are kept on those cells.
    keep_visible: empty cells with a fill or border just past the data (an output's own frame) count as data."""
    from openpyxl.styles.cell_style import StyleArray
    rows, cols = data_extent(ws)
    cells_of = ws._cells
    if keep_visible:
        for (r, c), cell in cells_of.items():
            if (r > rows or c > cols) and cell.has_style and _visible(cell):
                rows, cols = max(rows, r), max(cols, c)
    if not rows or not cols:
        rows = cols = 0
    for key in [k for k in cells_of if k[0] > rows or k[1] > cols]:
        del cells_of[key]
    # row styles: carried onto the row's empty cells inside the data if they show, then removed
    for r in list(ws.row_dimensions):
        dim = ws.row_dimensions[r]
        if r > rows:
            del ws.row_dimensions[r]
            continue
        if dim.has_style:
            if _visible(dim):
                for c in range(1, cols + 1):
                    if (r, c) not in cells_of:
                        ws.cell(row=r, column=c)._style = copy(dim._style)
            dim._style = StyleArray()
    from openpyxl.utils import column_index_from_string
    for key in list(ws.column_dimensions):
        dim = ws.column_dimensions[key]
        lo = dim.min or column_index_from_string(dim.index)
        hi = dim.max or lo
        if lo > cols:
            del ws.column_dimensions[key]
            continue
        if hi > cols:
            dim.max = cols
        if dim.has_style:
            if _visible(dim):
                for c in range(lo, min(hi, cols) + 1):
                    for r in range(1, rows + 1):
                        if (r, c) not in cells_of:
                            ws.cell(row=r, column=c)._style = copy(dim._style)
            dim._style = StyleArray()


def save_workbook(wb, path: str, progress=None, trim: str = "visible", fit: bool = True, quick: bool = False):
    """_save_workbook, with the garbage collector held off (it was a sixth of a big CWN's saving)."""
    from rstools import quietgc
    with quietgc.held(keep=False):
        _save_workbook(wb, path, progress, trim, fit, quick)


def _save_workbook(wb, path: str, progress, trim: str, fit: bool, quick: bool):
    """Save an openpyxl workbook straight into the tidy form Excel opens without complaint.
    openpyxl writes it uncompressed in memory; it is then fixed up and compressed once, on all
    cores (instead of compressing, re-reading and compressing again).
    trim: 'visible' trims formatting outside the data but keeps fills and borders just past it (an output's
    own frame); 'data' trims everything outside the data (a CWN read in, whose formatting can run to the
    end of the sheet); '' trims nothing. progress(fraction) is called as each tab is written.
    Every formula-looking string is saved as text (fsutil.plain_text), apart from the app's own formulas
    marked in wb.tpt_formulas ({sheet title: cell coordinates}; berthing.summary): a workbook with those is
    also left to recalculate as Excel opens it.
    fit: a sheet with no page set-up of its own prints readably (rstools.printfit); False keeps the input's
    printing as it was (the platform workings, the owner's choice of 16 Dec 2026).
    quick: the app writes the tabs' rows itself (rstools.xlrows), the same file sooner; a workbook holding anything it
    does not know is written the usual way."""
    import datetime
    from rstools.fsutil import plain_text
    _by_the_app(wb)
    wb.template = False                  # a template read in (.xltx/.xltm) is saved as an ordinary .xlsx workbook
    own = wb.__dict__.get("tpt_formulas") or {}
    for ws in wb.worksheets:
        plain_text(ws, own.get(ws.title))   # text copied from an input is never stored as a live formula
    if trim:
        for ws in wb.worksheets:
            trim_unused_formatting(ws, keep_visible=trim == "visible")
    if fit:
        from rstools.printfit import fit_all
        fit_all(wb)                      # a sheet its writer set no page set-up for still prints readably
    wb.properties.modified = datetime.datetime.now(tz=datetime.UTC).replace(tzinfo=None)
    if quick and _save_quick(wb, path, progress, bool(own)):
        return
    buf = _written(wb, progress)
    with zipfile.ZipFile(buf) as zin:
        write_zip(path, _fixed_parts(zin, keep_calc=bool(own)))


def _written(wb, progress, book: "Optional[Book]" = None) -> io.BytesIO:
    """The workbook as openpyxl writes it, uncompressed. `book` (an ordinary workbook's or a write-only one's): the
    tabs finished there have only an empty part here, for _fixed_parts to fill."""
    from openpyxl.writer.excel import ExcelWriter
    total = max(len(wb.worksheets), 1)
    done = [0]

    class Writer(ExcelWriter):
        def write_worksheet(self, ws):
            from rstools import cancel
            cancel.check()                        # (Stop ends a long write, a sheet at a time)
            if book is None:
                super().write_worksheet(ws)
            else:
                from openpyxl.drawing.spreadsheet_drawing import SpreadsheetDrawing
                ws._drawing = SpreadsheetDrawing()
                ws._drawing.charts, ws._drawing.images = ws._charts, ws._images
                if not wb.write_only:
                    from rstools.xlrows import write_sheet
                    write_sheet(ws, book)
                self._archive.writestr(ws.path[1:], b"")
                self.manifest.append(ws)
            done[0] += 1
            if progress:
                progress(0.8 * done[0] / total)
    buf = io.BytesIO()
    archive = zipfile.ZipFile(buf, "w", zipfile.ZIP_STORED, allowZip64=True)
    Writer(wb, archive).save()
    if progress:
        progress(1.0)                    # before the file is written: a stop raised here leaves no file behind
    return buf


def _save_quick(wb, path: str, progress, keep_calc: bool) -> bool:
    """Save an ordinary workbook with its rows written by the app. False, with nothing saved, when it holds something
    the app's writer does not know: openpyxl then writes it all (it reads the workbook again from its cells)."""
    from rstools import xlrows
    if xlrows.why_not(wb):
        return False
    book = xlrows.Book(wb)
    outlines = [(ws.column_dimensions, ws.column_dimensions.max_outline) for ws in wb.worksheets]
    try:
        try:
            buf = _written(wb, progress, book)
        except xlrows.NotWritten:
            for dims, was in outlines:             # (all that openpyxl's writing of a tab leaves changed in it)
                dims.max_outline = was
            return False
        with zipfile.ZipFile(buf) as zin:
            parts = _fixed_parts(zin, keep_calc, book)
    finally:
        book.close()
    write_zip(path, parts)
    return True


def _by_the_app(wb) -> None:
    """The workbook's author: the app's name in place of openpyxl's own, which a new workbook starts with. A copy of a
    planner's own file keeps its author (UXR-16)."""
    if wb.properties.creator == "openpyxl":
        from rstools.branding import APP_NAME
        wb.properties.creator = APP_NAME


def save_written(wb, path: str) -> None:
    """Save a workbook made a row at a time (openpyxl's write_only) in the same tidy form (audit 5: its texts were
    each written in full, not once in a shared table). `path` is a temporary file of the caller's."""
    from rstools import quietgc
    import datetime
    _by_the_app(wb)
    book = wb.__dict__.get("tpt_rows")             # (its rows written by the app: xlrows.rows_for)
    with quietgc.held(keep=False):
        try:
            if book is None:
                buf = io.BytesIO()
                wb.save(buf)
            else:
                wb.properties.modified = datetime.datetime.now(tz=datetime.UTC).replace(tzinfo=None)
                buf = _written(wb, None, book)
            with zipfile.ZipFile(buf) as zin:
                parts = _fixed_parts(zin, book=book)
        finally:
            if book is not None:
                book.close()
        write_zip(path, parts)


def _fixed_parts(zin: zipfile.ZipFile, keep_calc: bool = False, book: "Optional[Book]" = None):
    sst = SharedStrings() if book is None else book.texts
    names = zin.namelist()
    has_sst = "xl/sharedStrings.xml" in names
    parts = []
    for name in names:
        data: Any = zin.read(name)
        if book is not None and name in book.parts:
            data = book.parts[name].result()           # (its rows, texts and spans are as they should be)
        elif name.startswith("xl/worksheets/sheet") and name.endswith(".xml"):
            xml = data.decode("utf-8")
            if not has_sst:
                xml = sst.convert(xml)
            data = ignore_text_numbers(_ROW_RE.sub(_add_spans, xml)).encode("utf-8")
        elif name == "xl/styles.xml":
            data = _FONT_RE.sub(_sort_font, data.decode("utf-8")).encode("utf-8")
        elif name == "xl/workbook.xml" and not keep_calc:
            data = data.replace(b' fullCalcOnLoad="1"', b"")
        elif name == "[Content_Types].xml" and not has_sst:
            data = data.replace(
                b"</Types>",
                f'<Override PartName="/xl/sharedStrings.xml" ContentType="{SST_CT}"/></Types>'.encode())
        elif name == "xl/_rels/workbook.xml.rels" and not has_sst:
            data = data.replace(
                b"</Relationships>",
                f'<Relationship Id="rIdSharedStrings" Type="{SST_TYPE}" '
                f'Target="sharedStrings.xml"/></Relationships>'.encode())
        parts.append((name, data))
    if not has_sst:
        parts.append(("xl/sharedStrings.xml", sst.xml()))
    return parts
