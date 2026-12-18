"""Where files dropped on the Stock Tools tab go (no window code): `route` says what to do with a drop, and the tab
(`stock_tab._on_drop`) does it."""
from __future__ import annotations

import os
from typing import List, NamedTuple, Optional, Sequence

from .loader import SUPPORTED_EXT
from .stock_specs import BERTH_MODES

BERTH_TYPES = (".xml", ".xlsx", ".xlsm", ".vpt", ".cif", ".mca", ".txt")    # XML, chart, other operators
NOT_UTIL = ("Drop a CWN (.xlsx, .xlsm, .xls, .xlsb, .xltx, .xltm) or an Attune XML (.xml).")


class Drop(NamedTuple):
    """What a drop does. `action`:
    'berth': the files go to the berthing boxes (`paths`: the files dropped);
    'book_merge': other operators' files for the station book (`paths`);
    'station' / 'reorder': `paths[0]` goes in the one-file box, with that task;
    'batch': folders to compare (`paths`);
    'reorder_file': `paths[0]` replaces the CWN whose variants are put in order;
    'cwns': CWNs for the comparison boxes (`paths`);
    'warn': nothing is taken; `message` says what to drop."""
    action: str
    paths: List[str]
    message: str = ""


def route(paths: Sequence[str], mode: str, section: Optional[str] = None, on_box: bool = False,
          on_util: bool = False) -> Drop:
    """`paths`: what was dropped; `mode`: the task chosen; `section`: 'compare', 'util' or 'berth' when dropped
    on that section's frame (else None); `on_box`: dropped on a file box (`on_util`: the one-file box)."""
    if section == "berth" or (section is None and mode in BERTH_MODES
                              and all(p.lower().endswith(BERTH_TYPES) for p in paths)):
        return Drop("berth", [p for p in paths if os.path.isfile(p)])
    if on_util and mode == "station":             # the book's own plan: an Attune XML, or a VPT (no stock column)
        own = [p for p in paths if os.path.isfile(p) and p.lower().endswith((".xml", ".vpt"))]
        if own:
            return Drop("station", own[:1])
    vpts = [p for p in paths if os.path.isfile(p) and (p.lower().endswith(".vpt") or (
        mode == "station" and p.lower().endswith((".pdf", ".docx", ".docm"))))]
    if vpts:                                      # VPTs (and F3 prints): other operators' trains for the book
        return Drop("book_merge", vpts)
    folders = [p for p in paths if os.path.isdir(p)]
    xmls = [p for p in paths if os.path.isfile(p) and p.lower().endswith(".xml")]
    files = [p for p in paths if os.path.isfile(p) and os.path.splitext(p)[1].lower() in SUPPORTED_EXT]
    if section is None and not on_box and xmls and not folders and len(xmls) + len(files) == len(paths) \
            and any(p.lower().endswith(CHARTS) for p in files):
        return Drop("berth", xmls + files)       # XMLs with a chart: a berthing chart (a round, or one laid out)
    if section is None and mode in BERTH_MODES and not xmls and not files and not folders:
        return Drop("warn", [], BERTH_NOTHING)
    if section == "util" or on_util or (section is None and xmls and not files and not folders):
        if xmls:                                  # an Attune XML: the station working book
            return Drop("station", xmls[:1])
        if files:                                 # a CWN (or a comparison CWN): its day variants in order
            return Drop("reorder", files[:1])
        return Drop("warn", [], NOT_UTIL)
    if folders:                                   # folders: compare two folders of CWNs
        return Drop("batch", folders)
    if not files:
        return Drop("warn", [], "Drop Excel CWN files (.xlsx, .xlsm, .xls, .xlsb, .xltx, .xltm)"
                    + (" or an Attune XML (.xml)." if section is None else "."))
    if section is None and not on_box and mode == "reorder" and len(files) == 1:
        return Drop("reorder_file", files)        # dropped anywhere while putting variants in order
    return Drop("cwns", files)


XML_LIKE = (".xml", ".vpt", ".cif", ".mca", ".txt")      # Attune XMLs and other operators' files (berthing boxes)
CHARTS = (".xlsx", ".xlsm")                               # berthing charts and platform workings
OTHERS = XML_LIKE + (".pdf", ".docx", ".docm")            # other operators' files, their F3 prints included


def berth_files(paths: Sequence[str]):
    """(XMLs and other operators' files, charts) among files dropped on the berthing boxes."""
    return [p for p in paths if p.lower().endswith(OTHERS)], [p for p in paths if p.lower().endswith(CHARTS)]


BERTH_NOTHING = ("Drop Attune XMLs (.xml), other operators' VPT, CIF or F3 print files, berthing charts or platform "
                 "workings (.xlsx).")


def berth_mode_for(mode: str, xmls: Sequence[str], charts: Sequence[str]) -> str:
    """The berthing task files dropped on the berthing boxes go to: the one chosen, else a round of changes (a chart
    and two XMLs), a new chart (XMLs) or a comparison of two charts."""
    if mode in BERTH_MODES:
        return mode
    return "berth_round" if charts and len(xmls) >= 2 else "berth_make" if xmls else "berth_compare"


def first_and_second(files: Sequence[str], cumulative: bool):
    """Two CWNs dropped together, in box order: for a new round the earlier comparison made by this app first,
    else the older file first (a file gone since the drop sorts first, not a crash)."""
    from .meta import is_comparison_output
    if cumulative:
        made = [f for f in files if is_comparison_output(f, quiet=True)]
        if len(made) == 1:
            return made[0], next(f for f in files if f != made[0])
    from rstools.dropping import _mtime
    return tuple(sorted(files, key=_mtime))


BOX_TYPES = {"xml": (".xml",), "xlsx": CHARTS, "other": OTHERS,      # what each kind of berthing box takes
             "vpt": (".vpt",), "plan": (".xml", ".vpt", ".cif", ".mca", ".pdf", ".docx", ".docm")}


def left_out(n: int) -> str:
    """The status line when some files dropped on the berthing boxes had no box to go in."""
    from rstools.naming import plural
    return f"{plural(n, 'file')} did not fit a box here and " + ("was" if n == 1 else "were") + " left out."


def more_than_boxes(n: int) -> str:
    """The status line when more CWNs are dropped than there are boxes (n left out)."""
    from rstools.naming import plural
    return f"{plural(n, 'file')} left out: more files were dropped than there are boxes."
