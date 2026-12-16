"""Which track a train's booked platform or line is at each timing point, and the tracks it runs on between them,
from Network Rail's TPS network model (the Train Planning System's detailed model of every track). Live uses it to
put a train on its own platform and running line rather than on whichever track is nearest.

TPS lists, for each timing point (a TIPLOC), its tracks: each platform or running line once for each way it can be
run, with its platform number or line name (the CIF timetable's 'platform'), its Sectional Appendix line code (the
CIF 'line': FL, SL, DS...) and its run through TPS's own track plan. That plan is a schematic, not a map, so only the
order of the tracks across the railway is used from it: how far across from the left, looking the way a train runs,
a track is. The plan is drawn as trains run in Great Britain, on the left: at two-track stations a train's own track
is on its left 3,078 times and on its right 72 times (TPS 4.13, December 2026). Live then picks the track that far
across among the shipped tracks (tracks.py).

Between timing points a train is routed through TPS's tracks (Router): the plain stretches between points (each
with its length, and the way its signals face: a stretch signalled only one way is run the other way only at a
cost), from the booked track at one timing point to the booked track at the next, turning off at a junction only at
a cost, so it keeps to its line. Every stretch has a point every 250 m or so placed on the map from its
mileage (TPS gives every point its Engineer's Line Reference and metres along it, placed by mileage.py) with how far
across the railway its track is there, so the train is drawn along TPS's route on its own track the whole way.
Contains information of Network Rail Infrastructure Limited, licensed under Network Rail's data feeds licence.

The app ships what it needs (tps.json.zst beside this file), made from the TPS extract on Network Rail's open data
platform (SupportingFileAuthenticate?type=TPS, a tar.bz2 of one XML file, with the planner's own account) with:

    python -m rstools.network.tps TPS_Data.tar.bz2

Each stretch's points are then matched onto the shipped tracks (rstools.network.fit), so build tracks.json.zst
first; after rebuilding the tracks alone, match the shipped model's points again with:

    python -m rstools.network.tps --refit

The XML (one <tps_data> element) has, among much else: <node businessnumber netx nety kmregionid kmvalue> (a point
of the track plan, and its ELR and metres along it), <kmregionmasterdesc id vanillatext> (the ELRs), <edge length>
(the track between two nodes, once each way, <directed><start><point nodeid/></start><end>...</end></directed>),
<signal> (on an edge, facing from its start node to its end node, the same <directed>), and <station abbrev=TIPLOC>
with a <track longname="1" description="D-1 Slow Down" salinecode roplinecode> for each way along each of its
tracks, its run as <way><point nodeid/>...</way>. Line codes are numbers, named by <salinecodedesc id text> and
<roplinecodedesc id text>."""
from __future__ import annotations

import bisect
import contextlib
import heapq
import json
import math
import os
import re
import sys
from collections import defaultdict
from typing import IO, Dict, Iterable, List, NamedTuple, Optional, Sequence, Set, Tuple

from rstools import jsonparts, limits, quietgc, safexml, zfile
from rstools.network.packing import PACKED, numbers as _numbers, packed, steps, unsteps, whole as _whole

HERE = os.path.dirname(os.path.abspath(__file__))
TPS_FILE = os.path.join(HERE, "tps.json.zst")
ATTRIBUTION = ("Platforms and running lines: Network Rail TPS network model. Contains information of Network Rail "
               "Infrastructure Limited, licensed under Network Rail's data feeds licence.")
SAME_TRACK = 4.0                            # plan units: tracks this near across are one track (tracks are 12 apart)
MARK_STEP = 250.0                           # metres between the points of a stretch placed on the map ...
MARK_END = 60.0                             # ... none nearer than this to its ends (where it meets other tracks)
ACROSS_PLAN = 72.0                          # plan units looked across either side of a stretch's middle (6 tracks)
GAP_PLAN = 18.0                             # ... tracks further apart than this in the plan are not one railway
AGAINST = 4.0                               # a stretch run against its signals counts this many times its length
TURN = 150.0                                # metres a turn off at a junction counts (so a train keeps to its line)
TURN_FROM = 35.0                            # degrees in the plan: a turn this sharp is a turn off
TURN_MOST = 90.0                            # degrees: a move turning more than this reverses through points: never
MILE = 1609.344
EMU_PROFILE = "16"                          # TPS's speed profile for electric multiple units (veloprofiledesc)
FASTEST_KMH = 320.0                         # an edge speed above this is a fault (HS1 is 300 km/h)
SLOWEST_KMH = 10.0                          # an edge speed below this is TPS's 'not set'
UNKNOWN_KMH = 60.0                          # the speed taken for an edge whose speed is not set
BOTH_SHARE = 0.3                            # see _signalled
NEXT_SIGNAL_MOST = 8000.0                   # metres looked along a line for the next signal facing the same way
MOST_GRADE = 400                            # tenths of a per mille (1 in 25): a steeper gradient is a fault
SIGNAL_STEP = 20.0                          # metres either side of a signal its way is taken over (along its ELR)
SIGNAL_LOOK = 6                             # edges looked along either side of a signal for its ELR's mileage
SIGNAL_REACH = 30.0                         # metres: a signal further than this from every shipped track is left out
JUMP_ROOM = 1.3                             # a placed point further from the last than this times the distance ...
JUMP_SLACK = 50.0                           # ... along the track, plus this many metres, is placed wrongly
JUMP_LOOK = 40                              # (points looked back over for the last one placed rightly)
NORTH = 1250000.0                           # the grid origin signals are put on the shipped tracks in (tracks.BOX)
_PLATE = re.compile(r"^([A-Z]{0,4})0*(\d{1,5})([A-Z]{0,2})$")
_SIGNAL = re.compile(r"^\s*SIG\s*:?\s*([A-Z]{0,4}\s*\d{1,5}[A-Z]{0,2})\s*$", re.I)
_NOT_SET = {"", "NOT SET", "_", "-", "---"}
_CACHE: Dict[str, "Model"] = {}


class Track(NamedTuple):
    """One way along one track of a timing point: its platform or line name, its line code, the way it runs in the
    plan (a unit vector, y down), its middle in the plan and its run (the plan's points, in the shipped numbering)."""
    platform: str
    line: str
    vx: float
    vy: float
    mx: float
    my: float
    nodes: Tuple[int, ...] = ()


class Mark(NamedTuple):
    """A point of a stretch placed on the map: how far along the stretch it is (metres from its first point), where
    it is on the map (British National Grid) and how far across the railway its track is there, looking from its
    first point to its last (0 the far left to 1 the far right), of how many."""
    at: float
    east: float
    north: float
    frac: float
    of: int


class Chain(NamedTuple):
    """A plain stretch of track between two points (or a point and an end): its points, the distance to each from
    the first, the way its signals face (0 either or none, 1 only first to last, 2 only last to first), its heading
    in the plan leaving the first point and arriving at the last (degrees), and its points placed on the map (one
    every MARK_STEP or so, none within MARK_END of its ends)."""
    nodes: Tuple[int, ...]
    run: Tuple[float, ...]
    way: int
    h0: float
    h1: float
    marks: Tuple[Mark, ...] = ()
    speeds: Tuple[float, ...] = ()          # each edge's line speed, km/h (0: not known)
    sets: Tuple[int, ...] = ()              # each edge's line speeds (an index into Model.speed_sets; -1 not known)
    grades: Tuple[int, ...] = ()            # each edge's gradient, tenths of a per mille along it (0 level)
    signalled: int = 0                      # its numbered signals face: 0 neither way (or none), 1 first to last,
    #                                         2 last to first, 3 both ways (a line signalled for either way)


SpeedSet = Tuple[int, Tuple[Tuple[str, int], ...]]
"""An edge's line speeds: its permissible speed for every train (km/h, 0 not set) and the differential speeds of
the kinds of train TPS gives another one for (its profile id and km/h)."""


class Signal(NamedTuple):
    """A signal with a number (its plate: T273), where it is on the map (British National Grid), which way trains
    pass it there (degrees from east, anticlockwise, on the grid), and how far across the railway its track is,
    looking that way (0 the far left to 1 the far right), of how many."""
    name: str
    east: float
    north: float
    heading: float
    frac: float
    of: int
    a: int = -1                             # its edge (the points trains pass it from and to, shipped numbering)
    b: int = -1
    ahead: int = 0                          # metres along the line to the next signal facing the same way (0 none
    #                                         found within NEXT_SIGNAL_MOST)


class Model(NamedTuple):
    tracks: Dict[str, List[Track]]
    chains: List[Chain]
    signals: List[Signal] = []
    speed_sets: List[SpeedSet] = []
    up: Dict[str, bool] = {}                # each line's Up learned from the signals (rstools.network.updown)


# ------------------------------------------------------------------------------------------- reading the extract
def _open(path: str, stack: contextlib.ExitStack) -> Tuple[IO[bytes], str]:
    """The extract's XML as a stream, and its name; what it opens is closed with `stack`. A .tar.bz2 (as Network
    Rail serves it) is unpacked as it is read; an .xml is read as it is."""
    most = limits.get("TPS_MAX_BYTES")
    raw: Optional[IO[bytes]]
    if path.lower().endswith((".tar.bz2", ".tbz2", ".tbz", ".tar")):
        import tarfile              # (only in this builder: the built app leaves bz2 out)
        archive = stack.enter_context(tarfile.open(path, "r:*"))
        members = [m for m in archive.getmembers() if m.isreg() and m.name.lower().endswith(".xml")]
        if len(members) != 1:
            raise ValueError(f"'{os.path.basename(path)}' should hold one XML file (it holds {len(members)})")
        if members[0].size > most:
            raise ValueError(f"'{members[0].name}' is larger than {limits.size_text(most)} unpacked, the most a TPS "
                             "extract is read to")
        raw = archive.extractfile(members[0])
        if raw is None:
            raise ValueError(f"'{members[0].name}' could not be read from '{os.path.basename(path)}'")
        name = members[0].name
    else:
        limits.check_size(path, "TPS_MAX_BYTES", "TPS network model")
        raw = open(path, "rb")
        name = os.path.basename(path)
    stack.enter_context(raw)
    return raw, name


def _code(text: Optional[str]) -> str:
    t = (text or "").strip().upper()
    return "" if t in _NOT_SET else t


def _speed(el) -> float:
    """An edge's line speed for an electric multiple unit (km/h): its EMU speed where TPS gives one, else its
    general limit; 0 when neither is set (TPS uses 0 to 8 for that) or the speed is a fault (over FASTEST_KMH: Hove
    Yard's 999)."""
    for p in el.iterfind("velocityprofile"):
        if p.get("profileid") == EMU_PROFILE:
            try:
                v = float(p.get("vmax") or 0)
            except ValueError:
                v = 0.0
            if v >= SLOWEST_KMH:
                return v if v <= FASTEST_KMH else 0.0
    try:
        v = float(el.get("vmax") or 0)
    except ValueError:
        return 0.0
    return v if SLOWEST_KMH <= v <= FASTEST_KMH else 0.0


def _limits(el) -> SpeedSet:
    """An edge's permissible speed and its differential speeds (those of its velocity profiles that differ)."""
    def kmh(text) -> int:
        try:
            v = float(text or 0)
        except ValueError:
            return 0
        return round(v) if SLOWEST_KMH <= v <= FASTEST_KMH else 0
    general = kmh(el.get("vmax"))
    other = {p.get("profileid", ""): kmh(p.get("vmax")) for p in el.iterfind("velocityprofile")}
    return general, tuple(sorted((k, v) for k, v in other.items() if k and v and v != general))


def _grade(el) -> int:
    try:
        g = float(el.get("gradient") or 0)
    except ValueError:
        return 0
    return round(g) if math.isfinite(g) and abs(g) <= MOST_GRADE else 0


def _ends(el) -> Optional[Tuple[str, str]]:
    a, b = el.find("directed/start/point"), el.find("directed/end/point")
    if a is None or b is None:
        return None
    return a.get("nodeid", ""), b.get("nodeid", "")


class _Raw(NamedTuple):
    nodes: Dict[str, Tuple[float, float, str, float]]      # id -> plan x, y, ELR, metres along it
    edges: Dict[Tuple[str, str], float]                     # (lower id, higher id) -> metres
    signals: Set[Tuple[str, str]]                           # (from, to): a signal facing that way
    stations: Dict[str, List[Tuple[str, str, List[str]]]]   # TIPLOC -> (platform, line, plan points)
    named: List[Tuple[str, str, str]] = []                  # each signal's name and its edge (from, to)
    speeds: Dict[Tuple[str, str], float] = {}               # (lower id, higher id) -> line speed, km/h (0: not known)
    limits: Dict[Tuple[str, str], SpeedSet] = {}            # ... -> its permissible and differential speeds
    grades: Dict[Tuple[str, str], int] = {}                 # ... -> gradient from the lower id to the higher


def _read_raw(stream, name: str) -> _Raw:
    nodes: Dict[str, Tuple[float, float, str, float]] = {}
    elrs: Dict[str, str] = {}
    sa: Dict[str, str] = {}
    rop: Dict[str, str] = {}
    edges: Dict[Tuple[str, str], float] = {}
    speeds: Dict[Tuple[str, str], float] = {}
    limits: Dict[Tuple[str, str], SpeedSet] = {}
    grades: Dict[Tuple[str, str], int] = {}
    signals: Set[Tuple[str, str]] = set()
    named: List[Tuple[str, str, str]] = []
    raw: Dict[str, List[Tuple[str, str, str, List[str]]]] = {}
    node_elr: Dict[str, str] = {}
    depth, root = 0, None
    for event, el in safexml.iterparse(stream, name, "TPS_MAX_BYTES", events=("start", "end")):
        if event == "start":
            if root is None:
                root = el
            depth += 1
            continue
        depth -= 1
        if depth != 1:
            continue
        tag = el.tag
        if tag == "node":
            try:
                i = el.get("businessnumber", "")
                nodes[i] = (float(el.get("netx", "")), float(el.get("nety", "")), "", float(el.get("kmvalue") or 0))
                node_elr[i] = el.get("kmregionid", "")
            except ValueError:
                pass
        elif tag == "edge":
            ends = _ends(el)
            if ends is not None and ends[0] != ends[1]:
                key = (min(ends), max(ends))
                try:
                    length = float(el.get("length", ""))
                except ValueError:
                    continue
                edges[key] = min(edges.get(key, length), length)
                speeds[key] = max(speeds.get(key, 0.0), _speed(el))
                got = _limits(el)
                if key not in limits or got > limits[key]:
                    limits[key] = got
                    grades[key] = _grade(el) * (1 if key[0] == ends[0] else -1)
        elif tag == "signal":
            ends = _ends(el)
            if ends is not None:
                signals.add(ends)
                named.append((el.get("name") or "", ends[0], ends[1]))
        elif tag == "kmregionmasterdesc":
            elrs[el.get("id", "")] = _code(el.get("vanillatext") or el.get("text"))
        elif tag == "salinecodedesc":
            sa[el.get("id", "")] = _code(el.get("text"))
        elif tag == "roplinecodedesc":
            rop[el.get("id", "")] = _code(el.get("text"))
        elif tag == "station":
            tip = (el.get("abbrev") or "").strip().upper()
            if tip and tip.replace(" ", "").strip("-"):
                for tr in el.iterfind("track"):
                    way = tr.find("way")
                    pts = [p.get("nodeid", "") for p in way.iterfind("point")] if way is not None else []
                    if len(pts) >= 2:
                        raw.setdefault(tip, []).append((_code(tr.get("longname")), tr.get("salinecode", ""),
                                                        tr.get("roplinecode", ""), pts))
        if root is not None:
            root.clear()                    # (each element read is dropped, so memory stays small)
    for i, (x, y, _e, km) in nodes.items():
        nodes[i] = (x, y, elrs.get(node_elr.get(i, ""), ""), km)
    stations = {tip: [(p, sa.get(s, "") or rop.get(r, ""), pts) for p, s, r, pts in rows] for tip, rows in raw.items()}
    return _Raw(nodes, {k: v for k, v in edges.items() if k[0] in nodes and k[1] in nodes}, signals, stations, named,
                speeds, limits, grades)


def _heading(a: Sequence, b: Sequence) -> float:
    return round(math.degrees(math.atan2(b[1] - a[1], b[0] - a[0])), 1)


def _chains(raw: _Raw) -> List[Tuple[List[str], List[float]]]:
    """The plain stretches between points (and ends): each as its points and the distance to each."""
    adj: Dict[str, List[str]] = defaultdict(list)
    for a, b in raw.edges:
        adj[a].append(b)
        adj[b].append(a)
    stops = {n for n, v in adj.items() if len(v) != 2}
    done: Set[Tuple[str, str]] = set()
    out = []
    for start in sorted(stops, key=lambda s: (len(s), s)):
        for first in sorted(adj[start], key=lambda s: (len(s), s)):
            if (start, first) in done:
                continue
            path = [start, first]
            while path[-1] not in stops:
                ahead = [n for n in adj[path[-1]] if n != path[-2]]
                if not ahead or len(path) > len(adj) + 1:
                    break
                path.append(ahead[0])
            run = [0.0]
            for a, b in zip(path, path[1:]):
                done.add((a, b))
                done.add((b, a))
                run.append(run[-1] + raw.edges[(min(a, b), max(a, b))])
            out.append((path, run))
    return out


def _signalled(fwd: int, back: int) -> int:
    """Which way a stretch is signalled (Chain.signalled) from its numbered signals each way: both ways only where
    the fewer are at least BOTH_SHARE of the more (a lone signal the other way, as where lines meet, does not make
    a line signalled both ways)."""
    if fwd and back and min(fwd, back) >= BOTH_SHARE * max(fwd, back):
        return 3
    return 1 if fwd > back else 2 if back > fwd else (3 if fwd else 0)


def _signals_ahead(raw: _Raw) -> Dict[Tuple[str, str], int]:
    """For each signal's edge (from, to), the metres to the next signal facing the same way, along the line a
    train can take (never turning back: each step keeps within 90 degrees of the last in the plan), the nearest of
    the ways on at points; none past NEXT_SIGNAL_MOST."""
    import heapq
    adj: Dict[str, List[str]] = defaultdict(list)
    for a, b in raw.edges:
        adj[a].append(b)
        adj[b].append(a)
    facing = {(a, b) for name, a, b in raw.named if _SIGNAL.match(name)}     # (numbered signals only)

    def length(a: str, b: str) -> float:
        return raw.edges.get((min(a, b), max(a, b)), 0.0)

    def onward(u: str, v: str, w: str) -> bool:
        (ux, uy, _e, _k), (vx, vy, _f, _l), (wx, wy, _g, _m) = raw.nodes[u], raw.nodes[v], raw.nodes[w]
        return (vx - ux) * (wx - vx) + (vy - uy) * (wy - vy) > 0
    out: Dict[Tuple[str, str], int] = {}
    for a, b in sorted(facing):
        if a not in raw.nodes or b not in raw.nodes:
            continue
        heap = [(length(a, b) / 2, a, b)]               # (metres from the signal to v, having come from u, v)
        seen: Set[Tuple[str, str]] = set()
        best = math.inf
        while heap:
            d, u, v = heapq.heappop(heap)
            if (u, v) in seen or d >= min(best, NEXT_SIGNAL_MOST):
                continue
            seen.add((u, v))
            for w in adj[v]:
                if w == u or w not in raw.nodes or not onward(u, v, w):
                    continue
                step = length(v, w)
                if (v, w) in facing:                    # (a signal is taken to be half way along its edge)
                    best = min(best, d + step / 2)
                else:
                    heapq.heappush(heap, (d + step, v, w))
        if best <= NEXT_SIGNAL_MOST:
            out[(a, b)] = round(best)
    return out


class _PlanGrid:
    """The plan's track segments, filed in a grid, for looking across the railway in the plan."""
    CELL = 50.0

    def __init__(self, raw: _Raw):
        self.segs: List[Tuple[float, float, float, float]] = []
        self.grid: Dict[Tuple[int, int], List[int]] = defaultdict(list)
        for a, b in raw.edges:
            (ax, ay, _e, _k), (bx, by, _f, _l) = raw.nodes[a], raw.nodes[b]
            k = len(self.segs)
            self.segs.append((ax, ay, bx, by))
            for cx in range(int(min(ax, bx) // self.CELL), int(max(ax, bx) // self.CELL) + 1):
                for cy in range(int(min(ay, by) // self.CELL), int(max(ay, by) // self.CELL) + 1):
                    self.grid[(cx, cy)].append(k)

    def across(self, px: float, py: float, ux: float, uy: float) -> Optional[Tuple[float, int]]:
        """How far across (0 left to 1 right, looking along (ux, uy)) the track at (px, py) is among the tracks
        beside it, and how many there are; None when no track is found there."""
        nx, ny = -uy, ux
        a, b = (px - nx * ACROSS_PLAN, py - ny * ACROSS_PLAN), (px + nx * ACROSS_PLAN, py + ny * ACROSS_PLAN)
        found: List[float] = []
        seen: Set[int] = set()
        for cx in range(int(min(a[0], b[0]) // self.CELL), int(max(a[0], b[0]) // self.CELL) + 1):
            for cy in range(int(min(a[1], b[1]) // self.CELL), int(max(a[1], b[1]) // self.CELL) + 1):
                for k in self.grid.get((cx, cy), ()):
                    if k in seen:
                        continue
                    seen.add(k)
                    ax, ay, bx, by = self.segs[k]
                    dx, dy = bx - ax, by - ay
                    den = nx * dy - ny * dx
                    if abs(den) < 1e-9:
                        continue
                    t = ((ax - px) * dy - (ay - py) * dx) / den
                    u = ((ax - px) * ny - (ay - py) * nx) / den
                    if 0.0 <= u <= 1.0 and abs(t) <= ACROSS_PLAN:
                        found.append(t)
        if not found:
            return None
        found.sort()
        lanes: List[float] = []
        for t in found:
            if not lanes or t - lanes[-1] > SAME_TRACK:
                lanes.append(t)
        mine = min(range(len(lanes)), key=lambda i: abs(lanes[i]))
        lo = hi = mine
        while lo > 0 and lanes[lo] - lanes[lo - 1] <= GAP_PLAN:
            lo -= 1
        while hi + 1 < len(lanes) and lanes[hi + 1] - lanes[hi] <= GAP_PLAN:
            hi += 1
        n = hi - lo + 1
        return ((mine - lo) / (n - 1) if n > 1 else 0.5), n


def _mark_places(length: float) -> List[float]:
    """Where along a stretch this long its points placed on the map are (metres from its first point)."""
    room = length - 2 * MARK_END
    if room < 0:
        return []
    count = int(room // MARK_STEP) + 1
    if count == 1:
        return [length / 2]
    return [MARK_END + k * room / (count - 1) for k in range(count)]


def _in_line(marks: Sequence[Mark]) -> List[Mark]:
    """The most of a stretch's placed points that follow on from one another: none further from the one before
    than JUMP_ROOM times the distance along the track between them plus JUMP_SLACK (a mileage on the wrong ELR, or
    a stretch of an ELR placed far off, puts a point kilometres away: one put Folkestone's track in Glasgow), and
    none at the very place of the one before."""
    if len(marks) < 2:
        return list(marks)
    best = [1] * len(marks)
    back = [-1] * len(marks)
    for j in range(1, len(marks)):
        b = marks[j]
        for i in range(max(0, j - JUMP_LOOK), j):
            a = marks[i]
            if best[i] + 1 > best[j] and (b.east, b.north) != (a.east, a.north) and (
                    math.hypot(b.east - a.east, b.north - a.north) <= JUMP_ROOM * abs(b.at - a.at) + JUMP_SLACK):
                best[j], back[j] = best[i] + 1, i
    k = max(range(len(marks)), key=lambda j: (best[j], -j))
    out: List[Mark] = []
    while k >= 0:
        out.append(marks[k])
        k = back[k]
    return out[::-1]


def _signal_mileage(raw: _Raw, adj: Dict[str, List[str]], a: str, b: str) -> Optional[Tuple[str, float, float]]:
    """A signal's ELR, mileage (metres) and which way its mileage runs as trains pass it (1 rising, -1 falling),
    for the signal on the edge from a to b: half way along the edge where both ends are on one ELR, else at the end
    on one; the way from the nearest points either side along the line (SIGNAL_LOOK edges each way, keeping
    straight on at points) that are on that ELR with different mileages. None when no such pair is found."""
    def onward(u: str, v: str) -> List[str]:
        out: List[str] = [v]
        for _step in range(SIGNAL_LOOK):
            (ux, uy), (vx, vy) = raw.nodes[u][:2], raw.nodes[v][:2]
            d1 = math.hypot(vx - ux, vy - uy)
            ahead = []
            for w in adj.get(v, ()):
                if w == u or w not in raw.nodes:
                    continue
                wx, wy = raw.nodes[w][:2]
                d2 = math.hypot(wx - vx, wy - vy)
                cos = ((vx - ux) * (wx - vx) + (vy - uy) * (wy - vy)) / (d1 * d2) if d1 and d2 else 0.0
                if cos > 0:
                    ahead.append((-cos, w))
            if not ahead:
                break
            u, v = v, min(ahead)[1]
            out.append(v)
        return out
    (_ax, _ay, ae, ak), (_bx, _by, be, bk) = raw.nodes[a], raw.nodes[b]
    elr = ae or be
    if not elr:
        return None
    km = (ak + bk) / 2 if ae == be else ak if ae == elr else bk
    before = [n for n in onward(b, a) if raw.nodes[n][2] == elr]       # (from a, back the way trains come)
    after = [n for n in onward(a, b) if raw.nodes[n][2] == elr]        # (from b, on the way they go)
    seq = [raw.nodes[n][3] for n in before[::-1] + after]               # (their mileages, the way trains go)
    mid = 2 * len(before) - 1                                           # (the signal is between these two)
    pairs = sorted((abs(p + q - mid), q - p, p, q) for p in range(len(seq)) for q in range(p + 1, len(seq)))
    for _centre, _width, p, q in pairs:                                 # (the nearest the signal first)
        if seq[p] != seq[q]:
            return elr, km, (1.0 if seq[q] > seq[p] else -1.0)
    return None


def build(raw: _Raw, mileages=None, graph: Optional[dict] = None) -> Model:
    """What is shipped from what was read: each timing point's tracks, and the plain stretches between points with
    a point every MARK_STEP or so placed on the map (by `mileages`, rstools.network.mileage.Mileages; the shipped
    mileages when None). Given `graph` (rstools.network.tracks' graph), each numbered signal is put on its own
    track of it, as far across as TPS has it, and one further than SIGNAL_REACH from every track is left out."""
    if mileages is None:
        from rstools.network import mileage
        mileages = mileage.Mileages(mileage.load())
    found = _chains(raw)
    number: Dict[str, int] = {}
    for path, _run in found:
        for n in path:
            number.setdefault(n, len(number))
    grid = _PlanGrid(raw)
    chains: List[Chain] = []
    numbered = {(a, b) for name, a, b in raw.named if _SIGNAL.match(name)}
    set_of: Dict[SpeedSet, int] = {s: i for i, s in enumerate(sorted(set(raw.limits.values())))}
    for path, run in found:
        pts = [raw.nodes[n] for n in path]
        fwd = any((a, b) in raw.signals for a, b in zip(path, path[1:]))
        back = any((b, a) in raw.signals for a, b in zip(path, path[1:]))
        way = 1 if fwd and not back else 2 if back and not fwd else 0
        signalled = _signalled(sum(1 for a, b in zip(path, path[1:]) if (a, b) in numbered),
                               sum(1 for a, b in zip(path, path[1:]) if (b, a) in numbered))
        marks: List[Mark] = []
        for where in _mark_places(run[-1]):
            i = max(k for k in range(len(run) - 1) if run[k] <= where)
            seg = run[i + 1] - run[i]
            t = (where - run[i]) / seg if seg else 0.0
            (ax, ay, ae, ak), (bx, by, be, bk) = pts[i], pts[i + 1]
            elr, km = (ae, ak + (bk - ak) * t) if ae == be else ((ae, ak) if t < 0.5 else (be, bk))
            at = mileages.place(elr, km / MILE, 0.0) if elr else None      # (none past the ELR's ends)
            d = math.hypot(bx - ax, by - ay)
            side = grid.across(ax + (bx - ax) * t, ay + (by - ay) * t, (bx - ax) / d, (by - ay) / d) if d else None
            if at is not None and side is not None:
                marks.append(Mark(round(where), round(at[0]), round(at[1]), round(side[0], 3), side[1]))
        chains.append(Chain(tuple(number[n] for n in path), tuple(round(r) for r in run), way,
                            _heading(pts[0], pts[1]), _heading(pts[-2], pts[-1]), tuple(_in_line(marks)),
                            tuple(raw.speeds.get((min(a, b), max(a, b)), 0.0) for a, b in zip(path, path[1:])),
                            tuple(set_of.get(raw.limits.get((min(a, b), max(a, b)), (0, ())), -1)
                                  for a, b in zip(path, path[1:])),
                            tuple(raw.grades.get((min(a, b), max(a, b)), 0) * (1 if a < b else -1)
                                  for a, b in zip(path, path[1:])),
                            signalled))
    signals: List[Signal] = []
    next_at = _signals_ahead(raw)
    adj: Dict[str, List[str]] = defaultdict(list)
    for x, y in raw.edges:
        adj[x].append(y)
        adj[y].append(x)
    rail = None
    if graph and graph.get("edges"):
        from rstools.livefeed.position import across_tracks
        from rstools.network import model as network_model
        rail = network_model._railway(graph, NORTH)
    for name, a, b in raw.named:
        m = _SIGNAL.match(name)
        if not m or a not in raw.nodes or b not in raw.nodes:
            continue
        on_elr = _signal_mileage(raw, adj, a, b)
        if on_elr is None:
            continue                            # (which way it faces is taken from its ELR's mileage)
        elr, km, ahead = on_elr
        (ax, ay, _ae, _ak), (bx, by, _be, _bk) = raw.nodes[a], raw.nodes[b]
        at = mileages.place(elr, km / MILE, 0.0)
        p, q = (mileages.place(elr, (km - ahead * SIGNAL_STEP) / MILE, 0.0),
                mileages.place(elr, (km + ahead * SIGNAL_STEP) / MILE, 0.0))
        d = math.hypot(bx - ax, by - ay)
        side = grid.across((ax + bx) / 2, (ay + by) / 2, (bx - ax) / d, (by - ay) / d) if d else None
        if at is None or p is None or q is None or p == q or side is None:
            continue
        heading = math.atan2(q[1] - p[1], q[0] - p[0])
        if rail is not None:                    # (on its own track: the ELR's line only runs near the railway)
            unit = network_model.UNIT
            on = across_tracks(rail, (at[0] / unit, (NORTH - at[1]) / unit), (math.cos(heading), -math.sin(heading)),
                               side[0], side[1], SIGNAL_REACH / unit)
            if not on:
                continue
            at = (on[0][0] * unit, NORTH - on[0][1] * unit)
        signals.append(Signal(re.sub(r"\s+", "", m.group(1).upper()), round(at[0]), round(at[1]),
                              round(math.degrees(heading), 1), round(side[0], 3),
                              side[1], number.get(a, -1), number.get(b, -1), next_at.get((a, b), 0)))
    tracks: Dict[str, List[Track]] = {}
    for tip, rows in raw.stations.items():
        got: List[Track] = []
        for platform, line, ids in rows:
            pts = [raw.nodes[i] for i in ids if i in raw.nodes]
            if len(pts) < 2:
                continue
            vx, vy = pts[-1][0] - pts[0][0], pts[-1][1] - pts[0][1]
            d = math.hypot(vx, vy)
            if d == 0:
                continue
            got.append(Track(platform, line, round(vx / d, 3), round(vy / d, 3),
                             round(sum(p[0] for p in pts) / len(pts), 1), round(sum(p[1] for p in pts) / len(pts), 1),
                             tuple(number[i] for i in ids if i in number)))
        if got:
            tracks[tip] = sorted(set(got))
    return Model(dict(sorted(tracks.items())), chains, sorted(set(signals)), list(set_of))


def read(stream, name: str = "TPS XML", mileages=None, graph: Optional[dict] = None) -> Model:
    """What is shipped, from a TPS XML stream, read through rstools.safexml (no DOCTYPE or ENTITY, at most
    TPS_MAX_BYTES)."""
    return build(_read_raw(stream, name), mileages, graph)


def from_file(path: str, mileages=None, graph: Optional[dict] = None) -> Model:
    """What is shipped, from a TPS extract (.tar.bz2 or .xml)."""
    with contextlib.ExitStack() as stack:
        return read(*_open(path, stack), mileages=mileages, graph=graph)


def write(model: Model, path: str = TPS_FILE) -> None:
    rows = {tip: [list(t[:6]) + [list(t.nodes)] for t in tracks] for tip, tracks in model.tracks.items()}
    chains = [[c.way, c.h0, c.h1, _pack_marks(c.marks), steps(c.nodes), steps(c.run), list(c.speeds)]
              + ([list(c.sets), list(c.grades), c.signalled] if c.sets else []) for c in model.chains]
    signals = [list(sg) for sg in model.signals]
    sets = [[g, [list(p) for p in other]] for g, other in model.speed_sets]
    with zfile.open_write(path) as fh:                 # (the same bytes from the same extract)
        fh.write(json.dumps({"source": ATTRIBUTION, "places": rows, "chains": chains, "signals": signals,
                             "speedsets": sets, "packed": PACKED, "up": model.up}, separators=(",", ":"),
                            sort_keys=True).encode("utf-8"))


def _pack_marks(marks: Sequence[Mark]) -> list:
    """A stretch's marks by column: how far along, east and north in steps; then across, and of how many."""
    if not marks:
        return []
    cols = list(zip(*marks))
    return [steps(cols[0]), steps(cols[1]), steps(cols[2]), list(cols[3]), list(cols[4])]



def _number(v) -> bool:
    return type(v) in (int, float) and math.isfinite(v)


def _track(row) -> Optional[Track]:
    if not (isinstance(row, list) and len(row) == 7 and isinstance(row[0], str) and isinstance(row[1], str)
            and _numbers(row[2:6]) and _whole(row[6]) and (not row[6] or min(row[6]) >= 0)):
        return None
    return Track(row[0], row[1], float(row[2]), float(row[3]), float(row[4]), float(row[5]), tuple(row[6]))


def _chain(row) -> Optional[Chain]:
    if not (isinstance(row, list) and len(row) in (6, 7, 9, 10) and row[0] in (0, 1, 2) and _number(row[1])
            and _number(row[2])
            and isinstance(row[4], list) and isinstance(row[5], list) and len(row[4]) == len(row[5]) >= 2
            and all(type(v) is int and v >= 0 for v in row[4]) and all(_number(v) for v in row[5])):
        return None
    marks = row[3]
    if not (isinstance(marks, list) and all(isinstance(m, list) and len(m) == 5 and all(_number(v) for v in m)
                                            for m in marks)):
        return None
    speeds = row[6] if len(row) >= 7 else []
    if not (isinstance(speeds, list) and len(speeds) in (0, len(row[4]) - 1) and all(_number(v) for v in speeds)):
        return None
    sets, grades = (row[7], row[8]) if len(row) >= 9 else ([], [])
    signalled = row[9] if len(row) == 10 else 0
    edges = len(row[4]) - 1
    if not (isinstance(sets, list) and isinstance(grades, list) and len(sets) == len(grades) in (0, edges)
            and all(type(v) is int for v in sets + grades) and signalled in (0, 1, 2, 3)):
        return None
    return Chain(tuple(row[4]), tuple(float(v) for v in row[5]), row[0], float(row[1]), float(row[2]),
                 tuple(Mark(float(m[0]), float(m[1]), float(m[2]), float(m[3]), int(m[4])) for m in marks),
                 tuple(float(v) for v in speeds), tuple(sets), tuple(grades), signalled)


_FLOATS: Dict[float, float] = {}     # while a model is read: one object for each number met again and again (line
_INTS: Dict[int, int] = {}           # speeds, speed sets, gradients, places across): about 15 MB less


def _same(values, memo: dict) -> tuple:
    return tuple(memo.setdefault(v, v) for v in values)


def _packed_chain(row) -> Optional[Chain]:
    """A chain as stored packed (each column of its marks, its points and distances in steps)."""
    if not (isinstance(row, list) and len(row) in (6, 7, 9, 10) and row[0] in (0, 1, 2) and _number(row[1])
            and _number(row[2]) and _whole(row[4]) and _whole(row[5]) and len(row[4]) == len(row[5]) >= 2):
        return None
    nodes, run = unsteps(row[4]), unsteps(row[5])
    if min(nodes) < 0:
        return None
    marks = row[3]
    if marks:
        if not (isinstance(marks, list) and len(marks) == 5 and _whole(marks[0]) and _whole(marks[1])
                and _whole(marks[2]) and _numbers(marks[3]) and _whole(marks[4])
                and len({len(c) for c in marks}) == 1):
            return None
        at, east, north, frac, of = marks
        marks = tuple(map(Mark, map(float, unsteps(at)), map(float, unsteps(east)), map(float, unsteps(north)),
                          _same(map(float, frac), _FLOATS), _same(of, _INTS), strict=True))
    speeds = row[6] if len(row) >= 7 else []
    if not (_numbers(speeds) and len(speeds) in (0, len(nodes) - 1)):
        return None
    sets, grades = (row[7], row[8]) if len(row) >= 9 else ([], [])
    signalled = row[9] if len(row) == 10 else 0
    if not (_whole(sets) and _whole(grades) and len(sets) == len(grades) in (0, len(nodes) - 1)
            and signalled in (0, 1, 2, 3)):
        return None
    return Chain(tuple(nodes), tuple(map(float, run)), row[0], float(row[1]), float(row[2]), tuple(marks),
                 _same(map(float, speeds), _FLOATS), _same(sets, _INTS), _same(grades, _INTS), signalled)


def _speed_set(row) -> SpeedSet:
    if not (isinstance(row, list) and len(row) == 2 and type(row[0]) is int and isinstance(row[1], list)
            and all(isinstance(p, list) and len(p) == 2 and isinstance(p[0], str) and type(p[1]) is int
                    for p in row[1])):
        return 0, ()
    return row[0], tuple((p[0], p[1]) for p in row[1])


def _signal(row) -> Optional[Signal]:
    if not (isinstance(row, list) and len(row) in (6, 8, 9) and isinstance(row[0], str)
            and _numbers(row[1:])):
        return None
    ends = (int(row[6]), int(row[7])) if len(row) >= 8 else (-1, -1)
    return Signal(row[0], float(row[1]), float(row[2]), float(row[3]), float(row[4]), int(row[5]), *ends,
                  int(row[8]) if len(row) == 9 else 0)


def load_model(path: str = TPS_FILE) -> Model:
    """The shipped model (empty when the file is missing or not readable)."""
    if path in _CACHE:
        return _CACHE[path]
    out = Model({}, [])
    with quietgc.held():                            # (no collection meanwhile: rstools.quietgc)
        try:
            most = limits.get("NETWORK_DATA_MAX_BYTES")
            from rstools.fsutil import read_most
            with zfile.open_read(path) as fh:
                unpacked = read_most(fh, most)              # never more than the limit, however far it unpacks
            if len(unpacked) <= most:
                data = jsonparts.loads(unpacked.decode("utf-8"))   # (in parts: rstools.jsonparts)
                del unpacked                                # (its text is not needed once read: a lower peak)
                data = data if isinstance(data, dict) else {}
                tracks: Dict[str, List[Track]] = {}
                for tip, rows in (data.get("places") or {}).items():
                    got = [t for t in (_track(r) for r in rows) if t is not None] if isinstance(rows, list) else []
                    if got:
                        tracks[str(tip)] = got
                read_chain = _packed_chain if packed(data) else _chain
                chains = [c for c in map(read_chain, data.get("chains") or []) if c is not None]
                signals = [sg for sg in (_signal(r) for r in data.get("signals") or []) if sg is not None]
                sets = [_speed_set(r) for r in data.get("speedsets") or []]
                up = data.get("up")
                up = up if isinstance(up, dict) else {}
                out = Model(tracks, chains, signals, sets, {str(k): bool(v) for k, v in up.items()})
        except (OSError, ValueError, EOFError, TypeError, AttributeError):    # (unreadable, or not the model's shape)
            out = Model({}, [])
        finally:
            _FLOATS.clear()
            _INTS.clear()
    _CACHE[path] = out
    return out


def load(path: str = TPS_FILE) -> Dict[str, List[Track]]:
    """The shipped tracks of each timing point ({} when the file is missing or not readable)."""
    return load_model(path).tracks


_GRID: Dict[int, Dict[str, Tuple[float, float]]] = {}


def grid_places(model: Optional[Model] = None) -> Dict[str, Tuple[float, float]]:
    """Every timing point TPS places on the map (British National Grid east, north): the middle of where its tracks'
    points are, read from the stretches' points placed every MARK_STEP or so. Many junctions, yards and sidings
    are here but not in the shipped timing points (BPLAN gives them no place, or one far off the railway). Made
    once for the model."""
    model = load_model() if model is None else model
    got = _GRID.get(id(model))
    if got is not None:
        return got
    at_node: Dict[int, Tuple[float, float]] = {}
    for c in model.chains:
        marks = c.marks
        if not marks:
            continue
        for node, run in zip(c.nodes, c.run):
            if node in at_node:
                continue
            k = bisect.bisect_left([m.at for m in marks], run)
            if k <= 0:
                at_node[node] = (marks[0].east, marks[0].north)
            elif k >= len(marks):
                at_node[node] = (marks[-1].east, marks[-1].north)
            else:
                a, b = marks[k - 1], marks[k]
                f = (run - a.at) / (b.at - a.at) if b.at > a.at else 0.0
                at_node[node] = (a.east + (b.east - a.east) * f, a.north + (b.north - a.north) * f)
    out: Dict[str, Tuple[float, float]] = {}
    for tip, tracks in model.tracks.items():
        pts = [at_node[n] for t in tracks for n in t.nodes if n in at_node]
        if pts:
            out[tip] = (sum(e for e, _n in pts) / len(pts), sum(n for _e, n in pts) / len(pts))
    _GRID.clear()
    _GRID[id(model)] = out
    return out


# ------------------------------------------------------------------------------------------- the booked track
def _centre(tracks: Sequence[Track]) -> Tuple[float, float]:
    return sum(t.mx for t in tracks) / len(tracks), sum(t.my for t in tracks) / len(tracks)


def _line_names(code: str) -> List[str]:
    """The names TPS may give a station's own track of a running line: a timetable names the line (FL, SL, ML,
    GL) where TPS often names each way of it (UF and DF, US and DS, UM and DM, UGL and DGL)."""
    base = code[:-1] if len(code) > 1 and code.endswith("L") else code
    return [d + c for d in "UD" for c in dict.fromkeys((code, base))]


class Booked(NamedTuple):
    track: Track
    along: bool                     # the train runs the way the track's run goes
    frac: float                     # how far across the railway, looking the way it runs (0 left to 1 right)
    of: int                         # of how many tracks


def pick(tip: str, platform: str = "", line: str = "", before: str = "", after: str = "",
         data: Optional[Dict[str, List[Track]]] = None) -> Optional[Booked]:
    """The train's booked track at timing point `tip`, looking the way it runs (from the timing point `before`
    towards `after`; either may be ''), and how far across the railway it is. None when TPS does not know the
    platform or line there, or which way the train runs. The platform is looked for first (the platform's name),
    then the line (its line code, or a running line's name, or either way of it: _line_names). With neither, the
    track is the one there that runs the train's way, when there is only one (a two-track line's)."""
    data = load() if data is None else data
    here = data.get(tip)
    if not here:
        return None
    p, ln = _code(platform), _code(line)
    names = _line_names(ln) if ln else []
    vague = not (p or ln)
    want = here if vague else ([t for t in here if p and t.platform == p]
                               or [t for t in here if ln and ln in (t.line, t.platform)]
                               or [t for t in here if t.line in names or t.platform in names])
    if not want:
        return None
    centre = _centre(here)
    a = _centre(data[before]) if before in data and before != tip else centre
    b = _centre(data[after]) if after in data and after != tip else centre
    hx, hy = b[0] - a[0], b[1] - a[1]
    if hx == 0 and hy == 0:
        return None
    track = max(want, key=lambda t: t.vx * hx + t.vy * hy)    # the way of the track that goes the train's way
    along = track.vx * hx + track.vy * hy >= 0
    ux, uy = (track.vx, track.vy) if along else (-track.vx, -track.vy)

    def across(t: Track) -> float:          # how far to the right of the way it runs (y down: left is negative)
        return ux * (t.my - centre[1]) - uy * (t.mx - centre[0])
    offsets = sorted(across(t) for t in here)
    lanes: List[float] = []
    for o in offsets:
        if not lanes or o - lanes[-1] > SAME_TRACK:
            lanes.append(o)
    def lane(t: Track) -> int:
        return min(range(len(lanes)), key=lambda i: abs(lanes[i] - across(t)))
    if vague:                               # only one track runs the train's way
        norm = math.hypot(hx, hy)
        if len({lane(t) for t in here if t.vx * hx + t.vy * hy > 0.5 * norm}) != 1:
            return None
    rank = lane(track)
    return Booked(track, along, (rank / (len(lanes) - 1) if len(lanes) > 1 else 0.5), len(lanes))


def booked(tip: str, platform: str = "", line: str = "", before: str = "", after: str = "",
           data: Optional[Dict[str, List[Track]]] = None) -> Optional[Tuple[float, int]]:
    """How far across the railway the booked track is (pick): (0 at the far left to 1 at the far right, how many
    tracks there are across), or None."""
    got = pick(tip, platform, line, before, after, data)
    return (got.frac, got.of) if got else None


# ------------------------------------------------------------------------------------------- between timing points
class Step(NamedTuple):
    """A part of a route: along chain `chain`, first to last point (forward) or back, from distance a to b along
    it (a > b going back)."""
    chain: int
    forward: bool
    a: float
    b: float


def _turn(h_in: float, h_out: float) -> float:
    """What a move from heading h_in to h_out costs: nothing straight on, TURN turning off at a junction, and
    infinity turning back (from one diverging leg of points onto the other)."""
    d = abs((h_out - h_in + 180.0) % 360.0 - 180.0)
    return math.inf if d > TURN_MOST else TURN if d > TURN_FROM else 0.0


class Router:
    """Routes along TPS's tracks between two booked tracks."""

    def __init__(self, model: Model):
        self.chains = model.chains
        self.adj: Dict[int, List[Tuple[int, bool]]] = defaultdict(list)    # point -> (chain, leaving forward)
        for k, c in enumerate(self.chains):
            self.adj[c.nodes[0]].append((k, True))
            self.adj[c.nodes[-1]].append((k, False))
        wanted = {n for rows in model.tracks.values() for t in rows for n in t.nodes}
        wanted |= {n for sg in model.signals for n in (sg.a, sg.b) if n >= 0}
        self._span = max((len(c.nodes) for c in self.chains), default=1)
        self.where: Dict[int, List[int]] = defaultdict(list)   # a track's point -> chain * _span + its index there
        for k, c in enumerate(self.chains):                    # (one number, not a pair: about 12 MB less)
            for i, n in enumerate(c.nodes):
                if n in wanted:
                    self.where[n].append(k * self._span + i)

    def _edge(self, a: int, b: int) -> Optional[Tuple[int, int, bool]]:
        """The chain holding the track from point a to point b next to it: (chain, a's index, forward)."""
        for at in self.where.get(a, ()):
            k, i = divmod(at, self._span)
            nodes = self.chains[k].nodes
            if i + 1 < len(nodes) and nodes[i + 1] == b:
                return k, i, True
            if i > 0 and nodes[i - 1] == b:
                return k, i, False
        return None

    def _cost(self, k: int, forward: bool, length: float) -> float:
        way = self.chains[k].way
        return length * (AGAINST if (way == 2 and forward) or (way == 1 and not forward) else 1.0)

    def _h_in(self, k: int, forward: bool) -> float:
        c = self.chains[k]
        return c.h1 if forward else c.h0 + 180.0

    def _h_out(self, k: int, forward: bool) -> float:
        c = self.chains[k]
        return c.h0 if forward else c.h1 + 180.0

    def route(self, start: Booked, goal: Booked, most: float) -> Optional[List[Step]]:
        """The route from leaving the start's track to arriving on the goal's, each the way the train runs on it,
        or None when there is none within `most` (metres, counted with the costs of running against signals and
        turning off)."""
        sa = list(start.track.nodes if start.along else start.track.nodes[::-1])
        ga = list(goal.track.nodes if goal.along else goal.track.nodes[::-1])
        if len(sa) < 2 or len(ga) < 2:
            return None
        leave = self._edge(sa[-2], sa[-1])          # the start track's last bit, the way it runs
        enter = self._edge(ga[0], ga[1])            # ... and the goal's first
        if leave is None or enter is None:
            return None
        lk, li_prev, lf = leave
        li = li_prev + (1 if lf else -1)            # the index of the start track's last point on its chain
        ek, ei, ef = enter
        lc, ec = self.chains[lk], self.chains[ek]
        if lk == ek and lf == ef and (ei >= li if lf else ei <= li):                   # on along the same stretch
            return [Step(lk, lf, lc.run[li], ec.run[ei])]
        # first: on to the end of the start's stretch
        end = lc.nodes[-1] if lf else lc.nodes[0]
        first = Step(lk, lf, lc.run[li], lc.run[-1] if lf else 0.0)
        c0 = self._cost(lk, lf, abs(first.b - first.a))
        # last: from the start of the goal's stretch (the way it runs) to the goal's first point
        entry = ec.nodes[0] if ef else ec.nodes[-1]
        last = Step(ek, ef, 0.0 if ef else ec.run[-1], ec.run[ei])
        c_last = self._cost(ek, ef, abs(last.b - last.a))
        State = Tuple[int, int, bool]                                   # (point, chain arrived by, forward)
        best: Dict[State, float] = {(end, lk, lf): c0}
        prev: Dict[State, State] = {}
        heap: List[Tuple[float, int, bool, int]] = [(c0, end, lf, lk)]
        found: Optional[Tuple[float, State]] = None
        while heap:
            cost, node, fwd, k = heapq.heappop(heap)
            state = (node, k, fwd)
            if cost > best.get(state, math.inf) or cost > most:
                continue
            if found is not None and cost >= found[0]:
                break
            h_in = self._h_in(k, fwd)
            if node == entry:
                total = cost + _turn(h_in, self._h_out(ek, ef)) + c_last
                if total <= most and (found is None or total < found[0]):
                    found = (total, state)
            for nk, nf in self.adj.get(node, ()):
                if nk == k and nf != fwd and self.chains[k].nodes[0] != self.chains[k].nodes[-1]:
                    continue                                           # (no turning back on the same stretch)
                c = self.chains[nk]
                nxt = c.nodes[-1] if nf else c.nodes[0]
                ncost = cost + _turn(h_in, self._h_out(nk, nf)) + self._cost(nk, nf, c.run[-1])
                nstate = (nxt, nk, nf)
                if ncost < best.get(nstate, math.inf) and ncost <= most:
                    best[nstate] = ncost
                    prev[nstate] = state
                    heapq.heappush(heap, (ncost, nxt, nf, nk))
        if found is None or found[0] > most:
            return None
        steps: List[Step] = []
        state = found[1]
        while state in prev:
            _node, k, fwd = state
            c = self.chains[k]
            steps.append(Step(k, fwd, 0.0 if fwd else c.run[-1], c.run[-1] if fwd else 0.0))
            state = prev[state]
        return [first] + steps[::-1] + [last]

    def timing(self, steps: Iterable[Step]) -> Tuple[List[float], List[float]]:
        """How far along a route (metres) and how long at line speed to get there (seconds), at each change of
        speed: a train at line speed is `dist` along it `secs` after it set off (an edge whose speed is not set is
        taken at UNKNOWN_KMH)."""
        dist, secs = [0.0], [0.0]
        for s in steps:
            c = self.chains[s.chain]
            lo, hi = min(s.a, s.b), max(s.a, s.b)
            order = range(len(c.run) - 1) if s.forward else range(len(c.run) - 2, -1, -1)
            for i in order:
                piece = min(hi, c.run[i + 1]) - max(lo, c.run[i])
                if piece <= 0:
                    continue
                kmh = c.speeds[i] if i < len(c.speeds) and c.speeds[i] > 0 else UNKNOWN_KMH
                dist.append(dist[-1] + piece)
                secs.append(secs[-1] + piece / (kmh / 3.6))
        return dist, secs

    def between_signals(self, a: Signal, b: Signal, most: float) -> Optional[List[Step]]:
        """The route from passing signal a to passing signal b (within `most` metres), or None."""
        if min(a.a, a.b, b.a, b.b) < 0:
            return None
        start = Booked(Track("", "", 0.0, 0.0, 0.0, 0.0, (a.a, a.b)), True, 0.5, 1)
        goal = Booked(Track("", "", 0.0, 0.0, 0.0, 0.0, (b.a, b.b)), True, 0.5, 1)
        return self.route(start, goal, most)

    def marks(self, steps: Iterable[Step]) -> List[Mark]:
        """The points placed on the map that a route runs past, in the order it passes them, each looking the way
        the train runs (its `at`: how far along the route it is)."""
        out: List[Mark] = []
        gone = 0.0
        for s in steps:
            lo, hi = min(s.a, s.b), max(s.a, s.b)
            here = [m for m in self.chains[s.chain].marks if lo <= m.at <= hi]
            for m in sorted(here, key=lambda m: m.at, reverse=not s.forward):
                out.append(Mark(gone + abs(m.at - s.a), m.east, m.north,
                                m.frac if s.forward else round(1.0 - m.frac, 3), m.of))
            gone += hi - lo
        return out


# ------------------------------------------------------------------------------------------- train describer berths
BERTH_REACH = 3000.0                        # metres: a berth's signal is this near the place SMART gives the berth
AREA_ROOM = 1000.0                          # ... or, for a berth SMART does not list, this near its area's berths
PREFIX_SHARE = 0.2                          # a plate letter this share of an area's matched berths is one it uses
PLATE_ROOM = 10000.0                        # ... and a signal a signalling table names, this near its area's berths


def plate(text: str) -> Optional[Tuple[str, int, str]]:
    """A signal plate or berth name as its letters, number and suffix: 'T273' and berth '0273' are ('T', 273, '')
    and ('', 273, ''); None when it is not a number with letters round it."""
    m = _PLATE.match((text or "").strip().upper())
    return (m.group(1), int(m.group(2)), m.group(3)) if m else None


class BerthSignals:
    """The signal each train describer berth is named after (berth 0273 in area TB is signal T273 at Three
    Bridges). `known` gives the place (British National Grid) SMART puts each berth it lists: the berth's signal is
    the TPS signal of its number nearest there (within BERTH_REACH), with the plate letters its area uses most
    (learned from the berths with one signal of their number near); a berth SMART does not list is matched only
    when one signal of its number, with its area's letters, is near the area's other berths."""

    def __init__(self, signals: Sequence[Signal], known: Dict[Tuple[str, str], Tuple[float, float]],
                 mapped: Sequence[Signal] = ()):
        self.known = known
        self.by_number: Dict[int, List[Tuple[str, str, Signal]]] = defaultdict(list)
        for sg in signals:
            got = plate(sg.name)
            if got is not None:
                self.by_number[got[1]].append((got[0], got[2], sg))
        # signals OpenStreetMap numbers (`mapped`, of 0: no track or facing known), for a signalling table's signal
        # TPS does not have
        self.mapped_by_number: Dict[int, List[Tuple[str, str, Signal]]] = defaultdict(list)
        for sg in mapped:
            got = plate(sg.name)
            if got is not None:
                self.mapped_by_number[got[1]].append((got[0], got[2], sg))
        places: Dict[str, List[Tuple[float, float]]] = defaultdict(list)
        votes: Dict[str, Dict[str, int]] = defaultdict(lambda: defaultdict(int))
        for (area, berth), at in known.items():
            places[area].append(at)
            near = self._near(berth, at, BERTH_REACH)
            if len(near) == 1:
                votes[area][near[0][0]] += 1
        self.areas: Dict[str, Tuple[float, float, float]] = {}            # area -> centre, how far its berths go
        for area, pts in places.items():
            cx, cy = sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts)
            self.areas[area] = (cx, cy, max(math.hypot(p[0] - cx, p[1] - cy) for p in pts))
        self.prefixes: Dict[str, Set[str]] = {}
        for area, count in votes.items():
            total = sum(count.values())
            self.prefixes[area] = {k for k, n in count.items() if n >= PREFIX_SHARE * total}
        self._found: Dict[Tuple[str, str, bool], Optional[Signal]] = {}

    def _near(self, berth: str, at: Tuple[float, float], reach: float) -> List[Tuple[str, str, Signal, float]]:
        got = plate(berth)
        if got is None:
            return []
        out = []
        for prefix, suffix, sg in self.by_number.get(got[1], ()):
            d = math.hypot(sg.east - at[0], sg.north - at[1])
            if d <= reach and (not got[2] or suffix == got[2]):
                out.append((prefix, suffix, sg, d))
        return sorted(out, key=lambda c: c[3])

    def find(self, area: str, berth: str, plated: bool = False) -> Optional[Signal]:
        """The signal the berth is named after, or None when it is not known. `plated`: `berth` is a signal's plate
        as Network Rail's signalling table writes it (TW103, or 160 where the table gives no letters), so its
        letters are the plate's own (a train describer berth's letters are not: berth A273 is not signal A273)."""
        key = (area, berth, plated)
        if key not in self._found:
            self._found[key] = self._find_plate(area, berth) if plated else self._find(area, berth)
        return self._found[key]

    def _find_plate(self, area: str, name: str) -> Optional[Signal]:
        """A signal named in a signalling table: near the place SMART gives its berth, else anywhere near its area's
        berths (PLATE_ROOM: a plate's letters and number are one signal for miles round). Without letters, the
        area's own letters are tried first, then a signal of that number of any letters when it is the only one
        near. A suffix TPS does not write (S111R where TPS has A111) is the signal of that number."""
        got = plate(name)
        if got is None:
            return None
        letters, number, suffix = got
        at = next((self.known[(area, b)] for b in (name, f"{number:04d}{suffix}", f"{number:04d}", str(number))
                   if (area, b) in self.known), None)
        if at is not None:
            reach = tight = BERTH_REACH
        elif area in self.areas:
            cx, cy, spread = self.areas[area]
            at, reach, tight = (cx, cy), spread + PLATE_ROOM, spread + AREA_ROOM
        else:
            return None
        for source in (self.by_number, self.mapped_by_number):     # (TPS's own first)
            near = []
            for prefix, end, sg in source.get(number, ()):
                d = math.hypot(sg.east - at[0], sg.north - at[1])
                if d <= reach:
                    near.append((prefix, end, sg, d))
            near.sort(key=lambda c: c[3])
            found = self._pick(near, area, letters, suffix, tight == reach, tight)
            if found is not None:
                return found
        return None

    def _pick(self, near: List[Tuple[str, str, Signal, float]], area: str, letters: str, suffix: str, smart: bool,
              tight: float) -> Optional[Signal]:
        for ends in ((suffix,), ("",)) if suffix else (("",),):
            same = [c for c in near if c[1] in ends]
            if letters:
                own = [c for c in same if c[0] == letters]
                if own:
                    return own[0][2]
                continue
            own = [c for c in same if c[0] in self.prefixes.get(area, set())]
            if own and (len(own) == 1 or smart):                    # (by its SMART place: the nearest)
                return own[0][2]
            close = [c for c in same if c[3] <= tight]
            if len(close) == 1:
                return close[0][2]
        return None

    def _find(self, area: str, berth: str) -> Optional[Signal]:
        got = plate(berth)
        if got is None:
            return None
        if (area, berth) in self.known:
            near, alone = self._near(berth, self.known[(area, berth)], BERTH_REACH), False
        elif area in self.areas:
            cx, cy, spread = self.areas[area]
            near, alone = self._near(berth, (cx, cy), spread + AREA_ROOM), True
        else:
            return None
        letters = {got[0]} if got[0] else self.prefixes.get(area, set())
        near = [c for c in near if c[0] in letters] or ([] if alone else near)
        if not near or (alone and len(near) != 1):
            return None
        return near[0][2]


def length(steps: Iterable[Step]) -> float:
    return sum(abs(s.b - s.a) for s in steps)


def on_tracks(model: Model, graph: dict) -> Model:
    """The model with each stretch's points matched onto the shipped tracks (rstools.network.fit.refit): placed by
    mileage alone a point may be 100 m or more off its track, on another railway."""
    from rstools.network import fit, model as network_model
    if not graph.get("edges"):
        return model
    return fit.refit(model, network_model._railway(graph, NORTH), NORTH, network_model.UNIT)


def main(argv: Sequence[str]) -> int:
    from rstools.network import tracks
    if list(argv) == ["--refit"]:                  # (the shipped model again, on rebuilt tracks)
        model = on_tracks(load_model(), tracks.load())
    elif len(argv) == 1 and not argv[0].startswith("-"):
        graph = tracks.load()
        model = on_tracks(from_file(argv[0], graph=graph), graph)
    else:
        print(__doc__)
        return 2
    write(model)
    marks = sum(len(c.marks) for c in model.chains)
    print(f"{len(model.tracks):,} timing points, {sum(len(v) for v in model.tracks.values()):,} tracks, "
          f"{len(model.chains):,} stretches of track ({marks:,} points placed), {len(model.signals):,} signals "
          f"written to {TPS_FILE} ({os.path.getsize(TPS_FILE) // 1024} KB)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
