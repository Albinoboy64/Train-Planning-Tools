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
from rstools.plainerror import because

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
    """Every row of the fixes list at `path` that reads correctly (a row that does not is skipped: problems)."""
    return _checked(path)[0]


def problems(path: str = "") -> Tuple[str, ...]:
    """Why each row of the fixes list at `path` (default: the user's own) was skipped, 'line 4: ...' (IMP-39: they
    were skipped without a word, so a fix typed wrongly seemed to do nothing)."""
    return _checked(path or user_path())[1]


def _checked(path: str) -> Tuple[Tuple[Fix, ...], Tuple[str, ...]]:
    try:
        st = os.stat(path)
        stamp = (st.st_mtime_ns, st.st_size)
    except OSError:
        return (), ()
    return _read(path, stamp)


def _problem(r: Dict[str, str]) -> str:
    """Why a row of the fixes list cannot be used ('' when it can)."""
    kind = r.get("Fix", "").strip().lower()
    if kind not in KINDS:
        return f"the Fix '{r.get('Fix', '').strip()}' is not one of {', '.join(KINDS)}"
    if not r.get("Book", "").strip() or not r.get("Page", "").strip():
        return "the Book and Page columns are both needed"
    if kind == "exit" and not r.get("Name", "").strip():
        return "an exit needs the location its lines lead to in the Name column"
    try:
        _points(r.get("Points", ""), 1 if kind == "exit" else 2)
    except ValueError:
        least = "one point" if kind == "exit" else "two points"
        return (f"the Points '{r.get('Points', '').strip()}' are not {least} or more (x y pairs, at most "
                f"{MAX_POINTS})")
    return ""


@functools.lru_cache(maxsize=8)
def _read(path: str, _stamp: Tuple[int, int]) -> Tuple[Tuple[Fix, ...], Tuple[str, ...]]:
    from rstools import csvfile
    try:
        _cols, rows = csvfile.read(path, what="track map fixes")
    except OSError as exc:
        return (), (f"it could not be read ({because(exc)})",)
    out, bad = [], []
    for line, r in enumerate(rows, start=2):                  # (line 1: the headings)
        if not any(str(v).strip() for v in r.values()):
            continue                                         # a blank row: nothing to say
        why = _problem(r)
        if why:
            bad.append(f"line {line}: {why}")
            continue
        kind = r.get("Fix", "").strip().lower()
        out.append(Fix(r.get("Book", "").strip().lower(), " ".join(r.get("Page", "").split()).casefold(), kind,
                       _points(r.get("Points", ""), 1 if kind == "exit" else 2), r.get("What was wrong", ""),
                       r.get("Name", "").strip()))
    return tuple(out), tuple(bad)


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
