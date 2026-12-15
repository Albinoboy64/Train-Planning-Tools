"""The shipped details (points, buffer stops, mileposts, signals, crossings, platforms, tunnels, bridges) that are not
near a track drawn, worked out once when the data is built, so the network view need not check every detail against
every track of Great Britain the first time it is zoomed in (osm.near_tracks: about a second, in a helper process).

The list is kept with a fingerprint of the four files it was made from (tracks, review, infra, osm). When any of them
changes, the fingerprint no longer matches and the view checks the details itself as before, so a list left behind
by a rebuild is never used. Rebuild it after any of those files: `python -m rstools.network.detailoff`."""
from __future__ import annotations

import hashlib
import json
import os
import sys
from typing import Dict, List, Optional
from rstools import zfile

HERE = os.path.dirname(os.path.abspath(__file__))
OFF_FILE = os.path.join(HERE, "detail_off.json.zst")
INPUTS = ("tracks.json.zst", "review.json.zst", "infra.json.zst", "osm.json.zst")
POINT_KINDS = {"points": "infra", "ends": "infra", "posts": "infra", "signals": "osm", "crossings": "osm"}
LINE_KINDS = ("platforms", "tunnels", "bridges")

_KEPT: Dict[str, Optional[Dict[str, List[int]]]] = {}


def fingerprint(folder: str = HERE) -> str:
    """The four input files' SHA-256 together ('' when one is missing): a few milliseconds."""
    digest = hashlib.sha256()
    for name in INPUTS:
        try:
            with open(os.path.join(folder, name), "rb") as fh:
                digest.update(fh.read())
        except OSError:
            return ""
    return digest.hexdigest()


def make() -> dict:
    """Which details of the shipped files are not near a track drawn: {"made_from": fingerprint, "off": {kind: [the
    detail's number in its list as the reader loads it]}}."""
    from . import infra, model, osm, review, tracks
    graph = tracks.load()
    near = osm.near_tracks(review.shown(graph), model.NEAR_TRACK, cell=model._TRACK_CELL, step=10.0)
    files = {"infra": infra.load(), "osm": osm.load()}
    off: Dict[str, List[int]] = {}
    for kind, source in POINT_KINDS.items():
        off[kind] = [n for n, row in enumerate(files[source].get(kind, [])) if not near(row[0], row[1])]
    for kind in LINE_KINDS:
        off[kind] = [n for n, (flat, _name) in enumerate(files["osm"].get(kind, []))
                     if not any(near(flat[i], flat[i + 1]) for i in range(0, len(flat) - 1, 2))]
    return {"made_from": fingerprint(), "off": off}


def off_rails() -> Optional[Dict[str, List[int]]]:
    """The shipped list ({kind: numbers}) when it was made from the files shipped now, else None (check them)."""
    if "off" in _KEPT:
        return _KEPT["off"]
    got: Optional[Dict[str, List[int]]] = None
    try:
        with zfile.open_read(OFF_FILE) as fh:
            data = json.loads(fh.read().decode("utf-8"))
        off = data.get("off") if isinstance(data, dict) else None
        if (isinstance(off, dict) and data.get("made_from") == fingerprint()
                and all(isinstance(off.get(k), list) for k in (*POINT_KINDS, *LINE_KINDS))):
            got = {k: [int(n) for n in off[k]] for k in (*POINT_KINDS, *LINE_KINDS)}
    except (OSError, ValueError, EOFError, TypeError):
        got = None
    _KEPT["off"] = got
    return got


def main(argv: List[str]) -> int:
    data = make()
    with zfile.open_write(OFF_FILE) as fh:          # (the same bytes for the same data)
        fh.write(json.dumps(data, sort_keys=True, separators=(",", ":")).encode("utf-8"))
    _KEPT.clear()
    count = sum(len(v) for v in data["off"].values())
    print(f"Note: {count} details are not near a track drawn; written to {os.path.basename(OFF_FILE)}.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
