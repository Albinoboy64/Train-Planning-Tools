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
import gzip
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import zipfile
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Sequence, Tuple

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
        Run("cwn-split", ["cwn-split", "{cwn_a}", "--xml", "{xml_full}", "--name", "split"] + o, "CWN split"),
        Run("cwn-split-on", ["cwn-split", "{cwn_a}", "--xml", "{xml_full}", "--calendar", "--only-changed",
                             "--each-split", "--name", "split"] + o, "CWN split: calendar, only what changed"),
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
        # station book
        Run("stationbook", ["stationbook", "--xml", "{xml_full}", "--station", "Brighton", "--book-operator", "SNGX",
                            "--name", "swb"] + o, "station book"),
        Run("stationbook-on", ["stationbook", "--xml", "{xml_full}", "--station", "Brighton", "--book-operator",
                               "SNGX", "--cell-notes", "units", "trains", "--name", "swb"] + o,
            "station book, notes on each train"),
        # berthing chart
        Run("berthing", ["berthing", "--xml", "{xml_full}", "--name", "chart"] + o, "berthing chart",
            ["crew-rules"]),
        Run("berthing-on", ["berthing", "--xml", "{xml_full}", "--cell-notes", "units", "acts", "trains",
                            "--only-changed", "--calendar", "--mark-rules", "--split-dates", "--mark-splits",
                            "--mark-activities", "--counts", "--summary", "--name", "chart"] + o,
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
        Run("chart-compare-on", ["berthing", "--compare", "{chart}", "{chart_b}", "--only-changed", "--name",
                                 "chartcmp"] + o, "berthing chart comparison, only what changed", ["crew-rules"]),
        # timetable checks
        Run("section4", ["section4", "--xml", "{xml_full}", "--pdf", "{s4_pdfs/*s4*.pdf}", "--name", "s4"] + o,
            "Section 4 check"),
        Run("tpr-check", ["timetable", "--tpr-check", "{xml_full}", "--tpr-pdf", "{tpr_pdfs/tpr *.pdf}", "--name",
                          "tpr"] + o, "TPR check"),
        Run("associations", ["associations", "--base", "{assoc_base}", "--xml", "{xml_new}", "--vpt", "{vpt_new}",
                             "--name", "assoc"] + o, "associations check"),
        # delays (Live records only: HSP needs the owner's key)
        Run("delays", ["delays", "{xml_old}", "--trains", "1, 2", "--dates", "{live_dates}", "--source", "live",
                       "--records", "{live_records}", "--name", "delays"] + o, "delay check from Live records"),
        Run("delays-on", ["delays", "{xml_old}", "--trains", "1, 2", "--dates", "{live_dates}", "--source", "live",
                          "--records", "{live_records}", "--late-daily", "--sections", "--compare", "{live_dates}",
                          "--operators", "SNGX", "--name", "delays"] + o, "delay check, every option"),
    ]


RUNS = _runs()


class CheckError(Exception):
    pass


# --------------------------------------------------------------------------- where things are kept
def default_store() -> str:
    base = os.environ.get("LOCALAPPDATA") or os.path.join(os.path.expanduser("~"), ".local", "share")
    return os.path.join(base, "TrainPlanningTools-checks", "outputs")


def outside_repo(path: str, root: str = ROOT) -> str:
    """The folder, made absolute: refused inside the repository (results are made from real data)."""
    full = os.path.abspath(path)
    try:
        inside = os.path.commonpath([os.path.normcase(full), os.path.normcase(root)]) == os.path.normcase(root)
    except ValueError:                      # another drive
        inside = False
    if inside:
        raise CheckError(f"{full} is inside the repository: results are made from real data, keep them elsewhere.")
    return full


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
def masker(today: datetime.date, version: str, work: str = ""):
    """Masks today's date (as the app writes dates), the app's version and the check's own work folder (outputs name
    the files they were made from) in a text."""
    dates = {today.strftime(f) for f in ("%d/%m/%Y", "%Y-%m-%d", "%d-%m-%Y", "%d.%m.%Y", "%d %B %Y", "%d %b %Y",
                                         "%Y%m%d", "%d/%m/%y")}
    dates |= {d.lstrip("0") for d in dates}
    pat = re.compile("(" + "|".join(re.escape(d) for d in sorted(dates, key=len, reverse=True)) +
                     r")(?:[ T,]+\d{1,2}[:.]\d{2}(?:[:.]\d{2})?)?")
    ver = re.compile(r"(?<![\d.])" + re.escape(version) + r"(?![\d.])") if version else None

    folders = [w for w in {work, work.replace("\\", "/"), work.replace("/", "\\")} if w]

    def mask(text: str) -> str:
        for w in folders:
            text = text.replace(w, "<work>")
        text = pat.sub("<today>", text)
        return ver.sub("<version>", text) if ver else text
    return mask


def _colour(c: Any) -> str:
    rgb = getattr(c, "rgb", None) if c is not None else None
    return rgb if isinstance(rgb, str) and rgb not in ("00000000", "FF000000") else ""


def xlsx_cells(path: str, mask) -> Dict[str, Any]:
    """Each sheet's cells: 'A1' -> [value, fill, bold, font colour, hover note], with the sheet order."""
    import openpyxl
    wb = openpyxl.load_workbook(path, rich_text=True)
    sheets: Dict[str, Any] = {"(sheets)": [mask(n) for n in wb.sheetnames]}
    for ws in wb.worksheets:
        if ws.title.startswith("_") and ws.sheet_state != "visible":
            # the app's own hidden data (a comparison's state for its next round): encoded, so it holds the paths
            # and times masked elsewhere; kept as its size only
            used = sum(1 for r in ws.iter_rows() for c in r if c.value is not None)
            sheets[ws.title] = {"(hidden data, cells)": used}
            continue
        cells: Dict[str, Any] = {}
        for row in ws.iter_rows():
            for c in row:
                v = c.value
                fill = c.fill.fgColor if c.fill is not None and c.fill.fill_type == "solid" else None
                note = c.comment.text if c.comment is not None else ""
                if v is None and fill is None and not note:
                    continue
                if isinstance(v, (datetime.datetime, datetime.date, datetime.time)):
                    v = v.isoformat()
                elif v is not None and not isinstance(v, (int, float, bool)):
                    v = str(v)          # rich text keeps its runs' words, not their marks (the marks are in runs())
                cells[c.coordinate] = [mask(v) if isinstance(v, str) else v, _colour(fill),
                                       bool(c.font and c.font.b), _colour(c.font.color if c.font else None),
                                       mask(note)]
        rich = _rich_runs(ws, mask)
        if rich:
            cells["(rich text)"] = rich
        sheets[mask(ws.title)] = cells
    wb.close()
    return sheets


def _rich_runs(ws, mask) -> Dict[str, Any]:
    """Cells written as rich text: each run's text, bold and colour (Highlight only what changed)."""
    from openpyxl.cell.rich_text import CellRichText
    out: Dict[str, Any] = {}
    for row in ws.iter_rows():
        for c in row:
            if isinstance(c.value, CellRichText):
                out[c.coordinate] = [[mask(str(getattr(r, "text", r))),
                                      bool(getattr(getattr(r, "font", None), "b", False)),
                                      _colour(getattr(getattr(r, "font", None), "color", None))]
                                     for r in c.value]
    return out


def docx_lines(path: str, mask) -> Dict[str, Any]:
    """A Word file's paragraphs in order (table cells as 'a | b | c' rows), and its comments."""
    from rstools import safexml
    w = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
    with zipfile.ZipFile(path) as z:
        body = safexml.fromstring(z.read("word/document.xml")).find(f"{w}body")
    lines: List[str] = []

    def para(p) -> str:
        return "".join(t.text or "" for t in p.iter(f"{w}t"))
    for el in list(body) if body is not None else []:
        if el.tag == f"{w}p":
            lines.append(mask(para(el)))
        elif el.tag == f"{w}tbl":
            for tr in el.iter(f"{w}tr"):
                lines.append(" | ".join(mask(" ".join(para(p) for p in tc.iter(f"{w}p"))) for tc in tr.iter(f"{w}tc")))
    return {"(text)": lines}


def pdf_pages(path: str, mask) -> Dict[str, Any]:
    from pypdf import PdfReader
    r = PdfReader(path)
    return {f"page {i + 1}": [mask(x) for x in (p.extract_text() or "").splitlines()] for i, p in enumerate(r.pages)}


def text_lines(path: str, mask) -> Dict[str, Any]:
    opener = gzip.open if path.endswith(".gz") else open
    with opener(path, "rt", encoding="utf-8", errors="replace") as f:       # type: ignore[operator]
        return {"(text)": [mask(x.rstrip("\n")) for x in f]}


def read_output(path: str, mask) -> Dict[str, Any]:
    ext = path.lower().rsplit(".", 1)[-1]
    try:
        if ext in ("xlsx", "xlsm"):
            return xlsx_cells(path, mask)
        if ext == "docx":
            return docx_lines(path, mask)
        if ext == "pdf":
            return pdf_pages(path, mask)
        if ext in ("csv", "txt", "json", "gz"):
            return text_lines(path, mask)
    except Exception as exc:                # noqa: BLE001 - a file the check cannot read is itself a finding
        return {"(unreadable)": [f"{type(exc).__name__}: {exc}"]}
    return {"(bytes)": [os.path.getsize(path)]}


# --------------------------------------------------------------------------- running the tools
def app_command(app: Optional[str]) -> List[str]:
    return [app] if app else [sys.executable, os.path.join(ROOT, "TrainPlanningTools.py")]


def run_one(run: Run, args: List[str], work: str, data: str, app: Optional[str]) -> Dict[str, Any]:
    out = os.path.join(work, run.name)
    os.makedirs(out, exist_ok=True)
    env = dict(os.environ, APPDATA=data, LOCALAPPDATA=data)
    flags = 0x4000 if os.name == "nt" else 0          # BELOW_NORMAL_PRIORITY_CLASS
    start = time.monotonic()
    try:
        p = subprocess.run(app_command(app) + args, cwd=out, env=env, capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=TIMEOUT, creationflags=flags)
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


def libreoffice_check(paths: List[str], work: str) -> Tuple[List[str], List[str]]:
    """(the workbooks and Word files LibreOffice cannot open, those it took more than OPEN_LIMIT seconds over).
    Each is converted headless: none made means it could not be opened. A conversion still going at the limit is
    ended with its whole process tree (the launcher's worker would otherwise keep the profile locked)."""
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
        fmt = "csv" if path.lower().endswith((".xlsx", ".xlsm")) else "txt"
        proc = subprocess.Popen([SOFFICE, f"-env:UserInstallation=file:///{profile.replace(os.sep, '/')}",
                                 "--headless", "--convert-to", fmt, "--outdir", target, path],
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            proc.wait(timeout=OPEN_LIMIT)
        except subprocess.TimeoutExpired:
            subprocess.run(["taskkill", "/T", "/F", "/PID", str(proc.pid)], capture_output=True)
            proc.wait()
            slow.append(path)
            continue
        if not os.listdir(target):
            failed.append(path)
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
        saved = _load(last)
        saved["runs"].update(result["runs"])
        for k in ("made", "version", "app"):
            saved[k] = result[k]
        for k in ("libreoffice failed", "libreoffice slow"):
            mine = {x for x in result[k]}
            ran = {n + "/" for n in result["runs"]}
            saved[k] = sorted({x for x in saved.get(k, []) if not any(x.startswith(r) for r in ran)} | mine)
        saved["left out"] = {**{k: v for k, v in saved.get("left out", {}).items() if k not in result["runs"]},
                             **result["left out"]}
    with gzip.open(last, "wt", encoding="utf-8") as f:
        json.dump(saved, f)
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


def _load(path: str) -> Dict[str, Any]:
    with gzip.open(path, "rt", encoding="utf-8") as f:
        return json.load(f)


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
            print("\n".join(report(compare(_load(base), _load(cur)), a.name or "") or ["No differences."]))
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
        old = _load(base)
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
