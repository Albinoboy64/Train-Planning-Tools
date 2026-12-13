"""The associations check's output name, apart from its engine so the window's hint loads nothing heavy."""
from __future__ import annotations

import os


def default_stem(xml: str) -> str:
    stem = os.path.splitext(os.path.basename(xml))[0] if xml else "timetable"
    return f"{stem} – Associations and RSIDs"
