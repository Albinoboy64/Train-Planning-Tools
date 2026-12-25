"""Rows of a workbook written by the app itself (5.0.45), for the CWN tasks that write the most cells: a CWN made from
the XML, CWNs by period and the CWN comparison.

openpyxl writes a tab's rows as XML with each text in full in its cell; xlsave then finds every text again and
replaces it with its place in the workbook's shared texts, and finds every row again to add its spans. Here a row is
made once, as it ends up. Everything round the rows (columns, merged cells, filters, conditional formats, drop-downs,
links, notes, page set-up, drawings) and every other part of the file is still openpyxl's, and so is any cell that is
not plain text or a number, so the file is the same, byte for byte (tests/test_xlrows.py writes both and compares).

Where that is not certain, the old way is taken for the whole workbook: `why_not` says so before anything is written,
and NotWritten while a tab is (a value of a kind not known here). TPT_OLD_ROWS=1 in the environment always takes it.

Loaded only while a workbook is being saved (it loads openpyxl)."""
from __future__ import annotations

import io
import os
import re
from concurrent.futures import Future, ThreadPoolExecutor
from typing import Any, Dict, List, Optional, Sequence, Tuple, Union

import openpyxl
from openpyxl.cell._writer import etree_write_cell
from openpyxl.cell.cell import ERROR_CODES, KNOWN_TYPES
from openpyxl.cell.rich_text import CellRichText
from openpyxl.comments.comment_sheet import CommentRecord
from openpyxl.compat import safe_string
from openpyxl.utils import get_column_letter
from openpyxl.worksheet._writer import WorksheetWriter
from openpyxl.xml.functions import tostring

from rstools import zipw
from rstools.fsutil import clean_cell
from rstools.xlsave import Looks, SharedStrings, ignore_text_numbers, text_cell

OLD_WAY = "TPT_OLD_ROWS"
KNOWN = "3.1."                          # the openpyxl versions whose own writing this follows
KINDS = frozenset("snbde")              # text, numbers, true or false, dates and times, errors
_NO_ROWS = "<sheetData></sheetData>"
_DIMENSION = re.compile(r"<dimension ref=")
# what one cell of `rows_for(...).row` is: nothing, a cell of openpyxl's, or a value and its look (Looks.put's order)
Styled = Tuple[Any, Any, Any, Any, Any, str]
Given = Union[None, Styled, Any]


class NotWritten(Exception):
    """A tab holds something not known here: the workbook is saved the old way."""


def _known(kind: str, value) -> bool:
    """Whether openpyxl's writing of such a cell is followed here."""
    if value is None:
        return kind in KINDS or kind == "inlineStr"      # (an empty text cell, as this app writes one, read back)
    return kind in KINDS and isinstance(value, KNOWN_TYPES)


def why_not(wb) -> str:
    """Why this workbook's rows are left to openpyxl, or '' where they need not be."""
    if os.environ.get(OLD_WAY):
        return "asked for"
    if openpyxl.LXML or not str(openpyxl.__version__).startswith(KNOWN):
        return "openpyxl writes another way here"
    if any(getattr(ws, "_pivots", None) for ws in wb.worksheets):
        return "a pivot table"          # (openpyxl adds each to the workbook as it writes: it can't be written twice)
    for ws in wb.worksheets:
        for cell in getattr(ws, "_cells", {}).values():
            if not _known(cell.data_type, cell._value):
                return f"a cell of kind {cell.data_type} holding {type(cell._value).__name__}"
    return ""


def _lines(xml: str) -> str:
    """Line breaks as openpyxl's temporary file has them (Windows' own; read back as one line break either way)."""
    return xml.replace("\n", os.linesep) if os.linesep != "\n" else xml


def _escaped(text: str) -> str:
    return _lines(text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;"))


class _Caught:
    """Stands in for the file openpyxl writes one cell to."""

    def write(self, el) -> None:
        self.xml = _lines(tostring(el).decode("utf-8"))


class Book:
    """What the tabs of one workbook being saved share: its texts and its cell formats' numbers; and each tab
    finished so far, compressed, by its part's name."""

    def __init__(self, wb):
        self.formats = wb._cell_styles
        self.texts = SharedStrings()
        self.numbers: Dict[str, int] = {}       # a text -> its number in the shared texts
        self.attrs: Dict[bytes, str] = {}       # a cell's format -> how its cell says it (' s="4"', or '')
        self.letters: List[str] = [""] + [get_column_letter(c) for c in range(1, 257)]
        self.parts: Dict[str, "Future[zipw.Deflated]"] = {}
        self.pool = ThreadPoolExecutor(max_workers=zipw.workers())

    def close(self) -> None:
        self.pool.shutdown()

    def look(self, style) -> str:
        key = style.tobytes()
        got = self.attrs.get(key)
        if got is None:
            got = self.attrs[key] = f' s="{self.formats.add(style)}"' if any(style) else ""
        return got

    def text(self, value: str) -> int:
        """The number of a text (not an empty one), counted as used once more."""
        n = self.numbers.get(value)
        if n is None:
            bare = value.strip()
            keep = ' xml:space="preserve"' if bare and bare != value else ""
            n = self.numbers[value] = self.texts.ref(f"<t{keep}>{_escaped(value)}</t>")
        else:
            self.texts.count += 1
        return n

    def column(self, c: int) -> str:
        return self.letters[c] if c < 257 else get_column_letter(c)

    def cell(self, ws, cell) -> str:
        """One cell as XML; '' for one with nothing to say."""
        value, style = cell._value, cell._style
        s = "" if style is None else self.attrs.get(style.tobytes()) or self.look(style)
        if value is None and not s and not cell._comment:
            return ""
        kind = cell.data_type
        at = f"{self.column(cell.column)}{cell.row}"
        if kind == "s" and value.__class__ is str:
            xml = f'<c r="{at}"{s} t="s"><v>{self.text(value)}</v></c>' if value else f'<c r="{at}"{s} t="inlineStr" />'
        elif value is None and _known(kind, value):
            xml = f'<c r="{at}"{s} t="{kind}" />'
        elif kind == "n" and value.__class__ is int:
            xml = f'<c r="{at}"{s} t="n"><v>{safe_string(value)}</v></c>'
        elif _known(kind, value):
            caught = _Caught()              # rich text, a date, a time, true or false, an error: openpyxl's own XML
            links = len(ws._hyperlinks)
            etree_write_cell(caught, ws, cell, bool(s))
            del ws._hyperlinks[links:]      # (added below, as for every cell)
            xml = self.texts.convert(caught.xml) if isinstance(value, (str, CellRichText)) else caught.xml
        else:
            raise NotWritten(f"a cell of kind {kind} holding {type(value).__name__}")
        link = cell.hyperlink
        if link:
            ws._hyperlinks.append(link)
        return xml

    def finish(self, name: str, xml: str) -> None:
        """A tab's whole XML, compressed on another thread while the next is made."""
        self.parts[name] = self.pool.submit(zipw.deflated, xml.encode("utf-8", "xmlcharrefreplace"))


class RowWriter(WorksheetWriter):
    """openpyxl's writer of one tab, with the rows made here and put into the rest at the end."""

    def __init__(self, ws, book: Book):
        super().__init__(ws, io.BytesIO())
        self.book = book
        self.made: List[str] = []
        self.wide = self.deep = 0

    def add(self, row: int, attrs: str, cells: List[str], first: int, last: int) -> None:
        if cells:
            if "spans=" not in attrs:
                attrs += f' spans="{first}:{last}"'
            self.wide, self.deep = max(self.wide, last), max(self.deep, row)
        self.made.append(f"<row {attrs}>{''.join(cells)}</row>")

    def write_row(self, _xf, row, row_idx) -> None:
        ws, make = self.ws, self.book.cell
        attrs: Dict[str, str] = {"r": f"{row_idx}"}
        dim = ws.row_dimensions.get(row_idx)
        if dim is not None:
            attrs.update(dim)
        cells: List[str] = []
        first = last = 0
        for cell in row:
            if cell._comment is not None:
                ws._comments.append(CommentRecord.from_cell(cell))
            xml = make(ws, cell)
            if xml:
                cells.append(xml)
                last = cell.column
                first = first or last
        self.add(row_idx, " ".join([f'{k}="{v}"' for k, v in attrs.items()]), cells, first, last)

    def abandon(self) -> None:
        """Let go of a tab that failed part way (its XML is not closed off, so openpyxl's own closing may fail too)."""
        try:
            self.close()
        except Exception:
            pass

    def whole(self) -> str:
        """The tab's XML: openpyxl's either side of the rows."""
        rest = _lines(self.out.getvalue().decode("utf-8"))
        used = "" if _DIMENSION.search(rest) else f"A1:{self.book.column(self.wide)}{self.deep}" if self.wide else "A1"
        head, found, tail = ignore_text_numbers(rest, used).partition(_NO_ROWS)
        if not found:
            raise NotWritten("no place for the rows")
        made, self.made = self.made, []
        return f"{head}<sheetData>{''.join(made)}</sheetData>{tail}"


def write_sheet(ws, book: Book) -> None:
    """One tab of an ordinary workbook, in place of ExcelWriter.write_worksheet's writing of it."""
    writer = RowWriter(ws, book)
    try:
        writer.write()
        xml = writer.whole()
    except Exception as exc:                # (openpyxl may still write it: its own error is shown if it can't)
        writer.abandon()
        if isinstance(exc, NotWritten):
            raise
        from rstools.errorlog import note_once
        note_once("Writing a workbook's rows", exc)
        raise NotWritten(str(exc)) from exc
    ws._rels = writer._rels
    book.finish(ws.path[1:], xml)


class _Cells:
    """The rows of a write-only tab the old way: a cell of openpyxl's for each value."""

    def __init__(self, ws, looks: Looks):
        self.ws, self.looks = ws, looks

    def _cell(self, given: Styled):
        cell = text_cell(self.ws, given[0])
        self.looks.put(cell, *given[1:])
        return cell

    def row(self, cells: Sequence[Given]) -> None:
        self.ws.append([self._cell(c) if c.__class__ is tuple else c for c in cells])

    def done(self) -> None:
        """No more rows (a filter over them is set before this)."""


class _Direct:
    """The rows of a write-only tab made here: a value and its look go straight to XML."""

    def __init__(self, ws, looks: Looks, book: Book):
        self.ws, self.looks, self.book = ws, looks, book
        self.n = 0
        self.writer = ws._writer = RowWriter(ws, book)
        self.writer.write_top()
        ws._rows = ws._write_rows()              # (openpyxl's own opening and closing of the rows, none sent to it)
        next(ws._rows)
        self.attrs: Dict[tuple, str] = looks.attrs
        self.plain: Dict[str, Optional[int]] = looks.plain

    def _cell(self, given: Given, column: int) -> str:
        """A cell the ordinary way: one of openpyxl's own, a value that is not text, or a look not met before."""
        if given.__class__ is tuple:
            cell = text_cell(self.ws, given[0])
            self.looks.put(cell, *given[1:])
            self.attrs[self.looks.key(*given[1:])] = self.book.look(cell._style)
        else:
            cell = given
        cell.row, cell.column = self.n, column
        return self.book.cell(self.ws, cell)

    def _number(self, value: str) -> Optional[int]:
        """A text's number in the shared texts, less the counting; 0 or more, -1 for one with nothing left of it,
        None for one openpyxl does not take as text (#N/A)."""
        text = clean_cell(value)
        got = None if text in ERROR_CODES else self.book.text(text) if text else -1
        if got is not None and got >= 0:
            self.book.texts.count -= 1
        self.plain[value] = got
        return got

    def row(self, cells: Sequence[Given]) -> None:
        self.n = n = self.n + 1
        out: List[str] = []
        first = last = used = 0
        attrs, plain, letters = self.attrs, self.plain, self.book.column
        for column, given in enumerate(cells, 1):
            if given is None:
                continue
            xml = None
            if given.__class__ is tuple:
                value, font, border, alignment, fill, number_format = given
                s = attrs.get((id(font), id(border), id(alignment), id(fill), number_format))
                if s is not None:
                    if value is None:
                        xml = f'<c r="{letters(column)}{n}"{s} t="n" />' if s else ""
                    elif value.__class__ is str:
                        i = plain[value] if value in plain else self._number(value)
                        if i is not None and i >= 0:
                            used += 1
                            xml = f'<c r="{letters(column)}{n}"{s} t="s"><v>{i}</v></c>'
                        elif i is not None:
                            xml = f'<c r="{letters(column)}{n}"{s} t="inlineStr" />'
            if xml is None:
                xml = self._cell(given, column)
            if xml:
                out.append(xml)
                last = column
                first = first or column
        self.book.texts.count += used
        self.writer.add(n, f'r="{n}"', out, first, last)

    def done(self) -> None:
        self.ws.close()
        self.ws._rels = self.writer._rels
        # (by its place: a tab's own part name is given as the workbook is saved, in the same order)
        place = self.ws.parent.worksheets.index(self.ws) + 1
        self.book.finish(f"xl/worksheets/sheet{place}.xml", self.writer.whole())


def rows_for(ws, looks: Looks):
    """Where a write-only tab's rows go, `row` by `row`, then `done`: its columns, frozen panes and page set-up are set
    before this, as they are written first. `looks` is the workbook's."""
    wb = ws.parent
    if looks.book is None and why_not(wb):
        return _Cells(ws, looks)
    if looks.book is None:
        looks.book = wb.__dict__["tpt_rows"] = Book(wb)
    return _Direct(ws, looks, looks.book)
