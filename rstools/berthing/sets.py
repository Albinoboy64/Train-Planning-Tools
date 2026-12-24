"""The locations a berthing chart starts from, for each operator, kept as a 'location set' the user can change.

SNGX starts from the app's built-in layout (layout.load_default); a set saved in the settings folder replaces its
sheets. TLGN has no built-in layout: its set is made in the app from an XML (Settings > Berthing locations > Make
from XML...), and until one is saved every TLGN chart is laid out from its own XML, as before.

A set is the chart's sheets in the layout's own form (layout.to_dict): each sheet's berths, capacities and notes;
a sheet made from an XML also has its 'TIPLOC <code>' line, and each berth the platform / road codes it stands for.
Saved as berth_set_<OPERATOR>.json in the settings folder (rstools.branding.settings_dir)."""
from __future__ import annotations

import copy
import datetime
import os
from typing import Dict, List, Optional

from . import auto
from .layout import Block, GridSheet, Layout, from_dict, load_default, to_dict
from .mapping import norm

FIELDS = ("Sheet", "Location", "Berth", "Capacity", "TIPLOC", "Codes")   # the rows in Settings > Berthing locations


def path(operator: str) -> str:
    from rstools.branding import settings_dir
    return os.path.join(settings_dir(), f"berth_set_{operator.upper()}.json")


def _clean(text) -> str:
    from rstools.fsutil import clean_cell
    return " ".join(str(clean_cell(str(text or ""))).split())[:200]


def _data(operator: str) -> Optional[dict]:
    from rstools import limits
    p = path(operator)
    from rstools.fsutil import loads_json
    try:
        if os.path.getsize(p) > limits.get("BERTH_SET_MAX_BYTES"):
            return None
        with open(p, encoding="utf-8") as fh:
            data = loads_json(fh.read())
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) and isinstance(data.get("sheets"), list) else None


def stored_sheets(operator: str) -> Optional[list]:
    """The sheets of the operator's saved set; None when there is none (or it cannot be read)."""
    data = _data(operator)
    if data is None:
        return None
    try:
        return from_dict({"sheets": data["sheets"]}).sheets
    except (KeyError, TypeError, ValueError, IndexError, AttributeError):
        return None


def unreadable(operator: str) -> bool:
    """Whether the operator has a saved set that cannot be used: damaged, too large or not one the app wrote."""
    return os.path.exists(path(operator)) and stored_sheets(operator) is None


def unread(operator: str) -> List[str]:
    """What a run that starts from the operator's locations says when the saved ones could not be read (in the window
    and the log only), else nothing."""
    op = operator.upper()
    if not unreadable(op):
        return []
    return [f"Your saved {op} locations could not be read, so this chart uses " +
            ("the app's built-in ones" if op == "SNGX" else "the locations in the XML")
            + ". Settings > Berthing locations says what to do."]


def unread_note(operator: str) -> List[str]:
    """What the chart's Notes say of it (5.0.36, the owner's words for SNGX)."""
    op = operator.upper()
    if not unreadable(op):
        return []
    return [f"Your saved {op} berthing locations could not be read, so " +
            ("the built-in ones were used." if op == "SNGX" else "they were not used.")]


def has_set(operator: str) -> bool:
    return stored_sheets(operator) is not None


def base_layout(operator: str) -> Layout:
    """The built-in layout (its cover, legend and sheets), with the operator's saved sheets in place of its own.
    For TLGN with no saved set, the built-in sheets are returned; the chart then makes its sheets from the XML."""
    layout = load_default()
    sheets = stored_sheets(operator)
    if sheets is not None:
        layout.sheets = sheets
        layout.path = f"your {operator.upper()} locations (Settings > Berthing locations)"
    return layout


def info(operator: str) -> dict:
    """What the Settings window says about a set: whether one is saved, where from, when, and its size."""
    data = _data(operator)
    if data is not None:
        sheets = stored_sheets(operator) or []
        return {"saved": True, "source": str(data.get("source", "")), "made": str(data.get("made", "")),
                "sheets": len(sheets), "berths": sum(len(s.blocks) for s in sheets if isinstance(s, GridSheet))}
    if operator.upper() == "SNGX":
        layout = load_default()
        return {"saved": False, "source": "the app's built-in layout", "made": "", "sheets": len(layout.sheets),
                "berths": sum(len(s.blocks) for s in layout.sheets if isinstance(s, GridSheet))}
    return {"saved": False, "source": "", "made": "", "sheets": 0, "berths": 0}


def save(operator: str, sheets: list, source: str = "") -> bool:
    """Save the operator's set (atomically); False if the settings folder cannot be written."""
    from rstools.fsutil import write_json
    data = to_dict(Layout("", "Cover", [], list(sheets)))
    return write_json(path(operator), {"operator": operator.upper(), "source": _clean(source),
                                       "made": datetime.date.today().isoformat(), "sheets": data["sheets"]})


def reset(operator: str) -> None:
    """Forget the saved set: SNGX goes back to the built-in layout, TLGN to a layout made from each XML."""
    try:
        os.remove(path(operator))
    except FileNotFoundError:
        pass


# ------------------------------------------------------------------ the Settings page's words (both windows)
RESET_TIP = ("Forget your saved locations: SNGX goes back to the app's built-in list, TLGN to taking its locations "
             "from each XML.")


EDITED = "edited in Settings"                         # a set's source when it was saved from the Settings page


def _shown_date(text: str) -> str:
    """'2026-12-23' -> '23/12/2026' (anything else as it is)."""
    parts = str(text)[:10].split("-")
    return "/".join(reversed(parts)) if len(parts) == 3 and all(p.isdecimal() for p in parts) else str(text)


def describe(operator: str) -> str:
    """The line above the table: whose locations are shown and how many."""
    from rstools.naming import plain_file_name, plural
    op = operator.upper()
    if unreadable(op):
        return (f"Your saved {op} locations could not be read, so " +
                ("the app's built-in ones are shown" if op == "SNGX" else "none are shown") + " and used. To get yours "
                "back, restore them from a backup (Settings > General). Save replaces the saved file with what is "
                "shown here.")
    i = info(op)
    counts = f"{plural(i['sheets'], 'sheet')}, {plural(i['berths'], 'berth')}"
    if i["saved"]:
        came = ("changed in Settings" if i["source"] in (EDITED, "")
                else f"from {plain_file_name(i['source'])}") + (f" on {_shown_date(i['made'])}" if i["made"] else "")
        return (f"Your {op} locations: {counts}, {came}. Every {op} "
                "chart starts from these; 'Locations on this chart...' leaves some out or adds others.")
    if op == "SNGX":
        return f"The app's built-in SNGX locations: {counts}. Change them here and Save to keep your own."
    return ("TLGN has no location set yet, so each TLGN chart takes its locations from its XML. Press "
            "'Make from XML...' to make the set from a TLGN XML, check it, then Save.")


def reset_question(operator: str) -> str:
    op = operator.upper()
    return f"Forget your {op} locations? " + ("SNGX charts go back to the app's built-in locations." if op == "SNGX"
                                             else "TLGN charts take their locations from each XML again.")


def rows_from_sheets(sheets: list) -> List[Dict[str, str]]:
    """The table's rows for the location sheets made from an XML (engine.make_location_set)."""
    out: List[Dict[str, str]] = []
    for sh in sheets:
        for b in sh.blocks:
            where = sh.sections[b.section] if len(sh.sections) > 1 and 0 <= b.section < len(sh.sections) else ""
            out.append({"Sheet": sh.name, "Location": where, "Berth": b.label, "Capacity": b.capacity,
                        "TIPLOC": auto.berth_tiploc(sh, b), "Codes": b.codes})
    return out


def made_text(found: int, source: str) -> str:
    from rstools.naming import plural
    return (f"{plural(found, 'location')} found in {source}. Add capacities, rename or remove rows as needed, then "
            "press Save.")


# ------------------------------------------------------------------ editing as rows
def rows(operator: str, builtin: bool = False) -> List[Dict[str, str]]:
    """The set as rows of Sheet / Berth / Capacity / TIPLOC / Codes: the saved set (unless `builtin`), else for
    SNGX the built-in layout (TIPLOCs and codes from the berth list), else none."""
    from .mapping import load as load_locations
    sheets = None if builtin else stored_sheets(operator)
    if sheets is None:
        sheets = load_default().sheets if operator.upper() == "SNGX" else []
    locations = load_locations()
    out = []
    for sh in sheets:
        if not isinstance(sh, GridSheet):
            continue
        made = _from_xml(sh)
        for b in sh.blocks:
            br = None if made else locations.berth(sh.name, b.label)
            codes = b.codes or ("" if made else ";".join(c for c in (br.codes if br else ()) if c != "*"))
            where = sh.sections[b.section] if len(sh.sections) > 1 and 0 <= b.section < len(sh.sections) else ""
            out.append({"Sheet": sh.name, "Location": where, "Berth": b.label, "Capacity": b.capacity,
                        "TIPLOC": auto.berth_tiploc(sh, b) if made else (br.tiploc if br else ""), "Codes": codes})
    return out


def problems(table: List[Dict[str, str]]) -> List[str]:
    """What stops edited rows being saved (row numbers from 1, as the table shows them): a row with no sheet or no
    berth has no place on the chart (sheets_from_rows would leave it out). Blank rows are passed over."""
    out = []
    for i, r in enumerate(table, start=1):
        if any(_clean(r.get(f, "")) for f in FIELDS):
            out += [f"Row {i}: {f} is blank." for f in ("Sheet", "Berth") if not _clean(r.get(f, ""))]
    return out


def _from_xml(sheet) -> bool:
    """A sheet made from an XML: its berths carry their own TIPLOCs (not the berth list)."""
    return bool(auto.sheet_tiplocs(sheet) or any(b.tiploc for b in getattr(sheet, "blocks", [])))


def sheets_from_rows(operator: str, table: List[Dict[str, str]]) -> list:
    """The sheets for edited rows, in the rows' order. A berth that was there before keeps its notes; the
    Location column gives each siding location on a sheet (its banner), in order. A sheet made from an XML (all
    TLGN sheets, and any new sheet) keeps each berth's TIPLOC and gets 'TIPLOC' lines, so its berths are found
    without the berth list. Depot sheets of the layout (SNGX) are kept as they are."""
    before = stored_sheets(operator)
    if before is None:
        before = load_default().sheets if operator.upper() == "SNGX" else []
    old_sheets = {norm(s.name): s for s in before}
    out: list = []
    by_name: Dict[str, GridSheet] = {}
    for r in table:
        name, label = _clean(r.get("Sheet", ""))[:31], _clean(r.get("Berth", ""))
        if not name or not label:
            continue
        old_sheet = old_sheets.get(norm(name))
        sh = by_name.get(norm(name))
        if sh is None:
            if isinstance(old_sheet, GridSheet):
                sh = copy.deepcopy(old_sheet)
                sh.name, sh.blocks, sh.sections = name, [], []
            else:
                sh = GridSheet(name, corner=("Siding", "Capacity"))
            sh.preface = [(a, b) for a, b in sh.preface if not auto._TIPLOC.match(a)]
            by_name[norm(name)] = sh
            out.append(sh)
        where = _clean(r.get("Location", "")) or (sh.sections[-1] if sh.sections else name)   # blank: as above
        if norm(where) not in [norm(x) for x in sh.sections]:
            sh.sections.append(where)
        section = [norm(x) for x in sh.sections].index(norm(where))
        was = next((b for b in getattr(old_sheet, "blocks", []) if norm(b.label) == norm(label)), None)
        blk = copy.deepcopy(was) if was is not None else Block(label)
        blk.label, blk.capacity, blk.section = label, _clean(r.get("Capacity", "")), section
        blk.codes = ";".join(c.strip().upper() for c in _clean(r.get("Codes", "")).replace(",", ";").split(";")
                             if c.strip())
        tip = _clean(r.get("TIPLOC", "")).upper()
        xml_sheet = operator.upper() != "SNGX" or not isinstance(old_sheet, GridSheet) or _from_xml(old_sheet)
        blk.tiploc = tip if xml_sheet else ""
        blk.units = {}
        sh.blocks.append(blk)
    for sh in out:                                         # the 'TIPLOC' lines: one per siding location
        if not any(b.tiploc for b in sh.blocks):
            continue
        if len(sh.sections) == 1:
            tip = next(b.tiploc for b in sh.blocks if b.tiploc)
            sh.preface.insert(0, (f"{auto.TIPLOC_LINE} {tip}", ""))
            continue
        lines = []
        for i, sec in enumerate(sh.sections):
            tip = next((b.tiploc for b in sh.blocks if b.section == i and b.tiploc), "")
            if tip:
                lines.append((f"{auto.TIPLOC_LINE} {tip} \u2013 {sec}", ""))
        sh.preface = lines + sh.preface
    for s in before:                                       # depot sheets are not edited here
        if not isinstance(s, GridSheet):
            out.append(s)
    return out


def save_rows(operator: str, table: List[Dict[str, str]], source: str = "") -> bool:
    """Save edited rows as the operator's set. For SNGX the TIPLOC and codes of each berth also go in the berth
    list (berth_locations.csv), which the built-in sheets are matched by."""
    sheets = sheets_from_rows(operator, table)
    ok = save(operator, sheets, source or EDITED)
    if ok and operator.upper() == "SNGX":
        ok = _save_berth_list([r for r in table if r.get("TIPLOC")])
    return ok


def _save_berth_list(table: List[Dict[str, str]]) -> bool:
    """The rows' TIPLOCs and codes into the user's berth list, replacing its rows for those berths."""
    from . import mapping
    src = mapping.ensure_user_copy()
    try:
        old = mapping._read(src)
    except OSError:
        old = []
    keys = {(norm(r["Sheet"]), norm(r["Berth"])) for r in table}
    kept = [r for r in old if (norm(r.get("Sheet", "")), norm(r.get("Berth", ""))) not in keys]
    new = [{"Sheet": _clean(r["Sheet"]), "Berth": _clean(r["Berth"]), "TIPLOC": _clean(r["TIPLOC"]).upper(),
            "Codes": _clean(r.get("Codes", "")) or "*", "Note": ""} for r in table]
    from rstools import csvfile
    return csvfile.write(mapping.user_path(), ["Sheet", "Berth", "TIPLOC", "Codes", "Note"], kept + new)
