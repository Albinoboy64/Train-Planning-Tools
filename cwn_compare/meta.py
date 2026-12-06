"""Hidden data sheet stored inside every comparison CWN.

It holds the parsed baseline (the updated CWN of the last comparison) and the
list of all highlighted changes, so that 'Add new comparisons to previously
generated comparison CWN' can carry earlier amendments forward in their
original colour.
"""
from __future__ import annotations

import base64
import json
import os
import zlib

META_SHEET = "_CWNCompareData"
MAGIC = "CWNCOMPARE-META"
VERSION = 2
CHUNK = 30000


def write_meta(wb, data: dict):
    if META_SHEET in wb.sheetnames:
        wb.remove(wb[META_SHEET])
    ws = wb.create_sheet(META_SHEET)
    blob = base64.b64encode(zlib.compress(json.dumps(data, separators=(",", ":")).encode("utf-8"), 9)).decode("ascii")
    ws.cell(row=1, column=1, value=MAGIC)
    ws.cell(row=2, column=1, value=VERSION)
    ws.cell(row=3, column=1, value=(len(blob) + CHUNK - 1) // CHUNK)
    for i in range(0, len(blob), CHUNK):
        ws.cell(row=4 + i // CHUNK, column=1, value=blob[i:i + CHUNK])
    ws.sheet_state = "veryHidden"


def is_comparison_output(path: str, quiet: bool = False) -> bool:
    """Cheap check (no workbook load) for the hidden data sheet. A file that is not a workbook of that kind (or is
    missing) is not one; a file that cannot be opened (open in Excel, or refused by the size guards) raises
    LoadError saying so, rather than being taken for an ordinary CWN - unless `quiet` (sorting dropped files)."""
    import zipfile          # (here, not at the top: the window imports this module as it opens, about 50 ms)
    from rstools.fsutil import long_path, zip_read
    try:
        with zipfile.ZipFile(long_path(path)) as z:
            return META_SHEET.encode() in zip_read(z, "xl/workbook.xml")    # size-checked before unpacking
    except (zipfile.BadZipFile, KeyError, FileNotFoundError, IsADirectoryError, ValueError):
        return False
    except PermissionError:
        if quiet:
            return False
        from .loader import LoadError
        raise LoadError(f"Cannot open '{os.path.basename(path)}' - it may be open in Excel. Close it and try again.")
    except OSError as exc:
        if quiet:
            return False
        from .loader import LoadError
        raise LoadError(str(exc) if "not opened" in str(exc) else
                        f"Could not read '{os.path.basename(path)}' ({exc}).") from exc


def read_meta_file(path: str):
    """Read the hidden data straight from a file without loading every tab."""
    from rstools.fsutil import long_path
    path = long_path(path)              # files in very deep folders
    if not is_comparison_output(path):
        return None
    import openpyxl
    from rstools.fsutil import UnsafeFileError, check_office_file
    try:
        check_office_file(path)     # refuse a 'zip bomb' before unpacking
        wb = openpyxl.load_workbook(path, read_only=True)
    except UnsafeFileError as exc:  # the guard's own words, as a reader's error (never an 'Unexpected error')
        from .loader import LoadError
        raise LoadError(str(exc)) from exc
    except Exception:               # cannot be opened this way: read as an ordinary CWN, which says why
        return None
    try:
        ws = wb[META_SHEET]
        col = [r[0] for r in ws.iter_rows(min_col=1, max_col=1, values_only=True)]
        if not col or col[0] != MAGIC:
            return None
        blob = "".join(str(v or "") for v in col[3:3 + int(col[2] or 0)])
        from rstools import limits
        cap = limits.get("META_MAX_BYTES")
        d = zlib.decompressobj()
        raw = d.decompress(base64.b64decode(blob), cap + 1)     # never unpack more than the limit
        if len(raw) > cap or d.unconsumed_tail:
            return None
        return json.loads(raw.decode("utf-8"))
    except Exception:
        return None
    finally:
        wb.close()
