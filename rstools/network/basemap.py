"""The background map under the network (Show): land and sea, towns, lakes, rivers, motorways and main roads, and
place names, made small from Ordnance Survey's OS Open Zoomstack (Contains OS data (c) Crown copyright and database
right, released under the Open Government Licence v3.0).

The app ships it (basemap.json.gz beside this file), made from OS_Open_Zoomstack.gpkg (British National Grid) with:

    python -m rstools.network.basemap OS_Open_Zoomstack.gpkg

Shapes are simplified (SIMPLIFY metres) and stored in tens of metres; islands, towns and lakes smaller than their
least area are left out. The window draws it with Qt's painter for the part in view (tpt_qt.trackmap.basemap)."""
from __future__ import annotations

import gzip
import json
import os
import struct
import sys
from itertools import accumulate
from typing import Dict, Iterator, List, Optional, Sequence, Tuple

from rstools import jsonparts, limits, quietgc

HERE = os.path.dirname(os.path.abspath(__file__))
BASEMAP_FILE = os.path.join(HERE, "basemap.json.gz")
ATTRIBUTION = ("Background map: Contains OS data (c) Crown copyright and database right. OS Open Zoomstack, released "
               "under the Open Government Licence v3.0.")
STEP = 10                           # metres: the stored unit
# layer: (table, types kept (None: all), simplify metres, least area (square metres) for a shape, kind)
LAYERS = {
    "land": ("land", None, 40.0, 200_000.0, "area"),
    "urban": ("urban_areas", None, 40.0, 0.0, "area"),
    "water": ("surfacewater", ("National", "Regional"), 30.0, 50_000.0, "area"),
    "parks": ("national_parks", None, 150.0, 0.0, "area"),
    "rivers": ("waterlines", ("National", "Regional"), 40.0, 0.0, "line"),
    "motorways": ("roads_national", ("Motorway",), 30.0, 0.0, "line"),
    "primary": ("roads_national", ("Primary",), 40.0, 0.0, "line"),
}
NAMES = ("Capital", "City", "Town", "Suburban Area", "Village")
Ring = List[Tuple[float, float]]
_CACHE: Dict[str, dict] = {}


# ------------------------------------------------------------------------------------------- reading the GeoPackage
def _wkb(blob: bytes) -> Iterator[Tuple[str, List[Ring]]]:
    """The shapes of a GeoPackage geometry: ('line', [points]) or ('area', [outer ring, holes...]); Z and M left
    out."""
    if blob[:2] != b"GP":
        return
    flags = blob[3]
    envelope = (0, 32, 48, 48, 64)[(flags >> 1) & 7] if ((flags >> 1) & 7) < 5 else 0
    yield from _shapes(blob, 8 + envelope)[0]


def _shapes(blob: bytes, at: int) -> Tuple[List[Tuple[str, List[Ring]]], int]:
    order = "<" if blob[at] == 1 else ">"
    kind = struct.unpack_from(order + "I", blob, at + 1)[0]
    base, flag = kind % 1000, kind // 1000
    dims = 2 + (flag in (1, 2)) + (flag == 3) * 2
    if kind & 0x80000000 or kind & 0x40000000:           # (EWKB Z / M flags)
        dims = 2 + bool(kind & 0x80000000) + bool(kind & 0x40000000)
        base = kind & 0xFF
    at += 5

    def points(at: int) -> Tuple[Ring, int]:
        n = struct.unpack_from(order + "I", blob, at)[0]
        vals = struct.unpack_from(order + "d" * (n * dims), blob, at + 4)
        return [(vals[i * dims], vals[i * dims + 1]) for i in range(n)], at + 4 + n * dims * 8
    out: List[Tuple[str, List[Ring]]] = []
    if base == 1:
        vals = struct.unpack_from(order + "d" * dims, blob, at)
        out.append(("point", [[(vals[0], vals[1])]]))
        at += dims * 8
    elif base == 2:
        pts, at = points(at)
        out.append(("line", [pts]))
    elif base == 3:
        rings = struct.unpack_from(order + "I", blob, at)[0]
        at += 4
        got = []
        for _ in range(rings):
            ring, at = points(at)
            got.append(ring)
        out.append(("area", got))
    elif base in (5, 6, 7):
        count = struct.unpack_from(order + "I", blob, at)[0]
        at += 4
        for _ in range(count):
            part, at = _shapes(blob, at)
            out += part
    return out, at


def _area(ring: Ring) -> float:
    return abs(sum(x1 * y2 - x2 * y1 for (x1, y1), (x2, y2) in zip(ring, ring[1:] + ring[:1]))) / 2


def _pack(ring: Ring) -> List[int]:
    """A ring or line in tens of metres, each point after the first as its step from the one before (smaller
    numbers, which pack better); repeated points left out."""
    out: List[int] = []
    last: Optional[Tuple[int, int]] = None
    for x, y in ring:
        ix, iy = round(x / STEP), round(y / STEP)
        if last is None:
            out += [ix, iy]
        elif (ix, iy) != last:
            out += [ix - last[0], iy - last[1]]
        else:
            continue
        last = (ix, iy)
    return out


def unpack(flat: Sequence[int]) -> Ring:
    """A stored ring or line in metres (British National Grid)."""
    return [(x * STEP, y * STEP) for x, y in zip(accumulate(flat[0::2]), accumulate(flat[1::2]), strict=False)]


def from_gpkg(path: str) -> dict:
    """The background's layers and names from OS_Open_Zoomstack.gpkg: {layer: [[packed ring or line, ...] for each
    shape], "names": [[e, n, kind, name], ...]}."""
    import sqlite3                  # (only to make the background: the built app leaves sqlite3 out)
    from rstools.network.tracks import _simplify
    db = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    out: dict = {}
    for layer, (table, types, tol, least, kind) in LAYERS.items():
        shapes = []
        sql = f'SELECT geom FROM "{table}"' + (f" WHERE type IN ({','.join('?' * len(types))})" if types else "")
        for (blob,) in db.execute(sql, types or ()):
            if blob is None:
                continue
            for got_kind, rings in _wkb(blob):
                if kind == "area" and got_kind == "area":
                    if least and _area(rings[0]) < least:
                        continue
                    kept = [_pack(_simplify(r, tol)) for r in rings if not least or _area(r) >= least / 4]
                    kept = [r for r in kept if len(r) >= 6]
                    if kept:
                        shapes.append(kept)
                elif kind == "line" and got_kind == "line":
                    line = _pack(_simplify(rings[0], tol))
                    if len(line) >= 4:
                        shapes.append([line])
        out[layer] = shapes
    names = []
    marks = ",".join("?" * len(NAMES))
    for blob, kind, name in db.execute(f'SELECT geom, type, name1 FROM "names" WHERE type IN ({marks})', NAMES):
        for _k, rings in _wkb(blob or b""):
            if rings and rings[0] and name:
                x, y = rings[0][0]
                names.append([round(x), round(y), NAMES.index(kind), name])
    db.close()
    out["names"] = sorted(names, key=lambda r: (r[2], r[3], r[0], r[1]))
    return out


def write(data: dict, path: str = BASEMAP_FILE) -> None:
    with gzip.GzipFile(path, "wb", mtime=0) as fh:
        fh.write(json.dumps({"source": ATTRIBUTION, "step": STEP, **data}, separators=(",", ":"),
                            sort_keys=True).encode("utf-8"))


def load(path: str = BASEMAP_FILE, keep: bool = True) -> dict:
    """The shipped background ({} when it is missing or not readable): each layer's shapes as rings in metres, and
    the names as (e, n, kind, name), kind 0 a capital to 4 a village. keep=False reads it afresh and does not keep
    it: the window turns it into painter paths once and needs it no longer (kept, it holds some 150 MB)."""
    if keep and path in _CACHE:
        return _CACHE[path]
    out: dict = {}
    with quietgc.held():                            # (no collection meanwhile: rstools.quietgc)
        try:
            most = limits.get("BASEMAP_MAX_BYTES")
            from rstools.fsutil import read_most
            with gzip.open(path, "rb") as fh:
                unpacked = read_most(fh, most)
            if len(unpacked) <= most:
                data = jsonparts.loads(unpacked.decode("utf-8"))   # (in parts: rstools.jsonparts)
                if isinstance(data, dict) and data.get("step") == STEP:
                    for layer in LAYERS:
                        out[layer] = [[unpack(r) for r in shape if isinstance(r, list)]
                                      for shape in data.get(layer, []) if isinstance(shape, list)]
                    out["names"] = [tuple(n) for n in data.get("names", [])
                                    if isinstance(n, list) and len(n) == 4 and isinstance(n[3], str)]
        except (OSError, ValueError, EOFError, TypeError):
            out = {}
    if keep:
        _CACHE[path] = out
    return out


def main(argv: Sequence[str]) -> int:
    if len(argv) != 1:
        print(__doc__)
        return 2
    data = from_gpkg(argv[0])
    write(data)
    print(", ".join(f"{len(data[k]):,} {k}" for k in list(LAYERS) + ["names"]) + f" written to {BASEMAP_FILE} "
          f"({os.path.getsize(BASEMAP_FILE) // 1024} KB)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
