"""The rows of a settings table (fleet data, depots, corridors, berthing locations, track map names) without a
window: its columns, the checks before saving, and reading and writing the CSV. Settings (tpt_qt.settings_window) is
the window that edits them; rstools.trackmap.mapnames writes the track map names with it, without a window.

The rows are plain text. Before saving, a column that holds numbers is checked, and every value loses the
control characters a file cannot hold; a value is never turned into a formula (the CSVs are read as text)."""
from __future__ import annotations

import math
import os
from dataclasses import dataclass
from typing import Dict, List, Mapping, Sequence

Rows = List[Dict[str, str]]


@dataclass
class Column:
    name: str
    number: bool = False                # a number, 0 or more, or blank
    whole: bool = False                 # (a number) with no decimals: seats, vehicles, units
    needed: bool = False                # never blank


def shown_heading(name: str) -> str:
    """A list's column heading as the window shows it, in sentence case ('First Class Seated Capacity' -> 'First
    class seated capacity'); the file keeps its own."""
    first, sep, rest = name.partition(" ")
    return first + sep + " ".join(w if w.isupper() else w.lower() for w in rest.split(" "))


def clean(value) -> str:
    from rstools.fsutil import clean_cell
    return " ".join(str(clean_cell(str(value if value is not None else ""))).split())


def _number_problem(value: str, whole: bool) -> str:
    try:
        n = float(value)
    except ValueError:
        n = math.nan
    if not math.isfinite(n):
        return "is not a number"
    if n < 0:
        return "is less than 0"
    return "is not a whole number" if whole and not n.is_integer() else ""


def problems(columns: Sequence[Column], rows: Rows, keys: Sequence[str] = (),
             choices: Mapping[str, Sequence[str]] = {}) -> List[str]:
    """What stops the rows being saved (row numbers from 1, as the table shows them; a blank row is not saved, so it
    is passed over): a number column holding something else, a blank cell in a column that is needed, and two rows for
    the same thing (`keys`: the columns that say what a row is for), and a word a column does not take (`choices`:
    the words each such column takes, in any letter case)."""
    out = []
    seen: Dict[tuple, List[int]] = {}
    for i, r in enumerate(rows, start=1):
        values = {c.name: clean(r.get(c.name, "")) for c in columns}
        if not any(values.values()):
            continue
        for c in columns:
            v = values[c.name]
            if c.needed and not v:
                out.append(f"Row {i}: {c.name} is blank.")
            takes = choices.get(c.name, ())
            if v and takes and v.casefold() not in {t.casefold() for t in takes}:
                out.append(f"Row {i}, {c.name}: '{v}' is not one the app knows. Use {' or '.join(takes)}.")
            wrong = _number_problem(v, c.whole) if c.number and v else ""
            if wrong:
                out.append(f"Row {i}, {c.name}: '{v}' {wrong}.")
        key = tuple(values.get(k, "").casefold() for k in keys)
        if key and all(key):
            seen.setdefault(key, []).append(i)
    for same in seen.values():
        if len(same) > 1:
            what = ", ".join(clean(rows[same[0] - 1].get(k, "")) for k in keys)
            where = ", ".join(map(str, same[:-1])) + f" and {same[-1]}"
            out.append(f"{what} is in rows {where}. Keep one of them.")
    return out


def to_csv(columns: Sequence[Column], rows: Rows) -> str:
    """The rows as CSV text (every value cleaned, formula-like text guarded; blank rows left out)."""
    from rstools import csvfile
    names = [c.name for c in columns]
    kept = [v for v in ({n: clean(r.get(n, "")) for n in names} for r in rows) if any(v.values())]
    return csvfile.text(names, kept)


def header(path: str) -> List[str]:
    """A settings CSV's headings, read as its rows are (rstools.csvfile: size-limited, and in Windows' own encoding
    when Excel saved it so), so the user's own columns are kept when the list is saved again."""
    from rstools import csvfile
    try:
        return [h.strip() for h in csvfile.raw(path, what=os.path.basename(path))[0]]
    except OSError:
        return []


def write_csv(path: str, columns: Sequence[Column], rows: Rows) -> bool:
    """Save rows over the user's CSV (atomically, UTF-8 with a BOM so Excel shows it correctly)."""
    from rstools.fsutil import atomic_path
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with atomic_path(path) as tmp, open(tmp, "x", encoding="utf-8-sig", newline="") as fh:
            fh.write(to_csv(columns, rows))
        return True
    except OSError:
        return False
