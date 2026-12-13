"""Tracks of the shipped railway that the network view leaves out or draws faint, as the owner chose from a review
of every stretch nothing else on the map backs up (no signal, platform, electrification or timing point), checked
against OpenStreetMap (13 Dec 2026): those lifted, now tram lines or in France are hidden; those out of use and
heritage lines are drawn faint. Shipped as review.json.gz beside this file: "hidden" and "faint", Network Rail's
tracks (tracks.json.gz), each by its two ends [e1, n1, e2, n2] (metres), so the list holds while the tracks do,
whatever their order in the file.

After rebuilding tracks.json.gz, rebuild the zoomed-out railway (`python -m rstools.network.overview`): it says how
many tracks of the list are no longer found (those need reviewing again)."""
from __future__ import annotations

import gzip
import json
import os
from typing import Dict, List, Optional, Sequence, Set, Tuple

from rstools import limits

HERE = os.path.dirname(os.path.abspath(__file__))
REVIEW_FILE = os.path.join(HERE, "review.json.gz")
SAME_END = 2.0          # metres: an end this close to the one listed is the same
_CACHE: Dict[str, dict] = {}
_MARKS: Dict[int, Tuple[object, Set[int], Set[int]]] = {}
_SHOWN: Dict[int, Tuple[object, dict]] = {}


def load(path: str = REVIEW_FILE) -> dict:
    """The shipped list (each part empty when the file is missing or not readable)."""
    if path in _CACHE:
        return _CACHE[path]
    out: dict = {"hidden": [], "faint": []}
    try:
        from rstools.fsutil import read_most
        most = limits.get("NETWORK_DATA_MAX_BYTES")
        with gzip.open(path, "rb") as fh:
            raw = read_most(fh, most)
        data = json.loads(raw.decode("utf-8")) if len(raw) <= most else {}
        for key in ("hidden", "faint"):
            rows = data.get(key, [])
            out[key] = [[float(v) for v in r] for r in rows if isinstance(r, list) and len(r) == 4]
    except (OSError, ValueError, TypeError, EOFError, gzip.BadGzipFile):
        pass
    _CACHE[path] = out
    return out


def write(data: dict, path: str = REVIEW_FILE) -> None:
    with gzip.GzipFile(path, "wb", mtime=0) as fh:
        fh.write(json.dumps({k: data[k] for k in ("hidden", "faint")},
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


def lost(graph: dict, data: Optional[dict] = None) -> int:
    """How many of the list's rows match no track of the graph (after the tracks are rebuilt: those need reviewing
    again)."""
    d = load() if data is None else data
    hidden, faint = marks(graph, d)
    nodes = graph.get("nodes") or []
    edges = graph.get("edges") or []
    marked = _Ends([ends_of(nodes[edges[k][0]], nodes[edges[k][1]]) for k in hidden | faint])
    return sum(1 for r in d["hidden"] + d["faint"] if not marked.has(r))
