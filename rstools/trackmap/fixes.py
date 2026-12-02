"""Corrections to the track diagram books themselves: where a book's drawing is wrong or leaves something out (a line
drawn short of the line it carries on as, a join only a drawn break line shows), the fix is kept here as data, never
as a copy of any part of the drawing. Each row of map_fixes.csv names the book (a word in its PDF's name), the page
(its title as read, 'Kent 57'), the fix and its points, and says what was wrong.

Fixes: 'running' or 'siding' adds a line of that kind through the points; 'remove' takes out every track lying
wholly inside the box the points span. Applied as a kept map is loaded (pdfmap._load), so a new fix needs no book
read again."""
from __future__ import annotations

import functools
import os
from dataclasses import dataclass
from typing import Dict, List, Tuple

HERE = os.path.dirname(os.path.abspath(__file__))
FIXES = os.path.join(HERE, "map_fixes.csv")
COLUMNS = ("Book", "Page", "Fix", "Points", "What was wrong")
KINDS = ("running", "siding", "remove")
MAX_POINTS = 50

Point = Tuple[float, float]


@dataclass(frozen=True)
class Fix:
    book: str                       # a word in the book's PDF name, lower case ('kent')
    page: str                       # the page's title, folded ('kent 57')
    kind: str                       # running, siding or remove
    pts: Tuple[Point, ...]
    note: str


def _points(text: str) -> Tuple[Point, ...]:
    nums = [float(v) for v in text.replace(",", " ").split()]
    if len(nums) % 2 or not 4 <= len(nums) <= 2 * MAX_POINTS or any(not abs(v) < 1e5 for v in nums):
        raise ValueError(text)
    return tuple(zip(nums[0::2], nums[1::2]))


@functools.lru_cache(maxsize=4)
def all_fixes(path: str = FIXES) -> Tuple[Fix, ...]:
    """Every row of the fixes list that reads correctly (a row that does not is skipped)."""
    from rstools import csvfile
    try:
        _cols, rows = csvfile.read(path, what="track map fixes")
    except OSError:
        return ()
    out = []
    for r in rows:
        kind = r.get("Fix", "").strip().lower()
        book, page = r.get("Book", "").strip().lower(), " ".join(r.get("Page", "").split()).casefold()
        try:
            pts = _points(r.get("Points", ""))
        except ValueError:
            continue
        if kind in KINDS and book and page:
            out.append(Fix(book, page, kind, pts, r.get("What was wrong", "")))
    return tuple(out)


def for_book(source: str, path: str = FIXES) -> Dict[str, List[Fix]]:
    """The fixes for the book read from the PDF named `source`, by page title (folded)."""
    name = os.path.basename(source or "").lower()
    out: Dict[str, List[Fix]] = {}
    for f in all_fixes(path):
        if f.book in name:
            out.setdefault(f.page, []).append(f)
    return out


def apply(tracks: list, fixes: List[Fix], make) -> list:
    """The page's tracks (pdfmap.Track: kind, pts) with its fixes made; `make(kind, pts)` makes a track."""
    for f in fixes:
        if f.kind == "remove":
            x0, x1 = min(p[0] for p in f.pts), max(p[0] for p in f.pts)
            y0, y1 = min(p[1] for p in f.pts), max(p[1] for p in f.pts)
            tracks = [t for t in tracks if not all(x0 <= x <= x1 and y0 <= y <= y1 for x, y in t.pts)]
        else:
            tracks = tracks + [make(f.kind, list(f.pts))]
    return tracks
