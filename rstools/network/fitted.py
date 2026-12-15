"""The network view's overlay pieces worked out in advance (4.37.25, the owner's choice): the line speeds and
gradients of Network Rail's TPS model fitted onto the tracks drawn (rstools.network.linespeed, about 5.6 s of
Python), OpenStreetMap's electrified lines put on those tracks (rstools.network.overlays, 3.1 s) and the tracks'
curves (0.9 s). Shipped as fitted.json.zst beside this file, each piece's ends in British National Grid metres
(tenths), so they suit a network of any grid origin, with a fingerprint of the files they were made from: when
those change, the app works the pieces out as before until this file is made again (`python -m
rstools.network.fitted`, about 10 seconds; tests/test_network.py fails until it is).

Each source is stored as columns of whole numbers: a piece's start as steps from the end of the piece before (the
pieces of a stretch of track follow on, so most steps are 0), its end as steps from its start, then its four
figures (speeds, grade, value, more) as steps from the piece before's."""
from __future__ import annotations

import hashlib
import json
import os
import sys
from typing import Dict, List, Optional

from rstools import zfile
from rstools.network.linespeed import UNIT, Piece

HERE = os.path.dirname(os.path.abspath(__file__))
FITTED_FILE = os.path.join(HERE, "fitted.json.zst")
INPUTS = ("tps.json.zst", "tracks.json.zst", "review.json.zst", "osm.json.zst")
SOURCES = ("tps", "electric", "curves")
VERSION = 1                     # bumped when the way the pieces are worked out changes (and the file made again)
TENTHS = 10.0                   # a piece's ends are kept to a tenth of a metre

_KEPT: Dict[str, Optional[dict]] = {}


def fingerprint() -> str:
    """What the pieces were made from: the shipped input files' bytes and VERSION."""
    h = hashlib.sha256(f"fitted {VERSION}".encode())
    for name in INPUTS:
        try:
            with open(os.path.join(HERE, name), "rb") as fh:
                h.update(hashlib.sha256(fh.read()).digest())
        except OSError:
            h.update(b"missing")
    return h.hexdigest()


def made(source: str, north: float) -> List[Piece]:
    """One source's pieces worked out now (as the app did before this file was shipped)."""
    from rstools.network import linespeed, overlays
    if source == "tps":
        return linespeed.unpack(linespeed.fitted_packed(north))
    return overlays.made(source, north)


def pack(found: List[Piece], north: float) -> dict:
    """Pieces as columns of whole numbers (see above), their ends in grid metres (tenths)."""
    cols: Dict[str, List[int]] = {k: [] for k in ("e0", "n0", "e1", "n1", "speeds", "grade", "value", "more")}
    pe = pn = 0
    last = [0, 0, 0, 0]
    for p in found:
        e0, n0 = round(p.x0 * UNIT * TENTHS), round((north - p.y0 * UNIT) * TENTHS)
        e1, n1 = round(p.x1 * UNIT * TENTHS), round((north - p.y1 * UNIT) * TENTHS)
        cols["e0"].append(e0 - pe)
        cols["n0"].append(n0 - pn)
        cols["e1"].append(e1 - e0)
        cols["n1"].append(n1 - n0)
        pe, pn = e1, n1
        figures = [p.speeds, p.grade, p.value, p.more]
        for k, v, was in zip(("speeds", "grade", "value", "more"), figures, last):
            cols[k].append(v - was)
        last = figures
    return {"count": len(found), **cols}


def unpack(cols: dict, north: float) -> List[Piece]:
    """pack()'s columns as pieces of a network whose grid starts at `north`."""
    out: List[Piece] = []
    pe = pn = 0
    s = g = v = m = 0
    scale = 1.0 / (UNIT * TENTHS)
    top = north * TENTHS
    for de0, dn0, de1, dn1, ds, dg, dv, dm in zip(cols["e0"], cols["n0"], cols["e1"], cols["n1"], cols["speeds"],
                                                  cols["grade"], cols["value"], cols["more"]):
        e0, n0 = pe + de0, pn + dn0
        pe, pn = e0 + de1, n0 + dn1
        s, g, v, m = s + ds, g + dg, v + dv, m + dm
        out.append(Piece(e0 * scale, (top - n0) * scale, pe * scale, (top - pn) * scale, s, g, v, m))
    return out


def _shipped() -> Optional[dict]:
    """The shipped file's sources when it was made from the files shipped now, else None."""
    if "data" in _KEPT:
        return _KEPT["data"]
    got: Optional[dict] = None
    try:
        with zfile.open_read(FITTED_FILE) as fh:
            data = json.loads(fh.read().decode("utf-8"))
        if isinstance(data, dict) and data.get("made_from") == fingerprint() and isinstance(data.get("sources"),
                                                                                              dict):
            got = data["sources"]
    except (OSError, ValueError, EOFError, TypeError):
        got = None
    _KEPT["data"] = got
    return got


def shipped(source: str, north: float) -> Optional[List[Piece]]:
    """A source's shipped pieces for a network whose grid starts at `north`; None when the file is missing, out of
    date or damaged (the pieces are then worked out as before)."""
    sources = _shipped()
    cols = sources.get(source) if sources else None
    if not isinstance(cols, dict):
        return None
    try:
        from rstools import quietgc
        with quietgc.held():                          # (many small objects, kept: rstools.quietgc)
            return unpack(cols, north)
    except (KeyError, TypeError, ValueError):
        return None


def main(argv: List[str]) -> int:
    from rstools.network import stations
    north = max((n for _name, _e, n in stations.load().values()), default=0.0)
    sources = {s: pack(made(s, north), north) for s in SOURCES}
    data = {"source": "Worked out from the shipped tps, tracks, review and osm files (see their credits)",
            "made_from": fingerprint(), "sources": sources}
    with zfile.open_write(FITTED_FILE) as fh:                  # (the same bytes for the same data)
        fh.write(json.dumps(data, sort_keys=True, separators=(",", ":")).encode("utf-8"))
    _KEPT.clear()
    counts = ", ".join(f"{sources[s]['count']:,} {s}" for s in SOURCES)
    print(f"Note: pieces written to {os.path.basename(FITTED_FILE)}: {counts}.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
