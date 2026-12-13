"""The name a berthing run saves under, apart from its engine so the window's hint loads nothing heavy."""
from __future__ import annotations

import os
from typing import Sequence

from rstools import naming


def default_name(mode: str, files: Sequence[str], operator: str = "SNGX", issue: str = "", timetable: str = "") -> str:
    """The name a berthing run saves under when none is typed; the window shows the same as its hint (IMP-22).
    mode: 'make' (files: the XMLs), 'blank', 'round' (files[0]: the chart) or 'compare' (the two charts);
    timetable: the XML's ('[timetable]' in the window, before it is read), or for a blank chart the one typed."""
    prefix = "" if operator == "SNGX" else operator + " "
    tail = f" {issue}" if issue else ""
    if mode == "make":
        name = f"{prefix}Berthing Chart {timetable or naming.today()}{tail}"
        return name + (" STP" if len(files) > 1 and "stp" not in name.lower() else "")     # an LTP + STP chart
    if mode == "next":
        return f"Next-day diagram numbers {timetable or naming.today()}"
    if mode == "blank":
        return f"{prefix}Blank Berthing Chart" + (f" {timetable}" if timetable else "") + tail
    if mode == "round":
        stem = os.path.splitext(os.path.basename(files[0]))[0] if files and files[0] else "[chart name]"
        return f"{stem} – {issue}" if issue else f"{stem} updated"
    a, b = (list(files) + ["", ""])[:2]
    return naming.compare_name(a, b)
