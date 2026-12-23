"""The Office of Rail and Road's estimates of station usage (Table 1410, 'Passenger entries and exits and
interchanges by station', from dataportal.orr.gov.uk, Open Government Licence): each station's entries and exits in
a year, for the network's station rings and cards. The planner downloads the table (CSV, OpenDocument or Excel) and
adds it; only the totals by TIPLOC are kept, in the settings folder. Columns are found by their headers: the station's
three-letter code (TLC or CRS) and the latest year's entries and exits."""
from __future__ import annotations

import csv
import io
import math
import os
import re
import zipfile
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

from rstools.plainerror import because
from rstools import limits

SOURCE = "Office of Rail and Road, Estimates of station usage (Open Government Licence v3.0)"
CODE_HEADERS = ("tlc", "crs", "crscode", "tlccode", "threelettercode", "stationcode")
HEAD_ROWS = 30                      # rows looked through for the headers, on each sheet
MOST_COLUMNS = 400                  # an OpenDocument row's repeated empty cells are cut off here


class UsageError(Exception):
    """Plain words for the planner: the station usage file could not be read."""


def _key(header) -> str:
    return re.sub(r"[^a-z0-9]", "", str(header or "").lower())


def _year(header: str) -> Tuple[int, str]:
    """A header's year, for choosing the latest: '2024-25' or '2425' or '2024/25' -> (2024, '2024-25')."""
    h = str(header)
    got = re.search(r"(20\d\d)\s*[-/_]\s*(\d\d)\b", h)
    if got:
        return int(got.group(1)), f"{got.group(1)}-{got.group(2)}"
    got = re.search(r"\b(\d\d)(\d\d)\b", h)
    if got and int(got.group(2)) == (int(got.group(1)) + 1) % 100:
        return 2000 + int(got.group(1)), f"20{got.group(1)}-{got.group(2)}"
    got = re.search(r"\b(20\d\d)\b", h)
    return (int(got.group(1)), got.group(1)) if got else (0, "")


def _columns(header: Sequence) -> Optional[Tuple[int, int, str]]:
    """(code column, entries and exits column, its year) of a header row; None when it is not the header."""
    keys = [_key(h) for h in header]
    code = next((i for i, k in enumerate(keys) if k in CODE_HEADERS), None)
    if code is None:
        return None
    best: Optional[Tuple[Tuple[int, int], int, str]] = None
    for i, (raw, k) in enumerate(zip(header, keys)):
        if "entries" in k and "exits" in k and "interchange" not in k and "change" not in k.replace("exits", ""):
            year, words = _year(str(raw))
            if best is None or (year, i) > best[0]:
                best = ((year, i), i, words)
    return (code, best[1], best[2]) if best is not None else None


def _number(value) -> Optional[float]:
    if isinstance(value, (int, float)):
        return float(value)
    text = str(value or "").replace(",", "").strip()
    try:
        return float(text) if text and text not in ("-", ":", "..") else None
    except ValueError:
        return None


def _csv_rows(path: str) -> List[List[List[str]]]:
    limits.check_size(path, "WEB_LAYER_MAX_BYTES", "Station usage file")
    with open(path, "rb") as fh:
        raw = fh.read()
    for enc in ("utf-8-sig", "cp1252"):
        try:
            return [list(csv.reader(io.StringIO(raw.decode(enc))))]
        except UnicodeDecodeError:
            continue
    raise UsageError("The station usage file's text could not be read.")


def _xlsx_rows(path: str) -> List[List[List]]:
    from rstools.fsutil import check_office_file
    check_office_file(path)
    import openpyxl
    book = openpyxl.load_workbook(path, read_only=True, data_only=True)
    try:
        return [[list(r) for r in ws.iter_rows(values_only=True)] for ws in book.worksheets]
    finally:
        book.close()


_TABLE = "{urn:oasis:names:tc:opendocument:xmlns:table:1.0}"
_OFFICE = "{urn:oasis:names:tc:opendocument:xmlns:office:1.0}"
_TEXT = "{urn:oasis:names:tc:opendocument:xmlns:text:1.0}"


def _ods_rows(path: str) -> List[List[List]]:
    """An OpenDocument spreadsheet's sheets as rows (its content.xml, read after the zip's checks)."""
    from rstools import safexml
    from rstools.fsutil import check_zip
    limits.check_size(path, "WEB_LAYER_MAX_BYTES", "Station usage file")
    sheets: List[List[List]] = []
    with zipfile.ZipFile(path) as z:
        check_zip(z)
        if "content.xml" not in z.namelist():
            raise UsageError("The station usage file is not an OpenDocument spreadsheet (it has no content).")
        with z.open("content.xml") as fh:
            rows: List[List] = []
            for _event, el in safexml.iterparse(fh, "content.xml", "ZIP_PART_LIMIT"):
                if el.tag == _TABLE + "table-row":
                    row: List = []
                    for cell in el:
                        if cell.tag not in (_TABLE + "table-cell", _TABLE + "covered-table-cell"):
                            continue
                        n = min(int(cell.get(_TABLE + "number-columns-repeated", "1") or 1), MOST_COLUMNS)
                        value = cell.get(_OFFICE + "value")
                        if value is None:
                            value = " ".join("".join(p.itertext()) for p in cell.iter(_TEXT + "p"))
                        row.extend([value] * n)
                        if len(row) >= MOST_COLUMNS:
                            break
                    while row and row[-1] in ("", None):
                        row.pop()
                    repeat = min(int(el.get(_TABLE + "number-rows-repeated", "1") or 1), 2 if not row else 50)
                    rows.extend([row] * repeat)
                    el.clear()
                elif el.tag == _TABLE + "table":
                    sheets.append(rows)
                    rows = []
                    el.clear()
    return sheets


def read(path: str) -> Tuple[Dict[str, float], str]:
    """(entries and exits by three-letter code, the year) from the latest year's column of the table's sheet."""
    tail = os.path.splitext(path)[1].lower()
    try:
        sheets = (_ods_rows(path) if tail == ".ods" else _xlsx_rows(path) if tail in (".xlsx", ".xlsm")
                  else _csv_rows(path))
    except (zipfile.BadZipFile, KeyError) as exc:
        raise UsageError(f"The station usage file could not be opened ({because(exc)}).") from None
    for rows in sheets:
        for n, header in enumerate(rows[:HEAD_ROWS]):
            cols = _columns(header)
            if cols is None:
                continue
            code_col, value_col, year = cols
            out: Dict[str, float] = {}
            for row in rows[n + 1:]:
                if len(row) <= max(code_col, value_col):
                    continue
                code = str(row[code_col] or "").strip().upper()
                value = _number(row[value_col])
                if re.fullmatch(r"[A-Z]{3}", code) and value is not None:
                    out[code] = value
            if out:
                return out, year
    raise UsageError("No table of station usage was found: it needs a station code (TLC or CRS) column and an "
                     "entries and exits column, as the Office of Rail and Road's Table 1410 has.")


def by_tiploc(found: Dict[str, float], crs_tiplocs: Dict[str, List[str]]) -> Dict[str, float]:
    """The usage by each TIPLOC of the station's code (rstools.statspack.loadings.crs_table)."""
    out: Dict[str, float] = {}
    for crs, n in found.items():
        for tip in crs_tiplocs.get(crs, ()):
            out[tip] = n
    return out


def path() -> str:
    from rstools.branding import settings_dir
    return os.path.join(settings_dir(), "station_usage.json")


def save(tips: Dict[str, float], year: str, source: str, where: str = "") -> bool:
    from rstools.fsutil import write_json
    return write_json(where or path(), {"year": year, "file": os.path.basename(source),
                                        "tiplocs": {k: round(v) for k, v in sorted(tips.items())}})


def load(where: str = "") -> Tuple[Dict[str, float], str]:
    """(usage by TIPLOC, its year) as kept on this PC; ({}, '') when none is."""
    from rstools.fsutil import read_json
    where = where or path()
    if not os.path.isfile(where):
        return {}, ""
    try:
        data = read_json(where, "WEB_LAYER_MAX_BYTES", "station usage file")
        return ({str(k): float(v) for k, v in data.get("tiplocs", {}).items() if isinstance(v, (int, float))},
                str(data.get("year", "")))
    except (OSError, ValueError, AttributeError):
        return {}, ""


def forget(where: str = "") -> None:
    try:
        os.remove(where or path())
    except FileNotFoundError:
        pass


def words(n: float, year: str) -> str:
    """'Entries and exits 2025-26: 12.3 million'."""
    when = f" {year}" if year else ""
    if n >= 1e6:
        amount = f"{n / 1e6:.1f} million"
    elif n >= 1e4:
        amount = f"{n / 1e3:,.0f} thousand"
    else:
        amount = f"{n:,.0f}"
    return f"Entries and exits{when}: {amount}"


def ring(n: float) -> float:
    """A station ring's radius in pixels (zoomed in) for its usage: 3 for a small station up to 8 for the busiest."""
    return 3.0 + max(0.0, min(5.0, (math.log10(max(n, 1.0)) - 4.5) * 2.0))


def summary(tips: Dict[str, float], found: Iterable, year: str) -> str:
    from rstools.naming import plural
    return (f"Station usage{(' ' + year) if year else ''}: {plural(len(list(found)), 'station')} read, "
            f"{plural(len(tips), 'timing point')} on the map's stations. Busier stations now have larger rings. "
            f"Source: {SOURCE}.")
