"""What an output holds, as words and values a check can compare (stage 1 of the plan to 5.0, shared since stage 2):
a workbook cell by cell (value, fill, bold, font colour, hover note, and rich text's runs), a Word file paragraph by
paragraph, a PDF page by page and a text file line by line, with today's date, the app's version and a work folder
masked. `packaging/output_check.py` compares real outputs with it; *Help > Check this PC...* fingerprints the sample
files' outputs with it (`fingerprint`)."""
from __future__ import annotations

import datetime
import gzip
import hashlib
import json
import os
import re
import zipfile
from typing import Any, Dict, List, Optional, Sequence, Set

DATE_FORMATS = ("%d/%m/%Y", "%Y-%m-%d", "%d-%m-%Y", "%d.%m.%Y", "%d %B %Y", "%d %b %Y", "%Y%m%d", "%d/%m/%y")
_NEVER = "(?!)"                         # (a pattern that matches nothing: no dates to mask)


def masker(today: Optional[datetime.date], version: str, work: str = "", also: Sequence[datetime.date] = ()):
    """Masks today's date (as the app writes dates), the app's version and the check's own work folder (outputs name
    the files they were made from) in a text. `also`: other dates masked the same way (the samples' own dates on a
    day that is one of them: rstools.checkpc.samples); `today` None masks no date."""
    days = ([today] if today else []) + list(also)
    dates = {d.strftime(f) for d in days for f in DATE_FORMATS}
    dates |= {d.lstrip("0") for d in dates}
    pat = re.compile("(" + ("|".join(re.escape(d) for d in sorted(dates, key=len, reverse=True)) or _NEVER) +
                     r")(?:[ T,]+\d{1,2}[:.]\d{2}(?:[:.]\d{2})?)?")
    ver = re.compile(r"(?<![\d.])" + re.escape(version) + r"(?![\d.])") if version else None

    folders = [w for w in {work, work.replace("\\", "/"), work.replace("/", "\\")} if w]

    def mask(text: str) -> str:
        for w in folders:
            text = text.replace(w, "<work>")
        text = pat.sub("<today>", text)
        return ver.sub("<version>", text) if ver else text
    # the same for text with every space and line break taken out (a PDF's lines break where the page is full, so a
    # longer work folder moves the breaks: fingerprint squeezes a PDF's text first)
    squeezed_dates = {squeeze(d) for d in dates}
    spat = re.compile("(" + ("|".join(re.escape(d) for d in sorted(squeezed_dates, key=len, reverse=True)) or _NEVER) +
                      r")(?:[T,]*\d{1,2}[:.]\d{2}(?:[:.]\d{2})?)?")
    sfolders = sorted({squeeze(w) for w in folders}, key=len, reverse=True)

    def squeezed(text: str) -> str:
        for w in sfolders:
            text = text.replace(w, "<work>")
        text = spat.sub("<today>", text)
        return ver.sub("<version>", text) if ver else text
    mask.squeezed = squeezed                    # type: ignore[attr-defined]
    return mask


_MONTHS = {m.lower(): n for n, m in enumerate(("January", "February", "March", "April", "May", "June", "July",
                                               "August", "September", "October", "November", "December"), 1)}
_MONTHS.update({m[:3]: n for m, n in list(_MONTHS.items())})
_DATE_RES = (re.compile(r"(?<!\d)(\d{1,2})[/.-](\d{1,2})[/.-](\d{4}|\d{2})(?!\d)"),
             re.compile(r"(?<!\d)(\d{4})-(\d{2})-(\d{2})(?!\d)"),
             re.compile(r"(?<!\d)(\d{1,2}) ?([A-Za-z]{3,9}) ?(\d{4})(?!\d)"),
             re.compile(r"(?<!\d)(20\d{2})(\d{2})(\d{2})(?!\d)"))


def dates_in(got: Any) -> Set[datetime.date]:
    """Every date written in an output as read (read_output), in the forms the masker knows: the samples' own dates
    (stored with their expected results, so a day that is one of them can still be checked)."""
    text = json.dumps(got, ensure_ascii=False, default=str)
    found: Set[datetime.date] = set()
    for k, rx in enumerate(_DATE_RES):
        for m in rx.finditer(text):
            a, b, c = m.groups()
            try:
                if k == 0:
                    found.add(datetime.date(int(c) + (2000 if len(c) == 2 else 0), int(b), int(a)))
                elif k == 2:
                    if b.lower() in _MONTHS:
                        found.add(datetime.date(int(c), _MONTHS[b.lower()], int(a)))
                else:
                    found.add(datetime.date(int(a), int(b), int(c)))
            except ValueError:
                continue
    return found


def squeeze(text: str) -> str:
    return re.sub(r"\s+", "", text)


def _colour(c: Any) -> str:
    rgb = getattr(c, "rgb", None) if c is not None else None
    return rgb if isinstance(rgb, str) and rgb not in ("00000000", "FF000000") else ""


def xlsx_cells(path: str, mask) -> Dict[str, Any]:
    """Each sheet's cells: 'A1' -> [value, fill, bold, font colour, hover note], with the sheet order."""
    import openpyxl

    from rstools.fsutil import check_office_file
    check_office_file(path)                     # (the archive guards: an output can be a planner's own file's)
    wb = openpyxl.load_workbook(path, rich_text=True)
    sheets: Dict[str, Any] = {"(sheets)": [mask(n) for n in wb.sheetnames]}
    for ws in wb.worksheets:
        if ws.title.startswith("_") and ws.sheet_state != "visible":
            # the app's own hidden data (a comparison's state for its next round): encoded, so it holds the paths
            # and times masked elsewhere; kept as its size only
            used = sum(1 for r in ws.iter_rows() for c in r if c.value is not None)
            sheets[ws.title] = {"(hidden data, cells)": used}
            continue
        cells: Dict[str, Any] = {}
        for row in ws.iter_rows():
            for c in row:
                v = c.value
                fill = c.fill.fgColor if c.fill is not None and c.fill.fill_type == "solid" else None
                note = c.comment.text if c.comment is not None else ""
                if v is None and fill is None and not note:
                    continue
                if isinstance(v, (datetime.datetime, datetime.date, datetime.time)):
                    v = v.isoformat()
                elif v is not None and not isinstance(v, (int, float, bool)):
                    v = str(v)          # rich text keeps its runs' words, not their marks (the marks are in runs())
                cells[c.coordinate] = [mask(v) if isinstance(v, str) else v, _colour(fill),
                                       bool(c.font and c.font.b), _colour(c.font.color if c.font else None),
                                       mask(note)]
        rich = _rich_runs(ws, mask)
        if rich:
            cells["(rich text)"] = rich
        sheets[mask(ws.title)] = cells
    wb.close()
    return sheets


def _rich_runs(ws, mask) -> Dict[str, Any]:
    """Cells written as rich text: each run's text, bold and colour (Highlight only what changed)."""
    from openpyxl.cell.rich_text import CellRichText
    out: Dict[str, Any] = {}
    for row in ws.iter_rows():
        for c in row:
            if isinstance(c.value, CellRichText):
                out[c.coordinate] = [[mask(str(getattr(r, "text", r))),
                                      bool(getattr(getattr(r, "font", None), "b", False)),
                                      _colour(getattr(getattr(r, "font", None), "color", None))]
                                     for r in c.value]
    return out


def docx_lines(path: str, mask) -> Dict[str, Any]:
    """A Word file's paragraphs in order (table cells as 'a | b | c' rows), and its comments."""
    from rstools import safexml
    from rstools.fsutil import check_office_file
    w = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
    check_office_file(path)
    with zipfile.ZipFile(path) as z:
        body = safexml.fromstring(z.read("word/document.xml")).find(f"{w}body")
    lines: List[str] = []

    def para(p) -> str:
        return "".join(t.text or "" for t in p.iter(f"{w}t"))
    for el in list(body) if body is not None else []:
        if el.tag == f"{w}p":
            lines.append(mask(para(el)))
        elif el.tag == f"{w}tbl":
            for tr in el.iter(f"{w}tr"):
                lines.append(" | ".join(mask(" ".join(para(p) for p in tc.iter(f"{w}p"))) for tc in tr.iter(f"{w}tc")))
    return {"(text)": lines}


def pdf_pages(path: str, mask) -> Dict[str, Any]:
    from pypdf import PdfReader
    r = PdfReader(path)
    return {f"page {i + 1}": [mask(x) for x in (p.extract_text() or "").splitlines()] for i, p in enumerate(r.pages)}


def text_lines(path: str, mask) -> Dict[str, Any]:
    opener = gzip.open if path.endswith(".gz") else open
    with opener(path, "rt", encoding="utf-8", errors="replace") as f:       # type: ignore[operator]
        return {"(text)": [mask(x.rstrip("\n")) for x in f]}


def read_output(path: str, mask) -> Dict[str, Any]:
    ext = path.lower().rsplit(".", 1)[-1]
    try:
        if ext in ("xlsx", "xlsm"):
            return xlsx_cells(path, mask)
        if ext == "docx":
            return docx_lines(path, mask)
        if ext == "pdf":
            return pdf_pages(path, mask)
        if ext in ("csv", "txt", "json", "gz"):
            return text_lines(path, mask)
    except Exception as exc:                # noqa: BLE001 - a file the check cannot read is itself a finding
        return {"(unreadable)": [f"{type(exc).__name__}: {exc}"]}
    return {"(bytes)": [os.path.getsize(path)]}


def fingerprint(path: str, mask) -> str:
    """A short fingerprint of what an output holds (read_output, masked), the same on any PC for the same content."""
    if path.lower().endswith(".pdf"):
        # each page's text squeezed (no spaces or line breaks) before it is masked: where a line breaks depends on
        # how long the paths it names are, which differs from PC to PC
        squeezed = getattr(mask, "squeezed", None) or (lambda text: squeeze(mask(text)))
        pages = read_output(path, lambda text: text)
        got: Any = {k: squeezed(squeeze("".join(v))) if k.startswith("page ") else v for k, v in pages.items()}
    else:
        got = read_output(path, mask)
    data = json.dumps(got, sort_keys=True, ensure_ascii=True, default=str)
    return hashlib.sha256(data.encode("ascii")).hexdigest()[:16]
