"""Recent files by file type: an Attune XML used in one box is offered in every box that takes an Attune XML (Stock
Tools, Stats Pack, Timing Tools, Side by side), not only in the box it was chosen in. Each file a run used is kept in
its box's own list (as before, so older settings still read) and in its file type's list ('type:xml'); a box offers its
type's list first, then its own."""
from __future__ import annotations

import os
from typing import Dict, List, Optional, Sequence

KEEP = 8                            # files kept in each list
PREFIX = "type:"                    # a file type's list in Options.recent ('type:xml')
# the file types shared between boxes, by extension
TYPES: Dict[str, tuple] = {
    "xml": (".xml",),               # Attune XML
    "vpt": (".vpt",),               # VPT export
    "cwn": (".xlsx", ".xlsm", ".xls"),   # CWN workbook
    "trent": (".docx",),            # TRENT VL29 print
}
# a box's list that holds one type: its files of that type's extensions belong to it (other boxes go by extension,
# for the types whose extension says what the file is: an .xml is an Attune XML, a .vpt a VPT)
KIND_TYPES: Dict[str, str] = {"cwn": "cwn", "util": "cwn", "trent": "trent", "xml": "xml",
                              "ttset_cwns": "cwn", "ttset_trent": "trent"}
BY_EXTENSION = ("xml", "vpt")


def file_type(kind: str, path: str) -> str:
    """The shared file type of a file used in box `kind` ('' when it has none: kept in the box's own list only)."""
    ext = os.path.splitext(path or "")[1].lower()
    own = KIND_TYPES.get(kind)
    if own and ext in TYPES[own]:
        return own
    return next((t for t in BY_EXTENSION if ext in TYPES[t]), "")


def kind_type(kind: str, exts: Sequence[str] = ()) -> str:
    """The file type box `kind` takes: its own (KIND_TYPES), else the one its extensions say for certain (an .xml
    box takes Attune XMLs; an Excel box could take a CWN, a stats pack or a train list, so says nothing), else ''."""
    if kind in KIND_TYPES:
        return KIND_TYPES[kind]
    wanted = {e.lower() for e in exts}
    found = [t for t in BY_EXTENSION if wanted and wanted <= set(TYPES[t])]
    if found:
        return found[0]
    if kind.endswith("xml") or kind.startswith(("live_x",)):
        return "xml"
    return ""


def add(recent: Dict[str, List[str]], kind: str, paths: Sequence[str]) -> None:
    """Files a run used, first in box `kind`'s list and in each one's file type's list (KEEP kept in each)."""
    from rstools.samplefill import is_sample
    paths = [os.path.normpath(p) for p in paths if p and not is_sample(p)]   # (samples are not theirs)
    if not paths:
        return
    recent[kind] = (paths + [p for p in recent.get(kind, []) if p not in paths])[:KEEP]
    by_type: Dict[str, List[str]] = {}
    for p in paths:
        t = file_type(kind, p)
        if t:
            by_type.setdefault(t, []).append(p)
    for t, ps in by_type.items():
        key = PREFIX + t
        recent[key] = (ps + [p for p in recent.get(key, []) if p not in ps])[:KEEP]


def files_for(recent: Dict[str, List[str]], kind: str, exts: Sequence[str] = (), ftype: Optional[str] = None
              ) -> List[str]:
    """The recent files box `kind` offers: its file type's (those of `exts` when given), then its own not listed
    yet, newest first."""
    t = kind_type(kind, exts) if ftype is None else ftype
    wanted = tuple(e.lower() for e in exts)
    shared = [p for p in recent.get(PREFIX + t, []) if not wanted or p.lower().endswith(wanted)] if t else []
    own = [p for p in recent.get(kind, []) if p not in shared]
    return (shared + own)[:KEEP * 2]
