"""Every timing point of Great Britain's railway (stations, junctions, sidings, signals that are timing points) with
its place, name and STANOX, from Network Rail's BPLAN geography (LOC records). Live uses it to place any train
Network Rail reports (a TRUST report names a STANOX; a timetable names TIPLOCs), across the whole country, without
the Attune XML. Contains information of Network Rail Infrastructure Limited, released under the Open Government
Licence v3.0.

The app ships it (places.json.gz beside this file), made from a BPLAN geography file with:

    python -m rstools.network.places Geography_YYYYMMDD_to_YYYYMMDD_from_YYYYMMDD.txt"""
from __future__ import annotations

import gzip
import json
import os
import sys
from typing import Dict, NamedTuple, Optional, Sequence

from rstools import limits

HERE = os.path.dirname(os.path.abspath(__file__))
PLACES_FILE = os.path.join(HERE, "places.json.gz")
ATTRIBUTION = ("Timing points: Network Rail BPLAN. Contains information of Network Rail Infrastructure Limited, "
               "released under the Open Government Licence v3.0.")
_CACHE: Dict[str, Dict[str, "Place"]] = {}


class Place(NamedTuple):
    name: str
    east: float
    north: float
    stanox: str


def from_geography(path: str) -> Dict[str, Place]:
    """The timing points of a BPLAN geography file with a place in Great Britain (current records only)."""
    from rstools.network.tracks import BOX
    limits.check_size(path, "BPLAN_MAX_BYTES", "BPLAN file")
    out: Dict[str, Place] = {}
    with open(path, encoding="latin-1", newline="") as fh:
        for line in fh:
            if not line.startswith("LOC\t"):
                continue
            r = line.rstrip("\r\n").split("\t")
            if len(r) < 11 or r[5].strip() or not (r[6].isdecimal() and r[7].isdecimal()):
                continue
            e, n = int(r[6]), int(r[7])
            if not (e and n and BOX[0] <= e <= BOX[2] and BOX[1] <= n <= BOX[3]):
                continue
            out[r[2].strip()] = Place(r[3].strip(), e, n, r[10].strip())
    return dict(sorted(out.items()))


def write(data: Dict[str, Place], path: str = PLACES_FILE) -> None:
    rows = {tip: [p.name, p.east, p.north, p.stanox] for tip, p in data.items()}
    with gzip.GzipFile(path, "wb", mtime=0) as fh:
        fh.write(json.dumps({"source": ATTRIBUTION, "places": rows}, separators=(",", ":"),
                            sort_keys=True).encode("utf-8"))


def load(path: str = PLACES_FILE) -> Dict[str, Place]:
    """The shipped timing points ({} when the file is missing or not readable)."""
    if path in _CACHE:
        return _CACHE[path]
    out: Dict[str, Place] = {}
    try:
        most = limits.get("STATIONS_MAX_BYTES")
        with gzip.open(path, "rb") as fh:
            unpacked = fh.read(most + 1)
        if len(unpacked) <= most:
            data = json.loads(unpacked.decode("utf-8"))
            for tip, row in ((data.get("places") if isinstance(data, dict) else None) or {}).items():
                if (isinstance(row, list) and len(row) == 4 and isinstance(row[0], str) and isinstance(row[3], str)
                        and all(type(v) in (int, float) for v in row[1:3])):
                    out[str(tip)] = Place(row[0], float(row[1]), float(row[2]), row[3])
    except (OSError, ValueError, EOFError):
        out = {}
    _CACHE[path] = out
    return out


def by_stanox(data: Optional[Dict[str, Place]] = None) -> Dict[str, str]:
    """STANOX -> TIPLOC (the first of several sharing one)."""
    out: Dict[str, str] = {}
    for tip, p in (load() if data is None else data).items():
        if p.stanox:
            out.setdefault(p.stanox, tip)
    return out


def main(argv: Sequence[str]) -> int:
    if len(argv) != 1:
        print(__doc__)
        return 2
    data = from_geography(argv[0])
    write(data)
    print(f"{len(data):,} timing points written to {PLACES_FILE} ({os.path.getsize(PLACES_FILE) // 1024} KB)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
