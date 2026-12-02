"""What the track maps call the XML's sidings, where the names differ: the Map names list (Settings > Track map names:
an XML location - its name or TIPLOC - and the label the map writes for it, such as 'Streatham Hill Shed' ->
'CARRIAGE SIDINGS'), and tracks picked by hand on the map for a road (right-click it in the track map view), kept per
map page. Both live in the data folder (rstools.branding.settings_dir) and are read again only when changed."""
from __future__ import annotations

import functools
import json
import os
import re
import threading
from typing import Callable, Dict, List, Optional, Tuple, TypeVar

HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_NAMES = os.path.join(HERE, "map_names_default.csv")
COLUMNS = ("XML location", "Map label", "Notes")
_CACHE: Dict[str, Tuple[tuple, object]] = {}


def user_names_path() -> str:
    from rstools.branding import settings_dir
    return os.path.join(settings_dir(), "trackmap_names.csv")


def seen_path() -> str:
    """The built-in rows already offered to the user's copy (so a row the user deletes is not put back)."""
    from rstools.branding import settings_dir
    return os.path.join(settings_dir(), "trackmap_names_seen.json")


OFF = "-"                                           # a Map label of '-': the built-in row for that location is off


def hand_path() -> str:
    from rstools.branding import settings_dir
    return os.path.join(settings_dir(), "trackmap_matches.json")


# rows an earlier built-in list gave that were wrong (XML location, Map label), as compared: dropped from a user's copy
_OLD_ROWS = {("streatham hill shed", "carriage sidings"), ("ltlhwsr", "carriage washing machine")}


def ensure_user_names() -> str:
    """The editable Map names list (made from the built-in one on first use; a copy made by an earlier version gets
    the built-in rows added since it was last brought up to date - not those the user deleted - and loses the
    built-in rows found wrong since)."""
    path = user_names_path()
    if not os.path.exists(path):
        from rstools.fsutil import copy_default
        if not copy_default(DEFAULT_NAMES, path):
            return DEFAULT_NAMES
        _note_seen()
        return path
    _upgrade(path)
    return path


def _default_keys() -> List[str]:
    return sorted({_key(r.get("XML location", "")) for r in _rows(DEFAULT_NAMES)} - {""})


def _seen() -> set:
    try:
        with open(seen_path(), encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, ValueError):
        return set()
    rows = data.get("rows") if isinstance(data, dict) else None
    return {k for k in rows if isinstance(k, str)} if isinstance(rows, list) else set()


def _note_seen() -> None:
    from rstools.fsutil import write_json
    write_json(seen_path(), {"version": 1, "rows": _default_keys()})


def _stale(loc: str, label: str) -> bool:
    return (_key(loc), _key(label)) in _OLD_ROWS


def _upgrade(path: str) -> None:
    rows = _rows(path)
    if not rows and _stamp(path) and _stamp(path)[1] > 0:
        return                                      # unreadable: left as it is
    kept = [r for r in rows if not _stale(r.get("XML location", ""), r.get("Map label", ""))]
    have = {_key(r.get("XML location", "")) for r in kept}
    seen = _seen()
    new = [r for r in _rows(DEFAULT_NAMES) if _key(r.get("XML location", "")) not in have | seen]
    if new or len(kept) != len(rows):
        from rstools.table_rows import Column, write_csv
        if not write_csv(path, [Column(c) for c in COLUMNS], kept + new):
            return
    if seen != set(_default_keys()):
        _note_seen()


def _stamp(path: str) -> tuple:
    try:
        st = os.stat(path)
        return (st.st_mtime_ns, st.st_size)
    except OSError:
        return ()


def _key(text: str) -> str:
    return " ".join((text or "").casefold().split())


_HELD = threading.local()                           # names() as read when a search began (on that thread)
F = TypeVar("F", bound=Callable)


def holding(func: F) -> F:
    """`func` sees one Map names list throughout (read when it starts): a search asks for it thousands of times, and
    checking the files each time took a third of the time to show a place."""
    @functools.wraps(func)
    def run(*args, **kwargs):
        if getattr(_HELD, "names", None) is not None:
            return func(*args, **kwargs)             # (already held by the search that called it)
        _HELD.names = names()
        try:
            return func(*args, **kwargs)
        finally:
            _HELD.names = None
    return run                                       # type: ignore[return-value]


def names() -> Dict[str, str]:
    """{XML location name or TIPLOC (as compared: lower case, single spaces): the map's label for it} - the built-in
    list, with the user's own rows (Settings > Track map names) over it."""
    held = getattr(_HELD, "names", None)
    if held is not None:
        return held
    user = user_names_path()
    has_user = os.path.exists(user)
    paths = [DEFAULT_NAMES] + ([user, seen_path()] if has_user else [])
    stamp = tuple((p,) + _stamp(p) for p in paths)
    got = _CACHE.get("names")
    if got is not None and got[0] == stamp:
        return got[1]                                # type: ignore[return-value]
    from rstools.fsutil import clean_cell
    out: Dict[str, str] = {}
    seen = _seen() if has_user else set()            # built-in rows the user's copy was given: its own say
    for path in paths[:2]:
        for r in _rows(path):
            loc, label = r.get("XML location", "").strip(), r.get("Map label", "").strip()
            if path == DEFAULT_NAMES and _key(loc) in seen:
                continue                             # kept, changed or deleted in the user's copy
            if loc and label == OFF:
                out.pop(_key(loc), None)
            elif loc and label and not _stale(loc, label):
                out[_key(loc)] = str(clean_cell(label))
    _CACHE["names"] = (stamp, out)
    return out


def _rows(path: str) -> List[Dict[str, str]]:
    """The list's rows ([] for a file that cannot be read; checked against the settings size limit)."""
    from rstools import csvfile
    try:
        _headings, rows = csvfile.raw(path, what="track map names list")   # raw: _row needs the surplus fields
    except OSError:
        return []
    return [_row(r) for r in rows]


def _row(r: dict) -> Dict[str, str]:
    """A row read, with any fields past the last column (a comma typed in the Notes without quotes) put back on to
    the Notes."""
    from rstools.csvfile import unguard
    out = {k.strip(): unguard(v.strip()) for k, v in r.items() if isinstance(k, str) and isinstance(v, str)}
    extra = r.get(None)
    if isinstance(extra, list) and extra:
        out[COLUMNS[-1]] = ",".join([out.get(COLUMNS[-1], "")] + [str(x) for x in extra]).strip()
    return out


_ROAD_PLATFORM = re.compile(r"^(?:p|plat|platform)\.?\s*(\d{1,2}[a-z]?|[a-z])$", re.I)


def road_platform(tiploc: str, name: str, road: str) -> str:
    """The platform a road of a station is on the map, where the list gives one for that road alone ('REIGATE DPL'
    -> 'Plat 2': Reigate's Down Passenger Loop is platform 2), or for a location the XML gives no road at ('BCKNMJC'
    -> 'Plat 1': Southern's trains at Beckenham Junction use the platform 1 bay): '2'; else ''."""
    table = names()
    if road:
        label = table.get(_key(f"{tiploc} {road}")) or table.get(_key(f"{name} {road}")) or ""
    else:
        label = table.get(_key(tiploc)) or table.get(_key(name)) or ""
    m = _ROAD_PLATFORM.match(label.strip())
    return m.group(1).upper() if m else ""


AT = " @ "                                          # 'Up Goods Loop @ Southampton Central': the label, at that station
_AT = re.compile(r"(?:^|\s)@\s")   # (or '@ Ashford International' alone: its own platforms)


def _at_split(label: str) -> Tuple[str, str]:
    """A row's label and the station after ' @ ' ('' when none)."""
    parts = _AT.split(label, 1)
    return (parts[0].strip(), parts[1].strip()) if len(parts) == 2 else (label, "")


def map_place(tiploc: str, name: str) -> str:
    """The station a location is at, where its row says so after ' @ ' ('Southampton Up Goods Loop' is at
    Southampton Central: a town with several stations, so not known from its name); '' when not."""
    table = names()
    label = table.get(_key(tiploc)) or table.get(_key(name)) or ""
    return _at_split(label)[1]


def places_named() -> bool:
    """Any row says which station its location is at (so occupancy.parent_of need look)."""
    return any(_at_split(v)[1] for v in names().values())


def map_label(tiploc: str, name: str, road: str = "") -> str:
    """The map's label for a location (by its TIPLOC first, then its name), '' when the list has none; a row for one
    road of it ('REIGATE DPL') first. A '#' in it is the road's number ('NO. # ROAD' for road S3: 'NO. 3 ROAD';
    left out for a road with no number). The station after ' @ ' is not part of the label (map_place)."""
    table = names()
    label = ((table.get(_key(f"{tiploc} {road}")) or table.get(_key(f"{name} {road}")) if road else "")
             or table.get(_key(tiploc)) or table.get(_key(name)) or "")
    label = _at_split(label)[0]
    if "#" in label:
        m = re.search(r"\d+", road or "")
        label = " ".join(label.replace("#", str(int(m.group())) if m else " ").split())
    return label


# --------------------------------------------------------------------------- tracks picked by hand
def _read_hand() -> List[dict]:
    path = hand_path()
    stamp = _stamp(path)
    got = _CACHE.get("hand")
    if got is not None and got[0] == stamp:
        return got[1]                                # type: ignore[return-value]
    rows: List[dict] = []
    if stamp:
        from rstools import limits
        try:
            limits.check_size(path, "SETTINGS_CSV_MAX_BYTES", "track map matches")
            with open(path, encoding="utf-8") as fh:
                data = json.load(fh)
            got = data.get("matches") if isinstance(data, dict) else None
            rows = [r for r in got if isinstance(r, dict)] if isinstance(got, list) else []
        except (OSError, ValueError):
            rows = []
    _CACHE["hand"] = (stamp, rows)
    return rows


def hand_pages() -> List[Tuple[str, int]]:
    """(map, page) of every track picked by hand (kept when the maps are trimmed)."""
    out = []
    for r in _read_hand():
        try:
            out.append((str(r.get("map", "")), int(r.get("page", -1))))
        except (TypeError, ValueError):
            continue
    return out


def hand_matches(map_name: str, page: int) -> Dict[Tuple[str, str], Tuple[float, float]]:
    """{(TIPLOC, road): the point on the page picked for it} on one page of one map."""
    out: Dict[Tuple[str, str], Tuple[float, float]] = {}
    for r in _read_hand():
        try:
            if r.get("map") == map_name and int(r.get("page", -1)) == page:
                out[(str(r.get("loc", "")), str(r.get("road", "")))] = (float(r["at"][0]), float(r["at"][1]))
        except (KeyError, TypeError, ValueError, IndexError):
            continue
    return out


def _save(rows: List[dict]) -> bool:
    from rstools.fsutil import write_json
    ok = write_json(hand_path(), {"version": 1, "matches": rows})
    _CACHE.pop("hand", None)
    return ok


def set_hand(map_name: str, page: int, loc: str, road: str, at: Tuple[float, float], name: str = "") -> bool:
    """Keep the track picked for a road (replacing an earlier pick for it on that page)."""
    rows = [r for r in _read_hand() if not (r.get("map") == map_name and r.get("page") == page
                                            and r.get("loc") == loc and r.get("road") == road)]
    rows.append({"map": map_name, "page": page, "loc": loc, "road": road, "name": name,
                 "at": [round(at[0], 2), round(at[1], 2)]})
    return _save(rows)


def forget_hand(map_name: str, page: int, loc: str, road: str) -> bool:
    rows = _read_hand()
    kept = [r for r in rows if not (r.get("map") == map_name and r.get("page") == page
                                    and r.get("loc") == loc and r.get("road") == road)]
    return _save(kept) if len(kept) != len(rows) else True


def picked_by_hand(map_name: str, page: int, key: Tuple[str, str]) -> Optional[Tuple[float, float]]:
    return hand_matches(map_name, page).get(key)
