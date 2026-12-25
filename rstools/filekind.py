"""What a dropped file is, from its content, for the kinds with one home in the app (stage 10 of the plan to 5.0):
the window sends each to where it is read, wherever it was dropped. Kinds several pages take (Attune XML, VPTs,
CWNs, charts) are left to the page shown, which places them in its own boxes as before.

- a TRENT crew diagram print (Word, its Turn No heading): Settings > Crew rules, Read crew prints...
- a crew diagram compendium (Word, a compendium's headings; or a PDF whose first page names a compendium):
  Settings > Crew rules, Read compendiums...
- a Section 4 PDF (Engineering Access Statement): Timing Tools, on a page that does not take one.

A route's Timetable Planning Rules PDF is known as well, for the Timetables page's box; dropped anywhere else it stays
with the page shown.
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from typing import Dict, List, Sequence

CREW_PRINT = "crew_print"
COMPENDIUM = "compendium"
SECTION4 = "section4"
TPR = "tpr"
SECTION4_PAGES = ("timing", "live")         # the pages with a box for a Section 4 PDF


def kind(path: str) -> str:
    """CREW_PRINT, COMPENDIUM, SECTION4 or TPR for a file that says what it is, else '' (the page shown places it)."""
    ext = os.path.splitext(path)[1].lower()
    if ext == ".docx":
        return _word_kind(path)
    if ext == ".pdf":
        from rstools.timetable.sniff import is_section4
        if is_section4(path):
            return SECTION4
        text = " ".join(_first_page(path).lower().split())
        return COMPENDIUM if "compendium" in text else TPR if "timetable planning rules" in text else ""
    return ""


def _word_kind(path: str) -> str:
    from rstools.crew import compendium, prints
    try:                                    # (any file that cannot be read stays with the page, which says why)
        if prints.kind_of(list(prints.lines_of(path))[:400]) is not None:
            return CREW_PRINT
        compendium.read(path)
    except Exception:
        return ""
    return COMPENDIUM


def _first_page(path: str) -> str:
    """The first page's text (pypdf, in this process: PDFium only ever runs in helper processes)."""
    try:
        from pypdf import PdfReader

        from rstools import limits
        limits.check_pdf(path)
        with open(path, "rb") as fh:
            reader = PdfReader(fh)
            return reader.pages[0].extract_text() if len(reader.pages) else ""
    except Exception:
        return ""


@dataclass
class Sorted:
    """Dropped files sorted by where they go: the page shown's, the crew rules' and Timing Tools' (in drop order)."""
    page: List[str] = field(default_factory=list)
    crew_prints: List[str] = field(default_factory=list)
    compendiums: List[str] = field(default_factory=list)
    timing: List[str] = field(default_factory=list)

    @property
    def elsewhere(self) -> bool:
        return bool(self.crew_prints or self.compendiums or self.timing)


def sort(paths: Sequence[str], page: str) -> Sorted:
    """Each dropped file to its home: the page shown (key 'stock', 'timing'...) keeps what it takes."""
    if page == "timetables":                # (its set has a box for every kind: rstools.ttset.place)
        return Sorted(page=list(paths))
    out = Sorted()
    homes: Dict[str, List[str]] = {CREW_PRINT: out.crew_prints, COMPENDIUM: out.compendiums}
    for p in paths:
        k = kind(p) if os.path.isfile(p) else ""
        if k in homes:
            homes[k].append(p)
        elif k == SECTION4 and page not in SECTION4_PAGES:
            out.timing.append(p)
        else:
            out.page.append(p)
    return out
