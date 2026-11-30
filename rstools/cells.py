"""The display text of a workbook cell, shared by the CWN tools (cwn_compare) and the workbook helpers (rstools),
so rstools need not import cwn_compare (IMP-08)."""
from __future__ import annotations

import datetime as _dt

MARKER = "\u25be"           # put after a merged value that varies by day (reorder.py); not part of the value


def cell_text(v) -> str:
    """Display text for a raw cell value (whitespace collapsed). The marker after a merged value that varies by
    day is left out; in rich text (a comparison CWN read with its formatting), struck-through previous values
    are too."""
    if v is None:
        return ""
    if type(v) is str:
        if MARKER in v:
            v = v.replace(" " + MARKER, "").replace(MARKER, "")
        return " ".join(v.split())
    if type(v).__name__ == "CellRichText":
        return cell_text("".join(str(b.text) if hasattr(b, "font") and not (b.font and b.font.strike) else
                                 "" if hasattr(b, "font") else str(b) for b in v))
    if isinstance(v, _dt.datetime):
        if v.year <= 1900:
            return v.strftime("%H.%M")
        return v.strftime("%d/%m/%Y %H:%M") if (v.hour or v.minute) else v.strftime("%d/%m/%Y")
    if isinstance(v, _dt.time):
        return v.strftime("%H.%M")
    if isinstance(v, float):
        return str(int(v)) if v.is_integer() else repr(v)
    return " ".join(str(v).split())
