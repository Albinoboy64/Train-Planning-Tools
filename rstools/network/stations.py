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
import os
import re
import sys
from typing import Dict, Tuple

HERE = os.path.dirname(os.path.abspath(__file__))
STATIONS_FILE = os.path.join(HERE, "stations.json.gz")
ATTRIBUTION = ("Station locations: NaPTAN, Department for Transport. Contains public sector information licensed "
               "under the Open Government Licence v3.0.")
_CODE = re.compile(r"^9100([A-Z0-9]{3,7})$")
_TAIL = re.compile(r"\s+(rail station|railway station|station)$", re.I)
MAX_BYTES = 2 * 1024 * 1024                   # (the shipped list is ~60 KB; a larger one is not read)

Station = Tuple[str, float, float]            # (name, easting, northing)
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
    with gzip.open(path, "wt", encoding="utf-8") as fh:
        json.dump(data, fh, separators=(",", ":"))


def load(path: str = STATIONS_FILE) -> Dict[str, Station]:
    """The shipped stations by TIPLOC ({} when the file is missing or not readable)."""
    if path in _CACHE:
        return _CACHE[path]
    out: Dict[str, Station] = {}
    try:
        if os.path.getsize(path) <= MAX_BYTES:
            with gzip.open(path, "rt", encoding="utf-8") as fh:
                raw = json.load(fh).get("stations", {})
            for k, v in raw.items():
                if isinstance(k, str) and isinstance(v, list) and len(v) == 3 and isinstance(v[0], str) \
                        and all(isinstance(x, (int, float)) for x in v[1:]):
                    out[k] = (v[0], float(v[1]), float(v[2]))
    except (OSError, ValueError, EOFError):
        out = {}
    _CACHE[path] = out
    return out


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("usage: python -m rstools.network.stations NAPTAN-910.csv")
    found = from_naptan(sys.argv[1])
    write(found)
    print(f"{len(found)} stations written to {STATIONS_FILE}")
