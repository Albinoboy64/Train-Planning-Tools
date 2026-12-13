"""The railway as the network view draws it zoomed out, made from the same tracks the trains follow
(tracks.json.gz, less those rstools.network.review hides): tracks side by side are drawn as one line, and short gaps
in Network Rail's tracks (two ends facing each other) are joined. Shipped as overview.json.gz beside this file:

    "lines": [[flat e, n, ...], faint], in whole metres, simplified (SIMPLE); faint: out of use or heritage (review);
    "joins": [[e1, n1, e2, n2], ...]: the gaps joined (drawn zoomed in as well).

Rebuild after tracks.json.gz or review.json.gz changes (about a minute): `python -m rstools.network.overview`."""
from __future__ import annotations

import gzip
import json
import math
import os
import sys
from typing import Dict, List, Optional, Sequence, Set, Tuple

from rstools import limits

HERE = os.path.dirname(os.path.abspath(__file__))
OVERVIEW_FILE = os.path.join(HERE, "overview.json.gz")
STEP = 20.0             # metres: each track is looked at every this far
SAME_LINE = 40.0        # metres: a track this close to one already drawn is drawn by it (zoomed out, under 1.2 px)
SIMPLE = 20.0           # metres: the lines kept are this close to the tracks
GAP_MOST = 100.0        # metres: two track ends facing each other at most this far apart are joined
FACING = 0.9            # cosine: how straight at each other two ends must point to be joined
_CELL = 50.0
_CACHE: Dict[str, dict] = {}

Point = Tuple[float, float]


def load(path: str = OVERVIEW_FILE) -> dict:
    """The shipped lines and joins (each empty when the file is missing or not readable)."""
    if path in _CACHE:
        return _CACHE[path]
    out: dict = {"lines": [], "joins": []}
    try:
        from rstools.fsutil import read_most
        most = limits.get("NETWORK_DATA_MAX_BYTES")
        with gzip.open(path, "rb") as fh:
            raw = read_most(fh, most)
        data = json.loads(raw.decode("utf-8")) if len(raw) <= most else {}
        for row in data.get("lines", []):
            flat, faint = row
            if isinstance(flat, list) and len(flat) >= 4 and len(flat) % 2 == 0:
                out["lines"].append(([float(v) for v in flat], bool(faint)))
        out["joins"] = [[float(v) for v in r] for r in data.get("joins", []) if isinstance(r, list) and len(r) == 4]
    except (OSError, ValueError, TypeError, EOFError, gzip.BadGzipFile):
        pass
    _CACHE[path] = out
    return out


def write(data: dict, path: str = OVERVIEW_FILE) -> None:
    rows = [[[int(round(v)) for v in flat], bool(faint)] for flat, faint in data["lines"]]
    joins = [[int(round(v)) for v in r] for r in data["joins"]]
    with gzip.GzipFile(path, "wb", mtime=0) as fh:
        fh.write(json.dumps({"lines": rows, "joins": joins}, separators=(",", ":")).encode("utf-8"))
    _CACHE.pop(path, None)


def _points(graph: dict, edge) -> List[Point]:
    nodes = graph["nodes"]
    a, b, mid = edge
    return ([(float(nodes[a][0]), float(nodes[a][1]))] + [(float(mid[i]), float(mid[i + 1]))
                                                          for i in range(0, len(mid) - 1, 2)]
            + [(float(nodes[b][0]), float(nodes[b][1]))])


def _length(pts: Sequence[Point]) -> float:
    return sum(math.dist(p, q) for p, q in zip(pts, pts[1:]))


def joins(graph: dict) -> List[List[float]]:
    """Short gaps in the tracks: two ends (each the end of one track only) within GAP_MOST of each other, each
    pointing at the other (FACING)."""
    edges = graph.get("edges") or []
    at: Dict[int, List[int]] = {}
    for k, (a, b, _mid) in enumerate(edges):
        at.setdefault(a, []).append(k)
        at.setdefault(b, []).append(k)
    ends = [n for n, ks in at.items() if len(ks) == 1]
    nodes = graph["nodes"]

    def outward(n: int) -> Point:
        pts = _points(graph, edges[at[n][0]])
        if edges[at[n][0]][1] == n:
            pts = pts[::-1]
        p, q = pts[1], pts[0]
        d = math.dist(p, q) or 1.0
        return (q[0] - p[0]) / d, (q[1] - p[1]) / d
    cells: Dict[Tuple[int, int], List[int]] = {}
    for n in ends:
        cells.setdefault((int(nodes[n][0] // GAP_MOST), int(nodes[n][1] // GAP_MOST)), []).append(n)
    out: List[List[float]] = []
    taken: Set[int] = set()
    for n in ends:
        if n in taken:
            continue
        x, y = float(nodes[n][0]), float(nodes[n][1])
        hx, hy = outward(n)
        best: Optional[Tuple[float, int]] = None
        for i in (-1, 0, 1):
            for j in (-1, 0, 1):
                for m in cells.get((int(x // GAP_MOST) + i, int(y // GAP_MOST) + j), ()):
                    if m == n or m in taken:
                        continue
                    d = math.dist((x, y), nodes[m])
                    if not 0.5 <= d <= GAP_MOST:
                        continue
                    ux, uy = (nodes[m][0] - x) / d, (nodes[m][1] - y) / d
                    mx, my = outward(m)
                    if hx * ux + hy * uy >= FACING and -(mx * ux + my * uy) >= FACING and (best is None or d < best[0]):
                        best = (d, m)
        if best is not None:
            m = best[1]
            taken.update((n, m))
            out.append([x, y, float(nodes[m][0]), float(nodes[m][1])])
    return out


class _Drawn:
    """The stretches kept so far, found by place."""

    def __init__(self) -> None:
        self.cells: Dict[Tuple[int, int], List[Tuple[Point, Point]]] = {}

    def add(self, p: Point, q: Point) -> None:
        n = max(1, int(math.dist(p, q) // (_CELL / 2)))
        seen = set()
        for t in range(n + 1):
            c = (int((p[0] + (q[0] - p[0]) * t / n) // _CELL), int((p[1] + (q[1] - p[1]) * t / n) // _CELL))
            if c not in seen:
                seen.add(c)
                self.cells.setdefault(c, []).append((p, q))

    def near(self, p: Point, most: float) -> bool:
        ci, cj = int(p[0] // _CELL), int(p[1] // _CELL)
        for i in (ci - 1, ci, ci + 1):
            for j in (cj - 1, cj, cj + 1):
                for a, b in self.cells.get((i, j), ()):
                    if _seg_dist(p, a, b) <= most:
                        return True
        return False


def _seg_dist(p: Point, a: Point, b: Point) -> float:
    dx, dy = b[0] - a[0], b[1] - a[1]
    d2 = dx * dx + dy * dy
    t = 0.0 if d2 == 0 else max(0.0, min(1.0, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / d2))
    return math.hypot(p[0] - a[0] - t * dx, p[1] - a[1] - t * dy)


def _along(pts: Sequence[Point]) -> List[Point]:
    """The line's points every STEP or less, its own corners kept."""
    out = [pts[0]]
    for p, q in zip(pts, pts[1:]):
        n = max(1, int(math.ceil(math.dist(p, q) / STEP)))
        out += [(p[0] + (q[0] - p[0]) * t / n, p[1] + (q[1] - p[1]) * t / n) for t in range(1, n + 1)]
    return out


def build(graph: dict, faint: Set[int], gaps: Sequence[Sequence[float]]) -> List[Tuple[List[float], bool]]:
    """One line for each stretch of railway: the tracks taken longest first (those drawn faint after the rest), each
    kept only where no track kept already runs within SAME_LINE, overlapping it by a step so no gap shows."""
    from rstools.network.tracks import _simplify
    tracks = [(_points(graph, e), k in faint) for k, e in enumerate(graph.get("edges") or [])]
    tracks += [([(g[0], g[1]), (g[2], g[3])], False) for g in gaps]
    tracks.sort(key=lambda t: (t[1], -_length(t[0])))
    drawn = _Drawn()
    out: List[Tuple[List[float], bool]] = []
    for pts, is_faint in tracks:
        if len(pts) < 2:
            continue
        along = _along(pts)
        free = [not drawn.near(p, SAME_LINE) for p in along]
        i = 0
        while i < len(along):
            if not free[i]:
                i += 1
                continue
            j = i
            while j + 1 < len(along) and free[j + 1]:
                j += 1
            run = along[max(0, i - 1):j + 2]                 # (a step over each end: meets the line drawn there)
            if len(run) >= 2 and _length(run) >= STEP:
                simple = _simplify(run, SIMPLE)
                out.append(([round(v) for p in simple for v in p], is_faint))
            i = j + 1
        for p, q in zip(pts, pts[1:]):
            drawn.add(p, q)
    return out


def make() -> Tuple[int, int]:
    """overview.json.gz made again from the shipped tracks and review: (lines, gaps joined)."""
    from rstools.network import review, tracks
    graph = tracks.load()
    hidden, faint = review.marks(graph)
    shown = review.shown(graph)
    keep = [k for k in range(len(graph.get("edges") or [])) if k not in hidden]
    faint_shown = {i for i, k in enumerate(keep) if k in faint}      # (shown keeps the edges' order)
    gaps = joins(graph)
    gone = _Ends(graph, hidden)
    gaps = [g for g in gaps if not gone.touches(g)]
    lines = build(shown, faint_shown, gaps)
    write({"lines": lines, "joins": gaps})
    return len(lines), len(gaps)


class _Ends:
    """The ends of hidden tracks: a gap beside one is where a line was lifted, not one to join."""

    def __init__(self, graph: dict, hidden: Set[int]) -> None:
        nodes = graph.get("nodes") or []
        edges = graph.get("edges") or []
        self.at = {(round(nodes[n][0]), round(nodes[n][1])) for k in hidden for n in edges[k][:2]}

    def touches(self, gap: Sequence[float]) -> bool:
        return any((round(gap[i]) + dx, round(gap[i + 1]) + dy) in self.at
                   for i in (0, 2) for dx in (-1, 0, 1) for dy in (-1, 0, 1))


def main(argv: Optional[List[str]] = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if argv:
        print(__doc__)
        return 2
    lines, gaps = make()
    from rstools.network import review, tracks
    lost = review.lost(tracks.load())
    print(f"{lines:,} lines, {gaps:,} gaps joined" + (f"; {lost:,} of review.json.gz's tracks no longer found (review"
                                                     " them again)" if lost else ""))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
