"""Check a change to Live's train and signal placing against recorded Live data before it is released (stage 1 of the
plan to 5.0): a day or two of the train describer's recordings and TRUST's kept reports are played again through the
app's own model, signalling and placing, and where every train and learned signal is put at fixed times is compared
with the last accepted result, so a change that moves a train or signal it was not meant to is seen.

    python packaging/live_check.py check --data "C:\\...\\Live recordings 10-11 Dec 2026"   (the folder is remembered)
    python packaging/live_check.py check [--day 2026-12-10] [--hours 6] [--every 15] [--no-lock]
    python packaging/live_check.py accept          the last check becomes the result to compare with
    python packaging/live_check.py show            the last check's differences in full

The folder holds `td-recordings` (Live's recordings, td-YYYY-MM-DD.txt.gz), TRUST's kept reports
(trust-YYYY-MM-DD.jsonl, plain or .gz), `smart.json.gz`, `corpus.json.gz`, and the learned signalling as it was:
`signalling-learned.json`, `signalling-shared.json.gz` and `signalling-tables`. It is only read. The replay runs in a
process of its own whose APPDATA and LOCALAPPDATA point at a temporary folder (the learned signalling is copied into
its Live data folder there, as Live reads it), never at the owner's data, with PYTHONHASHSEED fixed so two runs on the
same code give the same result. Results are kept outside the repository (default
%LOCALAPPDATA%\\TrainPlanningTools-checks\\live, or --store): they are made from real Live data, which never goes into
the repository (CLAUDE.md). The exit code is 0 when nothing changed, 1 when something did, 2 on an error.

What is played: the TD messages in the order Live heard them (the recordings' own order, a few seconds out of time
order at most), each through LiveState.take as the feed gives them (berth steps to the model, S-class to
sclass.Signalling, which goes on learning as Live does), with TRUST's kept reports merged in by their actual time as
train movement (0003) messages made from what was kept. Every minute of recorded time the model is tidied as the
window's minute does (take_movements), and every --every minutes (default 15) a sample is taken:
  * each train heard of (LiveState.now), placed on the railway with no plan (rstools.network.model.railway_only) by
    placing.Placing.spots twice: where last reported (Live's default: just before its berth's signal, else at its
    last timing point) and moved on between reports (Show > Move smoothly: along the run from the signal it last
    passed); kept by headcode, TRUST train ID and describer area (else region), with its place in metres (grid),
    how it was placed, and its area, berth and timing point;
  * each learned signal and occupied track circuit (Placing.marks, rstools.livefeed.onmap.network_signalling, with
    the berth steps heard): its place in metres and whether it is off (cleared) or occupied, and its plate.
A train or signal whose place differs by more than MOVED metres has moved; one whose place is the same but whose
berth, timing point, way of placing, aspect or plate differs has changed; and one in only one result has appeared
or vanished.

Not covered: placing along timetables (no day's timetable is played, so a train is never placed by its plan,
matched to one, or joined to an earlier record by its booked journey), and the trains' TRUST details that are not
kept (activations and their UIDs, cancellations, changes of origin, identity or location, next report and run
time, terminated, direction, line and off-route flags): TRUST here gives each train its train ID, lateness and last
timing point only. VSTP, TSR (tsr.json is not read: it changes only timetable running) and RTPPM are left out, as is
counting track sections from the recordings at start (the learned file already holds the counts), the window's
drawing (spacing, colours, cards) and the helper process (Apart: it runs the same Placing)."""
from __future__ import annotations

import argparse
import gzip
import heapq
import json
import math
import os
import shutil
import subprocess
import sys
import tempfile
import time
from typing import Any, Callable, Dict, Iterable, Iterator, List, Optional, Sequence, Tuple

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
RESULT = "current.json.gz"
ACCEPTED = "accepted.json.gz"
SETTINGS = "inputs.json"
FORMAT = 1
EVERY = 15                                  # minutes of recorded time between samples
MOVED = 5.0                                 # metres: a train or signal further than this from before has moved
SHOW = 12                                   # differences listed in full of each kind (show: all)
KINDS = ("moved", "changed", "appeared", "vanished")
LEARNED_FILES = ("signalling-learned.json", "signalling-shared.json.gz")
TABLES = "signalling-tables"
BATCH = 500                                 # messages given to the model at once (the feed sends lists too)

Item = Tuple[int, int, Dict[str, Any]]      # (time in ms, stream order, a feed message: TD or TRUST)


class CheckError(Exception):
    pass


# --------------------------------------------------------------------------- where results are kept
def default_store() -> str:
    base = os.environ.get("LOCALAPPDATA") or os.path.join(os.path.expanduser("~"), ".local", "share")
    return os.path.join(base, "TrainPlanningTools-checks", "live")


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
        json.dump(result, fh, sort_keys=True, separators=(",", ":"))
    os.replace(tmp, path)


def load(path: str) -> dict:
    with gzip.open(path, "rt", encoding="utf-8") as fh:
        return json.load(fh)


# --------------------------------------------------------------------------- the inputs
def find_inputs(data: str, day: str = "") -> Dict[str, Any]:
    """The recordings, kept TRUST reports, reference files and learned signalling in the folder (`day`: that day's
    recording and reports only)."""
    if not os.path.isdir(data):
        raise CheckError(f"Not a folder: {data}")
    td_dir = os.path.join(data, "td-recordings")
    td = sorted(os.path.join(td_dir, n) for n in (os.listdir(td_dir) if os.path.isdir(td_dir) else ())
                if n.startswith("td-") and n.endswith(".txt.gz") and (not day or n[3:13] == day))
    trust = sorted(os.path.join(data, n) for n in os.listdir(data)
                   if n.startswith("trust-") and n.endswith((".jsonl", ".jsonl.gz")) and (not day or n[6:16] == day))
    if not td:
        raise CheckError(f"No train describer recordings{' for ' + day if day else ''} in {td_dir}.")
    got: Dict[str, Any] = {"data": os.path.abspath(data), "td": td, "trust": trust}
    for key, name in (("smart", "smart.json.gz"), ("corpus", "corpus.json.gz")):
        path = os.path.join(data, name)
        got[key] = path if os.path.isfile(path) else ""
    if not got["smart"]:
        raise CheckError(f"No smart.json.gz in {data}: the berths cannot be placed without SMART.")
    return got


def inputs_from(data: Optional[str], store: str, day: str = "") -> Dict[str, Any]:
    remembered = os.path.join(store, SETTINGS)
    if not data:
        if not os.path.isfile(remembered):
            raise CheckError("Name the folder of Live recordings with --data the first time.")
        with open(remembered, encoding="utf-8") as fh:
            data = str(json.load(fh).get("data", ""))
    got = find_inputs(data, day)
    with open(remembered, "w", encoding="utf-8") as fh:
        json.dump({"data": got["data"]}, fh, indent=1)
    return got


# --------------------------------------------------------------------------- the messages, as the feed gives them
def td_messages(paths: Sequence[str]) -> Iterator[Item]:
    """The recordings' messages in the order Live heard them, each as the feed's TD message."""
    from rstools.livefeed import recording
    for n, (ms, area, kind, a, b, descr) in enumerate(recording.read(paths)):
        if kind in recording.C_KINDS:
            msg = {"time": str(ms), "area_id": area, "msg_type": kind, "from": a, "to": b, "descr": descr}
        elif kind in recording.S_KINDS:
            msg = {"time": str(ms), "area_id": area, "msg_type": kind, "address": a, "data": b}
        else:
            continue
        yield ms, n, {f"{kind}_MSG": msg}


def trust_item(m: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """A kept TRUST report (rstools.livefeed.model.Movement's fields) as the feed's train movement message (0003),
    or None for one that cannot be."""
    try:
        actual = int(m["actual"])
        train_id = str(m.get("train_id") or "")
    except (KeyError, TypeError, ValueError):
        return None
    if len(train_id) < 6:
        return None
    late = m.get("late")
    planned = m.get("planned")
    body = {"train_id": train_id, "loc_stanox": str(m.get("stanox") or ""),
            "actual_timestamp": str(actual * 1000),
            "planned_timestamp": str(int(planned) * 1000) if isinstance(planned, (int, float)) else "",
            "timetable_variation": str(abs(int(late))) if isinstance(late, (int, float)) else "",
            "variation_status": ("" if not isinstance(late, (int, float)) else "EARLY" if late < 0 else
                                 "ON TIME" if late == 0 else "LATE"),
            "platform": str(m.get("platform") or ""),
            "event_type": {"arrival": "ARRIVAL", "departure": "DEPARTURE"}.get(str(m.get("event")), "PASS")}
    return {"header": {"msg_type": "0003", "msg_queue_timestamp": str(actual * 1000)}, "body": body}


def trust_messages(paths: Sequence[str]) -> Iterator[Item]:
    """The kept TRUST reports in the order they were kept, each as the feed's movement message."""
    n = 0
    for path in paths:
        opener: Callable[..., Any] = gzip.open if path.endswith(".gz") else open
        with opener(path, "rt", encoding="utf-8", errors="replace") as fh:
            for line in fh:
                try:
                    item = trust_item(json.loads(line))
                except ValueError:
                    continue
                if item is not None:
                    n += 1
                    yield int(item["body"]["actual_timestamp"]), n, item


def merged(td: Iterable[Item], trust: Iterable[Item]) -> Iterator[Item]:
    """The two streams merged by time (each kept in its own order; a train describer message first at a tie)."""
    tagged_td = ((ms, 0, n, item) for ms, n, item in td)
    tagged_trust = ((ms, 1, n, item) for ms, n, item in trust)
    for ms, _src, n, item in heapq.merge(tagged_td, tagged_trust, key=lambda x: (x[0], x[1])):
        yield ms, n, item


# --------------------------------------------------------------------------- the replay
def sample_times(first: float, last: float, every: int) -> List[int]:
    """The sample times (seconds since 1970, on the minute boundaries of `every` minutes) after `first` up to
    `last`."""
    step = every * 60
    t = (int(first) // step + 1) * step
    out = []
    while t <= last:
        out.append(t)
        t += step
    return out


def stamp(t: float) -> str:
    return time.strftime("%Y-%m-%d %H:%MZ", time.gmtime(t))


def setup(inputs: Dict[str, Any]):
    """The model, its signalling as learned up to the recordings' copy, the railway and the placing: (live, net,
    placing). The learned files are copied into the (temporary) Live data folder first, as Live reads them."""
    from rstools.livefeed import model, sclass, shared
    from rstools.livefeed.placing import Placing
    from rstools.network.model import railway_only
    folder = model.store_dir()
    os.makedirs(folder, exist_ok=True)
    data = inputs.get("data", "")
    for name in LEARNED_FILES:
        src = os.path.join(data, name) if data else ""
        if src and os.path.isfile(src):
            shutil.copyfile(src, os.path.join(folder, name))
    tables = os.path.join(data, TABLES) if data else ""
    if tables and os.path.isdir(tables):
        shutil.copytree(tables, sclass.tables_dir(), dirs_exist_ok=True)
    ref = model.Reference.read(inputs.get("smart") or None, inputs.get("corpus") or None)
    ref.files = (inputs.get("smart") or None, inputs.get("corpus") or None)
    live = model.LiveState(ref)
    live.signalling = sclass.Signalling()
    live.signalling.adopt(sclass.load(), sclass.load_tables(), shared.load())
    return live, railway_only(), Placing()


def replay(inputs: Dict[str, Any], every: int = EVERY, hours: float = 0.0, log: Callable[[str], None] = print,
           td: Optional[Iterable[Item]] = None, trust: Optional[Iterable[Item]] = None) -> Dict[str, Any]:
    """The recordings played through the model, sampled every `every` minutes (for `hours` of recorded time from
    the first message, or all): the result to save (`td` and `trust` given in place of the files, for a test)."""
    live, net, placing = setup(inputs)
    clock = [0.0]
    live.clock = lambda: clock[0]
    live.signalling.clock = lambda: clock[0]
    stream = merged(td if td is not None else td_messages(inputs["td"]),
                    trust if trust is not None else trust_messages(inputs.get("trust", [])))
    samples: Dict[str, Any] = {}
    counts = {"td": 0, "trust": 0}
    batch: List[Dict[str, Any]] = []
    batch_sec = None
    first: Optional[float] = None
    next_sample = next_minute = 0.0
    end = math.inf
    step = every * 60

    def flush() -> None:
        if batch:
            live.take("REPLAY", json.dumps(batch).encode("utf-8"))
            batch.clear()
    for ms, _n, item in stream:
        when = ms / 1000.0
        if first is None:
            first = when
            clock[0] = when
            next_sample = (int(when) // step + 1) * step
            next_minute = (int(when) // 60 + 1) * 60
            end = when + hours * 3600 if hours > 0 else math.inf
        if when > end:
            break
        if int(when) != batch_sec or len(batch) >= BATCH:
            flush()
            batch_sec = int(when)
        while when >= next_minute or when >= next_sample:
            flush()
            if next_sample <= next_minute:
                clock[0] = max(clock[0], next_sample)
                samples[stamp(next_sample)] = sample(live, net, placing, next_sample)
                got = samples[stamp(next_sample)]
                log(f"{stamp(next_sample)}: {len(got['trains'])} trains, {len(got['signals'])} signals")
                next_sample += step
            else:
                clock[0] = max(clock[0], next_minute)
                live.take_movements()               # (the window's minute: the model tidied as at that time)
                next_minute += 60
        clock[0] = max(clock[0], when)
        counts["trust" if "header" in item else "td"] += 1
        batch.append(item)
    flush()
    return {"format": FORMAT, "every": every, "hours": hours, "moved_m": MOVED, "samples": samples, "counts": counts,
            "inputs": {k: ([os.path.basename(p) for p in v] if isinstance(v, list) else os.path.basename(str(v)))
                       for k, v in inputs.items() if k != "data"}}


def _grid(net, x: float, y: float) -> List[int]:
    """A network point as metres east and north (whole metres): the same whatever the network's origin."""
    from rstools.network.model import UNIT
    return [round(x * UNIT), round(net.north - y * UNIT)]


def sample(live, net, placing, at: float) -> Dict[str, Any]:
    """Every train heard of and every learned signal at `at`, placed as the window would place them."""
    trains = live.now(at)
    t = at % 86400                                  # (the map's clock: only the plan's trains use it; none here)
    reported = {id(s.train): s for s in placing.spots(net, trains, t, {}, live.ref, set(), now=at, smooth=False)}
    between = {id(s.train): s for s in placing.spots(net, trains, t, {}, live.ref, set(), now=at, smooth=True)}
    out_trains: Dict[str, list] = {}
    for tr in sorted(trains, key=lambda tr: (tr.headcode, tr.train_id, tr.area, tr.berth, tr.tiploc, tr.key)):
        key = f"{tr.headcode} {tr.train_id or '-'} {tr.area or 'r' + (tr.region or '-')}"
        if key in out_trains:
            n = 2
            while f"{key} #{n}" in out_trains:
                n += 1
            key = f"{key} #{n}"
        a, b = reported.get(id(tr)), between.get(id(tr))
        out_trains[key] = [_grid(net, a.x, a.y) if a else None, a.how if a else "",
                           _grid(net, b.x, b.y) if b else None, b.how if b else "",
                           tr.area, tr.berth, tr.tiploc]
    sig = live.signalling
    sig._sections = None                            # (worked out afresh, never by this PC's clock: the same each run)
    states = sig.known()
    marks = placing.marks(net, states, live.ref, set(), True, True, links=sig.berth_steps()) if states else []
    out_signals: Dict[str, list] = {}
    for m in marks:
        key = f"{m.kind} {m.area} {m.berth}"
        out_signals[key] = [_grid(net, m.x, m.y), bool(m.off), m.plate]
    return {"trains": out_trains, "signals": out_signals}


# --------------------------------------------------------------------------- comparing two results
def _far(a: Optional[list], b: Optional[list]) -> bool:
    if a is None or b is None:
        return a is not b
    return math.dist(a, b) > MOVED


def train_change(a: Optional[list], b: Optional[list]) -> str:
    """How a train differs from one result to the other: '' (not), or one of KINDS."""
    if a is None or b is None:
        return "" if a is b else "appeared" if a is None else "vanished"
    if _far(a[0], b[0]) or _far(a[2], b[2]):
        return "moved"
    return "changed" if a[1:2] + a[3:] != b[1:2] + b[3:] else ""


def signal_change(a: Optional[list], b: Optional[list]) -> str:
    if a is None or b is None:
        return "" if a is b else "appeared" if a is None else "vanished"
    if _far(a[0], b[0]):
        return "moved"
    return "changed" if a[1:] != b[1:] else ""


def compare(old: dict, new: dict) -> Dict[str, Any]:
    """The differences from `old` to `new`: the samples in only one, and for trains and signals, by kind, every
    (sample, key, before, after), in sample and key order."""
    so, sn = old.get("samples", {}), new.get("samples", {})
    out: Dict[str, Any] = {"only_old": sorted(set(so) - set(sn)), "only_new": sorted(set(sn) - set(so)),
                           "trains": {k: [] for k in KINDS}, "signals": {k: [] for k in KINDS}}
    for when in sorted(set(so) & set(sn)):
        for what, judge in (("trains", train_change), ("signals", signal_change)):
            a, b = so[when].get(what, {}), sn[when].get(what, {})
            for key in sorted(set(a) | set(b)):
                kind = judge(a.get(key), b.get(key))
                if kind:
                    out[what][kind].append([when, key, a.get(key), b.get(key)])
    return out


def differs(diff: Dict[str, Any]) -> bool:
    return bool(diff["only_old"] or diff["only_new"] or
                any(diff[w][k] for w in ("trains", "signals") for k in KINDS))


def _where(v: Optional[list], train: bool) -> str:
    if v is None:
        return "-"
    if train:
        at = f"{v[0][0]},{v[0][1]} ({v[1]})" if v[0] else "not placed"
        run = f"{v[2][0]},{v[2][1]} ({v[3]})" if v[2] else "not placed"
        return f"{at}, between reports {run}; {v[4] or '-'} {v[5] or '-'} {v[6] or '-'}"
    return f"{v[0][0]},{v[0][1]} {'off' if v[1] else 'on'}" + (f" {v[2]}" if v[2] else "")


def _metres(a: Optional[list], b: Optional[list], train: bool) -> str:
    if a is None or b is None:
        return ""
    pairs = [(a[0], b[0]), (a[2], b[2])] if train else [(a[0], b[0])]
    far = [math.dist(p, q) for p, q in pairs if p and q]
    return f" [{max(far):,.0f} m]" if far else ""


def report(diff: Dict[str, Any], full: bool = False) -> List[str]:
    """The differences in words ([] when there are none): totals, the samples they are in, and the first SHOW of
    each kind (every one when `full`)."""
    if not differs(diff):
        return []
    out: List[str] = []
    if diff["only_old"] or diff["only_new"]:
        out.append(f"Samples only in the accepted result: {len(diff['only_old'])}; only in this check: "
                   f"{len(diff['only_new'])} (a different --day, --hours or --every compares only the samples in "
                   "both)")
    for what in ("trains", "signals"):
        got = diff[what]
        if any(got[k] for k in KINDS):
            out.append(f"{what.capitalize()}: " + ", ".join(f"{len(got[k]):,} {k}" for k in KINDS))
    per: Dict[str, Dict[str, int]] = {}
    for what in ("trains", "signals"):
        for k in KINDS:
            for when, *_rest in diff[what][k]:
                c = per.setdefault(when, {})
                c[what] = c.get(what, 0) + 1
    if per:
        out.append(f"In {len(per)} samples:")
        rows = sorted(per.items())
        for when, c in rows if full else rows[:SHOW]:
            out.append(f"   {when}: {c.get('trains', 0):,} trains, {c.get('signals', 0):,} signals")
        if not full and len(rows) > SHOW:
            out.append(f"   ... and {len(rows) - SHOW} more samples")
    for what in ("trains", "signals"):
        train = what == "trains"
        for k in KINDS:
            rows = diff[what][k]
            if not rows:
                continue
            out.append(f"{what.capitalize()} {k} ({len(rows):,}):")
            for when, key, a, b in rows if full else rows[:SHOW]:
                out.append(f"   {when} {key}: {_where(a, train)} -> {_where(b, train)}{_metres(a, b, train)}")
            if not full and len(rows) > SHOW:
                out.append(f"   ... and {len(rows) - SHOW:,} more (show lists them all)")
    return out


def summary(result: dict) -> List[str]:
    """What a result holds, in a few lines (the same for the same result, whatever order it was made in)."""
    samples = result.get("samples", {})
    if not samples:
        return ["No samples (the recording is shorter than one --every)."]
    trains = [len(s.get("trains", {})) for s in samples.values()]
    placed = [sum(1 for v in s.get("trains", {}).values() if v[0]) for s in samples.values()]
    signals = [len(s.get("signals", {})) for s in samples.values()]
    off = [sum(1 for v in s.get("signals", {}).values() if v[1]) for s in samples.values()]
    counts = result.get("counts", {})
    first, last = min(samples), max(samples)
    return [f"{len(samples)} samples every {result.get('every')} minutes, {first} to {last}, from "
            f"{counts.get('td', 0):,} train describer messages and {counts.get('trust', 0):,} TRUST reports",
            f"Trains heard of: {sum(trains):,} over the samples (most {max(trains):,}); placed where last reported: "
            f"{sum(placed):,}",
            f"Signals and track circuits placed: {sum(signals):,} over the samples (most {max(signals):,}); off or "
            f"occupied: {sum(off):,}"]


# --------------------------------------------------------------------------- the run (in a process of its own)
def run_replay(inputs: Dict[str, Any], out: str, every: int, hours: float) -> None:
    """The replay in this process: called with APPDATA and LOCALAPPDATA already pointing at a temporary folder."""
    sys.path.insert(0, ROOT)
    from rstools.livefeed import model
    work = os.environ.get("LOCALAPPDATA", "")
    if not work or os.path.commonpath([os.path.normcase(os.path.abspath(model.store_dir())),
                                       os.path.normcase(os.path.abspath(work))]) != os.path.normcase(
                                           os.path.abspath(work)):
        raise CheckError("The replay's data folder is not the temporary one: refused.")
    from cwn_compare import __version__
    t0 = time.monotonic()
    result = replay(inputs, every, hours, log=lambda s: print(s, flush=True))
    result["version"] = __version__
    result["made"] = time.strftime("%Y-%m-%d %H:%M")
    result["secs"] = round(time.monotonic() - t0)
    save(result, out)


def measure(inputs: Dict[str, Any], out: str, every: int, hours: float) -> None:
    """The replay in a process of its own (its data folder a temporary one, hashing fixed, below normal priority)."""
    work = tempfile.mkdtemp(prefix="live-check-")
    try:
        env = dict(os.environ, LOCALAPPDATA=work, APPDATA=work, PYTHONHASHSEED="0", PYTHONIOENCODING="utf-8")
        spec = os.path.join(work, "inputs.json")
        with open(spec, "w", encoding="utf-8") as fh:
            json.dump(inputs, fh)
        flags = 0x4000 if sys.platform == "win32" else 0        # BELOW_NORMAL_PRIORITY_CLASS
        got = subprocess.run([sys.executable, os.path.abspath(__file__), "_replay", "--spec", spec, "--out", out,
                              "--every", str(every), "--hours", str(hours)], env=env, cwd=ROOT,
                             creationflags=flags)
        if got.returncode != 0:
            raise CheckError(f"The replay failed (exit code {got.returncode}).")
    finally:
        shutil.rmtree(work, ignore_errors=True)


# --------------------------------------------------------------------------- the command line
def main(argv: Optional[Sequence[str]] = None) -> int:
    ap = argparse.ArgumentParser(prog="live_check", description=(__doc__ or "").split("\n\n")[0])
    ap.add_argument("action", choices=["check", "accept", "show", "_replay"])
    ap.add_argument("--data", help="the folder of Live recordings (remembered)")
    ap.add_argument("--day", default="", help="that day's recording only (YYYY-MM-DD)")
    ap.add_argument("--hours", type=float, default=0.0, help="this many hours of recorded time only")
    ap.add_argument("--every", type=int, default=EVERY, help=f"minutes between samples (default {EVERY})")
    ap.add_argument("--store", default=None, help="where results are kept (outside the repository)")
    ap.add_argument("--no-lock", action="store_true", help="for a short run: skip the heavy run lock")
    ap.add_argument("--spec", help=argparse.SUPPRESS)
    ap.add_argument("--out", help=argparse.SUPPRESS)
    a = ap.parse_args(argv)
    try:
        if a.action == "_replay":
            with open(a.spec, encoding="utf-8") as fh:
                run_replay(json.load(fh), a.out, a.every, a.hours)
            return 0
        store = outside_repo(a.store or default_store())
        os.makedirs(store, exist_ok=True)
        current, accepted = os.path.join(store, RESULT), os.path.join(store, ACCEPTED)
        if a.action == "accept":
            if not os.path.isfile(current):
                raise CheckError("Nothing to accept: run a check first.")
            shutil.copyfile(current, accepted)
            print(f"The last check ({load(current).get('version')}) is now the result to compare with.")
            return 0
        if a.action == "show":
            if not (os.path.isfile(current) and os.path.isfile(accepted)):
                raise CheckError("Needs a check and an accepted result.")
            print("\n".join(report(compare(load(accepted), load(current)), full=True) or ["No differences."]))
            return 0
        if a.every < 1:
            raise CheckError("--every is in minutes, at least 1.")
        inputs = inputs_from(a.data, store, a.day)
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        from heavylock import HeavyRun
        lock = None if a.no_lock else HeavyRun("Live placing check", "SUITE")
        if lock is not None:
            lock.take()
        try:
            t0 = time.monotonic()
            measure(inputs, current + ".new", a.every, a.hours)
            os.replace(current + ".new", current)
        finally:
            if lock is not None:
                lock.release()
            if os.path.exists(current + ".new"):
                os.remove(current + ".new")
        result = load(current)
        print(f"Replayed in {time.monotonic() - t0:.0f} s:")
        print("\n".join(summary(result)))
        if not os.path.isfile(accepted):
            print("No accepted result yet: if these placings are right, run accept.")
            return 0
        before = load(accepted)
        diff = compare(before, result)
        print(f"Compared with {before.get('version')} ({before.get('made')}):")
        print("\n".join(report(diff) or ["No differences from the accepted result."]))
        if differs(diff):
            print("If every difference is intended: python packaging/live_check.py accept")
        return 1 if differs(diff) else 0
    except CheckError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
