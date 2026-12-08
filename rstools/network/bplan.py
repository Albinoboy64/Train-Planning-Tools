"""Network Rail's BPLAN (the timetable planning system's geography): which running lines join each pair of timing
points, and each line's sectional running time for each kind of train. The Attune XML gives a train's timing points
but not its lines, so the track maps take each leg's line from here: the only line there is, or, where there are
several (the Fast and Slow lines), the one whose running time fits the time the plan gives the leg.
Contains information of Network Rail Infrastructure Limited, released under the Open Government Licence v3.0.

The app ships what it needs for GTR's area (bplan.json.gz beside this file), made from a BPLAN geography file
(Geography_*.txt, from the Open Rail Data wiki's BPLAN page) with:

    python -m rstools.network.bplan Geography_YYYYMMDD_to_YYYYMMDD_from_YYYYMMDD.txt

Only timing points inside BOX (British National Grid), the running lines between them (not bus or ship links, nor
records that have ended) and the running times of electric multiple units are kept."""
from __future__ import annotations

import gzip
import json
import os
import re
import sys
from typing import Dict, List, Optional, Sequence, Tuple

from rstools import limits

HERE = os.path.dirname(os.path.abspath(__file__))
BPLAN_FILE = os.path.join(HERE, "bplan.json.gz")
ATTRIBUTION = ("Running lines and sectional running times: Network Rail BPLAN. Contains information of Network Rail "
               "Infrastructure Limited, released under the Open Government Licence v3.0.")
BOX = (440000, 80000, 660000, 330000)      # as rstools.network.tracks.BOX: GTR's area and round it
NOT_LINES = {"BUS", "SHP", "WLK"}           # links that are not railway lines
FIT = 30                                    # seconds: a line whose running time is this much over the plan's is out
_SRT = re.compile(r"^([+-]?)(\d+)'(\d\d)$")
_CACHE: Dict[str, "Lines"] = {}

Link = Tuple[str, str]                      # (from TIPLOC, to TIPLOC)


def _seconds(text: str) -> Optional[int]:
    """A BPLAN running time ('+03'30') in seconds, or None."""
    m = _SRT.match(text.strip())
    if not m:
        return None
    secs = int(m.group(2)) * 60 + int(m.group(3))
    return -secs if m.group(1) == "-" else secs


def from_geography(path: str) -> dict:
    """What the app keeps from a BPLAN geography file: {"lines": {"A B": [code, ...]}, "times": {"A B code":
    {traction: [pass-pass, start-pass, pass-stop, start-stop]}}} (seconds; None where BPLAN has none)."""
    limits.check_size(path, "BPLAN_MAX_BYTES", "BPLAN file")
    places: Dict[str, Tuple[int, int]] = {}
    emus = set()
    lines: Dict[str, List[str]] = {}
    times: Dict[str, Dict[str, List[Optional[int]]]] = {}
    with open(path, encoding="latin-1", newline="") as fh:
        rows = [line.rstrip("\r\n").split("\t") for line in fh if line[:3] in ("LOC", "TLD", "NWK", "TLK")]
    for r in rows:
        if r[0] == "LOC" and len(r) > 7 and r[6].isdecimal() and r[7].isdecimal() and not r[5].strip():
            e, n = int(r[6]), int(r[7])
            if BOX[0] <= e <= BOX[2] and BOX[1] <= n <= BOX[3]:
                places[r[2].strip()] = (e, n)
        elif r[0] == "TLD" and len(r) > 7 and r[7].strip() == "EMU":
            emus.add(r[2].strip())
    for r in rows:
        if r[0] == "NWK" and len(r) > 7 and not r[7].strip():
            a, b, code = r[2].strip(), r[3].strip(), r[4].strip()
            if a in places and b in places and code not in NOT_LINES:
                got = lines.setdefault(f"{a} {b}", [])
                if code not in got:
                    got.append(code)
        elif r[0] == "TLK" and len(r) > 13 and not r[12].strip():
            a, b, code, traction = r[2].strip(), r[3].strip(), r[4].strip(), r[5].strip()
            if a not in places or b not in places or code in NOT_LINES or traction not in emus:
                continue
            secs = _seconds(r[13])
            if secs is None:
                continue
            slot = (r[9].strip() == "0") * 1 + (r[10].strip() == "0") * 2    # starts from a stop / stops at the end
            each = times.setdefault(f"{a} {b} {code}", {}).setdefault(traction, [None, None, None, None])
            each[slot] = secs
    for v in lines.values():
        v.sort()
    return {"lines": dict(sorted(lines.items())), "times": dict(sorted(times.items()))}


def write(data: dict, path: str = BPLAN_FILE) -> None:
    with gzip.GzipFile(path, "wb", mtime=0) as fh:                     # (the same bytes from the same file)
        fh.write(json.dumps({"source": ATTRIBUTION, **data}, separators=(",", ":"), sort_keys=True).encode("utf-8"))


def load(path: str = BPLAN_FILE) -> "Lines":
    """The shipped lines and running times (empty when the file is missing or not readable)."""
    if path in _CACHE:
        return _CACHE[path]
    data: dict = {}
    try:
        most = limits.get("NETWORK_DATA_MAX_BYTES")
        from rstools.fsutil import read_most
        with gzip.open(path, "rb") as fh:
            unpacked = read_most(fh, most)                  # never more than the limit, however far it unpacks
        if len(unpacked) <= most:
            got = json.loads(unpacked.decode("utf-8"))
            if isinstance(got, dict) and isinstance(got.get("lines"), dict) and isinstance(got.get("times"), dict):
                data = got
    except (OSError, ValueError, EOFError):
        data = {}
    _CACHE[path] = out = Lines(data.get("lines", {}), data.get("times", {}))
    return out


class Lines:
    """The running lines between timing points, and their running times."""

    def __init__(self, lines: Dict[str, List[str]], times: Dict[str, Dict[str, List[Optional[int]]]]):
        self.lines, self.times = lines, times

    def __bool__(self) -> bool:
        return bool(self.lines)

    def between(self, a: str, b: str) -> List[str]:
        """The running lines BPLAN has from timing point a to b."""
        return list(self.lines.get(f"{a} {b}", []))

    def running_time(self, a: str, b: str, code: str, traction: str, starts: bool, stops: bool) -> Optional[int]:
        """Seconds BPLAN gives a train of `traction` (a class: '377') from a to b on line `code`, starting from a stop
        at a (`starts`) or passing it, and stopping at b (`stops`) or passing it; another class of electric unit's
        where BPLAN has none for this one; None when it has none at all."""
        each = self.times.get(f"{a} {b} {code}", {})
        slot = int(starts) + 2 * int(stops)
        for t in ([traction] if traction in each else []) + sorted(each):
            v = each[t][slot] if len(each[t]) > slot else None
            if v is not None:
                return v
        return None

    def line_for(self, a: str, b: str, planned: Optional[int], traction: str, starts: bool, stops: bool) -> str:
        """The line a train most likely runs on from a to b: the only one there is; else, of those whose running
        time fits the time the plan gives (`planned` seconds; no more than FIT over it), the one nearest it, when
        only one is nearest; '' when it cannot be told."""
        codes = [c for c in self.between(a, b) if c]
        if len(codes) == 1:
            return codes[0]
        if planned is None or len(codes) < 2:
            return ""
        fits = []
        for c in codes:
            t = self.running_time(a, b, c, traction, starts, stops)
            if t is not None and t <= planned + FIT:
                fits.append((abs(planned - t), c))
        fits.sort()
        if fits and (len(fits) == 1 or fits[0][0] < fits[1][0]):
            return fits[0][1]
        return ""


def guess_lines(points: Sequence, fleets: Sequence[str], lines: Optional[Lines] = None) -> int:
    """Give each timing point that names no line (an Attune XML's) the line BPLAN says it most likely leaves on
    (Lines.line_for), marked as a guess (`line_guess`), so the track maps can take the train along it where the
    page names its lines. The number of points given a line."""
    lines = load() if lines is None else lines
    if not lines:
        return 0
    traction = next((f.split("/")[0] for f in fleets if f), "")
    got: List[str] = []
    for p, q in zip(points, points[1:]):
        if getattr(p, "line", ""):
            got.append("")
            continue
        pd, pa, qa, qd = (getattr(x, k, None) for x, k in ((p, "dep"), (p, "arr"), (q, "arr"), (q, "dep")))
        dep, arr = pd if pd is not None else pa, qa if qa is not None else qd
        planned = arr - dep if dep is not None and arr is not None and arr >= dep else None
        starts, stops = bool(getattr(p, "stops", True)), bool(getattr(q, "stops", True))
        got.append(lines.line_for(p.loc, q.loc, planned, traction, starts, stops))
    for _ in range(3):                      # a leg it cannot tell keeps to the kind of line of the leg either side
        for i, code in enumerate(got):      # (a train stays on the Fast or the Slow between junctions)
            if code or getattr(points[i], "line", ""):
                continue
            here = [c for c in lines.between(points[i].loc, points[i + 1].loc) if c]
            for j in (i - 1, i + 1):
                near = got[j] if 0 <= j < len(got) else ""
                same = [c for c in here if near and _kind(c) == _kind(near)]
                if len(same) == 1:
                    got[i] = same[0]
                    break
    done = 0
    for p, code in zip(points, got):
        if code:
            p.line, p.line_guess = code, True
            done += 1
    return done


def with_lines(route, lines: Optional[Lines] = None) -> None:
    """A GTR train read from an Attune XML (which names no lines) given, once, the line BPLAN says each leg most
    likely runs on (guess_lines), for the track maps and the Timetable Planning Rules checks alike; another
    operator's train, or one whose points name a line (a VPT's own codes), is kept as it is. The guesses go on the
    route's own copies of its points: each day's copy of a train shares its points, and another day's units (and
    so its traction and running times) may guess other lines."""
    if getattr(route, "lined", False) or getattr(route, "operator", ""):
        return
    try:
        route.lined = True
    except AttributeError:                  # (a stand-in without attributes of its own)
        return
    pts = getattr(route, "points", None) or []
    if not pts or any(getattr(p, "line", "") for p in pts):
        return
    import copy
    own = [copy.copy(p) for p in pts]
    if guess_lines(own, getattr(route, "fleets", []) or [], lines):
        route.points = own


def _kind(code: str) -> Tuple[str, str]:
    """A line code's direction (where it gives one) and Fast or Slow (rstools.timetable.s4lines.parse_code)."""
    from rstools.timetable.s4lines import parse_code
    got = parse_code(code)
    return (got[0], got[1]) if got[1] else ("", code)


def main(argv: Sequence[str]) -> int:
    if len(argv) != 1:
        print(__doc__)
        return 2
    data = from_geography(argv[0])
    write(data)
    print(f"{len(data['lines']):,} links and {len(data['times']):,} running times written to {BPLAN_FILE} "
          f"({os.path.getsize(BPLAN_FILE) // 1024} KB)")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
