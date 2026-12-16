"""Network Rail's track model (the Rail Data Marketplace's *NWR Track Model*: shapefiles in British National Grid
metres, four-weekly, Open Government Licence) as the network view's tracks, route mileages, and points, buffer stops
and mileposts, with one command:

    python -m rstools.network.trackmodel FOLDER_OR_ZIP [--report]

It reads the four layers (NWR_TrackCentreLines, NWR_TrackNodes, NWR_ELRs, NWR_Waymarks), says what changed against
the shipped files (tracks, length by direction and owner, ELRs, mileposts, points and ends) and, without --report,
writes tracks.json.zst, mileage.json.zst and infra.json.zst, with the review list's rows moved onto the new tracks
(review.rematch; the rows it cannot place are listed, to look at). What is built from the tracks must then be built
again (it prints the commands): the zoomed-out view, TPS refitted, the OpenStreetMap layer tidied, and the data
worked out at build time.

Track IDs: the spec (v2.2, Appendix 1) gives the first figure as the direction (1 Up, 2 Down, 3 both ways) and the
second as the kind of track (tracks.TRACK_KINDS); the data has many more codes than the spec's 27, whose last two
figures number the tracks of a kind at a place (an observation from the data, not a published rule), and 9999 on a
few links, taken as no track ID. Ownership ("NETWORK RAIL:100%,THIRD PARTY:0%,UNCLASSIFIED:0%") is the spec's
approximation; it is kept as the third party's share."""
from __future__ import annotations

import math
import re
import sys
from collections import Counter, defaultdict
from typing import Dict, List, Optional, Sequence, Tuple

from rstools.network import infra, mileage, tracks
from rstools.network.shapefile import Source, layer

LINKS, NODES, ELRS, POSTS = "NWR_TrackCentreLines", "NWR_TrackNodes", "NWR_ELRs", "NWR_Waymarks"
_THIRD = re.compile(r"THIRD PARTY:\s*(\d+)\s*%", re.I)
FAINT_FROM = tracks.THIRD_PARTY_FAINT


def third_party(owner: str) -> int:
    """The third party's share of a link (0 to 100) from its OWNER text."""
    m = _THIRD.search(owner or "")
    return int(m.group(1)) if m else 0


def read_tracks(src: Source) -> Tuple[List[List[tracks.Point]], List[Optional[tracks.Tag]], str]:
    """Every link inside tracks.BOX with its tag, and the model's extract date ('YYYYMMDD')."""
    lines: List[List[tracks.Point]] = []
    tags: List[Optional[tracks.Tag]] = []
    seen: set = set()
    dates: Counter = Counter()
    for rec, shape in layer(src, LINKS):
        asset = rec.get("ASSET_ID")
        if not shape or asset in seen:
            continue
        seen.add(asset)
        dates[rec.get("EXTRACTED") or ""] += 1
        a, b = mileage.miles_of(rec.get("START")), mileage.miles_of(rec.get("END"))
        tid = str(rec.get("TRACK_ID") or "").strip()
        tag: Optional[tracks.Tag] = (str(rec.get("ELR") or "").strip(), "" if tid == "9999" else tid,
                                     third_party(str(rec.get("OWNER") or "")),
                                     a if a is not None else 0.0, b if b is not None else 0.0)
        for part in shape:
            for run in tracks._clip(part, tracks.BOX):
                lines.append(run)
                tags.append(tag)
    return lines, tags, dates.most_common(1)[0][0] if dates else ""


def read_mileage(src: Source) -> List[mileage.Line]:
    """Each ELR's reference line with the mileage at every point."""
    refs: Dict[str, Tuple[float, float, List[List[Tuple[float, float]]]]] = {}
    for rec, shape in layer(src, ELRS):
        elr = str(rec.get("ELR") or "").strip()
        if shape and elr and rec.get("START") is not None and rec.get("END") is not None:
            refs[elr] = (float(rec["START"]), float(rec["END"]), [list(p) for p in shape])
    posts: Dict[str, List[Tuple[float, float, float]]] = {}
    for e, n, elr, unit, value in _marks(src):
        miles = mileage.post_miles(value, unit)
        if math.isfinite(miles):
            posts.setdefault(elr.strip(), []).append((e, n, miles))
    return mileage.lines_from(refs, posts)


def _marks(src: Source) -> List[Tuple[float, float, str, Optional[str], float]]:
    out = []
    for rec, shape in layer(src, POSTS):
        if shape and rec.get("ELR") and rec.get("VALUE") is not None:
            e, n = shape[0][0]
            out.append((e, n, str(rec["ELR"]), rec.get("UNIT"), float(rec["VALUE"])))
    return out


def read_infra(src: Source, graph: Optional[dict]) -> dict:
    nodes = []
    for rec, shape in layer(src, NODES):
        if shape and rec.get("VALENCY") is not None:
            e, n = shape[0][0]
            nodes.append((e, n, int(rec["VALENCY"])))
    return infra.built(nodes, _marks(src), graph)


# ----------------------------------------------------------------------------------------- what changed
def _km(graph: dict) -> Dict[str, float]:
    """Kilometres of track: all, by direction, a third party's, and with no track ID."""
    nodes = graph.get("nodes") or []
    info = graph.get("info")
    out: Dict[str, float] = defaultdict(float)
    for k, (a, b, mid) in enumerate(graph.get("edges") or []):
        pts = [nodes[a], *[mid[i:i + 2] for i in range(0, len(mid), 2)], nodes[b]]
        km = sum(math.dist(p, q) for p, q in zip(pts, pts[1:])) / 1000
        out["all"] += km
        t = info[k] if info else None
        if t is not None:
            words = tracks.track_words(t[1])
            out[words.split(" ")[0] if words.startswith(("Up", "Down")) else
                ("Both ways" if words else "no track ID")] += km
            if t[2] >= FAINT_FROM:
                out["third party"] += km
    return out


def report(old: dict, new: dict, old_miles: Sequence, new_miles: Sequence, old_infra: dict, new_infra: dict
           ) -> List[str]:
    """What changed, line by line (counts and lengths only)."""
    ko, kn = _km(old), _km(new)
    lines = [f"Tracks: {len(old.get('edges') or [])} -> {len(new.get('edges') or [])} pieces, "
             f"{ko['all']:,.1f} -> {kn['all']:,.1f} km ({kn['all'] - ko['all']:+,.1f} km)."]
    if new.get("info"):
        lines.append("By direction: " + ", ".join(f"{k} {kn[k]:,.1f} km" for k in ("Up", "Down", "Both ways",
                                                                                   "no track ID") if kn.get(k))
                     + f"; a third party owns {FAINT_FROM}% or more of {kn['third party']:,.1f} km (drawn faint).")
    elrs_o, elrs_n = {e for e, _p in old_miles}, {e for e, _p in new_miles}
    lines.append(f"ELRs with a mileage line: {len(elrs_o)} -> {len(elrs_n)} ({len(elrs_n - elrs_o)} new, "
                 f"{len(elrs_o - elrs_n)} gone).")
    for key, what in (("posts", "mileposts"), ("points", "points and crossings"), ("ends", "buffer stops and ends")):
        lines.append(f"{what[0].upper() + what[1:]}: {len(old_infra.get(key) or [])} -> "
                     f"{len(new_infra.get(key) or [])}.")
    return lines


NEXT = ("python -m rstools.network.overview",
        "python -m rstools.network.tps --refit",
        "python -m rstools.network.osm --tidy   (until it says Nothing to change)",
        "python -m rstools.network.detailoff",
        "python -m rstools.network.fitted",
        "python packaging/trackmap_check.py check, packaging/map_pictures.py and packaging/live_check.py check")


def main(argv: Sequence[str]) -> int:
    args = [a for a in argv if not a.startswith("--")]
    if len(args) != 1:
        print("usage: python -m rstools.network.trackmodel FOLDER_OR_ZIP [--report]", file=sys.stderr)
        return 2
    src = Source(args[0])
    try:
        lines, tags, extracted = read_tracks(src)
        graph = tracks.pieces_of(lines, tags=tags)
        graph["model"] = extracted
        miles = read_mileage(src)
        new_infra = read_infra(src, graph)
    finally:
        src.close()
    old = tracks.load()
    for line in report(old, graph, mileage.load(), miles, infra.load(), new_infra):
        print(line)
    from rstools.network import review
    moved, unmatched = review.rematch(old, graph)
    print(f"Review list: {len(moved['hidden'])} hidden and {len(moved['faint'])} faint rows on the new tracks; "
          f"{len(unmatched)} matched no new track (look at these):")
    for line in unmatched:
        print("  " + line)
    if "--report" in argv:
        return 0
    tracks.write(graph)
    mileage.write(miles)
    infra.write(new_infra)
    review.write(moved)
    print(f"Written: the tracks, mileages and infra from the track model of {extracted}. Now run, in order:")
    for step in NEXT:
        print("  " + step)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
