"""The Stock Tools tab's checks before a run (no window code): each says what is wrong in the words the window
shows, or '' when the run can go ahead. The window shows these messages as they are, and puts the cursor in the box
each is about (Problem.box). The output folder is checked by rstools.fsutil.check_output_folder (it may ask a
question) after the task's own checks."""
from __future__ import annotations

import os
from typing import List, Sequence, Tuple

from rstools.fsutil import no_file, same_file

from .compare import CATEGORY_LABELS
from .loader import SUPPORTED_EXT
from .options import Options
from .stock_specs import BERTH_MODES, LAYOUT_ROW, OTHER_ROW, OWN_TABS, period_rows


class Problem(str):
    """A check's words (a str, so it reads and compares as one), and `box`: the box it is about, for the window to
    put the cursor in. Boxes: 'original', 'updated', 'util', 'berth:<n>' (the task's nth file box), 'days',
    'categories', 'station', 'platforms', 'sheets', 'cover_dates' ('' for none)."""
    box: str = ""


def _at(box: str, words: str) -> Problem:
    problem = Problem(words)
    problem.box = box
    return problem


def box_of(problem: str) -> str:
    """The box a check's words are about ('' for plain words)."""
    return getattr(problem, "box", "")


def compare(o: Options) -> str:
    """A CWN comparison or a new round: both files chosen and there (the output folder is checked next, with
    rstools.fsutil.check_output_folder, then compare_options)."""
    if not o.original or not o.updated:
        return _at("original" if not o.original else "updated",
                   "Choose the earlier comparison CWN and the updated CWN." if o.mode == "cumulative"
                   else "Choose the original and the updated CWN.")
    for box, p in (("original", o.original), ("updated", o.updated)):
        if not os.path.isfile(p):
            return _at(box, no_file(p))
    if same_file(o.original, o.updated):
        return _at("updated", twice(o.updated, "the original" if o.mode != "cumulative" else "the earlier comparison",
                                    "the updated CWN"))
    return ""


def twice(path: str, one: str, other: str) -> str:
    """What is said of one file chosen as two things that cannot be the same file."""
    return f"{os.path.basename(path)} is chosen as both {one} and {other}.\nChoose a different file for one of them."


def _in_two_boxes(o: Options, files: Sequence[str], labels: Sequence[str]) -> str:
    """The same file in two of a berthing task's boxes. Not the shared list of other operators' files (it may hold one
    of the task's own), nor the two timetables of the trains-at list (one plan compared on another date); a round of
    changes may share its LTP XML when only the STP changed, but not every XML."""
    from rstools.naming import first_lower
    if o.mode == "places":
        return ""
    boxes = [(i, label, [p.strip() for p in path.split(";") if p.strip()])
             for i, (path, label) in enumerate(zip(files, labels)) if OTHER_ROW.get(o.mode) != i]
    if o.mode == "berth_round":
        was, now = boxes[1][2], boxes[2][2]
        if len(was) == len(now) and all(any(same_file(a, b) for b in now) for a in was):
            return _at("berth:2", "The original and the updated Attune XMLs are the same, so there is nothing to add.\n"
                                  "Choose the updated timetable's.")
        return ""
    seen: List[Tuple[str, str]] = []
    for i, label, paths in boxes:
        name = first_lower(label.removesuffix(" (optional)"))
        for p in paths:
            other = next((n for n, q in seen if same_file(p, q)), "")
            if other == name:
                return _at(f"berth:{i}", f"{os.path.basename(p)} is chosen twice in one box.\nTake one of them out.")
            if other:
                return _at(f"berth:{i}", twice(p, f"the {other}", f"the {name}"))
            seen.append((name, p))
    return ""


def compare_options(o: Options, available_days: Sequence[int] = (), ticked_days: Sequence[int] = ()) -> str:
    """After the folder: at least one day ticked (of the days the CWNs cover) and one change type switched on."""
    if available_days and not set(ticked_days) & set(available_days):
        return _at("days", "Tick at least one day to check.")
    if not any(o.cat(k, "cwn") or o.cat(k, "report") for k in CATEGORY_LABELS):
        return _at("categories", "Every change type is switched off. Tick some under Changes to include.")
    return ""


def reorder(o: Options) -> str:
    if not o.original:
        return _at("util", "Choose the CWN first.")
    if not os.path.isfile(o.original):
        return _at("util", no_file(o.original))
    return ""


def batch(o: Options) -> str:
    from .batch import BatchError, check_folders
    try:
        check_folders(o.original, o.updated)
    except BatchError as exc:
        return _at("updated" if o.original and os.path.isdir(o.original) else "original", str(exc))
    return ""


def berthing_files(o: Options, files: Sequence[str]) -> List[str]:
    """The berthing task's boxes as used: a TLGN chart is laid out from the XML, so its layout box is left out, and
    so are the boxes the periods' layout does not use."""
    files = list(files)
    if o.mode == "cwn_periods":
        used = period_rows(o.cwn_tools.get("layout"))
        files = [f if i in used else "" for i, f in enumerate(files)]
    if o.mode in LAYOUT_ROW and o.berth_operator != "SNGX":
        files[LAYOUT_ROW[o.mode]] = ""
    return files


def _other_kind(kind: str, path: str) -> str:
    """The files a box takes, in words, when `path` is of another kind by its extension ('' when it is not)."""
    from .stock_drop import BOX_TYPES
    ext = os.path.splitext(path)[1].lower()
    if kind == "xlsx":                       # (an older Excel file is told apart by its reader)
        return "" if ext in SUPPORTED_EXT else "an Excel file (.xlsx or .xlsm)"
    if ext in BOX_TYPES[kind]:
        return ""
    return {"xml": "an Attune XML (.xml)", "vpt": "a VPT (.vpt)"}.get(
        kind, "an Attune XML (.xml), a VPT (.vpt), a CIF (.cif, .mca) or an F3 print (.pdf, .docx)")


def berthing(o: Options, files: Sequence[str]) -> str:
    """Every box a berthing task needs is filled, and each file in it (';' between several) is there."""
    labels = [lab.rstrip(":") for lab, _k in BERTH_MODES[o.mode][1]]
    for i, (path, label, (_l, kind)) in enumerate(zip(files, labels, BERTH_MODES[o.mode][1])):
        if not path and not label.endswith("(optional)"):
            from rstools.naming import first_lower
            return _at(f"berth:{i}", f"Choose the {first_lower(label)}.")
        for one in (p.strip() for p in path.split(";") if p.strip()):
            if not os.path.isfile(one):
                return _at(f"berth:{i}", no_file(one))
            if (takes := _other_kind(kind, one)):
                return _at(f"berth:{i}", f"This file cannot go in the box '{label.removesuffix(' (optional)')}':\n"
                                         f"{one}\nIt takes {takes}.")
    if o.mode == "berth_blank" and not files[0] and o.berth_dates:
        from cwn_compare.stock_state import cover_dates
        try:
            cover_dates(o.berth_dates)
        except ValueError as exc:
            return _at("cover_dates", str(exc))
    if o.mode == "berth_dated":
        from cwn_compare.stock_state import period_dates
        try:
            period_dates(o.berth_period)
        except ValueError as exc:
            return _at("period", str(exc))
    if o.mode == "places":
        from cwn_compare.stock_state import places_state
        from rstools.livefeed import account
        from rstools.timetable.choices import places_problem
        state = places_state(o.places, files)
        problem, where = places_problem(state, bool(account.hsp_key()) if state["pl_real"] in ("hsp", "both")
                                        else True)
        if problem:
            return _at({"files": "berth:0", "compare": "berth:1"}.get(where, f"pl_{where}"), problem)
    if o.mode == "cwn_periods" and o.cwn_tools.get("layout") == OWN_TABS:
        if not files[2]:
            return _at("berth:2", "Choose the Attune XML the CWN was made from: its diagrams give the date splits.")
    elif o.mode == "cwn_periods":
        later = [p for p in files[1].split(";") if p.strip()]
        if not later and not files[2]:
            return _at("berth:1", "Choose the later periods' CWNs, or the Attune XML for its date splits.")
        if later and files[2]:
            return _at("berth:2", "Choose either the later periods' CWNs or the Attune XML, not both.")
        vpts = [p for p in files[3].split(";") if p.strip()]
        if later and o.cwn_tools.get("all") and len(vpts) != 1 + len(later):
            return _at("berth:3", "To mark changes the CWN does not show, choose a VPT for each period, the first "
                                  "period's first.")
    return _in_two_boxes(o, files, labels)


def station_book(o: Options) -> Tuple[str, List[Tuple[str, str]]]:
    """(message, the stations to make books for as (station, platforms)): the XML, a station, platforms that
    read (before the XML is read, as on the command line) and a sheet ticked."""
    if not o.original.lower().endswith((".xml", ".vpt")) or not os.path.isfile(o.original):
        return _at("util", "Choose the Attune XML (.xml), or a VPT (.vpt)."), []
    from rstools.stationbook import StationBookError, parse_platforms, parse_station_list
    entries = parse_station_list(o.book_list)
    if o.book_station and (o.book_station, o.book_platforms) not in entries and entries:
        entries.append((o.book_station, o.book_platforms))      # chosen but not yet added to the list
    if not entries and not o.book_station:
        return _at("station", "Choose the station (or add several to the list)."), []
    for station, plats in entries or [(o.book_station, o.book_platforms)]:
        try:
            parse_platforms(plats)
        except StationBookError as exc:
            return _at("platforms", f"{station}: {exc}"), []
    if not o.book_days:
        return _at("sheets", "Tick at least one sheet (SX, SO or Su)."), []
    if o.book_compare:
        if not o.book_earlier:
            return _at("earlier", "Choose the earlier timetable's Attune XML, or untick Mark the changes since an "
                                  "earlier timetable."), []
        from rstools.bookchanges import check_file
        try:
            check_file(o.original, o.book_earlier)
        except StationBookError as exc:
            return _at("earlier", str(exc)), []
        if os.path.normcase(os.path.abspath(o.original)) == os.path.normcase(os.path.abspath(o.book_earlier)):
            return _at("earlier", "The earlier timetable is the same file as the book's. Choose the earlier one."), []
    return "", entries


def stations_known(o: Options, entries: Sequence[Tuple[str, str]], merge: Sequence[str]) -> str:
    """Before a run: a station the XML (with the other operators' files) does not have, when it has been read."""
    from rstools.stationbook import unknown_stations
    try:
        unknown = unknown_stations(o.original, [s for s, _p in entries] or [o.book_station], merge)
    except Exception:                       # (the run itself says what is wrong with a file)
        return ""
    if not unknown:
        return ""
    if len(unknown) == 1:
        return _at("station", f"'{unknown[0]}' is not a location in the XML. Check the name is spelt as the XML "
                              "spells it, or choose the XML that covers that station.")
    return _at("station", "These are not locations in the XML: " + ", ".join(unknown) + ". Check the names are "
                          "spelt as the XML spells them, or take them off the list.")


def merge_files(o: Options) -> List[str]:
    """Other operators' files to merge into a station book, as listed (';' between them)."""
    return [p.strip().strip('"') for p in o.book_merge.split(";") if p.strip()]
