"""The Live View's tasks and boxes, filters and list settings, and small helpers (no window code; the tab
is `tpt_qt.live.tab.LiveTab`)."""
from __future__ import annotations

from typing import Dict, List, Tuple

from rstools.branding import APP_NAME
from rstools.fsutil import split_paths as _split  # (the files in one box)  # noqa: F401

from .model import ADDED, CHANGED, DIFF_STATES, ISSUE, PAIRED, REMOVED, SAME

TITLE = f"{APP_NAME} - Live View"
READY = "Ready - press F5 to run"                       # as on the other tabs (widgets.READY)
EMPTY_HINT = "Choose the files above and press F5."     # the empty panes (C18)


def run_label(task: str) -> str:
    """The run button's text for a task (its wording in the list): Check for a check, the same words as on Stock
    Tools for the two tasks that add a round, else Compare."""
    task = task.strip()
    if task.startswith("Check"):
        return "Check"
    if task.startswith("Add a new round"):
        return "Add round"
    if task.startswith("Add a round of changes"):
        return "Add changes to chart"
    return "Compare"
_XL, _PR, _LI = (".xlsx", ".xlsm"), (".pdf", ".docx", ".docm"), (".xlsx", ".xlsm", ".csv")
_PV = _PR + (".vpt",)                                   # train prints, or Attune VPT exports
_CWN = (".xlsx", ".xlsm", ".xls", ".xlsb", ".xltx", ".xltm")
_TYPE_NAMES = {".xlsx": "Excel", ".xlsm": "Excel", ".xls": "Excel", ".xlsb": "Excel", ".xltx": "Excel",
               ".xltm": "Excel", ".csv": "CSV", ".pdf": "PDF", ".docx": "Word", ".docm": "Word", ".xml": "Attune XML",
               ".vpt": "Attune VPT export"}
STATS_MODES = ("sp_plans", "sp_packs", "units", "capacity", "sp_summaries")   # tasks that use the Stats Pack
#                                                                                   tab's choices
FILES: Dict[str, List[Tuple[str, str, Tuple[str, ...], bool]]] = {   # box key, label, file types, several?
    "cwn": [("a", "Original CWN:", _CWN, False), ("b", "Updated CWN:", _CWN, False)],
    "cwn_round": [("a", "Earlier comparison CWN:", _CWN, False), ("b", "Updated CWN:", _CWN, False)],
    "berth_round": [("a", "Berthing chart:", _XL, False), ("xa", "Original Attune XMLs:", (".xml",), True),
                    ("xb", "Updated Attune XMLs:", (".xml",), True),
                    ("tb", "Other operators (optional):", (".xml", ".vpt", ".cif", ".mca", ".txt"), True)],
    "capacity": [("xa", "Original Attune XML:", (".xml",), False),
                 ("ta", "Original TRENT VL29 prints:", (".docx",), True),
                 ("xb", "Updated Attune XML:", (".xml",), False),
                 ("tb", "Updated TRENT VL29 prints:", (".docx",), True)],
    "sp_plans": [("xa", "Original Attune XML:", (".xml",), False),
                 ("ta", "Original TRENT VL29 prints:", (".docx",), True),
                 ("xb", "Updated Attune XML:", (".xml",), False),
                 ("tb", "Updated TRENT VL29 prints:", (".docx",), True)],
    "sp_packs": [("a", "Original stats pack:", _XL, False), ("b", "Updated stats pack:", _XL, False)],
    "sp_summaries": [("xa", "Original Attune XML:", (".xml",), False), ("xb", "Updated Attune XML:", (".xml",), False)],
    "timetables": [("a", "GTR timetable:", _XL, False), ("b", "Network Rail timetable:", _XL, False)],
    "print_tt": [("a", "Train prints - reference:", _PR, True), ("b", "Timetable to check:", _XL, False)],
    "list_tt": [("a", "Attune train list - reference:", _LI, False), ("b", "Timetable to check:", _XL, False)],
    "prints": [("a", "Original train prints or VPT:", _PV, True), ("b", "Updated train prints or VPT:", _PV, True)],
    "lists": [("a", "Original Attune train list:", _LI, False), ("b", "Updated Attune train list:", _LI, False)],
    "s4docs": [("a", "Original Section 4 PDFs:", (".pdf",), True),
               ("b", "Updated Section 4 PDFs:", (".pdf",), True)],
    "tprs": [("a", "Original TPR PDFs:", (".pdf",), True), ("b", "Updated TPR PDFs:", (".pdf",), True)],
    "tprcheck": [("xa", "Attune XML:", (".xml",), False), ("a", "Route TPR PDFs:", (".pdf",), True)],
    "s4check": [("xa", "Attune XML:", (".xml",), False),
                ("a", "Section 4 PDF(s) (optional):", (".pdf",), True),
                ("xb", "GTR VPT (optional):", (".vpt",), False),
                ("tb", "Other operators (optional):", (".vpt",) + _PR, True)],
    "berthing": [("a", "Original berthing chart:", _XL, False), ("b", "Updated berthing chart:", _XL, False)],
    "associations": [("a", "Associations tracker (base):", _XL, False), ("xa", "Attune XML:", (".xml",), False),
                     ("xb", "Attune VPT:", (".vpt",), False)],
    "units": [("xa", "Original Attune XML (optional):", (".xml",), False),
              ("ta", "Original TRENT VL29 prints:", (".docx",), True),
              ("xb", "Updated Attune XML (optional):", (".xml",), False),
              ("tb", "Updated TRENT VL29 prints:", (".docx",), True)],
    "daymerge": [("xa", "Attune XML:", (".xml",), False), ("xb", "VPT of the same plan (optional):", (".vpt",), False)],
}
DROP_EXTS = {("s4check", "tb"): (".vpt",)}   # ...where a dropped PDF belongs in another box (the Section 4 PDFs)
OPTIONAL = {("s4check", "a"), ("s4check", "xb"), ("s4check", "tb"),          # boxes that may be left blank
            ("units", "xa"), ("units", "xb"), ("berth_round", "tb"),
            ("daymerge", "xa"), ("daymerge", "xb")}     # (day merge: either, but not neither: choices.files_for_run)
PASSENGER_MODES = ("cwn", "cwn_round", "timetables", "print_tt", "list_tt", "prints")  # "passenger times only"
CHECK_MODES = ("timetables", "print_tt", "list_tt", "prints")      # where header / timing differences can be switched
UNPAIRED_MODES = ("associations", "s4check", "tprcheck", "daymerge")     # a check of one set of files: not paired
FILTERS = {"Differences only": DIFF_STATES, "All": None,                      # then by result, then by progress, A-Z
           "Added": (ADDED,), "Changed": (CHANGED,), "Issues": (ISSUE,), "Paired (check by eye)": (PAIRED,),
           "Removed / missing": (REMOVED,), "Unchanged": (SAME,),
           "Changed since confirmed": "reopened", "Confirmed": "confirmed", "Not yet confirmed": "unconfirmed",
           "Updated by the last refresh": "fresh"}
DIFF_FILTERS = ("Differences only", "All", "Added", "Changed", "Issues", "Removed / missing")   # Next: differences
TICK = "\u2713"
MAX_LIST = 20000                    # rows put in the list (search or filter to narrow a bigger result)
SEP = " ; "
POLL_MS = 1500


def _join(existing: str, new) -> str:
    """The files already in a box plus new ones, each once, in the order added."""
    return SEP.join(dict.fromkeys(_split(existing) + list(new)))
