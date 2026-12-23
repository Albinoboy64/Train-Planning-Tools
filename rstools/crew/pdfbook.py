"""Crew diagram compendiums given only as PDF (the GN/TL drivers' compendium): their walking times tables read
from the page, for the compendium's walking list (rstools.crew.compendium), when there is no Word copy.

A walking times table is found by its header line (Location, From, To, Mins): each later line with a number under
Mins is a walk, its cells the text under each heading (columns split halfway between the headings' middles). The
Location column names a place once: a location is the text in that column between two rules drawn across it (so
a name that wraps onto a second line is whole), and a row with none has the location of the row above it. A table
ends at the page's end or at the next heading line (bold, larger than the table's text). PDFium runs in a helper
process (rstools.isolate). Real compendiums stay on the planner's PC; the tests draw their own pages."""
from __future__ import annotations

import os
import re
from typing import Dict, List, Optional, Tuple

from rstools.plainerror import sentence

HEADINGS = ("location", "from", "to", "mins")


class PdfBookError(Exception):
    """A plain-words reason the PDF could not be read."""


def _centre(r) -> float:
    return (r.x0 + r.x1) / 2


def _num(text: str) -> str:
    m = re.match(r"\s*(\d+)\s*$", text or "")
    return m.group(1) if m else ""


def _header(line) -> Optional[List[Tuple[str, float]]]:
    """The heading names and their middles when a line is a walking table's header."""
    words = [(" ".join(r.text.split()).lower(), _centre(r)) for r in line if r.text.strip()]
    names = [w for w, _x in words]
    if names[:4] == list(HEADINGS):
        return words
    return None


def page_walks(runs, horizontal) -> List[Dict[str, str]]:
    """The walks of one page's tables (text runs, horizontal rules as (y, x0, x1))."""
    from rstools.timetable.pdfgrid import join_runs, lines_of
    lines = lines_of([r for r in runs if not r.deleted and r.text.strip()])
    out: List[Dict[str, str]] = []
    head: Optional[List[Tuple[str, float]]] = None
    size = 0.0
    rows: List[Tuple[float, Dict[str, str]]] = []
    loc_bits: List[Tuple[float, str]] = []
    split = 0.0

    def finish():
        if not rows:
            return
        cuts = sorted({round(y, 1) for y, x0, x1 in horizontal if x0 <= split - 5 and x1 >= split - 5})
        last = ""
        for y, row in rows:                             # (top first)
            below = max((c for c in cuts if c <= y), default=float("-inf"))
            above = min((c for c in cuts if c > y), default=float("inf"))
            name = " ".join(t for ty, t in sorted(loc_bits, key=lambda b: -b[0]) if below <= ty < above) or last
            last = name
            ends = [f"{name} {row[k]}".strip() if name else row[k] for k in ("from", "to")]
            out.append({"From": ends[0], "To": ends[1], "Minutes": row["mins"]})
        rows.clear()
        loc_bits.clear()
    for line in lines:
        got = _header(line)
        if got is not None:
            finish()
            head = got
            size = max(r.size for r in line)
            split = (head[0][1] + head[1][1]) / 2
            continue
        if head is None:
            continue
        if all(r.weight >= 600 for r in line) and max(r.size for r in line) > size + 0.5:
            finish()                                    # (a heading: the table has ended)
            head = None
            continue
        cells: Dict[str, list] = {}
        for r in sorted(line, key=lambda r: r.x0):
            col = min(head, key=lambda h: abs(h[1] - _centre(r)))[0]
            if _centre(r) < split:
                col = "location"
            cells.setdefault(col, []).append(r)
        y = sum((r.y0 + r.y1) / 2 for r in line) / len(line)
        text = {k: " ".join(join_runs(v).split()) for k, v in cells.items()}
        if text.get("location"):
            loc_bits.append((y, text["location"]))
        mins = _num(text.get("mins", ""))
        if mins and text.get("from") and text.get("to"):
            rows.append((y, {"from": text["from"], "to": text["to"], "mins": mins}))
    finish()
    return out


def _read_one(path: str, limit_values=None) -> List[Dict[str, str]]:
    """Every walking times table of a PDF, page by page (in the helper process)."""
    from rstools import limits
    limits.use(limit_values)                     # the same limits as the app (a helper process starts afresh)
    import pypdfium2 as pdfium

    from rstools.timetable.pdfgrid import not_a_pdf, segments, text_runs
    try:
        limits.check_pdf(path)
    except OSError as exc:
        raise PdfBookError(sentence(exc))
    try:
        pdf = pdfium.PdfDocument(path)
    except Exception as exc:
        raise PdfBookError(not_a_pdf(path)) from exc
    out: List[Dict[str, str]] = []
    try:
        limits.check_pages(len(pdf), path)
        for i in range(len(pdf)):
            page = pdf[i]
            horizontal, _v = segments(page, rects=True)
            out += page_walks(text_runs(page, horizontal), horizontal)
    except limits.TooLargeError as exc:
        raise PdfBookError(str(exc))
    except pdfium.PdfiumError as exc:
        raise PdfBookError("a page could not be read. It may be damaged: try saving or printing it to a new "
                           "PDF.") from exc
    finally:
        pdf.close()
    return out


def walks(path: str) -> List[Dict[str, str]]:
    """The walking times of a compendium given as PDF (read in a helper process)."""
    from rstools import limits
    from rstools.isolate import ReaderCrashed, run
    try:
        return run(_read_one, path, limits.current(), name=f"'{os.path.basename(path)}'")
    except ReaderCrashed as exc:
        raise PdfBookError(str(exc)) from None
