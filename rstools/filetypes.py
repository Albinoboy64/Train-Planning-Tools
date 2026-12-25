"""The one list of the kinds of file the app's boxes take (stage 10 of the plan to 5.0): each kind's name, as the
file dialogs show it, and its extensions. Every Browse... dialog builds its filter here (dialog_filter), so a kind
has one name and the same extensions everywhere; save dialogs and the data files of one task keep their own."""
from __future__ import annotations

from typing import Dict, Optional, Tuple

KINDS: Dict[str, Tuple[str, Tuple[str, ...]]] = {
    "xml": ("Attune XML", (".xml",)),
    "vpt": ("Attune VPT export", (".vpt",)),
    "cif": ("Network Rail CIF", (".cif", ".mca", ".txt")),
    "f3": ("Attune F3 print", (".pdf", ".docx", ".docm")),
    "cwn": ("CWN", (".xlsx", ".xlsm", ".xls", ".xlsb", ".xltx", ".xltm")),
    "workbook": ("Excel workbook", (".xlsx", ".xlsm")),
    "prints": ("Train prints", (".pdf", ".docx", ".docm")),
    "train_list": ("Excel workbook or CSV", (".xlsx", ".xlsm", ".csv")),
    "train_check": ("Train list", (".xlsx", ".xlsm", ".csv", ".txt", ".vpt")),
    "rsid_list": ("Attune VPT export or RSID list", (".vpt", ".csv", ".xlsx", ".xlsm")),
    "word": ("Word document", (".docx",)),
    "trent": ("TRENT unit print, VehicleLayout29 (Word)", (".docx",)),
    "pack": ("Stats pack (Excel)", (".xlsx", ".xlsm")),
    "loadings": ("GTR passenger loading data (Excel)", (".xlsx", ".xlsm")),
    "consists": ("PTAC archive (a day's messages)", (".log.gz", ".log", ".gz")),
    "pdf": ("PDF", (".pdf",)),
    "section4": ("Section 4 PDF", (".pdf",)),
    "appendix": ("Sectional Appendix PDF", (".pdf",)),
    "tpr": ("Timetable Planning Rules PDF", (".pdf",)),
    "incidents": ("National Rail incidents XML", (".xml",)),
    "rules": ("TPRs and rule books", (".pdf", ".docx")),
    "crew_print": ("TRENT crew print (Word)", (".docx",)),
    "compendium": ("Crew diagram compendium (Word, or PDF for walking times)", (".docx", ".pdf")),
    "signalling": ("Signalling tables", (".html", ".htm", ".txt", ".csv")),
    "station_usage": ("Station usage", (".ods", ".xlsx", ".csv")),
    "schedule": ("Network Rail SCHEDULE file", (".gz", ".json")),
    "delay_files": ("Delay files", (".csv", ".zip")),
}
ALL_FILES = "All files (*.*)"


def exts(*kinds: str) -> Tuple[str, ...]:
    """The extensions the kinds take, each once, in order."""
    return tuple(dict.fromkeys(e for k in kinds for e in KINDS[k][1]))


def _entry(name: str, extensions: Tuple[str, ...]) -> str:
    return f"{name} ({' '.join('*' + e for e in extensions)})"


def dialog_filter(*kinds: str, name: Optional[str] = None) -> str:
    """A file dialog's filter for the kinds: with several, first one entry for all of them (`name`), then each
    kind's own; always ending with All files."""
    parts = []
    if len(kinds) > 1:
        parts.append(_entry(name or " or ".join(KINDS[k][0] for k in kinds), exts(*kinds)))
    parts += [_entry(*KINDS[k]) for k in kinds]
    return ";;".join(parts + [ALL_FILES])
