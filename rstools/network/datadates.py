"""How new each of the network view's shipped data sets is, shown under Help > About (stage 7 of the plan to 5.0).
A builder that refreshes a data set changes its line here in the same commit; the track model's date is read from
the shipped tracks file itself (tracks.json.zst's "model", its extract date)."""
from __future__ import annotations

from typing import List, Tuple

# (what it gives the map, where it comes from, how new the copy in the app is)
DATA_SETS: Tuple[Tuple[str, str, str], ...] = (
    ("Railway lines, points, buffer stops and mileposts", "Network Rail track model", ""),
    ("Platforms, running lines, line speeds and signals", "Network Rail TPS network model", "made 7 December 2026"),
    ("Running lines and timing points", "Network Rail BPLAN", "June to December 2024"),
    ("Station places", "NaPTAN, Department for Transport", "16 December 2026"),
    ("Signals, level crossings, platforms, tunnels, bridges and electrification", "OpenStreetMap (Geofabrik)",
     "13 December 2026"),
    ("Background map", "Ordnance Survey OS Open Zoomstack", "made 7 December 2026"),
)

_MONTHS = ("January", "February", "March", "April", "May", "June", "July", "August", "September", "October",
           "November", "December")


def _day(yyyymmdd: str) -> str:
    """'20250210' -> '10 February 2025' ('' when it is not such a date)."""
    if len(yyyymmdd) != 8 or not yyyymmdd.isdigit() or not 1 <= int(yyyymmdd[4:6]) <= 12:
        return ""
    return f"{int(yyyymmdd[6:])} {_MONTHS[int(yyyymmdd[4:6]) - 1]} {yyyymmdd[:4]}"


def rows() -> List[Tuple[str, str, str]]:
    """DATA_SETS, the track model's date filled in from the shipped tracks (its extract date)."""
    from rstools.network import tracks
    try:
        model = _day(str(tracks.load().get("model") or ""))
    except (OSError, ValueError):
        model = ""
    return [(what, source, when or (f"extract of {model}" if model else "date not recorded"))
            for what, source, when in DATA_SETS]
