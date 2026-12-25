"""Make the app's sample files and their expected results again (stage 2 of the plan to 5.0):

    python packaging/make_samples.py [--new-inputs]

The inputs are kept as shipped unless --new-inputs is given (made again, they differ in their stored times alone);
they are the packaged app's smoke inputs (packaging/smoke.py FIXTURES, made with the test modules' helpers:
made-up data only), and the runs are its smoke list, less the runs that must fail, the self-test and those that
save only into the app's data folder. Every run is made from the source with a data folder of its own, and each
output's fingerprint (rstools.outputread.fingerprint) becomes its expected result. Written to
rstools/checkpc/samples.json.zst and expected.json.zst; run it again when an output changes on purpose (the build's
`check-pc --samples-only` fails until it is)."""
from __future__ import annotations

import base64
import datetime
import os
import shutil
import sys
import tempfile
from typing import Any, Dict, List

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

SMOKE = "smoke"


def _swap(arg: str) -> str:
    """A smoke argument with the smoke folder written as {s}."""
    if arg == SMOKE:
        return "{s}"
    for sep in ("\\", "/"):
        if arg.startswith(SMOKE + sep):
            return "{s}\\" + arg[len(SMOKE) + 1:]
    return arg


def _out(path: str) -> str:
    return path[len(SMOKE) + 1:].replace("\\", "/")


# runs added to the smoke list after the berthing chart with every option was numbered (4.39.0): numbered after it,
# so every earlier sample keeps its number and two PCs' reports from different versions still compare. 5.0.52's runs
# go after those
AFTER_BIG_CHART = ("change-summary", "change-check", "crowding", "robustness", "late-running", "stretch-seats",
                   "crew-check", "cwn-check", "schedule-check")


def _phase_9(r) -> bool:
    """5.0.56's runs, numbered after all of those."""
    return r.args[0] in ("speed-restrictions", "signal-waits") or "--rework" in r.args


def sample_runs() -> List[Dict[str, Any]]:
    import smoke
    runs: List[Dict[str, Any]] = []
    later = []
    for r in smoke.RUNS:
        if r.args[0] in AFTER_BIG_CHART or "--station-checks" in r.args or _phase_9(r) or (
                r.args[0] == "stationbook" and "--earlier" in r.args):
            later.append(r)
            continue
        if r.fails or r.args[:1] == ["selftest"] or not r.outs:
            continue
        if not all(o.startswith(SMOKE + "\\") for o in r.outs):          # (saves into the data folder)
            continue
        if any(a.startswith(("dist\\", "dist/")) for a in [*r.args, *r.after]):      # (needs the data folder's lists)
            continue
        runs.append(_sample(r, len(runs) + 1))
    # the berthing chart with every option on (not in the smoke list): Excel's open time is taken from it (the
    # owner's question A2 at checkpoint 0)
    from rstools.checkpc.check import BIG_CHART, BIG_CHART_ARGS
    runs.append({"name": f"{len(runs) + 1:02d} {BIG_CHART}",
                 "args": ["berthing", "--xml", "{s}\\split.xml", *BIG_CHART_ARGS, "--out", "{s}", "--name", "every"],
                 "outs": ["every.xlsx"]})
    runs += [_sample(r, len(runs) + 1 + k) for k, r in enumerate(sorted(later, key=_phase_9))]
    return runs


def _sample(r, number: int) -> Dict[str, Any]:
    cmd = r.args[0] if not r.args[0].startswith("-") else "compare"
    name = r.args[r.args.index("--name") + 1] if "--name" in r.args else os.path.basename(r.outs[0])
    args = [a if k and r.args[k - 1] == "--name" else _swap(a) for k, a in enumerate(r.args)]
    return {"name": f"{number:02d} {cmd} {name}", "args": args, "outs": [_out(o) for o in r.outs]}


def main(argv: List[str]) -> int:
    import smoke
    fresh = "--new-inputs" in argv

    from cwn_compare import __version__
    from rstools.checkpc import samples as S
    data = tempfile.mkdtemp(prefix="tpt-samples-data-")
    work = tempfile.mkdtemp(prefix="tpt-samples-")
    os.environ["APPDATA"] = os.environ["LOCALAPPDATA"] = data
    try:
        if fresh or not os.path.isfile(S.SAMPLES):
            smoke.make_inputs()                               # (into the repository's smoke folder, ignored by git)
            folder = os.path.join(ROOT, SMOKE)
            inputs = {}
            for base, _dirs, names in os.walk(folder):
                for n in sorted(names):
                    path = os.path.join(base, n)
                    with open(path, "rb") as fh:
                        inputs[os.path.relpath(path, folder).replace("\\", "/")] = base64.b64encode(fh.read()).decode()
        else:
            # the inputs already shipped: made again, they would differ in their stored times alone
            inputs = S.load()["inputs"]
        runs = sample_runs()
        pack = {"format": S.FORMAT, "inputs": inputs, "runs": runs}
        S.unpack(pack, work)
        done = S.run_all(S.runs_of(pack), work, data, workers=8,
                         progress=lambda n, total, r: print(f"{n}/{total} {r.name}: exit {r.code}, {r.seconds} s",
                                                            flush=True),
                         command=[sys.executable, os.path.join(ROOT, "TrainPlanningTools.py")])
        bad = [r for r in done if r.code != 0 or not all(r.got.values())]
        for r in bad:
            print(f"Error: {r.name} exit {r.code}, missing {[o for o, fp in r.got.items() if not fp]}\n{r.log}")
        if bad:
            if not fresh:
                print("A run's inputs may be new in packaging/smoke.py: try again with --new-inputs.")
            return 1
        S.write_data(S.SAMPLES, pack)
        S.write_data(S.EXPECTED, {"format": S.FORMAT, "made_with": __version__,
                                  "made_on": datetime.date.today().isoformat(),
                                  "fingerprints": {r.name: r.got for r in done},
                                  "dates": {r.name: r.dates for r in done}, "loose": {r.name: r.loose for r in done}})
        size = sum(os.path.getsize(p) for p in (S.SAMPLES, S.EXPECTED))
        print(f"{len(inputs)} inputs, {len(runs)} runs, {sum(len(r.got) for r in done)} outputs: "
              f"{size / 1e6:.2f} MB in rstools/checkpc.")
        return 0
    finally:
        shutil.rmtree(work, ignore_errors=True)
        shutil.rmtree(data, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
