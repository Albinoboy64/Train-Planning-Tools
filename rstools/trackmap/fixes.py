"""Corrections to the track diagram books themselves: where a book's drawing is wrong or leaves something out (a line
drawn short of the line it carries on as, a join only a drawn break line shows), the fix is kept here as data, never
as a copy of any part of the drawing. Each row of map_fixes.csv names the book (a word in its PDF's name), the page
(its title as read, 'Kent 57'), the fix and its points, and says what was wrong.

Fixes: 'running' or 'siding' adds a line of that kind through the points; 'remove' takes out every track lying
wholly inside the box the points span; 'exit' says the lines leaving the page by the pointer at the point also lead
to the place in the Name column (a pointer naming one of two places of one name: Victoria's 'Battersea Pier Jn' is
the Eastern side's, the Central side's lines leave by 'Battersea Park'). Applied as a kept map is loaded
(pdfmap._load), so a new fix needs no book read again.

The built-in list ships in the app; a map_fixes.csv of the same columns in the app's data folder adds the user's own
rows to it (a fault found today is put right at once, without waiting for a release). Its rows are read when the file
changes, and the kept maps are loaded again with them."""
from __future__ import annotations

import functools
import os
from dataclasses import dataclass
from typing import Dict, List, Tuple

HERE = os.path.dirname(os.path.abspath(__file__))
FIXES = os.path.join(HERE, "map_fixes.csv")
COLUMNS = ("Book", "Page", "Fix", "Points", "What was wrong", "Name")
KINDS = ("running", "siding", "remove", "exit")
MAX_POINTS = 50

Point = Tuple[float, float]


@dataclass(frozen=True)
class Fix:
    book: str                       # a word in the book's PDF name, lower case ('kent')
    page: str                       # the page's title, folded ('kent 57')
    kind: str                       # running, siding or remove
    pts: Tuple[Point, ...]
    note: str
    name: str = ""                  # ('exit': the place its lines also lead to)


def _points(text: str, least: int = 2) -> Tuple[Point, ...]:
    nums = [float(v) for v in text.replace(",", " ").split()]
    if len(nums) % 2 or not 2 * least <= len(nums) <= 2 * MAX_POINTS or any(not abs(v) < 1e5 for v in nums):
        raise ValueError(text)
    return tuple(zip(nums[0::2], nums[1::2]))


def user_path() -> str:
    """The user's own fixes, in the app's data folder (added to the built-in list)."""
    from rstools.branding import settings_dir
    return os.path.join(settings_dir(), "map_fixes.csv")


def user_stamp() -> Tuple[str, int, int]:
    """Which user's fixes file is in use and when it last changed (none: zeros), so loaded maps follow an edit."""
    path = user_path()
    try:
        st = os.stat(path)
    except OSError:
        return path, 0, 0
    return path, st.st_mtime_ns, st.st_size


def all_fixes(path: str = FIXES) -> Tuple[Fix, ...]:
    """Every row of the fixes list at `path` that reads correctly (a row that does not is skipped)."""
    try:
        st = os.stat(path)
        stamp = (st.st_mtime_ns, st.st_size)
    except OSError:
        return ()
    return _read(path, stamp)


@functools.lru_cache(maxsize=8)
def _read(path: str, _stamp: Tuple[int, int]) -> Tuple[Fix, ...]:
    from rstools import csvfile
    try:
        _cols, rows = csvfile.read(path, what="track map fixes")
    except OSError:
        return ()
    out = []
    for r in rows:
        kind = r.get("Fix", "").strip().lower()
        book, page = r.get("Book", "").strip().lower(), " ".join(r.get("Page", "").split()).casefold()
        name = r.get("Name", "").strip()
        try:
            pts = _points(r.get("Points", ""), 1 if kind == "exit" else 2)
        except ValueError:
            continue
        if kind in KINDS and book and page and (name or kind != "exit"):
            out.append(Fix(book, page, kind, pts, r.get("What was wrong", ""), name))
    return tuple(out)


def for_book(source: str, path: str = "") -> Dict[str, List[Fix]]:
    """The fixes for the book read from the PDF named `source`, by page title (folded): the built-in list's and the
    user's own (or only those at `path`, when given)."""
    name = os.path.basename(source or "").lower()
    out: Dict[str, List[Fix]] = {}
    for f in all_fixes(path) if path else all_fixes(FIXES) + all_fixes(user_path()):
        if f.book in name:
            out.setdefault(f.page, []).append(f)
    return out


def apply(tracks: list, fixes: List[Fix], make) -> list:
    """The page's tracks (pdfmap.Track: kind, pts) with its fixes made; `make(kind, pts)` makes a track."""
    for f in fixes:
        if f.kind == "exit":
            continue                    # (exits: aliases)
        if f.kind == "remove":
            x0, x1 = min(p[0] for p in f.pts), max(p[0] for p in f.pts)
            y0, y1 = min(p[1] for p in f.pts), max(p[1] for p in f.pts)
            tracks = [t for t in tracks if not all(x0 <= x <= x1 and y0 <= y <= y1 for x, y in t.pts)]
        else:
            tracks = tracks + [make(f.kind, list(f.pts))]
    return tracks


def aliases(fixes: List[Fix]) -> List[Tuple[Point, str]]:
    """The page's exit fixes: (the pointer's place, the place its lines also lead to)."""
    return [(f.pts[0], f.name) for f in fixes if f.kind == "exit"]
