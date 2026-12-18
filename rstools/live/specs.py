"""Side by side's tasks and boxes, filters and list settings, and small helpers (no window code; the page is
`tpt_qt.live.tab.LiveTab`: Side by side, `live` inside the app)."""
from __future__ import annotations

from typing import Dict, List, Sequence, Tuple

from rstools.branding import APP_NAME
from rstools.fsutil import split_paths as _split  # (the files in one box)  # noqa: F401
from rstools.run_texts import READY  # noqa: F401 - as on the other tabs (the page imports it from here)

from .model import ADDED, CHANGED, DIFF_STATES, ISSUE, PAIRED, REMOVED, SAME

TITLE = f"{APP_NAME} - Side by side"             # (the results' window of their own)
NAME = "Side by side"                                 # the page's name wherever the planner reads it


def run_label(task: str) -> str:
    """The run button's text said from a task's words (its wording in the list), for a task no tool page runs
    (choices.run_text uses the tool page's own words): Check for a check, the same words as on Stock Tools for the
    two tasks that add a round, else Compare."""
    task = task.strip()
    if task.startswith("Check"):
        return "Check"
    if task.startswith("Add a new round"):
        return "Add round"
    if task.startswith("Add a round of changes"):
        return "Add changes to chart"
    if task.startswith("Compare two CWNs or platform workings"):
        from cwn_compare.stock_state import COMPARE_WORDS
        return COMPARE_WORDS
    return "Compare"
_XL, _PR, _LI = (".xlsx", ".xlsm"), (".pdf", ".docx", ".docm"), (".xlsx", ".xlsm", ".csv")
_PV = _PR + (".vpt",)                                   # train prints, or Attune VPT exports
_CWN = (".xlsx", ".xlsm", ".xls", ".xlsb", ".xltx", ".xltm")
# the other operators' files each tool takes from the list every tool shares (Options.other_files): the berthing
# chart's round takes any the list holds, as Stock Tools does; the Section 4 check those Timing Tools takes
# (rstools.timetable.choices.OTHERS_EXTS)
_BERTH_OTHERS = (".xml", ".vpt", ".cif", ".mca", ".txt", ".pdf", ".docx", ".docm")
_S4_OTHERS = (".vpt", ".xml", ".pdf", ".docx", ".docm", ".cif", ".mca")
_TYPE_NAMES = {".xlsx": "Excel", ".xlsm": "Excel", ".xls": "Excel", ".xlsb": "Excel", ".xltx": "Excel",
               ".xltm": "Excel", ".csv": "CSV", ".pdf": "PDF", ".docx": "Word", ".docm": "Word", ".xml": "Attune XML",
               ".vpt": "Attune VPT export"}


def type_words(exts: Sequence[str]) -> str:
    """A box's file types in words, for its Choose... window ('.xlsx', '.xlsm', '.pdf' -> 'Excel or PDF')."""
    return " or ".join(dict.fromkeys(_TYPE_NAMES.get(e, e) for e in exts))


# tasks that use the Stats Pack tab's choices
STATS_MODES = ("sp_plans", "sp_packs", "units", "capacity", "sp_summaries")    # (sp_merges is Stock Tools' since 5.0.7)
FILES: Dict[str, List[Tuple[str, str, Tuple[str, ...], bool]]] = {   # box key, label, file types, several?
    "cwn": [("a", "Original CWN:", _CWN, False), ("b", "Updated CWN:", _CWN, False)],
    "cwn_round": [("a", "Earlier comparison CWN:", _CWN, False), ("b", "Updated CWN:", _CWN, False)],
    "berth_round": [("a", "Berthing chart:", _XL, False), ("xa", "Original Attune XMLs:", (".xml",), True),
                    ("xb", "Updated Attune XMLs:", (".xml",), True),
                    ("tb", "Other operators (optional):", _BERTH_OTHERS, True)],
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
    "sp_merges": [("xa", "Attune XML (the whole week):", (".xml",), False),
                  ("tb", "VPT (optional):", (".vpt",), False),
                  ("xb", "Attune XML after the merges (optional):", (".xml",), False)],
    "timetables": [("a", "GTR timetable:", _XL, False), ("b", "Network Rail timetable:", _XL, False)],
    "print_tt": [("a", "Train prints (reference):", _PR, True), ("b", "Timetable to check:", _XL, False)],
    "list_tt": [("a", "Attune train list (reference):", _LI, False), ("b", "Timetable to check:", _XL, False)],
    "prints": [("a", "Original train prints or VPT:", _PV, True), ("b", "Updated train prints or VPT:", _PV, True)],
    "lists": [("a", "Original Attune train list:", _LI, False), ("b", "Updated Attune train list:", _LI, False)],
    "s4docs": [("a", "Original Section 4 PDFs:", (".pdf",), True),
               ("b", "Updated Section 4 PDFs:", (".pdf",), True)],
    "tprs": [("a", "Original TPR PDFs:", (".pdf",), True), ("b", "Updated TPR PDFs:", (".pdf",), True)],
    "tprcheck": [("xa", "Attune XML:", (".xml",), False), ("a", "Route TPR PDFs:", (".pdf",), True)],
    "s4check": [("xa", "Attune XML:", (".xml",), False),
                ("a", "Section 4 PDFs (optional):", (".pdf",), True),
                ("xb", "GTR VPT (optional):", (".vpt",), False),
                ("tb", "Other operators (optional):", _S4_OTHERS, True)],
    "berthing": [("a", "Original berthing chart:", _XL, False), ("b", "Updated berthing chart:", _XL, False)],
    "associations": [("a", "Associations tracker (base):", _XL, False), ("xa", "Attune XML:", (".xml",), False),
                     ("xb", "VPT:", (".vpt",), False)],
    "units": [("xa", "Original Attune XML (optional):", (".xml",), False),
              ("ta", "Original TRENT VL29 prints:", (".docx",), True),
              ("xb", "Updated Attune XML (optional):", (".xml",), False),
              ("tb", "Updated TRENT VL29 prints:", (".docx",), True)],
    "changes": [("a", "Attune changes report:", (".pdf",), False),
                ("xa", "Attune XML of the same plan (optional):", (".xml",), False),
                ("xb", "VPT (optional):", (".vpt",), False),
                ("tb", "Previous plan (optional):", _S4_OTHERS, True)],
    "berth_next": [("xa", "Attune XML (LTP):", (".xml",), False), ("xb", "STP XML (optional):", (".xml",), False)],
    "date_check": [("xa", "Attune XML (LTP):", (".xml",), False), ("xb", "STP XML (optional):", (".xml",), False)],
    "changesum": [("xa", "Old timetable (Attune XMLs, and its VPT optional):", (".xml", ".vpt"), True),
                  ("xb", "New timetable (Attune XMLs, and its VPT optional):", (".xml", ".vpt"), True)],
    "running": [],                  # (no files: Timing Tools' stations, times, dates and operators, and the HSP key)
    "delays": [],                   # (no files: Timing Tools' XML, trains, dates, days, source and options)
    "changecheck": [],              # (no files: Timing Tools' change summary, timetables, dates, days and source)
    "crowding": [],                 # (no files: Timing Tools' XML, loading files, days, source and dates)
    "robustness": [],               # (no files: Timing Tools' timetables, check, days, source and dates)
    "places": [],                   # (no files: Timing Tools' timetable, locations, dates and choices)
}
DROP_EXTS = {("s4check", "tb"): (".vpt",),   # ...where a dropped PDF belongs in another box (the Section 4 PDFs),
             ("berth_round", "tb"): (".xml", ".vpt", ".cif", ".mca", ".txt"),   # (and no prints dropped there)
             ("changes", "tb"): (".docx", ".docm", ".cif", ".mca")}     # (an XML or VPT dropped: the plan now)
# the box showing the other operators' files every tool shares (Options.other_files): a change there is every
# page's, and a change on another page shows there
OTHERS = {"berth_round": "tb", "s4check": "tb"}
OTHERS_TIP = ("Other operators' files, read with the plan. The same list as on Stock Tools, Timing Tools and the "
              "track map: a change here shows there.")
OPTIONAL = {("s4check", "a"), ("s4check", "xb"), ("s4check", "tb"),          # boxes that may be left blank
            ("units", "xa"), ("units", "xb"), ("berth_round", "tb"), ("berth_next", "xb"), ("date_check", "xb"),
            ("changes", "xa"), ("changes", "xb"), ("changes", "tb"), ("sp_merges", "xb"),
            ("sp_merges", "tb")}
PASSENGER_MODES = ("cwn", "cwn_round", "timetables", "print_tt", "list_tt", "prints")  # "passenger times only"
CHECK_MODES = ("timetables", "print_tt", "list_tt", "prints")      # where header / timing differences can be switched
# a check of one set of files (or one query): nothing paired
UNPAIRED_MODES = ("associations", "s4check", "tprcheck", "changes", "berth_next", "date_check", "sp_merges",
                  "running", "delays", "changesum", "changecheck", "crowding", "robustness", "places")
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
