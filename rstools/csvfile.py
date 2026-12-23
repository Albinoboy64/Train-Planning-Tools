"""The settings CSVs kept in the data folder (fleet, depot, stabling, units, berth, map names and TIPLOC lists):
read and written the same way everywhere.

Reading: UTF-8 (with or without a byte order mark) or the Windows encoding Excel may save in; a row with more fields
than the heading keeps the fields that have a heading (a stray comma no longer stops the list being read), a short
row's missing fields are blank, and the size is checked against SETTINGS_CSV_MAX_BYTES.

Writing: the user opens these files in Excel from the app, and some hold text taken from an Attune XML or a print.
A value that Excel would run as a formula (starting '=', '+', '-', '@', a tab or a carriage return) is written with
a leading apostrophe, which Excel shows as text; numbers (such as -5) are left as they are. Reading takes the
apostrophe off again, so the app sees the value as it was."""
from __future__ import annotations

import csv
import io
import math
import os
from typing import Dict, Iterable, List, Sequence, Tuple

Row = Dict[str, str]
FORMULA_START = ("=", "+", "-", "@", "\t", "\r")


def _number(value: str) -> bool:
    try:
        return math.isfinite(float(value))
    except ValueError:
        return False


def guard(value) -> str:
    """The value as CSV text that Excel shows as text, never runs as a formula."""
    text = "" if value is None else str(value)
    if text.startswith(FORMULA_START) and not _number(text):
        return "'" + text
    return text


def unguard(value: str) -> str:
    """A value as read, without the apostrophe `guard` put in front of it."""
    if value.startswith("'") and value[1:2] and value[1:].startswith(FORMULA_START):
        return value[1:]
    return value


def rows_of(reader: Iterable[dict]) -> List[Row]:
    """A DictReader's rows (or raw()'s) with the headings and values stripped: surplus fields (no heading) are left
    out and missing ones are blank."""
    out = []
    for r in reader:
        out.append({k.strip(): unguard(v.strip()) if isinstance(v, str) else ""
                    for k, v in r.items() if isinstance(k, str) and k.strip()})
    return out


YES = ("yes", "y", "true", "1")              # a yes in a list's column (casefolded), such as Confirmed
ENCODINGS = ("utf-8-sig", "cp1252")          # UTF-8 (with or without a byte order mark), else what Excel saves


def raw(path: str, limit: str = "SETTINGS_CSV_MAX_BYTES", what: str = "settings list") -> Tuple[List[str], List[dict]]:
    """(headings as written, csv.DictReader rows as they are: surplus fields under None) of a CSV, in the first of
    ENCODINGS it reads in. The one reader of the settings CSVs (IMP-14). OSError (TooLargeError among them) for a
    file that is missing, too large, cannot be read or is not a CSV; ([], []) for one in neither encoding."""
    from rstools import limits
    limits.check_size(path, limit, what)
    for enc in ENCODINGS:
        try:
            with open(path, newline="", encoding=enc) as fh:
                reader = csv.DictReader(fh)
                rows = list(reader)
                return [h for h in (reader.fieldnames or []) if isinstance(h, str)], rows
        except UnicodeDecodeError:
            continue
        except csv.Error as exc:
            raise OSError(f"'{os.path.basename(path)}' is not a readable CSV") from exc
    return [], []


def read(path: str, limit: str = "SETTINGS_CSV_MAX_BYTES", what: str = "settings list") -> Tuple[List[str], List[Row]]:
    """(headings, rows) of a CSV, headings and values stripped and unguarded (rows_of). OSError (TooLargeError
    among them) for a file that is missing, too large or cannot be read; ([], []) for one in neither encoding."""
    headings, rows = raw(path, limit, what)
    return [h.strip() for h in headings], rows_of(rows)


def text(columns: Sequence[str], rows: Iterable[Row]) -> str:
    """The rows as CSV text (Windows line ends), every value guarded."""
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\r\n")
    w.writerow(columns)
    for r in rows:
        w.writerow([guard(r.get(c, "")) for c in columns])
    return buf.getvalue()


def write(path: str, columns: Sequence[str], rows: Iterable[Row]) -> bool:
    """Save the rows over `path` (atomically, UTF-8 with a byte order mark so Excel shows it correctly)."""
    from rstools.fsutil import atomic_path
    data = text(columns, rows)
    try:
        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
        with atomic_path(path) as tmp, open(tmp, "x", encoding="utf-8-sig", newline="") as fh:
            fh.write(data)
        return True
    except OSError:
        return False
