"""PDF and Word versions of the app's outputs.

Every output is a list of Sections (a titled table, optionally with highlighted cells), written
to A4 landscape pages with the heading row repeated on each page. Tables too wide for a page are
split into parts, each repeating the identifying columns.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Sequence, Tuple
import re as _re

from . import made
from .branding import APP_NAME
from .zipw import write_zip

_BAD_XML = _re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff\ufffe\uffff]")   # + lone surrogates


def escape(text) -> str:
    """Text made safe for Word / PDF markup: &, < and > escaped, and the control characters XML does
    not allow (e.g. a stray character pasted into a spreadsheet cell) dropped, so they can never make
    the document unopenable."""
    # (as xml.sax.saxutils.escape does it, & first; that module would load urllib, http and email with it)
    return _BAD_XML.sub("", str(text)).replace("&", "&amp;").replace(">", "&gt;").replace("<", "&lt;")


HEAD_FILL = "99CCFF"
MAX_COLS = 16                       # columns per page part (A4 landscape stays readable)
PDF_CELL_LINES = 40                 # lines of one cell's text in a PDF table (about two thirds of a page)


@dataclass
class Section:
    title: str
    headers: List[str]
    rows: List[list]                # text, or numbers (shown as text in PDF and Word, kept as numbers in Excel)
    fills: Dict[Tuple[int, int], str] = field(default_factory=dict)   # (row, col or -1) -> 'RRGGBB'
    bold_rows: set = field(default_factory=set)
    note: str = ""
    key_cols: int = 1               # columns repeated when a wide table is split
    strike_rows: set = field(default_factory=set)
    paras: List[str] = field(default_factory=list)   # paragraphs after the note, before the table (Word only)
    bookmark: str = ""              # a Word bookmark on the heading (the change summary's group references)


def _cell(v) -> str:
    return "" if v is None else str(v)


def split_wide(sec: Section, max_cols: int = MAX_COLS) -> List[Section]:
    """A table wider than a page becomes several, each repeating the key columns."""
    n = len(sec.headers)
    if n <= max_cols:
        return [sec]
    if len(sec.rows) <= 1 and sum(1 for v in (sec.rows or [[]])[0] if v not in (None, "")) <= 1:
        # nothing but a 'None identified' line: one narrow table, not several parts of an empty one
        return [Section(sec.title, sec.headers[:max_cols], [list(r[:max_cols]) for r in sec.rows], {}, set(),
                        sec.note, sec.key_cols)]
    keys = list(range(min(sec.key_cols, max_cols - 1)))
    rest = [c for c in range(n) if c not in keys]
    step = max_cols - len(keys)
    chunks = [rest[i:i + step] for i in range(0, len(rest), step)]
    out = []
    for k, chunk in enumerate(chunks, start=1):
        cols = keys + chunk
        pos = {c: i for i, c in enumerate(cols)}
        fills = {}
        for (r, c), colour in sec.fills.items():
            if c == -1:
                fills[(r, -1)] = colour
            elif c in pos:
                fills[(r, pos[c])] = colour
        out.append(Section(f"{sec.title} (part {k} of {len(chunks)})", [sec.headers[c] for c in cols],
                           [[row[c] if c < len(row) else "" for c in cols] for row in sec.rows], fills,
                           set(sec.bold_rows), sec.note if k == 1 else "", len(keys), set(sec.strike_rows)))
    return out


# --------------------------------------------------------------------------- #
# Word (.docx) - written directly (WordprocessingML)
# --------------------------------------------------------------------------- #
W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
R = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
_STYLES = (f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<w:styles xmlns:w="{W}">'
           '<w:docDefaults><w:rPrDefault><w:rPr><w:rFonts w:ascii="Calibri" w:hAnsi="Calibri" w:cs="Calibri"/>'
           '<w:sz w:val="16"/></w:rPr></w:rPrDefault><w:pPrDefault><w:pPr><w:spacing w:after="0"/></w:pPr>'
           '</w:pPrDefault></w:docDefaults>'
           '<w:style w:type="paragraph" w:default="1" w:styleId="Normal"><w:name w:val="Normal"/></w:style>'
           '<w:style w:type="paragraph" w:styleId="Title"><w:name w:val="Title"/><w:basedOn w:val="Normal"/>'
           '<w:pPr><w:spacing w:after="120"/></w:pPr><w:rPr><w:b/><w:color w:val="1F3864"/><w:sz w:val="36"/></w:rPr>'
           '</w:style>'
           '<w:style w:type="paragraph" w:styleId="Heading1"><w:name w:val="heading 1"/><w:basedOn w:val="Normal"/>'
           '<w:pPr><w:keepNext/><w:spacing w:before="120" w:after="80"/><w:outlineLvl w:val="0"/></w:pPr>'
           '<w:rPr><w:b/><w:color w:val="1F3864"/><w:sz w:val="26"/></w:rPr></w:style>'
           '<w:style w:type="paragraph" w:styleId="Note"><w:name w:val="Note"/><w:basedOn w:val="Normal"/>'
           '<w:pPr><w:spacing w:after="80"/></w:pPr><w:rPr><w:i/><w:color w:val="595959"/></w:rPr></w:style>'
           '<w:style w:type="table" w:styleId="Grid"><w:name w:val="Grid"/><w:tblPr><w:tblBorders>'
           + "".join(f'<w:{b} w:val="single" w:sz="4" w:space="0" w:color="A6A6A6"/>'
                     for b in ("top", "left", "bottom", "right", "insideH", "insideV")) +
           '</w:tblBorders><w:tblCellMar><w:left w:w="57" w:type="dxa"/><w:right w:w="57" w:type="dxa"/>'
           '</w:tblCellMar></w:tblPr></w:style></w:styles>')


def _para(text: str, style: str = "") -> str:
    inner = '<w:pStyle w:val="%s"/>' % style if style else ""
    ppr = f"<w:pPr>{inner}</w:pPr>" if inner else ""
    return f'<w:p>{ppr}<w:r><w:t xml:space="preserve">{escape(text)}</w:t></w:r></w:p>'


def column_weights(sec: Section) -> List[float]:
    """Relative column widths from the longest text in each (headings count less - they wrap - but never less than
    their longest word, which cannot: 'Trains' broken into 'Trai' and 'ns')."""
    n = len(sec.headers)
    want = [max([len(sec.headers[c]) * 0.6, max((len(w) for w in str(sec.headers[c]).split()), default=0) * 1.15]
                + [len(_cell(r[c])) for r in sec.rows[:2000] if c < len(r)]) + 2
            for c in range(n)]
    want = [min(w, 60) for w in want]
    total = sum(want) or 1
    return [w / total for w in want]


PAGE_TWIPS = 16838 - 2 * 567           # A4 landscape less the margins


def _docx_table(sec: Section, most: int = 0) -> str:
    """The section's table; with `most`, cut into tables of up to that many rows, each with the heading row and the
    same column widths (a line's gap between: two tables that touch are one to Word)."""
    widths = [max(int(PAGE_TWIPS * w), 300) for w in column_weights(sec)]

    def cell(c, text, fill=None, bold=False, strike=False):
        shade = f'<w:shd w:val="clear" w:color="auto" w:fill="{fill}"/>' if fill else ""
        rpr = ("<w:b/>" if bold else "") + ("<w:strike/>" if strike else "")
        return (f'<w:tc><w:tcPr><w:tcW w:w="{widths[c]}" w:type="dxa"/>{shade}</w:tcPr><w:p><w:r>'
                f'{f"<w:rPr>{rpr}</w:rPr>" if rpr else ""}<w:t xml:space="preserve">{escape(text)}</w:t></w:r></w:p>'
                "</w:tc>")
    start = ('<w:tbl><w:tblPr><w:tblStyle w:val="Grid"/>'
             f'<w:tblW w:w="{sum(widths)}" w:type="dxa"/><w:tblLayout w:type="fixed"/></w:tblPr><w:tblGrid>'
             + "".join(f'<w:gridCol w:w="{w}"/>' for w in widths) + "</w:tblGrid>"
             '<w:tr><w:trPr><w:tblHeader/><w:cantSplit/></w:trPr>'
             + "".join(cell(c, h, HEAD_FILL, True) for c, h in enumerate(sec.headers)) + "</w:tr>")
    out = [start]
    from rstools import cancel
    for r, row in enumerate(sec.rows):
        if r % cancel.CHECK_EVERY == 0:
            cancel.check()                        # (Stop ends a long write)
        if most and r and r % most == 0:
            out += ["</w:tbl>", _para(""), start]
        row_fill = sec.fills.get((r, -1))
        bold, strike = r in sec.bold_rows, r in sec.strike_rows
        cells = [cell(c, _cell(v), sec.fills.get((r, c), row_fill), bold, strike)
                 for c, v in enumerate(row[:len(widths)])]
        cells += [cell(c, "") for c in range(len(row), len(sec.headers))]
        out.append('<w:tr><w:trPr><w:cantSplit/></w:trPr>' + "".join(cells) + "</w:tr>")
    out.append("</w:tbl>")
    return "".join(out)


def write_docx(path: str, title: str, sections: Sequence[Section], table_rows: int = 0):
    """The Word document; `table_rows`: the most rows one table has (0: any number)."""
    from .zipw import Deflated
    doc = Deflated()                    # compressed section by section: never the whole document in memory
    doc.write(f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<w:document xmlns:w="{W}" '
              f'xmlns:r="{R}"><w:body>')
    doc.write(_para(title, "Title") + _para(f"Created {made.text()}", "Note"))
    seen_marks: List[str] = []
    for sec in sections:
        for n, part in enumerate(split_wide(sec)):
            head = _para(part.title, "Heading1")          # kept with its table (keepNext); sections flow on
            if sec.bookmark and n == 0:
                mark = f'<w:bookmarkStart w:id="{len(seen_marks)}" w:name="{escape(sec.bookmark)}"/>'
                head = head.replace("<w:r>", mark + "<w:r>", 1).replace(
                    "</w:p>", f'<w:bookmarkEnd w:id="{len(seen_marks)}"/></w:p>', 1)
                seen_marks.append(sec.bookmark)
            doc.write(head)
            if part.note:
                doc.write(_para(part.note, "Note"))
            if n == 0:
                for text in sec.paras:
                    doc.write(_para(text))
            if part.headers:
                doc.write(_docx_table(part, table_rows))
    doc.write('<w:sectPr><w:footerReference w:type="default" r:id="rId2"/>'
              '<w:pgSz w:w="16838" w:h="11906" w:orient="landscape"/>'
              '<w:pgMar w:top="567" w:right="567" w:bottom="567" w:left="567" w:header="284" w:footer="284" '
              'w:gutter="0"/></w:sectPr></w:body></w:document>')
    rel = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
    pkg = "http://schemas.openxmlformats.org/package/2006"
    main = "application/vnd.openxmlformats-officedocument.wordprocessingml"
    write_zip(path, [
        ("[Content_Types].xml", (f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<Types xmlns="{pkg}/'
                                 'content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-'
                                 'package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/>'
                                 f'<Override PartName="/word/document.xml" ContentType="{main}.document.main+xml"/>'
                                 f'<Override PartName="/word/styles.xml" ContentType="{main}.styles+xml"/>'
                                 f'<Override PartName="/word/footer1.xml" ContentType="{main}.footer+xml"/>'
                                 '</Types>').encode()),
        ("_rels/.rels", (f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<Relationships xmlns="{pkg}/'
                         f'relationships"><Relationship Id="rId1" Type="{rel}/officeDocument" '
                         'Target="word/document.xml"/></Relationships>').encode()),
        ("word/_rels/document.xml.rels", (f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<Relationships '
                                          f'xmlns="{pkg}/relationships"><Relationship Id="rId1" Type="{rel}/styles" '
                                          'Target="styles.xml"/><Relationship Id="rId2" '
                                          f'Type="{rel}/footer" Target="footer1.xml"/></Relationships>').encode()),
        ("word/document.xml", doc.close()),
        ("word/styles.xml", _STYLES.encode("utf-8")),
        ("word/footer1.xml", _docx_footer(title).encode("utf-8")),
    ])


def _docx_footer(title: str) -> str:
    """The page foot: the document's title on the left, Page N of M on the right (Word's own page fields)."""
    def field(code: str) -> str:
        return (f'<w:r><w:fldChar w:fldCharType="begin"/></w:r><w:r><w:instrText xml:space="preserve"> {code} '
                '</w:instrText></w:r><w:r><w:fldChar w:fldCharType="separate"/></w:r><w:r><w:t>1</w:t></w:r>'
                '<w:r><w:fldChar w:fldCharType="end"/></w:r>')
    small = '<w:rPr><w:sz w:val="14"/><w:color w:val="7F7F7F"/></w:rPr>'
    return (f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<w:ftr xmlns:w="{W}"><w:p><w:pPr>'
            '<w:tabs><w:tab w:val="right" w:pos="15704"/></w:tabs></w:pPr>'
            f'<w:r>{small}<w:t xml:space="preserve">{escape(_BAD_XML.sub("", str(title)))}</w:t></w:r>'
            f'<w:r>{small}<w:tab/><w:t xml:space="preserve">Page </w:t></w:r>{field("PAGE")}'
            f'<w:r>{small}<w:t xml:space="preserve"> of </w:t></w:r>{field("NUMPAGES")}</w:p></w:ftr>')


# --------------------------------------------------------------------------- #
# PDF (reportlab)
# --------------------------------------------------------------------------- #
def write_pdf(path: str, title: str, sections: Sequence[Section]):
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.platypus import CondPageBreak, LongTable, Paragraph, SimpleDocTemplate, Spacer, TableStyle

    title = _BAD_XML.sub("", str(title))       # drawn as it is in the footer and the file's properties
    page = landscape(A4)
    margin = 10 * mm
    width = page[0] - 2 * margin
    h_title = ParagraphStyle("t", fontName="Helvetica-Bold", fontSize=16, leading=20,
                             textColor=colors.HexColor("#1F3864"), spaceAfter=4)
    h_sec = ParagraphStyle("h", fontName="Helvetica-Bold", fontSize=12, leading=15,
                           textColor=colors.HexColor("#1F3864"), spaceAfter=3)
    note = ParagraphStyle("n", fontName="Helvetica-Oblique", fontSize=8, leading=10,
                          textColor=colors.HexColor("#595959"), spaceAfter=4)
    stamp = f"Created {made.text()}"

    def footer(canvas, doc):
        canvas.saveState()
        canvas.setFont("Helvetica", 7)
        canvas.setFillColor(colors.HexColor("#7F7F7F"))
        canvas.drawString(margin, 6 * mm, title)
        canvas.drawRightString(page[0] - margin - _TOTAL_W, 6 * mm, f"Page {doc.page} of ")
        canvas.translate(page[0] - margin - _TOTAL_W, 6 * mm)
        canvas.doForm("pages")                  # (the page count, written once all pages are made)
        canvas.restoreState()

    story = [Paragraph(escape(title), h_title), Paragraph(escape(stamp), note)]
    first = True
    for sec in sections:
        for part in split_wide(sec):
            if not first:                       # a new page only when the heading and a few rows would not fit
                story.append(CondPageBreak(45 * mm))
            first = False
            story.append(Paragraph(escape(part.title), h_sec))
            if part.note:
                story.append(Paragraph(escape(part.note), note))
            if part.headers:
                story.append(_Deferred(lambda part=part: _pdf_rows(part, width, colors, LongTable, TableStyle,
                                                                     Paragraph, ParagraphStyle)))
            story.append(Spacer(1, 4))
    from .fsutil import atomic_new_path
    with atomic_new_path(path) as tmp:          # saved in full first; never written over an existing file
        SimpleDocTemplate(tmp, pagesize=page, leftMargin=margin, rightMargin=margin, topMargin=margin,
                          bottomMargin=12 * mm, title=title, author=APP_NAME).build(
            story, onFirstPage=footer, onLaterPages=footer, canvasmaker=_counted_canvas())


_TOTAL_W = 18                           # points kept at the page foot for the page count


def _counted_canvas():
    """reportlab's canvas, which writes the page count (the form each page's foot shows) as it saves."""
    from reportlab.lib import colors
    from reportlab.pdfgen.canvas import Canvas

    class Counted(Canvas):
        def save(self):
            self.beginForm("pages")
            self.setFont("Helvetica", 7)
            self.setFillColor(colors.HexColor("#7F7F7F"))
            self.drawString(0, 0, str(self.getPageNumber() - 1))     # (just after "of ")
            self.endForm()
            super().save()
    return Counted


def _deferred_class():
    from reportlab.platypus import Flowable

    class Deferred(Flowable):
        """A table built only when the page layout reaches it (and dropped once drawn), so a document of
        thousands of pages never holds every table's cells and cell styles in memory at once.

        A table too long for the page is handed to reportlab a page's rows at a time (5.0.68): given the whole of
        it, each page break made the rest into a new table and set every remaining cell's style and place again,
        a third of a big Stats Pack's time. Each piece is still split by reportlab itself, so the pages are the
        same. `at` is the first row of the rows still to come, and `splits` how many pages it has been split over so
        far, which sets how reportlab would have drawn its grid."""

        def __init__(self, make, at=0, rows=None, splits=0):
            super().__init__()
            self._make, self._rows, self._at, self._splits, self._table = make, rows, at, splits, None

        def _source(self):
            if self._rows is None:
                self._rows = self._make()
            return self._rows

        def _real(self):
            if self._table is None:
                self._table = self._source().table(self._at, None, self._splits)
            return self._table

        def wrap(self, availWidth, availHeight):
            rows = self._source()
            if rows.known and self._table is None:
                return rows.width, rows.height_from(self._at)
            return self._real().wrap(availWidth, availHeight)

        def split(self, availWidth, availHeight):
            rows = self._source()
            end = rows.past(self._at, availHeight) if rows.known else None
            if end is None:                                   # (all of it, as before)
                return self._real().split(availWidth, availHeight)
            parts = rows.table(self._at, end, self._splits).split(availWidth, availHeight)
            if not parts:
                return []
            done = parts[0]._nrows - 1                        # (its heading row is not one of the rows)
            if len(parts) < 2 or done < 1:
                return self._real().split(availWidth, availHeight)
            return [parts[0], Deferred(self._make, self._at + done, rows, self._splits + 1)]

        def drawOn(self, canvas, x, y, _sW=0):
            table = self._real()
            if not hasattr(table, "_rowpositions"):          # (measured from the known heights: laid out only now)
                table.wrap(self._source().width, 1e12)
            return table.drawOn(canvas, x, y, _sW)
    return Deferred


def _Deferred(make):
    global _DEFERRED
    if _DEFERRED is None:
        _DEFERRED = _deferred_class()
    return _DEFERRED(make)


_DEFERRED = None


MEASURE_ROWS = 400                      # rows of a PDF table measured at a time
SPARE_ROWS = 2                          # rows past the page's foot given to reportlab with a page's rows


class _PdfRows:
    """One section's rows ready for reportlab, and tables of any run of them."""

    def __init__(self, sec: Section, width: float, colors, LongTable, TableStyle, Paragraph, ParagraphStyle):
        self._Table, self._Style, self._colors = LongTable, TableStyle, colors
        ncols = len(sec.headers)
        self.size = size = 7 if ncols <= 10 else 6
        cell_style = ParagraphStyle("c", fontName="Helvetica", fontSize=size, leading=size + 1.5)
        head_style = ParagraphStyle("hc", parent=cell_style, fontName="Helvetica-Bold")
        rows = [[_cell(v) for v in row] + [""] * (ncols - len(row)) for row in sec.rows]
        self.widths = widths = [w * width for w in column_weights(sec)]
        self.width = width
        wrap_at = [w / (size * 0.5) for w in widths]          # roughly how many characters fit

        def para(text, c, style):
            text = _BAD_XML.sub("", text)
            if len(text) <= wrap_at[c]:
                return text
            cap = max(200, int(wrap_at[c] * PDF_CELL_LINES))       # a row taller than a page cannot be laid out
            if len(text) > cap:
                text = text[:cap] + f" ... ({len(text) - cap:,} more characters, in the Word or Excel output)"
            return Paragraph(escape(text), style)
        self.head = [Paragraph(escape(h), head_style) for h in sec.headers]
        self.data = [[para(v, c, cell_style) for c, v in enumerate(r)] for r in rows]
        self.grey = colors.HexColor("#A6A6A6")
        self.common = [("FONT", (0, 0), (-1, -1), "Helvetica", size),
                       ("GRID", (0, 0), (-1, -1), 0.25, self.grey),
                       ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#" + HEAD_FILL)),
                       ("VALIGN", (0, 0), (-1, -1), "TOP"),
                       ("TOPPADDING", (0, 0), (-1, -1), 1), ("BOTTOMPADDING", (0, 0), (-1, -1), 1),
                       ("LEFTPADDING", (0, 0), (-1, -1), 2), ("RIGHTPADDING", (0, 0), (-1, -1), 2)]
        self.fills: Dict[int, List[Tuple[int, int, str]]] = {}  # a row -> (place in the order given, column, colour)
        for k, ((r, c), colour) in enumerate(sec.fills.items()):
            self.fills.setdefault(r, []).append((k, c, colour))
        self.bold = set(sec.bold_rows)
        # every row's height worked out once and given to the table: otherwise each page split works out the
        # heights of all the rows still to come again (minutes for a stats pack of thousands of pages). Worked out
        # MEASURE_ROWS at a time, as reportlab's own time for it grows with the square of the rows; a row's height
        # hangs on its own text and type size alone, which every piece has the same
        heights: List[Optional[float]] = []
        whole = [self.head] + self.data
        for at in range(0, len(whole), MEASURE_ROWS):
            piece = LongTable(whole[at:at + MEASURE_ROWS], colWidths=widths)
            piece.setStyle(TableStyle(self.common))
            piece.wrap(width, 1e12)
            heights += list(getattr(piece, "_rowHeights", None) or [])
        self.known = len(heights) == len(whole) and None not in heights
        self.heights = heights
        self._after: List[float] = []                          # the height of row i and every row after it

    def height_from(self, at: int) -> float:
        """The height of the table of the rows from `at` on, its heading row included."""
        if not self._after:
            total, after = 0.0, [0.0] * (len(self.data) + 1)
            for i in range(len(self.data) - 1, -1, -1):
                total += self.heights[i + 1] or 0.0
                after[i] = total
            self._after = after
        return (self.heights[0] or 0.0) + self._after[at]

    def past(self, at: int, avail: float) -> Optional[int]:
        """The row to end a table at so that it overruns `avail` with rows to spare; None when the rows left are too
        few for that, and the whole table is as quick."""
        used, spare = self.heights[0] or 0.0, -1
        for i in range(at, len(self.data)):
            used += self.heights[i + 1] or 0.0
            if used > avail:
                spare += 1
                if spare >= SPARE_ROWS:
                    return i + 1 if i + 1 < len(self.data) else None
        return None

    def _grid(self, splits: int, last: int) -> list:
        """The grid as reportlab leaves it on the rest of a table it has split `splits` times: the same lines, the
        heading row's drawn apart from the rows', in reportlab's own order (which settles at the second split).
        Drawn as one grid instead, the lines' joins come out a shade different on screen."""
        right = len(self.widths) - 1
        line = (0.25, self.grey)
        grid = [("LINEABOVE", (0, 0), (right, 0)), ("LINEBEFORE", (0, 0), (0, 0)), ("LINEBEFORE", (0, 1), (0, last)),
                ("LINEAFTER", (right, 0), (right, 0)), ("LINEAFTER", (right, 1), (right, last)),
                ("LINEBELOW", (0, last), (right, last))]
        tail = [("LINEABOVE", (0, 1), (right, 1)), ("INNERGRID", (0, 0), (right, 0))]
        grid += (tail if splits == 1 else tail[::-1]) + [("INNERGRID", (0, 1), (right, last))]
        return [cmd + line for cmd in grid]

    def table(self, at: int = 0, end: Optional[int] = None, splits: int = 0):
        """reportlab's table of the heading row and the rows at..end (to the last by default), styled as reportlab
        styles the rest of the whole table once it has split it `splits` times."""
        end = len(self.data) if end is None else end
        colors = self._colors
        cmds = list(self.common)
        if splits and end > at:
            cmds[1:2] = self._grid(splits, end - at)
        fills = sorted(f + (r,) for r in range(at, end) for f in self.fills.get(r, ()))     # (in the order given)
        for _k, c, colour, r in fills:
            row = r - at + 1
            start, stop = ((0, row), (-1, row)) if c == -1 else ((c, row), (c, row))
            cmds.append(("BACKGROUND", start, stop, colors.HexColor("#" + colour)))
        for r in range(at, end):
            if r in self.bold:
                cmds.append(("FONT", (0, r - at + 1), (-1, r - at + 1), "Helvetica-Bold", self.size))
        heights = [self.heights[0]] + self.heights[at + 1:end + 1] if self.known else None
        table = self._Table([self.head] + self.data[at:end], colWidths=self.widths, rowHeights=heights, repeatRows=1)
        table.setStyle(self._Style(cmds))
        return table


def _pdf_rows(sec: Section, width: float, colors, LongTable, TableStyle, Paragraph, ParagraphStyle) -> _PdfRows:
    from rstools import cancel
    cancel.check()                                # (Stop ends a long write, a table at a time)
    return _PdfRows(sec, width, colors, LongTable, TableStyle, Paragraph, ParagraphStyle)


def sections_from_workbook(wb) -> List[Section]:
    """Sections from an openpyxl workbook: each block of rows (split by blank rows) becomes a table,
    a one-cell row above it becomes its heading, and solid cell fills are kept. A block whose first row is not
    bold has no heading row of its own (a list of details: Item, Detail); a lone row of a name and its text
    (an explanatory note) becomes a heading and its note, not an empty table."""
    out: List[Section] = []
    for ws in wb.worksheets:
        heading = ws.title
        block: List[tuple] = []
        bold: List[bool] = []

        def flush(heading, block, bold):
            if block:
                width = max(len(r) for r, _f in block)
                first = [v for v in block[0][0] if v not in (None, "")]
                if len(block) == 1 and len(first) == 2:              # a note: its name, then what it says
                    out.append(Section(_cell(first[0]), [], [], note=_cell(first[1])))
                else:
                    head, *body = block if bold[0] else [(["Item", "Detail"][:width] + [""] * (width - 2), {})] + block
                    out.append(Section(heading, [_cell(v) for v in head[0]] + [""] * (width - len(head[0])),
                                       [[_cell(v) for v in r] for r, _f in body],
                                       {(ri, ci): f for ri, (_r, fills) in enumerate(body) for ci, f in fills.items()}))
                block.clear()
                bold.clear()
        for row in ws.iter_rows():
            values = [c.value for c in row]
            while values and values[-1] in (None, ""):
                values.pop()
            if not values:
                flush(heading, block, bold)
                continue
            filled = [v for v in values if v not in (None, "")]
            if len(filled) == 1 and values[0] not in (None, "") and not block:
                heading = f"{ws.title} – {values[0]}" if values[0] != ws.title else ws.title
                continue
            fills = {}
            for ci, c in enumerate(row[:len(values)]):
                f = c.fill
                if f is not None and f.fill_type == "solid" and isinstance(f.fgColor.rgb, str):
                    fills[ci] = f.fgColor.rgb[-6:]
            block.append((values, fills))
            bold.append(all(c.font is not None and bool(c.font.b) for c, v in zip(row, values) if v not in (None, "")))
        flush(heading, block, bold)
    return out


def write_document(path: str, title: str, sections: Sequence[Section], table_rows: int = 0):
    """A PDF or Word document by the path's ending (`table_rows`: write_docx's; a PDF's tables are never cut)."""
    if path.lower().endswith(".pdf"):
        write_pdf(path, title, sections)
    else:
        write_docx(path, title, sections, table_rows)


def ext_for(fmt: Optional[str]) -> str:
    return {"pdf": ".pdf", "docx": ".docx"}.get(fmt or "", ".xlsx")
