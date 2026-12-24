"""The rows of a settings table (fleet data, depots, corridors, berthing locations, track map names) without a
window: its columns, the checks before saving, and reading and writing the CSV. Settings (tpt_qt.settings_window) is
the window that edits them; rstools.trackmap.mapnames writes the track map names with it, without a window.

The rows are plain text. Before saving, a column that holds numbers is checked, and every value loses the
control characters a file cannot hold; a value is never turned into a formula (the CSVs are read as text)."""
from __future__ import annotations

import math
import os
from dataclasses import dataclass
from typing import Dict, List, Mapping, Optional, Sequence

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


class PasteError(ValueError):
    """Copied rows that do not fit the list, with the reason: nothing of them was put in."""


@dataclass
class Pasted:
    rows: Rows                          # the whole list, with what was pasted in it
    first: int                          # the first row pasted into (from 0)
    count: int                          # the rows pasted
    said: str


def copied_cells(text: str) -> List[List[str]]:
    """The cells of rows copied in Excel: a tab between cells, a line for each row. A cell with a line break or a tab
    in it comes in quotes, its own quotes doubled; any other quote is part of the cell's text."""
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    out: List[List[str]] = [[]]
    at = 0
    while at <= len(text):
        cell = _quoted(text, at)
        if cell is None:
            ends = [i for i in (text.find("\t", at), text.find("\n", at)) if i >= 0]
            end = min(ends, default=len(text))
            value = text[at:end]
        else:
            value, end = cell
        out[-1].append(clean(value))
        if text[end:end + 1] == "\n":
            out.append([])
        at = end + 1
    return [r for r in out if any(r)]                   # (Excel ends with a line break; a blank row is not saved)


def _quoted(text: str, at: int) -> Optional[tuple]:
    """The quoted cell that begins at `at` and where it ends; None when the quote is only part of the text."""
    if text[at:at + 1] != '"':
        return None
    close = at + 1
    while True:
        close = text.find('"', close)
        if close < 0:
            return None
        if text[close + 1:close + 2] != '"':
            break
        close += 2
    inside = text[at + 1:close]
    if text[close + 1:close + 2] not in ("", "\t", "\n") or not ("\n" in inside or "\t" in inside):
        return None
    return inside.replace('""', '"'), close + 1


def _is_headings(cells: Sequence[str], names: Sequence[str]) -> bool:
    """Whether the first row copied is the list's headings: every cell of it, or at least two and half of them."""
    filled = [c.casefold() for c in cells if c]
    own = {n.casefold() for n in names}
    known = sum(c in own for c in filled)
    return known > 0 and (known == len(filled) or known >= 2 and known * 2 >= len(filled))


def _heading_places(cells: Sequence[str], rows: Sequence[Sequence[str]], names: Sequence[str]) -> List[int]:
    """The list's column for each column copied (-1: nothing in it), by the headings copied."""
    known = {n.casefold(): i for i, n in enumerate(names)}
    places = []
    for c in range(max(map(len, [cells, *rows]))):
        heading = cells[c] if c < len(cells) else ""
        if not heading and not any(r[c] for r in rows if c < len(r)):
            places.append(-1)
            continue
        if not heading:
            raise PasteError(f"Column {c + 1} of the rows copied has no heading. Give it one of the list's own "
                             "headings, or copy the rows without it.")
        place = known.get(heading.casefold(), -1)
        if place < 0:
            raise PasteError(f"This list has no column called {heading}. Copy the rows without that column.")
        if place in places:
            raise PasteError(f"The rows copied have two columns called {heading}. Copy only one of them.")
        places.append(place)
    return places


def paste(names: Sequence[str], rows: Rows, text: str, row: Optional[int] = None, column: int = 0) -> Pasted:
    """The list's rows (`rows`, blank ones too) with those copied in Excel put in: new rows below `row` (the end of
    the list when None), or in place of it where it is blank, so nothing in the list is written over. The columns go
    by the headings when they were copied too, else in order from `column`. One cell alone goes into the cell
    selected. PasteError, with nothing put in, when the rows do not fit."""
    from rstools import limits
    if len(text) > limits.get("SETTINGS_CSV_MAX_BYTES"):
        raise PasteError(f"What was copied is {limits.over('SETTINGS_CSV_MAX_BYTES')}. Copy fewer rows.")
    cells = copied_cells(text)
    if not cells:
        raise PasteError("There is nothing to paste. Copy the rows in Excel first.")
    if len(cells) == 1 and len(cells[0]) == 1 and row is not None:
        changed = [dict(r) for r in rows]
        changed[row][names[column]] = cells[0][0]
        return Pasted(changed, row, 1, "1 cell pasted. Save to keep it.")
    if _is_headings(cells[0], names):
        places = _heading_places(cells[0], cells[1:], names)
        cells = cells[1:]
        if not cells:
            raise PasteError("Only the headings were copied. Copy the rows under them too.")
    else:
        wide = max(i + 1 for r in cells for i, v in enumerate(r) if v)
        room = len(names) - column
        if wide > room:
            raise PasteError(f"The rows copied have {wide} columns, and the list has {room} from "
                             f"{shown_heading(names[column])}, the column selected. "
                             + ("Select a cell in the column the first one belongs in, or copy the headings too, so "
                                "each column goes in its own place." if column else
                                "Copy only the columns the list has."))
        places = list(range(column, column + wide))
    most = limits.get("PASTE_MAX_ROWS")
    if len(cells) > most:
        raise PasteError(f"{len(cells):,} rows were copied, more than the {most:,} that can be pasted at once "
                         f"('{limits.label('PASTE_MAX_ROWS')}' in Settings > File limits). Copy fewer rows.")
    new = [{**dict.fromkeys(names, ""), **{names[p]: v for p, v in zip(places, r) if p >= 0}} for r in cells]
    first = len(rows) if row is None else row
    end = first
    while end < len(rows) and end - first < len(new) and not any(v.strip() for v in rows[end].values()):
        end += 1                                                             # (blank rows are filled)
    if row is not None and end == first:
        first = end = row + 1
    from rstools.naming import plural
    return Pasted([*rows[:first], *new, *rows[end:]], first, len(new),
                  f"{plural(len(new), 'row')} pasted. Save to keep {'it' if len(new) == 1 else 'them'}.")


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
