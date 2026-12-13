"""The railway details OpenStreetMap has for the network view when zoomed in: signals with their numbers, level
crossings, platforms, tunnels and bridges, and how each line is electrified (overhead or third rail, and its
voltage), in British National Grid metres. The tracks drawn are Network Rail's only (tracks.py), the ones the trains
follow; OpenStreetMap's own tracks, drawn where Network Rail's model has none until 4.37.4, were left out as copies
beside Network Rail's and stubs to nowhere (the owner's choice, 13 Dec 2026). Data (c) OpenStreetMap contributors,
available under the Open Database Licence (ODbL); the layer made from it is too.

The app ships what it needs (osm.json.gz beside this file), made from OpenStreetMap extracts in the PBF format
(Geofabrik's county files) with:

    python -m rstools.network.osm FILE.osm.pbf [FILE.osm.pbf ...]

Tunnels, bridges and platforms away from every track drawn are left out (on_tracks); the platforms left are lined
up with the tracks drawn (platfit), and the tunnels and bridges put on them (onrails: OpenStreetMap maps them along
its own tracks, some metres off, where each looked like another track), as are the signals and level crossings.
`python -m rstools.network.osm --tidy` makes these on a layer built before them.

The PBF files are read here with a small reader of their own (protocol buffer fields and zlib, no other package):
only blocks holding railway features are looked at closely. Only features inside tracks.BOX are kept."""
from __future__ import annotations

import gzip
import json
import math
import os
import struct
import sys
import zlib
from typing import Any, Callable, Dict, Iterator, List, Sequence, Set, Tuple

from rstools import jsonparts, limits, quietgc
from rstools.network import onrails, platfit
from rstools.network.packing import PACKED, numbers, packed, steps, unsteps

HERE = os.path.dirname(os.path.abspath(__file__))
OSM_FILE = os.path.join(HERE, "osm.json.gz")
ATTRIBUTION = ("Signals, level crossings, platforms, tunnels, bridges and electrification: (c) OpenStreetMap "
               "contributors, under the Open Database Licence (openstreetmap.org/copyright).")
KINDS = ("signals", "crossings", "platforms", "tunnels", "bridges", "electric")
LINES = ("platforms", "tunnels", "bridges", "electric")     # (kinds stored as lines: [[e, n, ...], ...])
ELECTRIC = {"contact_line": "o", "rail": "r", "4th_rail": "4", "yes": "?"}   # how a line is electrified: overhead,
#                                     third rail, fourth rail, or not said (OpenStreetMap's electrified=)
ELECTRIC_STEP = 5.0                 # metres: an electrified line's points kept to within this of its way
_FINE = 4.0                         # metres: the shipped tracks' places are kept by cells of this size
ON_TRACK = 30.0                     # metres: a signal or level crossing further than about this from every track
#                                     shipped is left out: most are on heritage or closed lines; so is a
#                                     platform with no part this near one, and a tunnel or bridge less than ...
ON_TRACK_SHARE = 0.5                # ... this share of it near (the Metro's, the DLR's, Metrolink's, heritage lines')
PLATFORM_NEAR = 8.0                 # metres: a platform with no part about this near a track is beside none (its
#                                     edge is 1.6 m from its track; one 38 m off at Gospel Oak was drawn alone)
SAME_SIGNAL = 2.0                   # metres: signals this near each other are one mapped twice
_CACHE: Dict[str, dict] = {}


# ------------------------------------------------------------------------------------------- protocol buffers
def _varint(buf: bytes, i: int) -> Tuple[int, int]:
    shift = result = 0
    while True:
        b = buf[i]
        i += 1
        result |= (b & 0x7F) << shift
        if b < 0x80:
            return result, i
        shift += 7


def _fields(buf: bytes) -> Iterator[Tuple[int, int, Any]]:
    """(field number, wire type, value) of a message: an int for varints, bytes for length-delimited fields."""
    i, n = 0, len(buf)
    while i < n:
        key, i = _varint(buf, i)
        field, wire = key >> 3, key & 7
        if wire == 0:
            v, i = _varint(buf, i)
            yield field, wire, v
        elif wire == 2:
            size, i = _varint(buf, i)
            if i + size > n:
                raise ValueError("a field runs past the end of its message")
            yield field, wire, buf[i:i + size]
            i += size
        elif wire == 1:
            yield field, wire, buf[i:i + 8]
            i += 8
        elif wire == 5:
            yield field, wire, buf[i:i + 4]
            i += 4
        else:
            raise ValueError("an OpenStreetMap file with a field this reader does not know")


def _packed(buf: bytes) -> List[int]:
    out, i, n = [], 0, len(buf)
    while i < n:
        v, i = _varint(buf, i)
        out.append(v)
    return out


def _zig(v: int) -> int:
    return (v >> 1) ^ -(v & 1)


def _deltas(buf: bytes) -> List[int]:
    out, total = [], 0
    for v in _packed(buf):
        total += _zig(v)
        out.append(total)
    return out


def _blocks(path: str) -> Iterator[bytes]:
    """Each OSMData block of a PBF file, unpacked. A header over PBF_HEADER_MAX_BYTES (rstools.limits), a block over
    PBF_BLOB_MAX_BYTES (packed or unpacked), a block unpacking to another size than it says, or a file cut short
    raises ValueError."""
    name = os.path.basename(path)
    most = limits.get("PBF_BLOB_MAX_BYTES")

    def bad(why: str) -> ValueError:
        return ValueError(f"'{name}' could not be read as an OpenStreetMap PBF file ({why}). Download it again.")
    with open(path, "rb") as fh:
        while True:
            head = fh.read(4)
            if not head:
                return
            if len(head) < 4:
                raise bad("it is cut short")
            size = struct.unpack(">I", head)[0]
            if size > limits.get("PBF_HEADER_MAX_BYTES"):
                raise bad("a block's header is too large")
            header = fh.read(size)
            if len(header) < size:
                raise bad("it is cut short")
            kind, length = "", 0
            try:
                for f, w, v in _fields(header):
                    _wire(f, w, {1: 2, 3: 0})
                    if f == 1:
                        kind = bytes(v).decode("ascii", "replace")
                    elif f == 3:
                        length = int(v)
            except (IndexError, ValueError, TypeError, OverflowError):
                raise bad("a block's header is damaged") from None
            if length > most:
                raise bad(f"a block is larger than {limits.size_text(most)}")
            blob = fh.read(length)
            if len(blob) < length:
                raise bad("it is cut short")
            if kind != "OSMData":
                continue
            raw, said, over = b"", -1, False
            try:
                for f, w, v in _fields(blob):
                    _wire(f, w, {1: 2, 2: 0, 3: 2})
                    if f == 1:
                        raw = bytes(v)
                    elif f == 2:
                        said = int(v)
                    elif f == 3:
                        unpack = zlib.decompressobj()
                        raw = unpack.decompress(bytes(v), most)
                        over = over or bool(unpack.unconsumed_tail) or len(raw) >= most and not unpack.eof
                        if not over and not unpack.eof:
                            raise ValueError("a block's packed data is cut short")
            except (IndexError, ValueError, TypeError, OverflowError, zlib.error):
                raise bad("a block is damaged") from None
            if over:
                raise bad(f"a block unpacks to more than {limits.size_text(most)}")
            if said >= 0 and len(raw) != said:
                raise bad("a block unpacks to another size than it says")
            yield raw


def _wire(field: int, wire: int, want: Dict[int, int]) -> None:
    """A field of a known number must come as its kind (0 a number, 2 bytes): a number where bytes belong would be
    taken as a size to make (audit 4: a header asking for 2**34 bytes)."""
    if field in want and wire != want[field]:
        raise ValueError(f"field {field} is not of its kind")


def _block(raw: bytes):
    """A block's string table, granularity and offsets, and its groups."""
    strings: List[bytes] = []
    groups: List[bytes] = []
    gran, lat_off, lon_off = 100, 0, 0
    for f, _w, v in _fields(raw):
        if f == 1:
            strings = [bytes(s) for ff, _ww, s in _fields(v) if ff == 1]
        elif f == 2:
            groups.append(v)
        elif f == 17:
            gran = int(v)
        elif f == 19:
            lat_off = _zig(int(v))
        elif f == 20:
            lon_off = _zig(int(v))
    return strings, gran, lat_off, lon_off, groups


def _dense(group: bytes, strings: List[bytes], gran: int, lat_off: int, lon_off: int, tags: bool):
    """(id, lat, lon, tags) of each node of a group's dense nodes (tags {} unless asked for)."""
    ids: List[int] = []
    lats: List[int] = []
    lons: List[int] = []
    kv: List[int] = []
    for f, _w, v in _fields(group):
        if f == 2:
            for ff, _ww, vv in _fields(v):
                if ff == 1:
                    ids = _deltas(vv)
                elif ff == 8:
                    lats = _deltas(vv)
                elif ff == 9:
                    lons = _deltas(vv)
                elif ff == 10 and tags:
                    kv = _packed(vv)
    k = 0
    for n, node in enumerate(ids):
        t: Dict[str, str] = {}
        if tags and kv:
            while k < len(kv) and kv[k] != 0:
                t[strings[kv[k]].decode("utf-8", "replace")] = strings[kv[k + 1]].decode("utf-8", "replace")
                k += 2
            k += 1
        yield node, 1e-9 * (lat_off + gran * lats[n]), 1e-9 * (lon_off + gran * lons[n]), t


def _ways(group: bytes, strings: List[bytes]):
    """(tags, node ids) of each way of a group."""
    for f, _w, v in _fields(group):
        if f != 3:
            continue
        keys: List[int] = []
        vals: List[int] = []
        refs: List[int] = []
        for ff, _ww, vv in _fields(v):
            if ff == 2:
                keys = _packed(vv)
            elif ff == 3:
                vals = _packed(vv)
            elif ff == 8:
                refs = _deltas(vv)
        yield ({strings[a].decode("utf-8", "replace"): strings[b].decode("utf-8", "replace")
                for a, b in zip(keys, vals)}, refs)


# ------------------------------------------------------------------------------------------- the railway's details
def _way_kinds(t: Dict[str, str]) -> List[str]:
    rail = t.get("railway", "")
    if rail == "platform" or (t.get("public_transport") == "platform" and t.get("train") == "yes"):
        other = any(t.get(k) == "yes" for k in ("tram", "subway", "light_rail", "monorail"))
        other = other or t.get("naptan:AtcoCode", "").startswith("940")   # (NaPTAN's code for a tram, metro or
        #                                                                   Underground stop: Moorgate's 1 to 4)
        return [] if other and t.get("train") != "yes" else ["platforms"]   # (a tram or Underground stop's)
    if rail == "rail" and _not_a_railway(t):
        return []
    heritage = t.get("usage") in ("tourism", "heritage") or t.get("railway:preserved") == "yes"
    out: List[str] = []
    if rail == "rail" and not heritage and t.get("electrified") in ELECTRIC:   # (a heritage line is not Network Rail's)
        out.append("electric")
    if rail in ("rail", "light_rail") and t.get("tunnel") in ("yes", "building_passage"):
        out.append("tunnels")
    elif rail in ("rail", "light_rail") and t.get("bridge") not in (None, "no"):
        out.append("bridges")
    return out


def _not_a_railway(t: Dict[str, str]) -> bool:
    """Whether a way mapped as railway=rail is not a railway trains run on: an industrial track that launches
    pipeline bundles (Subsea 7's at Wick, which OpenStreetMap maps as rail)."""
    if t.get("usage") != "industrial":
        return False
    said = " ".join(t.get(k, "") for k in ("name", "note", "description", "operator")).lower()
    return any(word in said for word in ("pipeline", "bundle"))


def _volts(t: Dict[str, str]) -> int:
    """An electrified line's voltage, 0 when not given or not believable: none, 0, over 50 kV, or a third or
    fourth rail said to carry more than 1,500 V (such as 25 kV: a line tagged wrongly)."""
    volts = (t.get("voltage") or "").split(";")[0].strip()
    v = int(volts) if volts.isascii() and volts.isdecimal() else 0
    if v > 50000 or (t.get("electrified") in ("rail", "4th_rail") and v > 1500):
        return 0
    return v


def track_cells(graph, cell: float = _FINE, step: float = _FINE / 2) -> Set[Tuple[int, int]]:
    """The cells (of `cell` metres) the tracks of the graph pass through, each track walked every `step` metres."""
    nodes = graph.get("nodes", [])
    cells: Set[Tuple[int, int]] = set()
    walks = [[nodes[a]] + [mid[i:i + 2] for i in range(0, len(mid) - 1, 2)] + [nodes[b]]
             for a, b, mid in graph.get("edges", [])]
    for pts in walks:
        for (e1, n1), (e2, n2) in zip(pts, pts[1:]):
            steps = max(1, int(math.hypot(e2 - e1, n2 - n1) // step))
            for i in range(steps + 1):
                f = i / steps
                cells.add((int((e1 + (e2 - e1) * f) // cell), int((n1 + (n2 - n1) * f) // cell)))
    return cells


def near_tracks(graph, metres: float, cell: float = _FINE,
                step: float = _FINE / 2) -> Callable[[float, float], bool]:
    """Whether a place is within about `metres` (to the next cell) of a track of the graph; the tracks are kept by
    cells of `cell` metres, walked every `step` metres (track_cells). One check for every user: this layer and the
    points and mileposts (4 m cells, every 2 m), the timing points (places: 250 m, every 100 m) and the details drawn
    (model: 25 m, every 10 m)."""
    cells = track_cells(graph, cell, step)
    reach = int(math.ceil(metres / cell))
    around = [(di, dj) for di in range(-reach, reach + 1) for dj in range(-reach, reach + 1)]

    def near(e: float, n: float) -> bool:
        i, j = int(e // cell), int(n // cell)
        return any((i + di, j + dj) in cells for di, dj in around)
    return near


def _share_near(flat: Sequence[float], near: Callable[[float, float], bool]) -> float:
    """The share of a line ([e, n, ...]), looked at every 10 m, that `near` says is near a track."""
    pts = [(flat[i], flat[i + 1]) for i in range(0, len(flat) - 1, 2)]
    dense = [pts[0]] if pts else []
    for (e1, n1), (e2, n2) in zip(pts, pts[1:]):
        steps = max(1, int(math.hypot(e2 - e1, n2 - n1) // 10.0))
        dense += [(e1 + (e2 - e1) * i / steps, n1 + (n2 - n1) * i / steps) for i in range(1, steps + 1)]
    return sum(1 for p in dense if near(*p)) / len(dense) if dense else 0.0


def on_tracks(data: dict, graph) -> dict:
    """The details with signals mapped twice (within SAME_SIGNAL metres; the one with a number kept) made one, and
    the signals and level crossings more than about ON_TRACK metres from every shipped track left out; so are the
    platforms with no part within about PLATFORM_NEAR metres of one, and the tunnels and bridges less than
    ON_TRACK_SHARE of them near (those of lines not drawn: light railways, heritage lines), which were drawn with no
    track."""
    near = near_tracks(graph, ON_TRACK)
    kept: Dict[Tuple[int, int], List[list]] = {}
    signals: List[list] = []
    for row in sorted(data.get("signals", []), key=lambda r: (r[2] == "", r[0], r[1], r[2])):
        i, j = int(row[0] // SAME_SIGNAL), int(row[1] // SAME_SIGNAL)
        twin = any(math.dist(row[:2], other[:2]) <= SAME_SIGNAL
                   for di in (-1, 0, 1) for dj in (-1, 0, 1) for other in kept.get((i + di, j + dj), ()))
        if not twin:
            kept.setdefault((i, j), []).append(row)
            signals.append(row)
    out = dict(data)
    out["signals"] = sorted((r for r in signals if near(r[0], r[1])), key=lambda x: json.dumps(x))
    out["crossings"] = [r for r in data.get("crossings", []) if near(r[0], r[1])]
    beside = near_tracks(graph, PLATFORM_NEAR, cell=4.0, step=2.0)
    out["platforms"] = [r for r in data.get("platforms", []) if _share_near(r[0], beside) > 0]
    for kind in ("tunnels", "bridges"):
        out[kind] = [r for r in data.get(kind, []) if _share_near(r[0], near) >= ON_TRACK_SHARE]
    return out


def from_pbf(paths: Sequence[str]) -> dict:
    """{"signals": [[e, n, ref], ...], "crossings": [[e, n, name], ...], "platforms": [[[e, n, ...], ref], ...],
    "tunnels": [[[e, n, ...], name], ...], "bridges": [[[e, n, ...], name], ...]} inside BOX, to the metre; a feature
    in two files (a county's border) kept once."""
    from rstools.network.grid import BNG, to_grid, wgs84_to_osgb36
    from rstools.network.tracks import BOX

    def bng(lat: float, lon: float) -> Tuple[int, int]:
        e, n = to_grid(*wgs84_to_osgb36(lat, lon), BNG)
        return round(e), round(n)

    def inside(p: Tuple[int, int]) -> bool:
        return BOX[0] <= p[0] <= BOX[2] and BOX[1] <= p[1] <= BOX[3]
    out: Dict[str, Dict[object, list]] = {k: {} for k in KINDS}
    for path in paths:
        limits.check_size(path, "OSM_MAX_BYTES", "OpenStreetMap file")
        wanted: List[Tuple[str, Dict[str, str], List[int]]] = []
        needed: Set[int] = set()
        for raw in _blocks(path):                                   # first: the railway's nodes and ways
            if b"railway" not in raw and b"platform" not in raw:
                continue
            strings, gran, lat_off, lon_off, groups = _block(raw)
            for g in groups:
                for node, lat, lon, t in _dense(g, strings, gran, lat_off, lon_off, True):
                    rail = t.get("railway", "")
                    if rail not in ("signal", "level_crossing"):
                        continue
                    p = bng(lat, lon)
                    if not inside(p):
                        continue
                    if rail == "signal":
                        out["signals"][node] = [p[0], p[1], t.get("ref", "")]
                    else:
                        out["crossings"][node] = [p[0], p[1], t.get("name", "")]
                for t, refs in _ways(g, strings):
                    if len(refs) < 2:
                        continue
                    for kind in _way_kinds(t):
                        wanted.append((kind, t, refs))
                        needed.update(refs)
        if not wanted:
            continue
        where: Dict[int, Tuple[int, int]] = {}
        for raw in _blocks(path):                                   # then: where those ways' nodes are
            strings, gran, lat_off, lon_off, groups = _block(raw)
            for g in groups:
                for node, lat, lon, _t in _dense(g, strings, gran, lat_off, lon_off, False):
                    if node in needed:
                        where[node] = bng(lat, lon)
        for kind, t, refs in wanted:
            pts = [where[r] for r in refs if r in where]
            if len(pts) < 2 or not any(inside(p) for p in pts):
                continue
            if kind == "electric":                          # (how, and its voltage: [[e, n, ...], 'o', 25000])
                from rstools.network.tracks import _simplify
                simple = _simplify([(float(p[0]), float(p[1])) for p in pts], ELECTRIC_STEP)
                out[kind][(kind, tuple(refs))] = [[round(c) for p in simple for c in p],
                                                  ELECTRIC[t.get("electrified", "yes")], _volts(t)]
                continue
            label = t.get("ref", "") if kind == "platforms" else t.get("name", "") or t.get("tunnel:name", "")
            out[kind][(kind, tuple(refs))] = [[c for p in pts for c in p], label]
    return {k: sorted(v.values(), key=lambda x: json.dumps(x)) for k, v in out.items()}


def write(data: dict, path: str = OSM_FILE) -> None:
    def pack(r):
        line = r[0] if isinstance(r, list) and r else None
        if isinstance(line, list) and all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in line):
            return [steps(line, 2)] + list(r[1:])
        return r                                                        # (a damaged row is kept for load to refuse)
    stored = {k: [pack(r) for r in v] if k in LINES else v for k, v in data.items()}
    with gzip.GzipFile(path, "wb", mtime=0) as fh:
        fh.write(json.dumps({"source": ATTRIBUTION, "packed": PACKED, **stored}, separators=(",", ":"),
                            sort_keys=True).encode("utf-8"))


def _unpack_row(row: object) -> object:
    """A stored line as written before it was packed (anything unexpected is left for _row_ok to refuse)."""
    if isinstance(row, list) and row and isinstance(row[0], list):
        try:
            return [unsteps(row[0], 2)] + row[1:]
        except TypeError:
            return None
    return row


def load(path: str = OSM_FILE) -> dict:
    """The shipped details (each kind empty when missing or not readable)."""
    if path in _CACHE:
        return _CACHE[path]
    out: dict = {k: [] for k in KINDS}
    with quietgc.held():                            # (no collection meanwhile: rstools.quietgc)
        try:
            most = limits.get("NETWORK_DATA_MAX_BYTES")
            from rstools.fsutil import read_most
            with gzip.open(path, "rb") as fh:
                unpacked = read_most(fh, most)
            if len(unpacked) <= most:
                data = jsonparts.loads(unpacked.decode("utf-8"))   # (in parts: rstools.jsonparts)
                if isinstance(data, dict):
                    unpack = packed(data)
                    out = {k: [r for r in ((_unpack_row(x) if unpack and k in LINES else x) for x in data.get(k) or [])
                               if _row_ok(k, r)] if isinstance(data.get(k), list) else []
                           for k in KINDS}
        except (OSError, ValueError, EOFError):
            pass
    _CACHE[path] = out
    return out


def _row_ok(kind: str, row: object) -> bool:
    """Whether a row of the shipped file has its kind's shape (a damaged row is left out): [e, n, text] for a
    signal or crossing, [[e, n, ...], text] for a line, and [[e, n, ...], system, volts] electrified."""
    def num(v: object) -> bool:
        return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)
    if not isinstance(row, list):
        return False
    if kind in ("signals", "crossings"):
        return len(row) == 3 and num(row[0]) and num(row[1]) and isinstance(row[2], str)
    flat = row[0] if row else None
    if not (isinstance(flat, list) and len(flat) >= 4 and len(flat) % 2 == 0 and numbers(flat)):
        return False
    if kind == "electric":
        return len(row) == 3 and isinstance(row[1], str) and type(row[2]) is int
    return len(row) == 2 and isinstance(row[1], str)


def main(argv: Sequence[str]) -> int:
    if not argv:
        print(__doc__)
        return 2
    if argv == ["--tidy"]:
        gone = tidy()
        lined, placed = gone.pop("lined up"), gone.pop("put on the tracks")
        out = [f"{n:,} {k} taken out" for k, n in gone.items() if n] + ([f"{lined:,} platforms lined up"] if lined
                                                                        else [])
        out += [f"{placed:,} tunnels, bridges, signals and crossings put on the tracks"] if placed else []
        print(f"{OSM_FILE}: " + ", ".join(out) if out else "Nothing to change")
        return 0
    from concurrent.futures import ProcessPoolExecutor
    from rstools import cores
    with ProcessPoolExecutor(max_workers=min(len(argv), cores.threads())) as pool:
        parts = list(pool.map(from_pbf, [[p] for p in argv]))
    data = finish(parts)
    write(data)
    print(", ".join(f"{len(data[k]):,} {k}" for k in KINDS) + f" written to {OSM_FILE} "
          f"({os.path.getsize(OSM_FILE) // 1024} KB)")
    return 0


def finish(parts: Sequence[dict]) -> dict:
    """The details read from each file as the layer shipped: each feature once, the details kept to the tracks drawn
    and the platforms lined up with them."""
    merged: Dict[str, Dict[str, list]] = {k: {} for k in KINDS}
    for part in parts:
        for k in KINDS:
            for item in part[k]:
                merged[k][json.dumps(item)] = item
    data = {k: sorted(v.values(), key=lambda x: json.dumps(x)) for k, v in merged.items()}
    graph = _drawn()
    for kind in ("signals", "crossings"):           # (on the tracks first, so two that meet there are made one)
        data[kind] = onrails.onto(data[kind], graph, ON_TRACK)
    data = on_tracks(data, graph)
    data["platforms"] = platfit.fit_all(data["platforms"], graph)[0]
    for kind in ("tunnels", "bridges"):
        data[kind] = onrails.along(data[kind], graph)
    return data


def tidy(path: str = OSM_FILE) -> Dict[str, int]:
    """The checks a layer built before them did not have, made on the shipped layer without the PBF files: the
    details kept to the tracks (on_tracks), then the platforms lined up with the tracks (platfit) and the tunnels
    and bridges, signals and level crossings put on them (onrails); a layer with
    OpenStreetMap's own tracks (rails, before 4.37.5) written again without them. How many of each kind were taken
    out, as "lined up" how many platforms were moved and as "put on the tracks" how many of the rest were moved
    onto them."""
    _CACHE.pop(path, None)
    before = load(path)
    graph = _drawn()
    moved = 0
    data = dict(before)
    for kind in ("signals", "crossings"):           # (on the tracks first, so two that meet there are made one)
        placed = onrails.onto(data[kind], graph, ON_TRACK)
        moved += sum(a != b for a, b in zip(data[kind], placed))
        data[kind] = placed
    data = on_tracks(data, graph)
    gone = {k: len(before[k]) - len(data[k]) for k in KINDS}
    data["platforms"], gone["lined up"] = platfit.fit_all(data["platforms"], graph)
    for kind in ("tunnels", "bridges"):
        placed = onrails.along(data[kind], graph)
        moved += len({json.dumps(r) for r in data[kind]} - {json.dumps(r) for r in placed})
        data[kind] = placed
    gone["put on the tracks"] = moved
    if any(gone.values()) or _has_rails(path):
        write(data, path)
    _CACHE.pop(path, None)
    return gone


def _drawn() -> dict:
    """The tracks the network view draws: the shipped tracks less those the review hides (lifted, now tram lines, in
    France), so no crossing or platform is left on a line no longer there."""
    from rstools.network import review, tracks
    return review.shown(tracks.load())


def _has_rails(path: str) -> bool:
    """Whether the layer still holds OpenStreetMap's own tracks (rails, a key load() leaves out)."""
    try:
        with gzip.open(path, "rb") as fh:
            return b'"rails"' in fh.read(limits.get("NETWORK_DATA_MAX_BYTES"))
    except (OSError, EOFError):
        return False


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
