"""The railway's own details for the network view when zoomed in: points and diamond crossings (where three or four
track links meet), buffer stops and track ends (where one ends), and quarter-mile posts with their ELR and mileage
in miles (the posts of a route measured in kilometres, such as High Speed 1's TRL, turned into miles), from Network
Rail's Infrastructure Network Model (VectorNodes and Waymarks), in British National Grid metres.
Contains information released under the Open Government Licence v3.0.

The app ships what it needs (infra.json.gz beside this file), made from network-model.gpkg with:

    python -m rstools.network.infra network-model.gpkg

Only details inside tracks.BOX are kept, and only the mileposts near a shipped track (so rebuild tracks.json.gz
first)."""
from __future__ import annotations

import gzip
import json
import math
import os
import struct
import sys
from typing import Dict, List, Optional, Sequence, Tuple

from rstools import limits

HERE = os.path.dirname(os.path.abspath(__file__))
INFRA_FILE = os.path.join(HERE, "infra.json.gz")
ATTRIBUTION = ("Points, buffer stops and mileposts: Network Rail Infrastructure Network Model. Contains information "
               "released under the Open Government Licence v3.0.")
POST_NEAR = 40.0                    # metres: a milepost further than about this from every shipped track is left out
_CACHE: Dict[str, dict] = {}


def _point(blob: bytes) -> Optional[Tuple[float, float]]:
    """A GeoPackage point's x and y (any Z or M dropped), or None."""
    if not blob or blob[:2] != b"GP":
        return None
    flags = blob[3]
    kind = (flags >> 1) & 7
    at = 8 + ((0, 32, 48, 48, 64)[kind] if kind < 5 else 0)
    order = "<" if blob[at] == 1 else ">"
    if struct.unpack_from(order + "I", blob, at + 1)[0] % 1000 != 1:
        return None
    return struct.unpack_from(order + "dd", blob, at + 5)


def from_gpkg(path: str, graph: Optional[dict] = None) -> dict:
    """{"points": [[e, n, links], ...] (3: a set of points, 4: a diamond or crossover), "ends": [[e, n], ...],
    "posts": [[e, n, ELR, miles], ...]} inside BOX, rounded to the metre (miles to the yard). Given the tracks'
    graph, a milepost more than about POST_NEAR metres from every track (a closed line's) is left out."""
    from rstools.network.grid import utm30_to_bng
    from rstools.network.mileage import post_miles
    from rstools.network.tracks import BOX

    def inside(p: Tuple[float, float]) -> bool:
        return BOX[0] <= p[0] <= BOX[2] and BOX[1] <= p[1] <= BOX[3]
    import sqlite3                  # (only to rebuild from the model file: the built app leaves sqlite3 out)
    db = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    points: List[list] = []
    ends: List[list] = []
    posts: List[list] = []
    try:
        for links, blob in db.execute("SELECT CONNECTED_, geom FROM VectorNodes"):
            xy = _point(blob)
            if xy is None or links not in (1, 3, 4):
                continue
            e, n = utm30_to_bng(*xy)
            if not inside((e, n)):
                continue
            (ends.append([round(e), round(n)]) if links == 1 else points.append([round(e), round(n), int(links)]))
        for elr, system, value, blob in db.execute("SELECT ELR, M_SYSTEM, WAYMARK_VA, geom FROM Waymarks"):
            xy = _point(blob)
            if xy is None or not elr or value is None:
                continue
            e, n = utm30_to_bng(*xy)
            miles = post_miles(float(value), system)          # (a route measured in kilometres has km posts)
            if inside((e, n)) and math.isfinite(miles):
                posts.append([round(e), round(n), str(elr).strip(), round(miles, 4)])
    finally:
        db.close()
    if graph is not None:
        from rstools.network.osm import near_tracks
        near = near_tracks(graph, POST_NEAR)
        posts = [p for p in posts if near(p[0], p[1])]
    return {"points": sorted(points), "ends": sorted(ends), "posts": sorted(posts)}


def write(data: dict, path: str = INFRA_FILE) -> None:
    with gzip.GzipFile(path, "wb", mtime=0) as fh:
        fh.write(json.dumps({"source": ATTRIBUTION, **data}, separators=(",", ":")).encode("utf-8"))


def load(path: str = INFRA_FILE) -> dict:
    """The shipped details ({"points": [], "ends": [], "posts": []} when missing or not readable)."""
    if path in _CACHE:
        return _CACHE[path]
    out: dict = {"points": [], "ends": [], "posts": []}
    try:
        most = limits.get("NETWORK_DATA_MAX_BYTES")
        from rstools.fsutil import read_most
        with gzip.open(path, "rb") as fh:
            unpacked = read_most(fh, most)
        if len(unpacked) <= most:
            data = json.loads(unpacked.decode("utf-8"))
            if isinstance(data, dict) and all(isinstance(data.get(k), list) for k in out):
                out = {k: [r for r in data[k] if _row_ok(r, _SHAPES[k])] for k in out}
    except (OSError, ValueError, EOFError):
        pass
    _CACHE[path] = out
    return out


_SHAPES = {"points": "nni", "ends": "nn", "posts": "nnsn"}     # each kind's row: n a number, i a whole one, s text


def _row_ok(row: object, shape: str) -> bool:
    """Whether a row read from a shipped file has the shape it should (a damaged row is left out)."""
    if not isinstance(row, list) or len(row) != len(shape):
        return False
    for v, s in zip(row, shape):
        if s == "s":
            if not isinstance(v, str):
                return False
        elif type(v) not in ((int,) if s == "i" else (int, float)) or not math.isfinite(v):
            return False
    return True


def main(argv: Sequence[str]) -> int:
    if len(argv) != 1:
        print(__doc__)
        return 2
    from rstools.network import tracks
    data = from_gpkg(argv[0], tracks.load())               # (so rebuild tracks.json.gz first)
    write(data)
    print(f"{len(data['points']):,} points and crossings, {len(data['ends']):,} track ends and "
          f"{len(data['posts']):,} mileposts written to {INFRA_FILE} ({os.path.getsize(INFRA_FILE) // 1024} KB)")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
