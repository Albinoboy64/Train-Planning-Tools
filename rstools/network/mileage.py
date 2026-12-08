"""Where a place is in Network Rail's own terms: the route (Engineer's Line Reference, ELR) it is on and its mileage
along it, in miles and chains. Made from Network Rail's reference line of each ELR across Great Britain (one line per
route, with the mileage at its two ends, in Network Rail's miles.yards: 21.0683 is 21 miles 683 yards), the mileage
between taken in proportion to the distance along the line, which is good to a few chains. Contains information
from Network Rail's Infrastructure Network Model, released under the Open Government Licence v3.0.

The app ships the lines it needs (mileage.json.gz beside this file), made from Network Rail's GIS release with:

    python -m rstools.network.mileage network-model.gpkg"""
from __future__ import annotations

import gzip
import json
import math
import os
import sys
from typing import Dict, List, Optional, Sequence, Tuple

from rstools import limits
from rstools.network.packing import PACKED, numbers, packed, steps, unsteps

HERE = os.path.dirname(os.path.abspath(__file__))
MILEAGE_FILE = os.path.join(HERE, "mileage.json.gz")
MILE_STEP = 10000                           # stored mileages: ten-thousandths of a mile, whole numbers
YARDS = 1760                                # yards in a mile
CHAIN = 22                                  # yards in a chain
REACH = 150.0                               # metres: a place further than this from an ELR's line is not on it
SIMPLIFY = 8.0                              # metres a shipped reference line may be from Network Rail's
Line = Tuple[str, List[Tuple[float, float, float]]]       # (ELR, [(easting, northing, miles), ...])
_CACHE: Dict[str, List[Line]] = {}


def miles_of(value: Optional[float]) -> Optional[float]:
    """Network Rail's miles.yards (21.0683: 21 miles 683 yards) as miles."""
    if value is None:
        return None
    whole = math.floor(value + 1e-9) if value >= 0 else -math.floor(-value + 1e-9)
    yards = round(abs(value - whole) * 10000)
    return whole + (yards / YARDS if value >= 0 else -yards / YARDS)


def miles_chains(miles: float) -> str:
    """Miles as miles and chains, as the industry writes them: '26m 47ch' (a line's end a few yards before its
    zero, as some are drawn, is 0m 00ch)."""
    chains = max(0, round(miles * YARDS / CHAIN))
    return f"{chains // 80}m {chains % 80:02d}ch"


def from_gpkg(path: str) -> List[Line]:
    """Each ELR's reference line across tracks.BOX (its newest version) with the mileage at every point."""
    from rstools.network.grid import utm30_to_bng
    from rstools.network.tracks import BOX, _clip, _simplify, _wkb_lines
    import sqlite3                  # (only to rebuild from the model file: the built app leaves sqlite3 out)
    db = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    newest: Dict[str, Tuple[float, float, float, bytes]] = {}
    for elr, version, a, b, blob in db.execute("SELECT ELR, VERSION_NU, L_M_FROM, L_M_TO, geom FROM ReferenceLines "
                                               "ORDER BY fid"):
        if blob is None or a is None or b is None or not elr:
            continue
        if elr not in newest or (version or 0) > newest[elr][0]:
            newest[elr] = (version or 0, a, b, blob)
    db.close()
    out: List[Line] = []
    for elr, (_v, a, b, blob) in sorted(newest.items()):
        start, end = miles_of(a), miles_of(b)
        assert start is not None and end is not None
        for raw in _wkb_lines(blob):
            full = [utm30_to_bng(e, n) for e, n in raw]
            run = [0.0]
            for p, q in zip(full, full[1:]):
                run.append(run[-1] + math.dist(p, q))
            total = run[-1] or 1.0
            at = {p: start + (end - start) * d / total for p, d in zip(full, run)}
            for piece in _clip(full, BOX):
                simple = _simplify(piece, SIMPLIFY)
                if len(simple) > 1:
                    out.append((elr, [(round(e), round(n), round(at[(e, n)], 4)) for e, n in simple]))
    return out


def write(lines: Sequence[Line], path: str = MILEAGE_FILE) -> None:
    data = {"source": "Network Rail Infrastructure Network Model, reference lines (OGL v3.0)",
            "packed": PACKED,               # (each line's places as steps, east and north, then its mileages)
            "lines": [[elr, steps([c for e, n, _m in pts for c in (e, n)], 2),
                       steps([m * MILE_STEP for _e, _n, m in pts])] for elr, pts in lines]}
    with gzip.GzipFile(path, "wb", mtime=0) as fh:
        fh.write(json.dumps(data, separators=(",", ":")).encode("utf-8"))


def load(path: str = MILEAGE_FILE) -> List[Line]:
    """The shipped lines ([] when the file is missing or not readable)."""
    if path in _CACHE:
        return _CACHE[path]
    out: List[Line] = []
    try:
        most = limits.get("NETWORK_DATA_MAX_BYTES")
        from rstools.fsutil import read_most
        with gzip.open(path, "rb") as fh:
            unpacked = read_most(fh, most)
        if len(unpacked) <= most:
            data = json.loads(unpacked.decode("utf-8"))
            if packed(data):
                return _keep(path, _unpacked(data.get("lines")))
            for item in (data.get("lines") if isinstance(data, dict) else None) or []:
                if not (isinstance(item, list) and len(item) == 2 and isinstance(item[0], str)
                        and isinstance(item[1], list) and len(item[1]) % 3 == 0 and len(item[1]) >= 6):
                    continue
                flat = item[1]
                if not all(type(v) in (int, float) and math.isfinite(v) for v in flat):
                    continue
                out.append((item[0], [(flat[i], flat[i + 1], flat[i + 2]) for i in range(0, len(flat), 3)]))
    except (OSError, ValueError, EOFError):
        out = []
    return _keep(path, out)


def _keep(path: str, lines: List[Line]) -> List[Line]:
    _CACHE[path] = lines
    return lines


def _unpacked(items: object) -> List[Line]:
    """The lines of a packed file (write); a line not stored so is left out."""
    out: List[Line] = []
    for item in items if isinstance(items, list) else []:
        if not (isinstance(item, list) and len(item) == 3 and isinstance(item[0], str) and numbers(item[1])
                and numbers(item[2]) and len(item[1]) == 2 * len(item[2]) and len(item[2]) >= 2):
            continue
        en, miles = unsteps(item[1], 2), unsteps(item[2])
        out.append((item[0], [(en[2 * i], en[2 * i + 1], miles[i] / MILE_STEP) for i in range(len(miles))]))
    return out


class Mileages:
    """Finds the ELRs a place is on and its mileage on each (in British National Grid metres)."""
    CELL = 2000.0

    def __init__(self, lines: Sequence[Line]):
        self.lines = list(lines)
        self.grid: Dict[Tuple[int, int], List[Tuple[int, int]]] = {}
        for k, (_elr, pts) in enumerate(self.lines):
            for s in range(len(pts) - 1):
                (ax, ay, _m), (bx, by, _n) = pts[s], pts[s + 1]
                for cx in range(int(min(ax, bx) // self.CELL), int(max(ax, bx) // self.CELL) + 1):
                    for cy in range(int(min(ay, by) // self.CELL), int(max(ay, by) // self.CELL) + 1):
                        self.grid.setdefault((cx, cy), []).append((k, s))

    def at(self, east: float, north: float, reach: float = REACH) -> List[Tuple[str, float, float]]:
        """(ELR, miles, metres from it) for each ELR within reach of the place, the nearest first."""
        best: Dict[str, Tuple[float, float]] = {}
        cx, cy = int(east // self.CELL), int(north // self.CELL)
        for gx in (cx - 1, cx, cx + 1):
            for gy in (cy - 1, cy, cy + 1):
                for k, s in self.grid.get((gx, gy), ()):
                    elr, pts = self.lines[k]
                    (ax, ay, am), (bx, by, bm) = pts[s], pts[s + 1]
                    dx, dy = bx - ax, by - ay
                    d2 = dx * dx + dy * dy
                    t = 0.0 if d2 == 0 else max(0.0, min(1.0, ((east - ax) * dx + (north - ay) * dy) / d2))
                    d = math.hypot(east - ax - dx * t, north - ay - dy * t)
                    if d <= reach and (elr not in best or d < best[elr][1]):
                        best[elr] = (am + (bm - am) * t, d)
        return sorted(((elr, m, d) for elr, (m, d) in best.items()), key=lambda x: x[2])

    def place(self, elr: str, miles: float, slack: float = 0.05) -> Optional[Tuple[float, float]]:
        """Where a mileage on an ELR is (easting, northing), or None when the ELR is not shipped or the mileage is
        more than `slack` miles past its ends."""
        if not hasattr(self, "_by_elr"):
            self._by_elr = {e: pts for e, pts in self.lines}
        pts = self._by_elr.get(elr)
        if not pts:
            return None
        for (ax, ay, am), (bx, by, bm) in zip(pts, pts[1:]):
            lo, hi = min(am, bm), max(am, bm)
            if lo <= miles <= hi:
                t = 0.0 if bm == am else (miles - am) / (bm - am)
                return ax + (bx - ax) * t, ay + (by - ay) * t
        ends = [pts[0], pts[-1]]
        near = min(ends, key=lambda p: abs(p[2] - miles))
        return (near[0], near[1]) if abs(near[2] - miles) <= slack else None


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("usage: python -m rstools.network.mileage network-model.gpkg")
    found = from_gpkg(sys.argv[1])
    write(found)
    print(f"{len(found)} route lines, {sum(len(p) for _e, p in found)} points written to {MILEAGE_FILE} "
          f"({os.path.getsize(MILEAGE_FILE) // 1024} KB)")
