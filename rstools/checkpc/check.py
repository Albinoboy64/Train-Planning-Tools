"""*Help > Check this PC...* and `check-pc` (stage 2 of the plan to 5.0): the app checks itself on a PC Claude cannot
reach, such as a planner's work PC, and writes one dated report with no user name, PC name or file path in it, to
send home by email or OneDrive after each release.

In order: the sample files built into the app run through every tool and each output is compared with its expected
result (samples.py); each workbook made is opened in Excel and each Word file in Word, through Office's own
automation (excel.py), the berthing chart with every option on timed (the owner's question A2); another copy of the
app is started and timed to its window; a save to the output folder is timed; the addresses the app uses are tried
through this PC's network; and the error log is summed up by kind. The window adds the map's frame rate, measured
on this screen (tpt_qt/checkpc.py).

Optionally the same tools run on the planner's own files (an Attune XML, its VPT, a TRENT print, two CWNs): the
report then gives only pass or fail, counts, timings and a fingerprint of each output, which `check-pc --compare`
sets against the same files run at home. The report holds no file names and no content."""
from __future__ import annotations

import datetime
import os
import re
import shutil
import tempfile
import threading
import time
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

from rstools.checkpc import samples as S

TITLE = "Train Planning Tools – PC check"
BIG_CHART = "berthing every option"            # the sample run whose chart Excel's open time is taken from

# the planner's own files the check can also run (each optional)
ROLES: Dict[str, str] = {
    "xml": "Attune XML (a whole week)",
    "vpt": "VPT of the same plan",
    "trent": "TRENT VehicleLayout29 print of the same plan",
    "cwn_a": "CWN",
    "cwn_b": "CWN of another round or day",
}

# (name, roles needed, roles used if given, arguments): {role} is that file, {out} the run's folder
REAL_RUNS: Tuple[Tuple[str, Tuple[str, ...], Tuple[str, ...], List[str]], ...] = (
    ("merge check", ("xml",), ("vpt",), ["merge-check", "{xml}", "--vpt", "{vpt}"]),
    ("stats pack", ("xml",), ("trent",), ["statspack", "--xml", "{xml}", "--trent", "{trent}"]),
    (BIG_CHART, ("xml",), (), ["berthing", "--xml", "{xml}", "--counts", "--next-day", "berths", "--split-dates",
                               "--mark-activities", "--mark-splits", "--cell-notes", "units", "acts", "trains",
                               "--calendar"]),
    ("CWN comparison", ("cwn_a", "cwn_b"), (), ["--original", "{cwn_a}", "--updated", "{cwn_b}"]),
)
# the same options as a sample run (packaging/make_samples.py adds it to the smoke list)
BIG_CHART_ARGS = REAL_RUNS[2][3][3:]


@dataclass
class Options:
    samples: bool = True
    office: bool = True
    start: bool = True
    network: bool = True
    real: Dict[str, str] = field(default_factory=dict)      # role -> file
    output_folder: str = ""                                  # where saving is timed ('' = Downloads)
    workers: int = 4


@dataclass
class Outcome:
    when: str = ""
    version: str = ""
    facts: List[Tuple[str, str]] = field(default_factory=list)
    samples: List[Dict[str, Any]] = field(default_factory=list)
    samples_seconds: float = 0.0
    sample_prints: Dict[str, Dict[str, str]] = field(default_factory=dict)
    office_env: Any = None
    opened: List[Tuple[str, Any]] = field(default_factory=list)          # (which output, OpenResult)
    big_chart: Any = None                                                  # OpenResult of the every-option chart
    real: List[Dict[str, Any]] = field(default_factory=list)
    start_seconds: Optional[float] = None
    save_seconds: Optional[float] = None
    reach: List[Any] = field(default_factory=list)
    errors: List[Tuple[str, int, str, bool]] = field(default_factory=list)
    map_text: str = ""
    stopped: bool = False


def _expand_real(args: Sequence[str], real: Dict[str, str], used: Sequence[str]) -> List[str]:
    """A real run's arguments with its files put in, leaving out an optional file's flag when it is not given."""
    out: List[str] = []
    skip = False
    for k, a in enumerate(args):
        if skip:
            skip = False
            continue
        role = a[1:-1] if a.startswith("{") and a.endswith("}") else ""
        nxt = args[k + 1] if k + 1 < len(args) else ""
        nrole = nxt[1:-1] if nxt.startswith("{") and nxt.endswith("}") else ""
        if a.startswith("--") and nrole in used and not real.get(nrole):
            skip = True
            continue
        out.append(real[role] if role else a)
    return out


def _real_mask(folder: str, real: Dict[str, str]):
    """Today, the version and the work folder masked as for the samples, and the planner's file names too (an output
    names the files it was made from; the same files named otherwise at home give the same fingerprint)."""
    base = S.masker_for(folder)
    names = sorted({x for p in real.values() if p for x in (p, os.path.dirname(p), os.path.basename(p),
                                                            os.path.splitext(os.path.basename(p))[0])
                    if len(x) > 2}, key=len, reverse=True)

    from rstools.outputread import squeeze

    def mask(text: str) -> str:
        for n in names:
            text = text.replace(n, "<input>")
        return base(text)

    snames = sorted({squeeze(n) for n in names}, key=len, reverse=True)

    def squeezed(text: str) -> str:            # (for a PDF's text: outputread.fingerprint)
        for n in snames:
            text = text.replace(n, "<input>")
        return base.squeezed(text)
    mask.squeezed = squeezed                    # type: ignore[attr-defined]
    return mask


def run_real(real: Dict[str, str], work: str, data: str, say: Callable[[str], None],
             stop: Optional[threading.Event]) -> List[Dict[str, Any]]:
    """The real runs whose files are given: each one's pass or fail, time, outputs and their fingerprints."""
    import subprocess

    from rstools.branding import DATA_DIR_ENV
    from rstools.outputread import fingerprint
    done = []
    mask = _real_mask(work, real)
    for name, needs, used, args in REAL_RUNS:
        if stop is not None and stop.is_set():
            break
        if not all(real.get(r) for r in needs):
            continue
        out = os.path.join(work, re.sub(r"\W+", "_", name))
        os.makedirs(out, exist_ok=True)
        say(f"Your files: {name}...")
        argv = S.app_command() + _expand_real(args, real, used) + ["--out", out, "--name", "check"]
        env = dict(os.environ, **{DATA_DIR_ENV: data, "APPDATA": data, "LOCALAPPDATA": data})
        start = time.monotonic()
        try:
            p = subprocess.run(argv, cwd=out, env=env, capture_output=True, text=True, encoding="utf-8",
                               errors="replace", timeout=1800, creationflags=(0x4000 | 0x08000000) if os.name == "nt"
                               else 0, stdin=subprocess.DEVNULL, check=False)
            code = p.returncode
        except subprocess.TimeoutExpired:
            code = -1
        files = sorted(os.path.join(b, n) for b, _d, ns in os.walk(out) for n in ns)
        prints = {f"{name}/{os.path.splitext(f)[1].lstrip('.') or 'file'} {k + 1}": fingerprint(f, mask)
                  for k, f in enumerate(files)}
        done.append({"name": name, "code": code, "seconds": round(time.monotonic() - start, 1),
                     "files": files, "prints": prints,
                     "megabytes": round(sum(os.path.getsize(f) for f in files) / 1e6, 2)})
    return done


def run(opts: Options, say: Callable[[str], None] = lambda text: None,
        stop: Optional[threading.Event] = None) -> Outcome:
    """The whole check (the map's frame rate apart: the window measures that)."""
    from cwn_compare import __version__
    from rstools.checkpc import excel, probe
    from rstools.fsutil import output_folder
    res = Outcome(when=datetime.datetime.now().strftime("%d/%m/%Y %H:%M"), version=__version__,
                  facts=probe.pc_facts())
    work = tempfile.mkdtemp(prefix="tpt-pc-check-")
    data = tempfile.mkdtemp(prefix="tpt-pc-check-data-")

    def stopped() -> bool:
        res.stopped = bool(stop is not None and stop.is_set())
        return res.stopped
    try:
        to_open: List[Tuple[str, str]] = []
        if opts.samples:
            say("Running the sample files through every tool...")
            pack = S.load()
            S.unpack(pack, work)
            runs = S.runs_of(pack)
            start = time.monotonic()
            want = S.expected_data()
            results = S.run_all(runs, work, data, opts.workers,
                                lambda n, total, r: say(f"Sample files: {n} of {total} runs"), stop, want=want)
            res.samples_seconds = round(time.monotonic() - start, 1)
            res.samples = S.verdicts(results, want["fingerprints"], want.get("loose"))
            res.sample_prints = {r.name: r.got for r in results}
            for r in runs:
                for o in r.outs:
                    if o.lower().endswith((".xlsx", ".xlsm", ".docx")) and os.path.isfile(os.path.join(work, o)):
                        to_open.append((f"{r.name}/{o}", os.path.join(work, *o.split("/"))))
        if opts.real and not stopped():
            res.real = run_real(opts.real, os.path.join(work, "your files"), data, say, stop)
            for mine in res.real:
                for k, f in enumerate(mine["files"]):
                    if f.lower().endswith((".xlsx", ".xlsm", ".docx")):
                        to_open.append((f"your files: {mine['name']} {k + 1}", f))
        if opts.office and not stopped():
            say("Asking Windows about Excel and Word...")
            res.office_env = excel.environment()
            if "installed" in (res.office_env.excel, res.office_env.word):
                found = excel.open_files([p for _n, p in to_open], progress=lambda n, total: say(
                    f"Opening the outputs in Excel and Word: {n} of {total}"), stop=stop)
                res.opened = [(n, r) for (n, _p), r in zip(to_open, found)]
                chart = [r for n, r in res.opened if BIG_CHART in n]
                res.big_chart = chart[-1] if chart else None          # (your own chart when given, else the sample)
        if opts.start and not stopped():
            say("Timing the app's start...")
            command, env = probe.window_command()
            res.start_seconds = probe.start_seconds(command, os.path.join(data, "start"), extra_env=env)
        if not stopped():
            sample = next((os.path.join(work, *o.split("/")) for r in (S.runs_of(S.load()) if opts.samples else [])
                           for o in r.outs if o.endswith(".xlsx") and os.path.isfile(os.path.join(work, o))), "")
            if sample:
                say("Timing a save to the output folder...")
                res.save_seconds = probe.save_seconds(output_folder(opts.output_folder), sample)
        if opts.network and not stopped():
            say("Trying the addresses the app uses...")
            res.reach = probe.network()
        res.errors = probe.error_kinds()
        stopped()
        return res
    finally:
        shutil.rmtree(work, ignore_errors=True)
        shutil.rmtree(data, ignore_errors=True)


# ---------------------------------------------------------------------------------------------------- the report
def _count(n: int, word: str) -> str:
    from rstools import naming
    return naming.plural(n, word)


# The map's speed is measured on the network view at one place and zoom, so every PC's figure is of the same map
# (16 Dec 2026: a home PC measured a local track map and a work PC the network, which do not compare):
MAP_PLACE = ("the network view over London and the South East", 5300.0, 8150.0, 0.75)   # (centre in 100 m, zoom)


def _secs(seconds: float) -> str:
    """A time in the report: '2.5 s', and 'under 0.1 s' for one too quick to show (the owner's choice, 16 Dec)."""
    return "under 0.1 s" if seconds < 0.05 else f"{seconds:.1f} s"


def report_text(res: Outcome) -> str:
    lines = [TITLE, "", f"Made: {res.when}", f"App version: {res.version}"]
    lines += [f"{k}: {v}" for k, v in res.facts]
    if res.stopped:
        lines += ["", "The check was stopped before the end: only the parts below were done."]
    if res.samples:
        same = sum(v["state"] == "same" for v in res.samples)
        lines += ["", "Sample files",
                  f"{same} of {_count(len(res.samples), 'run')} gave the expected result ({res.samples_seconds:.0f} s "
                  "in all)."]
        for v in res.samples:
            if v["state"] != "same":
                outs = f": {', '.join(v['outputs'])}" if v["outputs"] else ""
                lines.append(f"- {v['name']}: {v['state']}{outs}")
    if res.real:
        lines += ["", "Your own files"]
        for r in res.real:
            state = "passed" if r["code"] == 0 else f"failed (exit code {r['code']})"
            lines.append(f"- {r['name']}: {state}, {_count(len(r['files']), 'output')}, {r['megabytes']} MB, "
                         f"{r['seconds']:.0f} s")
    env = res.office_env
    if env is not None:
        lines += ["", "Excel and Word",
                  f"PowerShell: {env.powershell or 'not known'} ({env.language_mode or 'mode not known'})",
                  f"Excel: {env.excel}" + (f", {env.excel_version}" if env.excel_version else ""),
                  f"Word: {env.word}" + (f", {env.word_version}" if env.word_version else "")]
        if env.note:
            lines.append(env.note)
        if res.opened:
            states: Dict[str, int] = {}
            for _n, r in res.opened:
                states[r.state] = states.get(r.state, 0) + 1
            lines.append("Outputs opened: " + ", ".join(f"{n} {s}" for s, n in sorted(states.items())))
            for n, r in res.opened:
                if r.state not in ("opened", "skipped"):
                    lines.append(f"- {n}: {r.state}" + (f" ({r.detail})" if r.detail else ""))
            slow = sorted(((r.seconds, n) for n, r in res.opened if r.state == "opened"), reverse=True)[:3]
            if slow:
                lines.append("Slowest to open: " + "; ".join(f"{n} {_secs(s)}" for s, n in slow))
        if res.big_chart is not None:
            r = res.big_chart
            lines.append("Berthing chart with every option on: " + (f"opened in {_secs(r.seconds)}" if r.state ==
                                                                    "opened" else f"{r.state} {r.detail}".strip()))
    lines += ["", "Speed"]
    lines.append("Start to window: " + (_secs(res.start_seconds) if res.start_seconds is not None
                                        else "not measured"))
    lines.append("Saving to the output folder: " + (f"{res.save_seconds * 1000:.0f} ms" if res.save_seconds is not None
                                                     else "not measured (the folder could not be written)"))
    if res.map_text:
        lines.append(f"Map: {res.map_text}")
    if res.reach:
        lines += ["", "Network"]
        for r in res.reach:
            lines.append(f"- {r.what}: " + (f"reached ({_secs(r.seconds)})" if r.ok else f"not reached: {r.detail}"))
    lines += ["", "Error log"]
    if not res.errors:
        lines.append("Empty.")
    for what, times, ver, fault in res.errors:
        lines.append(f"- {what}: {_count(times, 'time')}, last in {ver}" + (" (a fault in the app)" if fault else ""))
    prints = [(f"sample {name}/{o}", fp) for name, outs in sorted(res.sample_prints.items())
              for o, fp in sorted(outs.items())]
    prints += [(f"your files {k}", fp) for r in res.real for k, fp in sorted(r["prints"].items())]
    if prints:
        lines += ["", "Fingerprints (what each output holds; the same files give the same fingerprint on any PC)"]
        lines += [f"{k}: {fp or 'not saved'}" for k, fp in prints]
    return "\n".join(lines) + "\n"


def save_report(text: str, folder: str = "") -> str:
    """The report saved as a text file in the output folder (a new name, never over another file)."""
    from rstools import fsutil
    where = fsutil.output_folder(folder)
    stem = fsutil.unique_stem(where, f"{TITLE} – {datetime.date.today():%Y-%m-%d}", (".txt",))
    path = os.path.join(where, stem + ".txt")
    with fsutil.atomic_path(path) as tmp:
        with open(tmp, "w", encoding="utf-8", newline="\r\n") as fh:
            fh.write(text)
    return path


_PRINT = re.compile(r"^((?:sample|your files) .+): ([0-9a-f]{16}|not saved)$", re.M)


def fingerprints(text: str) -> Dict[str, str]:
    return dict(_PRINT.findall(text))


def compare(a: str, b: str) -> List[str]:
    """Two reports' fingerprints set side by side: each output that differs or is in only one ([] when they agree)."""
    fa, fb = fingerprints(a), fingerprints(b)
    out = []
    for k in sorted(set(fa) | set(fb)):
        if k not in fa:
            out.append(f"Only in the second report: {k}")
        elif k not in fb:
            out.append(f"Only in the first report: {k}")
        elif fa[k] != fb[k]:
            out.append(f"Different: {k}")
    return out
