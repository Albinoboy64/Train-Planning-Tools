"""Check every tool's outputs against the last accepted result before a change is released (stage 1 of the plan to
5.0): every tool is run on the real test files, with its newer choices off and on, and every cell, line and page of
what it saves is compared with the accepted result, so a change that moves an output it was not meant to is seen.

    python packaging/output_check.py inputs            the input names the runs use, and which are set
    python packaging/output_check.py check [--only NAME ...] [--workers N] [--app EXE]
    python packaging/output_check.py accept            the last check becomes the result to compare with
    python packaging/output_check.py show [NAME]       the last check's differences in full (all, or one run's)

The runs name their inputs (`xml_full`, `cwn_sx`...), never a real file: `inputs.json` in the results folder maps
each name to a file or folder on this PC. A run whose inputs are not all set is left out and listed. Results are
kept outside the repository (default %LOCALAPPDATA%\\TrainPlanningTools-checks\\outputs, or --store): they are made
from real planning data, which never goes into the repository (CLAUDE.md).

Each run starts the app from source (or `--app`, a built TrainPlanningTools-cli.exe) with its own output folder and
one shared data folder of its own (APPDATA and LOCALAPPDATA point there, never at the owner's copy). The crew rules
are read into it first, as a planner with compendiums has them. A workbook is kept cell by cell (value, fill, bold,
font colour, hover note), a Word file paragraph by paragraph, a PDF page by page and text files line by line;
today's date and the app's version are masked, so a check on another day or after a version bump compares only what
the tools make. Every workbook and Word file is then opened in LibreOffice (converted, headless): one it cannot open
is listed, as Excel would likely ask to repair it. The exit code is 0 when nothing changed, 1 when something did.

Full runs take the PC's heavy run lock (packaging/heavylock.py) and run at below-normal priority."""
from __future__ import annotations

import argparse
import datetime
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Sequence, Tuple

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))   # (loaded by path in the tests)
import checkstore
from checkstore import load, save
from heavylock import BELOW_NORMAL

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

RESULT = "current.json.gz"
BASELINE = "baseline.json.gz"
INPUTS = "inputs.json"
SHOW = 15                                   # differences listed for each file before "... and N more"
TIMEOUT = 1800                              # seconds one run may take
OPEN_LIMIT = 300                            # seconds LibreOffice may take to open one output
SOFFICE = r"C:\Program Files\LibreOffice\program\soffice.exe"

# Every input a run may name, with what it is (inputs.json maps each to a file or folder on this PC).
ROLES: Dict[str, str] = {
    "xml_full": "Attune XML of the plan cwn_a and cwn_b belong to",
    "xml_wo": "Attune XML, a one-day plan with later parts (date splits)",
    "xml_stp": "Attune XML, a week of STP and LTP",
    "xml_old": "Attune XML, an earlier timetable (comparisons, Live records' days)",
    "xml_new": "Attune XML, a full timetable after xml_old (merge checks: it must hold merges)",
    "vpt_new": "Attune VPT of xml_new",
    "vpt_full": "Attune VPT of xml_full",
    "assoc_base": "associations tracker, the baseline xml_new is checked against",
    "cwn_a": "CWN workbook",
    "cwn_b": "CWN workbook of another day of the same plan",
    "chart": "berthing chart workbook",
    "chart_b": "berthing chart workbook of the next timetable",
    "trent_old": "TRENT VehicleLayout29 unit diagram print (Word) of xml_old",
    "trent_new": "TRENT VehicleLayout29 unit diagram print (Word) of xml_new",
    "s4_pdfs": "folder of Section 4 PDFs (names with S4 in them)",
    "tpr_pdfs": "folder of Timetable Planning Rules PDFs (names starting TPR)",
    "compendiums": "folder of crew compendiums (Word) and the walking times",
    "crew_prints": "folder of TRENT crew diagram prints (Word)",
    "live_records": "folder of Live records (trust-YYYY-MM-DD.jsonl)",
    "loadings": "GTR passenger loading workbook of xml_old's timetable",
    "live_dates": "two dates the Live records hold, FIRST:LAST (text, not a file)",
}


@dataclass
class Run:
    name: str
    args: List[str]                          # the app's arguments: {role} for an input, {out} for the output folder
    what: str
    after: List[str] = field(default_factory=list)   # runs it waits for


def _runs() -> List[Run]:
    o = ["--out", "{out}"]
    tabs = "trains,crew,stations,stock,calendar,groups"
    return [
        Run("crew-rules", ["crew-rules", "{compendiums/*.docx}", "--prints", "{crew_prints/*.docx}", "--xml",
                           "{xml_full}"], "crew rules read into the data folder"),
        # CWN comparison
        Run("cwn-compare", ["--original", "{cwn_a}", "--updated", "{cwn_b}", "--name", "cwn"] + o,
            "CWN comparison"),
        Run("cwn-compare-on", ["--original", "{cwn_a}", "--updated", "{cwn_b}", "--name", "cwn", "--only-changed",
                               "--report-format", "docx"] + o, "CWN comparison, only what changed, Word report"),
        Run("cwn-reorder", ["reorder", "{cwn_a}", "--name", "reorder"] + o, "CWN reorder"),
        Run("cwn-reorder-on", ["reorder", "{cwn_a}", "--by-time", "--merge", "--merge-berths", "--name",
                               "reorder"] + o, "CWN reorder by time, merged"),
        Run("cwn-split", ["cwn-periods", "{cwn_a}", "--xml", "{xml_full}", "--layout", "own", "--name",
                          "split"] + o, "CWN split"),
        Run("cwn-split-on", ["cwn-periods", "{cwn_a}", "--xml", "{xml_full}", "--layout", "own", "--calendar",
                             "--only-changed", "--each-split", "--name", "split"] + o,
            "CWN split: calendar, only what changed"),
        Run("cwn-build", ["cwn-build", "{xml_full}", "--vpt", "{vpt_full}", "--learn-from", "{cwn_a}", "--name",
                          "made"] + o, "CWN made from the XML, learning from a CWN"),
        Run("cwn-check", ["cwn-check", "{cwn_a}", "{xml_full}", "--vpt", "{vpt_full}", "--name", "check"] + o,
            "CWN checked against the XML"),
        Run("cwn-check-alone", ["cwn-check", "{cwn_a}", "{xml_wo}", "--name", "check"] + o,
            "CWN checked against an XML with no VPT"),
        Run("cwn-compare-diagrams", ["--original", "{cwn_a}", "--updated", "{cwn_b}", "--name", "cwn",
                                     "--count-diagrams"] + o, "CWN comparison, unit diagram changes counted"),
        Run("cwn-build-alone", ["cwn-build", "{xml_wo}", "--name", "made"] + o, "CWN made from the XML alone"),
        Run("cwn-periods-xml", ["cwn-periods", "{cwn_a}", "--xml", "{xml_full}", "--vpt", "{vpt_full}", "--name",
                                "periods"] + o, "CWNs by period from the XML"),
        Run("cwn-periods-xml-on", ["cwn-periods", "{cwn_a}", "--xml", "{xml_full}", "--layout", "separate",
                                   "--all-changes", "--short-notes", "--no-diagrams", "--name", "periods"] + o,
            "CWNs by period from the XML: a tab each, all changes, no diagram changes"),
        # date splits and merges
        Run("date-splits", ["date-splits", "{xml_wo}", "--name", "ds"] + o, "date splits report"),
        Run("date-splits-on", ["date-splits", "{xml_wo}", "--show-staggers", "--operators", "SNGX", "--tabs", tabs,
                               "--name", "ds"] + o, "date splits report, every tab", ["crew-rules"]),
        Run("date-splits-full", ["date-splits", "{xml_full}", "--tabs", tabs, "--name", "ds"] + o,
            "date splits report of the full plan, every tab", ["crew-rules"]),
        Run("date-splits-stp", ["date-splits", "{xml_stp}", "--name", "ds"] + o, "date splits report of an STP week"),
        Run("merge-check", ["merge-check", "{xml_new}", "--name", "merge"] + o, "merge check", ["crew-rules"]),
        Run("merge-check-stp", ["merge-check", "{xml_stp}", "--name", "merge"] + o, "merge check of an STP week",
            ["crew-rules"]),
        Run("merge-check-on", ["merge-check", "{xml_new}", "--any-days", "--operators", "SNGX", "--name",
                               "merge"] + o, "merge check, any days", ["crew-rules"]),
        Run("merge-check-vpt", ["merge-check", "{xml_new}", "--vpt", "{vpt_new}", "--name", "merge"] + o,
            "merge check with the VPT's details", ["crew-rules"]),
        # Stats Pack
        Run("statspack", ["statspack", "--xml", "{xml_new}", "--trent", "{trent_new}", "--name", "sp"] + o,
            "Stats Pack"),
        Run("statspack-days", ["statspack", "--xml", "{xml_new}", "--trent", "{trent_new}", "--output", "days",
                               "--name", "sp"] + o, "Stats Pack, a file per day"),
        Run("statspack-compare", ["statspack", "--old-xml", "{xml_old}", "--old-trent", "{trent_old}", "--xml",
                                  "{xml_new}", "--trent", "{trent_new}", "--name", "spc"] + o,
            "Stats Pack comparison"),
        Run("statspack-compare-on", ["statspack", "--old-xml", "{xml_old}", "--old-trent", "{trent_old}", "--xml",
                                     "{xml_new}", "--trent", "{trent_new}", "--only-changed", "--changed-rows-only",
                                     "--name", "spc"] + o, "Stats Pack comparison, only what changed"),
        Run("statspack-pdf", ["statspack", "--xml", "{xml_new}", "--trent", "{trent_new}", "--format", "pdf",
                              "--name", "sp"] + o, "Stats Pack as PDF"),
        Run("unit-reports", ["statspack", "--xml", "{xml_new}", "--trent", "{trent_new}", "--unit-reports",
                             "washes,cets,depots,captive,fuel", "--name", "units"] + o, "unit reports",
            ["crew-rules"]),
        Run("unit-prep", ["statspack", "--xml", "{xml_new}", "--trent", "{trent_new}", "--unit-reports",
                          "allowances,prep", "--name", "units"] + o,
            "unit reports from the crew rules", ["crew-rules"]),
        Run("crew-check", ["crew-check", "--xml", "{xml_new}", "--prints", "{crew_prints/*.docx}", "--name",
                           "crewcheck"] + o, "crew prints against the timetable"),
        # station book
        Run("stationbook", ["stationbook", "--xml", "{xml_full}", "--station", "Brighton", "--book-operator", "SNGX",
                            "--name", "swb"] + o, "station book"),
        Run("stationbook-on", ["stationbook", "--xml", "{xml_full}", "--station", "Brighton", "--book-operator",
                               "SNGX", "--cell-notes", "units", "trains", "--name", "swb"] + o,
            "station book, notes on each train"),
        Run("stationbook-changes", ["stationbook", "--xml", "{xml_new}", "--earlier", "{xml_old}", "--station",
                                    "Brighton", "--book-operator", "SNGX", "--name", "swb"] + o,
            "station book, what changed since an earlier timetable"),
        # berthing chart
        Run("berthing", ["berthing", "--xml", "{xml_full}", "--name", "chart"] + o, "berthing chart",
            ["crew-rules"]),
        Run("berthing-on", ["berthing", "--xml", "{xml_full}", "--cell-notes", "units", "acts", "trains",
                            "--only-changed", "--calendar", "--mark-rules", "--split-dates", "--mark-splits",
                            "--mark-activities", "--counts", "--summary", "--colour-key", "--next-day", "berths",
                            "--name", "chart"] + o,
            "berthing chart, every mark and note", ["crew-rules"]),
        Run("berthing-full", ["berthing", "--xml", "{xml_new}", "--name", "chart"] + o,
            "berthing chart of a full timetable", ["crew-rules"]),
        Run("berthing-wo", ["berthing", "--xml", "{xml_wo}", "--split-dates", "--each-split", "--name",
                            "chart"] + o, "berthing chart split by date", ["crew-rules"]),
        Run("next-day", ["berthing", "--xml", "{xml_full}", "--next-list", "--name", "nextday"] + o,
            "next-day list", ["crew-rules"]),
        Run("next-day-on", ["berthing", "--xml", "{xml_full}", "--next-list", "--operators", "SNGX", "--cell-notes",
                            "units", "acts", "trains", "--name", "nextday"] + o, "next-day list, SNGX, notes",
            ["crew-rules"]),
        Run("chart-compare", ["berthing", "--compare", "{chart}", "{chart_b}", "--name", "chartcmp"] + o,
            "berthing chart comparison", ["crew-rules"]),
        Run("chart-compare-on", ["berthing", "--compare", "{chart}", "{chart_b}", "--only-changed", "--colour-key",
                                 "--name",
                                 "chartcmp"] + o, "berthing chart comparison, only what changed", ["crew-rules"]),
        # timetable checks
        Run("section4", ["section4", "--xml", "{xml_full}", "--pdf", "{s4_pdfs/*s4*.pdf}", "--name", "s4"] + o,
            "Section 4 check"),
        Run("tpr-check", ["timetable", "--tpr-check", "{xml_full}", "--tpr-pdf", "{tpr_pdfs/tpr *.pdf}", "--name",
                          "tpr"] + o, "TPR check"),
        Run("tpr-check-on", ["timetable", "--tpr-check", "{xml_full}", "--tpr-pdf", "{tpr_pdfs/tpr *.pdf}",
                             "--station-checks", "--name", "tpr"] + o, "TPR check with its station checks"),
        Run("associations", ["associations", "--base", "{assoc_base}", "--xml", "{xml_new}", "--vpt", "{vpt_new}",
                             "--name", "assoc"] + o, "associations check"),
        Run("rsid-check", ["rsid-check", "{vpt_new}", "--name", "rsids"] + o, "RSID check"),
        # delays (Live records only: HSP needs the owner's key)
        Run("delays", ["delays", "{xml_old}", "--trains", "1, 2", "--dates", "{live_dates}", "--source", "live",
                       "--records", "{live_records}", "--name", "delays"] + o, "delay check from Live records"),
        Run("delays-on", ["delays", "{xml_old}", "--trains", "1, 2", "--dates", "{live_dates}", "--source", "live",
                          "--records", "{live_records}", "--late-daily", "--sections", "--dwells", "--every-run",
                          "--compare", "{live_dates}", "--operators", "SNGX", "--name", "delays"] + o,
            "delay check, every option"),
        Run("delays-platforms", ["delays", "{xml_old}", "--trains", "1, 2", "--dates", "{live_dates}", "--source",
                                 "live", "--records", "{live_records}", "--platforms", "--name", "delays"] + o,
            "delay check, platforms used against those booked"),
        Run("late-running", ["late-running", "--records", "{live_records}", "--name", "late"] + o,
            "late running report"),
        # the timetable work report's two proof options, and the track map's two reports on real running (5.0.56)
        Run("timetable-work", ["timetable-work", "{xml_old}", "{xml_new}", "--name", "work"] + o,
            "timetable work report"),
        Run("timetable-work-on", ["timetable-work", "{xml_old}", "{xml_full}", "{xml_new}", "--rework", "--cut-off",
                                  "01/09/2026", "--name", "work"] + o, "timetable work, rework and a cut-off date"),
        Run("speed-restrictions", ["speed-restrictions", "--xml", "{xml_old}", "--restrictions",
                                   "{live_records/tsr.json}", "--name", "slow"] + o,
            "trains passing speed restrictions"),
        Run("signal-waits", ["signal-waits", "--xml", "{xml_old}", "--recordings", "{live_records/td-recordings}",
                             "--name", "waits"] + o, "where trains wait at signals"),
        # the checks that use the TPRs' turnarounds
        Run("crowding", ["crowding", "--xml", "{xml_old}", "--loadings", "{loadings}", "--running", "{live_dates}",
                         "--records", "{live_records}", "--tpr", "{tpr_pdfs/tpr *.pdf}", "--name", "crowding"] + o,
            "crowding check", ["crew-rules"]),
        Run("robust-turns", ["robustness", "--check", "turnarounds", "--xml", "{xml_old}", "--new", "{xml_new}",
                             "--running", "{live_dates}", "--records", "{live_records}", "--tpr",
                             "{tpr_pdfs/tpr *.pdf}", "--name", "turns"] + o, "robustness check, turnarounds",
            ["crew-rules"]),
        Run("robust-replay", ["robustness", "--check", "replay", "--xml", "{xml_old}", "--new", "{xml_new}",
                              "--running", "{live_dates}", "--records", "{live_records}", "--tpr",
                              "{tpr_pdfs/tpr *.pdf}", "--name", "replay"] + o, "robustness check, delays replayed",
            ["crew-rules"]),
    ]


RUNS = _runs()


class CheckError(Exception):
    pass


# --------------------------------------------------------------------------- where things are kept
def default_store() -> str:
    return checkstore.default_store("outputs")


def outside_repo(path: str, root: str = ROOT) -> str:
    """The folder, made absolute: refused inside the repository (results are made from real data)."""
    return checkstore.outside_repo(path, root, CheckError)


def read_inputs(store: str) -> Dict[str, str]:
    path = os.path.join(store, INPUTS)
    if not os.path.exists(path):
        return {}
    with open(path, encoding="utf-8") as f:
        got = json.load(f)
    return {k: v for k, v in got.items() if k in ROLES and v}


# --------------------------------------------------------------------------- the arguments of one run
_SLOT = re.compile(r"\{([a-z0-9_]+)(?:/([^}]*))?\}")


def expand(args: Sequence[str], inputs: Dict[str, str], out: str) -> Tuple[List[str], List[str]]:
    """The run's arguments with its inputs filled in: (arguments, input names not set). `{name/pattern}` is every
    file in that folder matching the pattern, sorted, each its own argument."""
    import fnmatch
    done: List[str] = []
    missing: List[str] = []
    for a in args:
        if a == "{out}":
            done.append(out)
            continue
        m = _SLOT.fullmatch(a)
        if not m:
            done.append(a)
            continue
        role, pattern = m.group(1), m.group(2)
        if role not in inputs:
            missing.append(role)
            continue
        if pattern is None:
            done.append(inputs[role])
            continue
        found = sorted(os.path.join(inputs[role], n) for n in os.listdir(inputs[role])
                       if fnmatch.fnmatch(n.lower(), pattern.lower()))
        if not found:
            missing.append(f"{role}/{pattern}")
        done.extend(found)
    return done, missing


# --------------------------------------------------------------------------- what an output holds
from rstools.outputread import masker, read_output  # noqa: E402  (shared with Help > Check this PC...)


# --------------------------------------------------------------------------- running the tools
def app_command(app: Optional[str]) -> List[str]:
    return [app] if app else [sys.executable, os.path.join(ROOT, "TrainPlanningTools.py")]


def run_one(run: Run, args: List[str], work: str, data: str, app: Optional[str]) -> Dict[str, Any]:
    out = os.path.join(work, run.name)
    os.makedirs(out, exist_ok=True)
    env = dict(os.environ, APPDATA=data, LOCALAPPDATA=data)
    flags = BELOW_NORMAL if os.name == "nt" else 0
    start = time.monotonic()
    try:
        p = subprocess.run(app_command(app) + args, cwd=out, env=env, capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=TIMEOUT, creationflags=flags, check=False)
        code, log = p.returncode, (p.stdout + p.stderr)[-4000:]
    except subprocess.TimeoutExpired:
        code, log = -1, f"stopped after {TIMEOUT} s"
    return {"code": code, "seconds": round(time.monotonic() - start, 1), "log": log, "out": out}


def collect(folder: str, mask) -> Dict[str, Any]:
    files: Dict[str, Any] = {}
    for base, _dirs, names in os.walk(folder):
        for n in sorted(names):
            path = os.path.join(base, n)
            files[mask(os.path.relpath(path, folder).replace("\\", "/"))] = read_output(path, mask)
    return files


def lo_format(path: str) -> str:
    """What LibreOffice converts an output to, to show it opened: CSV for a workbook, PDF for a Word file."""
    return "csv" if path.lower().endswith((".xlsx", ".xlsm")) else "pdf"


def libreoffice_check(paths: List[str], work: str) -> Tuple[List[str], List[str]]:
    """(the workbooks and Word files LibreOffice cannot open, those it took more than OPEN_LIMIT seconds over).
    Each is converted headless: none made means it could not be opened. A workbook is converted to CSV and a Word
    file to PDF: LibreOffice's text export loops on the app's Word files, writing gigabytes until it is stopped
    (found in 4.41.0; the owner chose PDF, 16 Dec 2026). A conversion still going at the limit is ended with its
    whole process tree (the launcher's worker would otherwise keep the profile locked). Each conversion's folder,
    with anything a stopped one left, is removed as soon as it is checked."""
    if not paths or not os.path.exists(SOFFICE):
        return [], []
    profile = os.path.join(work, "lo-profile")
    conv = os.path.join(work, "lo-out")
    os.makedirs(conv, exist_ok=True)
    failed: List[str] = []
    slow: List[str] = []
    for i, path in enumerate(paths):
        target = os.path.join(conv, str(i))
        os.makedirs(target, exist_ok=True)
        fmt = lo_format(path)
        proc = subprocess.Popen([SOFFICE, f"-env:UserInstallation=file:///{profile.replace(os.sep, '/')}",
                                 "--headless", "--convert-to", fmt, "--outdir", target, path],
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            proc.wait(timeout=OPEN_LIMIT)
        except subprocess.TimeoutExpired:
            subprocess.run(["taskkill", "/T", "/F", "/PID", str(proc.pid)], capture_output=True, check=False)
            proc.wait()
            slow.append(path)
        else:
            if not os.listdir(target):
                failed.append(path)
        shutil.rmtree(target, ignore_errors=True)
    return failed, slow


def check(store: str, only: Sequence[str], workers: int, app: Optional[str], keep: bool) -> Dict[str, Any]:
    from cwn_compare import __version__
    inputs = read_inputs(store)
    if not inputs:
        raise CheckError(f"No inputs set: write {os.path.join(store, INPUTS)} (python packaging/output_check.py "
                         "inputs lists the names).")
    today = datetime.date.today()
    work = tempfile.mkdtemp(prefix="tpt-output-check-")
    mask = masker(today, __version__, work)
    data = os.path.join(work, "data")
    os.makedirs(data)
    chosen = [r for r in RUNS if not only or r.name in only or any(a in only for a in [r.name])]
    wanted = {r.name for r in chosen}
    for r in list(chosen):                  # a run's earlier runs come along
        for a in r.after:
            if a not in wanted:
                chosen.insert(0, next(x for x in RUNS if x.name == a))
                wanted.add(a)
    result: Dict[str, Any] = {"made": datetime.datetime.now().isoformat(timespec="seconds"), "version": __version__,
                              "app": app or "source", "runs": {}, "left out": {}}
    planned: List[Tuple[Run, List[str]]] = []
    for r in chosen:
        args, missing = expand(r.args, inputs, os.path.join(work, r.name))
        if missing:
            result["left out"][r.name] = missing
        else:
            planned.append((r, args))
    first = [(r, a) for r, a in planned if not r.after]
    later = [(r, a) for r, a in planned if r.after]
    done: Dict[str, Any] = {}

    def go(item):
        r, a = item
        print(f"  {r.name}: {r.what}...", flush=True)
        got = run_one(r, a, work, data, app)
        done[r.name] = got
        print(f"  {r.name}: {'done' if got['code'] == 0 else 'exit ' + str(got['code'])} in {got['seconds']} s",
              flush=True)
    # the crew rules first (others read them), then the rest side by side
    setup = [x for x in first if x[0].name == "crew-rules"]
    for x in setup:
        go(x)
    with ThreadPoolExecutor(workers) as pool:
        list(pool.map(go, [x for x in first if x[0].name != "crew-rules"] + later))
    office: List[str] = []
    for r, _a in planned:
        got = done[r.name]
        files = collect(got["out"], mask)
        if r.name == "crew-rules":
            files = collect(data, mask)
            files = {k: v for k, v in files.items() if "crew_rules" in k or "crew" in k.lower()}
        result["runs"][r.name] = {"what": r.what, "code": got["code"], "seconds": got["seconds"],
                                  "log": [mask(x) for x in got["log"].splitlines()[-12:]] if got["code"] else [],
                                  "files": files}
        for base, _d, names in os.walk(got["out"]):
            office += [os.path.join(base, n) for n in names if n.lower().endswith((".xlsx", ".xlsm", ".docx"))]
    print(f"Opening {len(office)} workbooks and Word files in LibreOffice...", flush=True)
    bad, slow = libreoffice_check(office, work)
    result["libreoffice failed"] = sorted(os.path.relpath(p, work).replace("\\", "/") for p in bad)
    result["libreoffice slow"] = sorted(os.path.relpath(p, work).replace("\\", "/") for p in slow)
    os.makedirs(store, exist_ok=True)
    saved = result
    last = os.path.join(store, RESULT)
    if only and os.path.exists(last):          # the runs checked replace theirs in the last full check; the rest stay
        saved = load(last)
        saved["runs"].update(result["runs"])
        for k in ("made", "version", "app"):
            saved[k] = result[k]
        for k in ("libreoffice failed", "libreoffice slow"):
            mine = {x for x in result[k]}
            ran = {n + "/" for n in result["runs"]}
            saved[k] = sorted({x for x in saved.get(k, []) if not any(x.startswith(r) for r in ran)} | mine)
        saved["left out"] = {**{k: v for k, v in saved.get("left out", {}).items() if k not in result["runs"]},
                             **result["left out"]}
    save(saved, last)
    if keep:
        print(f"Outputs kept in {work}")
    else:
        shutil.rmtree(work, ignore_errors=True)
    return result


# --------------------------------------------------------------------------- comparing
def _flat(files: Dict[str, Any]) -> Dict[Tuple[str, str, str], Any]:
    out: Dict[Tuple[str, str, str], Any] = {}
    for fname, parts in files.items():
        for part, body in parts.items():
            if isinstance(body, dict):
                for k, v in body.items():
                    out[(fname, part, k)] = v
            elif isinstance(body, list):
                for i, v in enumerate(body):
                    out[(fname, part, f"line {i + 1}")] = v
            else:
                out[(fname, part, "")] = body
    return out


def compare(old: Dict[str, Any], new: Dict[str, Any]) -> Dict[str, Any]:
    """For each run: its differences [(file, part, place, before, after)], files added and removed."""
    diff: Dict[str, Any] = {}
    for name in sorted(set(old["runs"]) | set(new["runs"])):
        a, b = old["runs"].get(name), new["runs"].get(name)
        if a is None or b is None:
            diff[name] = {"note": "new run" if a is None else "run not made this time"}
            continue
        d: Dict[str, Any] = {}
        if a["code"] != b["code"]:
            d["exit"] = [a["code"], b["code"]]
        fa, fb = set(a["files"]), set(b["files"])
        if fa - fb:
            d["files removed"] = sorted(fa - fb)
        if fb - fa:
            d["files added"] = sorted(fb - fa)
        both = {k: a["files"][k] for k in fa & fb}, {k: b["files"][k] for k in fa & fb}
        xa, xb = _flat(both[0]), _flat(both[1])
        changes = [list(k) + [xa.get(k), xb.get(k)] for k in sorted(set(xa) | set(xb), key=str)
                   if xa.get(k) != xb.get(k)]
        if changes:
            d["changes"] = changes
        if d:
            diff[name] = d
    lo_a, lo_b = set(old.get("libreoffice failed", [])), set(new.get("libreoffice failed", []))
    if lo_b - lo_a:
        diff["(LibreOffice)"] = {"cannot open now": sorted(lo_b - lo_a)}
    return diff


def report(diff: Dict[str, Any], full: Optional[str] = None) -> List[str]:
    lines: List[str] = []
    for name, d in diff.items():
        if full and name != full:
            continue
        if "note" in d:
            lines.append(f"{name}: {d['note']}")
            continue
        n = len(d.get("changes", []))
        bits = [f"{n:,} difference{'s' if n != 1 else ''}"] if n else []
        if "exit" in d:
            bits.append(f"exit code {d['exit'][0]} -> {d['exit'][1]}")
        for k in ("files added", "files removed", "cannot open now"):
            if k in d:
                bits.append(f"{k}: {', '.join(d[k])}")
        lines.append(f"{name}: " + "; ".join(bits))
        shown = d.get("changes", []) if full else d.get("changes", [])[:SHOW]
        for f, part, place, before, after in shown:
            lines.append(f"    {f} / {part} / {place}: {before!r} -> {after!r}")
        if not full and n > SHOW:
            lines.append(f"    ... and {n - SHOW:,} more (show {name})")
    return lines


def summary(result: Dict[str, Any]) -> List[str]:
    lines = []
    for name, r in result["runs"].items():
        cells = sum(len(v) for f in r["files"].values() for v in f.values() if isinstance(v, (dict, list)))
        state = "done" if r["code"] == 0 else f"FAILED (exit {r['code']})"
        lines.append(f"  {name}: {state}, {len(r['files'])} file(s), {cells:,} items, {r['seconds']} s")
        lines += [f"      {x}" for x in r["log"]]
    for name, missing in result["left out"].items():
        lines.append(f"  {name}: left out, inputs not set: {', '.join(missing)}")
    if result.get("libreoffice failed"):
        lines.append("  LibreOffice could not open: " + ", ".join(result["libreoffice failed"]))
    if result.get("libreoffice slow"):
        lines.append(f"  LibreOffice took over {OPEN_LIMIT} s to open (left unchecked): "
                     + ", ".join(result["libreoffice slow"]))
    return lines


def main(argv: Optional[Sequence[str]] = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("command", choices=["inputs", "check", "accept", "show"])
    p.add_argument("name", nargs="?", help="with show: one run's differences in full")
    p.add_argument("--store", default=None, help="where results are kept (outside the repository)")
    p.add_argument("--only", nargs="+", default=[], help="these runs only (and the runs they need)")
    p.add_argument("--workers", type=int, default=4, help="runs at once (default 4: the tools are memory-heavy)")
    p.add_argument("--app", help="a built TrainPlanningTools-cli.exe to run in place of the source")
    p.add_argument("--keep", action="store_true", help="keep the outputs (their folder is printed)")
    p.add_argument("--no-lock", action="store_true", help="for a check of one or two runs: skip the heavy run lock")
    a = p.parse_args(argv)
    try:
        store = outside_repo(a.store or default_store())
        if a.command == "inputs":
            got = read_inputs(store)
            print(f"Inputs ({os.path.join(store, INPUTS)}):")
            for k, what in ROLES.items():
                print(f"  {k:14} {'set' if k in got else 'NOT SET':8} {what}")
            return 0
        if a.command == "accept":
            src = os.path.join(store, RESULT)
            if not os.path.exists(src):
                raise CheckError("No check to accept: run check first.")
            shutil.copyfile(src, os.path.join(store, BASELINE))
            print("The last check is now the result to compare with.")
            return 0
        if a.command == "show":
            cur, base = os.path.join(store, RESULT), os.path.join(store, BASELINE)
            if not (os.path.exists(cur) and os.path.exists(base)):
                raise CheckError("Needs a check and an accepted result.")
            print("\n".join(report(compare(load(base), load(cur)), a.name or "") or ["No differences."]))
            return 0
        from heavylock import HeavyRun
        lock = None if a.no_lock else HeavyRun("output check", "SUITE")
        if lock is not None:
            lock.take()
        try:
            t = time.monotonic()
            result = check(store, a.only, a.workers, a.app, a.keep)
        finally:
            if lock is not None:
                lock.release()
        print(f"Checked {len(result['runs'])} runs in {time.monotonic() - t:.0f} s:")
        print("\n".join(summary(result)))
        base = os.path.join(store, BASELINE)
        if not os.path.exists(base):
            print("No accepted result yet: if these outputs are right, run accept.")
            return 0
        old = load(base)
        if a.only:
            old = dict(old, runs={k: v for k, v in old["runs"].items() if k in result["runs"]})
        diff = compare(old, result)
        print("\n".join(report(diff) or ["No differences from the accepted result."]))
        return 1 if diff else 0
    except CheckError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
