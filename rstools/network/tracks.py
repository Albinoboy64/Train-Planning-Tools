"""Where the railway's lines run, for the network view: every running track of Network Rail's network across Great
Britain, as a graph of the points where tracks meet joined by the tracks between them, in British
National Grid metres. Contains information from Network Rail's Infrastructure Network Model, released under the
Open Government Licence v3.0.

The app ships the graph it needs (tracks.json.zst beside this file), made from Network Rail's GIS release
(github.com/openraildata/network-rail-gis, network-model.gpkg) with:

    python -m rstools.network.tracks network-model.gpkg

Every track link is kept (the release's link status does not match its rows, so it is not used), joined where
they meet (within LINK_JOIN metres) and each simplified to within SIMPLIFY metres of Network Rail's line.

Built from Network Rail's track model shapefiles (python -m rstools.network.trackmodel FOLDER_OR_ZIP), each track
also keeps what the model says of it (graph["info"], one row per edge): its ELR, its four-figure track ID (the first
figure the direction, the second the kind of track; TRACK_KINDS), the share of it a third party owns, and its
mileage at each end."""
from __future__ import annotations

import json
import math
import os
import sys
from collections import defaultdict
from typing import Any, Dict, List, Optional, Sequence, Tuple

from rstools import limits, zfile
from rstools.network.packing import PACKED, packed, steps, unsteps, whole

HERE = os.path.dirname(os.path.abspath(__file__))
TRACKS_FILE = os.path.join(HERE, "tracks.json.zst")
ATTRIBUTION = ("Railway lines: Network Rail Infrastructure Network Model. Contains information released under the "
               "Open Government Licence v3.0.")
BOX = (0, 0, 700000, 1250000)              # British National Grid (E0, N0, E1, N1): the whole of Great Britain
SIMPLIFY = 1.0                              # metres a shipped line may be from Network Rail's (tracks run 4.5 m apart)
JOIN = 150.0                                # metres: a route's end this near another route's line meets it there
LINK_JOIN = 5.0                             # ... and a track link's end this near another link (they meet exactly)
SAME_TRACK = 2.0                            # metres: links between the same points never further apart are one track

Point = Tuple[float, float]
Graph = Dict[str, Any]                     # {"nodes": [[e, n], ...], "edges": [[a, b, [e, n, e, n, ...]], ...]}
Tag = Tuple[str, str, int, float, float]    # (ELR, track ID, third party %, miles at the start, at the end)
DIRECTIONS = {"1": "Up", "2": "Down", "3": "Both ways"}
THIRD_PARTY_FAINT = 50                       # a track a third party owns this share of (or more) is drawn faint
TRACK_KINDS = {"1": "main", "2": "slow", "3": "goods", "4": "single", "5": "loop", "6": "terminal", "7": "crossover",
               "8": "other", "9": "siding"}      # the spec's second figure; the last two are a number at the place
_CACHE: Dict[str, Graph] = {}


# ------------------------------------------------------------------------------------------- reading the release
def _simplify(pts: Sequence[Point], tol: float) -> List[Point]:
    """Douglas-Peucker, without recursion."""
    if len(pts) < 3:
        return list(pts)
    keep = [False] * len(pts)
    keep[0] = keep[-1] = True
    stack = [(0, len(pts) - 1)]
    while stack:
        i, j = stack.pop()
        (ax, ay), (bx, by) = pts[i], pts[j]
        dx, dy = bx - ax, by - ay
        d2 = dx * dx + dy * dy
        far, at = -1.0, -1
        for k in range(i + 1, j):
            px, py = pts[k]
            if d2 == 0:
                d = math.hypot(px - ax, py - ay)
            else:
                d = abs(dy * px - dx * py + bx * ay - by * ax) / math.sqrt(d2)
            if d > far:
                far, at = d, k
        if far > tol:
            keep[at] = True
            stack += [(i, at), (at, j)]
    return [p for p, k in zip(pts, keep) if k]


def _clip(line: List[Point], box) -> List[List[Point]]:
    """The runs of a line with a point inside the box (each run carries one point either side, so it reaches the
    edge)."""
    e0, n0, e1, n1 = box
    inside = [e0 <= e <= e1 and n0 <= n <= n1 for e, n in line]
    runs, cur = [], []
    for k, p in enumerate(line):
        near = inside[k] or (k > 0 and inside[k - 1]) or (k + 1 < len(line) and inside[k + 1])
        if near:
            cur.append(p)
        elif cur:
            runs.append(cur)
            cur = []
    if cur:
        runs.append(cur)
    return [r for r in runs if len(r) > 1]


def from_gpkg(path: str) -> Graph:
    """The graph of the running lines in use across BOX, from Network Rail's network-model.gpkg: its track links
    (NetworkLinks), each track of each route between the points where tracks meet, so every curve and chord is
    there and joined as the tracks are (the one line per route of ReferenceLines leaves out the short curves, such
    as the east side of the triangle at Ford)."""
    return pieces_of(read_links(path))


def read_links(path: str) -> List[List[Point]]:
    """Every track link of network-model.gpkg inside BOX, in British National Grid metres."""
    from rstools.network.gpkg import lines as lines_of, open_gpkg
    from rstools.network.grid import utm30_to_bng
    db = open_gpkg(path)
    lines: List[List[Point]] = []
    seen: set = set()
    try:
        for asset, blob in db.execute("SELECT ASSETID, geom FROM NetworkLinks ORDER BY fid"):
            if blob is None or asset in seen:
                continue
            seen.add(asset)
            for raw in lines_of(blob):
                bng = [utm30_to_bng(e, n) for e, n in raw]
                lines += _clip(bng, BOX)
    finally:
        db.close()
    return lines


def track_words(track_id: str) -> str:
    """'Up main', 'Down siding', 'Both ways crossover' ('' for none: 9999 or blank)."""
    tid = (track_id or "").strip()
    if len(tid) != 4 or tid == "9999" or tid[0] not in DIRECTIONS or tid[1] not in TRACK_KINDS:
        return ""
    return f"{DIRECTIONS[tid[0]]} {TRACK_KINDS[tid[1]]}"


def _cumulative(line: Sequence[Point]) -> List[float]:
    run = [0.0]
    for p, q in zip(line, line[1:]):
        run.append(run[-1] + math.dist(p, q))
    return run


def _part(tag: Optional[Tag], run: Sequence[float], i: int, j: int) -> Optional[Tag]:
    """A tag for the stretch between points i and j of a line: the mileage in proportion to the length."""
    if tag is None:
        return None
    total = run[-1] or 1.0
    m0, m1 = tag[3], tag[4]
    return (tag[0], tag[1], tag[2], m0 + (m1 - m0) * run[i] / total, m0 + (m1 - m0) * run[j] / total)


def pieces_of(lines: List[List[Point]], tol: float = SIMPLIFY, tags: Optional[Sequence[Optional[Tag]]] = None
              ) -> Graph:
    """Track links as the graph: joined at full detail first (a track meeting another partway along is joined at
    the very point), then cut at every junction and each piece simplified to within `tol` metres, so simplifying
    never moves a line off a junction. A piece between the same two points as one already kept, and nowhere more
    than SAME_TRACK metres from it, is left out: the release has overlapping links of the same track under
    different asset numbers (the two tracks of a loop, 3.4 m or more apart, are both kept)."""
    joined = _joined(lines, LINK_JOIN)
    key = lambda p: (round(p[0]), round(p[1]))                  # noqa: E731
    uses: Dict[Tuple[int, int], int] = defaultdict(int)
    for line in joined:
        for k, p in enumerate(line):
            uses[key(p)] += 2 if k in (0, len(line) - 1) else 1
    pieces: List[List[Point]] = []
    piece_tags: List[Optional[Tag]] = []
    kept: Dict[tuple, List[List[Point]]] = defaultdict(list)        # (end, end) -> the pieces kept between them
    for li, line in enumerate(joined):
        start = 0
        run_of = _cumulative(line) if tags is not None else []
        for k in range(1, len(line)):
            if k == len(line) - 1 or uses[key(line[k])] > 2:
                run, start = line[start:k + 1], k
                ends = tuple(sorted((key(run[0]), key(run[-1]))))
                if any(_apart(run, other) <= SAME_TRACK and _apart(other, run) <= SAME_TRACK
                       for other in kept[ends]):
                    continue
                kept[ends].append(run)
                simple = _simplify(run, tol)
                if len(simple) > 1:
                    pieces.append(simple)
                    if tags is not None:
                        piece_tags.append(_part(tags[li], run_of, k - len(run) + 1, k))
    return _graph(pieces, piece_tags if tags is not None else None)


def _apart(line: Sequence[Point], other: Sequence[Point]) -> float:
    """The furthest a point of a line is from another line (metres)."""
    worst = 0.0
    for x, y in line:
        best = math.inf
        for (ax, ay), (bx, by) in zip(other, other[1:]):
            dx, dy = bx - ax, by - ay
            d2 = dx * dx + dy * dy
            t = 0.0 if d2 == 0 else max(0.0, min(1.0, ((x - ax) * dx + (y - ay) * dy) / d2))
            best = min(best, math.hypot(x - ax - dx * t, y - ay - dy * t))
        worst = max(worst, best)
    return worst


def _joined(lines: List[List[Point]], join: float = JOIN) -> List[List[Point]]:
    """Each line's ends that stop just short of another line (a branch leaving a main line) carried on to it, a
    point put into the other line where it is met."""
    cell = 1000.0
    grid: Dict[Tuple[int, int], List[Tuple[int, int]]] = defaultdict(list)       # cell -> (line, segment)
    for li, line in enumerate(lines):
        for si in range(len(line) - 1):
            (ax, ay), (bx, by) = line[si], line[si + 1]
            for cx in range(int(min(ax, bx) // cell), int(max(ax, bx) // cell) + 1):
                for cy in range(int(min(ay, by) // cell), int(max(ay, by) // cell) + 1):
                    grid[(cx, cy)].append((li, si))
    inserts: Dict[int, List[Tuple[int, float, Point]]] = defaultdict(list)       # line -> (segment, t, point)
    out = [list(line) for line in lines]
    carried: set = set()                                # lines whose start was carried on (a point put first)
    for li, line in enumerate(lines):
        for end in (0, -1):
            p = line[end]
            best = None
            cx, cy = int(p[0] // cell), int(p[1] // cell)
            for gx in (cx - 1, cx, cx + 1):
                for gy in (cy - 1, cy, cy + 1):
                    for lj, sj in grid.get((gx, gy), ()):
                        if lj == li:
                            continue
                        (ax, ay), (bx, by) = lines[lj][sj], lines[lj][sj + 1]
                        dx, dy = bx - ax, by - ay
                        d2 = dx * dx + dy * dy
                        t = 0.0 if d2 == 0 else max(0.0, min(1.0, ((p[0] - ax) * dx + (p[1] - ay) * dy) / d2))
                        q = (ax + dx * t, ay + dy * t)
                        d = math.dist(p, q)
                        if d <= join and (best is None or d < best[0]):
                            best = (d, lj, sj, t, q)
            if best is None:
                continue
            d, lj, sj, t, q = best
            inserts[lj].append((sj, t, q))
            if d < 0.5:                                 # already touching: the end moved onto the very point
                out[li][0 if end == 0 else -1] = q
            elif end == 0:
                out[li].insert(0, q)
                carried.add(li)
            else:
                out[li].append(q)
    for lj, adds in inserts.items():
        line = out[lj]
        shift = 1 if lj in carried else 0                       # (its own start may have been carried on)
        for sj, t, q in sorted(adds, key=lambda a: (a[0], a[1]), reverse=True):
            if 0 < t < 1:
                line.insert(sj + 1 + shift, q)
    return out


def _graph(lines: List[List[Point]], tags: Optional[Sequence[Optional[Tag]]] = None) -> Graph:
    """Lines as a graph: nodes where lines end or meet (shared points, to the metre), edges between them carrying
    the points in between (and, given each line's tag, each edge's in "info")."""
    key = lambda p: (round(p[0]), round(p[1]))                  # noqa: E731
    uses: Dict[Tuple[int, int], int] = defaultdict(int)
    for line in lines:
        pts = [key(p) for p in line]
        for k, p in enumerate(pts):
            uses[p] += 2 if k in (0, len(pts) - 1) else 1
    nodes: Dict[Tuple[int, int], int] = {}

    def node(p: Tuple[int, int]) -> int:
        if p not in nodes:
            nodes[p] = len(nodes)
        return nodes[p]
    edges = []
    info: List[Optional[Tag]] = []
    for li, line in enumerate(lines):
        pts = [key(p) for p in line]
        pts = [p for k, p in enumerate(pts) if k == 0 or p != pts[k - 1]]
        if len(pts) < 2:
            continue
        run = _cumulative(pts) if tags is not None else []
        start: int = 0
        mid: List[Tuple[int, int]] = []
        for k in range(1, len(pts)):
            if k == len(pts) - 1 or uses[pts[k]] > 2:
                edges.append([node(pts[start]), node(pts[k]), [c for p in mid for c in p]])
                if tags is not None:
                    info.append(_part(tags[li], run, start, k))
                start, mid = k, []
            else:
                mid.append(pts[k])
    order = sorted(nodes, key=nodes.__getitem__)
    out: Graph = {"nodes": [list(p) for p in order], "edges": edges}
    if tags is not None:
        out["info"] = info
    return out


def write(graph: Graph, path: str = TRACKS_FILE) -> None:
    """The graph stored small ("compact": 1): the nodes as steps from the one before, each edge's two node numbers
    as steps from the number before (in "ends"), and its points as steps from its first node (in "mids")."""
    nodes, edges = graph["nodes"], graph["edges"]
    data: Dict[str, object] = {"source": ATTRIBUTION, "packed": PACKED, "compact": 1,
                               "nodes": steps([c for p in nodes for c in p], 2),
                               "ends": steps([n for a, b, _mid in edges for n in (a, b)]),
                               "mids": [steps([*nodes[a], *mid], 2)[2:] for a, _b, mid in edges]}
    info = graph.get("info")
    if info is not None:                                # each track's ELR, ID and owner once, then a number per edge
        kinds: Dict[Tuple[str, str, int], int] = {}
        for t in info:
            if t is not None:
                kinds.setdefault((t[0], t[1], int(t[2])), len(kinds))
        data["kinds"] = [list(k) for k in kinds]
        data["kind"] = [kinds[(t[0], t[1], int(t[2]))] + 1 if t is not None else 0 for t in info]
        data["miles"] = steps([round(m * 10000) if t is not None else 0
                               for t in info for m in ((t[3], t[4]) if t is not None else (0.0, 0.0))])
        data["model"] = graph.get("model", "")
    with zfile.open_write(path) as fh:                 # (the same bytes from the same release)
        fh.write(json.dumps(data, separators=(",", ":")).encode("utf-8"))
    _CACHE.pop(path, None)


def load(path: str = TRACKS_FILE) -> Graph:
    """The shipped graph ({"nodes": [], "edges": []} when the file is missing or not readable)."""
    if path in _CACHE:
        return _CACHE[path]
    empty: Graph = {"nodes": [], "edges": []}
    out = empty
    try:
        most = limits.get("NETWORK_DATA_MAX_BYTES")
        from rstools.fsutil import read_most
        with zfile.open_read(path) as fh:
            unpacked = read_most(fh, most)              # never more than the limit, however far it unpacks
        if len(unpacked) <= most:
            data = json.loads(unpacked.decode("utf-8"))
            nodes, edges = (data.get("nodes"), data.get("edges")) if isinstance(data, dict) else (None, None)
            if packed(data) and data.get("compact") == 1:
                nodes, edges = _uncompact(data)
            elif packed(data) and isinstance(edges, list):
                try:
                    edges = [[e[0], e[1], unsteps(e[2], 2)] for e in edges]
                except (TypeError, IndexError, KeyError):
                    edges = None
            if isinstance(nodes, list) and isinstance(edges, list) and _valid(nodes, edges):
                out = {"nodes": nodes, "edges": edges}
                info = _info(data, len(edges))
                if info is not None:
                    out["info"] = info
                    out["model"] = str(data.get("model") or "")
    except (OSError, ValueError, EOFError):
        out = empty
    _CACHE[path] = out
    return out


def _info(data: dict, count: int) -> Optional[List[Optional[Tag]]]:
    """Each edge's tag as `write` stored it (None when the file has none, or they do not fit its edges)."""
    kinds, kind, miles = data.get("kinds"), data.get("kind"), data.get("miles")
    if not (isinstance(kinds, list) and isinstance(kind, list) and whole(kind) and whole(miles)
            and isinstance(miles, list) and len(kind) == count):
        return None
    try:
        rows = [(str(k[0]), str(k[1]), int(k[2])) for k in kinds]
        ms = unsteps(miles)
        if len(ms) != 2 * count:
            return None
        return [(*rows[k - 1], ms[2 * i] / 10000, ms[2 * i + 1] / 10000) if k else None
                for i, k in enumerate(kind)]
    except (TypeError, ValueError, IndexError):
        return None


def info_of(graph: Graph, edge: int) -> Optional[Tag]:
    """What the track model says of an edge (None for a graph built without it)."""
    info = graph.get("info")
    return info[edge] if info is not None and 0 <= edge < len(info) else None


def _uncompact(data: dict) -> Tuple[object, object]:
    """The nodes and edges `write` stored compactly (None, None when they do not fit together)."""
    flat, ends, mids = data.get("nodes"), data.get("ends"), data.get("mids")
    if not (whole(flat) and whole(ends) and isinstance(mids, list) and isinstance(flat, list)
            and isinstance(ends, list) and len(flat) % 2 == 0 and len(ends) == 2 * len(mids)):
        return None, None
    xy = unsteps(flat, 2)
    nodes = [xy[i:i + 2] for i in range(0, len(xy), 2)]
    ab = unsteps(ends)
    edges = []
    try:
        for k, mid in enumerate(mids):
            a, b = ab[2 * k], ab[2 * k + 1]
            if not (whole(mid) and 0 <= a < len(nodes)):
                return None, None
            edges.append([a, b, unsteps([*nodes[a], *mid], 2)[2:] if mid else []])
    except (TypeError, IndexError):
        return None, None
    return nodes, edges


def _valid(nodes: list, edges: list) -> bool:
    """Every node a pair of numbers and every edge two node numbers and an even list of numbers."""
    def number(v) -> bool:
        return type(v) in (int, float) and math.isfinite(v)
    if not all(isinstance(p, list) and len(p) == 2 and number(p[0]) and number(p[1]) for p in nodes):
        return False
    n = len(nodes)
    return all(isinstance(e, list) and len(e) == 3 and type(e[0]) is int and type(e[1]) is int
               and 0 <= e[0] < n and 0 <= e[1] < n and isinstance(e[2], list) and len(e[2]) % 2 == 0
               and all(number(c) for c in e[2]) for e in edges)


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("usage: python -m rstools.network.tracks network-model.gpkg (or, for the track model's "
                         "shapefiles: python -m rstools.network.trackmodel FOLDER_OR_ZIP)")
    found = from_gpkg(sys.argv[1])
    write(found)
    points = len(found["nodes"]) + sum(len(e[2]) // 2 for e in found["edges"])
    print(f"{len(found['nodes'])} junctions and ends, {len(found['edges'])} lines, {points} points written to "
          f"{TRACKS_FILE} ({os.path.getsize(TRACKS_FILE) // 1024} KB)")
