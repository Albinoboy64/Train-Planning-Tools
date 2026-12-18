"""Every timing point of Great Britain's railway (stations, junctions, sidings, signals that are timing points) with
its place, name and STANOX, from Network Rail's BPLAN geography (LOC records). Live uses it to place any train
Network Rail reports (a TRUST report names a STANOX; a timetable names TIPLOCs), across the whole country, without
the Attune XML. Contains information of Network Rail Infrastructure Limited, released under the Open Government
Licence v3.0.

The app ships it (places.json.zst beside this file), made from a BPLAN geography file (the Rail Data Marketplace's
PIF file for the timetable now running, packed or not; see rstools.network.bplan) with:

    python -m rstools.network.places PIFyyyymmdd....txt.gz"""
from __future__ import annotations

import json
import math
import os
import sys
from typing import Dict, List, NamedTuple, Optional, Sequence, Set, Tuple

from rstools import limits, zfile

HERE = os.path.dirname(os.path.abspath(__file__))
PLACES_FILE = os.path.join(HERE, "places.json.zst")
ATTRIBUTION = ("Timing points: Network Rail BPLAN. Contains information of Network Rail Infrastructure Limited, "
               "released under the Open Government Licence v3.0.")
_CACHE: Dict[str, Dict[str, "Place"]] = {}


class Place(NamedTuple):
    name: str
    east: float
    north: float
    stanox: str


NEAR_TRACK = 500.0                  # metres: a timing point further than this from every shipped track is left out
#                                     (BPLAN puts about one in six somewhere else: Amington Jn in the Highlands)
_CELL = 250.0                       # metres: the tracks' places are kept by cells of this size (walked every 100 m)


STATION_OFF = 500.0                 # metres: a station's BPLAN place this far from NaPTAN's is NaPTAN's instead
LINK_ROOM = 1.5                     # a link this many times longer in a straight line than BPLAN's distance ...
LINK_SLACK = 1000.0                 # ... plus this many metres has an end placed wrongly
MOVED_FAR = 1000.0                  # metres: a timing point moved further than this since the shipped file is
#                                     checked against TPS (BPLAN of Dec 2026 put Derby R.T.C. 99 km north)


def _placeholder(value: int) -> bool:
    """A BPLAN easting or northing that only holds a place (one digit over and over: Marks Tey GBRF's 333333,
    222222)."""
    text = str(value)
    return len(text) >= 5 and len(set(text)) == 1


def _too_long(a, b, metres: int) -> bool:
    return math.hypot(a[0] - b[0], a[1] - b[1]) > LINK_ROOM * metres + LINK_SLACK


def _misplaced(at: Dict[str, Tuple[float, float]], links: Dict[str, List[Tuple[str, int]]],
               trusted: Set[str]) -> Set[str]:
    """The timing points whose place disagrees with most of their links to placed neighbours (each link's
    straight distance against BPLAN's along the line: BPLAN gives some junctions the place of one of the same name
    elsewhere, Norwood Jn hundreds of kilometres out). The worst is taken out first, then the rest looked at again,
    so a point placed rightly beside a misplaced one is kept. Those in `trusted` are never taken out."""
    gone: Set[str] = set()

    def score(tip: str) -> Tuple[int, int]:
        ls = [(o, d) for o, d in links.get(tip, ()) if o in at and o not in gone]
        return sum(1 for o, d in ls if _too_long(at[tip], at[o], d)), len(ls)
    scores = {t: score(t) for t in at if t not in trusted and t in links}
    while True:
        worst = max(((bad, bad / total, t) for t, (bad, total) in scores.items() if bad * 2 > total),
                    default=None)
        if worst is None:
            return gone
        tip = worst[2]
        gone.add(tip)
        del scores[tip]
        for o, _d in links.get(tip, ()):
            if o in scores:
                scores[o] = score(o)


def from_geography(path: str, graph=None, known: Optional[Dict[str, Tuple[float, float]]] = None,
                   tps_at: Optional[Dict[str, Tuple[float, float]]] = None) -> Dict[str, Place]:
    """The timing points of a BPLAN geography file with a place in Great Britain (current records only) near a
    track of `graph` (the shipped tracks when None; {} keeps every one). A station is put at its NaPTAN place
    (`known`, TIPLOC -> (east, north): the shipped stations when None) where BPLAN has none or one more than
    STATION_OFF from it; a timing point whose place disagrees with most of its links (_misplaced) is put at TPS's
    place for it (`tps_at`: the shipped TPS when None) where that agrees with them, else left out. A placeholder
    place (_placeholder) is no place."""
    from rstools.network.tracks import BOX
    limits.check_size(path, "BPLAN_MAX_BYTES", "BPLAN file")
    if graph is None:
        from rstools.network import tracks
        graph = tracks.load()
    if known is None:
        from rstools.network import stations
        known = {tip: (st[1], st[2]) for tip, st in stations.load().items()}
    from rstools.network.osm import near_tracks
    near = near_tracks(graph, NEAR_TRACK, cell=_CELL, step=100.0) if graph and graph.get("edges") else None
    rows: Dict[str, Tuple[str, str]] = {}
    at: Dict[str, Tuple[float, float]] = {}
    links: Dict[str, List[Tuple[str, int]]] = {}
    from rstools.network.bplan import file_start, in_force, open_geography
    since = ""
    with open_geography(path) as fh:
        for line in fh:
            if line.startswith("PIF\t"):
                since = file_start(line.rstrip("\r\n").split("\t"))
                continue
            if line.startswith("NWK\t"):
                r = line.rstrip("\r\n").split("\t")
                if len(r) > 10 and in_force(r[7], since) and r[10].strip().isdecimal() and int(r[10]):
                    a, b, metres = r[2].strip(), r[3].strip(), int(r[10])
                    links.setdefault(a, []).append((b, metres))
                    links.setdefault(b, []).append((a, metres))
                continue
            if not line.startswith("LOC\t"):
                continue
            r = line.rstrip("\r\n").split("\t")
            if len(r) < 11 or not in_force(r[5], since):
                continue
            tip = r[2].strip()
            rows[tip] = (r[3].strip(), r[10].strip())
            at.pop(tip, None)
            if not (r[6].isdecimal() and r[7].isdecimal()):
                continue
            e, n = int(r[6]), int(r[7])
            if e and n and BOX[0] <= e <= BOX[2] and BOX[1] <= n <= BOX[3] and not (_placeholder(e) or _placeholder(n)):
                at[tip] = (e, n)
    trusted: Set[str] = set()
    for tip in rows:
        station = known.get(tip)
        if station is not None:
            trusted.add(tip)
            if tip not in at or math.hypot(at[tip][0] - station[0], at[tip][1] - station[1]) > STATION_OFF:
                at[tip] = station
    gone = _misplaced(at, links, trusted)
    if gone:
        if tps_at is None:
            from rstools.network import tps
            tps_at = tps.grid_places()
        for tip in gone:
            del at[tip]
        for tip in sorted(gone):
            there = tps_at.get(tip)
            if there is None:
                continue
            ls = [(o, d) for o, d in links.get(tip, ()) if o in at]
            if ls and sum(1 for o, d in ls if _too_long(there, at[o], d)) * 2 <= len(ls):
                at[tip] = (round(there[0]), round(there[1]))
    out: Dict[str, Place] = {}
    for tip, (east, north) in at.items():
        if near is not None and not near(east, north):
            continue
        name, stanox = rows[tip]
        out[tip] = Place(name, east, north, stanox)
    return dict(sorted(out.items()))


def steady(new: Dict[str, Place], old: Dict[str, Place],
           tps_at: Dict[str, Tuple[float, float]]) -> Tuple[Dict[str, Place], List[str]]:
    """`new` with each timing point that moved more than MOVED_FAR from its place in `old` (the shipped file) put
    back where `old` had it, unless TPS's place for it (`tps_at`) is nearer the new place than the old: a rebuild
    takes BPLAN's corrections and not its new mistakes. Also the TIPLOCs put back where TPS has no place for them
    (to look at by hand)."""
    out = dict(new)
    unsure: List[str] = []
    for tip, p in new.items():
        was = old.get(tip)
        if was is None or math.hypot(p.east - was.east, p.north - was.north) <= MOVED_FAR:
            continue
        there = tps_at.get(tip)
        if there is not None and (math.hypot(p.east - there[0], p.north - there[1])
                                  < math.hypot(was.east - there[0], was.north - there[1])):
            continue
        out[tip] = p._replace(east=was.east, north=was.north)
        if there is None:
            unsure.append(tip)
    return out, unsure


def write(data: Dict[str, Place], path: str = PLACES_FILE) -> None:
    rows = {tip: [p.name, p.east, p.north, p.stanox] for tip, p in data.items()}
    with zfile.open_write(path) as fh:
        fh.write(json.dumps({"source": ATTRIBUTION, "places": rows}, separators=(",", ":"),
                            sort_keys=True).encode("utf-8"))


def load(path: str = PLACES_FILE) -> Dict[str, Place]:
    """The shipped timing points ({} when the file is missing or not readable)."""
    if path in _CACHE:
        return _CACHE[path]
    out: Dict[str, Place] = {}
    try:
        most = limits.get("NETWORK_DATA_MAX_BYTES")
        from rstools.fsutil import read_most
        with zfile.open_read(path) as fh:
            unpacked = read_most(fh, most)
        if len(unpacked) <= most:
            data = json.loads(unpacked.decode("utf-8"))
            for tip, row in ((data.get("places") if isinstance(data, dict) else None) or {}).items():
                if (isinstance(row, list) and len(row) == 4 and isinstance(row[0], str) and isinstance(row[3], str)
                        and all(type(v) in (int, float) for v in row[1:3])):
                    out[str(tip)] = Place(row[0], float(row[1]), float(row[2]), row[3])
    except (OSError, ValueError, EOFError, TypeError, AttributeError):    # (unreadable, or not the list's shape)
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
    old = load()
    if old:
        from rstools.network import tps
        before = data
        data, unsure = steady(data, old, tps.grid_places())
        kept = sorted(tip for tip in data if data[tip] != before[tip])
        if kept:
            print(f"{len(kept)} timing points moved more than {MOVED_FAR / 1000:g} km away from TPS's place: kept "
                  f"where they were: {', '.join(kept)}")
        if unsure:
            print(f"Of those, TPS has no place for {', '.join(unsure)}: look at them by hand.")
    write(data)
    print(f"{len(data):,} timing points written to {PLACES_FILE} ({os.path.getsize(PLACES_FILE) // 1024} KB)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
