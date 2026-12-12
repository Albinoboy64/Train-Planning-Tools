"""Where the railway's stations are: TIPLOC -> name and British National Grid place (metres east and north), from
the Department for Transport's NaPTAN rail stops (atcoAreaCode 910: 'ATCOCode' is 9100 + TIPLOC). Contains public
sector information licensed under the Open Government Licence v3.0.

The app ships the list it needs (stations.json.gz beside this file), made from a NaPTAN download with:

    python -m rstools.network.stations NAPTAN-910.csv

(https://naptan.api.dft.gov.uk/v1/access-nodes?atcoAreaCodes=910&dataFormat=csv)."""
from __future__ import annotations

import csv
import gzip
import json
import math
import os
import re
import sys
from typing import Dict, Tuple

from rstools import limits

HERE = os.path.dirname(os.path.abspath(__file__))
STATIONS_FILE = os.path.join(HERE, "stations.json.gz")
ATTRIBUTION = ("Station locations: NaPTAN, Department for Transport. Contains public sector information licensed "
               "under the Open Government Licence v3.0.")
_CODE = re.compile(r"^9100([A-Z0-9]{3,7})$")
_TAIL = re.compile(r"\s+(rail station|railway station|station)$", re.I)

Station = Tuple[str, float, float]            # (name, easting, northing)

# stations trains call at that NaPTAN does not list yet (a new station still being built), from their published grid
# reference: each is used only while NaPTAN has none of its own
NOT_IN_NAPTAN: Dict[str, Station] = {
    "WIXAMS": ("Wixams", 503700.0, 244300.0),  # TL037443, Midland Main Line between Bedford and Flitwick (Wikipedia)
}
_CACHE: Dict[str, Dict[str, Station]] = {}


def clean_name(name: str) -> str:
    """'Brighton Rail Station' -> 'Brighton' (no control characters)."""
    name = "".join(ch for ch in name if ch.isprintable()).strip()
    return _TAIL.sub("", name).strip()


def from_naptan(path: str) -> Dict[str, Station]:
    """The active rail stations of a NaPTAN CSV (area 910) with a grid place, by TIPLOC."""
    out: Dict[str, Station] = {}
    with open(path, encoding="utf-8-sig", newline="") as fh:
        for row in csv.DictReader(fh):
            m = _CODE.match((row.get("ATCOCode") or "").strip())
            east, north = (row.get("Easting") or "").strip(), (row.get("Northing") or "").strip()
            if not m or not east.isdecimal() or not north.isdecimal() or row.get("Status", "active") != "active":
                continue
            if (row.get("StopType") or "RLY") not in ("RLY", "RSE"):
                continue
            out[m.group(1)] = (clean_name(row.get("CommonName") or m.group(1)), float(east), float(north))
    return out


def write(stations: Dict[str, Station], path: str = STATIONS_FILE) -> None:
    data = {"source": ATTRIBUTION, "stations": {k: [n, int(e), int(nn)] for k, (n, e, nn) in sorted(stations.items())}}
    from rstools.fsutil import atomic_path
    with (atomic_path(path) as tmp, open(tmp, "xb") as raw,                # (written safely, with no file name or
          gzip.GzipFile(filename="", mode="wb", fileobj=raw, mtime=0) as fh):         # time in the gzip header)
        fh.write(json.dumps(data, separators=(",", ":")).encode("utf-8"))


def load(path: str = STATIONS_FILE) -> Dict[str, Station]:
    """The shipped stations by TIPLOC ({} when the file is missing or not readable)."""
    if path in _CACHE:
        return _CACHE[path]
    out: Dict[str, Station] = {}
    try:
        most = limits.get("STATIONS_MAX_BYTES")
        from rstools.fsutil import read_most
        with gzip.open(path, "rb") as fh:
            unpacked = read_most(fh, most)              # never more than the limit, however far it unpacks
        if len(unpacked) <= most:
            data = json.loads(unpacked.decode("utf-8"))
            raw = data.get("stations") if isinstance(data, dict) else None
            for k, v in (raw.items() if isinstance(raw, dict) else ()):
                if isinstance(k, str) and isinstance(v, list) and len(v) == 3 and isinstance(v[0], str) \
                        and all(type(x) in (int, float) and math.isfinite(x) for x in v[1:]):
                    out[k] = (v[0], float(v[1]), float(v[2]))
    except (OSError, ValueError, EOFError):
        out = {}
    if path == STATIONS_FILE:                          # (the shipped list: with the stations NaPTAN lacks)
        for tip, place in NOT_IN_NAPTAN.items():
            out.setdefault(tip, place)
    _CACHE[path] = out
    return out


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("usage: python -m rstools.network.stations NAPTAN-910.csv")
    found = from_naptan(sys.argv[1])
    write(found)
    print(f"{len(found)} stations written to {STATIONS_FILE}")
