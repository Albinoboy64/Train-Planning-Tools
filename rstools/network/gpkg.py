"""Reading a GeoPackage, for the network view's builders (tracks, mileage, infra and basemap) only: the built app
leaves sqlite3 out. One reader of their geometries (audit 4: each builder decoded them its own way), read only and
checked against the blob's length before anything is unpacked, so a damaged geometry is refused as such."""
from __future__ import annotations

import os
import struct
from typing import Collection, List, Optional, Tuple

Ring = List[Tuple[float, float]]
Shape = Tuple[str, List[Ring]]              # ('point', [[(x, y)]]), ('line', [points]), ('area', [outer, holes...])
ENVELOPE = (0, 32, 48, 48, 64)              # bytes of a geometry header's envelope, by the envelope code in its flags
DEEPEST = 32                                # collections nested deeper than this are taken for a damaged geometry


def open_gpkg(path: str):
    """A GeoPackage opened read-only (never made or changed): its address escaped, so a '#' or '?' in the folder's
    name is part of the name (audit 4: 'file:{path}' opened, and made, an empty file instead). Close it when done."""
    import pathlib
    import sqlite3                  # (only to rebuild from the model file: the built app leaves sqlite3 out)
    if not os.path.isfile(path):
        raise OSError(f"{os.path.basename(path)} could not be found.")
    return sqlite3.connect(pathlib.Path(os.path.abspath(path)).as_uri() + "?mode=ro", uri=True)


def shapes(blob: Optional[bytes], kinds: Optional[Collection[int]] = None) -> List[Shape]:
    """The shapes of a GeoPackage geometry in order, a multi-part geometry or collection as its parts; Z and M left
    out. [] for no geometry (None, empty, not a GeoPackage geometry) or one of a type not read (a multipoint, a
    curve); `kinds`: only a geometry whose own type (its outer one) is one of these WKB types (1 a point, 2 a line,
    5 lines...). Raises ValueError for a damaged geometry: a header or count running past its end, or collections
    nested past DEEPEST."""
    if not blob or blob[:2] != b"GP":
        return []
    if len(blob) < 8:
        raise ValueError("A damaged geometry: its header is cut short.")
    code = (blob[3] >> 1) & 7
    at = 8 + (ENVELOPE[code] if code < 5 else 0)
    if kinds is not None and _kind(blob, at)[1] not in kinds:
        return []
    try:
        return _shapes(blob, at, 0)[0]
    except struct.error as exc:
        raise ValueError(f"A damaged geometry ({exc}).") from None


def lines(blob: Optional[bytes]) -> List[Ring]:
    """The line strings of a line or lines geometry (any other type: none)."""
    return [rings[0] for kind, rings in shapes(blob, (2, 5)) if kind == "line"]


def point(blob: Optional[bytes]) -> Optional[Tuple[float, float]]:
    """A point geometry's x and y, or None (no geometry, or another type)."""
    got = shapes(blob, (1,))
    return got[0][1][0][0] if got else None


def _kind(blob: bytes, at: int) -> Tuple[str, int, int]:
    """(byte order, WKB base type, values per point) of the geometry at `at`: ISO WKB's Z, M and ZM types, and
    EWKB's Z and M flags."""
    if at + 5 > len(blob):
        raise ValueError("A damaged geometry: a part runs past its end.")
    order = "<" if blob[at] == 1 else ">"
    kind = struct.unpack_from(order + "I", blob, at + 1)[0]
    base, flag = kind % 1000, kind // 1000
    dims = 2 + (flag in (1, 2)) + (flag == 3) * 2
    if kind & 0x80000000 or kind & 0x40000000:           # (EWKB Z / M flags)
        dims = 2 + bool(kind & 0x80000000) + bool(kind & 0x40000000)
        base = kind & 0xFF
    return order, base, dims


def _count(blob: bytes, order: str, at: int, least: int) -> int:
    """The count at `at`, checked: each of its items takes at least `least` bytes of what is left after it."""
    if at + 4 > len(blob):
        raise ValueError("A damaged geometry: a count runs past its end.")
    n = struct.unpack_from(order + "I", blob, at)[0]
    if n * least > len(blob) - at - 4:
        raise ValueError("A damaged geometry: a count runs past its end.")
    return n


def _shapes(blob: bytes, at: int, depth: int) -> Tuple[List[Shape], Optional[int]]:
    """(the shapes of the geometry at `at`, where the next one starts: None when its type is not read, so its
    length is not known)."""
    if depth > DEEPEST:
        raise ValueError("A damaged geometry: its parts are nested too deep.")
    order, base, dims = _kind(blob, at)
    at += 5

    def points(at: int) -> Tuple[Ring, int]:
        n = _count(blob, order, at, dims * 8)
        vals = struct.unpack_from(f"{order}{n * dims}d", blob, at + 4)
        return [(vals[i * dims], vals[i * dims + 1]) for i in range(n)], at + 4 + n * dims * 8
    out: List[Shape] = []
    if base == 1:
        if at + dims * 8 > len(blob):
            raise ValueError("A damaged geometry: a point runs past its end.")
        vals = struct.unpack_from(f"{order}{dims}d", blob, at)
        out.append(("point", [[(vals[0], vals[1])]]))
        at += dims * 8
    elif base == 2:
        pts, at = points(at)
        out.append(("line", [pts]))
    elif base == 3:
        count = _count(blob, order, at, 4)
        at += 4
        rings: List[Ring] = []
        for _ in range(count):
            ring, at = points(at)
            rings.append(ring)
        out.append(("area", rings))
    elif base in (5, 6, 7):
        count = _count(blob, order, at, 5)
        nxt: Optional[int] = at + 4
        for _ in range(count):
            assert nxt is not None
            part, nxt = _shapes(blob, nxt, depth + 1)
            out += part
            if nxt is None:                 # (a part of a type not read: the rest cannot be found)
                return out, None
        return out, nxt
    else:
        return [], None
    return out, at
