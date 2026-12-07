"""Which track a train's booked platform or line is at each timing point, from Network Rail's TPS network model
(the Train Planning System's detailed model of every track). Live uses it to put a train on its own platform and
running line rather than on whichever track is nearest the timing point.

TPS lists, for each timing point (a TIPLOC), its tracks: each platform or running line once for each way it can be
run, with its platform number or line name (the CIF timetable's 'platform'), its Sectional Appendix line code (the
CIF 'line': FL, SL, DS...) and its run through TPS's own track plan. That plan is a schematic, not a map, so only the
order of the tracks across the railway is used from it: how far across from the left, looking the way a train runs,
the booked track is. The plan is drawn as trains run in Great Britain, on the left: at two-track stations a train's
own track is on its left 3,078 times and on its right 72 times (TPS 4.13, December 2026). Live then picks the track
that far across among the shipped tracks (tracks.py) at the timing point. Contains information of Network Rail
Infrastructure Limited, licensed under Network Rail's data feeds licence.

The app ships what it needs (tps.json.gz beside this file), made from the TPS extract on Network Rail's open data
platform (SupportingFileAuthenticate?type=TPS, a tar.bz2 of one XML file, with the planner's own account) with:

    python -m rstools.network.tps TPS_Data.tar.bz2

The XML (one <tps_data> element) has, among much else: <node businessnumber netx nety> (a point of the track plan),
<edge> (the track between two nodes, with its length in metres and speed), and <station abbrev=TIPLOC stanox ...>
with a <track name="D-1" longname="1" description="D-1 Slow Down" trackcategory salinecode roplinecode directed> for
each way along each of its tracks, its run through the plan as <way><point nodeid/>...</way>. Line codes are
numbers, named by <salinecodedesc id text> and <roplinecodedesc id text>."""
from __future__ import annotations

import contextlib
import gzip
import json
import math
import os
import sys
import xml.etree.ElementTree as ET
from typing import IO, Dict, List, NamedTuple, Optional, Sequence, Tuple

from rstools import limits, safexml

HERE = os.path.dirname(os.path.abspath(__file__))
TPS_FILE = os.path.join(HERE, "tps.json.gz")
ATTRIBUTION = ("Platforms and running lines: Network Rail TPS network model. Contains information of Network Rail "
               "Infrastructure Limited, licensed under Network Rail's data feeds licence.")
SAME_TRACK = 4.0                            # plan units: tracks this near across are one track (tracks are 12 apart)
_NOT_SET = {"", "NOT SET", "_", "-", "---"}
_CACHE: Dict[str, Dict[str, List["Track"]]] = {}


class Track(NamedTuple):
    """One way along one track of a timing point: its platform or line name, its line code, the way it runs in the
    plan (a unit vector, y down) and its middle in the plan."""
    platform: str
    line: str
    vx: float
    vy: float
    mx: float
    my: float


# ------------------------------------------------------------------------------------------- reading the extract
class _Capped:
    """A stream that refuses to give more than `most` bytes (a member's stated size is not trusted)."""

    def __init__(self, head: bytes, rest: IO[bytes], most: int, name: str):
        self.head, self.rest, self.most, self.name, self.seen = head, rest, most, name, 0

    def read(self, n: int = -1) -> bytes:
        if self.head:
            out, self.head = (self.head, b"") if n < 0 or n >= len(self.head) else (self.head[:n], self.head[n:])
        else:
            out = self.rest.read(n)
        self.seen += len(out)
        if self.seen > self.most:
            raise ValueError(f"'{self.name}' is larger than {limits.size_text(self.most)} unpacked, the most a TPS "
                             "extract is read to")
        return out


def _open(path: str, stack: contextlib.ExitStack) -> _Capped:
    """The extract's XML as a capped stream, after checking its start (no DOCTYPE or ENTITY); what it opens is
    closed with `stack`. A .tar.bz2 (as Network Rail serves it) is unpacked as it is read; an .xml is read as it is."""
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
    head = raw.read(safexml.HEAD_BYTES)
    safexml.check_head(head, name)
    return _Capped(head, raw, most, name)


def _code(text: Optional[str]) -> str:
    t = (text or "").strip().upper()
    return "" if t in _NOT_SET else t


def read(stream) -> Dict[str, List[Track]]:
    """Each timing point's tracks from a TPS XML stream (only tracks with a run of two or more plan points)."""
    nodes: Dict[str, Tuple[float, float]] = {}
    sa: Dict[str, str] = {}
    rop: Dict[str, str] = {}
    raw: Dict[str, List[Tuple[str, str, str, List[str]]]] = {}       # TIPLOC -> (platform, sa id, rop id, nodes)
    depth, root = 0, None
    for event, el in ET.iterparse(stream, events=("start", "end")):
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
                nodes[el.get("businessnumber", "")] = (float(el.get("netx", "")), float(el.get("nety", "")))
            except ValueError:
                pass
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
    out: Dict[str, List[Track]] = {}
    for tip, tracks in raw.items():
        got: List[Track] = []
        for platform, sa_id, rop_id, ids in tracks:
            pts = [nodes[i] for i in ids if i in nodes]
            if len(pts) < 2:
                continue
            vx, vy = pts[-1][0] - pts[0][0], pts[-1][1] - pts[0][1]
            d = math.hypot(vx, vy)
            if d == 0:
                continue
            line = sa.get(sa_id, "") or rop.get(rop_id, "")
            got.append(Track(platform, line, round(vx / d, 3), round(vy / d, 3),
                             round(sum(p[0] for p in pts) / len(pts), 1), round(sum(p[1] for p in pts) / len(pts), 1)))
        if got:
            out[tip] = sorted(set(got))
    return dict(sorted(out.items()))


def from_file(path: str) -> Dict[str, List[Track]]:
    """Each timing point's tracks from a TPS extract (.tar.bz2 or .xml)."""
    with contextlib.ExitStack() as stack:
        return read(_open(path, stack))


def write(data: Dict[str, List[Track]], path: str = TPS_FILE) -> None:
    rows = {tip: [list(t) for t in tracks] for tip, tracks in data.items()}
    with gzip.GzipFile(path, "wb", mtime=0) as fh:                 # (the same bytes from the same extract)
        fh.write(json.dumps({"source": ATTRIBUTION, "places": rows}, separators=(",", ":"),
                            sort_keys=True).encode("utf-8"))


def load(path: str = TPS_FILE) -> Dict[str, List[Track]]:
    """The shipped tracks of each timing point ({} when the file is missing or not readable)."""
    if path in _CACHE:
        return _CACHE[path]
    out: Dict[str, List[Track]] = {}
    try:
        most = limits.get("STATIONS_MAX_BYTES")
        with gzip.open(path, "rb") as fh:
            unpacked = fh.read(most + 1)                # never more than the limit, however far it unpacks
        if len(unpacked) <= most:
            data = json.loads(unpacked.decode("utf-8"))
            for tip, rows in ((data.get("places") if isinstance(data, dict) else None) or {}).items():
                if isinstance(rows, list):
                    got = [Track(r[0], r[1], *(float(v) for v in r[2:])) for r in rows if _valid(r)]
                    if got:
                        out[str(tip)] = got
    except (OSError, ValueError, EOFError):
        out = {}
    _CACHE[path] = out
    return out


def _valid(row) -> bool:
    return (isinstance(row, list) and len(row) == 6 and isinstance(row[0], str) and isinstance(row[1], str)
            and all(type(v) in (int, float) and math.isfinite(v) for v in row[2:]))


# ------------------------------------------------------------------------------------------- the booked track
def _centre(tracks: Sequence[Track]) -> Tuple[float, float]:
    return sum(t.mx for t in tracks) / len(tracks), sum(t.my for t in tracks) / len(tracks)


def _line_names(code: str) -> List[str]:
    """The names TPS may give a station's own track of a running line: a timetable names the line (FL, SL, ML,
    GL) where TPS often names each way of it (UF and DF, US and DS, UM and DM, UGL and DGL)."""
    base = code[:-1] if len(code) > 1 and code.endswith("L") else code
    return [d + c for d in "UD" for c in dict.fromkeys((code, base))]


def booked(tip: str, platform: str = "", line: str = "", before: str = "", after: str = "",
           data: Optional[Dict[str, List[Track]]] = None) -> Optional[Tuple[float, int]]:
    """How far across the railway at timing point `tip` the train's booked track is, looking the way it runs (from
    the timing point `before` towards `after`; either may be ''): (0 at the far left to 1 at the far right, how
    many tracks there are across). None when TPS does not know the platform or line there, or which way the train
    runs. The platform is looked for first (the platform's name), then the line (its line code, or a running line's
    name, or either way of it: _line_names)."""
    data = load() if data is None else data
    here = data.get(tip)
    if not here:
        return None
    p, ln = _code(platform), _code(line)
    names = _line_names(ln) if ln else []
    want = ([t for t in here if p and t.platform == p] or [t for t in here if ln and ln in (t.line, t.platform)]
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
    ux, uy = (track.vx, track.vy) if track.vx * hx + track.vy * hy >= 0 else (-track.vx, -track.vy)

    def across(t: Track) -> float:          # how far to the right of the way it runs (y down: left is negative)
        return ux * (t.my - centre[1]) - uy * (t.mx - centre[0])
    offsets = sorted(across(t) for t in here)
    lanes: List[float] = []
    for o in offsets:
        if not lanes or o - lanes[-1] > SAME_TRACK:
            lanes.append(o)
    mine = across(track)
    rank = min(range(len(lanes)), key=lambda i: abs(lanes[i] - mine))
    return (rank / (len(lanes) - 1) if len(lanes) > 1 else 0.5), len(lanes)


def main(argv: Sequence[str]) -> int:
    if len(argv) != 1:
        print(__doc__)
        return 2
    data = from_file(argv[0])
    write(data)
    print(f"{len(data):,} timing points, {sum(len(v) for v in data.values()):,} tracks written to {TPS_FILE} "
          f"({os.path.getsize(TPS_FILE) // 1024} KB)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
