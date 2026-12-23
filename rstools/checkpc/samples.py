"""The sample files built into the app, and each tool's expected result on them (stage 2 of the plan to 5.0).

`samples.json.zst` holds a small made-up set of inputs (an Attune XML, CWNs, TRENT prints, a train list, track map
pages, a loadings file, crew prints and a compendium, timetables with date splits, a week with weekday diagrams that
could merge, made-up HSP answers and Live records...) and the runs of the app's command line that use them: the
packaged app's own smoke list (`packaging/smoke.py`), so every tool and major mode is in it. `expected.json.zst` holds
each run's outputs as fingerprints of what they hold (`rstools.outputread.fingerprint`: cells, words and pages, with
today's date, the version and the work folder masked). Both are made with `python packaging/make_samples.py`, which
must be run again when an output changes on purpose (the build fails until it is: `check-pc --samples-only`).

*Help > Check this PC...* and `check-pc` unpack the inputs into a temporary folder, run every run with a data
folder of their own (TPT_DATA_DIR: never the planner's settings) and compare each output's fingerprint with the
expected one. Nothing here is real data."""
from __future__ import annotations

import base64
import datetime
import json
import os
import shutil
import subprocess
import sys
import threading
import time
from concurrent.futures import FIRST_COMPLETED, Future, ThreadPoolExecutor, wait
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional, Sequence

HERE = os.path.dirname(os.path.abspath(__file__))
SAMPLES = os.path.join(HERE, "samples.json.zst")
EXPECTED = os.path.join(HERE, "expected.json.zst")
FOLDER = "{s}"                           # where a run's arguments name the samples folder
TIMEOUT = 300                            # seconds one run may take
FORMAT = 1


@dataclass
class SampleRun:
    name: str                            # e.g. '03 statspack units'
    args: List[str]                      # the command line's arguments, {s} for the samples folder
    outs: List[str]                      # files it saves, relative to the samples folder
    needs: List[int] = field(default_factory=list)       # earlier runs whose files it reads (worked out)


@dataclass
class RunResult:
    name: str
    code: int
    seconds: float
    got: Dict[str, str]                  # output -> fingerprint ('' when it was not saved)
    log: str = ""
    dates: Dict[str, List[str]] = field(default_factory=dict)    # output -> the dates written in it (ISO)
    loose: Dict[str, str] = field(default_factory=dict)          # output -> fingerprint with those dates masked


def _read(path: str) -> Dict[str, Any]:
    from rstools import zfile
    with zfile.open_read(path) as fh:
        return json.loads(fh.read().decode("utf-8"))


def write_data(path: str, data: Dict[str, Any]) -> None:
    """A .json.zst file as the shipped ones are written (packaging/make_samples.py)."""
    from rstools import zfile
    raw = json.dumps(data, sort_keys=True, ensure_ascii=True, separators=(",", ":")).encode("ascii")
    with open(path, "wb") as fh, zfile.open_write(fh) as z:
        z.write(raw)


def load() -> Dict[str, Any]:
    """{'inputs': {path: base64}, 'runs': [...]}."""
    return _read(SAMPLES)


def expected_data() -> Dict[str, Any]:
    """The whole expected file: 'fingerprints', and (since stage 13) 'made_on', the day they were made, 'dates', the
    dates each output holds, and 'loose', each output's fingerprint with those dates masked as today is."""
    return _read(EXPECTED)


def runs_of(data: Dict[str, Any]) -> List[SampleRun]:
    return order([SampleRun(r["name"], list(r["args"]), list(r["outs"])) for r in data["runs"]])


def unpack(data: Dict[str, Any], folder: str) -> int:
    """The sample inputs written into `folder`; how many."""
    for rel, b64 in data["inputs"].items():
        path = os.path.join(folder, *rel.split("/"))
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as fh:
            fh.write(base64.b64decode(b64))
    return len(data["inputs"])


def _norm(path: str) -> str:
    return os.path.normcase(os.path.normpath(path))


def order(runs: Sequence[SampleRun]) -> List[SampleRun]:
    """Each run with the earlier runs it waits for: the first run, those whose files it reads, and one saving under
    the same name in the same folder (as packaging/smoke.py orders the same list)."""
    made: Dict[str, int] = {}
    named: Dict[tuple, int] = {}
    out = []
    for k, run in enumerate(runs):
        needs = {0} if k else set()                  # (the first run makes the data folder)
        needs |= {made[_norm(a)] for a in run.args if _norm(a) in made}
        if "--name" in run.args and "--out" in run.args:
            spot = (_norm(run.args[run.args.index("--out") + 1]), run.args[run.args.index("--name") + 1])
            if spot in named:
                needs.add(named[spot])
            named[spot] = k
        out.append(SampleRun(run.name, run.args, run.outs, sorted(needs)))
        for o in run.outs:
            made[_norm(os.path.join(FOLDER, o))] = k
    return out


def app_command() -> List[str]:
    """How to start this app's command line: the exe itself when packaged, else Python and TrainPlanningTools.py."""
    if getattr(sys, "frozen", False):
        return [sys.executable]
    return [sys.executable, os.path.join(os.path.dirname(os.path.dirname(HERE)), "TrainPlanningTools.py")]


def expand(args: Sequence[str], folder: str) -> List[str]:
    return [a.replace(FOLDER, folder) for a in args]


def run_one(run: SampleRun, folder: str, data: str, mask, command: Optional[List[str]] = None,
            dated: Optional[Callable[[str, List[str]], Optional[Any]]] = None) -> RunResult:
    """One run and its outputs' fingerprints. `dated(output, its dates)`: the loose mask for it, or None for no loose
    fingerprint (run_all's)."""
    from rstools.branding import DATA_DIR_ENV
    from rstools.outputread import dates_in, fingerprint, read_output
    env = dict(os.environ, **{DATA_DIR_ENV: data, "APPDATA": data, "LOCALAPPDATA": data})
    flags = (0x4000 | 0x08000000) if os.name == "nt" else 0      # below-normal priority, no console window
    start = time.monotonic()
    try:
        p = subprocess.run((command or app_command()) + expand(run.args, folder), cwd=folder, env=env,
                           capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=TIMEOUT,
                           creationflags=flags, stdin=subprocess.DEVNULL, check=False)
        code, log = p.returncode, (p.stdout + p.stderr)[-2000:]
    except subprocess.TimeoutExpired:
        code, log = -1, f"stopped after {TIMEOUT} s"
    got, dates, loose = {}, {}, {}
    for o in run.outs:
        path = os.path.join(folder, *o.split("/"))
        got[o] = fingerprint(path, mask) if os.path.isfile(path) else ""
        if dated is not None and got[o]:
            dates[o] = sorted(d.isoformat() for d in dates_in(read_output(path, lambda text: text)))
            loose_mask = dated(o, dates[o])
            if loose_mask is not None:
                loose[o] = fingerprint(path, loose_mask)
    return RunResult(run.name, code, round(time.monotonic() - start, 1), got, log, dates, loose)


def masker_for(folder: str, also: Sequence[datetime.date] = ()):
    from cwn_compare import __version__
    from rstools.outputread import masker
    return masker(datetime.date.today(), __version__, folder, also)


def _day(iso: Any) -> Optional[datetime.date]:
    try:
        return datetime.date.fromisoformat(str(iso))
    except ValueError:
        return None


def _dated(folder: str, want: Optional[Dict[str, Any]]):
    """The masks for run_one: (today's, made on another day: that day too, as the expected results have it masked;
    and the loose mask for each run's output (each run's own, `for_run(name)`). Making the expected results (`want`
    None): every output's own dates. Checking: only on a day that is one of an output's dates, those dates."""
    today = datetime.date.today()
    made = _day((want or {}).get("made_on"))
    extra = [made] if made and made != today else []
    mask = masker_for(folder, extra)

    def for_run(name: str):
        kept = ((want or {}).get("dates") or {}).get(name) or {}

        def dated(output: str, found: List[str]):
            if want is None:
                return masker_for(folder, [d for d in map(_day, found) if d])
            days = [d for d in map(_day, kept.get(output, [])) if d]
            return masker_for(folder, days + extra) if today in days else None
        return dated
    return mask, for_run


def run_all(runs: Sequence[SampleRun], folder: str, data: str, workers: int = 4,
            progress: Callable[[int, int, RunResult], None] = lambda done, total, r: None,
            stop: Optional[threading.Event] = None, command: Optional[List[str]] = None,
            want: Optional[Dict[str, Any]] = None) -> List[RunResult]:
    """Every run, side by side where they do not depend on each other (`workers` at once), in a folder holding the
    inputs; a run whose earlier run failed still runs (and most likely fails too). Stop (`stop` set) lets the runs
    already started finish and starts no more. `want`: the expected results (expected_data) when checking, None
    when making them (each output's dates and loose fingerprint are then kept)."""
    mask, for_run = _dated(folder, want)
    results: Dict[int, RunResult] = {}

    def one(k: int) -> RunResult:
        # each run after the first gets its own copy of the data folder the first run made: runs side by side in
        # one data folder changed what each other read (the unit report came out two ways)
        own = data
        if k:
            own = os.path.join(data, f"run-{k}")
            shutil.copytree(os.path.join(data, "first"), own, dirs_exist_ok=True)
        else:
            own = os.path.join(data, "first")
            os.makedirs(own, exist_ok=True)
        return run_one(runs[k], folder, own, mask, command, for_run(runs[k].name))
    started: Dict[Future, int] = {}
    pending = list(range(len(runs)))
    with ThreadPoolExecutor(max_workers=max(1, workers)) as pool:
        while pending or started:
            if not (stop is not None and stop.is_set()):
                for k in [k for k in pending if all(n in results for n in runs[k].needs)]:
                    pending.remove(k)
                    started[pool.submit(one, k)] = k
            elif not started:
                break
            if not started:
                break
            done, _ = wait(list(started), return_when=FIRST_COMPLETED)
            for f in done:
                k = started.pop(f)
                results[k] = f.result()
                progress(len(results), len(runs), results[k])
    return [results[k] for k in sorted(results)]


def verdicts(results: Sequence[RunResult], want: Dict[str, Dict[str, str]],
             loose: Optional[Dict[str, Dict[str, str]]] = None) -> List[Dict[str, Any]]:
    """Each run's verdict: 'same' (every output as expected), 'different' (a fingerprint differs: the outputs it
    lists), 'missing' (an output not saved), 'failed' (the run's exit code was not 0) or 'not expected' (a run the
    expected list does not have). On a day that is one of an output's own dates (17/12/2026 is a count date of the
    crowding sample), its loose fingerprint, those dates masked, is compared in its place (`loose`)."""
    loose = loose or {}
    out = []
    for r in results:
        exp = want.get(r.name)
        which: List[str] = []
        if r.code != 0:
            state = "failed"
        elif exp is None:
            state = "not expected"
        elif any(not fp for fp in r.got.values()):
            state, which = "missing", sorted(o for o, fp in r.got.items() if not fp)
        else:
            which = sorted(o for o in set(exp) | set(r.got) if exp.get(o) != r.got.get(o)
                           and not (r.loose.get(o) and r.loose.get(o) == loose.get(r.name, {}).get(o)))
            state = "different" if which else "same"
        out.append({"name": r.name, "state": state, "outputs": which, "seconds": r.seconds, "code": r.code})
    return out
