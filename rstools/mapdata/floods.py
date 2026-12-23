"""The Environment Agency's flood warnings in force (England only), near the railway: its real-time flood-monitoring
API (Open Government Licence v3; 'this uses Environment Agency flood and river level data from the real-time data API
(Beta)', which every card and status line says). A warning names its flood area; each area's centre (latitude and
longitude) is asked for once and kept in the settings folder. A warning within NEAR metres of a station or timing
point is a blue disc there, deeper the more severe. Not for safety-critical use, the Agency says: its own warnings
are the ones to act on."""
from __future__ import annotations

import datetime as _dt
import json
import math
import os
from dataclasses import dataclass
from typing import Callable, Dict, List, Optional, Sequence, Tuple

from rstools import limits
from rstools.mapdata.stretches import FLOOD_COLOURS, Stretch

BASE = "https://environment.data.gov.uk/flood-monitoring/"
WARNINGS = BASE + "id/floods?min-severity=3"           # severe flood warnings, flood warnings and flood alerts
CREDIT = "This uses Environment Agency flood and river level data from the real-time data API (Beta)."
NEAR = 3000.0                       # metres from a station or timing point: a warning further away is not shown
MOST_AREAS = 150                    # flood areas asked for at one time (the rest the next time)
SEVERITY = {1: ("Severe flood warning", "Danger to life", 4), 2: ("Flood warning", "Flooding is expected", 3),
            3: ("Flood alert", "Flooding is possible", 1)}
UNREACHABLE = "The Environment Agency could not be reached. Check this PC is online, then try again."
CELL = 5000.0                       # metres: the grid squares the places are sorted into, to find the nearest


class FloodError(Exception):
    """Plain words for the planner: the warnings could not be had or read."""


class _Unreachable(FloodError):
    """The Environment Agency could not be reached at all (offline, no name lookup, refused or timed out): every
    other lookup would fail the same way, so the rest are not asked."""


@dataclass
class FloodWarning:
    area: str                                   # the flood area's code (floodAreaID)
    severity: int                               # 1 (severe) to 3 (alert)
    description: str = ""                       # the area, in words
    county: str = ""
    river: str = ""
    message: str = ""
    raised: Optional[_dt.datetime] = None


def _get(url: str, opener: Optional[Callable], timeout: float):
    import http.client
    import urllib.error
    import urllib.request              # (web code, loaded only when the warnings are asked for)
    req = urllib.request.Request(url, headers={"Accept": "application/json",
                                               "User-Agent": "TrainPlanningTools-floods"})
    most = limits.get("WEB_LAYER_MAX_BYTES")
    try:
        with (opener or urllib.request.urlopen)(req, timeout=timeout) as resp:
            raw = resp.read(most + 1)
    except urllib.error.HTTPError as exc:
        code = exc.code
        exc.close()
        raise FloodError(f"The Environment Agency did not answer (error {code}). Try again in a few minutes."
                         ) from None
    except (urllib.error.URLError, TimeoutError, ConnectionRefusedError) as exc:
        raise _Unreachable(UNREACHABLE) from exc
    except (OSError, http.client.HTTPException) as exc:
        # (HTTPException: an answer cut off part way, IncompleteRead, which is not an OSError)
        raise FloodError(UNREACHABLE) from exc
    if len(raw) > most:
        raise FloodError("The flood warnings are larger than the File limits allow.")
    try:
        return json.loads(raw.decode("utf-8"))
    except (UnicodeError, ValueError, RecursionError):
        raise FloodError("The Environment Agency's answer could not be read.") from None


def _clean(text) -> str:
    return " ".join(str(text or "").split())[:2000]


def _when(raw) -> Optional[_dt.datetime]:
    try:
        return _dt.datetime.strptime(str(raw or "")[:16], "%Y-%m-%dT%H:%M")
    except ValueError:
        return None


def warnings_in(data) -> List[FloodWarning]:
    """The warnings of an answer to WARNINGS (items: floodAreaID, severityLevel, description, message...)."""
    items = data.get("items") if isinstance(data, dict) else None
    if not isinstance(items, list):
        raise FloodError("The Environment Agency's answer has no list of warnings.")
    out = []
    for item in items:
        if not isinstance(item, dict):
            continue
        try:
            level = int(item.get("severityLevel") or 0)
        except (TypeError, ValueError):
            continue
        area = str(item.get("floodAreaID") or "").strip()
        if level not in SEVERITY or not area:
            continue                                          # (4: no longer in force)
        got = item.get("floodArea")
        where: dict = got if isinstance(got, dict) else {}
        out.append(FloodWarning(area, level, _clean(item.get("description")), _clean(where.get("county")),
                           _clean(where.get("riverOrSea")), _clean(item.get("message")),
                           _when(item.get("timeRaised"))))
    return out


def cache_path() -> str:
    from rstools.branding import settings_dir
    return os.path.join(settings_dir(), "flood_areas.json")


def _read_cache(path: str) -> Dict[str, Tuple[float, float]]:
    from rstools.fsutil import read_json
    try:
        data = read_json(path, "WEB_LAYER_MAX_BYTES", "flood areas file")
    except (OSError, ValueError):
        return {}
    out = {}
    for k, v in (data.items() if isinstance(data, dict) else ()):
        if isinstance(v, list) and len(v) == 2 and all(isinstance(x, (int, float)) for x in v):
            out[str(k)] = (float(v[0]), float(v[1]))
    return out


def fetch(opener: Optional[Callable] = None, cache: str = "", timeout: float = 30.0,
          stop: Callable[[], bool] = lambda: False) -> Tuple[List[FloodWarning], Dict[str, Tuple[float, float]]]:
    """The warnings in force and their areas' centres (latitude, longitude), each area asked for once and kept in
    `cache` (the settings folder's flood_areas.json); at most MOST_AREAS new ones at a time. An area the Agency
    does not answer for (error 404) is passed over; once it cannot be reached at all (or `stop()`), the rest are
    left for next time."""
    import urllib.parse
    found = warnings_in(_get(WARNINGS, opener, timeout))
    cache = cache or cache_path()
    centres = _read_cache(cache)
    asked = 0
    for w in found:
        if stop():
            break
        if w.area in centres or asked >= MOST_AREAS:
            continue
        asked += 1
        try:
            got = _get(BASE + "id/floodAreas/" + urllib.parse.quote(w.area, safe=""), opener, timeout)
        except _Unreachable:
            break
        except FloodError:
            continue
        item = got.get("items") if isinstance(got, dict) else None      # (an answer that is not an object: skipped)
        item = item[0] if isinstance(item, list) and item else item
        if isinstance(item, dict) and isinstance(item.get("lat"), (int, float)) and \
                isinstance(item.get("long"), (int, float)):
            centres[w.area] = (float(item["lat"]), float(item["long"]))
    if asked:
        from rstools.fsutil import write_json
        write_json(cache, {k: list(v) for k, v in sorted(centres.items())})
    return found, centres


def _places() -> Dict[Tuple[int, int], List[Tuple[float, float, str]]]:
    """Stations and timing points sorted into CELL squares: (east, north, name)."""
    from rstools.network import places as place_list
    from rstools.network import stations as station_list
    cells: Dict[Tuple[int, int], List[Tuple[float, float, str]]] = {}
    for _tip, (name, e, n) in station_list.load().items():
        cells.setdefault((int(e // CELL), int(n // CELL)), []).append((e, n, name))
    for _tip, p in place_list.load().items():
        if p.east and p.north:
            cells.setdefault((int(p.east // CELL), int(p.north // CELL)), []).append((p.east, p.north, p.name))
    return cells


def _nearest(cells, e: float, n: float) -> Optional[Tuple[float, str]]:
    cx, cy = int(e // CELL), int(n // CELL)
    best: Optional[Tuple[float, str]] = None
    for dx in (-1, 0, 1):
        for dy in (-1, 0, 1):
            for pe, pn, name in cells.get((cx + dx, cy + dy), ()):
                d = math.hypot(pe - e, pn - n)
                if best is None or d < best[0]:
                    best = (d, name)
    return best


def stretches(found: Sequence[FloodWarning], centres: Dict[str, Tuple[float, float]], placer,
              near: float = NEAR, cells=None) -> Tuple[List[Stretch], int]:
    """The warnings within `near` metres of a station or timing point, each a disc at its area's centre. Returns
    (the discs, the warnings with no centre known yet)."""
    from rstools.network.grid import BNG, to_grid, wgs84_to_osgb36
    from rstools.network.model import UNIT
    north = getattr(placer.net, "north", 0)
    if not north:
        return [], 0
    cells = cells if cells is not None else _places()
    out: List[Stretch] = []
    unknown = 0
    for w in found:
        centre = centres.get(w.area)
        if centre is None:
            unknown += 1
            continue
        e, n = to_grid(*wgs84_to_osgb36(*centre), BNG)
        close = _nearest(cells, e, n)
        if close is None or close[0] > near:
            continue
        title, meaning, level = SEVERITY[w.severity]
        card = [(f"{title}: {w.description or w.area}", "title"), (meaning, "warn" if w.severity <= 2 else "")]
        card.append((f"Near {close[1]} ({close[0] / 1000:.1f} km)", ""))
        if w.river:
            card.append((w.river, ""))
        if w.raised is not None:
            card.append((f"Raised {w.raised:%d/%m/%Y %H:%M}", ""))
        if w.message:
            card.append((w.message if len(w.message) <= 240 else w.message[:237].rsplit(" ", 1)[0] + "...", ""))
        card.append((CREDIT, ""))
        out.append(Stretch("flood", [(e / UNIT, (north - n) / UNIT)], level, card, FLOOD_COLOURS))
    out.sort(key=lambda s: s.level)
    return out, unknown


def summary(found: Sequence[FloodWarning], shown: Sequence[Stretch], unknown: int) -> str:
    from rstools.naming import plural
    severe = sum(1 for w in found if w.severity <= 2)
    text = (f"Flood warnings: {plural(len(shown), 'warning')} near the railway shown, of "
            f"{plural(len(found), 'warning')} in force in England")
    if severe:
        text += f" ({severe} flood {'warning' if severe == 1 else 'warnings'} or worse)"
    if unknown:
        text += f"; {plural(unknown, 'area')} not placed yet (asked for next time)"
    return text + ". " + CREDIT
