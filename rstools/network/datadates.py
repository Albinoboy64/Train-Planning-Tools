"""How new each of the network view's shipped data sets is, shown under Help > About (stage 7 of the plan to 5.0).
A builder that refreshes a data set changes its line here in the same commit; the track model's date is read from
the shipped tracks file itself (tracks.json.zst's "model", its extract date)."""
from __future__ import annotations

from typing import List, Tuple

# (key, what it gives the map, where it comes from, how new the copy in the app is: in words, and as a date for the
# data watcher, packaging/data_watch.py; the track model's comes from the tracks file)
DATA_SETS: Tuple[Tuple[str, str, str, str, str], ...] = (
    ("trackmodel", "Railway lines, points, buffer stops and mileposts", "Network Rail track model", "", ""),
    ("tps", "Platforms, running lines, line speeds and signals", "Network Rail TPS network model",
     "made 7 December 2026", "2026-12-07"),
    ("bplan", "Running lines and timing points", "Network Rail BPLAN", "December 2026 to May 2027", "2026-12-11"),
    ("naptan", "Station places", "NaPTAN, Department for Transport", "16 December 2026", "2026-12-16"),
    ("osm", "Signals, level crossings, platforms, tunnels, bridges and electrification", "OpenStreetMap (Geofabrik)",
     "13 December 2026", "2026-12-13"),
    ("basemap", "Background map", "Ordnance Survey OS Open Zoomstack", "made 7 December 2026", "2026-12-07"),
)
# days after which the data watcher asks for a data set to be refreshed (the track model is published monthly)
REFRESH_AFTER = {"trackmodel": 120, "tps": 90, "bplan": 180, "naptan": 60, "osm": 90, "basemap": 365}

_MONTHS = ("January", "February", "March", "April", "May", "June", "July", "August", "September", "October",
           "November", "December")


def _day(yyyymmdd: str) -> str:
    """'20250210' -> '10 February 2025' ('' when it is not such a date)."""
    if len(yyyymmdd) != 8 or not yyyymmdd.isdecimal() or not 1 <= int(yyyymmdd[4:6]) <= 12:
        return ""
    return f"{int(yyyymmdd[6:])} {_MONTHS[int(yyyymmdd[4:6]) - 1]} {yyyymmdd[:4]}"


def model_date() -> str:
    """The shipped track model's extract date, 'YYYYMMDD' ('' when not recorded)."""
    from rstools.network import tracks
    try:
        return str(tracks.load().get("model") or "")
    except (OSError, ValueError):
        return ""


def rows() -> List[Tuple[str, str, str]]:
    """Each data set (what, source, how new), the track model's date filled in from the shipped tracks."""
    model = _day(model_date())
    return [(what, source, when or (f"extract of {model}" if model else "date not recorded"))
            for _key, what, source, when, _iso in DATA_SETS]


def as_of() -> List[Tuple[str, str, str]]:
    """Each data set's key, source and date (YYYY-MM-DD; '' when not recorded), for the data watcher."""
    m = model_date()
    model = f"{m[:4]}-{m[4:6]}-{m[6:]}" if _day(m) else ""
    return [(key, source, iso or (model if key == "trackmodel" else "")) for key, _w, source, _when, iso in DATA_SETS]
