"""Check a track map change against the real books before it is released: every page of every track diagram book
is read again with the code as it is now, and what the app makes of the books and timetables is compared with the
last accepted result, so a fix for one page that moves anything on another is seen at once.

    python packaging/trackmap_check.py check --data "C:\\...\\Files for Claude testing"
    python packaging/trackmap_check.py accept          the last check becomes the result to compare with
    python packaging/trackmap_check.py compare A B     two saved results (file paths)

`--data` is a folder holding the track diagram books (PDFs with 'Track Diagrams' in their name), Attune XMLs and
VPTs (a name with ' - Copy' in it is left out); `--books`, `--xml` and `--vpt` name files instead. The folder used
last is remembered. A check compares, for each book page: its tracks (how many of each kind, and their length) and
its labels; for each XML: every place units stand at on its first day (roads found of roads used, the page chosen
and the roads not found); and for the VPTs' trains: each leg between two timing points on a page, whether it follows
the drawn track, turns back on itself or has no way. The exit code is 0 when nothing changed, 1 when something did.

Results are kept outside the repository (default %LOCALAPPDATA%\\TrainPlanningTools-checks\\trackmap, or --store):
they are made from real planning data and Network Rail drawings, which never go into the repository (CLAUDE.md).
The books are read into a temporary data folder, never the app's own."""
from __future__ import annotations

import argparse
import collections
import gzip
import json
import math
import os
import shutil
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from typing import Any, Dict, List, Optional, Sequence

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
RESULT = "current.json.gz"
BASELINE = "baseline.json.gz"
SETTINGS = "inputs.json"
SHOW = 12                                   # changes listed in full for each kind of change


class CheckError(Exception):
    pass


# --------------------------------------------------------------------------- where results are kept
def default_store() -> str:
    base = os.environ.get("LOCALAPPDATA") or os.path.join(os.path.expanduser("~"), ".local", "share")
    return os.path.join(base, "TrainPlanningTools-checks", "trackmap")


def outside_repo(path: str, root: str = ROOT) -> str:
    """The folder, made absolute: refused when it is inside the repository (real data never goes there)."""
    full = os.path.abspath(path)
    try:
        inside = os.path.commonpath([os.path.normcase(full), os.path.normcase(os.path.abspath(root))]) == \
            os.path.normcase(os.path.abspath(root))
    except ValueError:                      # (another drive)
        inside = False
    if inside:
        raise CheckError(f"{full} is inside the repository: results are made from real data, keep them elsewhere.")
    return full


def save(result: dict, path: str) -> None:
    tmp = path + ".part"
    with gzip.open(tmp, "wt", encoding="utf-8") as fh:
        json.dump(result, fh, sort_keys=True)
    os.replace(tmp, path)


def load(path: str) -> dict:
    with gzip.open(path, "rt", encoding="utf-8") as fh:
        return json.load(fh)


# --------------------------------------------------------------------------- the inputs
def find_inputs(data: str) -> Dict[str, List[str]]:
    names = sorted(os.listdir(data))
    pick = [n for n in names if " - copy" not in n.lower()]
    return {"books": [os.path.join(data, n) for n in pick
                      if n.lower().endswith(".pdf") and "track diagrams" in n.lower()],
            "xmls": [os.path.join(data, n) for n in pick if n.lower().endswith(".xml")],
            "vpts": [os.path.join(data, n) for n in pick if n.lower().endswith(".vpt")]}


def inputs_from(args, store: str) -> Dict[str, List[str]]:
    remembered = os.path.join(store, SETTINGS)
    if args.data:
        got = find_inputs(args.data)
    elif args.books or args.xml or args.vpt:
        got = {"books": [], "xmls": [], "vpts": []}
    elif os.path.isfile(remembered):
        with open(remembered, encoding="utf-8") as fh:
            got = json.load(fh)
    else:
        raise CheckError("Name the folder of books and timetables with --data the first time.")
    got = {"books": got["books"] + (args.books or []), "xmls": got["xmls"] + (args.xml or []),
           "vpts": got["vpts"] + (args.vpt or [])}
    missing = [p for k in got for p in got[k] if not os.path.isfile(p)]
    if missing:
        raise CheckError("Not found: " + "; ".join(missing))
    if not got["books"]:
        raise CheckError("No track diagram books given (PDFs with 'Track Diagrams' in their name).")
    with open(remembered, "w", encoding="utf-8") as fh:
        json.dump(got, fh, indent=1)
    return got


# --------------------------------------------------------------------------- reading what the app makes of them
def measure(inputs: Dict[str, List[str]], log=print) -> dict:
    """Every book read again into a temporary data folder, then each page, each XML's places and the VPTs' legs."""
    work = tempfile.mkdtemp(prefix="trackmap-check-")
    old = os.environ.get("LOCALAPPDATA")
    os.environ["LOCALAPPDATA"] = work           # the app's data folder (from source): a fresh one, not the user's
    try:
        sys.path.insert(0, ROOT)
        from cwn_compare import __version__
        from rstools.trackmap import pdfmap
        t0 = time.time()
        with ThreadPoolExecutor(max_workers=min(4, os.cpu_count() or 1)) as pool:   # each book in its own helper
            names = list(pool.map(lambda b: pdfmap.import_map(b, progress=lambda _f: None), inputs["books"]))
        log(f"read {len(names)} books in {time.time() - t0:.0f} s")
        result = {"version": __version__, "format": pdfmap.FORMAT, "made": time.strftime("%Y-%m-%d %H:%M"),
                  "inputs": {k: [os.path.basename(p) for p in v] for k, v in inputs.items()},
                  "pages": _pages(names), "places": _places(inputs["xmls"], log), "legs": _legs(inputs["vpts"], log),
                  "movement": _movement(inputs["xmls"], inputs["vpts"], log)}
        return result
    finally:
        if old is None:
            os.environ.pop("LOCALAPPDATA", None)
        else:
            os.environ["LOCALAPPDATA"] = old
        shutil.rmtree(work, ignore_errors=True)


def _pages(names: Sequence[str]) -> Dict[str, Dict[str, Any]]:
    """Each page's tracks (count and length of each kind), labels, and the style rules the reader used on it, with
    the drawing family its book was read as (both kept with the page by the reader)."""
    from rstools.trackmap import pdfmap
    out: Dict[str, Dict[str, Any]] = {}
    for name in names:
        raw = {int(p["index"]): p for p in pdfmap._read_capped(
            os.path.join(pdfmap.store_dir(), name + ".json.gz")).get("pages", [])}
        for p in pdfmap.load_map(name):
            kinds: Dict[str, List[float]] = {}
            for t in p.tracks:
                k = kinds.setdefault(t.kind or "", [0, 0.0])
                k[0] += 1
                k[1] += t.length
            kept = raw.get(p.index, {})
            out.setdefault(name, {})[str(p.index)] = {
                "title": p.title, "tracks": {k: [v[0], round(v[1])] for k, v in sorted(kinds.items())},
                "labels": sorted(lb.text for lb in p.labels), "rules": kept.get("rules", {}),
                "family": kept.get("family", "")}
    return out


def _places(xmls: Sequence[str], log) -> Dict[str, Any]:
    from rstools.trackmap import engine
    out: Dict[str, Any] = {}
    for xml in xmls:
        t0 = time.time()
        day = engine.day_to_show(xml, 0)
        rows = engine.coverage(xml, day)
        out[os.path.basename(xml)] = {"day": day, "rows": {
            r.place: [r.placed, r.roads, r.map_name, r.page, sorted(str(m) for m in r.missing)] for r in rows}}
        log(f"{os.path.basename(xml)}: {sum(r.placed for r in rows)} of {sum(r.roads for r in rows)} roads found "
            f"({time.time() - t0:.0f} s)")
    return out


def _legs(vpts: Sequence[str], log) -> Dict[str, Any]:
    """Each VPT train's legs between consecutive timing points drawn on a page (overview pages left out), counted
    by the way the app finds along the drawn track: 'train way' (as a train runs), 'turn back' or 'none'."""
    if not vpts:
        return {}
    from rstools.trackmap import otherops
    from rstools.trackmap.engine import overview
    from rstools.trackmap.pdfmap import load_map, stored_maps
    from rstools.trackmap.running import Places, TrackGraph, _booked, places_of
    t0 = time.time()
    routes = otherops.routes_on(list(vpts), 0)
    names: Dict[str, str] = {}
    for r in routes:
        for loc, pp in places_of(r.points).items():
            names.setdefault(loc, pp)
    legs: Dict[str, List[Any]] = {}
    for name in stored_maps():
        for p in load_map(name):
            if overview(p):
                continue
            graph = TrackGraph(p)
            places = Places(p, graph, {}, dict(names))
            found: collections.Counter = collections.Counter()
            for r in routes:
                spots = places.route_points(r)
                drawn = [(i, s) for i, s in enumerate(spots) if s is not None]
                for (i0, a), (i1, b) in zip(drawn, drawn[1:]):
                    if a != b and i1 - i0 <= 12:
                        found[(r.points[i0].name, a, r.points[i1].name, b, _booked(r.points, i0, i1))] += 1
            for (na, a, nb, b, line), k in found.items():
                far = 4 * math.dist(a, b) + 150
                kind = ("train way" if graph._run(a, b, far, line) or graph._run(a, b, far) else
                        "turn back" if graph._search(a, b, far) else "none")
                key = (f"{name} | {p.index} {p.title} | {na} ({a[0]:.0f},{a[1]:.0f}) -> {nb} ({b[0]:.0f},{b[1]:.0f})"
                       + (f" on {line[0]}{line[1]}" if any(line) else ""))
                was = legs.get(key)
                legs[key] = [kind, (was[1] if was else 0) + k]
    totals: collections.Counter = collections.Counter()
    for kind, k in legs.values():
        totals[kind] += k
    log("VPT legs: " + ", ".join(f"{k} {v:,}" for k, v in sorted(totals.items())) + f" ({time.time() - t0:.0f} s)")
    return {"totals": dict(totals), "each": legs}


STEP = 30                                   # seconds between the moments the movement report looks at
CLOSE = 2.0                                 # points: a train's front further than this from any track is off the line
TOUCHING = 2.5                              # points: two trains' fronts this close on a page are drawn over each other
MOVES = ("hidden", "straight", "turn back", "off line", "overlap", "frames")


def _movement(xmls: Sequence[str], vpts: Sequence[str], log) -> Dict[str, Any]:
    """How the trains of the first XML's first day (and the VPTs' trains, the same day) are drawn moving over every
    page they cross, every STEP seconds: legs between two timing points drawn on a page that follow the drawn track,
    that only a way turning back finds ('turn back') or that have no way ('straight'); and, at each moment, a train
    running between two of its points drawn on the page but drawn nowhere ('hidden': not while it is away towards a
    place the page does not show, past the EDGE_TIME it is drawn running to or from the page's edge), drawn more
    than CLOSE points
    from any track ('off line'), or drawn on top of another train ('overlap'). Counted page by page, so a change shows
    where it moved anything."""
    from rstools.trackmap import engine, otherops
    from rstools.trackmap.engine import overview
    from rstools.trackmap.pdfmap import load_map, stored_maps
    from rstools.trackmap.route import trains_on
    from rstools.trackmap.running import EDGE_TIME, Places, TrackGraph, _booked, locate, places_of
    from rstools.trackmap.spacing import separate
    if not xmls:
        return {}
    t0 = time.time()
    day = engine.day_to_show(xmls[0], 0)
    routes = list(trains_on(xmls[0], day))
    if vpts:
        routes += otherops.routes_on(list(vpts), day)
    names: Dict[str, str] = {}
    for r in routes:
        for loc, pp in places_of(r.points).items():
            names.setdefault(loc, pp)
    each: Dict[str, Dict[str, int]] = {}
    for name in stored_maps():
        for p in load_map(name):
            if overview(p):
                continue
            graph = TrackGraph(p)
            places = Places(p, graph, {}, dict(names))
            count: collections.Counter = collections.Counter()
            fronts: Dict[int, List[tuple]] = collections.defaultdict(list)
            for r in routes:
                if not places.touches(r):
                    continue
                spots = places.route_points(r)
                drawn = [i for i, s in enumerate(spots) if s is not None]
                for i0, i1 in zip(drawn, drawn[1:]):
                    a, b = spots[i0], spots[i1]
                    if a is None or b is None or i1 - i0 > 12:
                        continue
                    ta, tb = r.points[i0].first, r.points[i1].first
                    if tb - r.points[i0].time > 3 * 3600:
                        continue                        # (it leaves the page in between: not drawn, rightly)
                    if a != b and (i1 - i0 == 1 or graph.joins(a, b, _booked(r.points, i0, i1), forward=True)):
                        far = 4 * math.dist(a, b) + 150     # (one off the page in between leaves and comes back)
                        line = _booked(r.points, i0, i1)
                        if not (graph._run(a, b, far, line) or graph._run(a, b, far)):
                            count["turn back" if graph._search(a, b, far) else "straight"] += 1
                    for t in range(ta // STEP * STEP + STEP, tb, STEP):   # from its arrival at one to the next
                        w = r.where(t)
                        here, ahead = spots[w.index], spots[min(w.next, len(spots) - 1)]
                        if here is None and (w.state == "at" or ahead is None):
                            continue                    # (at, or between, places this page does not show)
                        if (w.state != "at" and here is not None and ahead is None
                                and t - r.points[w.index].time > EDGE_TIME):
                            continue                    # (gone off the page towards a place it does not show)
                        if w.state != "at" and here is None and r.points[w.next].first - t > EDGE_TIME:
                            continue                    # (not back on the page yet)
                        run = locate(r, t, places)
                        count["frames"] += 1
                        if run is None:
                            count["hidden"] += 1
                            continue
                        if graph.snap(run.front, reach=CLOSE) is None:
                            count["off line"] += 1
                        if run.moving:
                            fronts[t].append((run, r.train))
            for at in fronts.values():
                spaced = separate([run for run, _train in at])        # as the window draws them
                for k, (ra, (_r, ta)) in enumerate(zip(spaced, at)):
                    if any(tb != ta and math.dist(ra.front, rb.front) <= TOUCHING
                           for rb, (_r2, tb) in zip(spaced[k + 1:], at[k + 1:])):
                        count["overlap"] += 1
            if count:
                each[f"{name} | {p.index} {p.title}"] = {k: count[k] for k in MOVES if count[k]}
    totals: collections.Counter = collections.Counter()
    for c in each.values():
        totals.update(c)
    log("Movement: " + ", ".join(f"{k} {totals[k]:,}" for k in MOVES) + f" ({time.time() - t0:.0f} s)")
    return {"totals": {k: totals[k] for k in MOVES}, "each": each}


# --------------------------------------------------------------------------- comparing two results
def compare(old: dict, new: dict) -> List[str]:
    """What changed from `old` to `new`, as report lines ([] when nothing did)."""
    out: List[str] = []
    pages_old, pages_new = old.get("pages", {}), new.get("pages", {})
    for book in sorted(set(pages_old) | set(pages_new)):
        a, b = pages_old.get(book), pages_new.get(book)
        if a is None or b is None:
            out.append(f"Book {'added' if a is None else 'gone'}: {book}")
            continue
        fa = {p.get("family", "") for p in a.values()}
        fb = {p.get("family", "") for p in b.values()}
        if fa != fb and fa != {""}:
            out.append(f"{book}: read as {'/'.join(sorted(fa))} -> {'/'.join(sorted(fb))}")
        changed = [i for i in sorted(set(a) | set(b), key=int) if _seen(a.get(i)) != _seen(b.get(i))]
        if changed:
            out.append(f"{book}: {len(changed)} of {len(b)} pages changed")
            for i in changed[:SHOW]:
                pa, pb = a.get(i), b.get(i)
                if pa is None or pb is None:
                    out.append(f"   page {i}: {'added' if pa is None else 'gone'}")
                    continue
                line = f"   page {i} {pb['title']!r}:"
                if pa["tracks"] != pb["tracks"]:
                    line += f" tracks {_kinds(pa['tracks'])} -> {_kinds(pb['tracks'])}"
                gone = collections.Counter(pa["labels"]) - collections.Counter(pb["labels"])
                added = collections.Counter(pb["labels"]) - collections.Counter(pa["labels"])
                if gone or added:
                    line += f" labels -{list(gone.elements())[:6]} +{list(added.elements())[:6]}"
                if "rules" in pa and pa.get("rules") != pb.get("rules"):
                    line += f" rules {pa.get('rules')} -> {pb.get('rules')}"
                out.append(line)
            if len(changed) > SHOW:
                out.append(f"   ... and {len(changed) - SHOW} more")
    for xml in sorted(set(old.get("places", {})) | set(new.get("places", {}))):
        a = old.get("places", {}).get(xml, {}).get("rows", {})
        b = new.get("places", {}).get(xml, {}).get("rows", {})
        diff = [p for p in sorted(set(a) | set(b)) if a.get(p) != b.get(p)]
        if diff:
            ta, tb = sum(v[0] for v in a.values()), sum(v[0] for v in b.values())
            out.append(f"{xml}: {len(diff)} places changed (roads found {ta} -> {tb})")
            for p in diff[:SHOW]:
                out.append(f"   {p}: {_place(a.get(p))} -> {_place(b.get(p))}")
            if len(diff) > SHOW:
                out.append(f"   ... and {len(diff) - SHOW} more")
    la, lb = old.get("legs", {}), new.get("legs", {})
    if la.get("totals") != lb.get("totals"):
        out.append(f"VPT legs: {_totals(la.get('totals', {}))} -> {_totals(lb.get('totals', {}))}")
    ea, eb = la.get("each", {}), lb.get("each", {})
    diff = sorted((k for k in set(ea) | set(eb) if ea.get(k) != eb.get(k)),
                  key=lambda k: -max((ea.get(k) or [0, 0])[1], (eb.get(k) or [0, 0])[1]))
    if diff:
        out.append(f"VPT legs changed: {len(diff)} (most trains first)")
        for k in diff[:SHOW]:
            out.append(f"   {k}: {_leg(ea.get(k))} -> {_leg(eb.get(k))}")
        if len(diff) > SHOW:
            out.append(f"   ... and {len(diff) - SHOW} more")
    ma, mb = old.get("movement", {}), new.get("movement", {})
    if ma.get("totals") != mb.get("totals"):
        out.append(f"Movement: {_totals(ma.get('totals', {}))} -> {_totals(mb.get('totals', {}))}")
        pa, pb = ma.get("each", {}), mb.get("each", {})
        moved = sorted((k for k in set(pa) | set(pb) if pa.get(k) != pb.get(k)),
                       key=lambda k: -abs(_bad(pb.get(k)) - _bad(pa.get(k))))
        for k in moved[:SHOW]:
            out.append(f"   {k}: {pa.get(k) or '-'} -> {pb.get(k) or '-'}")
        if len(moved) > SHOW:
            out.append(f"   ... and {len(moved) - SHOW} more pages")
    return out


def _bad(counts: Optional[dict]) -> int:
    """A page's faults in the movement report (all but the moments looked at)."""
    return sum(v for k, v in (counts or {}).items() if k != "frames")


def _seen(page: Optional[dict]) -> Optional[tuple]:
    """What decides whether a page changed: its title, tracks and labels (the rules used on it only explain a
    change, and a result made before the reader kept them has none)."""
    if page is None:
        return None
    return (page.get("title"), json.dumps(page.get("tracks"), sort_keys=True), tuple(page.get("labels", ())))


def _kinds(tracks: Dict[str, List[float]]) -> str:
    return "{" + ", ".join(f"{k or '?'} {v[0]}/{v[1]}" for k, v in tracks.items()) + "}"


def _place(row: Optional[list]) -> str:
    if row is None:
        return "-"
    placed, roads, map_name, page, missing = row
    return f"{placed}/{roads} on {str(map_name)[:12]} p{page}" + (f" missing {missing[:4]}" if missing else "")


def _totals(t: Dict[str, int]) -> str:
    return ", ".join(f"{k} {v:,}" for k, v in sorted(t.items())) or "-"


def _leg(v: Optional[list]) -> str:
    return "-" if v is None else f"{v[0]} x{v[1]}"


# --------------------------------------------------------------------------- the command line
def main(argv: Sequence[str]) -> int:
    ap = argparse.ArgumentParser(prog="trackmap_check", description=__doc__.split("\n\n")[0])
    ap.add_argument("action", choices=["check", "accept", "compare"])
    ap.add_argument("files", nargs="*", help="compare: the two results")
    ap.add_argument("--data", help="folder of the books, XMLs and VPTs (remembered)")
    ap.add_argument("--books", nargs="+")
    ap.add_argument("--xml", nargs="+")
    ap.add_argument("--vpt", nargs="+")
    ap.add_argument("--store", default=default_store(), help="where results are kept (outside the repository)")
    args = ap.parse_args(list(argv))
    try:
        store = outside_repo(args.store)
        os.makedirs(store, exist_ok=True)
        if args.action == "compare":
            if len(args.files) != 2:
                raise CheckError("compare needs two result files.")
            report = compare(load(args.files[0]), load(args.files[1]))
            print("\n".join(report) or "No change.")
            return 1 if report else 0
        if args.action == "accept":
            current = os.path.join(store, RESULT)
            if not os.path.isfile(current):
                raise CheckError("Nothing to accept: run a check first.")
            shutil.copyfile(current, os.path.join(store, BASELINE))
            print(f"The last check ({load(current).get('version')}) is now the result to compare with.")
            return 0
        result = measure(inputs_from(args, store))
        save(result, os.path.join(store, RESULT))
        base = os.path.join(store, BASELINE)
        if not os.path.isfile(base):
            shutil.copyfile(os.path.join(store, RESULT), base)
            print(f"First check: kept as the result to compare with ({base}).")
            return 0
        before = load(base)
        report = compare(before, result)
        print(f"Compared with {before.get('version')} (format {before.get('format')}, {before.get('made')}):")
        print("\n".join(report) or "No change.")
        if report:
            print("If every change is intended: python packaging/trackmap_check.py accept")
        return 1 if report else 0
    except CheckError as exc:
        print(exc, file=sys.stderr)
        return 2


if __name__ == "__main__":
    from heavylock import run_held
    sys.exit(run_held("track map check", "SUITE", lambda: main(sys.argv[1:])))
