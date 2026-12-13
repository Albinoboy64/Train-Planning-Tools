"""Tracks of the shipped railway that the network view leaves out or draws faint, as the owner chose from a review
of every stretch nothing else on the map backs up (no signal, platform, electrification or timing point), checked
against OpenStreetMap: those lifted, now tram lines or in France are hidden; those out of use and heritage lines are
drawn faint. Shipped as review.json.gz beside this file:

    "hidden", "faint": Network Rail's tracks (tracks.json.gz), each by its two ends [e1, n1, e2, n2] (metres), so
        the list holds while the tracks do, whatever their order in the file;
    "osm_faint": OpenStreetMap's extra tracks (osm.json.gz rails), each by its first and last point;
    "routes": the one line per route drawn zoomed out (mileage.json.gz), by route: the runs of its points that lie
        along hidden or faint tracks only ({"key": [[first, last, "hidden" | "faint"], ...]}, the key its place in
        mileage.json.gz, its ELR and its number of points, so a rebuilt file is not misread).

After rebuilding tracks.json.gz or mileage.json.gz: `python -m rstools.network.review --refresh` works the routes out
again (and says how many tracks of the list are no longer found)."""
from __future__ import annotations

import gzip
import json
import math
import os
import sys
from typing import Dict, List, Optional, Sequence, Set, Tuple

from rstools import limits

HERE = os.path.dirname(os.path.abspath(__file__))
REVIEW_FILE = os.path.join(HERE, "review.json.gz")
SAME_END = 2.0          # metres: an end this close to the one listed is the same
ROUTE_NEAR = 45.0       # metres: a route's point this close to a hidden or faint track, and no other, goes with it
_CELL = 100.0
_CACHE: Dict[str, dict] = {}
_MARKS: Dict[int, Tuple[object, Set[int], Set[int]]] = {}
_SHOWN: Dict[int, Tuple[object, dict]] = {}


def load(path: str = REVIEW_FILE) -> dict:
    """The shipped list (each part empty when the file is missing or not readable)."""
    if path in _CACHE:
        return _CACHE[path]
    out: dict = {"hidden": [], "faint": [], "osm_faint": [], "routes": {}}
    try:
        from rstools.fsutil import read_most
        most = limits.get("NETWORK_DATA_MAX_BYTES")
        with gzip.open(path, "rb") as fh:
            raw = read_most(fh, most)
        data = json.loads(raw.decode("utf-8")) if len(raw) <= most else {}
        for key in ("hidden", "faint", "osm_faint"):
            rows = data.get(key, [])
            out[key] = [[float(v) for v in r] for r in rows if isinstance(r, list) and len(r) == 4]
        routes = data.get("routes", {})
        if isinstance(routes, dict):
            out["routes"] = {str(k): [[int(a), int(b), str(s)] for a, b, s in v] for k, v in routes.items()
                             if isinstance(v, list)}
    except (OSError, ValueError, TypeError, EOFError, gzip.BadGzipFile):
        pass
    _CACHE[path] = out
    return out


def write(data: dict, path: str = REVIEW_FILE) -> None:
    with gzip.GzipFile(path, "wb", mtime=0) as fh:
        fh.write(json.dumps({k: data[k] for k in ("hidden", "faint", "osm_faint", "routes")},
                            separators=(",", ":"), sort_keys=True).encode("utf-8"))
    _CACHE.pop(path, None)


def ends_of(a: Sequence[float], b: Sequence[float]) -> List[float]:
    """A track's two ends as listed: the lower (east, north) first, so either way along is the same."""
    p, q = (float(a[0]), float(a[1])), (float(b[0]), float(b[1]))
    if q < p:
        p, q = q, p
    return [round(p[0]), round(p[1]), round(q[0]), round(q[1])]


class _Ends:
    """The listed ends, found by place."""

    def __init__(self, rows: Sequence[Sequence[float]]) -> None:
        self.cells: Dict[Tuple[int, int], List[Tuple[float, float, float, float]]] = {}
        for r in rows:
            self.cells.setdefault((int(r[0] // 10), int(r[1] // 10)), []).append((r[0], r[1], r[2], r[3]))

    def has(self, row: Sequence[float]) -> bool:
        ci, cj = int(row[0] // 10), int(row[1] // 10)
        for i in (ci - 1, ci, ci + 1):
            for j in (cj - 1, cj, cj + 1):
                for e1, n1, e2, n2 in self.cells.get((i, j), ()):
                    if (abs(e1 - row[0]) <= SAME_END and abs(n1 - row[1]) <= SAME_END and
                            abs(e2 - row[2]) <= SAME_END and abs(n2 - row[3]) <= SAME_END):
                        return True
        return False


def marks(graph: dict, data: Optional[dict] = None) -> Tuple[Set[int], Set[int]]:
    """The graph's edges (their numbers) that are hidden and drawn faint (made once for each graph)."""
    if data is None:
        kept = _MARKS.get(id(graph))
        if kept is not None and kept[0] is graph:
            return kept[1], kept[2]
    d = load() if data is None else data
    nodes = graph.get("nodes") or []
    hidden_ends, faint_ends = _Ends(d.get("hidden", [])), _Ends(d.get("faint", []))
    hidden: Set[int] = set()
    faint: Set[int] = set()
    if d.get("hidden") or d.get("faint"):
        for k, edge in enumerate(graph.get("edges") or []):
            try:
                row = ends_of(nodes[edge[0]], nodes[edge[1]])
            except (IndexError, TypeError, ValueError):
                continue
            if hidden_ends.has(row):
                hidden.add(k)
            elif faint_ends.has(row):
                faint.add(k)
    if data is None:
        _MARKS.clear()
        _MARKS[id(graph)] = (graph, hidden, faint)
    return hidden, faint


def shown(graph: dict) -> dict:
    """The graph without its hidden edges (its points kept, so their numbers stand; made once for each graph)."""
    kept = _SHOWN.get(id(graph))
    if kept is not None and kept[0] is graph:
        return kept[1]
    hidden, _faint = marks(graph)
    out = graph if not hidden else dict(graph, edges=[e for k, e in enumerate(graph.get("edges") or [])
                                                      if k not in hidden])
    _SHOWN.clear()
    _SHOWN[id(graph)] = (graph, out)
    return out


def osm_faint(rails: Sequence[list], data: Optional[dict] = None) -> Set[int]:
    """OpenStreetMap's extra tracks (osm.json.gz rails, their numbers) drawn faint."""
    d = load() if data is None else data
    if not d.get("osm_faint"):
        return set()
    listed = _Ends(d["osm_faint"])
    out = set()
    for k, row in enumerate(rails):
        flat = row[0] if row else []
        if len(flat) >= 4 and listed.has(ends_of(flat[:2], flat[-2:])):
            out.add(k)
    return out


def route_key(index: int, elr: str, count: int) -> str:
    return f"{index}:{elr}:{count}"


def route_runs(lines: Sequence[Tuple[str, Sequence[Sequence[float]]]], data: Optional[dict] = None
               ) -> Dict[int, List[Tuple[int, int, str]]]:
    """For each route line (mileage.load()'s order) the runs of its points that are hidden or faint, as listed."""
    d = load() if data is None else data
    routes = d.get("routes") or {}
    out: Dict[int, List[Tuple[int, int, str]]] = {}
    if not routes:
        return out
    for k, (elr, pts) in enumerate(lines):
        runs = routes.get(route_key(k, elr, len(pts)))
        if runs:
            out[k] = [(a, b, s) for a, b, s in runs]
    return out


def work_out_routes(graph: dict, lines: Sequence[Tuple[str, Sequence[Sequence[float]]]],
                    hidden: Set[int], faint: Set[int]) -> Dict[str, List[List]]:
    """Which points of each route line lie along hidden or faint tracks and near no other (ROUTE_NEAR): as runs."""
    nodes = graph.get("nodes") or []
    cells: Dict[Tuple[int, int], List[Tuple[Tuple[float, float], Tuple[float, float], str]]] = {}
    for k, (a, b, mid) in enumerate(graph.get("edges") or []):
        state = "hidden" if k in hidden else "faint" if k in faint else "shown"
        pts = [tuple(nodes[a])] + [(mid[i], mid[i + 1]) for i in range(0, len(mid) - 1, 2)] + [tuple(nodes[b])]
        for p, q in zip(pts, pts[1:]):
            n = max(1, int(math.dist(p, q) // (_CELL / 2)))
            seen = set()
            for t in range(n + 1):
                c = (int((p[0] + (q[0] - p[0]) * t / n) // _CELL), int((p[1] + (q[1] - p[1]) * t / n) // _CELL))
                if c not in seen:
                    seen.add(c)
                    cells.setdefault(c, []).append(((float(p[0]), float(p[1])), (float(q[0]), float(q[1])), state))

    def state_at(e: float, n: float) -> str:
        best: Dict[str, float] = {}
        ci, cj = int(e // _CELL), int(n // _CELL)
        for i in (ci - 1, ci, ci + 1):
            for j in (cj - 1, cj, cj + 1):
                for p, q, state in cells.get((i, j), ()):
                    d = _seg_dist((e, n), p, q)
                    if d <= ROUTE_NEAR and d < best.get(state, math.inf):
                        best[state] = d
        if "shown" in best or not best:
            return "shown"
        return "hidden" if "hidden" in best and best["hidden"] <= best.get("faint", math.inf) else "faint"
    out: Dict[str, List[List]] = {}
    for k, (elr, route) in enumerate(lines):
        states = [state_at(float(p[0]), float(p[1])) for p in route]
        runs: List[List] = []
        i = 0
        while i < len(states):
            j = i
            while j + 1 < len(states) and states[j + 1] == states[i]:
                j += 1
            if states[i] != "shown" and j > i:
                runs.append([i, j, states[i]])
            i = j + 1
        if runs:
            out[route_key(k, elr, len(route))] = runs
    return out


def _seg_dist(p, a, b) -> float:
    dx, dy = b[0] - a[0], b[1] - a[1]
    d2 = dx * dx + dy * dy
    t = 0.0 if d2 == 0 else max(0.0, min(1.0, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / d2))
    return math.hypot(p[0] - a[0] - t * dx, p[1] - a[1] - t * dy)


def refresh(path: str = REVIEW_FILE) -> Tuple[int, int]:
    """The routes worked out again from the shipped tracks and mileages; how many tracks the list marks (a row can
    mark two tracks between the same ends) and how many of its rows are no longer in tracks.json.gz."""
    from rstools.network import mileage, tracks
    _CACHE.pop(path, None)
    data = dict(load(path))
    graph = tracks.load()
    hidden, faint = marks(graph, data)
    data["routes"] = work_out_routes(graph, mileage.load(), hidden, faint)
    write(data, path)
    nodes = graph.get("nodes") or []
    edges = graph.get("edges") or []
    marked = _Ends([ends_of(nodes[edges[k][0]], nodes[edges[k][1]]) for k in hidden | faint])
    lost = sum(1 for r in data["hidden"] + data["faint"] if not marked.has(r))
    return len(hidden) + len(faint), lost


def main(argv: Optional[List[str]] = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if argv == ["--refresh"]:
        found, lost = refresh()
        gone = f"; {lost:,} of the list no longer in the tracks" if lost else ""
        print(f"{found:,} tracks hidden or drawn faint{gone}")
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
