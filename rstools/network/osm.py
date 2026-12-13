"""The railway details OpenStreetMap has for the network view when zoomed in: signals with their numbers, level
crossings, platforms, tunnels and bridges, how each line is electrified (overhead or third rail, and its voltage),
and the tracks Network Rail's own model leaves out (rails: a track
OpenStreetMap maps more than GAP metres from every shipped track, such as those through Clapham Junction's Brighton
line platforms), in British National Grid metres. Data (c) OpenStreetMap contributors,
available under the Open Database Licence (ODbL); the layer made from it is too.

The app ships what it needs (osm.json.gz beside this file), made from OpenStreetMap extracts in the PBF format
(Geofabrik's county files) with:

    python -m rstools.network.osm FILE.osm.pbf [FILE.osm.pbf ...]

A track OpenStreetMap draws some way from Network Rail's own (in tunnels, most often) is not kept as a gap (twins),
and tunnels, bridges and platforms away from every track drawn are left out (on_tracks); the platforms left are
lined up with the tracks drawn (platfit).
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
from rstools.network import platfit
from rstools.network.packing import PACKED, numbers, packed, steps, unsteps

HERE = os.path.dirname(os.path.abspath(__file__))
OSM_FILE = os.path.join(HERE, "osm.json.gz")
ATTRIBUTION = ("Signals, level crossings, platforms, tunnels, bridges, tracks and electrification: (c) OpenStreetMap "
               "contributors, under the Open Database Licence (openstreetmap.org/copyright).")
KINDS = ("signals", "crossings", "platforms", "tunnels", "bridges", "rails", "electric")
LINES = ("platforms", "tunnels", "bridges", "rails", "electric")     # (kinds stored as lines: [[e, n, ...], ...])
ELECTRIC = {"contact_line": "o", "rail": "r", "4th_rail": "4", "yes": "?"}   # how a line is electrified: overhead,
#                                     third rail, fourth rail, or not said (OpenStreetMap's electrified=)
ELECTRIC_STEP = 5.0                 # metres: an electrified line's points kept to within this of its way
GAP = 12.0                          # metres: an OpenStreetMap track further than this from every shipped track is one
#                                     Network Rail's model leaves out ...
GAP_LEAST = 40.0                    # ... when at least this long
_FINE = 4.0                         # metres: the shipped tracks' places are kept by cells of this size, for that
ON_TRACK = 30.0                     # metres: a signal or level crossing further than about this from every track
#                                     (shipped or rails) is left out: most are on heritage or closed lines; so is a
#                                     platform with no part this near one, and a tunnel or bridge less than ...
ON_TRACK_SHARE = 0.5                # ... this share of it near (the Metro's, the DLR's, Metrolink's, heritage lines')
SAME_SIGNAL = 2.0                   # metres: signals this near each other are one mapped twice
TWIN_SPAN = 60.0                    # metres either side of a gap piece in which the tracks across are counted
TWIN_STEP = 25.0                    # metres: a gap piece is looked at about every this far
ON_LINE = 3.5                       # metres: a piece this near one of OpenStreetMap's lines follows that line
ON_LINE_SHARE = 0.9                 # ... and a copy follows them for at least this share of its length
TWIN_MOST = 2                       # tracks across: a copy is beside at most this many (in yards and depots the
#                                     counts are too close to tell a copy from a siding)
_SAME_ACROSS = 2.5                  # metres: lines crossing a count this near each other are one
_ALONG = 0.8                        # a line counted across a railway runs within about 35 degrees of its way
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
        return [] if other and t.get("train") != "yes" else ["platforms"]   # (a tram or Underground stop's)
    if rail == "rail" and _not_a_railway(t):
        return []
    heritage = t.get("usage") in ("tourism", "heritage") or t.get("railway:preserved") == "yes"
    out = ["rails"] if rail == "rail" and not heritage else []         # (a heritage line is not Network Rail's)
    if rail == "rail" and not heritage and t.get("electrified") in ELECTRIC:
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


def track_cells(graph, cell: float = _FINE, step: float = _FINE / 2,
                lines: Sequence[Sequence[float]] = ()) -> Set[Tuple[int, int]]:
    """The cells (of `cell` metres) the tracks of the graph (and any other lines given, each [e, n, ...]) pass
    through, each line walked every `step` metres."""
    nodes = graph.get("nodes", [])
    cells: Set[Tuple[int, int]] = set()
    walks = [[nodes[a]] + [mid[i:i + 2] for i in range(0, len(mid) - 1, 2)] + [nodes[b]]
             for a, b, mid in graph.get("edges", [])]
    walks += [[flat[i:i + 2] for i in range(0, len(flat) - 1, 2)] for flat in lines]
    for pts in walks:
        for (e1, n1), (e2, n2) in zip(pts, pts[1:]):
            steps = max(1, int(math.hypot(e2 - e1, n2 - n1) // step))
            for i in range(steps + 1):
                f = i / steps
                cells.add((int((e1 + (e2 - e1) * f) // cell), int((n1 + (n2 - n1) * f) // cell)))
    return cells


def near_tracks(graph, metres: float, lines: Sequence[Sequence[float]] = (), cell: float = _FINE,
                step: float = _FINE / 2) -> Callable[[float, float], bool]:
    """Whether a place is within about `metres` (to the next cell) of a track of the graph or of a line given
    ([e, n, ...]); the tracks are kept by cells of `cell` metres, walked every `step` metres (track_cells). One
    check for every user: this layer and the points and mileposts (4 m cells, every 2 m), the timing points
    (places: 250 m, every 100 m) and the details drawn (model: 25 m, every 10 m)."""
    cells = track_cells(graph, cell, step, lines)
    reach = int(math.ceil(metres / cell))
    around = [(di, dj) for di in range(-reach, reach + 1) for dj in range(-reach, reach + 1)]

    def near(e: float, n: float) -> bool:
        i, j = int(e // cell), int(n // cell)
        return any((i + di, j + dj) in cells for di, dj in around)
    return near


def gaps(rails: Sequence[list], graph) -> List[list]:
    """The parts of OpenStreetMap's tracks (each [[e, n, ...], name]) more than GAP metres from every shipped track,
    at least GAP_LEAST long, each carried on to the shipped track at its ends (so it joins it)."""
    near = near_tracks(graph, GAP)
    out: List[list] = []
    for flat, name in rails:
        pts = [(flat[i], flat[i + 1]) for i in range(0, len(flat) - 1, 2)]
        dense: List[Tuple[float, float]] = []
        for (e1, n1), (e2, n2) in zip(pts, pts[1:]):
            steps = max(1, int(math.hypot(e2 - e1, n2 - n1) // 5.0))
            dense += [(e1 + (e2 - e1) * i / steps, n1 + (n2 - n1) * i / steps) for i in range(steps)]
        dense.append(pts[-1])
        off = [not near(e, n) for e, n in dense]
        k = 0
        while k < len(dense):
            if not off[k]:
                k += 1
                continue
            start = k
            while k < len(dense) and off[k]:
                k += 1
            back = int(GAP // 5.0) + 1                  # (5 m apart: back to where it leaves the shipped track)
            run = dense[max(start - back, 0):min(k + back, len(dense))]
            if sum(math.dist(p, q) for p, q in zip(run, run[1:])) >= GAP_LEAST:
                from rstools.network.tracks import _simplify
                simple = _simplify(run, 1.0)
                out.append([[round(c) for p in simple for c in p], name])
    return out


class _Lines:
    """Lines ([(e, n), ...]) filed by 50 m cells: the nearest to a place, and how many cross a railway there."""
    CELL = 50.0

    def __init__(self, lines: Sequence[Sequence[Tuple[float, float]]]) -> None:
        self.segs: List[Tuple[Tuple[float, float], Tuple[float, float]]] = []
        self.cells: Dict[Tuple[int, int], List[int]] = {}
        for pts in lines:
            for a, b in zip(pts, pts[1:]):
                k = len(self.segs)
                self.segs.append((a, b))
                for i in range(int(min(a[0], b[0]) // self.CELL), int(max(a[0], b[0]) // self.CELL) + 1):
                    for j in range(int(min(a[1], b[1]) // self.CELL), int(max(a[1], b[1]) // self.CELL) + 1):
                        self.cells.setdefault((i, j), []).append(k)

    def _near(self, p: Tuple[float, float], reach: float) -> Set[int]:
        found: Set[int] = set()
        for i in range(int((p[0] - reach) // self.CELL), int((p[0] + reach) // self.CELL) + 1):
            for j in range(int((p[1] - reach) // self.CELL), int((p[1] + reach) // self.CELL) + 1):
                found.update(self.cells.get((i, j), ()))
        return found

    def closest(self, p: Tuple[float, float], reach: float) -> Tuple[float, Tuple[float, float]]:
        """Metres to the nearest line and the place on it nearest p (math.inf and p when none is within `reach`)."""
        best, at = math.inf, p
        for k in self._near(p, reach):
            (ax, ay), (bx, by) = self.segs[k]
            dx, dy = bx - ax, by - ay
            size = dx * dx + dy * dy
            t = 0.0 if size == 0 else max(0.0, min(1.0, ((p[0] - ax) * dx + (p[1] - ay) * dy) / size))
            d = math.hypot(p[0] - ax - t * dx, p[1] - ay - t * dy)
            if d < best:
                best, at = d, (ax + t * dx, ay + t * dy)
        return (best, at) if best <= reach else (math.inf, p)

    def nearest(self, p: Tuple[float, float], reach: float) -> float:
        """Metres to the nearest line (math.inf when none is within `reach`)."""
        return self.closest(p, reach)[0]

    def across(self, p: Tuple[float, float], u: Tuple[float, float], half: float) -> int:
        """How many lines running about the way `u` (a unit step) cross the line through p square to it, `half`
        metres either side (lines crossing within _SAME_ACROSS of each other counted once)."""
        a = (p[0] + u[1] * half, p[1] - u[0] * half)
        b = (p[0] - u[1] * half, p[1] + u[0] * half)
        hits: List[float] = []
        for k in self._near(p, half):
            (x1, y1), (x2, y2) = self.segs[k]
            sx, sy = x2 - x1, y2 - y1
            run = math.hypot(sx, sy)
            den = (b[0] - a[0]) * sy - (b[1] - a[1]) * sx
            if run == 0 or abs(den) < 1e-9 or abs(sx * u[0] + sy * u[1]) / run < _ALONG:
                continue
            t = ((x1 - a[0]) * sy - (y1 - a[1]) * sx) / den
            s = ((x1 - a[0]) * (b[1] - a[1]) - (y1 - a[1]) * (b[0] - a[0])) / den
            if 0 <= t <= 1 and 0 <= s <= 1:
                hits.append(t * 2 * half)
        hits.sort()
        return sum(1 for i, h in enumerate(hits) if i == 0 or h - hits[i - 1] > _SAME_ACROSS)


def twins(pieces: Sequence[list], graph, lines: Sequence[Sequence[float]], named: bool = False) -> List[list]:
    """The gap pieces (gaps) that are a second copy of a shipped track: where OpenStreetMap draws a track some way
    from Network Rail's (in a tunnel, most often), the part beyond GAP shows as an extra line beside it, or as
    dashes. A piece is a copy when it follows one of OpenStreetMap's `lines` ([e, n, ...]: every track when the
    layer is built, else its electrified and tunnel lines), runs within TWIN_SPAN of a shipped track, and
    OpenStreetMap counts as many tracks across the railway there as Network Rail does, one or two (a track Network
    Rail's model leaves out makes one more). Beside a single track, that track must also have no line of
    OpenStreetMap's on it (its copy is the piece): else the piece is a siding whose neighbours OpenStreetMap's lines
    given leave out (beside two, the other track's line is too near both to tell). `named`: only a piece of a named
    line can be a copy (the lines given leave out unelectrified sidings, which seldom have a name, so their counts
    are short there)."""
    nodes = graph.get("nodes", [])
    shipped = _Lines([[tuple(nodes[a])] + [(mid[i], mid[i + 1]) for i in range(0, len(mid) - 1, 2)]
                      + [tuple(nodes[b])] for a, b, mid in graph.get("edges", [])])
    theirs = _Lines([[(flat[i], flat[i + 1]) for i in range(0, len(flat) - 1, 2)] for flat in lines])
    out: List[list] = []
    for piece in pieces:
        flat = piece[0]
        pts = [(flat[i], flat[i + 1]) for i in range(0, len(flat) - 1, 2)] if piece[1] or not named else []
        apart, ours, osms, on, bare = [], [], [], 0, 0
        for (e1, n1), (e2, n2) in zip(pts, pts[1:]):
            run = math.hypot(e2 - e1, n2 - n1)
            if run == 0:
                continue
            u = ((e2 - e1) / run, (n2 - n1) / run)
            steps = max(1, int(run // TWIN_STEP))
            for i in range(steps):
                p = (e1 + (e2 - e1) * (i + 0.5) / steps, n1 + (n2 - n1) * (i + 0.5) / steps)
                far, at = shipped.closest(p, TWIN_SPAN)
                apart.append(far)
                bare += far <= TWIN_SPAN and theirs.nearest(at, GAP) > GAP
                ours.append(shipped.across(p, u, TWIN_SPAN))
                osms.append(theirs.across(p, u, TWIN_SPAN))
                on += theirs.nearest(p, ON_LINE) <= ON_LINE
        if apart:
            mid = len(apart) // 2
            counted = sorted(ours)[mid]
            if (sorted(apart)[mid] <= TWIN_SPAN and on >= ON_LINE_SHARE * len(apart) and 1 <= counted <= TWIN_MOST
                    and sorted(osms)[mid] == counted and (counted > 1 or bare * 2 >= len(apart))):
                continue
        out.append(piece)
    return out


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
    the signals and level crossings more than about ON_TRACK metres from every shipped track and every rails line
    left out; so are the platforms with no part that near one, and the tunnels and bridges less than ON_TRACK_SHARE
    of them near (those of lines not drawn: light railways, heritage lines), which were drawn with no track."""
    near = near_tracks(graph, ON_TRACK, [flat for flat, _name in data.get("rails", [])])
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
    out["platforms"] = [r for r in data.get("platforms", []) if _share_near(r[0], near) > 0]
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
        lined = gone.pop("lined up")
        out = [f"{n:,} {k} taken out" for k, n in gone.items() if n] + ([f"{lined:,} platforms lined up"] if lined
                                                                        else [])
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
    """The details read from each file as the layer shipped: each feature once, the rails cut to what the shipped
    tracks leave out, and the signals and crossings kept to the tracks."""
    merged: Dict[str, Dict[str, list]] = {k: {} for k in KINDS}
    for part in parts:
        for k in KINDS:
            for item in part[k]:
                merged[k][json.dumps(item)] = item
    data = {k: sorted(v.values(), key=lambda x: json.dumps(x)) for k, v in merged.items()}
    from rstools.network import tracks
    graph = tracks.load()
    every = [flat for flat, _name in data["rails"]]
    data["rails"] = sorted(twins(gaps(data["rails"], graph), graph, every), key=lambda x: json.dumps(x))
    data = on_tracks(data, graph)
    data["platforms"] = platfit.fit_all(data["platforms"], graph)[0]
    return data


def tidy(path: str = OSM_FILE) -> Dict[str, int]:
    """The checks a layer built before them did not have, made on the shipped layer without the PBF files: copies
    of shipped tracks taken out of the rails (without_twins), the details kept to the tracks (on_tracks), then the
    platforms lined up with the tracks (platfit). How many of each kind were taken out, and as "lined up" how many
    platforms were moved."""
    from rstools.network import tracks
    _CACHE.pop(path, None)
    before = load(path)
    without_twins(path)
    _CACHE.pop(path, None)
    graph = tracks.load()
    data = on_tracks(load(path), graph)
    gone = {k: len(before[k]) - len(data[k]) for k in KINDS}
    data["platforms"], gone["lined up"] = platfit.fit_all(data["platforms"], graph)
    if any(gone.values()):
        write(data, path)
    _CACHE.pop(path, None)
    return gone


def without_twins(path: str = OSM_FILE) -> int:
    """The shipped layer's gap pieces that are copies of a shipped track (twins) taken out, counted against
    OpenStreetMap's electrified and tunnel lines (the rest of its tracks are not kept, and a bridge is too short to
    vouch for the tracks across: a siding over one counted as the only line there); the number taken out. For a
    layer built before the check, without the PBF files."""
    from rstools.network import tracks
    _CACHE.pop(path, None)
    data = load(path)
    lines = [row[0] for k in ("electric", "tunnels") for row in data[k]]
    kept = twins(data["rails"], tracks.load(), lines, named=True)
    gone = len(data["rails"]) - len(kept)
    if gone:
        write({**data, "rails": kept}, path)
        _CACHE.pop(path, None)
    return gone


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
