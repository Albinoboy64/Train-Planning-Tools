"""Tracks of the shipped railway that the network view leaves out or draws faint, as the owner chose from a review
of every stretch nothing else on the map backs up (no signal, platform, electrification or timing point), checked
against OpenStreetMap (13 Dec 2026): those lifted, now tram lines or in France are hidden; those out of use and
heritage lines are drawn faint. Shipped as review.json.zst beside this file: "hidden" and "faint", Network Rail's
tracks (tracks.json.zst), each by its two ends [e1, n1, e2, n2] (metres), so the list holds while the tracks do,
whatever their order in the file.

After rebuilding tracks.json.zst, rebuild the zoomed-out railway (`python -m rstools.network.overview`): it says how
many tracks of the list are no longer found (those need reviewing again)."""
from __future__ import annotations

import json
import os
from typing import Dict, List, Optional, Sequence, Set, Tuple

from rstools import limits, zfile

HERE = os.path.dirname(os.path.abspath(__file__))
REVIEW_FILE = os.path.join(HERE, "review.json.zst")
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
        with zfile.open_read(path) as fh:
            raw = read_most(fh, most)
        data = json.loads(raw.decode("utf-8")) if len(raw) <= most else {}
        for key in ("hidden", "faint"):
            rows = data.get(key, [])
            out[key] = [[float(v) for v in r] for r in rows if isinstance(r, list) and len(r) == 4]
    except (OSError, ValueError, TypeError, EOFError):
        pass
    _CACHE[path] = out
    return out


def write(data: dict, path: str = REVIEW_FILE) -> None:
    with zfile.open_write(path) as fh:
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
    """The graph's edges (their numbers) that are hidden and drawn faint (made once for each graph): as the list
    says, and faint also where the track model has a third party owning tracks.THIRD_PARTY_FAINT% or more of a
    track (indicative only, as Network Rail says)."""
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
    from rstools.network.tracks import THIRD_PARTY_FAINT
    for k, tag in enumerate(graph.get("info") or ()):
        if tag is not None and tag[2] >= THIRD_PARTY_FAINT and k not in hidden:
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
    if hidden and graph.get("info") is not None:        # (each edge's track model row kept with it)
        out["info"] = [t for k, t in enumerate(graph["info"]) if k not in hidden]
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


REMATCH_NEAR = 3.0      # metres: a new track this close to a listed old one, for REMATCH_SHARE of its length,
REMATCH_SHARE = 0.9     # ... is the same track (a rebuilt piece may run a little past the old one's end)


def _along_share(piece: Sequence[Tuple[float, float]], line: Sequence[Tuple[float, float]]) -> float:
    """The share of a piece's length within REMATCH_NEAR metres of a line (measured every 5 m along it)."""
    import math
    from rstools.network.tracks import _apart
    total = near = 0.0
    for p, q in zip(piece, piece[1:]):
        seg = math.dist(p, q)
        steps = max(1, int(seg // 5))
        for i in range(steps):
            t = (i + 0.5) / steps
            total += seg / steps
            if _apart([(p[0] + (q[0] - p[0]) * t, p[1] + (q[1] - p[1]) * t)], line) <= REMATCH_NEAR:
                near += seg / steps
    return near / total if total else 0.0


def _line(graph: dict, k: int) -> List[Tuple[float, float]]:
    nodes = graph["nodes"]
    a, b, mid = graph["edges"][k]
    return [tuple(nodes[a]), *[(mid[i], mid[i + 1]) for i in range(0, len(mid), 2)], tuple(nodes[b])]


def rematch(old: dict, new: dict, data: Optional[dict] = None) -> Tuple[dict, List[str]]:
    """The list moved onto rebuilt tracks: each row that no longer matches a new track is replaced by the new tracks
    lying along its old one (REMATCH_SHARE of their length within REMATCH_NEAR metres). (The new list, the rows
    matched by nothing.)"""
    import math
    d = load() if data is None else data
    onew = new.get("nodes") or []
    new_rows = _Ends([ends_of(onew[e[0]], onew[e[1]]) for e in new.get("edges") or []])
    cell = 500.0
    grid: Dict[Tuple[int, int], Set[int]] = {}
    for k in range(len(new.get("edges") or [])):
        for x, y in _line(new, k):
            grid.setdefault((int(x // cell), int(y // cell)), set()).add(k)
    oldn = old.get("nodes") or []
    by_ends: Dict[Tuple[float, ...], List[int]] = {}
    for k, e in enumerate(old.get("edges") or []):
        by_ends.setdefault(tuple(ends_of(oldn[e[0]], oldn[e[1]])), []).append(k)
    old_index = _Ends(list(by_ends))
    out: dict = {"hidden": [], "faint": []}
    lost: List[str] = []
    for key in ("hidden", "faint"):
        for row in d.get(key, []):
            if new_rows.has(row):
                out[key].append(row)
                continue
            if not old_index.has(row):
                lost.append(f"{key} {row}: not on the old tracks either")
                continue
            olds = [k for ends, ks in by_ends.items() for k in ks
                    if all(abs(a - b) <= SAME_END for a, b in zip(ends, row))]
            found: Set[int] = set()
            for k in olds:
                line = _line(old, k)
                near = set()
                for x, y in line:
                    for i in (-1, 0, 1):
                        for j in (-1, 0, 1):
                            near |= grid.get((int(x // cell) + i, int(y // cell) + j), set())
                for n in near:
                    piece = _line(new, n)
                    if sum(math.dist(p, q) for p, q in zip(piece, piece[1:])) > 1.0 and \
                            _along_share(piece, line) >= REMATCH_SHARE:
                        found.add(n)
            if not found:
                lost.append(f"{key} {row}: no new track lies along it")
            for n in sorted(found):
                e = new["edges"][n]
                r = ends_of(onew[e[0]], onew[e[1]])
                if r not in out[key]:
                    out[key].append(r)
    return out, lost


if __name__ == "__main__":
    import sys
    from rstools.network import tracks
    if len(sys.argv) != 3 or sys.argv[1] != "--rematch":
        raise SystemExit("usage: python -m rstools.network.review --rematch OLD_tracks.json.zst")
    moved, unmatched = rematch(tracks.load(sys.argv[2]), tracks.load())
    write(moved)
    print(f"{len(moved['hidden'])} hidden and {len(moved['faint'])} faint rows written; "
          f"{len(unmatched)} matched no new track:")
    for line in unmatched:
        print("  " + line)
