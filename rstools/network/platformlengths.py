"""The platform lengths a Sectional Appendix gives (26 Dec 2026, the owner's choice), for the platforms the Timetable
Planning Rules kept have none for: Kent, Sussex & Wessex's tables of 'Station, Platform, Length (cars), Length
(metres)', which are real text, unlike its scanned Table A pages.

They are measured from the top of one ramp to the top of the other, so the length a train can use is a little less.
What is read is kept with the rest of the book in the planner's settings folder (rstools.network.appendix), never
shipped, and the STP macro workbook is not given it. A book added before these were read has them read from its PDF
the first time they are wanted, while the PDF is still where it was."""
from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Sequence, Tuple

from rstools import limits

LENGTHS = "lengths"                                     # a book's: {station: {platform: metres}}
_HEAD = "Length (metres)"
_PLATFORM = re.compile(r"^Platform ([0-9]{1,2}[A-Z]?|[A-Z])\b")
_METRES = re.compile(r"^(\d{2,3}(?:\.\d+)?)\s*m?$")
_LINE = 4.0                                             # points: a row's words are this near each other in height


def read_lengths(path: str) -> Dict[str, Dict[str, float]]:
    """Every platform length in a book's tables, {station: {platform: metres}} (run it in a helper process). A
    platform with a length to each of several signals has the longest, as the Timetable Planning Rules give it."""
    import pypdfium2 as pdfium
    limits.check_pdf(path)
    out: Dict[str, Dict[str, float]] = {}
    pdf = pdfium.PdfDocument(path)
    try:
        for n in range(len(pdf)):
            page = pdf[n]
            try:
                text = page.get_textpage()
                try:
                    if _HEAD not in text.get_text_range():
                        continue
                    boxes = [text.get_rect(i) for i in range(text.count_rects())]
                    words = [(text.get_text_bounded(*box).strip(), box[0], (box[1] + box[3]) / 2) for box in boxes]
                finally:
                    text.close()
            finally:
                page.close()
            for station, plat, metres in table_rows(words):
                held = out.setdefault(station, {})
                held[plat] = max(held.get(plat, 0.0), metres)
    finally:
        pdf.close()
    return out


def table_rows(words: Sequence[Tuple[str, float, float]]) -> List[Tuple[str, str, float]]:
    """(station, platform, metres) of each row of one page's table, from its words as (text, left, height up the
    page). A row whose metres cannot be told is left out; a station's name is on its first row only."""
    head = next(((x, y) for t, x, y in words if t.startswith(_HEAD)), None)
    if head is None:
        return []
    rows: List[Tuple[str, str, float]] = []
    metres = [(float(m.group(1)), y) for t, x, y in words
              if (m := _METRES.match(t)) and x > head[0] - 20 and y < head[1]]
    names = [(t, x, y) for t, x, y in words if y < head[1] and not _PLATFORM.match(t)]
    station = ""
    for t, left, y in sorted((w for w in words if _PLATFORM.match(w[0]) and w[2] < head[1]), key=lambda w: -w[2]):
        own = " ".join(n for n, x, ny in sorted(names, key=lambda w: w[1]) if x < left - 20 and abs(ny - y) < _LINE)
        station = re.sub(r"\s+Continued$", "", own) or station
        near = min(metres, key=lambda m: abs(m[1] - y), default=None)
        found = _PLATFORM.match(t)
        if found and station and near is not None and abs(near[1] - y) < _LINE:
            rows.append((station, found.group(1), near[0]))
    return rows


@dataclass
class Held:
    """A station's platform lengths from the Sectional Appendix books added, and where they came from."""
    metres: Dict[str, float] = field(default_factory=dict)
    books: List[str] = field(default_factory=list)      # the PDFs' names
    unread: List[str] = field(default_factory=list)     # books that list the station, their lengths not read and the
    #                                                     PDF not where it was: to be added again


def held_for(station: str, where: Optional[str] = None) -> Held:
    """The platform lengths of `station` ('London Victoria', which the Appendix calls Victoria) in the books kept."""
    from rstools.trackmap.pdfmap import norm_place, place_variants

    from . import appendix
    out = Held()
    names = place_variants(station, at=False)
    for book in _with_lengths(appendix.load(where), where):
        if LENGTHS not in book:
            if any(norm_place(str(name)) in names for name in book.get("index") or {}):
                out.unread.append(os.path.basename(str(book.get("file", ""))))
            continue
        got: Dict[str, float] = {}
        for name, plats in book[LENGTHS].items():
            if norm_place(name) in names and isinstance(plats, dict):
                got.update({p: float(m) for p, m in plats.items() if isinstance(m, (int, float)) and m > 0})
        if got:
            out.metres = {**got, **out.metres}
            out.books.append(os.path.basename(str(book.get("file", ""))))
    return out


def _with_lengths(books: List[Dict[str, Any]], where: Optional[str]) -> List[Dict[str, Any]]:
    """The books, each one read before its lengths were given them from its PDF where that has not changed, and kept."""
    from rstools.isolate import run

    from . import appendix
    fresh: Dict[str, Dict[str, Any]] = {}
    for book in books:
        path = str(book.get("file", ""))
        if isinstance(book.get(LENGTHS), dict):
            continue
        book.pop(LENGTHS, None)
        try:
            stat = os.stat(path)
            if (stat.st_size, int(stat.st_mtime)) != (book.get("size"), book.get("mtime")):
                continue
            fresh[path] = book[LENGTHS] = run(read_lengths, path, name=os.path.basename(path))
        except (OSError, ValueError, RuntimeError):          # (gone, or not to be read now: said by the caller)
            continue
    if fresh:
        now = appendix.load(where)                           # (as it is by now: a book may have been added meanwhile)
        for book in now:
            if str(book.get("file", "")) in fresh and LENGTHS not in book:
                book[LENGTHS] = fresh[str(book["file"])]
        try:
            if now:
                appendix.save(now, where)
        except OSError:
            pass                                             # (read again next time)
    return books
