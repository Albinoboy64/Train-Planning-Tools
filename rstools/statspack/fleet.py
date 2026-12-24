"""Fleet reference data (operator, capacities, units available, spare units, unit length).

None of this is in the XML or the TRENT print, so a default table (taken from the
DEC26 stats pack) ships with the app. Users can edit their own copy (fleet.csv in the
app's data folder, see branding.py) - the app creates it on first use and adds any new
classes / columns from later versions without touching the user's own values.
"""
from __future__ import annotations

import os
import re
from dataclasses import dataclass
from typing import Dict, List, Optional, Sequence, Tuple
from rstools.plainerror import because

HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_CSV = os.path.join(HERE, "fleet_default.csv")
COLUMNS = ["Class Name", "Operator", "Power Type", "Vehicles per Unit", "First Class Seated Capacity",
           "Standard Class Seated Capacity", "Standing Capacity", "Total Capacity (excl. First Class)",
           "Units Available", "Spare Units", "Unit Length (metres)", "GTR Brand"]
# GTR Brand (IMP-31): Southern, Gatwick Express, Thameslink or Great Northern, for the track map's colours (the
# Operator column holds the TOC code, SNGX or TLGN, which covers two brands each)
TEXT_COLUMNS = ("Class Name", "Operator", "Power Type", "GTR Brand")


def user_fleet_path() -> str:
    from rstools.branding import settings_dir
    return os.path.join(settings_dir(), "fleet.csv")


@dataclass
class FleetInfo:
    cls: str
    operator: str
    power: str
    cars: Optional[int]
    first: Optional[int]
    standard: Optional[int]
    standing: Optional[int]
    total: Optional[int]
    available: Optional[int]
    spare: Optional[int]
    length: Optional[float]
    brand: str = ""                     # GTR Brand ('' when not given)


def _int(v) -> Optional[int]:
    try:
        return int(float(str(v).strip()))
    except (TypeError, ValueError):
        return None


def _float(v) -> Optional[float]:
    try:
        return float(str(v).strip())
    except (TypeError, ValueError):
        return None


def _read_csv(path: str) -> Tuple[List[str], List[Dict[str, str]]]:
    """Header and rows of a fleet CSV (UTF-8, or the Windows encoding Excel may save it in)."""
    from rstools import csvfile, limits
    try:
        return csvfile.read(path, what="fleet list")
    except limits.TooLargeError:
        return [], []


class FleetTable:
    def __init__(self, rows: List[FleetInfo], warning: str = ""):
        self.rows = rows
        self.warning = warning
        self._by = {r.cls: r for r in rows}

    def get(self, cls: str) -> Optional[FleetInfo]:
        return self._by.get(cls)

    def operator(self, cls: str) -> str:
        r = self._by.get(cls)
        return r.operator if r else ""

    def brands(self) -> Dict[str, str]:
        """Class name -> GTR Brand, for the classes that have one."""
        return {r.cls: r.brand for r in self.rows if r.brand}

    @classmethod
    def load(cls, path: Optional[str] = None) -> "FleetTable":
        """The fleet table, re-read only when the file has changed (e.g. after Settings > Fleet data)."""
        path = path or ensure_user_copy()
        try:
            st = os.stat(path)
            key = (path, st.st_mtime_ns, st.st_size)
        except OSError:
            key = None
        if key is not None and key in _LOADED:
            return _LOADED[key]
        table = cls._read(path)
        if key is not None:
            _LOADED.clear()
            _LOADED[key] = table
        return table

    @classmethod
    def _read(cls, path: str) -> "FleetTable":
        warning = ""
        try:
            hdr, recs = _read_csv(path)
        except (OSError, ValueError) as exc:          # ValueError: text no encoding reads (UnicodeError)
            hdr, recs = [], []
            warning = f"Your fleet data ({path}) could not be read ({because(exc)}); the built-in fleet data was used."
        if not warning and path != DEFAULT_CSV and ("Class Name" not in hdr
                                                    or not any(r.get("Class Name") for r in recs)):
            warning = (f"Your fleet data ({path}) has no 'Class Name' column or no classes (or is too large to "
                       "read), so the built-in fleet data was used. Check it in Settings > Fleet data.")
        if warning:
            _hdr, recs = _read_csv(DEFAULT_CSV)
        rows = []
        for rec in recs:
            name = rec.get("Class Name", "")
            if not name:
                continue
            rows.append(FleetInfo(name, rec.get("Operator", "").upper(), rec.get("Power Type", ""),
                                  _int(rec.get("Vehicles per Unit")), _int(rec.get("First Class Seated Capacity")),
                                  _int(rec.get("Standard Class Seated Capacity")), _int(rec.get("Standing Capacity")),
                                  _int(rec.get("Total Capacity (excl. First Class)")),
                                  _int(rec.get("Units Available")), _int(rec.get("Spare Units")),
                                  _float(rec.get("Unit Length (metres)")), rec.get("GTR Brand", "")))
        return cls(rows, warning)


_LOADED: Dict[tuple, "FleetTable"] = {}
_CHECKED: List[str] = []                   # user copies already brought up to date this session


def ensure_user_copy() -> str:
    """The editable fleet table, created or brought up to date from the built-in one (once per
    session). Falls back to the built-in table if the user's copy cannot be written."""
    path = user_fleet_path()
    if path in _CHECKED and os.path.exists(path):
        return path
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        _upgrade(path)
        _CHECKED.append(path)
    except OSError:
        return path if os.path.exists(path) else DEFAULT_CSV
    return path


# seats earlier versions shipped (first, standard, standing, total): a class's four are replaced by the built-in
# ones together, only while a user's copy still holds exactly these, never when the user entered their own.
# 379/0 was all zero placeholders; the rest are the DEC26 Stats Pack's, replaced in 4.35.12 by GTR's own booked
# capacities (the 2026-27 P08 passenger loading counts, the owner's choice)
_SEAT_COLS = ("First Class Seated Capacity", "Standard Class Seated Capacity", "Standing Capacity",
              "Total Capacity (excl. First Class)")
_DEC26_377_2 = ("24", "223", "145", "368")
_DEC26_377_6 = ("36", "262", "167", "429")
_DEC26_387 = ("22", "203", "148", "351")
_OLD_SEATS = {"379/0": ("0", "0", "0", "0"), "377/2": _DEC26_377_2, "4 377DQ": _DEC26_377_2,
              "377/6": _DEC26_377_6, "377/7": _DEC26_377_6, "5 377Q": _DEC26_377_6,
              "387/1": _DEC26_387, "387/2": _DEC26_387, "387/3": _DEC26_387, "4 387Q": _DEC26_387,
              "700/0": ("52", "427", "723", "1150"), "700/1": ("52", "666", "1103", "1769")}
# single values earlier versions shipped wrongly: replaced only while the user's copy still holds them
_OLD_VALUES = {("171/8", "Unit Length (metres)"): "94.48",
               ("3 377Q", "Power Type"): "D", ("4 377Q", "Power Type"): "D", ("5 377Q", "Power Type"): "D",
               ("4 377DQ", "Power Type"): "D", ("2 171Q", "Power Type"): "D"}     # (171Q: DMU like the 171s)
# classes earlier versions shipped but are no longer wanted: dropped while the user's row is still exactly
# as one version shipped it, kept if the user edited it. 377/1 (4.35.16-17): GTR diagrams them as 377/4s
_RETIRED: Dict[str, List[Dict[str, str]]] = {
    "701/5": [dict(zip(COLUMNS, ("701/5", "", "Unknown", "5", "0", "275", "360", "635", "27", "0", "")))],
    "377/1": [dict(zip(COLUMNS, ("377/1", "SNGX", "EMU", "4", "20", "223", "145", "368", units, "0", "80.77",
                                 "Southern"))) for units in ("", "64")]}

# fleets GTR does not diagram on their own: a unit of one is shown everywhere as the fleet it is diagrammed as
# (the owner, 2026-12-08). A 377/1 has a 377/4's seats and standing room, so no figure changes.
DIAGRAMMED_AS = {"377/1": "377/4"}


def diagrammed_as(fleet_name: str) -> str:
    """The fleet a unit of `fleet_name` is diagrammed as: '377/1' -> '377/4'; any other fleet as it is."""
    return DIAGRAMMED_AS.get(fleet_name.strip().upper(), fleet_name)


def formation_diagrammed(formation: str) -> str:
    """A formation as written ('377/1+377/4', '377/1 + 377/3') with each unit's fleet as it is diagrammed."""
    return re.sub(r"[^+\s]+", lambda m: diagrammed_as(m.group()), formation)


# classes withdrawn from service: every row of the class (its units and its 'nQ' rows) is removed from a user's
# copy once, edited or not. The removal is recorded in fleet_withdrawn.json, so a row the user adds back stays.
_WITHDRAWN = ("313", "455")


def _withdrawn_class(name: str) -> str:
    m = re.search(r"\b(\d{3})(?=[/A-Z]|$)", name.strip().upper())
    return m.group(1) if m and m.group(1) in _WITHDRAWN else ""


def _withdrawn_path(path: str) -> str:
    return os.path.join(os.path.dirname(path), "fleet_withdrawn.json")


def _done_withdrawn(path: str) -> List[str]:
    try:
        from rstools.fsutil import read_json
        data = read_json(_withdrawn_path(path))
    except (OSError, ValueError):
        return []
    return [str(x) for x in data] if isinstance(data, list) else []


def _is_retired(row: Dict[str, str], hdr: List[str]) -> bool:
    return any(all(str(row.get(c, "")).strip() == v for c, v in shipped.items() if c in hdr)
               for shipped in _RETIRED.get(row.get("Class Name", ""), []))


def _upgrade(path: str):
    """Add new classes and columns from the built-in table; fill cells the user left blank or
    'Unknown'; drop retired classes the user never edited. Values the user entered are never changed, and a
    built-in class the user removed stays removed (rstools.seenrows)."""
    from rstools import seenrows
    _dh, default = _read_csv(DEFAULT_CSV)
    built_in = [d["Class Name"] for d in default]
    if not os.path.exists(path):
        _write(path, default)
        from rstools.fsutil import write_json
        write_json(_withdrawn_path(path), list(_WITHDRAWN))
        seenrows.note(path, built_in)
        return
    hdr, user = _read_csv(path)
    if not hdr:
        return                                  # unreadable - leave it for the user to fix
    done = _done_withdrawn(path)
    todo = [c for c in _WITHDRAWN if c not in done]
    kept = [r for r in user if not _is_retired(r, hdr) and _withdrawn_class(r.get("Class Name", "")) not in todo]
    changed = len(kept) != len(user) or any(c not in hdr for c in COLUMNS)
    user = kept
    by_name = {r.get("Class Name", ""): r for r in user}
    seen = seenrows.read(path) if any(by_name) else set()     # (no class can be read in it: every one is added)
    for d in default:
        u = by_name.get(d["Class Name"])
        if u is None:
            if d["Class Name"] in seen:
                continue
            user.append(dict(d))
            changed = True
            continue
        old = _OLD_SEATS.get(d["Class Name"])
        if old and tuple(str(u.get(c, "")).strip() for c in _SEAT_COLS) == old:
            for c in _SEAT_COLS:
                u[c] = d[c]
            changed = True
        for (cls, col), was in _OLD_VALUES.items():
            if cls == d["Class Name"] and str(u.get(col, "")).strip() == was and d.get(col) != was:
                u[col] = d[col]
                changed = True
        for col in COLUMNS:
            # (a default that is itself "Unknown" fills nothing, so an unchanged copy is not rewritten)
            if d.get(col) and u.get(col, "") in ("", "Unknown") and u.get(col, "") != d[col]:
                u[col] = d[col]
                changed = True
    if changed:
        _write(path, user, [c for c in hdr if c and c not in COLUMNS])     # the user's own columns are kept
    seenrows.note(path, built_in)
    if todo:
        from rstools.fsutil import write_json
        write_json(_withdrawn_path(path), done + todo)


def _write(path: str, rows: List[Dict[str, str]], extra: Sequence[str] = ()):
    """Save the table: the app's columns, then any the user added (`extra`), kept as they are."""
    from rstools import csvfile
    from rstools.fsutil import atomic_path
    with atomic_path(path) as tmp, open(tmp, "x", newline="", encoding="utf-8-sig") as fh:
        fh.write(csvfile.text([*COLUMNS, *extra], rows))
