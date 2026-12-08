"""The rows of a settings table (fleet data, depots, corridors, berthing locations, track map names) without a
window: its columns, the checks before saving, and reading and writing the CSV. Settings (tpt_qt.settings_window) is
the window that edits them; rstools.trackmap.mapnames writes the track map names with it, without a window.

The rows are plain text. Before saving, a column that holds numbers is checked, and every value loses the
control characters a file cannot hold; a value is never turned into a formula (the CSVs are read as text)."""
from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Dict, List, Sequence

Rows = List[Dict[str, str]]


@dataclass
class Column:
    name: str
    width: int = 120                    # pixels at normal text size
    number: bool = False                # a whole or decimal number, or blank


def clean(value) -> str:
    from rstools.fsutil import clean_cell
    return " ".join(str(clean_cell(str(value if value is not None else ""))).split())


def problems(columns: Sequence[Column], rows: Rows) -> List[str]:
    """What stops the rows being saved: a number column holding something else (row numbers from 1)."""
    out = []
    for i, r in enumerate(rows, start=1):
        for c in columns:
            v = clean(r.get(c.name, ""))
            if c.number and v:
                try:
                    float(v)
                except ValueError:
                    out.append(f"Row {i}, {c.name}: '{v}' is not a number.")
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
