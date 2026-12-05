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
    vpts = [p for p in paths if os.path.isfile(p) and (p.lower().endswith(".vpt") or (
        mode == "station" and p.lower().endswith((".pdf", ".docx", ".docm"))))]
    if vpts:                                      # VPTs (and F3 prints): other operators' trains for the book
        return Drop("book_merge", vpts)
    folders = [p for p in paths if os.path.isdir(p)]
    xmls = [p for p in paths if os.path.isfile(p) and p.lower().endswith(".xml")]
    files = [p for p in paths if os.path.isfile(p) and os.path.splitext(p)[1].lower() in SUPPORTED_EXT]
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
