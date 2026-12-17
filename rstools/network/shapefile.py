"""Esri shapefiles (.shp with its .dbf), for Network Rail's track model as the Rail Data Marketplace gives it: a
folder, or the zip it comes in, of four layers (NWR_TrackCentreLines, NWR_TrackNodes, NWR_ELRs, NWR_Waymarks).

Only what those layers use is read: points and polylines (with their Z or M forms, whose extra values are skipped),
and the dBase table's text, number and date fields. A build-time reader (python -m rstools.network.trackmodel); the
app never reads a shapefile while it runs."""
from __future__ import annotations

import os
import struct
import zipfile
import zlib
from typing import Any, Dict, Iterator, List, Optional, Tuple

Point = Tuple[float, float]
Shape = List[List[Point]]                   # a polyline's parts; a point is one part of one point


class ShapefileError(Exception):
    pass


# audit 5: what damaged input raises inside the readers, given as ShapefileError
_DAMAGED = (struct.error, UnicodeDecodeError, IndexError, ValueError, zipfile.BadZipFile, zlib.error,
            NotImplementedError, EOFError)


def _most() -> int:
    from rstools import limits
    return limits.get("TRACK_MODEL_PART_MAX_BYTES")


class Source:
    """A folder of shapefiles, or a zip of them (each file checked against the limit
    TRACK_MODEL_PART_MAX_BYTES, rstools.limits, before it is read)."""

    def __init__(self, path: str) -> None:
        self.path = path
        self.zip: Optional[zipfile.ZipFile] = None
        if os.path.isfile(path) and path.lower().endswith(".zip"):
            from rstools.fsutil import check_zip
            try:
                self.zip = zipfile.ZipFile(path)
                check_zip(self.zip, most_bytes=_most(), what="track model zip")
            except (OSError, *_DAMAGED) as exc:     # audit 5: a refused zip is closed, not left locked
                self.close()
                from rstools.fsutil import UnsafeFileError
                raise ShapefileError(str(exc) if isinstance(exc, UnsafeFileError) else
                                     f"{os.path.basename(path)} could not be read as a track model zip ({exc}).") \
                    from None
        elif not os.path.isdir(path):
            raise ShapefileError(f"This folder or zip could not be found: {path}")

    def _name(self, layer: str, ext: str) -> str:
        want = (layer + ext).casefold()
        names = self.zip.namelist() if self.zip else os.listdir(self.path)
        for n in names:
            if n.replace("\\", "/").rsplit("/", 1)[-1].casefold() == want:
                return n
        raise ShapefileError(f"{layer}{ext} was not found in {os.path.basename(self.path)}.")

    def read(self, layer: str, ext: str) -> bytes:
        name = self._name(layer, ext)
        if self.zip:
            try:
                return self.zip.read(name)
            except _DAMAGED as exc:
                raise ShapefileError(f"{name} could not be read from {os.path.basename(self.path)} ({exc}).") \
                    from None
        full = os.path.join(self.path, name)
        if os.path.getsize(full) > _most():
            raise ShapefileError(f"{name} is larger than any track model layer.")
        with open(full, "rb") as fh:
            return fh.read()

    def has(self, layer: str) -> bool:
        try:
            self._name(layer, ".shp")
            return True
        except ShapefileError:
            return False

    def close(self) -> None:
        if self.zip:
            self.zip.close()


def _shapes(data: bytes) -> Iterator[Optional[Shape]]:
    """Each record's shape, in order (None for a null shape)."""
    if len(data) < 100 or struct.unpack(">i", data[:4])[0] != 9994:
        raise ShapefileError("This is not a shapefile (.shp).")
    pos = 100
    while pos + 8 <= len(data):
        _num, words = struct.unpack(">ii", data[pos:pos + 8])
        if words < 0:                                           # audit 5: would read the same record for ever
            raise ShapefileError("This shapefile (.shp) is damaged: a record has a length below nothing.")
        body = data[pos + 8:pos + 8 + 2 * words]
        pos += 8 + 2 * words
        kind = struct.unpack("<i", body[:4])[0] if len(body) >= 4 else 0
        if kind == 0:
            yield None
        elif kind in (1, 11, 21):                               # a point (PointZ / PointM: x and y read)
            x, y = struct.unpack("<2d", body[4:20])
            yield [[(x, y)]]
        elif kind in (3, 13, 23):                               # a polyline: its box, parts and points
            nparts, npoints = struct.unpack("<2i", body[36:44])
            starts = list(struct.unpack(f"<{nparts}i", body[44:44 + 4 * nparts]))
            at = 44 + 4 * nparts
            xy = struct.unpack(f"<{2 * npoints}d", body[at:at + 16 * npoints])
            pts = [(xy[2 * k], xy[2 * k + 1]) for k in range(npoints)]
            yield [pts[a:b] for a, b in zip(starts, starts[1:] + [npoints])]
        else:
            raise ShapefileError(f"Shape type {kind} is not read (points and lines only).")


def _records(data: bytes, encoding: str) -> Iterator[Dict[str, Any]]:
    """Each row of a dBase table: text stripped, numbers as floats (None when blank), dates as 'YYYYMMDD'."""
    if len(data) < 32:
        raise ShapefileError("This is not a dBase table (.dbf).")
    count, head, size = struct.unpack("<IHH", data[4:12])
    fields: List[Tuple[str, str, int]] = []
    pos = 32
    while pos < head - 1 and data[pos] != 0x0D:
        d = data[pos:pos + 32]
        fields.append((d[:11].split(b"\0")[0].decode("ascii"), chr(d[11]), d[16]))
        pos += 32
    # audit 5: no more rows than the file holds (a count of 0xFFFFFFFF ran on for minutes); a last row cut short is
    # still read, as before
    count = min(count, -(-max(len(data) - head, 0) // size)) if size else 0
    for k in range(count):
        row = data[head + k * size:head + (k + 1) * size]
        if not row or row[:1] == b"*":                          # a deleted row
            continue
        at, rec = 1, {}  # type: Tuple[int, Dict[str, Any]]
        for name, kind, width in fields:
            raw = row[at:at + width].decode(encoding, "replace").strip()
            at += width
            if kind in "FN":
                try:
                    rec[name] = float(raw) if raw else None
                except ValueError:
                    rec[name] = None
            elif kind == "L":
                rec[name] = raw[:1].upper() in ("Y", "T")
            else:
                rec[name] = raw
        yield rec


def layer(source: Source, name: str) -> Iterator[Tuple[Dict[str, Any], Optional[Shape]]]:
    """A layer's rows with their shapes: ({field: value}, shape)."""
    try:
        enc = source.read(name, ".cpg").decode("ascii", "replace").strip() or "utf-8"
        "".encode(enc)
    except (ShapefileError, LookupError, ValueError):        # (audit 5: ValueError for a NUL in the name)
        enc = "latin-1"
    shapes = _shapes(source.read(name, ".shp"))
    records = _records(source.read(name, ".dbf"), enc)
    while True:
        try:
            rec = next(records, None)
            if rec is None:
                return
            shape = next(shapes, None)
        except _DAMAGED as exc:                                 # audit 5: cut or oversized records and headers
            raise ShapefileError(f"{name} is damaged and could not be read ({exc}).") from None
        yield rec, shape


def read_all(path: str, name: str) -> List[Tuple[Dict[str, Any], Optional[Shape]]]:
    """A layer's rows and shapes from a folder or zip, read in one go."""
    src = Source(path)
    try:
        return list(layer(src, name))
    finally:
        src.close()

